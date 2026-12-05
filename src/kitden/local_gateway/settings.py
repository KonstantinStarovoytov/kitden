"""The local gateway's settings, rules and tool cache.

The settings file holds the servers and the rules. It changes only through the change engine
(preview, Apply with a backup, verify, Undo). The tool cache holds what each server answered to
`tools/list`; it is found data, so Rescan and the gateway write it directly.

Rules: for each server "on" or "off", and a state for each tool. Rules are read along a chain
of known projects (see project.project_chain): the deepest project with its own state wins, then
the next, then the global rule; with no rule a server or a tool is on.
"""

import json
import re
from collections.abc import Sequence
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from kitden.changes.atomic import RefusedWriteError, write_atomic
from kitden.changes.json_splice import ABSENT
from kitden.gateways import data_dir, private_data_dir
from kitden.model import Change, FileEdit, Scope, Step

SETTINGS_FILE = "gateway.json"
# The settings file's format, kept in it as "version". A file with no version (from an earlier
# Kitden) reads the same. A new format that older files cannot be read as raises it.
FORMAT = 1
TOOLS_FILE = "gateway-tools.json"
CALLS_FILE = "gateway-calls.json"
# In a server's object in the calls file: the UTC minute its calls are counted from. A tool
# literally named "@since" is not counted.
SINCE_KEY = "@since"
# Which server each bare tool name belongs to, so a server added later cannot take it.
NAMES_FILE = "gateway-names.json"
# The remote servers that turned down a call (HTTP 401 or 403), with the time: they need a token.
REFUSED_FILE = "gateway-refused.json"
# What each held server says it does, in its own words (its description, else its instructions).
ABOUT_FILE = "gateway-about.json"
# What a catalog said of each held server it lists: its entry (url, or command and args), its
# description and the values it requires. Used only while the held entry is still that one.
CATALOG_FILE = "gateway-catalog.json"
CLIENT = "kitden"
STATES = ("on", "off")
# A Codex entry's own start time; the move carries it and the gateway waits that long.
START_TIME = "startup_timeout_sec"
# Project folders in a local server's arguments; the gateway fills in the project it found.
PLACEHOLDERS = ("${workspaceFolder}", "${CLAUDE_PROJECT_DIR}", "${CLAUDE_PROJECT_DIR:-.}")
CHOOSE_SERVER = "Choose a server in the Kitden gateway."


def fill_placeholders(arg: str, folder: str) -> str:
    """An argument with each project folder placeholder (PLACEHOLDERS) filled in."""
    for placeholder in PLACEHOLDERS:
        arg = arg.replace(placeholder, folder)
    return arg


def as_dict(value: Any) -> dict:
    """The value when it is a dict, else {}."""
    return value if isinstance(value, dict) else {}


def read_object(path: Path) -> dict:
    """A JSON file's object as read now; {} when it is missing or not a JSON object."""
    try:
        return as_dict(json.loads(path.read_text()))
    except (OSError, ValueError):
        return {}


def load_settings(home: Path) -> dict:
    """The gateway's servers and rules; a missing or unreadable file reads as empty."""
    return _settings(read_object(data_dir(home) / SETTINGS_FILE))


def _settings(data: dict) -> dict:
    rules = as_dict(data.get("rules"))
    return {
        **data,
        "servers": as_dict(data.get("servers")),
        "rules": {
            "global": as_dict(rules.get("global")),
            "projects": as_dict(rules.get("projects")),
        },
    }


def settings_unreadable(home: Path) -> bool:
    """True when the settings file is there but is not a JSON object. It then reads as empty,
    and the page says so."""
    try:
        return not isinstance(json.loads((data_dir(home) / SETTINGS_FILE).read_text()), dict)
    except FileNotFoundError:
        return False
    except (OSError, ValueError):
        return True


