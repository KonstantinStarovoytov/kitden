"""The Library map: clients, then plugins and skills by where they come from, then what a plugin
holds (spec Part 5.3).

Only what is on this computer and present in some client shows: a marketplace plugin no client
has is left out. A plugin Claude Code keeps in the account has no card: it is a line of Claude
Code's entry (`account`). A plugin's parts are read from its installed folder and follow the
plugin, so the map never says "N of M on". Paths are only under `technical`, and in a client's
`unread` when two files of one name could not be read.
"""

import os
from pathlib import Path
from typing import TypeGuard

from kitden.changes.actions import SKILL_SWITCHES, worktree_step
from kitden.changes.engine import writable, writable_roots
from kitden.clients.base import (
    PLUGIN_DISABLE,
    PLUGIN_ENABLE,
    PLUGIN_REMOVE,
    SKILL_REMOVE,
    bundled_off_item,
    found_columns,
    from_plugin,
    is_built_in,
    is_home,
    listed_columns,
)
from kitden.clients.claude_account import is_account_plugin
from kitden.clients.claude_code import holds, local_files, rule_file
from kitden.local_gateway.project import worktree_skills
from kitden.model import CLIENT_WORDS, CLIENTS, ClientStatus, Enabled, Item, ItemKind, Scope
from kitden.views.after import home_path
from kitden.views.catalog import catalog, installed_inside, plugin_folders
from kitden.views.effective import effective_view, in_project
from kitden.views.findings import duplicate_copies
from kitden.views.load_map import Row, load_map, off_reason, row_key
from kitden.views.match import Copies, other_skill, plugin_copies
from kitden.views.skills import (
    inside_skills,
    project_refusals,
    project_skills,
    skill_catalog,
    skill_left_without,
    with_project_copies,
)
from kitden.views.words import (
    CLIENT_UNREAD,
    CURSOR_READS_OTHERS,
    GROUP_WORDS,
    KEEP_COSTS,
    LOADS_BOTH,
    LOADS_SKILLS_FROM_BOTH,
    NOT_SAME,
    ORIGIN_WORDS,
    SOURCE_BUILT_IN_CODEX,
    STATE_WORDS,
    join_words,
    times,
    why_project,
)

# A found client that loads nothing in the view shown.
NOTHING_LOADED = "Nothing loaded"
STORE = "store"
# Plugins whose id names no marketplace (a Cursor plugin whose name is not stored locally).
OTHER = {"key": "other", "name": GROUP_WORDS["other"], "icon": "puzzle", "kind": "other"}
# The plugins the Claude app gives Claude Code from the user's Claude account.
ACCOUNT = {"key": "account", "name": GROUP_WORDS["account"], "icon": "cloud", "kind": "account"}
SKILLS = {"key": "skills", "name": GROUP_WORDS["own"], "icon": "user-round", "kind": "skills"}
# Codex's own skills, in `<Codex home>/skills/.system`: On/Off only.
BUILT_IN_CODEX = {
    "key": "built_in_codex",
    "name": SOURCE_BUILT_IN_CODEX,
    "icon": "package-open",
    "kind": "built_in",
}
SETTINGS = {"key": "settings", "name": "Your settings", "icon": "settings", "kind": "settings"}
PROJECT = {
    "key": "project",
    "name": ORIGIN_WORDS["project"],
    "icon": "folder",
    "kind": "project",
}
KINDS = {ItemKind.PLUGIN: "plugin", ItemKind.SKILL: "skill", ItemKind.HOOK: "hook"}
# Why a skill's copy cannot go into a Kit for a client (`kit_copy`). The shadowed words
# are the Kit export's own (kit_sources.SHADOWED).
KIT_WHY = {
    "built_in": SOURCE_BUILT_IN_CODEX,
    "off": "Turned off here",
    "unknown": "Kitden does not know whether it loads here",
    "shadowed": "Another copy with this name loads instead",
    "twice": "It loads more than once here",
    "unresolved": "Kitden cannot tell which copy loads here",
}
CELL_WHY = {"off": "off", "unk": "unknown"}


def cursor_imports(adapters, found: list[str]) -> bool:
    """Cursor and Claude Code are both found, and Cursor loads Claude Code's plugins."""
    cursor = adapters.get("cursor") if "cursor" in found else None
    claude = adapters.get("claude_code") if "claude_code" in found else None
    return bool(
        cursor
        and claude
        and claude.reaches_cursor(ItemKind.PLUGIN)
        and cursor.imports_claude_plugins()
    )


def map_clients(inventory, cursor_imports: bool, loads: dict[str, str | None]) -> list[dict]:
    """Each client and its state on a Library map: not installed, not read, or what it loads there.
    `loads` has, per client, the words for what it loads in the view shown ("5 plugins · 62
    skills", "2 files") and None when it loads nothing there. A found client that loads
    something is `on`; one that loads nothing is `off`, except Cursor when it takes Claude Code's
    plugins: it says "Via Claude Code". The word "Connected" is the Gateway's and means the
    Kitden gateway entry is on; no Library map uses it."""
    status = {c.id: c.status for c in inventory.clients}
    out = []
    for client in listed_columns(inventory):
        read, mine = status.get(client), loads.get(client)
        if read is ClientStatus.UNREADABLE:
            state, words = "unreadable", STATE_WORDS["unread"]
        elif read is not ClientStatus.FOUND:
            state, words = "missing", STATE_WORDS["missing"]
        elif mine:
            state, words = "on", mine
        elif client == "cursor" and cursor_imports:
            state, words = "via", STATE_WORDS["via"]
        else:
            state, words = "off", NOTHING_LOADED
        out.append({"id": client, "name": CLIENT_WORDS[client], "state": state, "words": words})
    return out


