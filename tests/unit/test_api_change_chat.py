"""GET /api/changes/{id}/chat: one later chat checked for a verified skill change (plan F1), on
sandbox homes with invented chats, built as E's tests build them. Read only, on demand."""

import json
import logging
import os
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from kitden.changes.backup import ChangeStore
from kitden.changes.engine import Engine, _record
from kitden.clients.choice import set_client
from kitden.model import Change, ChangeState, FileEdit, FolderRemoval, Project, Scope, Step
from kitden.system import data_dir
from kitden.views import words
from kitden.views.context_view import _when
from kitden.views.inventory import build_inventory
from kitden.web.app import create_app
from tests.conftest import make_home
from tests.unit.test_api_chat_compare import _own_files
from tests.unit.test_api_skill_install import TIDY, _no_run
from tests.unit.test_api_skill_install import _client as install_client
from tests.unit.test_chat_compare import (
    BEFORE,
    _fresh,  # noqa: F401 - fixture: no chat cache from another test
    claude_chat,
    codex_chat,
    project,
    skill,
    text,
)
from tests.unit.test_context_claude_log import assistant, list_entry, turn, write_chat
from tests.unit.test_context_codex_log import meta, write_log
from tests.unit.test_context_codex_log import turn as codex_turn
from tests.unit.test_true_removals import _snapshot

ORIGIN = "http://127.0.0.1:47800"
POST = {"Origin": ORIGIN, "X-Tool-Request": "1"}
MARKER = "PRIVATE-4f1a"
REFUSED = "Kitden cannot read this request."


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


def pid(path) -> str:
    return Project(str(path), True).id


def _item(page, client, name):
    found = page.get("/api/items", params={"client": client, "kind": "skill"}).json()
    return next(i["id"] for i in found if i["name"] == name)


def _apply(page, request) -> str:
    """Preview and Apply one tray row; the change's id."""
    answer = page.post("/api/batch/preview", json={"requests": [request]}, headers=POST)
    assert answer.status_code == 200, answer.text
    change = answer.json()
    applied = page.post(f"/api/changes/{change['id']}/apply", headers=POST)
    assert applied.json()["state"] == "verified", applied.text
    return change["id"]


def _switch(page, client, names, state="name-only", site=None) -> str:
    """Skills of one client set to `state` in one change: for all projects, or in `site`."""
    targets = [{"client": client, "item": _item(page, client, n)} for n in names]
    params = {"scope": "project", "project": pid(site)} if site else {"scope": "all"}
    request = {
        "id": "r1",
        "kind": "skill.rule",
        "title": "Switch",
        "targets": targets,
        "params": {**params, "state": state},
    }
    return _apply(page, request)


def _limit(page) -> str:
    request = {
        "id": "r1",
        "kind": "skill.limit",
        "title": "Limit",
        "targets": [{"client": "claude_code"}],
        "params": {"fraction": 0.015},
    }
    return _apply(page, request)


def _offer(page, change_id) -> dict:
    entry = next(e for e in page.get("/api/changes").json() if e["id"] == change_id)
    return entry["chat_check"]


def _at(since: str, minutes: float) -> str:
    """A time `minutes` after (or before) the verified time, as a log writes it."""
    when = datetime.fromisoformat(since) + timedelta(minutes=minutes)
    return when.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def _setup(page, names=("a", "b", "c")):
    """A project and Claude Code user skills; returns the project's folder."""
    home = page.home
    site = project(home)
    for name in names:
        skill(home / ".claude/skills", name, text(name))
    page.post("/api/rescan", headers=POST)
    return site


def ask(page, change_id, **given):
    return page.get(f"/api/changes/{change_id}/chat", params=given)


def query(site, chat="later", client="claude_code") -> dict:
    return {"client": client, "project": pid(site), "chat": chat}


def unavailable(got, reason):
    assert (got.status_code, got.json()) == (409, {"detail": reason})


def refused(got, status=422, text=REFUSED):
    assert (got.status_code, got.json()) == (status, {"detail": text})


def row(name, word, reason=None):
    return {"name": name, "seen": {"word": word, "reason": reason}}


# A later chat with a full list


def test_a_later_chat_says_how_each_named_skill_was_given(page):
    site = _setup(page)
    change = _switch(page, "claude_code", ["b"])
    since = _offer(page, change)["since"]
    claude_chat(page.home, "later", site, {"a": text("a"), "b": None}, _at(since, 2))
    got = ask(page, change, **query(site))
    assert got.status_code == 200, got.text
    body = got.json()
    assert set(body) == {"client", "chat", "rows", "counts", "complete"}
    assert set(body["chat"]) == {"chat", "date", "started_by", "model", "window"}
    assert body["chat"]["chat"] == "later" and body["client"] == "claude_code"
    assert body["rows"] == [row("b", words.SEEN_NAME_ONLY)]
    assert body["counts"] is None and body["complete"] is True
    # Never "restored", and no state of the change itself.
    assert "estored" not in got.text and "verified" not in got.text.lower()


