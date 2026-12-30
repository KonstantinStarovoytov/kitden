"""Add what a project is missing: one review for every client (spec 3.5)."""

import json
import shutil
import sqlite3
import tomllib
from contextlib import closing

import pytest

from kitden.changes.align import align_steps
from kitden.clients.cursor import REACTIVE_KEY
from kitden.clients.entries import OWN_SIGN_IN
from kitden.demo import build_demo_home, demo_adapters, demo_build
from kitden.views.after import CURSOR_IMPORT
from kitden.views.inventory import build_inventory, default_adapters
from kitden.views.words import CODEX_PROJECT, PROJECT_TRUST, SHARED_PLACE
from tests.conftest import cursor_db, make_home, write_cursor_fixture_state
from tests.unit.test_api_changes import FakeClaude
from tests.unit.test_api_plugin_install import FakeCli
from tests.unit.test_catalog import add_marketplaces
from tests.unit.test_local_gateway_move import add_claude, add_codex
from tests.unit.test_local_gateway_views import POST, page_for, project_id
from tests.unit.test_read_codex import own_skills_home
from tests.unit.test_skills_catalog import add_skills_marketplace

MARKETPLACE = ".claude/plugins/marketplaces/claude-plugins-official/.claude-plugin/marketplace.json"


@pytest.fixture
def home(tmp_path, monkeypatch):
    home = make_home(tmp_path, "claude_code/2.1.283", "codex/0.159.2", "cursor/3.21.16")
    write_cursor_fixture_state(home)
    add_skills_marketplace(home)
    skills = json.loads((home / MARKETPLACE).read_text())["plugins"]
    add_marketplaces(home)
    # Both helpers write the same marketplace file: list the plugins of both.
    listed = json.loads((home / MARKETPLACE).read_text())
    listed["plugins"] += skills
    (home / MARKETPLACE).write_text(json.dumps(listed))
    config = home / ".codex/config.toml"
    config.write_text(config.read_text() + '\n[plugins."superpowers@team-mkt"]\nenabled = true\n')
    add_claude(home, "neon", {"type": "http", "url": "https://other.invalid/mcp"})
    add_claude(home, "shelled", {"type": "stdio", "command": "npx", "args": ["x", "${TOKEN}"]})
    return home


def runner(home):
    def run(command, cwd):
        return (FakeClaude(home) if command[1] == "mcp" else FakeCli(home))(command, cwd)

    return run


def _align(page, project, chosen=None):
    body = {
        "action": "project.align",
        "targets": [],
        "params": {"project": project, "chosen": chosen},
    }
    return page.post("/api/changes/preview", json=body, headers=POST)


def test_a_third_copy_is_counted_as_the_plus_preview_counts_it(home):
    # Round 4, B5 (#253 left it): Cursor already loads vacc twice (~/.cursor and ~/.claude); the
    # Codex copy in ~/.agents makes a third, and the note said "twice".
    for root in (".claude/skills", ".cursor/skills"):
        folder = home / root / "vacc"
        folder.mkdir(parents=True)
        (folder / "SKILL.md").write_text("---\nname: vacc\ndescription: Checks access.\n---\n")
    with page_for(home, run=runner(home)) as page:
        change = _align(page, None).json()
        keys = {c["key"]: c for c in change["align"]["candidates"]}
        assert keys["skill:vacc:codex"]["note"] == "Cursor would load it 3 times."
        chosen = _align(page, None, ["skill:vacc:codex"]).json()
        cursor = next(a for a in chosen["after"] if a["client"] == "cursor")
        assert cursor["word"] == "Loads 3 times"