def plugin_skill_words(groups: list[dict]) -> dict[str, str | None]:
    """Per client, what it loads of the items in `groups`: its plugins and skills that are on
    ("On: 5 plugins · 62 skills"); with none of those, its hooks ("On: 1 hook"), so a client whose
    only item is a hook never says it loads nothing; None where it loads none. An item another
    client's folder brings in counts, since the client loads it. "On" says the set: "plugins"
    alone means every one installed, on or off (the Overview's Library box, the scan)."""
    kinds = ("plugin", "skill", "hook")
    found: dict[str, dict[str, int]] = {c: dict.fromkeys(kinds, 0) for c in CLIENTS}
    for group in groups:
        for item in group["items"]:
            if item["kind"] not in kinds:
                continue
            for client, state in item["by"].items():
                if state == "on":
                    found[client][item["kind"]] += 1

    def words(n: dict[str, int], shown: tuple[str, ...]) -> str:
        return " · ".join(f"{n[k]} {k}{'' if n[k] == 1 else 's'}" for k in shown if n[k])

    said = {c: words(n, ("plugin", "skill")) or words(n, ("hook",)) for c, n in found.items()}
    return {client: f"On: {text}" if text else None for client, text in said.items()}


def _present(inventory, project: str | None) -> dict[str, list[Item]]:
    """The items on this computer that apply in this view, by load map row. Account plugins are
    kept in the account, not here."""
    out: dict[str, list[Item]] = {}
    for item in inventory.items:
        if item.client not in CLIENTS or item.kind not in KINDS or item.scope is Scope.ACCOUNT:
            continue
        if item.project is None or item.project == project:
            out.setdefault(row_key(item), []).append(item)
    return out


def _group(row: Row, own: list[Item], project: str | None) -> dict:
    if row.kind is ItemKind.PLUGIN and any(is_account_plugin(i) for i in own):
        return ACCOUNT
    if row.kind is ItemKind.PLUGIN and not row.source:
        return OTHER
    if row.kind is ItemKind.PLUGIN:
        key = f"marketplace:{row.source}"
        return {"key": key, "name": row.source, "icon": STORE, "kind": "marketplace"}
    if any(map(is_built_in, own)):
        return BUILT_IN_CODEX
    if project is not None and all(i.project is not None for i in own):
        return PROJECT
    return SKILLS if row.kind is ItemKind.SKILL else SETTINGS


def _decides_here(item: Item, project: str) -> bool:
    """The project's own settings decide the item there: it is the project's own entry, or the
    project's rule sets a user skill (see `Item.project_rules`)."""
    return item.project is not None or _rule_file(item, project) is not None


def _rule_file(item: Item, project: str | None) -> Scope | None:
    """Which of the project's settings files sets the item there: LOCAL (its local settings),
    PROJECT (the shared, committed file) or None."""
    if project is None:
        return None
    scope = in_project(item, project).state_scope
    return scope if scope in (Scope.PROJECT, Scope.LOCAL) else None


def _links(row: Row, own: set[str], by_id: dict[str, Item], via: bool):
    """Per client: on, off, unknown (it has the item, but Kitden does not know its state) or via
    (not loaded yet; Cursor gets it once Claude Code has it); the client whose folder it loads
    from when that is another client (a faint link); the client's item ids, the deciding one
    first; and the items that decide, by client. A client without the item, or one Kitden could
    not read that has no item kept, has no entry."""
    by, through, ids, deciding = {}, {}, {}, {}
    for client in CLIENTS:
        cell = row.cells[client]
        items = [by_id[i] for i in cell.items if i in own]
        if cell.state == "none" and client == "cursor" and via:
            by[client] = "via"
        if not items or cell.state not in ("on", "review", "off", "unk"):
            continue
        by[client] = {"off": "off", "unk": "unknown"}.get(cell.state, "on")
        ids[client] = [i.id for i in items]
        owner = items[0].source.owner_client
        if by[client] == "on" and owner in CLIENTS and owner != client:
            through[client] = owner
        deciding[client] = items[:1] if cell.state == "off" else items
    return by, through, ids, deciding


def kit_copy(state: str, held: list[str], loaded: set[str], shadowed: set[str]) -> dict:
    """The one copy (`id`) a Kit takes of a skill for a client, or why none (`why`):
    `state` is the client's cell, `held` its item ids in the row, and `loaded` and `shadowed` the
    ids the client loads in the project and those another copy of the name hides there. A cell that
    needs a review goes as an On one: another client's copy does not change what this one loads."""
    if state in CELL_WHY:
        return {"why": KIT_WHY[CELL_WHY[state]]}
    mine = [i for i in held if i in loaded]
    if len(mine) == 1:
        return {"id": mine[0]}
    if mine:
        return {"why": KIT_WHY["twice"]}
    return {"why": KIT_WHY["shadowed" if set(held) & shadowed else "unresolved"]}


def _kit(row: Row, ids: dict[str, list[str]], by_id: dict[str, Item], views: dict) -> dict:
    """Per client that has the skill here, `kit_copy`; one of Codex's own skills never goes."""
    out = {}
    for client, held in ids.items():
        if any(is_built_in(by_id[i]) for i in held):
            out[client] = {"why": KIT_WHY["built_in"]}
        else:
            loaded, shadowed = views.get(client, (set(), set()))
            out[client] = kit_copy(row.cells[client].state, held, loaded, shadowed)
    return out


