"""The Changes page's entries: one per change, from the log lines and the records (Phase 7)."""

import json
from datetime import datetime
from types import SimpleNamespace

import pytest

from kitden.changes.json_splice import ABSENT
from kitden.gateways import data_dir
from kitden.model import (
    LINK_SKILL,
    Change,
    ChangeState,
    FileEdit,
    FolderCopy,
    FolderRemoval,
    Item,
    ItemKind,
    Project,
    Scope,
    SkillLink,
    Source,
    SourceKind,
    Step,
)
from kitden.views.changes_view import (
    _map,
    _skill_steps,
    _technical,
    change_entries,
    chat_reach,
)
from tests.unit.test_api_batch import (
    POST,
    _apply,
    _hold,
    _ids,
    _move,
    _page,
    _preview,
    _projects,
    _remove,
    _rule,
)
from tests.unit.test_gateway_access import add_pencil

RESTORED = "The original settings were restored."
NO_ENGINE = SimpleNamespace(changes={})
NO_ITEMS = SimpleNamespace(items=[])


def _line(change_id, time, state, **fields):
    return {
        "id": change_id,
        "time": time,
        "action": "mcp.remove_direct",
        "state": state,
        "error": None,
        "target": None,
        "rows": None,
        "steps": [{"client": "codex", "name": "neon", "scope": "user", "path": "/h/.codex/c"}],
        **fields,
    }


def _entries(*lines):
    """Entries from log lines given oldest first; the log reads newest first."""
    return change_entries(list(reversed(lines)), NO_ENGINE, NO_ITEMS)


def _day(time):
    return datetime.fromisoformat(time).astimezone().date().isoformat()


def test_one_entry_per_change_with_its_history_in_order():
    a, b = "20261026T091500Z-aaaaaa", "20261027T140200Z-bbbbbb"
    entries = _entries(
        _line(a, "2026-10-26T09:15:30+00:00", "verified"),
        _line(b, "2026-10-27T14:02:10+00:00", "verified"),
        _line(a, "2026-10-27T15:00:00+00:00", "undone"),
    )
    # Newest first by when each change was made; the later Undo does not move it.
    assert [e["id"] for e in entries] == [b, a]
    old = entries[1]
    assert (old["time"], old["state"]) == ("2026-10-26T09:15:30+00:00", "undone")
    assert old["day"] == _day("2026-10-26T09:15:30+00:00")
    # The preview time is the change's id; then each logged state in order.
    assert old["history"] == [
        {"time": "2026-10-26T09:15:00+00:00", "state": "previewed"},
        {"time": "2026-10-26T09:15:30+00:00", "state": "verified"},
        {"time": "2026-10-27T15:00:00+00:00", "state": "undone"},
    ]
    assert old["title_parts"]["action"] == "mcp.remove_direct"
    assert old["title_parts"]["steps"] == [
        {"client": "codex", "name": "neon", "scope": "user", "reaches": None, "keeps": None}
    ]
    assert old["clients"] == ["codex"] and old["project"] is None


def test_a_several_row_change_is_titled_by_its_rows():
    rule = {"kind": "gateway.rule", "detail": ""}
    rows = [
        {**rule, "id": "r1", "title": "Turn off slow", "project": "/h/w", "steps": [0]},
        {**rule, "id": "r2", "title": "Turn off fast", "project": None, "steps": [1]},
    ]
    [entry] = _entries(
        _line(
            "20261027T140200Z-cccccc",
            "2026-10-27T14:02:10+00:00",
            "verified",
            action="batch",
            rows=rows,
        )
    )
    # The page titles it "Turn off slow and 1 more" (parts.js changeTitle); Details list each.
    assert entry["rows"] == [{"title": "Turn off slow"}, {"title": "Turn off fast"}]
    assert entry["title_parts"]["action"] == "batch"
    assert entry["title_parts"]["rows"] == entry["rows"]


