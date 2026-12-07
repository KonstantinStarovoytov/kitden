"""The load map: one row per item, one column per client (portal redesign).

Rows group items by kind and name. A plugin is one row per marketplace ("figma@a" and
"figma@b" are two rows named "figma"); an instruction file per category (a command and an agent
named "review" are two rows); other kinds group by name.
Each cell says what that client does with the item in the chosen project: has it on,
has it but off, routes it through the gateway, or does not know (a client Kitden could not read
says why). A client whose item has the name of another client's but another source needs review
(match.py). A cell kept from the last good read says when it was read. In a project a cell also
carries a tag when the project's own settings decide it, and every cell keeps how the client
gets the item (its route) for the hover text. The Claude Desktop Code tab has no column of its
own: its extra items show in the Claude Code column, with the route "from the Desktop app".
"""

from dataclasses import asdict, dataclass, field
from datetime import datetime

from kitden.changes.actions import KITDEN_GATEWAY
from kitden.clients.base import (
    PLUGIN_REMOVE,
    REMOVE_DIRECT,
    SKILL_REMOVE,
    is_built_in,
    listed_columns,
)
from kitden.clients.claude_account import is_account_plugin
from kitden.clients.cursor import IMPORT_HINT
from kitden.model import (
    CLIENT_WORDS,
    CLIENTS,
    ClientStatus,
    Enabled,
    FindingType,
    Item,
    ItemKind,
    Scope,
    _hash,
)
from kitden.views.effective import DESKTOP, column_of, effective_view, overrides
from kitden.views.findings import base_name, find_bypasses, find_findings, group_of
from kitden.views.match import Copies, is_compared, odd_sources, plugin_copies, plugin_of
from kitden.views.words import (
    ACCOUNT_SOURCE,
    CLIENT_UNREAD,
    NOT_SAME,
    ORIGIN_WORDS,
    ROUTE_WORDS,
    SOURCE_BUILT_IN_CODEX,
    STALE,
    UNKNOWN_STATE,
    join_words,
    times,
)

MARKS = {"claude_code": "CC", "codex": "CX", "cursor": "CU"}


@dataclass
class Cell:
    # "on", "off", "gw", "unk", "review" (same name, another source), "none" or "missing"
    # (client not installed)
    state: str
    where: str | None = None  # in a project, ORIGIN_WORDS.get(origin); else None
    origin: str | None = None  # None (all projects), "project" or "override"
    route: str | None = None  # how the client gets it, from ROUTE_WORDS; None when plain
    reason: str | None = None  # why the state, when the page should say it (Unknown, kept)
    stale_at: str | None = None  # the earliest last good read its items were kept from
    items: list[str] = field(default_factory=list)
    count: int = 0


@dataclass
class Row:
    key: str
    kind: ItemKind
    name: str
    # The marketplace of a plugin id, "Built into Codex" for one of Codex's own skills, else None.
    source: str | None
    lookup: str  # the full item name that /api/explain takes
    category: str | None = None  # an instruction file's: "instructions", "command" or "agent"
    cells: dict[str, Cell] = field(default_factory=dict)
    flags: list[dict] = field(default_factory=list)


def category(item: Item) -> str | None:
    """An instruction file's category; None for other kinds."""
    return dict(item.summary).get("category") if item.kind is ItemKind.INSTRUCTIONS else None


def row_key(item: Item) -> str:
    """The row an item belongs to: a plugin per full id, an instruction file per category and
    name, one of Codex's own skills per name in a row of its own, anything else per name."""
    if item.kind is ItemKind.INSTRUCTIONS:
        return _hash(item.kind, category(item) or "", item.name)
    if is_built_in(item):
        return _hash(item.kind, item.name, "built_in")
    return _hash(item.kind, item.name if item.kind is ItemKind.PLUGIN else base_name(item))


def _route(item: Item, column: str) -> str | None:
    """How the client gets the item, or None when it is the client's own plain entry. An
    account, managed or local entry gets none: the state or Details says it."""
    if item.client == DESKTOP:
        return ROUTE_WORDS["desktop"]
    if item.via_gateway == KITDEN_GATEWAY:
        return ROUTE_WORDS["kitden"]
    owner = item.source.owner_client
    if owner in CLIENTS and owner != column:
        return ROUTE_WORDS["folder"].format(CLIENT_WORDS[owner])
    if item.scope is Scope.PLUGIN:
        return ROUTE_WORDS["plugin"]
    return None


