"""Overview model: what needs attention first, in plain words, and a small map of the setup.

Every card has a name, one line that says why it matters, the clients it is about and one action:
a change for the tray (`body`) or a page to open (`go`). Cards never show file paths: those live
in the side panel.
"""

from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from kitden.changes.actions import (
    SETUP_SERVER_ENABLE,
    SETUP_SERVER_UPDATE,
    SKILL_LIMIT,
)
from kitden.clients.base import SETUP_SERVER, found_clients
from kitden.clients.versions import MINIMUM_VERSIONS
from kitden.local_gateway.settings import SETTINGS_FILE
from kitden.model import (
    CLIENT_WORDS,
    CLIENTS,
    ClientStatus,
    FindingType,
    ItemKind,
    UnknownReason,
    _hash,
)
from kitden.views.effective import client_order
from kitden.views.findings import base_name, find_findings
from kitden.views.gateway_view import gateway_view
from kitden.views.library_map import copy_choices, library_map
from kitden.views.project_rows import ProjectRow, project_rows
from kitden.views.setup_server import ENABLE_KEYS, kitden_on, setup_server_state
from kitden.views.words import (
    BACK_BY_APP,
    BACK_BY_OTHER,
    BACK_IN,
    CHAT_KIND_LINE,
    CONTEXT_CARD_LINES,
    OFFER_FITS,
    OFFER_LEAVES,
    OFFER_LEAVES_ABOUT,
    OVERVIEW_CARD_LINES,
    SEE_SKILLS,
    SKILL_LIST_IN,
    TOOLS_FAILED_LINE,
    TOOLS_FAILED_MORE,
    TOOLS_FAILED_TITLE,
    TOOLS_FAILED_WHY,
    TOOLS_FULL_LINE,
    TOOLS_FULL_TITLE,
    join_words,
)

READ_PROBLEMS = {
    UnknownReason.UNRECOGNIZED_FORMAT: "The file format is not recognized",
    UnknownReason.PARSE_ERROR: "The file has a syntax error",
    UnknownReason.NO_ACCESS: "There is no permission to read it",
    UnknownReason.NOT_READ_IN_FULL: "It was not read in full",
}
KIND_WORDS = {"mcp_server": "MCP server", "plugin": "plugin", "skill": "skill"}
# A card's icon: lucide names the page has (icons.js), or a client's mark.
KIND_ICONS = {"mcp_server": "server", "plugin": "puzzle", "skill": "sparkles"}
# Items with exactly the same words fold into one row from this many on (overview.js, FOLD_FROM,
# has the same number).
FOLD_FROM = 4
# What the gateway is and what a move changes for the agents, not a fault: a server outside the
# gateway is a normal setup.
GATEWAY_IS = (
    "The Kitden gateway is one entry in each client that reaches these servers for it: your "
    "agents keep their tools, and you turn each tool on or off once, for every agent."
)
NOT_CONNECTED = "Not connected to the gateway yet."


def _card(id, group, icon, name, line, clients, action, block) -> dict:
    """One card: its group ("attention" or "improve"), icon, name, one line, the clients it is
    about, its one action (or None) and what the "Your setup" map focuses for it."""
    return {
        "id": id,
        "group": group,
        "icon": icon,
        "name": name,
        "line": line,
        "clients": clients,
        "action": action,
        "focus": {"clients": clients, "block": block},
    }


