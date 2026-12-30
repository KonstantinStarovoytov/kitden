"""The Library: what each client has on this computer and what it can add, in one list."""

import json
import re
import shutil
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from kitden.clients.claude_code import ClaudeCodeAdapter
from kitden.clients.codex import REMOTE_HINT, CodexAdapter
from kitden.clients.cursor import REACTIVE_KEY, CursorAdapter
from kitden.demo import build_demo_home, demo_adapters
from kitden.model import FindingType
from kitden.views.findings import find_findings
from kitden.views.inventory import LastGood, build_inventory, default_adapters, keep_last_good
from kitden.views.library import (
    CELL_CLASS,
    KINDS,
    _by_cells,
    _item_differs,
    differs,
    library,
    library_list,
)
from kitden.views.library import _cell as list_cell
from kitden.views.load_map import load_map
from kitden.views.words import SOURCE_BUILT_IN_CODEX
from kitden.web.app import create_app
from tests.conftest import make_home, write_cursor_fixture_state
from tests.unit.test_local_gateway_views import POST, page_for
from tests.unit.test_read_codex import app_plugin, own_skills_home
from tests.unit.test_skills_catalog import (
    PLUGIN,
    add_cursor_plugin,
    add_skills_marketplace,
    install_in_cursor,
)

ORIGIN = "http://127.0.0.1:47800"
DOCUMENTS = "documents@openai-curated"
GLEAN = "glean@cursor-public"
OFFICIAL = "claude-plugins-official"


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def _skill(folder: Path, name: str, body: str = "") -> None:
    _write(
        folder / name / "SKILL.md",
        f"---\nname: {name}\ndescription: The {name} skill.\n---\n{body}",
    )


def add_documents(home: Path) -> Path:
    """Codex's curated marketplace with one plugin, documents, holding three skills that work
    alone. Codex has it installed; Claude Code and Cursor cannot install it."""
    curated = home / ".codex/.tmp/plugins"
    entry = {
        "name": "documents",
        "description": "Read and write office files",
        "category": "Productivity",
        "source": {"source": "local", "path": "./plugins/documents"},
    }
    listed = {"name": "openai-curated", "plugins": [entry]}
    _write(curated / ".agents/plugins/marketplace.json", json.dumps(listed))
    for name in ("docx", "pptx", "xlsx"):
        _skill(curated / "plugins/documents/skills", name)
    config = home / ".codex/config.toml"
    config.write_text(config.read_text() + f'\n[plugins."{DOCUMENTS}"]\nenabled = true\n')
    return home


def _home(base_dir: Path, cursor_flags: dict | None = None) -> Path:
    """All three clients, Claude Code's marketplace with toolbox, Codex's with documents, and
    Cursor's glean plugin (installed in Cursor, two skills that work alone)."""
    home = make_home(base_dir, "claude_code/2.1.283", "codex/0.159.2", "cursor/3.21.16")
    write_cursor_fixture_state(home, cursor_flags)
    add_skills_marketplace(home)
    add_documents(home)
    add_cursor_plugin(home)
    install_in_cursor(home, GLEAN)
    return home


@pytest.fixture
def home(tmp_path):
    return _home(tmp_path)


def _library(home: Path, kind: str = "plugin", **options) -> dict:
    inventory = build_inventory(home)
    adapters = {a.id: a for a in default_adapters(home)}
    return library(inventory, adapters, None, kind=kind, **options)


def _row(answer: dict, name: str, source: str | None = None) -> dict:
    return next(r for r in answer["rows"] if r["name"] == name and source in (None, r["source"]))


def _names(answer: dict) -> list[tuple]:
    return [(r["name"], r["source"]) for r in answer["rows"]]


def _cell(state="none", word=None, add=None, reason=None) -> dict:
    return {
        "state": state,
        "where": None,
        "origin": None,
        "route": None,
        "stale_at": None,
        "items": [],
        "word": word,
        "add": add,
        "reason": reason,
    }


CODEX_HINT = "Codex plugins are for all projects."


def _add(
    action,
    label,
    plugin=None,
    skill=None,
    marketplace=None,
    warn=None,
    project_place=False,
    project_hint=None,
    project_only=False,
) -> dict:
    return {
        "action": action,
        "label": label,
        "plugin": plugin,
        "skill": skill,
        "marketplace": marketplace,
        "item": None,
        "warn": warn,
        "project_place": project_place,
        "project_hint": project_hint,
        "project_only": project_only,
    }


def test_only_found_clients_are_columns(tmp_path):
    two = make_home(tmp_path / "two", "claude_code/2.1.283", "codex/0.159.2")
    answer = _library(two)
    assert answer["columns"] == [
        {"id": "claude_code", "name": "Claude Code", "mark": "CC", "hidden": False, "note": None},
        {"id": "codex", "name": "Codex", "mark": "CX", "hidden": False, "note": None},
    ]
    assert answer["rows"]
    assert all(list(r["cells"]) == ["claude_code", "codex"] for r in answer["rows"])

    one = make_home(tmp_path / "one", "codex/0.159.2")
    answer = _library(one, "mcp_server")
    assert [c["id"] for c in answer["columns"]] == ["codex"]
    assert answer["rows"]
    assert all(list(r["cells"]) == ["codex"] for r in answer["rows"])

    nothing = tmp_path / "none/home"
    nothing.mkdir(parents=True)
    answer = _library(nothing, show="all")
    assert (answer["columns"], answer["rows"], answer["counts"]["plugin"]) == ([], [], 0)


def test_codex_plugin_offers_add_skills_to_claude_code(home):
    row = _row(_library(home), "documents")
    assert (row["mine"], row["offer"], row["lookup"]) == (True, DOCUMENTS, DOCUMENTS)
    assert (row["category"], row["description"]) == ("Productivity", "Read and write office files")
    assert row["cells"]["codex"]["state"] == "on"
    assert row["cells"]["claude_code"] == _cell(
        add=_add("plugin.skills", "+ Add skills", DOCUMENTS)
    )
    # Cursor can't install it either, and Claude Code has no way to it: Cursor gets the skills.
    assert row["cells"]["cursor"]["add"]["label"] == "+ Add skills"


def test_cursor_add_skills_in_a_project_says_it_is_for_all_projects(home):
    inventory, adapters = build_inventory(home), {a.id: a for a in default_adapters(home)}
    website = str(home / "work/website")
    answer = library(inventory, adapters, website, kind="plugin")
    hint = _row(answer, "documents")["cells"]["cursor"]["add"]["project_hint"]
    assert hint.startswith("Adds its skills for all projects. To add a plugin to one project")


def test_cursor_plugin_offers_add_skills_to_claude_code_and_codex(home):
    # A second Cursor plugin with no skills, and a third whose only skill needs the plugin.
    cache = home / ".cursor/plugins/cache/cursor-public"
    _write(cache / "empty/v1/.cursor-plugin/plugin.json", "{}")
    _skill(cache / "rooted/v1/skills", "deploy", "Run ${CURSOR_PLUGIN_ROOT}/go.sh\n")
    for plugin_id in ("empty@cursor-public", "rooted@cursor-public"):
        install_in_cursor(home, plugin_id)
    answer = _library(home)

    glean = _row(answer, "glean")
    assert (glean["source"], glean["lookup"], glean["offer"]) == ("cursor-public", GLEAN, None)
    assert (glean["description"], glean["category"]) == ("", None)
    assert glean["cells"]["cursor"]["state"] == "on"
    for client in ("claude_code", "codex"):
        assert glean["cells"][client] == _cell(add=_add("plugin.skills", "+ Add skills", GLEAN))

    empty = _row(answer, "empty")["cells"]["codex"]
    assert empty == _cell(reason="Codex can't install this plugin, and it has no skills to copy.")
    rooted = _row(answer, "rooted", "cursor-public")["cells"]["claude_code"]
    assert rooted == _cell(
        reason="Claude Code can't install this plugin, and its skills need the rest of it."
    )


def test_cursor_gets_via_claude_code_for_a_claude_plugin(home, tmp_path):
    toolbox = _row(_library(home, show="new"), "toolbox")
    assert toolbox["cells"]["cursor"] == _cell(
        "via",
        word="Via Claude Code",
        reason="Cursor loads Claude Code's plugins. Add it to Claude Code.",
    )
    assert toolbox["cells"]["claude_code"] == _cell(
        add=_add("plugin.install", "+ Add", PLUGIN, project_place=True)
    )
    # Cursor does not import the plugins of Claude's account.
    account = _row(_library(home), "Claude account plugins and connectors")
    assert account["cells"]["claude_code"]["state"] == "unk"
    assert account["cells"]["cursor"] == _cell(
        reason="Cursor can't install this plugin, and it has no skills to copy."
    )

    # With Include Third-Party Plugins off, Cursor takes the skills that work alone instead.
    strict = _home(tmp_path / "strict", {REACTIVE_KEY: {"thirdPartyExtensibilityEnabled": False}})
    toolbox = _row(_library(strict, show="new"), "toolbox")
    assert toolbox["cells"]["cursor"] == _cell(add=_add("plugin.skills", "+ Add skills", PLUGIN))
    # And a skill that needs the plugin has no way into Cursor.
    rooted = _row(_library(strict, "skill", show="new"), "rooted")
    assert rooted["cells"]["cursor"] == _cell(
        reason="Cursor can't install the plugin this skill needs."
    )


