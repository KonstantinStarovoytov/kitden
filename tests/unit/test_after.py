"""The review's first line: what each client shows after the change (feature 004)."""

import os
from dataclasses import replace

import pytest

from kitden.changes.json_splice import ABSENT
from kitden.model import (
    Change,
    Client,
    ClientStatus,
    FileEdit,
    FolderCopy,
    Item,
    ItemKind,
    Scope,
    Source,
    SourceKind,
    Step,
)
from kitden.views.after import _had_on, after_words
from kitden.views.inventory import Inventory


def plugin(client, name, path):
    source = Source(kind=SourceKind.FILE, path=path, owner_client=client)
    return Item(client=client, kind=ItemKind.PLUGIN, name=name, source=source, scope=Scope.USER)


def step(client, name):
    edit = FileEdit(path=f"/h/{client}/settings.json", fmt="json", key=("plugins", name), after=0)
    return Step(client=client, scope=Scope.USER, name=name, edit=edit)


def inventory(*items):
    clients = [Client(id=c, display_name=c, status=ClientStatus.FOUND) for c in ("claude_code",)]
    return Inventory(clients=clients, items=list(items))


def test_a_local_entry_counts_in_a_project_recorded_through_a_link(tmp_path):
    # Preview pins a command's folder to its real path; the project key is as recorded.
    website = tmp_path / "work/website"
    website.mkdir(parents=True)
    link = tmp_path / "website-link"
    link.symlink_to(website)
    key = ("projects", str(link), "mcpServers", "files")
    edit = FileEdit(path="/h/.claude.json", fmt="json", key=key, after=ABSENT, before={})
    local = Step("claude_code", Scope.LOCAL, "files", edit=edit, cwd=os.path.realpath(website))
    change = Change(action="gateway.move", steps=[local])
    assert _had_on(change, "files", str(link)) == {"claude_code"}
    assert _had_on(change, "files", None) == set()


def test_turning_off_a_plugin_says_off():
    inv = inventory(plugin("claude_code", "notes@official", "/h/a.json"))
    change = Change(action="plugin.disable", steps=[step("claude_code", "notes@official")])
    assert after_words(change, inv) == [{"client": "claude_code", "state": "off", "word": "Off"}]


def test_turning_off_one_of_two_copies_says_loads_once():
    inv = inventory(
        plugin("claude_code", "notes@official", "/h/a.json"),
        plugin("claude_code", "notes@other", "/h/b.json"),
    )
    change = Change(action="plugin.disable", steps=[step("claude_code", "notes@official")])
    assert after_words(change, inv) == [
        {"client": "claude_code", "state": "on", "word": "Loads once"}
    ]


def test_one_entry_per_client_even_with_two_steps():
    inv = inventory()
    change = Change(
        action="setup_server.update",
        steps=[step("claude_code", "agentsetup"), step("claude_code", "kitden")],
    )
    assert after_words(change, inv) == [{"client": "claude_code", "state": "on", "word": "Updated"}]


def test_cursor_gets_a_plugin_only_through_claude_code():
    change = Change(action="plugin.install", steps=[step("codex", "notes@official")])
    assert after_words(change, inventory(), cursor_imports=True) == [
        {"client": "codex", "state": "on", "word": "On"}
    ]


def test_a_skill_a_client_loads_from_a_plugin_counts_whatever_the_path(tmp_path):
    # The review reads the source folder by its real path; the skill list may name a link.
    real = tmp_path / "real/skills/a"
    real.mkdir(parents=True)
    (tmp_path / "link").symlink_to(tmp_path / "real")
    readers = ["claude_code", "cursor"]
    copy = FolderCopy(source=str(real), target="/h/.claude/skills/a", readers=readers)
    change = Change(
        action="plugin.skills",
        steps=[Step(client="claude_code", scope=Scope.USER, name="a", copy=copy)],
    )
    skills = [{"path": str(tmp_path / "link/skills/a"), "installed": {"cursor": "Via plugin"}}]
    assert after_words(change, inventory(), skills=skills) == [
        {"client": "claude_code", "state": "on", "word": "On"},
        {
            "client": "cursor",
            "state": "on",
            "word": "Loads twice",
            "note": "Cursor reads two folders that hold this skill, so it loads the skill twice.",
        },
    ]


