"""What each client shows after a change: the first line of the review (feature 004)."""

import os
from dataclasses import replace
from pathlib import Path

from kitden.changes.actions import (
    CLIENT_DISCONNECT,
    GATEWAY_ADD,
    GATEWAY_KEYCHAIN,
    GATEWAY_MOVE_OUT,
    GATEWAY_PUT_BACK,
    GATEWAY_REMOVE,
    GATEWAY_RULE,
    GATEWAY_RULES,
    GATEWAY_STRICT,
    MCP_ADD,
    PROJECT_ALIGN,
    SKILL_LIMIT,
    SKILL_RULE,
    claude_allows_kitden,
)
from kitden.changes.json_splice import ABSENT
from kitden.clients.base import SETUP_NAME, SETUP_SERVER
from kitden.clients.claude_code import local_files
from kitden.clients.claude_folder import ClaudeFolder, claude_folder
from kitden.context.tables import CLAUDE_SHARE
from kitden.local_gateway.keychain import references_in
from kitden.local_gateway.project import project_chain
from kitden.local_gateway.settings import CLIENT as KITDEN
from kitden.local_gateway.settings import (
    as_dict,
    deciding_project,
    is_mode_key,
    load_settings,
    load_tools,
    moved_in,
    own_state,
    read_object,
    rule_parts,
    state_in,
)
from kitden.model import CLIENT_WORDS, CLIENTS, Change, Enabled, ItemKind, Scope, SourceKind
from kitden.redact import redact
from kitden.system import secret_store_name
from kitden.views.effective import effective_view, left_without
from kitden.views.setup_server import is_own_entry, kitden_on, setup_server_state
from kitden.views.skills import (
    copies_left,
    inside_skills,
    skill_left_without,
    skill_loads,
    skill_still_in,
    skills_by_path,
)
from kitden.views.words import (
    AFTER_WORDS,
    BUT_NONE_IN,
    CODEX_AFTER_DEFAULT,
    FOLLOWS_SHARED,
    INSIDE_GO,
    INSIDE_GOES,
    KEEP_THEIR_RULES,
    KEEPS_ITS_RULE,
    LIMIT_AFTER,
    LIMIT_AFTER_DEFAULT,
    LOADS_PLUGINS,
    NEW_LOCAL_FILE,
    NO_GATEWAY_CLIENT,
    NONE_IN,
    REMOVED_EXCEPT,
    REPO_RULE,
    REPO_RULE_OUT,
    SKILL_STATE_WORDS,
    STATE_WORDS,
    STILL_IN,
    TOKENS,
    join_words,
    percent,
    places_words,
    times,
)

CURSOR_IMPORT = {
    "client": "cursor",
    "state": "on",
    "word": STATE_WORDS["on"],
    "note": f"{LOADS_PLUGINS}, so it gets this one too.",
}

CURSOR_REMOVE = {
    "client": "cursor",
    "state": "off",
    "word": "Removed",
    "note": f"{LOADS_PLUGINS}, so it loses this one too.",
}
CURSOR_KEEPS = LOADS_PLUGINS + ", so it loses this copy and keeps {}."
CURSOR_SWITCHES = "Cursor's own switches for these tools do not carry over."
TO_KEYCHAIN = "The token goes to your {store}; the settings file keeps a reference."
MOVE_SECRETS = "The secrets of {server} go to your {store}; the settings file keeps references."
# Strict mode only hides tools; the server's own token decides what it can do.
GUARANTEE = "For a real guarantee, give {server} a token that can only read."


def cursor_keeps(
    inventory, name: str, project: str | None = None, removed: bool = True
) -> str | None:
    """Which copy Cursor still loads after a Claude Code plugin is removed, in words: for all
    projects, or from `project`, where the user install of the same plugin then loads again. Not
    `removed`: turned on or off there, which holds for the user install too.

    Cursor's own copy, or another Claude Code copy it imports; None when it loads no other.
    """
    short = name.split("@", 1)[0]
    view = effective_view(inventory, "cursor", project)
    others = [
        i
        for i in view.items
        if i.kind is ItemKind.PLUGIN and i.name.split("@", 1)[0] == short and i.name != name
    ]
    others += [
        i
        for _, i, _ in view.shadowed
        if removed and i.kind is ItemKind.PLUGIN and i.name == name and i.enabled is Enabled.ON
    ]
    if any(i.source.kind is not SourceKind.OTHER_CLIENT_FOLDER for i in others):
        return "its own"
    return "the other Claude Code copy" if others else None


def _other_copy_loads(inventory, client: str, name: str) -> bool:
    """True when the client loads another copy of the plugin, so one copy keeps loading."""
    short = name.split("@", 1)[0]
    copies = [
        i
        for i in effective_view(inventory, client, None).items
        if i.kind is ItemKind.PLUGIN and i.name.split("@", 1)[0] == short
    ]
    return len(copies) > 1


def _plugin_none_in(inventory, entry: dict, name: str) -> dict:
    """A client that keeps another copy of the plugin, but has none in some projects once this
    one goes (`left_without`, the question every removal asks): the After chip names them, and
    its warning says so."""
    short = name.split("@", 1)[0]
    lost = left_without(
        inventory,
        [entry["client"]],
        lambda i: i.kind is ItemKind.PLUGIN and i.name.split("@", 1)[0] == short,
        lambda i: i.name == name,
    ).get(entry["client"], [])
    places = [p for p in lost if p]
    if not places or None in lost:
        return entry
    words = places_words(places)
    who = CLIENT_WORDS[entry["client"]]
    note = BUT_NONE_IN.format(client=who, name=short, places=words)
    return {**entry, "state": "off", "word": NONE_IN.format(places=words), "note": note}


