"""Claude Code's last skill list: the newest one sent, from the chat logs."""

import json
import math
import mmap
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path
from typing import Protocol

from kitden.local_gateway.project import Place, place_of

CLIENT = "claude_code"

# Who a chat is: the user's, or one nobody typed in (an agent's, a scheduled task, a script).
YOU, AGENT, SCHEDULED, SDK = "you", "agent", "scheduled", "sdk"

# checked 2026-11-09 (real logs): `claude-desktop`; 2026-11-30 (a terminal chat, Claude Code
# 2.1.311): `cli`. An entrypoint not here is still read, without a surface.
INTERACTIVE = {"claude-desktop": "in the Claude app", "cli": "in the terminal"}

LISTING = b'"skill_listing"'  # in the line of every list
MARK = b'"turnOrigin"'  # in the line of every turn's mark
HUMAN = re.compile(rb'"turnOrigin"\s*:\s*"human"')
STAMP = re.compile(rb'"timestamp"\s*:\s*"([^"]*)"')
ASSISTANT = re.compile(r'"type"\s*:\s*"assistant"')
MODEL = re.compile(r'"model"\s*:\s*"([^"]*)"')
# A line of a list's content in the shape of a skill's (`_find_entry`), whatever the name.
LINE = re.compile(r"^- [^\s:()]+(?: \([^\s()]+\))?(?=:|\n|\Z)", re.MULTILINE)


@dataclass(frozen=True)
class SentList:
    client: str
    at: str
    version: str
    surface: str | None
    model: str | None
    folder: str | None
    skills: tuple[tuple[str, str | None], ...]  # name, sent text (None = name only)
    # name -> as the list shows it, where that is more than the name: `ship-local (ship)`
    shown: dict[str, str] = field(default_factory=dict)
    added: frozenset[str] = frozenset()  # added during the chat: sent whole, outside the limit
    # When the chat's last full list was sent. `at` moves on with every list of added skills,
    # and the app can add skills to a chat nobody is in; a full list comes when a chat starts
    # or is resumed, so it says which chat is the last one.
    full: str = field(default="", compare=False)
    kind: str = field(default=YOU, compare=False)  # YOU, AGENT, SCHEDULED or SDK
    # When the user last typed in the chat, in the folder read; "" when they never did there
    # or the log has no marks.
    typed: str = field(default="", compare=False)
    chat: str = field(default="", compare=False)  # the log's file name without `.jsonl`
    # Evidence for comparing two chats, which Context does not use. `unclean`: a list of the
    # chat as read (`_read_chat`) was not read cleanly: skipped or not parsed, a name with no
    # line or a line of no name (`_split`), a colon with no text, a name twice, or no time of its
    # own or one before the list's before it. `mixed`: a list of added skills came from another
    # folder than the full list.
    unclean: bool = field(default=False, compare=False)
    mixed: bool = field(default=False, compare=False)


@dataclass(frozen=True)
class Unreadable:
    client: str
    version: str
    at: str = field(default="", compare=False)  # when the list Kitden could not read was sent
    kind: str = field(default=YOU, compare=False)
    typed: str = field(default="", compare=False)
    chat: str = field(default="", compare=False)


def _find_entry(content: str, name: str, at: int) -> re.Match[str] | None:
    """The `- <name>` that starts a line and ends it or has `:` after it, from `at`; with none,
    the one with a command in brackets after the name (the plain one goes first: a description
    can hold a line like the other). None if it is not there.

    # checked 2026-11-24 (Claude Code 2.1.330): a skill whose command is another word than its
    # name is shown as `name (command)`; 12 lists in real logs have one, with its description.
    # From the program file: it is shown so without a description too, the word has no spaces and
    # no brackets, and a skill set to Name only shows no command. `names` holds the name alone.
    """
    for command in ("", r" \([^\s()]+\)"):
        entry = rf"^- (?P<shown>{re.escape(name)}{command})(?=:|\n|\Z)"
        found = re.compile(entry, re.MULTILINE).search(content, at)
        if found is not None:
            return found
    return None


