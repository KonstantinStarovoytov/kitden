"""When two items with one name are the same: a server by its command and address, a skill by
its files or its plugin."""

import shutil
from dataclasses import replace
from pathlib import Path

from kitden.changes.server_entry import translate_entry
from kitden.clients.base import file_source, marketplace_source, mcp_item, skill_items
from kitden.model import Client, ClientStatus, Item, ItemKind, Scope, Source, SourceKind
from kitden.views import match
from kitden.views.findings import find_findings
from kitden.views.inventory import Inventory
from kitden.views.load_map import load_map
from kitden.views.match import library_card, odd_ones, plugin_of, skill_places, source_keys

CLIENTS = ("claude_code", "codex", "cursor")


def _item(kind, name, path, summary=(), scope=Scope.USER):
    source = Source(kind=SourceKind.FILE, path=str(path), owner_client="claude_code")
    return Item(
        client="claude_code", kind=kind, name=name, scope=scope, source=source, summary=summary
    )


def test_the_odd_one_needs_review_and_a_tie_keeps_the_first():
    a, b = frozenset({"a"}), frozenset({"b"})
    assert odd_ones({"claude_code": a, "codex": b, "cursor": b}) == {"claude_code"}
    assert odd_ones({"claude_code": a, "codex": b}) == {"codex"}
    assert odd_ones({"claude_code": frozenset({"a", "b"}), "codex": b}) == set()
    assert odd_ones({"claude_code": a, "codex": a}) == set()


def test_a_plugin_skill_is_known_by_its_plugin():
    path = "/h/.claude/plugins/cache/claude-plugins-official/superpowers/7.0.0/skills/x/SKILL.md"
    skill = Item(
        client="claude_code",
        kind=ItemKind.SKILL,
        name="x",
        scope=Scope.PLUGIN,
        source=Source(kind=SourceKind.PLUGIN, path=path, owner_client="claude_code"),
    )
    assert plugin_of(skill) == "superpowers@claude-plugins-official"
    assert plugin_of(replace(skill, scope=Scope.USER)) is None


def test_a_server_is_known_by_its_address_however_it_is_spelled():
    one = _item(
        ItemKind.MCP_SERVER, "docs", "/h/a", (("type", "http"), ("url", "https://D.test/mcp/"))
    )
    two = _item(ItemKind.MCP_SERVER, "docs", "/h/b", (("url", "https://d.test/mcp"),))
    other = _item(ItemKind.MCP_SERVER, "docs", "/h/c", (("command", "npx"), ("args", '["docs"]')))
    assert source_keys(one) == source_keys(two)
    assert source_keys(one).isdisjoint(source_keys(other))


def test_a_skill_is_known_by_its_files(tmp_path):
    first = tmp_path / "a/brandkit"
    first.mkdir(parents=True)
    (first / "SKILL.md").write_text("---\nname: brandkit\n---\nBrand.\n")
    shutil.copytree(first, tmp_path / "b/brandkit")
    (tmp_path / "c/brandkit").mkdir(parents=True)
    (tmp_path / "c/brandkit/SKILL.md").write_text("---\nname: brandkit\n---\nOther.\n")
    keys = [
        source_keys(_item(ItemKind.SKILL, "brandkit", tmp_path / f"{x}/brandkit/SKILL.md"))
        for x in "abc"
    ]
    assert keys[0] == keys[1]
    assert keys[0].isdisjoint(keys[2])


# Each entry as its client writes it.
ENTRIES = [
    ("claude_code", {"type": "stdio", "command": "zed-mcp", "args": [], "env": {}}),
    ("codex", {"command": "zed-mcp", "args": []}),
    ("cursor", {"command": "zed-mcp", "args": [], "env": {}}),
    ("cursor", {"command": "npx", "args": ["--dir", "${env:HOME}/data"]}),
    ("claude_code", {"type": "stdio", "command": "npx", "args": ["--dir", "${HOME}/data"]}),
    ("claude_code", {"type": "http", "url": "https://docs.example.test/mcp/"}),
]