def _via_claude_code(row: Row, offers: dict[str, dict], cursor_imports: bool, found) -> bool:
    """Neither Cursor nor Claude Code has this plugin here, and Cursor gets it once Claude Code
    adds it."""
    offer = offers.get(row.lookup)
    return bool(
        cursor_imports
        and row.kind is ItemKind.PLUGIN
        and not has(row, "claude_code")
        and offer
        and "claude_code" in found
        and "claude_code" in offer["routes"]
        and "cursor" not in offer["installed"]
    )


# The clients Details may offer: a plugin added to one of these, a skill rule in one of these.
ADDS = ("claude_code", "codex")
RULES = ("claude_code", "codex")


def has(row: Row | None, client: str) -> TypeGuard[Row]:
    """The load map says the client has the item (loads it, has it off, or may load it)."""
    return row is not None and row.cells[client].state not in ("none", "missing")


def sources_held(rows: list[Row], found: list[str]) -> dict[tuple[str, str], list[str]]:
    """The marketplaces each client has a plugin of a name from, by name and client."""
    out: dict[tuple[str, str], list[str]] = {}
    for row in rows:
        for client in found:
            if row.kind is ItemKind.PLUGIN and row.source and has(row, client):
                out.setdefault((row.name, client), []).append(row.source)
    return out


def other_source(
    held: dict[tuple[str, str], list[str]], name: str, source: str | None, client: str
) -> str | None:
    """The first marketplace but `source` the client has a plugin of this name from
    (`sources_held`), or None."""
    return next((m for m in held.get((name, client), []) if m != source), None)


def _warned(can: dict, words: str, row: Row, held: dict[tuple[str, str], list[str]]) -> dict:
    """`can` with `warn`: per client in its `add`, that it has the plugin from another
    marketplace too (`words`). No key when none has."""
    warn = {
        c: words.format(who=CLIENT_WORDS[c], name=row.name, twin=twin)
        for c in can["add"]
        if (twin := other_source(held, row.name, row.source, c))
    }
    return {**can, "warn": warn} if warn else can


def _split(clients: list[str], refused: dict[str, str]) -> dict:
    """The clients that can add it here (`add`), and why the others cannot (`not_here`)."""
    return {
        "add": [c for c in clients if c not in refused],
        "not_here": {c: refused[c] for c in clients if c in refused},
    }


def _plugin_skills(
    row: Row, skills: list[dict], rows: dict[str, Row], offer, found, imports, refused, project
) -> dict:
    """A plugin's skills as adds of their own. `parts`, by skill name: its catalog id, `add` and
    `not_here`, and `has`, the clients that have that skill from any place. Two skill folders of
    one plugin with the same `name:` give one entry, the later one. `add` and `not_here`
    of the whole: the clients that cannot get the plugin and can take its skills that work alone
    (in a project, while one is still missing there). `skills`: the plugin's catalog rows;
    `rows`: the load map's skill rows by name."""
    parts, lacking = {}, set()
    for skill in skills:
        name = skill["name"]
        held = [c for c in found if c in skill["installed"] or has(rows.get(name), c)]
        free = [c for c in found if c in skill["routes"] and c not in held]
        parts[name] = {"skill": skill["id"], **_split(free, refused), "has": held}
        lacking.update(free)
    routes, installed = (offer["routes"], offer["installed"]) if offer else ({}, ())
    via = imports and "claude_code" in routes  # Cursor gets the plugin through Claude Code
    takes = [
        c
        for c in found
        if not (has(row, c) or c in installed or c in routes or (c == "cursor" and via))
        and any(c in skill["routes"] for skill in skills)
        and (project is None or c in lacking)
    ]
    return {**_split(takes, refused), "parts": parts}