def unreadable_cards(inventory) -> list[dict]:
    """A card per file Kitden could not read. Its line says where the file is (a project's
    folder name, or the client's own settings), and "Copy path" gives the path: main pages show
    no path. A place several clients could not read (Cursor also reads Claude Code's and the
    shared skills folders) is one card that names each of them, by its first problem."""
    cards = []
    projects = sorted((p.path for p in inventory.projects), key=len, reverse=True)
    places: dict[str, list] = {}
    for problem in inventory.problems:
        owner = str(problem.owner_client)
        where = str(problem.path or CLIENT_WORDS.get(owner, owner))
        places.setdefault(where, []).append(problem)
    for where, found in places.items():
        problem = found[0]
        owners = sorted({str(p.owner_client) for p in found}, key=client_order)
        why = READ_PROBLEMS.get(problem.unknown_reason, "It could not be read")
        client = join_words([CLIENT_WORDS.get(o, o) for o in owners])
        title = f"Could not read {Path(str(where)).name}"
        path = str(problem.path) if problem.path else None
        project = next((p for p in projects if path and path.startswith(p.rstrip("/") + "/")), None)
        place = f"project {Path(project).name}" if project else f"your {client} settings"
        why = why[0].lower() + why[1:]
        text = f"In {place}: {why}, so items from {client} may be missing or wrong."
        clients = [o for o in owners if o in CLIENTS]
        card_id = _hash("unreadable", where)
        action = {"label": "Copy path", "copy": path} if path else None
        cards.append(_card(card_id, "attention", "file-text", title, text, clients, action, None))
    return cards


def _gateway_unreadable() -> dict:
    """Kitden cannot read its own gateway settings: they read as empty, so the page says so
    instead of showing an empty gateway (local_gateway/settings.py `load_settings`)."""
    line = f"Kitden can't read {SETTINGS_FILE}, so the gateway's servers and rules are not known."
    name = "Could not read the Kitden gateway settings"
    card_id = _hash("unreadable", SETTINGS_FILE)
    return _card(card_id, "attention", "file-text", name, line, [], None, "gateway")


def _untested(inventory) -> list[dict]:
    cards = []
    for client in inventory.clients:
        if client.version and not client.version_supported:
            tested = MINIMUM_VERSIONS.get(client.id, "a newer version")
            title = f"{client.display_name} {client.version} is not tested"
            text = f"Tested from {tested}, so some items may be missing or wrong."
            icon = {"client": client.id}
            card_id = _hash("version", client.id)
            card = _card(card_id, "attention", icon, title, text, [client.id], None, None)
            cards.append(card)
    return cards


def _duplicates(inventory, findings) -> list[dict]:
    """One card per item that loads twice, naming every client where it does. "Keep one…" opens
    the first copy, by kind and full name, as the page's address does (`sel`): a choice is
    needed, so it adds no change itself. An MCP server opens on the Gateway, the rest in the
    Library."""
    by_id = {i.id: i for i in inventory.items}
    groups: dict[tuple, dict] = {}
    for finding in findings:
        if finding.type is not FindingType.DUPLICATE_IN_CLIENT:
            continue
        items = [by_id[i] for i in finding.items if i in by_id]
        if not items:
            continue
        key = (str(items[0].kind), base_name(items[0]))
        group = groups.setdefault(
            key, {"clients": set(), "copies": 0, "name": items[0].name, "why": [], "keep": True}
        )
        group["clients"].add(finding.client)
        group["copies"] = max(group["copies"], len(items))
        # The Library's own rule (copy_choices): Keep one only where no client loses it, and
        # only when each client the card names has a copy to keep ("keep one" is then true).
        if items[0].kind is not ItemKind.MCP_SERVER:
            choices = copy_choices(inventory, items, finding.client)
            group["keep"] &= any(row["keep"] for row in choices["list"])
            if "why" in choices:
                group["why"].append(choices["why"])
    cards = []
    for (kind, name), group in groups.items():
        clients = sorted(group["clients"], key=client_order)
        copies = group["copies"]
        many = "Two" if copies == 2 else copies
        server = kind == str(ItemKind.MCP_SERVER)
        block = "gateway" if server else "library"
        icon = KIND_ICONS.get(kind, "puzzle")
        card_id = _hash("duplicate", kind, name)
        if not group["keep"]:
            # No copy to keep (not the plain case, or a client would lose it): nothing to press,
            # and the reason when there is one.
            where = join_words([CLIENT_WORDS[c] for c in clients])
            text = " ".join([f"{many} copies load in {where}.", *group["why"][:1]])
            cards.append(_card(card_id, "improve", icon, name, text, clients, None, block))
            continue
        text = f"{many} copies of one {KIND_WORDS.get(kind, kind)} load; keep one."
        go = {"view": "gateway" if server else "library", "sel": f"{kind}:{group['name']}"}
        action = {"label": "Keep one…", "go": go}
        cards.append(_card(card_id, "attention", icon, name, text, clients, action, block))
    return sorted(cards, key=lambda c: (c["name"], [client_order(x) for x in c["clients"]]))