def test_add_missing_lists_what_each_client_lacks(home):
    api = str(home / "work/api")  # Codex trusts it
    with page_for(home, run=runner(home)) as page:
        listing = _align(page, project_id(page, api)).json()["align"]
    keys = {c["key"]: c for c in listing["candidates"]}
    assert keys["mcp_server:github:codex"]["from"] == "claude_code"
    assert keys["mcp_server:github:cursor"]["from"] == "claude_code"
    assert keys["mcp_server:langfuse-data:claude_code"]["from"] == "codex"
    assert keys["skill:brandkit:codex"]["from"] == "claude_code"
    assert keys["skill:docker-expert:claude_code"]["from"] == "codex"
    # A shared folder is Cursor's own: what it alone loads there is offered too.
    assert keys["skill:pixel-art:claude_code"]["from"] == "cursor"
    # Each says where it goes: an MCP entry is for all projects, a skill copy goes into api.
    assert keys["mcp_server:github:codex"]["place"] == "all"
    assert keys["skill:brandkit:codex"]["place"] == "project"
    # Names match exactly, as the Library rows do: Codex has neon, Cursor has Neon.
    assert "mcp_server:neon:codex" not in keys
    assert keys["mcp_server:neon:cursor"]["from"] == "claude_code"
    assert keys["mcp_server:Neon:codex"]["from"] == "cursor"
    # A name in another case is said on the item.
    beside = "already has {}; this adds {} beside it."
    assert keys["mcp_server:Neon:codex"]["note"] == "Codex " + beside.format("neon", "Neon")
    assert keys["mcp_server:neon:cursor"]["note"] == "Cursor " + beside.format("Neon", "neon")
    assert keys["mcp_server:github:codex"]["note"] is None
    # Cursor loads brandkit from Claude Code's folder, and Codex has pixel-art turned off.
    assert "skill:brandkit:cursor" not in keys
    assert "skill:pixel-art:codex" not in keys
    assert {"kind": "mcp_server", "name": "neon", "clients": ["claude_code", "codex"]} in listing[
        "not_same"
    ]
    assert {
        "kind": "plugin",
        "name": "superpowers",
        "clients": ["claude_code", "codex", "cursor"],
    } in listing["not_same"]
    # The same folder read by two clients is the same skill.
    assert "docker-expert" not in {n["name"] for n in listing["not_same"]}
    assert {
        "name": "shelled",
        "why": "Codex cannot read `${TOKEN}` from your shell; put the value in.",
    } in listing["left_out"]
    # Its marketplace folder is not in the fixture; said once, not once per client.
    browser = [e for e in listing["left_out"] if e["name"] == "browser@openai-bundled"]
    assert browser == [
        {"name": "browser@openai-bundled", "why": "not in a marketplace on this computer"}
    ]


def test_a_server_with_its_own_sign_in_is_left_out_for_that_reason(home):
    add_claude(
        home, "signs", {"type": "http", "url": "https://s.invalid/mcp", "oauth": {"clientId": "x"}}
    )
    with page_for(home, run=runner(home)) as page:
        listing = _align(page, project_id(page, str(home / "work/api"))).json()["align"]
    assert {"name": "signs", "why": OWN_SIGN_IN.format("signs")} in listing["left_out"]
    assert not any(c["name"] == "signs" for c in listing["candidates"])


def test_add_missing_is_one_change_and_undo_takes_it_all_back(home):
    api = str(home / "work/api")
    files = [home / ".codex/config.toml", home / ".claude.json"]
    before = {p: p.read_bytes() for p in files}
    with page_for(home, run=runner(home)) as page:
        chosen = [
            "mcp_server:github:codex",
            "skill:brandkit:codex",
            "mcp_server:langfuse-data:claude_code",
        ]
        change = _align(page, project_id(page, api), chosen).json()
        assert [(s["client"], s["name"]) for s in change["steps"]] == [
            ("codex", "github"),
            ("codex", "brandkit"),
            ("claude_code", "langfuse-data"),
        ]
        assert change["steps"][1]["path"] == f"{api}/.agents/skills/brandkit"
        assert change["steps"][1]["reaches"] == ["codex", "cursor"]
        assert [c["key"] for c in change["align"]["candidates"] if c["chosen"]] == chosen
        after = change["after"]
        assert [(a["client"], a["word"]) for a in after] == [
            ("claude_code", "On"),
            ("codex", "On"),
            ("cursor", "Loads twice"),  # it reads brandkit in Claude Code's folder already
        ]
        # langfuse-data's header holds a secret: the copy says so, as a single add does.
        assert after[0]["note"] == "This makes a second copy of a secret in ~/.claude.json."
        assert "SENTINEL" not in json.dumps(change)
        applied = page.post(f"/api/changes/{change['id']}/apply", headers=POST).json()
        assert applied["state"] == "verified"
        assert (home / "work/api/.agents/skills/brandkit/SKILL.md").is_file()
        assert "github" in tomllib.loads((home / ".codex/config.toml").read_text())["mcp_servers"]
        assert "langfuse-data" in json.loads((home / ".claude.json").read_text())["mcpServers"]
        undone = page.post(f"/api/changes/{change['id']}/undo", headers=POST).json()
        assert undone["state"] == "undone"
    assert {p: p.read_bytes() for p in files} == before
    assert not (home / "work/api/.agents/skills/brandkit").exists()


