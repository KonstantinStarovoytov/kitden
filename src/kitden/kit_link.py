"""Share link: the person's own `gh` publishes a Kit file as a secret gist in their GitHub
account, on their press. Kitden never reads or keeps a GitHub token, and never shows or keeps
what `gh` prints: each outcome is a fixed sentence, with a fixed command or address to help.

`gh` runs bound to github.com, with no token or debug switch from Kitden's environment, in a
process group of its own, its output read to a limit, and stopped with its helpers when it takes
too long. It is never run again on its own: an unclear outcome may have made a gist.
"""

import contextlib
import os
import re
import signal
import subprocess  # runs the person's own gh with fixed arguments, no shell
import threading
from collections.abc import Callable
from dataclasses import astuple, dataclass
from pathlib import Path

from kitden.changes import client_cli
from kitden.kit_files import KitDocument
from kitden.redact import likely_secret

GIST_FILE = "kitden-kit.json"
GH_SECONDS = 60
GH_OUTPUT = 64 * 1024
REVISION_SECONDS = 15
STOP_SECONDS = 5  # to collect gh and close its output once it is stopped or done

GH_MISSING = "Share link needs the GitHub CLI (gh)."
GH_SIGNED_OUT = "The GitHub CLI is not signed in."
GH_NO_GIST = "The GitHub CLI cannot make gists yet."
GH_UNSURE = "Could not tell whether the link was made. Check your GitHub gists before trying again."
GH_FAILED = "Could not make the link."
LINK_SECRET = "This Kit may hold a secret. Nothing was sent."  # noqa: S105 - words
HELP = {
    GH_MISSING: "https://cli.github.com",
    GH_SIGNED_OUT: "gh auth login",
    GH_NO_GIST: "gh auth refresh -h github.com -s gist",
}

# A gist's address as `gh gist create` prints it; the page checks the same shape.
GIST = re.compile(r"https://gist\.github\.com/([A-Za-z0-9][A-Za-z0-9-]{0,38})/([0-9a-f]{1,64})")
REVISION = re.compile(r"[0-9a-f]{40}")
DROPPED = (
    "GH_TOKEN",
    "GITHUB_TOKEN",
    "GH_ENTERPRISE_TOKEN",
    "GITHUB_ENTERPRISE_TOKEN",
    "GH_DEBUG",
    "DEBUG",
    "GH_PAGER",
)

Find = Callable[[str, Path], str | None]


@dataclass(frozen=True)
class Shared:
    link: str | None
    problem: str | None = None
    help: str | None = None  # a fixed command or address, never gh's words


def may_hold_secret(doc: KitDocument) -> bool:
    """The sender's check (kit_sources._own_skill), on every name, path and text a checked
    document holds: the Kit's name, each reference's fields, each skill's name and each file's
    path and text (a `.json` file key by key). A guess: some secrets pass, some plain text
    counts."""
    values = [doc.name, *(v for item in (doc.kit.items if doc.kit else ()) for v in astuple(item))]
    if any(likely_secret(value) for value in values):
        return True
    return any(
        likely_secret(skill.name)
        or any(
            likely_secret(f.path) or likely_secret(f.text, f.path.lower().endswith(".json"))
            for f in skill.files
        )
        for skill in doc.skills
    )


def gh_command(name: str) -> list[str]:
    desc = f"Kitden Kit: {name}" if name else "Kitden Kit"
    return ["gh", "gist", "create", "--desc", desc, "--filename", GIST_FILE, "-"]


def gh_revision_command(gist: str) -> list[str]:
    return ["gh", "api", f"gists/{gist}", "--jq", ".history[0].version"]


def gh_env(home: Path) -> dict[str, str]:
    env = {key: value for key, value in os.environ.items() if key not in DROPPED}
    env.update(
        HOME=str(home),
        GH_HOST="github.com",
        GH_PROMPT_DISABLED="1",
        GH_NO_UPDATE_NOTIFIER="1",
        NO_COLOR="1",
    )
    return env


@dataclass
class _Ran:
    code: int | None  # None: it did not finish in time, or its output did not end
    out: bytes = b""
    err: bytes = b""