def _split(
    names: list[str], content: str
) -> tuple[tuple[tuple[str, str | None], ...], dict[str, str], bool]:
    """The skills, the shown names that are more than the name, and whether the list reads
    cleanly. Entries start at `- <name>` for each name, in order; a `- ` line in a description
    stays, and a name with no line is read as name only. Clean: every name once, each with its
    own line; no line of a name's shape (`LINE`) that starts no entry; no text after a bare name;
    no colon with no text after it."""
    found = []
    at = 0
    for name in names:
        entry = _find_entry(content, name, at)
        found.append(entry)
        if entry is not None:
            at = entry.end()
    skills = []
    shown = {}
    clean = len(set(names)) == len(names)
    for i, name in enumerate(names):
        entry = found[i]
        if entry is None:
            skills.append((name, None))
            clean = False
            continue
        stop = next((e.start() for e in found[i + 1 :] if e is not None), len(content))
        rest = content[entry.end() : stop].removesuffix("\n")
        text = rest[1:].removeprefix(" ") if rest.startswith(":") else None
        skills.append((name, text))
        clean = clean and (text.strip() != "" if text is not None else rest == "")
        if entry["shown"] != name:
            shown[name] = entry["shown"]
    starts = {e.start() for e in found if e is not None}
    clean = clean and all(m.start() in starts for m in LINE.finditer(content))
    return tuple(skills), shown, clean


def _added(skills: tuple, added: tuple) -> tuple[tuple[str, str | None], ...]:
    """The list with the added skills: a skill already there takes its new text."""
    new = dict(added)
    kept = tuple((name, new.pop(name)) if name in new else (name, text) for name, text in skills)
    return kept + tuple(new.items())


def _known_shape(attachment: dict) -> bool:
    """The list has the fields Kitden reads, whatever the client's version."""
    names = attachment.get("names")
    return (
        isinstance(attachment.get("isInitial"), bool)
        and isinstance(names, list)
        and all(isinstance(name, str) for name in names)
        and isinstance(attachment.get("content"), str)
    )


def _sdk(entry: dict) -> bool:
    """Sent by claude -p or the Agent SDK."""
    entrypoint = entry.get("entrypoint")
    return isinstance(entrypoint, str) and entrypoint.startswith("sdk")


def _kind(origins: set[str], sdk_entry: bool, marked: bool) -> str:
    """Who the chat is: an SDK app's end user is `human` too, so its entrypoint goes first; a
    log with no marks is the user's (an older client, perhaps the terminal)."""
    if sdk_entry:
        return SDK
    if "human" in origins or not marked:
        return YOU
    if "scheduled" in origins:
        return SCHEDULED
    return SDK if "sdk" in origins else AGENT