def _skill_words(change: Change, inventory, skills: list[dict]) -> list[dict]:
    """Every client that will load the skills, and twice when it reads two folders that hold
    one of them: a copy made here or one it already has.

    `skills` are the skill list's rows of the copied skills. A client they say loads one from a
    plugin has one copy already: the scan has no items for the skills inside Cursor's plugins.
    A copy into a project also meets the copies the clients load from that project.
    """
    names = list(dict.fromkeys(step.name for step in change.steps))
    loads = skill_loads(inventory, change.steps, skills_by_path(skills))
    out = []
    for client in CLIENTS:
        if not loads.get(client):
            continue
        entry = {"client": client, "state": "on", "word": STATE_WORDS["on"]}
        twice = [name for name in names if loads[client].get(name, 0) > 1]
        if twice:
            most = max(loads[client].get(name, 0) for name in names)
            entry["word"] = f"Loads {times(most)}"
            who = CLIENT_WORDS[client]
            if len(names) == 1:
                folders = "two" if most == 2 else most
                entry["note"] = (
                    f"{who} reads {folders} folders that hold this skill, so it loads the skill "
                    f"{times(most)}."
                )
            elif most == 2:
                entry["note"] = f"{who} would load {', '.join(twice)} twice, from two folders."
            else:
                each = [f"{name} {times(loads[client][name])}" for name in twice]
                entry["note"] = f"{who} would load {join_words(each)}."
        out.append(entry)
    return out


def _skill_remove_words(change: Change, inventory) -> list[dict]:
    """Every client that reads the removed folder. One that still loads another copy of the
    skill in every place it loads it now, from another folder or a plugin, says so: it does not
    lose the skill. One that keeps a copy but has none in some projects names them as its
    warning (`skill_left_without`, the question Keep this one… asks too). The other skills inside
    the folder, read from disk, are named once: they go with it."""
    step = change.steps[0]
    removal = step.removal
    assert removal is not None
    lost = skill_left_without(inventory, [removal.path], step.name, removal.readers)
    copy = (inventory, removal.path, step.name)
    out = []
    for client in CLIENTS:
        if client not in removal.readers:
            continue
        who = CLIENT_WORDS[client]
        entry = {"client": client, "state": "off", "word": "Removed"}
        if client in removal.keeps:
            left = max(1, copies_left(*copy, client))
            word = "Loads once" if left == 1 else f"Loads {times(left)}"
            other = "another copy" if left == 1 else f"{left} other copies"
            entry = {"client": client, "state": "on", "word": word}
            entry["note"] = f"{who} still loads {other} of {step.name}."
        elif None not in lost.get(client, [None]) and copies_left(*copy, client):
            places = places_words([p for p in lost[client] if p])
            entry["word"] = NONE_IN.format(places=places)
            entry["note"] = BUT_NONE_IN.format(client=who, name=step.name, places=places)
        elif (
            kept := skill_still_in(inventory, [removal.path], step.name, [client]).get(client)
        ) and (None not in kept):
            # Gone outside projects (None), but a project's own copy stays: it names that project.
            places = places_words([p for p in kept if p])
            entry["word"] = REMOVED_EXCEPT.format(places=places)
            entry["note"] = STILL_IN.format(client=who, name=step.name, places=places)
        out.append(entry)
    inside = inside_skills(removal.path, step.name)
    if inside and out:
        words = INSIDE_GOES if len(inside) == 1 else INSIDE_GO
        note = words.format(names=join_words(inside))
        first = out[0]
        first["note"] = f"{first['note']} {note}" if "note" in first else note
    return out


def _is(words: list[str]) -> str:
    return "is" if len(words) == 1 else "are"


def _kitden_rules(change: Change) -> dict[str, dict]:
    """The gateway rules a move writes: server -> (project, tool) -> (state, the clients it
    comes from). None stands for all projects or for the whole server. Strict mode is not a
    rule; see `_strict_servers`."""
    rules: dict[str, dict] = {}
    for step in change.steps:
        key = step.edit.key if step.client == KITDEN and step.edit is not None else ()
        if key[:1] != ("rules",) or is_mode_key(key):
            continue
        project, server, tool = rule_parts(key)
        rules.setdefault(server, {})[(project, tool)] = (step.file_edit.after, step.carried_from)
    return rules


def _strict_servers(change: Change) -> list[str]:
    """The servers a change puts in strict mode."""
    return [
        step.edit.key[2]
        for step in change.steps
        if step.client == KITDEN
        and step.edit is not None
        and is_mode_key(step.edit.key)
        and step.edit.after == "strict"
    ]


def _strict_line(server: str, on: bool, kept: list[str] | None) -> str:
    """What strict mode on or off does to a server. `kept`: the known tools that stay on; None
    when Kitden does not know its tools."""
    if not on:
        return f"Strict mode off for {server}: a tool without a rule is on."
    guarantee = GUARANTEE.format(server=server)
    if kept is None:
        what = "its tools show as off until you turn them on."
    else:
        keeps = f" Keeps on: {', '.join(kept)}." if kept else ""
        what = f"a new tool waits until you turn it on.{keeps}"
    return f"Strict mode on for {server}: {what} {guarantee}"


