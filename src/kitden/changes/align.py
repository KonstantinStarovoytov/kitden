"""Add what one client loads in a project and another client lacks, in one review (spec 3.5).
Under All projects: the plugins and skills one client has for all projects and another lacks.

Each add is built by the same step builders as a single add from the Library.
"""

from pathlib import Path

from kitden.changes.actions import (
    add_server_steps,
    folder_readers,
    install_steps,
    places_problem,
)
from kitden.clients.base import SETUP_NAME, ClientAdapter, is_built_in, is_direct_entry
from kitden.model import CLIENT_WORDS, CLIENTS, Item, ItemKind, Scope, Step
from kitden.views.catalog import catalog
from kitden.views.effective import effective_view
from kitden.views.findings import base_name
from kitden.views.load_map import row_key
from kitden.views.match import Copies, is_compared, odd_sources, plugin_copies
from kitden.views.skills import (
    project_refusals,
    read_skill,
    skill_catalog,
    skill_loads,
    skills_by_path,
)
from kitden.views.words import SOURCE_BUILT_IN_CODEX, join_words, times

KINDS = (ItemKind.MCP_SERVER, ItemKind.PLUGIN, ItemKind.SKILL)
# Under All projects MCP servers are left to the Gateway.
ALL_KINDS = (ItemKind.PLUGIN, ItemKind.SKILL)
NO_OFFER = "not in a marketplace on this computer"
# Cursor loads Claude Code's user plugins (Include Third-Party Plugins and the import on), so it
# has no plugin of its own to get; Add missing puts a Claude Code plugin into the project.
CURSOR_VIA = "Cursor loads Claude Code's plugins only when they are for all projects"


def _is_source(item: Item, client: str) -> bool:
    """An item `client` loads that another client can get a copy of."""
    if item.kind is ItemKind.MCP_SERVER:
        return is_direct_entry(item, client, {Scope.USER}) and item.name != SETUP_NAME
    if item.scope not in (Scope.USER, Scope.PROJECT):
        return False
    if item.kind is ItemKind.PLUGIN:
        return "@" in item.name
    # A skill in the client's own folder; ~/.agents/skills is Cursor's own folder too. One of
    # Codex's own skills goes to no other client.
    own = item.source.owner_client in (client, "shared") and not is_built_in(item)
    return own and item.source.link_path is None and item.source.path is not None


def _skipped(kind: ItemKind, client: str, project: str | None) -> bool:
    """Under All projects Cursor neither gets nor gives a plugin. It gets none because it adds
    plugins only in its own window (D26). It gives none because its marketplaces live in the
    Cursor account: Kitden knows no source another client could install its plugins from."""
    return project is None and kind is ItemKind.PLUGIN and client == "cursor"


def _place(item: Item, client: str, adapters: dict[str, ClientAdapter], project: str | None) -> str:
    """Where the add goes: "project" when the client can load it from the project, else "all".
    An MCP entry and a Codex plugin are for all projects; Codex reads a project's skills only
    when it trusts the project. Under All projects (`project` None) every add is for all."""
    if project is None or item.kind is ItemKind.MCP_SERVER:
        return "all"
    if item.kind is ItemKind.PLUGIN:
        return "project" if client == "claude_code" else "all"
    codex = adapters.get("codex")
    if client == "codex" and codex is not None and not codex.trusts(project):
        return "all"
    return "project"


def _build(
    item: Item,
    client: str,
    place: str,
    adapters: dict[str, ClientAdapter],
    offers: dict[str, dict],
    found: set[str],
    project: str | None,
    imports: bool,
) -> list[Step]:
    """The steps of one add, as the single add makes them. Raises ValueError with the reason
    when the client cannot get it. `imports`: Cursor loads Claude Code's plugins."""
    into = project if place == "project" else None
    if item.kind is ItemKind.MCP_SERVER:
        return add_server_steps(adapters, item, [client])
    if item.kind is ItemKind.PLUGIN:
        offer = offers.get(item.name)
        if offer is None:
            raise ValueError(NO_OFFER)
        if client == "cursor" and imports:
            raise ValueError(CURSOR_VIA)
        if client not in offer["routes"]:
            raise ValueError(f"{CLIENT_WORDS[client]} cannot get it")
        return install_steps(adapters, offer, [client], into)
    folder = Path(item.source.path or "").parent
    if not read_skill(folder)["self_contained"]:
        raise ValueError("needs the rest of its plugin")
    readers = folder_readers(client, adapters, found, into)
    return [adapters[client].skill_copy_step(folder, readers, into)]


