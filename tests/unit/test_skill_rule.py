"""The `skill.rule` change: a skill, or a plugin in one project, turned off with Undo (spec 5.5).

Every test runs on a sandbox home in tmp_path, through the preview tray's endpoint, Apply and
Undo, as the page does.
"""

import json
import os
import tomllib
from contextlib import contextmanager

import pytest
from starlette.testclient import TestClient

from kitden.clients.cursor import INSTALLED_PREFIX
from kitden.views.effective import effective_view
from kitden.views.inventory import build_inventory
from kitden.views.words import (
    CHANGE_UNREAD,
    CODEX_NO_NAME_ONLY,
    CODEX_NO_PROJECT,
    CURSOR_NO_SKILL_SWITCH,
    NEW_LOCAL_FILE,
    NO_CLAUDE_FOLDER,
    PLUGIN_NO_NAME_ONLY,
    PROJECT_BUILT_IN,
    PROJECT_SKILL_ALL,
    REPO_RULE,
    REPO_RULE_OUT,
)
from kitden.web.app import create_app
from tests.conftest import write_cursor_state

ORIGIN = "http://127.0.0.1:47800"
POST = {"Origin": ORIGIN, "X-Tool-Request": "1"}
PLUGIN = "lint@tools"
# The user's file, as a person wrote it: four spaces, a key Kitden does not touch.
USER = '{\n    "theme": "dark",\n    "enabledPlugins": {\n        "lint@tools": true\n    }\n}\n'
CODEX = '# my Codex setup\nmodel = "gpt-5"\n\n[mcp_servers.docs]\ncommand = "docs"  # keep\n'


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text if isinstance(text, str) else json.dumps(text, indent=2))


def _skill(folder, name):
    _write(folder / name / "SKILL.md", f"---\nname: {name}\ndescription: {name}\n---\n")


def _home(tmp_path, user=USER, local=None, site=None):
    """A sandbox home: two known projects (app, site), a Claude Code user skill `deploy` and a
    plugin, a Codex skill `lint-fix` and a Cursor skill `polish`."""
    home = tmp_path / "home"
    app, other = home / "work/app", home / "work/site"
    _write(home / ".claude.json", {"projects": {str(app): {}, str(other): {}}})
    _write(home / ".claude/settings.json", user)
    _write(
        home / ".claude/plugins/installed_plugins.json",
        {"plugins": {PLUGIN: [{"installPath": str(home / "nowhere")}]}},
    )
    _skill(home / ".claude/skills", "deploy")
    (app / ".claude").mkdir(parents=True)
    (other / ".claude").mkdir(parents=True)
    if local is not None:
        _write(app / ".claude/settings.local.json", local)
    if site is not None:
        _write(other / ".claude/settings.json", site)
    _write(home / ".codex/config.toml", CODEX)
    _skill(home / ".agents/skills", "lint-fix")
    _skill(home / ".cursor/skills", "polish")
    return home, app, other


@contextmanager
def _page(home):
    def run(command, cwd):
        raise AssertionError(f"no client command runs here: {command}")

    app = create_app(lambda: build_inventory(home), token="tok", port=47800, home=home, run=run)
    with TestClient(app, base_url=ORIGIN, follow_redirects=False) as page:
        page.get("/?token=tok")
        yield page


def _item(page, client, name, kind="skill"):
    query = {"client": client, "kind": kind}
    found = [i for i in page.get("/api/items", params=query).json() if i["name"] == name]
    assert found, (client, name)
    return found[0]["id"]


def _skills(home, client):
    return [i for i in build_inventory(home).items if i.client == client and i.kind == "skill"]


def _project(page, folder):
    return next(p["id"] for p in page.get("/api/projects").json() if p["path"] == str(folder))


def _rule(client, item, scope="all", project=None, off=True, state=None):
    params = {"scope": scope, "off": off, **({"project": project} if project else {})}
    if state:
        params = {**params, "state": state}
    targets = [{"client": client, "item": item}]
    return {
        "id": "r1",
        "kind": "skill.rule",
        "title": "Turn it off",
        "targets": targets,
        "params": params,
    }


def _preview(page, *requests):
    return page.post("/api/batch/preview", json={"requests": list(requests)}, headers=POST)


def _verb(page, change_id, verb):
    answer = page.post(f"/api/changes/{change_id}/{verb}", headers=POST)
    assert answer.status_code == 200, answer.text
    return answer.json()


def _round_trip(page, *requests):
    """Preview, Apply and check the state; returns (the preview's answer, apply, undo)."""
    answer = _preview(page, *requests)
    assert answer.status_code == 200, answer.text
    change = answer.json()
    applied = _verb(page, change["id"], "apply")
    assert applied["state"] == "verified", applied
    return change, applied, lambda: _verb(page, change["id"], "undo")