def _had_on(change: Change, name: str, project: str | None) -> set[str]:
    """The clients whose moved entry had the server on there: a user entry that was on (Codex
    can turn one off), or a local-scope entry of that project. Preview pins a step's folder to
    its real path, so the recorded project is compared by its real path too."""
    here = None if project is None else os.path.realpath(project)
    clients = set()
    for step in change.steps:
        edit = step.edit
        removes = edit is not None and edit.after is ABSENT
        if step.client not in CLIENTS or step.name != name or not removes:
            continue
        assert edit is not None  # `removes` is false without an edit
        on = not (isinstance(edit.before, dict) and edit.before.get("enabled") is False)
        where = step.cwd if step.scope is Scope.LOCAL else None
        if on and where in (None, here):
            clients.add(step.client)
    return clients


def _server_words(change: Change, name: str, rules: dict) -> tuple[list[str], bool]:
    """What the carried rules do to one moved server, and whether it ends up off everywhere.

    A rule has no per-client form, so an off a client had reaches every client; the words say
    so when it turns off what another client had on."""

    def who(clients: tuple[str, ...]) -> str:
        return join_words([CLIENT_WORDS[c] for c in CLIENTS if c in clients])

    def place(project: str | None) -> str:
        return "in every client" if project is None else f"in {Path(project).name} for every client"

    words = []
    state, source = rules.get((None, None), ("on", ()))
    ons = [p for (p, tool), (s, _) in rules.items() if p and tool is None and s == "on"]
    if state == "off":
        if _had_on(change, name, None) - set(source):
            where = " outside its project" if ons else ""
            words.append(f"{name} will be off in every client{where}, as {who(source)} had it.")
        elif ons:
            words.append(f"{name} is on only in its project{'s' if len(ons) > 1 else ''}.")
        else:
            words.append(f"{name} stays off, as it was.")
        if not ons:
            return words, True
    tools: dict[tuple, list[str]] = {}
    for (project, tool), (s, source) in rules.items():
        if s != "off" or (project, tool) == (None, None):
            continue
        changed = bool(_had_on(change, name, project) - set(source))
        if tool is None and project is not None and state != "off":
            folder = Path(project).name
            words.append(
                f"{name} will be off {place(project)}, as {who(source)} had it."
                if changed
                else f"{name} stays off in {folder}, as it was."
            )
        elif tool is not None and changed:
            tools.setdefault((project, source), []).append(tool)
    for (project, source), names in tools.items():
        off = f"{join_words(names)} of {name} will be off {place(project)}"
        words.append(f"{off}, as {who(source)} had it.")
    return words, False


def _offering(inventory) -> set[str]:
    """The clients whose `kitden` entry is on: they offer the Kitden gateway's tools."""
    return {s["client"] for s in setup_server_state(inventory) if kitden_on(s)}


def _offering_clients(inventory, but: str | None = None) -> list[str]:
    """The clients that offer the Kitden gateway's tools, in CLIENTS order, but `but`."""
    offering = _offering(inventory)
    return [c for c in CLIENTS if c in offering and c != but]


def _offered_words(inventory, state: str, word: str, line: str, after: str) -> list[dict]:
    """Each client that offers the gateway's tools gets `state` and `word`; the first one's
    note is `line` and then `after`. With none, the note says no client offers them."""
    clients = _offering_clients(inventory)
    if not clients:
        return [{"note": f"{line} {NO_GATEWAY_CLIENT}"}]
    out = [{"client": c, "state": state, "word": word} for c in clients]
    out[0]["note"] = f"{line} {after}"
    return out


def _two_of_a_name(inventory, client: str, names, leaving: set) -> str | None:
    """The words for a client that will offer gateway servers named like direct entries of its
    own that stay (not in `leaving`, its (client, name) pairs): it will have both."""
    both = sorted(
        {
            i.name
            for i in inventory.items
            if i.kind is ItemKind.MCP_SERVER
            and i.client == client
            and i.name in names
            and i.via_gateway is None
            and (i.client, i.name) not in leaving
            and not is_own_entry(i)
        }
    )
    if not both:
        return None
    named = f"named {both[0]}" if len(both) == 1 else "of each of those names"
    who = CLIENT_WORDS[client]
    return f"{who} keeps its own {join_words(both)} too, so it will have two servers {named}."


