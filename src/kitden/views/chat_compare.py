"""Two chats of one client and project, compared skill by skill (plan E): how each chat's list
showed each skill, read the way Context reads a chat, and which skills show another way in the
other chat. Reads only; never at start, in a scan, the CLI or MCP.

Only what a chat's log shows counts. A skill's file today tells whether its description was
whole or shortened only when the file has not changed since that chat; else the skill is
Unknown, with a fixed reason. No estimate, no setting or config file of today (nor its
absence), no pending change."""

import os
from collections import Counter
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Literal

from kitden.clients.base import found_columns
from kitden.clients.choice import off_clients
from kitden.clients.claude_folder import ClaudeFolder
from kitden.context.chats import picked_chat
from kitden.context.claude_log import YOU, SentList, _time, claude_logs
from kitden.context.codex_log import CodexSent, codex_logs
from kitden.context.rules import codex_catalog
from kitden.local_gateway.project import belongs_to
from kitden.views import words
from kitden.views.context_view import (
    _claude_rows,
    _codex_rows,
    _model_name,
    _Row,
    _when,
)
from kitden.views.match import plugin_at
from kitden.views.skills import front_matter, list_text

CHATS_READ = ("claude_code", "codex")  # the clients whose chats Kitden reads
MODEL_MAX = 64  # a side's model is display text from the log: never longer than this


@dataclass(frozen=True)
class Unavailable:
    """Why the two chats cannot be compared: one of the `PAIR_*` words."""

    reason: str


@dataclass(frozen=True)
class Observation:
    """How a chat's list showed a skill: one of the `SEEN_*` words, and for Unknown why."""

    word: str
    reason: str | None = None


@dataclass(frozen=True)
class Seen:
    """One line of a chat's list: the skill's name as the list writes it (a plugin's skill with
    its prefix), the file the line names (Codex; "" for Claude Code, whose list names none) and
    how the list showed it."""

    name: str
    source: str
    observation: Observation


@dataclass(frozen=True)
class Observed:
    """A chat's list, line by line, and whether it is known to hold every skill the chat had (a
    Claude Code list, never a Codex one): a skill missing from such a list was Not listed; from
    another one, Unknown."""

    lines: tuple[Seen, ...]
    complete: bool


@dataclass(frozen=True)
class Row:
    """One skill in both chats. `result`: changed (both known, and different), unchanged (both
    known, and the same) or unknown."""

    name: str
    left: Observation
    right: Observation
    result: Literal["changed", "unchanged", "unknown"]


@dataclass(frozen=True)
class Side:
    """What the comparison says of one chat: what its record and the chat menu show. `started_by`:
    whose chat it was (`kind`), only where the log tells; `window`: Codex's, from its log."""

    chat: str
    date: str
    started_by: str | None
    model: str | None
    window: int | None


@dataclass(frozen=True)
class Comparison:
    client: str
    left: Side
    right: Side
    rows: tuple[Row, ...]
    changed: int
    unchanged: int
    unknown: int
    # A Codex list lost lines Kitden could not read, or says it left skills out: the page then
    # never says nothing changed.
    lost: bool
    model_differs: bool  # both chats name a model, and not the same one
    window_differs: bool  # both chats' logs give a window, and not the same one
    # Which chat's list came wholly before the other's; None when that is not known.
    earlier: Literal["left", "right"] | None


Found = SentList | CodexSent

FULL = Observation(words.SEEN_FULL)
NAME_ONLY = Observation(words.SEEN_NAME_ONLY)
SHORTENED = Observation(words.SEEN_SHORTENED)
NOT_LISTED = Observation(words.SEEN_NOT_LISTED)


def unknown(reason: str) -> Observation:
    return Observation(words.SEEN_UNKNOWN, reason)


def compare_chats(
    inventory,
    home: Path,
    codex_home: Path,
    claude: ClaudeFolder,
    client: str,
    project: str,
    left: str,
    right: str,
) -> Comparison | Unavailable:
    """The two chats with these ids, of this client and known project, compared skill by skill;
    or why they cannot be."""
    root = claude.config if client == "claude_code" else codex_home
    pair = resolve_pair(inventory, home, root, client, project, left, right)
    if isinstance(pair, Unavailable):
        return pair
    found = [observe(inventory, home, codex_home, claude, f) for f in pair]
    rows = compare_rows(*found)
    left_side, right_side = (_side(f) for f in pair)
    left_list, right_list = (_sent(f) for f in pair)
    window = [f.window if isinstance(f, CodexSent) else None for f in pair]
    return Comparison(
        client,
        left_side,
        right_side,
        rows,
        sum(r.result == "changed" for r in rows),
        sum(r.result == "unchanged" for r in rows),
        sum(r.result == "unknown" for r in rows),
        any(_lost(f) for f in pair),
        _differ(*(_model(f) for f in pair)),
        _differ(*window),
        _earlier(left_list, right_list),
    )