def test_unchecked_items_are_left_out_of_the_change(home):
    api = str(home / "work/api")
    with page_for(home, run=runner(home)) as page:
        none = _align(page, project_id(page, api), [])
        assert (none.status_code, none.json()["detail"]) == (422, "Choose at least one item.")
        one = _align(page, project_id(page, api), ["skill:brandkit:codex"]).json()
        assert [s["name"] for s in one["steps"]] == ["brandkit"]
        unknown = _align(page, "nope")
        assert (unknown.status_code, unknown.json()["detail"]) == (422, "Unknown project.")


def test_a_copy_another_client_reads_is_not_made_twice_and_nothing_is_overwritten(home):
    # Claude Code's site-style lives in work/website. Codex does not trust website, so its copy
    # goes to all projects, in the folder Cursor reads too: Cursor gets no copy of its own.
    website = str(home / "work/website")
    (home / "work/website/.claude/skills/langfuse").mkdir(parents=True)  # a folder in the way
    with page_for(home, run=runner(home)) as page:
        change = _align(page, project_id(page, website)).json()
        listing = change["align"]
        keys = {c["key"]: c for c in listing["candidates"]}
        assert keys["skill:site-style:codex"]["place"] == "all"
        # Cursor's item stays checked and says where its copy is.
        cursor = keys["skill:site-style:cursor"]
        assert (cursor["chosen"], cursor["place"]) == (True, "all")
        copies = [s for s in change["steps"] if s["name"] == "site-style"]
        assert [(s["client"], s["path"], s["reaches"]) for s in copies] == [
            ("codex", f"{home}/.agents/skills/site-style", ["codex", "cursor"])
        ]
        assert {
            "name": "langfuse",
            "why": "Claude Code already has a skill named langfuse",
        } in listing["left_out"]
        # Without the Codex copy, Cursor gets one in the project.
        alone = _align(page, project_id(page, website), ["skill:site-style:cursor"]).json()
        assert [(s["client"], s["path"]) for s in alone["steps"]] == [
            ("cursor", f"{website}/.cursor/skills/site-style")
        ]


def test_plugins_go_where_each_client_can_take_them(home):
    # Two Claude Code plugins in website: Codex adds their marketplace once, for all projects.
    website = home / "work/website"
    settings = website / ".claude/settings.json"
    settings.parent.mkdir(parents=True, exist_ok=True)
    plugins = {"linter@claude-plugins-official": True, "toolbox@claude-plugins-official": True}
    settings.write_text(json.dumps({"enabledPlugins": plugins}))
    with page_for(home, run=runner(home)) as page:
        wanted = [
            "plugin:linter@claude-plugins-official:codex",
            "plugin:toolbox@claude-plugins-official:codex",
        ]
        change = _align(page, project_id(page, str(website)), wanted).json()
        assert [(s["client"], s["name"], s["scope"]) for s in change["steps"]] == [
            ("codex", "claude-plugins-official", "user"),
            ("codex", "linter@claude-plugins-official", "user"),
            ("codex", "toolbox@claude-plugins-official", "user"),
        ]
        keys = {c["key"]: c for c in change["align"]["candidates"]}
        assert keys["plugin:linter@claude-plugins-official:codex"]["place"] == "all"
        assert {
            "name": "linter@claude-plugins-official",
            "why": "Cursor loads Claude Code's plugins",
        } in change["align"]["left_out"]