def _old_entries(inventory) -> list[dict]:
    """One card for entries the working version (agentsetup) added (feature 002), or `kitden`
    entries whose program is gone. "Update"
    adds the Agents page's update of all of them (agents.js `update`) to the tray."""
    old = [s for s in setup_server_state(inventory) if s["item"]]
    if not old:
        return []
    ids = [s["client"] for s in old]
    where = join_words([CLIENT_WORDS[c] for c in ids])
    one = len(ids) == 1
    it = "it" if one else "them"
    title = f"Old Kitden {'entry' if one else 'entries'} in {where}"
    if all(s.get("moved") for s in old):
        # Their program is gone: Kitden moved between uv and Homebrew, or was removed.
        gone = "Its program is gone" if one else "Their program is gone"
        text = (
            f"{gone}: Kitden was moved or removed. Update {it} so {where} "
            f"{'starts' if one else 'start'} this Kitden."
        )
    else:
        text = (
            f"The working version, agentsetup, made {it}; update {it} so {where} "
            f"{'starts' if one else 'start'} kitden."
        )
    targets = [{"item": s["item"]} for s in old]
    body = {"action": SETUP_SERVER_UPDATE, "targets": targets, "params": {}}
    action = {"label": "Update", "body": body}
    card_id = _hash("old-entries", where)
    return [_card(card_id, "attention", "house", title, text, ids, action, "gateway")]


def _came_back(back: list[dict]) -> list[dict]:
    """A card per server a change took out of a client that is back there now (changes_view.py
    `came_back`): an app, or something else, wrote it again. "Open in Gateway" opens it there."""
    cards = []
    for server in back:
        name, client, app = server["name"], server["client"], server["app"]
        title = BACK_IN.format(name=name, client=CLIENT_WORDS.get(client, client))
        line = BACK_BY_APP.format(app=app) if app else BACK_BY_OTHER
        # Its entries outside the gateway, also when the gateway holds a server of that name.
        go = {"view": "gateway", "sel": f"direct:{name}"}
        action = {"label": "Open in Gateway", "go": go}
        card_id = _hash("came-back", client, name)
        cards.append(
            _card(card_id, "attention", "server", title, line, [client], action, "gateway")
        )
    return cards


def skill_list_cards(clients: list[dict]) -> list[dict]:
    """A card per client whose last chat did not fit its skill list (the Context page's lamp is
    "warn"; Cursor never is). Its button is Context's suggested limit, for the tray, with its
    cost in the line; with none, "Open in Context" opens Context on that client."""
    cards = []
    for card in clients:
        misfit = card["lamp"] == "warn" and card["windows"][0]["result"]["misfit"]
        if not misfit:
            continue
        client, n = card["client"], misfit["n"]
        word = CLIENT_WORDS.get(client, client)
        skills = "1 skill" if n == 1 else f"{n} skills"
        were = "was" if n == 1 else "were"
        line = CONTEXT_CARD_LINES[misfit["kind"]].format(skills=skills, were=were, client=word)
        action = _open_in_context(client)
        title = SKILL_LIST_IN.format(client=word)
        card_id = _hash("context", client)
        kind = (card.get("fact") or {}).get("chat_kind")
        limit = card.get("limit") or {}
        offer = limit.get("offer")
        # Changed since that chat, and by Kitden's estimate everything fits now (a new limit was
        # applied, or skills turned off): Context's words, and nothing more to do but a new chat.
        now = card.get("now")
        if now is not None and now.get("misfit") is None and card.get("changed"):
            line = card["changed"][0]
            cards.append(
                _card(
                    card_id,
                    "improve",
                    "gauge",
                    title,
                    _whose(line, kind),
                    [client],
                    action,
                    "library",
                )
            )
            continue
        # Changed since, with no new limit to offer (the largest share was set): Context's words,
        # what the next chat gets (round 4, B1).
        if card.get("changed") and not offer:
            line = " ".join(card["changed"])
            cards.append(
                _card(
                    card_id,
                    "attention",
                    "gauge",
                    title,
                    _whose(line, kind),
                    [client],
                    action,
                    "library",
                )
            )
            continue
        # The cheapest fix, when Context offers one: its new limit, one press away, at its cost.
        # With none, the reason Context gives.
        if not offer and limit.get("why"):
            line = f"{line}. {limit['why']}"
        if offer:
            param = card["limit"].get("param") or "fraction"
            params = {param: offer[param]}
            body = {"action": SKILL_LIMIT, "targets": [{"client": client}], "params": params}
            action = {"label": offer["label"], "body": body}
            cost = offer["cost"][0].lower() + offer["cost"][1:]
            # The largest share, when none fits them all, says what it still leaves.
            leaves = offer.get("leaves")
            some = OFFER_LEAVES_ABOUT if offer.get("about") else OFFER_LEAVES
            fits = some.format(n=leaves) if leaves else OFFER_FITS
            # Codex's top limit, which still cuts descriptions short: Context's own sentence
            # (round 5, N2).
            if offer.get("top"):
                line = f"{line}. {offer['say']}. {offer['cost']}."
            else:
                line = f"{line}. {offer['label']} {fits}: {cost}."
        cards.append(
            _card(
                card_id,
                "attention",
                "gauge",
                title,
                _whose(line, kind),
                [client],
                action,
                "library",
            )
        )
    return cards