def test_a_mixed_result_gives_each_skill_its_own_word(page):
    home = page.home
    site = _setup(page)
    change = _switch(page, "claude_code", ["a", "b", "c"])
    since = _offer(page, change)["since"]
    at = _at(since, 2)
    claude_chat(home, "later", site, {"a": text("a"), "b": None, "c": text("c")}, at)
    # c's file changed after that list was sent: its side cannot be told.
    after = datetime.fromisoformat(since).timestamp() + 600
    skill(home / ".claude/skills", "c", text("c"), when=after)
    body = ask(page, change, **query(site)).json()
    assert body["rows"] == [
        row("a", words.SEEN_FULL),
        row("b", words.SEEN_NAME_ONLY),
        row("c", words.SEEN_UNKNOWN, words.UNKNOWN_FILE_CHANGED),
    ]


def test_a_skill_turned_off_is_not_listed_in_a_whole_list(page):
    site = _setup(page)
    change = _switch(page, "claude_code", ["b"], state="off")
    since = _offer(page, change)["since"]
    claude_chat(page.home, "later", site, {"a": text("a")}, _at(since, 2))
    assert ask(page, change, **query(site)).json()["rows"] == [row("b", words.SEEN_NOT_LISTED)]


def test_a_codex_skill_missing_from_its_list_is_unknown(page):
    home = page.home
    site = project(home)
    path = skill(home / ".agents/skills", "c", text("c")).resolve()
    skill(home / ".agents/skills", "d", text("d"))
    page.post("/api/rescan", headers=POST)
    change = _switch(page, "codex", ["d"], state="off")
    offer = _offer(page, change)
    assert offer["clients"] == ["codex"]
    chat = codex_chat(home, "x", site, [f"- c: {text('c')} (file: {path})"], _at(offer["since"], 2))
    body = ask(page, change, **query(site, chat, "codex")).json()
    assert body["rows"] == [row("d", words.SEEN_UNKNOWN, words.UNKNOWN_LIST_INCOMPLETE)]
    assert body["complete"] is False


def test_a_limit_change_gives_the_counts_of_the_new_list(page):
    site = _setup(page)
    change = _limit(page)
    offer = _offer(page, change)
    assert (offer["skills"], offer["limit"]) == ([], True)
    sent = {"a": text("a"), "b": None, "c": None}
    claude_chat(page.home, "later", site, sent, _at(offer["since"], 2))
    body = ask(page, change, **query(site)).json()
    assert body["rows"] == []
    assert body["counts"] == {words.SEEN_FULL: 1, words.SEEN_NAME_ONLY: 2}


# A chat that does not qualify: 409 with what was observed


def test_an_older_chat_with_newer_activity_does_not_count(page):
    """The list was sent before the change; the person typed in that chat after it."""
    home = page.home
    site = _setup(page)
    change = _switch(page, "claude_code", ["b"])
    since = _offer(page, change)["since"]
    before, after = _at(since, -60), _at(since, 30)
    entries = [
        list_entry(["a", "b"], f"- a: {text('a')}\n- b: {text('b')}", folder=site, at=before),
        assistant(),
        turn("human", folder=site, at=before),
        turn("human", folder=site, at=after),
        assistant(),
    ]
    stamp = datetime.fromisoformat(since).timestamp() + 1800
    write_chat(home, "p", "later", entries, stamp)  # the file is newer than the change too
    unavailable(ask(page, change, **query(site)), words.CHECK_NO_NEW_LIST)


def test_a_file_touched_after_the_change_with_an_older_list(page):
    site = _setup(page)
    change = _switch(page, "claude_code", ["b"])
    since = _offer(page, change)["since"]
    path = claude_chat(page.home, "later", site, {"a": text("a")}, _at(since, -5))
    touched = datetime.fromisoformat(since).timestamp() + 3600
    os.utime(path, (touched, touched))
    unavailable(ask(page, change, **query(site)), words.CHECK_NO_NEW_LIST)


def test_a_chat_with_no_skill_list(page):
    home = page.home
    site = _setup(page)
    change = _switch(page, "claude_code", ["b"])
    since = _offer(page, change)["since"]
    at = _at(since, 2)
    write_chat(home, "p", "later", [turn("human", folder=site, at=at), assistant()], 0)
    unavailable(ask(page, change, **query(site)), words.CHECK_NO_LIST)


def test_no_chat(page):
    site = _setup(page)
    change = _switch(page, "claude_code", ["b"])
    unavailable(ask(page, change, **query(site, "gone")), words.PAIR_NO_CHAT)


def test_a_chat_of_another_project(page):
    home = page.home
    site = _setup(page)
    other = project(home, "other/site")
    page.post("/api/rescan", headers=POST)
    change = _switch(page, "claude_code", ["b"])
    since = _offer(page, change)["since"]
    claude_chat(home, "later", other, {"b": None}, _at(since, 2))
    unavailable(ask(page, change, **query(site)), words.PAIR_NO_CHAT)


def test_a_change_in_one_project_is_checked_only_there(page):
    home = page.home
    site = _setup(page)
    other = project(home, "other/place")
    (Path(site) / ".claude").mkdir()  # Claude Code ran there once
    page.post("/api/rescan", headers=POST)
    change = _switch(page, "claude_code", ["b"], site=site)
    offer = _offer(page, change)
    assert offer["project"] == pid(site)
    claude_chat(home, "later", site, {"a": text("a"), "b": None}, _at(offer["since"], 2))
    assert ask(page, change, **query(site)).status_code == 200
    unavailable(ask(page, change, **query(other)), words.CHECK_OTHER_PROJECT)


