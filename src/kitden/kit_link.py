"""Share link: the person's own `gh` publishes a Kit file as a secret gist in their GitHub
account, on their press (`share_kit`). Kitden never reads or keeps a GitHub token. Of what `gh`
prints it uses only values of a checked shape: the gist's address, the account, and the gist's
facts. Every other outcome is a fixed sentence, with a fixed command or address to help.

`gh` runs bound to github.com, with no token or debug switch from Kitden's environment and its
usage reports off, in a process group of its own, its output read to a limit, and stopped with its
helpers when it takes too long. It is never run again on its own: an outcome that does not prove
nothing was sent (an unknown failure, an output cut or not whole, a Kit not taken whole) says to
check the gists first.

Open a Kit link: the pasted text gives only three checked parts (user, gist id, revision), and
Kitden builds the one address it reads from them, on gist.githubusercontent.com. No other host,
scheme, port, path or query can be reached, and no redirect is followed. Nothing of the person
is sent: no cookie or sign-in. The read is bounded in bytes and in total time.

A shared Kit's gist: `gh` tells who is signed in (`who`) and what a gist is (`facts`). Every value
is checked by shape, and a failure is a `Refused`: a state and fixed words, never `gh`'s own.
Update changes that gist and Delete removes it, only when nothing else changed it since the page
read it (`update_kit`, `delete_kit`).
The Kits you shared: one page of the account's gists, on a press, only read (`my_kits`). Of the
answer's headers only the names of the token's scopes are looked at, and they are never shown.
One worker of this Kitden at a time runs `gh` (`alone`).
"""

import contextlib
import json
import os
import re
import signal
import subprocess  # runs the person's own gh with fixed arguments, no shell
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from pathlib import Path

from kitden.changes import client_cli
from kitden.kit_files import (
    MAX_BYTES,
    KitDocument,
    KitError,
    clean_name,
    name_problem,
    read_kit_document,
    row_problem,
    rows_of,
)

GIST_FILE = "kitden-kit.json"
GH_SECONDS = 60
GH_OUTPUT = 64 * 1024
ASK_SECONDS = 15  # a read: who is signed in, what a gist is
STOP_SECONDS = 5  # to collect gh and close its output once it is stopped or done

GH_MISSING = "This needs the GitHub CLI (gh)."
GH_SIGNED_OUT = "The GitHub CLI is not signed in."
GH_NO_GIST = "The GitHub CLI cannot make gists yet."
GH_UNSURE = (
    "Could not tell whether the link was made. Check your GitHub gists before sharing again."
)
GH_FAILED = "Could not make the link."  # only when gh did not start: nothing was sent
GH_LIMIT = "GitHub refused this. Try again later."
GH_NO_ANSWER = "GitHub did not answer."
NOT_OURS = "Kitden cannot update this gist."
ACCOUNT_CHANGED = "Another GitHub account is signed in. A new Kit will use it."
ACCOUNT_OTHER = "Another GitHub account is signed in."  # for the list, which makes nothing
KIT_CHANGED_THERE = "Changed on GitHub. Not updated."
NO_CHANGES = "No changes made."
UPDATE_UNSURE = "Could not tell whether the update was saved."
UPDATE_RACE = "Changed on GitHub."
DELETE_UNSURE = "Could not tell whether the Kit was deleted."
ODD_GIST = "This gist is public or in another account."
BUSY = "Kitden is busy."
NAME_REFUSED = "This name cannot be used."
CANNOT_SEND = "One item cannot be sent. Take it out."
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
LOGIN = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}")  # LINK's parts, each alone
GIST_ID = re.compile(r"[0-9a-f]{20}|[0-9a-f]{32}")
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

UNNAMED = "Kitden Kit"  # a gist's description, for a Kit with no name
NAMED = "Kitden Kit: "

