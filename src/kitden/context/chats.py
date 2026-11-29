"""The default chat a client's skill list is read from: the one the user typed in last."""

from pathlib import Path
from typing import Literal, overload

from kitden.context.claude_log import SentList, Unreadable, last_claude_list
from kitden.context.codex_log import CodexSent, last_codex_list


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