def load_tools(home: Path) -> dict[str, list[dict]]:
    """Each server's known tools, by server name. Entries that are not tools are left out."""
    data = read_object(data_dir(home) / TOOLS_FILE)
    return {
        server: [t for t in tools if isinstance(t, dict) and isinstance(t.get("name"), str)]
        for server, tools in data.items()
        if isinstance(tools, list)
    }


def save_tools(home: Path, server: str, tools: list[dict]) -> None:
    """Replace one server's known tools. Each is kept as name, description and inputSchema,
    and its title and annotations (the read-only and destructive hints) when it has them. A tool
    the server did not list before could not be called until now, so a server whose calls are
    counted has that day moved to today (mark_counting)."""
    # No lock on purpose: the write is atomic, and a list lost in a race is written again on the
    # next start or Rescan.
    folder = private_data_dir(home)
    cache = load_tools(home)
    known = {tool["name"] for tool in cache.get(server, [])}
    cache[server] = [
        {
            "name": tool["name"],
            "description": tool.get("description") or "",
            "inputSchema": tool.get("inputSchema") or {"type": "object"},
            **{key: tool[key] for key in ("title", "annotations") if tool.get(key)},
        }
        for tool in tools
    ]
    write_atomic(folder / TOOLS_FILE, json.dumps(cache, indent=2).encode())
    if any(tool["name"] not in known for tool in cache[server]):
        # The list is kept; a start that cannot be moved must not fail the caller.
        with suppress(OSError):
            mark_counting(home, server, restart=True)


def load_about(home: Path) -> dict[str, str]:
    """What each held server says it does, as its last tool read found it."""
    data = read_object(data_dir(home) / ABOUT_FILE)
    return {server: text for server, text in data.items() if isinstance(text, str)}


def save_about(home: Path, server: str, text: str | None) -> None:
    """Keep what a server says it does; None forgets it. Nothing is written when it is the same.
    Like the tool cache, no lock: the write is atomic."""
    about = load_about(home)
    if about.get(server) == text:
        return
    if text:
        about[server] = text
    else:
        about.pop(server, None)
    write_atomic(private_data_dir(home) / ABOUT_FILE, json.dumps(about, indent=2).encode())


def load_catalog_notes(home: Path) -> dict[str, dict]:
    """What a catalog said of each server, by its name (see CATALOG_FILE)."""
    data = read_object(data_dir(home) / CATALOG_FILE)
    return {name: note for name, note in data.items() if isinstance(note, dict)}


def save_catalog_note(home: Path, server: str, note: dict) -> bool:
    """Keep what a catalog says of a server; True when it changed (nothing is written when it is
    the same). Like the tool cache, no lock: the write is atomic."""
    notes = load_catalog_notes(home)
    if notes.get(server) == note:
        return False
    notes[server] = note
    write_atomic(private_data_dir(home) / CATALOG_FILE, json.dumps(notes, indent=2).encode())
    return True


def _unpinned(args: Any) -> list[str]:
    """A command's arguments without a package version: `pkg@1.2.0` and `pkg==1.2.0` read as
    `pkg` (a scoped `@scope/pkg` keeps its scope), so a catalog's newer version still matches."""
    if not isinstance(args, list):
        return []
    return [re.sub(r"(?<=.)@[^@/]+$|==[^=]+$", "", str(arg)) for arg in args]


def same_entry(given: Any, entry: dict) -> bool:
    """Whether a catalog's entry is this held entry: the same url, or the same command with the
    same arguments, whatever package version each pins."""
    if not isinstance(given, dict):
        return False
    if given.get("url"):
        return given["url"] == entry.get("url")
    return (
        bool(given.get("command"))
        and given.get("command") == entry.get("command")
        and (_unpinned(given.get("args")) == _unpinned(entry.get("args")))
    )


def catalog_note(notes: dict[str, dict], server: str, entry: dict) -> dict | None:
    """The catalog's note on a held server, only while its entry is the one the catalog gave
    (same_entry)."""
    note = notes.get(server)
    return note if note and same_entry(note.get("entry"), entry) else None