def test_backup_words_follow_the_state():
    cases = [
        ("verified", None, "kept"),
        ("undo_blocked", "/h/x changed after the change was applied", "kept"),
        ("undone", None, "back"),
        ("restored", f"it failed. {RESTORED}", "back"),
        ("restored", "it failed. `claude mcp add` failed; neon was not put back.", "kept"),
        ("stale", "/h/x changed since preview", "none"),
        ("cancelled", None, "none"),
    ]
    for n, (state, error, words) in enumerate(cases):
        made = f"20261027T1402{n:02}Z-dddddd"
        line = _line(made, "2026-10-27T14:03:00+00:00", state, error=error)
        assert _entries(line)[0]["backup"] == words, state


def test_takes_effect_is_per_client_from_restart_notes():
    steps = [
        {"client": "codex", "name": "a", "scope": "user", "restart_note": "Restart Codex."},
        {"client": "codex", "name": "b", "scope": "user", "restart_note": "Restart Codex."},
        {"client": "kitden", "name": "a", "scope": "user", "restart_note": None},
        {"client": "claude_code", "name": "a", "scope": "user", "restart_note": "New session."},
    ]
    line = _line("20261027T140200Z-eeeeee", "2026-10-27T14:02:10+00:00", "verified", steps=steps)
    [entry] = _entries(line)
    assert entry["takes_effect"] == [
        {"client": "claude_code", "note": "New session."},
        {"client": "codex", "note": "Restart Codex."},
    ]
    assert entry["clients"] == ["claude_code", "codex"]
    # A change that wrote nothing needs nothing done.
    stale = _line("20261027T140300Z-ffffff", "2026-10-27T14:03:10+00:00", "stale", steps=steps)
    assert _entries(stale)[0]["takes_effect"] == []


def _log(home):
    path = data_dir(home) / "changes.log"
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_a_new_change_keeps_its_request_and_an_old_one_has_no_redo(tmp_path):
    with _page(tmp_path) as page:
        projects = _projects(page)
        rows = [_rule("a", "read_file"), _rule("b", "write_file", project=projects["work/website"])]
        rows[1]["picked"] = projects["work/website"]
        change = _preview(page, *rows).json()
        assert _apply(page, change["id"]).json()["state"] == "verified"
        # The tray rows' bodies, as the tray sends them again: Redo… adds them back.
        request = [
            {"action": "gateway.rule", "targets": [], "params": rows[0]["params"], "picked": None},
            {
                "action": "gateway.rule",
                "targets": [],
                "params": rows[1]["params"],
                "picked": projects["work/website"],
            },
        ]
        record = data_dir(page.home) / "changes" / change["id"] / "change.json"
        assert json.loads(record.read_text())["request"] == request
        assert _log(page.home)[-1]["request"] == request
        entry = page.get("/api/changes").json()[0]
        assert (entry["id"], entry["redo"]) == (change["id"], request)
        # After Undo, the tray takes the bodies back as they are.
        assert _apply(page, change["id"], "undo").json()["state"] == "undone"
        again = _preview(
            page,
            *[
                {
                    "id": f"r{n}",
                    "kind": b["action"],
                    "title": "Again",
                    "targets": b["targets"],
                    "params": b["params"],
                    "picked": b["picked"],
                }
                for n, b in enumerate(entry["redo"])
            ],
        )
        assert again.status_code == 200, again.text
        page.post(f"/api/changes/{again.json()['id']}/cancel", headers=POST)
        # A line from before Kitden kept requests reads as before, with no Redo….
        old = {k: v for k, v in _log(page.home)[-2].items() if k != "request"}
        old["id"] = "20261001T090000Z-0a0a0a"
        with (data_dir(page.home) / "changes.log").open("a") as log:
            log.write(json.dumps(old) + "\n")
        entries = page.get("/api/changes").json()
        gone = next(e for e in entries if e["id"] == old["id"])
        assert gone["redo"] is None and gone["state"] == "verified"
        assert gone["title_parts"]["action"] == "batch"