def _read_chat(path: Path, folder: str | None, mine: bool = False) -> SentList | Unreadable | None:
    """The last list this chat sent, or None when it sent none. A chat whose list has a shape
    Kitden does not know is Unreadable, on any version of the client. Only lines with a list, a
    model or a turn's mark are parsed. With `mine`, None unless the chat is the user's: a turn
    they typed in the folder (any folder when None), or no marks at all. The folder's chats are
    those in it or in one of its worktrees (`Place`).

    # checked 2026-11-09 (real logs, Claude Code 2.1.309): entry fields timestamp, version,
    # entrypoint, cwd, isSidechain; attachment fields type, isInitial, skillCount, names, content;
    # model is message.model of an assistant entry.
    # checked 2026-11-10 (real logs, Claude Code 2.1.271-2.1.309): a list with isInitial false
    # holds only the skills added since the last list, each with its description whatever the
    # limit. A chat sends its full list again when it is resumed, not when the model changes, so
    # the list's model is the first one to answer after it.
    # checked 2026-11-29 (real logs, Claude app 2.1.295-2.1.330): a `user` entry that starts a
    # turn has `turnOrigin`, with timestamp, cwd and entrypoint; `human` is the user typing. A
    # tool's result has none. checked 2026-11-30 (a terminal chat, Claude Code 2.1.311): the
    # terminal writes it too. From which version on: not checked.
    """
    place = place_of(folder) if folder is not None else None
    result: SentList | Unreadable | None = None
    origins: set[str] = set()
    marked = False  # a line holds a turn's mark
    sdk_entry = False
    typed = ""
    model = None  # the last model so far
    answered = True  # a model has answered the last full list
    unclean = False  # a list read was not read cleanly (`SentList.unclean`)
    last = 0.0  # the time of the list before
    # The folder of the first list read, and whether a later list came from another one: a new
    # full list does not make the chat one folder's.
    first: object = None
    moved = False
    with path.open(encoding="utf-8", errors="replace") as lines:
        for line in lines:
            if '"turnOrigin"' in line:
                marked = True  # as the raw search of `_latest_mine` sees it
                try:
                    entry = json.loads(line)
                except ValueError:  # a line still being written
                    continue
                if isinstance(entry, dict) and entry.get("type") == "user":
                    origin = entry.get("turnOrigin")
                    if isinstance(origin, str):
                        origins.add(origin)
                    sdk_entry = sdk_entry or _sdk(entry)
                    at = str(entry.get("timestamp", ""))
                    here = place is None or place.holds(entry.get("cwd"))
                    if origin == "human" and here and (not typed or _time(at) > _time(typed)):
                        typed = at
                    continue
            if '"skill_listing"' in line:
                try:
                    entry = json.loads(line)
                except ValueError:  # a line still being written
                    unclean = True
                    continue
                attachment = entry.get("attachment") if isinstance(entry, dict) else None
                if not isinstance(attachment, dict) or attachment.get("type") != "skill_listing":
                    continue
                if entry.get("isSidechain"):  # part of a chat, not a chat
                    return None
                sdk_entry = sdk_entry or _sdk(entry)
                # checked 2026-11-22 (real logs, Claude app 2.1.325): one chat can send lists
                # from more than one folder when its folder changes. Keep the picked folder's.
                if place is not None and not place.holds(entry.get("cwd")):
                    continue
                first = entry.get("cwd") if first is None else first
                moved = moved or entry.get("cwd") != first
                entrypoint = entry.get("entrypoint")
                version = entry.get("version")
                version = version if isinstance(version, str) else ""
                at = str(entry.get("timestamp", ""))
                unclean = unclean or not _time(at) or _time(at) < last
                last = max(last, _time(at))
                if not _known_shape(attachment):
                    result = Unreadable(CLIENT, version, at)
                    unclean = True
                    continue
                # Cut short, or added skills with no full list before them: skipped.
                cut = attachment.get("skillCount") != len(attachment["names"])
                if cut or not (attachment["isInitial"] or isinstance(result, SentList)):
                    unclean = True
                    continue
                skills, shown, clean = _split(attachment["names"], attachment["content"])
                unclean = unclean or not clean
                if attachment["isInitial"]:
                    result = SentList(
                        CLIENT,
                        at,
                        version,
                        INTERACTIVE.get(entrypoint) if isinstance(entrypoint, str) else None,
                        model,
                        entry.get("cwd"),
                        skills,
                        shown,
                        full=at,
                    )
                    answered = False
                elif isinstance(result, SentList):
                    new = {name for name, _ in skills}
                    kept = {name: text for name, text in result.shown.items() if name not in new}
                    result = replace(
                        result,
                        at=at,
                        skills=_added(result.skills, skills),
                        shown=kept | shown,
                        added=result.added | new,
                        mixed=result.mixed or entry.get("cwd") != result.folder,
                    )
            elif '"model"' in line and ASSISTANT.search(line):
                found = MODEL.search(line)  # a regex: no need to parse a large assistant line
                if found and not found[1].startswith("<"):
                    model = found[1]
                    if not answered and isinstance(result, SentList):
                        result = replace(result, model=model)
                        answered = True
    if result is None:
        return None
    kind = _kind(origins, sdk_entry, marked)
    if mine and (kind != YOU or (marked and not typed)):
        return None
    found = replace(result, kind=kind, typed=typed, chat=path.stem)
    if isinstance(found, SentList):
        return replace(found, unclean=unclean, mixed=found.mixed or moved)
    return found