def missing_value(note: dict | None, entry: dict) -> dict | None:
    """The first value the catalog says the server requires that its entry does not have: a
    header or an env variable ({field, name, label, prefix}), or None. A header name matches in
    any case, as HTTP reads it, and a browser sign-in gives the Authorization header."""
    for field in (note or {}).get("fields") or []:
        if not isinstance(field, dict) or field.get("field") not in ("headers", "env"):
            continue
        name = str(field.get("name", ""))
        have = entry.get(field["field"]) or {}
        if field["field"] == "headers":
            given = {str(key).lower() for key in have}
            if entry.get("sign_in"):
                given.add("authorization")
            if name.lower() not in given:
                return field
        elif name not in have:
            return field
    return None


def load_names(home: Path) -> dict[str, str]:
    """Each bare tool name the gateway gave → the server it belongs to."""
    data = read_object(data_dir(home) / NAMES_FILE)
    return {name: server for name, server in data.items() if isinstance(server, str)}


def save_names(home: Path, names: dict[str, str]) -> None:
    """Keep the bare tool names. Like the tool cache, no lock: the write is atomic, and every
    gateway works the names out the same way."""
    write_atomic(private_data_dir(home) / NAMES_FILE, json.dumps(names, indent=2).encode())


def _calls_file(home: Path) -> dict[str, dict]:
    """The calls file as it is: each server's object, its start included."""
    data = read_object(data_dir(home) / CALLS_FILE)
    return {server: tools for server, tools in data.items() if isinstance(tools, dict)}


def _save_calls(home: Path, calls: dict[str, dict]) -> None:
    try:
        write_atomic(private_data_dir(home) / CALLS_FILE, json.dumps(calls, indent=2).encode())
    except RefusedWriteError as refused:
        raise OSError(str(refused)) from refused


def _minute(now: datetime | None) -> str:
    return (now or datetime.now(UTC)).astimezone(UTC).strftime("%Y-%m-%dT%H:%MZ")


def load_calls(home: Path) -> dict[str, dict[str, dict]]:
    """How often each tool was called through the gateway: {server: {tool: {count, last}}}, with
    `last` as a UTC minute. Tools only, never the start (load_since): a server with no tool
    called is left out. A missing or broken file reads as empty."""
    calls = {
        server: {t: c for t, c in tools.items() if t != SINCE_KEY and isinstance(c, dict)}
        for server, tools in _calls_file(home).items()
    }
    return {server: tools for server, tools in calls.items() if tools}


def load_since(home: Path) -> dict[str, str]:
    """Each server → the UTC minute its calls are counted from. A server with no start (a file
    from an earlier Kitden) or one that is not text is left out."""
    return {
        server: tools[SINCE_KEY]
        for server, tools in _calls_file(home).items()
        if isinstance(tools.get(SINCE_KEY), str)
    }


def mark_counting(
    home: Path, server: str, now: datetime | None = None, restart: bool = False
) -> None:
    """Note when the gateway starts counting a server's calls: written once, when the server has
    no start. `restart` moves a start the server has to now, and gives none to a server without
    one: the server lists a tool it did not before, and "not called since" must hold for every
    tool. Counts stay. Raises OSError only."""
    calls = _calls_file(home)
    tools = calls.setdefault(server, {})
    if isinstance(tools.get(SINCE_KEY), str) != restart:
        return
    tools[SINCE_KEY] = _minute(now)
    _save_calls(home, calls)


def count_call(home: Path, server: str, tool: str, now: datetime | None = None) -> None:
    """Add one call to a tool's count. Only the count and the time are kept, never what was sent
    or answered. The file is read whole, so the server's start stays. Like the tool cache, no
    lock: the write is atomic and a count lost in a race does not matter. Raises OSError only."""
    if tool == SINCE_KEY:
        return
    calls = _calls_file(home)
    tools = calls.setdefault(server, {})
    entry = tools.get(tool)
    count = entry.get("count") if isinstance(entry, dict) else None
    count = count if isinstance(count, int) and not isinstance(count, bool) else 0
    tools[tool] = {"count": count + 1, "last": _minute(now)}
    _save_calls(home, calls)