def test_a_different_client(page):
    home = page.home
    site = _setup(page)
    change = _switch(page, "claude_code", ["b"])
    since = _offer(page, change)["since"]
    path = skill(home / ".agents/skills", "b", text("b")).resolve()
    chat = codex_chat(home, "x", site, [f"- b: {text('b')} (file: {path})"], _at(since, 2))
    unavailable(ask(page, change, **query(site, chat, "codex")), words.CHECK_OTHER_CLIENT)
    # A Claude Code id that is a Codex log: not a chat of this client.
    unavailable(ask(page, change, **query(site, chat)), words.PAIR_NO_CHAT)
    refused(ask(page, change, **query(site, client="vim")))


def test_a_client_turned_off_since(page):
    home = page.home
    site = project(home)
    path = skill(home / ".agents/skills", "d", text("d")).resolve()
    page.post("/api/rescan", headers=POST)
    change = _switch(page, "codex", ["d"], state="off")
    since = _offer(page, change)["since"]
    chat = codex_chat(home, "x", site, [f"- d: {text('d')} (file: {path})"], _at(since, 2))
    assert ask(page, change, **query(site, chat, "codex")).status_code == 200
    set_client(home, "codex", False)
    page.post("/api/rescan", headers=POST)
    unavailable(ask(page, change, **query(site, chat, "codex")), words.PAIR_CLIENT_OFF)


def _install_tidy(page, renamed=None) -> tuple[str, str]:
    """The catalog's `tidy` copied into Claude Code's folder (Cursor reads it too); with
    `renamed`, its SKILL.md says that `name:` while its folder stays `tidy`. The project's
    folder and the change's id."""
    home = page.home
    site = project(home)
    if renamed:
        md = home / ".claude/plugins/marketplaces/claude-plugins-official"
        md = md / "plugins/toolbox/skills/tidy/SKILL.md"
        md.write_text(md.read_text().replace("name: tidy", f"name: {renamed}"))
    page.post("/api/rescan", headers=POST)
    body = {"action": "skill.install", "targets": [{"client": "claude_code"}]}
    body["params"] = {"skill": TIDY}
    change = page.post("/api/changes/preview", json=body, headers=POST).json()["id"]
    assert page.post(f"/api/changes/{change}/apply", headers=POST).json()["state"] == "verified"
    return site, change


def test_an_added_skill_is_offered_for_the_clients_whose_chats_kitden_reads(tmp_path, monkeypatch):
    page = install_client(tmp_path, monkeypatch)
    try:
        site, change = _install_tidy(page)
        offer = _offer(page, change)
        assert (offer["clients"], offer["skills"], offer["copied"], offer["project"]) == (
            ["claude_code"],
            ["tidy"],
            ["tidy"],
            None,
        )
        claude_chat(page.home, "later", site, {"tidy": None}, _at(offer["since"], 2))
        got = ask(page, change, **query(site))
        assert got.json()["rows"] == [row("tidy", words.SEEN_NAME_ONLY)]
        unavailable(ask(page, change, **query(site, client="cursor")), words.PAIR_NOT_READ)
    finally:
        page.__exit__(None, None, None)


def test_a_copy_listed_by_another_name_is_unknown_never_not_listed(tmp_path, monkeypatch):
    """Claude Code lists a skill by its `name:`; the change knows only the folder's name."""
    page = install_client(tmp_path, monkeypatch)
    try:
        site, change = _install_tidy(page, renamed="tidy-up")
        offer = _offer(page, change)
        assert offer["copied"] == ["tidy"]
        sent = {"tidy-up": text("tidy-up"), "other": None}
        claude_chat(page.home, "later", site, sent, _at(offer["since"], 2))
        body = ask(page, change, **query(site)).json()
        assert body["complete"] is True
        assert body["rows"] == [row("tidy", words.SEEN_UNKNOWN, words.UNKNOWN_NO_MATCH)]
    finally:
        page.__exit__(None, None, None)


def _kept(home, change, time):
    """A verified change as Kitden keeps it: its record and its log line, read at start."""
    store = ChangeStore(data_dir(home))
    store.save(change.id, _record(change))
    steps = [{"client": s.client, "name": s.name, "scope": str(s.scope)} for s in change.steps]
    line = {"id": change.id, "time": time, "action": change.action, "state": "verified"}
    store.log(line | {"target": change.target, "rows": None, "steps": steps})


def test_a_change_for_every_project_but_one_is_not_checked_in_that_one(tmp_path):
    """`others`: the change goes to every project but the picked one, whose own definition wins
    there (views/review.py change_target). The page offers no such skill change today, so the
    record is written as Kitden keeps it."""
    home = make_home(tmp_path, "claude_code/2.1.283", "codex/0.159.2")
    site, other = project(home), project(home, "other/place")
    skill(home / ".claude/skills", "b", text("b"))
    edit = FileEdit(str(home / ".claude/settings.json"), "json", ("skillOverrides", "b"), "off")
    step = Step(client="claude_code", scope=Scope.USER, name="b", edit=edit)
    target = {"scope": "others", "project": site, "others_unchanged": False}
    change = Change("skill.rule", ChangeState.VERIFIED, steps=[step], target=target)
    since = "2026-12-01T10:00:05+00:00"
    _kept(home, change, since)
    page = _client(tmp_path, home)
    try:
        offer = _offer(page, change.id)
        assert (offer["project"], offer["not_in"]) == (None, pid(site))
        at = _at(since, 2)
        claude_chat(home, "later", site, {"b": text("b")}, at)
        claude_chat(home, "there", other, {"a": text("a")}, at, slug="q")
        unavailable(ask(page, change.id, **query(site)), words.CHECK_NOT_THIS_PROJECT)
        got = ask(page, change.id, **query(other, "there"))
        assert got.status_code == 200, got.text
        assert got.json()["rows"] == [row("b", words.SEEN_NOT_LISTED)]
    finally:
        page.__exit__(None, None, None)