def test_add_skills_turns_into_has_its_skills_when_all_are_there(home):
    for name in ("docx", "pptx"):
        _skill(home / ".claude/skills", name)
    row = _row(_library(home), "documents")
    assert row["cells"]["claude_code"]["add"]["label"] == "+ Add skills"  # xlsx is still missing

    _skill(home / ".claude/skills", "xlsx")
    row = _row(_library(home), "documents")
    assert row["cells"]["claude_code"] == _cell(
        "done",
        word="Has its skills",
        reason="Claude Code already has every skill it can take from this plugin.",
    )
    # Cursor reads Claude Code's skills folder, so it has them all as well.
    assert row["cells"]["cursor"] == _cell(
        "done",
        word="Has its skills",
        reason="Cursor already has every skill it can take from this plugin.",
    )


def test_skills_a_client_loads_from_another_plugin_count_as_had(home):
    # Cursor's superpowers holds brainstorming, which Claude Code loads from its own superpowers.
    cursor_copy = home / ".cursor/plugins/cache/cursor-public/superpowers/1a2b3c4/skills"
    _skill(cursor_copy, "brainstorming")
    row = _row(_library(home), "superpowers", "cursor-public")
    assert row["cells"]["claude_code"] == _cell(
        "done",
        word="Has its skills",
        reason="Claude Code already has every skill it can take from this plugin.",
    )
    assert row["cells"]["codex"] == _cell(
        add=_add("plugin.skills", "+ Add skills", "superpowers@cursor-public")
    )

    # One more skill: Claude Code can take that one, and the review says it has a twin.
    _skill(cursor_copy, "planning")
    row = _row(_library(home), "superpowers", "cursor-public")
    warn = (
        "Claude Code already has superpowers from claude-plugins-official. "
        "It will load skills from both."
    )
    assert row["cells"]["claude_code"] == _cell(
        add=_add("plugin.skills", "+ Add skills", "superpowers@cursor-public", warn=warn)
    )
    assert row["cells"]["codex"]["add"]["warn"] is None


def test_a_plugin_in_another_project_is_not_offered_again(home):
    settings = home / "work/website/.claude/settings.json"
    data = json.loads(settings.read_text())
    data["enabledPlugins"][PLUGIN] = True
    settings.write_text(json.dumps(data))
    inventory = build_inventory(home)
    adapters = {a.id: a for a in default_adapters(home)}

    def toolbox(project):
        answer = library(inventory, adapters, project, kind="plugin", show="all")
        return _row(answer, "toolbox")["cells"]["claude_code"]

    # Turned on by the project, with no install on this computer: not known to load.
    assert toolbox(str(home / "work/website"))["state"] == "unk"
    elsewhere = _cell(reason="Claude Code has it in another project.")
    assert toolbox(None) == elsewhere
    assert toolbox(str(home / "work/api")) == elsewhere


def test_skill_that_needs_its_plugin_offers_add_the_plugin(home):
    answer = _library(home, "skill", show="new")
    rooted = _row(answer, "rooted")
    assert rooted["offer"] == f"rooted@{PLUGIN}" and rooted["source"] == PLUGIN
    assert rooted["cells"]["claude_code"] == _cell(
        add=_add("plugin.install", "+ Add the plugin", PLUGIN, project_place=True)
    )
    # Codex first adds the marketplace the plugin comes from.
    assert rooted["cells"]["codex"]["add"] == _add(
        "plugin.install", "+ Add the plugin", PLUGIN, marketplace=OFFICIAL, project_hint=CODEX_HINT
    )
    # Cursor loads the plugin once Claude Code has it.
    assert rooted["cells"]["cursor"] == _cell(
        "via",
        word="Via Claude Code",
        reason="Cursor loads Claude Code's plugins. Add the plugin to Claude Code.",
    )
    tidy = _row(answer, "tidy")
    assert tidy["cells"]["codex"] == _cell(
        add=_add("skill.install", "+ Add", skill=f"tidy@{PLUGIN}", project_place=True)
    )


def test_a_plugins_skill_is_not_via_claude_code_that_has_the_plugin(home):
    # An install with no `installPath`: Claude Code has it, Cursor never loads it.
    installed = home / ".claude/plugins/installed_plugins.json"
    data = json.loads(installed.read_text())
    data["plugins"][PLUGIN] = [{"scope": "user"}]
    installed.write_text(json.dumps(data))
    settings = home / ".claude/settings.json"
    data = json.loads(settings.read_text())
    data.setdefault("enabledPlugins", {})[PLUGIN] = True
    settings.write_text(json.dumps(data))
    rooted = _row(_library(home, "skill", show="all"), "rooted")
    assert rooted["cells"]["cursor"] == _cell(
        reason="Cursor can't install the plugin this skill needs."
    )


def test_own_skill_that_reaches_outside_its_folder_says_why(home):
    _skill(home / ".claude/skills", "notes", "Read ../shared/notes.md\n")
    notes = _row(_library(home, "skill"), "notes")
    assert notes["source"] == "Claude Code" and notes["cells"]["claude_code"]["state"] == "on"
    assert notes["cells"]["codex"] == _cell(
        reason="This skill uses files outside its folder, so it can't be copied."
    )


def test_skill_cells_keep_the_state_the_scan_found(home):
    answer = _library(home, "skill", show="all")
    # Codex has pixel-art turned off in config.toml.
    codex = _row(answer, "pixel-art")["cells"]["codex"]
    assert (codex["state"], codex["where"]) == ("off", None) and codex["items"]
    # Details can find a skill's definitions by name.
    brandkit = _row(answer, "brandkit")
    assert (brandkit["mine"], brandkit["lookup"]) == (True, "brandkit")
    assert brandkit["cells"]["claude_code"]["where"] is None
    assert brandkit["cells"]["cursor"]["route"] == "through Claude Code's folder"
    assert brandkit["cells"]["codex"]["add"]["action"] == "skill.install"
    # Where the scan shows nothing, the skill list says how the client gets it.
    superpowers = _row(answer, "brainstorming", f"superpowers@{OFFICIAL}")
    assert superpowers["cells"]["cursor"] == {**_cell("on"), "route": "from a plugin"}


def test_show_mine_new_and_all(home):
    mine = _library(home)
    new = _library(home, show="new")
    every = _library(home, show="all")
    assert _names(mine) == [
        ("browser", "openai-bundled"),
        ("Claude account plugins and connectors", None),
        ("documents", "openai-curated"),
        ("glean", "cursor-public"),
        ("gmail", "openai-curated-remote"),
        ("pdf", "openai-primary-runtime"),
        ("plugin 4800 (name not stored locally)", None),
        ("superpowers", OFFICIAL),
        ("superpowers", "cursor-public"),
    ]
    assert all(r["mine"] for r in mine["rows"])
    assert _names(new) == [("toolbox", OFFICIAL)]
    assert not new["rows"][0]["mine"] and new["rows"][0]["lookup"] is None
    # All: what is on this computer first, then what can be added.
    assert _names(every) == _names(mine) + _names(new)
    assert (mine["counts"]["plugin"], new["counts"]["plugin"], every["counts"]["plugin"]) == (
        9,
        1,
        10,
    )
    assert set(mine["counts"]) == {
        "mcp_server",
        "plugin",
        "skill",
        "hook",
        "marketplace",
    }
    # Tabs without a catalog always show what is on this computer.
    assert _library(home, "hook", show="new")["rows"] == _library(home, "hook")["rows"]
    assert _library(home, "hook")["categories"] == []


def test_categories_filter_rows_but_not_counts(home):
    every = _library(home, show="all")
    assert every["categories"] == [{"name": "Productivity", "count": 1}]
    productive = _library(home, show="all", category="Productivity")
    assert _names(productive) == [("documents", "openai-curated")]
    assert productive["counts"] == every["counts"]
    assert productive["categories"] == every["categories"]


