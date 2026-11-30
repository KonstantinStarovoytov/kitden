"""The default chat a client's skill list is read from: the one the user typed in last. And
the other recent chats, for Context's chat menu."""

from dataclasses import dataclass
from pathlib import Path
from typing import Literal, overload

from kitden.context.claude_log import (
    SentList,
    Unreadable,
    _latest_list,
    _read_chat,
    find_claude_chat,
    last_claude_list,
    last_entry,
    prune,
)
from kitden.context.codex_log import CodexSent, _read_log, find_codex_log, last_codex_list
from kitden.local_gateway.project import Place, place_of

RECENT = 10  # the other chats the menu lists, at most


@overload
def default_chat(
    client: Literal["claude_code"], root: Path, folder: str | None, anywhere: bool
) -> SentList | Unreadable | None: ...
@overload
def default_chat(
    client: Literal["codex"], root: Path, folder: str | None, anywhere: bool
) -> CodexSent | Unreadable | None: ...
def default_chat(
    client: str, root: Path, folder: str | None, anywhere: bool
) -> SentList | CodexSent | Unreadable | None:
    """The first of these that exists: the user's chat in `folder` (any folder when None), by
    when they last typed there; any chat in `folder`, by its last list; then, with `anywhere`
    and a folder picked, the user's chat anywhere and any chat anywhere. `root` is Claude Code's
    own folder or the Codex home. The page, the Overview, the scan, `kitden show` and the MCP
    answers all read the chat through this."""
    last = last_claude_list if client == "claude_code" else last_codex_list
    steps = [(folder, True), (folder, False)]
    if anywhere and folder is not None:
        steps += [(None, True), (None, False)]
    for where, mine in steps:
        found = last(root, where, mine)
        if found is not None:
            return found
    return None


@dataclass(frozen=True)
class Recent:
    active: float  # when the chat was last active: the latest time in its log
    sent: SentList  # its last list in the folder read; for Codex, CodexSent.list


# Each log's row while Kitden runs, per client: (log, place) -> (size, st_mtime_ns, row). A log
# whose file has not changed is not read again; the client's logs no longer listed are dropped.
# A worktree added or removed makes another place, so the logs are read again.
_rows: dict[str, dict[tuple[Path, Place | None], tuple[int, int, Recent | None]]] = {}


def _logs(client: str, root: Path) -> list[Path]:
    if client == "claude_code":
        return list((root / "projects").glob("*/*.jsonl"))  # not */*/subagents/*
    return list((root / "sessions").glob("*/*/*/rollout-*.jsonl"))  # as `find_codex_log`


def _row(client: str, path: Path, folder: str | None) -> Recent | None:
    """The log's row: its last list Kitden can read in the folder, and its last activity; None
    for a sidechain or a log with no such list, or one with no skills."""
    if client == "claude_code":
        if _latest_list(path, folder) is None:
            return None
        found = _read_chat(path, folder)
    else:
        read = _read_log(path, folder)
        found = read.list if isinstance(read, CodexSent) else None
    if not isinstance(found, SentList) or not found.skills:
        return None
    return Recent(last_entry(path), found)


def recent_chats(
    client: Literal["claude_code", "codex"], root: Path, folder: str | None, skip: str
) -> list[Recent]:
    """Up to `RECENT` chats that sent a list Kitden can read in `folder` (any folder when None),
    newest activity first, ties by id; not the chat named `skip` (the default) and no
    sidechain. Logs are read newest file first. A file that last changed before the tenth row's
    activity cannot be more recent, so the walk stops there; an app may rewrite an old chat's
    file, so a newer file does not mean a newer chat."""
    files = []
    paths = _logs(client, root)
    memo = _rows.setdefault(client, {})
    prune(memo, set(paths))
    place = place_of(folder) if folder is not None else None
    for path in paths:
        try:
            seen = path.stat()
        except OSError:  # gone since the folder was listed
            continue
        files.append((seen.st_mtime, seen.st_size, seen.st_mtime_ns, path))
    rows: list[Recent] = []
    for changed, size, changed_ns, path in sorted(files, key=lambda f: f[0], reverse=True):
        if len(rows) >= RECENT and changed < rows[RECENT - 1].active:
            break
        key = (path, place)
        kept = memo.get(key)
        if kept is not None and kept[:2] == (size, changed_ns):
            row = kept[2]
        else:
            try:
                row = _row(client, path, folder)
            except OSError:  # removed or unreadable: this log only
                continue
            memo[key] = (size, changed_ns, row)
        if row is None or row.sent.chat == skip:
            continue
        rows.append(row)
        rows.sort(key=lambda r: (-r.active, r.sent.chat))
        del rows[RECENT:]
    return rows


def picked_chat(
    client: Literal["claude_code", "codex"], root: Path, chat: str, folder: str | None
) -> SentList | CodexSent | None:
    """The chat with this id, its last list in `folder` (any folder when None); None for an id
    that is not one, no such log, a sidechain, a list Kitden cannot read or with no skills, or
    no list there."""
    if client == "claude_code":
        path = find_claude_chat(root, chat)
        found = None if path is None else _read_chat(path, folder)
    else:
        path = find_codex_log(root, chat)
        found = None if path is None else _read_log(path, folder)
    if isinstance(found, CodexSent) and found.list.skills:
        return found
    return found if isinstance(found, SentList) and found.skills else None
