"""Share link: the person's own `gh` publishes a Kit file as a secret gist in their GitHub
account, on their press. Kitden never reads or keeps a GitHub token. Of what `gh` prints it
shows only the gist's address, once it has a gist address's shape; every other outcome is a
fixed sentence, with a fixed command or address to help.

`gh` runs bound to github.com, with no token or debug switch from Kitden's environment and its
usage reports off, in a process group of its own, its output read to a limit, and stopped with its
helpers when it takes too long. It is never run again on its own: an outcome that does not prove
nothing was sent (an unknown failure, an output cut or not whole, a Kit not taken whole) says to
check the gists first.

Open a Kit link: the pasted text gives only three checked parts (user, gist id, revision), and
Kitden builds the one address it reads from them, on gist.githubusercontent.com. No other host,
scheme, port, path or query can be reached, and no redirect is followed. Nothing of the person
is sent: no cookie or sign-in. The read is bounded in bytes and in total time.
"""

import contextlib
import os
import re
import signal
import subprocess  # runs the person's own gh with fixed arguments, no shell
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import astuple, dataclass
from pathlib import Path

from kitden.changes import client_cli
from kitden.kit_files import MAX_BYTES, KitDocument, KitError, read_kit_document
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
GH_FAILED = "Could not make the link."  # only when gh did not start: nothing was sent
LINK_SECRET = "This Kit may hold a secret. Nothing was sent."  # noqa: S105 - words
HELP = {
    GH_MISSING: "https://cli.github.com",
    GH_SIGNED_OUT: "gh auth login",
    GH_NO_GIST: "gh auth refresh -h github.com -s gist",
}

# A Kit link: a gist's address, pinned to a revision or not, matched whole. `gh gist create`
# prints it without the revision; the page checks the same shape (kits.js KIT_LINK).
LINK = re.compile(
    r"https://gist\.github\.com/([A-Za-z0-9](?:[A-Za-z0-9-]{0,38}))/([0-9a-f]{20}|[0-9a-f]{32})(?:/([0-9a-f]{40}))?"
)
REVISION = re.compile(r"[0-9a-f]{40}")
RAW_HOST = "https://gist.githubusercontent.com"
# The only address read_raw asks: raw_address's shape, matched whole (LINK's parts).
RAW = re.compile(
    r"https://gist\.githubusercontent\.com/[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})/"
    r"(?:[0-9a-f]{20}|[0-9a-f]{32})/raw/(?:[0-9a-f]{40}/)?kitden-kit\.json"
)
LENGTH = re.compile(r"[0-9]+")
FETCH_SECONDS = 20  # the whole read, connect included
READ_SECONDS = 10  # each connect or read
CHUNK = 64 * 1024

LINK_NOT_GIST = "Use a gist.github.com link."
LINK_NOT_FOUND = "No Kit at this link."
LINK_FAILED = "Could not read this link. Try again later."
LINK_TOO_LARGE = "The file is larger than 2 MiB."
LINK_NOT_UTF8 = "The file is not valid UTF-8."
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
        # gh sends usage reports unless this is false; the environment wins over its config.
        # Sources: GitHub CLI telemetry,
        # https://docs.github.com/en/github-cli/github-cli/github-cli-telemetry, and environment
        # precedence, https://cli.github.com/manual/gh_help_environment, checked 2026-12-16.
        GH_TELEMETRY="false",
        NO_COLOR="1",
    )
    return env


@dataclass
class _Ran:
    code: int | None  # None: it did not finish in time, or its output did not end
    out: bytes = b""  # empty when it was cut at GH_OUTPUT or its read failed
    err: bytes = b""
    fed: bool = True  # the whole input was written and closed


def _drain(pipe, kept: bytearray, cut: list[bool]) -> None:
    """Read to the end; keep the first GH_OUTPUT bytes, drop the rest. `cut` holds True (once)
    when more came than that or a read failed."""
    try:
        while chunk := pipe.read(65536):
            room = max(0, GH_OUTPUT - len(kept))
            if len(chunk) > room:
                cut[:] = [True]
            kept.extend(chunk[:room])
    except (OSError, ValueError):
        cut[:] = [True]