def test_turn_off_a_claude_code_skill_for_all_projects_and_undo(tmp_path):
    home, _, _ = _home(tmp_path)
    settings = home / ".claude/settings.json"
    with _page(home) as page:
        rule = _rule("claude_code", _item(page, "claude_code", "deploy"))
        change, _, undo = _round_trip(page, rule)
        assert change["target"]["scope"] == "all"
        (row,) = change["rows"]
        assert row["after"] == [{"client": "claude_code", "state": "off", "word": "Off"}]
        data = json.loads(settings.read_text())
        assert data["skillOverrides"] == {"deploy": "off"}
        assert data["theme"] == "dark"
        # The scan reads it back as off.
        (skill,) = [i for i in _skills(home, "claude_code") if i.name == "deploy"]
        assert str(skill.enabled) == "off"
        assert undo()["state"] == "undone"
    assert settings.read_text() == USER


def test_turn_off_in_one_project_writes_the_local_settings_and_undo(tmp_path):
    local = '{\n  "permissions": {\n    "allow": ["Bash(ls)"]\n  }\n}\n'
    home, app, _ = _home(tmp_path, local=local)
    path = app / ".claude/settings.local.json"
    with _page(home) as page:
        rule = _rule(
            "claude_code", _item(page, "claude_code", "deploy"), "project", _project(page, app)
        )
        change, _, undo = _round_trip(page, rule)
        assert change["target"] == {
            "scope": "project",
            "project": str(app),
            "others_unchanged": True,
        }
        assert json.loads(path.read_text())["skillOverrides"] == {"deploy": "off"}
        assert (home / ".claude/settings.json").read_text() == USER
        assert undo()["state"] == "undone"
    assert path.read_text() == local


# Claude Code merges `skillOverrides` key by key, the project's local file winning
# (docs/clients.md), so a one-project rule drops no rule of another file.


def test_one_project_takes_a_rule_beside_the_users_own_rules_and_undo(tmp_path):
    user = '{\n  "skillOverrides": {\n    "deploy": "name-only",\n    "other": "off"\n  }\n}\n'
    home, app, _ = _home(tmp_path, user=user)
    path = app / ".claude/settings.local.json"
    with _page(home) as page:
        rule = _rule(
            "claude_code", _item(page, "claude_code", "deploy"), "project", _project(page, app)
        )
        _, _, undo = _round_trip(page, rule)
        assert json.loads(path.read_text())["skillOverrides"] == {"deploy": "off"}
        assert (home / ".claude/settings.json").read_text() == user
        assert undo()["state"] == "undone"


def test_one_project_takes_a_rule_beside_its_shared_files_rules(tmp_path):
    home, _, other = _home(tmp_path, user={}, site={"skillOverrides": {"tidy": "off"}})
    shared = other / ".claude/settings.json"
    before = shared.read_text()
    with _page(home) as page:
        item = _item(page, "claude_code", "deploy")
        rule = _rule("claude_code", item, "project", _project(page, other), state="name-only")
        _round_trip(page, rule)
    local = json.loads((other / ".claude/settings.local.json").read_text())
    assert local == {"skillOverrides": {"deploy": "name-only"}}
    assert shared.read_text() == before


def test_a_project_with_no_claude_folder_gets_no_new_folder(tmp_path):
    home, _, other = _home(tmp_path, user={}, site={})
    (other / ".claude/settings.json").unlink()
    (other / ".claude").rmdir()
    with _page(home) as page:
        item = _item(page, "claude_code", "deploy")
        answer = _preview(page, _rule("claude_code", item, "project", _project(page, other)))
    assert answer.json() == {"detail": NO_CLAUDE_FOLDER.format(folder="site"), "row": "r1"}


def test_use_the_shared_rule_removes_the_project_key(tmp_path):
    local = '{\n  "skillOverrides": {\n    "deploy": "off",\n    "other": "on"\n  }\n}\n'
    home, app, _ = _home(tmp_path, local=local)
    path = app / ".claude/settings.local.json"
    with _page(home) as page:
        item = _item(page, "claude_code", "deploy")
        rule = _rule("claude_code", item, "project", _project(page, app), off=False)
        change, _, undo = _round_trip(page, rule)
        (row,) = change["rows"]
        assert row["after"] == [
            {"client": "claude_code", "state": "on", "word": "Follows all projects"}
        ]
        assert json.loads(path.read_text())["skillOverrides"] == {"other": "on"}
        assert undo()["state"] == "undone"
    assert path.read_text() == local


def test_turn_off_a_plugin_in_one_project(tmp_path):
    home, app, _ = _home(tmp_path)
    path = app / ".claude/settings.local.json"
    with _page(home) as page:
        plugin = _item(page, "claude_code", PLUGIN, kind="plugin")
        change, _, undo = _round_trip(
            page, _rule("claude_code", plugin, "project", _project(page, app))
        )
        assert change["target"]["scope"] == "project"
        assert json.loads(path.read_text()) == {"enabledPlugins": {PLUGIN: False}}
        # Only this project: the user file still turns it on.
        assert (home / ".claude/settings.json").read_text() == USER
        assert undo()["state"] == "undone"
    assert not path.exists()