def resolve_pair(
    inventory, home: Path, root: Path, client: str, project: str, left: str, right: str
) -> tuple[Found, Found] | Unavailable:
    """The two chats, each found by its id exactly (`_found`). Two ids of one log are the same
    chat. `root`: Claude Code's own folder, or the Codex home."""
    refused = readable(inventory, home, client, project)
    if refused is not None:
        return refused
    if left == right:
        return Unavailable(words.PAIR_SAME_CHAT)
    pair = []
    try:  # a log removed while it is read is no chat
        for chat in (left, right):
            found = _found(client, root, chat, project)
            if isinstance(found, Unavailable):
                return found
            pair.append(found)
        one, two = (_logs(client, root, chat) for chat in (left, right))
        if len(one) != 1 or len(two) != 1:
            return Unavailable(words.PAIR_NO_CHAT)
        # Two ids of one log (a link; on a disk that ignores case, `old` and `OLD`).
        if os.path.samefile(one[0], two[0]):
            return Unavailable(words.PAIR_SAME_CHAT)
    except OSError:
        return Unavailable(words.PAIR_NO_CHAT)
    return pair[0], pair[1]


def reads_chats(client: str) -> bool:
    """Whether Kitden reads this client's chats (Cursor's it does not)."""
    return client in CHATS_READ


def readable(inventory, home: Path, client: str, project: str) -> Unavailable | None:
    """Why Kitden cannot read this client's chats in this project, or None."""
    if not reads_chats(client):
        return Unavailable(words.PAIR_NOT_READ)
    if client not in found_columns(inventory) or client in off_clients(home):
        return Unavailable(words.PAIR_CLIENT_OFF)
    if project not in {p.path for p in inventory.projects}:
        return Unavailable(words.PAIR_UNKNOWN_PROJECT)
    return None


def resolve_chat(
    inventory, home: Path, root: Path, client: str, project: str, chat: str
) -> Found | Unavailable:
    """One chat, by the rule the comparison uses for each of its two (`_found`), and only when
    one log answers to its id."""
    refused = readable(inventory, home, client, project)
    if refused is not None:
        return refused
    try:  # a log removed while it is read is no chat
        found = _found(client, root, chat, project)
        if isinstance(found, Unavailable):
            return found
        if len(_logs(client, root, chat)) != 1:
            return Unavailable(words.PAIR_NO_CHAT)
    except OSError:
        return Unavailable(words.PAIR_NO_CHAT)
    return found


def _found(client: str, root: Path, chat: str, project: str) -> Found | Unavailable:
    """The chat with this id exactly (`picked_chat`), with its last list in the project: its
    folder or one of its worktrees, read cleanly (`_clean`) and the same read in every folder
    (`_same_read`). A chat that is gone, in another folder, of another client or not one Kitden
    can read is never replaced by another chat. May raise OSError."""
    which = "claude_code" if client == "claude_code" else "codex"
    found = picked_chat(which, root, chat, project)
    if found is None or found.chat != chat or not belongs_to(_sent(found).folder, project):
        return Unavailable(words.PAIR_NO_CHAT)
    # The list the card shows in All projects is the chat's read in every folder.
    everywhere = picked_chat(which, root, chat, None)
    if everywhere is None or not (_clean(found) and _clean(everywhere)):
        return Unavailable(words.PAIR_NO_CHAT)
    if _sent(found).mixed or _sent(everywhere).mixed or not _same_read(found, everywhere):
        return Unavailable(words.PAIR_FOLDERS)
    return found


def _logs(client: str, root: Path, chat: str) -> list[Path]:
    """The log files that answer to this id: one per id, or which one the chat is is not known
    (the newest is no proof)."""
    return (claude_logs if client == "claude_code" else codex_logs)(root, chat)


def _clean(found: Found | None) -> bool:
    """The rule: a chat is compared only when Kitden read every skill list of it cleanly
    (`SentList.unclean`, `CodexSent.unclean`), and no later Codex block left its list out."""
    if found is None:
        return False
    if isinstance(found, CodexSent):
        return not (found.unclean or found.outdated)
    return not found.unclean


def _same_read(scoped: Found, everywhere: Found | None) -> bool:
    """The two reads of a chat hold the same evidence, field by field: the skills and their
    texts, and the flags and times behind them, which the records' own equality leaves out. A
    list put together in two folders, or one another folder changes, is not judged."""
    return everywhere is not None and asdict(scoped) == asdict(everywhere)