def _feed(pipe, data: bytes, failed: list[bool]) -> None:
    """Write `data` and close; `failed` gets True when either fails."""
    for step in (lambda: pipe.write(data), pipe.close):
        try:
            step()
        except (OSError, ValueError):
            failed.append(True)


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
    cut: list[bool] = []
    failed: list[bool] = []
    workers = [
        threading.Thread(target=_feed, args=(process.stdin, data, failed), daemon=True),
        threading.Thread(target=_drain, args=(process.stdout, out, cut), daemon=True),
        threading.Thread(target=_drain, args=(process.stderr, err, []), daemon=True),
    ]
    for worker in workers:
        worker.start()
    code: int | None
    try:
        code = process.wait(timeout=seconds)
    except subprocess.TimeoutExpired:
        code = None
        _stop(process)
    ends = time.monotonic() + STOP_SECONDS
    for worker in workers:
        worker.join(timeout=max(0.0, ends - time.monotonic()))
    if any(worker.is_alive() for worker in workers):
        # A helper still holds the output, maybe from a session of its own: stop the group and
        # leave the readers (daemon threads) to end with it. Closing a pipe they read would wait
        # for them. What was read is not whole.
        code = None
        cut[:] = [True]
        _stop(process)
    with contextlib.suppress(subprocess.TimeoutExpired):
        process.wait(timeout=STOP_SECONDS)
    # An output that is not whole is not read at all: its last line may not be gh's.
    return _Ran(code, b"" if cut else bytes(out), bytes(err), not failed)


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


def share_gist(text: str, home: Path, find: Find = client_cli.find_command) -> Shared:
    """Publish `text`, byte for byte, as a secret gist with the person's own `gh`, named for the
    Kit's name. `text` is checked here as any Kit file is, and refused when it may hold a secret:
    nothing unchecked is sent, whoever calls. The link names the gist's revision when `gh` can
    tell it."""
    try:
        doc = read_kit_document(text)
    except KitError as error:
        return Shared(None, str(error))
    if may_hold_secret(doc):
        return Shared(None, LINK_SECRET)
    binary = find("gh", home)
    if binary is None:
        return Shared(None, GH_MISSING, HELP[GH_MISSING])
    try:
        ran = _run(binary, gh_command(doc.name), text.encode("utf-8"), home, GH_SECONDS)
    except OSError:
        return Shared(None, GH_FAILED)  # it did not start: nothing was sent
    if ran.code is None or ran.code < 0:  # stopped: a gist may have been made
        return Shared(None, GH_UNSURE)
    if ran.code == 4:
        return Shared(None, GH_SIGNED_OUT, HELP[GH_SIGNED_OUT])
    if ran.code != 0:
        if _no_gist_scope(ran.err):
            return Shared(None, GH_NO_GIST, HELP[GH_NO_GIST])
        return Shared(None, GH_UNSURE)  # another failure: it may have come after the gist
    if not ran.fed:  # gh did not take the whole Kit
        return Shared(None, GH_UNSURE)
    made = LINK.fullmatch(_last_line(ran.out))
    if made is None or made.group(3):  # gh prints the address without a revision
        return Shared(None, GH_UNSURE)
    link = made.group(0)
    revision = _revision(binary, made.group(2), home)
    return Shared(f"{link}/{revision}" if revision else link)


@dataclass(frozen=True)
class GistLink:
    user: str
    gist: str
    revision: str | None


class LinkError(Exception):
    """A Kit link that could not be read; its text is one of the fixed LINK_ sentences."""


class Status(Exception):
    """An HTTP answer other than 200, redirects included."""

    def __init__(self, code: int) -> None:
        super().__init__(code)
        self.code = code


Get = Callable[[str], bytes]


def gist_link(text: str) -> GistLink | None:
    """The parts of a Kit link, or None for any other text."""
    made = LINK.fullmatch(text) if isinstance(text, str) else None
    return GistLink(made.group(1), made.group(2), made.group(3)) if made else None