def load_refused(home: Path) -> dict[str, str]:
    """The remote servers that turned down the last call, each with its UTC minute."""
    data = read_object(data_dir(home) / REFUSED_FILE)
    return {server: when for server, when in data.items() if isinstance(when, str)}


def mark_refused(home: Path, server: str, refused: bool, now: datetime | None = None) -> None:
    """Note that a server turned down a call (`refused`), or that it answered again. Nothing is
    written when the note is already right. Raises OSError only."""
    marks = load_refused(home)
    if refused == (server in marks):
        return
    if refused:
        marks[server] = (now or datetime.now(UTC)).astimezone(UTC).strftime("%Y-%m-%dT%H:%MZ")
    else:
        marks.pop(server)
    try:
        write_atomic(private_data_dir(home) / REFUSED_FILE, json.dumps(marks, indent=2).encode())
    except RefusedWriteError as refused_write:
        raise OSError(str(refused_write)) from refused_write


def own_state(rules: Any, server: str, tool: str | None) -> str | None:
    """The state one scope of rules sets for a server (`tool` None) or one of its tools, or
    None when it sets none. An empty object left by a removed rule sets none."""
    entry = as_dict(as_dict(rules).get(server))
    state = entry.get("server") if tool is None else as_dict(entry.get("tools")).get(tool)
    return state if state in STATES else None


def strict_mode(settings: dict, server: str) -> bool:
    """Whether a server is in strict mode: a tool without a rule is off."""
    rules = as_dict(as_dict(settings.get("rules")).get("global"))
    return as_dict(rules.get(server)).get("mode") == "strict"


def _is_on(scopes: list[dict], server: str, tool: str | None, strict: bool = False) -> bool:
    """The first scope that has a state decides. With none, it is on, except a tool of a
    strict server."""
    for rules in scopes:
        state = own_state(rules, server, tool)
        if state is not None:
            return state == "on"
    return tool is None or not strict


def _scopes(settings: dict, chain: Sequence[str]) -> list[dict]:
    """The rules to read: each project's of the chain, deepest first, then the global ones."""
    rules = as_dict(settings.get("rules"))
    projects = as_dict(rules.get("projects"))
    return [*(as_dict(projects.get(project)) for project in chain), as_dict(rules.get("global"))]


def state_in(settings: dict, chain: Sequence[str], server: str, tool: str | None) -> str:
    """The state of a server (`tool` None) or one of its tools along the chain: on or off."""
    strict = strict_mode(settings, server)
    return "on" if _is_on(_scopes(settings, chain), server, tool, strict) else "off"


def is_allowed(
    home: Path, chain: Sequence[str], server: str, tool: str, *, fallback: dict | None = None
) -> bool:
    """Whether a tool can be called now: the settings file is read again, and the server and
    the tool must both be on along the chain. When the file is missing or unreadable, the rules
    of `fallback` decide; with no fallback, nothing is allowed."""
    try:
        data = json.loads((data_dir(home) / SETTINGS_FILE).read_text())
    except (OSError, ValueError):
        data = None
    settings = _settings(data) if isinstance(data, dict) else fallback
    if settings is None:
        return False
    if server not in settings["servers"]:
        return False
    return state_in(settings, chain, server, None) == "on" and (
        state_in(settings, chain, server, tool) == "on"
    )


def deciding_project(
    settings: dict, chain: Sequence[str], server: str, tool: str | None
) -> str | None:
    """The first project of the chain with its own state for a server or tool; None when the
    global rule decides."""
    projects = as_dict(as_dict(settings.get("rules")).get("projects"))
    return next((p for p in chain if own_state(projects.get(p), server, tool)), None)


