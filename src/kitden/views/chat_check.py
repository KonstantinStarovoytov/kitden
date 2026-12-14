"""One later chat checked for a verified skill change (plan F): how that chat's list showed the
skills the change named, or for a limit change how many lines it showed each way. Read the way
Compare reads a chat (views/chat_compare.py `resolve_chat`, `observe`), and only a chat Compare
would read: every skill list read cleanly, in one folder. Reads only, on request.

One observation, no baseline: never "restored", never that a skill ran or that the change
caused anything. Whether the change's settings were verified is the Changes page's own state."""

from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from kitden.clients.claude_folder import ClaudeFolder
from kitden.context.chats import picked_chat
from kitden.context.claude_log import _time, find_claude_chat
from kitden.context.codex_log import find_codex_log
from kitden.views import words
from kitden.views.chat_compare import (
    Observation,
    Observed,
    Side,
    Unavailable,
    _absent,
    _sent,
    _side,
    observe,
    resolve_chat,
    unknown,
)

SEEN_WORDS = (
    words.SEEN_FULL,
    words.SEEN_NAME_ONLY,
    words.SEEN_SHORTENED,
    words.SEEN_NOT_LISTED,
    words.SEEN_UNKNOWN,
)


@dataclass(frozen=True)
class Named:
    """How the chat's list showed one skill the change named."""

    name: str
    seen: Observation


@dataclass(frozen=True)
class Checked:
    """`counts`: for a limit change, how many lines of the list showed each word; else None.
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
    names: list[str],
    copied: list[str],
    limit: bool,
) -> Checked | Unavailable:
    """The chat with this id, of this client and known project, when its last full list was
    sent after the second of `since` (the change's verified time, written to the second: a list
    in that second may have come before the write); or why it does not count. Later messages in
    a chat, or a newer log file, do not make an older list new. `copied`: the names that are
    folders the change copied in, which a list may name otherwise."""
    root = claude.config if client == "claude_code" else codex_home
    found = resolve_chat(inventory, home, root, client, project, chat)
    if isinstance(found, Unavailable):
        if found.reason == words.PAIR_NO_CHAT and _no_list(client, root, chat):
            return Unavailable(words.CHECK_NO_LIST)
        return found
    sent = _sent(found)
    start = _time(since)
    if not start or _time(sent.full or sent.at) < start + 1:
        return Unavailable(words.CHECK_NO_NEW_LIST)
    observed = observe(inventory, home, codex_home, claude, found)
    rows = tuple(Named(name, _seen_as(observed, name, name in copied)) for name in names)
    counts = None
    if limit:
        found_words = Counter(line.observation.word for line in observed.lines)
        counts = {w: found_words[w] for w in SEEN_WORDS if found_words[w]}
    return Checked(client, _side(found), rows, counts, observed.complete)


def _seen_as(observed: Observed, name: str, copy: bool) -> Observation:
    """As Compare tells one side: the line's own word; a name on two lines (Codex) cannot be
    matched; a name the list does not hold is Not listed only in a whole list. A copied folder's
    name the list does not hold cannot be matched: the list names a skill by its `name:`, which
    Kitden does not read again."""
    lines = [line for line in observed.lines if line.name == name]
    if len(lines) > 1:
        return unknown(words.UNKNOWN_REPEATED)
    if not lines and copy:
        return unknown(words.UNKNOWN_NO_MATCH)
    return lines[0].observation if lines else _absent(observed)


def _no_list(client: str, root: Path, chat: str) -> bool:
    """The chat's log is there, but Kitden reads no skill list in it, in any folder."""
    which = "claude_code" if client == "claude_code" else "codex"
    find = find_claude_chat if which == "claude_code" else find_codex_log
    try:
        return find(root, chat) is not None and picked_chat(which, root, chat, None) is None
    except OSError:
        return False