def test_search_reports_matches_the_show_choice_hides(home):
    hidden_by_choice = _library(home, q="toolbox")
    assert (hidden_by_choice["rows"], hidden_by_choice["more"]) == ([], 1)
    assert hidden_by_choice["counts"]["plugin"] == 0
    found = _library(home, show="new", q="toolbox")
    assert (_names(found), found["more"]) == ([("toolbox", OFFICIAL)], 0)
    assert _library(home, show="all", q="toolbox")["more"] == 0
    assert _library(home)["more"] == 0
    # The plugin's name finds its skills too. Claude Code has a skill named brainstorming (from
    # superpowers), so that one counts as on this computer.
    skills = _library(home, "skill", q="toolbox")
    assert (_names(skills), skills["more"]) == ([("brainstorming", PLUGIN)], 3)
    # On tabs without a catalog the search looks at names, and nothing is hidden by a choice.
    servers = _library(home, "mcp_server", q="neon")
    assert {r["name"] for r in servers["rows"]} == {"neon", "Neon"} and servers["more"] == 0


def test_tabs_without_a_catalog_find_any_part_of_a_name(home):
    # "hub" finds github. Plugins and skills rank by catalog.search.
    servers = _library(home, "mcp_server", q="hub")
    assert _names(servers) == [("github", None)]
    assert servers["counts"]["mcp_server"] == 1
    assert _names(_library(home, "mcp_server", q="FUSE")) == [("langfuse-data", None)]
    assert _names(_library(home, "hook", q="bash")) == [("PreToolUse: Bash", None)]
    assert _names(_library(home, "marketplace", q="-mkt")) == [("team-mkt", None)]
    assert _library(home, "plugin", q="hub")["counts"]["mcp_server"] == 1
    assert _library(home, "plugin", show="all", q="ools")["rows"] == []


def _list_plugins(marketplace_json: Path, *entries: dict) -> None:
    listed = json.loads(marketplace_json.read_text())
    listed["plugins"] += entries
    marketplace_json.write_text(json.dumps(listed))


def test_search_ranks_inside_each_group(home):
    # On this computer: office-kit (Codex has it, "office" in the name) and documents ("office"
    # in the description). Not yet: office (the whole name) and alpha (the description).
    _list_plugins(
        home / ".codex/.tmp/plugins/.agents/plugins/marketplace.json",
        {"name": "office-kit", "source": {"source": "local", "path": "./plugins/office-kit"}},
    )
    config = home / ".codex/config.toml"
    config.write_text(
        config.read_text() + '\n[plugins."office-kit@openai-curated"]\nenabled = true\n'
    )
    _list_plugins(
        home
        / ".claude/plugins/marketplaces/claude-plugins-official/.claude-plugin/marketplace.json",
        {"name": "alpha", "description": "Edit office files", "source": "./plugins/alpha"},
        {"name": "office", "description": "Work with files", "source": "./plugins/office"},
    )
    answer = _library(home, show="all", q="office")
    # Name before description inside each group, though the names sort the other way.
    assert _names(answer) == [
        ("office-kit", "openai-curated"),
        ("documents", "openai-curated"),
        ("office", OFFICIAL),
        ("alpha", OFFICIAL),
    ]
    assert answer["counts"]["plugin"] == 4


def test_hidden_column_drops_rows_only_it_has(home):
    glean = ("glean", "cursor-public")
    shown = _library(home)
    assert glean in _names(shown)
    for client in ("claude_code", "codex"):
        assert _row(shown, "glean")["cells"][client]["add"]["label"] == "+ Add skills"

    cursor = frozenset({"cursor"})
    hidden = _library(home, hidden=cursor)
    assert [c["hidden"] for c in hidden["columns"]] == [False, False, True]
    # Only Cursor has these three, so they leave every choice and the counts, even though
    # glean's skills could still go to the clients shown.
    only_cursor = {glean, ("plugin 4800 (name not stored locally)", None)}
    only_cursor.add(("superpowers", "cursor-public"))
    assert set(_names(shown)) - set(_names(hidden)) == only_cursor
    assert hidden["counts"]["plugin"] == shown["counts"]["plugin"] - len(only_cursor)
    for show in ("mine", "new", "all"):
        answer = _library(home, show=show, hidden=cursor)
        assert not only_cursor & set(_names(answer)), show
    every = _library(home, show="all")
    assert _library(home, show="all", hidden=cursor)["counts"]["plugin"] == (
        every["counts"]["plugin"] - len(only_cursor)
    )
    assert _library(home, show="new", hidden=cursor)["counts"]["plugin"] == 1


def test_hiding_every_found_client_hides_none(home, tmp_path):
    shown = _library(home, show="all")
    everyone = _library(home, show="all", hidden=frozenset({"claude_code", "codex", "cursor"}))
    assert [c["hidden"] for c in everyone["columns"]] == [False, False, False]
    assert (everyone["rows"], everyone["counts"]) == (shown["rows"], shown["counts"])
    # A client that is gone from this computer was hidden with the rest: the same.
    two = make_home(tmp_path / "two", "claude_code/2.1.283", "codex/0.159.2")
    left = _library(two, hidden=frozenset({"claude_code", "codex", "cursor"}))
    assert [c["hidden"] for c in left["columns"]] == [False, False]
    assert left["rows"] == _library(two)["rows"]


def test_one_marketplace_note_per_client_and_marketplace(home):
    every = _library(home, show="all")
    # toolbox and superpowers both come from a marketplace Codex does not have yet.
    for name in ("toolbox", "superpowers"):
        add = _row(every, name, OFFICIAL)["cells"]["codex"]["add"]
        assert add == _add(
            "plugin.install",
            "+ Add",
            f"{name}@{OFFICIAL}",
            marketplace=OFFICIAL,
            project_hint=CODEX_HINT,
        )
    assert every["notes"] == [
        "Codex gets the claude-plugins-official marketplace the first time you add one of its "
        "plugins."
    ]
    assert _library(home, show="all", hidden=frozenset({"codex"}))["notes"] == []
    assert _library(home, show="all", q="documents")["notes"] == []


def test_same_name_from_two_marketplaces_is_marked(home):
    answer = _library(home, show="all")
    marked = {(r["name"], r["source"]) for r in answer["rows"] if r["same_name"]}
    assert marked == {("superpowers", OFFICIAL), ("superpowers", "cursor-public")}
    skills = _library(home, "skill", show="all")
    assert [r["source"] for r in skills["rows"] if r["name"] == "brainstorming"] == [
        f"superpowers@{OFFICIAL}",
        PLUGIN,
    ]
    assert all(r["same_name"] for r in skills["rows"] if r["name"] == "brainstorming")
    assert len({r["key"] for r in skills["rows"]}) == len(skills["rows"])

    # Codex has documents from openai-curated; adding the one from Claude Code's marketplace
    # stays possible, with a warning.
    path = home / ".claude/plugins/marketplaces/claude-plugins-official/.claude-plugin"
    listed = json.loads((path / "marketplace.json").read_text())
    listed["plugins"].append({"name": "documents", "source": "./plugins/documents"})
    (path / "marketplace.json").write_text(json.dumps(listed))
    other = _row(_library(home, show="all"), "documents", OFFICIAL)
    assert other["same_name"] is True
    assert other["cells"]["codex"]["add"]["warn"] == (
        "Codex already has documents from openai-curated. It will load both."
    )
    assert other["cells"]["claude_code"]["add"]["warn"] is None


def test_a_server_dash_has_no_reason_without_the_gateway(home):
    inventory = build_inventory(home)
    adapters = {a.id: a for a in default_adapters(home)}
    answer = library(inventory, adapters, None, kind="mcp_server")
    reasons = [
        cell["reason"]
        for r in answer["rows"]
        for cell in r["cells"].values()
        if cell["state"] == "none"
    ]
    assert all(r is None for r in reasons)


def test_a_marketplace_dash_says_when_an_add_brings_it(home):
    answer = _library(home, "marketplace")
    official = _row(answer, OFFICIAL)["cells"]
    assert official["codex"]["reason"] == "Codex gets it the first time you add one of its plugins."
    assert official["cursor"]["reason"] is None
    assert _row(answer, "openai-bundled")["cells"]["claude_code"]["reason"] is None


def test_api_library_list_answer(home):
    app = create_app(lambda: build_inventory(home), token="tok", port=47800, home=home)
    with TestClient(app, base_url=ORIGIN, follow_redirects=False) as client:
        client.get("/?token=tok")
        answer = client.get("/api/library-list?hidden=cursor,codex").json()
        assert set(answer) == {"project", "columns", "groups", "attention", "notes", "missing"}
        assert answer["project"] is None
        assert [c["id"] for c in answer["columns"] if c["hidden"]] == ["codex", "cursor"]
        # Only Claude Code is shown: the list holds what is installed, so an addable
        # plugin like toolbox, which nothing has yet, is not in it.
        assert {i["name"] for g in answer["groups"] for i in g["items"]} == {
            "Claude account plugins and connectors",
            "PreToolUse: Bash",
            "brandkit",
            "shared-style",
            "superpowers",
        }

        # Cursor loads superpowers twice: both rows need attention, and a skill does too.
        flagged = client.get("/api/library-list?attention=1").json()
        assert [(i["name"], i["source"]) for g in flagged["groups"] for i in g["items"]] == [
            ("superpowers", OFFICIAL),
            ("superpowers", "cursor-public"),
            ("docker-expert", "Codex and Cursor"),
        ]
        assert flagged["attention"] == client.get("/api/library-list").json()["attention"]
        assert flagged["attention"] == 3


