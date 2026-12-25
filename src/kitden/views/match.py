"""When two items with one name are the same item: an MCP server by its command, arguments and
address; a skill by its files, or by its plugin; a marketplace by where it comes from; anything
else by its full name.

The Library's "Needs review", Add missing's "Not the same" and the Overview notes use these.
"""

import os
from collections import Counter
from pathlib import Path, PurePath

from kitden.clients.base import SETUP_NAME, is_built_in
from kitden.clients.claude_code import DESKTOP
from kitden.model import Item, ItemKind, Scope, normalize_url
from kitden.views.skills import skill_digest

# What makes two MCP entries one server; "type" is only how each client spells it.
SERVER_FIELDS = ("command", "args", "url")
# Plugin copies of skills: skill folder name -> (plugin id, folder) of each copy.
Copies = dict[str, list[tuple[str, str]]]


def plugin_of(item: Item) -> str | None:
    """'superpowers@claude-plugins-official' for a part of that plugin, else None. All three
    clients keep a plugin's files in plugins/cache/<marketplace>/<plugin>/<version>/ (checked
    2026-10-20: Claude Code's installPath in 2.1.283, Codex, Cursor's plugin folders). A plugin
    of the Claude account is in the Claude app's folder, so its parts name it (`Item.plugin`)."""
    if item.scope is not Scope.PLUGIN:
        return None
    return item.plugin or plugin_at(item.source.path or "")


def plugin_at(path: str) -> str | None:
    """The plugin a file in a client's plugin cache belongs to (see `plugin_of`), else None."""
    parts = PurePath(path).parts
    for i in range(len(parts) - 4, -1, -1):
        if parts[i] == "plugins" and parts[i + 1] == "cache":
            return f"{parts[i + 3]}@{parts[i + 2]}"
    return None


def skill_places(folders: dict[str, Path]) -> dict[str, str]:
    """The real path of each plugin's skills folder -> the plugin (the first that has it), from
    catalog.plugin_folders."""
    places: dict[str, str] = {}
    for plugin, root in folders.items():
        places.setdefault(os.path.realpath(root / "skills"), plugin)
    return places


def library_card(item: Item, places: dict[str, str], held: dict[str, dict]) -> str | None:
    """The item's card on the Library's map, as the page's address names it: "skill:tidy", or
    "part:superpowers@demo-market/skills/planning" for a plugin's skill, by its folder's name.
    `places` is skill_places and `held` catalog.installed_inside. A skill its plugin's folder
    there lacks (another installed version has it) is named by its plugin. A plugin the Claude
    account holds has its full name: the page opens Claude Code's card for it. None when no
    plugin is known."""
    if is_built_in(item):
        return f"built_in:{item.name}"
    if item.kind is not ItemKind.SKILL or item.scope is not Scope.PLUGIN:
        return f"{item.kind}:{item.name}"
    # A linked skill is where its link is, not in the plugin the link may point into.
    folder = Path(item.source.link_path or os.path.dirname(item.source.path or ""))
    plugin = places.get(os.path.realpath(folder.parent)) or item.plugin or plugin_at(str(folder))
    if plugin is None:
        return None
    if folder.name not in held.get(plugin, {}).get("skills", ()):
        return f"plugin:{plugin}"
    return f"part:{plugin}/skills/{folder.name}"


def is_compared(item: Item) -> bool:
    """An entry of the client's own: a server the gateway holds, Kitden's own entry, an account
    item, the Desktop app's and one of Codex's own skills are not compared."""
    return (
        item.via_gateway is None
        and item.name != SETUP_NAME
        and item.scope is not Scope.ACCOUNT
        and item.client != DESKTOP
        and not is_built_in(item)
    )


def plugin_copies(inventory) -> Copies:
    """Every plugin's copy of a skill on this computer: in a marketplace or Cursor's plugin
    folders (Inventory.plugin_skills), and installed (a plugin's skill item)."""
    copies: Copies = {}
    found = [(p, f) for p, f in inventory.plugin_skills]
    for item in inventory.items:
        plugin = plugin_of(item) if item.kind is ItemKind.SKILL else None
        if plugin and item.source.path:
            found.append((plugin, str(Path(item.source.path).parent)))
    for plugin, folder in found:
        copies.setdefault(Path(folder).name, []).append((plugin, folder))
    return copies