def _time(at: str) -> float:
    """Seconds since 1970 for a log's time; 0 for a time Kitden cannot read."""
    try:
        return datetime.fromisoformat(at).timestamp()
    except ValueError:
        return 0.0


# A chat's id, as the page's address holds it: a log's file name, never a path.
CHAT_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")
TAIL = 64 * 1024  # how much of a log's end `last_entry` searches at a time


def chat_id_ok(text: str) -> bool:
    """The text can be a chat's id: a file name with no folder, no `..` and no pattern."""
    return CHAT_ID.fullmatch(text) is not None and ".." not in text


def last_entry(path: Path) -> float:
    """When a chat was last active: the latest time in the end of its log, searched 64 KB at a
    time from the end until a time is found; 0.0 when the log has none. A line still being
    written has no closing quote yet, so it does not count."""
    with path.open("rb") as file:
        try:
            data = mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ)
        except ValueError:  # an empty file cannot be mapped
            return 0.0
        with data:
            start = len(data)
            while start > 0:
                start = max(0, start - TAIL)
                times = [_time(t.decode(errors="replace")) for t in STAMP.findall(data, start)]
                if any(times):
                    return max(times)
    return 0.0


def _changed_last(paths: Iterable[Path]) -> Path | None:
    """Of these files, the one changed last; None when there is none."""
    found = []
    for path in paths:
        try:
            found.append((path.stat().st_mtime, path))
        except OSError:  # gone since the folder was listed
            continue
    return max(found)[1] if found else None


def claude_logs(config: Path, chat: str) -> list[Path]:
    """Every log with this id, in any project folder; none for an id that is not one."""
    return list((config / "projects").glob(f"*/{chat}.jsonl")) if chat_id_ok(chat) else []


def find_claude_chat(config: Path, chat: str) -> Path | None:
    """The log of the chat with this id, in any project folder; the one changed last when two
    folders have one. None for an id that is not one (`chat_id_ok`) or no such log."""
    return _changed_last(claude_logs(config, chat))


class _Dated(Protocol):
    @property
    def at(self) -> str: ...


def newest[T: _Dated](
    paths: Iterable[Path],
    read: Callable[[Path], T | None],
    latest: Callable[[Path], float | None] | None = None,
    when: Callable[[T], float] | None = None,
) -> T | None:
    """The list sent last among these logs, by the time in the log, not by when the file last
    changed: an app may rewrite an old chat's file with no new list. Files are read newest first;
    one that last changed before the best list so far cannot hold a newer one. `latest` is a
    quick look at a file: the latest time its list can have, or None when it holds no list. A
    file whose list cannot be newer than the best so far is not read. `when` gives the time a
    list is ranked by, when that is not its own time."""
    rank = when or (lambda found: _time(found.at))
    files = []
    for path in paths:
        try:
            files.append((path.stat().st_mtime, path))
        except OSError:  # gone since the folder was listed
            continue
    best: T | None = None
    for changed, path in sorted(files, reverse=True):
        if best is not None and changed < rank(best):
            break
        try:
            if latest is not None:
                top = latest(path)
                if top is None or (best is not None and top <= rank(best)):
                    continue
            found = read(path)
        except OSError:  # removed or unreadable: this log only
            continue
        if found is not None and (best is None or rank(found) > rank(best)):
            best = found
    return best