def skill_list_page_cards(clients: list[dict]) -> list[dict]:
    """The skill list cards as the Overview page shows them. Their one press opens Context on the
    client and shows the skills the last chat cut (`reveal`, with that chat's id so Context can
    tell a newer chat); the limit and its cost stay on Context. When the setup changed after that
    chat, or the count names no skills Context can show, the card stays as `skill_list_cards`
    makes it, with "Open in Context". The MCP answers and the scan read `skill_list_cards`."""
    by_client = {c["client"]: c for c in clients}
    cards = []
    for card in skill_list_cards(clients):
        context = by_client[card["clients"][0]]
        offer = (context.get("limit") or {}).get("offer")
        now = context.get("now")
        fits = now is not None and now.get("misfit") is None
        # Changed since that chat with nothing new to offer: skill_list_cards says Context's words.
        if context.get("changed") and (fits or not offer):
            cards.append(card)
            continue
        cards.append(card | _lead_to_skills(context))
    return cards


def _affected(result: dict) -> list[str]:
    """The skills a last chat cut, by key, each once: those its count names (the first link of a
    result with a misfit, context_view `_claude_result` and `_codex_result`), and the ones Codex
    cut short (`kept`) when it also left some out. Empty when the count's link does not name
    every skill it counts (Codex removed every description: no link)."""
    misfit, links = result["misfit"], result.get("links") or []
    named = list(dict.fromkeys(links[0]["skills"])) if links else []
    if len(named) != misfit["n"]:
        return []
    return list(dict.fromkeys([*named, *(result.get("kept") or {})]))


def _lead_to_skills(context: dict) -> dict:
    """The page card's line and action for a client's last chat that did not fit: how many skills
    and what happened to them, and "See 4 skills"; or "Open in Context" with Context's reason
    when the count names no skills to show."""
    client = context["client"]
    result = context["windows"][0]["result"]
    misfit = result["misfit"]
    keys = _affected(result)
    n = misfit["n"]
    # Codex left some out and cut more short: both, each skill counted once.
    cut = max(0, len(keys) - n)
    skills = "1 skill" if n == 1 else f"{n} skills"
    were = "was" if n == 1 else "were"
    # Codex cut every description to nothing: its verdict has no link, and says the agent saw
    # only the names.
    kind = "name" if misfit["kind"] == "cut" and not result.get("links") else misfit["kind"]
    # Left some out: by Codex's rule every other description went too (rules.codex_rule), as
    # Context says; a log that kept part of one says shortened.
    if cut:
        kind = "both_cut" if any((result.get("kept") or {}).values()) else "both"
    said = OVERVIEW_CARD_LINES[kind]
    line = said.format(skills=skills, were=were, cut=cut)
    whose = (context.get("fact") or {}).get("chat_kind")
    limit = context.get("limit") or {}
    if not keys:
        if limit.get("why") and not limit.get("offer"):
            line = f"{line} {limit['why']}"
        return {"line": _whose(line, whose), "action": _open_in_context(client)}
    label = SEE_SKILLS[0] if len(keys) == 1 else SEE_SKILLS[1].format(n=len(keys))
    chat = (context.get("chat") or {}).get("id")
    go = _open_in_context(client)["go"]
    action = {"label": label, "go": go, "reveal": {"chat": chat}}
    return {"line": _whose(line, whose), "action": action}