def test_a_server_kitden_copied_is_the_same_server():
    copied = 0
    for source, entry in ENTRIES:
        for target in CLIENTS:
            if target == source:
                continue
            try:
                copy = translate_entry(entry, target, source=source)
            except ValueError:  # Codex cannot read a reference in an argument
                continue
            one = mcp_item(source, "x", entry, file_source(Path("/h/a"), source), Scope.USER)
            two = mcp_item(target, "x", copy, file_source(Path("/h/b"), target), Scope.USER)
            assert not source_keys(one).isdisjoint(source_keys(two)), (source, target, entry)
            copied += 1
    assert copied == 10


def test_a_marketplace_is_known_by_its_source():
    github = marketplace_source({"source": "github", "repo": "anthropics/claude-plugins-official"})
    clone = marketplace_source(
        {
            "source_type": "git",
            "source": "https://github.com/anthropics/claude-plugins-official.git",
        }
    )
    other = marketplace_source({"source_type": "git", "source": "https://github.com/me/fork.git"})
    assert github == clone == "github.com/anthropics/claude-plugins-official"
    assert other != github
    folder = marketplace_source({"source": "directory", "path": "/m/demo/"})
    assert folder == marketplace_source({"source_type": "local", "source": "/m/demo"})
    assert marketplace_source({}) is None


def _plugin_skill(client, version):
    path = f"/h/.{client}/plugins/cache/m/p/{version}/skills/x/SKILL.md"
    source = Source(kind=SourceKind.PLUGIN, path=path, owner_client=client)
    return Item(client=client, kind=ItemKind.SKILL, name="x", scope=Scope.PLUGIN, source=source)


def test_parts_of_one_plugin_are_the_same_without_reading_their_files(monkeypatch):
    def no_read(folder):
        raise AssertionError(f"read {folder}")

    monkeypatch.setattr(match, "skill_digest", no_read)
    clients = [Client(id=c, display_name=c, status=ClientStatus.FOUND) for c in CLIENTS]
    items = [_plugin_skill("codex", "1.0.0"), _plugin_skill("cursor", "2.0.0")]
    inventory = Inventory(clients=clients, items=items)
    (row,) = load_map(inventory, None)
    assert (row.cells["codex"].state, row.cells["cursor"].state) == ("on", "on")
    assert [str(f.type) for f in find_findings(inventory)] == ["same_in_other_clients"]


def test_a_plugins_skill_and_a_plain_folder_never_make_each_other_odd():
    plugin, old = frozenset({"d1", "plugin:p@m"}), frozenset({"d0"})
    assert odd_ones({"claude_code": plugin, "codex": old, "cursor": old}) == set()
    assert odd_ones({"claude_code": plugin, "codex": old}) == set()
    # Two plugins, or two plain folders, still differ.
    assert odd_ones({"claude_code": plugin, "codex": frozenset({"d2", "plugin:q@m"})}) == {"codex"}
    assert odd_ones({"claude_code": frozenset({"d1"}), "codex": old}) == {"codex"}


# The card of the Library's map an item is on, as the address names it ---------------------------

SUPERPOWERS = "superpowers@demo-market"


def _skill_file(folder, name):
    folder.mkdir(parents=True)
    (folder / "SKILL.md").write_text(f"---\nname: {name}\ndescription: Use it.\n---\n")
    return folder


def _plugin_root(home, plugin, version="7.0.0"):
    name, _, market = plugin.partition("@")
    return home / ".claude/plugins/cache" / market / name / version


def _plugin_skills(root):
    return skill_items(
        "claude_code", root / "skills", Scope.PLUGIN, "claude_code", kind=SourceKind.PLUGIN
    )


def _held(folders):
    """What `installed_inside` says of the skills: the names of their folders."""
    return {
        plugin: {"skills": sorted(p.parent.name for p in root.glob("skills/*/SKILL.md"))}
        for plugin, root in folders.items()
    }