def test_add_missing_leaves_out_what_would_leave_the_project(home):
    website = home / "work/website"
    (home / "work/shared").mkdir()
    shutil.rmtree(website / ".claude/skills")
    (website / ".claude/skills").symlink_to(home / "work/shared")
    linter = "linter@claude-plugins-official"
    config = home / ".codex/config.toml"
    config.write_text(config.read_text() + f'\n[plugins."{linter}"]\nenabled = true\n')
    with page_for(home, run=runner(home)) as page:
        listing = _align(page, project_id(page, str(website))).json()["align"]
    keys = {c["key"]: c for c in listing["candidates"]}
    assert keys[f"plugin:{linter}:claude_code"]["place"] == "project"
    assert "skill:docker-expert:claude_code" not in keys
    why = SHARED_PLACE.format(name="website", client="Claude Code")
    assert {"name": "docker-expert", "why": why} in listing["left_out"]


def test_a_skill_copy_does_not_hide_a_server_of_the_same_name(home):
    # Claude Code has a skill named notion; Codex has an MCP server named notion. The skill's copy
    # for Codex reaches Cursor, but Cursor still gets the server.
    skill = home / ".claude/skills/notion/SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text("---\nname: notion\ndescription: Notes.\n---\n# Notion\n")
    add_codex(home, "notion", 'url = "https://notion.invalid/mcp"')
    api = str(home / "work/api")
    with page_for(home, run=runner(home)) as page:
        chosen = ["skill:notion:codex", "mcp_server:notion:cursor"]
        change = _align(page, project_id(page, api), chosen).json()
        assert [(s["client"], s["name"]) for s in change["steps"]] == [
            ("codex", "notion"),
            ("cursor", "notion"),
        ]


def test_an_add_that_makes_a_duplicate_starts_unchecked(home):
    api = str(home / "work/api")
    with page_for(home, run=runner(home)) as page:
        change = _align(page, project_id(page, api)).json()
        keys = {c["key"]: c for c in change["align"]["candidates"]}
        # A twin whose name differs only in case keeps its note and starts unchecked.
        twin = keys["mcp_server:Neon:codex"]
        assert (twin["chosen"], twin["note"]) == (
            False,
            "Codex already has neon; this adds Neon beside it.",
        )
        # A Claude Code copy reaches Cursor, which loads the skill from ~/.agents and ~/.codex
        # already: a third copy.
        twice = keys["skill:docker-expert:claude_code"]
        assert (twice["chosen"], twice["note"]) == (False, "Cursor would load it 3 times.")
        assert keys["skill:brandkit:codex"]["chosen"] is False
        # The others start checked.
        assert keys["mcp_server:github:codex"]["chosen"] is True
        assert keys["skill:api-style:claude_code"]["chosen"] is True
        # With the defaults no client loads anything twice.
        assert "Loads twice" not in [a["word"] for a in change["after"]]
        chosen = [c["key"] for c in change["align"]["candidates"] if c["chosen"]]
        assert "docker-expert" not in [s["name"] for s in change["steps"]]
        # Checked by hand, the review warns as before.
        again = _align(page, project_id(page, api), [*chosen, twice["key"]]).json()
        cursor = next(a for a in again["after"] if a["client"] == "cursor")
        # Cursor reads ~/.agents/skills and ~/.codex/skills already: a third copy.
        assert cursor["word"] == "Loads 3 times"


def test_when_every_add_makes_a_duplicate_the_review_still_lists_them(tmp_path):
    home = make_home(tmp_path, "claude_code/2.1.283", "codex/0.159.2")
    api = home / "work/api"
    api.mkdir(parents=True, exist_ok=True)
    neon = {"type": "http", "url": "https://a.invalid/mcp"}
    claude = {"projects": {str(api): {}}, "mcpServers": {"neon": neon}}
    (home / ".claude.json").write_text(json.dumps(claude))
    (home / ".codex/config.toml").write_text('[mcp_servers.Neon]\nurl = "https://b.invalid/mcp"\n')
    for folder in (".claude/skills", ".agents/skills", ".codex/skills", ".claude/plugins"):
        shutil.rmtree(home / folder, ignore_errors=True)
    with page_for(home, run=runner(home)) as page:
        change = _align(page, project_id(page, str(api))).json()
        # Nothing is chosen, so there is no change: no id, nothing kept or logged.
        assert "id" not in change
        assert change["steps"] == []
        assert page.get("/api/changes").json() == []
        assert [(c["key"], c["chosen"]) for c in change["align"]["candidates"]] == [
            ("mcp_server:neon:codex", False),
            ("mcp_server:Neon:claude_code", False),
        ]


