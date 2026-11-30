"""What each client actually loads in one project (FR-010, FR-014). Research R3.

For every client and kind, a rank table says which scope wins when the same name is defined
more than once. The winner is kept; the others are recorded as shadowed. Items that are off do
not load, and parts of a Claude Code plugin load only when that plugin loads. Parts of a Codex
plugin follow the plugin's on/off in the project.
"""

from dataclasses import dataclass, field, replace

from kitden.clients.base import found_clients
from kitden.clients.claude_code import DESKTOP
from kitden.model import CLIENTS, Enabled, Item, ItemKind, Scope
from kitden.views.match import plugin_of

DESKTOP_RANK = 99  # claude_desktop_config.json wins on a name clash

# Higher number wins. Kinds without a table never shadow each other (for example hooks, which
# all run, and Codex or Cursor skills, which all load).
RANKS: dict[str, dict[ItemKind, dict[Scope, int]]] = {
    "claude_code": {
        ItemKind.MCP_SERVER: {
            Scope.ACCOUNT: 0,
            Scope.PLUGIN: 1,
            Scope.USER: 2,
            Scope.PROJECT: 3,
            Scope.LOCAL: 4,
            Scope.MANAGED: 5,
        },
        ItemKind.PLUGIN: {
            Scope.ACCOUNT: 0,
            Scope.USER: 1,
            Scope.PROJECT: 2,
            Scope.LOCAL: 3,
            Scope.MANAGED: 4,
        },
        ItemKind.SKILL: {Scope.PROJECT: 1, Scope.USER: 2, Scope.MANAGED: 3},
    },
    "codex": {
        ItemKind.MCP_SERVER: {Scope.USER: 1, Scope.PROJECT: 2},
        ItemKind.PLUGIN: {Scope.USER: 1, Scope.PROJECT: 2},
    },
    "cursor": {
        ItemKind.MCP_SERVER: {Scope.USER: 1, Scope.PROJECT: 2},
        ItemKind.PLUGIN: {Scope.USER: 1, Scope.PROJECT: 2},
    },
}
# Codex merges MCP fields across layers instead of replacing the whole entry.
MERGED = {("codex", ItemKind.MCP_SERVER)}


@dataclass
class EffectiveView:
    client: str
    project: str | None
    items: list[Item] = field(default_factory=list)
    shadowed: list[tuple[Item, Item, str]] = field(default_factory=list)
    # The items that would load here but are off: the Gateway lists its off MCP servers.
    off: list[Item] = field(default_factory=list)


def _ranked(item: Item, base: str) -> int | None:
    if item.client == DESKTOP:
        return DESKTOP_RANK
    if item.kind is ItemKind.SKILL and item.scope is Scope.PLUGIN:
        return None  # plugin skills are namespaced by their plugin
    return RANKS.get(base, {}).get(item.kind, {}).get(item.scope)


def column_of(client: str) -> str:
    """The client whose column shows this one: the Desktop Code tab shows as Claude Code."""
    return "claude_code" if client == DESKTOP else client


def client_order(client: str) -> int:
    """A client's place in CLIENTS order; any other comes last."""
    return CLIENTS.index(client) if client in CLIENTS else len(CLIENTS)


def in_project(item: Item, project: str | None) -> Item:
    """A user skill or hook as this project's own settings leave it (see `Item.project_rules`)."""
    for path, enabled, scope, state in item.project_rules:
        if path == project:
            skill_state = None if state == "on" or item.kind is not ItemKind.SKILL else state
            return replace(item, enabled=enabled, state_scope=scope, skill_state=skill_state)
    return item


def effective_view(inventory, client: str, project: str | None) -> EffectiveView:
    base = column_of(client)
    clients = {base, DESKTOP} if client == DESKTOP else {base}
    candidates = [
        in_project(i, project)
        for i in inventory.items
        if i.client in clients and (i.project is None or i.project == project)
    ]

    view = EffectiveView(client=client, project=project)
    winners: dict[tuple[ItemKind, str], Item] = {}
    for item in candidates:
        rank = _ranked(item, base)
        if rank is None:
            continue
        key = (item.kind, item.name)
        current = winners.get(key)
        current_rank = None if current is None else _ranked(current, base)
        if current_rank is None or rank > current_rank:
            winners[key] = item
    for item in candidates:
        winner = winners.get((item.kind, item.name))
        if winner is not None and winner is not item and _ranked(item, base) is not None:
            mode = "merged" if (base, item.kind) in MERGED else "override"
            view.shadowed.append((winner, item, mode))

    if base == "codex":
        # A Codex plugin's parts carry the user's on/off; in a project the winning plugin row
        # decides. Parts with no plugin row (a remote plugin Codex has not listed) keep theirs.
        plugins = {n: w.enabled for (k, n), w in winners.items() if k is ItemKind.PLUGIN}
        candidates = [
            replace(i, enabled=plugins[p])
            if i.kind is not ItemKind.PLUGIN and (p := plugin_of(i)) in plugins
            else i
            for i in candidates
        ]
    first = [i for i in candidates if _ranked(i, base) is None or winners[(i.kind, i.name)] is i]
    kept = [i for i in first if i.enabled is not Enabled.OFF]
    view.off = [i for i in first if i.enabled is Enabled.OFF]
    loaded_plugins = {i.name for i in kept if i.kind is ItemKind.PLUGIN}
    view.items = [
        i
        for i in kept
        if not (
            base == "claude_code"
            and i.scope is Scope.PLUGIN
            and i.kind is not ItemKind.PLUGIN
            and plugin_of(i) not in loaded_plugins
        )
    ]
    return view


def overrides(view: EffectiveView) -> set[str]:
    """The ids of the project items that win over an all-projects definition of their name."""
    return {
        w.id for w, loser, _ in view.shadowed if w.project is not None and loser.project is None
    }


def project_views(inventory, project: str | None) -> list[EffectiveView]:
    """What each found client loads in one project. The page and the MCP server both use this."""
    return [effective_view(inventory, client, project) for client in found_clients(inventory)]


def left_without(inventory, clients, is_copy, gone) -> dict[str, list[str | None]]:
    """Client -> the places where it loads a copy of one thing now and would load none once the
    copies `gone` picks are removed: None for outside any project, else a project's path, each
    with its settings applied. Clients with no such place are left out. A copy whose state
    Kitden does not know may not load, so only one that is on counts as left.

    Every removal asks this one question: the removal preview, Keep this one… and the plugin's
    remove (after.py, library_map.py)."""
    return _after_removal(inventory, clients, is_copy, gone, keeps=False)


def still_in(inventory, clients, is_copy, gone) -> dict[str, list[str | None]]:
    """The other half of `left_without`: client -> the places where it loads a copy now and
    still loads one once the copies `gone` picks are removed."""
    return _after_removal(inventory, clients, is_copy, gone, keeps=True)


def _after_removal(inventory, clients, is_copy, gone, keeps: bool) -> dict[str, list[str | None]]:
    places = [None, *(p.path for p in inventory.projects)]
    out: dict[str, list[str | None]] = {}
    for client in clients:
        found = []
        for place in places:
            here = [i for i in effective_view(inventory, client, place).items if is_copy(i)]
            if here and any(i.enabled is Enabled.ON and not gone(i) for i in here) is keeps:
                found.append(place)
        if found:
            out[client] = found
    return out
