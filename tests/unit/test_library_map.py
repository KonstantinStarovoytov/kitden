"""The Library map's data: clients, then plugins and skills by source, then what a plugin holds."""

import json
import os
import re
import shutil
from dataclasses import replace
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from kitden.changes.engine import writable, writable_roots
from kitden.clients.claude_code import ORG_OFF
from kitden.clients.codex import REMOTE_HINT
from kitden.demo import build_demo_home, demo_adapters, demo_build
from kitden.model import Enabled, Project, Scope
from kitden.views.context_view import context_view
from kitden.views.explain import brief
from kitden.views.inventory import LastGood, build_inventory, default_adapters, keep_last_good
from kitden.views.library import library_list
from kitden.views.library_map import library_map, map_clients, plugin_skill_words
from kitden.views.load_map import load_map, map_dict
from kitden.views.words import (
    CODEX_BUNDLED_OFF,
    CODEX_PROJECT,
    CURSOR_PROJECT,
    PROJECT_TRUST,
    SHARED_PLACE,
    SOURCE_BUILT_IN_CODEX,
)
from kitden.web.app import create_app
from tests.conftest import make_home
from tests.unit.test_context_view import skill as write_skill
from tests.unit.test_library import _home as fixture_home
from tests.unit.test_read_codex import app_plugin, own_skills_home

MARKET = "demo-market"
ORIGIN = "http://127.0.0.1:47800"


def _read(home: Path, broken: str | None = None):
    adapters = {a.id: a for a in demo_adapters(home)}
    if broken:

        def fail():
            raise ValueError("a file format Kitden does not know")

        adapters[broken].scan = fail
    return build_inventory(home, list(adapters.values()), []), adapters


def _map(home: Path, project: str | None = None, broken: str | None = None) -> dict:
    inventory, adapters = _read(home, broken)
    return library_map(inventory, adapters, project)


def _items(answer: dict) -> dict[str, dict]:
    """Every item on the map by name, with its group's key."""
    return {i["name"]: {**i, "group": g["key"]} for g in answer["groups"] for i in g["items"]}


def _write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))