def raw_address(link: GistLink) -> str:
    """The one address Kitden reads for a link: its `kitden-kit.json`, newest or at the revision."""
    at = f"{link.revision}/" if link.revision else ""
    return f"{RAW_HOST}/{link.user}/{link.gist}/raw/{at}{GIST_FILE}"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect is not followed: it comes back as its status."""

    def redirect_request(self, *args, **kwargs) -> None:
        return None


def raw_opener() -> urllib.request.OpenerDirector:
    """urllib's usual handlers with no redirect: no cookie or sign-in handler is among them, and
    certificates are checked. A proxy set in the environment is used as for any download."""
    return urllib.request.build_opener(NoRedirect)


_opener = raw_opener  # tests put a stand-in here, so no test reaches the network


def raw_request(address: str) -> urllib.request.Request:
    return urllib.request.Request(address, headers={"User-Agent": "Kitden"})  # noqa: S310 - fixed https host


def read_raw(address: str) -> bytes:
    """GET `address`, which must be a Kit link's raw address (else ValueError, and nothing is
    asked): at most MAX_BYTES + 1 bytes, within FETCH_SECONDS in all. Raises Status for any
    answer but 200, TimeoutError past the deadline, OSError when it cannot connect, the answer
    declares a length that is not a number, or the body ends short of it."""
    if not isinstance(address, str) or not RAW.fullmatch(address):
        raise ValueError("not a Kit link's address")
    deadline = time.monotonic() + FETCH_SECONDS
    try:
        answer = _opener().open(raw_request(address), timeout=READ_SECONDS)
    except urllib.error.HTTPError as error:
        error.close()  # its body is never read
        raise Status(error.code) from None
    with answer:
        if answer.status != 200:
            raise Status(answer.status)
        lengths = {v.strip(" \t") for v in answer.headers.get_all("Content-Length") or ()}
        declared = lengths.pop() if len(lengths) == 1 else None
        if lengths or (declared is not None and not LENGTH.fullmatch(declared)):
            raise OSError("no one length")
        kept = bytearray()
        while len(kept) <= MAX_BYTES:
            # Each read returns what came; a server that trickles bytes meets the deadline.
            if time.monotonic() > deadline:
                raise TimeoutError
            chunk = answer.read1(min(CHUNK, MAX_BYTES + 1 - len(kept)))
            if not chunk:
                break
            kept.extend(chunk)
        if declared is not None and len(kept) < min(int(declared), MAX_BYTES + 1):
            raise OSError("cut short")
    return bytes(kept)


_one = threading.Lock()  # one fetch at a time; held until the reader really ends


def fetching() -> bool:
    return _one.locked()


def fetch_package(text: str, get: Get | None = None) -> str:
    """The text of the Kit file a Kit link names, read from its one fixed address. `get` reads
    an address (tests pass a table); by default read_raw. Raises LinkError with fixed words."""
    link = gist_link(text)
    if link is None:
        raise LinkError(LINK_NOT_GIST)
    reader = get or read_raw
    if not _one.acquire(blocking=False):  # one read at a time: a second is refused at once
        raise LinkError(LINK_FAILED)
    deadline = time.monotonic() + FETCH_SECONDS
    got: list[bytes | Status | None] = []
    done = threading.Event()

    def work() -> None:
        try:
            got.append(reader(raw_address(link)))
        except Status as status:
            got.append(status)
        except Exception:  # noqa: BLE001 - any failure gets the same fixed words
            got.append(None)
        finally:
            _one.release()
            done.set()

    try:
        threading.Thread(target=work, daemon=True).start()
    except RuntimeError:
        _one.release()
        raise LinkError(LINK_FAILED) from None
    # The deadline holds even if the reader does not end: its answer is then dropped.
    if not done.wait(max(0.0, deadline - time.monotonic())) or not got:
        raise LinkError(LINK_FAILED)
    data = got[0]
    if isinstance(data, Status):
        raise LinkError(LINK_NOT_FOUND if data.code == 404 else LINK_FAILED)
    if not isinstance(data, bytes):
        raise LinkError(LINK_FAILED)
    if len(data) > MAX_BYTES:
        raise LinkError(LINK_TOO_LARGE)
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        raise LinkError(LINK_NOT_UTF8) from None