def _deciding(items: list[Item], plugins: dict[str, Item]) -> list[Item]:
    """The items that decide where these apply. A plugin's part (a skill, server or hook in it)
    follows its plugin: `plugins` holds the plugin item that decides in this column, by id."""
    return [plugins.get(plugin_of(i) or "", i) if i.scope is Scope.PLUGIN else i for i in items]


def _origin(deciding: list[Item], overrides: set[str]) -> str | None:
    """Where the items apply: "override" when a project item wins over an all-projects one,
    "project" when one is a project's own, else None (all projects)."""
    if any(i.id in overrides for i in deciding):
        return "override"
    if any(i.project is not None for i in deciding):
        return "project"
    return None


def _deciding_first(item: Item, winners: set[str]) -> tuple[bool, bool]:
    """The definition that decides first (for example a project's "off"), then project items."""
    return (item.id not in winners, item.project is None)


def _own_first(item: Item, column: str) -> tuple[bool, str]:
    owner = item.source.owner_client
    return (owner in CLIENTS and owner != column, item.name)


def _clock(at: str) -> str:
    """The time of a last good read on this Mac's clock: "14:02"."""
    return datetime.fromisoformat(at).astimezone().strftime("%H:%M")


def _unknown_why(items: list[Item], column: str) -> str:
    """Why a cell is Unknown: where to change the first unknown item, when it says, else that
    Kitden can't read its state."""
    hints = (i.change_hint for i in items if i.enabled is Enabled.UNKNOWN and i.change_hint)
    return next(hints, None) or UNKNOWN_STATE.format(CLIENT_WORDS[column])


def off_reason(item: Item) -> str | None:
    """Why an Off item is off, when its hint says: none for Cursor's import of a Claude Code
    plugin, whose hint says how to change it, not why."""
    if item.enabled is not Enabled.OFF or item.change_hint == IMPORT_HINT:
        return None
    return item.change_hint


def _cell(
    column: str,
    loaded: list[Item],
    present: list[Item],
    winners: set[str],
    overrides: set[str],
    plugins: dict[str, Item],
    in_project: bool,
) -> Cell:
    """The cell from the items the client loads, or else those it has. In a project it says
    where they apply; the first item gives the route. Items kept from the last good read say
    when, and so do the parts of a plugin whose deciding item was kept."""
    if loaded:
        items = sorted(loaded, key=lambda i: _own_first(i, column))
        if any(i.via_gateway for i in items):
            state = "gw"
        elif any(i.enabled is Enabled.UNKNOWN for i in items):
            state = "unk"
        else:
            state = "on"
    elif present:
        # The definition that decides gives the route.
        items = sorted(present, key=lambda i: _deciding_first(i, winners))
        state = "off"
    else:
        return Cell("none")
    deciding = _deciding(items, plugins)
    origin = _origin(deciding, overrides)
    stale = min((i.stale_at for i in items + deciding if i.stale_at), default=None)
    # An Unknown cell says why, and an Off one when Kitden knows; then when it was read when
    # it was kept.
    if state == "unk":
        why = _unknown_why(items, column)
    elif state == "off":
        why = next(filter(None, map(off_reason, items)), None)
    else:
        why = None
    when = STALE.format(_clock(stale)) if stale else None
    return Cell(
        state,
        where=ORIGIN_WORDS.get(origin) if in_project and origin else None,
        origin=origin,
        route=_route(items[0], column),
        reason=" ".join(filter(None, [why, when])) or None,
        stale_at=stale,
        items=[i.id for i in items],
        count=len(loaded),
    )


def _review(row: Row, items: dict[str, Item], copies: Copies) -> None:
    """Same name, another source: of two or more On cells, those whose items share no
    command, address, skill files or plugin with the most common ones need review. Only the
    state and the reason change."""
    if row.kind not in (ItemKind.MCP_SERVER, ItemKind.SKILL):
        return
    compared = {
        c: [items[i] for i in row.cells[c].items if i in items and is_compared(items[i])]
        for c in CLIENTS
        if row.cells[c].state == "on"
    }
    for column in odd_sources({c: group for c, group in compared.items() if group}, copies):
        row.cells[column].state = "review"
        row.cells[column].reason = NOT_SAME