def _open_in_context(client: str) -> dict:
    """The button that opens Context on a client."""
    return {"label": "Open in Context", "go": {"view": "context", "sel": f"client:{client}"}}


def tool_cards(clients: list[dict]) -> list[dict]:
    """Per client, from the Context page's `tools` (Claude Code only): a card when its last chat
    had tool search off and sent every MCP tool in full (`search`, `full`), then a card when MCP
    servers did not connect (`failed`), each server with its reason."""
    cards = []
    for card in clients:
        tools = card.get("tools") or {}
        client = card["client"]
        word = CLIENT_WORDS.get(client, client)
        full = tools.get("full")
        if tools.get("search") == "off" and full and full["n"]:
            n = full["n"]
            title = TOOLS_FULL_TITLE[0] if n == 1 else TOOLS_FULL_TITLE[1].format(n=n)
            line = TOOLS_FULL_LINE.format(client=word, chars=f"{full['chars']:,}")
            card_id, action = _hash("tools-full", client), _open_in_context(client)
            cards.append(
                _card(card_id, "attention", "plug", title, line, [client], action, "gateway")
            )
        failed = tools.get("failed")
        if not failed:
            continue
        n = len(failed)
        said = [f"{s['name']} {TOOLS_FAILED_WHY[s['why']]}" for s in failed]
        servers = ", ".join(said[:3])
        if n > 3:
            servers = TOOLS_FAILED_MORE.format(servers=servers, n=n - 3)
        line = TOOLS_FAILED_LINE.format(client=word, servers=servers)
        title = TOOLS_FAILED_TITLE[0] if n == 1 else TOOLS_FAILED_TITLE[1].format(n=n)
        card_id = _hash("tools-failed", client)
        cards.append(_card(card_id, "attention", "server", title, line, [client], None, "gateway"))
    return cards


def _whose(line: str, kind: str | None) -> str:
    """The card's line, and whose chat it was when it was not the user's."""
    said = CHAT_KIND_LINE.get(kind or "")
    if said is None:
        return line
    return f"{line} {said}" if line.endswith(".") else f"{line}. {said}"


# The name and line of a folded row, by kind. Copies with one to keep and copies with none are two
# kinds: the first need a choice, the others ask for nothing.
FOLDS = {
    "duplicate": ("{n} {things} load more than once", "Each has a copy you can keep."),
    "duplicate-stays": (
        "{n} {things} load more than once",
        "Kitden has no safe removal for these.",
    ),
    "unreadable": ("Could not read {n} files", "Items from them may be missing or wrong."),
}


def _fold(cards: list[dict], kind: str) -> list[dict]:
    """FOLD_FROM or more cards of one kind, all of one group, are one row in that group that
    holds them (`cards`): its "Show" opens and closes the list right under it, so one kind cannot
    push the rest down."""
    if len(cards) < FOLD_FROM:
        return cards
    name, line = FOLDS[kind]
    icons = {c["icon"] for c in cards}
    things = {"sparkles": "skills", "puzzle": "plugins", "server": "servers"}
    thing = things.get(next(iter(icons)), "items") if len(icons) == 1 else "items"
    clients = sorted({x for c in cards for x in c["clients"]}, key=client_order)
    blocks = {c["focus"]["block"] for c in cards}
    block = blocks.pop() if len(blocks) == 1 else None
    title = name.format(n=len(cards), things=thing)
    icon = cards[0]["icon"] if len(icons) == 1 else "layers"
    action = {"label": "Show", "fold": True}
    group = cards[0]["group"]
    row = _card(_hash("fold", kind), group, icon, title, line, clients, action, block)
    return [row | {"cards": cards}]