def _kitden_move_words(
    change: Change, inventory, home: Path | None, claude: ClaudeFolder | None
) -> list[dict]:
    """A move into the Kitden gateway: every client with the `kitden` entry offers the moved
    tools, also one that did not have the server. One line says which, what the rules carried
    over from the clients do, and which servers the gateway had already."""
    offering = _offering(inventory)
    offering |= {s.client for s in change.steps if s.client in CLIENTS and s.name == SETUP_NAME}
    leaving = [s for s in change.steps if s.client in CLIENTS and s.name != SETUP_NAME]
    removed = {s.client for s in leaving}
    gone = {(s.client, s.name) for s in leaving}
    written = moved_in(change)
    servers = list(dict.fromkeys([*written, *(s.name for s in leaving)]))
    # A held server is updated when its entry was there before, and kept when it is the same.
    # A move updates it only with new secret values or a longer start time (actions.py).
    updates = [
        s
        for s in change.steps
        if s.client == KITDEN
        and s.edit is not None
        and s.edit.key[0] == "servers"
        and s.edit.before not in (ABSENT, None)
    ]
    updated = [s.edit.key[1] for s in updates if s.edit is not None]
    kept = [name for name in servers if name not in written]
    known = [p.path for p in inventory.projects]
    settings = load_settings(home) if home is not None else None
    rules = _kitden_rules(change)
    strict = _strict_servers(change)
    said, offered = [], []
    held = {*updated, *kept}
    for name in servers:
        if settings is not None and name in held:
            words, off = _held_words(name, settings, known)
        else:
            words, off = _server_words(change, name, rules.get(name, {}))
        said += words
        if name in strict:  # a move carries strict mode only with the server's tools known
            ruled = rules.get(name, {})
            on = [tool for (p, tool), (s, _) in ruled.items() if p is None and tool and s == "on"]
            said.append(_strict_line(name, True, on))
        if not off:
            offered.append(name)
    out = []
    for client in CLIENTS:
        if client in offering:
            word = STATE_WORDS["gw"] if offered else STATE_WORDS["off"]
            out.append({"client": client, "state": "gw" if offered else "off", "word": word})
        elif client in removed:
            out.append({"client": client, "state": "off", "word": "Removed"})
    if not out:
        return out
    line = []
    if offering and offered:
        who = join_words([CLIENT_WORDS[c] for c in CLIENTS if c in offering])
        whose = "its" if len(servers) == 1 else "their"
        what = f"{whose} tools" if offered == servers else f"the tools of {join_words(offered)}"
        line.append(f"{who} will offer {what} through Kitden.")
    for step in updates:
        what = "the new token" if step.keychain else "a longer start time"
        line.append(f"{step.name} in the Kitden gateway gets {what}.")
    if kept:
        line.append(f"{join_words(kept)} {_is(kept)} in the Kitden gateway already.")
    line += said
    new = [name for name in offered if name not in kept]
    if new and "claude_code" in offering and claude and claude_allows_kitden(claude, known):
        line.append(
            "Claude Code allows every Kitden tool without asking; after the move that includes "
            f"the tools of {join_words(new)}."
        )
    for step in change.steps:
        edit = step.edit
        if (
            step.client == KITDEN
            and edit is not None
            and edit.key[0] == "servers"
            and isinstance(edit.after, dict)
            and edit.after.get("url")
        ):
            line.append(f"Kitden asked {edit.key[1]} once whether it needs a sign-in.")
    items = [i for s in change.steps for i in s.keychain]
    line += _replaced(items)
    if items:
        line.append(TO_KEYCHAIN.format(store=secret_store_name()))
    line.append("Applies to new sessions.")
    out[0]["note"] = " ".join(line)
    # Each client whose own switches for the servers do not carry over says so.
    for entry in out:
        client = entry["client"]
        left = list(
            dict.fromkeys(s.name for s in leaving if s.client == client and s.switches_left)
        )
        notes = [entry.get("note")]
        if client in offering:
            notes.append(_two_of_a_name(inventory, client, servers, gone))
        if client == "cursor" and client in removed:
            notes.append(CURSOR_SWITCHES)
        if left:
            notes.append(
                f"{CLIENT_WORDS[client]}'s own switches for {join_words(left)} do not carry over; "
                "the gateway keeps its rules."
            )
        if any(notes):
            entry["note"] = " ".join(n for n in notes if n)
    return out


def _held_words(name: str, settings: dict, known: list[str]) -> tuple[list[str], bool]:
    """What the gateway's own rules, which stay, do to a server it holds already, and whether
    it is off everywhere."""
    rules = settings["rules"]
    everywhere = own_state(rules["global"], name, None) or "on"
    other = [
        Path(p).name
        for p in known
        if own_state(rules["projects"].get(p), name, None) not in (None, everywhere)
    ]
    if everywhere == "on":
        return ([f"{name} stays off in {join_words(other)}."] if other else []), False
    if other:
        return [f"{name} is on only in {join_words(other)}."], False
    return [f"{name} stays off in every client."], True


RULE_WORDS = {"on": "On", "off": "Off"}


def _kept(projects: dict, known: list[str], server: str, tools: list, state: str) -> dict:
    """The known projects whose own rule keeps one of `tools` (None: the whole server) at
    the other state when all projects get `state`: project -> those tools, in order."""
    kept: dict[str, list] = {}
    for p in known:
        for tool in tools:
            if own_state(projects.get(p), server, tool) not in (None, state):
                kept.setdefault(p, []).append(tool)
    return kept


def _kept_words(kept: dict, state: str, with_tools: bool) -> str:
    """Where own rules keep the other state, for example: on in website, which has its own
    rule. With `with_tools` it names the tools: on for create_issue in website, …"""
    other = "off" if state == "on" else "on"
    places = [
        f"{join_words(tools)} in {Path(p).name}" if with_tools else Path(p).name
        for p, tools in kept.items()
    ]
    which = "which has its own rule" if len(kept) == 1 else "which have their own rules"
    return f"{other} {'for ' if with_tools else 'in '}{join_words(places)}, {which}"


# The gateway reads the rules again on each call, but a client keeps the list it was offered.
AT_ONCE = (
    "A tool turned off is refused at once; a call already running is not stopped. The client "
    "shows the new list in a new session."
)


def _rule_words(change: Change, inventory, home: Path) -> list[dict]:
    """One switch of the Kitden gateway: what the server or tool will be in each client that
    offers the gateway's tools, and one line that says it with the project. Rules are read along
    the project's chain, as the gateway reads them (see `project_chain`): following all
    projects, it is what the projects around it or all projects have."""
    edit = change.steps[0].edit
    assert edit is not None
    project, server, tool = rule_parts(edit.key)
    settings = load_settings(home)
    projects = settings["rules"]["projects"]
    known = [p.path for p in inventory.projects]
    chain = project_chain(project, home, known) if project else []
    what = server if tool is None else f"{tool} of {server}"
    where = "all projects" if project is None else Path(project).name
    if edit.after is ABSENT:  # only a project follows all projects
        rest = [p for p in chain if p != project]
        state = state_in(settings, rest, server, tool)
        by = deciding_project(settings, rest, server, tool)
        source = "all projects" if by is None else Path(by).name
        word = f"Follows {source}"
        line = f"{what} will be {state} in {where}, as in {source}"
    else:
        state, word = edit.after, RULE_WORDS[edit.after]
        line = f"{what} will be {state} in {where}"
    if tool is not None and state == "on" and state_in(settings, chain, server, None) == "off":
        line += f", but {server} is off there"
    line += "."
    if project is None:
        kept = _kept(projects, known, server, [tool], state)
        if kept:
            line += f" It stays {_kept_words(kept, state, with_tools=False)}."
    return _offered_words(inventory, state, word, line, AT_ONCE)