# What fixes a duplicate, and the action that does it where the page has one.
DUPLICATE_FIXES = {
    ItemKind.PLUGIN: ("Remove one copy to keep the other.", PLUGIN_REMOVE),
    ItemKind.MCP_SERVER: ("Remove one entry to keep the other.", REMOVE_DIRECT),
    ItemKind.SKILL: ("Remove one copy to keep the other.", SKILL_REMOVE),
}


def _warning(text: str, client: str, fix: str, fix_action: str | None) -> dict:
    return {
        "text": text,
        "level": "warning",
        "client": client,
        "fix": fix,
        "fix_action": fix_action,
    }


def _cross_client_fix(client: str, copies: list[Item], kind: ItemKind, readers: dict) -> str:
    """Some copies are the client's own, others load from another client's folder or a folder
    clients share: name each, and the clients that lose a copy when it is removed (`readers`: the
    clients that load each file)."""
    own = CLIENT_WORDS.get(client, client)

    def words(clients: list[str]) -> str:
        return join_words([CLIENT_WORDS.get(c, c) for c in clients])

    names, losing = [], []
    for copy in copies:
        owner = copy.source.owner_client
        if owner == client:
            names.append("its own")
            continue
        # Only a skill's file is its own; a plugin's settings file holds every plugin.
        shared = readers.get(copy.source.path, ()) if copy.kind is ItemKind.SKILL else ()
        also = [c for c in CLIENTS if c != client and c in shared]
        if owner in CLIENTS and owner not in also:
            also.insert(0, owner)
        if owner == "shared":
            names.append(f"the one shared with {words(also)}" if also else "the shared folder's")
        else:
            names.append(f"{CLIENT_WORDS.get(owner, owner)}'s")
        losing += [c for c in also if c not in losing]
    names = list(dict.fromkeys(names))
    n = len(copies)
    said = f"{'Two' if n == 2 else n} copies load in {own}: {join_words(names)}."
    if client == "cursor" and kind is ItemKind.PLUGIN:
        via = next(c.source.owner_client for c in copies if c.source.owner_client != client)
        other = CLIENT_WORDS.get(via, via)
        return (
            f"{said} To keep one: remove it in Cursor "
            "(Customize → Plugins), or turn off Include Third-Party Plugins in Cursor Settings. "
            f"Turning it off in {other} also turns it off for {other}."
        )
    if not losing:
        return f"{said} Keep one."
    return f"{said} Keep one; removing another client's copy also removes it for {words(losing)}."


def _flag(finding, item: Item, copies: list[Item], readers: dict) -> dict | None:
    """A short flag for the row; warnings also carry the fix in words and the action."""
    if finding.type is FindingType.DUPLICATE_IN_CLIENT:
        n = len(copies)
        text = f"{CLIENT_WORDS.get(finding.client, finding.client)} loads it {times(n)}"
        owners = list(dict.fromkeys(c.source.owner_client for c in copies))
        others = [o for o in owners if o != finding.client]
        if others:
            fix = _cross_client_fix(finding.client, copies, item.kind, readers)
            flag = _warning(text, finding.client, fix, None)
            return {**flag, "via": others[0]}
        fix, action = DUPLICATE_FIXES.get(item.kind, ("Remove one copy to keep the other.", None))
        return _warning(text, finding.client, fix, action)
    if finding.type is FindingType.BYPASSES_GATEWAY:
        text = {"plugin": "From plugin", "local": "Local server"}.get(group_of(item), "Direct")
        return {"text": text, "level": "info"}
    return None


