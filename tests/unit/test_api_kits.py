"""POST /api/kits/export and /api/kits/compare: behind the page's guards, read only, and local
except for one public copy the sender asks Kitden to download. Sandbox homes, offline catalog."""

import asyncio
import dataclasses
import http.client
import itertools
import json
import logging
import os
import re
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from starlette.testclient import TestClient

from kitden import discovery, kit_link
from kitden.changes.copy_folder import CopyRefusedError
from kitden.changes.engine import Engine
from kitden.clients.choice import set_client
from kitden.demo import NOT_IN_DEMO, build_demo_home, demo_build
from kitden.demo.sample import PUBLIC_SKILL
from kitden.discovery import (
    KIT_AGAIN,
    KIT_CHANGED,
    KIT_ID,
    KIT_NAME,
    KIT_OFFLINE,
    KIT_OUTSIDE,
    KIT_UNAVAILABLE,
    Discovery,
    row_key,
)
from kitden.gateways import data_dir
from kitden.kit_files import FORMAT, package_file, read_kit_document, rows_of
from kitden.kit_files import MAX_BYTES as PACKAGE_MAX_BYTES
from kitden.kit_link import (
    GH_MISSING,
    GH_SIGNED_OUT,
    GH_UNSURE,
)
from kitden.kits import KitPlugin, KitServer, KitSkill, compare_kit, export_kit, parse_kit
from kitden.model import ItemKind, Scope
from kitden.views import kit_sources
from kitden.views.effective import effective_view
from kitden.views.inventory import build_inventory
from kitden.views.kit_sources import (
    MATCHES,
    NAME_TAKEN,
    NO_REFERENCE,
    NOT_DOWNLOADED,
    READERS_UNKNOWN,
    TARGET_TAKEN,
    TARGET_UNKNOWN,
    local_scope,
)
from kitden.views.words import KIT_REASON, KIT_STATUS
from kitden.web import app as app_module
from kitden.web.app import (
    KIT_BODY,
    KIT_EXPORT_BODY,
    KIT_IDS_BODY,
    KIT_READERS,
    LINK_BODY,
    create_app,
    rows_answer,
)
from tests.conftest import FIXTURES, make_home, write_cursor_fixture_state
from tests.fake_gist import FakeGitHub
from tests.unit.test_discovery import KIT_REPO, NEWER, SHA, TIDY, kit_github
from tests.unit.test_kit_files import HOSTILE
from tests.unit.test_kit_link import fake_gh
from tests.unit.test_kit_sources import (
    COMMIT,
    MARK,
    PRIVATE_REPO,
    PRIVATE_SKILL,
    PUBLIC,
    found,
    item_id,
    locked,
    make_sandbox_a,
    make_sandbox_b,
    needs_limits,
    snapshot,
    write_skill,
)

# The fields of every file the export route gives.
EXPORTED = {"kit", "shared", "excluded", "kept", "packed", "package"}
ORIGIN = "http://127.0.0.1:47800"
POST = {"Origin": ORIGIN, "X-Tool-Request": "1"}
SESSION = "kit-session"
SAMPLE = Path(__file__).parents[1] / "fixtures" / "kits" / "review-kit.json"
REAL_READ_JSON = discovery.read_json


@contextmanager
def page_for(home: Path, build=None, **options):
    app = create_app(
        build or (lambda: build_inventory(home)),
        token="tok",
        port=47800,
        home=home,
        session=SESSION,
        **options,
    )
    with TestClient(app, base_url=ORIGIN, follow_redirects=False) as page:
        page.get("/?token=tok")
        page.app_ = app
        yield page


def project_id(home: Path, project: Path) -> str:
    return next(p.id for p in build_inventory(home).projects if p.path == str(project))


@pytest.fixture
def no_network_or_install(monkeypatch):
    """No catalog read, no download, no install, preview, Apply or sign-in from here on."""

    def refuse(*args, **kwargs):
        raise AssertionError("no network, install or sign-in here")

    for name in ("read_json", "download", "tree_nodes", "access_needed"):
        monkeypatch.setattr(discovery, name, refuse)
    for name in ("checkout", "skill", "plugin", "details", "search", "tree"):
        monkeypatch.setattr(Discovery, name, refuse)
    for name in ("preview", "apply", "undo"):
        monkeypatch.setattr(Engine, name, refuse)
    monkeypatch.setattr("kitden.web.app.SignIns.offer", refuse)


@pytest.fixture
def sender(tmp_path, monkeypatch):
    home, project, rows = make_sandbox_a(tmp_path / "a", monkeypatch)
    with page_for(home) as page:
        page.home, page.project, page.rows = home, project, rows
        yield page


@pytest.fixture
def recipient(tmp_path, monkeypatch):
    home, project = make_sandbox_b(tmp_path / "b", monkeypatch)
    with page_for(home) as page:
        page.home, page.project = home, project
        yield page


def ids(home: Path) -> dict[str, str]:
    inventory = build_inventory(home)
    return {
        "review": item_id(inventory, "claude_code", "review"),
        "lint": item_id(inventory, "claude_code", "lint"),
        "private": item_id(inventory, "claude_code", PRIVATE_SKILL),
        "plugin": item_id(inventory, "claude_code", "team-tools@demo-market", ItemKind.PLUGIN),
        "server": item_id(inventory, "claude_code", "reviews", ItemKind.MCP_SERVER),
    }


def export(page, items, chosen=None, download=None, client="claude_code", project=None):
    body: dict = {
        "project": project_id(page.home, page.project) if project is None else project,
        "client": client,
        "items": items,
    }
    if chosen is not None:
        body["chosen"] = chosen
    if download is not None:
        body["download"] = download
    return page.post("/api/kits/export", json=body, headers=POST)


def compare(page, text, client="codex", project=None):
    body = {
        "project": project_id(page.home, page.project) if project is None else project,
        "client": client,
        "text": text,
    }
    return page.post("/api/kits/compare", json=body, headers=POST)


def plain(rows) -> list[tuple]:
    return [(r["ordinal"], r["name"], r["kind"], r["status"], r["reason"]) for r in rows]


# --- Export -----------------------------------------------------------------------------------


def test_export_gives_the_document_and_what_was_left_out(sender, no_network_or_install, caplog):
    caplog.set_level(logging.DEBUG)
    item = ids(sender.home)
    before = snapshot(sender.home)
    chosen = {item["plugin"]: sender.rows["plugin"], item["server"]: sender.rows["server"]}
    made = export(sender, [item["review"], item["private"], item["plugin"], item["server"]], chosen)
    assert made.status_code == 200, made.text
    answer = made.json()
    assert set(answer) == EXPORTED
    assert [r["kind"] for r in json.loads(answer["kit"])["items"]] == ["skill", "plugin", "mcp"]
    assert parse_kit(answer["kit"]).items[0].name == "review"
    assert answer["shared"] == [
        {"item": item["review"], "label": None, "at": 1},
        {"item": item["plugin"], "label": None, "at": 2},
        {"item": item["server"], "label": None, "at": 3},
    ]
    assert (answer["kept"], answer["packed"], answer["package"]) == ([], [], False)
    assert answer["excluded"] == [
        {
            "item": item["private"],
            "reason": NO_REFERENCE,
            "download": False,
            "pick": True,
            "unknown": True,
        }
    ]
    shown = made.text + caplog.text
    for marker in (MARK, PRIVATE_REPO, PRIVATE_SKILL, str(sender.home), *sender.rows.values()):
        assert marker not in shown
    assert snapshot(sender.home) == before


def test_the_same_choice_gives_the_same_bytes(sender):
    item = ids(sender.home)
    first = export(sender, [item["review"]]).json()["kit"]
    assert export(sender, [item["review"]]).json()["kit"] == first


def test_an_older_install_is_downloaded_only_when_the_sender_agrees(sender, monkeypatch):
    item = ids(sender.home)
    pick = {item["lint"]: sender.rows["lint"]}
    calls = []
    real = Discovery.checkout

    def counted(self, *args):
        calls.append(args)
        return real(self, *args)

    monkeypatch.setattr(Discovery, "checkout", counted)
    # Without a yes: left out, and the page may offer to download it.
    asked = export(sender, [item["lint"]], pick)
    assert asked.status_code == 422
    assert asked.json()["excluded"] == [
        {
            "item": item["lint"],
            "reason": NOT_DOWNLOADED,
            "download": True,
            "pick": True,
            "unknown": False,
        }
    ]
    assert calls == []
    # No catalog pick: nothing to download, even with a yes.
    assert export(sender, [item["lint"]], download=True).json()["excluded"] == [
        {
            "item": item["lint"],
            "reason": NO_REFERENCE,
            "download": False,
            "pick": True,
            "unknown": True,
        }
    ]
    assert calls == []
    # With the yes: that one public copy, and the files match.
    made = export(sender, [item["lint"]], pick, download=True)
    assert made.status_code == 200, made.text
    assert made.json()["shared"] == [{"item": item["lint"], "label": MATCHES, "at": 1}]
    assert calls == [(PUBLIC, COMMIT, "skills/lint")]


def test_a_download_that_fails_leaves_the_item_out(sender, monkeypatch):
    item = ids(sender.home)

    def offline(*args):
        raise OSError("no network")

    monkeypatch.setattr(Discovery, "checkout", lambda self, *args: offline())
    made = export(sender, [item["lint"]], {item["lint"]: sender.rows["lint"]}, download=True)
    assert made.status_code == 422
    assert made.json()["excluded"] == [
        {
            "item": item["lint"],
            "reason": "Could not download this public copy",
            "download": False,
            "pick": False,
            "unknown": False,
        }
    ]


@pytest.mark.parametrize(
    "error", [http.client.IncompleteRead(b"half"), http.client.BadStatusLine("?")]
)
def test_a_broken_answer_from_github_leaves_the_item_out(sender, monkeypatch, error):
    item = ids(sender.home)

    def broken(*args):
        raise error

    monkeypatch.setattr(Discovery, "checkout", lambda self, *args: broken())
    made = export(sender, [item["lint"]], {item["lint"]: sender.rows["lint"]}, download=True)
    assert made.status_code == 422
    assert made.json()["excluded"] == [
        {
            "item": item["lint"],
            "reason": "Could not download this public copy",
            "download": False,
            "pick": False,
            "unknown": False,
        }
    ]


def test_a_download_given_once_is_not_offered_again(sender, monkeypatch):
    item = ids(sender.home)
    # The download runs but leaves no copy where Kitden looks: still not on this computer.
    monkeypatch.setattr(Discovery, "checkout", lambda self, *args: None)
    made = export(sender, [item["lint"]], {item["lint"]: sender.rows["lint"]}, download=True)
    assert made.status_code == 422
    assert made.json()["excluded"] == [
        {
            "item": item["lint"],
            "reason": NOT_DOWNLOADED,
            "download": False,
            "pick": True,
            "unknown": False,
        }
    ]


@pytest.mark.parametrize(
    ("picked", "reason"),
    [
        ("b" * 24, "Search the catalog again"),  # no such result kept
        ("plugin", "Not this catalog result"),  # a plugin result for a skill
        ("lint", "Does not match this public copy"),  # the public lint, not this private skill
    ],
)
def test_a_wrong_pick_can_be_picked_again(sender, picked, reason):
    item = ids(sender.home)
    key = sender.rows.get(picked, picked)
    made = export(sender, [item["private"]], {item["private"]: key}, download=True)
    assert made.status_code == 422
    assert made.json()["excluded"] == [
        {
            "item": item["private"],
            "reason": reason,
            "download": False,
            "pick": True,
            "unknown": False,
        }
    ]


def test_a_source_kitden_does_not_know_has_its_words_and_a_field_of_its_own(sender):
    """The page tells this reason by `unknown`: `pick` is true for others too."""
    item = ids(sender.home)
    left = export(sender, [item["private"], item["plugin"]]).json()["excluded"]
    assert [(e["reason"], e["pick"], e["unknown"]) for e in left] == [
        ("Source unknown", True, True),
        ("Source unknown", True, True),
    ]
    wrong = {item["private"]: "b" * 24}
    [other] = export(sender, [item["private"]], wrong).json()["excluded"]
    assert (other["pick"], other["unknown"]) == (True, False)


def test_nothing_to_share_is_refused_with_the_reasons(sender):
    item = ids(sender.home)
    made = export(sender, [item["private"]])
    assert made.status_code == 422
    assert made.json() == {
        "detail": "None of these items can be shared.",
        "excluded": [
            {
                "item": item["private"],
                "reason": NO_REFERENCE,
                "download": False,
                "pick": True,
                "unknown": True,
            }
        ],
        "kept": [],
    }


@pytest.mark.parametrize(
    "items",
    [
        [],
        "abc",
        [{"kind": "skill", "name": "review", "repo": PUBLIC, "commit": COMMIT, "path": "."}],
        [f"{MARK}"],
        ["0" * 16] * 51,
    ],
)
def test_export_takes_only_a_few_local_item_ids(sender, items):
    made = export(sender, items)
    assert made.status_code == 400
    assert MARK not in made.text and PUBLIC not in made.text


@pytest.mark.parametrize(
    "chosen",
    [
        {"0" * 16: {"repo": PUBLIC}},
        {"0" * 16: MARK},
        {MARK: "0" * 24},
        ["0" * 24],
    ],
)
def test_export_takes_catalog_picks_only_as_ids(sender, chosen):
    made = export(sender, ["0" * 16], chosen)
    assert made.status_code == 400
    assert MARK not in made.text and PUBLIC not in made.text


def test_export_takes_no_other_field(sender):
    item = ids(sender.home)
    body = {
        "project": project_id(sender.home, sender.project),
        "client": "claude_code",
        "items": [item["review"]],
        "repo": PUBLIC,
    }
    assert sender.post("/api/kits/export", json=body, headers=POST).status_code == 400
    made = export(sender, [item["review"]], download="yes")
    assert made.status_code == 400


# --- Compare ----------------------------------------------------------------------------------