def _rules_words(change: Change, inventory, home: Path) -> list[dict]:
    """The batch switch: several tools of one server on or off in one project or all, named,
    with each project whose own rule keeps one of them as it is, what the hints are worth and
    what a real guarantee takes."""
    edits = [s.file_edit for s in change.steps if s.edit is not None]
    project, server, _ = rule_parts(edits[0].key)
    names = [str(rule_parts(e.key)[2]) for e in edits]
    state = edits[0].after
    where = "all projects" if project is None else Path(project).name
    count = f"{len(names)} {'tool' if len(names) == 1 else 'tools'}"
    first = f"{count} of {server} will be {state} in {where}: {', '.join(names)}."
    if project is None:
        known = [p.path for p in inventory.projects]
        projects = load_settings(home)["rules"]["projects"]
        kept = _kept(projects, known, server, names, state)
        if kept:
            first += f" They stay {_kept_words(kept, state, with_tools=True)}."
    line = " ".join(
        (
            first,
            "Hints come from the server and names are a guess; check the list.",
            GUARANTEE.format(server=server),
        )
    )
    return _offered_words(inventory, state, RULE_WORDS[state], line, AT_ONCE)


def _strict_words(change: Change, inventory, home: Path) -> list[dict]:
    """The strict switch of a held server: one line that says what strict mode does, for each
    client that offers the gateway's tools."""
    edit = change.steps[0].edit
    assert edit is not None
    server, on = edit.key[2], edit.after == "strict"
    known = load_tools(home).get(server)
    # Strict on keeps every known tool on that is not off for all projects (`strict_steps`).
    rules = load_settings(home)["rules"]["global"]
    kept = None
    if known is not None:
        kept = [t["name"] for t in known if own_state(rules, server, t["name"]) != "off"]
    line = _strict_line(server, on, kept)
    word = "Strict" if on else "Not strict"
    # Strict on turns tools off, so they are refused at once; strict off only adds tools.
    after = AT_ONCE if on else "Applies to new sessions."
    return _offered_words(inventory, "gw", word, line, after)


def home_path(path: str, home: Path) -> str:
    """A path under the home folder as ~/…, for example ~/.claude.json; any other as it is."""
    try:
        return f"~/{Path(path).relative_to(home)}"
    except ValueError:
        return path


def _gateway_remove_words(change: Change, inventory, into: str | None = None) -> list[dict]:
    """A server leaves the Kitden gateway: each client that offers the gateway's tools loses
    it. The note says whether a client still has its own entry for it. `into` is the client
    that gets its own entry in the same change: it keeps the server, so it is not listed as
    losing it."""
    server = change.steps[0].name

    direct = [
        c
        for c in CLIENTS
        if any(
            i.client == c
            and i.kind is ItemKind.MCP_SERVER
            and i.name == server
            and i.via_gateway is None
            for i in inventory.items
        )
    ]
    lines = []
    if direct:
        who = join_words([CLIENT_WORDS[c] for c in direct])
        own = "has its own entry" if len(direct) == 1 else "have their own entries"
        lines.append(f"{who} still {own} for {server}.")
    alone = f"Only {CLIENT_WORDS[into]} then loads {server}." if into else None
    first = " ".join(lines) or alone or f"{server} is then in no client."
    entries = [s.edit.before for s in change.steps if s.edit and s.edit.key[0] == "servers"]
    held = entries[0] if entries else None
    if isinstance(held, dict) and references_in(held):
        first += f" Its secrets stay in your {secret_store_name()} under kitden."
    clients = _offering_clients(inventory, but=into)
    if not clients:
        return [{"note": f"{first} Undo brings it back."}]
    out = [{"client": c, "state": "off", "word": "Removed"} for c in clients]
    out[0]["note"] = f"{first} Open sessions refuse its tools at once. Undo brings it back."
    return out


def _replaced(items) -> list[str]:
    """A line for each secret store item that is there already."""
    store = secret_store_name()
    return [
        f"{i.server}/{i.key} is already in your {store}; its value will be replaced."
        for i in items
        if i.existed
    ]


def _keychain_words(change: Change) -> list[dict]:
    """A held server's secrets go to the Keychain. The clients see no change."""
    items = [i for s in change.steps for i in s.keychain]
    moved = MOVE_SECRETS.format(server=change.steps[0].name, store=secret_store_name())
    lines = [*_replaced(items), moved]
    return [{"note": " ".join(lines)}]


def _put_back_words(change: Change, inventory, home: Path, leaves: bool = False) -> list[dict]:
    """A held server written into clients: each loads it, and says when the entry holds a
    secret, and when it then also gets the server through the Kitden gateway. `leaves` is true
    when the server leaves the gateway in the same change, so no client gets it twice."""
    settings = load_settings(home)
    offering = _offering(inventory)
    out = []
    for step in change.steps:
        edit = step.edit
        assert edit is not None
        entry = {"client": step.client, "state": "on", "word": STATE_WORDS["on"]}
        notes = []
        if redact(edit.after)[1]:
            notes.append(f"This writes a secret into {home_path(edit.path, home)}.")
        if (
            step.client in offering
            and not leaves
            and state_in(settings, [], step.name, None) == "on"
        ):
            notes.append(
                f"{CLIENT_WORDS[step.client]} then loads {step.name} twice: directly and "
                "through the Kitden gateway. Remove it from the gateway to keep one."
            )
        if notes:
            entry["note"] = " ".join(notes)
        out.append(entry)
    return out