@pytest.mark.parametrize(
    ("offset", "counts"),
    [(0, False), (0.5, False), (0.999, False), (1, True), (2, True)],
)
def test_a_list_in_the_second_of_the_verification_does_not_count(page, offset, counts):
    """`since` is written to the second: a list in that second may have come before the
    change was written."""
    site = _setup(page)
    change = _switch(page, "claude_code", ["b"])
    since = _offer(page, change)["since"]
    when = datetime.fromisoformat(since) + timedelta(seconds=offset)
    at = when.strftime("%Y-%m-%dT%H:%M:%S.") + f"{when.microsecond // 1000:03d}Z"
    claude_chat(page.home, "later", site, {"b": None}, at)
    got = ask(page, change, **query(site))
    if counts:
        assert got.status_code == 200, got.text
    else:
        unavailable(got, words.CHECK_NO_NEW_LIST)


# The comparison's rule: a chat is checked only when the comparison would read it


def _later(page, site, change, *entries):
    """The chat `later`: `entries`, then a reply and a turn typed in `site`, all after the
    change."""
    at = _at(_offer(page, change)["since"], 2)
    tail = [assistant(), turn("human", folder=site, at=at)]
    stamp = datetime.fromisoformat(at).timestamp()
    write_chat(page.home, "p", "later", [*entries, *tail], stamp)


def test_a_list_that_names_a_skill_with_no_line_is_not_checked(page):
    site = _setup(page)
    change = _switch(page, "claude_code", ["b"])
    at = _at(_offer(page, change)["since"], 2)
    _later(page, site, change, list_entry(["a", "b"], f"- a: {text('a')}", folder=site, at=at))
    # Picked from this project's list: the chat is there, its list is what Kitden cannot read.
    unavailable(ask(page, change, **query(site)), words.CHECK_NO_LIST)


@pytest.mark.parametrize("line", ["- b:", "- b:   "])
def test_a_colon_with_no_text_is_not_checked(page, line):
    site = _setup(page)
    change = _switch(page, "claude_code", ["b"])
    at = _at(_offer(page, change)["since"], 2)
    content = f"- a: {text('a')}\n{line}"
    _later(page, site, change, list_entry(["a", "b"], content, folder=site, at=at))
    unavailable(ask(page, change, **query(site)), words.CHECK_NO_LIST)


def test_a_chat_whose_lists_came_from_two_folders_is_not_checked(page):
    """A full list in the project, then one from another folder that adds b."""
    home = page.home
    site = _setup(page)
    other = project(home, "other/place")
    page.post("/api/rescan", headers=POST)
    change = _switch(page, "claude_code", ["b"])
    since = _offer(page, change)["since"]
    full = list_entry(["a"], f"- a: {text('a')}", folder=site, at=_at(since, 2))
    added = list_entry(["b"], "- b", folder=other, at=_at(since, 3), isInitial=False)
    _later(page, site, change, full, added)
    unavailable(ask(page, change, **query(site)), words.PAIR_FOLDERS)


def test_two_logs_with_one_id_are_not_checked(page):
    """Which file the chat is is not known: the newest is no proof."""
    site = _setup(page)
    change = _switch(page, "claude_code", ["b"])
    since = _offer(page, change)["since"]
    claude_chat(page.home, "later", site, {"b": None}, _at(since, 2))
    claude_chat(page.home, "later", site, {"b": text("b")}, _at(since, 3), slug="q")
    unavailable(ask(page, change, **query(site)), words.PAIR_NO_CHAT)


def test_codex_a_skill_whose_file_is_gone_is_unknown_never_full(page):
    """The text was sent at Codex's 1,024 cap, which Context reads as whole; without the
    chat's own file the check does not."""
    home = page.home
    site = project(home)
    path = skill(home / ".agents/skills", "d", text("d")).resolve()
    page.post("/api/rescan", headers=POST)
    change = _switch(page, "codex", ["d"], state="off")
    since = _offer(page, change)["since"]
    path.unlink()
    line = "- d: " + "w" * 1024 + f" (file: {path})"
    chat = codex_chat(home, "x", site, [line], _at(since, 2))
    got = ask(page, change, **query(site, chat, "codex"))
    assert got.status_code == 200, got.text
    assert got.json()["rows"] == [row("d", words.SEEN_UNKNOWN, words.UNKNOWN_NO_FILE)]


# The change itself


def test_undo_during_a_check(page, monkeypatch):
    site = _setup(page)
    change = _switch(page, "claude_code", ["b"])
    since = _offer(page, change)["since"]
    claude_chat(page.home, "later", site, {"b": None}, _at(since, 2))
    assert ask(page, change, **query(site)).status_code == 200
    undone = page.post(f"/api/changes/{change}/undo", headers=POST)
    assert undone.json()["state"] == "undone"
    log = (data_dir(page.home) / "changes.log").read_bytes()
    unavailable(ask(page, change, **query(site)), words.CHECK_NOT_IN_PLACE)
    # The Undo stays as it was: nothing logged or changed by the check.
    assert (data_dir(page.home) / "changes.log").read_bytes() == log
    assert _offer(page, change) is None