def test_two_adds_whose_names_differ_only_in_case_keep_the_first_checked(tmp_path):
    # Codex has neon and Cursor has Neon; Claude Code has neither.
    home = make_home(tmp_path, "claude_code/2.1.283", "codex/0.159.2", "cursor/3.21.16")
    write_cursor_fixture_state(home)
    website = str(home / "work/website")
    with page_for(home, run=runner(home)) as page:
        change = _align(page, project_id(page, website)).json()
        keys = {c["key"]: c for c in change["align"]["candidates"]}
        first, second = keys["mcp_server:neon:claude_code"], keys["mcp_server:Neon:claude_code"]
        assert (first["chosen"], first["note"]) == (True, None)
        assert second["chosen"] is False
        assert second["note"] == "This list also adds neon; this adds Neon beside it."
        added = [s["name"] for s in change["steps"] if s["client"] == "claude_code"]
        assert "neon" in added and "Neon" not in added


def _user_plugin(home, name):
    """Claude Code has `name` installed and on for all projects."""
    settings = home / ".claude/settings.json"
    data = json.loads(settings.read_text())
    data["enabledPlugins"][name] = True
    settings.write_text(json.dumps(data))
    installed = home / ".claude/plugins/installed_plugins.json"
    listed = json.loads(installed.read_text())
    listed["plugins"][name] = [{"scope": "user", "installPath": str(home / "x"), "version": "1"}]
    installed.write_text(json.dumps(listed))


def test_add_missing_under_all_projects_lists_what_one_client_has_and_another_lacks(home):
    _user_plugin(home, "linter@claude-plugins-official")
    with page_for(home, run=runner(home)) as page:
        listing = _align(page, None).json()["align"]
    keys = {c["key"]: c for c in listing["candidates"]}
    # Plugins and skills one client has for all projects; each add is for all projects too.
    linter = keys["plugin:linter@claude-plugins-official:codex"]
    assert (linter["from"], linter["place"]) == ("claude_code", "all")
    assert keys["skill:brandkit:codex"]["from"] == "claude_code"
    assert keys["skill:docker-expert:claude_code"]["from"] == "codex"
    assert keys["skill:pixel-art:claude_code"]["from"] == "cursor"
    assert {c["place"] for c in listing["candidates"]} == {"all"}
    # MCP servers are the Gateway's; a project's own skill is not for all projects.
    assert {c["kind"] for c in listing["candidates"]} == {"plugin", "skill"}
    assert "skill:api-style:codex" not in keys


def test_under_all_projects_cursor_never_gets_a_plugin(home):
    # Cursor does not load Claude Code's plugins here, and it lacks linter. It adds plugins only
    # in its own window (D26), so it is not offered, and not said as left out either.
    _user_plugin(home, "linter@claude-plugins-official")
    with closing(sqlite3.connect(cursor_db(home))) as db, db:
        row = db.execute("SELECT value FROM ItemTable WHERE key = ?", (REACTIVE_KEY,)).fetchone()
        flags = {**(json.loads(row[0]) if row else {}), "importPluginsFromClaudeOnBoot": False}
        db.execute("INSERT INTO ItemTable VALUES (?, ?)", (REACTIVE_KEY, json.dumps(flags)))
    with page_for(home, run=runner(home)) as page:
        listing = _align(page, None).json()["align"]
    plugins = [c for c in listing["candidates"] if c["kind"] == "plugin"]
    assert [(c["from"], c["to"]) for c in plugins] == [("claude_code", "codex")]
    assert not any("Cursor" in e["why"] for e in listing["left_out"])


