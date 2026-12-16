"""Share link: the person's own `gh` makes a secret gist of the exact Kit text. A fake `gh` (a
small script in tmp_path, handed in through `find`) stands in: no real `gh`, home, network or
Keychain. HOME and GH_CONFIG_DIR are in tmp_path."""

import contextlib
import os
import signal
import subprocess
import threading
import time
import urllib.error
import urllib.request
from email.message import Message
from pathlib import Path

import pytest

from kitden import kit_link
from kitden.kit_files import PackageSkill, export_package, package_file
from kitden.kit_link import (
    GH_FAILED,
    GH_MISSING,
    GH_NO_GIST,
    GH_SIGNED_OUT,
    GH_UNSURE,
    LINK_SECRET,
    Shared,
    gh_command,
    gh_env,
    gh_revision_command,
    share_gist,
)

GIST = "https://gist.github.com/someone/0123456789abcdef0123"
REVISION = "a" * 40
OUT_MARK = "zq-gh-said-this-7731"  # what gh prints never reaches an answer
TIDY = "---\nname: tidy\ndescription: Tidy the code, é ü.\n---\nTidy the code.\n"


def named(body: str = TIDY, name: str = "Code review") -> str:
    """A checked Kit with files named `name`, one skill whose SKILL.md is `body`."""
    return export_package(None, [PackageSkill("tidy", (package_file("SKILL.md", body),))], name)


PLAIN = (Path(__file__).parents[1] / "fixtures" / "kits" / "review-kit.json").read_text()


def fake_gh(folder: Path, create: str, api: str = f"echo {REVISION}") -> Path:
    """A `gh` that writes its arguments, environment and standard input into `folder`, then runs
    `create` for `gist create` or `api` for `api`."""
    folder.mkdir(parents=True, exist_ok=True)
    script = folder / "gh"
    script.write_text(
        "#!/bin/sh\n"
        f'd="{folder}"\n'
        'if [ "$1" = api ]; then\n'
        '  printf "%s\\0" "$@" > "$d/api-args"\n'
        '  env > "$d/api-env"\n'
        f"  {api}\n"
        "  exit $?\n"
        "fi\n"
        'printf "%s\\0" "$@" > "$d/args"\n'
        'env > "$d/env"\n'
        'cat > "$d/stdin"\n'
        f"{create}\n"
    )
    script.chmod(0o755)
    return script


def found(script: Path):
    return lambda name, home: str(script) if name == "gh" else None


def args(path: Path) -> list[str]:
    return path.read_text().split("\0")[:-1]


@pytest.fixture
def home(tmp_path, monkeypatch) -> Path:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("GH_CONFIG_DIR", str(tmp_path / "gh-config"))
    monkeypatch.setenv("GH_TOKEN", "parent-token-value")
    monkeypatch.setenv("GH_DEBUG", "api")
    monkeypatch.setenv("GH_TELEMETRY", "enabled")
    return home