def test_a_change_that_is_not_a_skill_change(page):
    """An MCP server removed from Codex: no chat check, though it is verified."""
    site = _setup(page)
    servers = page.get("/api/items", params={"client": "codex", "kind": "mcp_server"}).json()
    neon = next(i["id"] for i in servers if i["name"] == "neon")
    request = {
        "id": "r1",
        "kind": "mcp.remove_direct",
        "title": "Remove neon",
        "targets": [{"item": neon}],
    }
    change = _apply(page, request)
    assert _offer(page, change) is None
    unavailable(ask(page, change, **query(site, client="codex")), words.CHECK_NOT_OFFERED)


def test_a_previewed_change_is_not_in_place(page):
    site = _setup(page)
    item = _item(page, "claude_code", "b")
    request = {
        "id": "r1",
        "kind": "skill.rule",
        "title": "Switch",
        "targets": [{"client": "claude_code", "item": item}],
        "params": {"scope": "all", "state": "off"},
    }
    change = page.post("/api/batch/preview", json={"requests": [request]}, headers=POST).json()
    unavailable(ask(page, change["id"], **query(site)), words.CHECK_NOT_IN_PLACE)


def test_an_unknown_change(page):
    site = _setup(page)
    refused(ask(page, "20261201T000000Z-ffffff", **query(site)), 404, "Unknown change.")


@pytest.mark.parametrize("field", ("client", "project", "chat"))
def test_each_field_missing_empty_or_repeated(page, field):
    site = _setup(page)
    change = _switch(page, "claude_code", ["b"])
    good = query(site)
    refused(ask(page, change, **{k: v for k, v in good.items() if k != field}))
    refused(ask(page, change, **{**good, field: [good[field], good[field]]}))
    refused(ask(page, change, **{**good, field: ""}))


def test_a_malformed_chat_id_or_a_path(page):
    home = page.home
    site = _setup(page)
    change = _switch(page, "claude_code", ["b"])
    for bad in ("p/later", "../later", "..", "a\x00b", "a" * 300, str(home), "~/.claude"):
        got = ask(page, change, **{**query(site), "chat": bad})
        refused(got)
        assert bad not in got.text


def test_an_unknown_project(page):
    site = _setup(page)
    change = _switch(page, "claude_code", ["b"])
    for wanted in ("all", site, "x" * 300):
        got = ask(page, change, **{**query(site), "project": wanted})
        refused(got, 404, "Unknown project.")


# Nothing private, nothing written, never Apply or Undo


def test_nothing_private_in_any_answer_or_log(tmp_path, caplog):
    caplog.set_level(logging.DEBUG)
    page = _client(tmp_path / f"t-{MARKER}")
    try:
        home = page.home
        site = project(home)
        said = f"Secret {MARKER} text."
        skill(home / ".claude/skills", "a", said)
        skill(home / ".claude/skills", "b", said)
        page.post("/api/rescan", headers=POST)
        change = _switch(page, "claude_code", ["b"])
        since = _offer(page, change)["since"]
        at = _at(since, 2)
        prompt = turn("human", folder=site, at=at) | {
            "message": {"role": "user", "content": MARKER},
            "madeUp": MARKER,
        }
        entry = list_entry(["a", "b"], f"- a: {said}\n- b", folder=site, at=at)
        write_chat(home, "p", "later", [entry | {"extra": MARKER}, assistant(), prompt], 100)
        answers = [
            ask(page, change, **query(site)),
            ask(page, change, **query(site, "gone")),
            ask(page, change, **query(site, f"{MARKER}x")),
            ask(page, change, **{**query(site), "chat": f"{MARKER}/x"}),
            ask(page, change, **{**query(site), "project": MARKER}),
            ask(page, f"{MARKER}-id", **query(site)),
        ]
        assert [a.status_code for a in answers] == [200, 409, 409, 422, 404, 404]
        for answer in answers:
            assert MARKER not in answer.text
            assert str(home) not in answer.text
        server = [r for r in caplog.records if not r.name.startswith("httpx")]
        assert all(MARKER not in r.getMessage() for r in server)
    finally:
        page.__exit__(None, None, None)


def test_nothing_is_written_and_apply_or_undo_never_runs(page, monkeypatch):
    site = _setup(page)
    change = _switch(page, "claude_code", ["b"])
    since = _offer(page, change)["since"]
    claude_chat(page.home, "later", site, {"b": None}, _at(since, 2))
    before = _snapshot(page.home)
    kept = _own_files(data_dir(page.home))
    calls = []
    for verb in ("apply", "undo", "cancel", "preview"):
        monkeypatch.setattr(Engine, verb, lambda *a, verb=verb, **k: calls.append(verb))
    for given in (query(site), query(site, "gone"), {"client": "x"}, query(site, "x/y")):
        ask(page, change, **given)
    ask(page, "20261201T000000Z-ffffff", **query(site))
    page.get("/api/changes")
    assert ask(page, change, **query(site)).status_code == 200
    assert calls == []
    assert _snapshot(page.home) == before
    assert _own_files(data_dir(page.home)) == kept