def _latest_list(path: Path, folder: str | None) -> float | None:
    """The latest time on a line of this log that may hold a list (one sent from the folder, when
    a folder is picked); None when no line may. It is found by a search of the raw file, far
    quicker than reading the log line by line, and it is never earlier than the time of the list
    a full read gives.

    # measured 2026-11-23 on a real home: 525 logs (1.9 GB) had changed after the newest list of
    # a picked project, 402 of them with an older list of that project, so the file's time ruled
    # none of them out and reading them took 4 s on every read of the page; this takes 0.4 s.
    """
    spellings = _spellings(place_of(folder) if folder is not None else None)
    latest = None
    with path.open("rb") as file:
        try:
            data = mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ)
        except ValueError:  # an empty file cannot be mapped
            return None
        with data:
            at = data.find(LISTING)
            while at != -1:
                start = data.rfind(b"\n", 0, at) + 1
                end = data.find(b"\n", at)
                end = len(data) if end == -1 else end
                at = data.find(LISTING, end)
                if folder is not None and all(data.find(s, start, end) == -1 for s in spellings):
                    continue
                times = [_time(t.decode(errors="replace")) for t in STAMP.findall(data, start, end)]
                # A line with no time Kitden can read rules nothing out.
                top = max(times) if times and all(times) else math.inf
                latest = top if latest is None else max(latest, top)
    return latest


def _spellings(place: Place | None) -> set[bytes]:
    """The place's folders as JSON strings, with other letters as they are and as escapes; a
    folder that is only a start has no closing quote. None: nothing to look for."""
    if place is None:
        return set()
    found = set()
    for folder, whole in place.searched():
        for plain in (True, False):
            text = json.dumps(folder, ensure_ascii=plain)
            found.add((text if whole else text[:-1]).encode())
    return found


# The quick look's answers while Kitden runs: (log, place) -> (size, st_mtime_ns, answer). A
# log whose file has not changed is not searched again; logs no longer listed are dropped. A
# worktree added or removed makes another place, so it is searched again.
_looked: dict[tuple[Path, Place | None], tuple[int, int, float | None]] = {}


def _latest_mine(path: Path, folder: str | None) -> float | None:
    """`_search_mine`, kept for a log whose file has not changed since it was searched.

    # measured 2026-11-30 (Apple M4 Max): searching costs about 2 ms per 5 MB, and every log
    # newer than the user's last typed turn is searched to its end; on a home with 50 agents'
    # logs of 5 MB newer than it, the page's read of Context went from 51 to 143 ms.
    """
    seen = path.stat()
    key = (path, place_of(folder) if folder is not None else None)
    kept = _looked.get(key)
    if kept is not None and kept[:2] == (seen.st_size, seen.st_mtime_ns):
        return kept[2]
    answer = _search_mine(path, folder)
    _looked[key] = (seen.st_size, seen.st_mtime_ns, answer)
    return answer


def _search_mine(path: Path, folder: str | None) -> float | None:
    """The latest time the user can have typed in this log (in the folder, when one is picked):
    the latest time on a line marked `human`, or for a log with no marks at all, `_latest_list`.
    None when the log has marks and no such line: it is not the user's. Found by a search of the
    raw file, as `_latest_list` is, and never earlier than `chat_rank` of a full read."""
    spellings = _spellings(place_of(folder) if folder is not None else None)
    latest = None
    with path.open("rb") as file:
        try:
            data = mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ)
        except ValueError:  # an empty file cannot be mapped
            return None
        with data:
            at = data.find(MARK)
            if at == -1:  # no marks: an older client, perhaps the terminal
                return _latest_list(path, folder)
            while at != -1:
                start = data.rfind(b"\n", 0, at) + 1
                end = data.find(b"\n", at)
                end = len(data) if end == -1 else end
                at = data.find(MARK, end)
                if HUMAN.search(data, start, end) is None:
                    continue
                if folder is not None and all(data.find(s, start, end) == -1 for s in spellings):
                    continue
                times = [_time(t.decode(errors="replace")) for t in STAMP.findall(data, start, end)]
                # A line with no time Kitden can read rules nothing out.
                top = max(times) if times and all(times) else math.inf
                latest = top if latest is None else max(latest, top)
    return latest


EARLIER_LOGS = 40  # the newest logs `earlier_descriptions` reads, at most