def servers_on(settings: dict, chain: Sequence[str]) -> list[str]:
    """Every gateway server that is on along the chain, whether or not its tools are known."""
    scopes = _scopes(settings, chain)
    return [server for server in as_dict(settings.get("servers")) if _is_on(scopes, server, None)]


def allowed_tools(settings: dict, tools: dict, chain: Sequence[str]) -> dict[str, list[dict]]:
    """For each gateway server that is on, its known tools that are on, along the chain.

    A server whose tools are not known yet is left out (see `servers_on`). A rule for a tool the
    server no longer has does nothing; a tool the server adds is on.
    """
    scopes = _scopes(settings, chain)
    return {
        server: [
            t
            for t in tools[server]
            if _is_on(scopes, server, t["name"], strict_mode(settings, server))
        ]
        for server in servers_on(settings, chain)
        if server in tools
    }


def rule_step(
    home: Path, project: str | None, server: str, tool: str | None, state: str | None
) -> Step:
    """One rule as a change step. `project` None is the global rule, `tool` None the server's.

    `state` None removes the rule: a project then follows the global rule.
    """
    if state not in (*STATES, None):
        raise ValueError("A rule is on or off")
    where = ("global",) if project is None else ("projects", project)
    what = ("server",) if tool is None else ("tools", tool)
    value = ABSENT if state is None else state
    return settings_step(home, ("rules", *where, server, *what), value, tool or server)


def strict_step(home: Path, server: str, on: bool) -> Step:
    """A server's strict mode as a change step; off removes the mode."""
    return settings_step(
        home, ("rules", "global", server, "mode"), "strict" if on else ABSENT, server
    )


def is_mode_key(key: tuple[str, ...]) -> bool:
    """True for the key of a server's strict mode, as strict_step makes it."""
    return len(key) == 4 and key[:2] == ("rules", "global") and key[3] == "mode"


def rule_parts(key: tuple[str, ...]) -> tuple[str | None, str, str | None]:
    """The project, server and tool of a rule's key, as rule_step makes it. None stands for
    all projects or for the whole server. Raises ValueError for a key that is not a rule, such
    as a server's strict mode, and IndexError for one too short."""
    project, rest = (None, key[2:]) if key[1] == "global" else (key[2], key[3:])
    if rest[1] not in ("server", "tools"):
        raise ValueError("Not a rule")
    return project, rest[0], (rest[2] if rest[1] == "tools" else None)


def moved_in(change: Change) -> list[str]:
    """The servers a change adds to the gateway's settings."""
    return [
        step.edit.key[1]
        for step in change.steps
        if step.client == CLIENT and step.edit is not None and step.edit.key[0] == "servers"
    ]


def settings_step(home: Path, key: tuple[str, ...], value: Any, name: str) -> Step:
    """One entry of the settings file as a change step; ABSENT removes it."""
    edit = FileEdit(
        path=str(data_dir(home) / SETTINGS_FILE),
        fmt="json",
        key=key,
        after=value,
        check="entry",
        version=FORMAT,
    )
    return Step(client=CLIENT, scope=Scope.USER, name=name, edit=edit)


def remove_server_steps(home: Path, server: str) -> list[Step]:
    """Remove a held server and every rule for it, strict mode included, in one change: its
    entry, then its global rules, then its rules in each project. Its known tools stay: they
    are found data."""
    settings = load_settings(home)
    if server not in settings["servers"]:
        raise ValueError(CHOOSE_SERVER)
    rules = settings["rules"]
    steps = [settings_step(home, ("servers", server), ABSENT, server)]
    if server in rules["global"]:
        steps.append(settings_step(home, ("rules", "global", server), ABSENT, server))
    for project, held in rules["projects"].items():
        if server in as_dict(held):
            key = ("rules", "projects", project, server)
            steps.append(settings_step(home, key, ABSENT, server))
    return steps