def _move_out_words(change: Change, inventory, home: Path) -> list[dict]:
    """A server moves out of the gateway into one client: that client loads it from its own
    file, as for a put back; every other client that used the gateway loses it."""
    into = replace(change, steps=[s for s in change.steps if s.client != KITDEN])
    gone = replace(change, steps=[s for s in change.steps if s.client == KITDEN])
    return [
        *_put_back_words(into, inventory, home, leaves=True),
        *_gateway_remove_words(gone, inventory, into=into.steps[0].client),
    ]


def _second_secret(step, home: Path) -> str | None:
    """The note for a copied MCP entry that holds a secret, else None."""
    edit = step.edit
    assert edit is not None
    if redact(edit.after)[1]:
        return f"This makes a second copy of a secret in {home_path(edit.path, home)}."
    return None


def _add_server_words(change: Change, home: Path) -> list[dict]:
    """A server copied into clients: each loads it, and says when the copy holds a secret."""
    out = []
    for step in change.steps:
        entry = {"client": step.client, "state": "on", "word": STATE_WORDS["on"]}
        note = _second_secret(step, home)
        if note:
            entry["note"] = note
        out.append(entry)
    return out


MCP_KEYS = ("mcpServers", "mcp_servers")  # the first key of an MCP entry in each client file


def _align_words(
    change: Change, inventory, skills: list[dict], home: Path | None, cursor_imports: bool
) -> list[dict]:
    """Add missing: each client a step writes to, or a copied skill folder reaches, loads what
    it gets. As for the single adds: a client that then reads a skill in two folders says so, a
    copied MCP entry with a secret says so, and Cursor gets a Claude Code plugin too."""
    reached = {s.client for s in change.steps}
    reached |= {c for s in change.steps if s.copy for c in s.copy.readers}
    copies = replace(change, steps=[s for s in change.steps if s.copy])
    twice = {e["client"]: e for e in _skill_words(copies, inventory, skills) if "note" in e}
    notes: dict[str, list[str]] = {}
    for step in change.steps:
        if home is not None and step.edit is not None and step.edit.key[0] in MCP_KEYS:
            note = _second_secret(step, home)
            if note:
                notes.setdefault(step.client, []).append(note)
    plugin = any(
        s.client == "claude_code" and "@" in s.name and s.copy is None and s.link is None
        for s in change.steps
    )
    if plugin and cursor_imports:
        reached.add("cursor")
        notes.setdefault("cursor", []).append(CURSOR_IMPORT["note"])
    out = []
    for client in CLIENTS:
        if client not in reached:
            continue
        entry = dict(
            twice.get(client, {"client": client, "state": "on", "word": STATE_WORDS["on"]})
        )
        said = list(dict.fromkeys([entry.get("note"), *notes.get(client, [])]))
        if any(said):
            entry["note"] = " ".join(n for n in said if n)
        out.append(entry)
    return out


# What the kitden entry brings to a client, or takes with it: the gateway's servers, with their
# number, and Kitden's own read of the setup. A tray row says it (dock.js rowWords).
# gateway-details.js disconnectNote says it before the preview, without the number.
GETS_NOTE = "{client} gets {servers}Kitden's own read of your setup."
DISCONNECT_NOTE = "{client} loses {servers}Kitden's own read of your setup."
OWN_STAY = " Servers it sets up on its own stay."


def _entry_note(words: str, client: str, home: Path | None) -> str:
    """GETS_NOTE or DISCONNECT_NOTE for `client`, with the number of servers the Kitden gateway
    holds in `home`; none named when it holds none."""
    n = len(load_settings(home)["servers"]) if home is not None else 0
    servers = "the Kitden gateway's server and " if n == 1 else ""
    servers = f"the Kitden gateway's {n} servers and " if n > 1 else servers
    said = words.format(client=CLIENT_WORDS.get(client, client), servers=servers)
    return said + (OWN_STAY if n and words == DISCONNECT_NOTE else "")


def _gateway_add_words(inventory) -> list[dict]:
    """A server added to the Kitden gateway: each client whose `kitden` entry is on offers it.
    No client file changes, so a client without that entry does not get it."""
    clients = _offering_clients(inventory)
    if not clients:
        return [{"note": NO_GATEWAY_CLIENT}]
    state, word = AFTER_WORDS[GATEWAY_ADD]
    return [{"client": c, "state": state, "word": word} for c in clients]


def _disconnect_words(change: Change, home: Path | None) -> list[dict]:
    """Each client loses its kitden entry, and the note says what that takes."""
    out = []
    for step in change.steps:
        if any(e["client"] == step.client for e in out):
            continue
        state, word = AFTER_WORDS[CLIENT_DISCONNECT]
        note = _entry_note(DISCONNECT_NOTE, step.client, home)
        out.append({"client": step.client, "state": state, "word": word, "note": note})
    return out


def _rules(path: Path, key: str) -> dict:
    """One key's object in a Claude Code settings file as read now; {} when it has none."""
    return as_dict(read_object(path).get(key))