def _can(
    row: Row, by: dict, through: dict, ids: dict, by_id, offer, found, project, refused, outside
) -> dict:
    """What Details and a drag may offer for an item, by client: `add`, the clients that can add
    the plugin and lack it (never Cursor: it gets plugins through Claude Code), or that can take a
    copy of the skill (Cursor too, when the skill catalog gives it a route). With a project
    picked, `add` is for that project: it leaves out a client that has the item there, and one
    that cannot take it there (`refused`), which `not_here` names with the reason. `off`, the
    clients that load their own copy and can turn it off for all projects (a plugin's switch, or a
    skill rule), `on`, the clients that have the plugin off and can turn it on, `remove`, the
    clients whose own entry (on or off) Kitden can remove: a plugin's file entry, or a skill's own
    folder (Details' "Remove from …"; a link's × uses it only for a plugin and for Cursor's own
    skill: on a Claude Code or Codex skill the × turns the skill off with `off` instead), and
    `project`, the clients whose state in the picked project comes from the project's own entry or
    rule. A faint link has none.
    `off`, `on` and `remove` act on the user's own entry for all projects, the client's first
    item: a client in `project` is left out of all three (Details say where its setting comes
    from, and offer "Turn off in this project…" where they can). Of those, `local` are the
    clients whose deciding item comes from the project's local settings ("Follow all projects…"
    takes that key out) and `shared` those set by its committed settings, which Kitden leaves.
    A skill's `copy`: Codex, when it loads a project's own copy (a rule for all projects turns
    off that copy only). A hook has no switch."""
    project_decides = [
        c
        for c, state in by.items()
        if state in ("on", "off", "unknown")
        and c in ids
        and any(project and _decides_here(by_id[i], project) for i in ids[c])
    ]
    files = {c: _rule_file(by_id[ids[c][0]], project) for c in project_decides}
    # Where Kitden does not write the project's rule file, nothing takes its key out either.
    local = [c for c in project_decides if files[c] is Scope.LOCAL and not outside]
    shared = [c for c in project_decides if files[c] is Scope.PROJECT]
    own = [c for c, state in by.items() if state == "on" and c not in through]
    own = [c for c in own if c not in project_decides]
    held = [
        c
        for c, state in by.items()
        if state in ("on", "off") and c not in through and c not in project_decides
    ]
    off = [c for c, state in by.items() if state == "off" and c not in project_decides]

    def removable(action: str) -> list[str]:
        return [c for c in held if action in by_id[ids[c][0]].actions]

    if row.kind is ItemKind.PLUGIN:
        routes, installed = (offer["routes"], offer["installed"]) if offer else ({}, ())
        add = [c for c in ADDS if c in found and c in routes and c not in installed]
        if project:
            add = [c for c in add if not has(row, c)]
            if offer and "cursor" in refused["plugin"] and by.get("cursor", "via") == "via":
                add.append("cursor")  # refused, so it goes to not_here
        return {
            **_split(add, refused["plugin"]),
            "off": [c for c in own if PLUGIN_DISABLE in by_id[ids[c][0]].actions],
            "on": [c for c in off if PLUGIN_ENABLE in by_id[ids[c][0]].actions],
            "remove": removable(PLUGIN_REMOVE),
            "project": project_decides,
            "local": local,
            "shared": shared,
            # Codex's own table in the picked project, which Kitden turns on or off there.
            "project_switch": [
                c
                for c in project_decides
                if c == "codex"
                and (item := by_id[ids[c][0]]).project == project
                and {PLUGIN_ENABLE, PLUGIN_DISABLE} & set(item.actions)
            ],
        }
    if row.kind is ItemKind.SKILL:
        routes = offer["routes"] if offer else {}
        add = [c for c in CLIENTS if c in found and c in routes and not (project and has(row, c))]
        copy = [
            c
            for c in ("codex",)
            if by.get(c) == "on" and c not in through and by_id[ids[c][0]].project is not None
        ]
        rule = [c for c in RULES if c in held and _ruled(by_id[ids[c][0]])]
        # A project's own skill folder can go too, from that project's view.
        own_folder = [
            c
            for c in project_decides
            if c not in through
            and by_id[ids[c][0]].project == project
            and SKILL_REMOVE in by_id[ids[c][0]].actions
        ]
        return {
            **_split(add, refused["skill"]),
            "off": [c for c in RULES if c in own],
            "on": [c for c in rule if by[c] == "off"],
            # The skill's own switch for all projects, per client: the states it takes (the same
            # answer as Context's), shown as On, Name only and Off.
            "rule": {c: list(SKILL_SWITCHES[c]) for c in rule},
            "remove": [*removable(SKILL_REMOVE), *own_folder],
            "project": project_decides,
            "local": local,
            "shared": shared,
            "copy": copy,
        }
    return {}


def _copies(inventory, copies: dict[str, list[Item]], ids: dict, home: Path | None) -> dict:
    """Per client that loads the item more than once, `say` ("Cursor loads it 3 times:") and in
    `list` each copy it loads (`copy_choices`); `why` when no copy can be kept."""
    out = {}
    for client, held in ids.items():
        same = next((copies[i] for i in held if i in copies), None)
        if same:
            out[client] = copy_choices(inventory, same, client, home)
    return out


def copy_choices(inventory, same: list[Item], client: str, home: Path | None = None) -> dict:
    """The copies `client` loads of one item: `where` (a skill's folder, a plugin's marketplace),
    `owner` (the client whose folder or entry it is: "shared" for ~/.agents/skills, "plugin" for
    a plugin's skill), `remove` (the item whose removal takes this copy away, or None), `also`
    (the other clients that lose it with it) and `keep` (the removals that keep only this copy,
    or None). Keep is offered only in the plain case (`_plain`), and there only where every
    client still has the item after it, in every project. The copies are the duplicate
    finding's items, the same the Overview and the terminal count. With no copy to keep in the
    plain case, `why` says so. Worked out once per scan: the Overview and the Library both ask."""
    memo = getattr(inventory, "worked_out", None)
    if memo is None:
        answer = _copy_choices(inventory, same, client)
    else:
        key = ("copies", client, tuple((i.id, i.enabled) for i in same))
        answer = memo.get(key) or memo.setdefault(key, _copy_choices(inventory, same, client))
    if not home:
        return answer
    rows = [{**row, "where": home_path(row["where"], home)} for row in answer["list"]]
    return {**answer, "list": rows}


def _copy_choices(inventory, same: list[Item], client: str) -> dict:
    rows = [_copy(inventory, i, client, None) for i in same]
    say = f"{CLIENT_WORDS[client]} loads it {times(len(same))}:"
    if not all(_plain(inventory, i) for i in same):
        return {"say": say, "list": [{**row, "keep": None} for row in rows]}
    lost: set[str] = set()
    for index, row in enumerate(rows):
        others = [
            (item, other)
            for at, (item, other) in enumerate(zip(same, rows, strict=True))
            if at != index
        ]
        gone = [item for item, _ in others]
        # A folder to remove that holds another skill takes it along: no Keep.
        if all(other["remove"] for _, other in others) and not any(map(_holds_skills, gone)):
            costs = _costs(inventory, gone, [o for _, o in others])
            lost |= costs
            row["keep"] = None if costs else [other["remove"] for _, other in others]
        else:
            row["keep"] = None
    out = {"say": say, "list": rows}
    if lost and not any(row["keep"] for row in rows):
        others = {row["owner"] for row in rows} - {client, "shared"}
        # With Include Third-Party … off, Cursor reads only its own and the shared folders: the
        # setting is the way only when that leaves it exactly one copy.
        alone = sum(row["owner"] in (client, "shared") for row in rows) == 1
        if client == "cursor" and others & {"claude_code", "codex"} and alone:
            out["why"] = CURSOR_READS_OTHERS
        else:
            names = join_words([CLIENT_WORDS[c] for c in sorted(lost, key=CLIENTS.index)])
            out["why"] = KEEP_COSTS.format(clients=names)
    return out