def _move_ins(groups: dict) -> list[dict]:
    """One card for the servers outside the Kitden gateway that a move can take, as the
    Gateway's "Move in…" offers them (gateway-details.js `movesTo`): rows with entries Kitden
    can remove and nothing that makes the move refuse them. It counts those rows, as many as the
    List's Move in… buttons (a remote and a local server of one name are two). Its line says
    what the gateway is; its button opens the Gateway's List at the outside group."""
    rows = [r for g in ("move", "local") for r in groups[g] if r["items"] and not r["stays"]]
    if not rows:
        return []
    clients = sorted({c for row in rows for c in row["columns"]}, key=client_order)
    n = len(rows)
    name = f"{n} {'server' if n == 1 else 'servers'} can move into the gateway"
    go = {"view": "gateway", "sel": "group:outside", "mode": "list"}
    action = {"label": "Open in Gateway", "go": go}
    card_id = _hash("move-in")
    return [_card(card_id, "improve", "server", name, GATEWAY_IS, clients, action, "gateway")]


def _connects(inventory) -> list[dict]:
    """A card per client the Kitden gateway does not reach yet, with the Gateway's own change
    that connects it (gateway-details.js `connectBody`): its `kitden` entry is added, or turned
    back on where its docs name the switch. A client with an old entry gets the update instead
    (`_old_entries`); one that is not on this Mac gets none."""
    cards = []
    for entry in setup_server_state(inventory):
        client = entry["client"]
        if entry["state"] == "missing":
            body = {"action": SETUP_SERVER, "targets": [{"client": client}], "params": {}}
        elif entry["state"] == "added" and entry["enabled"] is False and client in ENABLE_KEYS:
            body = {"action": SETUP_SERVER_ENABLE, "targets": [{"client": client}], "params": {}}
        else:
            continue
        action = {"label": "Connect", "body": body}
        name, icon, card_id = CLIENT_WORDS[client], {"client": client}, _hash("connect", client)
        card = _card(card_id, "improve", icon, name, NOT_CONNECTED, [client], action, "gateway")
        cards.append(card)
    return cards


def _setup_map(inventory, adapters, project, held, rows, unread=False) -> dict:
    """The small "Your setup" map: the clients (`on`: found on this Mac), the Kitden gateway's
    servers and tools, the Library's plugins and skills, which client reaches which, and how many
    projects (the project `rows`). While the gateway settings cannot be read (`unread`) its counts
    are not known (None)."""
    clients = [c for c in inventory.clients if c.id in CLIENTS and c.status is not ClientStatus.OFF]
    found = found_clients(inventory)
    shown = library_map(inventory, adapters, project)
    items = [i for g in shown["groups"] for i in g["items"]]
    states = {s["client"]: s for s in setup_server_state(inventory)}
    links = []
    for client in (c.id for c in clients if c.id in found):
        if kitden_on(states[client]):
            links.append({"client": client, "to": "gateway"})
        if any(i["by"].get(client) == "on" for i in items):
            links.append({"client": client, "to": "library"})
    return {
        "clients": [
            {
                "id": c.id,
                "name": c.display_name,
                "version": c.version,
                "tested": c.version_supported,
                "on": c.id in found,
            }
            for c in clients
        ],
        "gateway": {
            "servers": None if unread else len(held or []),
            "tools": None if unread else sum(s.get("tools") or 0 for s in held or []),
            "unread": unread,
        },
        "library": {
            "plugins": sum(i["kind"] == "plugin" for i in items),
            "skills": sum(i["kind"] == "skill" for i in items),
        },
        "links": links,
        "projects": len(rows),
    }