def _skill_keepers(inventory, home: Path, claude: ClaudeFolder, name: str) -> str | None:
    """The projects where a skill turned off for all projects stays on, in words: each whose own
    `skillOverrides` (shared or local, local winning) names it and keeps it on."""
    keeps = []
    for path in dict.fromkeys(p.path for p in inventory.projects):
        root = Path(path)
        if claude.is_own(root):
            continue  # its .claude/settings.json is the user's own file
        rules = _rules(root / ".claude/settings.json", "skillOverrides")
        for local in local_files(root, home):
            rules.update(_rules(local, "skillOverrides"))
        if name in rules and rules[name] != "off":
            keeps.append(root.name)
    if not keeps:
        return None
    words = KEEPS_ITS_RULE if len(keeps) == 1 else KEEP_THEIR_RULES
    return words.format(folders=join_words(keeps))


def _repo_folder(step) -> Path | None:
    """The repository root whose local file holds a project's rule, when it is not the project's
    own folder (claude_code.py `git_root`; `cwd` names the project)."""
    folder = Path(step.edit.path).parent.parent
    if step.scope is not Scope.LOCAL or not step.cwd:
        return None
    return None if os.path.realpath(step.cwd) == os.path.realpath(folder) else folder


def _skill_rule_words(change: Change, inventory, home: Path, claude: ClaudeFolder) -> list[dict]:
    """A skill or a plugin turned off, or a skill set to Name only: that state in its client.
    For all projects in Claude Code, the note names each project whose own settings may keep it
    on. A project's own rule taken out: the state the shared settings give it (the user's file,
    then the project's shared file). A rule that makes a project's local settings file names it
    once (git may not ignore it), and a rule written to, or taken out of, a repository root's
    file says it reaches all of that folder. A rule taken out of two local files is one entry."""
    out = []
    made: set[str] = set()
    steps: dict[tuple[str, str], list] = {}
    for step in change.steps:
        steps.setdefault((step.client, step.name), []).append(step)
    for (client, name), group in steps.items():
        step = group[0]
        edit = step.edit
        assert edit is not None
        name_only = edit.after == "name-only"
        entry = {
            "client": client,
            "state": "name-only" if name_only else "off",
            "word": SKILL_STATE_WORDS["name-only"] if name_only else STATE_WORDS["off"],
        }
        notes = []
        new_file = step.scope is Scope.LOCAL and not Path(edit.path).exists()
        if new_file and edit.after is not ABSENT and edit.path not in made:
            made.add(edit.path)
            notes.append(NEW_LOCAL_FILE.format(folder=Path(edit.path).parent.parent.name))
        if edit.after is ABSENT and step.scope is Scope.USER:
            # The user's own key taken out: on for all projects.
            entry = {"client": client, "state": "on", "word": STATE_WORDS["on"]}
        elif edit.after is ABSENT:
            key = edit.key[0]
            project = Path(step.cwd) if step.cwd else Path(edit.path).parent.parent
            shared = [claude.settings, project / ".claude/settings.json"]
            values = [_rules(f, key)[name] for f in shared if name in _rules(f, key)]
            last = values[-1] if values else None  # a hand-edited value may be a list or object
            off = last in ("off", False)
            state = "off" if off else "name-only" if last == "name-only" else "on"
            entry = {"client": client, "state": state, "word": FOLLOWS_SHARED}
        elif client == "claude_code" and step.scope is Scope.USER:
            note = _skill_keepers(inventory, home, claude, name)
            if note:
                notes.append(note)
        repo = next((f for f in map(_repo_folder, group) if f is not None), None)
        if repo is not None:
            words = REPO_RULE_OUT if edit.after is ABSENT else REPO_RULE
            notes.append(words.format(folder=repo.name))
        if notes:
            entry["note"] = " ".join(notes)
        out.append(entry)
        if edit.key[0] != "enabledPlugins" or all(_repo_folder(s) for s in group):
            continue
        # Cursor reads the project's own file too, not its repository root's. It is named only
        # when a scan after the edit gives it this state (clients/cursor.py `_claude_plugins`).
        here = os.path.realpath(step.cwd or "")
        known = next((p for p in inventory.projects if os.path.realpath(p.path) == here), None)
        if known is None:
            continue
        path = known.path
        view = effective_view(inventory, "cursor", path)
        has = [i for i in view.off if i.project] if edit.after is ABSENT else view.items
        if not any(i.kind is ItemKind.PLUGIN and i.name == name for i in has):
            continue
        copies = {
            i.project: i.enabled
            for i in inventory.items
            if i.client == "cursor" and i.kind is ItemKind.PLUGIN and i.name == name
        }
        user = copies.get(None, Enabled.OFF)
        if edit.after is not ABSENT:
            # A `false` shows for an install of the folder's own, or in a folder Cursor lists.
            if copies.get(path, Enabled.OFF) is not Enabled.ON and (
                path in copies or "cursor" not in known.known_by
            ):
                continue
        elif entry["state"] == "on" and user is not Enabled.ON:
            # Off there with no user install that is on: an install of the folder's own, which
            # Cursor loads only on a `true`. With an unread user file that is not known.
            project_rules = _rules(Path(path) / ".claude/settings.json", "enabledPlugins")
            if user is Enabled.UNKNOWN or project_rules.get(name) is not True:
                continue
        cursor = {"client": "cursor", "state": entry["state"], "word": entry["word"]}
        if edit.after is not ABSENT:
            keeps = cursor_keeps(inventory, name, path, removed=False)
            cursor["note"] = CURSOR_KEEPS.format(keeps) if keeps else CURSOR_REMOVE["note"]
            if keeps:
                cursor |= {"state": "on", "word": "Loads once"}
        out.append(cursor)
    return out