def test_a_plugin_rule_in_one_project_names_cursor_that_has_it_there(tmp_path):
    home, app, _ = _home(tmp_path)
    install = {"scope": "user", "installPath": str(home / "nowhere")}
    _write(home / ".claude/plugins/installed_plugins.json", {"plugins": {PLUGIN: [install]}})
    write_cursor_state(home, {f"{INSTALLED_PREFIX}1|{app.as_uri()}": []})
    with _page(home) as page:
        plugin = _item(page, "claude_code", PLUGIN, kind="plugin")
        rule = _rule("claude_code", plugin, "project", _project(page, app))
        (row,) = _preview(page, rule).json()["rows"]
        assert row["after"][1:] == [
            {
                "client": "cursor",
                "state": "off",
                "word": "Off",
                "note": "Cursor loads Claude Code's plugins, so it loses this one too.",
            }
        ]
        # The key taken out: it follows the shared settings in both.
        _write(app / ".claude/settings.local.json", {"enabledPlugins": {PLUGIN: False}})
        page.post("/api/rescan", headers=POST)
        rule = _rule("claude_code", plugin, "project", _project(page, app), off=False)
        (row,) = _preview(page, rule).json()["rows"]
        assert row["after"] == [
            {"client": client, "state": "on", "word": "Follows all projects"}
            for client in ("claude_code", "cursor")
        ]


def _installed(home, *records, others=()):
    """The plugin's install records; `others`: plugins of other ids, installed for the user."""
    path = {"installPath": str(home / "nowhere")}
    plugins = {PLUGIN: [path | r for r in records]}
    plugins |= {name: [path | {"scope": "user"}] for name in others}
    _write(home / ".claude/plugins/installed_plugins.json", {"plugins": plugins})


def _cursor_line(home, folder, off=True):
    """What the preview of a plugin's rule in `folder` says for Cursor (None: no line). After
    Apply, a new scan has Cursor in the state the line names."""
    with _page(home) as page:
        plugin = _item(page, "claude_code", PLUGIN, kind="plugin")
        rule = _rule("claude_code", plugin, "project", _project(page, folder), off=off)
        change, _, _ = _round_trip(page, rule)
    lines = [a for a in change["rows"][0]["after"] if a["client"] == "cursor"]
    if not lines:
        return None
    view = effective_view(build_inventory(home), "cursor", str(folder))
    short = PLUGIN.split("@")[0]
    on = any(i.kind == "plugin" and i.name.split("@")[0] == short for i in view.items)
    assert lines[0]["state"] == ("on" if on else "off")
    return lines[0]["word"]


@pytest.mark.parametrize(("knows", "word"), [(False, None), (True, "Off")])
def test_a_user_plugin_turned_off_names_cursor_only_in_a_folder_cursor_lists(tmp_path, knows, word):
    home, app, _ = _home(tmp_path)
    _installed(home, {"scope": "user"})
    if knows:
        write_cursor_state(home, {f"{INSTALLED_PREFIX}1|{app.as_uri()}": []})
    assert _cursor_line(home, app) == word


@pytest.mark.parametrize("scope", ["project", "local"])
def test_a_folders_own_plugin_turned_off_names_cursor_that_never_opened_it(tmp_path, scope):
    local = {"enabledPlugins": {PLUGIN: True}}
    home, app, _ = _home(tmp_path, user="{}", local=local)
    _installed(home, {"scope": scope, "projectPath": str(tmp_path / "home/work/app")})
    assert _cursor_line(home, app) == "Off"


@pytest.mark.parametrize(
    ("user", "shared", "word"),
    [
        ({}, {}, None),  # Claude Code takes a missing entry as on, Cursor does not
        ({}, {PLUGIN: True}, "Follows all projects"),
        ({PLUGIN: True}, {}, None),  # on for the user, but with no install for the user
        ({}, {PLUGIN: False}, "Follows all projects"),
    ],
)
def test_the_rule_taken_out_names_cursor_on_only_when_it_loads(tmp_path, user, shared, word):
    local = {"enabledPlugins": {PLUGIN: False}}
    home, app, _ = _home(tmp_path, user={"enabledPlugins": user}, local=local)
    _write(app / ".claude/settings.json", {"enabledPlugins": shared})
    _installed(home, {"scope": "local", "projectPath": str(app)})
    assert _cursor_line(home, app, off=False) == word


def test_the_rule_taken_out_leaves_a_users_plugin_on_in_cursor(tmp_path):
    home, app, _ = _home(tmp_path, local={"enabledPlugins": {PLUGIN: False}})
    _installed(home, {"scope": "user"})
    write_cursor_state(home, {f"{INSTALLED_PREFIX}1|{app.as_uri()}": []})
    assert _cursor_line(home, app, off=False) == "Follows all projects"


def test_a_plugin_turned_off_names_the_copy_cursor_keeps(tmp_path):
    user = {"enabledPlugins": {PLUGIN: True, "lint@other": True}}
    home, app, _ = _home(tmp_path, user=user)
    _installed(home, {"scope": "user"}, others=["lint@other"])
    write_cursor_state(home, {f"{INSTALLED_PREFIX}1|{app.as_uri()}": []})
    assert _cursor_line(home, app) == "Loads once"