def test_a_post_to_the_check_is_no_change_action(page):
    site = _setup(page)
    change = _switch(page, "claude_code", ["b"])
    log = (data_dir(page.home) / "changes.log").read_bytes()
    got = page.post(f"/api/changes/{change}/chat", headers=POST, params=query(site))
    assert got.status_code == 404
    assert (data_dir(page.home) / "changes.log").read_bytes() == log


def test_reading_the_changes_page_writes_nothing(page):
    _setup(page)
    change = _switch(page, "claude_code", ["b"])
    kept = _own_files(data_dir(page.home))
    assert _offer(page, change) is not None
    assert _own_files(data_dir(page.home)) == kept
    assert json.dumps(page.get("/api/changes").json())  # still reads


def test_the_policy_files_say_what_the_check_asks_and_answers():
    root = Path(__file__).parents[2]
    request = (
        "The request holds the change's id, the client, the project's id and the chat's log file"
        " name."
    )
    answer = "and each skill the change named with how the list showed it, or for a limit change"
    menu = "On Context, and in an applied change's Details on Changes, the chat list shows"
    dated = "The answer holds the chat's log file name, the time of the skill list read,"
    for name in ("PRIVACY.md", "plugins/kitden/README.md"):
        text = " ".join((root / name).read_text().split())
        assert request in text, name
        assert answer in text, name
        assert menu in text, name
        assert dated in text, name


# Each client's own steps, and the changed skill's own file


def _tray(page, *requests) -> str:
    """Preview and Apply several tray rows as one change; its id."""
    rows = [{"id": f"r{i}", "title": "Row", **r} for i, r in enumerate(requests)]
    answer = page.post("/api/batch/preview", json={"requests": rows}, headers=POST)
    assert answer.status_code == 200, answer.text
    change = answer.json()["id"]
    applied = page.post(f"/api/changes/{change}/apply", headers=POST)
    assert applied.json()["state"] == "verified", applied.text
    return change


def _rule_row(page, client, name, state):
    item = _item(page, client, name)
    params = {"scope": "all", "state": state}
    return {"kind": "skill.rule", "targets": [{"client": client, "item": item}], "params": params}


def test_a_tray_for_two_clients_checks_each_client_only_for_its_own_rows(page):
    """Claude Code's b to Name only, Codex's d off and Claude Code's limit, in one Apply. Each
    client has its own skill of the other's name."""
    home = page.home
    site = _setup(page, names=("b", "d"))
    skill(home / ".agents/skills", "b", text("b"))
    path = skill(home / ".agents/skills", "d", text("d")).resolve()
    page.post("/api/rescan", headers=POST)
    limit = {"kind": "skill.limit", "targets": [{"client": "claude_code"}]}
    change = _tray(
        page,
        _rule_row(page, "claude_code", "b", "name-only"),
        _rule_row(page, "codex", "d", "off"),
        limit | {"params": {"fraction": 0.015}},
    )
    offer = _offer(page, change)
    assert offer["clients"] == ["claude_code", "codex"]
    at = _at(offer["since"], 2)
    claude_chat(home, "later", site, {"b": None, "d": text("d")}, at)
    got = ask(page, change, **query(site)).json()
    assert got["rows"] == [row("b", words.SEEN_NAME_ONLY)]
    assert got["counts"] == {words.SEEN_FULL: 1, words.SEEN_NAME_ONLY: 1}
    bpath = (home / ".agents/skills/b/SKILL.md").resolve()
    lines = [f"- b: {text('b')} (file: {bpath})", f"- d: {text('d')} (file: {path})"]
    chat = codex_chat(home, "x", site, lines, at)
    got = ask(page, change, **query(site, chat, "codex")).json()
    assert got["rows"] == [row("d", words.SEEN_FULL)]
    assert got["counts"] is None


def _codex_off(page, site) -> tuple[str, str]:
    """The user's Codex skill d turned off; the change's id and its verified time."""
    skill(page.home / ".agents/skills", "d", text("d"))
    page.post("/api/rescan", headers=POST)
    change = _switch(page, "codex", ["d"], state="off")
    return change, _offer(page, change)["since"]


def test_codex_a_line_that_names_another_file_is_not_the_changed_skill(page):
    home = page.home
    site = project(home)
    change, since = _codex_off(page, site)
    other = skill(Path(site) / ".agents/skills", "d", text("d")).resolve()
    chat = codex_chat(home, "x", site, [f"- d: {text('d')} (file: {other})"], _at(since, 2))
    got = ask(page, change, **query(site, chat, "codex"))
    assert got.json()["rows"] == [row("d", words.SEEN_UNKNOWN, words.UNKNOWN_SOURCE_CHANGED)]


def test_codex_a_line_that_names_the_changed_file_keeps_its_word(page):
    home = page.home
    site = project(home)
    change, since = _codex_off(page, site)
    mine = (home / ".agents/skills/d/SKILL.md").resolve()
    chat = codex_chat(home, "x", site, [f"- d: (file: {mine})"], _at(since, 2))
    got = ask(page, change, **query(site, chat, "codex"))
    assert got.json()["rows"] == [row("d", words.SEEN_NAME_ONLY)]


def test_a_copy_whose_name_is_another_skills_line_is_not_matched(tmp_path, monkeypatch):
    """The copy says `name: tidy-up`; the list's `tidy` is some other skill."""
    page = install_client(tmp_path, monkeypatch)
    try:
        site, change = _install_tidy(page, renamed="tidy-up")
        since = _offer(page, change)["since"]
        sent = {"tidy-up": None, "tidy": None}
        claude_chat(page.home, "later", site, sent, _at(since, 2))
        body = ask(page, change, **query(site)).json()
        assert body["rows"] == [row("tidy", words.SEEN_UNKNOWN, words.UNKNOWN_NO_MATCH)]
    finally:
        page.__exit__(None, None, None)