# What `facts` asks of a gist, as one JSON line. `cut` is about the list of files.
# Checked by hand 2026-12-25 (gh 2.103.3): gh's own jq reads this filter and who_command's;
# `truncated` is a boolean (false was seen); `history` is newest first; `size` counts bytes.
FACTS = (
    "{id, owner: .owner.id, login: .owner.login, public, description, updated: .updated_at, "
    f'cut: .truncated, files: (.files | length), kit: (.files | has("{GIST_FILE}")), '
    f'size: .files["{GIST_FILE}"].size, versions: [.history[:2][].version]}} | tojson'
)
# Checked by hand 2026-12-25: `updated_at` ends in Z. not checked: never a part of a second.
UPDATED = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")

PER_PAGE = 100  # the most GitHub gives
# What the list asks of a page of gists: how many there are, then one JSON line for each with a Kit
# file. A description is cut one letter past the longest that Kitden writes.
# Checked by hand 2026-12-26 (gh 2.103.3): gh's own jq reads this filter; a page past the end gives
# 0 and code 0; with `-i` the status line ends in LF, each header and the empty line in CR LF.
# not checked: what GitHub answers to a token without the gist scope.
# Anything but an array of gists, each with its files, ends in jq's error: `gh` should then end
# non-zero, which `failure` calls "GitHub did not answer.". This guard came after that check.
# Checked by hand 2026-12-27 (gh 2.103.3): gh's own jq reads the filter with the guard, and a page
# of gists passes it. not checked: how gh ends when the guard fires (in jq 1.7.1: an error, code 5).
LIST = (
    'if type == "array" and all(.[]; type == "object" and (.files | type) == "object") then '
    f'length, (.[] | select(.files | has("{GIST_FILE}")) | {{id, owner: .owner.id, '
    'login: .owner.login, public, description: (.description // "")[:73], '
    "updated: .updated_at, files: (.files | length)} | tojson) "
    'else error("not a list of gists") end'
)
STATUS_OK = re.compile(r"HTTP/[0-9]+(?:\.[0-9]+)? 200(?: .*)?")
HEADER = re.compile(r"([^\s:]+):(.*)")
PAGE_COUNT = re.compile(r"[0-9]{1,3}")

Find = Callable[[str, Path], str | None]


def _usable(name: str) -> bool:
    """A name the rule allows, already as Kitden writes it (trimmed, NFC)."""
    return name_problem(name) is None and clean_name(name) == name


def _as_written(name: str) -> str:
    """The name as Kitden writes it. One the rule refuses stays as it is, and is refused later."""
    return clean_name(name) if name_problem(name) is None else name


def description_of(name: str) -> str:
    return f"{NAMED}{name}" if name else UNNAMED


def name_in(description: str) -> str | None:
    """The name in a description Kitden writes ("" for none), or None for any other text."""
    if description == UNNAMED:
        return ""
    name = description.removeprefix(NAMED)
    return name if name != description and _usable(name) else None


def gh_command(name: str) -> list[str]:
    desc = description_of(name)
    return ["gh", "gist", "create", "--desc", desc, "--filename", GIST_FILE, "-"]


def who_command() -> list[str]:
    return ["gh", "api", "user", "--jq", "[.id, .login] | tojson"]


def facts_command(gist: str) -> list[str]:
    if not GIST_ID.fullmatch(gist):
        raise ValueError("not a gist's id")
    return ["gh", "api", f"gists/{gist}", "--jq", FACTS]


def list_command(page: int) -> list[str]:
    if not _count(page, 1):
        raise ValueError("not a page")
    return ["gh", "api", "-i", f"gists?per_page={PER_PAGE}&page={page}", "--jq", LIST]


def update_command(gist: str) -> list[str]:
    if not GIST_ID.fullmatch(gist):
        raise ValueError("not a gist's id")
    return ["gh", "api", "--method", "PATCH", f"gists/{gist}", "--input", "-", "--jq", FACTS]


def delete_command(gist: str) -> list[str]:
    if not GIST_ID.fullmatch(gist):
        raise ValueError("not a gist's id")
    return ["gh", "api", "--method", "DELETE", f"gists/{gist}", "--silent"]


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
    cut: bool = False  # standard output was not whole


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
    return _Ran(code, b"" if cut else bytes(out), bytes(err), not failed, bool(cut))