def _plain(inventory, item: Item) -> bool:
    """The one case where Keep this one… is offered: a skill in a user-level folder the client
    reads, not a plugin's or a project's copy, and every client's item of its file is on and set
    by no settings file (not Off, not Name only, no project's or local file, no Codex
    `[[skills.config]]` entry in any config.toml, by its SKILL.md, its folder or its name). One
    of Codex's own skills is never plain: Kitden neither keeps nor removes it."""
    if not (
        item.kind is ItemKind.SKILL
        and item.scope is Scope.USER
        and item.project is None
        and not from_plugin(item)
        and not is_built_in(item)
        and item.source.path
    ):
        return False
    path = item.source.path
    # An entry names the copy by its SKILL.md, its folder or its name.
    if {path, os.path.dirname(path), item.name} & inventory.skill_rules:
        return False
    holders = [i for i in inventory.items if i.kind is ItemKind.SKILL and i.source.path == path]
    ruled = any(
        i.enabled is not Enabled.ON or i.project_rules or i.state_scope or i.skill_state
        for i in holders
    )
    return not ruled


def _holds_skills(item: Item) -> bool:
    """The skill's folder holds another skill, read from disk: it goes with the folder."""
    return bool(inside_skills(os.path.dirname(str(item.source.path))))


def _costs(inventory, gone: list[Item], rows: list[dict]) -> set[str]:
    """The clients that would have none of the item once the user-level copies `gone` are
    removed: they lose a copy (`also`) and load no other one in some place they load it now,
    their settings applied (`skill_left_without`, the question the removal preview asks too)."""
    lose = {c for row in rows for c in row["also"]}
    folders = [os.path.dirname(str(item.source.path)) for item in gone]
    return set(skill_left_without(inventory, folders, gone[0].name, lose))


def _copy(inventory, item: Item, client: str, home: Path | None) -> dict:
    action = PLUGIN_REMOVE if item.kind is ItemKind.PLUGIN else SKILL_REMOVE
    # A skill's file is its own, so another client's item of that file is the same copy; a
    # plugin's file holds every plugin (Claude Code's settings.json), so a plugin is only itself.
    path = item.source.path if item.kind is ItemKind.SKILL else None
    holders = [
        i
        for i in inventory.items
        if i.kind is item.kind and (i.id == item.id or (path and i.source.path == path))
    ]
    remove = next((i for i in holders if action in i.actions), None)
    if item.kind is ItemKind.PLUGIN:
        where = item.name.partition("@")[2] or item.name
    else:
        folder = str(Path(path).parent.parent) if path else ""
        where = home_path(folder, home) if home and folder else folder
    return {
        "where": where,
        "owner": "plugin" if from_plugin(item) else item.source.owner_client,
        # A project's own copy: the project's folder name, which Details name it by.
        "project": Path(item.project).name
        if item.scope is Scope.PROJECT and item.project
        else None,
        "remove": remove.id if remove else None,
        "also": sorted({i.client for i in holders if i.client != client and i.client in CLIENTS}),
    }


def _ruled(item: Item) -> bool:
    """A skill rule reaches it: a client's own skill, not one of a plugin's, one the
    organization holds, or one of Codex's own that `[skills.bundled]` turns off."""
    return (
        item.kind is ItemKind.SKILL
        and not from_plugin(item)
        and item.state_scope is not Scope.MANAGED
        and not bundled_off_item(item)
    )


def _off_in(inventory, own: list[Item]) -> list[str]:
    """The projects (by id) whose own settings already turn Claude Code's user skill off."""
    paths = {
        path
        for item in own
        if item.client == "claude_code"
        for path, enabled, *_ in item.project_rules
        if enabled is Enabled.OFF
    }
    return [p.id for p in inventory.projects if p.path in paths]


def _plugin_off_in(inventory, row: Row) -> dict[str, list[str]]:
    """What the Library says of a plugin with All projects: per client, the folder names of the
    projects whose own settings turn it off (Codex's project config.toml, Claude Code's project
    settings)."""
    out: dict[str, list[str]] = {}
    for i in inventory.items:
        if (
            i.kind is ItemKind.PLUGIN
            and i.name == row.lookup
            and i.project is not None
            and i.enabled is Enabled.OFF
        ):
            folders = out.setdefault(i.client, [])
            if Path(i.project).name not in folders:
                folders.append(Path(i.project).name)
    return out


def _no_switch(row: Row, can: dict, deciding: dict[str, list[Item]], project: str | None):
    """Why a plugin has no switch in the picked project: Codex's project settings set it there,
    and Kitden does not write them. The same words as Context's group."""
    if row.kind is not ItemKind.PLUGIN or not project or "codex" not in can.get("project", []):
        return None
    if "codex" in can.get("project_switch", []):
        return None
    if not any(i.project == project for i in deciding.get("codex", [])):
        return None
    return why_project(project)


def _skill_offers(rows: list[dict]) -> dict[str, dict]:
    """The skill catalog's row for each skill name, a client's own skill first: what a skill of
    "Your skills" is copied from (its id) and the clients that can take a copy (its routes).
    `rows`: the catalog's, less Codex's own skills."""
    out: dict[str, dict] = {}
    for offer in rows:
        if offer["name"] not in out or offer["id"].endswith("@skills"):
            out[offer["name"]] = offer
    return out