def observe(
    inventory, home: Path, codex_home: Path, claude: ClaudeFolder, found: Found
) -> Observed:
    """How the chat's list showed each skill, from the rows Context reads the chat into."""
    if isinstance(found, CodexSent):
        return _codex_observed(inventory, found)
    return _claude_observed(inventory, home, claude, found)


def _claude_observed(inventory, home: Path, claude: ClaudeFolder, found: SentList) -> Observed:
    """Claude Code sends each skill of its list, by name at least: a list Kitden read cleanly
    (`_clean`) holds every skill it counts (`skillCount`), so it is complete."""
    rows, _, _ = _claude_rows(inventory, home, claude, found)
    # The last full list's own time: a list of added skills moves `at` on, and the text of the
    # full list's skills was sent before it.
    at_ms = int(_time(found.full) * 1000)
    # The cap the full list had is not in the log, and today's settings are no record of it;
    # it was at least the longest text that list sent (one cap for every description).
    least = max((len(r.sent) for r in rows if r.sent is not None and not r.added), default=0)
    lines = tuple(Seen(r.name, "", _claude_seen(_as_yaml(r), at_ms, least)) for r in rows)
    return Observed(lines, True)


def _as_yaml(row: _Row, codex: bool = False) -> _Row:
    """The row with its file's texts as YAML reads them: Context's reading keeps a comment after a
    one-line description (` # ...`), which is no part of the text a client sends."""
    if not row.path or row.full is None:
        return row
    kept, read = front_matter(Path(row.path)), front_matter(Path(row.path), comments=True)
    keys = ("description", "when_to_use")
    if all(kept.get(k) == read.get(k) for k in keys):
        return row
    plain = read.get("description", "")
    if codex:
        # A short description (`_codex_description`) is read without its comment already.
        return replace(row, full=plain) if row.full == kept.get("description", "") else row
    when = read.get("when_to_use", "")
    return replace(row, plain=plain, full=list_text({"description": plain, "when_to_use": when}))


def _claude_seen(row: _Row, at_ms: int, least: int) -> Observation:
    """From the skill's file when it has not changed since: Full when the text sent is the
    file's text, Shortened when it is a cut of it (the file's start); any other text is
    Unknown. One cap holds for every description of a list, and it was at least `least`, the
    longest text that list sent: a cut shorter than that is no cap cut, and is Unknown too. A
    file with no description (a when_to_use alone does not count): the client sent the start of
    the skill's body, which Kitden does not read."""
    if row.sent is None:
        return NAME_ONLY
    if row.full is None or not row.path:
        return unknown(words.UNKNOWN_NO_FILE)
    # The description alone (`plain`): `full` also holds when_to_use.
    if not row.plain:
        return unknown(words.UNKNOWN_NO_DESCRIPTION)
    since = _settled(row.path, at_ms)
    if since is not True:
        return unknown(words.UNKNOWN_NO_FILE if since is None else words.UNKNOWN_FILE_CHANGED)
    if row.sent == row.full:
        return FULL
    if not _cut(row.sent, row.full):
        return unknown(words.UNKNOWN_OTHER_TEXT)
    # No cap cut: shorter than another text of the same full list (so also a file under the
    # cap), or a skill added during the chat, which had no cap.
    if row.added or len(row.sent) < least:
        return unknown(words.UNKNOWN_SHORTER)
    return SHORTENED


def _settled(path: str, at_ms: int) -> bool | None:
    """The file has not changed since the chat; None when its time does not read."""
    try:
        return Path(path).stat().st_mtime * 1000 <= at_ms
    except OSError:
        return None


def _cut(sent: str, full: str) -> bool:
    """The text sent is a real cut of the file's: shorter, and its start."""
    return len(sent) < len(full) and full.startswith(sent)


def _codex_observed(inventory, found: CodexSent) -> Observed:
    """Never complete. A list that says it left skills out does not say which, and that a list
    with no such count holds every skill is not established (docs/clients.md: the count is read
    from Codex's code at one commit, not checked for older versions)."""
    rows, _, _, _ = _codex_rows(inventory, found)
    at_ms = int(_time(found.at) * 1000)
    # A name a lost line also starts with is on two lines, one of them unread.
    lines = tuple(
        Seen(r.name, r.path, _codex_seen(_as_yaml(r, codex=True), at_ms))
        if r.name not in found.lost_names
        else Seen(r.name, r.path, unknown(words.UNKNOWN_REPEATED))
        for r in rows
    )
    return Observed(lines, False)