def note_count(findings: Sequence[Any]) -> int:
    """The rows the folded notes draw, of findings or anything with their `names` and `type`.
    An item is one name of one kind (a skill and a server of one name are two items); the
    words of its notes are its distinct note types, in the order they come. Items with the same
    words (FOLD_FROM or more of them) are one row; every other item has a row of its own
    (overview.js `noteRows`)."""
    words: dict[tuple[str, str], list[str]] = {}
    for finding in findings:
        kinds = getattr(finding, "kinds", ()) or ()
        keys = [(kinds[at] if at < len(kinds) else "", n) for at, n in enumerate(finding.names)]
        for key in dict.fromkeys(keys):
            seen = words.setdefault(key, [])
            if str(finding.type) not in seen:
                seen.append(str(finding.type))
    same = Counter(tuple(w) for w in words.values())
    return sum(1 if n >= FOLD_FROM else n for n in same.values())


# Findings that are not notes: the page's own cards (a skill list that did not fit, a file Kitden
# could not read), and a server outside the gateway, which the "can move" card counts.
NOT_NOTES = ("skill_list", "unreadable", "bypasses_gateway")


def notes(findings: Sequence[Any]) -> int:
    """How many notes the page lists ("Show 4 notes"): the info findings that are notes, folded
    (`note_count`). The page, the scan and the MCP answers all count them here."""
    return note_count(
        [f for f in findings if str(f.severity) == "info" and str(f.type) not in NOT_NOTES]
    )


def overview(
    inventory,
    project: str | None,
    held: list[dict] | None = None,
    adapters: dict | None = None,
    problem: str | None = None,
    came_back: list[dict] | None = None,
    context_cards: list[dict] | None = None,
    setups: dict[str, str] | None = None,
    rows: list[ProjectRow] | None = None,
) -> dict:
    """The Overview page's `cards`, `notes` (how many rows the folded notes draw), `map` (the
    "Your setup" map) and `counts` (for the lede). `held` are the servers the Kitden gateway
    holds (None: no Kitden gateway here), `adapters` the clients' adapters, for the Library's
    counts, `problem`
    why the Kitden gateway settings could not be read (None: they could), and `came_back` the
    servers a change took out of a client that are back there now (changes_view.py), and
    `context_cards` the Context page's client cards (context_view.py), and `setups` which
    server each held name is (held_setups), and `rows` the short project list (None: the
    project_rows of the inventory)."""
    findings = find_findings(inventory, project)
    # What hurts most comes first: a skill list that cut skills costs every chat; a change that
    # came undone, Kitden not starting in a client, and files it cannot read come next; a copy
    # that loads twice last. Many cards of one kind fold into one row (`_fold`).
    copies = _duplicates(inventory, findings)
    cards = (
        skill_list_page_cards(list(context_cards or []))
        + _came_back(came_back or [])
        + tool_cards(list(context_cards or []))
        + _old_entries(inventory)
        + _fold(unreadable_cards(inventory), "unreadable")
        + ([_gateway_unreadable()] if problem else [])
        + _untested(inventory)
        + _fold([c for c in copies if c["group"] == "attention"], "duplicate")
        + _fold([c for c in copies if c["group"] == "improve"], "duplicate-stays")
    )
    # Servers outside the gateway and clients not connected are options, not problems. The rows
    # are the Gateway page's, so a server in two clients is one card. Nothing moves into the
    # gateway when Kitden cannot read its settings.
    if held is not None and not problem:
        groups = gateway_view(inventory, project, kitden=held, setups=setups)["groups"]
        cards += _move_ins(groups)
    if held and not problem:
        cards += _connects(inventory)

    if rows is None:
        rows = project_rows(inventory)
    setup = _setup_map(inventory, adapters or {}, project, held, rows, bool(problem))
    return {
        "cards": cards,
        "notes": notes(findings),
        "map": setup,
        "counts": {
            # The cards the page shows under Needs attention: a folded row is one (round 4, B3).
            "attention": sum(c["group"] == "attention" for c in cards),
            # The map's clients: the Desktop Code tab counts as Claude Code.
            "clients": sum(c["on"] for c in setup["clients"]),
            "projects": len(rows),
        },
    }