def test_map_target_and_gone_for_a_removed_item(tmp_path):
    with _page(tmp_path) as page:
        rule = _preview(page, _rule("a", "read_file")).json()
        _apply(page, rule["id"])
        n8n = _ids(page, "cursor")["n8n"]
        removal = _preview(page, _remove("b", n8n)).json()
        _apply(page, removal["id"])

        def map_of(change_id):
            return next(e for e in page.get("/api/changes").json() if e["id"] == change_id)["map"]

        tool = {"view": "gateway", "sel": "tool:files/read_file", "gone": False}
        assert map_of(rule["id"]) == tool
        assert map_of(removal["id"]) == {"view": "gateway", "sel": None, "gone": True}
        _apply(page, removal["id"], "undo")
        assert map_of(removal["id"]) == {"view": "gateway", "sel": "mcp_server:n8n", "gone": False}


def test_map_target_of_several_rows(tmp_path):
    with _page(tmp_path) as page:
        two = _preview(page, _rule("a", "read_file"), _rule("b", "write_file")).json()
        _apply(page, two["id"])
        n8n = _ids(page, "cursor")["n8n"]
        mixed = _preview(page, _rule("c", "search_files"), _remove("d", n8n)).json()
        _apply(page, mixed["id"])
        maps = {e["id"]: e["map"] for e in page.get("/api/changes").json()}
    # Every row is about files: the server. A rule and a removal touch two things: none.
    assert maps[two["id"]] == {"view": "gateway", "sel": "mcp_server:files", "gone": False}
    assert maps[mixed["id"]] is None


def test_several_rows_map_to_one_item_only_when_every_row_names_one():
    n8n = SimpleNamespace(id="i1", kind=ItemKind.MCP_SERVER, name="n8n")
    inventory = SimpleNamespace(items=[n8n])
    remove = {"action": "mcp.remove_direct", "targets": [{"item": "i1"}], "params": {}}
    connect = {"action": "setup_server.register", "targets": [{"client": "cursor"}], "params": {}}
    assert _map(None, [remove, connect], 2, inventory) is None
    # Two rows about the one item still map to it.
    target = {"view": "gateway", "sel": "mcp_server:n8n", "gone": False}
    assert _map(None, [remove, remove], 2, inventory) == target


def test_a_rule_on_codexs_own_skill_names_the_built_in_card():
    def skill(kind, path, project=None):
        source = Source(kind=kind, path=path, owner_client="codex")
        scope = Scope.PROJECT if project else Scope.USER
        return Item("codex", ItemKind.SKILL, "skill-creator", source, scope, project=project)

    own = skill(SourceKind.BUILT_IN, "/h/.codex/skills/.system/skill-creator/SKILL.md")
    copy = skill(SourceKind.FOLDER, "/w/atlas/.agents/skills/skill-creator/SKILL.md", "/w/atlas")

    def rule(*items):
        targets = [{"item": i.id} for i in items]
        return [{"action": "skill.disable", "targets": targets, "params": {}}]

    built_in = {"view": "library", "sel": "built_in:skill-creator", "gone": False}
    assert _map(None, rule(own), 1, SimpleNamespace(items=[own])) == built_in
    both = SimpleNamespace(items=[own, copy])
    assert _map(None, rule(own), 1, both) == built_in
    assert _map(None, rule(copy), 1, both) == {**built_in, "sel": "skill:skill-creator"}
    # Two cards: none.
    assert _map(None, rule(own, copy), 1, both) is None


def test_a_preview_keeps_its_row_titles_and_details_with_secrets_hidden(tmp_path):
    with _page(tmp_path) as page:
        n8n = _ids(page, "cursor")["n8n"]
        row = {**_remove("a", n8n, title="Remove n8n ghp_SENTINEL_SECRET_ROW1")}
        row["detail"] = "From Cursor ghp_SENTINEL_SECRET_ROW2"
        change = _preview(page, row).json()
        # Applied with no titles from the tray: the record keeps the preview's own.
        assert _apply(page, change["id"]).json()["state"] == "verified"
        record = data_dir(page.home) / "changes" / change["id"] / "change.json"
        [kept] = json.loads(record.read_text())["rows"]
    assert (kept["title"], kept["detail"]) == ("Remove n8n [secret]", "From Cursor [secret]")
    assert "SENTINEL" not in record.read_text()