def test_add_missing_under_all_projects_applies_and_undo_puts_every_file_back(home):
    _user_plugin(home, "linter@claude-plugins-official")
    files = [home / ".codex/config.toml", home / ".claude/settings.json", home / ".claude.json"]
    before = {p: p.read_bytes() for p in files}
    with page_for(home, run=runner(home)) as page:
        chosen = ["plugin:linter@claude-plugins-official:codex", "skill:brandkit:codex"]
        change = _align(page, None, chosen).json()
        assert [(s["client"], s["name"], s["scope"]) for s in change["steps"]] == [
            ("codex", "claude-plugins-official", "user"),
            ("codex", "linter@claude-plugins-official", "user"),
            ("codex", "brandkit", "user"),
        ]
        assert change["steps"][2]["path"] == f"{home}/.agents/skills/brandkit"
        assert change["target"]["scope"] == "all"
        applied = page.post(f"/api/changes/{change['id']}/apply", headers=POST).json()
        assert applied["state"] == "verified"
        assert (home / ".agents/skills/brandkit/SKILL.md").is_file()
        config = tomllib.loads((home / ".codex/config.toml").read_text())
        assert "linter@claude-plugins-official" in config["plugins"]
        undone = page.post(f"/api/changes/{change['id']}/undo", headers=POST).json()
        assert undone["state"] == "undone"
    assert {p: p.read_bytes() for p in files} == before
    assert not (home / ".agents/skills/brandkit").exists()


def test_with_nothing_missing_under_all_projects_it_says_so_and_adds_nothing(tmp_path):
    # Claude Code has an MCP server Codex lacks: under All projects that is the Gateway's.
    home = make_home(tmp_path, "claude_code/2.1.283", "codex/0.159.2")
    claude = {"mcpServers": {"neon": {"url": "https://a.invalid/mcp"}}}
    (home / ".claude.json").write_text(json.dumps(claude))
    (home / ".claude/settings.json").write_text("{}")
    (home / ".codex/config.toml").write_text("")
    for folder in (".claude/skills", ".agents/skills", ".codex/skills", ".claude/plugins"):
        shutil.rmtree(home / folder, ignore_errors=True)
    with page_for(home, run=runner(home)) as page:
        answer = _align(page, None)
        assert (answer.status_code, answer.json()["detail"]) == (422, "Nothing is missing.")
        assert page.get("/api/changes").json() == []


def test_under_all_projects_a_client_with_it_in_one_project_starts_unchecked(home):
    # Final fix wave: Codex has brandkit only in api. An all-projects copy would load a second
    # one there, so it starts unchecked and says so.
    shutil.copytree(home / ".claude/skills/brandkit", home / "work/api/.agents/skills/brandkit")
    with page_for(home, run=runner(home)) as page:
        listing = _align(page, None).json()["align"]
    keys = {c["key"]: c for c in listing["candidates"]}
    brandkit = keys["skill:brandkit:codex"]
    assert brandkit["chosen"] is False
    assert "Codex has it in api; this adds a second copy there." in brandkit["note"]
    # Another add, which Codex has in no project, does not say it.
    assert "has it in" not in (keys["skill:docker-expert:claude_code"]["note"] or "")


def test_the_list_says_whether_add_missing_has_anything_to_add(home, tmp_path):
    """The List shows "Add missing…" only when its review would list something: not with one
    client, not when nothing is missing (the review would say "Nothing is missing." with a 422)."""
    with page_for(home, run=runner(home)) as page:
        assert page.get("/api/library-list?kind=plugin").json()["missing"] is True
    one = make_home(tmp_path / "one", "claude_code/2.1.283")
    with page_for(one, run=runner(one)) as page:
        assert page.get("/api/library-list?kind=plugin").json()["missing"] is False
        assert _align(page, None).status_code == 422


def test_add_missing_never_copies_a_codex_own_skill(tmp_path):
    home = own_skills_home(tmp_path)
    adapters = {a.id: a for a in default_adapters(home)}
    _, align = align_steps(build_inventory(home), adapters, None, {"claude_code", "codex"}, None)
    keys = {c["key"] for c in align["candidates"]}
    assert "skill:docker-expert:claude_code" in keys  # a skill of Codex's own folder still goes
    assert not {"skill:imagegen:claude_code", "skill:skill-creator:claude_code"} & keys


def test_add_missing_offers_your_skill_to_codex_beside_its_own_of_that_name(tmp_path):
    # As the List's "+ Add": Codex's own `skill-creator` is another skill than yours.
    home = own_skills_home(tmp_path, ".claude/skills")
    adapters = {a.id: a for a in default_adapters(home)}
    _, align = align_steps(build_inventory(home), adapters, None, {"claude_code", "codex"}, None)
    keys = {c["key"] for c in align["candidates"]}
    assert "skill:skill-creator:codex" in keys
    assert "skill:imagegen:claude_code" not in keys