def test_a_plugin_rule_in_the_repository_roots_file_does_not_name_cursor(tmp_path):
    # Cursor reads the open folder's own files, not its repository root's.
    home, _, _ = _home(tmp_path)
    repo, web = _in_repository(home)
    _installed(home, {"scope": "user"})
    write_cursor_state(home, {f"{INSTALLED_PREFIX}1|{web.as_uri()}": []})
    assert _cursor_line(home, web) is None
    assert (repo / ".claude/settings.local.json").exists()


def test_turn_off_a_codex_skill_adds_skills_config_and_undo(tmp_path):
    home, app, _ = _home(tmp_path)
    config = home / ".codex/config.toml"
    with _page(home) as page:
        item = _item(page, "codex", "lint-fix")
        refused = _preview(page, _rule("codex", item, "project", _project(page, app)))
        assert refused.json() == {"detail": CODEX_NO_PROJECT, "row": "r1"}
        change, _, undo = _round_trip(page, _rule("codex", item))
        assert change["rows"][0]["after"] == [{"client": "codex", "state": "off", "word": "Off"}]
        text = config.read_text()
        assert text.startswith(CODEX)  # comments and order stay
        skill = os.path.realpath(home / ".agents/skills/lint-fix/SKILL.md")
        assert tomllib.loads(text)["skills"]["config"] == [{"path": skill, "enabled": False}]
        (read,) = [i for i in _skills(home, "codex") if i.name == "lint-fix"]
        assert str(read.enabled) == "off"
        assert undo()["state"] == "undone"
    assert config.read_text() == CODEX


def test_cursor_is_refused_with_its_reason(tmp_path):
    home, _, _ = _home(tmp_path)
    with _page(home) as page:
        answer = _preview(page, _rule("cursor", _item(page, "cursor", "polish")))
    assert answer.status_code == 422
    assert answer.json() == {"detail": CURSOR_NO_SKILL_SWITCH, "row": "r1"}
    assert CURSOR_NO_SKILL_SWITCH == "Cursor has no switch to turn off one skill."


def test_an_all_projects_change_names_a_project_that_keeps_its_own_rule(tmp_path):
    # app's local file keeps deploy on; site's rules for other skills say nothing about deploy.
    local = {"skillOverrides": {"deploy": "on"}}
    home, _, _ = _home(tmp_path, local=local, site={"skillOverrides": {"tidy": "off"}})
    with _page(home) as page:
        answer = _preview(page, _rule("claude_code", _item(page, "claude_code", "deploy")))
    assert answer.status_code == 200, answer.text
    (after,) = answer.json()["rows"][0]["after"]
    assert after["word"] == "Off"
    assert after["note"] == "It stays on in app, which has its own rule."


def _row(row_id, rule):
    return {**rule, "id": row_id}


def test_two_codex_skills_turn_off_in_one_tray_and_undo(tmp_path):
    home, _, _ = _home(tmp_path)
    _skill(home / ".agents/skills", "tidy")
    # A table Codex has already, with comments of its own: it stays as it is.
    config = home / ".codex/config.toml"
    before = CODEX + '\n[[skills.config]]\npath = "/elsewhere/SKILL.md"  # mine\nenabled = false\n'
    config.write_text(before)
    with _page(home) as page:
        rows = [
            _row("a", _rule("codex", _item(page, "codex", "lint-fix"))),
            _row("b", _rule("codex", _item(page, "codex", "tidy"))),
        ]
        change, _, undo = _round_trip(page, *rows)
        assert len(change["steps"]) == 2
        text = config.read_text()
        assert text.startswith(before)
        paths = [r["path"] for r in tomllib.loads(text)["skills"]["config"]]
        assert paths[0] == "/elsewhere/SKILL.md" and len(paths) == 3
        off = {i.name for i in _skills(home, "codex") if str(i.enabled) == "off"}
        assert off == {"lint-fix", "tidy"}
        assert undo()["state"] == "undone"
    assert config.read_text() == before


def test_several_claude_code_skills_turn_off_in_one_tray_and_one_undo(tmp_path):
    home, app, _ = _home(tmp_path)
    _skill(home / ".claude/skills", "tidy")
    _skill(home / ".claude/skills", "review")
    _skill(app / ".claude/skills", "ship")
    user = home / ".claude/settings.json"
    local = app / ".claude/settings.local.json"
    with _page(home) as page:
        item = {
            name: _item(page, "claude_code", name) for name in ("deploy", "tidy", "review", "ship")
        }
        rows = [
            _row("a", _rule("claude_code", item["deploy"])),
            _row("b", _rule("claude_code", item["tidy"])),
            _row("c", _rule("claude_code", item["review"])),
            _row("d", _rule("claude_code", item["ship"], "project", _project(page, app))),
        ]
        change, _, undo = _round_trip(page, *rows)
        assert len(change["steps"]) == 4
        overrides = json.loads(user.read_text())["skillOverrides"]
        assert overrides == {"deploy": "off", "tidy": "off", "review": "off"}
        assert json.loads(local.read_text())["skillOverrides"] == {"ship": "off"}
        assert undo()["state"] == "undone"
    assert user.read_text() == USER
    assert not local.exists()