def test_a_kitden_gateway_server_that_left_is_gone(tmp_path):
    with _page(tmp_path) as page:
        _hold(page.home, "extra", ["ping"])
        row = {"id": "a", "kind": "gateway.remove", "title": "Remove extra"}
        removal = _preview(page, {**row, "params": {"server": "extra"}})
        assert removal.status_code == 200, removal.text
        assert _apply(page, removal.json()["id"]).json()["state"] == "verified"
        entry = page.get("/api/changes").json()[0]
    assert entry["map"] == {"view": "gateway", "sel": "mcp_server:extra", "gone": True}


def test_a_tray_change_keeps_the_titles_shown_at_apply(tmp_path):
    with _page(tmp_path) as page:
        n8n = _ids(page, "cursor")["n8n"]
        rows = [_rule("a", "read_file"), _remove("b", n8n, title="New change")]
        change = _preview(page, *rows).json()
        titles = ["Turn off read_file of files", "Remove n8n from Cursor ghp_SENTINEL_SECRET_ROW1"]
        applied = page.post(
            f"/api/changes/{change['id']}/apply", json={"titles": titles}, headers=POST
        )
        assert applied.json()["state"] == "verified"
        record = data_dir(page.home) / "changes" / change["id"] / "change.json"
        kept = [r["title"] for r in json.loads(record.read_text())["rows"]]
        assert kept == ["Turn off read_file of files", "Remove n8n from Cursor [secret]"]
        assert [r["title"] for r in _log(page.home)[-1]["rows"]] == kept
        assert page.get("/api/changes").json()[0]["rows"] == [{"title": t} for t in kept]
        # A list that does not fit the rows changes nothing.
        other = _preview(page, _rule("c", "write_file"), _rule("d", "search_files")).json()
        page.post(f"/api/changes/{other['id']}/apply", json={"titles": ["One"]}, headers=POST)
        record = data_dir(page.home) / "changes" / other["id"] / "change.json"
        kept = [r["title"] for r in json.loads(record.read_text())["rows"]]
        assert kept == ["Turn off write_file", "Turn off search_files"]


def _without(entry, key):
    return {k: v for k, v in entry.items() if k != key}


def test_entries_hold_no_paths_outside_technical(tmp_path):
    with _page(tmp_path) as page:
        projects = _projects(page)
        rule = _rule("a", "read_file", project=projects["work/website"])
        rows = [rule, _remove("b", _ids(page, "cursor")["n8n"])]
        change = _preview(page, *rows).json()
        assert _apply(page, change["id"]).json()["state"] == "verified"
        single = _preview(page, _rule("c", "write_file", project=projects["work/website"])).json()
        assert _apply(page, single["id"]).json()["state"] == "verified"
        entries = page.get("/api/changes").json()
    home = str(page.home)
    assert len(entries) == 2
    for entry in entries:
        assert home not in json.dumps(_without(entry, "technical")), entry["id"]
    by_id = {e["id"]: e for e in entries}
    tray, alone = by_id[change["id"]], by_id[single["id"]]
    assert all(p.startswith(home) for p in tray["technical"]["paths"])
    assert {p.rsplit("/", 1)[-1] for p in tray["technical"]["paths"]} >= {"mcp.json"}
    backups = tray["technical"]["backups"]
    assert backups and all(b.startswith(home) for b in backups)
    assert alone["project"] == "website"
    assert alone["title_parts"]["target"]["project"] == "website"
    assert alone["title_parts"]["rule"]["project"] == "website"


CURSOR_FILE = "/h/.cursor/mcp.json"


def _step_line(name, client="cursor"):
    return {"client": client, "name": name, "scope": "user", "path": CURSOR_FILE}