def _last_line(data: bytes) -> str:
    lines = data.decode("utf-8", "replace").strip().splitlines()
    return lines[-1].strip() if lines else ""


def _no_gist_scope(err: bytes) -> bool:
    words = err.decode("utf-8", "replace").lower()
    return "-s gist" in words or ("gist" in words and "scope" in words)


_working = threading.Lock()  # a thread's lock, so a request that is dropped cannot let it go


@contextlib.contextmanager
def alone() -> Iterator[None]:
    """One worker at a time shares, lists, opens, updates or deletes; a second is refused at once.
    Not taken twice: only the function a route calls takes it."""
    if not _working.acquire(blocking=False):
        raise Refused("busy", BUSY)
    try:
        yield
    finally:
        _working.release()


# --- A shared Kit's gist -------------------------------------------------------------------------


class Refused(Exception):
    """Why something with a shared Kit did not happen: a state for the page, and fixed words."""

    def __init__(
        self,
        state: str,
        words: str,
        *,
        help: str | None = None,
        now: int | None = None,
        row: int | None = None,
        reason: str | None = None,
        link: str | None = None,
    ) -> None:
        super().__init__(state, words)
        self.state = state
        self.words = words
        self.help = help  # a fixed command or address
        self.now = now  # the account signed in now, when it is not the expected one
        self.row = row  # the row that may not leave, and why
        self.reason = reason
        self.link = link  # the gist that was made all the same


@dataclass(frozen=True)
class Account:
    id: int
    login: str


@dataclass(frozen=True)
class Facts:
    """What GitHub says of one gist (the filter FACTS)."""

    id: str
    owner: int
    login: str
    public: bool
    description: str
    updated: str
    cut: bool  # not every file was listed
    files: int
    kit: bool  # one of them is GIST_FILE
    size: int | None  # GIST_FILE's bytes
    versions: tuple[str, ...]  # the newest revision, and the one before it


@dataclass(frozen=True)
class Listed:
    """A gist with a Kit file, as the list shows it."""

    id: str
    link: str  # with no revision
    name: str  # the Kit's, or the whole description when Kitden did not write it
    updated: str
    ours: bool  # looks like one that Kitden may open; opening checks it


@dataclass(frozen=True)
class MyKits:
    """One page of the account's gists: those with a Kit file."""

    account: int
    kits: tuple[Listed, ...]
    more: bool  # the page was full, so there may be another
    unread: int  # rows with a missing or odd value


@dataclass(frozen=True)
class Saved:
    """A shared Kit, as the page holds it."""

    id: str
    link: str  # with no revision
    account: int
    name: str
    description: str
    updated: str | None  # None, as the revision: not known
    revision: str | None


def failure(ran: _Ran, unsure: str | None) -> Refused | None:
    """What a run that failed means; None for one that ended well. `unsure` is a write's sentence
    for an end that is not known, None for a read. An end that is not whole counts before any
    words of `gh`, which only choose the sentence."""
    unknown = Refused("unsure", unsure) if unsure else Refused("no_answer", GH_NO_ANSWER)
    if ran.code is None or ran.code < 0 or ran.cut or not ran.fed:
        return unknown
    if ran.code == 0:
        return None
    # Checked by hand 2026-12-25, for FACTS: a deleted gist ends with code 1 and "HTTP 404" in
    # standard error. not checked: the same for a change or delete of a gist that is gone; the same
    # form for 401, 403 and 429; code 4 for signed out; gh's words for a missing gist scope.
    if ran.code == 4 or b"HTTP 401" in ran.err:
        return Refused("sign_in", GH_SIGNED_OUT, help=HELP[GH_SIGNED_OUT])
    if _no_gist_scope(ran.err):
        return Refused("sign_in", GH_NO_GIST, help=HELP[GH_NO_GIST])
    if b"HTTP 403" in ran.err or b"HTTP 429" in ran.err:
        return Refused("limit", GH_LIMIT)
    if b"HTTP 404" in ran.err:  # deleted, another account's, or not allowed: not known which
        return Refused("unavailable", NOT_OURS)
    return unknown