def test_an_existing_codex_entry_is_turned_off_where_it_is(tmp_path):
    home, _, _ = _home(tmp_path)
    skill = os.path.realpath(home / ".agents/skills/lint-fix/SKILL.md")
    config = home / ".codex/config.toml"
    before = f'{CODEX}\n[[skills.config]]\npath = "{skill}"  # mine\nenabled = true  # on for now\n'
    config.write_text(before)
    with _page(home) as page:
        _, _, undo = _round_trip(page, _rule("codex", _item(page, "codex", "lint-fix")))
        assert config.read_text() == before.replace("enabled = true", "enabled = false")
        assert undo()["state"] == "undone"
    assert config.read_text() == before


def test_a_codex_file_kitden_cannot_read_is_named(tmp_path):
    home, _, _ = _home(tmp_path)
    with _page(home) as page:
        item = _item(page, "codex", "lint-fix")
        (home / ".codex/config.toml").write_bytes(b"\xff\xfe not text")
        answer = _preview(page, _rule("codex", item))
    assert answer.status_code == 422
    assert answer.json() == {"detail": CHANGE_UNREAD.format("config.toml"), "row": "r1"}


def test_a_tray_writes_skill_rules_in_the_user_and_a_project_file_in_any_order(tmp_path):
    home, app, _ = _home(tmp_path)
    user, local = home / ".claude/settings.json", app / ".claude/settings.local.json"
    with _page(home) as page:
        item = _item(page, "claude_code", "deploy")
        everywhere = _row("a", _rule("claude_code", item))
        here = _row(
            "b", _rule("claude_code", item, "project", _project(page, app), state="name-only")
        )
        for first, then in ((everywhere, here), (here, everywhere)):
            answer = page.post("/api/batch/check", json={"requests": [first, then]}, headers=POST)
            assert answer.json()["ok"] is True
            _, _, undo = _round_trip(page, first, then)
            assert json.loads(user.read_text())["skillOverrides"] == {"deploy": "off"}
            assert json.loads(local.read_text())["skillOverrides"] == {"deploy": "name-only"}
            assert undo()["state"] == "undone"
            assert user.read_text() == USER


def test_a_project_only_skill_is_never_turned_off_in_the_users_file(tmp_path):
    home, app, _ = _home(tmp_path)
    _skill(app / ".claude/skills", "app-notes")
    with _page(home) as page:
        item = _item(page, "claude_code", "app-notes")
        answer = _preview(page, _rule("claude_code", item))
        assert answer.json() == {"detail": PROJECT_SKILL_ALL, "row": "r1"}
        assert (
            PROJECT_SKILL_ALL == "This skill is only in one project; turn it off in that project."
        )
        # In its project, the rule goes to the project's local settings.
        _round_trip(page, _rule("claude_code", item, "project", _project(page, app)))
    assert json.loads((app / ".claude/settings.local.json").read_text()) == {
        "skillOverrides": {"app-notes": "off"}
    }
    assert (home / ".claude/settings.json").read_text() == USER


def test_codex_skills_written_as_an_inline_list_are_refused_when_the_row_is_added(tmp_path):
    home, _, _ = _home(tmp_path)
    config = home / ".codex/config.toml"
    skill = os.path.realpath(home / ".agents/skills/other/SKILL.md")
    inline = [
        f'skills = {{ config = [ {{ path = "{skill}", enabled = true }} ] }}\n',
        f'[skills]\nconfig = [ {{ path = "{skill}", enabled = true }} ]\n',
    ]
    for text in inline:
        config.write_text(CODEX.split("[mcp_servers")[0] + text)
        before = config.read_text()
        with _page(home) as page:
            answer = _preview(page, _rule("codex", _item(page, "codex", "lint-fix")))
        assert answer.status_code == 422, text
        assert answer.json() == {
            "detail": "Codex's skills settings are not a list of tables; Kitden leaves them.",
            "row": "r1",
        }
        assert config.read_text() == before


def test_a_rule_that_makes_the_local_settings_file_says_so_once(tmp_path):
    home, app, _ = _home(tmp_path)
    with _page(home) as page:
        project = _project(page, app)
        skill = _rule("claude_code", _item(page, "claude_code", "deploy"), "project", project)
        answer = _preview(page, skill)
        (after,) = answer.json()["rows"][0]["after"]
        assert after["note"] == NEW_LOCAL_FILE.format(folder="app")
        assert NEW_LOCAL_FILE == (
            "Kitden creates .claude/settings.local.json in {folder}. If git lists it, add it to "
            ".gitignore."
        )
        # The file is there already: nothing to say.
        _write(app / ".claude/settings.local.json", {})
        (after,) = _preview(page, skill).json()["rows"][0]["after"]
        assert "note" not in after


def test_use_the_shared_rule_removes_a_plugins_project_key_and_undo_puts_it_back(tmp_path):
    local = '{\n  "enabledPlugins": {\n    "lint@tools": false\n  },\n  "theme": "light"\n}\n'
    home, app, _ = _home(tmp_path, local=local)
    path = app / ".claude/settings.local.json"
    with _page(home) as page:
        plugin = _item(page, "claude_code", PLUGIN, kind="plugin")
        rule = _rule("claude_code", plugin, "project", _project(page, app), off=False)
        change, _, undo = _round_trip(page, rule)
        (row,) = change["rows"]
        assert row["after"] == [
            {"client": "claude_code", "state": "on", "word": "Follows all projects"}
        ]
        assert json.loads(path.read_text()) == {"enabledPlugins": {}, "theme": "light"}
        assert undo()["state"] == "undone"
    assert path.read_text() == local