def _reviews(row: Row, offer: dict | None, found, by_id: dict[str, Item], copies: Copies) -> dict:
    """The clients whose copy needs a review, and why, as the table's cells say it: the load map's
    own, and a skill that is not the one the catalog offers under its name (`offer`, its first)."""
    out = {c: row.cells[c].reason for c in CLIENTS if row.cells[c].state == "review"}
    if offer:
        cells = {
            c: row.cells[c] for c in found if row.cells[c].state == "on" and row.cells[c].items
        }
        held = {c: [by_id[i] for i in cell.items if i in by_id] for c, cell in cells.items()}
        out |= dict.fromkeys(other_skill(offer, held, copies), NOT_SAME)
    return {c: out[c] for c in CLIENTS if c in out}


def problem_project(inventory, path: str, homes: list[Path]) -> str | None:
    """The known project a file Kitden could not read belongs to: the deepest one it is
    inside, or None when it is inside none. The home folder is not a project here, as its own
    files are the user's."""
    inside = [
        p.path
        for p in inventory.projects
        if Path(path).is_relative_to(p.path) and not any(is_home(Path(p.path), h) for h in homes)
    ]
    return max(inside, key=lambda f: len(Path(f).parts)) if inside else None


def unread_places(inventory, project: str | None, homes: list[Path]) -> list:
    """Each place Kitden could not read in this view. A file inside known projects belongs to the
    deepest one and shows only when it is picked. A client not read at all has no place here."""
    return [
        p
        for p in inventory.problems
        if p.path and problem_project(inventory, p.path, homes) in (None, project)
    ]


def _unread(places: list, client: str, home: Path | None) -> dict | None:
    """What a client's card (`words`) and its Details (`why`) say of the places it could not be
    read from. Two of one name are said with their place."""
    paths = list(dict.fromkeys(p.path for p in places if p.owner_client == client))
    if not paths:
        return None
    names = [Path(path).name for path in paths]
    more = f" and {len(paths) - 1} more" if len(paths) > 1 else ""
    said = [
        home_path(path, home) if home and names.count(name) > 1 else name
        for path, name in zip(paths, names, strict=True)
    ]
    return {
        "words": CLIENT_UNREAD.format(names[0] + more).removesuffix("."),
        "why": " ".join(CLIENT_UNREAD.format(name) for name in said),
    }


def _account_line(row: Row, by_id: dict[str, Item]) -> dict | None:
    """A plugin Claude Code keeps in the account: its name, its name in the address
    (`lookup`), state and why. It has no card."""
    cell = row.cells["claude_code"]
    held = [by_id[i] for i in cell.items]
    if row.kind is not ItemKind.PLUGIN or not held:
        return None
    if any(i.scope is not Scope.ACCOUNT for i in held):
        return None
    word, hint = STATE_WORDS[cell.state], held[0].change_hint or ""
    line = hint if hint.startswith(f"{word}:") else f"{word} · {hint}"
    return {"name": row.name, "lookup": row.lookup, "line": line}


def _skill_rules(inventory, adapters, found) -> dict:
    """Where a one-project skill rule can go (Claude Code only), per project whose folder is
    there: "ok", "new" (no `.claude` folder where its rule could go: Kitden makes no folder) or
    "outside" (its rule file is where Kitden does not write, the engine's own test; `outside`
    names that folder). The same rules as changes/actions.py."""
    if "claude_code" not in found or "claude_code" not in adapters:
        return {"projects": {}, "outside": {}}
    home = adapters["claude_code"].home
    projects: dict[str, str] = {}
    outside: dict[str, str] = {}
    for project in inventory.projects:
        folder = Path(project.path)
        if not folder.is_dir():
            continue
        target = rule_file(folder, home)
        if target is None:
            projects[project.id] = "new"
        elif not _writable(target, home, inventory):
            projects[project.id] = "outside"
            outside[project.id] = target.parent.parent.name
        else:
            projects[project.id] = "ok"
    return {"projects": projects, "outside": outside}


def _writable(path: Path, home: Path, inventory) -> bool:
    return writable(path, home, writable_roots(home, inventory))


def _rule_outside(inventory, adapters, project: str | None) -> bool:
    """The picked project's rule file is where Kitden does not write (`_skill_rules`)."""
    adapter = adapters.get("claude_code")
    if project is None or adapter is None or not Path(project).is_dir():
        return False
    target = rule_file(Path(project), adapter.home)
    return target is not None and not _writable(target, adapter.home, inventory)


def _marketplace_sources(inventory) -> dict[str, str]:
    """Marketplace name -> where it comes from, as its item says it (a folder, or host/path with
    no credentials)."""
    out: dict[str, str] = {}
    for client in CLIENTS:
        for item in inventory.items:
            if item.client == client and item.kind is ItemKind.MARKETPLACE:
                source = dict(item.summary).get("source")
                if source:
                    out.setdefault(item.name, source)
    return out


def _local_in(row: Row, project: str, home: Path) -> str | None:
    """The folder whose local settings decide Claude Code's entry in `project`, when it is not
    the project's own but its repository root's (claude_code.local_files: the winning file last),
    so Details name the folder that holds the file."""
    key = (
        ("enabledPlugins", row.lookup)
        if row.kind is ItemKind.PLUGIN
        else ("skillOverrides", row.name)
    )
    holding = [f for f in local_files(Path(project), home) if holds(f, key)]
    folder = holding[-1].parent.parent if holding else None
    return folder.name if folder and folder != Path(project) else None


def _marketplace_entries(inventory) -> dict[str, dict[str, str]]:
    """Marketplace name -> each client's marketplace item id, for its "Commands…"."""
    out: dict[str, dict[str, str]] = {}
    for item in inventory.items:
        if item.client in CLIENTS and item.kind is ItemKind.MARKETPLACE:
            out.setdefault(item.name, {}).setdefault(item.client, item.id)
    return out


