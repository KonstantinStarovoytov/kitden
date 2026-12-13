"""GET /api/context/compare: two chats of one client and project compared skill by skill (plan
E2), on sandbox homes with the synthetic chats of test_chat_compare.py and fake ids. Read only,
on demand, behind the page's session."""

import dataclasses
import json
import logging
from dataclasses import asdict
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from kitden.clients.choice import set_client
from kitden.clients.claude_folder import claude_folder
from kitden.model import Project
from kitden.system import data_dir
from kitden.views import chat_compare as cc
from kitden.views import words
from kitden.views.inventory import build_inventory
from kitden.web import app as web_app
from kitden.web.app import create_app
from tests.conftest import make_home
from tests.unit.test_api_skill_install import _no_run
from tests.unit.test_chat_compare import (
    LEFT_AT,
    RIGHT_AT,
    _fresh,  # noqa: F401 - fixture: no chat cache from another test
    claude_chat,
    codex_chat,
    project,
    skill,
    text,
)
from tests.unit.test_context_claude_log import assistant, list_entry, turn, write_chat
from tests.unit.test_true_removals import _snapshot

ORIGIN = "http://127.0.0.1:47800"
POST = {"Origin": ORIGIN, "X-Tool-Request": "1"}
URL = "/api/context/compare"
MARKER = "PRIVATE-9c2e"
FIELDS = ("client", "project", "left", "right")
REFUSED = "Kitden cannot read this request."
UNKNOWN_PROJECT = "Unknown project."


def _client(base, home=None):
    home = home or make_home(base, "claude_code/2.1.283", "codex/0.159.2")
    app = create_app(lambda: build_inventory(home), token="tok", port=47800, home=home, run=_no_run)
    c = TestClient(app, base_url=ORIGIN, follow_redirects=False)
    c.__enter__()
    c.get("/?token=tok")
    c.home = home  # type: ignore[attr-defined]
    return c


@pytest.fixture
def page(tmp_path):
    c = _client(tmp_path)
    yield c
    c.__exit__(None, None, None)


def ask(page, **given):
    return page.get(URL, params=given)


def pid(path) -> str:
    return Project(str(path), True).id


def twenty(page):
    """examples/chat-cases.json, "Four changed descriptions": `old` sent 20 skills in full, `new`
    16 in full and 4 by name only. Returns the project's folder."""
    home = page.home
    site = project(home)
    names = [f"s{n:02}" for n in range(20)]
    for name in names:
        skill(home / ".claude/skills", name, text(name))
    claude_chat(home, "old", site, {n: text(n) for n in names}, LEFT_AT)
    later = {n: (None if n in names[-4:] else text(n)) for n in names}
    claude_chat(home, "new", site, later, RIGHT_AT)
    page.post("/api/rescan", headers=POST)
    return site


def query(site, left="old", right="new", client="claude_code") -> dict:
    return {"client": client, "project": pid(site), "left": left, "right": right}


def refused(got, status=422, text=REFUSED):
    assert (got.status_code, got.json()) == (status, {"detail": text})


def unavailable(got, reason):
    assert (got.status_code, got.json()) == (409, {"detail": reason})


# The comparison


def test_twenty_full_then_sixteen_full_and_four_by_name_only(page):
    site = twenty(page)
    got = ask(page, **query(site))
    assert got.status_code == 200
    body = got.json()
    assert set(body) == {
        "client",
        "left",
        "right",
        "rows",
        "changed",
        "unchanged",
        "unknown",
        "lost",
        "model_differs",
        "window_differs",
        "earlier",
    }
    for side in (body["left"], body["right"]):
        assert set(side) == {"chat", "date", "started_by", "model", "window"}
    for row in body["rows"]:
        assert set(row) == {"name", "left", "right", "result"}
        assert set(row["left"]) == set(row["right"]) == {"word", "reason"}
    assert body["client"] == "claude_code"
    assert (body["left"]["chat"], body["right"]["chat"]) == ("old", "new")
    assert (body["changed"], body["unchanged"], body["unknown"]) == (4, 16, 0)
    changed = [r["name"] for r in body["rows"] if r["result"] == "changed"]
    assert changed == ["s16", "s17", "s18", "s19"]
    assert body["rows"][-1] == {
        "name": "s19",
        "left": {"word": words.SEEN_FULL, "reason": None},
        "right": {"word": words.SEEN_NAME_ONLY, "reason": None},
        "result": "changed",
    }
    assert body["earlier"] == "left"
    assert body["model_differs"] is False and body["window_differs"] is False
    assert body["lost"] is False
    # Exactly what compare_chats answers, nothing added.
    home = page.home
    direct = cc.compare_chats(
        build_inventory(home), home, home / ".codex", claude_folder(home), "claude_code", site,
        "old", "new",
    )  # fmt: skip
    assert body == json.loads(json.dumps(asdict(direct)))


