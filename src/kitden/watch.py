"""Rescan when client setup files change (FR-008, research R8).

Watches client folders, reacts only to setup files, waits for changes to settle (debounce),
and ignores files the tool itself just wrote.
"""

import asyncio
import contextlib
import hashlib
import inspect
import os
import time
from collections.abc import Callable, Iterable
from pathlib import Path

from watchfiles import awatch

SETUP_FILES = {
    ".claude.json",
    ".mcp.json",
    "mcp.json",
    "config.toml",
    "settings.json",
    "settings.local.json",
    "hooks.json",
    "installed_plugins.json",
    "known_marketplaces.json",
    "claude_desktop_config.json",
    "plugin.json",
    "marketplace.json",
    "SKILL.md",
    # Instruction files.
    "CLAUDE.md",
    "CLAUDE.local.md",
    "AGENTS.md",
    "AGENTS.override.md",
    ".cursorrules",
}
# Commands, agents and rules are any .md or .mdc file inside these folders.
INSTRUCTION_FOLDERS = {"commands", "agents", "rules"}
NOISY_FOLDERS = {"sessions", "archived_sessions", "logs", "log", "shell_snapshots"}
EXPECT_SECONDS = 10.0  # how long a planned own write is remembered
LATE_SECONDS = 5.0  # how often a folder that is not there yet is looked for


# The Claude app's list of the Claude account's plugins, and whether it gives each one
# (clients/claude_account.py). Other files of these names are not setup files.
APP_LISTS = {("rpm", "manifest.json"), ("plugin-list", "plugins.json")}


def is_relevant(path: str) -> bool:
    parts = Path(path).parts
    if NOISY_FOLDERS.intersection(parts):
        return False
    if parts[-1] in SETUP_FILES:
        return True
    if any(name == parts[-1] and folder in parts[:-1] for folder, name in APP_LISTS):
        return True
    # A skill's own folder, moved in or out: its SKILL.md moves with it and gets no event.
    if Path(path).parent.name == "skills" and not parts[-1].startswith("."):
        return True
    return parts[-1].endswith((".md", ".mdc")) and bool(INSTRUCTION_FOLDERS.intersection(parts))


def _sha(path: str) -> str | None:
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError:
        return None


class Watcher:
    def __init__(
        self,
        folders: Iterable[Path],
        on_change: Callable[[], object],
        debounce_ms: int = 800,
        flat_folders: Iterable[Path] = (),
    ) -> None:
        """`folders` are watched with subfolders; `flat_folders` (like home) without."""
        folders = [Path(p) for p in folders]
        self.folders = [p for p in folders if p.is_dir()]
        self.late_folders = [p for p in folders if not p.is_dir()]
        self.flat_folders = [p for p in flat_folders if Path(p).is_dir()]
        self.on_change = on_change
        self.debounce_ms = debounce_ms
        self._stop = asyncio.Event()
        self._expected: dict[str, tuple[str, float]] = {}

    def expect(self, path: Path, sha256: str) -> None:
        """The tool is about to write `path` with this content: do not treat it as a change."""
        self._expected[os.path.realpath(path)] = (sha256, time.monotonic() + EXPECT_SECONDS)

    def stop(self) -> None:
        self._stop.set()

    def _is_own(self, path: str) -> bool:
        # Events can arrive late, so a mismatch does not cancel the expectation; it expires.
        real = os.path.realpath(path)
        sha, until = self._expected.get(real, (None, 0.0))
        if time.monotonic() > until:
            self._expected.pop(real, None)
            return False
        return _sha(real) == sha

    async def _loop(self, folders: list[Path], recursive: bool) -> None:
        if not folders:
            return
        async for changes in awatch(
            *folders,
            watch_filter=lambda _c, p: is_relevant(p),
            debounce=self.debounce_ms,
            stop_event=self._stop,
            recursive=recursive,
        ):
            if any(not self._is_own(path) for _change, path in changes):
                await self._changed()

    async def _changed(self) -> None:
        result = self.on_change()
        if inspect.isawaitable(result):
            await result

    async def _wait_for(self, folder: Path) -> None:
        """Watch a folder once it is there: a client makes its folder on its first run."""
        while not folder.is_dir():
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._stop.wait(), LATE_SECONDS)
            if self._stop.is_set():
                return
        # The loop starts first, so nothing written during the rescan is missed.
        await asyncio.gather(self._loop([folder], True), self._changed())

    async def run(self) -> None:
        await asyncio.gather(
            self._loop(self.folders, True),
            self._loop(self.flat_folders, False),
            *(self._wait_for(folder) for folder in self.late_folders),
        )