def test_pair_offers_only_the_user_copy_beside_a_built_in_skill(tmp_path):
    home = own_skills_home(tmp_path, ".codex/skills")
    with page_for(home, run=runner(home)) as page:
        answer = page.get("/api/library-list?show=diff&pair=1&hidden=cursor").json()
        rows = {
            group["name"]: item
            for group in answer["groups"]
            for item in group["items"]
            if item["name"] == "skill-creator"
        }
        assert "mirror" not in rows["Built into Codex"]
        pick = rows["Your skills"]["mirror"]
        assert pick["to"] == "claude_code"
        assert pick["row"] == rows["Your skills"]["id"]

    # A different folder now supplies the same name. The old pick must not copy it.
    dest = home / ".agents/skills/skill-creator"
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(home / ".codex/skills/skill-creator", dest)
    with page_for(home, run=runner(home)) as page:
        body = {
            "action": "project.align",
            "targets": [{"client": "codex"}, {"client": "claude_code"}],
            "params": {"project": None, "chosen": [pick["key"]]},
        }
        reply = page.post("/api/changes/preview", json=body, headers=POST)
        assert reply.status_code == 422
        assert "The comparison changed" in reply.text


@pytest.mark.parametrize("project", [True, False])
def test_pair_offers_only_its_own_library_adds_and_keeps_shared_readers(home, project):
    with page_for(home, run=runner(home)) as page:
        picked = project_id(page, str(home / "work/api")) if project else None
        query = {"show": "diff", "pair": "1", "hidden": "cursor"}
        if picked:
            query["project"] = picked
        answer = page.get("/api/library-list", params=query).json()
        options = {
            i["mirror"]["key"]: i["mirror"]
            for group in answer["groups"]
            for i in group["items"]
            if "mirror" in i
        }
        key = next(k for k, c in options.items() if c["name"] == "brandkit" and c["to"] == "codex")
        assert all(c["kind"] in {"plugin", "skill"} for c in options.values())
        assert all({c["from"], c["to"]} == {"claude_code", "codex"} for c in options.values())
        body = {
            "action": "project.align",
            "targets": [{"client": "claude_code"}, {"client": "codex"}],
            "params": {"project": picked, "chosen": [key]},
        }
        change = page.post("/api/changes/preview", json=body, headers=POST).json()
        assert len(change["steps"]) == 1
        assert change["steps"][0]["reaches"] == ["codex", "cursor"]
        assert options[key]["note"] and "Cursor" in options[key]["note"]
        assert all(c["kind"] != "mcp_server" for c in change["align"]["candidates"])
        assert all("cursor" not in (c["from"], c["to"]) for c in change["align"]["candidates"])
        for bad in [
            "skill:pixel-art:claude_code",
            "skill:brandkit:cursor",
            "mcp_server:github:codex",
        ]:
            body["params"]["chosen"] = [key, bad]
            assert page.post("/api/changes/preview", json=body, headers=POST).status_code == 422
        body["params"]["chosen"] = [key]
        body["targets"] = [{"client": "codex"}]
        assert page.post("/api/changes/preview", json=body, headers=POST).status_code == 422


BOTH = {"claude_code", "codex"}
CHANGED = "The comparison changed. Compare the clients again."


def _sample(tmp_path):
    """The medium sample: Codex trusts atlas and not website."""
    home = build_demo_home(tmp_path / "demo", "medium")
    return home, {a.id: a for a in demo_adapters(home)}, demo_build(home)()


def _listing(sample, project, chosen=None, pair=BOTH):
    home, adapters, inventory = sample
    folder = None if project is None else str(home / project)
    return align_steps(inventory, adapters, folder, set(adapters), chosen, pair)


def _names(entries, client):
    return {e["name"] for e in entries if e["to"] == client}