# A pair that cannot be compared: 409 with the fixed reason, as a place that cannot be used


def test_one_chat_twice(page):
    site = twenty(page)
    unavailable(ask(page, **query(site, "old", "old")), words.PAIR_SAME_CHAT)


def test_a_client_kitden_does_not_read(page):
    site = twenty(page)
    unavailable(ask(page, **query(site, client="cursor")), words.PAIR_NOT_READ)


def test_a_client_turned_off(page):
    home = page.home
    site = twenty(page)
    line = [f"- c: {text('c')} (file: {skill(home / '.agents/skills', 'c', text('c'))})"]
    one, two = (codex_chat(home, n, site, line, at) for n, at in (("o", LEFT_AT), ("n", RIGHT_AT)))
    assert ask(page, **query(site, one, two, "codex")).status_code == 200
    set_client(home, "codex", False)
    page.post("/api/rescan", headers=POST)
    unavailable(ask(page, **query(site, one, two, "codex")), words.PAIR_CLIENT_OFF)


def test_a_project_gone_since_its_id_was_read(page):
    """The project the id names is not in the inventory compare_chats reads (a scan that took it
    out): compare_chats checks it again."""
    site = twenty(page)
    state = page.app.state.inventory
    state.inventory = dataclasses.replace(
        state.inventory, projects=[p for p in state.inventory.projects if p.path != site]
    )
    unavailable(ask(page, **query(site)), words.PAIR_UNKNOWN_PROJECT)


def test_a_chat_not_found_is_never_replaced_by_another(page):
    site = twenty(page)
    for left, right in (("gone", "new"), ("old", "gone")):
        unavailable(ask(page, **query(site, left, right)), words.PAIR_NO_CHAT)


def test_a_chat_of_another_project(page):
    home = page.home
    site = twenty(page)
    other = project(home, "other/site")  # the same basename
    claude_chat(home, "there", other, {"s00": text("s00")}, RIGHT_AT)
    page.post("/api/rescan", headers=POST)
    unavailable(ask(page, **query(site, "old", "there")), words.PAIR_NO_CHAT)


def test_a_log_gone_since_the_menu_listed_it(page):
    site = twenty(page)
    assert ask(page, **query(site)).status_code == 200
    (page.home / ".claude/projects/p/old.jsonl").unlink()
    unavailable(ask(page, **query(site)), words.PAIR_NO_CHAT)


# A bad request: refused with one fixed sentence, nothing of the input


@pytest.mark.parametrize("field", FIELDS)
def test_each_field_missing_empty_or_repeated(page, field):
    site = twenty(page)
    good = query(site)
    missing = {k: v for k, v in good.items() if k != field}
    refused(ask(page, **missing))
    refused(ask(page, **{**good, field: ""}))
    refused(ask(page, **{**good, field: [good[field], good[field]]}))


def test_a_project_that_is_not_one_known_project_id(page):
    site = twenty(page)
    for wanted in ("all", site, "site", str(page.home), "x" * 300):
        got = ask(page, **{**query(site), "project": wanted})
        refused(got, 404, UNKNOWN_PROJECT)


@pytest.mark.parametrize("field", ("client", "left", "right"))
def test_an_odd_id_or_a_path(page, field):
    home = page.home
    site = twenty(page)
    log = str(home / ".claude/projects/p/old.jsonl")
    for bad in ("p/old", "../old", "..", "a\x00b", "a" * 300, str(home), log, "~/.claude"):
        got = ask(page, **{**query(site), field: bad})
        refused(got)
        assert bad not in got.text


# The page's protection, as every other read


def test_the_same_protection_as_context(page, tmp_path):
    site = twenty(page)
    there = "/api/context?" + f"project={pid(site)}"
    here = URL + "?" + "&".join(f"{k}={v}" for k, v in query(site).items())
    # No session: the same refusal.
    with TestClient(page.app, base_url=ORIGIN, follow_redirects=False) as stranger:
        for headers in ({}, {"Origin": "https://evil.example"}):
            a, b = stranger.get(there, headers=headers), stranger.get(here, headers=headers)
            assert (b.status_code, b.text) == (a.status_code, a.text) == (401, a.text)
    # Another host.
    got = page.get(here, headers={"Host": "evil.example"})
    assert got.status_code == 403
    # A read from another origin with the session: as /api/context (a browser sends no
    # SameSite=Strict cookie from another site).
    other = {"Origin": "https://evil.example"}
    assert page.get(here, headers=other).status_code == page.get(there, headers=other).status_code
    # Not a write: POST is refused without the page's headers, and with them it is no route.
    assert page.post(here).status_code == 403
    assert page.post(here, headers=POST).status_code == 405