def _record(change_id, action, name, after, state="verified"):
    """A change's record with one step on Cursor's file: `after` ABSENT takes the entry out."""
    edit = FileEdit(path=CURSOR_FILE, fmt="json", key=("mcpServers", name), after=after)
    step = Step(client="cursor", scope=Scope.USER, name=name, edit=edit)
    return Change(action=action, state=ChangeState(state), id=change_id, steps=[step])


def _server(name, app=None, path=CURSOR_FILE):
    source = Source(kind=SourceKind.FILE, path=path, owner_client="cursor")
    return Item("cursor", ItemKind.MCP_SERVER, name, source, Scope.USER, app=app)


def _back(lines, records, items):
    """Each entry's `came_back`, by id; `lines` oldest first."""
    engine = SimpleNamespace(changes={r.id: r for r in records})
    entries = change_entries(list(reversed(lines)), engine, SimpleNamespace(items=items))
    return {e["id"]: e["came_back"] for e in entries}


def test_a_removed_server_that_is_there_again_came_back():
    a, b = "20261108T090000Z-aaaaaa", "20261108T100000Z-bbbbbb"
    remove = _line(a, "2026-11-08T09:00:10+00:00", "verified", steps=[_step_line("pencil")])
    removed = _record(a, "mcp.remove_direct", "pencil", ABSENT)
    pencil = _server("pencil", app="Pen")
    assert _back([remove], [removed], [pencil])[a] == [
        {"name": "pencil", "client": "cursor", "app": "Pen"}
    ]
    # Gone still, or back in another file: it did not come back.
    assert _back([remove], [removed], [])[a] == []
    assert _back([remove], [removed], [_server("pencil", path="/w/.cursor/mcp.json")])[a] == []
    # Undone: Kitden put it back itself.
    undone = {**remove, "time": "2026-11-08T09:30:00+00:00", "state": "undone"}
    assert _back([remove, undone], [removed], [pencil])[a] == []
    # A later Kitden change that adds it again is the latest: not came back. Undone, it counts
    # for nothing.
    add = _line(b, "2026-11-08T10:00:10+00:00", "verified", action="mcp.add")
    add["steps"] = [_step_line("pencil")]
    added = _record(b, "mcp.add", "pencil", {"command": "pencil-mcp"})
    assert _back([remove, add], [removed, added], [pencil]) == {a: [], b: []}
    add_undone = {**add, "time": "2026-11-08T10:30:00+00:00", "state": "undone"}
    back = _back([remove, add, add_undone], [removed, added], [pencil])
    assert back[a] == [{"name": "pencil", "client": "cursor", "app": "Pen"}]
    # Only a removal or a move counts; a change Kitden has no record of says nothing.
    other = _record(a, "client.disconnect", "pencil", ABSENT)
    assert _back([remove], [other], [pencil])[a] == []
    assert _back([remove], [], [pencil])[a] == []


def test_changes_and_overview_say_when_a_server_is_back(tmp_path):
    with _page(tmp_path) as page:
        add_pencil(page.home, "codex")
        page.post("/api/rescan", headers=POST)
        pencil = next(i for n, i in _ids(page, "codex").items() if n == "pencil")
        n8n = _ids(page, "cursor")["n8n"]
        removal = _preview(page, _remove("a", pencil)).json()
        assert _apply(page, removal["id"]).json()["state"] == "verified"
        move = _preview(page, _move("b", n8n)).json()
        assert _apply(page, move["id"]).json()["state"] == "verified"
        before = {e["id"]: e["came_back"] for e in page.get("/api/changes").json()}
        # Pen writes pencil again when it starts; something writes n8n back into Cursor.
        add_pencil(page.home, "codex")
        cursor = page.home / ".cursor/mcp.json"
        data = json.loads(cursor.read_text())
        data["mcpServers"]["n8n"] = {"command": "npx", "args": ["n8n-mcp"]}
        cursor.write_text(json.dumps(data))
        page.post("/api/rescan", headers=POST)
        after = {e["id"]: e["came_back"] for e in page.get("/api/changes").json()}
        cards = page.get("/api/overview").json()["cards"]
    assert before == {removal["id"]: [], move["id"]: []}
    assert after[removal["id"]] == [{"name": "pencil", "client": "codex", "app": "Pen"}]
    assert after[move["id"]] == [{"name": "n8n", "client": "cursor", "app": None}]
    back = {c["name"]: c for c in cards if " is back in " in c["name"]}
    assert back["pencil is back in Codex"]["line"] == "The Pen app wrote it again; change it there."
    n8n_card = back["n8n is back in Cursor"]
    assert n8n_card["line"] == "Something else on this computer wrote it again."
    assert (n8n_card["group"], n8n_card["clients"]) == ("attention", ["cursor"])
    assert n8n_card["action"] == {
        "label": "Open in Gateway",
        "go": {"view": "gateway", "sel": "direct:n8n"},
    }


