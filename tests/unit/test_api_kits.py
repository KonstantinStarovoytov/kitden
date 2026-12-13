"""POST /api/kits/export and /api/kits/compare: behind the page's guards, read only, and local
except for one public copy the sender asks Kitden to download. Sandbox homes, offline catalog."""

import asyncio
import http.client
import itertools
import json
import logging
import os
from contextlib import contextmanager
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from kitden import discovery
from kitden.changes.engine import Engine
from kitden.clients.choice import set_client
from kitden.demo import build_demo_home, demo_build
from kitden.discovery import Discovery, row_key
from kitden.kits import compare_kit, parse_kit
from kitden.model import ItemKind, Scope
from kitden.views.effective import effective_view
from kitden.views.inventory import build_inventory
from kitden.views.kit_sources import MATCHES, NO_REFERENCE, NOT_DOWNLOADED, local_scope
from kitden.views.words import KIT_REASON, KIT_STATUS
from kitden.web.app import KIT_BODY, KIT_IDS_BODY, create_app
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

ORIGIN = "http://127.0.0.1:47800"
POST = {"Origin": ORIGIN, "X-Tool-Request": "1"}
SESSION = "kit-session"
SAMPLE = Path(__file__).parents[1] / "fixtures" / "kits" / "review-kit.json"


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
    assert set(answer) == {"kit", "shared", "excluded"}
    assert [r["kind"] for r in json.loads(answer["kit"])["items"]] == ["skill", "plugin", "mcp"]
    assert parse_kit(answer["kit"]).items[0].name == "review"
    assert answer["shared"] == [
        {"item": item["review"], "label": None},
        {"item": item["plugin"], "label": None},
        {"item": item["server"], "label": None},
    ]
    assert answer["excluded"] == [
        {"item": item["private"], "reason": NO_REFERENCE, "download": False, "pick": True}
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
        {"item": item["lint"], "reason": NOT_DOWNLOADED, "download": True, "pick": True}
    ]
    assert calls == []
    # No catalog pick: nothing to download, even with a yes.
    assert export(sender, [item["lint"]], download=True).json()["excluded"] == [
        {"item": item["lint"], "reason": NO_REFERENCE, "download": False, "pick": True}
    ]
    assert calls == []
    # With the yes: that one public copy, and the files match.
    made = export(sender, [item["lint"]], pick, download=True)
    assert made.status_code == 200, made.text
    assert made.json()["shared"] == [{"item": item["lint"], "label": MATCHES}]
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
        }
    ]


def test_a_download_given_once_is_not_offered_again(sender, monkeypatch):
    item = ids(sender.home)
    # The download runs but leaves no copy where Kitden looks: still not on this computer.
    monkeypatch.setattr(Discovery, "checkout", lambda self, *args: None)
    made = export(sender, [item["lint"]], {item["lint"]: sender.rows["lint"]}, download=True)
    assert made.status_code == 422
    assert made.json()["excluded"] == [
        {"item": item["lint"], "reason": NOT_DOWNLOADED, "download": False, "pick": True}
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
        {"item": item["private"], "reason": reason, "download": False, "pick": True}
    ]


def test_nothing_to_share_is_refused_with_the_reasons(sender):
    item = ids(sender.home)
    made = export(sender, [item["private"]])
    assert made.status_code == 422
    assert made.json() == {
        "detail": "None of these items can be shared.",
        "excluded": [
            {"item": item["private"], "reason": NO_REFERENCE, "download": False, "pick": True}
        ],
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
    assert set(made.json()["rows"][0]) == {"ordinal", "name", "kind", "key", "status", "reason"}
    # The key tells the page the state; the words stay the server's.
    for row in made.json()["rows"]:
        assert row["key"] in KIT_STATUS and KIT_STATUS[row["key"]] == row["status"]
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


ROUTES = ("/api/kits/export", "/api/kits/compare")


@pytest.mark.parametrize("path", ROUTES)
def test_without_the_session_nothing_answers(recipient, path):
    recipient.cookies.clear()
    assert recipient.post(path, json={}, headers=POST).status_code == 401


@pytest.mark.parametrize("path", ROUTES)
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


@pytest.mark.parametrize("path", ROUTES)
def test_only_json_is_read(recipient, path):
    made = recipient.post(path, content=b"{}", headers={**POST, "Content-Type": "text/plain"})
    assert made.status_code == 415


@pytest.mark.parametrize("path", ROUTES)
def test_a_repeated_or_unknown_request_field_is_refused(recipient, path):
    body = b'{"project": "a", "project": "b", "client": "codex"}'
    made = recipient.post(path, content=body, headers={**POST, "Content-Type": "application/json"})
    assert made.status_code == 400
    assert recipient.post(path, json={"secret": MARK}, headers=POST).status_code == 400
    assert recipient.post(path, json=[1], headers=POST).status_code == 400


@pytest.mark.parametrize("path", ROUTES)
def test_a_project_must_be_one_known_project(recipient, path):
    text = SAMPLE.read_text()
    extra = {"items": ["0" * 16]} if path.endswith("export") else {"text": text}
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
    extra = {"items": ["0" * 16]} if path.endswith("export") else {"text": text}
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


@pytest.mark.parametrize(("path", "limit"), [(ROUTES[0], KIT_IDS_BODY), (ROUTES[1], KIT_BODY)])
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


@pytest.mark.parametrize("path", ROUTES)
def test_a_stated_length_that_is_not_ascii_digits_is_refused(recipient, path):
    # "²" is a digit to str.isdigit, but int() refuses it.
    status, pulled = raw_post(recipient.app_, path, iter([b"{}"]), {"content-length": "\u00b2"})
    assert (status, pulled) == (413, 0)


def test_the_kit_limit_leaves_room_for_a_64_kib_file():
    # A valid file's characters take at most two bytes each once written as a JSON string.
    assert KIT_BODY >= 2 * 64 * 1024 + 256
    assert KIT_IDS_BODY <= 16 * 1024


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
        {"item": skill.id, "reason": NOT_DOWNLOADED, "download": False, "pick": False}
    ]


def test_the_privacy_note_says_a_kit_holds_no_local_path():
    # A Kit names a skill's public folder, so "no path" alone would not be true.
    privacy = " ".join((Path(__file__).parents[2] / "PRIVACY.md").read_text().split())
    assert "commit and folder" in privacy
    assert "It holds no local path, address" in privacy


DOCS_SAMPLE = Path(__file__).parents[2] / "docs" / "kitden-kit.json"


def test_the_sample_kit_in_the_docs_is_a_real_export(sender, no_network_or_install):
    # docs/kitden-kit.json is what Share setup… saves on sandbox A for review, the team-tools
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