def _codex_seen(row: _Row, at_ms: int) -> Observation:
    """By the file the line names, when it has not changed since: Full when the text sent is
    the file's as Codex lists it (`codex_catalog`), Shortened when it is a cut of that; any
    other text is Unknown. Without that file (gone, or only a newer copy or another skill's
    file now) the text is Unknown: Context's estimate from the list alone is no proof."""
    if row.sent == "":
        return NAME_ONLY
    if row.full is None or row.moved or not row.path:
        return unknown(words.UNKNOWN_NO_FILE)
    since = _settled(row.path, at_ms)
    if since is not True:
        return unknown(words.UNKNOWN_NO_FILE if since is None else words.UNKNOWN_FILE_CHANGED)
    listed = codex_catalog(row.full)
    if row.sent == listed:
        return FULL
    return SHORTENED if _cut(row.sent or "", listed) else unknown(words.UNKNOWN_OTHER_TEXT)


def compare_rows(left: Observed, right: Observed) -> tuple[Row, ...]:
    """A row per skill, by its name as the list writes it: the right chat's order, then the
    skills only the left one listed. A name listed twice in one chat, or whose file is another
    one in the other chat (not the same plugin's), cannot be matched: Unknown on both sides."""
    counts = Counter(s.name for s in left.lines), Counter(s.name for s in right.lines)
    by_name = {s.name: s for s in left.lines}, {s.name: s for s in right.lines}
    names = dict.fromkeys(s.name for s in (*right.lines, *left.lines))
    rows = []
    for name in names:
        a, b = by_name[0].get(name), by_name[1].get(name)
        if counts[0][name] > 1 or counts[1][name] > 1:
            pair = tuple(
                unknown(words.UNKNOWN_REPEATED if n[name] > 1 else words.UNKNOWN_NO_MATCH)
                for n in counts
            )
        elif a is not None and b is not None and not _same_source(a.source, b.source):
            pair = unknown(words.UNKNOWN_SOURCE_CHANGED), unknown(words.UNKNOWN_SOURCE_CHANGED)
        else:
            pair = (
                a.observation if a is not None else _absent(left),
                b.observation if b is not None else _absent(right),
            )
        rows.append(Row(name, pair[0], pair[1], _result(*pair)))
    return tuple(rows)


def _absent(side: Observed) -> Observation:
    return NOT_LISTED if side.complete else unknown(words.UNKNOWN_LIST_INCOMPLETE)


def _same_source(a: str, b: str) -> bool:
    """The same file, or the same plugin's: an update moves a plugin's files to a new version's
    folder."""
    return a == b or (plugin_at(a) is not None and plugin_at(a) == plugin_at(b))


def _result(a: Observation, b: Observation) -> Literal["changed", "unchanged", "unknown"]:
    if words.SEEN_UNKNOWN in (a.word, b.word):
        return "unknown"
    return "unchanged" if a.word == b.word else "changed"


def _lost(found: Found) -> bool:
    """The chat's list as read lost lines: Codex lines with a skill line's mark that Kitden
    could not read, or skills the list itself says it left out (its omitted count). A Claude
    Code list that lost any is not compared (`_clean`)."""
    return isinstance(found, CodexSent) and (found.lost or found.omitted > 0)


def _model(found: Found) -> str | None:
    """The model the list was sent with; for Codex, None when a later turn may have set it."""
    if isinstance(found, CodexSent) and found.model_moved:
        return None
    return _sent(found).model


def _sent(found: Found) -> SentList:
    return found.list if isinstance(found, CodexSent) else found


def _side(found: Found) -> Side:
    """The chat's date, as the chat menu shows it; who started it, where the log tells (Claude
    Code: a turn typed by the user, or another origin; Codex: a `codex exec` run); its model, cut
    to MODEL_MAX; Codex's window."""
    sent = _sent(found)
    claude = sent.client == "claude_code"
    told = sent.kind != YOU or (claude and bool(sent.typed))
    model = _model_name(sent.model) if claude else _model(found)
    return Side(
        sent.chat,
        _when(sent.typed or sent.at, clock=True)[0],
        sent.kind if told else None,
        model[:MODEL_MAX] if model else model,
        found.window if isinstance(found, CodexSent) else None,
    )


def _differ(a: object, b: object) -> bool:
    return a is not None and b is not None and a != b


def _earlier(left: SentList, right: SentList) -> Literal["left", "right"] | None:
    """The chat whose list was last changed before the other's last full list was sent; None
    when neither was, a date the sides show (`typed or at`) does not read, or those dates read
    the other way. Every list's own time reads and runs forward (`_clean`)."""
    spans = [(_time(s.full or s.at), _time(s.at)) for s in (left, right)]
    shown = [_time(s.typed or s.at) for s in (left, right)]
    if not all(shown):
        return None
    if spans[0][1] < spans[1][0] and shown[0] < shown[1]:
        return "left"
    if spans[1][1] < spans[0][0] and shown[1] < shown[0]:
        return "right"
    return None