# Check a new chat (plan F1): what an entry offers, from the record and the log alone

SITE = "/h/work/site"
MADE = "20261201T095900Z-a1a1a1"  # previewed at 09:59:00
APPLIED = "2026-12-01T10:00:02+00:00"
VERIFIED = "2026-12-01T10:00:05+00:00"
ALL = {"scope": "all", "project": None, "others_unchanged": False}
IN_SITE = {"scope": "project", "project": SITE, "others_unchanged": True}
CLAUDE_SETTINGS = "/h/.claude/settings.json"


def _skill_rule(name, client="claude_code", key="skillOverrides", path=CLAUDE_SETTINGS):
    edit = FileEdit(path=path, fmt="json", key=(key, name), after="off")
    return Step(client=client, scope=Scope.USER, name=name, edit=edit)


def _limit_step():
    edit = FileEdit(path=CLAUDE_SETTINGS, fmt="json", key=("skillListingBudgetFraction",), after=2)
    return Step(
        client="claude_code", scope=Scope.USER, name="skillListingBudgetFraction", edit=edit
    )


def _copy_step(name, project=None, readers=("claude_code", "cursor")):
    target = f"{project or '/h'}/.claude/skills/{name}"
    copy = FolderCopy(
        source=f"/h/src/{name}", target=target, readers=list(readers), project=project
    )
    scope = Scope.PROJECT if project else Scope.USER
    return Step(client="claude_code", scope=scope, name=name, copy=copy)


def _change(action, steps, state="verified", target=ALL, rows=None, change_id=MADE):
    return Change(
        action=action,
        state=ChangeState(state),
        id=change_id,
        steps=steps,
        target=target,
        rows=rows,
    )


def _lines(change, *states):
    """The log lines a change writes, oldest first: (state, time) pairs."""
    steps = [
        {"client": s.client, "name": s.name, "scope": str(s.scope), "reaches": None}
        for s in change.steps
    ]
    return [
        _line(
            change.id,
            time,
            state,
            action=change.action,
            target=change.target,
            rows=change.rows,
            steps=steps,
        )
        for state, time in states
    ]


def _offer(records, lines, projects=()):
    """Each entry's (chat_check, context_link), by id; `lines` oldest first."""
    engine = SimpleNamespace(changes={r.id: r for r in records})
    inventory = SimpleNamespace(items=[], projects=[Project(p, True) for p in projects])
    entries = change_entries(list(reversed(lines)), engine, inventory)
    return {e["id"]: (e["chat_check"], e["context_link"]) for e in entries}


def test_a_verified_skill_switch_is_offered_with_its_verified_time():
    change = _change("skill.rule", [_skill_rule("deploy")])
    lines = _lines(change, ("verified", VERIFIED))
    offer, link = _offer([change], lines)[MADE]
    assert offer == {
        "since": VERIFIED,
        "clients": ["claude_code"],
        "project": None,
        "not_in": None,
    }
    assert link is False
    # What each client's chats are checked for stays on the server.
    assert chat_reach(change)["claude_code"].names == ("deploy",)
    # Never the preview's time, which the id holds.
    assert not offer["since"].startswith("2026-12-01T09:59")


