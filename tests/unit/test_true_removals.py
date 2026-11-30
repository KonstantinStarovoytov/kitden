"""A removal's preview says who is left without the item, in which project; Keep this one… asks
the same question (views/effective.py `left_without`). Undo puts every file back."""

import hashlib
import json
import os
from pathlib import Path

import pytest

from kitden.model import CLIENT_WORDS, Enabled, ItemKind
from kitden.views.effective import effective_view
from kitden.views.inventory import build_inventory, default_adapters
from kitden.views.library_map import library_map
from tests.unit.test_api_skill_install import POST, _client


def _skill(home: Path, folder: str, name: str) -> Path:
    path = home / folder / name / "SKILL.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\nname: {name}\ndescription: The {name} skill.\n---\nBody.\n")
    return path.parent


def _add_project(home: Path, folder: str, settings: dict) -> Path:
    project = home / folder
    (project / ".claude").mkdir(parents=True, exist_ok=True)
    (project / ".claude/settings.json").write_text(json.dumps(settings))
    state = json.loads((home / ".claude.json").read_text())
    state["projects"][str(project)] = {}
    (home / ".claude.json").write_text(json.dumps(state))
    return project


def _snapshot(home: Path) -> dict[str, str]:
    """Every file and link in the home but Kitden's own data, by its bytes."""
    out = {}
    for root, dirs, files in os.walk(home):
        if "kitden" in Path(root).parts:
            continue
        for name in dirs + files:
            path = os.path.join(root, name)
            if os.path.islink(path):
                out[path] = "link:" + os.readlink(path)
            elif os.path.isfile(path):
                out[path] = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    return out


def _lost(home: Path, kind: ItemKind, name: str) -> set[tuple[str, str]]:
    """(client, project folder or "-") where a fresh scan finds no copy that is on."""
    inventory = build_inventory(home)
    out = set()
    for client in ("claude_code", "codex", "cursor"):
        for place in [None, *(p.path for p in inventory.projects)]:
            items = effective_view(inventory, client, place).items
            if not any(
                i.kind is kind and i.name == name and i.enabled is Enabled.ON for i in items
            ):
                out.add((client, Path(place).name if place else "-"))
    return out