def _read_gh(binary: str, command: list[str], home: Path) -> _Ran:
    """A read of `gh` that ended well; any other is refused."""
    ran = None
    with contextlib.suppress(OSError):
        ran = _run(binary, command, b"", home, ASK_SECONDS)
    if ran is None:
        raise Refused("no_answer", GH_NO_ANSWER)
    if refused := failure(ran, None):
        raise refused
    return ran


def _ask(binary: str, command: list[str], home: Path) -> object:
    """The JSON a read of `gh` answers with; None when the answer is not JSON."""
    return _answer(_read_gh(binary, command, home))


def _answer(ran: _Ran) -> object:
    with contextlib.suppress(ValueError, RecursionError):
        return json.loads(ran.out.decode("utf-8"))
    return None


def _count(value: object, least: int) -> bool:
    return type(value) is int and value >= least


def _shaped(value: object, pattern: re.Pattern[str]) -> bool:
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def who(binary: str, home: Path) -> Account:
    """The account `gh` is signed in to now."""
    match _ask(binary, who_command(), home):
        case [int(id), str(login)] if _count(id, 1) and _shaped(login, LOGIN):
            return Account(id, login)
    raise Refused("no_answer", GH_NO_ANSWER)


def facts(binary: str, gist: str, home: Path) -> Facts:
    """What the gist is now. An answer with a missing or odd value is a failed read."""
    found = _facts_in(_ask(binary, facts_command(gist), home))
    if found is None:
        raise Refused("no_answer", GH_NO_ANSWER)
    return found


def _facts_in(got: object) -> Facts | None:
    """The facts in an answer, or None when a value is missing or odd."""
    if not isinstance(got, dict) or set(got) != set(Facts.__dataclass_fields__):
        return None
    if got["description"] is None:  # a gist may have none
        got["description"] = ""
    versions = got["versions"]
    if not (
        _shaped(got["id"], GIST_ID)
        and _count(got["owner"], 1)
        and _shaped(got["login"], LOGIN)
        and all(isinstance(got[key], bool) for key in ("public", "cut", "kit"))
        and isinstance(got["description"], str)
        and _shaped(got["updated"], UPDATED)
        and _count(got["files"], 0)
        and (got["size"] is None or _count(got["size"], 0))
        and isinstance(versions, list)
        and 1 <= len(versions) <= 2
        and all(_shaped(version, REVISION) for version in versions)
    ):
        return None
    return Facts(**{**got, "versions": tuple(versions)})


def _one_kit(found: Facts, account: int, gist: str) -> bool:
    """The gist is the asked one, this account's, secret, and one Kit file alone."""
    return (
        found.id == gist
        and found.owner == account
        and not found.public
        and not found.cut
        and found.files == 1
        and found.kit
        and found.size is not None
        and 1 <= found.size <= MAX_BYTES
    )


def kitden_gist(found: Facts, account: int, gist: str) -> None:
    if not _one_kit(found, account, gist):
        raise Refused("not_ours", NOT_OURS)


def _kit(text: str) -> KitDocument | None:
    with contextlib.suppress(KitError):
        return read_kit_document(text)
    return None


def same_name(description: str, text: str) -> str:
    """The Kit's name, when the description is one Kitden writes and the text is a Kit that has
    the same name or none. Else the gist is not Kitden's to change."""
    name, doc = name_in(description), _kit(text)
    if name is None or doc is None or doc.name not in ("", name):
        raise Refused("not_ours", NOT_OURS)
    return name


def sendable(text: str, name: str) -> KitDocument:
    """The checks on every text that leaves: the strict reader, the Kit's name, and each row
    (`row_problem`). Refused with the first row that may not leave."""
    doc, problem = None, ""
    try:
        doc = read_kit_document(text)
    except KitError as error:
        problem = str(error)
    if doc is None:
        raise Refused("blocked", problem)
    if (name and not _usable(name)) or doc.name not in ("", name):
        raise Refused("blocked", NAME_REFUSED)
    for n, row in enumerate(rows_of(doc), 1):
        if reason := row_problem(row):
            raise Refused("blocked", CANNOT_SEND, row=n, reason=reason)
    return doc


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


