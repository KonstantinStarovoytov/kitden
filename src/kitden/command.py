"""Where the installed `kitden` command lives (research R9 of feature 001), and how to run Kitden
again when there is none.

Kept apart from the MCP server so the page does not load the MCP SDK just to find this path.
"""

import os
import shutil
import sys
from pathlib import Path

from kitden.update.install import detect
from kitden.views.words import UVX_KITDEN


def _other_kitden() -> str | None:
    """A `kitden` command on PATH outside the folder of the Python that runs now."""
    own = Path(sys.prefix) / "bin"
    path = os.pathsep.join(
        p for p in os.environ.get("PATH", "").split(os.pathsep) if Path(p) != own
    )
    return shutil.which("kitden", path=path)


def _under_uv() -> bool:
    """uv runs Kitden (uvx, or `uv run`): uv sets UV for what it runs, and puts the program's own
    folder first on PATH (uv 0.10.10, checked 2026-11-29). Under uvx that folder is in uv's
    cache, which `uv cache clean` removes."""
    return "UV" in os.environ


def installed_command() -> str | None:
    """Absolute path of the `kitden` command, for client configs. GUI clients need it. For a uv
    tool or Homebrew install, its stable launcher: Homebrew's own Python sits in a versioned
    folder that an upgrade removes. Under uv, only a `kitden` outside uv's own folder: none
    after uvx alone."""
    install = detect()
    if install is not None and install.launcher.is_file():
        return str(install.launcher)
    if _under_uv():
        found = _other_kitden()
        return str(Path(found).absolute()) if found else None
    beside_python = Path(sys.executable).parent / "kitden"
    if beside_python.is_file():
        return str(beside_python)
    found = shutil.which("kitden")
    return str(Path(found).absolute()) if found else None


def kitden_line() -> str:
    """How to run Kitden again from a terminal: `kitden`, or, where uv ran it and left no
    `kitden` command behind, the uvx line."""
    if _under_uv() and _other_kitden() is None:
        return UVX_KITDEN
    return "kitden"
