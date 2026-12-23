"""Findings: duplicates, cross-loading, overrides, unknown state, unsupported versions, and MCP
servers that bypass the gateway.

FR-011 to FR-014, FR-034, FR-039. Built on the per-project effective views, so "loads twice"
means it really loads twice in that client and project. A name set up in two clients is one item
set up twice only when it comes from the same source (match.py); else it is the same name from
another source. Every finding names the clients it is about.
"""

from collections import defaultdict
from collections.abc import Iterable

from kitden.changes.actions import KITDEN_GATEWAY
from kitden.clients.base import from_plugin, is_built_in
from kitden.model import (
    CLIENT_WORDS,
    ClientStatus,
    Enabled,
    Finding,
    FindingType,
    Item,
    ItemKind,
    Severity,
    SourceKind,
)
from kitden.views.effective import DESKTOP, effective_view
from kitden.views.match import odd_sources, plugin_copies
from kitden.views.setup_server import is_own_entry
from kitden.views.words import possessive

# Kinds where two copies are a problem. Hooks all run by design; marketplaces are just sources.
DUPLICATE_KINDS = {ItemKind.MCP_SERVER, ItemKind.SKILL, ItemKind.PLUGIN}


def _name(client: str | None) -> str:
    """A client as the page names it ("Claude Code", not "claude_code")."""
    if client == DESKTOP:
        return "the Claude Desktop app"
    return CLIENT_WORDS.get(client or "", client or "")


def _where(item: Item) -> str:
    return item.source.path or f"{_name(item.source.owner_client)} account"


def _finding(
    kind: FindingType,
    severity: Severity,
    items: Iterable[Item],
    text: str,
    client: str | None = None,
    clients: tuple[str, ...] = (),
) -> Finding:
    items = list(items)
    return Finding(
        type=kind,
        severity=severity,
        items=tuple(i.id for i in items),
        names=tuple(i.name for i in items),
        kinds=tuple(str(i.kind) for i in items),
        about=tuple(items),
        explanation=text,
        client=client,
        clients=clients or ((client,) if client else ()),
    )


def base_name(item: Item) -> str:
    # The same plugin can come from different marketplaces: "x@a" and "x@b" are both "x".
    return item.name.split("@", 1)[0] if item.kind is ItemKind.PLUGIN else item.name


def duplicate_copies(inventory, project: str | None = None) -> dict[str, list[Item]]:
    """Each item a client loads more than once, by id: every copy that client loads of it. The
    one count of copies: the Overview, the Library, the terminal and the MCP answer read it
    through the duplicate finding."""
    by_id = {i.id: i for i in inventory.items}
    out: dict[str, list[Item]] = {}
    for finding in find_findings(inventory, project):
        if finding.type is FindingType.DUPLICATE_IN_CLIENT:
            same = [by_id[i] for i in finding.items if i in by_id]
            for item_id in finding.items:
                out[item_id] = same
    return out