def _show_names(items: list[dict], named: dict[str, str]) -> None:
    """A plugin shows the name its client gives it, and its id moves to Technical details.
    A name is used only when no other row of the group shows it (compared without case), so a
    marketplace cannot make a plugin pass for another one: both keep their ids. Only `name`
    changes: everything else still goes by the id."""
    shown = {i["id"]: named.get(i["id"]) or i["name"] for i in items}
    for item in items:
        name = named.get(item["id"])
        taken = {n.casefold() for id, n in shown.items() if id != item["id"]}
        if name and name.casefold() not in taken:
            item["name"] = name
            item["technical"]["id"] = item["plugin"]


def library_map(inventory, adapters, project: str | None) -> dict:
    """The clients and the source groups of the Library map, in the order the map draws them:
    marketplaces by name, then "From your Claude account", "Other plugins", "Your skills", "Built
    into Codex", "Your settings" and, with a project picked, "Only this project". A plugin of the
    Claude account has `note`: where it comes from and where its switch is. `here` says, per
    client, the picked project's own settings decide the item there; a skill's `off_in` the
    projects that turn it off already; `can` what Details and a drag may offer for it: `can.add`
    the clients that can add it in this view, `can.not_here` why the others cannot in the picked
    project; `skill` the id an add of the skill takes: the skill catalog's for one of "Your
    skills", "project/<name>" for the project's own; a plugin's `skills` what its skills can do
    on their own (`_plugin_skills`), and its `lookups` the name in the address that opens each of
    its skills, by part name; and `skill_rules` where a one-project skill rule can go.
    `can.warn` and `skills.warn` say, per client in the `add` beside them, that it has the plugin
    from another marketplace too (`_warned`).
    The answer's own `not_here` says, per kind, which clients take none into the project and why
    (`project_refusals`). `can.local_in` names the folder whose local settings decide
    for Claude Code when it is the project's repository root, not the project itself. A
    marketplace group's `entries` are each client's marketplace item id, which `/api/commands`
    takes. A plugin's `name` is the name its client gives it, when one is known (`_show_names`);
    `plugin` is always its id. An item's `review` is why a client's copy needs one, per client
    (`_reviews`; the client can be missing from `by`). A client's `unread` says the files Kitden
    could not read for it, and Claude Code's `account` the plugins kept in the account. For a
    project's skill, `can.worktrees` is the change Kitden can make in its worktrees now
    (`worktree_step`)."""
    found = found_columns(inventory)
    imports = cursor_imports(adapters, found)
    by_id = {i.id: i for i in inventory.items}
    present = _present(inventory, project)
    offers = {o["id"]: o for o in catalog(inventory, adapters)}
    skill_rows = [
        s for s in skill_catalog(inventory, adapters) if s["from"] != SOURCE_BUILT_IN_CODEX
    ]
    skill_offers = _skill_offers(skill_rows)
    first: dict[str, dict] = {}  # each name's first offer: the one the map compares with
    by_plugin: dict[str, list[dict]] = {}
    for offered in skill_rows:
        first.setdefault(offered["name"], offered)
        if offered["plugin"]:
            by_plugin.setdefault(offered["plugin"], []).append(offered)
    project_rows = project_skills(inventory, adapters, project) if project else []
    own_offers = {s["id"]: s for s in project_rows}
    refused = project_refusals(adapters, project, found)
    rows = load_map(inventory, project)
    mapped = {
        r.name: r for r in rows if r.kind is ItemKind.SKILL and r.source != SOURCE_BUILT_IN_CODEX
    }
    skill_copies = plugin_copies(inventory)
    twins = sources_held(rows, found)
    held = installed_inside(adapters)
    folders = plugin_folders(adapters)
    sources = _marketplace_sources(inventory)
    entries = _marketplace_entries(inventory)
    outside = _rule_outside(inventory, adapters, project)
    copies = duplicate_copies(inventory, project)
    home = next((a.home.resolve() for a in adapters.values()), None)

    # A skill's own state (Name only) as the client reads it there, a project's local file too.
    views = {client: effective_view(inventory, client, project) for client in found}
    states = {
        i.id: i.skill_state
        for view in views.values()
        for i in view.items
        if i.kind is ItemKind.SKILL
    }
    # With a project picked, what each client loads there and what loses to another copy: the
    # copy a Kit takes (`kit`).
    kit_views = {
        client: ({i.id for i in view.items}, {loser.id for _, loser, _ in view.shadowed})
        for client, view in views.items()
    }
    groups: dict[str, dict] = {}
    account: list[dict] = []
    named: dict[str, str] = {}  # a plugin entry's id -> the name its client gives it
    trees = worktree_skills(project) if project else []
    for row in rows:
        items = present.get(row.key, [])
        # A plugin's own skills and hooks are in its Inside column.
        own = [i for i in items if row.kind is ItemKind.PLUGIN or i.scope is not Scope.PLUGIN]
        if not own:
            if line := _account_line(row, by_id):
                account.append(line)
            continue
        via = _via_claude_code(row, offers, imports, found)
        by, through, ids, deciding = _links(row, {i.id for i in own}, by_id, via)
        if not by:
            continue
        group = _group(row, own, project)
        # Per client, so another client's project copy does not mark Claude Code's.
        here = {
            c: project is not None
            and group["key"] != PROJECT["key"]
            and any(_decides_here(i, project) for i in deciding.get(c, []))
            for c in by
        }
        # A skill of "Your skills" adds from the skill catalog, a project's own one from its folder.
        skill = None
        if group["key"] == SKILLS["key"]:
            skill = skill_offers.get(row.name)
        elif row.kind is ItemKind.SKILL and group["key"] == PROJECT["key"]:
            skill = own_offers.get(f"project/{row.name}")
        offer = skill if row.kind is ItemKind.SKILL else offers.get(row.lookup)
        entry = {
            "id": row.key,
            "name": row.name,
            "kind": KINDS[row.kind],
            "by": by,
            "through": through,
            "items": ids,
            "here": here,
            "source": group["name"],
            "can": _can(row, by, through, ids, by_id, offer, found, project, refused, outside),
        }
        yours = row.kind is ItemKind.SKILL and row.source != SOURCE_BUILT_IN_CODEX
        compared = first.get(row.name) if yours else None
        if review := _reviews(row, compared, found, by_id, skill_copies):
            entry["review"] = review
        if project and "claude_code" in entry["can"].get("local", []) and "claude_code" in adapters:
            folder = _local_in(row, project, adapters["claude_code"].home)
            if folder:
                entry["can"]["local_in"] = {"claude_code": folder}
        if skill:
            entry["skill"] = skill["id"]
        # One of Codex's own skills that loads twice: the user's own copy says so.
        loads_twice = _copies(inventory, copies, ids, home) if group != BUILT_IN_CODEX else None
        if loads_twice:
            entry["copies"] = loads_twice
        if row.kind is ItemKind.SKILL:
            entry["off_in"] = _off_in(inventory, own)
            # With All projects: the projects whose own settings turn it off, by folder name.
            names = [Path(p.path).name for p in inventory.projects if p.id in entry["off_in"]]
            if project is None and names:
                entry["off_folders"] = {"claude_code": names}
            if project is not None:
                entry["kit"] = _kit(row, ids, by_id, kit_views)
            said = [states.get(i.id, i.skill_state) for i in own]
            said = [state for state in said if state and state != "off"]
            if said:
                entry["skill_state"] = said[0]
            # The state it shows now, per client that has it (its switch and its State read it).
            entry["can"]["now"] = {
                c: "off" if by[c] == "off" else states.get(ids[c][0]) or "on"
                for c in by
                if by[c] in ("on", "off") and ids.get(c)
            }
            if project and ids.get("claude_code"):
                item = by_id[ids["claude_code"][0]]
                if item.project == project and (step := worktree_step(adapters, item, trees)):
                    entry["can"]["worktrees"] = step[0]
        # Where to change it, when Kitden can't: an account plugin, or one whose state is unknown;
        # and why an Off one is off, when Kitden knows.
        hinted = (
            i
            for i in own
            if i.change_hint
            and (is_account_plugin(i) or i.enabled is Enabled.UNKNOWN or off_reason(i))
        )
        if note := next(hinted, None):
            entry["note"] = note.change_hint
        technical: dict[str, str] = {}
        if row.kind is ItemKind.PLUGIN:
            entry["plugin"] = row.lookup
            entry["can"] = _warned(entry["can"], LOADS_BOTH, row, twins)
            if inner := by_plugin.get(row.lookup):
                # views/library.py (`_parts`, `_skill_rows`) has the same rule;
                # test_the_map_and_the_list_name_the_same_parts holds the two together.
                names = {s["name"]: mapped[s["name"]].lookup for s in inner if s["name"] in mapped}
                if row.lookup in held:
                    parts = held[row.lookup]["skills"]
                    names = {name: lookup for name, lookup in names.items() if name in parts}
                if names:
                    entry["lookups"] = names
                if project:
                    inner = with_project_copies(inner, adapters, set(found), project)
                skills = _plugin_skills(
                    row, inner, mapped, offer, found, imports, refused["skill"], project
                )
                entry["skills"] = _warned(skills, LOADS_SKILLS_FROM_BOTH, row, twins)
            given = (dict(i.summary).get("display_name") for i in own)
            if name := next((n for n in given if n), None):
                named[row.key] = name
            if project is None and (off_in := _plugin_off_in(inventory, row)):
                entry["off_folders"] = off_in
            if why := _no_switch(row, entry["can"], deciding, project):
                entry["no_switch"] = why
            if row.lookup in held:
                entry["inside"] = held[row.lookup]
                entry["count"] = sum(len(names) for names in held[row.lookup].values())
            if row.lookup in folders:
                technical["path"] = str(folders[row.lookup])
            if row.source in sources:
                technical["marketplace"] = sources[row.source]
        elif own[0].source.path:
            technical["path"] = own[0].source.path
        entry["technical"] = technical
        if group["kind"] == "marketplace" and group["key"] not in groups:
            group = {**group, "entries": entries.get(row.source, {}) if row.source else {}}
        groups.setdefault(group["key"], {**group, "items": []})
        groups[group["key"]]["items"].append(entry)

    for group in groups.values():
        _show_names(group["items"], named)
    markets = sorted(
        (g for g in groups.values() if g["kind"] == "marketplace"),
        key=lambda g: g["name"].lower(),
    )
    order = (ACCOUNT, OTHER, SKILLS, BUILT_IN_CODEX, SETTINGS, PROJECT)
    rest = [groups[g["key"]] for g in order if g["key"] in groups]
    for group in [*markets, *rest]:
        group["items"].sort(key=lambda i: i["name"].lower())
    shown = [*markets, *rest]
    clients = map_clients(inventory, imports, plugin_skill_words(shown))
    places = unread_places(inventory, project, list({a.home for a in adapters.values()}))
    for client in clients:
        if unread := _unread(places, client["id"], home):
            client["unread"] = unread
        if account and client["id"] == "claude_code":
            client["account"] = account
    return {
        "clients": clients,
        "groups": shown,
        "not_here": refused,
        "skill_rules": _skill_rules(inventory, adapters, found),
    }