def _move_change(home, monkeypatch, *wanted):
    from kitden.changes.backup import ChangeStore
    from kitden.changes.engine import Engine
    from kitden.gateways import data_dir
    from kitden.views.inventory import build_inventory
    from tests.unit.test_local_gateway_move import FakeClaude, move

    change = Engine(ChangeStore(data_dir(home)), run=FakeClaude(home)).preview(
        "gateway.move", move(home, *wanted)
    )
    return change, build_inventory(home)


def test_a_remote_move_says_kitden_asked_the_server_once(tmp_path, monkeypatch):
    from tests.unit.test_local_gateway_move import add_claude, new_home

    home = new_home(tmp_path)
    monkeypatch.setattr("kitden.changes.actions.access_needed", lambda url, headers: "open")
    add_claude(home, "linear", {"type": "http", "url": "https://linear.invalid/mcp"})
    change, inv = _move_change(home, monkeypatch, ("claude_code", "linear"))
    note = after_words(change, inv, home=home)[0]["note"]
    assert "Kitden asked linear once whether it needs a sign-in." in note
    assert note.index("asked linear") < note.index("Applies to new sessions.")


def test_an_update_move_names_the_kept_switches(tmp_path, monkeypatch):
    import json

    from tests.unit.test_local_gateway_move import add_claude, gateway_file, new_home, write_json

    home = new_home(tmp_path)
    files = {"command": "npx", "args": ["files-mcp"]}
    write_json(gateway_file(home), {"servers": {"files": files}, "rules": {}})
    add_claude(home, "files", {"type": "stdio", **files})
    user = json.loads((home / ".claude/settings.json").read_text())
    user["permissions"] = {"deny": ["mcp__files__write"]}
    write_json(home / ".claude/settings.json", user)
    change, inv = _move_change(home, monkeypatch, ("claude_code", "files"))
    note = after_words(change, inv, home=home)[0]["note"]
    assert "keeps its" in note and "do not carry over" in note


GUARANTEE = "For a real guarantee, give github a token that can only read."


def _strict_note(tmp_path, monkeypatch, on, tools, off=()):
    """The strict switch's line for github, which knows `tools` (a list of names, or True for
    list_issues alone); `off` are tools turned off for all projects."""
    from kitden.local_gateway.settings import save_tools
    from kitden.local_gateway.views import strict_steps
    from kitden.views.inventory import build_inventory
    from tests.unit.test_local_gateway_move import gateway_file, new_home, tool, write_json
    from tests.unit.test_local_gateway_views import KITDEN, add_entry

    names = ["list_issues"] if tools is True else list(tools or [])
    home = new_home(tmp_path)
    add_entry(home, "cursor", "kitden", {"command": KITDEN, "args": ["mcp"]})
    rules = {} if on else {"global": {"github": {"mode": "strict"}}}
    if off:
        rules = {"global": {"github": {"tools": dict.fromkeys(off, "off")}}}
    write_json(gateway_file(home), {"servers": {"github": {"command": "npx"}}, "rules": rules})
    if names:
        save_tools(home, "github", [tool(n) for n in names])
    params = {"server": "github", "state": "on" if on else "off"}
    steps = strict_steps(home, params, {"github": [tool(n) for n in names]} if names else {})
    change = Change(action="gateway.strict", steps=steps)
    return after_words(change, build_inventory(home), home=home)[0]["note"]


