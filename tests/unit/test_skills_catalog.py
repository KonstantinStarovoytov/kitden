"""The skills catalog: skills in plugins on disk and in the clients' own folders (phase 2)."""

import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from kitden.demo import build_demo_home
from kitden.views.catalog import search
from kitden.views.inventory import build_inventory, default_adapters
from kitden.views.skills import (
    front_matter,
    list_text,
    project_skills,
    read_skill,
    skill_catalog,
)
from kitden.views.words import SOURCE_BUILT_IN_CODEX
from tests.conftest import cursor_db, make_home, write_cursor_fixture_state
from tests.unit.test_read_codex import own_skills_home

PLUGIN = "toolbox@claude-plugins-official"


def _write(path: Path, text: str, mode: int | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    if mode is not None:
        path.chmod(mode)


def add_skills_marketplace(home: Path) -> Path:
    """A marketplace clone with one plugin that holds four skills, and the superpowers plugin
    the fixture has installed in Claude Code."""
    root = home / ".claude/plugins/marketplaces/claude-plugins-official"
    _write(
        root / ".claude-plugin/marketplace.json",
        json.dumps(
            {
                "name": "claude-plugins-official",
                "plugins": [
                    {"name": "toolbox", "source": "./plugins/toolbox"},
                    {"name": "superpowers", "source": "./plugins/superpowers"},
                ],
            }
        ),
    )
    skills = root / "plugins/toolbox/skills"
    _write(
        skills / "tidy/SKILL.md",
        "---\nname: tidy\ndescription: >\n  Tidy up the code\n  you touch.\n---\n"
        "# Tidy\nSee [the rules](references/rules.md).\n",
    )
    _write(skills / "tidy/references/rules.md", "Back to [the skill](../SKILL.md).\n")
    _write(skills / "tidy/scripts/run.sh", "#!/bin/sh\necho tidy\n", 0o755)
    _write(skills / "tidy/scripts/check", "#!/usr/bin/env python3\nprint(1)\n", 0o755)
    _write(
        skills / "rooted/SKILL.md",
        "---\nname: rooted\ndescription: Needs its plugin.\n---\n"
        "Run ${CLAUDE_PLUGIN_ROOT}/scripts/go.sh\n",
    )
    _write(
        skills / "reaching/SKILL.md",
        "---\nname: reaching\ndescription: 'Reads a shared file.'\n---\n"
        "Read ../../assets/logo.svg and ../tidy/SKILL.md first.\n",
    )
    _write(
        skills / "brainstorming/SKILL.md",
        "---\nname: brainstorming\ndescription: Think first.\n---\n",
    )
    _write(
        root / "plugins/superpowers/skills/brainstorming/SKILL.md",
        "---\nname: brainstorming\ndescription: Think first.\n---\n",
    )
    return home


@pytest.fixture
def home(tmp_path, monkeypatch):
    home = make_home(tmp_path, "claude_code/2.1.283", "codex/0.159.2", "cursor/3.21.16")
    write_cursor_fixture_state(home)
    return add_skills_marketplace(home)


def _rows(home):
    inventory = build_inventory(home)
    adapters = {a.id: a for a in default_adapters(home)}
    return {r["id"]: r for r in skill_catalog(inventory, adapters)}


def test_front_matter_reads_plain_quoted_and_block_values(tmp_path):
    path = tmp_path / "SKILL.md"
    path.write_text(
        "---\nname: demo\ndescription: >-\n  One line\n\n  and another.\n"
        "allowed-tools:\n  - Read\nuser-invocable: true\n---\n# Demo\n"
    )
    meta = front_matter(path)
    assert meta["name"] == "demo"
    assert meta["description"] == "One line and another."
    assert meta["user-invocable"] == "true"
    path.write_text("# No front matter\n")
    assert front_matter(path) == {}


def _front(tmp_path, line):
    path = tmp_path / "SKILL.md"
    path.write_text(f"---\nname: demo\n{line}\n---\n# Demo\n")
    return front_matter(path)


def test_front_matter_reads_a_double_quoted_value_like_yaml(tmp_path):
    def read(value):
        return _front(tmp_path, f'description: "{value}"')["description"]

    assert read(r"say \"deck,\" and \\ and \/") == 'say "deck," and \\ and /'
    assert read(r"a\tb\nc") == "a\tb\nc"
    assert read(r"\x41 \u00e9 \U0001F600") == "A é 😀"
    assert read(r"keep \q and \xZZ and \U00110000 and \ud800 and \U0000DFFF as written") == (
        r"keep \q and \xZZ and \U00110000 and \ud800 and \U0000DFFF as written"
    )
    assert read("it's fine") == "it's fine"


def test_front_matter_reads_a_single_quoted_value_like_yaml(tmp_path):
    meta = _front(tmp_path, "description: 'it''s \"fine\" \\n'")
    assert meta["description"] == 'it\'s "fine" \\n'


def test_front_matter_unquotes_only_a_value_that_starts_and_ends_with_the_same_quote(tmp_path):
    for value in [
        'Use for "decks"',
        '"decks" are good',
        "it's here'",
        "'one' and 'two'",
        '"one" and "two"',
        '"unterminated',
        "'",
        '"',
    ]:
        assert _front(tmp_path, f"description: {value}")["description"] == value
    assert _front(tmp_path, 'description: ""')["description"] == ""
    assert _front(tmp_path, "description: ''")["description"] == ""


def test_front_matter_joins_a_quoted_value_over_several_lines(tmp_path):
    meta = _front(tmp_path, 'description: "Say \\"hi\\"\n  to: everyone\n  here"\nlicense: MIT')
    assert meta["description"] == 'Say "hi" to: everyone here'
    assert meta["license"] == "MIT"
    assert _front(tmp_path, "description: 'it''s\n  fine'")["description"] == "it's fine"
    # A blank line is a line break, as in YAML.
    meta = _front(tmp_path, 'description: "one\n\n  two\n  \n\n  three"')
    assert meta["description"] == "one\ntwo\n\nthree"
    # One that never ends stays as its first line is.
    assert _front(tmp_path, 'description: "open\n  still')["description"] == '"open'


def test_front_matter_counts_a_quoted_description_like_the_client_sends_it(tmp_path):
    # The same shape as skills/pptx and skills/xlsx in anthropics/skills (checked 2026-11-25):
    # 6 escapes, 738 characters as written and 732 as read; 2 escapes, 950 and 948. Their text is
    # not copied here, so the lines are built.
    for read_length, quotes in [(732, 6), (948, 2)]:
        text = "x" * (read_length - quotes)
        text = text[:10] + '"' * quotes + text[10:]
        line = "description: " + '"' + text.replace('"', '\\"') + '"'
        assert len(line) - len('description: ""') == read_length + quotes
        assert _front(tmp_path, line)["description"] == text
        assert len(_front(tmp_path, line)["description"]) == read_length


def test_a_skill_in_a_plugin_lists_its_files_and_marks_scripts(home):
    tidy = _rows(home)[f"tidy@{PLUGIN}"]
    assert tidy["description"] == "Tidy up the code you touch."
    assert tidy["from"] == PLUGIN and tidy["marketplace"] == "claude-plugins-official"
    assert tidy["self_contained"] is True and tidy["needs"] == []
    assert tidy["files"] == [
        {"path": "SKILL.md", "script": False},
        {"path": "references/rules.md", "script": False},
        {"path": "scripts/check", "script": True},
        {"path": "scripts/run.sh", "script": True},
    ]
    # No client has it, so every client found here can take a copy.
    assert tidy["installed"] == {}
    assert tidy["routes"] == {"claude_code": "ready", "codex": "ready", "cursor": "ready"}


def test_a_skill_that_needs_its_plugin_has_no_route(home):
    rows = _rows(home)
    rooted = rows[f"rooted@{PLUGIN}"]
    assert rooted["self_contained"] is False and rooted["routes"] == {}
    assert rooted["needs"] == ["mentions the plugin root"]
    reaching = rows[f"reaching@{PLUGIN}"]
    assert reaching["description"] == "Reads a shared file."
    assert reaching["needs"] == [
        "points outside its folder: ../../assets/logo.svg, ../tidy/SKILL.md"
    ]


def test_a_plugin_that_is_off_does_not_count_as_having_its_skills(home):
    # Claude Code has superpowers turned off: the same skill name from another plugin can go
    # to Claude Code again.
    settings = home / ".claude/settings.json"
    settings.write_text(
        settings.read_text().replace(
            '"superpowers@claude-plugins-official": true',
            '"superpowers@claude-plugins-official": false',
        )
    )
    other = _rows(home)[f"brainstorming@{PLUGIN}"]
    assert "claude_code" not in other["installed"]
    assert other["routes"].get("claude_code") == "ready"


def test_installed_copies_say_how_each_client_loads_them(home):
    rows = _rows(home)
    # Claude Code has the superpowers plugin; Cursor imports Claude Code plugins.
    via_plugin = rows["brainstorming@superpowers@claude-plugins-official"]
    assert via_plugin["installed"] == {"claude_code": "Via plugin", "cursor": "Via plugin"}
    assert via_plugin["routes"] == {"codex": "ready"}
    # The same skill name from another plugin: those clients have it already, so they take
    # no copy.
    other = rows[f"brainstorming@{PLUGIN}"]
    assert other["installed"] == {"claude_code": "Via plugin", "cursor": "Via plugin"}
    assert other["routes"] == {"codex": "ready"}
    # Skills already in a client's own folder, with no plugin here: rows of their own.
    brandkit = rows["brandkit@skills"]
    assert brandkit["from"] == "Claude Code"
    assert brandkit["installed"] == {"claude_code": "Installed", "cursor": "Via Claude Code"}
    assert brandkit["routes"] == {"codex": "ready"}
    docker = rows["docker-expert@skills"]
    assert docker["from"] == "Codex and Cursor"  # ~/.agents/skills is read by both
    assert docker["installed"] == {"codex": "Installed", "cursor": "Installed"}
    langfuse = rows["langfuse@skills"]
    assert langfuse["installed"] == {"codex": "Installed", "cursor": "Via Codex"}
    assert langfuse["path"] == str(home / ".codex/skills/langfuse")


def test_search_finds_skills_by_name_and_by_their_plugin(home):
    rows = list(_rows(home).values())
    assert [r["name"] for r in search(rows, "tidy")] == ["tidy"]
    by_plugin = search(rows, "toolbox")
    assert {r["name"] for r in by_plugin} == {"brainstorming", "reaching", "rooted", "tidy"}
    assert all(r["match"] == "name" for r in by_plugin)
    # A word found only in the description is marked, so the page can group it apart.
    assert [(r["name"], r["match"]) for r in search(rows, "file")] == [("reaching", "text")]


def test_a_skill_folder_is_read_again_only_when_it_changes(tmp_path):
    folder = tmp_path / "demo"
    _write(folder / "SKILL.md", "---\nname: demo\ndescription: First.\n---\n")
    assert read_skill(folder)["description"] == "First."
    _write(folder / "SKILL.md", "---\nname: demo\ndescription: Second.\n---\n")
    os.utime(folder / "SKILL.md", ns=(1, 2_000_000_000_000_000_000))
    assert read_skill(folder)["description"] == "Second."
    os.symlink(tmp_path, folder / "out")
    info = read_skill(folder)
    assert info["self_contained"] is False and "link" in info["needs"][0]


GLEAN = "glean@cursor-public"


def _skill(folder: Path, name: str) -> None:
    _write(folder / name / "SKILL.md", f"---\nname: {name}\ndescription: The {name} skill.\n---\n")


def add_cursor_plugin(home: Path) -> Path:
    """A Cursor plugin with two downloaded versions: the old one has skill a only, the new one
    has a and b. A hidden folder is never a version, even when it is the newest."""
    plugin = home / ".cursor/plugins/cache/cursor-public/glean"
    _skill(plugin / "old/skills", "a")
    _skill(plugin / "new/skills", "a")
    _skill(plugin / "new/skills", "b")
    _skill(plugin / ".partial/skills", "c")
    os.utime(plugin / "old", (1, 1))
    os.utime(plugin / "new", (2, 2))
    os.utime(plugin / ".partial", (3, 3))
    return plugin


def install_in_cursor(home: Path, plugin_id: str) -> None:
    """Add a user plugin to Cursor's install records."""
    key = "cursor.plugins.installedIds.123|no-workspace"
    with closing(sqlite3.connect(cursor_db(home))) as con, con:
        (value,) = con.execute("SELECT value FROM ItemTable WHERE key = ?", (key,)).fetchone()
        records = [*json.loads(value), {"id": plugin_id, "sources": ["user"]}]
        con.execute("INSERT INTO ItemTable VALUES (?, ?)", (key, json.dumps(records)))


def test_skills_inside_cursor_plugins_are_listed_from_the_newest_version(home):
    plugin = add_cursor_plugin(home)
    rows = {r["id"]: r for r in _rows(home).values() if r["plugin"] == GLEAN}
    assert set(rows) == {f"a@{GLEAN}", f"b@{GLEAN}"}
    a = rows[f"a@{GLEAN}"]
    assert a["path"] == str(plugin / "new/skills/a")
    assert a["from"] == GLEAN and a["marketplace"] == "cursor-public"
    assert a["description"] == "The a skill." and a["category"] is None
    # Not installed in Cursor here, so every client found can take a copy.
    assert a["installed"] == {}
    assert a["routes"] == {"claude_code": "ready", "codex": "ready", "cursor": "ready"}


def test_a_cursor_plugin_skill_can_go_to_claude_code_and_codex(home):
    add_cursor_plugin(home)
    install_in_cursor(home, GLEAN)
    a = _rows(home)[f"a@{GLEAN}"]
    assert a["installed"] == {"cursor": "Via plugin"}
    assert a["routes"] == {"claude_code": "ready", "codex": "ready"}


def test_a_skill_cursor_loads_from_its_plugin_counts_in_other_plugins_too(home):
    # The scan has no items for the skills inside Cursor's plugins; the plugin folder says.
    add_cursor_plugin(home)
    install_in_cursor(home, GLEAN)
    toolbox = home / ".claude/plugins/marketplaces/claude-plugins-official/plugins/toolbox"
    _skill(toolbox / "skills", "a")
    a = _rows(home)[f"a@{PLUGIN}"]
    assert a["installed"] == {"cursor": "Via plugin"}
    assert a["routes"] == {"claude_code": "ready", "codex": "ready"}


def test_a_cursor_plugin_skill_is_not_listed_again_as_your_own(home):
    add_cursor_plugin(home)
    _skill(home / ".claude/skills", "a")
    rows = [r for r in _rows(home).values() if r["name"] == "a"]
    assert [r["id"] for r in rows] == [f"a@{GLEAN}"]


def test_a_plugin_skill_has_its_plugin_category(home):
    path = home / ".claude/plugins/marketplaces/claude-plugins-official/.claude-plugin"
    listed = json.loads((path / "marketplace.json").read_text())
    listed["plugins"][0]["category"] = "Developer Tools"
    (path / "marketplace.json").write_text(json.dumps(listed))
    rows = _rows(home)
    toolbox = [r for r in rows.values() if r["plugin"] == PLUGIN]
    assert len(toolbox) == 4 and {r["category"] for r in toolbox} == {"Development"}
    assert rows["brainstorming@superpowers@claude-plugins-official"]["category"] is None
    assert rows["brandkit@skills"]["category"] is None


def test_a_long_line_does_not_slow_the_skill_list(tmp_path):
    # A minified script made reading ~500 skills take 9 s (2026-10-20): the "../" search was
    # quadratic on long runs of path characters. It must stay linear.
    import time

    skill = tmp_path / "packed"
    _write(skill / "SKILL.md", "---\nname: packed\ndescription: Packed.\n---\nRead ../notes.md\n")
    _write(skill / "dist/app.js", "a/b." * 20000 + "\n")
    started = time.monotonic()
    info = read_skill(skill)
    assert time.monotonic() - started < 0.5
    assert info["needs"] == ["points outside its folder: ../notes.md"]


def test_a_project_skill_is_a_catalog_row_of_its_project(tmp_path):
    home = build_demo_home(tmp_path, "medium")  # Part 1: atlas/.agents/skills/api-style
    atlas = str(home / "work/atlas")
    inventory = build_inventory(home)
    adapters = {a.id: a for a in default_adapters(home)}
    rows = project_skills(inventory, adapters, atlas)
    style = next(r for r in rows if r["name"] == "api-style")
    assert (style["id"], style["project"], style["from"]) == ("project/api-style", atlas, "atlas")
    assert style["path"] == f"{atlas}/.agents/skills/api-style"
    assert set(style["installed"]) == {"codex", "cursor"}
    assert style["routes"] == {"claude_code": "ready"}
    assert all(r["project"] is None for r in skill_catalog(inventory, adapters))
    website = project_skills(inventory, adapters, str(home / "work/website"))
    assert all(r["name"] != "api-style" for r in website)  # another project's skill


def test_list_text_joins_description_and_when_to_use_as_claude_code_does(tmp_path):
    # checked 2026-11-25 (install, version 2.1.311): `description - when_to_use`, and the
    # description alone when there is no when_to_use.
    path = tmp_path / "a" / "SKILL.md"
    path.parent.mkdir()
    path.write_text("---\nname: a\ndescription: Does A.\nwhen_to_use: >-\n  Use for\n  A.\n---\n")
    info = read_skill(path.parent)
    assert (info["description"], info["when_to_use"]) == ("Does A.", "Use for A.")
    assert list_text(info) == "Does A. - Use for A."
    path.write_text("---\nname: a\ndescription: Does A.\n---\n")
    assert list_text(read_skill(path.parent)) == "Does A."
    path.write_text("---\nname: a\nwhen_to_use: Use for A.\n---\n")
    assert list_text(read_skill(path.parent)) == "Use for A."
    path.write_text("---\nname: a\nwhen_to_use: ''\ndescription: Does A.\n---\n")
    assert list_text(read_skill(path.parent)) == "Does A."


def test_a_codex_own_skill_is_a_row_of_its_own_that_goes_nowhere(tmp_path):
    home = own_skills_home(tmp_path, ".claude/skills")
    rows = _rows(home)
    own = rows["skill-creator@codex-built-in"]
    assert (own["from"], own["installed"], own["routes"]) == (
        SOURCE_BUILT_IN_CODEX,
        {"codex": "Installed"},
        {},
    )
    assert own["path"] == str(home / ".codex/skills/.system/skill-creator")
    # Claude Code's skill of that name is another skill: Codex has no copy of it yet.
    claude = rows["skill-creator@skills"]
    assert claude["installed"] == {"claude_code": "Installed"}
    assert "codex" in claude["routes"]
    assert "imagegen@skills" not in rows