def load_map(inventory, project: str | None) -> list[Row]:
    status = {c.id: c.status for c in inventory.clients}
    views = {c: effective_view(inventory, c, project) for c in CLIENTS}
    desktop = effective_view(inventory, DESKTOP, project) if status.get(DESKTOP) else None
    loaded: dict[str, list[Item]] = {c: list(v.items) for c, v in views.items()}
    if desktop:
        loaded["claude_code"] += [i for i in desktop.items if i.client == DESKTOP]
    winners = {w.id for v in views.values() for w, _, _ in v.shadowed}
    replacing = set().union(*(overrides(v) for v in views.values()))

    rows: dict[str, Row] = {}

    def row_for(item: Item) -> Row:
        key = row_key(item)
        if key not in rows:
            marketplace = item.name.partition("@")[2] if item.kind is ItemKind.PLUGIN else ""
            if is_account_plugin(item):
                marketplace = ACCOUNT_SOURCE  # no marketplace: the Claude app gives it
            if is_built_in(item):
                marketplace = SOURCE_BUILT_IN_CODEX
            rows[key] = Row(
                key=key,
                kind=item.kind,
                name=base_name(item),
                source=marketplace or None,
                lookup=item.name,
                category=category(item),
            )
        return rows[key]

    # Everywhere means user-level items only; a project adds its own items.
    applies = [i for i in inventory.items if i.project is None or i.project == project]
    for item in applies:
        if item.client in CLIENTS or item.client == DESKTOP:
            row_for(item)

    by_row_loaded: dict[tuple[str, str], list[Item]] = {}
    for column, items in loaded.items():
        for item in items:
            by_row_loaded.setdefault((row_for(item).key, column), []).append(item)
    by_row_present: dict[tuple[str, str], list[Item]] = {}
    for item in applies:
        column = column_of(item.client)
        if column in CLIENTS:
            by_row_present.setdefault((row_for(item).key, column), []).append(item)

    # The plugin item that decides in each column, by plugin id: its parts follow it.
    plugins: dict[str, dict[str, Item]] = {}
    for (_, column), items in by_row_present.items():
        first = min(items, key=lambda i: _deciding_first(i, winners))
        if first.kind is ItemKind.PLUGIN:
            plugins.setdefault(column, {})[first.name] = first

    items_by_id = {i.id: i for i in inventory.items}
    copies = plugin_copies(inventory)
    for row in rows.values():
        for column in CLIENTS:
            read = status.get(column)
            if read not in (ClientStatus.FOUND, ClientStatus.UNREADABLE):
                row.cells[column] = Cell("missing")
                continue
            cell = _cell(
                column,
                by_row_loaded.get((row.key, column), []),
                by_row_present.get((row.key, column), []),
                winners,
                replacing,
                plugins.get(column, {}),
                project is not None,
            )
            # A client Kitden could not read may have it: Unknown, never "—".
            if read is ClientStatus.UNREADABLE and cell.state == "none":
                cell = Cell("unk", reason=CLIENT_UNREAD.format(CLIENT_WORDS[column]))
            row.cells[column] = cell
        _review(row, items_by_id, copies)
        # Kept from the last good read: the row's first flag says when.
        stale = min((c.stale_at for c in row.cells.values() if c.stale_at), default=None)
        if stale:
            row.flags.append({"text": STALE.format(_clock(stale)), "level": "info"})

    item_rows = {
        item_id: row for row in rows.values() for c in row.cells.values() for item_id in c.items
    }
    # The clients that load each file, so a copy's removal names who else loses it.
    readers: dict[str, set[str]] = {}
    for i in inventory.items:
        if i.source.path:
            readers.setdefault(i.source.path, set()).add(i.client)
    for finding in find_findings(inventory, project) + find_bypasses(inventory, project):
        for item_id in finding.items:
            row, item = item_rows.get(item_id), items_by_id.get(item_id)
            # One of Codex's own skills that loads twice: the user's own copy's row says so.
            if item and is_built_in(item):
                continue
            copies = [items_by_id[i] for i in finding.items if i in items_by_id]
            flag = _flag(finding, item, copies, readers) if row and item else None
            if flag and row and flag not in row.flags:
                row.flags.append(flag)
    order = {ItemKind.MCP_SERVER: 0, ItemKind.PLUGIN: 1, ItemKind.SKILL: 2, ItemKind.HOOK: 3}
    return sorted(
        rows.values(), key=lambda r: (order.get(r.kind, 4), r.name.lower(), r.source or "")
    )


def map_dict(inventory, rows: list[Row]) -> dict:
    status = {c.id: str(c.status) for c in inventory.clients}
    shown = listed_columns(inventory)  # a client that is off has no column
    return {
        "columns": [
            {
                "id": c,
                "name": CLIENT_WORDS[c],
                "mark": MARKS[c],
                "status": status.get(c, "not_found"),
            }
            for c in shown
        ],
        "rows": [
            {
                "key": r.key,
                "kind": str(r.kind),
                "name": r.name,
                "source": r.source,
                "lookup": r.lookup,
                "category": r.category,
                "cells": {c: asdict(cell) for c, cell in r.cells.items() if c in shown},
                "flags": r.flags,
            }
            for r in rows
        ],
    }