@pytest.mark.parametrize(
    "states",
    [
        (),  # previewed only: nothing logged
        (("stale", APPLIED),),
        (("cancelled", APPLIED),),
        (("restored", APPLIED),),  # failed, put back
        (("verified", VERIFIED), ("undone", "2026-12-01T11:00:00+00:00")),
        (("verified", VERIFIED), ("undo_blocked", "2026-12-01T11:00:00+00:00")),
    ],
)
def test_only_a_change_in_place_is_offered(states):
    last = states[-1][0] if states else "previewed"
    change = _change("skill.rule", [_skill_rule("deploy")], state=last)
    lines = _lines(change, *states)
    assert _offer([change], lines).get(MADE, (None, False)) == (None, False)


def test_after_redo_the_redos_own_verified_time():
    first = _change("skill.rule", [_skill_rule("deploy")], state="undone")
    redo = _change("skill.rule", [_skill_rule("deploy")], change_id="20261202T080000Z-b2b2b2")
    later = "2026-12-02T08:00:09+00:00"
    lines = [
        *_lines(first, ("verified", VERIFIED), ("undone", "2026-12-01T11:00:00+00:00")),
        *_lines(redo, ("verified", later)),
    ]
    offers = _offer([first, redo], lines)
    assert offers[MADE] == (None, False)
    assert offers[redo.id][0]["since"] == later


def test_an_mcp_change_is_not_offered():
    edit = FileEdit(path=CURSOR_FILE, fmt="json", key=("mcpServers", "neon"), after=ABSENT)
    change = _change("mcp.remove_direct", [Step("cursor", Scope.USER, "neon", edit=edit)])
    assert _offer([change], _lines(change, ("verified", VERIFIED)))[MADE] == (None, False)


def test_a_plugin_switched_in_a_project_names_no_skill_and_is_not_offered():
    step = _skill_rule("lint@tools", key="enabledPlugins")
    change = _change("skill.rule", [step], target=IN_SITE)
    assert _offer([change], _lines(change, ("verified", VERIFIED)), [SITE])[MADE] == (None, False)


def test_an_old_record_gets_the_link_to_context_only():
    change = _change("skill.rule", [_skill_rule("deploy")])
    lines = _lines(change, ("verified", VERIFIED))
    # No record kept (an old change, or its folder pruned).
    assert _offer([], lines)[MADE] == (None, True)
    # A log line from before Kitden kept where the steps go.
    old = [{**line, "target": None} for line in lines]
    assert _offer([_change("skill.rule", change.steps, target=None)], old)[MADE] == (None, True)
    # Steps in several projects: no one project to check.
    mixed = {"scope": "mixed", "project": None, "others_unchanged": False}
    many = _change("skill.rule", change.steps, target=mixed)
    assert _offer([many], _lines(many, ("verified", VERIFIED)))[MADE] == (None, True)
    # A project Kitden no longer knows.
    gone = _change("skill.rule", change.steps, target=IN_SITE)
    assert _offer([gone], _lines(gone, ("verified", VERIFIED)))[MADE] == (None, True)


def test_a_limit_change_is_offered_with_no_skill_named():
    change = _change("skill.limit", [_limit_step()])
    offer, _ = _offer([change], _lines(change, ("verified", VERIFIED)))[MADE]
    assert offer == {
        "since": VERIFIED,
        "clients": ["claude_code"],
        "project": None,
        "not_in": None,
    }
    reach = chat_reach(change)["claude_code"]
    assert (reach.names, reach.limit) == ((), True)