def find_findings(inventory, project: str | None = None) -> list[Finding]:
    findings: list[Finding] = []
    clients = sorted({i.client for i in inventory.items} - {DESKTOP})
    own: dict[tuple[ItemKind, str], dict[str, Item]] = defaultdict(dict)

    for client in clients:
        view = effective_view(inventory, client, project)
        # The page has no place to open an instruction file, so no note names one.
        items = [i for i in view.items if i.kind is not ItemKind.INSTRUCTIONS]

        groups: dict[tuple[ItemKind, str], list[Item]] = defaultdict(list)
        for item in items:
            if item.kind in DUPLICATE_KINDS:
                groups[(item.kind, base_name(item))].append(item)
        for (kind, name), same in groups.items():
            if len(same) > 1:
                places = "; ".join(_where(i) for i in same)
                findings.append(
                    _finding(
                        FindingType.DUPLICATE_IN_CLIENT,
                        Severity.WARNING,
                        same,
                        f"{_name(client)} loads {kind.replace('_', ' ')} '{name}' "
                        f"{len(same)} times: {places}",
                        client,
                    )
                )

        for winner, loser, mode in view.shadowed:
            if winner.kind is ItemKind.INSTRUCTIONS:
                continue
            # A Kitden gateway server's project item replaces its global one by design.
            if KITDEN_GATEWAY in (winner.via_gateway, loser.via_gateway):
                continue
            findings.append(
                _finding(
                    FindingType.SCOPE_OVERRIDE,
                    Severity.INFO,
                    [winner, loser],
                    f"In {_name(client)}, '{winner.name}' from {winner.scope} ({_where(winner)}) "
                    f"{'is merged over' if mode == 'merged' else 'replaces'} the {loser.scope} "
                    f"definition ({_where(loser)})",
                    client,
                )
            )

        for item in items:
            if item.source.kind is SourceKind.OTHER_CLIENT_FOLDER:
                findings.append(
                    _finding(
                        FindingType.CROSS_LOADED,
                        Severity.INFO,
                        [item],
                        f"{_name(client)} loads '{item.name}' from "
                        f"{possessive(_name(item.source.owner_client))} folder: {_where(item)}",
                        client,
                    )
                )
            # One of Codex's own skills is not another client's skill of its name.
            elif item.source.owner_client == client and not is_built_in(item):
                # Kitden's own entry and servers it holds are meant to be in every client.
                if is_own_entry(item) or item.via_gateway == KITDEN_GATEWAY:
                    continue
                own[(item.kind, item.name)][client] = item

        unknown = [i for i in items if i.enabled is Enabled.UNKNOWN]
        if unknown:
            findings.append(
                _finding(
                    FindingType.UNKNOWN_STATE,
                    Severity.INFO,
                    unknown,
                    f"{_name(client)}: Kitden cannot read whether {len(unknown)} "
                    f"{'item is' if len(unknown) == 1 else 'items are'} on or off.",
                    client,
                )
            )

    if any(i.client == DESKTOP for i in inventory.items):
        for winner, loser, _mode in effective_view(inventory, DESKTOP, project).shadowed:
            if winner.client == DESKTOP:
                findings.append(
                    _finding(
                        FindingType.SCOPE_OVERRIDE,
                        Severity.INFO,
                        [winner, loser],
                        f"In the Claude Desktop Code tab, '{winner.name}' from {_where(winner)} "
                        f"replaces the Claude Code definition ({_where(loser)})",
                        DESKTOP,
                    )
                )

    copies = plugin_copies(inventory)
    for (kind, name), by_client in own.items():
        if len(by_client) < 2:
            continue
        where = ", ".join(_name(c) for c in sorted(by_client))
        odd = sorted(odd_sources({c: [i] for c, i in by_client.items()}, copies))
        if not odd:
            found, text = (
                FindingType.SAME_IN_OTHER_CLIENTS,
                f"{kind.replace('_', ' ')} '{name}' is set up separately in {where}",
            )
        else:
            whose = " and ".join(possessive(_name(c)) for c in odd)
            found, text = (
                FindingType.SAME_NAME_OTHER_SOURCE,
                f"{kind.replace('_', ' ')} '{name}' has the same name in {where}, but {whose} "
                f"{name} {'comes' if len(odd) == 1 else 'come'} from another source",
            )
        findings.append(
            _finding(
                found, Severity.INFO, by_client.values(), text, clients=tuple(sorted(by_client))
            )
        )

    for client in inventory.clients:
        if client.status is ClientStatus.FOUND and client.version and not client.version_supported:
            items = [
                i
                for i in inventory.items
                if i.client == client.id and i.kind is not ItemKind.INSTRUCTIONS
            ]
            if items:
                findings.append(
                    _finding(
                        FindingType.VERSION_UNSUPPORTED,
                        Severity.WARNING,
                        items,
                        f"{client.display_name} {client.version} is older than the tested "
                        "versions; results may be incomplete",
                        client.id,
                    )
                )
    return findings


def finding_dict(f: Finding) -> dict:
    return {
        "id": f.id,
        "type": str(f.type),
        "severity": str(f.severity),
        "items": list(f.items),
        "names": list(f.names),
        "kinds": list(f.kinds),
        "client": f.client,
        "clients": list(f.clients),
        "explanation": f.explanation,
    }


# How an MCP server that skips the gateway is set up, by its group (`group_of`).
BYPASS_WORDS = {
    "plugin": "comes from a plugin",
    "local": "is a local server (runs on this computer)",
    "move": "is a direct entry",
}


def group_of(item: Item) -> str:
    """An MCP server's group on the Gateway page: "plugin" when it comes with a plugin,
    "local" when it runs on this computer, else "move"."""
    if from_plugin(item):
        return "plugin"
    return "local" if "command" in dict(item.summary) else "move"


def bypass_kind(item: Item) -> str:
    return BYPASS_WORDS[group_of(item)]


def find_bypasses(inventory, project: str | None = None) -> list[Finding]:
    """Every MCP server that loads without going through the Kitden gateway (FR-039), except
    Kitden's own entry."""
    findings = []
    for client in sorted({i.client for i in inventory.items}):
        for item in effective_view(inventory, client, project).items:
            if item.kind is not ItemKind.MCP_SERVER or item.via_gateway or item.client != client:
                continue
            if is_own_entry(item):  # Kitden's own read-only server, not a tool server
                continue
            text = (
                f"{_name(client)}: {item.name} {bypass_kind(item)} and does not go through the "
                f"gateway. Source: {_where(item)}."
            )
            findings.append(
                _finding(FindingType.BYPASSES_GATEWAY, Severity.INFO, [item], text, client)
            )
    return findings