def test_a_pair_in_a_project_offers_only_what_goes_into_it(tmp_path):
    sample = _sample(tmp_path)
    _, listing = _listing(sample, None)
    assert listing["held"] == []
    everywhere = {(c["name"], c["to"]): c for c in listing["candidates"]}
    plugin = everywhere["superpowers@demo-market", "codex"]
    assert plugin["place"] == "all"
    skills = _names(listing["candidates"], "claude_code")
    assert skills
    rows = {c["row"]: c["name"] for c in listing["candidates"]}

    # atlas: a skill goes to either client, the plugin to none.
    _, listing = _listing(sample, "work/atlas")
    assert {"brandkit", "release-notes"} <= _names(listing["candidates"], "codex")
    assert all(c["row"] != plugin["row"] for c in listing["candidates"])
    assert {c["place"] for c in listing["candidates"]} == {"project"}
    assert listing["held"] == [
        {"row": plugin["row"], "from": "claude_code", "to": "codex", "why": CODEX_PROJECT}
    ]
    # A pick made under All projects is refused, never added for all projects.
    with pytest.raises(ValueError, match=CHANGED):
        _listing(sample, "work/atlas", [plugin["key"]])

    # website: Codex does not trust it. Skills to Claude Code stay.
    _, listing = _listing(sample, "work/website")
    assert _names(listing["candidates"], "codex") == set()
    assert skills <= _names(listing["candidates"], "claude_code")
    assert {c["place"] for c in listing["candidates"]} == {"project"}
    trust = PROJECT_TRUST.format(name="website")
    said = {rows[h["row"]]: h["why"] for h in listing["held"]}
    assert said == {"brandkit": trust, "release-notes": trust}

    # The home folder as the project: nothing would be for it alone.
    _, listing = _listing(sample, "")
    assert _names(listing["candidates"], "claude_code") == set()
    shared = SHARED_PLACE.format(name=sample[0].name, client="Claude Code")
    held = {rows[h["row"]]: h["why"] for h in listing["held"] if h["to"] == "claude_code"}
    assert held == dict.fromkeys(skills, shared)


def test_a_pair_never_falls_back_to_all_projects(tmp_path, monkeypatch):
    sample = _sample(tmp_path)
    _, listing = _listing(sample, "work/atlas")
    key = next(c["key"] for c in listing["candidates"] if c["name"] == "brandkit")
    asked = []

    def trusts(project):
        asked.append(project)
        return len(asked) == 1

    monkeypatch.setattr(sample[1]["codex"], "trusts", trusts)
    steps, listing = _listing(sample, "work/atlas")
    assert len(asked) > 1
    assert _names(listing["candidates"], "codex") == set()
    assert all(step.client != "codex" for step in steps)
    assert {c["place"] for c in listing["candidates"]} == {"project"}
    asked.clear()
    with pytest.raises(ValueError, match=CHANGED):
        _listing(sample, "work/atlas", [key])


def test_the_lists_add_missing_in_a_project_is_unchanged(tmp_path):
    _, listing = _listing(_sample(tmp_path), "work/atlas", pair=None)
    keys = {c["key"]: c for c in listing["candidates"]}
    assert keys["plugin:superpowers@demo-market:codex"]["place"] == "all"
    assert "held" not in listing


def test_add_missing_links_each_claude_code_skill(home):
    api = home / "work/api"
    (api / ".git").mkdir()
    names = ["house-rules", "style@2"]  # a skill's "@" does not make it a plugin
    for name in names:
        folder = api / ".agents/skills" / name
        folder.mkdir(parents=True)
        (folder / "SKILL.md").write_text(f"---\nname: {name}\ndescription: Ours.\n---\n")
    links = api / ".claude/kitden-shared/.claude/skills"
    with page_for(home, run=runner(home)) as page:
        chosen = [f"skill:{name}:claude_code" for name in names]
        change = _align(page, project_id(page, str(api)), chosen).json()
        assert [s["mechanism"] for s in change["steps"]] == ["copy_folder", "link_skill"] * 2
        assert [s["name"] for s in change["steps"]] == [n for n in names for _ in range(2)]
        assert not any(CURSOR_IMPORT["note"] in a.get("note", "") for a in change["after"])
        applied = page.post(f"/api/changes/{change['id']}/apply", headers=POST).json()
        assert applied["state"] == "verified", applied.get("error")
        assert all((links / name / "SKILL.md").is_file() for name in names)
        undone = page.post(f"/api/changes/{change['id']}/undo", headers=POST).json()
        assert undone["state"] == "undone", undone.get("error")
    assert not (api / ".claude/kitden-shared").exists()