def test_strict_on_names_the_tools_it_keeps_on(tmp_path, monkeypatch):
    note = _strict_note(tmp_path, monkeypatch, True, ["list_issues", "search"])
    assert note.startswith(
        "Strict mode on for github: a new tool waits until you turn it on. "
        "Keeps on: list_issues, search."
    )
    assert note.endswith(
        "a call already running is not stopped. The client shows the new list in a new session."
    )
    assert note == (
        "Strict mode on for github: a new tool waits until you turn it on. Keeps on: "
        f"list_issues, search. {GUARANTEE} A tool turned off is refused at once; a call "
        "already running is not stopped. The client shows the new list in a new session."
    )


def test_strict_on_keeps_off_what_is_off_for_all_projects(tmp_path, monkeypatch):
    note = _strict_note(tmp_path, monkeypatch, True, ["list_issues", "merge_pr"], off=["merge_pr"])
    assert "Keeps on: list_issues." in note and "merge_pr" not in note
    # Nothing left on: the line names no tools.
    none = _strict_note(tmp_path / "none", monkeypatch, True, ["merge_pr"], off=["merge_pr"])
    assert none.startswith(
        f"Strict mode on for github: a new tool waits until you turn it on. {GUARANTEE}"
    )
    assert "Keeps on" not in none


def test_strict_off_says_a_tool_without_a_rule_is_on(tmp_path, monkeypatch):
    note = _strict_note(tmp_path, monkeypatch, False, True)
    assert note.startswith("Strict mode off for github: a tool without a rule is on.")
    assert note.endswith("Applies to new sessions.")


def test_strict_on_without_a_tool_list_says_its_tools_show_as_off(tmp_path, monkeypatch):
    note = _strict_note(tmp_path, monkeypatch, True, False)
    assert note.startswith(
        f"Strict mode on for github: its tools show as off until you turn them on. {GUARANTEE}"
    )


def test_a_move_with_a_codex_allowlist_says_strict_mode_not_server_off(tmp_path, monkeypatch):
    from kitden.local_gateway.settings import save_tools
    from tests.unit.test_local_gateway_move import add_codex, new_home, tool

    home = new_home(tmp_path)
    add_codex(home, "github", 'command = "npx"\nenabled_tools = ["list_issues"]')
    save_tools(home, "github", [tool("list_issues"), tool("create_issue")])
    change, inv = _move_change(home, monkeypatch, ("codex", "github"))
    note = after_words(change, inv, home=home)[0]["note"]
    assert "Strict mode on for github" in note
    assert "github will be off" not in note and "github stays off" not in note
    assert "is on only in" not in note
    assert "will offer its tools through Kitden" in note
    assert "Keeps on: list_issues." in note
    # The tools it keeps on are not servers the gateway had already.
    assert "in the Kitden gateway already" not in note


def _rule_note(tmp_path, monkeypatch, on):
    from kitden.local_gateway.settings import rule_step
    from kitden.views.inventory import build_inventory
    from tests.unit.test_local_gateway_move import gateway_file, new_home, write_json
    from tests.unit.test_local_gateway_views import KITDEN, add_entry

    home = new_home(tmp_path)
    add_entry(home, "cursor", "kitden", {"command": KITDEN, "args": ["mcp"]})
    write_json(gateway_file(home), {"servers": {"github": {"command": "npx"}}, "rules": {}})
    step = rule_step(home, None, "github", "list_issues", "on" if on else "off")
    change = Change(action="gateway.rule", steps=[step])
    return after_words(change, build_inventory(home), home=home)[0]["note"]


def test_a_rule_says_a_tool_turned_off_is_refused_at_once(tmp_path, monkeypatch):
    note = _rule_note(tmp_path, monkeypatch, False)
    assert note == (
        "list_issues of github will be off in all projects. A tool turned off is refused at "
        "once; a call already running is not stopped. The client shows the new list in a new "
        "session."
    )
    assert "Applies to new sessions." not in note