# Nothing private, nothing written, only on demand


def test_nothing_private_in_any_answer_or_log(tmp_path, caplog):
    """A marker in a prompt, a description, the home path and a made-up field of a log line is in
    no answer body and no log record."""
    caplog.set_level(logging.DEBUG)
    page = _client(tmp_path / f"t-{MARKER}")
    try:
        home = page.home
        assert MARKER in str(home)
        site = project(home)
        said = f"Secret {MARKER} text."
        skill(home / ".claude/skills", "a", said)
        for chat, at in (("old", LEFT_AT), ("new", RIGHT_AT)):
            prompt = turn("human", folder=site, at=at) | {
                "message": {"role": "user", "content": MARKER},
                "madeUp": MARKER,
            }
            entry = list_entry(["a", "lost"], f"- a: {said}\n- lost: {said}", folder=site, at=at)
            write_chat(home, "p", chat, [entry | {"extra": MARKER}, assistant(), prompt], 100)
        path = skill(home / ".agents/skills", "c", said).resolve()
        line = [f"- c: {said} (file: {path})"]
        codex = [codex_chat(home, n, site, line, at) for n, at in (("o", LEFT_AT), ("n", RIGHT_AT))]
        page.post("/api/rescan", headers=POST)
        answers = [
            ask(page, **query(site)),
            ask(page, **query(site, *codex, client="codex")),
            ask(page, **query(site, "old", "old")),
            ask(page, **query(site, "old", "gone")),
            ask(page, **query(site, client="cursor")),
            ask(page, **{**query(site), "project": str(home)}),
            ask(page, **{**query(site), "left": str(home)}),
            ask(page, **{**query(site), "left": f"{MARKER}/x"}),
        ]
        assert [a.status_code for a in answers] == [200, 200, 409, 409, 409, 404, 422, 422]
        assert answers[0].json()["unknown"] == 1 and answers[1].json()["unchanged"] == 1
        for answer in answers:
            assert MARKER not in answer.text
            assert str(home) not in answer.text
        # The test client's own lines name the address it asked (the input); the app's do not.
        server = [r for r in caplog.records if not r.name.startswith("httpx")]
        assert all(MARKER not in r.getMessage() for r in server)
    finally:
        page.__exit__(None, None, None)


def test_nothing_is_written(page):
    site = twenty(page)
    before = _snapshot(page.home)
    own = data_dir(page.home)
    kept = _own_files(own)
    for given in (query(site), query(site, "old", "old"), query(site, "gone"), {"client": "x"}):
        ask(page, **given)
    assert _snapshot(page.home) == before
    # _snapshot leaves out folders named kitden: Kitden's own data folder is checked here, absent
    # before and after or the same, file by file.
    assert ask(page, **query(site)).status_code == 200
    assert _own_files(own) == kept