def test_the_list_and_its_offers_let_other_requests_run_meanwhile(home, monkeypatch):
    # The first read of every skill takes seconds; other requests must not wait for it.
    import kitden.web.app as page

    started, release = threading.Event(), threading.Event()

    def slow(real):
        def wait(*args, **kwargs):
            started.set()
            assert release.wait(5), "no other request could run meanwhile"
            return real(*args, **kwargs)

        return wait

    monkeypatch.setattr(page, "library_list", slow(page.library_list))
    monkeypatch.setattr(page, "library_offers", slow(page.library_offers))
    app = create_app(lambda: build_inventory(home), token="tok", port=47800, home=home)
    with TestClient(app, base_url=ORIGIN, follow_redirects=False) as client:
        client.get("/?token=tok")
        for path in ("/api/library-list", "/api/library-offers"):
            started.clear()
            release.clear()
            with ThreadPoolExecutor(1) as pool:
                slow_read = pool.submit(client.get, path)
                assert started.wait(5)
                assert client.get("/api/clients").status_code == 200
                release.set()
                assert slow_read.result().status_code == 200, path


# The Instructions tab is gone -----------------------------------------------------------------


def test_the_instructions_map_is_gone(home):
    app = create_app(lambda: build_inventory(home), token="tok", port=47800, home=home)
    with TestClient(app, base_url=ORIGIN, follow_redirects=False) as page:
        page.get("/?token=tok")
        assert page.get("/api/instructions-map").status_code == 404


def test_an_old_instructions_kind_gets_the_plugin_list(home):
    app = create_app(lambda: build_inventory(home), token="tok", port=47800, home=home)
    with TestClient(app, base_url=ORIGIN, follow_redirects=False) as page:
        page.get("/?token=tok")
        old = page.get("/api/library-list?kind=instructions").json()
        assert old["groups"] == page.get("/api/library-list").json()["groups"]


def test_a_list_search_for_an_instruction_file_finds_nothing(home):
    # The fixture home has ~/.claude/CLAUDE.md; no plugin or skill has that name.
    assert (home / ".claude/CLAUDE.md").is_file()
    inventory = build_inventory(home)
    adapters = {a.id: a for a in default_adapters(home)}
    answer = library_list(inventory, adapters, None, q="CLAUDE.md")
    assert answer["groups"] == []


def test_the_library_kinds_have_no_instructions():
    assert "instructions" not in KINDS


# Unknown: what Kitden could not read ----------------------------------------------------------


class _BrokenCodex(CodexAdapter):
    def scan(self):
        raise ValueError("a format Kitden does not know")


def test_a_client_that_could_not_be_read_keeps_its_column_as_unknown(home):
    inventory = build_inventory(
        home, adapters=[ClaudeCodeAdapter(home), _BrokenCodex(home), CursorAdapter(home)]
    )
    rows = load_map(inventory, None)
    assert {r.cells["codex"].state for r in rows} == {"unk"}
    assert {r.cells["codex"].reason for r in rows} == {"Could not read Codex."}
    adapters = {a.id: a for a in default_adapters(home)}
    answer = library(inventory, adapters, None, kind="mcp_server")
    assert [(c["id"], c["note"]) for c in answer["columns"]] == [
        ("claude_code", None),
        ("codex", "Could not read"),
        ("cursor", None),
    ]
    cells = [r["cells"]["codex"] for r in answer["rows"]]
    assert cells and all(c["state"] == "unk" and c["add"] is None for c in cells)


def test_no_add_goes_into_a_settings_file_that_could_not_be_read(home):
    (home / ".cursor/mcp.json").write_text("{ not json")
    answer = _library(home, "mcp_server")
    github = _row(answer, "github")["cells"]
    assert github["cursor"]["add"] is None  # its add writes into the broken file
    assert github["cursor"]["state"] == "unk"  # Cursor may have it in that file: never "—"
    assert github["cursor"]["reason"] == "Can't add while mcp.json can't be read."
    assert github["codex"]["add"]["action"] == "mcp.add"  # Codex's own file reads well
    assert "Could not read mcp.json; its items are not shown." in answer["notes"]


def _preview_github_into(home, client):
    with page_for(home) as page:
        github = next(
            i
            for i in page.get("/api/items?kind=mcp_server").json()
            if (i["client"], i["name"]) == ("claude_code", "github")
        )
        body = {
            "action": "mcp.add",
            "targets": [{"client": client}],
            "params": {"item": github["id"]},
        }
        return page.post("/api/changes/preview", json=body, headers=POST)


def test_a_preview_into_a_file_that_could_not_be_read_says_why(home):
    (home / ".cursor/mcp.json").write_text("{ not json")
    answer = _preview_github_into(home, "cursor")
    assert (answer.status_code, answer.json()) == (
        422,
        {"detail": "Can't add while mcp.json can't be read."},
    )


def test_a_preview_into_a_broken_codex_config_is_refused_not_a_crash(home):
    # Codex stays found; the file is a problem.
    (home / ".codex/config.toml").write_text("not = [toml\n")
    answer = _preview_github_into(home, "codex")
    assert (answer.status_code, answer.json()) == (
        422,
        {"detail": "Can't add while config.toml can't be read."},
    )


def test_the_medium_sample_names_its_unreadable_file_above_the_table(tmp_path):
    home = build_demo_home(tmp_path, "medium")  # Part 1: work/website/.cursor/mcp.json is cut short
    inventory = build_inventory(home)
    adapters = {a.id: a for a in default_adapters(home)}

    def answer(project):
        return library(inventory, adapters, project, kind="mcp_server")

    website = answer(str(home / "work/website"))
    assert "Could not read mcp.json; its items are not shown." in website["notes"]
    # Cursor's add of github writes into ~/.cursor/mcp.json, which reads well: it stays offered.
    assert _row(website, "github")["cells"]["cursor"]["add"]["action"] == "mcp.add"
    # The file belongs to website, so All projects and the other projects do not name it.
    assert not any(n.startswith("Could not read mcp.json") for n in answer(None)["notes"])


# The last good read, kept while the page runs ------------------------------------------------


def test_a_file_that_breaks_keeps_its_items_from_the_last_good_read(home):
    # This home holds no gateway servers, so the rescan starts none.
    with page_for(home) as page:
        before = page.get("/api/map").json()
        assert _row(before, "github")["cells"]["claude_code"]["state"] == "on"
        (home / ".claude.json").write_text("{ broken")
        page.post("/api/rescan", headers=POST)
        answer = page.get("/api/map").json()
        neon = next(i for i in page.get("/api/items?kind=mcp_server").json() if i["name"] == "neon")
        refused = page.post(
            "/api/changes/preview",
            json={
                "action": "mcp.add",
                "targets": [{"client": "claude_code"}],
                "params": {"item": neon["id"]},
            },
            headers=POST,
        )
    row = _row(answer, "github")
    assert row["cells"]["claude_code"]["state"] == "on" and row["cells"]["claude_code"]["stale_at"]
    assert row["flags"][0]["text"].startswith("From the last good read at ")
    # Claude Code lacks neon; its add writes .claude.json.
    assert (refused.status_code, refused.json()) == (
        422,
        {"detail": "Can't add while .claude.json can't be read."},
    )


def _known_projects(home: Path, *folders: Path) -> None:
    """Claude Code lists these folders as projects too."""
    path = home / ".claude.json"
    state = json.loads(path.read_text())
    state["projects"].update({str(f): {} for f in folders})
    path.write_text(json.dumps(state))


def _notes(home: Path, project: Path | None) -> list[str]:
    inventory = build_inventory(home)
    adapters = {a.id: a for a in default_adapters(home)}
    where = str(project) if project else None
    answer = library(inventory, adapters, where, kind="mcp_server")
    return answer["notes"]


def test_a_broken_user_file_is_named_when_the_home_folder_is_a_known_project(home):
    # Anyone who ran claude in ~ has it in the project list; ~/.cursor/mcp.json is still the user's.
    _known_projects(home, home)
    (home / ".cursor/mcp.json").write_text("{ not json")
    line = "Could not read mcp.json; its items are not shown."
    assert line in _notes(home, None)
    assert line in _notes(home, home / "work/website")


def test_a_broken_project_file_belongs_to_the_deepest_project(home):
    work, website = home / "work", home / "work/website"
    _known_projects(home, work)
    (website / ".claude/settings.json").write_text("{ not json")
    line = "Could not read settings.json; its items are not shown."
    assert line in _notes(home, website)
    assert line not in _notes(home, work)
    assert line not in _notes(home, None)


