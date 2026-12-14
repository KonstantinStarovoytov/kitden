"""One later chat checked for a verified skill change (plan F): how that chat's list showed the
skills the change named, or for a limit change how many lines it showed each way. Read the way
Compare reads a chat (views/chat_compare.py `resolve_chat`, `observe`), and only a chat Compare
would read: every skill list read cleanly, in one folder. Reads only, on request.

One observation, no baseline: never "restored", never that a skill ran or that the change
caused anything. Whether the change's settings were verified is the Changes page's own state."""

import os
from collections import Counter
from dataclasses import dataclass, field, replace
from pathlib import Path

from kitden.clients.claude_folder import ClaudeFolder
from kitden.context.chats import picked_chat
from kitden.context.claude_log import SentList, _time, find_claude_chat
from kitden.context.codex_log import CodexSent, find_codex_log
from kitden.local_gateway.project import belongs_to
from kitden.views import words
from kitden.views.chat_compare import (
    Found,
    Observation,
    Observed,
    Side,
    Unavailable,
    _absent,
    _logs,
    _sent,
    _side,
    _when,
    observe,
    resolve_chat,
    unknown,
)
from kitden.views.context_view import _claude_rows

SEEN_WORDS = (
    words.SEEN_FULL,
    words.SEEN_NAME_ONLY,
    words.SEEN_SHORTENED,
    words.SEEN_NOT_LISTED,
    words.SEEN_UNKNOWN,
)


@dataclass(frozen=True)
class Reach:
    """What one client's chats can show of a change: only the steps that client reads. `files`:
    per name, the SKILL.md files the steps wrote, copied in or removed (none for a Claude Code
    rule, which goes by the name). `kept`: names whose removal leaves this client another copy
    (the record's `keeps`). `folder`: the one checkout a project change wrote in (its local
    settings or skills folder), where alone the change is: not in the project's other
    worktrees. None for a change to the user's own files. Server side only: the page never gets
    a path."""

    names: tuple[str, ...] = ()
    copied: frozenset[str] = frozenset()
    limit: bool = False
    files: dict[str, frozenset[str]] = field(default_factory=dict)
    kept: frozenset[str] = frozenset()
    folder: str | None = None


@dataclass(frozen=True)
class Named:
    """How the chat's list showed one skill the change named."""

    name: str
    seen: Observation


@dataclass(frozen=True)
class Checked:
    """`chat`: the chat as the comparison shows a side, dated by the time of the full list read.
    `counts`: for a limit change, how many lines of the list showed each word; else None.
    `complete`: the list is known to hold every skill the chat had (Claude Code)."""

    client: str
    chat: Side
    rows: tuple[Named, ...]
    counts: dict[str, int] | None
    complete: bool


def check_chat(
    inventory,
    home: Path,
    codex_home: Path,
    claude: ClaudeFolder,
    client: str,
    project: str,
    chat: str,
    since: str,
    reach: Reach,
) -> Checked | Unavailable:
    """The chat with this id, of this client and known project, when its last full list was
    sent after the second of `since` (the change's verified time, written to the second: a list
    in that second may have come before the write); or why it does not count. Later messages in
    a chat, or a newer log file, do not make an older list new. `copied`: the names that are
    folders the change copied in, which a list may name otherwise."""
    root = claude.config if client == "claude_code" else codex_home
    found = resolve_chat(inventory, home, root, client, project, chat)
    if isinstance(found, Unavailable):
        if found.reason == words.PAIR_NO_CHAT and _no_list(client, root, chat, project):
            return Unavailable(words.CHECK_NO_LIST)
        return found
    sent = _sent(found)
    if reach.folder is not None and _real(str(sent.folder or "")) != _real(reach.folder):
        return Unavailable(words.CHECK_NOT_THIS_PROJECT)
    start = _time(since)
    if not start or _time(sent.full or sent.at) < start + 1:
        return Unavailable(words.CHECK_NO_NEW_LIST)
    observed = observe(inventory, home, codex_home, claude, found)
    matched = _matched(inventory, home, claude, found)
    rows = tuple(Named(name, _seen_as(observed, name, reach, matched)) for name in reach.names)
    if isinstance(found, CodexSent) and found.lost:
        # Kitden read the list only in part: no word from it is sure.
        rows = tuple(Named(r.name, unknown(words.UNKNOWN_LIST_INCOMPLETE)) for r in rows)
    counts = None
    if reach.limit:
        found_words = Counter(line.observation.word for line in observed.lines)
        counts = {w: found_words[w] for w in SEEN_WORDS if found_words[w]}
    # The chat's date is the full list's own time, the list the answer is read from: a chat
    # typed in before the change can send a full list after it (resumed).
    side = replace(_side(found), date=_when(sent.full or sent.at, clock=True)[0])
    return Checked(client, side, rows, counts, observed.complete)


def _seen_as(observed: Observed, name: str, reach: Reach, matched: dict[str, str]) -> Observation:
    """As Compare tells one side, and only for a line that is the changed skill: the line's own
    word; a name on two lines (Codex) cannot be matched; a name the list does not hold is Not
    listed only in a whole list. A copied folder's name the list does not hold cannot be
    matched: the list names a skill by its `name:`, which Kitden does not read again. A line
    whose own file (Codex) is not the one the change wrote names another file; a Claude Code
    line of a copied or removed folder counts only when Kitden finds that very file under its
    name (`matched`), and never when the record says another copy stays."""
    lines = [line for line in observed.lines if line.name == name]
    if len(lines) > 1:
        return unknown(words.UNKNOWN_REPEATED)
    if not lines:
        return unknown(words.UNKNOWN_NO_MATCH) if name in reach.copied else _absent(observed)
    line, files = lines[0], reach.files.get(name)
    if line.source:
        if files and _real(line.source) not in files:
            return unknown(words.UNKNOWN_SOURCE_CHANGED)
    elif name in reach.kept or (files and _real(matched.get(name, "")) not in files):
        return unknown(words.UNKNOWN_NO_MATCH)
    return line.observation


def _real(path: str) -> str:
    return os.path.realpath(path) if path else ""


def _matched(inventory, home: Path, claude: ClaudeFolder, found: Found) -> dict[str, str]:
    """Claude Code: the SKILL.md Kitden finds for each name of the list in the chat's folder, as
    Context reads it (none for Codex, whose lines name their own file)."""
    if not isinstance(found, SentList):
        return {}
    rows, _, _ = _claude_rows(inventory, home, claude, found)
    return {r.name: r.path for r in rows if r.path}


def _no_list(client: str, root: Path, chat: str, project: str) -> bool:
    """The chat's one log is there, and Kitden reads no list in it in any folder, or the lists it
    has are in this project and do not read cleanly: a chat picked from this project's list."""
    which = "claude_code" if client == "claude_code" else "codex"
    find = find_claude_chat if which == "claude_code" else find_codex_log
    try:
        if find(root, chat) is None or len(_logs(client, root, chat)) != 1:
            return False
        everywhere = picked_chat(which, root, chat, None)
    except OSError:
        return False
    if everywhere is None:
        return True
    return isinstance(everywhere, Found) and belongs_to(_sent(everywhere).folder, project)