def test_a_card_of_its_own_is_named_by_its_kind_and_name(tmp_path):
    _skill_file(tmp_path / ".claude/skills/tidy", "tidy")
    (tidy,) = skill_items("claude_code", tmp_path / ".claude/skills", Scope.USER, "claude_code")
    assert library_card(tidy, {}, {}) == "skill:tidy"
    built_in = replace(tidy, client="codex", source=replace(tidy.source, kind=SourceKind.BUILT_IN))
    assert library_card(built_in, {}, {}) == "built_in:tidy"
    plugin = _item(ItemKind.PLUGIN, SUPERPOWERS, "/h/settings.json")
    assert library_card(plugin, {}, {}) == f"plugin:{SUPERPOWERS}"
    server = _item(ItemKind.MCP_SERVER, "docs", "/h/.mcp.json", scope=Scope.PLUGIN)
    assert library_card(server, {}, {}) == "mcp_server:docs"


def test_a_plugin_the_account_holds_is_named_whole():
    held = _item(ItemKind.PLUGIN, "Claude account", "/h/a", scope=Scope.ACCOUNT)
    assert library_card(held, {}, {}) == "plugin:Claude account"
    # Kept on this computer too, with user scope: the map has it.
    kept = _item(ItemKind.PLUGIN, "notes@synced", "/h/a", scope=Scope.USER)
    assert library_card(kept, {}, {}) == "plugin:notes@synced"


def test_a_plugins_skill_is_named_by_its_folder(tmp_path):
    root = _plugin_root(tmp_path, SUPERPOWERS)
    _skill_file(root / "skills/alias-folder", "planning")
    folders = {SUPERPOWERS: root}
    (skill,) = _plugin_skills(root)
    assert skill.name == "planning"
    card = f"part:{SUPERPOWERS}/skills/alias-folder"
    assert library_card(skill, skill_places(folders), _held(folders)) == card


def test_a_linked_skill_folder_keeps_the_links_name_and_its_own_plugin(tmp_path):
    # The link in superpowers points into pr-review: the card is superpowers' part.
    other = "pr-review@demo-market"
    root, target = _plugin_root(tmp_path, SUPERPOWERS), _plugin_root(tmp_path, other)
    real = _skill_file(target / "skills/real-name", "planning")
    (root / "skills").mkdir(parents=True)
    (root / "skills/linked").symlink_to(real)
    (root / "skills/another").symlink_to(real)
    folders = {other: target, SUPERPOWERS: root}
    held = _held(folders)
    assert held[SUPERPOWERS]["skills"] == ["another", "linked"]
    both = _plugin_skills(root)
    # One id for both links, a card for each.
    assert both[0].id == both[1].id
    assert {library_card(i, skill_places(folders), held) for i in both} == {
        f"part:{SUPERPOWERS}/skills/another",
        f"part:{SUPERPOWERS}/skills/linked",
    }


def test_a_plugin_outside_the_cache_is_known_by_its_folder(tmp_path):
    root = tmp_path / "work/my-plugin"
    _skill_file(root / "skills/outside-skill", "outside-skill")
    (skill,) = _plugin_skills(root)
    assert plugin_of(skill) is None
    folders = {"my-plugin@demo-market": root}
    card = "part:my-plugin@demo-market/skills/outside-skill"
    assert library_card(skill, skill_places(folders), _held(folders)) == card
    # The folder can be reached through a link.
    (tmp_path / "link").symlink_to(root)
    linked = {"my-plugin@demo-market": tmp_path / "link"}
    assert library_card(skill, skill_places(linked), _held(linked)) == card


def test_a_skill_only_the_second_installed_version_has_names_its_plugin(tmp_path):
    first = _plugin_root(tmp_path, SUPERPOWERS)
    second = _plugin_root(tmp_path, SUPERPOWERS, "6.0.0")
    _skill_file(first / "skills/planning", "planning")
    _skill_file(second / "skills/planning", "planning")
    _skill_file(second / "skills/old-skill", "old-skill")
    # A link of its own into another plugin is not that plugin's card.
    other = _plugin_root(tmp_path, "pr-review@demo-market")
    (second / "skills/shared").symlink_to(_skill_file(other / "skills/shared", "shared"))
    folders = {SUPERPOWERS: first, "pr-review@demo-market": other}
    cards = {
        i.name: library_card(i, skill_places(folders), _held(folders))
        for i in _plugin_skills(second)
    }
    assert cards == {
        "old-skill": f"plugin:{SUPERPOWERS}",
        "planning": f"part:{SUPERPOWERS}/skills/planning",
        "shared": f"plugin:{SUPERPOWERS}",
    }
