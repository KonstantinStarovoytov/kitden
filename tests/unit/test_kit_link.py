"""Share link: the person's own `gh` makes a secret gist of the exact Kit text. A fake `gh` (a
small script in tmp_path, handed in through `find`) stands in: no real `gh`, home, network or
Keychain. HOME and GH_CONFIG_DIR are in tmp_path."""

import contextlib
import json
import os
import signal
import subprocess
import threading
import time
import urllib.error
import urllib.request
from dataclasses import replace
from email.message import Message
from pathlib import Path

import pytest

from kitden import kit_link
from kitden.kit_files import PackageSkill, export_package, package_file, read_kit_document
from kitden.kit_link import (
    GH_FAILED,
    GH_MISSING,
    GH_NO_GIST,
    GH_SIGNED_OUT,
    GH_UNSURE,
    gh_command,
    gh_env,
    share_kit,
)
from kitden.kits import KitError, KitPlugin, KitServer, KitSkill, export_kit, parse_kit
from tests.conftest import guarded_fake_github
from tests.fake_gist import FakeGitHub

GIST = "https://gist.github.com/someone/0123456789abcdef0123"
REVISION = "a" * 40
ME = """echo '[1001,"someone"]'"""
OUT_MARK = "zq-gh-said-this-7731"  # what gh prints never reaches an answer
TIDY = "---\nname: tidy\ndescription: Tidy the code, é ü.\n---\nTidy the code.\n"


def named(body: str = TIDY, name: str = "Code review") -> str:
    """A checked Kit with files named `name`, one skill whose SKILL.md is `body`."""
    return export_package(None, [PackageSkill("tidy", (package_file("SKILL.md", body),))], name)


PLAIN = (Path(__file__).parents[1] / "fixtures" / "kits" / "review-kit.json").read_text()