def text_at(login: str, gist: str, revision: str, get: Get | None) -> str:
    """The Kit file's text at a revision, by the same unsigned read as an opened link."""
    problem = ""
    try:
        return fetch_package(f"https://gist.github.com/{login}/{gist}/{revision}", get)
    except LinkError as error:
        problem = str(error)
    if problem in (LINK_TOO_LARGE, LINK_NOT_UTF8):  # read, and not a Kit
        raise Refused("not_ours", NOT_OURS)
    raise Refused("no_answer", GH_NO_ANSWER)


@dataclass(frozen=True)
class Held:
    """What the page holds of a shared Kit: the state an update or a delete starts from."""

    account: int
    id: str
    revision: str
    description: str


def _gh(find: Find, home: Path) -> str:
    binary = find("gh", home)
    if binary is None:
        raise Refused("missing", GH_MISSING, help=HELP[GH_MISSING])
    return binary


def _signed_in(
    binary: str, expected: int | None, home: Path, other: str = ACCOUNT_CHANGED
) -> Account:
    """The account `gh` is signed in to, which must be the expected one when there is one."""
    account = who(binary, home)
    if expected is not None and account.id != expected:
        raise Refused("account", other, now=account.id)
    return account


def _saved(found: Facts, name: str) -> Saved:
    return Saved(
        id=found.id,
        link=f"https://gist.github.com/{found.login}/{found.id}",
        account=found.owner,
        name=name,
        description=found.description,
        updated=found.updated,
        revision=found.versions[0],
    )


@alone()
def share_kit(
    text: str,
    name: str,
    account: int | None,
    home: Path,
    find: Find = client_cli.find_command,
    get: Get | None = None,
) -> Saved:
    """Publish `text`, byte for byte, as a new secret gist with the person's own `gh`, named for
    `name`. Everything is checked here first: nothing unchecked is sent, whoever calls.

    The create runs once, whatever comes after it. When a read after it fails or finds something
    else, the gist is still there: its link comes back, with the revision and date not known."""
    name = _as_written(name)
    sendable(text, name)
    binary = _gh(find, home)
    me = _signed_in(binary, account, home)
    link, gist = _create(binary, text, name, home)
    saved = Saved(gist, link, me.id, name, description_of(name), updated=None, revision=None)
    found = None
    with contextlib.suppress(Exception):  # whatever it was, the gist was made
        found = facts(binary, gist, home)
    if found is None or found.id != gist:
        return saved
    if found.public or found.owner != me.id:
        raise Refused("race", ODD_GIST, link=link)
    with contextlib.suppress(Exception):
        kitden_gist(found, me.id, gist)
        (revision,) = found.versions  # a second one: another change
        if (
            found.description == saved.description
            and text_at(found.login, gist, revision, get) == text
        ):
            return replace(saved, updated=found.updated, revision=revision)
    return saved


def _create(binary: str, text: str, name: str, home: Path) -> tuple[str, str]:
    """Make the gist: its address and id. A failure that does not prove that nothing was made is
    `unsure`."""
    ran = None
    with contextlib.suppress(OSError):
        ran = _run(binary, gh_command(name), text.encode("utf-8"), home, GH_SECONDS)
    if ran is None:  # it did not start: nothing was sent
        raise Refused("no_answer", GH_FAILED)
    if ran.code == 4:
        raise Refused("sign_in", GH_SIGNED_OUT, help=HELP[GH_SIGNED_OUT])
    if ran.code is not None and ran.code > 0 and _no_gist_scope(ran.err):
        raise Refused("sign_in", GH_NO_GIST, help=HELP[GH_NO_GIST])
    made = LINK.fullmatch(_last_line(ran.out))
    # gh prints the address without a revision. Another failure may have come after the gist, and
    # a Kit that gh did not take whole may be there in part.
    if ran.code != 0 or not ran.fed or made is None or made.group(3):
        raise Refused("unsure", GH_UNSURE)
    return made.group(0), made.group(2)