def _in_repository(home):
    """`work/repo` is a git repository, and the known project `site` moves into it as `web`."""
    repo, web = home / "work/repo", home / "work/repo/web"
    (repo / ".git").mkdir(parents=True)
    (repo / ".claude").mkdir()
    (web / ".claude").mkdir(parents=True)
    _write(home / ".claude.json", {"projects": {str(web): {}}})
    return repo, web


def test_a_rule_for_a_project_in_a_repository_subfolder_goes_to_the_roots_local_file(tmp_path):
    # checked 2026-10-27 (code.claude.com/docs/en/settings): Claude Code reads the root's
    # .claude/settings.local.json first when started in a subfolder of a git repository.
    home, _, _ = _home(tmp_path)
    repo, web = _in_repository(home)
    root = repo / ".claude/settings.local.json"
    with _page(home) as page:
        item = _item(page, "claude_code", "deploy")
        rule = _rule("claude_code", item, "project", _project(page, web))
        change, _, undo = _round_trip(page, rule)
        (after,) = change["rows"][0]["after"]
        assert after["note"] == (
            f"{NEW_LOCAL_FILE.format(folder='repo')} {REPO_RULE.format(folder='repo')}"
        )
        assert REPO_RULE == (
            "Claude Code keeps this rule in {folder}'s local settings, so it holds in all of "
            "{folder}."
        )
        assert json.loads(root.read_text()) == {"skillOverrides": {"deploy": "off"}}
        assert not (web / ".claude/settings.local.json").exists()
        assert undo()["state"] == "undone"
    assert not root.exists()


def test_use_the_shared_rule_takes_the_key_from_both_local_files_and_undo_puts_them_back(
    tmp_path,
):
    # A file an earlier Claude Code left in the starting folder is still read (docs, same day).
    home, _, _ = _home(tmp_path)
    repo, web = _in_repository(home)
    root, own = repo / ".claude/settings.local.json", web / ".claude/settings.local.json"
    root_text = '{\n    "skillOverrides": {\n        "deploy": "off"\n    }\n}\n'
    own_text = '{"skillOverrides": {"deploy": "on", "tidy": "off"}}\n'
    root.write_text(root_text)
    own.write_text(own_text)
    with _page(home) as page:
        item = _item(page, "claude_code", "deploy")
        rule = _rule("claude_code", item, "project", _project(page, web), off=False)
        change, _, undo = _round_trip(page, rule)
        assert [s["path"] for s in change["steps"]] == [str(own), str(root)]
        # One client, one word.
        assert change["rows"][0]["after"] == [
            {
                "client": "claude_code",
                "state": "on",
                "word": "Follows all projects",
                "note": REPO_RULE_OUT.format(folder="repo"),
            }
        ]
        assert REPO_RULE_OUT == (
            "Claude Code takes this rule out of {folder}'s local settings, so it changes all of "
            "{folder}."
        )
        assert json.loads(root.read_text())["skillOverrides"] == {}
        assert json.loads(own.read_text())["skillOverrides"] == {"tidy": "off"}
        assert undo()["state"] == "undone"
    assert (root.read_text(), own.read_text()) == (root_text, own_text)


def test_turn_off_this_copy_in_codex_for_a_skill_in_one_project(tmp_path):
    home, app, _ = _home(tmp_path)
    config = home / ".codex/config.toml"
    config.write_text(f'{CODEX}\n[projects."{app}"]\ntrust_level = "trusted"\n')
    before = config.read_text()
    _skill(app / ".agents/skills", "app-style")
    with _page(home) as page:
        item = _item(page, "codex", "app-style")
        _change, _, undo = _round_trip(page, _rule("codex", item))
        skill = os.path.realpath(app / ".agents/skills/app-style/SKILL.md")
        assert tomllib.loads(config.read_text())["skills"]["config"] == [
            {"path": skill, "enabled": False}
        ]
        # The scan reads that copy back as off.
        (read,) = [i for i in _skills(home, "codex") if i.name == "app-style"]
        assert str(read.enabled) == "off"
        assert undo()["state"] == "undone"
    assert config.read_text() == before


def test_a_rule_at_the_root_goes_beside_the_projects_own_local_file(tmp_path):
    # Before v2.1.211 the /skills menu wrote the starting folder's local file; Claude Code still
    # reads it beside the root's and merges the two, the root's winning (docs/clients.md).
    home, _, _ = _home(tmp_path)
    repo, web = _in_repository(home)
    own = web / ".claude/settings.local.json"
    _write(own, {"skillOverrides": {"tidy": "off"}})
    before = own.read_text()
    with _page(home) as page:
        item = _item(page, "claude_code", "deploy")
        _round_trip(page, _rule("claude_code", item, "project", _project(page, web)))
    root = json.loads((repo / ".claude/settings.local.json").read_text())
    assert root == {"skillOverrides": {"deploy": "off"}}
    assert own.read_text() == before