def test_the_route_and_the_parser_give_the_same_comparison(
    recipient, no_network_or_install, caplog
):
    caplog.set_level(logging.DEBUG)
    text = SAMPLE.read_text()
    before = snapshot(recipient.home)
    made = compare(recipient, text)
    assert made.status_code == 200, made.text
    held = found(recipient.home)
    kit = parse_kit(SAMPLE.read_bytes())
    scope = local_scope(
        held["inventory"], held["discovery"], held["changes"], str(recipient.project), "codex", kit
    )
    direct = [(r.ordinal, r.name, r.kind, r.status, r.reason) for r in compare_kit(kit, scope)]
    assert plain(made.json()["rows"]) == direct
    assert set(made.json()) == {"rows"}
    shape = {"ordinal", "name", "kind", "key", "status", "reason"}
    # The key tells the page the state; the words stay the server's.
    for row in made.json()["rows"]:
        assert row["key"] in KIT_STATUS and KIT_STATUS[row["key"]] == row["status"]
        # A skill row carries its source reference as the parser accepted it; others carry none.
        item = kit.items[row["ordinal"] - 1]
        if isinstance(item, KitSkill):
            assert set(row) == shape | {"repo", "commit", "path"}
            assert (row["repo"], row["commit"], row["path"]) == (item.repo, item.commit, item.path)
        else:
            assert set(row) == shape
    assert {r["kind"] for r in made.json()["rows"]} >= {"skill", "plugin", "mcp"}
    assert snapshot(recipient.home) == before
    # Only the test client's own line: the server logs nothing about the file.
    assert all(r.name.startswith("httpx") for r in caplog.records)
    assert "demo-owner" not in caplog.text and "review-skills" not in caplog.text


@pytest.mark.parametrize("extra", ["account", "url", "owner", "revision", "token"])
def test_an_added_top_level_field_is_refused(recipient, extra, caplog):
    caplog.set_level(logging.DEBUG)
    doc = json.loads(SAMPLE.read_text())
    doc[extra] = MARK
    made = compare(recipient, json.dumps(doc))
    assert made.status_code == 422
    assert made.json() == {"detail": "The top level must have exactly version and items."}
    assert MARK not in caplog.text


def test_a_repeated_key_in_the_file_is_refused(recipient):
    text = SAMPLE.read_text().replace('"version": 1,', '"version": 1, "version": 1,', 1)
    made = compare(recipient, text)
    assert (made.status_code, made.json()) == (422, {"detail": "The top level repeats a field."})


def test_a_bad_file_never_comes_back(recipient):
    for text in (MARK, "{" + MARK, json.dumps({"version": 1, "items": [{"kind": MARK}]})):
        made = compare(recipient, text)
        assert made.status_code == 422
        assert MARK not in made.text


def test_a_file_over_64_kib_is_refused(recipient):
    text = SAMPLE.read_text().rstrip() + " " * (64 * 1024)
    made = compare(recipient, text)
    assert (made.status_code, made.json()) == (422, {"detail": "The file is larger than 64 KiB."})


def test_compare_takes_text_only(recipient):
    for text in (None, 7, ["a"], {"version": 1}):
        assert compare(recipient, text).status_code == 400


# --- Both: guards and the place -------------------------------------------------------------


ROUTES = ("/api/kits/export", "/api/kits/compare", "/api/kits/resolve")  # with a project
OPEN, UPDATE = "/api/kits/mine/open", "/api/kits/mine/update"
DELETE, MINE = "/api/kits/mine/delete", "/api/kits/mine"
GUARDED = (*ROUTES, OPEN, UPDATE, DELETE, MINE)


def place_body(path: str, text: str) -> dict:
    """What each route takes besides the project and client."""
    if path.endswith("export"):
        return {"items": ["0" * 16]}
    return {"text": text, "rows": [1]} if path.endswith("resolve") else {"text": text}


@pytest.mark.parametrize("path", GUARDED)
def test_without_the_session_nothing_answers(recipient, path):
    recipient.cookies.clear()
    assert recipient.post(path, json={}, headers=POST).status_code == 401


@pytest.mark.parametrize("path", GUARDED)
@pytest.mark.parametrize(
    "headers",
    [
        {"Origin": "http://evil.example", "X-Tool-Request": "1"},
        {"Origin": ORIGIN},
        {"Origin": ORIGIN, "X-Tool-Request": "1", "Sec-Fetch-Site": "cross-site"},
    ],
)
def test_another_site_cannot_ask(recipient, path, headers):
    assert recipient.post(path, json={}, headers=headers).status_code == 403


@pytest.mark.parametrize("path", GUARDED)
def test_only_json_is_read(recipient, path):
    made = recipient.post(path, content=b"{}", headers={**POST, "Content-Type": "text/plain"})
    assert made.status_code == 415


@pytest.mark.parametrize("path", GUARDED)
def test_a_repeated_or_unknown_request_field_is_refused(recipient, path):
    body = b'{"project": "a", "project": "b", "client": "codex"}'
    made = recipient.post(path, content=body, headers={**POST, "Content-Type": "application/json"})
    assert made.status_code == 400
    assert recipient.post(path, json={"secret": MARK}, headers=POST).status_code == 400
    assert recipient.post(path, json=[1], headers=POST).status_code == 400


@pytest.mark.parametrize("path", ROUTES)
def test_a_project_must_be_one_known_project(recipient, path):
    text = SAMPLE.read_text()
    extra = place_body(path, text)
    for project, status in (("", 400), (None, 400), ("0" * 16, 404), (MARK, 404)):
        body = {"project": project, "client": "codex", **extra}
        made = recipient.post(path, json=body, headers=POST)
        assert made.status_code == status, (project, made.text)
        assert MARK not in made.text


@pytest.mark.parametrize("path", ROUTES)
def test_a_client_must_be_on_and_here(recipient, path, monkeypatch):
    from kitden.views import kit_sources

    monkeypatch.setattr(kit_sources, "digest", lambda _: pytest.fail("nothing is read"))
    text = SAMPLE.read_text()
    extra = place_body(path, text)
    project = project_id(recipient.home, recipient.project)

    def ask(client):
        body = {"project": project, "client": client, **extra}
        return recipient.post(path, json=body, headers=POST)

    made = ask(MARK)
    assert made.status_code == 400 and MARK not in made.text
    made = ask("cursor")
    assert (made.status_code, made.json()) == (409, {"detail": "Cursor is not on this computer."})
    set_client(recipient.home, "codex", on=False)
    recipient.post("/api/rescan", headers=POST)
    made = ask("codex")
    assert (made.status_code, made.json()) == (409, {"detail": "Codex is turned off in Kitden."})


# --- The body is bounded before it is held ---------------------------------------------------


def raw_post(app, path: str, chunks, headers: dict[str, str]) -> tuple[int, int]:
    """Call the app with a body sent in pieces; the status and how many bytes it pulled."""
    pulled = [0]
    sent: list[dict] = []

    async def receive():
        chunk = next(chunks, None)
        if chunk is None:
            return {"type": "http.request", "body": b"", "more_body": False}
        pulled[0] += len(chunk)
        return {"type": "http.request", "body": chunk, "more_body": True}

    async def send(message):
        sent.append(message)

    every = {
        "host": "127.0.0.1:47800",
        "cookie": f"kitden_session_47800={SESSION}",
        "origin": ORIGIN,
        "x-tool-request": "1",
        "content-type": "application/json",
        **headers,
    }
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "root_path": "",
        "headers": [(k.encode(), v.encode("latin-1")) for k, v in every.items()],
        "client": ("127.0.0.1", 50000),
        "server": ("127.0.0.1", 47800),
    }
    asyncio.run(app(scope, receive, send))
    start = next(m for m in sent if m["type"] == "http.response.start")
    return start["status"], pulled[0]


@pytest.mark.parametrize(
    ("path", "limit"),
    [
        (ROUTES[0], KIT_EXPORT_BODY),
        (ROUTES[1], KIT_BODY),
        (ROUTES[2], KIT_BODY),
        (OPEN, LINK_BODY),
        (UPDATE, KIT_BODY),
        (DELETE, KIT_BODY),
        (MINE, LINK_BODY),
    ],
)
def test_a_large_body_is_refused_before_it_is_read(recipient, path, limit):
    app = recipient.app_
    # Said up front: refused before any of it is read.
    endless = itertools.repeat(b" " * 1024)
    status, pulled = raw_post(app, path, endless, {"content-length": str(limit + 1)})
    assert (status, pulled) == (413, 0)
    # Not said: reading stops as soon as it is over the limit.
    endless = itertools.repeat(b" " * 1024)
    status, pulled = raw_post(app, path, endless, {})
    assert status == 413
    assert limit < pulled <= limit + 1024


@pytest.mark.parametrize("path", GUARDED)
def test_a_stated_length_that_is_not_ascii_digits_is_refused(recipient, path):
    # "²" is a digit to str.isdigit, but int() refuses it.
    status, pulled = raw_post(recipient.app_, path, iter([b"{}"]), {"content-length": "\u00b2"})
    assert (status, pulled) == (413, 0)


def test_the_kit_limit_leaves_room_for_a_64_kib_file():
    # A valid file's characters take at most two bytes each once written as a JSON string.
    assert KIT_BODY >= 2 * 64 * 1024 + 256
    assert KIT_IDS_BODY <= 16 * 1024
    # An export takes an earlier text besides the ids.
    assert KIT_EXPORT_BODY == KIT_BODY + KIT_IDS_BODY


# --- Sandbox A shares, sandbox B compares ----------------------------------------------------


def test_a_kit_from_a_compared_in_b(sender, recipient, no_network_or_install):
    item = ids(sender.home)
    chosen = {item["plugin"]: sender.rows["plugin"], item["server"]: sender.rows["server"]}
    made = export(sender, [item["review"], item["private"], item["plugin"], item["server"]], chosen)
    kit = made.json()["kit"]
    before = snapshot(recipient.home)
    rows = compare(recipient, kit).json()["rows"]
    assert [(r["name"], r["status"]) for r in rows] == [
        ("review", "Already here"),
        ("team-tools", "Review separately"),
        ("org.example/reviews", "Check access"),
    ]
    assert snapshot(recipient.home) == before


def test_b_sees_missing_and_local_edits(sender, recipient):
    item = ids(sender.home)
    pick = {item["lint"]: sender.rows["lint"]}
    kit = export(sender, [item["review"], item["lint"]], pick, download=True).json()["kit"]
    rows = {r["name"]: r["status"] for r in compare(recipient, kit).json()["rows"]}
    # B's lint has its own files and no record of where they came from.
    assert rows == {"review": "Already here", "lint": "Cannot verify"}
    write_skill(recipient.home / ".agents/skills/review", {"checklist.md": "1. Ship it.\n"})
    (recipient.project / ".agents/skills/lint/SKILL.md").unlink()
    (recipient.project / ".agents/skills/lint").rmdir()
    recipient.post("/api/rescan", headers=POST)
    rows = {r["name"]: r["status"] for r in compare(recipient, kit).json()["rows"]}
    assert rows == {"review": "Local edits", "lint": "Missing"}


@needs_limits
def test_an_unopened_same_name_folder_makes_already_here_unsure(sender, recipient):
    item = ids(sender.home)
    kit = export(sender, [item["review"]]).json()["kit"]
    assert [r["status"] for r in compare(recipient, kit).json()["rows"]] == ["Already here"]
    twin = recipient.project / ".agents/skills/review"
    write_skill(twin, {"SKILL.md": "---\nname: review\n---\nOther.\n"})
    with locked(twin):
        recipient.post("/api/rescan", headers=POST)
        rows = compare(recipient, kit).json()["rows"]
    assert [(r["status"], r["reason"]) for r in rows] == [
        (KIT_STATUS["unsure"], KIT_REASON["incomplete"])
    ]


# --- Demo -------------------------------------------------------------------------------------