def _own_files(folder) -> dict[str, bytes] | None:
    """Every file under Kitden's own data folder, by its bytes; None when there is no folder."""
    if not folder.exists():
        return None
    return {str(p): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


def test_compare_runs_only_when_asked(tmp_path, monkeypatch):
    """Not at start, in a scan or a rescan, nor for Context, its chat menu or the Overview."""
    calls = []
    real = cc.compare_chats

    def counted(*args, **kwargs):
        calls.append(1)
        return real(*args, **kwargs)

    monkeypatch.setattr(cc, "compare_chats", counted)
    monkeypatch.setattr(web_app, "compare_chats", counted)
    home = make_home(tmp_path, "claude_code/2.1.283", "codex/0.159.2")
    site = project(home)
    claude_chat(home, "old", site, {"a": text("a")}, LEFT_AT)
    claude_chat(home, "new", site, {"a": text("a")}, RIGHT_AT)
    page = _client(tmp_path, home)
    try:
        page.post("/api/rescan", headers=POST)
        for read in ("/api/context", "/api/overview", "/api/projects"):
            assert page.get(f"{read}?project={pid(site)}").status_code == 200
        page.get(f"/api/chats?client=claude_code&project={pid(site)}")
        page.get(f"/api/context?project={pid(site)}&chat=old")
        assert calls == []
        assert ask(page, **query(site)).status_code == 200
        assert calls == [1]
    finally:
        page.__exit__(None, None, None)


# The shown chat's project, for Compare with… in All projects (fix round 1)


def _card(page, client="claude_code", **params) -> dict:
    got = page.get("/api/context", params=params)
    assert got.status_code == 200
    return next(c for c in got.json()["clients"] if c["client"] == client)


def test_all_projects_names_the_shown_chats_project(page):
    site = twenty(page)
    assert _card(page).get("chat_project") == pid(site)
    assert _card(page, project=pid(site)).get("chat_project") == pid(site)


def _worktree(home, site) -> str:
    """A linked worktree of `site`, registered as a project of its own, as Claude Code records
    every folder it ran in (docs/clients.md)."""
    (Path(site) / ".git/worktrees/x").mkdir(parents=True)
    tree = home / "trees/x"
    tree.mkdir(parents=True)
    (tree / ".git").write_text(f"gitdir: {site}/.git/worktrees/x\n")
    (Path(site) / ".git/worktrees/x/gitdir").write_text(f"{tree}/.git\n")
    return project(home, "trees/x")


def test_a_worktree_chat_names_its_projects_id(page):
    home = page.home
    site = project(home)
    tree = _worktree(home, site)
    claude_chat(home, "main", site, {"a": text("a")}, LEFT_AT)
    claude_chat(home, "tree", tree, {"a": text("a")}, RIGHT_AT)
    page.post("/api/rescan", headers=POST)
    card = _card(page)
    assert card["chat"]["id"] == "tree"
    assert card.get("chat_project") == pid(site)


def _menu(page, project_id) -> list[str]:
    got = page.get("/api/chats", params={"client": "claude_code", "project": project_id})
    assert got.status_code == 200
    return [c["id"] for c in got.json()["chats"]]


@pytest.mark.parametrize("picked", [True, False])
def test_a_worktree_chat_compares_with_the_chat_menus_chats(page, picked):
    """The shown chat is in a worktree Claude Code registered as a project: Compare with… reads
    the main project's chats, the chat menu's rows less the shown chat, in a picked project and
    in All projects."""
    home = page.home
    site = project(home)
    tree = _worktree(home, site)
    claude_chat(home, "main1", site, {"a": text("a")}, "2026-11-01T10:00:00Z")
    claude_chat(home, "main2", site, {"a": text("a")}, LEFT_AT)
    claude_chat(home, "tree", tree, {"a": text("a")}, RIGHT_AT)
    page.post("/api/rescan", headers=POST)
    card = _card(page, **({"project": pid(site)} if picked else {}))
    assert card["chat"]["id"] == "tree"
    assert card.get("chat_project") == pid(site)
    compare_rows = [c for c in _menu(page, card["chat_project"]) if c != "tree"]
    assert compare_rows == [c for c in _menu(page, pid(site)) if c != "tree"]
    assert compare_rows == ["main2", "main1"]
    got = ask(page, **query(site, "main2", "tree") | {"project": card["chat_project"]})
    assert got.status_code == 200


def test_a_chat_shown_from_another_folder_names_no_project(page):
    home = page.home
    site = twenty(page)
    empty = project(home, "work/empty")
    page.post("/api/rescan", headers=POST)
    card = _card(page, project=pid(empty))
    assert card["chat"]["id"] == "new" and card.get("elsewhere")
    assert card.get("chat_project") is None
    assert _card(page).get("chat_project") == pid(site)


def test_a_chat_in_no_known_project_names_none(page):
    home = page.home
    loose = home / "loose"
    loose.mkdir()
    claude_chat(home, "only", str(loose), {"a": text("a")}, RIGHT_AT)
    page.post("/api/rescan", headers=POST)
    card = _card(page)
    assert card["chat"]["id"] == "only"
    assert card.get("chat_project") is None


def test_the_policy_files_say_what_the_request_and_the_answer_hold():
    """PRIVACY.md and the plugin's README name every field of a side and of the request."""
    root = Path(__file__).parents[2]
    request = "The request holds the project's id and the two chats' log file names."
    answer = (
        "The answer holds each chat's log file name, date, model, window and who started it,"
        " and each skill's name and how each list showed it"
    )
    assert {f.name for f in dataclasses.fields(cc.Side)} == {
        "chat",
        "date",
        "model",
        "window",
        "started_by",
    }
    for name in ("PRIVACY.md", "plugins/kitden/README.md"):
        words = " ".join((root / name).read_text().split())
        assert request in words, name
        assert answer in words, name
        # A skill's name and the model are as the log writes them: no promise that they never
        # hold a path.
        assert "a description or a path" not in words, name
        assert "as the chat log writes them" in words, name