def _not_same(views: dict[str, list[Item]], copies: Copies) -> list[dict]:
    """Names a client loads from another source than the others (match.py): a plugin from
    another marketplace, a skill with other files, an MCP server with another command or
    address. A copy with the same files is the same skill."""
    sources: dict[tuple, dict[str, list[Item]]] = {}
    for client, items in views.items():
        for item in items:
            if is_compared(item):
                key = (item.kind, base_name(item))
                sources.setdefault(key, {}).setdefault(client, []).append(item)
    out = []
    for (kind, name), by_client in sources.items():
        if odd_sources(by_client, copies):
            clients = [c for c in CLIENTS if c in by_client]
            out.append({"kind": kind.value, "name": name, "clients": clients})
    return sorted(out, key=lambda n: (KINDS.index(ItemKind(n["kind"])), n["name"]))


def align_steps(
    inventory,
    adapters: dict[str, ClientAdapter],
    project: str | None,
    found: set[str],
    chosen: list[str] | None,
    pair: set[str] | None = None,
) -> tuple[list[Step], dict]:
    """Every plugin, skill and MCP server one found client loads in `project` and another
    lacks, as candidates; the steps add the chosen ones. With `project` None (All projects):
    the plugins and skills one client has for all projects and another lacks, each added for
    all projects. Names match exactly. A client that has an item turned off keeps it off: it is
    not offered. With `chosen` None, an add that makes a duplicate (a name in another case,
    here or earlier in the list, a skill a reader already has, or under All projects one the
    client has in some project) is unchecked.

    `pair` (the map): only the plugins and skills of these two clients. With a project every
    add goes into it, never to all projects; one the client could take, but not in this project,
    is no candidate and stands in `held` with the reason."""
    # The map compares plugins and skills in one pair. Keep every reader of a shared
    # folder in the duplicate checks and in the preview, even outside that pair.
    readers_found = [c for c in CLIENTS if c in found and c in adapters]
    if pair is not None and (len(pair) != 2 or not pair.issubset(readers_found)):
        raise ValueError("Choose two available clients.")
    kinds = KINDS if project and pair is None else ALL_KINDS
    clients = [c for c in readers_found if pair is None or c in pair]
    views = {
        c: [i for i in effective_view(inventory, c, project).items if i.kind in kinds]
        for c in clients
    }
    has: dict[str, set] = {
        c: {
            (i.kind, base_name(i))
            for i in inventory.items
            # Codex's own skill is another skill than yours of its name (as on the List).
            if i.client == c and i.project in (None, project) and not is_built_in(i)
        }
        for c in readers_found
    }
    # Under All projects: what a client has only in some project, by the first such folder. An
    # all-projects copy for it would load twice there, so it starts unchecked.
    elsewhere: dict[str, dict[tuple, str]] = {c: {} for c in clients}
    if project is None:
        for item in sorted(inventory.items, key=lambda i: i.project or ""):
            if item.client in elsewhere and item.project is not None and item.kind in kinds:
                elsewhere[item.client].setdefault((item.kind, base_name(item)), item.project)
    # Skills a client loads from a plugin the scan does not list (Codex and Cursor plugins).
    rows = skill_catalog(inventory, adapters)
    by_path = skills_by_path(rows)
    for skill in rows:
        if skill["from"] == SOURCE_BUILT_IN_CODEX:
            continue
        for client in skill["installed"]:
            if client in has:
                has[client].add((ItemKind.SKILL, skill["name"]))
    offers = {o["id"]: o for o in catalog(inventory, adapters)}
    cursor = adapters.get("cursor")
    claude = adapters.get("claude_code")
    near = claude is None or claude.reaches_cursor(ItemKind.PLUGIN)
    imports = (
        "cursor" in clients and cursor is not None and near and cursor.imports_claude_plugins()
    )

    refused = project_refusals(adapters, project, readers_found) if pair is not None else {}
    candidates: list[dict] = []
    held: list[dict] = []
    built: list[list[Step]] = []
    left_out: list[dict] = []
    seen: set[tuple] = set()
    # Whether an add would leave the project never depends on the item: asked once for each.
    problems: dict[tuple, str | None] = {}  # (client, kind) -> why it cannot go there, or None
    firsts: dict[tuple, str] = {}  # (kind, client, name in lower case) -> the first name added
    for source in clients:
        for kind in kinds:
            if _skipped(kind, source, project):
                continue
            items = sorted(
                (i for i in views[source] if i.kind is kind and _is_source(i, source)),
                key=lambda i: i.name,
            )
            for item in items:
                for client in clients:
                    key = (kind, base_name(item), client)
                    if client == source or key in seen or key[:2] in has[client]:
                        continue
                    if _skipped(kind, client, project):  # Cursor gets no plugin here
                        continue
                    seen.add(key)
                    why_not = refused.get(kind.value, {}).get(client)
                    if pair is None or project is None:
                        place = _place(item, client, adapters, project)
                    else:
                        # A refused add is built for all projects only to learn whether the
                        # client could take it at all; its steps are thrown away.
                        place = "all" if why_not else "project"
                    try:
                        steps = _build(
                            item, client, place, adapters, offers, found, project, imports
                        )
                        if (client, kind) not in problems:
                            problems[client, kind] = places_problem(adapters, found, steps)
                        if problem := problems[client, kind]:
                            raise ValueError(problem)
                    except ValueError as error:
                        why = {"name": item.name, "why": str(error)}
                        if why not in left_out:
                            left_out.append(why)
                        continue
                    if why_not:
                        held.append(
                            {"row": row_key(item), "from": source, "to": client, "why": why_not}
                        )
                        continue
                    # The map groups copies by row. A pick must still refer to the same
                    # source folder when the user opens the preview.
                    pick = (
                        f"{kind.value}:{item.name}:{client}"
                        if pair is None
                        else f"{item.id}:{client}"
                    )
                    # Names match exactly; one that differs only in case is said, not merged.
                    alike = sorted(
                        n
                        for k, n in has[client]
                        if k is kind and n != key[1] and n.lower() == key[1].lower()
                    )
                    # A skill copy reaches every client that reads its folder (folder_readers);
                    # one that already has the skill would load it more than once, counted as
                    # the "+" preview counts (round 4, B5).
                    readers = [r for s in steps if s.copy is not None for r in s.copy.readers]
                    duplicates = [
                        r for r in dict.fromkeys(readers) if r != client and key[:2] in has[r]
                    ]
                    loads = skill_loads(inventory, steps, by_path) if duplicates else {}
                    more: dict[int, list[str]] = {}
                    for r in duplicates:
                        n = max(2, loads.get(r, {}).get(item.name, 0))
                        more.setdefault(n, []).append(CLIENT_WORDS[r])
                    notes = []
                    if alike:
                        who = CLIENT_WORDS[client]
                        notes.append(f"{who} already has {alike[0]}; this adds {key[1]} beside it.")
                    # Two adds for one client whose names differ only in case: the first stays.
                    first = firsts.setdefault((kind, client, key[1].lower()), key[1])
                    if first != key[1] and not alike:
                        notes.append(f"This list also adds {first}; this adds {key[1]} beside it.")
                    for n, who in more.items():
                        notes.append(f"{join_words(who)} would load it {times(n)}.")
                    if key[:2] in elsewhere[client]:
                        folder = Path(elsewhere[client][key[:2]]).name
                        who = CLIENT_WORDS[client]
                        notes.append(f"{who} has it in {folder}; this adds a second copy there.")
                    # Such an add makes a duplicate: it starts unchecked.
                    default = not notes
                    candidates.append(
                        {
                            "key": pick,
                            **({"row": row_key(item)} if pair is not None else {}),
                            "kind": kind.value,
                            "name": item.name,
                            "from": source,
                            "to": client,
                            "place": place,
                            "note": " ".join(notes) or None,
                            "chosen": default if chosen is None else pick in chosen,
                        }
                    )
                    built.append(steps)

    if (
        pair is not None
        and chosen is not None
        and set(chosen) != {c["key"] for c in candidates if c["chosen"]}
    ):
        raise ValueError("The comparison changed. Compare the clients again.")
    steps: list[Step] = []
    marketplaces: set[tuple] = set()
    # A skill -> the clients a copy made here reaches, and that copy's place.
    reached: dict[str, tuple[list[str], str]] = {}
    for candidate, add in zip(candidates, built, strict=True):
        if not candidate["chosen"]:
            continue
        readers, place = reached.get(candidate["name"], ([], ""))
        if candidate["kind"] == "skill" and candidate["to"] in readers:
            candidate["place"] = place  # it loads the copy made for another client
            continue
        for step in add:
            if step.copy is not None:
                reached[candidate["name"]] = (step.copy.readers, candidate["place"])
            # A plugin's marketplace is added once per client; its own step has no "@".
            if candidate["kind"] == "plugin" and "@" not in step.name:
                if (step.client, step.name) in marketplaces:
                    continue
                marketplaces.add((step.client, step.name))
            steps.append(step)
    not_same = _not_same(views, plugin_copies(inventory))
    listing = {"candidates": candidates, "not_same": not_same, "left_out": left_out}
    if pair is not None:
        listing["held"] = held
    if not candidates and not held:
        where = f" in {Path(project).name}" if project else ""
        raise ValueError(f"Nothing is missing{where}.")
    # The first review may check nothing (every add makes a duplicate); it still lists them.
    if not steps and chosen is not None:
        raise ValueError("Choose at least one item.")
    return steps, listing