def test_turning_off_several_tools_names_them_and_says_names_are_a_guess(tmp_path, monkeypatch):
    from kitden.local_gateway.settings import save_tools
    from kitden.local_gateway.views import rules_steps
    from kitden.views.inventory import build_inventory
    from tests.unit.test_local_gateway_move import gateway_file, new_home, tool, write_json
    from tests.unit.test_local_gateway_views import KITDEN, add_entry

    home = new_home(tmp_path)
    add_entry(home, "cursor", "kitden", {"command": KITDEN, "args": ["mcp"]})
    write_json(gateway_file(home), {"servers": {"github": {"command": "npx"}}, "rules": {}})
    names = ["create_issue", "delete_issue", "merge_pr"]
    save_tools(home, "github", [tool(n) for n in names])
    params = {"server": "github", "tools": names, "state": "off", "project": None}
    change = Change(action="gateway.rules", steps=rules_steps(home, params, {}))
    words = after_words(change, build_inventory(home), home=home)
    assert words[0]["state"] == "off"
    assert words[0]["note"] == (
        "3 tools of github will be off in all projects: create_issue, delete_issue, merge_pr. "
        "Hints come from the server and names are a guess; check the list. "
        f"{GUARANTEE} "
        "A tool turned off is refused at once; a call already running is not stopped. The "
        "client shows the new list in a new session."
    )


def test_turning_off_tools_for_all_projects_names_projects_that_keep_them_on(tmp_path, monkeypatch):
    from pathlib import Path

    from kitden.local_gateway.settings import save_tools
    from kitden.local_gateway.views import rules_steps
    from kitden.views.inventory import build_inventory
    from tests.unit.test_local_gateway_move import gateway_file, new_home, tool, write_json
    from tests.unit.test_local_gateway_views import KITDEN, add_entry

    home = new_home(tmp_path)
    add_entry(home, "cursor", "kitden", {"command": KITDEN, "args": ["mcp"]})
    inventory = build_inventory(home)
    website = next(p.path for p in inventory.projects if Path(p.path).name == "website")
    rules = {"projects": {website: {"github": {"tools": {"create_issue": "on"}}}}}
    write_json(gateway_file(home), {"servers": {"github": {"command": "npx"}}, "rules": rules})
    names = ["create_issue", "delete_issue"]
    save_tools(home, "github", [tool(n) for n in names])
    params = {"server": "github", "tools": names, "state": "off", "project": None}
    change = Change(action="gateway.rules", steps=rules_steps(home, params, {}))
    note = after_words(change, inventory, home=home)[0]["note"]
    assert note.startswith(
        "2 tools of github will be off in all projects: create_issue, delete_issue. "
        "They stay on for create_issue in website, which has its own rule. "
        "Hints come from the server"
    )


def imported(name):
    """A Claude Code plugin Cursor loads from Claude Code's install record."""
    source = Source(
        kind=SourceKind.OTHER_CLIENT_FOLDER, path="/h/i.json", owner_client="claude_code"
    )
    return Item(client="cursor", kind=ItemKind.PLUGIN, name=name, source=source, scope=Scope.USER)


def test_removing_one_of_two_claude_code_copies_says_cursor_keeps_the_other():
    inv = inventory(
        plugin("claude_code", "x@a", "/h/a.json"),
        plugin("claude_code", "x@b", "/h/a.json"),
        imported("x@a"),
        imported("x@b"),
    )
    change = Change(action="plugin.remove", steps=[step("claude_code", "x@a")])
    # The Undo limit is the review's lede (views/review.py), not a chip's note.
    assert after_words(change, inv, cursor_imports=True) == [
        {"client": "claude_code", "state": "on", "word": "Loads once"},
        {
            "client": "cursor",
            "state": "on",
            "word": "Loads once",
            "note": "Cursor loads Claude Code's plugins, so it loses this copy and keeps "
            "the other Claude Code copy.",
        },
    ]
    # With a copy of its own, Cursor keeps that one.
    own = plugin("cursor", "x@cursor-public", "/h/c.json")
    words = after_words(
        change,
        inventory(plugin("claude_code", "x@a", "/h/a.json"), imported("x@a"), own),
        cursor_imports=True,
    )
    assert words[1]["note"].endswith("keeps its own.")