def test_a_failed_client_keeps_its_rows_from_the_last_good_read(home):
    last = LastGood()
    keep_last_good(build_inventory(home), last, "2026-10-22T14:02:00+00:00")
    broken = [ClaudeCodeAdapter(home), _BrokenCodex(home), CursorAdapter(home)]
    inventory = keep_last_good(
        build_inventory(home, adapters=broken), last, "2026-10-22T14:05:00+00:00"
    )
    adapters = {a.id: a for a in default_adapters(home)}
    answer = library(inventory, adapters, None, kind="mcp_server")
    # Only Codex had langfuse-data: its row stays, as Codex had it at the last good read.
    row = _row(answer, "langfuse-data")
    assert row["mine"] is True
    codex = row["cells"]["codex"]
    assert (codex["state"], codex["stale_at"], codex["add"]) == (
        "on",
        "2026-10-22T14:02:00+00:00",
        None,
    )
    assert codex["reason"].startswith("From the last good read at ")
    # A row Codex did not have stays Unknown in its column.
    assert _row(answer, "github")["cells"]["codex"]["state"] == "unk"
    # The column says it; a whole client gives no line above the table.
    assert not any(n.startswith("Could not read") for n in answer["notes"])


def _after_a_break(tmp_path: Path, broken: str):
    """The medium sample read well, then read again with `broken` given a stray comma."""
    home = build_demo_home(tmp_path, "medium")
    last = LastGood()
    keep_last_good(build_inventory(home), last, "2026-10-22T14:02:00+00:00")
    path = home / broken
    path.write_text("," + path.read_text())
    inventory = keep_last_good(build_inventory(home), last, "2026-10-22T14:05:00+00:00")
    adapters = {a.id: a for a in default_adapters(home)}

    def cell(project: str, kind: str, name: str, client: str, source: str | None = None):
        answer = library(
            inventory,
            adapters,
            str(home / "work" / project),
            kind=kind,
            show="all",
        )
        return _row(answer, name, source)["cells"][client]

    return cell


def test_project_items_stay_while_claude_json_is_broken(tmp_path):
    # Claude Code reads a project's files only for the projects ~/.claude.json lists.
    cell = _after_a_break(tmp_path, ".claude.json")
    for kind, name, source in (
        ("plugin", "superpowers", "demo-market"),
        ("skill", "brainstorming", "superpowers@demo-market"),
        ("skill", "planning", "superpowers@demo-market"),
    ):
        off = cell("website", kind, name, "claude_code", source)
        assert (off["state"], off["where"], off["stale_at"]) == (
            "off",
            "This project",
            "2026-10-22T14:02:00+00:00",
        ), name
    docs = cell("atlas", "mcp_server", "docs", "claude_code")
    assert (docs["where"], docs["stale_at"]) == ("This project", "2026-10-22T14:02:00+00:00")


def test_project_items_stay_while_codex_config_is_broken(tmp_path):
    # Codex reads a project's skills only for projects config.toml trusts.
    cell = _after_a_break(tmp_path, ".codex/config.toml")
    style = cell("atlas", "skill", "api-style", "codex")
    assert (style["state"], style["where"]) == ("on", "Only this project")
    assert style["reason"].startswith("From the last good read at ")


def _toolbox_cell(home: Path, project: Path) -> dict:
    inventory = build_inventory(home)
    adapters = {a.id: a for a in default_adapters(home)}
    answer = library(inventory, adapters, str(project), kind="plugin", show="all")
    return _row(answer, "toolbox")["cells"]["claude_code"]


def test_an_add_with_a_project_place_is_held_only_when_both_places_are_broken(home):
    website = home / "work/website"
    assert _toolbox_cell(home, website)["add"]["project_place"] is True
    (home / ".claude/settings.json").write_text("{ not json")
    assert _toolbox_cell(home, website)["add"]["action"] == "plugin.install"  # the project's reads
    (website / ".claude/settings.json").write_text("{ not json")
    held = _toolbox_cell(home, website)
    assert (held["state"], held["add"], held["reason"]) == (
        "unk",
        None,
        "Can't add while settings.json can't be read.",
    )


def test_a_place_kitden_cannot_add_into_does_not_keep_an_add_offered(home):
    # The project folder is gone, so the add can go to all projects only; that file is broken.
    (home / ".claude/settings.json").write_text("{ not json")
    cell = _toolbox_cell(home, home / "work/deleted-project")
    assert (cell["add"], cell["reason"]) == (None, "Can't add while settings.json can't be read.")


def test_a_definition_kept_from_the_last_good_read_cannot_be_changed(home):
    with page_for(home) as page:
        (home / ".claude.json").write_text("{ broken")
        page.post("/api/rescan", headers=POST)
        github = next(
            i
            for i in page.get("/api/items?kind=mcp_server").json()
            if (i["client"], i["name"]) == ("claude_code", "github")
        )
        assert github["stale_at"]
        body = {"action": "mcp.remove_direct", "targets": [{"item": github["id"]}]}
        answer = page.post("/api/changes/preview", json=body, headers=POST)
    assert (answer.status_code, answer.json()) == (
        422,
        {"detail": "Kitden can't change this until it reads .claude.json again."},
    )


def test_a_marketplace_skill_named_like_a_clients_own_is_not_shown_as_loaded(home):
    add_skills_marketplace(home)
    _skill(home / ".codex/skills", "tidy", "Not the toolbox one.")
    tidy = _row(_library(home, "skill", show="all"), "tidy")
    assert tidy["cells"]["codex"]["state"] == "review" and tidy["cells"]["codex"]["add"] is None
    assert tidy["cells"]["codex"]["reason"] == "Same name, another source."


def test_a_plugin_skill_is_not_review_after_the_marketplace_moves_on(home):
    # The marketplace copy says "Think first."; Claude Code's cache copy is another version.
    row = _row(_library(home, "skill", show="all"), "brainstorming", f"superpowers@{OFFICIAL}")
    assert (row["cells"]["claude_code"]["state"], row["cells"]["claude_code"]["route"]) == (
        "on",
        "from a plugin",
    )