def test_library_map_groups_by_source_in_order(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    answer = _map(home)
    groups = [(g["key"], g["name"], g["icon"], g["kind"]) for g in answer["groups"]]
    assert groups == [
        ("marketplace:cursor-public", "cursor-public", "store", "marketplace"),
        (f"marketplace:{MARKET}", MARKET, "store", "marketplace"),
        ("marketplace:openai-bundled", "openai-bundled", "store", "marketplace"),
        ("skills", "Your skills", "user-round", "skills"),
        ("built_in_codex", "Built into Codex", "package-open", "built_in"),
        ("settings", "Your settings", "settings", "settings"),
    ]
    items = _items(answer)
    assert items["superpowers"]["group"] == f"marketplace:{MARKET}"
    assert items["superpowers"]["source"] == MARKET
    assert items["brandkit"]["group"] == "skills"
    assert items["brandkit"]["source"] == "Your skills"
    # A plugin's own skills sit inside it, not under Your skills.
    assert "brainstorming" not in items
    # Inside a group, by name.
    names = [i["name"] for i in answer["groups"][3]["items"]]
    assert names == sorted(names, key=str.lower)

    # With a project picked, its own items come last, under Only this project.
    atlas = str(home / "work/atlas")
    picked = _map(home, atlas)
    assert [g["key"] for g in picked["groups"]][-1] == "project"
    project = picked["groups"][-1]
    assert (project["name"], project["icon"], project["kind"]) == (
        "Only this project",
        "folder",
        "project",
    )
    assert [i["name"] for i in project["items"]] == ["api-style"]
    assert _items(picked)["api-style"]["source"] == "Only this project"
    assert "api-style" not in _items(answer)


def test_library_map_clients_say_what_they_load_not_connected(tmp_path):
    # "Connected" is the Gateway's word (the kitden entry is on); the Library says what a client
    # loads here, so the word means one thing on the whole page.
    answer = _map(build_demo_home(tmp_path, "medium"))
    clients = {c["id"]: (c["name"], c["state"], c["words"]) for c in answer["clients"]}
    assert clients == {
        "claude_code": ("Claude Code", "on", "On: 1 plugin · 3 skills"),
        "codex": ("Codex", "on", "On: 1 plugin · 4 skills"),
        "cursor": ("Cursor", "on", "On: 2 plugins · 7 skills"),
    }
    # The counts are the items drawn with that client on.
    items = [i for g in answer["groups"] for i in g["items"]]
    for client, words in ((c["id"], c["words"]) for c in answer["clients"]):
        loaded = [i["kind"] for i in items if i["by"].get(client) == "on"]
        n = {k: loaded.count(k) for k in ("plugin", "skill")}
        # Only what is on counts, and the words say so (04-C5): "plugins" alone means every one
        # installed, as the Overview's Library box and the scan count them.
        assert words.startswith(f"On: {n['plugin']} plugin"), (client, words, n)
    assert not any("Connected" in c["words"] for c in answer["clients"])
    small = _map(build_demo_home(tmp_path / "small", "small"))
    assert {c["id"]: c["state"] for c in small["clients"]} == {
        "claude_code": "on",
        "codex": "missing",
        "cursor": "missing",
    }
    assert {c["id"]: c["words"] for c in small["clients"]}["codex"] == "Not installed"
    assert small["clients"][0]["words"] == "On: 1 plugin · 2 skills"


def test_a_client_that_loads_nothing_says_so_and_cursor_may_go_via_claude_code(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    adapters = {a.id: a for a in default_adapters(home, quick=True)}
    inventory = build_inventory(home, list(adapters.values()), [])
    nothing = {"claude_code": None, "codex": "1 plugin", "cursor": None}
    plain = {c["id"]: (c["state"], c["words"]) for c in map_clients(inventory, False, nothing)}
    assert plain["claude_code"] == ("off", "Nothing loaded")
    assert plain["codex"] == ("on", "1 plugin")
    via = {c["id"]: (c["state"], c["words"]) for c in map_clients(inventory, True, nothing)}
    assert via["cursor"] == ("via", "Via Claude Code")
    assert via["claude_code"] == ("off", "Nothing loaded")


def test_one_plugin_or_skill_says_it_in_the_singular(tmp_path):
    groups = [
        {"items": [{"kind": "plugin", "by": {"codex": "on", "cursor": "via"}}]},
        {"items": [{"kind": "skill", "by": {"codex": "on", "cursor": "off"}}]},
        {"items": [{"kind": "hook", "by": {"codex": "on"}}]},
    ]
    assert plugin_skill_words(groups) == {
        "claude_code": None,
        "codex": "On: 1 plugin · 1 skill",
        "cursor": None,
    }


def test_a_client_whose_only_item_is_a_hook_does_not_say_nothing_is_loaded():
    groups = [
        {"items": [{"kind": "skill", "by": {"codex": "on"}}]},
        {"items": [{"kind": "hook", "by": {"claude_code": "on", "codex": "on"}}]},
        {"items": [{"kind": "hook", "by": {"claude_code": "on", "cursor": "off"}}]},
    ]
    assert plugin_skill_words(groups) == {
        "claude_code": "On: 2 hooks",
        "codex": "On: 1 skill",
        "cursor": None,
    }


def test_a_plugin_counts_what_it_holds_and_never_says_n_of_m(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    items = _items(_map(home))
    superpowers = items["superpowers"]
    assert superpowers["kind"] == "plugin"
    assert superpowers["plugin"] == f"superpowers@{MARKET}"
    assert superpowers["inside"] == {
        "skills": ["brainstorming", "planning"],
        "commands": [],
        "agents": [],
        "hooks": [],
        "mcp_servers": [],
    }
    assert superpowers["count"] == 2
    assert items["pr-review"]["count"] == 1  # its pr-index server
    assert items["pr-review"]["by"]["claude_code"] == "off"
    # A part follows its plugin: no state per part, and no "N of M" anywhere.
    assert all(isinstance(name, str) for part in superpowers["inside"].values() for name in part)
    assert " of " not in json.dumps(items)
    # A skill or a hook holds nothing.
    assert "inside" not in items["brandkit"] and "count" not in items["brandkit"]

    # The large sample has a marketplace with thirty plugins and a plugin with twenty skills.
    large = _map(build_demo_home(tmp_path / "large", "large"))
    bench = next(g for g in large["groups"] if g["key"] == "marketplace:bench-market")
    assert len(bench["items"]) == 30
    assert max(i["count"] for i in bench["items"]) == 20


def test_cursor_via_claude_code_has_no_link_until_loaded(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    # Codex has test-helper; Claude Code does not have it yet, but can add it.
    folder = home / f".codex/plugins/cache/{MARKET}/test-helper/1.2.0"
    _write(folder / ".codex-plugin/plugin.json", {"name": "test-helper", "version": "1.2.0"})
    with (home / ".codex/config.toml").open("a") as config:
        config.write(f'\n[plugins."test-helper@{MARKET}"]\nenabled = true\n')
    items = _items(_map(home))

    # Not loaded yet: "via" and no link.
    helper = items["test-helper"]
    assert helper["by"] == {"codex": "on", "cursor": "via"}
    assert helper["through"] == {}
    # Loaded through Claude Code: On, and the link is the faint one.
    superpowers = items["superpowers"]
    assert superpowers["by"] == {"claude_code": "on", "cursor": "on"}
    assert superpowers["through"] == {"cursor": "claude_code"}
    # Off in Claude Code, so off in Cursor too.
    assert items["pr-review"]["by"] == {"claude_code": "off", "cursor": "off"}
    # Cursor's own plugin is a plain link.
    assert items["ui-kit"]["by"] == {"cursor": "on"} and items["ui-kit"]["through"] == {}
    # A skill Cursor reads from Claude Code's folder.
    assert items["brandkit"]["through"] == {"cursor": "claude_code"}


def test_a_project_rule_marks_here(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    atlas = home / "work/atlas"
    _write(
        atlas / ".claude/settings.local.json",
        {
            "enabledPlugins": {f"superpowers@{MARKET}": False},
            "skillOverrides": {"brandkit": "off"},
        },
    )
    shared = _items(_map(home))
    assert shared["superpowers"]["by"]["claude_code"] == "on"
    assert shared["brandkit"]["by"]["claude_code"] == "on"
    assert not any(any(i["here"].values()) for i in shared.values())

    here = _items(_map(home, str(atlas)))
    assert here["superpowers"]["by"]["claude_code"] == "off"
    # Cursor follows the project's `enabledPlugins` too, but no skill rule: per client.
    assert here["superpowers"]["by"]["cursor"] == "off"
    assert here["superpowers"]["here"] == {"claude_code": True, "cursor": True}
    assert here["brandkit"]["by"]["claude_code"] == "off"
    assert here["brandkit"]["here"] == {"claude_code": True, "cursor": False}
    # What follows the shared setup carries no tag.
    assert not any(here["release-notes"]["here"].values())
    assert not any(here["pr-review"]["here"].values())
    # The project's own items have their group, not the tag.
    assert not any(here["api-style"]["here"].values())
    # Local settings decide: "Follow all projects…" can take the key out there.
    assert here["superpowers"]["can"]["local"] == ["claude_code"]
    assert here["brandkit"]["can"]["local"] == ["claude_code"]
    assert here["superpowers"]["can"]["shared"] == []

    # A project's shared settings decide too: website turns superpowers off.
    website = _items(_map(home, str(home / "work/website")))
    assert website["superpowers"]["by"]["claude_code"] == "off"
    assert website["superpowers"]["here"]["claude_code"] is True
    assert website["superpowers"]["can"]["shared"] == ["claude_code"]
    assert website["superpowers"]["can"]["local"] == []


def test_another_clients_project_copy_does_not_mark_claude_code(tmp_path):
    # atlas has its own Codex copy of brandkit; Claude Code still loads the user's copy there.
    home = build_demo_home(tmp_path, "medium")
    atlas = home / "work/atlas"
    copy = atlas / ".agents/skills/brandkit/SKILL.md"
    copy.parent.mkdir(parents=True)
    copy.write_text("---\nname: brandkit\ndescription: Brand kit.\n---\nUse it.\n")
    brandkit = _items(_map(home, str(atlas)))["brandkit"]
    assert brandkit["here"]["codex"] is True
    assert brandkit["here"]["claude_code"] is False
    assert brandkit["can"]["local"] == []


def test_a_skill_says_which_projects_turn_it_off_already(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    inventory, _ = _read(home)
    ids = {Path(p.path).name: p.id for p in inventory.projects}
    _write(home / "work/atlas/.claude/settings.local.json", {"skillOverrides": {"brandkit": "off"}})
    _write(home / "work/website/.claude/settings.json", {"skillOverrides": {"brandkit": "on"}})
    items = _items(_map(home))
    assert items["brandkit"]["off_in"] == [ids["atlas"]]
    assert items["release-notes"]["off_in"] == []


def test_a_skill_says_its_own_state_for_details(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    _write(
        home / ".claude/settings.json",
        {"skillOverrides": {"brandkit": "name-only", "release-notes": "off"}},
    )
    items = _items(_map(home))
    assert items["brandkit"]["skill_state"] == "name-only"
    # Off is the State fact already; a skill with no state says nothing more.
    assert "skill_state" not in items["release-notes"]
    assert not any(i["kind"] != "skill" and "skill_state" in i for i in items.values())


def test_a_codex_skill_in_one_project_can_turn_off_that_copy(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    items = _items(_map(home, str(home / "work/atlas")))
    assert items["api-style"]["can"]["copy"] == ["codex"]
    # A skill of all projects has no such copy.
    assert items["code-review"]["can"]["copy"] == []
    # One control for the copy: no switch "for all projects" beside it, in atlas or All projects.
    for project in (str(home / "work/atlas"), None):
        api = _items(_map(home, project)).get("api-style")
        if api:
            assert "codex" not in api["can"]["rule"], project
            assert api["can"]["copy"] == ["codex"], project


def test_hooks_sit_under_your_settings(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    answer = _map(home)
    settings = next(g for g in answer["groups"] if g["key"] == "settings")
    hooks = {i["name"]: i for i in settings["items"]}
    assert set(hooks) == {"PreToolUse: Bash", "afterFileEdit"}
    assert all(h["kind"] == "hook" and h["source"] == "Your settings" for h in hooks.values())
    assert hooks["PreToolUse: Bash"]["by"] == {"claude_code": "on", "cursor": "on"}
    assert hooks["PreToolUse: Bash"]["through"] == {"cursor": "claude_code"}
    assert hooks["afterFileEdit"]["by"] == {"cursor": "on"}
    # Hooks are nowhere else.
    others = [i for g in answer["groups"] if g["key"] != "settings" for i in g["items"]]
    assert all(i["kind"] != "hook" for i in others)


def test_a_marketplace_plugin_no_client_has_is_not_on_the_map(tmp_path):
    items = _items(_map(build_demo_home(tmp_path, "medium")))
    # demo-market offers test-helper and db-tools, and no client has them.
    assert "test-helper" not in items and "db-tools" not in items
    # Account plugins are not on this computer.
    assert not any("account" in name.lower() for name in items)
    assert all(i["by"] for i in items.values())


def test_library_map_answer_has_no_paths_outside_technical(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    answer = _map(home, str(home / "work/atlas"))
    outside: list[str] = []

    def walk(value, key=None):
        if key == "technical":
            return
        if isinstance(value, dict):
            for k, v in value.items():
                walk(v, k)
        elif isinstance(value, list):
            for v in value:
                walk(v)
        elif key == "skill" and re.fullmatch("project/[^/]+", str(value)):
            return  # a project's own skill: an id with one folder name, not a path
        elif isinstance(value, str):
            outside.append(value)

    walk(answer)
    assert outside
    assert not [s for s in outside if "/" in s or s.startswith("~") or str(home) in s]
    text = json.dumps(answer)
    for command in ("echo check", "server.js", "node"):
        assert command not in text
    # The paths are there, under Technical details.
    items = _items(answer)
    superpowers = items["superpowers"]["technical"]
    assert superpowers["path"].startswith(str(home / ".claude/plugins/cache"))
    assert superpowers["marketplace"] == str(home / ".claude/plugins/marketplaces" / MARKET)
    assert items["brandkit"]["technical"]["path"].startswith(str(home / ".claude/skills"))
    assert items["PreToolUse: Bash"]["technical"]["path"] == str(home / ".claude/settings.json")


def test_each_item_names_the_inventory_items_of_each_client(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    atlas = home / "work/atlas"
    _write(
        atlas / ".claude/settings.local.json", {"enabledPlugins": {f"superpowers@{MARKET}": False}}
    )
    inventory, adapters = _read(home)
    by_id = {i.id: i for i in inventory.items}
    items = _items(library_map(inventory, adapters, str(atlas)))
    superpowers = items["superpowers"]["items"]
    assert set(superpowers) == {"claude_code", "cursor"}
    # The deciding one first: the project's local rule, then the user's install.
    assert [by_id[i].scope for i in superpowers["claude_code"]] == [Scope.LOCAL, Scope.USER]
    assert by_id[superpowers["cursor"][0]].client == "cursor"
    # Every client with a state has its ids; "via" has none.
    for item in items.values():
        assert set(item["items"]) == {c for c, s in item["by"].items() if s != "via"}
        assert all(item["items"].values())


def test_a_plugin_whose_state_kitden_does_not_know_stays_on_the_map(tmp_path):
    # Only Codex's plugin list knows whether calendar is on, and it gave no answer.
    items = _items(_map(build_demo_home(tmp_path, "large")))
    calendar = items["calendar"]
    assert calendar["group"] == "marketplace:openai-curated-remote"
    assert calendar["by"] == {"codex": "unknown"}
    assert calendar["items"]["codex"]


def test_a_plugin_with_no_marketplace_is_under_other_plugins(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    inventory, adapters = _read(home)
    cursor = next(i for i in inventory.items if i.name == "ui-kit@cursor-public")
    inventory.items[inventory.items.index(cursor)] = replace(cursor, name="plugin 501")
    answer = library_map(inventory, adapters, None)
    other = next(g for g in answer["groups"] if g["key"] == "other")
    assert (other["name"], other["icon"], other["kind"]) == ("Other plugins", "puzzle", "other")
    assert [i["name"] for i in other["items"]] == ["plugin 501"]
    keys = [g["key"] for g in answer["groups"]]
    assert keys.index("other") == keys.index("skills") - 1  # after the marketplaces


def test_a_client_kitden_could_not_read_draws_no_link(tmp_path):
    answer = _map(build_demo_home(tmp_path, "medium"), broken="cursor")
    clients = {c["id"]: (c["state"], c["words"]) for c in answer["clients"]}
    assert clients["cursor"] == ("unreadable", "Could not read")
    items = _items(answer)
    assert not any("cursor" in i["by"] for i in items.values())
    # What another client has stays; what only Cursor had is not on the map.
    assert items["superpowers"]["by"] == {"claude_code": "on"}
    assert "ui-kit" not in items and "ui-polish" not in items


def test_the_route_answers_for_a_project_that_is_gone(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    app = create_app(demo_build(home), token="tok", port=47800, home=home, demo=True)
    with TestClient(app, base_url=ORIGIN, follow_redirects=False) as page:
        page.get("/?token=tok")
        # A gone folder is no row of the short list; its id from the inner list still reads.
        listed = page.get("/api/projects").json()
        assert not any(p["path"].endswith("old-app") for p in listed)
        gone = {"id": Project(str(home / "work/old-app"), False).id}
        for path in ["/api/library-map", "/api/gateway-view"]:
            response = page.get(f"{path}?project={gone['id']}")
            assert response.status_code == 200, path
        answer = page.get(f"/api/library-map?project={gone['id']}").json()
        assert answer["project"]["id"] == gone["id"]
        assert "superpowers" in _items(answer)
        assert page.get("/api/library-map?project=nope").status_code == 404


def test_each_item_says_what_details_can_offer(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    items = _items(_map(home))
    # superpowers: Codex can still add it; Claude Code can turn it off. Cursor is never offered:
    # it gets plugins through Claude Code, and has no switch of its own.
    assert items["superpowers"]["can"] == {
        "add": ["codex"],
        "not_here": {},
        "off": ["claude_code"],
        "on": [],
        "remove": ["claude_code"],
        "project": [],
        "local": [],
        "shared": [],
        "project_switch": [],
    }
    # Off already: Claude Code can turn it on again, or remove it. A bundled plugin no marketplace
    # offers: nothing to add, only Codex's switch.
    assert items["pr-review"]["can"] == {
        "add": ["codex"],
        "not_here": {},
        "off": [],
        "on": ["claude_code"],
        "remove": ["claude_code"],
        "project": [],
        "local": [],
        "shared": [],
        "project_switch": [],
    }
    assert items["browser"]["can"] == {
        "add": [],
        "not_here": {},
        "off": ["codex"],
        "on": [],
        "remove": ["codex"],
        "project": [],
        "local": [],
        "shared": [],
        "project_switch": [],
    }
    assert items["ui-kit"]["can"] == {
        "add": [],
        "not_here": {},
        "off": [],
        "on": [],
        "remove": [],
        "project": [],
        "local": [],
        "shared": [],
        "project_switch": [],
    }
    # A skill: each client that loads its own copy has a rule; Cursor has none.
    assert items["brandkit"]["can"] == {
        "add": ["codex"],
        "not_here": {},
        "off": ["claude_code"],
        "on": [],
        "rule": {"claude_code": ["on", "name-only", "off"]},
        "remove": ["claude_code"],
        "project": [],
        "local": [],
        "shared": [],
        "copy": [],
        "now": {"claude_code": "on", "cursor": "on"},
    }
    assert items["code-review"]["can"] == {
        "add": ["claude_code"],
        "not_here": {},
        "off": ["codex"],
        "on": [],
        "rule": {"codex": ["on", "off"]},
        "remove": ["codex"],
        "project": [],
        "local": [],
        "shared": [],
        "copy": [],
        "now": {"codex": "on", "cursor": "on"},
    }
    assert items["ui-polish"]["can"] == {
        "add": ["claude_code", "codex"],
        "not_here": {},
        "off": [],
        "on": [],
        "rule": {},
        "remove": ["cursor"],
        "project": [],
        "local": [],
        "shared": [],
        "copy": [],
        "now": {"cursor": "on"},
    }
    # A hook has no switch.
    assert items["PreToolUse: Bash"]["can"] == {}


def test_each_item_says_which_clients_can_remove_their_own_entry(tmp_path):
    # A link's x removes or turns off. A plugin's file entry and a skill's own folder can be
    # removed; Cursor's plugin (it gets it through Claude Code) and a skill read through another
    # client's folder cannot.
    home = build_demo_home(tmp_path, "medium")
    items = _items(_map(home))
    assert items["superpowers"]["can"]["remove"] == ["claude_code"]
    assert items["browser"]["can"]["remove"] == ["codex"]
    assert items["ui-kit"]["can"]["remove"] == []
    assert items["pr-review"]["can"]["remove"] == ["claude_code"]  # off, but its own entry
    assert items["ui-polish"]["can"]["remove"] == ["cursor"]
    assert items["shared-style"]["can"]["remove"] == []
    assert "remove" not in items["PreToolUse: Bash"]["can"]


def test_a_skill_says_which_clients_can_take_a_copy_cursor_too(tmp_path):
    # A drag onto a client adds the skill there: the skill catalog's id and its routes. Cursor
    # can take one when the catalog gives it a route; here it reads Claude Code's folder.
    home = build_demo_home(tmp_path, "medium")
    items = _items(_map(home))
    assert items["brandkit"]["skill"] == "brandkit@skills"
    assert items["brandkit"]["can"] == {
        "add": ["codex"],
        "not_here": {},
        "off": ["claude_code"],
        "on": [],
        "rule": {"claude_code": ["on", "name-only", "off"]},
        "remove": ["claude_code"],
        "project": [],
        "local": [],
        "shared": [],
        "copy": [],
        "now": {"claude_code": "on", "cursor": "on"},
    }
    assert items["ui-polish"]["can"] == {
        "add": ["claude_code", "codex"],
        "not_here": {},
        "off": [],
        "on": [],
        "rule": {},
        "remove": ["cursor"],
        "project": [],
        "local": [],
        "shared": [],
        "copy": [],
        "now": {"cursor": "on"},
    }
    # A plugin's can stays as it was: never Cursor.
    assert items["superpowers"]["can"]["add"] == ["codex"]
    inventory, adapters = _read(home)
    inventory.items[:] = [
        i for i in inventory.items if not (i.client == "cursor" and i.name == "brandkit")
    ]
    brandkit = _items(library_map(inventory, adapters, None))["brandkit"]
    assert "cursor" not in brandkit["by"]
    assert brandkit["can"]["add"] == ["codex", "cursor"]


def test_skill_rules_say_where_one_project_can_turn_a_skill_off(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    inventory, adapters = _read(home)
    ids = {Path(p.path).name: p.id for p in inventory.projects}
    rules = library_map(inventory, adapters, None)["skill_rules"]
    assert set(rules) == {"projects", "outside"}
    # Only projects whose folder is there; one with no Claude Code settings yet cannot take a rule.
    assert rules["projects"][ids["website"]] == "ok"
    assert rules["projects"][ids["atlas"]] == "new"
    assert ids["old-app"] not in rules["projects"]
    # Rules in the project's shared settings or the user's stop none: Claude Code merges them.
    _write(home / "work/website/.claude/settings.json", {"skillOverrides": {"x": "off"}})
    settings = home / ".claude/settings.json"
    _write(settings, {**json.loads(settings.read_text()), "skillOverrides": {"y": "off"}})
    assert _map(home)["skill_rules"]["projects"][ids["website"]] == "ok"


def test_details_of_a_skill_turned_off_in_one_project_say_so(tmp_path):
    # Claude Code's /skills menu writes skillOverrides in the project's settings.local.json.
    home = build_demo_home(tmp_path, "medium")
    atlas = home / "work/atlas"
    _write(atlas / ".claude/settings.local.json", {"skillOverrides": {"brandkit": "off"}})
    app = create_app(demo_build(home), token="tok", port=47800, home=home, demo=True)
    with TestClient(app, base_url=ORIGIN, follow_redirects=False) as page:
        page.get("/?token=tok")
        project = next(p for p in page.get("/api/projects").json() if p["path"] == str(atlas))
        url = f"/api/explain?kind=skill&name=brandkit&project={project['id']}"
        found = page.get(url).json()["definitions"]
        claude = next(d for d in found if d["client"] == "claude_code")
        assert claude["enabled"] == "off"
        assert claude["loads"] is False
        assert claude["why"] == "Does not load: it is turned off."
        # With no project picked, the shared setup still loads it.
        shared = page.get("/api/explain?kind=skill&name=brandkit").json()["definitions"]
        assert next(d for d in shared if d["client"] == "claude_code")["enabled"] == "on"


def test_turn_off_for_all_projects_acts_only_on_the_users_own_entry(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    atlas = home / "work/atlas"
    # The project's shared settings turn two plugins on: one the user has off, one on.
    plugins = {f"pr-review@{MARKET}": True, f"superpowers@{MARKET}": True}
    _write(atlas / ".claude/settings.json", {"enabledPlugins": plugins})
    here = _items(_map(home, str(atlas)))
    # The project's entry decides: only "Turn off in this project…", never its shared file.
    assert here["pr-review"]["can"]["off"] == []
    assert here["superpowers"]["can"]["off"] == []
    # With no project picked, the user's own entry decides.
    assert _items(_map(home))["superpowers"]["can"]["off"] == ["claude_code"]
    # A user skill a project's rule decides: no rule for all projects from there either.
    _write(atlas / ".claude/settings.local.json", {"skillOverrides": {"brandkit": "on"}})
    assert _items(_map(home, str(atlas)))["brandkit"]["can"]["off"] == []


def test_a_project_only_skill_gets_no_rule_for_all_projects(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    website = home / "work/website"
    skill = website / ".claude/skills/site-notes/SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text("---\nname: site-notes\ndescription: Notes for the site.\n---\nWrite notes.\n")
    items = _items(_map(home, str(website)))
    assert items["site-notes"]["group"] == "project"
    assert items["site-notes"]["by"]["claude_code"] == "on"
    # Not the user's settings file: Details offers a rule in this project instead.
    assert items["site-notes"]["can"]["off"] == []


def test_turn_on_and_remove_never_act_on_a_projects_own_entry(tmp_path):
    # website's shared settings turn superpowers off. Turn on and Remove would write that
    # committed file (and Remove would bring it back on there), so Claude Code is left out; Details
    # say where its setting comes from instead.
    home = build_demo_home(tmp_path, "medium")
    website = str(home / "work/website")
    off = _items(_map(home, website))["superpowers"]
    assert off["by"]["claude_code"] == "off"
    assert (off["can"]["on"], off["can"]["remove"], off["can"]["off"]) == ([], [], [])
    assert off["can"]["project"] == ["claude_code", "cursor"]
    # A project that turns on a plugin that is off for all projects: no Turn off, no Remove, no
    # x for that client either (they would act on the project's entry).
    atlas = home / "work/atlas"
    _write(atlas / ".claude/settings.json", {"enabledPlugins": {"pr-review@demo-market": True}})
    on = _items(_map(home, str(atlas)))["pr-review"]
    assert on["by"]["claude_code"] == "on"
    assert (on["can"]["on"], on["can"]["remove"], on["can"]["off"]) == ([], [], [])
    assert on["can"]["project"] == ["claude_code"]
    # For all projects the same plugin keeps its own Turn on and Remove.
    everywhere = _items(_map(home))["pr-review"]
    assert everywhere["can"]["on"] == ["claude_code"] and everywhere["can"]["project"] == []


def test_skill_rules_for_a_project_in_a_repository_subfolder(tmp_path):
    # atlas is a git repository; atlas/web is a known project in it.
    home = build_demo_home(tmp_path, "medium")
    inventory, _adapters = _read(home)
    web = next(p.id for p in inventory.projects if p.path.endswith("atlas/web"))
    atlas = home / "work/atlas"
    (atlas / ".git").mkdir()
    (atlas / "web/.claude").mkdir()
    # The root has no .claude folder: the rule goes in web's own file, so web is not "new".
    assert _map(home)["skill_rules"]["projects"][web] == "ok"
    # The rule goes in the root's file; rules in web's own local file do not stop it.
    (atlas / ".claude").mkdir()
    _write(atlas / "web/.claude/settings.local.json", {"skillOverrides": {"x": "off"}})
    assert _map(home)["skill_rules"]["projects"][web] == "ok"


def test_a_project_whose_rule_file_kitden_does_not_write_is_outside(tmp_path):
    # api is a known project outside home in the repository /srv/repo, which is not a project:
    # Claude Code keeps api's local settings at that root, where the engine does not write.
    home = build_demo_home(tmp_path, "medium")
    repo = tmp_path / "srv/repo"
    api = repo / "api"
    (repo / ".git").mkdir(parents=True)
    (repo / ".claude").mkdir()
    _write(api / ".claude/settings.local.json", {"skillOverrides": {"brandkit": "off"}})
    state = home / ".claude.json"
    data = json.loads(state.read_text())
    data["projects"][str(api)] = {}
    state.write_text(json.dumps(data))
    inventory, adapters = _read(home)
    ids = {p.path: p.id for p in inventory.projects}
    rules = library_map(inventory, adapters, None)["skill_rules"]
    assert rules["projects"][ids[str(api)]] == "outside"
    assert rules["outside"] == {ids[str(api)]: "repo"}
    # api's local file decides brandkit, but nothing offers to take its key out.
    brandkit = _items(library_map(inventory, adapters, str(api)))["brandkit"]
    assert brandkit["can"]["project"] == ["claude_code"]
    assert brandkit["can"]["local"] == []
    # The page asks the engine's own test.
    roots = writable_roots(home, inventory)
    assert not writable(repo / ".claude/settings.local.json", home, roots)
    assert writable(api / ".claude/settings.local.json", home, roots)
    # The root as a known project too: Kitden writes there.
    data["projects"][str(repo)] = {}
    state.write_text(json.dumps(data))
    inventory, adapters = _read(home)
    rules = library_map(inventory, adapters, None)["skill_rules"]
    assert rules["projects"][ids[str(api)]] == "ok"
    assert rules["outside"] == {}


def test_a_marketplace_group_names_each_clients_entry_for_its_commands(tmp_path):
    # Final fix wave: "Commands…" on a marketplace's caption reads /api/commands for each entry.
    home = build_demo_home(tmp_path, "medium")
    inventory, adapters = _read(home)
    answer = library_map(inventory, adapters, None)
    market = next(g for g in answer["groups"] if g["key"] == f"marketplace:{MARKET}")
    by_id = {i.id: i for i in inventory.items}
    assert market["entries"]
    for client, item_id in market["entries"].items():
        item = by_id[item_id]
        assert (item.client, item.kind.value, item.name) == (client, "marketplace", MARKET)
    # Other groups have none.
    assert all("entries" not in g for g in answer["groups"] if g["kind"] != "marketplace")
    app = create_app(lambda: inventory, token="tok", port=47800, home=home)
    with TestClient(app, base_url=ORIGIN) as page:
        page.get("/?token=tok")
        item_id = next(iter(market["entries"].values()))
        labels = [c["label"] for c in page.get(f"/api/commands?item={item_id}").json()["commands"]]
        assert labels and labels[0].startswith(("Remove from", "Change in"))


def test_sibling_projects_in_one_repository_each_have_their_own_copy_of_a_root_rule(tmp_path):
    # Final fix wave: atlas/web and atlas/api both read the root's .claude/settings.local.json.
    # Each project's item from it has its own id, so each project's map and List stay right.
    home = build_demo_home(tmp_path, "medium")
    atlas = home / "work/atlas"
    (atlas / ".git").mkdir()
    (atlas / "api").mkdir()
    _write(
        atlas / ".claude/settings.local.json", {"enabledPlugins": {f"superpowers@{MARKET}": False}}
    )
    state = home / ".claude.json"
    data = json.loads(state.read_text())
    data["projects"][str(atlas / "api")] = {}
    state.write_text(json.dumps(data))
    inventory, adapters = _read(home)
    root = str(atlas / ".claude/settings.local.json")
    copies = [i for i in inventory.items if i.source.path == root]
    # atlas reads it as its own file; web and api as their repository root's.
    assert sorted(i.project for i in copies) == [str(atlas), str(atlas / "api"), str(atlas / "web")]
    assert len({i.id for i in copies}) == 3
    # Each project's own map says its rule turns superpowers off there, by its own item.
    by_id = {i.id: i for i in inventory.items}
    for project in ("web", "api"):
        path = str(atlas / project)
        item = _items(library_map(inventory, adapters, path))["superpowers"]
        assert item["by"]["claude_code"] == "off", project
        assert item["here"]["claude_code"] is True, project
        assert by_id[item["items"]["claude_code"][0]].project == path, project
        # Details name the folder that holds the file: the repository's, not the project's.
        assert item["can"]["local_in"] == {"claude_code": "atlas"}, project
        # The List shows it off there too.
        listed = library_list(inventory, adapters, path)
        row = next(i for g in listed["groups"] for i in g["items"] if i["name"] == "superpowers")
        assert row["cells"]["claude_code"]["state"] == "off", project
    # In atlas itself the file is its own: no other folder to name.
    own = _items(library_map(inventory, adapters, str(atlas)))["superpowers"]
    assert "local_in" not in own["can"]


def test_a_plugin_copy_removes_only_itself_though_plugins_share_one_settings_file():
    """Claude Code keeps every plugin in settings.json: Keep this one… must not pick another."""
    from kitden.model import Item, ItemKind, Source, SourceKind
    from kitden.views.inventory import Inventory
    from kitden.views.library_map import _copy

    def plugin(name):
        source = Source(
            kind=SourceKind.FILE, path="/h/.claude/settings.json", owner_client="claude_code"
        )
        return Item(
            client="claude_code",
            kind=ItemKind.PLUGIN,
            name=name,
            source=source,
            scope=Scope.USER,
            actions=("plugin.remove",),
        )

    other, first, second = plugin("aaa@m"), plugin("x@a"), plugin("x@b")
    inventory = Inventory(clients=[], items=[other, first, second])
    for copy in (first, second):
        said = _copy(inventory, copy, "claude_code", None)
        assert (said["remove"], said["also"], said["where"]) == (copy.id, [], copy.name[2:])


def test_an_unknown_plugin_says_why_in_details(tmp_path):
    items = _items(_map(build_demo_home(tmp_path, "large")))
    assert items["calendar"]["note"] == REMOTE_HINT


def _codex_map(tmp_path: Path, *plugins: tuple[str, str]) -> dict:
    """The map of a Codex home with these `app-…` plugins (id, display name) added."""
    home = make_home(tmp_path, "codex/0.159.2")
    for id, name in plugins:
        app_plugin(home, id, name)
    adapters = {a.id: a for a in default_adapters(home)}
    return library_map(build_inventory(home), adapters, None)


def test_a_codex_plugin_shows_its_display_name_and_keeps_its_id(tmp_path):
    app = _items(_codex_map(tmp_path, ("app-6a3293e1", "Photo Studio")))["Photo Studio"]
    assert (app["plugin"], app["technical"]["id"]) == ("app-6a3293e1@openai-curated-remote",) * 2


def test_a_plugin_without_a_display_name_has_no_id_row(tmp_path):
    items = _items(_codex_map(tmp_path, ("app-6a3293e1", "Photo Studio")))
    assert "id" not in items["gmail"]["technical"]


def test_two_plugins_with_one_display_name_keep_their_ids(tmp_path):
    answer = _codex_map(tmp_path, ("app-6a3293e1", "Photo Studio"), ("app-77aa", "Photo Studio"))
    items = _items(answer)
    assert {"app-6a3293e1", "app-77aa"} <= set(items)
    assert "Photo Studio" not in items
    assert "id" not in items["app-77aa"]["technical"]


def test_a_display_name_that_is_another_plugins_name_keeps_the_id(tmp_path):
    answer = _codex_map(tmp_path, ("app-6a3293e1", "Gmail"))
    group = next(g for g in answer["groups"] if g["name"] == "openai-curated-remote")
    assert sorted(i["name"] for i in group["items"]) == ["app-6a3293e1", "gmail"]


def test_a_display_name_with_markup_stays_plain_text(tmp_path):
    items = _items(_codex_map(tmp_path, ("app-6a3293e1", "<b>x</b>")))
    assert items["<b>x</b>"]["plugin"] == "app-6a3293e1@openai-curated-remote"


# The organization's lock (claude_code.ORG_OFF): a locked skill has no switch.


def _lock(home: Path, lock) -> None:
    """The organization's lock, in the folder demo_adapters gives the sample."""
    _write(home / ".no-org-settings/managed-settings.json", {"strictPluginOnlyCustomization": lock})


def test_a_locked_skill_has_no_switch(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    assert "claude_code" in _items(_map(home))["brandkit"]["can"]["rule"]
    _lock(home, ["skills"])
    inventory, adapters = _read(home)
    entry = _items(library_map(inventory, adapters, None))["brandkit"]
    (item,) = [i for i in inventory.items if i.name == "brandkit" and i.client == "claude_code"]
    assert item.change_hint == ORG_OFF
    assert entry["can"]["rule"] == {} and brief(item)["switch"] == []
    context = context_view(inventory, home, home / ".codex", None, {})["clients"]
    (claude,) = [c for c in context if c["client"] == "claude_code"]
    assert [s["switch"] for s in claude["skills"] if s["name"] == "brandkit"] == [[]]


def test_every_view_shows_a_locked_home(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    _lock(home, True)
    inventory, adapters = _read(home)
    assert any(i.state_scope is Scope.MANAGED for i in inventory.items)
    atlas = str(home / "work/atlas")
    for project in (None, atlas):
        assert library_map(inventory, adapters, project)["groups"]
        assert map_dict(inventory, load_map(inventory, project))
        assert context_view(inventory, home, home / ".codex", project, {})["clients"]


def test_an_off_items_note_is_its_reason(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    _lock(home, ["skills"])
    entry = _items(_map(home))["brandkit"]
    assert entry["note"] == ORG_OFF


def _own_skills_map(home: Path) -> dict:
    inventory = build_inventory(home)
    return library_map(inventory, {a.id: a for a in default_adapters(home)}, None)


def test_codex_own_skills_are_a_group_with_on_and_off_only(tmp_path):
    answer = _own_skills_map(own_skills_home(tmp_path))
    group = next(g for g in answer["groups"] if g["key"] == "built_in_codex")
    assert (group["name"], group["icon"], group["kind"]) == (
        SOURCE_BUILT_IN_CODEX,
        "package-open",
        "built_in",
    )
    imagegen = next(i for i in group["items"] if i["name"] == "imagegen")
    assert imagegen["source"] == SOURCE_BUILT_IN_CODEX
    can = imagegen["can"]
    assert (can["add"], can["remove"], can["off"], can["on"]) == ([], [], ["codex"], [])
    assert can["rule"] == {"codex": ["on", "off"]}
    assert "skill" not in imagegen


def test_bundled_off_leaves_codex_own_skills_with_no_switch(tmp_path):
    home = own_skills_home(tmp_path)
    config = home / ".codex/config.toml"
    config.write_text(config.read_text() + "\n[skills.bundled]\nenabled = false\n")
    group = next(g for g in _own_skills_map(home)["groups"] if g["key"] == "built_in_codex")
    imagegen = next(i for i in group["items"] if i["name"] == "imagegen")
    assert imagegen["by"] == {"codex": "off"}
    assert (imagegen["can"]["rule"], imagegen["can"]["on"]) == ({}, [])
    assert imagegen["note"] == CODEX_BUNDLED_OFF


def test_a_codex_own_skill_is_never_kept_or_removed_as_a_copy(tmp_path):
    home = own_skills_home(tmp_path, ".codex/skills")
    answer = _own_skills_map(home)
    entries = [i for g in answer["groups"] for i in g["items"] if i["name"] == "skill-creator"]
    own = next(i for i in entries if i["source"] == SOURCE_BUILT_IN_CODEX)
    mine = next(i for i in entries if i["source"] != SOURCE_BUILT_IN_CODEX)
    assert "copies" not in own
    copies = mine["copies"]["codex"]["list"]
    assert [c["where"] for c in copies if c["remove"]] == ["~/.codex/skills"]
    assert all(c["keep"] is None for c in copies)


# A Kit takes one exact copy per client: the skill's `kit` names it, or says
# why there is none. Only with a project picked, and only on skills.


def _skill(home: Path, folder: str, name: str, words: str = "A skill.") -> None:
    path = home / folder / name / "SKILL.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\nname: {name}\ndescription: {words}\n---\n\n# {name}\n")


def test_a_skill_names_the_copy_a_kit_takes_for_each_client(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    atlas = str(home / "work/atlas")
    items = _items(_map(home, atlas))
    brandkit = items["brandkit"]
    assert brandkit["kit"] == {
        "claude_code": {"id": brandkit["items"]["claude_code"][0]},
        "cursor": {"id": brandkit["items"]["cursor"][0]},
    }
    # Each client's own copy: never one id for two clients.
    assert brandkit["kit"]["claude_code"] != brandkit["kit"]["cursor"]
    assert items["code-review"]["kit"]["codex"] == {"id": items["code-review"]["items"]["codex"][0]}
    assert items["api-style"]["kit"]["codex"] == {"id": items["api-style"]["items"]["codex"][0]}
    # Under All projects there is no Kit place, and a plugin never has one.
    assert not any("kit" in i for i in _items(_map(home)).values())
    assert not any("kit" in i for i in items.values() if i["kind"] != "skill")


def test_a_built_in_skill_is_never_a_kit_copy_while_a_users_one_of_its_name_is(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    _skill(home, ".codex/skills/.system", "skill-creator")
    _skill(home, ".codex/skills", "skill-creator", "Makes a new skill from a description.")
    answer = _map(home, str(home / "work/atlas"))
    entries = [i for g in answer["groups"] for i in g["items"] if i["name"] == "skill-creator"]
    built_in = next(i for i in entries if i["source"] == SOURCE_BUILT_IN_CODEX)
    mine = next(i for i in entries if i["source"] != SOURCE_BUILT_IN_CODEX)
    assert built_in["kit"] == {"codex": {"why": "Built into Codex"}}
    assert mine["kit"]["codex"] == {"id": mine["items"]["codex"][0]}
    # Codex's own skills, on or off, are built in first.
    items = _items(answer)
    assert items["skill-installer"]["kit"] == {"codex": {"why": "Built into Codex"}}
    assert items["imagegen"]["kit"] == {"codex": {"why": "Built into Codex"}}


def test_a_shadowed_copy_is_never_the_kit_copy(tmp_path):
    # atlas has its own Claude Code copy of brandkit; the user's copy wins there.
    home = build_demo_home(tmp_path, "medium")
    atlas = home / "work/atlas"
    _skill(atlas, ".claude/skills", "brandkit")
    inventory, adapters = _read(home)
    mine = next(
        i
        for i in inventory.items
        if i.name == "brandkit" and i.client == "claude_code" and i.project is None
    )
    theirs = next(
        i
        for i in inventory.items
        if i.name == "brandkit" and i.client == "claude_code" and i.project
    )
    kit = _items(library_map(inventory, adapters, str(atlas)))["brandkit"]["kit"]
    assert kit["claude_code"] == {"id": mine.id}
    assert theirs.id not in str(kit)


def test_a_copy_that_only_loses_says_another_copy_loads_instead():
    from kitden.views.library_map import KIT_WHY, kit_copy

    assert kit_copy("on", ["a"], loaded=set(), shadowed={"a"}) == {"why": KIT_WHY["shadowed"]}
    from kitden.views.kit_sources import SHADOWED

    assert KIT_WHY["shadowed"] == SHADOWED
    assert kit_copy("on", ["a", "b"], loaded={"a", "b"}, shadowed=set()) == {
        "why": KIT_WHY["twice"]
    }
    assert kit_copy("on", ["a", "b"], loaded={"b"}, shadowed={"a"}) == {"id": "b"}
    assert kit_copy("on", ["a"], loaded=set(), shadowed=set()) == {"why": KIT_WHY["unresolved"]}
    # A copy that needs a review goes by the same rule.
    assert kit_copy("review", ["a"], loaded={"a"}, shadowed=set()) == {"id": "a"}
    assert kit_copy("review", ["a", "b"], loaded={"a", "b"}, shadowed=set()) == {
        "why": KIT_WHY["twice"]
    }


def test_a_skill_a_client_loads_twice_is_no_kit_copy_there(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    _skill(home, ".agents/skills", "release-notes")
    notes = _items(_map(home, str(home / "work/atlas")))["release-notes"]
    assert len(notes["items"]["cursor"]) == 2
    assert notes["kit"]["cursor"] == {"why": "It loads more than once here"}
    assert notes["kit"]["claude_code"] == {"id": notes["items"]["claude_code"][0]}


def test_an_off_or_unknown_skill_is_no_kit_copy_and_one_to_review_is(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    atlas = home / "work/atlas"
    _write(atlas / ".claude/settings.local.json", {"skillOverrides": {"brandkit": "off"}})
    # Codex has a skill named release-notes with files of its own: not the one the others load.
    _skill(home, ".codex/skills", "release-notes", "Something else entirely.")
    inventory, adapters = _read(home)
    shared = next(
        i for i in inventory.items if i.name == "shared-style" and i.client == "claude_code"
    )
    inventory = replace(
        inventory,
        items=[replace(i, enabled=Enabled.UNKNOWN) if i is shared else i for i in inventory.items],
    )
    items = _items(library_map(inventory, adapters, str(atlas)))
    assert items["brandkit"]["kit"]["claude_code"] == {"why": "Turned off here"}
    assert items["shared-style"]["kit"]["claude_code"] == {
        "why": "Kitden does not know whether it loads here"
    }
    notes = items["release-notes"]
    assert notes["review"] == {"codex": NOT_THE_SAME}
    (own,) = notes["items"]["codex"]
    assert notes["kit"]["codex"] == {"id": own}


def test_a_project_skill_that_needs_a_review_goes_into_a_kit(tmp_path):
    # Claude Code loads the project's copy; Codex and Cursor both load another one from Codex's
    # folder, so Claude Code is the odd one.
    home = build_demo_home(tmp_path, "medium")
    project = home / "work/day-1"
    _skill(project, ".claude/skills", "dark-techno-samples")
    _skill(home, ".codex/skills", "dark-techno-samples", OWN)
    known = json.loads((home / ".claude.json").read_text())
    known["projects"][str(project)] = {}
    _write(home / ".claude.json", known)
    inventory, adapters = _read(home)
    samples = _items(library_map(inventory, adapters, str(project)))["dark-techno-samples"]
    own = {
        i.client: i.id
        for i in inventory.items
        if i.name == "dark-techno-samples" and i.client in ("claude_code", "codex")
    }
    assert samples["review"] == {"claude_code": NOT_THE_SAME}
    assert samples["kit"]["claude_code"] == {"id": own["claude_code"]}
    assert samples["kit"]["codex"] == {"id": own["codex"]}


# What the List says and the map must say too: a review, an unread file ------------------------

OWN = "Something else entirely."
NOT_THE_SAME = "Same name, another source."
SUPERPOWERS = ".claude/plugins/cache/demo-market/superpowers/7.0.0/skills/brainstorming"
MARKETPLACE = ".claude/plugins/marketplaces/demo-market"


def _two_house_styles(home: Path) -> None:
    _skill(home, ".claude/skills", "house-style")
    _skill(home, ".codex/skills", "house-style", OWN)


def _own_brainstorming(home: Path) -> None:
    _skill(home, ".agents/skills", "brainstorming", OWN)


def _plugins_brainstorming(home: Path) -> None:
    shutil.copytree(home / SUPERPOWERS, home / ".agents/skills/brainstorming")


def _offer(home: Path, name: str) -> Path:
    """The marketplace also offers `name`: superpowers' folder with another brainstorming."""
    market = home / MARKETPLACE
    folder = market / "plugins" / name
    shutil.copytree(market / "plugins/superpowers", folder)
    _skill(folder, "skills", "brainstorming", f"The one of {name}.")
    listing = market / ".claude-plugin/marketplace.json"
    data = json.loads(listing.read_text())
    data["plugins"].append({"name": name, "description": "Another.", "source": f"./plugins/{name}"})
    listing.write_text(json.dumps(data))
    return folder / "skills/brainstorming"


def _aaa_and_own(home: Path) -> None:
    _offer(home, "aaa")
    _own_brainstorming(home)


def _zzz_and_own(home: Path) -> None:
    _offer(home, "zzz")
    _own_brainstorming(home)


def _aaa_and_its_copy(home: Path) -> None:
    shutil.copytree(_offer(home, "aaa"), home / ".agents/skills/brainstorming")


def _brainstorming_in_atlas(home: Path) -> None:
    _skill(home / "work/atlas", ".claude/skills", "brainstorming", OWN)


def test_a_skill_that_needs_a_review_names_the_client_and_the_reason(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    _two_house_styles(home)
    adapters = {a.id: a for a in demo_adapters(home) if a.id != "cursor"}
    inventory = build_inventory(home, list(adapters.values()), [])
    items = _items(library_map(inventory, adapters, None))
    style = items["house-style"]
    assert style["review"] == {"codex": NOT_THE_SAME}
    assert style["by"]["codex"] == "on"
    assert "copies" not in style
    assert "review" not in items["brandkit"]

    # Cursor reads both folders: the card has a warning and a review.
    style = _items(_map(home))["house-style"]
    assert style["review"] == {"codex": NOT_THE_SAME}
    assert style["copies"]["cursor"]["say"] == "Cursor loads it twice:"


def test_a_skill_of_your_own_that_is_not_the_plugins_needs_a_review(tmp_path, monkeypatch):
    home = build_demo_home(tmp_path / "own", "medium")
    _own_brainstorming(home)
    card = _items(_map(home))["brainstorming"]
    assert card["review"] == {"codex": NOT_THE_SAME, "cursor": NOT_THE_SAME}
    assert card["by"] == {"codex": "on", "cursor": "on"}
    # The review changes no line and no switch.
    with monkeypatch.context() as patch:
        patch.setattr("kitden.views.library_map.other_skill", lambda *_: [])
        plain = _items(_map(home))["brainstorming"]
    assert "review" not in plain
    for key in ("by", "items", "through", "can"):
        assert card[key] == plain[key]

    # The plugin's own files are the plugin's skill.
    home = build_demo_home(tmp_path / "same", "medium")
    _plugins_brainstorming(home)
    assert "review" not in _items(_map(home))["brainstorming"]


def test_with_two_offers_of_one_name_the_first_in_the_catalog_counts(tmp_path):
    def card(change) -> dict:
        home = build_demo_home(tmp_path / change.__name__, "medium")
        change(home)
        return _items(_map(home))["brainstorming"]

    first = card(_aaa_and_own)
    assert list(first["review"]) == ["claude_code", "codex", "cursor"]
    assert "claude_code" not in first["by"]
    assert list(card(_zzz_and_own)["review"]) == ["codex", "cursor"]

    # Claude Code loads superpowers' skill, not the first offer: a review with no line, no switch.
    copy = card(_aaa_and_its_copy)
    assert copy["review"] == {"claude_code": NOT_THE_SAME}
    assert set(copy["by"]) == set(copy["items"]) == {"codex", "cursor"}
    assert "claude_code" not in json.dumps(copy["can"])


@pytest.mark.parametrize(
    ("change", "project"),
    [
        (_two_house_styles, None),
        (_own_brainstorming, None),
        (_plugins_brainstorming, None),
        (_aaa_and_own, None),
        (_zzz_and_own, None),
        (_aaa_and_its_copy, None),
        (_brainstorming_in_atlas, "work/atlas"),
    ],
)
def test_the_map_and_the_list_mark_the_same_reviews(tmp_path, change, project):
    home = build_demo_home(tmp_path, "medium")
    change(home)
    where = str(home / project) if project else None

    def compare(inventory, adapters) -> dict[str, list[str]]:
        groups = library_map(inventory, adapters, where)["groups"]
        mapped = {
            i["id"]: list(i.get("review", {}))
            for g in groups
            for i in g["items"]
            if i["kind"] == "skill"
        }
        listed = {
            i["id"]: [c for c, cell in i["cells"].items() if cell["state"] == "review"]
            for g in library_list(inventory, adapters, where)["groups"]
            for i in g["items"]
            if i["kind"] == "skill"
        }
        assert mapped == listed
        return mapped

    marked = compare(*_read(home))
    assert any(marked.values()) == (change is not _plugins_brainstorming)
    if change is _two_house_styles:  # and as its own test reads it, without Cursor
        adapters = {a.id: a for a in demo_adapters(home) if a.id != "cursor"}
        compare(build_inventory(home, list(adapters.values()), []), adapters)


def test_a_skill_is_not_blamed_for_two_plugins_copies(tmp_path):
    def read(name: str, change=None) -> tuple[dict, list[str]]:
        home = build_demo_home(tmp_path / name, "medium")
        settings = home / ".claude/settings.json"
        data = json.loads(settings.read_text())
        data["enabledPlugins"][f"pr-review@{MARKET}"] = True
        settings.write_text(json.dumps(data))
        review = home / ".claude/plugins/cache/demo-market/pr-review/1.0.0/skills/brainstorming"
        shutil.copytree(home / SUPERPOWERS, review)
        if change:
            change(home)
        inventory, adapters = _read(home)
        (row,) = [r for r in load_map(inventory, None) if r.name == "brainstorming"]
        return _items(library_map(inventory, adapters, None)), [f["text"] for f in row.flags]

    items, _ = read("plugins")
    assert "brainstorming" not in items
    assert "copies" not in items["superpowers"] and "copies" not in items["pr-review"]

    items, flags = read("same", _plugins_brainstorming)
    assert "Claude Code loads it twice" in flags
    assert "copies" not in items["brainstorming"] and "review" not in items["brainstorming"]

    items, _ = read("other", _own_brainstorming)
    assert list(items["brainstorming"]["review"]) == ["codex", "cursor"]
    assert "copies" not in items["brainstorming"]


def _unread(answer: dict) -> dict[str, dict]:
    """What each client of the map says it could not read."""
    return {c["id"]: c["unread"] for c in answer["clients"] if "unread" in c}


def test_a_client_says_which_file_kitden_could_not_read(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    (home / ".codex/config.toml").write_text("= broken")
    clients = {c["id"]: c for c in _map(home)["clients"]}
    assert clients["codex"]["unread"] == {
        "words": "Could not read config.toml",
        "why": "Could not read config.toml.",
    }
    assert "unread" not in clients["claude_code"] and "unread" not in clients["cursor"]


def test_a_file_two_clients_read_is_said_by_both_and_two_are_counted(tmp_path):
    home = build_demo_home(tmp_path / "files", "medium")
    (home / ".claude/settings.json").write_text("{")
    (home / ".claude.json").write_text("{")
    assert _unread(_map(home)) == {
        "claude_code": {
            "words": "Could not read .claude.json and 1 more",
            "why": "Could not read .claude.json. Could not read settings.json.",
        },
        "cursor": {
            "words": "Could not read settings.json",
            "why": "Could not read settings.json.",
        },
    }


@pytest.mark.skipif(hasattr(os, "geteuid") and os.geteuid() == 0, reason="root reads any folder")
def test_a_closed_folder_is_counted_with_the_files(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    (home / ".claude/settings.json").write_text("{")
    shut = home / ".claude/skills/shut"
    shut.mkdir()
    shut.chmod(0)
    try:
        said = _unread(_map(home))
    finally:
        shut.chmod(0o755)
    assert said["claude_code"]["words"] == "Could not read settings.json and 1 more"


def test_two_files_of_one_name_are_said_with_their_place(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    atlas = home / "work/atlas"
    (atlas / ".claude").mkdir(exist_ok=True)
    for folder in (home, atlas):
        (folder / ".claude/settings.json").write_text("{")
    assert _unread(_map(home, str(atlas)))["claude_code"] == {
        "words": "Could not read settings.json and 1 more",
        "why": "Could not read ~/.claude/settings.json. "
        "Could not read ~/work/atlas/.claude/settings.json.",
    }
    for project in (str(atlas / "web"), None):
        assert _unread(_map(home, project))["claude_code"] == {
            "words": "Could not read settings.json",
            "why": "Could not read settings.json.",
        }


def test_a_projects_unread_file_shows_only_there(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    assert _unread(_map(home)) == {}
    assert _unread(_map(home, str(home / "work/atlas"))) == {}
    assert _unread(_map(home, str(home / "work/website"))) == {
        "cursor": {"words": "Could not read mcp.json", "why": "Could not read mcp.json."}
    }


@pytest.mark.parametrize(
    ("file", "text", "clients"),
    [
        (".claude/settings.json", "{", ["claude_code", "cursor"]),
        (".codex/config.toml", "= broken", ["codex"]),
    ],
)
def test_a_file_that_breaks_after_a_good_read_is_said_the_same_way(tmp_path, file, text, clients):
    home = build_demo_home(tmp_path, "medium")
    last = LastGood()
    keep_last_good(_read(home)[0], last, "2026-10-22T14:02:00+00:00")
    (home / file).write_text(text)
    first = _unread(_map(home))
    inventory, adapters = _read(home)
    kept = keep_last_good(inventory, last, "2026-10-22T14:05:00+00:00")
    assert any(i.stale_at for i in kept.items)
    assert _unread(library_map(kept, adapters, None)) == first
    assert list(first) == clients


def test_a_client_not_read_at_all_has_no_file_to_name(tmp_path):
    answer = _map(build_demo_home(tmp_path, "medium"), broken="cursor")
    cursor = next(c for c in answer["clients"] if c["id"] == "cursor")
    assert (cursor["state"], cursor["words"]) == ("unreadable", "Could not read")
    assert "unread" not in cursor


TRUST = PROJECT_TRUST.format(name="website")
UI_KIT = "ui-kit@cursor-public"


def test_with_a_project_an_item_says_where_it_cannot_go(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    atlas = _map(home, str(home / "work/atlas"))  # Codex trusts it
    plugins = {"codex": CODEX_PROJECT, "cursor": CURSOR_PROJECT}
    assert atlas["not_here"] == {"plugin": plugins, "skill": {}}
    can = _items(atlas)["superpowers"]["can"]
    assert (can["add"], can["not_here"]) == ([], {"codex": CODEX_PROJECT})
    can = _items(atlas)["brandkit"]["can"]
    assert "codex" in can["add"]
    assert can["not_here"] == {}

    website = _map(home, str(home / "work/website"))  # Codex does not
    assert website["not_here"] == {"plugin": plugins, "skill": {"codex": TRUST}}
    can = _items(website)["brandkit"]["can"]
    assert "codex" not in can["add"]
    assert can["not_here"] == {"codex": "To add it to website, trust website in Codex first."}

    everywhere = _map(home)
    assert everywhere["not_here"] == {"plugin": {}, "skill": {}}
    assert _items(everywhere)["superpowers"]["can"]["add"] == ["codex"]

    shared = _map(home, str(home))
    said = SHARED_PLACE.format(name=home.name, client="Claude Code")
    assert [shared["not_here"][kind]["claude_code"] for kind in ("plugin", "skill")] == [said] * 2
    adds = [i["can"].get("add", []) for i in _items(shared).values()]
    assert not any("claude_code" in add for add in adds)


def test_a_plugin_cursor_lacks_says_where_cursor_adds_it(tmp_path):
    # browser is Codex's, and no marketplace offers it: nothing to say. test-helper is offered,
    # and only Codex has it.
    home = build_demo_home(tmp_path, "medium")
    config = home / ".codex/config.toml"
    text = config.read_text() + f'\n[plugins."test-helper@{MARKET}"]\nenabled = true\n'
    config.write_text(text)
    items = _items(_map(home, str(home / "work/atlas")))
    assert items["test-helper"]["by"]["cursor"] == "via"
    can = items["test-helper"]["can"]
    assert (can["add"], can["not_here"]) == (["claude_code"], {"cursor": CURSOR_PROJECT})
    assert items["browser"]["can"]["not_here"] == {}


def test_a_plugin_claude_code_has_in_one_project_is_cursors_there_only(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    atlas, name = home / "work/atlas", f"test-helper@{MARKET}"
    _write(atlas / ".claude/settings.json", {"enabledPlugins": {name: True}})
    installed = home / ".claude/plugins/installed_plugins.json"
    record = json.loads(installed.read_text())
    record["plugins"][name] = [
        {"scope": "project", "projectPath": str(atlas), "installPath": str(home / "x")}
    ]
    _write(installed, record)

    here = _items(_map(home, str(atlas)))["test-helper"]
    assert here["by"] == {"claude_code": "on", "cursor": "on"}
    assert here["through"] == {"cursor": "claude_code"}
    assert "copies" not in here  # one copy, not two
    assert here["can"]["project"] == ["claude_code", "cursor"]
    for project in (None, str(home / "work/website")):
        assert "cursor" not in _items(_map(home, project))["test-helper"]["by"]


def _only_claude_code_knows(home: Path, install: dict) -> str:
    """work/newone, a project only Claude Code knows, turns test-helper on; `install` is added to
    its install record."""
    new, name = home / "work/newone", f"test-helper@{MARKET}"
    _write(new / ".claude/settings.json", {"enabledPlugins": {name: True}})
    state = json.loads((home / ".claude.json").read_text())
    state["projects"][str(new)] = {}
    _write(home / ".claude.json", state)
    installed = home / ".claude/plugins/installed_plugins.json"
    record = json.loads(installed.read_text())
    record["plugins"][name] = [{"scope": "project", "projectPath": str(new), **install}]
    _write(installed, record)
    return str(new)


def _cells(home: Path, project: str | None) -> dict[str, dict]:
    inventory, adapters = _read(home)
    groups = library_list(inventory, adapters, project)["groups"]
    return {i["name"]: i["cells"] for g in groups for i in g["items"] if i["kind"] == "plugin"}


def test_a_plugin_in_a_project_only_claude_code_knows_is_cursors_there_too(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    new = _only_claude_code_knows(home, {"installPath": str(home / "x")})
    here = _items(_map(home, new))["test-helper"]
    assert here["by"] == {"claude_code": "on", "cursor": "on"}
    assert here["through"] == {"cursor": "claude_code"}
    assert _cells(home, new)["test-helper"]["cursor"]["state"] == "on"
    everywhere = _items(_map(home))["test-helper"]
    assert "cursor" not in everywhere["by"]
    assert _cells(home, None)["test-helper"]["cursor"]["state"] != "via"


def test_cursor_is_not_told_to_wait_for_a_plugin_claude_code_has(tmp_path):
    # An install with no `installPath` never loads in Cursor.
    home = build_demo_home(tmp_path, "medium")
    new = _only_claude_code_knows(home, {})
    for project in (new, None):
        item = _items(_map(home, project))["test-helper"]
        assert item["by"] == {"claude_code": "on"}
        cell = _cells(home, project)["test-helper"]["cursor"]
        assert cell["state"] != "via"
        assert "Claude Code" not in (cell["reason"] or "")


def test_a_projects_own_skill_can_be_added_there(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    style = _items(_map(home, str(home / "work/atlas")))["api-style"]
    assert style["skill"] == "project/api-style"
    # Codex and Cursor already read its folder.
    assert style["can"]["add"] == ["claude_code"]


def test_a_plugin_says_which_clients_can_take_its_skills(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    atlas, website = str(home / "work/atlas"), str(home / "work/website")
    components = {
        "skill": f"ui-components@{UI_KIT}",
        "add": ["claude_code", "codex"],
        "not_here": {},
        "has": ["cursor"],
    }

    def skills(name: str, project: str | None = None) -> dict:
        return _items(_map(home, project))[name]["skills"]

    def brainstorming() -> tuple[list[str], list[str]]:
        part = skills("superpowers")["parts"]["brainstorming"]
        return part["add"], part["has"]

    for project in (None, atlas):
        kit = skills("ui-kit", project)
        assert (kit["add"], kit["not_here"]) == (["claude_code", "codex"], {})
        assert kit["parts"]["ui-components"] == components
    kit = skills("ui-kit", website)
    assert (kit["add"], kit["not_here"]) == (["claude_code"], {"codex": TRUST})
    part = {**components, "add": ["claude_code"], "not_here": {"codex": TRUST}}
    assert kit["parts"]["ui-components"] == part

    # Codex can take the whole plugin, so only its parts are offered.
    assert skills("superpowers")["add"] == []
    assert brainstorming() == (["codex"], ["claude_code", "cursor"])
    settings = home / ".claude/settings.json"
    kept = settings.read_text()
    data = json.loads(kept)
    data["enabledPlugins"][f"superpowers@{MARKET}"] = False
    _write(settings, data)
    assert brainstorming() == (["codex", "cursor"], ["claude_code"])
    settings.write_text(kept)

    # A copy of its own counts, for the user or in the project.
    for folder, name in ((home, "brainstorming"), (Path(atlas), "ui-components")):
        copy = folder / f".agents/skills/{name}/SKILL.md"
        copy.parent.mkdir(parents=True)
        copy.write_text(f"---\nname: {name}\ndescription: A copy.\n---\n")
    add, has = brainstorming()
    assert "codex" in has
    assert "codex" not in add
    assert "codex" not in skills("ui-kit", atlas)["add"]
    assert "codex" in skills("ui-kit", atlas)["parts"]["ui-components"]["has"]


@pytest.mark.parametrize("size", ["small", "medium"])
def test_the_map_and_the_list_offer_the_same_adds(tmp_path, size):
    home = build_demo_home(tmp_path, size)
    inventory, adapters = _read(home)
    seen = set()

    def listed(row: dict, action: str, project: str | None) -> set[str]:
        """The List's clients with this add, and those that only lack Codex's trust."""
        trust = PROJECT_TRUST.format(name=Path(project).name) if project else None
        return {
            c
            for c, cell in row["cells"].items()
            if (cell["add"] or {}).get("action") == action or (trust and cell["reason"] == trust)
        }

    for project in (None, *(p.path for p in inventory.projects)):
        mapped = library_map(inventory, adapters, project)
        items = {i["id"]: i for g in mapped["groups"] for i in g["items"]}
        groups = library_list(inventory, adapters, project)["groups"]
        rows = [i for g in groups for i in g["items"] if i["kind"] in ("plugin", "skill")]
        for row in rows:
            item = items.get(row["id"])
            if item is None:  # a plugin of the Claude account has no card
                assert row["account"]
                continue
            kind, can = item["kind"], item["can"]
            where = (project, item["name"])
            offered = set(can["add"]) | set(can["not_here"])
            if kind == "plugin":
                offered -= {"cursor"}
            assert offered == listed(row, f"{kind}.install", project), where
            assert not set(can["add"]) & set(can["not_here"]), where
            seen.add(kind)
            if kind == "skill":
                continue
            skills = item.get("skills", {"add": [], "not_here": {}, "parts": {}})
            offered = set(skills["add"]) | set(skills["not_here"])
            assert offered == listed(row, "plugin.skills", project), where
            parts = {p["name"]: p for p in row["parts"] if p["kind"] == "skill"}
            assert set(skills["parts"]) <= set(parts), where
            for name, part in parts.items():
                own = skills["parts"].get(name, {"add": [], "not_here": {}, "has": []})
                offered = set(own["add"]) | set(own["not_here"])
                assert offered == listed(part, "skill.install", project), (*where, name)
                assert not set(own["add"]) & set(own["has"]), (*where, name)
                seen.add("part")
    assert seen >= {"plugin", "skill", "part"}


# What the List could do and the map now does ---------------------------------------------------

CLAUDE_CACHE = ".claude/plugins/cache/demo-market"
SECOND = "Codex already has superpowers from other-market. It will load both."


def one_name_twice(home: Path) -> None:
    """Skills of one name in two plugins, a folder that is not named as its skill, an older
    install of superpowers with a skill of its own, and a copy of Codex's own skill in atlas."""
    superpowers = home / CLAUDE_CACHE / "superpowers/7.0.0/skills"
    pr_review = home / CLAUDE_CACHE / "pr-review/1.0.0/skills"
    shutil.copytree(superpowers / "brainstorming", pr_review / "brainstorming")
    (superpowers / "planning").rename(superpowers / "alias-folder")
    write_skill(pr_review, "planning", "Use it in a test.")
    declared = pr_review / "planning/SKILL.md"
    declared.write_text(declared.read_text().replace("name: planning", "name: different-skill"))
    older = home / CLAUDE_CACHE / "superpowers/6.0.0"
    write_skill(older / "skills", "old-skill", "Use it in a test.")
    installed = home / ".claude/plugins/installed_plugins.json"
    record = json.loads(installed.read_text())
    installs = record["plugins"]["superpowers@demo-market"]
    installs.append({**installs[0], "installPath": str(older), "version": "6.0.0"})
    installed.write_text(json.dumps(record))
    write_skill(home / "work/atlas/.agents/skills", "skill-installer", "Use it in a test.")


def superpowers_twice(home: Path) -> None:
    """Codex has superpowers from another marketplace, installed and on."""
    _codex_plugin(home, "superpowers", "other-market")


def _codex_plugin(home: Path, name: str, market: str) -> None:
    folder = home / ".codex/plugins/cache" / market / name / "1.0.0"
    _write(folder / ".codex-plugin/plugin.json", {"name": name})
    config = home / ".codex/config.toml"
    config.write_text(config.read_text() + f'\n[plugins."{name}@{market}"]\nenabled = true\n')


def _by_plugin(answer: dict) -> dict[str, dict]:
    """The plugins on the map by id."""
    return {i["plugin"]: i for g in answer["groups"] for i in g["items"] if i["kind"] == "plugin"}


def _warnings(answer: dict) -> list[dict]:
    """Every `warn` on the map."""
    items = [i for g in answer["groups"] for i in g["items"]]
    places = [p for i in items for p in (i["can"], i.get("skills", {}))]
    return [p["warn"] for p in places if "warn" in p]


def test_an_add_says_when_the_client_has_the_plugin_from_another_marketplace(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    superpowers_twice(home)
    inventory, adapters = _read(home)
    can = _by_plugin(library_map(inventory, adapters, None))[f"superpowers@{MARKET}"]["can"]
    assert "codex" in can["add"]
    assert can["warn"] == {"codex": SECOND}
    listed = [i for g in library_list(inventory, adapters, None)["groups"] for i in g["items"]]
    (row,) = [i for i in listed if i["lookup"] == f"superpowers@{MARKET}"]
    assert row["cells"]["codex"]["add"]["warn"] == SECOND


def _cursor_superpowers(tmp_path: Path, *skills: str) -> Path:
    """The Library tests' home, with skills in Cursor's own superpowers."""
    home = fixture_home(tmp_path)
    for name in skills:
        folder = home / ".cursor/plugins/cache/cursor-public/superpowers/1a2b3c4/skills"
        write_skill(folder, name, f"The {name} skill.")
    return home


def test_a_plugins_skills_say_it_too(tmp_path):
    home = _cursor_superpowers(tmp_path, "brainstorming", "planning")
    skills = _by_plugin(_map(home))["superpowers@cursor-public"]["skills"]
    assert skills["warn"] == {
        "claude_code": "Claude Code already has superpowers from claude-plugins-official. "
        "It will load skills from both."
    }


def test_no_warning_where_nothing_is_added(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    atlas = str(home / "work/atlas")
    assert _warnings(_map(home)) == _warnings(_map(home, atlas)) == []
    superpowers_twice(home)
    answer = _map(home, atlas)
    assert "codex" not in _by_plugin(answer)[f"superpowers@{MARKET}"]["can"]["add"]
    assert _warnings(answer) == []


def test_a_built_in_skill_is_no_second_source(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    # A plugin of Claude Code's marketplace, on there, named as one of Codex's own skills.
    cache = home / CLAUDE_CACHE
    shutil.copytree(cache / "pr-review", cache / "skill-installer")
    market = home / ".claude/plugins/marketplaces/demo-market"
    shutil.copytree(market / "plugins/pr-review", market / "plugins/skill-installer")
    listed = json.loads((market / ".claude-plugin/marketplace.json").read_text())
    listed["plugins"].append({"name": "skill-installer", "source": "./plugins/skill-installer"})
    _write(market / ".claude-plugin/marketplace.json", listed)
    installed = json.loads((home / ".claude/plugins/installed_plugins.json").read_text())
    record = installed["plugins"][f"pr-review@{MARKET}"][0]
    path = str(cache / "skill-installer/1.0.0")
    installed["plugins"][f"skill-installer@{MARKET}"] = [{**record, "installPath": path}]
    _write(home / ".claude/plugins/installed_plugins.json", installed)
    answer = _map(home)
    assert "skill-installer" in {
        i["name"] for g in answer["groups"] if g["key"] == "built_in_codex" for i in g["items"]
    }
    can = _by_plugin(answer)[f"skill-installer@{MARKET}"]["can"]
    assert "codex" in can["add"]
    assert "warn" not in can


Triples = list[tuple[str, str, str]]


def _named_parts(inventory, adapters, project: str | None) -> tuple[Triples, Triples]:
    """Each plugin's skill part a skill's name opens, as (plugin, part, name): the map's, in the
    order it draws them, and the List's."""
    mapped = [
        (plugin, part, item["lookups"][part])
        for plugin, item in _by_plugin(library_map(inventory, adapters, project)).items()
        for part in (item["inside"]["skills"] if "inside" in item else item.get("lookups", {}))
        if part in item.get("lookups", {})
    ]
    listed = [
        (item["lookup"], part["name"], part["lookup"])
        for g in library_list(inventory, adapters, project)["groups"]
        for item in g["items"]
        for part in item.get("parts", [])
        if part["kind"] == "skill" and part.get("lookup")
    ]
    return mapped, listed


def _first(parts: Triples) -> dict[str, tuple[str, str]]:
    """The part each name opens."""
    out: dict[str, tuple[str, str]] = {}
    for plugin, part, lookup in parts:
        out.setdefault(lookup, (plugin, part))
    return out


def _sample(tmp_path: Path) -> Path:
    return build_demo_home(tmp_path, "medium")


def _one_name_twice(tmp_path: Path) -> Path:
    home = _sample(tmp_path)
    one_name_twice(home)
    return home


def _docx_everywhere(tmp_path: Path) -> Path:
    """Cursor's superpowers holds brainstorming, planning and docx, and docx is your own too."""
    home = _cursor_superpowers(tmp_path, "brainstorming", "planning", "docx")
    write_skill(home / ".claude/skills", "docx", "Use it in a test.")
    return home


@pytest.mark.parametrize(
    ("make", "project"),
    [
        (_sample, "work/atlas"),
        (_one_name_twice, "work/atlas"),
        (_docx_everywhere, "work/website"),
    ],
)
def test_the_map_and_the_list_name_the_same_parts(tmp_path, make, project):
    home = make(tmp_path)
    inventory, adapters = _read(home)
    for where in (None, str(home / project)):
        mapped, listed = _named_parts(inventory, adapters, where)
        assert mapped and mapped == listed, where
        assert _first(mapped) == _first(listed), where
    plugins = _by_plugin(library_map(inventory, adapters, None))
    if make is _one_name_twice:
        superpowers = plugins[f"superpowers@{MARKET}"]
        assert superpowers["lookups"]["brainstorming"] == "brainstorming"
        assert "alias-folder" in superpowers["inside"]["skills"]
        assert "alias-folder" not in superpowers["lookups"]
        review = plugins[f"pr-review@{MARKET}"]
        assert "brainstorming" in review["inside"]["skills"]
        assert "brainstorming" not in review.get("lookups", {})
    if make is _docx_everywhere:
        documents = plugins["documents@openai-curated"]
        assert documents["lookups"]["docx"] == "docx"
        assert "inside" not in documents


def test_a_plugin_kept_from_the_last_good_read_keeps_its_names(tmp_path):
    home = _docx_everywhere(tmp_path)
    inventory, adapters = _read(home)
    last = LastGood()
    keep_last_good(inventory, last, "2026-10-22T14:02:00+00:00")
    before, _ = _named_parts(inventory, adapters, None)
    broken = keep_last_good(_read(home, "cursor")[0], last, "2026-10-22T14:05:00+00:00")
    kept = "superpowers@cursor-public"
    mapped, listed = _named_parts(broken, adapters, None)
    rows = [i for g in library_list(broken, adapters, None)["groups"] for i in g["items"]]
    assert kept not in {row["lookup"] for row in rows}
    names = _by_plugin(library_map(broken, adapters, None))[kept]["lookups"]
    assert (names["brainstorming"], names["docx"]) == ("brainstorming", "docx")
    assert [p for p in mapped if p[0] != kept] == listed
    assert [p for p in before if p[0] != kept] == listed
