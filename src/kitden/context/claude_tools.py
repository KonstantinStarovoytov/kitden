"""The MCP tools one Claude Code chat sent, from its log: names, tools in full, failed servers."""

import json
import re
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from pathlib import Path

DELTA = b'"deferred_tools_delta"'  # in the line of every change to the deferred tools' names
SHAPE = b'"api-request-shape"'  # in the line of every request's shape
MCP = "mcp__"
SEARCH = "ToolSearch"

# A server's error code -> why it failed, in plain words; any other code is "other".
WHY = {"AUTH_HEADER_REJECTED": "key", "ECONNREFUSED": "no_answer", "CONNECTION_CLOSED": "closed"}


@dataclass(frozen=True)
class FullTool:
    name: str
    chars: int  # len of the compact JSON of {"name", "description", "input_schema"}
    loaded: bool  # defer_loading was true: loaded by search during the chat


@dataclass(frozen=True)
class Failed:
    name: str
    why: str  # "sign_in", "key", "no_answer", "closed" or "other"


@dataclass(frozen=True)
class ToolsSent:
    names: tuple[str, ...] | None  # the mcp__ names listed, sorted; None: no deferred-tools record
    full: tuple[FullTool, ...] | None  # the mcp__ tools of the last request; None: no shape record
    # Tool search in the last request. True: a tool named ToolSearch; False: no ToolSearch and
    # at least one mcp__ tool; None: no shape record, or neither.
    search: bool | None
    failed: tuple[Failed, ...] = ()  # needs sign-in first, then failed, each in the record's order


def names_chars(names: Iterable[str]) -> int:
    """The characters a list of names takes: each name and the line break after it."""
    return sum(len(name) + 1 for name in names)


def wire_name(server: str) -> str:
    """How Claude Code spells a server's name inside a tool's name: every character outside
    A-Z, a-z, 0-9, `_` and `-` becomes `_`."""
    return re.sub(r"[^A-Za-z0-9_-]", "_", server)


def server_of(tool: str, known: Collection[str]) -> str:
    """The server a tool's name gives: the longest `known` wire name `n` for which the tool
    starts with `mcp__<n>__`; else the text between `mcp__` and the next `__`."""
    rest = tool.removeprefix(MCP)
    fits = [n for n in known if rest.startswith(f"{n}__")]
    return max(fits, key=len) if fits else rest.split("__")[0]


def _compact(obj: object) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def _strings(value: object) -> list[str] | None:
    """The value when it is a list of strings; None otherwise."""
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return value
    return None


def _delta(line: bytes) -> dict | None:
    """The attachment of a deferred-tools record Kitden can read; None for any other line."""
    try:
        entry = json.loads(line)
    except ValueError:  # a line still being written
        return None
    attachment = entry.get("attachment") if isinstance(entry, dict) else None
    if not isinstance(attachment, dict) or attachment.get("type") != "deferred_tools_delta":
        return None
    for key in ("addedNames", "removedNames"):
        if key in attachment and _strings(attachment[key]) is None:
            return None
    return attachment


def _tools(line: bytes) -> list | None:
    """The tools of a shape record Kitden can read; None for any other line. The rest of the
    record, its system prompt too, is parsed with the line and dropped here."""
    try:
        entry = json.loads(line)
    except ValueError:  # a line still being written
        return None
    if not isinstance(entry, dict) or entry.get("type") != "api-request-shape":
        return None
    shape = entry.get("shape")
    tools = shape.get("tools") if isinstance(shape, dict) else None
    return tools if isinstance(tools, list) else None


def _full(tools: list) -> tuple[tuple[FullTool, ...], bool | None]:
    """The mcp__ tools of one request, in its order, and whether tool search was on: True with
    a tool named ToolSearch, False without it and with an mcp__ tool, else None. A description
    or schema is read only for its length."""
    full = []
    search = False
    for tool in tools:
        name = tool.get("name") if isinstance(tool, dict) else None
        if not isinstance(name, str):
            continue
        if name == SEARCH:
            search = True
        if name.startswith(MCP):
            sized = {
                "name": name,
                "description": tool.get("description"),
                "input_schema": tool.get("input_schema"),
            }
            full.append(FullTool(name, len(_compact(sized)), tool.get("defer_loading") is True))
    return tuple(full), True if search else (False if full else None)


def _failed(needs_auth: list, failed: list) -> tuple[Failed, ...]:
    """The servers that did not connect: needs sign-in first, then failed, each in order."""
    found = [Failed(name, "sign_in") for name in needs_auth if isinstance(name, str)]
    for server in failed:
        name = server.get("name") if isinstance(server, dict) else None
        if isinstance(name, str):
            code = server.get("errorCode")
            found.append(Failed(name, WHY.get(code, "other") if isinstance(code, str) else "other"))
    return tuple(found)


def _read(path: Path) -> ToolsSent | None:
    """One pass over the log in bytes; only lines with a record's name are parsed. Deltas are
    folded as they come; the shape lines' places are kept and parsed at the end, the last one
    first, until one has a list of tools."""
    names: set[str] | None = None
    needs_auth: list = []
    failed: list = []
    shapes: list[tuple[int, int]] = []  # where each line that may be a shape record is
    with path.open("rb") as file:
        at = 0
        for line in file:
            start, at = at, at + len(line)
            if SHAPE in line:
                shapes.append((start, len(line)))
            elif DELTA in line:
                attachment = _delta(line)
                if attachment is None:
                    continue
                names = set() if names is None else names
                names |= {n for n in attachment.get("addedNames", []) if n.startswith(MCP)}
                names -= set(attachment.get("removedNames", []))
                if isinstance(attachment.get("needsAuthMcpServers"), list):
                    needs_auth = attachment["needsAuthMcpServers"]
                if isinstance(attachment.get("failedMcpServers"), list):
                    failed = attachment["failedMcpServers"]
        tools = None
        for start, size in reversed(shapes):
            file.seek(start)
            tools = _tools(file.read(size))
            if tools is not None:
                break
    full, search = _full(tools) if tools is not None else (None, None)
    if names is None and full is None:
        return None
    return ToolsSent(
        tuple(sorted(names)) if names is not None else None,
        full,
        search,
        _failed(needs_auth, failed),
    )


# What each log gave while Kitden runs: path -> (st_mtime_ns, st_size, answer). A log whose
# file has not changed is not read again.
_read_before: dict[Path, tuple[int, int, ToolsSent | None]] = {}


def read_tools(path: Path) -> ToolsSent | None:
    """The MCP tools this chat sent; None when its log has neither a deferred-tools record nor a
    shape record. An unreadable log raises OSError, as `claude_log._read_chat` does.

    In Claude Code 2.1.335 logs, an `attachment` entry of type `deferred_tools_delta` holds
    addedNames, removedNames and the lists pendingMcpServers, needsAuthMcpServers and
    failedMcpServers (name, error, errorCode). An `api-request-shape` entry holds shape.tools.
    """
    seen = path.stat()
    kept = _read_before.get(path)
    if kept is not None and kept[:2] == (seen.st_mtime_ns, seen.st_size):
        return kept[2]
    answer = _read(path)
    _read_before[path] = (seen.st_mtime_ns, seen.st_size, answer)
    return answer