def test_review_rows_on_the_medium_sample_offer_no_add(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    answer = library(
        build_inventory(home),
        {a.id: a for a in default_adapters(home)},
        None,
        kind="mcp_server",
    )
    docs = _row(answer, "docs")["cells"]  # Part 1: same name, two sources; a tie keeps Claude Code
    assert (docs["claude_code"]["state"], docs["codex"]["state"]) == ("on", "review")
    assert (docs["cursor"]["add"], docs["cursor"]["reason"]) == (
        None,
        "Same name, another source: decide first.",
    )
    review = [c for r in answer["rows"] for c in r["cells"].values() if c["state"] == "review"]
    assert all(c["add"] is None for c in review)


def test_every_empty_cell_of_a_review_row_says_to_decide_first(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    atlas = library(
        build_inventory(home),
        {a.id: a for a in default_adapters(home)},
        str(home / "work/atlas"),
        kind="mcp_server",
    )
    cursor = _row(atlas, "docs")["cells"]["cursor"]  # empty, with no add to take away
    assert (cursor["state"], cursor["add"], cursor["reason"]) == (
        "none",
        None,
        "Same name, another source: decide first.",
    )


@pytest.mark.parametrize("folder", [".agents/skills", ".codex/skills"])
def test_a_plugin_skill_kitden_copied_is_still_that_plugins_skill(home, folder):
    # Kitden's "+ Add" copies the marketplace's folder; Claude Code loads its own cache copy.
    market = home / ".claude/plugins/marketplaces/claude-plugins-official/plugins/superpowers"
    shutil.copytree(market / "skills/brainstorming", home / folder / "brainstorming")
    inventory = build_inventory(home)
    row = next(r for r in load_map(inventory, None) if r.name == "brainstorming")
    assert "review" not in {c.state for c in row.cells.values()}
    shown = _row(_library(home, "skill", show="all"), "brainstorming", f"superpowers@{OFFICIAL}")
    assert "review" not in {c["state"] for c in shown["cells"].values()}
    notes = {f.type for f in find_findings(inventory) if "brainstorming" in f.names}
    assert FindingType.SAME_NAME_OTHER_SOURCE not in notes


def test_a_finder_file_does_not_make_a_skill_copy_need_review(home):
    _skill(home / ".claude/skills", "lint-rules", "Lint first.")
    _skill(home / ".codex/skills", "lint-rules", "Lint first.")
    (home / ".codex/skills/lint-rules/.DS_Store").write_bytes(b"\0\0\0\1Bud1")
    row = next(r for r in load_map(build_inventory(home), None) if r.name == "lint-rules")
    assert (row.cells["claude_code"].state, row.cells["codex"].state) == ("on", "on")
    shown = _row(_library(home, "skill"), "lint-rules")
    assert "review" not in {c["state"] for c in shown["cells"].values()}


def test_a_review_skill_row_offers_no_add_in_its_other_cells(home):
    # Claude Code loads superpowers' brainstorming, not the toolbox one.
    row = _row(_library(home, "skill", show="all"), "brainstorming", f"toolbox@{OFFICIAL}")
    assert row["cells"]["claude_code"]["state"] == "review"
    assert (row["cells"]["codex"]["add"], row["cells"]["codex"]["reason"]) == (
        None,
        "Same name, another source: decide first.",
    )


def test_a_copy_made_before_a_plugin_update_does_not_flag_the_plugins_skill(home):
    # Codex has a copy of Claude Code's plugin skill (Cursor reads it too); then the plugin's
    # files change. The plugin is the source; the old copy drifted.
    cache = home / ".claude/plugins/cache/claude-plugins-official/superpowers/7.0.0/skills"
    shutil.copytree(cache / "brainstorming", home / ".codex/skills/brainstorming")
    skill_md = cache / "brainstorming/SKILL.md"
    skill_md.write_text(skill_md.read_text() + "\nA newer version.\n")
    inventory = build_inventory(home)
    row = next(r for r in load_map(inventory, None) if r.name == "brainstorming")
    assert {c: row.cells[c].state for c in ("claude_code", "codex", "cursor")} == {
        "claude_code": "on",
        "codex": "on",
        "cursor": "on",
    }
    shown = _row(_library(home, "skill", show="all"), "brainstorming", f"superpowers@{OFFICIAL}")
    assert shown["cells"]["claude_code"]["state"] == "on"
    notes = {f.type for f in find_findings(inventory) if "brainstorming" in f.names}
    assert FindingType.SAME_NAME_OTHER_SOURCE not in notes


def test_a_project_only_skill_adds_into_the_project(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    inventory, adapters = build_inventory(home), {a.id: a for a in default_adapters(home)}
    atlas_path = str(home / "work/atlas")
    atlas = library(inventory, adapters, atlas_path, kind="skill")
    style = _row(atlas, "api-style")
    add = style["cells"]["claude_code"]["add"]
    assert (add["action"], add["skill"], add["project_only"]) == (
        "skill.install",
        "project/api-style",
        True,
    )
    assert (add["project_place"], add["project_hint"]) == (False, None)
    assert style["cells"]["codex"]["where"] == "Only this project"
    assert (style["source"], style["offer"]) == ("atlas", None)
    everywhere = library(inventory, adapters, None, kind="skill", show="all")
    assert not any(r["name"] == "api-style" for r in everywhere["rows"])


def test_a_project_skill_named_like_a_codex_own_skill_keeps_its_row(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    atlas = home / "work/atlas"
    skill = atlas / ".agents/skills/skill-installer/SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text("---\nname: skill-installer\ndescription: Ours.\n---\n")
    inventory, adapters = build_inventory(home), {a.id: a for a in default_adapters(home)}
    rows = library(inventory, adapters, str(atlas), kind="skill")["rows"]
    mine = next(
        r for r in rows if r["name"] == "skill-installer" and r["source"] != SOURCE_BUILT_IN_CODEX
    )
    assert mine["cells"]["claude_code"]["add"] is not None
    assert mine["cells"]["codex"]["where"] == "Only this project"
    assert any(r["source"] == SOURCE_BUILT_IN_CODEX for r in rows if r["name"] == "skill-installer")


def test_a_project_only_server_says_why_it_has_no_add(home):
    answer = library(
        build_inventory(home),
        {a.id: a for a in default_adapters(home)},
        str(home / "work/website"),
        kind="mcp_server",
    )
    docs = _row(answer, "docs")["cells"]  # only website's own .mcp.json has docs
    assert (docs["codex"]["add"], docs["codex"]["reason"]) == (
        None,
        "Kitden adds MCP servers for all projects only.",
    )


# The List (spec 5.4) ---------------------------------------------------------------------------


def _list(home: Path, project: str | None = None, **options) -> dict:
    inventory = build_inventory(home)
    adapters = {a.id: a for a in default_adapters(home)}
    return library_list(inventory, adapters, project, **options)


def _items(answer: dict) -> dict[str, dict]:
    return {i["name"]: i for g in answer["groups"] for i in g["items"]}


def test_comparing_plugins_and_skills_skips_server_add_checks(home, monkeypatch):
    import kitden.views.library as lib

    def unexpected(*args):
        pytest.fail("The comparison has no server controls.")

    monkeypatch.setattr(lib, "add_refusals", unexpected)
    assert _list(home, show="diff", hidden=frozenset({"claude_code"}))["groups"]


def test_the_list_has_one_column_per_client(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    answer = _list(home)
    assert [c["id"] for c in answer["columns"]] == ["claude_code", "codex", "cursor"]
    # One group row per source, as the map draws them: marketplaces, From your Claude account
    # (here only the account row), then Your skills, Built into Codex and Your settings. Every
    # item has one cell per client.
    assert [(g["key"], g["kind"]) for g in answer["groups"]] == [
        ("marketplace:cursor-public", "marketplace"),
        ("marketplace:demo-market", "marketplace"),
        ("marketplace:openai-bundled", "marketplace"),
        ("account", "account"),  # Claude account plugins and connectors
        ("skills", "skills"),
        ("built_in_codex", "built_in"),
        ("settings", "settings"),
    ]
    for item in _items(answer).values():
        assert set(item["cells"]) == {"claude_code", "codex", "cursor"}
    # MCP servers are on the Gateway now: none here.
    assert not any(i["kind"] == "mcp_server" for i in _items(answer).values())


def test_a_plugin_row_holds_its_parts_with_their_own_cells_or_its_plugins(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    items = _items(_list(home))
    superpowers = items["superpowers"]
    assert superpowers["kind"] == "plugin" and superpowers["count"] == 2
    assert superpowers["cells"]["codex"]["add"]["action"] == "plugin.install"
    # A skill part has its skill row's cells: Codex can take a copy of it.
    planning = next(p for p in superpowers["parts"] if p["name"] == "planning")
    assert (planning["key"], planning["kind"]) == ("skills", "skill")
    assert planning["cells"]["codex"]["add"]["action"] == "skill.install"
    # Any other part follows its plugin, with no add.
    index = next(p for p in items["pr-review"]["parts"] if p["name"] == "pr-index")
    assert index["kind"] == "mcp_server"
    assert {c: cell["state"] for c, cell in index["cells"].items()} == {
        "claude_code": "off",
        "codex": "none",
        "cursor": "off",
    }
    assert not any(cell["add"] for cell in index["cells"].values())


def test_hooks_sit_under_your_settings_and_marketplaces_are_group_rows(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    answer = _list(home)
    settings = next(g for g in answer["groups"] if g["key"] == "settings")
    assert settings["name"] == "Your settings"
    assert {i["kind"] for i in settings["items"]} == {"hook"}
    assert "PreToolUse: Bash" in {i["name"] for i in settings["items"]}
    market = next(g for g in answer["groups"] if g["key"] == "marketplace:demo-market")
    assert (market["name"], market["icon"]) == ("demo-market", "store")
    # Items carry what a link from another page selects them by.
    assert _items(answer)["superpowers"]["lookup"] == "superpowers@demo-market"


def test_differs_by_class_unknown_review_and_a_kept_cell():
    both = ["claude_code", "codex"]
    on, off, none = list_cell("on"), list_cell("off"), list_cell()
    assert not differs({"claude_code": on, "codex": on}, both)
    assert not differs({"claude_code": none, "codex": list_cell(add={"label": "+ Add"})}, both)
    assert differs({"claude_code": on, "codex": none}, both)
    assert differs({"claude_code": on, "codex": off}, both)
    assert differs({"claude_code": on, "codex": list_cell("unk")}, both)
    assert differs({"claude_code": on, "codex": list_cell("review")}, both)
    assert differs({"claude_code": on, "codex": on, "cursor": list_cell("on", stale_at="t")}, both)
    # A column hidden by request does not count, also when its cell is a kept one.
    kept = {"claude_code": on, "codex": on, "cursor": list_cell("on", stale_at="t")}
    assert not differs(kept, both, frozenset({"cursor"}))
    assert not _item_differs(
        {"cells": kept, "parts": [{"cells": kept}]}, both, frozenset({"cursor"})
    )
    assert _item_differs({"cells": kept, "parts": []}, both)
    # Only the shown clients count.
    assert not differs({"claude_code": on, "codex": none}, ["claude_code"])


def test_differences_shows_only_rows_whose_cells_differ_and_a_plugin_whose_part_does(tmp_path):
    # Review Focus, on the large sample.
    # Nothing there is in all three clients: every item differs. With Codex hidden, the plugins
    # Claude Code and Cursor both load do not, unless a part does.
    home = build_demo_home(tmp_path, "large")
    assert len(_items(_list(home, show="diff"))) == len(_items(_list(home)))
    hidden = frozenset({"codex"})
    everything = _items(_list(home, hidden=hidden))
    diff = _list(home, show="diff", hidden=hidden)
    shown = _items(diff)
    assert shown and len(shown) < len(everything)
    assert "plugin-01" not in shown
    columns = [c["id"] for c in diff["columns"] if not c["hidden"] and not c["note"]]
    assert columns == ["claude_code", "cursor"]
    for name, item in everything.items():
        parts = item.get("parts", [])
        own = differs(item["cells"], columns)
        assert (name in shown) == (own or any(differs(p["cells"], columns) for p in parts)), name
    # No group is left with nothing in it.
    assert all(g["items"] for g in diff["groups"])


def test_a_plugin_differs_when_only_one_of_its_parts_does(tmp_path, monkeypatch):
    import kitden.views.library as lib

    home = build_demo_home(tmp_path, "medium")
    real = lib._parts

    def same_plugin_cells(item, cells, skills):
        parts = real(item, cells, skills)
        for client in cells:
            cells[client] = list_cell("on")
        return parts

    monkeypatch.setattr(lib, "_parts", same_plugin_cells)
    shown = _items(_list(home, show="diff"))
    # superpowers is On everywhere now, but Codex lacks its skills: it still differs.
    assert "superpowers" in shown
    assert not differs(shown["superpowers"]["cells"], ["claude_code", "codex", "cursor"])


def test_needs_attention_still_filters_the_list(home):
    # The same rows as the plugin and skill tables flag: Cursor loads superpowers twice, and
    # docker-expert from two folders.
    answer = _list(home, attention=True)
    flagged = [(i["name"], i["source"]) for g in answer["groups"] for i in g["items"]]
    assert flagged == [
        ("superpowers", OFFICIAL),
        ("superpowers", "cursor-public"),
        ("docker-expert", "Codex and Cursor"),
    ]
    tables = [_library(home, kind, attention=True) for kind in ("plugin", "skill", "hook")]
    assert len(flagged) == sum(len(t["rows"]) for t in tables)
    assert answer["attention"] == _list(home)["attention"] == 3


def test_the_list_search_finds_a_name_or_a_part(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    assert set(_items(_list(home, q="PLAN"))) == {"superpowers"}
    assert set(_items(_list(home, q="brand"))) == {"brandkit"}


def test_the_list_answers_a_search_with_needs_attention(home):
    app = create_app(lambda: build_inventory(home), token="tok", port=47800, home=home)
    with TestClient(app, base_url=ORIGIN, follow_redirects=False) as client:
        client.get("/?token=tok")

        def names(words: str) -> set[str]:
            answer = client.get(f"/api/library-list?kind=plugin&show=mine{words}").json()
            return {i["name"] for g in answer["groups"] for i in g["items"]}

        flagged, found = names("&attention=1"), names("&q=doc")
        assert names("&q=doc&attention=1") == flagged & found == {"docker-expert"}
        assert flagged > {"docker-expert"} and found > {"docker-expert"}


def test_api_library_list_ignores_an_old_kind_and_takes_show_diff(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    app = create_app(lambda: build_inventory(home), token="tok", port=47800, home=home)
    with TestClient(app, base_url=ORIGIN, follow_redirects=False) as client:
        client.get("/?token=tok")
        answer = client.get("/api/library-list?kind=plugin").json()
        assert set(answer) == {"project", "columns", "groups", "attention", "notes", "missing"}
        # An old kind or show choice gets Plugins and skills, as installed.
        old = client.get("/api/library-list?kind=marketplace&show=new").json()
        assert old == answer
        diff = client.get("/api/library-list?kind=plugin&show=diff").json()
        assert {i["name"] for g in diff["groups"] for i in g["items"]} <= {
            i["name"] for g in answer["groups"] for i in g["items"]
        }
        hidden = client.get("/api/library-list?kind=plugin&hidden=codex,cursor").json()
        assert [c["id"] for c in hidden["columns"] if c["hidden"]] == ["codex", "cursor"]


def test_a_plugin_kitden_read_nothing_inside_keeps_its_skills_and_account_plugins_show(home):
    # Codex's documents: the map has no `inside` for it, so its parts are the skill rows from it,
    # with their own cells: Claude Code and Cursor can take a copy.
    items = _items(_list(home))
    documents = items["documents"]
    assert documents["count"] is None
    assert [(p["kind"], p["name"]) for p in documents["parts"]] == [
        ("skill", "docx"),
        ("skill", "pptx"),
        ("skill", "xlsx"),
    ]
    docx = documents["parts"][0]
    assert docx["cells"]["claude_code"]["add"]["action"] == "skill.install"
    assert docx["flags"] == []
    # Search and Differences see them too.
    assert "documents" in _items(_list(home, q="pptx"))
    assert "documents" in _items(_list(home, show="diff"))
    # Claude Code keeps some plugins in the account: Unknown, under "From your Claude account".
    other = next(g for g in _list(home)["groups"] if g["key"] == "account")
    account = next(
        i for i in other["items"] if i["name"] == "Claude account plugins and connectors"
    )
    assert account["cells"]["claude_code"]["state"] == "unk"


def test_a_plugin_whose_part_has_a_warning_needs_attention():
    from kitden.views.library import _warns

    warning = [{"text": "Loads twice", "level": "warning"}]
    assert _warns({"flags": [], "parts": [{"flags": warning}]})
    assert _warns({"flags": warning})
    assert not _warns({"flags": [], "parts": [{"flags": []}]})


def test_an_unknown_plugin_and_its_parts_say_why(home):
    # A command inside the remote plugin: a part that follows the plugin's cells.
    commands = home / ".codex/plugins/cache/openai-curated-remote/gmail/1.0.0/commands"
    commands.mkdir()
    (commands / "draft.md").write_text("Draft a reply.\n")
    gmail = _items(_list(home))["gmail"]
    assert gmail["cells"]["codex"]["reason"] == REMOTE_HINT
    unknown = [p for p in gmail["parts"] if p["cells"]["codex"]["state"] == "unk"]
    assert unknown and all(p["cells"]["codex"]["reason"] == REMOTE_HINT for p in unknown)


def test_an_unknown_cell_with_no_table_row_says_why():
    # An item only the map has: its note when it has one, else that Kitden can't read the state.
    columns = ["claude_code", "codex", "cursor"]
    cells = _by_cells({"by": {"codex": "unknown", "cursor": "on"}}, columns, columns)
    assert cells["codex"]["reason"] == "Kitden can't read whether Codex has it on or off."
    assert cells["cursor"]["reason"] is None
    cells = _by_cells({"by": {"codex": "unknown"}, "note": REMOTE_HINT}, columns, columns)
    assert cells["codex"]["reason"] == REMOTE_HINT


def test_the_account_row_says_why_and_goes_with_its_hidden_column(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    other = next(g for g in _list(home)["groups"] if g["key"] == "account")
    account = other["items"][0]
    assert (account["name"], account["account"]) == ("Claude account plugins and connectors", True)
    assert account["reason"] == (
        "Stored in your Claude account. Change it in the Claude app or on claude.ai."
    )
    # Only Claude Code has it: with Claude Code hidden it is left out, and so is its group.
    hidden = _list(home, hidden=frozenset({"claude_code"}))
    assert "account" not in [g["key"] for g in hidden["groups"]]


def test_cursor_gets_nothing_through_claude_code_when_claude_code_is_not_found(home):
    """Cursor loads Claude Code's plugins only when Claude Code is on this computer: without it
    the Library offers nothing "Via Claude Code", as the maps do."""
    import dataclasses

    from kitden.model import ClientStatus

    inventory = build_inventory(home)
    inventory.clients = [
        dataclasses.replace(c, status=ClientStatus.NOT_FOUND) if c.id == "claude_code" else c
        for c in inventory.clients
    ]
    adapters = {a.id: a for a in default_adapters(home)}
    answer = library(inventory, adapters, None, kind="plugin", show="new")
    listed = library_list(inventory, adapters, None, show="new")
    assert "Via Claude Code" not in json.dumps(answer)
    assert "loads Claude Code's plugins" not in json.dumps(answer)
    assert "Via Claude Code" not in json.dumps(listed)


def test_a_client_that_cannot_take_a_server_gets_the_reason_not_an_add(home):
    path = home / ".cursor/mcp.json"
    data = json.loads(path.read_text())
    data["mcpServers"]["brain"] = {"command": "node", "args": ["server.js"], "cwd": "/srv/brain"}
    path.write_text(json.dumps(data))
    row = _row(_library(home, "mcp_server"), "brain")
    claude, codex = row["cells"]["claude_code"], row["cells"]["codex"]
    assert claude["add"] is None
    assert claude["reason"] == "Claude Code has no setting for a start folder."
    assert codex["add"] is not None


# A marketplace's note ----------------------------------------------------------------------------


def _remote(answer: dict) -> dict:
    return next(g for g in answer["groups"] if g["key"] == "marketplace:openai-curated-remote")


def test_a_marketplace_whose_plugins_are_all_unknown_says_why_once(home):
    assert _remote(_list(home))["note"] == REMOTE_HINT


def test_no_marketplace_note_when_the_reasons_differ(home):
    # A cached plugin with no install record: Unknown, but for another reason.
    plugin = home / ".codex/plugins/cache/openai-curated-remote/notes/1.0.0/.codex-plugin"
    plugin.mkdir(parents=True)
    (plugin / "plugin.json").write_text('{"name": "notes"}')
    group = _remote(_list(home))
    assert "notes" in [i["name"] for i in group["items"]]
    assert group["note"] is None


def test_the_marketplace_note_counts_only_shown_clients(home):
    answer = _list(home, hidden=frozenset({"codex"}))
    assert all(g.get("note") is None for g in answer["groups"])


def test_an_unknown_cell_still_differs(home):
    group = _remote(_list(home, show="diff"))
    assert "gmail" in [i["name"] for i in group["items"]]
    assert group["note"] == REMOTE_HINT


def test_other_groups_have_no_note(home):
    answer = _list(home)
    assert {g["note"] for g in answer["groups"] if g["kind"] != "marketplace"} == {None}
    assert all("note" in g for g in answer["groups"])


def test_the_list_finds_a_plugin_by_its_name_or_its_id(home):
    app_plugin(home)
    assert "Photo Studio" in _items(_list(home, q="photo"))
    assert "Photo Studio" in _items(_list(home, q="app-6a32"))
    assert "Photo Studio" not in _items(_list(home, q="curated-remote"))  # not by marketplace


def test_a_plugin_named_apart_from_its_id_still_goes_by_its_id(home):
    """The List row, its cells and its switch name the plugin by its id, never by its name."""
    app_plugin(home, name="<b>x</b>")
    app = _items(_list(home))["<b>x</b>"]
    assert app["lookup"] == "app-6a3293e1@openai-curated-remote"
    inventory = build_inventory(home)
    ids = {i.id: i.name for i in inventory.items}
    held = [i for cell in app["cells"].values() for i in cell["items"]]
    assert held and {ids[i] for i in held} == {"app-6a3293e1@openai-curated-remote"}


def test_a_codex_own_skill_is_its_own_list_row_with_nothing_to_add(tmp_path):
    home = own_skills_home(tmp_path, ".claude/skills")
    inventory = build_inventory(home)
    adapters = {a.id: a for a in default_adapters(home)}
    rows = library(inventory, adapters, None, kind="skill")["rows"]
    named = [r for r in rows if r["name"] == "skill-creator"]
    own = next(r for r in named if r["source"] == SOURCE_BUILT_IN_CODEX)
    claude = next(r for r in named if r["source"] != SOURCE_BUILT_IN_CODEX)
    assert len(named) == 2
    assert own["cells"]["codex"]["state"] == "on"
    assert own["cells"]["claude_code"] == list_cell()
    assert claude["cells"]["claude_code"]["state"] == "on"
    assert claude["cells"]["codex"]["add"] is not None


def test_the_list_shows_codex_own_skills_in_their_own_group(tmp_path):
    home = own_skills_home(tmp_path, ".claude/skills")
    inventory = build_inventory(home)
    adapters = {a.id: a for a in default_adapters(home)}
    groups = {g["key"]: g for g in library_list(inventory, adapters, None)["groups"]}
    own = groups["built_in_codex"]
    assert own["name"] == SOURCE_BUILT_IN_CODEX
    assert {(i["name"], i["source"]) for i in own["items"]} == {
        ("imagegen", SOURCE_BUILT_IN_CODEX),
        ("skill-creator", SOURCE_BUILT_IN_CODEX),
    }
    creator = next(i for i in groups["skills"]["items"] if i["name"] == "skill-creator")
    assert creator["cells"]["codex"]["add"] is not None


# The Task menu's tasks -------------------------------------------------------------------------


def test_the_list_gives_tasks_on_top_level_skills_only(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    _skill_with(home / ".claude/skills", "changelog", "Drafts notes; runs release automation.")
    _skill_with(home / ".claude/skills", "notes", "Runs an accessibility audit.")
    answer = _list(home)
    entries = [i for g in answer["groups"] for i in g["items"]]
    skills = [i for i in entries if i["kind"] == "skill"]
    others = [i for i in entries if i["kind"] != "skill"]
    assert skills and others
    assert all(isinstance(i["tasks"], list) for i in skills)
    assert not [i["name"] for i in others if "tasks" in i]
    parts = [p for i in entries for p in i.get("parts", [])]
    assert parts and not [p["name"] for p in parts if "tasks" in p]
    named = _items(answer)
    # The description is read with the name when the row is surely the same skill.
    assert named["changelog"]["tasks"] == ["docs", "automation"]
    assert named["notes"]["tasks"] == ["testing"]
    # No description leaves the server: only the small task ids do.
    said = json.dumps(answer)
    assert "release automation" not in said and "accessibility audit" not in said
    assert '"description"' not in said
    # A skill's id is the row key, a hash: the page keeps a task correction by it, so it must
    # never show a name or a path (library-tasks.js keeps only such ids).
    assert all(re.fullmatch(r"[0-9a-f]{16}", i["id"]) for i in skills)
    assert not [i["name"] for i in skills if i["name"] in i["id"]]


def test_a_name_two_sources_share_gets_tasks_from_the_name_alone(tmp_path):
    # Codex's own skill-creator and the user's: which description belongs to which row is not
    # sure, so neither is read.
    home = own_skills_home(tmp_path, ".claude/skills")
    for folder in (home / ".claude/skills", home / ".codex/skills/.system"):
        _skill_with(folder, "skill-creator", "Drafts a code review for a skill.")
    _skill_with(home / ".claude/skills", "notes", "Drafts a code review.")
    answer = _list(home)
    creators = [i for g in answer["groups"] for i in g["items"] if i["name"] == "skill-creator"]
    assert len(creators) == 2
    assert [i["tasks"] for i in creators] == [[], []]
    assert _items(answer)["notes"]["tasks"] == ["code-review"]


def test_tasks_read_no_file(tmp_path, monkeypatch):
    # The tasks come from what the list already holds: with them, the List opens no more files
    # than without them (each run after a first one, so every cache is warm).
    import builtins
    import io

    import kitden.views.library as library_view

    home = build_demo_home(tmp_path, "medium")
    _skill_with(home / ".claude/skills", "changelog", "Runs release automation.")
    inventory = build_inventory(home)
    adapters = {a.id: a for a in default_adapters(home)}
    opened: list[str] = []
    real_open = builtins.open

    def counting(file, *args, **kwargs):
        opened.append(str(file))
        return real_open(file, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", counting)
    monkeypatch.setattr(io, "open", counting)

    def opens(tasks, description) -> list[str]:
        with monkeypatch.context() as patch:
            patch.setattr(library_view, "skill_tasks", tasks)
            patch.setattr(library_view, "_own_description", description)
            library_list(inventory, adapters, None)
            opened.clear()
            library_list(inventory, adapters, None)
        return sorted(opened)

    # "Without" leaves out both the matching and the choice of description, so a read added to
    # either shows up as a difference.
    real = (library_view.skill_tasks, library_view._own_description)
    without = opens(lambda name, description="": [], lambda row: "")
    assert without, "the List reads files on each run"
    assert opens(*real) == without


def _skill_with(folder: Path, name: str, description: str) -> None:
    _write(folder / name / "SKILL.md", f"---\nname: {name}\ndescription: {description}\n---\n")


@pytest.mark.parametrize(
    "pair", [("claude_code", "codex"), ("claude_code", "cursor"), ("codex", "cursor")]
)
def test_differences_with_one_client_hidden_compare_the_two_shown(tmp_path, pair):
    home = build_demo_home(tmp_path / "home", "medium")
    adapters = {a.id: a for a in demo_adapters(home)}
    inventory = build_inventory(home, list(adapters.values()), [])
    other = frozenset({"claude_code", "codex", "cursor"} - set(pair))
    every = library_list(inventory, adapters, None, hidden=other)
    diff = library_list(inventory, adapters, None, show="diff", hidden=other)
    kept = {i["id"] for g in diff["groups"] for i in g["items"]}
    want = {i["id"] for g in every["groups"] for i in g["items"] if _item_differs(i, list(pair))}
    assert kept == want
    same = [i for g in every["groups"] for i in g["items"] if i["id"] not in kept]
    classes = lambda i: [CELL_CLASS.get(i["cells"][c]["state"], "lacks") for c in pair]  # noqa: E731
    assert all(len(set(classes(i))) == 1 for i in same)
    # On this sample Claude Code and Codex share nothing, so only pairs with Cursor leave items out.
    assert kept
    assert same or "cursor" not in pair