def test_a_removed_skill_whose_name_stays_in_the_project_is_not_matched(tmp_path):
    """The user's b removed; the project keeps its own b, which the later list shows."""
    home = make_home(tmp_path, "claude_code/2.1.283", "codex/0.159.2")
    site = project(home)
    skill(Path(site) / ".claude/skills", "b", text("b"))
    gone = str(home / ".claude/skills/b")
    removal = FolderRemoval(path=gone, readers=["claude_code"])
    step = Step(client="claude_code", scope=Scope.USER, name="b", removal=removal)
    target = {"scope": "all", "project": None, "others_unchanged": False}
    change = Change("skill.remove", ChangeState.VERIFIED, steps=[step], target=target)
    since = "2026-12-01T10:00:05+00:00"
    _kept(home, change, since)
    page = _client(tmp_path, home)
    try:
        claude_chat(home, "later", site, {"b": text("b")}, _at(since, 2))
        got = ask(page, change.id, **query(site))
        assert got.json()["rows"] == [row("b", words.SEEN_UNKNOWN, words.UNKNOWN_NO_MATCH)]
    finally:
        page.__exit__(None, None, None)


# A change written inside one checkout


def _linked(home, site) -> str:
    """A linked git worktree of `site`, as git keeps it."""
    (Path(site) / ".git/worktrees/x").mkdir(parents=True)
    tree = home / "trees/x"
    tree.mkdir(parents=True)
    (tree / ".git").write_text(f"gitdir: {site}/.git/worktrees/x\n")
    (Path(site) / ".git/worktrees/x/gitdir").write_text(f"{tree}/.git\n")
    return str(tree)


def test_a_change_in_one_checkout_is_not_checked_in_a_linked_one(page):
    home = page.home
    site = _setup(page)
    (Path(site) / ".claude").mkdir()
    tree = _linked(home, site)
    page.post("/api/rescan", headers=POST)
    change = _switch(page, "claude_code", ["b"], site=site)
    at = _at(_offer(page, change)["since"], 2)
    claude_chat(home, "tree", tree, {"a": text("a")}, at, slug="t")
    unavailable(ask(page, change, **query(site, "tree")), words.CHECK_NOT_THIS_PROJECT)
    claude_chat(home, "later", site, {"a": text("a"), "b": None}, at)
    assert ask(page, change, **query(site)).json()["rows"] == [row("b", words.SEEN_NAME_ONLY)]


def test_a_change_to_the_users_own_files_is_checked_in_a_linked_checkout(page):
    home = page.home
    site = _setup(page)
    tree = _linked(home, site)
    page.post("/api/rescan", headers=POST)
    change = _switch(page, "claude_code", ["b"])
    at = _at(_offer(page, change)["since"], 2)
    claude_chat(home, "tree", tree, {"a": text("a"), "b": None}, at, slug="t")
    got = ask(page, change, **query(site, "tree"))
    assert got.json()["rows"] == [row("b", words.SEEN_NAME_ONLY)]


def test_a_chat_whose_full_lists_came_from_two_folders_is_not_checked(page):
    """A full list in another folder, then a full list in the project: the last one does not
    make the chat the project's alone."""
    home = page.home
    site = _setup(page)
    other = project(home, "other/place")
    page.post("/api/rescan", headers=POST)
    change = _switch(page, "claude_code", ["b"])
    since = _offer(page, change)["since"]
    there = list_entry(["a"], f"- a: {text('a')}", folder=other, at=_at(since, 2))
    here = list_entry(["a", "b"], f"- a: {text('a')}\n- b", folder=site, at=_at(since, 3))
    _later(page, site, change, there, assistant(), here)
    unavailable(ask(page, change, **query(site)), words.PAIR_FOLDERS)


# How a Codex list is read


def _codex_log(home, site, text_, at, name="x") -> str:
    """A Codex chat whose developer message is `text_`, parts split at `|||`."""
    parts = [{"type": "input_text", "text": t} for t in text_.split("|||")]
    payload = {"type": "message", "role": "developer", "content": parts}
    message = {"timestamp": at, "type": "response_item", "payload": payload}
    stamp = datetime.fromisoformat(at).timestamp()
    write_log(home / ".codex", name, [meta(folder=site), codex_turn(), message], stamp)
    return f"rollout-{name}"


def test_codex_a_skill_line_after_the_block_is_not_read(page):
    home = page.home
    site = project(home)
    change, since = _codex_off(page, site)
    mine = (home / ".agents/skills/d/SKILL.md").resolve()
    after = f"<skills_instructions>\n</skills_instructions>\n- d: {text('d')} (file: {mine})"
    chat = _codex_log(home, site, after, _at(since, 2))
    unavailable(ask(page, change, **query(site, chat, "codex")), words.CHECK_NO_LIST)