def test_a_root_with_no_claude_folder_takes_the_rule_in_the_projects_own_file(tmp_path):
    home, _, _ = _home(tmp_path)
    repo, web = _in_repository(home)
    (repo / ".claude").rmdir()
    own = web / ".claude/settings.local.json"
    with _page(home) as page:
        item = _item(page, "claude_code", "deploy")
        change, _, undo = _round_trip(
            page, _rule("claude_code", item, "project", _project(page, web))
        )
        (after,) = change["rows"][0]["after"]
        assert after["note"] == NEW_LOCAL_FILE.format(folder="web")
        assert json.loads(own.read_text()) == {"skillOverrides": {"deploy": "off"}}
        assert undo()["state"] == "undone"
    assert not own.exists() and not (repo / ".claude").exists()


def test_the_engine_refuses_a_rule_file_outside_its_writable_roots(tmp_path):
    # The same project the Library map calls "outside": the root's file is refused at preview.
    home, _, _ = _home(tmp_path)
    repo = tmp_path / "srv/repo"
    api = repo / "api"
    (repo / ".git").mkdir(parents=True)
    (repo / ".claude").mkdir()
    (api / ".claude").mkdir(parents=True)
    _write(home / ".claude.json", {"projects": {str(api): {}}})
    with _page(home) as page:
        item = _item(page, "claude_code", "deploy")
        answer = _preview(page, _rule("claude_code", item, "project", _project(page, api)))
        assert answer.status_code == 422
        assert (
            answer.json()["detail"]
            == "Kitden writes only in your home folder and your known projects."
        )
        assert page.get("/api/library-map").json()["skill_rules"]["outside"] == {
            _project(page, api): "repo"
        }
    assert not (repo / ".claude/settings.local.json").exists()


def test_name_only_writes_skill_overrides_and_undo_restores(tmp_path):
    home, _, _ = _home(tmp_path)
    settings = home / ".claude/settings.json"
    with _page(home) as page:
        rule = _rule("claude_code", _item(page, "claude_code", "deploy"), state="name-only")
        change, _, undo = _round_trip(page, rule)
        (row,) = change["rows"]
        assert row["after"] == [
            {"client": "claude_code", "state": "name-only", "word": "Name only"}
        ]
        data = json.loads(settings.read_text())
        assert data["skillOverrides"] == {"deploy": "name-only"}
        assert data["theme"] == "dark"
        assert undo()["state"] == "undone"
    assert settings.read_text() == USER


def test_name_only_in_one_project_and_the_state_beats_off(tmp_path):
    home, app, _ = _home(tmp_path)
    path = app / ".claude/settings.local.json"
    with _page(home) as page:
        item = _item(page, "claude_code", "deploy")
        # `state` wins over the old `off` flag.
        project = _project(page, app)
        rule = _rule("claude_code", item, "project", project, off=True, state="name-only")
        _, _, undo = _round_trip(page, rule)
        assert json.loads(path.read_text()) == {"skillOverrides": {"deploy": "name-only"}}
        assert undo()["state"] == "undone"
    assert not path.exists()


def test_state_on_takes_the_project_key_out_and_all_projects_refuses_it(tmp_path):
    local = '{\n  "skillOverrides": {\n    "deploy": "name-only"\n  }\n}\n'
    home, app, _ = _home(tmp_path, local=local)
    path = app / ".claude/settings.local.json"
    with _page(home) as page:
        item = _item(page, "claude_code", "deploy")
        _round_trip(page, _rule("claude_code", item, "project", _project(page, app), state="on"))
        assert json.loads(path.read_text()) == {"skillOverrides": {}}
        answer = _preview(page, _rule("claude_code", item, state="on"))
        assert answer.json()["detail"] == "Pick a project to use the shared rule there."
        answer = _preview(page, _rule("claude_code", item, state="loud"))
        assert answer.json()["detail"] == "Choose On, Name only or Off."


def test_on_for_all_projects_takes_the_users_key_out_and_undo_puts_it_back(tmp_path):
    user = '{\n  "skillOverrides": {\n    "deploy": "name-only"\n  }\n}\n'
    home, _, _ = _home(tmp_path, user=user)
    settings = home / ".claude/settings.json"
    with _page(home) as page:
        rule = _rule("claude_code", _item(page, "claude_code", "deploy"), state="on")
        change, _, undo = _round_trip(page, rule)
        assert change["rows"][0]["after"] == [
            {"client": "claude_code", "state": "on", "word": "On"}
        ]
        assert json.loads(settings.read_text()) == {"skillOverrides": {}}
        assert undo()["state"] == "undone"
    assert settings.read_text() == user


def test_on_for_all_projects_with_no_key_in_the_users_file_is_refused(tmp_path):
    home, _, _ = _home(tmp_path)
    with _page(home) as page:
        answer = _preview(
            page, _rule("claude_code", _item(page, "claude_code", "deploy"), state="on")
        )
        assert answer.json()["detail"] == "Pick a project to use the shared rule there."
        # Codex turns a skill on again only where its own entry turned it off.
        answer = _preview(page, _rule("codex", _item(page, "codex", "lint-fix"), state="on"))
        assert answer.json()["detail"] == "lint-fix is on already."