def fake_gh(folder: Path, create: str, api: str = "exit 1", who: str = ME) -> Path:
    """A `gh` that writes its arguments, environment and standard input into `folder`, then runs
    `create` for `gist create`, `who` for `api user` (by default a good answer) or `api` for
    `api gists/…`."""
    folder.mkdir(parents=True, exist_ok=True)
    script = folder / "gh"
    script.write_text(
        "#!/bin/sh\n"
        f'd="{folder}"\n'
        'if [ "$1" = api ] && [ "$2" = user ]; then\n'
        '  printf "%s\\0" "$@" > "$d/who-args"\n'
        '  env > "$d/who-env"\n'
        f"  {who}\n"
        "  exit $?\n"
        "fi\n"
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


def share(github: FakeGitHub, home: Path, text: str, name: str, account: int | None = None):
    return share_kit(text, name, account, home, github.find, github.get)


def ends_so(run) -> tuple[str, str, str | None]:
    got = refusal(run)
    return got.state, got.words, got.help


GH_UNSURE_NOW = ("unsure", GH_UNSURE, None)


def test_share_kit_outcomes(github, home, tmp_path, caplog):
    # Made: the exact bytes on standard input, the name in the description, and what GitHub then
    # says of the gist. The link has no revision.
    text = named()
    saved = share(github, home, text, "Code review")
    (gist,) = github.gists.values()
    assert saved == kit_link.Saved(
        gist["id"], f"https://gist.github.com/someone/{gist['id']}", 1001, "Code review",
        "Kitden Kit: Code review", gist["updated"], gist["versions"][0],
    )  # fmt: skip
    assert github.names == ["who", "create", "facts"]
    assert github.runs[1] == ([
        "gist", "create", "--desc", "Kitden Kit: Code review", "--filename", "kitden-kit.json", "-",
    ], text.encode())  # fmt: skip
    pinned = f"/someone/{gist['id']}/raw/{gist['versions'][0]}/kitden-kit.json"
    assert github.raw_reads == [f"https://gist.githubusercontent.com{pinned}"]
    # A Kit without files has its name in the description alone, as Kitden writes a name.
    for given, name, description in (
        ("Front end", "Front end", "Kitden Kit: Front end"),
        (" e\u0301 ", "\u00e9", "Kitden Kit: \u00e9"),
        ("", "", "Kitden Kit"),
    ):
        saved = share(github, home, PLAIN, given, 1001)
        assert (saved.name, saved.description) == (name, description)
        made = github.gists[saved.id]
        assert (made["description"], saved.revision) == (description, made["versions"][0])
        assert list(made["texts"].values()) == [PLAIN]
    # No gh.
    got = ends_so(lambda: share_kit(text, "Code review", None, home, lambda name, home: None))
    assert got == ("missing", GH_MISSING, "https://cli.github.com")
    # Signed out (gh exits 4) or no gist scope: nothing was made. Any other failure may have
    # made a gist. The gist is not asked about.
    refresh = "gh auth refresh -h github.com -s gist"
    cases = {
        f'echo "{OUT_MARK}" >&2; exit 4': ("sign_in", GH_SIGNED_OUT, "gh auth login"),
        "echo 'This command requires the gist scope.' >&2; exit 1": (
            "sign_in", GH_NO_GIST, refresh
        ),
        f"echo 'run: {refresh}' >&2; exit 1": ("sign_in", GH_NO_GIST, refresh),
        f'echo "{OUT_MARK}" >&2; exit 1': GH_UNSURE_NOW,
        "echo 'gh: Not Found (HTTP 404)' >&2; exit 1": GH_UNSURE_NOW,
        "exit 2": GH_UNSURE_NOW,
        # Done, but the answer is not a gist's address: a gist may have been made.
        "echo https://example.com/x": GH_UNSURE_NOW,
        f"echo {GIST}/{REVISION}": GH_UNSURE_NOW,
        "true": GH_UNSURE_NOW,
        # A megabyte of error output is read to its end and dropped, and does not hang.
        "head -c 1048576 /dev/zero | tr '\\0' x >&2; exit 1": GH_UNSURE_NOW,
    }  # fmt: skip
    for n, (create, outcome) in enumerate(cases.items()):
        where = tmp_path / f"case-{n}"
        script = fake_gh(where, create)
        got = refusal(lambda: share_kit(text, "Code review", None, home, found(script)))  # noqa: B023
        assert (got.state, got.words, got.help) == outcome, create
        assert OUT_MARK not in said(got)
        assert not (where / "api-args").exists()
    # Nothing gh said is logged.
    assert OUT_MARK not in caplog.text
    assert not [r for r in caplog.records if r.name.startswith("kitden.kit_link")]


def test_each_run_of_a_share_has_the_safe_environment(tmp_path, home):
    where = tmp_path / "made"
    script = fake_gh(where, f'echo "{OUT_MARK}" >&2\necho "{GIST}"')
    assert share_kit(PLAIN, "", None, home, found(script)).link == GIST
    assert args(where / "args") == [
        "gist", "create", "--desc", "Kitden Kit", "--filename", "kitden-kit.json", "-",
    ]  # fmt: skip
    for file in ("who-env", "env", "api-env"):
        env = env_of(where / file)
        assert env["GH_HOST"] == "github.com" and env["HOME"] == str(home)
        assert "GH_TOKEN" not in env and "GH_DEBUG" not in env
        assert env["GH_CONFIG_DIR"] == str(tmp_path / "gh-config")
        assert env["GH_TELEMETRY"] == "false"  # no usage report, whatever the parent set


def _raises(*args):
    raise RuntimeError("can't start new thread")


@pytest.mark.parametrize(
    "after",
    [
        lambda github, patch: github.fail("facts", err="gh: Not Found (HTTP 404)"),
        lambda github, patch: github.fail("facts", code=4),
        lambda github, patch: github.fail("facts", code=0, out="odd"),
        lambda github, patch: github.fail("facts", code=0, out="x" * 70_000),
        # Facts of another gist say nothing of this one.
        lambda github, patch: github.fail(
            "facts", code=0, out=json.dumps({**GOOD_FACTS, "public": True})
        ),
        lambda github, patch: github.before("facts", text=NEW_KIT),  # two revisions
        lambda github, patch: github.before("facts", description="My notes"),
        lambda github, patch: github.before("facts", files=2),
        lambda github, patch: github.raw_fails(1),
        lambda github, patch: patch.setattr(github, "get", lambda address: NEW_KIT.encode()),
        lambda github, patch: patch.setattr(kit_link, "facts", _raises),
        lambda github, patch: patch.setattr(kit_link, "text_at", _raises),
    ],
    ids=[
        "404", "signed out", "odd", "cut", "another gist", "two revisions", "description",
        "two files", "no raw read", "another text", "facts break", "the read breaks",
    ],
)  # fmt: skip
def test_a_share_with_no_facts_still_has_its_link(github, home, monkeypatch, after):
    after(github, monkeypatch)
    saved = share(github, home, KIT, "Code review")
    (gist,) = github.gists
    assert saved == kit_link.Saved(
        gist, f"https://gist.github.com/someone/{gist}", 1001, "Code review",
        "Kitden Kit: Code review", None, None,
    )  # fmt: skip
    assert github.names.count("create") == 1 and len(github.raw_reads) <= 1


@pytest.mark.parametrize("facts", [{"public": True}, {"owner": 2002, "login": "other"}], ids=str)
def test_a_share_that_github_calls_public_or_anothers_is_not_ours(github, home, facts):
    github.before("facts", **facts)
    got = refusal(lambda: share(github, home, KIT, "Code review"))
    (gist,) = github.gists
    assert (got.state, got.words) == ("race", "This gist is public or in another account.")
    assert got.link == f"https://gist.github.com/someone/{gist}"
    assert github.names == ["who", "create", "facts"] and github.raw_reads == []


def test_a_share_for_another_account_sends_nothing(github, home):
    got = refusal(lambda: share(github, home, KIT, "Code review", 2002))
    assert (got.state, got.words, got.now) == ("account", kit_link.ACCOUNT_CHANGED, 1001)
    assert github.names == ["who"] and github.gists == {}
    # Nor when gh does not say who is signed in.
    for ends, state in (({"code": 4}, "sign_in"), ({"code": 0, "out": "odd"}, "no_answer")):
        github.fail("who", **ends)
        assert refusal(lambda: share(github, home, KIT, "Code review")).state == state
    assert github.names == ["who"] * 3 and github.gists == {}


def test_a_gh_that_does_not_finish_is_stopped_with_its_helpers(tmp_path, home, monkeypatch):
    monkeypatch.setattr(kit_link, "GH_SECONDS", 1)
    where = tmp_path / "slow"
    script = fake_gh(where, 'sleep 5 &\necho $! > "$d/child"\necho $$ > "$d/self"\nwait')
    started = time.monotonic()
    assert ends_so(lambda: share_kit(PLAIN, "", None, home, found(script))) == GH_UNSURE_NOW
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
        assert ends_so(lambda: share_kit(PLAIN, "", None, home, found(script))) == GH_UNSURE_NOW
        assert time.monotonic() - started < 6
    finally:
        # The helper is stopped here; this never hides the test's own failure.
        deadline = time.monotonic() + 5
        while not (helper.exists() and helper.read_text().strip()) and time.monotonic() < deadline:
            time.sleep(0.05)
        with contextlib.suppress(ProcessLookupError, ValueError, OSError):
            os.kill(int(helper.read_text()), signal.SIGKILL)
    assert helper.read_text().strip(), "the helper did not start"


def test_a_gh_that_cannot_start_made_nothing(tmp_path, home, monkeypatch):
    broken = tmp_path / "gh"
    broken.write_text("not a program")
    broken.chmod(0o644)
    got = ends_so(lambda: share_kit(PLAIN, "", None, home, found(broken)))
    assert got == ("no_answer", kit_link.GH_NO_ANSWER, None)
    # It went after it said who is signed in.
    where = tmp_path / "went"
    script = fake_gh(where, f'echo "{GIST}"', who=f'rm "$d/gh"; {ME}')
    got = ends_so(lambda: share_kit(PLAIN, "", None, home, found(script)))
    assert got == ("no_answer", GH_FAILED, None)
    assert (where / "who-args").exists() and not (where / "args").exists()


def test_an_output_or_input_that_did_not_end_whole_is_unsure(tmp_path, home):
    # The first 64 KiB end exactly at a gist's address, and the line goes on: not that address.
    pad = kit_link.GH_OUTPUT - len(GIST) - 1
    script = fake_gh(
        tmp_path / "long", f"head -c {pad} /dev/zero | tr '\\0' x; printf '\\n%sMORE\\n' {GIST}"
    )
    assert ends_so(lambda: share_kit(PLAIN, "", None, home, found(script))) == GH_UNSURE_NOW
    # gh says it made a gist but did not take the whole Kit: unsure.
    where = tmp_path / "deaf"
    where.mkdir()
    deaf = where / "gh"
    deaf.write_text(f'#!/bin/sh\n[ "$2" = user ] && {ME} && exit\nexec 0<&-\necho "{GIST}"\n')
    deaf.chmod(0o755)
    big = named(TIDY + "Tidy the code once more.\n" * 20000)
    assert ends_so(lambda: share_kit(big, "Code review", None, home, found(deaf))) == GH_UNSURE_NOW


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


def test_share_kit_checks_the_text_and_the_name_it_is_given(github, home):
    """A direct caller cannot publish an unchecked Kit: gh never runs."""
    secret = named(TIDY + "password: hunter2hunter2\n")
    outside = named(TIDY + "See ../../x for more.\n")
    for text, name, words in (
        ("{}", "", None),
        ("not json", "", None),
        (secret, "Code review", "One item cannot be sent. Take it out."),
        (outside, "Code review", "One item cannot be sent. Take it out."),
        (KIT, "Front end", kit_link.NAME_REFUSED),
        (KIT, "", kit_link.NAME_REFUSED),
        (PLAIN, "A\n", kit_link.NAME_REFUSED),
        (PLAIN, TOKEN, kit_link.NAME_REFUSED),
    ):
        got = refusal(lambda: share(github, home, text, name))  # noqa: B023
        assert got.state == "blocked" and got.words == (words or got.words), (text, name)
        assert got.words
    assert github.runs == []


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


# --- Who is signed in, what a gist is, and what may leave ---------------------------------------
# The first tests hand a script's exact answer to `who` and `facts`; the last ones use FakeGitHub.

OWNER = 1001
NEW, OLD = "c" * 40, "b" * 40
FACTS_FILTER = (
    "{id, owner: .owner.id, login: .owner.login, public, description, updated: .updated_at, "
    'cut: .truncated, files: (.files | length), kit: (.files | has("kitden-kit.json")), '
    'size: .files["kitden-kit.json"].size, versions: [.history[:2][].version]} | tojson'
)
GOOD_FACTS = {
    "id": ID,
    "owner": OWNER,
    "login": USER,
    "public": False,
    "description": "Kitden Kit: Code review",
    "updated": "2026-12-25T10:00:00Z",
    "cut": False,
    "files": 1,
    "kit": True,
    "size": 900,
    "versions": [NEW, OLD],
}
FOUND = kit_link.Facts(**{**GOOD_FACTS, "versions": (NEW, OLD)})  # type: ignore[arg-type]
TOKEN = "sk-" + "a" * 20


def answering(folder: Path, answer: object) -> str:
    """A `gh` that prints `answer` to each `api` command: text as it is, anything else as JSON."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "answer").write_text(answer if isinstance(answer, str) else json.dumps(answer))
    return str(fake_gh(folder, "exit 9", 'cat "$d/answer"', 'cat "$d/answer"'))


def refusal(run) -> kit_link.Refused:
    """What `run` refuses with. No earlier error rides along: it could hold gh's words."""
    with pytest.raises(kit_link.Refused) as caught:
        run()
    assert caught.value.__context__ is None and caught.value.__cause__ is None
    return caught.value


def said(refused: kit_link.Refused) -> str:
    """Everything a refusal holds, as text."""
    return repr((refused.args, vars(refused)))


def test_who_and_facts_run_with_exact_arguments(tmp_path, home, monkeypatch):
    for key in kit_link.DROPPED:
        monkeypatch.setenv(key, "parent-value")
    monkeypatch.setenv("GH_HOST", "example.com")
    where = tmp_path / "who"
    assert kit_link.who(answering(where, [OWNER, USER]), home) == kit_link.Account(OWNER, USER)
    assert args(where / "who-args") == ["api", "user", "--jq", "[.id, .login] | tojson"]
    there = tmp_path / "facts"
    assert kit_link.facts(answering(there, GOOD_FACTS), ID, home) == FOUND
    assert args(there / "api-args") == ["api", f"gists/{ID}", "--jq", FACTS_FILTER]
    for folder, file in ((where, "who-env"), (there, "api-env")):
        env = env_of(folder / file)
        assert env["GH_HOST"] == "github.com" and env["HOME"] == str(home)
        assert not set(kit_link.DROPPED) & set(env)
        assert not (folder / "args").exists()  # nothing was made
    # An id of another shape is never put into a command.
    for bad in (ID[:-1], ID.upper(), f"{ID}/star", f"{ID}\n", ""):
        with pytest.raises(ValueError):
            kit_link.facts_command(bad)


REFRESH = "gh auth refresh -h github.com -s gist"
NEEDS_SCOPE = f"gh: Not Found (HTTP 404)\nThis needs the gist scope. Run: {REFRESH}"


@pytest.mark.parametrize("unsure", [None, "Not sure."])
def test_each_failure_has_its_state(unsure):
    ran = kit_link._Ran
    ended = ("unsure", unsure, None) if unsure else ("no_answer", kit_link.GH_NO_ANSWER, None)
    signed_out = ("sign_in", GH_SIGNED_OUT, "gh auth login")
    limit = ("limit", "GitHub refused this. Try again later.", None)
    gone_ = ("unavailable", "Kitden cannot update this gist.", None)
    cases = [
        (ran(4), signed_out),
        (ran(1, err=b"gh: Bad credentials (HTTP 401)"), signed_out),
        (ran(1, err=NEEDS_SCOPE.encode()), ("sign_in", GH_NO_GIST, REFRESH)),
        (ran(1, err=NEEDS_SCOPE.replace("404", "403").encode()), ("sign_in", GH_NO_GIST, REFRESH)),
        (ran(1, err=b"gh: Forbidden (HTTP 403)"), limit),
        (ran(1, err=b"gh: Too many requests (HTTP 429)"), limit),
        (ran(1, err=b"gh: Not Found (HTTP 404)"), gone_),
        (ran(1, err=b"gh: Bad gateway (HTTP 502)"), ended),
        (ran(2), ended),
        # Not ended, or not whole: whatever gh said before.
        (ran(None, err=b"gh: Not Found (HTTP 404)"), ended),
        (ran(-9, err=b"gh: Bad credentials (HTTP 401)"), ended),
        (ran(0, cut=True), ended),
        (ran(1, err=b"gh: Not Found (HTTP 404)", cut=True), ended),
        (ran(4, fed=False), ended),
        (ran(0, fed=False), ended),
    ]
    for given, wanted in cases:
        got = kit_link.failure(given, unsure)
        assert got is not None and (got.state, got.words, got.help) == wanted, given
        assert (got.now, got.row, got.reason, got.link) == (None, None, None, None)
    assert kit_link.failure(ran(0, b"{}", b"HTTP 404"), unsure) is None
    assert kit_link.GH_NO_ANSWER == "GitHub did not answer."


def test_a_cut_output_says_so(tmp_path, home):
    def run(name: str, api: str) -> kit_link._Ran:
        script = fake_gh(tmp_path / name, "exit 9", who=api)
        return kit_link._run(str(script), kit_link.who_command(), b"", home, 10)

    long = run("long", "head -c 70000 /dev/zero | tr '\\0' x")
    assert (long.code, long.out, long.cut) == (0, b"", True)
    silent = run("silent", "exit 0")
    assert (silent.code, silent.out, silent.cut) == (0, b"", False)


def test_an_odd_answer_is_a_failed_read(tmp_path, home):
    def asked(run) -> tuple[str, str]:
        got = refusal(run)
        return got.state, got.words

    no_answer = ("no_answer", "GitHub did not answer.")
    odd_facts = [
        "",
        "not json",
        "[" * 100_000,
        "[]",
        "null",
        json.dumps(GOOD_FACTS) + "\n{}",
        *({k: v for k, v in GOOD_FACTS.items() if k != gone_} for gone_ in GOOD_FACTS),
    ]
    odd_facts += [
        {**GOOD_FACTS, key: value}
        for key, value in (
            ("id", ID[:-1]),
            ("id", 7),
            ("owner", str(OWNER)),
            ("owner", True),
            ("owner", 0),
            ("owner", None),
            ("login", "-someone"),
            ("login", "u" * 40),
            ("login", "a/b"),
            ("public", None),
            ("description", 7),
            ("updated", "yesterday"),
            ("updated", None),
            ("cut", None),
            ("cut", "false"),
            ("cut", 0),
            ("files", "1"),
            ("files", True),
            ("kit", 1),
            ("size", "900"),
            ("size", True),
            ("versions", []),
            ("versions", None),
            ("versions", [NEW[:-1]]),
            ("versions", [NEW, OLD[:-1]]),
            ("versions", [NEW, OLD, OLD]),
            ("versions", NEW),
        )
    ]
    # The script stays the same; only its answer changes.
    where = tmp_path / "odd"
    for answer in odd_facts:
        script = answering(where, answer)
        assert asked(lambda: kit_link.facts(script, ID, home)) == no_answer, str(answer)[:200]  # noqa: B023
    for answer in ("", "x", [], [OWNER], [str(OWNER), USER], [True, USER], [0, USER],
                   [OWNER, "a/b"], [OWNER, None], [OWNER, USER, 1], {"id": OWNER}):  # fmt: skip
        script = answering(where, answer)
        assert asked(lambda: kit_link.who(script, home)) == no_answer, answer  # noqa: B023
    # Odd, but an answer: a gist with no description or no Kit file is only not Kitden's.
    script = answering(where, {**GOOD_FACTS, "description": None, "kit": False, "size": None})
    got = kit_link.facts(script, ID, home)
    assert (got.description, got.kit, got.size) == ("", False, None)
    # A gh that does not start is a read with no answer.
    broken = tmp_path / "gh"
    broken.write_text("not a program")
    assert asked(lambda: kit_link.who(str(broken), home)) == no_answer


def test_what_makes_a_gist_changeable():
    kit_link.kitden_gist(FOUND, OWNER, ID)
    kit_link.kitden_gist(replace(FOUND, size=1), OWNER, ID)
    kit_link.kitden_gist(replace(FOUND, size=kit_link.MAX_BYTES), OWNER, ID)
    differences: list[dict] = [
        {"id": ID32},
        {"owner": OWNER + 1},
        {"public": True},
        {"cut": True},
        {"files": 2},
        {"files": 0},
        {"kit": False},
        {"kit": False, "size": None},
        {"size": 0},
        {"size": kit_link.MAX_BYTES + 1},
        {"size": None},
    ]
    for difference in differences:
        got = refusal(lambda: kit_link.kitden_gist(replace(FOUND, **difference), OWNER, ID))  # noqa: B023
        assert (got.state, got.words) == (
            "not_ours",
            "Kitden cannot update this gist.",
        ), difference
    # Its description and its text: Kitden's own, and one name.
    text = named()
    assert kit_link.same_name("Kitden Kit: Code review", text) == "Code review"
    assert kit_link.same_name("Kitden Kit: Any", PLAIN) == "Any"  # a file with no name is fine
    assert kit_link.same_name("Kitden Kit", PLAIN) == ""
    for description, held in (
        ("My notes", PLAIN),
        ("Kitden Kit: Front end", text),
        ("Kitden Kit", text),
        ("Kitden Kit: Code review", "{}"),
        ("Kitden Kit: Code review", ""),
    ):
        got = refusal(lambda: kit_link.same_name(description, held))  # noqa: B023
        assert got.state == "not_ours", description


def test_descriptions_kitden_writes():
    assert kit_link.description_of("") == "Kitden Kit"
    assert kit_link.description_of("A") == "Kitden Kit: A"
    assert kit_link.name_in("Kitden Kit") == ""
    assert kit_link.name_in("Kitden Kit: A") == "A"
    assert kit_link.name_in("Kitden Kit: é") == "é"
    assert kit_link.name_in("Kitden Kit: " + "a" * 60) == "a" * 60
    for other in (
        "Kitden kit",
        "Kitden Kit ",
        "Kitden Kit:",
        "Kitden Kit: ",
        "Kitden Kit:A",
        "Kitden Kit:  A",
        "Kitden Kit: A ",
        "Kitden Kit: A\n",
        "Kitden Kit: " + "a" * 61,
        "Kitden Kit: e\u0301",
        "Kitden Kit: ...",
        f"Kitden Kit: {TOKEN}",
        "My Kitden Kit: A",
        "",
    ):
        assert kit_link.name_in(other) is None, other


def carrying(name: str = "notes", extra: str = "", **files: str) -> PackageSkill:
    """A file skill called `name`; `extra` goes into its SKILL.md."""
    md = f"---\nname: {name}\n---\nNotes.\n{extra}"
    return PackageSkill(
        name, (package_file("SKILL.md", md), *map(package_file, files, files.values()))
    )


def test_the_four_checks_name_the_row():
    fine = carrying("a-fine-one")

    def sent(*skills: PackageSkill, name: str = "", in_file: str = "") -> kit_link.Refused:
        text = export_package(PLAIN, [fine, *skills], in_file)
        return refusal(lambda: kit_link.sendable(text, name))

    at = len(parse_kit(PLAIN).items) + 2  # the references, the fine one, then this one
    got = sent(carrying(extra="ghp_" + "b" * 36))
    assert (got.state, got.words) == ("blocked", "One item cannot be sent. Take it out.")
    assert (got.row, got.reason) == (at, "May hold a secret")
    got = sent(carrying(extra="See ../../x for more."))
    assert (got.state, got.words) == ("blocked", "One item cannot be sent. Take it out.")
    assert (got.row, got.reason) == (at, "Uses files outside its folder")
    # Both reasons: the secret is said. Two such rows: the first is.
    got = sent(carrying("z-last", TOKEN), carrying(extra=f"../../x {TOKEN}"))
    assert (got.row, got.reason) == (at, "May hold a secret")
    # A reference: any of its fields. The secret is not repeated.
    commit = "a" * 40
    for reference in (
        KitSkill("tidy", "demo-owner/x", commit, f"skills/{TOKEN}"),
        KitSkill("tidy", f"demo-owner/{TOKEN}", commit, "."),
        KitPlugin("tools", f"demo-owner/{TOKEN}"),
        KitPlugin(TOKEN, "demo-owner/tools"),
        KitServer(f"org.example/{TOKEN}"),
    ):
        text = export_kit([KitSkill("fine", "demo-owner/x", commit, "."), reference])
        got = refusal(lambda: kit_link.sendable(text, ""))  # noqa: B023
        assert (got.state, got.words) == ("blocked", "One item cannot be sent. Take it out."), (
            reference
        )
        assert (got.row, got.reason) == (2, "May hold a secret")
        assert TOKEN not in said(got)
    # The strict reader comes first, in its own words.
    got = refusal(lambda: kit_link.sendable('{"version": 2}', "A"))
    with pytest.raises(KitError) as error:
        read_kit_document('{"version": 2}')
    assert (got.state, got.words, got.row) == ("blocked", str(error.value), None)
    # The name: refused by the rule, not as it would be written, or not the one in the file.
    for name, in_file in (
        ("...", ""), ("a" * 61, ""), (" A", ""), ("e\u0301", ""),
        ("A", "B"), ("", "B"),
    ):  # fmt: skip
        got = sent(name=name, in_file=in_file)
        assert (got.state, got.words) == ("blocked", "This name cannot be used."), name
        assert (got.row, got.reason) == (None, None)
    # What may go comes back checked. An empty name is fine, and so is a file with no name.
    text = export_package(PLAIN, [fine], "A")
    assert kit_link.sendable(text, "A") == read_kit_document(text)
    assert kit_link.sendable(PLAIN, "").rows() == kit_link.sendable(PLAIN, "Any").rows() == at - 2


def test_a_kit_name_that_is_a_secret_is_never_repeated():
    got = refusal(lambda: kit_link.sendable(PLAIN, TOKEN))
    assert (got.state, got.words) == ("blocked", "This name cannot be used.")
    assert TOKEN not in said(got)


def test_no_words_of_gh_come_back(tmp_path, home, monkeypatch, caplog):
    monkeypatch.setattr(kit_link, "ASK_SECONDS", 1)
    both = f'echo "{OUT_MARK}"; echo "{OUT_MARK}'
    ends = [
        f'{both}" >&2; exit 4',
        *(f'{both} (HTTP {code})" >&2; exit 1' for code in (401, 403, 404, 429, 500)),
        f'{both} needs the gist scope" >&2; exit 1',
        f'{both}" >&2; exit 2',
        f'{both}" >&2; exit 0',  # an odd answer
        f'{both}" >&2; head -c 70000 /dev/zero; exit 0',
        f'{both}" >&2; sleep 5',
    ]
    states = []
    for n, api in enumerate(ends):
        script = str(fake_gh(tmp_path / f"end-{n}", "exit 9", api, api))
        got = refusal(lambda: kit_link.facts(script, ID, home))  # noqa: B023
        assert OUT_MARK not in said(got), api
        states.append(got.state)
        ran = kit_link._run(script, kit_link.who_command(), b"", home, 1)
        write = kit_link.failure(ran, "Not sure.")
        assert write is None or OUT_MARK not in said(write), api
    assert states == [
        "sign_in", "sign_in", "limit", "unavailable", "limit", "no_answer",
        "sign_in", "no_answer", "no_answer", "no_answer", "no_answer",
    ]  # fmt: skip
    assert OUT_MARK not in caplog.text


def test_the_text_at_a_revision():
    pinned = f"https://gist.githubusercontent.com/{USER}/{ID}/raw/{REV}/kitden-kit.json"
    get, asked = table({pinned: PLAIN.encode()})
    assert kit_link.text_at(USER, ID, REV, get) == PLAIN
    assert asked == [pinned]
    cases = {
        b"x" * (kit_link.MAX_BYTES + 1): "not_ours",
        b"\xff": "not_ours",
        404: "no_answer",
        500: "no_answer",
        OSError(OUT_MARK): "no_answer",
    }
    for answer, state in cases.items():
        get, _ = table({pinned: answer})
        got = refusal(lambda: kit_link.text_at(USER, ID, REV, get))  # noqa: B023
        assert got.state == state and OUT_MARK not in said(got)


# --- The fake GitHub that the next tests stand on -----------------------------------------------


def patch_command(gist: str) -> list[str]:
    return [
        "gh", "api", "--method", "PATCH", f"gists/{gist}", "--input", "-", "--jq", kit_link.FACTS,
    ]  # fmt: skip


def test_the_fake_github_keeps_gists_as_github_does(tmp_path, home):
    github = FakeGitHub(tmp_path / "github")
    binary = github.find("gh", home)
    assert github.find("git", home) is None

    def run(command: list[str], data: bytes = b"") -> kit_link._Ran:
        return kit_link._run(binary, command, data, home, 20)

    def patch(description: str, text: str) -> kit_link._Ran:
        files = {"kitden-kit.json": {"content": text}}
        body = {"description": description, "files": files}
        return run(patch_command(gist), json.dumps(body).encode())

    me = kit_link.who(binary, home)
    made = kit_link.LINK.fullmatch(kit_link._last_line(run(gh_command("A"), PLAIN.encode()).out))
    assert made is not None and made.group(1) == me.login
    (gist,) = github.gists
    assert made.group(2) == gist
    first = kit_link.facts(binary, gist, home)
    kit_link.kitden_gist(first, me.id, gist)
    assert (first.description, first.size) == ("Kitden Kit: A", len(PLAIN.encode()))
    assert len(first.versions) == 1
    assert kit_link.text_at(me.login, gist, first.versions[0], github.get) == PLAIN
    # A change answers with the new facts; the old revision still reads.
    text = named(name="Ünique")
    answer = json.loads(patch("Kitden Kit: Ünique", text).out)
    second = kit_link.facts(binary, gist, home)
    assert answer["versions"] == list(second.versions) == [second.versions[0], *first.versions]
    assert second.size == len(text.encode()) and second.updated > first.updated
    assert kit_link.text_at(me.login, gist, second.versions[0], github.get) == text
    assert kit_link.text_at(me.login, gist, first.versions[0], github.get) == PLAIN
    # The same content with another description is a new revision too, as on GitHub.
    held = second.versions[0]
    answer = json.loads(patch("Kitden Kit: B", text).out)
    assert answer["versions"][1] == held != answer["versions"][0]
    assert answer["description"] == "Kitden Kit: B"
    assert kit_link.text_at(me.login, gist, answer["versions"][0], github.get) == text
    # Told so, the next change answers with its facts and no new revision; only that one.
    before = answer["versions"]
    github.no_new_revision()
    answer = json.loads(patch("Kitden Kit: C", PLAIN).out)
    assert (answer["versions"], answer["size"]) == (before, len(PLAIN.encode()))
    assert answer["description"] == "Kitden Kit: C"
    assert kit_link.text_at(me.login, gist, before[0], github.get) == text
    assert json.loads(patch("Kitden Kit: Ünique", text).out)["versions"][1] == before[0]
    second = kit_link.facts(binary, gist, home)
    # Another computer: a text is a new revision, also the same one; a fact alone is none.
    github.edit(gist, text=text)
    github.edit(gist, public=True)
    third = kit_link.facts(binary, gist, home)
    assert third.versions[1] == second.versions[0] and third.public
    # Another account reads a gist it knows, and cannot change or delete it.
    github.switch(2002, "other")
    assert kit_link.who(binary, home) == kit_link.Account(2002, "other")
    assert kit_link.facts(binary, gist, home) == third
    delete = ["gh", "api", "--method", "DELETE", f"gists/{gist}", "--silent"]
    for ran in (patch("Kitden Kit", PLAIN), run(delete)):
        assert (got := kit_link.failure(ran, None)) and got.state == "unavailable"
    github.switch(me.id, me.login)
    gone_ = run(delete)
    assert (gone_.code, gone_.out, github.gists) == (0, b"", {})
    assert refusal(lambda: kit_link.facts(binary, gist, home)).state == "unavailable"
    with pytest.raises(kit_link.Status):
        github.get(kit_link.raw_address(kit_link.GistLink(me.login, gist, None)))
    assert github.names[:4] == ["who", "create", "facts", "patch"]
    assert github.runs[1] == (gh_command("A")[1:], PLAIN.encode())


def test_the_fake_github_fails_waits_and_changes_when_told(tmp_path, home):
    github = FakeGitHub(tmp_path / "github")
    binary = github.find("gh", home)

    def run(command: list[str], data: bytes = b"") -> kit_link._Ran:
        return kit_link._run(binary, command, data, home, 20)

    run(gh_command(""), PLAIN.encode())
    (gist,) = github.gists
    # The next run of that command only; with `after` it acts first.
    github.fail("facts", err="gh: Not Found (HTTP 404)")
    assert refusal(lambda: kit_link.facts(binary, gist, home)).state == "unavailable"
    old = kit_link.facts(binary, gist, home)
    body = {"description": "Kitden Kit", "files": {"kitden-kit.json": {"content": named()}}}
    github.fail("patch", code=0, out="odd", after=True)
    ran = run(patch_command(gist), json.dumps(body).encode())
    assert (ran.code, ran.out) == (0, b"odd")
    new = kit_link.facts(binary, gist, home)
    assert new.versions[1:] == old.versions
    # Another computer's change lands just before the command.
    github.before("facts", description="Kitden Kit: B")
    assert kit_link.facts(binary, gist, home).description == "Kitden Kit: B"
    # A held run has started, and ends when it is let go.
    github.hold("who")
    got: list = []
    asking = threading.Thread(target=lambda: got.append(kit_link.who(binary, home)))
    asking.start()
    try:
        deadline = time.monotonic() + 10
        while "who" not in github.names:
            assert time.monotonic() < deadline, "the fake gh did not start"
            time.sleep(0.02)
        assert got == []
    finally:
        github.let_go()
        asking.join(15)
    assert got == [kit_link.Account(1001, "someone")]
    # The unsigned read fails as often as told.
    github.raw_fails(1)
    assert refusal(
        lambda: kit_link.text_at("someone", gist, new.versions[0], github.get)
    ).state == "no_answer"  # fmt: skip
    assert kit_link.text_at("someone", gist, new.versions[0], github.get) == named()
    # Or only a later one. Each read is listed, also one that failed.
    github.raw_fails(1, after=1)
    assert kit_link.text_at("someone", gist, new.versions[0], github.get) == named()
    with pytest.raises(kit_link.Refused):
        kit_link.text_at("someone", gist, new.versions[0], github.get)
    pinned = kit_link.GistLink("someone", gist, new.versions[0])
    assert github.raw_reads == [kit_link.raw_address(pinned)] * 4
    # A command Kitden does not run is a crash, not a guess.
    assert run(["gh", "api", "gists"]).code == 70
    assert github.names[-1] == "unknown"
    (crash,) = FakeGitHub.crashes()
    assert "not a command of Kitden: ['api', 'gists']" in crash
    # Only a command that names a gist can have a change just before it.
    for name in ("who", "create", "pathc"):
        with pytest.raises(ValueError):
            github.before(name, public=True)


def test_a_crash_of_the_fake_github_is_not_a_failure_of_gh(tmp_path, home):
    """conftest's guard fails a test in which the script crashed; this one crashes it on purpose
    and takes the crash away."""
    github = FakeGitHub(tmp_path / "github")
    binary = github.find("gh", home)
    kit_link._run(binary, gh_command(""), PLAIN.encode(), home, 20)
    (gist,) = github.gists
    github.before("facts", descripton="a mistyped fact")
    ran = kit_link._run(binary, kit_link.facts_command(gist), b"", home, 20)
    assert (ran.code, ran.out) == (70, b"")
    (crash,) = FakeGitHub.crashes()
    assert "no such fact" in crash and "descripton" in crash


def test_the_guard_fails_a_test_in_which_the_fake_github_crashed(tmp_path, home):
    # What the fixture runs around every test.
    steps = guarded_fake_github()
    next(steps)
    binary = FakeGitHub(tmp_path / "github").find("gh", home)
    kit_link._run(binary, ["gh", "api", "gists"], b"", home, 20)
    with pytest.raises(pytest.fail.Exception, match="the fake gh crashed"):
        next(steps)


# --- Opening and updating a shared Kit ----------------------------------------------------------

NO_CHANGES = " No changes made."
KIT = named()  # "Code review"
NEW_KIT = named(TIDY + "Then test it.\n")


@pytest.fixture
def github(tmp_path) -> FakeGitHub:
    return FakeGitHub(tmp_path / "github")


def shared(github: FakeGitHub, home: Path, text: str = KIT, name: str = "Code review"):
    """A gist as Share link makes it, and what the page then holds. It counts as no run."""
    binary = github.find("gh", home)
    made = kit_link._run(binary, gh_command(name), text.encode(), home, 20)
    gist = kit_link._last_line(made.out).rsplit("/", 1)[1]
    github.forget_runs()
    held = github.gists[gist]
    return kit_link.Held(held["owner"], gist, held["versions"][0], held["description"])


def update(github: FakeGitHub, home: Path, held, text: str = NEW_KIT, name: str = "Code review"):
    return kit_link.update_kit(held, text, name, home, github.find, github.get)


def delete(github: FakeGitHub, home: Path, held) -> None:
    return kit_link.delete_kit(held, home, github.find, github.get)


def patched(monkeypatch, after, method: str = "PATCH") -> None:
    """Run `after` on what each PATCH (or `method`) came to, once it has really run."""
    real = kit_link._run

    def run(binary, command, data, home, seconds):
        ran = real(binary, command, data, home, seconds)
        if method in command:
            after(ran)
        return ran

    monkeypatch.setattr(kit_link, "_run", run)


def test_an_update_changes_the_same_gist(github, home):
    held = shared(github, home)
    saved = update(github, home, held, named(name="Ünique"), " U\u0308nique ")
    assert github.names == ["who", "facts", "patch"]
    command, data = github.runs[2]
    assert command == [
        "api", "--method", "PATCH", f"gists/{held.id}", "--input", "-", "--jq", FACTS_FILTER,
    ]  # fmt: skip
    # Exactly this, and nothing else of the gist: the fake takes more without a word.
    assert json.loads(data) == {
        "description": "Kitden Kit: Ünique",
        "files": {"kitden-kit.json": {"content": named(name="Ünique")}},
    }
    (gist,) = github.gists.values()
    new, old = gist["versions"]
    assert old == held.revision and gist["texts"][new] == named(name="Ünique")
    assert saved == kit_link.Saved(
        id=held.id,
        link=f"https://gist.github.com/someone/{held.id}",
        account=1001,
        name="Ünique",
        description="Kitden Kit: Ünique",
        updated=gist["updated"],
        revision=new,
    )
    # The old text before the write, the new one after it, each at its own revision.
    assert github.raw_reads == [
        f"https://gist.githubusercontent.com/someone/{held.id}/raw/{at}/kitden-kit.json"
        for at in (old, new)
    ]


def _switched(github, held):
    github.switch(2002, "other")


def _fact(**facts):
    return lambda github, held: github.edit(held.id, **facts)


def _old_text(text: str):
    return lambda github, held: github.rewrite(held.id, held.revision, text)


@pytest.mark.parametrize(
    ("differ", "state", "words"),
    [
        (_switched, "account", kit_link.ACCOUNT_CHANGED),
        (_fact(owner=2002), "not_ours", kit_link.NOT_OURS),
        (_fact(public=True), "not_ours", kit_link.NOT_OURS),
        (_fact(files=2), "not_ours", kit_link.NOT_OURS),
        (_fact(kit=False, size=None), "not_ours", kit_link.NOT_OURS),
        (_fact(cut=True), "not_ours", kit_link.NOT_OURS),
        (_fact(size=0), "not_ours", kit_link.NOT_OURS),
        (_fact(size=kit_link.MAX_BYTES + 1), "not_ours", kit_link.NOT_OURS),
        (_fact(size=None), "not_ours", kit_link.NOT_OURS),
        (_fact(description="My notes"), "changed", "Changed on GitHub. Not updated."),
        (_fact(text=KIT), "changed", "Changed on GitHub. Not updated."),
        (_old_text("{}"), "not_ours", kit_link.NOT_OURS),
        (_old_text(named(name="Other")), "not_ours", kit_link.NOT_OURS),
        (lambda github, held: github.raw_fails(1), "no_answer", kit_link.GH_NO_ANSWER + NO_CHANGES),
    ],
    ids=[
        "another account", "another owner", "public", "a second file", "another file name",
        "a cut list", "size 0", "size over 2 MiB", "no size", "another description",
        "another revision", "an old text that is no Kit", "an old text with another name",
        "an old revision that cannot be read",
    ],
)  # fmt: skip
@pytest.mark.parametrize("write", [update, delete])
def test_each_difference_stops_the_write(github, home, write, differ, state, words):
    held = shared(github, home)
    differ(github, held)
    before = github.gists
    got = refusal(lambda: write(github, home, held))
    assert (got.state, got.words) == (state, words)
    assert not {"patch", "delete"} & set(github.names) and github.gists == before


def test_a_failure_before_the_write_or_a_refused_write_changed_nothing(github, home, tmp_path):
    held = shared(github, home)
    before = github.gists
    cases = (
        ("who", {"code": 4}, ("sign_in", GH_SIGNED_OUT, "gh auth login")),
        ("facts", {"err": "gh: Not Found (HTTP 404)"},
         ("unavailable", kit_link.NOT_OURS, None)),
        ("facts", {"err": "gh: Bad gateway (HTTP 502)"},
         ("no_answer", kit_link.GH_NO_ANSWER, None)),
        ("patch", {"code": 4}, ("sign_in", GH_SIGNED_OUT, "gh auth login")),
        ("patch", {"err": NEEDS_SCOPE}, ("sign_in", GH_NO_GIST, REFRESH)),
        ("patch", {"err": "gh: Forbidden (HTTP 403)"}, ("limit", kit_link.GH_LIMIT, None)),
    )  # fmt: skip
    for name, ends, (state, words, help) in cases:
        github.fail(name, **ends)
        got = refusal(lambda: update(github, home, held))
        words += NO_CHANGES if state == "no_answer" else ""
        assert (got.state, got.words, got.help) == (state, words, help), (name, ends)
    # A 404 of the write itself does not say what is there.
    github.fail("patch", err="gh: Not Found (HTTP 404)")
    got = refusal(lambda: update(github, home, held))
    assert (got.state, got.words) == ("unavailable", kit_link.NOT_OURS)
    assert github.gists == before
    # No gh, or one that does not start.
    got = refusal(lambda: kit_link.update_kit(held, NEW_KIT, "", home, lambda *_: None, github.get))
    assert got.state == "blocked"  # the text comes first
    got = refusal(
        lambda: kit_link.update_kit(held, NEW_KIT, "Code review", home, lambda *_: None, github.get)
    )
    assert (got.state, got.words) == ("missing", GH_MISSING)
    assert got.help == "https://cli.github.com"
    broken = tmp_path / "gh"
    broken.write_text("not a program")
    got = refusal(
        lambda: kit_link.update_kit(
            held, NEW_KIT, "Code review", home, lambda *_: str(broken), github.get
        )
    )
    assert (got.state, got.words) == ("no_answer", kit_link.GH_NO_ANSWER + NO_CHANGES)


def test_a_write_that_did_not_start_changed_nothing(github, home, monkeypatch):
    held = shared(github, home)
    real = kit_link._run

    def run(binary, command, *rest):
        if "PATCH" in command:
            raise OSError(OUT_MARK)
        return real(binary, command, *rest)

    monkeypatch.setattr(kit_link, "_run", run)
    got = refusal(lambda: update(github, home, held))
    assert (got.state, got.words) == ("no_answer", kit_link.GH_NO_ANSWER + NO_CHANGES)


def test_a_rename_elsewhere_is_a_change_not_a_foreign_gist(github, home):
    held = shared(github, home)
    github.edit(held.id, description="Kitden Kit: Front end")
    got = refusal(lambda: update(github, home, held))
    assert (got.state, got.words) == ("changed", kit_link.KIT_CHANGED_THERE)


def test_another_account_stops_before_the_old_text_is_read(github, home):
    held = shared(github, home)
    github.switch(2002, "other")
    got = refusal(lambda: update(github, home, held))
    assert (got.state, got.now) == ("account", 2002)
    assert (github.names, github.raw_reads) == (["who"], [])


def _lost(github) -> None:
    github.fail("patch", err="gh: Bad gateway (HTTP 502)", after=True)


def test_what_is_there_already_is_not_written_again(github, home):
    held = shared(github, home)
    _lost(github)
    assert refusal(lambda: update(github, home, held, name="Code review")).state == "unsure"
    gist = github.gists[held.id]
    # The same draft with the revision held before: it is there.
    saved = update(github, home, held)
    assert (saved.revision, saved.updated) == (gist["versions"][0], gist["updated"])
    assert saved.description == "Kitden Kit: Code review"
    assert github.names.count("patch") == 1 and github.gists[held.id] == gist


@pytest.mark.parametrize("fact", [{"public": True}, {"owner": 2002}], ids=["public", "foreign"])
def test_a_gist_that_is_not_kitdens_is_refused_also_with_the_same_text(github, home, fact):
    held = shared(github, home)
    github.edit(held.id, text=NEW_KIT, description="Kitden Kit: Code review", **fact)
    got = refusal(lambda: update(github, home, held))
    assert (got.state, got.words) == ("not_ours", kit_link.NOT_OURS)
    assert "patch" not in github.names


def test_an_update_that_was_not_saved_is_sent_by_the_next_press(github, home):
    held = shared(github, home)
    github.fail("patch", err="gh: Bad gateway (HTTP 502)")
    assert refusal(lambda: update(github, home, held)).state == "unsure"
    assert len(github.gists[held.id]["versions"]) == 1
    saved = update(github, home, held)
    assert github.names.count("patch") == 2
    assert github.gists[held.id]["texts"][saved.revision] == NEW_KIT


@pytest.mark.parametrize("there", ["another draft", "one letter", "another name", "not read"])
def test_a_changed_head_that_is_not_the_draft_is_never_written_over(github, home, there):
    held = shared(github, home)
    text, name = NEW_KIT, "Code review"
    if there == "another draft":  # the first update was saved, and its answer lost
        _lost(github)
        refusal(lambda: update(github, home, held))
        text = named(TIDY + "Then more.\n")
    elif there == "one letter":  # as many bytes
        github.edit(held.id, text=NEW_KIT.replace("Then test it.", "Then TEST it."))
    elif there == "another name":
        text, name = PLAIN, "Other"
        github.edit(held.id, text=PLAIN)
    else:
        github.edit(held.id, text=NEW_KIT)
        github.raw_fails(1)
    before = github.gists
    github.forget_runs()
    got = refusal(lambda: update(github, home, held, text, name))
    if there == "not read":
        assert (got.state, got.words) == ("no_answer", kit_link.GH_NO_ANSWER + NO_CHANGES)
    else:
        assert (got.state, got.words) == ("changed", "Changed on GitHub. Not updated.")
    assert github.names == ["who", "facts"] and github.gists == before


def test_a_bad_text_runs_no_gh(github, home):
    held = shared(github, home)
    secret = export_package(None, [carrying(extra=TOKEN)])
    outside = export_package(None, [carrying(extra="See ../../x for more.")])
    for text, name, words, row in (
        ("{}", "", None, None),
        (KIT, "Other", "This name cannot be used.", None),
        (PLAIN, "a" * 61, "This name cannot be used.", None),
        (PLAIN, "A\n", "This name cannot be used.", None),  # refused, not cleaned
        (PLAIN, "  ", "This name cannot be used.", None),
        (secret, "", "One item cannot be sent. Take it out.", 1),
        (outside, "", "One item cannot be sent. Take it out.", 1),
    ):
        got = refusal(lambda: update(github, home, held, text, name))  # noqa: B023
        assert (got.state, got.row) == ("blocked", row), (text[:40], name)
        assert words is None or got.words == words
    assert (github.runs, github.raw_reads) == ([], [])


def test_a_change_just_before_the_write_is_seen(github, home):
    held = shared(github, home)
    github.before("patch", text=named("---\nname: tidy\n---\nTheirs.\n"))
    got = refusal(lambda: update(github, home, held))
    assert (got.state, got.words) == ("race", "Changed on GitHub.")
    assert github.names == ["who", "facts", "patch"]


UNSURE = ("unsure", "Could not tell whether the update was saved.")


def test_other_bytes_of_the_same_length_are_not_a_success(github, home):
    held = shared(github, home)
    other = NEW_KIT.replace("Then test it.", "Then TEST it.")
    assert len(other.encode()) == len(NEW_KIT.encode()) and other != NEW_KIT
    reads = iter((KIT.encode(), other.encode()))
    got = refusal(
        lambda: kit_link.update_kit(
            held, NEW_KIT, "Code review", home, github.find, lambda _: next(reads)
        )
    )
    assert (got.state, got.words) == UNSURE


def test_a_name_only_update(github, home):
    held = shared(github, home, PLAIN, "A")
    saved = update(github, home, held, PLAIN, "B")
    assert (saved.name, saved.description) == ("B", "Kitden Kit: B")
    assert saved.revision != held.revision
    # And when GitHub makes no new revision of it.
    held = replace(held, revision=saved.revision, description=saved.description)
    github.no_new_revision()
    again = update(github, home, held, PLAIN, "")
    assert (again.name, again.description, again.revision) == ("", "Kitden Kit", saved.revision)
    sent = [json.loads(data) for name, (_, data) in zip(github.names, github.runs, strict=True)
            if name == "patch"]  # fmt: skip
    assert [s["files"]["kitden-kit.json"]["content"] for s in sent] == [PLAIN, PLAIN]


def test_a_new_text_with_no_new_revision_is_unsure(github, home):
    held = shared(github, home)
    github.no_new_revision()
    got = refusal(lambda: update(github, home, held))
    assert (got.state, got.words) == UNSURE


@pytest.mark.parametrize("ends", ["time", "cut", "code", "input", "odd", "empty"])
def test_a_write_that_did_not_end_is_never_called_no_change(github, home, monkeypatch, ends):
    held = shared(github, home)
    if ends == "time":  # the write was done, and gh did not end
        monkeypatch.setattr(kit_link, "GH_SECONDS", 1)
        github.hold("patch")
        github.fail("patch", after=True)
        real = subprocess.Popen.wait

        def wait(process, timeout=None):  # the limit counts from the write, on any machine
            slow = time.monotonic() + 60
            while "PATCH" in process.args and len(github.gists[held.id]["versions"]) < 2:
                assert time.monotonic() < slow, "nothing was written"
                time.sleep(0.05)
            return real(process, timeout)

        monkeypatch.setattr(subprocess.Popen, "wait", wait)
    elif ends == "cut":
        github.fail("patch", code=0, out="x" * 70_000, after=True)
    elif ends == "code":
        github.fail("patch", err="gh: Bad gateway (HTTP 502)", after=True)
    elif ends == "input":
        patched(monkeypatch, lambda ran: setattr(ran, "fed", False))
    else:
        github.fail("patch", code=0, out="odd" if ends == "odd" else "", after=True)
    got = refusal(lambda: update(github, home, held))
    assert (got.state, got.words) == UNSURE
    assert len(github.gists[held.id]["versions"]) == 2  # it was written all the same
    assert github.names.count("patch") == 1  # and never again


@pytest.mark.parametrize(
    "answer",
    [
        {"id": ID32}, {"owner": 2002}, {"public": True}, {"cut": True}, {"files": 2},
        {"kit": False}, {"description": "Kitden Kit: B"}, {"size": 7}, {"size": None},
        {"versions": []},
    ],
    ids=str,
)  # fmt: skip
def test_each_odd_fact_after_the_write_is_unsure(github, home, monkeypatch, answer):
    held = shared(github, home)

    def change(ran) -> None:
        ran.out = json.dumps({**json.loads(ran.out), **answer}).encode()

    patched(monkeypatch, change)
    got = refusal(lambda: update(github, home, held))
    assert (got.state, got.words) == UNSURE


def test_a_new_revision_that_cannot_be_read_is_unsure_and_read_once(github, home):
    held = shared(github, home)
    github.raw_fails(1, after=1)
    got = refusal(lambda: update(github, home, held))
    assert (got.state, got.words) == UNSURE
    new, old = github.gists[held.id]["versions"]
    assert [address.split("/")[-2] for address in github.raw_reads] == [old, new]


def test_a_delete_removes_the_checked_gist(github, home):
    other, held = shared(github, home), shared(github, home)
    delete(github, home, held)
    assert github.runs == [
        (kit_link.who_command()[1:], b""),
        (kit_link.facts_command(held.id)[1:], b""),
        (["api", "--method", "DELETE", f"gists/{held.id}", "--silent"], b""),
    ]
    assert [address.split("/")[-2] for address in github.raw_reads] == [held.revision]
    assert list(github.gists) == [other.id]


@pytest.mark.parametrize("ends", ["time", "cut", "code"])
def test_a_delete_that_did_not_end_is_not_certain(github, home, monkeypatch, ends):
    held = shared(github, home)
    if ends == "time":
        patched(monkeypatch, lambda ran: setattr(ran, "code", None), "DELETE")
    elif ends == "cut":
        github.fail("delete", code=0, out="x" * 70_000, after=True)
    else:
        github.fail("delete", code=2, after=True)
    got = refusal(lambda: delete(github, home, held))
    assert (got.state, got.words) == ("unsure", "Could not tell whether the Kit was deleted.")
    assert github.names == ["who", "facts", "delete"]  # and never again


@pytest.mark.parametrize("run", ["facts", "delete"])
def test_a_404_is_not_deleted(github, home, run):
    held = shared(github, home)
    github.fail(run, err="gh: Not Found (HTTP 404)")
    got = refusal(lambda: delete(github, home, held))
    assert (got.state, got.words) == ("unavailable", kit_link.NOT_OURS)
    assert github.names[-1] == run


def test_a_pasted_link_being_read_does_not_break_the_rule(github, home, monkeypatch):
    held = shared(github, home)
    assert kit_link._one.acquire(blocking=False)
    try:
        got = refusal(lambda: update(github, home, held))
        assert (got.state, got.words) == ("no_answer", kit_link.GH_NO_ANSWER + NO_CHANGES)
        assert github.names == ["who", "facts"]
    finally:
        kit_link._one.release()
    # The pasted link comes while the write runs.
    patched(monkeypatch, lambda ran: kit_link._one.acquire(blocking=False))
    try:
        got = refusal(lambda: update(github, home, held))
        assert (got.state, got.words) == UNSURE
        assert len(github.gists[held.id]["versions"]) == 2
    finally:
        kit_link._one.release()


def test_opening_checks_the_gist_and_reads_that_revision(github, home):
    held = shared(github, home)

    def opening(account: int | None = 1001):
        return kit_link.open_kit(held.id, account, home, github.find, github.get)

    for account in (1001, None):
        saved, text = opening(account)
        assert text == KIT
        assert saved == kit_link.Saved(
            held.id, f"https://gist.github.com/someone/{held.id}", 1001, "Code review",
            held.description, github.gists[held.id]["updated"], held.revision,
        )  # fmt: skip
    assert github.names == ["who", "facts"] * 2
    pinned = f"/someone/{held.id}/raw/{held.revision}/kitden-kit.json"
    assert github.raw_reads == [f"https://gist.githubusercontent.com{pinned}"] * 2
    # Another account than the page expects: nothing more is asked.
    got = refusal(lambda: opening(2002))
    assert (got.state, got.words, got.now) == ("account", kit_link.ACCOUNT_CHANGED, 1001)
    assert github.names[4:] == ["who"]
    # The newest revision is the one that is read.
    github.edit(held.id, text=NEW_KIT)
    saved, text = opening()
    assert text == NEW_KIT and saved.revision == github.gists[held.id]["versions"][0]
    github.raw_fails(1)
    got = refusal(opening)
    assert (got.state, got.words) == ("no_answer", "GitHub did not answer.")
    # Not one Kitden may change: another name in the file, or public.
    for facts in ({"description": "Kitden Kit: Other"}, {"public": True}):
        github.edit(held.id, **facts)
        got = refusal(opening)
        assert (got.state, got.words) == ("not_ours", kit_link.NOT_OURS)


# --- The list of the Kits you shared --------------------------------------------------------------

LIST_FILTER = (
    'if type == "array" and all(.[]; type == "object" and (.files | type) == "object") then '
    'length, (.[] | select(.files | has("kitden-kit.json")) | {id, owner: .owner.id, '
    'login: .owner.login, public, description: (.description // "")[:73], '
    "updated: .updated_at, files: (.files | length)} | tojson) "
    'else error("not a list of gists") end'
)
ROW = {
    "id": ID,
    "owner": OWNER,
    "login": USER,
    "public": False,
    "description": "Kitden Kit: Code review",
    "updated": "2026-12-25T10:00:00Z",
    "files": 1,
}
KIT_ROW = kit_link.Listed(
    ID, f"https://gist.github.com/{USER}/{ID}", "Code review", "2026-12-25T10:00:00Z", True
)
PRIVATE = f"X-Made-Up: {OUT_MARK}\r\n"
HEAD = f"HTTP/2.0 200 OK\n{PRIVATE}X-Oauth-Scopes: gist, repo\r\n\r\n"


def listing(folder: Path, answer: str, who: str = ME):
    """`find` for a `gh` that prints `answer`, byte for byte, to the list command."""
    folder.mkdir(parents=True)
    (folder / "answer").write_bytes(answer.encode())
    return found(fake_gh(folder, "exit 9", 'cat "$d/answer"', who))


def page_of(*rows: object, head: str = HEAD, count: int | None = None) -> str:
    lines = [row if isinstance(row, str) else json.dumps(row, ensure_ascii=False) for row in rows]
    return head + "\n".join([str(len(rows) if count is None else count), *lines]) + "\n"


def test_the_list_runs_who_and_one_command(tmp_path, home):
    where = tmp_path / "list"
    got = kit_link.my_kits(1, None, home, listing(where, page_of(ROW)))
    assert got == kit_link.MyKits(OWNER, (KIT_ROW,), more=False, unread=0)  # no header in it
    assert args(where / "who-args") == ["api", "user", "--jq", "[.id, .login] | tojson"]
    assert args(where / "api-args") == [
        "api",
        "-i",
        "gists?per_page=100&page=1",
        "--jq",
        LIST_FILTER,
    ]


def test_what_a_row_is(tmp_path, home):
    long = "Kitden Kit: " + "a" * 61
    cases = [
        ({}, ("Code review", True)),
        ({"description": "Kitden Kit"}, ("", True)),
        ({"public": True}, ("Code review", False)),
        ({"files": 2}, ("Code review", False)),
        ({"owner": 2002}, ("Code review", False)),
        ({"description": long}, (long, False)),
        ({"description": "<b>My\u2028notes</b>"}, ("<b>My\u2028notes</b>", False)),  # one line
    ]
    rows = [{**ROW, **more} for more, _ in cases]
    got = kit_link.my_kits(1, None, home, listing(tmp_path / "rows", page_of(*rows)))
    assert [(kit.name, kit.ours) for kit in got.kits] == [wanted for _, wanted in cases]
    # An odd row is counted, and the good ones stay.
    odd = [
        {**ROW, "id": "../user"},
        {**ROW, "owner": "1"},
        {**ROW, "login": "a/b"},
        {**ROW, "public": None},
        {**ROW, "description": "a" * 74},
        {**ROW, "updated": "today"},
        {**ROW, "files": 0},
        {**ROW, "more": 1},
        [1],
        "not json",
    ]
    got = kit_link.my_kits(1, None, home, listing(tmp_path / "odd", page_of(ROW, *odd)))
    assert (got.kits, got.unread) == ((KIT_ROW,), len(odd))


def test_a_full_page_has_more_and_one_past_the_end_is_empty(tmp_path, home):
    for count, more in ((0, False), (99, False), (100, True)):
        got = kit_link.my_kits(2, OWNER, home, listing(tmp_path / str(count), page_of(count=count)))
        assert got == kit_link.MyKits(OWNER, (), more=more, unread=0)


@pytest.mark.parametrize(
    "status", ["HTTP/2.0 200 OK", "HTTP/1.1 200 OK", "HTTP/2 200", "HTTP/2 200 "]
)
def test_the_status_line_of_a_good_list(tmp_path, home, status):
    find = listing(tmp_path / "status", page_of(ROW, head=f"{status}\n\r\n"))
    assert kit_link.my_kits(1, None, home, find).kits == (KIT_ROW,)


@pytest.mark.parametrize(
    ("head", "taken"),
    [
        ("X-Oauth-Scopes: gist, repo\r\n", True),
        ("x-oauth-scopes: repo,gist\r\n", True),
        ("Date: x\r\n", True),  # a token of another kind
        ("X-Oauth-Scopes: repo, read:org\r\n", False),
        ("X-Oauth-Scopes: \r\n", False),
        ("X-Oauth-Scopes: gists\r\n", False),
        ("X-Oauth-Scopes: repo\r\nX-Accepted-Oauth-Scopes: gist\r\n", False),
    ],
)
def test_the_scope_header_decides_only_when_it_is_there(tmp_path, home, head, taken):
    find = listing(tmp_path / "scope", page_of(head=f"HTTP/2.0 200 OK\n{PRIVATE}{head}\r\n"))
    if taken:
        assert kit_link.my_kits(1, None, home, find).kits == ()
        return
    got = refusal(lambda: kit_link.my_kits(1, None, home, find))
    assert (got.state, got.words, got.help) == ("sign_in", GH_NO_GIST, REFRESH)
    assert not [words for words in ("read:org", "repo", OUT_MARK) if words in said(got)]


def test_a_list_that_failed_is_never_an_empty_one(tmp_path, home, caplog):
    none = ("no_answer", "GitHub did not answer.")
    ends = [
        ("exit 4", ("sign_in", GH_SIGNED_OUT)),
        (f'echo "{OUT_MARK} (HTTP 401)" >&2; exit 1', ("sign_in", GH_SIGNED_OUT)),
        ("echo 'This needs the gist scope. (HTTP 404)' >&2; exit 1", ("sign_in", GH_NO_GIST)),
        (f'echo "{OUT_MARK} (HTTP 403)" >&2; exit 1', ("limit", kit_link.GH_LIMIT)),
        (f'echo "{OUT_MARK} (HTTP 404)" >&2; exit 1', none),
        (f'echo "{OUT_MARK}" >&2; exit 1', none),
        ("printf 'HTTP/2.0 200 OK\\n\\r\\n0\\n'; head -c 70000 /dev/zero | tr '\\0' x", none),
        (f"echo {OUT_MARK}", none),
        ("printf '0\\n'", none),  # no headers
        ("printf 'HTTP/2.0 200 OK\\n\\r\\n'", none),  # no number
        ("printf 'HTTP/2.0 200 OK\\n\\r\\n101\\n'", none),
        ("printf 'HTTP/2.0 304 Not Modified\\n\\r\\n0\\n'", none),
        (f"printf 'HTTP/2.0 200 OK\\n{OUT_MARK}\\r\\n\\r\\n0\\n'", none),  # no colon
        # A body of {} or [{}]: the filter ends with an error, after the headers.
        ("printf 'HTTP/2.0 200 OK\\n\\r\\n'; echo 'not a list of gists' >&2; exit 1", none),
        ("printf 'HTTP/. 200 OK\\n\\r\\n0\\n'", none),
        ("printf 'HTTP/2. 200 OK\\n\\r\\n0\\n'", none),
        ("printf 'HTTP/.2 200 OK\\n\\r\\n0\\n'", none),
        ("printf 'HTTP/1.1.1 200 OK\\n\\r\\n0\\n'", none),
        ("printf 'HTTP/2.0 2000\\n\\r\\n0\\n'", none),
    ]
    for n, (api, wanted) in enumerate(ends):
        script = fake_gh(tmp_path / f"end-{n}", "exit 9", api)
        got = refusal(lambda: kit_link.my_kits(1, None, home, found(script)))  # noqa: B023
        assert (got.state, got.words) == wanted, api
        assert OUT_MARK not in said(got)
    assert OUT_MARK not in caplog.text


def test_the_list_of_another_account_is_not_read(github, home):
    got = refusal(lambda: kit_link.my_kits(2, 2002, home, github.find))
    assert (got.state, got.now, github.names) == ("account", 1001, ["who"])
    assert got.words == "Another GitHub account is signed in."


def test_the_list_shows_what_was_shared(github, home):
    held = shared(github, home)
    other = github.add(description="My notes", files=2)
    github.add(kit=False)
    github.forget_runs()
    got = kit_link.my_kits(1, None, home, github.find)
    assert [(kit.id, kit.ours) for kit in got.kits] == [(other, False), (held.id, True)]
    assert github.names == ["who", "list"]
    github.scopes(None)
    assert kit_link.my_kits(1, None, home, github.find) == got
    github.scopes("repo")
    assert refusal(lambda: kit_link.my_kits(1, None, home, github.find)).words == GH_NO_GIST
    with pytest.raises(ValueError):
        kit_link.my_kits(0, None, home, github.find)


def test_one_worker_at_a_time(github, home):
    held = shared(github, home)
    with kit_link.alone():
        for run in (
            lambda: update(github, home, held),
            lambda: delete(github, home, held),
            lambda: kit_link.open_kit(held.id, None, home, github.find, github.get),
            lambda: share(github, home, KIT, "Code review"),
            lambda: kit_link.my_kits(1, None, home, github.find),
        ):
            got = refusal(run)
            assert (got.state, got.words) == ("busy", "Kitden is busy.")
    assert github.runs == []
    # Let go, also after a refusal.
    refusal(lambda: update(github, home, held, "{}"))
    assert update(github, home, held).revision != held.revision