def _listed(line: bytes) -> tuple[tuple[str, str | None], ...]:
    """The skills of one log line that holds a list, read as `_read_chat` reads them; none when
    the line is no list Kitden can read."""
    try:
        entry = json.loads(line)
    except ValueError:  # a line still being written, or not text
        return ()
    attachment = entry.get("attachment") if isinstance(entry, dict) else None
    if not isinstance(attachment, dict) or attachment.get("type") != "skill_listing":
        return ()
    if not _known_shape(attachment) or attachment.get("skillCount") != len(attachment["names"]):
        return ()
    return _split(attachment["names"], attachment["content"])[0]


def _earlier_in(path: Path, wanted: set[str], found: dict[str, str]) -> None:
    """Adds to `found` the descriptions of the `wanted` skills this log's lists sent, its last list
    first. Only the lines with a list are parsed, found by a search of the raw file."""
    with path.open("rb") as file:
        try:
            data = mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ)
        except ValueError:  # an empty file cannot be mapped
            return
        with data:
            at = data.rfind(LISTING)
            while at != -1 and not found.keys() >= wanted:
                start = data.rfind(b"\n", 0, at) + 1
                end = data.find(b"\n", at)
                end = len(data) if end == -1 else end
                at = data.rfind(LISTING, 0, start)
                for name, text in _listed(data[start:end]):
                    if name in wanted and name not in found and text is not None:
                        found[name] = text


def earlier_descriptions(config: Path, names: Iterable[str]) -> dict[str, str]:
    """For each of these skills, the description the newest list in the chat logs sent with it;
    only the skills found. For a skill built into Claude Code, which has no file: a list that
    shows its name only says nothing of its size, and a built-in skill is the same in every
    folder, so the lists of every folder count. The newest logs are read first, at most
    `EARLIER_LOGS` of them, and reading stops once every skill is found.

    # checked 2026-11-24 (real logs, 549 lists): `init` came with a description of 59 characters
    # in 446 of them and `security-review` with 71 characters in 432; in a list sent at its limit
    # both came by name only.
    """
    wanted = set(names)
    found: dict[str, str] = {}
    if not wanted:
        return found
    files = []
    for path in (config / "projects").glob("*/*.jsonl"):  # not */*/subagents/*
        try:
            files.append((path.stat().st_mtime, path))
        except OSError:  # gone since the folder was listed
            continue
    for _, path in sorted(files, reverse=True)[:EARLIER_LOGS]:
        try:
            _earlier_in(path, wanted, found)
        except OSError:  # removed or unreadable: this log only
            continue
        if found.keys() >= wanted:
            break
    return found


def last_claude_list(
    config: Path, folder: str | None, mine: bool = False
) -> SentList | Unreadable | None:
    """The newest list sent in a chat. With a folder, only that folder's chats. `config` is
    Claude Code's own folder, which keeps them. With `mine`, only the user's chats, ranked by
    when they last typed there (`chat_rank`)."""
    chats = (config / "projects").glob("*/*.jsonl")  # not */*/subagents/*
    if mine:
        chats = list(chats)
        prune(_looked, set(chats))
        return newest(
            chats,
            lambda path: _read_chat(path, folder, True),
            lambda path: _latest_mine(path, folder),
            chat_rank,
        )
    return newest(
        chats,
        lambda path: _read_chat(path, folder),
        lambda path: _latest_list(path, folder),
        _ranked,
    )


def prune(memo: dict, listed: set[Path]) -> None:
    """Drops from a memo kept by (log, folder) the logs no longer listed."""
    for key in list(memo):  # a copy: the page may read on two threads
        if key[0] not in listed:
            memo.pop(key, None)


def chat_rank(found: SentList | Unreadable) -> float:
    """The time a chat of the user's is ranked by: when they last typed in it, or for a log
    with no marks, its last full list."""
    return _time(found.typed) if found.typed else _ranked(found)


def _ranked(found: SentList | Unreadable) -> float:
    """The time a chat is ranked by: its last full list, not a later list of added skills.

    # checked 2026-11-23 (real logs, Claude app): the app added 21 new skills to two chats of
    # Nov 13 and 14 that nobody was in. Ranked by that list, they were "your last chat", with 3
    # skills by name only, while every chat started that week had 22.
    """
    return _time(found.full if isinstance(found, SentList) and found.full else found.at)