def _skill_limit_words(change: Change) -> list[dict]:
    """The skill list's limit: Claude Code's share or Codex's tokens it is set to, or the default
    when the key goes."""
    out = []
    for step in change.steps:
        edit = step.edit
        assert edit is not None
        codex = step.client == "codex"
        if edit.after is ABSENT:
            word = (
                CODEX_AFTER_DEFAULT
                if codex
                else LIMIT_AFTER_DEFAULT.format(share=percent(CLAUDE_SHARE))
            )
        elif codex:
            word = LIMIT_AFTER.format(share=TOKENS.format(n=f"{edit.after:,}"))
        else:
            word = LIMIT_AFTER.format(share=percent(edit.after))
        out.append({"client": step.client, "state": "on", "word": word})
    return out


def after_words(
    change: Change,
    inventory,
    cursor_imports: bool = False,
    skills: list[dict] | None = None,
    home: Path | None = None,
    claude: ClaudeFolder | None = None,
) -> list[dict]:
    """One entry per client: {"client", "state", "word"}, in step order.

    With `cursor_imports` (Cursor loads Claude Code's plugins), a plugin added to Claude Code
    names Cursor last, with a note. `skills` are the skill list's rows a skill copy takes.
    `home` is the folder whose Kitden gateway a change to it reads, and `claude` where Claude Code
    keeps the user's files; by default the one the environment says.
    """
    if claude is None and home is not None:
        claude = claude_folder(home)
    if change.action == "skill.remove" and change.steps:
        return _skill_remove_words(change, inventory)
    if change.action in ("skill.install", "plugin.skills") and change.steps:
        return _skill_words(change, inventory, skills or [])
    if change.action == GATEWAY_RULE and home is not None:
        return _rule_words(change, inventory, home)
    if change.action == GATEWAY_RULES and change.steps and home is not None:
        return _rules_words(change, inventory, home)
    if change.action == GATEWAY_STRICT and home is not None:
        return _strict_words(change, inventory, home)
    if change.action == GATEWAY_REMOVE and change.steps:
        return _gateway_remove_words(change, inventory)
    if change.action == GATEWAY_KEYCHAIN and change.steps:
        return _keychain_words(change)
    if change.action == GATEWAY_PUT_BACK and home is not None:
        return _put_back_words(change, inventory, home)
    if change.action == GATEWAY_MOVE_OUT and change.steps and home is not None:
        return _move_out_words(change, inventory, home)
    if change.action == CLIENT_DISCONNECT:
        return _disconnect_words(change, home)
    if change.action == GATEWAY_ADD:
        return _gateway_add_words(inventory)
    if change.action == SKILL_RULE and home is not None and claude is not None:
        return _skill_rule_words(change, inventory, home, claude)
    if change.action == SKILL_LIMIT and change.steps:
        return _skill_limit_words(change)
    if change.action == MCP_ADD and home is not None:
        return _add_server_words(change, home)
    if change.action == PROJECT_ALIGN:
        return _align_words(change, inventory, skills or [], home, cursor_imports)
    if change.action == "gateway.move":
        return _kitden_move_words(change, inventory, home, claude)
    out: list[dict] = []
    for step in change.steps:
        if any(e["client"] == step.client for e in out):
            continue
        state, word = AFTER_WORDS.get(change.action, ("on", "Changed"))
        entry = {"client": step.client, "state": state, "word": word}
        if change.action in ("plugin.disable", "plugin.remove") and _other_copy_loads(
            inventory, step.client, step.name
        ):
            entry = _plugin_none_in(
                inventory, {**entry, "state": "on", "word": "Loads once"}, step.name
            )
        out.append(entry)
    if change.action == SETUP_SERVER and home is not None:
        held = load_settings(home)["servers"]
        for entry in out:
            gets = _entry_note(GETS_NOTE, entry["client"], home)
            twice = _two_of_a_name(inventory, entry["client"], held, set())
            entry["note"] = f"{gets} {twice}" if twice else gets
    to_claude = any(s.client == "claude_code" for s in change.steps)
    # Cursor imports Claude Code's plugins, a project's in that project (docs/clients.md).
    if change.action == "plugin.install" and to_claude and cursor_imports:
        out.append(dict(CURSOR_IMPORT))
    removal = change.steps[0] if change.action == "plugin.remove" and change.steps else None
    if removal and to_claude and cursor_imports:
        project = None
        if removal.scope is not Scope.USER:
            # Cursor's item for the project, as the scan spells it; none when Cursor does not
            # have the plugin there.
            copies = [
                i
                for i in inventory.items
                if (i.client, i.kind, i.name) == ("cursor", ItemKind.PLUGIN, removal.name)
            ]
            here = os.path.realpath(removal.cwd or "")
            theirs = next(
                (i for i in copies if i.project and os.path.realpath(i.project) == here), None
            )
            if theirs is None:
                return out
            # Off there beside a user install that is on: the folder says `false`. Whether that
            # goes with the install is not known, so Cursor is not named.
            user_on = any(i.project is None and i.enabled is Enabled.ON for i in copies)
            if theirs.enabled is Enabled.OFF and user_on:
                return out
            project = theirs.project
        # With a copy of its own it still loads one.
        keeps = cursor_keeps(inventory, removal.name, project)
        if keeps:
            note = CURSOR_KEEPS.format(keeps)
            entry = {"client": "cursor", "state": "on", "word": "Loads once", "note": note}
            out.append(entry if project else _plugin_none_in(inventory, entry, removal.name))
        else:
            out.append(dict(CURSOR_REMOVE))
    return out