def folder_key(folder: Path) -> str:
    """A skill folder by its files, so a copy is the same skill; by its real path when Kitden
    cannot read its files."""
    return skill_digest(folder) or os.path.realpath(folder)


def plugin_keys(item: Item) -> frozenset:
    """The keys known without reading a file: a plugin's skill by its plugin."""
    plugin = plugin_of(item) if item.kind is ItemKind.SKILL else None
    return frozenset({f"plugin:{plugin}"}) if plugin else frozenset()


def _server(value: str, key: str) -> str:
    """A server field as Kitden copies it: Cursor's `${env:X}` is `${X}` (server_entry.py)."""
    value = value.replace("${env:", "${")
    return normalize_url(value) if key == "url" else value


def source_keys(item: Item, copies: Copies | None = None) -> frozenset:
    """Where an item comes from. Two items with the same name are the same when their keys
    meet. A server is keyed as Kitden's copy writes it (an empty value left out), so a copy is
    the same server. A skill matches by its files or by its plugin, so a newer copy of a
    plugin's skill is still that plugin's, and so is a folder with the files of a plugin's copy
    (`copies`). A marketplace that does not say where it comes from has no keys."""
    if item.kind is ItemKind.MCP_SERVER:
        pairs = tuple(
            (key, _server(value, key))
            for key, value in item.summary
            if key in SERVER_FIELDS and value not in ("", "[]")
        )
        return frozenset({pairs})
    if item.kind is ItemKind.SKILL and item.source.path:
        folder = Path(item.source.path).parent
        own = folder_key(folder)
        keys = {own} | plugin_keys(item)
        for plugin, place in (copies or {}).get(folder.name, []):
            if f"plugin:{plugin}" not in keys and folder_key(Path(place)) == own:
                keys.add(f"plugin:{plugin}")
        return frozenset(keys)
    if item.kind is ItemKind.MARKETPLACE:
        source = dict(item.summary).get("source")
        return frozenset({("source", source)}) if source else frozenset()
    return frozenset({item.name})


def catalog_keys(skill: dict) -> frozenset:
    """A skill list row's keys, the same way as source_keys."""
    keys = {folder_key(Path(skill["path"]))}
    if skill["plugin"]:
        keys.add(f"plugin:{skill['plugin']}")
    return frozenset(keys)


def _from_plugin(keys: frozenset) -> bool:
    return any(isinstance(k, str) and k.startswith("plugin:") for k in keys)


def odd_ones(keys: dict[str, frozenset]) -> set[str]:
    """The clients whose keys share nothing with the keys most clients have (on a tie, the
    first client's). Empty when every client has the same keys. A plugin's skill and a plain
    folder never make each other odd: the plugin is the source, and a copy made before the
    plugin changed has other files."""
    values = list(keys.values())
    if len(set(values)) < 2:
        return set()
    counts = Counter(values)
    reference = max(values, key=lambda k: (counts[k], -values.index(k)))
    plugin = _from_plugin(reference)
    return {
        client
        for client, k in keys.items()
        if k.isdisjoint(reference) and _from_plugin(k) == plugin
    }


def odd_sources(items: dict[str, list[Item]], copies: Copies | None = None) -> set[str]:
    """odd_ones of each client's items. Parts of one plugin are the same without reading
    their files; a client whose items have no keys is not compared."""
    quick = [frozenset().union(*(plugin_keys(i) for i in group)) for group in items.values()]
    if len(items) < 2 or (all(quick) and frozenset.intersection(*quick)):
        return set()
    keys = {
        client: frozenset().union(*(source_keys(i, copies) for i in group))
        for client, group in items.items()
    }
    return odd_ones({client: k for client, k in keys.items() if k})


def other_skill(skill: dict, held: dict[str, list[Item]], copies: Copies) -> list[str]:
    """The clients whose own skill of this name is not this plugin's skill (`skill`, a skill catalog
    row): they share no files and no plugin. `held`: each client's items of that name. A part of
    this plugin is this skill without reading its files."""
    if skill["plugin"] is None:
        return []
    keys, out = None, []
    for client, items in held.items():
        if f"plugin:{skill['plugin']}" in frozenset().union(*map(plugin_keys, items)):
            continue
        keys = keys or catalog_keys(skill)
        if keys.isdisjoint(frozenset().union(*(source_keys(i, copies) for i in items))):
            out.append(client)
    return out