def gone(pid: int) -> bool:
    """No process `pid` (a zombie of an exited one counts as gone)."""
    shown = subprocess.run(
        ["/bin/ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True, check=False
    )
    return not shown.stdout.strip() or shown.stdout.strip().startswith("Z")


def test_the_commands_and_the_environment(tmp_path, monkeypatch):
    assert gh_command("Code review") == [
        "gh", "gist", "create", "--desc", "Kitden Kit: Code review",
        "--filename", "kitden-kit.json", "-",
    ]  # fmt: skip
    assert gh_command("") == [
        "gh", "gist", "create", "--desc", "Kitden Kit", "--filename", "kitden-kit.json", "-",
    ]  # fmt: skip
    assert gh_revision_command("0123456789abcdef0123") == [
        "gh", "api", "gists/0123456789abcdef0123", "--jq", ".history[0].version",
    ]  # fmt: skip
    for key in ("GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN"):
        monkeypatch.setenv(key, "x")
    for key in ("GH_DEBUG", "DEBUG", "GH_PAGER"):
        monkeypatch.setenv(key, "1")
    monkeypatch.setenv("GH_HOST", "example.com")
    monkeypatch.setenv("GH_TELEMETRY", "log")
    monkeypatch.setenv("KEEP_ME", "yes")
    env = gh_env(tmp_path)
    for key in ("GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN"):
        assert key not in env
    for key in ("GH_DEBUG", "DEBUG", "GH_PAGER"):
        assert key not in env
    assert env["HOME"] == str(tmp_path)
    assert env["GH_HOST"] == "github.com"
    assert env["GH_PROMPT_DISABLED"] == env["GH_NO_UPDATE_NOTIFIER"] == env["NO_COLOR"] == "1"
    assert env["GH_TELEMETRY"] == "false"
    assert env["KEEP_ME"] == "yes"


def env_of(path: Path) -> dict[str, str]:
    return dict(line.split("=", 1) for line in path.read_text().splitlines() if "=" in line)


def test_share_gist_outcomes(tmp_path, home, monkeypatch, caplog):
    text = named()
    # Made: the exact bytes on standard input, the name in the description, no inherited token,
    # and the link pinned to the newest revision.
    where = tmp_path / "made"
    script = fake_gh(where, f'echo "{OUT_MARK}" >&2\necho "{GIST}"')
    got = share_gist(text, home, find=found(script))
    assert got == Shared(f"{GIST}/{REVISION}")
    assert args(where / "args") == [
        "gist", "create", "--desc", "Kitden Kit: Code review",
        "--filename", "kitden-kit.json", "-",
    ]  # fmt: skip
    assert (where / "stdin").read_bytes() == text.encode()
    env = env_of(where / "env")
    assert env["GH_HOST"] == "github.com" and env["HOME"] == str(home)
    assert "GH_TOKEN" not in env and "GH_DEBUG" not in env
    assert env["GH_CONFIG_DIR"] == str(tmp_path / "gh-config")
    # No usage report from gh, for the gist and for its revision, whatever the parent set.
    assert env["GH_TELEMETRY"] == env_of(where / "api-env")["GH_TELEMETRY"] == "false"
    assert args(where / "api-args") == [
        "api",
        "gists/0123456789abcdef0123",
        "--jq",
        ".history[0].version",
    ]
    # A Kit with no name: the plain description.
    where = tmp_path / "plain"
    script = fake_gh(where, f'echo "{GIST}"')
    assert share_gist(PLAIN, home, find=found(script)) == Shared(f"{GIST}/{REVISION}")
    assert args(where / "args") == [
        "gist", "create", "--desc", "Kitden Kit", "--filename", "kitden-kit.json", "-",
    ]  # fmt: skip
    # The revision cannot be read, reads oddly or its output did not end in the limit: the plain
    # link.
    flood = f"printf {REVISION}; head -c 70000 /dev/zero | tr '\\0' ' '"
    for api in ("exit 1", "echo not-a-revision", f"echo {'A' * 40}", flood):
        where = tmp_path / f"no-revision-{len(api)}"
        script = fake_gh(where, f'echo "{GIST}"', api)
        assert share_gist(text, home, find=found(script)) == Shared(GIST)
    # No gh.
    assert share_gist(text, home, find=lambda name, home: None) == Shared(
        None, GH_MISSING, "https://cli.github.com"
    )
    # Signed out (gh exits 4) or no gist scope: nothing was made. Any other failure may have
    # made a gist.
    cases = {
        f'echo "{OUT_MARK}" >&2; exit 4': Shared(None, GH_SIGNED_OUT, "gh auth login"),
        "echo 'This command requires the gist scope.' >&2; exit 1": Shared(
            None, GH_NO_GIST, "gh auth refresh -h github.com -s gist"
        ),
        "echo 'run: gh auth refresh -h github.com -s gist' >&2; exit 1": Shared(
            None, GH_NO_GIST, "gh auth refresh -h github.com -s gist"
        ),
        f'echo "{OUT_MARK}" >&2; exit 1': Shared(None, GH_UNSURE),
        "exit 2": Shared(None, GH_UNSURE),
        # Done, but the answer is not a gist's address: a gist may have been made.
        "echo https://example.com/x": Shared(None, GH_UNSURE),
        "true": Shared(None, GH_UNSURE),
    }
    for n, (create, outcome) in enumerate(cases.items()):
        script = fake_gh(tmp_path / f"case-{n}", create)
        assert share_gist(text, home, find=found(script)) == outcome, create
    # A megabyte of error output is read to its end and dropped, and does not hang.
    script = fake_gh(tmp_path / "loud", "head -c 1048576 /dev/zero | tr '\\0' x >&2; exit 1")
    started = time.monotonic()
    assert share_gist(text, home, find=found(script)) == Shared(None, GH_UNSURE)
    assert time.monotonic() - started < 20
    # Nothing gh said is logged.
    assert OUT_MARK not in caplog.text
    assert not [r for r in caplog.records if r.name.startswith("kitden.kit_link")]


def test_a_gh_that_does_not_finish_is_stopped_with_its_helpers(tmp_path, home, monkeypatch):
    monkeypatch.setattr(kit_link, "GH_SECONDS", 1)
    where = tmp_path / "slow"
    script = fake_gh(where, 'sleep 5 &\necho $! > "$d/child"\necho $$ > "$d/self"\nwait')
    started = time.monotonic()
    assert share_gist(PLAIN, home, find=found(script)) == Shared(None, GH_UNSURE)
    assert time.monotonic() - started < 4.5
    pids = [int((where / name).read_text()) for name in ("self", "child")]
    deadline = time.monotonic() + 3
    while not all(gone(pid) for pid in pids):
        assert time.monotonic() < deadline, "a gh process was left behind"
        time.sleep(0.05)


def test_a_helper_that_left_gh_and_holds_its_output_does_not_hold_kitden(
    tmp_path, home, monkeypatch
):
    """A helper in a session of its own is not stopped with gh's group and keeps the output
    open: Kitden ends at its limits anyway, unsure. The test stops the helper itself."""
    monkeypatch.setattr(kit_link, "GH_SECONDS", 1)
    monkeypatch.setattr(kit_link, "STOP_SECONDS", 1)
    where = tmp_path / "detached"
    helper = where / "helper"
    script = fake_gh(
        where,
        "perl -e 'use POSIX qw(setsid); exit 0 if fork; setsid();"
        ' open my $f, ">", $ARGV[0]; print $f $$; close $f; sleep 30\' "$d/helper"\n'
        "sleep 30",
    )
    started = time.monotonic()
    try:
        assert share_gist(PLAIN, home, find=found(script)) == Shared(None, GH_UNSURE)
        assert time.monotonic() - started < 6
    finally:
        # The helper is stopped here; this never hides the test's own failure.
        deadline = time.monotonic() + 5
        while not (helper.exists() and helper.read_text().strip()) and time.monotonic() < deadline:
            time.sleep(0.05)
        with contextlib.suppress(ProcessLookupError, ValueError, OSError):
            os.kill(int(helper.read_text()), signal.SIGKILL)
    assert helper.read_text().strip(), "the helper did not start"


def test_a_gh_that_cannot_start_made_nothing(tmp_path, home):
    broken = tmp_path / "gh"
    broken.write_text("not a program")
    broken.chmod(0o644)
    assert share_gist(PLAIN, home, find=found(broken)) == Shared(None, GH_FAILED)


def test_an_output_or_input_that_did_not_end_whole_is_unsure(tmp_path, home):
    # The first 64 KiB end exactly at a gist's address, and the line goes on: not that address.
    pad = kit_link.GH_OUTPUT - len(GIST) - 1
    script = fake_gh(
        tmp_path / "long", f"head -c {pad} /dev/zero | tr '\\0' x; printf '\\n%sMORE\\n' {GIST}"
    )
    assert share_gist(PLAIN, home, find=found(script)) == Shared(None, GH_UNSURE)
    # gh says it made a gist but did not take the whole Kit: unsure.
    where = tmp_path / "deaf"
    where.mkdir()
    deaf = where / "gh"
    deaf.write_text(f'#!/bin/sh\nexec 0<&-\necho "{GIST}"\n')
    deaf.chmod(0o755)
    big = named(TIDY + "Tidy the code once more.\n" * 20000)
    assert share_gist(big, home, find=found(deaf)) == Shared(None, GH_UNSURE)


def test_a_failed_read_or_write_of_gh_is_marked():
    class Pipe:
        def __init__(self, chunks):
            self.chunks = list(chunks)

        def read(self, size):
            if not self.chunks:
                return b""
            chunk = self.chunks.pop(0)
            if isinstance(chunk, BaseException):
                raise chunk
            return chunk

        def write(self, data):
            raise BrokenPipeError

        def close(self):
            raise OSError

    kept, cut = bytearray(), []
    kit_link._drain(Pipe([b"ab", OSError()]), kept, cut)
    assert (bytes(kept), cut) == (b"ab", [True])
    kept, cut = bytearray(), []
    kit_link._drain(Pipe([b"ab", b"cd"]), kept, cut)
    assert (bytes(kept), cut) == (b"abcd", [])
    # Past the limit: the mark is set once, however many chunks follow.
    kept, cut = bytearray(), []
    kit_link._drain(Pipe([b"x" * 1024] * 200 + [OSError()]), kept, cut)
    assert (len(kept), cut) == (kit_link.GH_OUTPUT, [True])
    failed: list = []
    kit_link._feed(Pipe([]), b"x", failed)
    assert failed


def test_share_gist_checks_the_text_it_is_given(tmp_path, home):
    """A direct caller cannot publish an unchecked Kit: gh never runs, and the name comes
    from the checked document."""
    where = tmp_path / "checked"
    script = fake_gh(where, f'echo "{GIST}"')
    for text in ("{}", "not json", '{"version": 2}'):
        got = share_gist(text, home, find=found(script))
        assert got.link is None and got.problem, text
    secret = named(TIDY + "password: hunter2hunter2\n")
    assert share_gist(secret, home, find=found(script)) == Shared(None, LINK_SECRET)
    assert not (where / "args").exists()
    assert share_gist(named(name="Front end"), home, find=found(script)).link
    assert "Kitden Kit: Front end" in args(where / "args")


def test_the_module_writes_no_log():
    source = Path(kit_link.__file__).read_text()
    assert "logging" not in source and "print(" not in source


# --- Open a Kit link: one file from one fixed address -----------------------------------------
# Every test hands fetch_package a table `get`; the real one is never reached (conftest's
# `kit_link_guard`). The real one's request and reading are tried on a stand-in opener.

USER, ID, ID32, REV = "someone", "0123456789abcdef0123", "0123456789abcdef" * 2, "b" * 40
LINK_TEXT = f"https://gist.github.com/{USER}/{ID}"
RAW = f"https://gist.githubusercontent.com/{USER}/{ID}/raw/kitden-kit.json"


def table(answers: dict):
    """A `get` that answers from `answers` (bytes, or a status as an int) and lists each ask.
    An address not in the table is a 404."""
    asked: list[str] = []

    def get(address: str) -> bytes:
        asked.append(address)
        value = answers.get(address, 404)
        if isinstance(value, int):
            raise kit_link.Status(value)
        if isinstance(value, BaseException):
            raise value
        return value

    return get, asked


def refused(text: str, get) -> str:
    with pytest.raises(kit_link.LinkError) as error:
        kit_link.fetch_package(text, get)
    return str(error.value)


def test_gist_link():
    assert kit_link.gist_link(LINK_TEXT) == kit_link.GistLink(USER, ID, None)
    pinned = f"https://gist.github.com/a-b9/{ID32}/{REV}"
    assert kit_link.gist_link(pinned) == kit_link.GistLink("a-b9", ID32, REV)
    assert kit_link.gist_link(f"https://gist.github.com/{'u' * 39}/{ID}") is not None
    for bad in (
        ID,
        f"https://api.github.com/gists/{ID}",
        f"http://gist.github.com/{USER}/{ID}",
        f"https://gist.github.com.evil.example/{USER}/{ID}",
        f"https://gist.github.com:443/{USER}/{ID}",
        f"https://x@gist.github.com/{USER}/{ID}",
        f"https://gist.github.com/{ID}",
        f"{LINK_TEXT}?a=1",
        f"{LINK_TEXT}#x",
        f"{LINK_TEXT}/",
        f"{LINK_TEXT}\n",
        f"{LINK_TEXT}/{REV}/",
        f"{LINK_TEXT}/{'b' * 39}",
        f"{LINK_TEXT}/raw",
        f"https://gist.github.com/{USER}/{ID.upper()}",
        f"https://gist.github.com/{USER}/{ID[:-1]}",
        f"https://gist.github.com/{USER}/{ID}0",
        f"https://gist.github.com/-someone/{ID}",
        f"https://gist.github.com/{'u' * 40}/{ID}",
        f"https://gist.github.com/../{ID}",
        f"https://gist.github.com/some%2fone/{ID}",
        f"https://GIST.github.com/{USER}/{ID}",
        f" {LINK_TEXT}",
        "",
        None,
        7,
    ):
        assert kit_link.gist_link(bad) is None, bad  # type: ignore[arg-type]


def test_raw_address():
    assert kit_link.raw_address(kit_link.GistLink(USER, ID, None)) == RAW
    assert kit_link.raw_address(kit_link.GistLink(USER, ID, REV)) == (
        f"https://gist.githubusercontent.com/{USER}/{ID}/raw/{REV}/kitden-kit.json"
    )


def test_fetch_package_reads_one_fixed_address(monkeypatch):
    text = '{"format": "kitden-kit-with-files", "é": "ü"}\n'
    pinned = f"https://gist.githubusercontent.com/{USER}/{ID}/raw/{REV}/kitden-kit.json"
    sibling = f"https://gist.githubusercontent.com/{USER}/{ID}/raw/other.json"
    get, asked = table({RAW: text.encode(), pinned: b"{}", sibling: b"no"})
    # The newest file: one request, to the fixed address, byte for byte.
    assert kit_link.fetch_package(LINK_TEXT, get) == text
    assert asked == [RAW]
    # A revision: that revision's address only.
    assert kit_link.fetch_package(f"{LINK_TEXT}/{REV}", get) == "{}"
    assert asked == [RAW, pinned]
    # Not a gist link: nothing is asked, whatever the text names.
    for bad in (sibling, f"{LINK_TEXT}/raw/other.json", "https://example.com/x", f" {LINK_TEXT}"):
        assert refused(bad, get) == kit_link.LINK_NOT_GIST
    assert asked == [RAW, pinned]
    # Each answer is one fixed sentence; a redirect is not followed.
    cases = {
        301: kit_link.LINK_FAILED,
        302: kit_link.LINK_FAILED,
        404: kit_link.LINK_NOT_FOUND,
        500: kit_link.LINK_FAILED,
        b"x" * (kit_link.MAX_BYTES + 1): kit_link.LINK_TOO_LARGE,
        b"\xff": kit_link.LINK_NOT_UTF8,
        OSError("zq-server-said-this"): kit_link.LINK_FAILED,
        ValueError("zq-server-said-this"): kit_link.LINK_FAILED,
    }
    for answer, words in cases.items():
        get, asked = table({RAW: answer})
        assert refused(LINK_TEXT, get) == words, answer
        assert asked == [RAW]
    get, _ = table({RAW: b"x" * kit_link.MAX_BYTES})
    assert len(kit_link.fetch_package(LINK_TEXT, get)) == kit_link.MAX_BYTES
    # A reader slower than the deadline: the answer comes at the deadline.
    monkeypatch.setattr(kit_link, "FETCH_SECONDS", 0.3)
    go = threading.Event()
    started = time.monotonic()
    assert refused(LINK_TEXT, lambda address: go.wait(10) and b"{}") == kit_link.LINK_FAILED
    assert time.monotonic() - started < 3
    go.set()
    wait_until_idle()


def test_a_second_link_while_one_is_read_is_refused_at_once(monkeypatch):
    """One read at a time: a second request gets the fixed words at once, makes no GET and
    starts no thread, while the first is still blocked in its `get`."""
    monkeypatch.setattr(kit_link, "FETCH_SECONDS", 5)
    go, first = threading.Event(), []
    reading = threading.Thread(
        target=lambda: first.append(
            kit_link.fetch_package(LINK_TEXT, lambda address: go.wait(5) and b"1")
        )
    )
    reading.start()
    try:
        deadline = time.monotonic() + 5
        while not kit_link.fetching():
            assert time.monotonic() < deadline, "the first fetch did not start"
            time.sleep(0.01)
        threads = threading.active_count()
        get, asked = table({RAW: b"{}"})
        started = time.monotonic()
        assert refused(LINK_TEXT, get) == kit_link.LINK_FAILED
        assert time.monotonic() - started < 0.2
        assert asked == []
        assert threading.active_count() == threads
        assert kit_link.fetching()
    finally:
        go.set()
        reading.join(5)
    assert first == ["1"]
    wait_until_idle()


def wait_until_idle() -> None:
    deadline = time.monotonic() + 5
    while kit_link.fetching():
        assert time.monotonic() < deadline, "the slow fetch did not end"
        time.sleep(0.02)


class Answer:
    """A stand-in for an HTTP answer: `chunks` come one per read1, each after `pause` seconds."""

    def __init__(self, chunks, pause=0.0, status=200, headers=None):
        self.chunks, self.pause, self.status, self.reads = list(chunks), pause, status, 0
        self.headers = Message()
        for key, value in headers.items() if isinstance(headers, dict) else headers or ():
            self.headers[key] = value

    def read1(self, size):
        self.reads += 1
        time.sleep(self.pause)
        if not self.chunks:
            return b""
        chunk = self.chunks.pop(0)
        if len(chunk) > size:
            self.chunks.insert(0, chunk[size:])
        return chunk[:size]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_the_real_get_sends_nothing_of_the_person_and_reads_to_a_limit(monkeypatch):
    # The request: the fixed address, User-Agent only; no cookie, sign-in or redirect handler.
    request = kit_link.raw_request(RAW)
    assert request.full_url == RAW
    assert request.get_method() == "GET"
    assert request.header_items() == [("User-agent", "Kitden")]
    opener = kit_link.raw_opener()
    kinds = [type(handler) for handler in opener.handlers]
    assert not [k for k in kinds if issubclass(k, urllib.request.HTTPCookieProcessor)]
    assert not [k for k in kinds if issubclass(k, urllib.request.AbstractBasicAuthHandler)]
    assert not [k for k in kinds if issubclass(k, urllib.request.AbstractDigestAuthHandler)]
    redirects = [h for h in opener.handlers if isinstance(h, urllib.request.HTTPRedirectHandler)]
    assert [type(h) for h in redirects] == [kit_link.NoRedirect]
    assert redirects[0].redirect_request(request, None, 301, "", {}, "https://example.com/") is None
    # Read on a stand-in opener: what was asked, with which time limit.
    opened: list = []

    def serve(answer):
        class Opener:
            def open(self, request, timeout):
                opened.append((request.full_url, dict(request.header_items()), timeout))
                if isinstance(answer, BaseException):
                    raise answer
                return answer

        monkeypatch.setattr(kit_link, "_opener", Opener)

    serve(Answer([b"ab", b"cd"]))
    assert kit_link.read_raw(RAW) == b"abcd"
    assert opened == [(RAW, {"User-agent": "Kitden"}, kit_link.READ_SECONDS)]
    # Never more than one byte past the limit is read.
    big = Answer([b"x" * 1024 * 1024] * 4)
    serve(big)
    assert len(kit_link.read_raw(RAW)) == kit_link.MAX_BYTES + 1
    # A redirect, a 404 and another answer are a Status, with no body read.
    for code in (301, 404, 500):
        serve(urllib.error.HTTPError(RAW, code, "x", Message(), None))
        with pytest.raises(kit_link.Status) as status:
            kit_link.read_raw(RAW)
        assert status.value.code == code
    # A body cut short of the length the answer declares is a failure, not a shorter file.
    serve(Answer([b"ab"], headers={"Content-Length": "5"}))
    with pytest.raises(OSError):
        kit_link.read_raw(RAW)
    serve(Answer([b"abcde"], headers={"Content-Length": "5"}))
    assert kit_link.read_raw(RAW) == b"abcde"
    # A length with space or tab around it is read; a length that is not a number fails.
    serve(Answer([b"abcde"], headers={"Content-Length": " 5\t"}))
    assert kit_link.read_raw(RAW) == b"abcde"
    for declared in ("5 ", "\t5"):
        serve(Answer([b"ab"], headers={"Content-Length": declared}))
        with pytest.raises(OSError):
            kit_link.read_raw(RAW)
    for declared in ("", "x", "-1", "+5", "5x", "\uff15"):
        serve(Answer([b"abcde"], headers={"Content-Length": declared}))
        with pytest.raises(OSError):
            kit_link.read_raw(RAW)
    # Two lengths that differ: which is true cannot be told. The same one twice is read.
    serve(Answer([b"ab"], headers=[("Content-Length", "2"), ("Content-Length", "5")]))
    with pytest.raises(OSError):
        kit_link.read_raw(RAW)
    serve(Answer([b"abcde"], headers=[("Content-Length", "5"), ("Content-Length", " 5")]))
    assert kit_link.read_raw(RAW) == b"abcde"
    # Only a Kit link's raw address is ever asked, whoever calls.
    opened.clear()
    serve(Answer([b"{}"]))
    pinned = f"https://gist.githubusercontent.com/{USER}/{ID}/raw/{REV}/kitden-kit.json"
    for bad in (
        "https://example.com/kitden-kit.json",
        RAW.replace("https://", "http://"),
        f"{RAW}?x=1",
        RAW.replace("kitden-kit.json", "other.json"),
        f"https://gist.githubusercontent.com/{USER}/{ID}/raw/../kitden-kit.json",
        f"https://gist.githubusercontent.com:8443/{USER}/{ID}/raw/kitden-kit.json",
        f"https://x@gist.githubusercontent.com/{USER}/{ID}/raw/kitden-kit.json",
    ):
        with pytest.raises(ValueError):
            kit_link.read_raw(bad)
    assert opened == []
    assert kit_link.read_raw(pinned) == b"{}"
    serve(Answer([b"{}"], status=204))
    with pytest.raises(kit_link.Status):
        kit_link.read_raw(RAW)
    # A server that trickles bytes is stopped at the deadline, not after each byte's timeout.
    monkeypatch.setattr(kit_link, "FETCH_SECONDS", 0.3)
    slow = Answer([b"x"] * 1000, pause=0.05)
    serve(slow)
    started = time.monotonic()
    with pytest.raises(TimeoutError):
        kit_link.read_raw(RAW)
    assert time.monotonic() - started < 1.5
    assert slow.reads < 50


def test_the_default_get_is_never_reached_in_a_test(kit_link_guard):
    """conftest's guard stands in for the real opener in every test: a fetch with no `get`
    fails there, and the guard fails the test that did it."""
    assert refused(LINK_TEXT, None) == kit_link.LINK_FAILED
    assert kit_link_guard == [RAW]
    kit_link_guard.clear()  # this test reached it on purpose