def _read_kit(
    binary: str, gist: str, account: int | None, home: Path, get: Get | None
) -> tuple[Facts, str]:
    """A gist that Kitden may change, as it is now, and its newest revision's text. Each `gh` run
    uses the account active then: a switch after this is stopped only by GitHub's own rights on
    the gist."""
    me = _signed_in(binary, account, home)
    found = facts(binary, gist, home)
    kitden_gist(found, me.id, gist)
    return found, text_at(me.login, gist, found.versions[0], get)


@alone()
def open_kit(
    gist: str,
    account: int | None,
    home: Path,
    find: Find = client_cli.find_command,
    get: Get | None = None,
) -> tuple[Saved, str]:
    """A shared Kit as it is on GitHub now, and its text: only one that Kitden may change."""
    found, text = _read_kit(_gh(find, home), gist, account, home, get)
    return _saved(found, same_name(found.description, text)), text


@contextlib.contextmanager
def _nothing_written() -> Iterator[None]:
    """No answer before the write of an update or a delete: nothing was written, and it says so."""
    try:
        yield
    except Refused as refused:
        if refused.state == "no_answer":
            refused.words += f" {NO_CHANGES}"
        raise


def ready_to_write(found: Facts, text: str, held: Held) -> None:
    """The gist, just read, is as the page holds it, and a Kit of Kitden's.

    A change is told before another name is: else a rename made elsewhere would read as a gist
    that is not Kitden's."""
    if (found.description, found.versions[0]) != (held.description, held.revision):
        raise Refused("changed", KIT_CHANGED_THERE)
    same_name(found.description, text)


@alone()
@_nothing_written()
def update_kit(
    held: Held,
    text: str,
    name: str,
    home: Path,
    find: Find = client_cli.find_command,
    get: Get | None = None,
) -> Saved:
    """Put `text` and `name` into the gist the page holds, once, and only when nothing else
    changed. When they are there already, as after an update whose answer was lost, nothing is
    written.

    GitHub documents no write on a condition (its gists page, read 2026-12-25), so a change made
    between the checks and the write can be overwritten. The revisions in the answer show some of
    those changes, not all."""
    name = _as_written(name)
    sendable(text, name)
    description = description_of(name)
    binary = _gh(find, home)
    found, old = _read_kit(binary, held.id, held.account, home, get)
    if (found.description, old) == (description, text):
        return _saved(found, name)
    ready_to_write(found, old, held)
    body = {"description": description, "files": {GIST_FILE: {"content": text}}}
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    ran = None
    with contextlib.suppress(OSError):
        ran = _run(binary, update_command(held.id), data, home, GH_SECONDS)
    if ran is None:  # it did not start
        raise Refused("no_answer", GH_NO_ANSWER)
    if refused := failure(ran, UPDATE_UNSURE):
        raise refused
    found = _facts_in(_answer(ran))
    if (
        found is None
        or not _one_kit(found, held.account, held.id)
        or found.description != description
        or found.size != len(text.encode("utf-8"))
    ):
        raise Refused("unsure", UPDATE_UNSURE)
    if held.revision not in found.versions:
        raise Refused("race", UPDATE_RACE)
    if not _holds(found, held, text, old, get):
        raise Refused("unsure", UPDATE_UNSURE)
    return _saved(found, name)


def _holds(found: Facts, held: Held, text: str, old: str, get: Get | None) -> bool:
    """The newest revision's text is the one sent. A new revision is read back, once; one that
    cannot be read, or is not a Kit, does not count."""
    if found.versions[0] == held.revision:
        return text == old
    with contextlib.suppress(Refused):
        return text_at(found.login, found.id, found.versions[0], get) == text
    return False