@pytest.fixture
def page(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    yield c
    c.__exit__(None, None, None)


def _item(page, client, kind, name, where=None):
    items = page.get(f"/api/items?client={client}&kind={kind}").json()
    return next(
        i
        for i in items
        if i["name"] == name and (where is None or i["source"]["path"] == f"{where}/SKILL.md")
    )


def _preview(page, action, item_id):
    body = {"action": action, "targets": [{"item": item_id}], "params": {}}
    return page.post("/api/changes/preview", json=body, headers=POST).json()


def test_remove_names_the_projects_a_plugin_turns_off(page):
    """The tester's case: a user copy of brainstorming beside the superpowers plugin's, and two
    projects that turn the plugin off. Removing the user copy leaves Claude Code without it in
    those two projects: the preview says so, and after Apply a fresh scan agrees."""
    home = page.home
    folder = _skill(home, ".claude/skills", "brainstorming")
    _add_project(
        home, "work/atlas", {"enabledPlugins": {"superpowers@claude-plugins-official": False}}
    )
    page.post("/api/rescan", headers=POST)
    before = _snapshot(home)
    lost_before = _lost(home, ItemKind.SKILL, "brainstorming")

    item = _item(page, "claude_code", "skill", "brainstorming", str(folder))
    change = _preview(page, "skill.remove", item["id"])
    claude = next(e for e in change["after"] if e["client"] == "claude_code")
    assert claude == {
        "client": "claude_code",
        "state": "off",
        "word": "None in atlas and website",
        "note": (
            "Claude Code still loads another copy of brainstorming, but none in atlas and website."
        ),
    }
    assert "claude_code" not in change["steps"][0]["keeps"]
    assert all(e["word"] != "Loads once" or e["client"] != "claude_code" for e in change["after"])

    applied = page.post(f"/api/changes/{change['id']}/apply", headers=POST).json()
    assert applied["state"] == "verified", applied.get("error")
    lost = _lost(home, ItemKind.SKILL, "brainstorming") - lost_before
    assert {x for x in lost if x[0] == "claude_code"} == {
        ("claude_code", "atlas"),
        ("claude_code", "website"),
    }
    # Cursor had no other copy here: the preview said Removed, and it has none anywhere.
    assert {"client": "cursor", "state": "off", "word": "Removed"} in change["after"]
    assert ("cursor", "-") in lost

    undone = page.post(f"/api/changes/{change['id']}/undo", headers=POST).json()
    assert undone["state"] == "undone", undone.get("error")
    assert _snapshot(home) == before


def test_keep_asks_the_same_question_and_is_not_offered(page):
    """The same skill seen from Keep this one…: removing the user copy would leave Claude Code
    without it in website, so there is no Keep on the plugin's copy."""
    home = page.home
    _skill(home, ".claude/skills", "brainstorming")
    adapters = {a.id: a for a in default_adapters(home)}
    answer = library_map(build_inventory(home), adapters, None)
    items = [i for g in answer["groups"] for i in g["items"] if i["name"] == "brainstorming"]
    copies = [
        c for i in items for c in (i.get("copies") or {}).get("claude_code", {"list": []})["list"]
    ]
    assert copies and all(c["keep"] is None for c in copies)


def test_a_plugin_installed_twice_names_the_project_that_turns_the_other_off(page):
    """The plugin form: superpowers from two marketplaces, website turns one off. Removing the
    other leaves Claude Code without superpowers in website."""
    home = page.home
    installed = home / ".claude/plugins/installed_plugins.json"
    data = json.loads(installed.read_text())
    first = data["plugins"]["superpowers@claude-plugins-official"][0]
    data["plugins"]["superpowers@mirror"] = [dict(first)]
    installed.write_text(json.dumps(data))
    settings = home / ".claude/settings.json"
    user = json.loads(settings.read_text())
    user["enabledPlugins"]["superpowers@mirror"] = True
    settings.write_text(json.dumps(user))
    page.post("/api/rescan", headers=POST)

    item = _item(page, "claude_code", "plugin", "superpowers@mirror")
    change = _preview(page, "plugin.remove", item["id"])
    claude = next(e for e in change["after"] if e["client"] == "claude_code")
    assert claude == {
        "client": "claude_code",
        "state": "off",
        "word": "None in website",
        "note": "Claude Code still loads another copy of superpowers, but none in website.",
    }


def test_keep_is_not_offered_when_a_settings_file_sets_the_file_for_any_client(page):
    """duo in Claude Code's and Cursor's folders. Cursor reads both; Claude Code's copy is set
    by a settings file (Off, Name only, a project's file, a local file): no Keep for Cursor."""
    home = page.home
    for folder in (".cursor/skills", ".claude/skills"):
        for name in ("plain", "offu", "nameonly", "projoff", "locoff"):
            _skill(home, folder, name)
    settings = home / ".claude/settings.json"
    user = json.loads(settings.read_text())
    user["skillOverrides"] = {"offu": "off", "nameonly": "name-only"}
    settings.write_text(json.dumps(user))
    _add_project(home, "work/atlas", {"skillOverrides": {"projoff": "off"}})
    local = home / "work/website/.claude/settings.local.json"
    local.write_text(json.dumps({"skillOverrides": {"locoff": "off"}}))
    adapters = {a.id: a for a in default_adapters(home)}
    answer = library_map(build_inventory(home), adapters, None)
    keeps = {}
    for item in (i for g in answer["groups"] for i in g["items"]):
        rows = ((item.get("copies") or {}).get("cursor") or {}).get("list") or []
        if rows and item["name"] in ("plain", "offu", "nameonly", "projoff", "locoff"):
            keeps[item["name"]] = any(row["keep"] for row in rows)
    assert keeps == {
        "plain": True,
        "offu": False,
        "nameonly": False,
        "projoff": False,
        "locoff": False,
    }


def test_keep_is_not_offered_when_any_codex_skills_config_names_a_copy(page):
    """Round 5, N4: a copy in ~/.agents/skills and one in ~/.codex/skills; Codex loads both.
    Whether Codex reads a project's own `[[skills.config]]` is not checked (docs/clients.md), so
    an entry that names either copy, in any config.toml Kitden reads, takes Keep away: in a
    trusted project's file, in an untrusted one's, and one that says `enabled = true` in the
    user's file. The Details still list both copies."""
    home = page.home
    names = ("cxplain", "cxproj", "cxwild", "cxon", "cxdir")
    paths = {n: _skill(home, ".agents/skills", n) for n in names}
    for name in names:
        _skill(home, ".codex/skills", name)
    api = home / "work/api/.codex/config.toml"
    api.parent.mkdir(parents=True, exist_ok=True)
    entry = '[[skills.config]]\npath = "{}/SKILL.md"\nenabled = {}\n'
    api.write_text(entry.format(paths["cxproj"], "false"))
    wild = home / "work/untrusted/.codex/config.toml"
    wild.parent.mkdir(parents=True, exist_ok=True)
    wild.write_text(entry.format(home / ".codex/skills/cxwild", "false"))
    user = home / ".codex/config.toml"
    user.write_text(user.read_text() + "\n" + entry.format(paths["cxon"], "true"))
    # An entry whose path is the skill's folder, not its SKILL.md, names the copy too.
    folder = '[[skills.config]]\npath = "{}"\nenabled = false\n'.format(paths["cxdir"])
    user.write_text(user.read_text() + "\n" + folder)
    adapters = {a.id: a for a in default_adapters(home)}
    answer = library_map(build_inventory(home), adapters, None)
    keeps = {}
    for item in (i for g in answer["groups"] for i in g["items"]):
        rows = ((item.get("copies") or {}).get("codex") or {}).get("list") or []
        if item["name"] in names:
            assert len(rows) == 2, item["name"]
            keeps[item["name"]] = any(row["keep"] for row in rows)
    assert keeps == {
        "cxplain": True,
        "cxproj": False,
        "cxwild": False,
        "cxon": False,
        "cxdir": False,
    }


def test_keep_is_not_offered_when_the_folder_to_remove_holds_another_skill(page):
    """inner in Claude Code's and Cursor's folders; Cursor's folder holds innerkid, which
    Kitden's Cursor scan does not list. Keeping Claude Code's copy would remove innerkid too:
    no Keep there. Removing Cursor's copy names innerkid."""
    home = page.home
    _skill(home, ".claude/skills", "inner")
    outer = _skill(home, ".cursor/skills", "inner")
    _skill(home, ".cursor/skills/inner", "innerkid")
    page.post("/api/rescan", headers=POST)
    adapters = {a.id: a for a in default_adapters(home)}
    answer = library_map(build_inventory(home), adapters, None)
    item = next(i for g in answer["groups"] for i in g["items"] if i["name"] == "inner")
    rows = {row["where"]: row for row in item["copies"]["cursor"]["list"]}
    assert rows["~/.claude/skills"]["keep"] is None

    before = _snapshot(home)
    change = _preview(
        page, "skill.remove", _item(page, "cursor", "skill", "inner", str(outer))["id"]
    )
    notes = [e.get("note") for e in change["after"]]
    assert "This also removes innerkid, which is inside this folder." in " ".join(
        filter(None, notes)
    )
    applied = page.post(f"/api/changes/{change['id']}/apply", headers=POST).json()
    assert applied["state"] == "verified", applied.get("error")
    undone = page.post(f"/api/changes/{change['id']}/undo", headers=POST).json()
    assert undone["state"] == "undone", undone.get("error")
    assert _snapshot(home) == before


def test_keep_still_applies_and_undoes_in_the_plain_case(page):
    """Keep this one… where nothing rides on the folder: Apply, every client keeps the skill in
    every project, Undo puts the files back byte for byte."""
    home = page.home
    for folder in (".cursor/skills", ".claude/skills"):
        _skill(home, folder, "plain")
    page.post("/api/rescan", headers=POST)
    adapters = {a.id: a for a in default_adapters(home)}
    answer = library_map(build_inventory(home), adapters, None)
    item = next(i for g in answer["groups"] for i in g["items"] if i["name"] == "plain")
    keep = next(row["keep"] for row in item["copies"]["cursor"]["list"] if row["keep"])
    before = _snapshot(home)
    lost_before = _lost(home, ItemKind.SKILL, "plain")
    change = _preview(page, "skill.remove", keep[0])
    assert [e["word"] for e in change["after"]] == ["Loads once"]
    applied = page.post(f"/api/changes/{change['id']}/apply", headers=POST).json()
    assert applied["state"] == "verified", applied.get("error")
    assert _lost(home, ItemKind.SKILL, "plain") == lost_before
    undone = page.post(f"/api/changes/{change['id']}/undo", headers=POST).json()
    assert undone["state"] == "undone", undone.get("error")
    assert _snapshot(home) == before


def test_a_removal_preview_reads_the_disk_again(page, tmp_path):
    """duo in Claude Code's and Cursor's folders. The Claude Code copy is moved out of the home
    (as Finder's Move to Trash does), and no rescan has run: the preview of removing Cursor's
    copy, alone or in the tray, sees that Cursor then has none."""
    home = page.home
    _skill(home, ".claude/skills", "duo")
    cursor_copy = _skill(home, ".cursor/skills", "duo")
    page.post("/api/rescan", headers=POST)
    item = _item(page, "cursor", "skill", "duo", str(cursor_copy))
    (home / ".claude/skills/duo").rename(tmp_path / "trash-duo")

    removed = [{"client": "cursor", "state": "off", "word": "Removed"}]
    assert _preview(page, "skill.remove", item["id"])["after"] == removed
    (tmp_path / "trash-duo").rename(home / ".claude/skills/duo")
    page.post("/api/rescan", headers=POST)
    (home / ".claude/skills/duo").rename(tmp_path / "trash-duo")
    row = {"id": "r1", "kind": "skill.remove", "title": "Remove duo"}
    row |= {"targets": [{"item": item["id"]}], "params": {}}
    answer = page.post("/api/batch/preview", json={"requests": [row]}, headers=POST).json()
    assert answer["rows"][0]["after"] == removed


SETTING = "Cursor also reads Claude Code's and Codex's skill folders."


def test_cursors_setting_is_named_only_where_it_leaves_one_copy(page):
    """trio: Claude Code's, the shared and Cursor's folder; nestc: two copies in Claude Code's
    folder. Turning Cursor's third-party setting off leaves 2 copies of one and none of the
    other, so the sentence is not said for either."""
    from kitden.views.findings import find_findings
    from kitden.views.overview import _duplicates

    home = page.home
    for folder in (".claude/skills", ".agents/skills", ".cursor/skills"):
        _skill(home, folder, "trio")
    for folder in (".claude/skills", ".agents/skills", ".cursor/skills", ".codex/skills"):
        _skill(home, folder, "quad")
    _skill(home, ".claude/skills", "nestc")
    _skill(home, ".claude/skills/group", "nestc")
    inventory = build_inventory(home)
    adapters = {a.id: a for a in default_adapters(home)}
    answer = library_map(inventory, adapters, None)
    items = {i["name"]: i for g in answer["groups"] for i in g["items"]}
    for name in ("trio", "nestc"):
        cursor = items[name]["copies"]["cursor"]
        assert not any(row["keep"] for row in cursor["list"])
        assert SETTING not in cursor.get("why", "")
    cards = {c["name"]: c for c in _duplicates(inventory, find_findings(inventory))}
    # quad: Codex has a copy to keep, Cursor none: the card does not say "keep one".
    assert "keep one" not in cards["quad"]["line"] and cards["quad"]["action"] is None


@pytest.fixture
def demo_page(tmp_path):
    """The medium sample served as `kitden demo` serves it, its first scan done."""
    import time

    from starlette.testclient import TestClient

    from kitden.demo import build_demo_home, demo_build
    from kitden.web.app import create_app
    from tests.unit.test_api_skill_install import ORIGIN

    home = build_demo_home(tmp_path, "medium")
    _skill(home, ".agents/skills", "px")
    _skill(home, "work/atlas/.agents/skills", "px")
    _skill(home, ".cursor/skills", "cx")
    _skill(home, "work/atlas/.cursor/skills", "cx")
    app = create_app(demo_build(home), token="tok", port=47800, home=home, demo=True)
    with TestClient(app, base_url=ORIGIN, follow_redirects=False) as c:
        c.get("/?token=tok")
        deadline = time.monotonic() + 30
        while not c.get("/api/progress").json()["ready"]:
            assert time.monotonic() < deadline
            time.sleep(0.05)
        c.home = home
        c.build = demo_build(home)
        yield c


@pytest.mark.parametrize(
    ("name", "folder", "client", "readers"),
    [
        ("px", ".agents/skills", "codex", ["codex", "cursor"]),
        ("cx", ".cursor/skills", "cursor", ["cursor"]),
    ],
)
def test_a_removal_names_the_project_that_keeps_its_own_copy(
    demo_page, name, folder, client, readers
):
    """Round 5, N6: a skill in a user folder and in atlas's own folder. Removing the user copy
    for all projects leaves each reader without it everywhere but atlas, where it still loads
    atlas's copy: the preview says so, not just "Removed", and a fresh scan after Apply agrees."""
    home = demo_page.home
    user = home / folder / name
    item = _item(demo_page, client, "skill", name, str(user.resolve()))
    change = _preview(demo_page, "skill.remove", item["id"])
    assert change["after"] == [
        {
            "client": reader,
            "state": "off",
            "word": "Removed, except in atlas",
            "note": f"{CLIENT_WORDS[reader]} still loads another copy of {name} in atlas.",
        }
        for reader in readers
    ]
    applied = demo_page.post(f"/api/changes/{change['id']}/apply", headers=POST).json()
    assert applied["state"] == "verified", applied.get("error")
    inventory = demo_page.build()
    for reader in readers:
        loads = {
            Path(place).name if place else "-"
            for place in [None, *(p.path for p in inventory.projects)]
            if any(
                i.name == name and i.enabled is Enabled.ON
                for i in effective_view(inventory, reader, place).items
            )
        }
        assert loads == {"atlas"}, reader