@pytest.mark.parametrize("scope", [Scope.USER, Scope.PROJECT])
def test_add_missing_names_cursor_for_a_claude_code_plugin(scope):
    added = replace(step("claude_code", "notes@official"), scope=scope)
    change = Change(action="project.align", steps=[added])
    assert after_words(change, inventory(), cursor_imports=True) == [
        {"client": "claude_code", "state": "on", "word": "On"},
        {
            "client": "cursor",
            "state": "on",
            "word": "On",
            "note": "Cursor loads Claude Code's plugins, so it gets this one too.",
        },
    ]
    assert after_words(change, inventory()) == [
        {"client": "claude_code", "state": "on", "word": "On"}
    ]


def test_removing_a_project_plugin_names_cursor_when_it_has_it_there():
    web = "/h/work/web"
    here = replace(imported("x@a"), scope=Scope.PROJECT, project=web)
    gone = replace(step("claude_code", "x@a"), scope=Scope.PROJECT, cwd=web)
    change = Change(action="plugin.remove", steps=[gone])

    def cursor_says(*items, **kwargs):
        words = after_words(change, inventory(*items), **{"cursor_imports": True, **kwargs})
        return [(e["word"], e["note"]) for e in words if e["client"] == "cursor"]

    loses = "Cursor loads Claude Code's plugins, so it loses "
    assert cursor_says(here) == [("Removed", loses + "this one too.")]
    # The user install of the same plugin loads there again.
    other = loses + "this copy and keeps the other Claude Code copy."
    assert cursor_says(here, imported("x@a")) == [("Loads once", other)]
    # A copy of its own in that project only.
    own = replace(plugin("cursor", "x@cursor", "/h/c"), scope=Scope.PROJECT, project=web)
    assert cursor_says(here, own) == [("Loads once", loses + "this copy and keeps its own.")]
    # Cursor does not have it there, or does not import.
    assert cursor_says(imported("x@a")) == []
    assert cursor_says(replace(here, project="/h/work/other")) == []
    assert cursor_says(here, cursor_imports=False) == []


def test_a_project_copy_meets_the_copies_of_its_own_project(tmp_path):
    atlas, web = str(tmp_path / "work/atlas"), str(tmp_path / "work/web")

    def cursor_copy(project):
        path = f"{project}/.agents/skills/a/SKILL.md"
        source = Source(kind=SourceKind.FILE, path=path, owner_client="shared")
        return Item(
            client="cursor",
            kind=ItemKind.SKILL,
            name="a",
            source=source,
            scope=Scope.PROJECT,
            project=project,
        )

    # The copy names its project; its folder may sit at any depth inside it.
    target = f"{atlas}/one/two/skills/a"
    readers = ["claude_code", "cursor"]
    copy = FolderCopy(
        source=f"{atlas}/.agents/skills/a", target=target, readers=readers, project=atlas
    )
    change = Change(
        action="skill.install",
        steps=[Step(client="claude_code", scope=Scope.PROJECT, name="a", copy=copy)],
    )
    twice = after_words(change, inventory(cursor_copy(atlas)), skills=[])
    assert twice[-1]["word"] == "Loads twice"
    # A copy another project has is not met.
    once = after_words(change, inventory(cursor_copy(web)), skills=[])
    assert once[-1] == {"client": "cursor", "state": "on", "word": "On"}


def server(client, name, via=None):
    source = Source(kind=SourceKind.FILE, path=f"/h/{client}.json", owner_client=client)
    return Item(
        client=client,
        kind=ItemKind.MCP_SERVER,
        name=name,
        source=source,
        scope=Scope.USER,
        via_gateway=via,
    )