def _drain(pipe, kept: bytearray) -> None:
    """Read to the end; keep the first GH_OUTPUT bytes, drop the rest."""
    with contextlib.suppress(OSError, ValueError):
        while chunk := pipe.read(65536):
            if len(kept) < GH_OUTPUT:
                kept.extend(chunk[: GH_OUTPUT - len(kept)])


def _feed(pipe, data: bytes) -> None:
    with contextlib.suppress(OSError, ValueError):
        pipe.write(data)
    with contextlib.suppress(OSError, ValueError):
        pipe.close()


def _stop(process: subprocess.Popen) -> None:
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(process.pid, signal.SIGKILL)
    with contextlib.suppress(OSError):
        process.kill()


def _run(binary: str, command: list[str], data: bytes, home: Path, seconds: float) -> _Ran:
    """Run `gh` with `command`'s arguments, `data` on standard input. Raises OSError when it
    cannot start."""
    process = subprocess.Popen(  # noqa: S603 - the person's gh, fixed arguments, no shell
        [binary, *command[1:]],
        env=gh_env(home),
        cwd=str(home),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    out, err = bytearray(), bytearray()
    workers = [
        threading.Thread(target=_feed, args=(process.stdin, data), daemon=True),
        threading.Thread(target=_drain, args=(process.stdout, out), daemon=True),
        threading.Thread(target=_drain, args=(process.stderr, err), daemon=True),
    ]
    for worker in workers:
        worker.start()
    code: int | None
    try:
        code = process.wait(timeout=seconds)
    except subprocess.TimeoutExpired:
        code = None
        _stop(process)
    for worker in workers:
        worker.join(timeout=STOP_SECONDS)
    if any(worker.is_alive() for worker in workers):
        # A helper it started still holds the output: stop the group and close the pipes.
        code = None
        _stop(process)
        for pipe in (process.stdin, process.stdout, process.stderr):
            with contextlib.suppress(OSError, ValueError):
                pipe.close()  # type: ignore[union-attr]
    with contextlib.suppress(subprocess.TimeoutExpired):
        process.wait(timeout=STOP_SECONDS)
    return _Ran(code, bytes(out), bytes(err))


def _last_line(data: bytes) -> str:
    lines = data.decode("utf-8", "replace").strip().splitlines()
    return lines[-1].strip() if lines else ""


def _no_gist_scope(err: bytes) -> bool:
    words = err.decode("utf-8", "replace").lower()
    return "-s gist" in words or ("gist" in words and "scope" in words)


def _revision(binary: str, gist: str, home: Path) -> str | None:
    try:
        ran = _run(binary, gh_revision_command(gist), b"", home, REVISION_SECONDS)
    except OSError:
        return None
    answer = ran.out.decode("utf-8", "replace").strip()
    return answer if ran.code == 0 and REVISION.fullmatch(answer) else None


def share_gist(
    text: str, home: Path, find: Find = client_cli.find_command, name: str = ""
) -> Shared:
    """Publish `text`, byte for byte, as a secret gist with the person's own `gh`, named for the
    Kit's `name`. The link names the gist's revision when `gh` can tell it."""
    binary = find("gh", home)
    if binary is None:
        return Shared(None, GH_MISSING, HELP[GH_MISSING])
    try:
        ran = _run(binary, gh_command(name), text.encode("utf-8"), home, GH_SECONDS)
    except OSError:
        return Shared(None, GH_FAILED)  # it did not start: nothing was sent
    if ran.code is None or ran.code < 0:  # stopped: a gist may have been made
        return Shared(None, GH_UNSURE)
    if ran.code == 4:
        return Shared(None, GH_SIGNED_OUT, HELP[GH_SIGNED_OUT])
    if ran.code != 0:
        if _no_gist_scope(ran.err):
            return Shared(None, GH_NO_GIST, HELP[GH_NO_GIST])
        return Shared(None, GH_FAILED)
    made = GIST.fullmatch(_last_line(ran.out))
    if made is None:
        return Shared(None, GH_UNSURE)
    link = made.group(0)
    revision = _revision(binary, made.group(2), home)
    return Shared(f"{link}/{revision}" if revision else link)