def test_codex_refuses_name_only(tmp_path):
    home, _, _ = _home(tmp_path)
    config = home / ".codex/config.toml"
    with _page(home) as page:
        rule = _rule("codex", _item(page, "codex", "lint-fix"), state="name-only")
        answer = _preview(page, rule)
        assert answer.json() == {"detail": CODEX_NO_NAME_ONLY, "row": "r1"}
        assert CODEX_NO_NAME_ONLY == "Codex has no Name only setting."
        # Cursor and a plugin keep their own refusals.
        polish = _rule("cursor", _item(page, "cursor", "polish"), state="name-only")
        assert _preview(page, polish).json()["detail"] == CURSOR_NO_SKILL_SWITCH
    assert config.read_text() == CODEX


def test_a_plugin_has_no_name_only(tmp_path):
    home, app, _ = _home(tmp_path)
    with _page(home) as page:
        plugin = _item(page, "claude_code", PLUGIN, kind="plugin")
        rule = _rule("claude_code", plugin, "project", _project(page, app), state="name-only")
        assert _preview(page, rule).json()["detail"] == PLUGIN_NO_NAME_ONLY


def test_after_words_say_name_only(tmp_path):
    home, app, _ = _home(tmp_path, local='{"skillOverrides": {"deploy": "name-only"}}')
    with _page(home) as page:
        item = _item(page, "claude_code", "deploy")
        change = _preview(page, _rule("claude_code", item, state="name-only")).json()
        assert change["rows"][0]["after"][0]["word"] == "Name only"
        # Taking a project's rule out: the shared file says Name only there, so it follows that.
        (home / ".claude/settings.json").write_text('{"skillOverrides": {"deploy": "name-only"}}')
        rule = _rule("claude_code", item, "project", _project(page, app), state="on")
        (row,) = _preview(page, rule).json()["rows"]
        assert row["after"] == [
            {"client": "claude_code", "state": "name-only", "word": "Follows all projects"}
        ]


def test_an_odd_shared_value_does_not_break_the_review(tmp_path):
    home, app, _ = _home(tmp_path, user={"skillOverrides": {"deploy": ["x"]}})
    local = '{"skillOverrides": {"deploy": "off"}}'
    _write(app / ".claude/settings.local.json", local)
    with _page(home) as page:
        item = _item(page, "claude_code", "deploy")
        for value in (["x"], {}):
            _write(home / ".claude/settings.json", {"skillOverrides": {"deploy": value}})
            rule = _rule("claude_code", item, "project", _project(page, app), state="on")
            (row,) = _preview(page, rule).json()["rows"]
            assert row["after"][0]["state"] == "on"


# Skills built into Claude Code: no file and no item, so the target is a name.


def _built_in(name, state):
    rule = _rule("claude_code", None, state=state)
    return {**rule, "targets": [{"client": "claude_code", "built_in": name}]}


def test_a_built_in_skill_is_turned_off_by_name_and_undo_restores(tmp_path):
    home, _, _ = _home(tmp_path)
    settings = home / ".claude/settings.json"
    with _page(home) as page:
        change, _, undo = _round_trip(page, _built_in("dataviz", "off"))
        (row,) = change["rows"]
        assert row["after"] == [{"client": "claude_code", "state": "off", "word": "Off"}]
        assert change["target"]["scope"] == "all"
        assert json.loads(settings.read_text())["skillOverrides"] == {"dataviz": "off"}
        assert undo()["state"] == "undone"
    assert settings.read_text() == USER


def test_a_built_in_skill_goes_back_on_by_taking_its_key_out(tmp_path):
    user = '{\n  "skillOverrides": {\n    "dataviz": "off"\n  }\n}\n'
    home, _, _ = _home(tmp_path, user=user)
    with _page(home) as page:
        _round_trip(page, _built_in("dataviz", "on"))
    assert json.loads((home / ".claude/settings.json").read_text()) == {"skillOverrides": {}}


def test_a_built_in_rule_takes_only_a_known_name_for_all_projects_in_claude_code(tmp_path):
    home, app, _ = _home(tmp_path)
    with _page(home) as page:
        # `schedule` is built in, but nobody checked that a rule reaches it; `deploy` is a file.
        for name in ("schedule", "deploy", "no-such-skill", ["dataviz"], {}, None):
            answer = _preview(page, _built_in(name, "off"))
            assert answer.json()["detail"] == "Choose a known skill."
        rule = _built_in("dataviz", "off")
        rule["params"] |= {"scope": "project", "project": _project(page, app)}
        assert _preview(page, rule).json()["detail"] == PROJECT_BUILT_IN
        rule = _built_in("dataviz", "off")
        rule["targets"] = [{"client": "codex", "built_in": "dataviz"}]
        assert _preview(page, rule).json()["detail"] == "Choose a known skill."
    assert (home / ".claude/settings.json").read_text() == USER