def test_a_skill_added_to_a_project_names_the_projects_id_and_its_readers():
    change = _change("skill.install", [_copy_step("deploy", SITE)], target=IN_SITE)
    offer, _ = _offer([change], _lines(change, ("verified", VERIFIED)), [SITE])[MADE]
    assert offer["project"] == Project(SITE, True).id
    # Cursor reads the folder, but Kitden does not read Cursor's chats: not offered.
    assert offer["clients"] == ["claude_code"]
    reach = chat_reach(change)["claude_code"]
    assert (reach.names, reach.copied) == (("deploy",), frozenset({"deploy"}))


def test_a_tray_change_offers_only_its_skill_rows():
    rows = [
        {"id": "r1", "kind": "skill.rule", "title": "Turn off deploy", "steps": [0]},
        {"id": "r2", "kind": "gateway.rule", "title": "Turn off read", "steps": [1]},
        {"id": "r3", "kind": "skill.limit", "title": "Limit", "steps": [2]},
    ]
    gateway = Step("kitden", Scope.USER, "files", edit=FileEdit("/h/k.json", "json", ("x",), 1))
    change = _change("batch", [_skill_rule("deploy"), gateway, _limit_step()], rows=rows)
    offer, _ = _offer([change], _lines(change, ("verified", VERIFIED)))[MADE]
    assert offer["clients"] == ["claude_code"]
    reach = chat_reach(change)["claude_code"]
    assert (reach.names, reach.limit) == (("deploy",), True)


def test_the_offer_holds_no_path():
    change = _change("skill.install", [_copy_step("deploy", SITE)], target=IN_SITE)
    offer, _ = _offer([change], _lines(change, ("verified", VERIFIED)), [SITE])[MADE]
    assert "/" not in json.dumps({k: v for k, v in offer.items() if k != "since"})


def test_a_change_for_every_project_but_one_names_that_one():
    """`others`: the picked project's own definition wins there, so the change does not
    reach it."""
    others = {"scope": "others", "project": SITE, "others_unchanged": False}
    change = _change("skill.rule", [_skill_rule("deploy")], target=others)
    offer, link = _offer([change], _lines(change, ("verified", VERIFIED)), [SITE])[MADE]
    assert (offer["project"], offer["not_in"], link) == (None, Project(SITE, True).id, False)


def test_a_change_that_reaches_only_cursor_is_not_offered():
    change = _change("skill.install", [_copy_step("deploy", readers=["cursor"])])
    assert _offer([change], _lines(change, ("verified", VERIFIED)))[MADE] == (None, False)


def test_a_removed_or_switched_skill_is_not_a_copy():
    removal = FolderRemoval(path="/h/.claude/skills/old", readers=["claude_code"])
    gone = Step(client="claude_code", scope=Scope.USER, name="old", removal=removal)
    change = _change("skill.remove", [gone])
    reach = chat_reach(change)["claude_code"]
    assert (reach.names, reach.copied) == (("old",), frozenset())


def test_a_verified_time_kitden_cannot_read_gives_the_link_only():
    change = _change("skill.rule", [_skill_rule("deploy")])
    lines = _lines(change, ("verified", "not a time"))
    assert _offer([change], lines)[MADE] == (None, True)


def test_the_link_of_an_added_skill_is_no_second_skill():
    link = SkillLink(SITE, "deploy", backup_path="/b/0-settings.local.json")
    step = Step("claude_code", Scope.PROJECT, "deploy", mechanism=LINK_SKILL, link=link)
    change = _change("skill.install", [_copy_step("deploy", SITE), step])
    assert _skill_steps(change) == [("skill.install", change.steps[0])]
    assert _technical([], change, None)["backups"] == ["/b/0-settings.local.json"]


@pytest.mark.parametrize("action", ["skill.link", "skill.unlink"])
def test_a_link_alone_offers_no_chat_check(action):
    link = SkillLink(SITE, "deploy", take=action == "skill.unlink")
    step = Step("claude_code", Scope.PROJECT, "deploy", mechanism=LINK_SKILL, link=link)
    change = _change(action, [step])
    assert _skill_steps(change) == []
    assert _offer([change], _lines(change, ("verified", VERIFIED)), [SITE])[MADE] == (None, False)