@pytest.fixture
def demo(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    with page_for(home, demo_build(home), demo=True) as page:
        page.home = home
        yield page


def test_the_demo_compares_the_sample_and_never_downloads(demo, monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("no download in the demo")

    monkeypatch.setattr(Discovery, "checkout", refuse)
    inventory = demo_build(demo.home)()
    project = next(p for p in inventory.projects if p.exists)
    client = next(c.id for c in inventory.clients if c.status == "found")
    body = {"project": project.id, "client": client, "text": SAMPLE.read_text()}
    made = demo.post("/api/kits/compare", json=body, headers=POST)
    assert made.status_code == 200, made.text
    assert len(made.json()["rows"]) == len(parse_kit(SAMPLE.read_bytes()).items)
    view = effective_view(inventory, client, project.path)
    skill = next(i for i in view.items if i.kind is ItemKind.SKILL and i.scope is not Scope.PLUGIN)
    # A kept catalog result for it, whose public copy is not on this computer.
    row = {"kind": "skill", "name": skill.name, "repo": PUBLIC, "commit": COMMIT, "path": "x/y"}
    key = row_key(row)
    results = Discovery(demo.home).root / "results"
    results.mkdir(parents=True, exist_ok=True)
    (results / f"{key}.json").write_text(json.dumps({**row, "id": key}))
    asked = {
        "project": project.id,
        "client": client,
        "items": [skill.id],
        "chosen": {skill.id: key},
        "download": True,
    }
    made = demo.post("/api/kits/export", json=asked, headers=POST)
    assert made.status_code == 422
    assert made.json()["excluded"] == [
        {
            "item": skill.id,
            "reason": NOT_DOWNLOADED,
            "download": False,
            "pick": False,
            "unknown": False,
        }
    ]


def test_the_demo_makes_a_kit_file_with_its_public_skill(demo, no_network_or_install):
    inventory = demo_build(demo.home)()
    atlas = next(p for p in inventory.projects if p.path == str(demo.home / "work/atlas"))
    view = effective_view(inventory, "cursor", atlas.path)
    skill = {i.name: i.id for i in view.items + view.off if i.kind is ItemKind.SKILL}
    assert demo.get("/api/changes").json() == []
    asked = {
        "project": atlas.id,
        "client": "cursor",
        "items": [skill["code-review"], skill["ui-polish"]],
    }
    made = demo.post("/api/kits/export", json=asked, headers=POST)
    assert made.status_code == 200, made.text
    kit = parse_kit(made.json()["kit"])
    assert kit.items == (KitSkill(*PUBLIC_SKILL),)
    assert [(e["item"], e["reason"]) for e in made.json()["excluded"]] == [
        (skill["ui-polish"], NO_REFERENCE)
    ]
    assert demo.get("/api/changes").json() == []


def test_a_real_change_in_the_demo_is_the_only_one_listed(demo):
    inventory = demo_build(demo.home)()
    docker = item_id(inventory, "codex", "docker-expert")
    body = {"action": "skill.remove", "targets": [{"item": docker}], "params": {}}
    change = demo.post("/api/changes/preview", json=body, headers=POST).json()
    done = demo.post(f"/api/changes/{change['id']}/apply", headers=POST).json()
    assert done["state"] == "verified", done
    assert [c["id"] for c in demo.get("/api/changes").json()] == [change["id"]]


def test_the_privacy_note_says_a_kit_holds_no_local_path():
    # A Kit names a skill's public folder, so "no path" alone would not be true.
    privacy = " ".join((Path(__file__).parents[2] / "PRIVACY.md").read_text().split())
    assert "commit and folder" in privacy
    assert "It holds no local path, address" in privacy


DOCS_SAMPLE = Path(__file__).parents[2] / "docs" / "kitden-kit.json"


def test_the_sample_kit_in_the_docs_is_a_real_export(sender, no_network_or_install):
    # docs/kitden-kit.json is what /api/kits/export makes on sandbox A for review, the team-tools
    # plugin and the reviews server: public fixture references only.
    # KITDEN_WRITE_SAMPLE=1 writes it.
    item = ids(sender.home)
    chosen = {item["plugin"]: sender.rows["plugin"], item["server"]: sender.rows["server"]}
    made = export(sender, [item["review"], item["plugin"], item["server"]], chosen)
    assert made.status_code == 200, made.text
    kit = made.json()["kit"]
    if os.environ.get("KITDEN_WRITE_SAMPLE") == "1":
        DOCS_SAMPLE.write_text(kit)
    assert DOCS_SAMPLE.read_text() == kit
    assert parse_kit(kit).items
    for marker in (MARK, PRIVATE_REPO, PRIVATE_SKILL, str(sender.home), "/Users/"):
        assert marker not in kit


# --- Resolve: check the selected rows' public sources -----------------------------------------

OLD = "c" * 40  # a commit GitHub does not have (any more)
FMT = "---\nname: fmt\ndescription: Format code.\n---\nRun fmt.\n"
KIT_FILES = {
    "skills/tidy/SKILL.md": TIDY,
    "skills/tidy/notes.md": "More.\n",
    "skills/fmt/SKILL.md": FMT,
    "skills/wrong/SKILL.md": "---\nname: not-wrong\n---\nWrong name.\n",
    "skills/outside/SKILL.md": "---\nname: outside\n---\nSee ../shared/rules.md first.\n",
}
# The branch moved on: only a newer commit has this folder.
MOVED = {"skills/moved/SKILL.md": "---\nname: moved\n---\nNewer.\n"}
TIDY_REVIEW = {
    "repo": KIT_REPO,
    "commit": SHA,
    "path": "skills/tidy",
    "description": "Tidy files.",
    "content": TIDY,
    "content_cut": False,
    "files": [{"path": "SKILL.md", "script": False}, {"path": "notes.md", "script": False}],
    "readers": ["codex", "cursor"],
    "readers_known": True,
}
NOT_A_SKILL = "Choose a skill."
ROWS_WORDS = "Choose 1 to 50 different rows."


def skill_row(name: str, commit: str = SHA, path: str | None = None) -> KitSkill:
    return KitSkill(name, KIT_REPO, commit, path or f"skills/{name}")


def kit_text(*rows) -> str:
    return export_kit(rows)


def ordinal(text: str, name: str) -> int:
    for n, item in enumerate(parse_kit(text).items, 1):
        if getattr(item, "name", getattr(item, "registry", None)) == name:
            return n
    raise AssertionError(name)


def make_kit_home(tmp_path: Path, monkeypatch) -> SimpleNamespace:
    """Claude Code, Codex and Cursor, the trusted project work/api, and GitHub at fixed commits
    (test_discovery's table): every address asked for is in `seen`."""
    home = make_home(tmp_path, "claude_code/2.1.283", "codex/0.159.2", "cursor/3.21.16")
    write_cursor_fixture_state(home)
    seen = kit_github(monkeypatch, KIT_FILES, also={NEWER: MOVED})
    return SimpleNamespace(home=home, project=home / "work/api", seen=seen)


@pytest.fixture
def kit_home(tmp_path, monkeypatch):
    return make_kit_home(tmp_path, monkeypatch)


def resolve(page, text, rows, client="codex", project=None):
    body = {
        "project": project_id(page.home, page.project) if project is None else project,
        "client": client,
        "text": text,
        "rows": rows,
    }
    return page.post("/api/kits/resolve", json=body, headers=POST)


def outside_kitden(home: Path) -> dict:
    """The home tree but Kitden's own folder and the folders made to hold it (`.local/share`
    on Linux): every folder, every link as a link (never followed), and every file with its size
    and time."""
    own = data_dir(home)
    tree: dict[str, tuple] = {}
    for p in sorted(home.rglob("*")):
        if p.is_relative_to(own) or own.is_relative_to(p):
            continue
        if p.is_symlink():
            tree[str(p)] = ("link", os.readlink(p))
        elif p.is_dir():
            tree[str(p)] = ("folder",)
        else:
            tree[str(p)] = ("file", p.lstat().st_size, p.lstat().st_mtime_ns)
    return tree


@contextmanager
def kit_page(kit):
    with page_for(kit.home) as page:
        page.home, page.project = kit.home, kit.project
        yield page


def test_resolve_checks_only_the_selected_missing_skills(kit_home, caplog):
    caplog.set_level(logging.DEBUG)
    text = kit_text(skill_row("tidy"), skill_row("fmt"), KitPlugin("team-tools", KIT_REPO))
    before = outside_kitden(kit_home.home)
    with kit_page(kit_home) as page:
        made = resolve(page, text, [ordinal(text, "tidy")])
    assert made.status_code == 200, made.text
    (row,) = made.json()["rows"]
    assert re.fullmatch(r"kit-[0-9a-f]{24}", row.pop("id"))
    target = str(kit_home.project / ".agents/skills/tidy")
    assert row == {
        "ordinal": ordinal(text, "tidy"),
        "name": "tidy",
        **TIDY_REVIEW,
        "target": target,
    }
    # Only the selected row's folder, at its commit; nothing for fmt, no branch, no default.
    assert kit_home.seen and all(SHA in url for url in kit_home.seen)
    assert not any("fmt" in url for url in kit_home.seen)
    # Nothing outside Kitden's own folder changed; the Kit itself is not kept or logged.
    assert outside_kitden(kit_home.home) == before
    assert text not in caplog.text and "team-tools" not in caplog.text


@pytest.mark.parametrize(
    ("row", "reason"),
    [
        (KitPlugin("team-tools", KIT_REPO), NOT_A_SKILL),
        (KitServer("org.example/reviews"), NOT_A_SKILL),
        (skill_row("pixel-art"), KIT_STATUS["off"]),  # Codex has it turned off
        (skill_row("docker-expert"), KIT_STATUS["copies"]),
        (skill_row("api-style"), KIT_STATUS["unsure"]),  # other files, from nowhere known
    ],
)
def test_a_row_that_is_not_a_missing_skill_is_refused_and_never_fetched(kit_home, row, reason):
    text = kit_text(row, skill_row("tidy"))
    name = getattr(row, "name", getattr(row, "registry", None))
    with kit_page(kit_home) as page:
        made = resolve(page, text, [ordinal(text, name)])
    assert made.status_code == 200, made.text
    assert made.json()["rows"] == [{"ordinal": ordinal(text, name), "name": name, "reason": reason}]
    assert kit_home.seen == []


def test_a_skill_from_another_source_is_refused(tmp_path, monkeypatch):
    home, project = make_sandbox_b(tmp_path, monkeypatch)  # review added from the catalog
    monkeypatch.setattr(discovery, "read_json", REAL_READ_JSON)
    seen = kit_github(monkeypatch, {"skills/review/SKILL.md": "---\nname: review\n---\n"})
    text = kit_text(skill_row("review"))
    with page_for(home) as page:
        page.home, page.project = home, project
        made = resolve(page, text, [1])
    assert made.json()["rows"] == [{"ordinal": 1, "name": "review", "reason": KIT_STATUS["source"]}]
    assert seen == []


@pytest.mark.parametrize("kind", ["file", "folder", "dangling link"])
def test_a_taken_target_path_is_refused(kit_home, kind):
    taken = kit_home.project / ".agents/skills/fmt"
    if kind == "file":
        taken.write_text("not a skill")
    elif kind == "folder":
        taken.mkdir()
    else:
        taken.symlink_to(kit_home.home / "nowhere")
    text = kit_text(skill_row("fmt"))
    with kit_page(kit_home) as page:
        made = resolve(page, text, [1])
    assert made.json()["rows"] == [{"ordinal": 1, "name": "fmt", "reason": TARGET_TAKEN}]
    assert kit_home.seen == []


def test_a_same_name_skill_another_reader_loads_is_refused(kit_home):
    write_skill(kit_home.home / ".cursor/skills/fmt", {"SKILL.md": "---\nname: fmt\n---\nMine.\n"})
    text = kit_text(skill_row("fmt"))
    with kit_page(kit_home) as page:
        made = resolve(page, text, [1])
    assert made.json()["rows"] == [{"ordinal": 1, "name": "fmt", "reason": NAME_TAKEN}]


def test_a_same_name_skill_codex_reads_above_the_project_is_refused(kit_home):
    root = kit_home.project.parent  # the repository the project sits in
    (root / ".git").mkdir()
    write_skill(root / ".agents/skills/fmt", {"SKILL.md": "---\nname: fmt\n---\nMine.\n"})
    text = kit_text(skill_row("fmt"))
    with kit_page(kit_home) as page:
        made = resolve(page, text, [1])
    assert made.json()["rows"] == [{"ordinal": 1, "name": "fmt", "reason": NAME_TAKEN}]
    assert kit_home.seen == []


def test_unknown_readers_are_refused(kit_home):
    set_client(kit_home.home, "cursor", on=False)
    text = kit_text(skill_row("fmt"))
    with kit_page(kit_home) as page:
        made = resolve(page, text, [1])
    assert made.json()["rows"] == [{"ordinal": 1, "name": "fmt", "reason": READERS_UNKNOWN}]
    assert kit_home.seen == []


def test_an_untrusted_codex_project_gets_codexs_own_refusal(kit_home):
    kit_home.project = kit_home.home / "work/untrusted"
    text = kit_text(skill_row("fmt"))
    with kit_page(kit_home) as page:
        made = resolve(page, text, [1])
    refusal = "Codex does not trust untrusted yet, so it would not load the skill there."
    assert made.json()["rows"] == [{"ordinal": 1, "name": "fmt", "reason": refusal}]
    assert kit_home.seen == []


@pytest.mark.parametrize(
    ("row", "reason"),
    [
        (skill_row("pinned", commit=OLD), KIT_UNAVAILABLE),  # no such revision
        (skill_row("moved", commit=OLD), KIT_UNAVAILABLE),  # the branch moved on
        (skill_row("wrong"), KIT_NAME),
        (skill_row("outside"), KIT_OUTSIDE),
    ],
)
def test_a_source_that_fails_its_check_gets_its_fixed_reason(kit_home, row, reason):
    text = kit_text(row)
    with kit_page(kit_home) as page:
        made = resolve(page, text, [1])
    assert made.json()["rows"] == [{"ordinal": 1, "name": row.name, "reason": reason}]
    # The pinned commit only: never the newer one or the default branch.
    assert kit_home.seen and not any(NEWER in u or "/commits/" in u for u in kit_home.seen)


def test_a_changed_copy_is_refused(kit_home):
    text = kit_text(skill_row("tidy"))
    with kit_page(kit_home) as page:
        first = resolve(page, text, [1]).json()["rows"][0]
        assert "id" in first
        cache = Discovery(kit_home.home).cached(KIT_REPO, SHA, "skills/tidy")
        assert cache is not None
        (cache / "notes.md").write_text("Changed.\n")
        made = resolve(page, text, [1])
    assert made.json()["rows"] == [{"ordinal": 1, "name": "tidy", "reason": KIT_CHANGED}]


def test_a_project_that_is_gone_is_refused(kit_home):
    shutil.rmtree(kit_home.project)
    text = kit_text(skill_row("tidy"))
    with kit_page(kit_home) as page:
        made = resolve(page, text, [1])
    assert (made.status_code, made.json()) == (
        409,
        {"detail": "This project is no longer on this computer."},
    )
    assert kit_home.seen == []


@pytest.mark.parametrize(
    "rows", [None, [], [1, 1], [0], [3], [-1], [True], ["1"], [1.0], list(range(1, 52)), 1]
)
def test_rows_must_be_distinct_row_numbers_of_the_kit(kit_home, rows):
    text = kit_text(skill_row("tidy"), skill_row("fmt"))
    with kit_page(kit_home) as page:
        body = {"project": project_id(kit_home.home, kit_home.project), "client": "codex"}
        made = page.post(
            "/api/kits/resolve", json={**body, "text": text, "rows": rows}, headers=POST
        )
    assert (made.status_code, made.json()) == (400, {"detail": ROWS_WORDS})
    assert kit_home.seen == []


def test_resolve_takes_nothing_but_the_kit_the_rows_and_the_place(kit_home):
    text = kit_text(skill_row("tidy"))
    with kit_page(kit_home) as page:
        project = project_id(kit_home.home, kit_home.project)
        body = {"project": project, "client": "codex", "text": text, "rows": [1]}
        for extra in ("target", "command", "url", "discovery", "steps", "change", "path"):
            made = page.post("/api/kits/resolve", json={**body, extra: "x"}, headers=POST)
            assert (made.status_code, made.json()) == (400, {"detail": "The request is not valid."})
        assert page.post("/api/kits/resolve", json={**body, "text": 7}, headers=POST).json() == {
            "detail": "Choose a Kit file."
        }
        made = page.post("/api/kits/resolve", json={**body, "text": "{}"}, headers=POST)
        assert made.status_code == 422 and "{}" not in made.text
    assert kit_home.seen == []


def test_a_failing_row_is_answered_beside_a_passing_one(kit_home):
    text = kit_text(skill_row("tidy"), skill_row("wrong"), KitPlugin("team-tools", KIT_REPO))
    asked = [ordinal(text, "team-tools"), ordinal(text, "tidy"), ordinal(text, "wrong")]
    with kit_page(kit_home) as page:
        rows = resolve(page, text, asked).json()["rows"]
    assert [r["ordinal"] for r in rows] == asked
    assert [r.get("reason") for r in rows] == [NOT_A_SKILL, None, KIT_NAME]
    assert ["id" in r for r in rows] == [False, True, False]


def test_asking_twice_is_safe(kit_home):
    text = kit_text(skill_row("tidy"), skill_row("fmt"))
    with kit_page(kit_home) as page:
        first = resolve(page, text, [1, 2]).json()["rows"]
        fetched = list(kit_home.seen)
        again = resolve(page, text, [2, 1]).json()["rows"]
    # The same records again, under the same ids.
    assert [r["id"] for r in again] == [r["id"] for r in reversed(first)]
    assert kit_home.seen == fetched  # the second time reads the cache only
    root = Discovery(kit_home.home).root
    assert not (root / "skills").exists()  # resolve prepares nothing to install
    assert not [p for p in (root / "cache").iterdir() if p.name.startswith("tmp")]


def test_two_rows_with_one_source_are_one_fetch(kit_home):
    text = kit_text(skill_row("tidy"), skill_row("tidy-too", path="skills/tidy"))
    with kit_page(kit_home) as page:
        rows = resolve(page, text, [1, 2]).json()["rows"]
    assert [r.get("reason") for r in rows] == [None, KIT_NAME]
    tree = f"https://api.github.com/repos/{KIT_REPO}/git/trees/{SHA}?recursive=1"
    assert kit_home.seen.count(tree) == 1


def test_the_demo_resolves_nothing_online(demo, monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("nothing leaves the demo")

    monkeypatch.setattr(discovery, "download", refuse)
    monkeypatch.setattr(discovery, "read_json", refuse)
    inventory = demo_build(demo.home)()
    project = next(p for p in inventory.projects if p.exists)
    text = kit_text(KitSkill("zq-not-in-the-demo", KIT_REPO, SHA, "skills/x"))
    body = {"project": project.id, "client": "claude_code", "text": text, "rows": [1]}
    made = demo.post("/api/kits/resolve", json=body, headers=POST)
    assert made.status_code == 200, made.text
    (row,) = made.json()["rows"]
    assert "id" not in row and row["reason"]  # the sample's place is not all readable
    # Even where every local check passes, the demo checks no source online.
    real = local_scope

    def readable(*args):
        scope = real(*args)
        return dataclasses.replace(
            scope, complete=True, taken=frozenset(), readers_known=True, refusal=None
        )

    monkeypatch.setattr("kitden.web.app.local_scope", readable)
    made = demo.post("/api/kits/resolve", json=body, headers=POST)
    assert made.json()["rows"] == [
        {"ordinal": 1, "name": "zq-not-in-the-demo", "reason": KIT_OFFLINE}
    ]


@pytest.mark.parametrize(("extra", "cut"), [(-1, False), (0, False), (1, True)])
def test_a_long_skill_md_is_cut_and_says_so(tmp_path, monkeypatch, extra, cut):
    head = "---\nname: long\ndescription: Long.\n---\n"
    text = head + "x" * (20000 - len(head) + extra)
    assert len(text) == 20000 + extra
    kit = make_kit_home(tmp_path, monkeypatch)
    kit_github(monkeypatch, {"skills/long/SKILL.md": text})
    with kit_page(kit) as page:
        (row,) = resolve(page, kit_text(skill_row("long")), [1]).json()["rows"]
    assert row["content"] == text[:20000]
    assert row["content_cut"] is cut


# --- An export and the scans --------------------------------------------------------------------


@contextmanager
def scanned_page(tmp_path, monkeypatch):
    """Sandbox A's page whose scans run `page.scan[0]` when a test sets it."""
    home, project, _ = make_sandbox_a(tmp_path / "a", monkeypatch)
    scan: list = [lambda: build_inventory(home)]
    with page_for(home, lambda **options: scan[0]()) as page:
        page.home, page.project, page.scan = home, project, scan
        page.good = scan[0]
        yield page


def test_an_export_made_while_a_rescan_runs_says_so(tmp_path, monkeypatch):
    with scanned_page(tmp_path, monkeypatch) as page:
        items = [ids(page.home)["review"]]
        private = [ids(page.home)["private"]]
        state = page.app_.state.inventory
        began, go = threading.Event(), threading.Event()

        def slow():
            began.set()
            go.wait(20)
            return page.good()

        page.scan[0] = slow
        with ThreadPoolExecutor(1) as pool:
            rescan = pool.submit(page.post, "/api/rescan", headers=POST)
            try:
                assert began.wait(10)
                during, none = export(page, items), export(page, private)
            finally:
                go.set()
            assert rescan.result(20).status_code == 200
        assert (during.status_code, none.status_code) == (200, 422)
        for answer in (during.json(), none.json()):
            assert answer["rescanning"] is True
            assert "scan_failed" not in answer
        assert not state.rescanning
        assert set(export(page, items).json()) == EXPORTED


def test_an_export_says_a_scan_that_ended_while_it_was_made(tmp_path, monkeypatch):
    """Its items are of the setup before that scan."""
    with scanned_page(tmp_path, monkeypatch) as page:
        items = [ids(page.home)["review"]]
        real, scans = app_module.share_candidates, []

        def scanned(*args, **options):
            if not scans:
                scans.append(1)
                page.portal.call(page.app_.state.inventory.rescan)
            return real(*args, **options)

        monkeypatch.setattr(app_module, "share_candidates", scanned)
        assert export(page, items).json()["rescanning"] is True
        assert set(export(page, items).json()) == EXPORTED


def test_an_export_after_a_failed_scan_says_so_until_one_ends_well(tmp_path, monkeypatch, capsys):
    with scanned_page(tmp_path, monkeypatch) as page:
        items = [ids(page.home)["review"]]

        def broken():
            raise KeyError("skills")

        page.scan[0] = broken
        said = page.post("/api/rescan", headers=POST)
        assert said.status_code == 500
        assert said.json()["failed_at"] == page.app_.state.inventory.failed_at
        assert "The scan failed (KeyError): 'skills'\n" in capsys.readouterr().err
        for asked in (items, [ids(page.home)["private"]]):
            answer = export(page, asked).json()
            assert answer["scan_failed"] is True
            assert "rescanning" not in answer
        page.scan[0] = page.good
        assert page.post("/api/rescan", headers=POST).status_code == 200
        assert set(export(page, items).json()) == EXPORTED


# --- A comparison, a check and the scans --------------------------------------------------------


@contextmanager
def held_scan(page):
    """A good rescan that runs until the block ends."""
    began, go = threading.Event(), threading.Event()

    def slow():
        began.set()
        go.wait(20)
        return page.good()

    page.scan[0] = slow
    with ThreadPoolExecutor(1) as pool:
        rescan = pool.submit(page.post, "/api/rescan", headers=POST)
        try:
            assert began.wait(10)
            yield
        finally:
            go.set()
            page.scan[0] = page.good
        assert rescan.result(20).status_code == 200


@contextmanager
def checked_page(tmp_path, monkeypatch):
    """scanned_page with the Kit's repository on GitHub: `page.seen` is every address asked."""
    with scanned_page(tmp_path, monkeypatch) as page:
        monkeypatch.setattr(discovery, "read_json", REAL_READ_JSON)
        page.seen = kit_github(monkeypatch, KIT_FILES)
        yield page


def check(page, text, rows, project=None):
    return resolve(page, text, rows, client="claude_code", project=project)


def test_a_comparison_made_while_a_rescan_runs_says_so(tmp_path, monkeypatch):
    text = kit_text(skill_row("tidy"))
    with scanned_page(tmp_path, monkeypatch) as page:
        with held_scan(page):
            during = compare(page, text, "claude_code").json()
        after = compare(page, text, "claude_code").json()
        assert set(during) == {"rows", "rescanning"}
        assert during["rescanning"] is True
        assert set(after) == {"rows"}
        assert during["rows"] == after["rows"] and after["rows"]


def test_a_comparison_says_a_scan_that_ended_while_it_was_made(tmp_path, monkeypatch):
    text = kit_text(skill_row("tidy"))
    with scanned_page(tmp_path, monkeypatch) as page:
        real, given = app_module.local_scope, []

        def scanned(inventory, *args):
            given.append(inventory)
            if len(given) == 1:
                page.portal.call(page.app_.state.inventory.rescan)
            return real(inventory, *args)

        monkeypatch.setattr(app_module, "local_scope", scanned)
        made = compare(page, text, "claude_code").json()
        assert set(made) == {"rows", "rescanning"}
        assert made["rescanning"] is True and made["rows"]
        assert set(compare(page, text, "claude_code").json()) == {"rows"}


def test_a_check_while_a_rescan_runs_looks_nothing_up(tmp_path, monkeypatch):
    text = kit_text(skill_row("tidy"))
    with checked_page(tmp_path, monkeypatch) as page:
        with held_scan(page):
            made = check(page, text, [1])
        assert (made.status_code, made.json()) == (200, {"rows": [], "rescanning": True})
        real = app_module.read_kit_document

        # The rescan starts while the file is parsed, and still runs at the answer.
        with ExitStack() as scans:

            def crossed(given):
                scans.enter_context(held_scan(page))
                return real(given)

            monkeypatch.setattr(app_module, "read_kit_document", crossed)
            made = check(page, text, [1])
        assert (made.status_code, made.json()) == (200, {"rows": [], "rescanning": True})

        # It starts and ends while the file is parsed.
        def passed(given):
            page.portal.call(page.app_.state.inventory.rescan)
            return real(given)

        monkeypatch.setattr(app_module, "read_kit_document", passed)
        made = check(page, text, [1])
        assert (made.status_code, made.json()) == (200, {"rows": [], "rescanning": True})
        assert page.seen == []


def test_a_check_of_an_unknown_place_during_a_scan_is_still_404(tmp_path, monkeypatch):
    with checked_page(tmp_path, monkeypatch) as page, held_scan(page):
        made = check(page, kit_text(skill_row("tidy")), [1], project="0" * 16)
        assert (made.status_code, made.json()) == (404, {"detail": "Unknown project."})


def test_a_check_of_an_invalid_kit_during_a_scan_is_still_422(tmp_path, monkeypatch):
    text = kit_text(skill_row("tidy"))
    with checked_page(tmp_path, monkeypatch) as page:
        today = check(page, "{}", [1])
        with held_scan(page):
            made = check(page, "{}", [1])
            past = check(page, text, [2])
        assert (made.status_code, set(made.json())) == (422, {"detail"})
        assert made.json() == today.json()
        assert (past.status_code, past.json()) == (400, {"detail": ROWS_WORDS})


def test_a_check_after_a_failed_scan_looks_nothing_up_until_one_ends_well(tmp_path, monkeypatch):
    text = kit_text(skill_row("tidy"))
    with checked_page(tmp_path, monkeypatch) as page:

        def broken():
            raise KeyError("skills")

        page.scan[0] = broken
        assert page.post("/api/rescan", headers=POST).status_code == 500
        assert check(page, text, [1]).json() == {"rows": [], "scan_failed": True}
        assert set(compare(page, text, "claude_code").json()) == {"rows", "scan_failed"}
        with held_scan(page):
            retry = check(page, text, [1]).json()
        assert retry == {"rows": [], "rescanning": True, "scan_failed": True}
        assert page.seen == []
        made = check(page, text, [1]).json()
        assert set(made) == {"rows"}
        assert KIT_ID.fullmatch(made["rows"][0]["id"])


@pytest.mark.parametrize("ended", [True, False])
def test_a_check_says_a_scan_that_crossed_it(tmp_path, monkeypatch, ended):
    text = kit_text(skill_row("tidy"), skill_row("fmt"))
    with checked_page(tmp_path, monkeypatch) as page:
        real, asked = discovery.download, []
        with ExitStack() as scans:

            def crossed(url):
                asked.append(url)
                if len(asked) == 1 and ended:
                    page.portal.call(page.app_.state.inventory.rescan)
                elif len(asked) == 1:
                    scans.enter_context(held_scan(page))
                return real(url)

            monkeypatch.setattr(discovery, "download", crossed)
            made = check(page, text, [1, 2]).json()
        assert set(made) == {"rows", "rescanning"}
        assert made["rescanning"] is True
        assert [row["ordinal"] for row in made["rows"]] == [1, 2]
        assert all(KIT_ID.fullmatch(row["id"]) for row in made["rows"])


# --- A Kit with files ---------------------------------------------------------------------------


def export_files(page, items, **fields):
    body = {"project": project_id(page.home, page.project), "client": "claude_code", "items": items}
    return page.post("/api/kits/export", json={**body, **fields}, headers=POST)


def test_export_with_files_gives_a_package(sender, no_network_or_install):
    item = ids(sender.home)
    made = export_files(
        sender, [item["review"], item["private"]], with_files=True, name="Code review"
    )
    assert made.status_code == 200, made.text
    body = made.json()
    assert set(body) == EXPORTED
    assert body["kept"] == []
    assert body["shared"] == [{"item": item["review"], "label": None, "at": 1}]
    doc = read_kit_document(body["kit"])
    assert doc.name == "Code review"
    assert doc.kit is not None and [i.name for i in doc.kit.items] == ["review"]
    text = (sender.home / ".claude/skills" / PRIVATE_SKILL / "SKILL.md").read_text()
    assert body["packed"] == [
        {
            "item": item["private"],
            "files": [{"path": "SKILL.md", "size": len(text.encode()), "text": text}],
            "at": 2,
        }
    ]
    assert body["packed"][0]["files"][0]["text"] == text
    assert body["package"] is True
    assert body["excluded"] == []


def test_export_without_files_is_byte_for_byte_today(sender):
    item = ids(sender.home)
    chosen = [item["review"], item["private"]]
    today = export_files(sender, chosen)
    off = export_files(sender, chosen, with_files=False)
    assert today.status_code == 200
    assert off.content == today.content
    body = today.json()
    assert set(body) == EXPORTED
    assert body["kit"] == export_kit([KitSkill("review", PUBLIC, COMMIT, "skills/review")])
    assert (body["packed"], body["package"]) == ([], False)
    # A Kit without files has no name in it, so a name changes nothing.
    for fields in ({"name": "Code review"}, {"with_files": False, "name": "Code review"}):
        assert export_files(sender, chosen, **fields).content == today.content


@pytest.mark.parametrize(
    "fields",
    [
        {"with_files": "yes"},
        {"with_files": 1},
        {"with_files": None},
        {"with_files": True, "name": 7},
        {"with_files": True, "name": "a\nb"},
        {"with_files": True, "name": "a" * 61},
        {"with_files": True, "name": "ghp_" + "c" * 36},
        {"name": 7},
        {"name": "a\nb"},
        {"with_files": False, "name": "ghp_" + "c" * 36},
        {"as_files": "yes"},
        {"as_files": None},
        {"as_files": [7]},
        {"as_files": ["0" * 16]},  # not one of the items
    ],
)
def test_with_files_and_name_are_checked(sender, fields):
    item = ids(sender.home)
    made = export_files(sender, [item["review"], item["private"]], **fields)
    assert (made.status_code, made.json()) == (400, {"detail": "The request is not valid."})


def test_as_files_packs_that_skill_alone(sender, no_network_or_install):
    item = ids(sender.home)
    picks = [item["review"], item["private"]]
    # With the switch alone review is a reference.
    body = export_files(sender, picks, with_files=True).json()
    assert [s["item"] for s in body["shared"]] == [item["review"]]
    body = export_files(sender, picks, as_files=[item["review"]]).json()
    assert [p["item"] for p in body["packed"]] == [item["review"]]
    assert body["shared"] == []
    # The other pick is as it was with the switch off.
    [left] = body["excluded"]
    assert (left["item"], left["unknown"]) == (item["private"], True)
    # A plugin named there goes as it did.
    plugin = [item["plugin"]]
    chosen = {item["plugin"]: sender.rows["plugin"]}
    today = export_files(sender, plugin, chosen=chosen)
    assert [s["item"] for s in today.json()["shared"]] == plugin
    assert export_files(sender, plugin, chosen=chosen, as_files=plugin).content == today.content


def test_as_files_says_why_a_skill_cannot_travel(tmp_path, monkeypatch):
    files = {"SKILL.md": "---\nname: tool\n---\nHi.\n", "run.sh": "echo hi\n"}
    with page_with(tmp_path, monkeypatch, {"tool": files}) as page:
        tool = skill_id(page, "tool")
        base = package_text(packed("travel", TRAVEL))
        body = export_files(page, [tool], as_files=[tool], base=base, keep=[1]).json()
        assert [(e["item"], e["reason"], e["pick"]) for e in body["excluded"]] == [
            (tool, "Has a file that cannot travel", False)
        ]
        assert rows_of(read_kit_document(body["kit"])) == rows_of(read_kit_document(base))


def test_export_leaves_out_a_skill_with_a_secret_field(tmp_path, monkeypatch):
    home, project, _ = make_sandbox_a(tmp_path / "a", monkeypatch)
    write_skill(
        home / ".claude/skills/keys",
        {
            "SKILL.md": "---\nname: keys\n---\nHi.\n",
            "config.json": '{"version": 1, "apiKey": "sample1234"}',
        },
    )
    with page_for(home) as page:
        page.home, page.project = home, project
        item = ids(home)
        keys = item_id(build_inventory(home), "claude_code", "keys")
        made = export_files(page, [item["review"], item["private"], keys], with_files=True)
    assert made.status_code == 200, made.text
    body = made.json()
    assert {
        "item": keys,
        "reason": kit_sources.FILES_SECRET,
        "download": False,
        "pick": False,
        "unknown": False,
    } in (body["excluded"])
    assert [p["item"] for p in body["packed"]] == [item["private"]]
    assert "sample1234" not in body["kit"] + json.dumps(body["packed"])


@pytest.mark.parametrize(
    ("path", "text"),
    [
        ("config.yaml", "api_key: sample1234==\n"),
        ("config.yaml", 'api_key: "sample1234="\n'),
        ("notes.md", "Authorization: Basic sample1234==\n"),
        (".env.txt", "API_KEY=sample1234== LOG_LEVEL=info\n"),
    ],
)
def test_a_mixed_export_leaves_a_padded_secret_out(tmp_path, monkeypatch, path, text):
    home, project, _ = make_sandbox_a(tmp_path / "a", monkeypatch)
    write_skill(
        home / ".claude/skills/keys", {"SKILL.md": "---\nname: keys\n---\nHi.\n", path: text}
    )
    with page_for(home) as page:
        page.home, page.project = home, project
        item = ids(home)
        keys = item_id(build_inventory(home), "claude_code", "keys")
        made = export_files(page, [item["review"], item["private"], keys], with_files=True)
    assert made.status_code == 200, made.text
    body = made.json()
    assert {
        "item": keys,
        "reason": kit_sources.FILES_SECRET,
        "download": False,
        "pick": False,
        "unknown": False,
    } in (body["excluded"])
    assert [p["item"] for p in body["packed"]] == [item["private"]]
    assert "sample1234" not in body["kit"] + json.dumps(body["packed"])


def test_export_never_returns_an_exception_text(tmp_path, monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    home, project, _ = make_sandbox_a(tmp_path / "a", monkeypatch)
    write_skill(home / ".claude/skills/marked", {"SKILL.md": "Hi.\n", f"{MARK}.md": "Hi.\n"})
    real = kit_sources._read_file

    def refused(folder, path, limit):
        if MARK in path:
            raise CopyRefusedError(f"{folder}/{path} is a link; links are not copied")
        return real(folder, path, limit)

    monkeypatch.setattr(kit_sources, "_read_file", refused)
    with page_for(home) as page:
        page.home, page.project = home, project
        item = ids(home)
        marked = item_id(build_inventory(home), "claude_code", "marked")
        made = export_files(page, [item["review"], marked], with_files=True)
    assert made.status_code == 200, made.text
    assert made.json()["excluded"] == [
        {
            "item": marked,
            "reason": kit_sources.FILES_LINK,
            "download": False,
            "pick": False,
            "unknown": False,
        }
    ]
    assert made.json()["package"] is False
    assert MARK not in made.text + caplog.text


# --- A Kit with files: compared, checked and added on this computer only ----------------------

REVIEW_ROW = KitSkill("review", PUBLIC, COMMIT, "skills/review")
NOTES_MD = "---\nname: notes\ndescription: Notes.\n---\nUse notes.\n"
B_LINT = "---\nname: lint\n---\nMy own rules.\n"  # sandbox B's own lint, in work/api
NAMELESS = {"SKILL.md": "---\ndescription: Notes.\n---\nUse notes.\r\n", "docs/more.md": "More.\n"}


def packed(name: str, files: dict[str, str]) -> dict:
    rows = []
    for path, text in files.items():
        f = package_file(path, text)
        rows.append({"path": f.path, "size": f.size, "sha256": f.sha256, "text": f.text})
    return {"name": name, "files": rows}


def package_text(*skills: dict, kit=None, name: str | None = None) -> str:
    """A package with the skills in the order given (the reader keeps it)."""
    doc: dict = {"format": FORMAT, "version": 1}
    if name is not None:
        doc["name"] = name
    doc["kit"] = None if kit is None else json.loads(export_kit(kit))
    doc["skills"] = list(skills)
    text = json.dumps(doc, indent=2, ensure_ascii=False) + "\n"
    read_kit_document(text)  # a valid package
    return text


NOTES = packed("notes", {"SKILL.md": NOTES_MD, "docs/more.md": "More.\n"})
LINT = packed("lint", {"SKILL.md": "---\nname: lint\n---\nOther rules.\n"})
MIXED = package_text(NOTES, LINT, kit=[REVIEW_ROW], name="Code review")


def folder_bytes(*folders: Path) -> dict[str, object]:
    """Every entry under the folders: a file's bytes and mode, a folder, a link's target."""
    out: dict[str, object] = {}
    for folder in folders:
        for p in sorted(folder.rglob("*")) if folder.is_dir() else ():
            if p.is_symlink():
                out[str(p)] = ("link", os.readlink(p))
            elif p.is_dir():
                out[str(p)] = "folder"
            else:
                out[str(p)] = (p.read_bytes(), p.stat().st_mode & 0o777)
    return out


def client_bytes(page) -> dict[str, object]:
    home, project = page.home, page.project
    return folder_bytes(
        *(home / f for f in (".agents/skills", ".codex/skills", ".claude/skills")),
        *(project / f for f in (".agents/skills", ".claude/skills")),
    )


def cache_listing(home: Path) -> set[str]:
    skills = Discovery(home).root / "skills"
    return (
        {p.relative_to(skills).as_posix() for p in skills.rglob("*")} if skills.is_dir() else set()
    )


def kit_add(page, key, client="codex", project=None):
    project = project_id(page.home, page.project) if project is None else project
    params = {"discovery": key, "project": project}
    body = {"action": "skill.install", "targets": [{"client": client}], "params": params}
    return page.post("/api/changes/preview", json=body, headers=POST)


def run(page, change_id, verb):
    return page.post(f"/api/changes/{change_id}/{verb}", headers=POST)


def test_a_package_compares_file_skills_after_kit_rows(recipient):
    before = (client_bytes(recipient), cache_listing(recipient.home))
    body = compare(recipient, MIXED).json()
    rows = body["rows"]
    assert [(r["ordinal"], r["name"], r["key"]) for r in rows] == [
        (1, "review", "here"),
        (2, "notes", "missing"),
        (3, "lint", "yours"),
    ]
    assert (rows[2]["status"], rows[2]["reason"]) == ("Yours differs", KIT_REASON["yours"])
    assert (rows[1]["status"], rows[1]["reason"]) == (KIT_STATUS["missing"], KIT_REASON["missing"])
    assert rows[1]["has_files"] is True and rows[2]["has_files"] is True
    assert rows[1]["files"] == [
        {"path": "SKILL.md", "size": len(NOTES_MD.encode())},
        {"path": "docs/more.md", "size": 6},
    ]
    assert not {"repo", "commit", "path"} & set(rows[1])
    assert rows[0]["repo"] == PUBLIC and "has_files" not in rows[0]
    assert body["name"] == "Code review"
    # A plain Kit answers as before.
    plain_kit = compare(recipient, export_kit([REVIEW_ROW])).json()
    assert set(plain_kit) == {"rows"} and "has_files" not in plain_kit["rows"][0]
    assert (client_bytes(recipient), cache_listing(recipient.home)) == before


def test_compare_and_resolve_read_the_file_off_the_pages_loop(recipient, monkeypatch):
    on_loop = []
    real = app_module.read_kit_document

    def watched(text):
        try:
            asyncio.get_running_loop()
            on_loop.append(True)
        except RuntimeError:  # a worker thread runs no loop
            on_loop.append(False)
        return real(text)

    monkeypatch.setattr(app_module, "read_kit_document", watched)
    assert compare(recipient, MIXED).status_code == 200
    assert resolve(recipient, MIXED, [3]).status_code == 200
    assert on_loop == [False, False]


def test_file_details_come_from_the_checked_files_not_the_disk(recipient, monkeypatch):
    def no_disk(*args, **kwargs):
        raise OSError("the disk reader is not used here")

    monkeypatch.setattr(app_module, "read_skill", no_disk)
    (notes,) = resolve(recipient, MIXED, [2]).json()["rows"]
    assert "reason" not in notes
    assert notes["description"] == "Notes."
    assert notes["files"] == [
        {"path": "SKILL.md", "script": False},
        {"path": "docs/more.md", "script": False},
    ]
    assert [t["path"] for t in notes["texts"]] == ["SKILL.md", "docs/more.md"]


def test_the_same_files_say_same_files(recipient):
    (row,) = compare(recipient, package_text(packed("lint", {"SKILL.md": B_LINT}))).json()["rows"]
    assert (row["key"], row["status"], row["reason"]) == (
        "same",
        KIT_STATUS["same"],
        KIT_REASON["files-same"],
    )


def test_a_package_with_a_null_kit_compares(recipient):
    body = compare(recipient, package_text(NOTES)).json()
    assert set(body) == {"rows"}
    assert [(r["ordinal"], r["name"], r["key"]) for r in body["rows"]] == [(1, "notes", "missing")]


def test_resolve_writes_a_checked_copy_and_goes_nowhere(recipient, no_network_or_install):
    before = client_bytes(recipient)
    made = resolve(recipient, MIXED, [3, 2])
    assert made.status_code == 200, made.text
    lint, notes = made.json()["rows"]
    assert lint == {"ordinal": 3, "name": "lint", "reason": "Yours differs"}
    assert notes["ordinal"] == 2 and notes["name"] == "notes"
    assert KIT_ID.fullmatch(notes["id"])
    assert notes["has_files"] is True
    assert notes["texts"] == [
        {"path": "SKILL.md", "size": len(NOTES_MD.encode()), "text": NOTES_MD},
        {"path": "docs/more.md", "size": 6, "text": "More.\n"},
    ]
    assert (notes["description"], notes["content"]) == ("Notes.", NOTES_MD)
    assert notes["target"] == str(recipient.project / ".agents/skills/notes")
    assert not {"repo", "commit", "path", "runs", "reason"} & set(notes)
    folder = Discovery(recipient.home).root / "skills" / notes["id"] / "notes"
    assert (folder / "SKILL.md").read_bytes() == NOTES_MD.encode()
    assert client_bytes(recipient) == before
    shell = package_text(packed("shell", {"SKILL.md": "---\nname: shell\n---\nToday: !`ls`\n"}))
    (row,) = resolve(recipient, shell, [1]).json()["rows"]
    assert row["runs"] is True


def test_a_file_skill_adds_through_the_tray_and_undo_removes_it(recipient):
    skills = recipient.project / ".agents/skills"
    before = folder_bytes(skills)
    text = package_text(packed("notes", NAMELESS))
    (row,) = resolve(recipient, text, [1]).json()["rows"]
    change = kit_add(recipient, row["id"]).json()
    (step,) = change["steps"]
    assert step["path"] == str(skills / "notes")
    assert run(recipient, change["id"], "apply").json()["state"] == "verified"
    for path, body in NAMELESS.items():
        assert (skills / "notes" / path).read_bytes() == body.encode()
        assert (skills / "notes" / path).stat().st_mode & 0o777 == 0o644
    recipient.post("/api/rescan", headers=POST)
    found_here = {
        (i.client, i.name)
        for i in build_inventory(recipient.home).items
        if i.kind is ItemKind.SKILL and i.project == str(recipient.project)
    }
    assert ("codex", "notes") in found_here  # by its folder name: SKILL.md names none
    (row,) = compare(recipient, text).json()["rows"]
    assert row["key"] == "same"
    assert run(recipient, change["id"], "undo").json()["state"] == "undone"
    assert folder_bytes(skills) == before


def test_yours_differs_is_never_resolved_or_overwritten(recipient):
    lint = recipient.project / ".agents/skills/lint"
    before = folder_bytes(lint)
    assert resolve(recipient, MIXED, [3]).json()["rows"] == [
        {"ordinal": 3, "name": "lint", "reason": "Yours differs"}
    ]
    # Missing in another project: its record is that project's only.
    website = project_id(recipient.home, recipient.home / "work/website")
    (row,) = resolve(recipient, MIXED, [3], client="claude_code", project=website).json()["rows"]
    assert "id" in row, row
    made = kit_add(recipient, row["id"], client="claude_code")
    assert (made.status_code, made.json()) == (422, {"detail": KIT_AGAIN})
    assert folder_bytes(lint) == before


def add_cursor(home: Path) -> None:
    """Cursor appears on this computer after the preview: it reads .agents/skills too."""
    fixture = FIXTURES / "cursor/3.21.16/home"
    shutil.copytree(fixture, home, symlinks=True, dirs_exist_ok=True)
    for path in fixture.rglob("*"):
        copied = home / path.relative_to(fixture)
        if path.is_file() and not path.is_symlink() and "{HOME}" in path.read_text():
            copied.write_text(path.read_text().replace("{HOME}", str(home)))
    write_cursor_fixture_state(home)


def _append(page, folder: Path) -> None:
    with (folder / "SKILL.md").open("a") as f:
        f.write("More.\n")


def _mode(page, folder: Path) -> None:
    (folder / "SKILL.md").chmod(0o755)


def _target(page, folder: Path) -> None:
    (page.project / ".agents/skills/notes").mkdir()


def _link(page, folder: Path) -> None:
    skills = page.project / ".agents/skills"
    moved = page.home / "moved-skills"
    skills.rename(moved)
    skills.symlink_to(moved)


def _reader(page, folder: Path) -> None:
    add_cursor(page.home)


APPLY_CASES = {
    "append": (_append, KIT_AGAIN),
    "mode": (_mode, KIT_AGAIN),
    "target": (_target, TARGET_TAKEN),
    "link": (_link, TARGET_UNKNOWN),
    "reader": (_reader, KIT_READERS),
}


@pytest.mark.parametrize("case", [*APPLY_CASES, "undo"])
def test_apply_keeps_todays_checks_for_file_skills(recipient, case):
    text = package_text(packed("notes", NAMELESS))
    (row,) = resolve(recipient, text, [1]).json()["rows"]
    change = kit_add(recipient, row["id"]).json()
    added = recipient.project / ".agents/skills/notes"
    if case == "undo":
        assert run(recipient, change["id"], "apply").json()["state"] == "verified"
        (added / "SKILL.md").write_text("My own words.\n")
        assert run(recipient, change["id"], "undo").json()["state"] == "undo_blocked"
        assert (added / "SKILL.md").read_text() == "My own words.\n"
        return
    change_it, says = APPLY_CASES[case]
    change_it(recipient, Discovery(recipient.home).root / "skills" / row["id"] / "notes")
    before = client_bytes(recipient)
    made = run(recipient, change["id"], "apply")
    assert (made.status_code, made.json()) == (409, {"detail": says})
    assert client_bytes(recipient) == before
    assert not (added / "SKILL.md").exists()


def test_a_hostile_package_writes_nothing(recipient):
    before = (client_bytes(recipient), cache_listing(recipient.home))
    bad = packed("bad", {"SKILL.md": "---\nname: bad\n---\n"})
    bad["files"][0]["sha256"] = "0" * 64
    one_bad_part = json.dumps({"format": FORMAT, "version": 1, "kit": None, "skills": [NOTES, bad]})
    for raw, says in [*HOSTILE, (one_bad_part, "Skill 2, file 1: sha256 does not match the text.")]:
        made = compare(recipient, raw)
        assert (made.status_code, made.json()) == (422, {"detail": says})
        made = resolve(recipient, raw, [1])
        assert (made.status_code, made.json()) == (422, {"detail": says})
    assert (client_bytes(recipient), cache_listing(recipient.home)) == before


def test_the_demo_writes_no_file_skill(demo):
    inventory = demo_build(demo.home)()
    project = next(p for p in inventory.projects if p.exists)
    before = cache_listing(demo.home)
    real = local_scope

    def readable(*args):  # every local check passes
        scope = real(*args)
        return dataclasses.replace(
            scope, complete=True, taken=frozenset(), readers_known=True, refusal=None
        )

    body = {"project": project.id, "client": "claude_code", "text": package_text(NOTES)}
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("kitden.web.app.local_scope", readable)
        made = demo.post("/api/kits/resolve", json={**body, "rows": [1]}, headers=POST)
    assert made.status_code == 200, made.text
    assert made.json()["rows"] == [{"ordinal": 1, "name": "notes", "reason": NOT_IN_DEMO}]
    assert cache_listing(demo.home) == before


def test_the_kit_body_leaves_room_for_a_2_mib_package(recipient):
    assert KIT_BODY == 2 * PACKAGE_MAX_BYTES + 4096
    # The worst case: every character of the file takes two bytes in the request.
    empty = package_text(packed("notes", {"SKILL.md": NOTES_MD, "big.txt": ""}))
    count = (PACKAGE_MAX_BYTES - len(empty.encode()) - 16) // 2  # the size grows by digits
    text = package_text(packed("notes", {"SKILL.md": NOTES_MD, "big.txt": "\\" * count}))
    assert len(text.encode()) <= PACKAGE_MAX_BYTES
    body = {"project": project_id(recipient.home, recipient.project), "client": "codex"}
    raw = json.dumps({**body, "text": text}).encode()
    assert len(raw) > 2 * PACKAGE_MAX_BYTES - 1024
    made = recipient.post(
        "/api/kits/compare", content=raw, headers={**POST, "Content-Type": "application/json"}
    )
    assert made.status_code == 200, made.text[:200]
    assert [r["key"] for r in made.json()["rows"]] == ["missing"]


def test_rows_answer_gives_fields_files_and_what_blocks():
    skill = KitSkill("review", "demo-owner/x", "a" * 40, "skills/review")
    plugin = KitPlugin("tools", "demo-owner/team-tools")
    kit = [skill, plugin, KitServer("io.github.example/files")]
    token_md = NOTES_MD.replace("notes", "tokens") + "ghp_" + "b" * 36 + "\n"
    text = package_text(
        packed("notes", {"SKILL.md": NOTES_MD, "more.md": "é\n"}),
        packed("tokens", {"SKILL.md": token_md}),
        kit=kit,
    )
    assert rows_answer(read_kit_document(text)) == [
        {
            "row": 1,
            "kind": "skill",
            "name": "review",
            "fields": {
                "name": "review",
                "repo": "demo-owner/x",
                "commit": "a" * 40,
                "path": "skills/review",
            },
        },
        {
            "row": 2,
            "kind": "plugin",
            "name": "tools",
            "fields": {"name": "tools", "repo": "demo-owner/team-tools"},
        },
        {
            "row": 3,
            "kind": "mcp",
            "name": "io.github.example/files",
            "fields": {"registry": "io.github.example/files"},
        },
        {
            "row": 4,
            "kind": "skill",
            "name": "notes",
            "files": [
                {"path": "SKILL.md", "size": len(NOTES_MD.encode()), "text": NOTES_MD},
                {"path": "more.md", "size": 3, "text": "é\n"},
            ],
        },
        {
            "row": 5,
            "kind": "skill",
            "name": "tokens",
            "files": [{"path": "SKILL.md", "size": len(token_md.encode()), "text": token_md}],
            "blocked": "May hold a secret",
        },
    ]


# --- Export keeps the rows of an earlier text -------------------------------------------------

AWAY = KitSkill("away", "demo-owner/away", "a" * 40, "skills/away")
ZETA = KitSkill("zeta", "demo-owner/away", "a" * 40, "skills/zeta")
AWAY_TOOLS = KitPlugin("away-tools", "demo-owner/away")
AWAY_SERVER = KitServer("org.example/away")
# Line ends, letters and a last line that a careless copy would change.
TRAVEL = {
    "SKILL.md": "---\nname: travel\n---\r\nPack \u00e9, \u2028 and \\ too.\r\n",
    "docs/more.md": "No last line end",
}


@contextmanager
def page_with(tmp_path, monkeypatch, skills: dict[str, dict[str, str]]):
    """Sandbox A with these own skills too, by folder name."""
    home, project, rows = make_sandbox_a(tmp_path / "a", monkeypatch)
    for name, files in skills.items():
        write_skill(home / ".claude/skills" / name, files)
    with page_for(home) as page:
        page.home, page.project, page.rows = home, project, rows
        yield page


def skill_id(page, name: str) -> str:
    return item_id(build_inventory(page.home), "claude_code", name)


def ats(body: dict, part: str) -> list[int]:
    return [entry["at"] for entry in body[part]]


def test_kept_rows_come_back_with_the_same_fields_and_bytes(sender, no_network_or_install):
    base = package_text(packed("travel", TRAVEL), kit=[AWAY, AWAY_TOOLS, AWAY_SERVER])
    before = snapshot(sender.home)
    made = export_files(sender, [], base=base, keep=[4, 1, 3, 2], name="")
    assert made.status_code == 200, made.text
    body = made.json()
    old, new = read_kit_document(base), read_kit_document(body["kit"])
    assert rows_of(new) == rows_of(old)
    assert {f.path: f.text.encode() for f in new.skills[0].files} == {
        path: text.encode() for path, text in TRAVEL.items()
    }
    assert body["kept"] == [{**row, "at": row["row"]} for row in rows_answer(old)]
    assert (body["shared"], body["packed"], body["excluded"]) == ([], [], [])
    assert body["package"] is True
    # Some of the rows, and none with files: a plain Kit.
    body = export_files(sender, [], base=base, keep=[2, 3], name="Any").json()
    assert body["kit"] == export_kit([AWAY_TOOLS, AWAY_SERVER])
    assert [(r["row"], r["at"]) for r in body["kept"]] == [(2, 1), (3, 2)]
    assert body["package"] is False
    assert snapshot(sender.home) == before


@pytest.mark.parametrize(
    "fields", [{}, {"with_files": True}, {"with_files": True, "name": "New name"}]
)
@pytest.mark.parametrize("form", ["files", "reference"])
def test_a_local_skill_with_a_kept_name_is_never_sent(tmp_path, monkeypatch, form, fields):
    mine = {"SKILL.md": f"---\nname: notes\n---\n{MARK} private words.\n", f"{MARK}.md": "Hi.\n"}
    shared_md = "---\nname: Notes\n---\nAs it was shared.\n"
    other = packed("travel", TRAVEL)
    kept = KitSkill("Notes", "demo-owner/away", "a" * 40, "skills/notes")
    if form == "files":
        base = package_text(packed("Notes", {"SKILL.md": shared_md}), other)
    else:
        base = package_text(other, kit=[kept])
    with page_with(tmp_path, monkeypatch, {"notes": mine}) as page:
        notes = skill_id(page, "notes")
        made = export_files(page, [notes], base=base, keep=[1], **fields)
        assert made.status_code == 200, made.text
        body = made.json()
        assert MARK not in made.text and "private words" not in made.text
        assert [(e["item"], e["reason"]) for e in body["excluded"]] == [
            (notes, "Another item here has this name")
        ]
        assert (body["shared"], body["packed"]) == ([], [])
        old, new = read_kit_document(base), read_kit_document(body["kit"])
        assert rows_of(new) == (rows_of(old)[0],)
        # Taken out of the Kit, then added: now the person's own copy goes, and the old text not.
        body = export_files(page, [notes], base=base, keep=[2], with_files=True).json()
        assert [p["item"] for p in body["packed"]] == [notes]
        assert "private words" in body["kit"] and "As it was shared" not in body["kit"]


def test_only_kept_files_with_the_switch_off(sender):
    base = package_text(packed("travel", TRAVEL), name="Old name")
    skills = read_kit_document(base).skills
    text = base
    for name in ("New name", "", "New name"):
        body = export_files(sender, [], base=text, keep=[1], with_files=False, name=name).json()
        assert body["package"] is True
        doc = read_kit_document(body["kit"])
        assert (doc.name, doc.skills) == (name, skills)
        assert ('"name": "New name"' in body["kit"]) is bool(name)
        text = body["kit"]
    # The name is written as `clean_name` gives it; none sent is none.
    body = export_files(sender, [], base=base, keep=[1], name="  Cafe\u0301 ").json()
    assert read_kit_document(body["kit"]).name == "Caf\u00e9"
    body = export_files(sender, [], base=base, keep=[1]).json()
    assert read_kit_document(body["kit"]).name == ""


def test_each_row_says_its_new_number(sender):
    item = ids(sender.home)
    # The review skill goes before zeta.
    body = export_files(sender, [item["review"]], base=kit_text(ZETA), keep=[1]).json()
    assert [(r["name"], r["row"], r["at"]) for r in body["kept"]] == [("zeta", 1, 2)]
    assert ats(body, "shared") == [1]
    # A skill with files goes after every reference, and a later name after it.
    body = export_files(
        sender,
        [item["private"], item["review"]],
        base=package_text(NOTES),
        keep=[1],
        with_files=True,
    ).json()
    assert [(r["name"], r["row"], r["at"]) for r in body["kept"]] == [("notes", 1, 2)]
    assert (ats(body, "shared"), ats(body, "packed")) == ([1], [3])
    names = [r["name"] for r in rows_answer(read_kit_document(body["kit"]))]
    assert names == ["review", "notes", PRIVATE_SKILL]


def test_kept_rows_that_do_not_fit_refuse_the_whole_file(sender):
    def text(n: int) -> str:
        return package_text(packed("notes", {"SKILL.md": NOTES_MD, "big.txt": "a" * n}), name="a")

    guess = PACKAGE_MAX_BYTES - 2000
    base = text(guess + PACKAGE_MAX_BYTES - 10 - len(text(guess).encode()))
    assert len(base.encode()) == PACKAGE_MAX_BYTES - 10
    review = ids(sender.home)["review"]
    for items in ([], [review]):
        made = export_files(sender, items, base=base, keep=[1], name="a" * 60)
        assert made.status_code == 422
        assert made.json() == {
            "detail": "Too large for one Kit",
            "kept": [{**row, "at": None} for row in rows_answer(read_kit_document(base))],
            "excluded": [],
        }
    made = export_files(sender, [review], base=base, keep=[1], name="a")
    assert made.status_code == 200
    assert made.json()["kit"] == base
    assert [(e["item"], e["reason"]) for e in made.json()["excluded"]] == [
        (review, "Too large for one Kit")
    ]


def test_a_kept_row_that_may_not_go_is_named(sender):
    token = "ghp_" + "b" * 36
    base = package_text(
        packed("far", {"SKILL.md": "---\nname: far\n---\nSee ../../x.md\n"}),
        NOTES,
        packed("tok", {"SKILL.md": f"---\nname: tok\n---\n{token}\n"}),
    )
    made = export_files(sender, [ids(sender.home)["review"]], base=base, keep=[1, 2, 3])
    assert made.status_code == 200, made.text
    body = made.json()
    assert [(r["name"], r.get("blocked"), r["at"]) for r in body["kept"]] == [
        ("far", "Uses files outside its folder", 2),
        ("notes", None, 3),
        ("tok", "May hold a secret", 4),
    ]
    assert read_kit_document(body["kit"]).skills == read_kit_document(base).skills


TWO = package_text(NOTES, kit=[AWAY])
FIFTY = kit_text(*(KitSkill(f"s{n}", "demo-owner/away", "a" * 40, f"s/{n}") for n in range(50)))


@pytest.mark.parametrize(
    ("picks", "fields", "status"),
    [
        *(
            (picks, {"base": TWO, "keep": keep}, 400)
            for picks in (0, 1)
            for keep in ([0], [-1], [1, 1], [True], [1.0], ["1"], [3], [], 1, None, {"1": 1})
        ),
        (1, {"base": FIFTY, "keep": list(range(1, 51))}, 400),
        (1, {"base": TWO}, 400),
        (1, {"keep": [1]}, 400),
        (0, {}, 400),
        (1, {"base": None, "keep": [1]}, 400),
        (1, {"base": 7, "keep": [1]}, 400),
        (0, {"base": f'{{"{MARK}": 1}}', "keep": [1]}, 422),
        (0, {"base": "", "keep": [1]}, 422),
        (0, {"base": FIFTY, "keep": list(range(1, 51))}, 200),
    ],
)
def test_bad_base_and_keep_are_refused(sender, picks, fields, status):
    items = [ids(sender.home)["review"]] * picks
    made = export_files(sender, items, **fields)
    assert made.status_code == status, made.text
    assert MARK not in made.text
    if status == 400:
        counts = not fields or fields.get("base") == FIFTY
        words = "Choose 1 to 50 items to share." if counts else "The request is not valid."
        assert made.json() == {"detail": words}
    if status == 422:
        with pytest.raises(ValueError) as said:
            read_kit_document(fields["base"])
        assert made.json() == {"detail": str(said.value)}


def test_the_demo_exports_with_kept_rows(demo, no_network_or_install):
    inventory = demo_build(demo.home)()
    atlas = next(p for p in inventory.projects if p.path == str(demo.home / "work/atlas"))
    view = effective_view(inventory, "cursor", atlas.path)
    review = next(i.id for i in view.items if (i.kind, i.name) == (ItemKind.SKILL, "code-review"))
    asked = {
        "project": atlas.id,
        "client": "cursor",
        "items": [review],
        "base": package_text(NOTES, kit=[ZETA]),
        "keep": [1, 2],
        "name": "Demo",
    }
    made = demo.post("/api/kits/export", json=asked, headers=POST)
    assert made.status_code == 200, made.text
    body = made.json()
    assert (ats(body, "shared"), ats(body, "kept")) == ([1], [2, 3])
    assert read_kit_document(body["kit"]).name == "Demo"


# --- Share link: the person's own gh makes a secret gist --------------------------------------

GIST_LINK = "https://gist.github.com/someone/0123456789abcdef0123"


@pytest.fixture
def linker(tmp_path, monkeypatch):
    """Sandbox A, with a fake `gh` the test writes (gh.write) before it asks."""
    monkeypatch.setenv("GH_CONFIG_DIR", str(tmp_path / "gh-config"))
    script = tmp_path / "fake" / "gh"
    home, _, _ = make_sandbox_a(tmp_path / "a", monkeypatch)
    with page_for(home, find=found_gh(script)) as page:
        page.home, page.gh, page.ran = home, script, tmp_path / "fake"
        yield page


def found_gh(script: Path):
    return lambda name, home: str(script) if name == "gh" and script.exists() else None


def link(page, text, name="Code review", **more) -> object:
    return page.post("/api/kits/link", json={"text": text, "name": name, **more}, headers=POST)


@pytest.mark.parametrize(
    ("name", "files"),
    [
        ("notes", {"SKILL.md": NOTES_MD, "notes.md": "ghp_" + "b" * 36 + "\n"}),
        ("notes", {"SKILL.md": NOTES_MD, "keys.json": '{"api_key": "abcd1234efgh"}\n'}),
        ("notes", {"SKILL.md": NOTES_MD, f"sk-{'a' * 20}.md": "Hi.\n"}),
        ("notes", {"SKILL.md": NOTES_MD + "password: hunter2hunter2\n"}),
        (f"sk-{'a' * 20}", {"SKILL.md": f"---\nname: sk-{'a' * 20}\n---\nHi.\n"}),
    ],
)
def test_link_refuses_a_document_with_a_secret(linker, name, files):
    fake_gh(linker.ran, 'echo "https://gist.github.com/someone/0123456789abcdef0123"')
    text = package_text(packed(name, files))
    made = link(linker, text, "")
    assert (made.status_code, made.json()) == (
        422,
        {
            "detail": "One item cannot be sent. Take it out.",
            "state": "blocked",
            "row": 1,
            "reason": "May hold a secret",
        },
    )
    assert not any((linker.ran / f).exists() for f in ("who-args", "args"))  # gh never ran


def test_link_takes_only_create_fields(mine):
    def ask(body: dict) -> tuple[int, dict]:
        made = mine.post("/api/kits/link", json=body, headers=POST)
        return made.status_code, made.json()

    whole = {"text": MIXED, "name": "Code review"}
    bad = (400, {"detail": "The request is not valid."})
    # An update sent here fails: a share always makes a new gist.
    for more in ({"revision": "a" * 40}, {"id": mine.held["id"]}, {"description": "Kitden Kit"},
                 *({"account": value} for value in (None, True, 0, -1, 1.0, "1001", [1001])),
                 *({"name": value} for value in (None, 7, True, ["A"])),
                 *({"text": value} for value in (None, 7, ["a"], {"version": 1}))):  # fmt: skip
        assert ask({**whole, **more}) == bad, more
    for field in whole:
        assert ask({key: value for key, value in whole.items() if key != field}) == bad, field
    # A name that is text, but refused by the rule or not the file's.
    for name in ("...", "a" * 61, "A\u202e", "sk-" + "a" * 20, "Other", ""):
        assert ask({**whole, "name": name}) == (
            422,
            {"detail": "This name cannot be used.", "state": "blocked"},
        ), name
    assert mine.github.runs == [] and mine.github.raw_reads == []


def test_link_route(mine, monkeypatch, caplog):
    github = mine.github

    def ask(**more) -> tuple[int, dict]:
        made = link(mine, MIXED, **more)
        return made.status_code, made.json()

    # Not a Kit: the reader's words, before gh.
    made = link(mine, '{"version": 2}')
    assert made.status_code == 422 and set(made.json()) == {"detail", "state"}
    assert github.runs == []
    # Made: the exact text; the saved Kit and its rows.
    before = set(github.gists)
    status, saved = ask(account=1001)
    (made_id,) = set(github.gists) - before
    gist = github.gists[made_id]
    assert (status, saved) == (200, {
        "id": made_id,
        "link": f"https://gist.github.com/someone/{made_id}",
        "account": 1001,
        "name": "Code review",
        "description": "Kitden Kit: Code review",
        "updated": gist["updated"],
        "revision": gist["versions"][0],
        "rows": rows_answer(read_kit_document(MIXED)),
    })  # fmt: skip
    assert list(gist["texts"].values()) == [MIXED]
    # A read that fails after it: the gist is there all the same.
    github.fail("facts", err="zq-gh-noise")
    status, saved = ask()
    assert (status, saved["revision"], saved["updated"]) == (200, None, None)
    assert saved["id"] in github.gists
    # Each refusal. gh's words never come back.
    github.fail("create", code=4, err="zq-gh-noise")
    assert ask() == (
        409, {"detail": GH_SIGNED_OUT, "state": "sign_in", "help": "gh auth login"},
    )  # fmt: skip
    unsure = (
        "Could not tell whether the link was made. Check your GitHub gists before sharing again."
    )
    for ends in ({"err": "zq-gh-noise"}, {"code": 0, "out": "https://example.com/x"}):
        github.fail("create", **ends)
        assert ask() == (502, {"detail": unsure, "state": "unsure"})
    assert unsure == GH_UNSURE
    github.before("facts", public=True)
    before = set(github.gists)
    status, refused = ask()
    (made_id,) = set(github.gists) - before
    assert (status, refused) == (502, {
        "detail": "This gist is public or in another account.",
        "state": "race",
        "link": f"https://gist.github.com/someone/{made_id}",
    })  # fmt: skip
    assert ask(account=2002) == (
        409, {"detail": kit_link.ACCOUNT_CHANGED, "state": "account", "now": 1001},
    )  # fmt: skip
    # An error nobody thought of: gh may have run, and no words of the error.
    with monkeypatch.context() as patch:
        patch.setattr(kit_link, "who", lambda *_: 1 / 0)
        assert ask() == (502, {"detail": unsure, "state": "unsure"})
    # One run at a time: a second press while gh runs is refused, and gh runs once.
    github.forget_runs()
    github.hold("create")
    first: list = []
    running = threading.Thread(target=lambda: first.append(ask()))
    running.start()
    try:
        deadline = time.monotonic() + 10
        while "create" not in github.names:
            assert time.monotonic() < deadline, "the fake gh did not start"
            time.sleep(0.05)
        busy = {"detail": "Kitden is busy.", "state": "busy"}
        assert ask() == (409, busy)
    finally:
        github.let_go()
        running.join(timeout=20)
    assert first[0][0] == 200 and github.names.count("create") == 1
    assert "zq-gh-noise" not in caplog.text


def test_the_demo_runs_no_gh(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    script = tmp_path / "fake" / "gh"
    fake_gh(script.parent, f'echo "{GIST_LINK}"')
    with page_for(home, demo_build(home), demo=True, find=found_gh(script)) as page:
        for made in (
            link(page, MIXED),
            page.post(OPEN, json={"id": HELD["id"]}, headers=POST),
            page.post(UPDATE, json={**HELD, "text": MIXED, "name": "Code review"}, headers=POST),
            page.post(DELETE, json=HELD, headers=POST),
            page.post(MINE, json={"page": 1}, headers=POST),
        ):
            assert (made.status_code, made.json()) == (409, {"detail": KIT_OFFLINE})
    assert not any((script.parent / f).exists() for f in ("who-args", "args", "api-args"))


# --- Update, Load from GitHub and Delete -------------------------------------------------------

HELD = {
    "account": 1001,
    "id": "0123456789abcdef0123",
    "revision": "a" * 40,
    "description": "Kitden Kit: Code review",
}
NEWER_KIT = package_text(NOTES, kit=[REVIEW_ROW], name="Code review")


@pytest.fixture
def mine(tmp_path, monkeypatch):
    """Sandbox A with a fake GitHub (`page.github`), where MIXED is shared: `page.held`."""
    monkeypatch.setenv("GH_CONFIG_DIR", str(tmp_path / "gh-config"))
    github = FakeGitHub(tmp_path / "github")
    home, _, _ = make_sandbox_a(tmp_path / "a", monkeypatch)
    with page_for(home, find=github.find, get_link=github.get) as page:
        page.github = github
        page.held = share(github, home)
        yield page


def share(github: FakeGitHub, home: Path) -> dict:
    """A gist of MIXED, as Share link makes it, and what the page then holds."""
    command = kit_link.gh_command("Code review")
    kit_link._run(github.find("gh", home), command, MIXED.encode(), home, 20)
    github.forget_runs()
    (gist,) = github.gists.values()
    return {
        "account": gist["owner"],
        "id": gist["id"],
        "revision": gist["versions"][0],
        "description": gist["description"],
    }


def sending(held: dict, text: str = NEWER_KIT, name: str = "Code review") -> dict:
    return {**held, "text": text, "name": name}


def test_each_route_of_a_shared_kit_takes_exactly_its_fields(mine):
    opening = {"id": mine.held["id"], "account": 1001}
    whole = {OPEN: opening, UPDATE: sending(mine.held), DELETE: mine.held}
    odd: dict[str, list] = {
        "id": [None, 7, "", "A" * 20, "a" * 19, "a" * 21, "a" * 20 + "\n", "../user", ["a" * 20]],
        "account": [None, True, 0, -1, 1.0, "1001", [1001]],
        "revision": [None, 7, "", "A" * 40, "a" * 39, "a" * 41, "HEAD"],
        "description": [None, 7, "", "My notes", "Kitden Kit: ", "Kitden Kit: A "],
        "text": [None, 7, {"version": 1}],
        "name": [None, 7, True, ["A"]],
    }

    def ask(path, body) -> tuple[int, dict]:
        made = mine.post(path, json=body, headers=POST)
        return made.status_code, made.json()

    bad = (400, {"detail": "The request is not valid."})
    for path, body in whole.items():
        for field in body:
            for value in odd[field]:
                assert ask(path, {**body, field: value}) == bad, (path, field, value)
            if (path, field) != (OPEN, "account"):
                missing = {key: value for key, value in body.items() if key != field}
                assert ask(path, missing) == bad, (path, field)
        assert ask(path, {**body, "link": "x"}) == bad
        twice = json.dumps(body)[:-1] + f', "id": "{mine.held["id"]}"}}'
        headers = {**POST, "Content-Type": "application/json"}
        assert mine.post(path, content=twice, headers=headers).status_code == 400
    # A name that is text, but refused by the rule or not the file's.
    for name in ("...", "a" * 61, "A\u202e", "sk-" + "a" * 20, "Other", ""):
        status, answer = ask(UPDATE, sending(mine.held, name=name))
        assert (status, answer) == (
            422,
            {"detail": "This name cannot be used.", "state": "blocked"},
        ), name
    assert mine.github.runs == [] and mine.github.raw_reads == []


def test_update_and_open_answer_as_said(mine, tmp_path, monkeypatch, caplog):
    github, held = mine.github, mine.held

    def ask(path=UPDATE, **changed) -> tuple[int, dict]:
        body = {"id": held["id"]} if path == OPEN else sending(held)
        made = mine.post(path, json={**body, **changed}, headers=POST)
        return made.status_code, made.json()

    def saved(text: str) -> dict:
        gist = github.gists[held["id"]]
        return {
            "id": held["id"],
            "link": f"https://gist.github.com/someone/{held['id']}",
            "account": 1001,
            "name": "Code review",
            "description": "Kitden Kit: Code review",
            "updated": gist["updated"],
            "revision": gist["versions"][0],
            "rows": rows_answer(read_kit_document(text)),
        }

    assert ask(OPEN) == (200, {**saved(MIXED), "text": MIXED})
    # Each refusal: its status, words and fields.
    none = " No changes made."
    cannot = "Kitden cannot update this gist."
    noise = "zq-gh-noise"
    changed = {"detail": "Changed on GitHub. Not updated.", "state": "changed"}
    assert ask(revision="b" * 40) == (409, changed)
    assert ask(description="Kitden Kit: Other") == (409, changed)
    github.raw_fails(1)
    assert ask() == (502, {"detail": "GitHub did not answer." + none, "state": "no_answer"})
    for name, ends, path, wanted in (
        ("who", {"code": 4}, OPEN, (409, {
            "detail": GH_SIGNED_OUT, "state": "sign_in", "help": "gh auth login"})),
        ("patch", {"code": 4}, UPDATE, (409, {
            "detail": GH_SIGNED_OUT, "state": "sign_in", "help": "gh auth login"})),
        ("facts", {"err": f"{noise} (HTTP 404)"}, OPEN, (409, {
            "detail": cannot, "state": "unavailable"})),
        ("patch", {"err": f"{noise} (HTTP 429)"}, UPDATE, (502, {
            "detail": "GitHub refused this. Try again later.", "state": "limit"})),
        ("patch", {"err": noise}, UPDATE, (502, {
            "detail": "Could not tell whether the update was saved.", "state": "unsure"})),
    ):  # fmt: skip
        github.fail(name, **ends)
        assert ask(path) == wanted
    token = "ghp_" + "b" * 36
    secret = package_text(packed("notes", {"SKILL.md": NOTES_MD + token}))
    assert ask(text=secret, name="") == (422, {
        "detail": "One item cannot be sent. Take it out.", "state": "blocked",
        "row": 1, "reason": "May hold a secret",
    })  # fmt: skip
    with kit_link.alone():
        busy = {"detail": "Kitden is busy.", "state": "busy"}
        assert ask() == ask(OPEN) == (409, busy)
    # An error nobody thought of: no words of it, and never "no changes".
    with monkeypatch.context() as patch:
        patch.setattr(kit_link, "facts", lambda *_: 1 / 0)
        assert ask(OPEN)[1]["state"] == "no_answer"
        unsure = {"detail": kit_link.UPDATE_UNSURE, "state": "unsure"}
        assert ask() == (502, unsure)
    # Updated.
    assert ask() == (200, saved(NEWER_KIT))
    held["revision"] = github.gists[held["id"]]["versions"][0]
    github.before("patch", text=MIXED)
    held_name = {"name": "Other", "text": package_text(NOTES, kit=[REVIEW_ROW], name="Other")}
    assert ask(**held_name) == (502, {"detail": "Changed on GitHub.", "state": "race"})
    github.edit(held["id"], public=True)
    assert ask(OPEN) == (409, {
        "detail": cannot, "state": "not_ours"})  # fmt: skip
    github.switch(2002, "other")
    account = {"detail": kit_link.ACCOUNT_CHANGED, "state": "account", "now": 2002}
    assert ask(OPEN, account=1001) == (409, account)
    assert ask() == (409, account)
    assert noise not in caplog.text


def test_delete_answers_as_said(mine, monkeypatch):
    github, held = mine.github, mine.held

    def ask(**changed) -> tuple[int, dict]:
        made = mine.post(DELETE, json={**held, **changed}, headers=POST)
        return made.status_code, made.json()

    changed = {"detail": "Changed on GitHub. Not updated.", "state": "changed"}
    assert ask(revision="b" * 40) == (409, changed)
    unsure = {"detail": "Could not tell whether the Kit was deleted.", "state": "unsure"}
    github.fail("delete", err="zq-gh-noise")
    assert ask() == (502, unsure)
    with monkeypatch.context() as patch:  # an error nobody thought of
        patch.setattr(kit_link, "facts", lambda *_: 1 / 0)
        assert ask() == (502, unsure)
    assert held["id"] in github.gists
    assert ask() == (200, {"deleted": True})
    assert github.gists == {}


def test_the_list_takes_a_page_and_later_the_account(mine):
    bad = (400, {"detail": "The request is not valid."})
    for body in ({}, {"account": 1001}, {"page": 2},
                 *({"page": value} for value in (None, True, 0, -1, 1.0, "1", [1])),
                 *({"page": page, "account": value}
                   for page in (1, 2) for value in (None, True, 0, "1001"))):  # fmt: skip
        made = mine.post(MINE, json=body, headers=POST)
        assert (made.status_code, made.json()) == bad, body
    assert mine.github.runs == []


def test_the_list_answers_as_said(mine, monkeypatch, caplog):
    github, held = mine.github, mine.held
    answers = ""

    def ask(**body) -> tuple[int, dict]:
        nonlocal answers
        made = mine.post(MINE, json=body or {"page": 1}, headers=POST)
        answers += made.text
        return made.status_code, made.json()

    kit = {
        "id": held["id"],
        "link": f"https://gist.github.com/someone/{held['id']}",
        "name": "Code review",
        "updated": github.gists[held["id"]]["updated"],
        "ours": True,
    }
    whole = {"account": 1001, "kits": [kit], "more": False, "unread": 0}
    none = {"detail": "GitHub did not answer.", "state": "no_answer"}
    assert ask() == (200, whole)
    assert github.names == ["who", "list"] and github.raw_reads == []
    assert ask(page=1, account=1001) == (200, whole)
    assert ask(page=2, account=1001) == (200, {**whole, "kits": []})
    # A sign-in that may not see gists is not "no Kits".
    github.scopes("read:org, repo")
    assert ask() == (409, {
        "detail": kit_link.GH_NO_GIST, "state": "sign_in",
        "help": "gh auth refresh -h github.com -s gist"})  # fmt: skip
    github.scopes(None)
    assert ask() == (200, whole)
    # A read that failed, and an error nobody thought of: never an empty list, and no words of it.
    github.fail("list", err="zq-gh-noise (HTTP 502)")
    assert ask() == (502, none)
    with monkeypatch.context() as patch:
        patch.setattr(kit_link, "who", lambda *_: 1 / 0)
        assert ask() == (502, none)
    with kit_link.alone():
        assert ask() == (409, {"detail": "Kitden is busy.", "state": "busy"})
    # Another account: the list of the first one stops after `who`.
    github.switch(2002, "other")
    github.forget_runs()
    for page in (1, 2):
        assert ask(page=page, account=1001) == (
            409, {"detail": kit_link.ACCOUNT_OTHER, "state": "account", "now": 2002},
        )  # fmt: skip
    assert github.names == ["who", "who"]
    assert ask() == (200, {"account": 2002, "kits": [], "more": False, "unread": 0})
    assert not [m for m in ("zq-gh-noise", "zq-gh-header") if m in answers + caplog.text]


def test_without_gh_each_press_says_so(tmp_path, monkeypatch):
    home, _, _ = make_sandbox_a(tmp_path / "a", monkeypatch)
    with page_for(home, find=lambda *_: None) as page:
        opened = page.post(OPEN, json={"id": HELD["id"]}, headers=POST)
        updated = page.post(UPDATE, json=sending(HELD), headers=POST)
        shared = link(page, MIXED)
    assert GH_MISSING == "This needs the GitHub CLI (gh)."
    missing = {"detail": GH_MISSING, "state": "missing", "help": "https://cli.github.com"}
    assert (opened.status_code, opened.json()) == (409, missing)
    assert (shared.status_code, shared.json()) == (409, missing)
    assert (updated.status_code, updated.json()) == (409, missing)


def test_one_run_at_a_time_also_when_the_request_is_dropped(mine):
    github = mine.github
    github.hold("patch")

    async def until(ready, what: str) -> None:
        ends = time.monotonic() + 15
        while not await ready():
            assert time.monotonic() < ends, what
            await asyncio.sleep(0.05)

    async def story() -> None:
        transport = httpx.ASGITransport(app=mine.app_)
        cookies = {"kitden_session_47800": SESSION}
        async with httpx.AsyncClient(
            transport=transport, base_url=ORIGIN, headers=POST, cookies=cookies, timeout=30
        ) as client:

            async def opening():
                return await client.post(OPEN, json={"id": mine.held["id"]})

            async def writing() -> bool:
                return "patch" in github.names

            async def open_again() -> bool:
                return (await opening()).status_code == 200

            updating = asyncio.create_task(client.post(UPDATE, json=sending(mine.held)))
            try:
                await until(writing, "the fake gh did not start")
                updating.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await updating
                busy = "Kitden is busy."
                made = await opening()
                assert (made.status_code, made.json()) == (409, {"detail": busy, "state": "busy"})
                sent = {"text": MIXED, "name": "Code review"}
                made = await client.post("/api/kits/link", json=sent)
                assert (made.status_code, made.json()) == (409, {"detail": busy, "state": "busy"})
            finally:
                github.let_go()
            await until(open_again, "the lock was not let go")

    asyncio.run(story())
    assert github.names.count("patch") == 1 and "create" not in github.names
    assert len(github.gists[mine.held["id"]]["versions"]) == 2  # the write went on to its end


# --- Open a Kit link: one file from one fixed address, by a table `get` -----------------------

KIT_GIST = "https://gist.github.com/someone/0123456789abcdef0123"
KIT_RAW = "https://gist.githubusercontent.com/someone/0123456789abcdef0123/raw/kitden-kit.json"


def fetch(page, value, **headers) -> object:
    return page.post("/api/kits/fetch", json={"link": value}, headers={**POST, **headers})


def test_fetch_route(tmp_path, monkeypatch, caplog):
    asked: list[str] = []

    def get(address: str) -> bytes:
        asked.append(address)
        if address == KIT_RAW:
            return MIXED.encode()
        if address.endswith("/raw/" + "c" * 40 + "/kitden-kit.json"):
            return b"\xff"
        raise kit_link.Status(404 if "/raw/" + "d" * 40 in address else 500)

    home, _, _ = make_sandbox_a(tmp_path / "a", monkeypatch)
    with page_for(home, get_link=get) as page:
        # Not a string, or other fields: refused before anything is read.
        for value in (None, 7, ["a"], {"link": KIT_GIST}):
            made = fetch(page, value)
            assert (made.status_code, made.json()) == (400, {"detail": "The request is not valid."})
        made = page.post("/api/kits/fetch", json={"link": KIT_GIST, "x": 1}, headers=POST)
        assert made.status_code == 400
        made = page.post("/api/kits/fetch", content=b'{"link": "' + b"a" * 5000 + b'"}', headers={
            **POST, "Content-Type": "application/json"
        })  # fmt: skip
        assert made.status_code == 413
        # Not a gist link: nothing is read, whatever host, scheme, port, path or query it names.
        for value in (
            "https://example.com/someone/0123456789abcdef0123",
            "http://gist.github.com/someone/0123456789abcdef0123",
            "https://gist.github.com:8443/someone/0123456789abcdef0123",
            f"{KIT_GIST}/raw/kitden-kit.json",
            f"{KIT_GIST}?redirect=https://example.com",
            KIT_RAW,
            "file:///etc/passwd",
            "0123456789abcdef0123",
        ):
            made = fetch(page, value)
            assert (made.status_code, made.json()) == (422, {"detail": kit_link.LINK_NOT_GIST})
        assert asked == []
        # Read: the text as served, from the one fixed address.
        made = fetch(page, KIT_GIST)
        assert (made.status_code, made.json()) == (200, {"text": MIXED})
        assert asked == [KIT_RAW]
        # Fixed words for each failure; nothing the server said.
        for revision, words in (
            ("c" * 40, kit_link.LINK_NOT_UTF8),
            ("d" * 40, kit_link.LINK_NOT_FOUND),
            ("e" * 40, kit_link.LINK_FAILED),
        ):
            made = fetch(page, f"{KIT_GIST}/{revision}")
            assert (made.status_code, made.json()) == (422, {"detail": words})
        assert asked[1:] == [
            f"https://gist.githubusercontent.com/someone/0123456789abcdef0123/raw/{r}/kitden-kit.json"
            for r in ("c" * 40, "d" * 40, "e" * 40)
        ]
    assert "0123456789abcdef0123" not in caplog.text


def test_the_demo_fetches_no_link(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    asked: list[str] = []
    with page_for(home, demo_build(home), demo=True, get_link=asked.append) as page:
        made = fetch(page, KIT_GIST)
    assert (made.status_code, made.json()) == (409, {"detail": KIT_OFFLINE})
    assert asked == []


def test_a_file_skill_that_names_a_home_folder_path_is_not_added(recipient):
    before = client_bytes(recipient)
    md = "---\nname: homey\n---\nRead /home/bob/notes.md\n"
    text = package_text(packed("homey", {"SKILL.md": md}))
    made = resolve(recipient, text, [1])
    assert made.json()["rows"] == [{"ordinal": 1, "name": "homey", "reason": KIT_OUTSIDE}]
    assert client_bytes(recipient) == before