@alone()
@_nothing_written()
def delete_kit(
    held: Held,
    home: Path,
    find: Find = client_cli.find_command,
    get: Get | None = None,
) -> None:
    """Delete the gist the page holds, once, after the checks of an update. Ends well only when
    `gh` did: a gist that is not found, before or after, may be another account's now."""
    binary = _gh(find, home)
    ready_to_write(*_read_kit(binary, held.id, held.account, home, get), held)
    ran = None
    with contextlib.suppress(OSError):
        ran = _run(binary, delete_command(held.id), b"", home, GH_SECONDS)
    if ran is None:  # it did not start
        raise Refused("no_answer", GH_NO_ANSWER)
    if refused := failure(ran, DELETE_UNSURE):
        raise refused


# --- The Kits you shared -------------------------------------------------------------------------


def _parted(out: bytes) -> tuple[set[str] | None, list[str]] | None:
    """What `gh api -i` printed: the token's scopes (None: no such header) and the lines after the
    headers. None for any other form. Lines end at LF only: a description may hold U+2028."""
    lines: list[str] = []
    with contextlib.suppress(UnicodeDecodeError):
        lines = [line.removesuffix("\r") for line in out.decode("utf-8").split("\n")]
    if not lines or not STATUS_OK.fullmatch(lines[0]) or "" not in lines:
        return None
    end = lines.index("")
    scopes = None
    for line in lines[1:end]:
        header = HEADER.fullmatch(line)
        if header is None:
            return None
        if header.group(1).lower() == "x-oauth-scopes":
            scopes = (scopes or set()) | {name.strip() for name in header.group(2).split(",")}
    rest = lines[end + 1 :]
    return scopes, rest[:-1] if rest[-1:] == [""] else rest  # the last LF ends a line


def _listed(line: str, account: int) -> Listed | None:
    """A row of the list, or None when a value is missing or odd."""
    got = None
    with contextlib.suppress(ValueError, RecursionError):
        got = json.loads(line)
    keys = {"id", "owner", "login", "public", "description", "updated", "files"}
    if not isinstance(got, dict) or set(got) != keys:
        return None
    description = got["description"]
    if not (
        _shaped(got["id"], GIST_ID)
        and _count(got["owner"], 1)
        and _shaped(got["login"], LOGIN)
        and isinstance(got["public"], bool)
        and isinstance(description, str)
        and len(description) <= 73
        and _shaped(got["updated"], UPDATED)
        and _count(got["files"], 1)
    ):
        return None
    name = name_in(description)
    return Listed(
        id=got["id"],
        link=f"https://gist.github.com/{got['login']}/{got['id']}",
        name=description if name is None else name,
        updated=got["updated"],
        ours=(
            got["owner"] == account and not got["public"] and got["files"] == 1 and name is not None
        ),
    )


@alone()
def my_kits(
    page: int, account: int | None, home: Path, find: Find = client_cli.find_command
) -> MyKits:
    """The gists with a Kit file on one page of the account's gists. A read that failed is
    refused, never an empty list."""
    command = list_command(page)
    binary = _gh(find, home)
    me = _signed_in(binary, account, home, ACCOUNT_OTHER)
    try:
        ran = _read_gh(binary, command, home)
    except Refused as refused:
        if refused.state == "unavailable":  # a 404 here is about no gist
            refused.state, refused.words = "no_answer", GH_NO_ANSWER
        raise
    parted = _parted(ran.out)
    if parted is None:
        raise Refused("no_answer", GH_NO_ANSWER)
    scopes, lines = parted
    if scopes is not None and "gist" not in scopes:
        raise Refused("sign_in", GH_NO_GIST, help=HELP[GH_NO_GIST])
    if not lines or not PAGE_COUNT.fullmatch(lines[0]) or int(lines[0]) > PER_PAGE:
        raise Refused("no_answer", GH_NO_ANSWER)
    rows = [_listed(line, me.id) for line in lines[1:]]
    kits = tuple(row for row in rows if row is not None)
    return MyKits(me.id, kits, int(lines[0]) == PER_PAGE, len(rows) - len(kits))