def test_codex_a_list_with_a_line_kitden_cannot_read_gives_no_word(page):
    """A whole line for d, and a second line of d Kitden cannot read."""
    home = page.home
    site = project(home)
    change, since = _codex_off(page, site)
    mine = (home / ".agents/skills/d/SKILL.md").resolve()
    lines = [f"- d: {text('d')} (file: {mine})", f"- d: Other. (file: {mine}) and more"]
    chat = codex_chat(home, "x", site, lines, _at(since, 2))
    got = ask(page, change, **query(site, chat, "codex"))
    assert got.json()["rows"] == [row("d", words.SEEN_UNKNOWN, words.UNKNOWN_LIST_INCOMPLETE)]


def test_codex_two_blocks_that_disagree_about_a_skill_give_no_word(page):
    home = page.home
    site = project(home)
    change, since = _codex_off(page, site)
    mine = (home / ".agents/skills/d/SKILL.md").resolve()
    one = f"<skills_instructions>\n- d: {text('d')} (file: {mine})\n</skills_instructions>"
    two = f"<skills_instructions>\n- d: (file: {mine})\n</skills_instructions>"
    chat = _codex_log(home, site, f"{one}|||{two}", _at(since, 2))
    got = ask(page, change, **query(site, chat, "codex"))
    assert got.json()["rows"] == [row("d", words.SEEN_UNKNOWN, words.UNKNOWN_REPEATED)]


def _compared(page, site, left, right):
    params = {"client": "codex", "project": pid(site), "left": left, "right": right}
    got = page.get("/api/context/compare", params=params)
    assert got.status_code == 200, got.text
    return got.json()["rows"]


@pytest.mark.parametrize("name", ["d", "plug:d", "my skill"])
def test_the_comparison_reads_a_name_with_a_lost_line_as_unknown(page, name):
    """A plugin's skill keeps its `plugin:` part; a name may hold spaces."""
    home = page.home
    site = project(home)
    mine = skill(home / ".agents/skills", "d", text("d")).resolve()
    page.post("/api/rescan", headers=POST)
    whole = [f"- {name}: {text('d')} (file: {mine})"]
    codex_chat(home, "x", site, whole, "2026-12-01T10:00:00.000Z")
    lost = [*whole, f"- {name}: Other. (file: {mine}) and more"]
    codex_chat(home, "y", site, lost, "2026-12-01T11:00:00.000Z")
    [only] = _compared(page, site, "rollout-x", "rollout-y")
    assert only["name"] == name
    assert only["right"] == {"word": words.SEEN_UNKNOWN, "reason": words.UNKNOWN_REPEATED}
    assert only["left"]["word"] == words.SEEN_FULL


@pytest.mark.parametrize("name", ["d", "plug:d", "my skill"])
def test_a_healthy_codex_pair_still_compares(page, name):
    home = page.home
    site = project(home)
    mine = skill(home / ".agents/skills", "d", text("d")).resolve()
    page.post("/api/rescan", headers=POST)
    whole = [f"- {name}: {text('d')} (file: {mine})", f"- other: (file: {mine}) and more"]
    codex_chat(home, "x", site, whole[:1], "2026-12-01T10:00:00.000Z")
    codex_chat(home, "y", site, whole, "2026-12-01T11:00:00.000Z")
    [only] = _compared(page, site, "rollout-x", "rollout-y")
    assert (only["left"]["word"], only["right"]["word"]) == (words.SEEN_FULL, words.SEEN_FULL)


def test_the_answer_shows_the_time_of_the_list_it_was_read_from(page):
    """A chat typed in before the change, whose full list came after it (resumed)."""
    home = page.home
    site = _setup(page)
    change = _switch(page, "claude_code", ["b"])
    since = _offer(page, change)["since"]
    before, after = _at(since, -60), _at(since, 2)
    entries = [
        turn("human", folder=site, at=before),
        list_entry(["a", "b"], f"- a: {text('a')}\n- b", folder=site, at=after),
        assistant(),
    ]
    write_chat(home, "p", "later", entries, datetime.fromisoformat(after).timestamp())
    got = ask(page, change, **query(site)).json()
    assert got["chat"]["date"] == _when(after, clock=True)[0]
    assert got["chat"]["date"] != _when(before, clock=True)[0]


# A description with a YAML comment after it


def _commented(folder, name) -> Path:
    path = folder / name / "SKILL.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\nname: {name}\ndescription: {text(name)}  # a note\n---\nBody.\n")
    os.utime(path, (BEFORE, BEFORE))
    return path


def test_a_comment_after_a_description_is_no_part_of_it(page):
    home = page.home
    site = _setup(page, names=("a", "b"))
    _commented(home / ".claude/skills", "c")
    page.post("/api/rescan", headers=POST)
    change = _switch(page, "claude_code", ["c"], state="off")
    since = _offer(page, change)["since"]
    sent = {"a": text("a"), "b": text("b"), "c": text("c")}
    claude_chat(home, "later", site, sent, _at(since, 2))
    assert ask(page, change, **query(site)).json()["rows"] == [row("c", words.SEEN_FULL)]


def test_codex_a_comment_after_a_description_is_no_part_of_it(page):
    home = page.home
    site = project(home)
    path = _commented(home / ".agents/skills", "d").resolve()
    page.post("/api/rescan", headers=POST)
    change = _switch(page, "codex", ["d"], state="off")
    since = _offer(page, change)["since"]
    chat = codex_chat(home, "x", site, [f"- d: {text('d')} (file: {path})"], _at(since, 2))
    got = ask(page, change, **query(site, chat, "codex"))
    assert got.json()["rows"] == [row("d", words.SEEN_FULL)]
