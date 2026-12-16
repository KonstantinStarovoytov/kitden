"""Share link: the person's own `gh` makes a secret gist of the exact Kit text. A fake `gh` (a
small script in tmp_path, handed in through `find`) stands in: no real `gh`, home, network or
Keychain. HOME and GH_CONFIG_DIR are in tmp_path."""

import subprocess
import time
from pathlib import Path

import pytest

from kitden import kit_link
from kitden.kit_link import (
    GH_FAILED,
    GH_MISSING,
    GH_NO_GIST,
    GH_SIGNED_OUT,
    GH_UNSURE,
    Shared,
    gh_command,
    gh_env,
    gh_revision_command,
    share_gist,
)

GIST = "https://gist.github.com/someone/0123abcd"
REVISION = "a" * 40
OUT_MARK = "zq-gh-said-this-7731"  # what gh prints never reaches an answer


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
    assert gh_revision_command("0123abcd") == [
        "gh", "api", "gists/0123abcd", "--jq", ".history[0].version",
    ]  # fmt: skip
    for key in ("GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN"):
        monkeypatch.setenv(key, "x")
    for key in ("GH_DEBUG", "DEBUG", "GH_PAGER"):
        monkeypatch.setenv(key, "1")
    monkeypatch.setenv("GH_HOST", "example.com")
    monkeypatch.setenv("KEEP_ME", "yes")
    env = gh_env(tmp_path)
    for key in ("GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN"):
        assert key not in env
    for key in ("GH_DEBUG", "DEBUG", "GH_PAGER"):
        assert key not in env
    assert env["HOME"] == str(tmp_path)
    assert env["GH_HOST"] == "github.com"
    assert env["GH_PROMPT_DISABLED"] == env["GH_NO_UPDATE_NOTIFIER"] == env["NO_COLOR"] == "1"
    assert env["KEEP_ME"] == "yes"


def test_share_gist_outcomes(tmp_path, home, monkeypatch, caplog):
    text = '{"format": "kitden-kit-with-files", "name": "Code review", "é": "ü"}\n'
    # Made: the exact bytes on standard input, the name in the description, no inherited token,
    # and the link pinned to the newest revision.
    where = tmp_path / "made"
    script = fake_gh(where, f'echo "{OUT_MARK}" >&2\necho "{GIST}"')
    got = share_gist(text, home, find=found(script), name="Code review")
    assert got == Shared(f"{GIST}/{REVISION}")
    assert args(where / "args") == [
        "gist", "create", "--desc", "Kitden Kit: Code review",
        "--filename", "kitden-kit.json", "-",
    ]  # fmt: skip
    assert (where / "stdin").read_bytes() == text.encode()
    env = dict(
        line.split("=", 1) for line in (where / "env").read_text().splitlines() if "=" in line
    )
    assert env["GH_HOST"] == "github.com" and env["HOME"] == str(home)
    assert "GH_TOKEN" not in env and "GH_DEBUG" not in env
    assert env["GH_CONFIG_DIR"] == str(tmp_path / "gh-config")
    assert args(where / "api-args") == ["api", "gists/0123abcd", "--jq", ".history[0].version"]
    # A Kit with no name: the plain description.
    where = tmp_path / "plain"
    script = fake_gh(where, f'echo "{GIST}"')
    assert share_gist("{}", home, find=found(script)) == Shared(f"{GIST}/{REVISION}")
    assert args(where / "args") == [
        "gist", "create", "--desc", "Kitden Kit", "--filename", "kitden-kit.json", "-",
    ]  # fmt: skip
    # The revision cannot be read, or reads oddly: the plain link.
    for api in ("exit 1", "echo not-a-revision", f"echo {'A' * 40}"):
        where = tmp_path / f"no-revision-{len(api)}"
        script = fake_gh(where, f'echo "{GIST}"', api)
        assert share_gist(text, home, find=found(script)) == Shared(GIST)
    # No gh.
    assert share_gist(text, home, find=lambda name, home: None) == Shared(
        None, GH_MISSING, "https://cli.github.com"
    )
    # Signed out (gh exits 4), no gist scope, or another failure.
    cases = {
        f'echo "{OUT_MARK}" >&2; exit 4': Shared(None, GH_SIGNED_OUT, "gh auth login"),
        "echo 'This command requires the gist scope.' >&2; exit 1": Shared(
            None, GH_NO_GIST, "gh auth refresh -h github.com -s gist"
        ),
        "echo 'run: gh auth refresh -h github.com -s gist' >&2; exit 1": Shared(
            None, GH_NO_GIST, "gh auth refresh -h github.com -s gist"
        ),
        f'echo "{OUT_MARK}" >&2; exit 1': Shared(None, GH_FAILED),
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
    assert share_gist(text, home, find=found(script)) == Shared(None, GH_FAILED)
    assert time.monotonic() - started < 20
    # Nothing gh said is logged.
    assert OUT_MARK not in caplog.text
    assert not [r for r in caplog.records if r.name.startswith("kitden.kit_link")]


def test_a_gh_that_does_not_finish_is_stopped_with_its_helpers(tmp_path, home, monkeypatch):
    monkeypatch.setattr(kit_link, "GH_SECONDS", 1)
    where = tmp_path / "slow"
    script = fake_gh(where, 'sleep 5 &\necho $! > "$d/child"\necho $$ > "$d/self"\nwait')
    started = time.monotonic()
    assert share_gist("{}", home, find=found(script)) == Shared(None, GH_UNSURE)
    assert time.monotonic() - started < 4.5
    pids = [int((where / name).read_text()) for name in ("self", "child")]
    deadline = time.monotonic() + 3
    while not all(gone(pid) for pid in pids):
        assert time.monotonic() < deadline, "a gh process was left behind"
        time.sleep(0.05)


def test_a_gh_that_cannot_start_made_nothing(tmp_path, home):
    broken = tmp_path / "gh"
    broken.write_text("not a program")
    broken.chmod(0o644)
    assert share_gist("{}", home, find=found(broken)) == Shared(None, GH_FAILED)


def test_the_module_writes_no_log():
    source = Path(kit_link.__file__).read_text()
    assert "logging" not in source and "print(" not in source
