"""Whether the real Claude Code lists a skill, added to a project in Kitden, once in the
project's git worktrees too. Run with: pytest -m contract

The list is the `skills` of the first message `claude -p` prints. Claude Code prints it before it
asks the model, so no account is needed, and the test stops the command there. The home is a
sandbox, and the real home folder is never touched.
"""

import contextlib
import json
import os
import re
import signal
import subprocess
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest
from starlette.testclient import TestClient

from kitden.views.inventory import build_inventory
from kitden.web.app import create_app
from tests.contract.conftest import need_command

pytestmark = pytest.mark.contract
ORIGIN = "http://127.0.0.1:47800"
POST = {"Origin": ORIGIN, "X-Tool-Request": "1"}
NEEDED = (2, 1, 349)
FIRST_MESSAGE_SECONDS = 120


def sandbox_env(home: Path) -> dict[str, str]:
    """The sandbox home and the few values a command needs; nothing else of this process."""
    kept = {
        n: os.environ[n] for n in ("PATH", "USER", "LOGNAME", "TMPDIR", "LANG") if n in os.environ
    }
    return {**kept, "HOME": str(home), "TERM": "dumb"}


def write_skill(folder: Path) -> None:
    folder.mkdir(parents=True)
    text = f"---\nname: {folder.name}\ndescription: A {folder.name} skill.\n---\nSay ok.\n"
    (folder / "SKILL.md").write_text(text)


def git(folder: Path, *args: str) -> None:
    home = next(p for p in folder.parents if p.name == "home")
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        env={**sandbox_env(home), "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"},
        cwd=folder,
        timeout=30,
        check=True,
    )


@pytest.fixture
def site(tmp_path, monkeypatch):
    """A home with one trusted repository, its worktree w1, and a skill only Codex has."""
    need_command("claude", tmp_path)
    for name in ("CLAUDE_CONFIG_DIR", "CODEX_HOME"):
        monkeypatch.delenv(name, raising=False)
    home = tmp_path.resolve() / "home"
    repo = home / "work/site"
    write_skill(repo / ".claude/skills/control")
    write_skill(home / ".agents/skills/probe")
    (home / ".claude").mkdir()
    (home / ".claude/settings.json").write_text("{}\n")
    known = {str(repo): {"hasTrustDialogAccepted": True}}
    (home / ".claude.json").write_text(json.dumps({"projects": known}, indent=2))
    (home / ".codex").mkdir()
    (home / ".codex/config.toml").write_text("")
    git(repo, "init", "-q", "-b", "main")
    git(repo, "add", ".claude/skills/control")
    git(repo, "commit", "-qm", "Add control")
    git(repo, "worktree", "add", "-q", ".claude/worktrees/w1", "-b", "w1")
    return SimpleNamespace(home=home, repo=repo, worktree=repo / ".claude/worktrees/w1")


@contextlib.contextmanager
def page_of(home: Path):
    """Kitden's page on this home."""
    app = create_app(lambda: build_inventory(home), token="tok", port=47800, home=home)
    with TestClient(app, base_url=ORIGIN, follow_redirects=False) as page:
        page.get("/?token=tok")
        yield page


def preview_and_apply(page, body: dict) -> list[str]:
    """Preview the change, apply it, and give the mechanisms of its steps."""
    preview = page.post("/api/changes/preview", json=body, headers=POST)
    assert preview.status_code == 200, preview.text
    change = preview.json()
    applied = page.post(f"/api/changes/{change['id']}/apply", headers=POST).json()
    assert applied["state"] == "verified", applied.get("error")
    return [s["mechanism"] for s in change["steps"]]


def add_probe(home: Path, repo: Path) -> None:
    """Add the skill to the project through the page, as a person does."""
    with page_of(home) as page:
        projects = page.get("/api/projects").json()
        project = next(p["id"] for p in projects if p["path"] == str(repo))
        body = {
            "action": "skill.install",
            "targets": [{"client": "claude_code"}],
            "params": {"skill": "probe@skills", "project": project},
        }
        assert "link_skill" in preview_and_apply(page, body)


def take_duplicate(home: Path, repo: Path) -> None:
    """Take Kitden's link to the project's skill away through the page, as a person does."""
    with page_of(home) as page:
        items = page.get("/api/items?client=claude_code&kind=skill").json()
        probe = next(
            i["id"] for i in items if i["name"] == "probe" and i.get("project") == str(repo)
        )
        body = {"action": "skill.unlink", "targets": [{"item": probe}], "params": {}}
        assert preview_and_apply(page, body) == ["link_skill"]


def first_message(lines) -> dict | None:
    """Claude Code's first message, which names its version and skills. Reads no further."""
    for line in lines:
        try:
            message = json.loads(line)
        except ValueError:
            continue
        if not isinstance(message, dict):
            continue
        if message.get("type") == "system" and message.get("subtype") == "init":
            return message
    return None


def end_group(process: subprocess.Popen) -> None:
    """End the command and everything it started, so nothing keeps its output open."""
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(process.pid, signal.SIGKILL)
    process.kill()


def skills_in(home: Path, folder: Path) -> tuple[str, list[str]]:
    """Claude Code's version and the skills it lists in `folder`; ("", []) when it never said.
    The command is stopped at that message, so a signed-in computer spends almost nothing."""
    options = ["--output-format", "stream-json", "--verbose", "--max-turns", "1"]
    process = subprocess.Popen(
        [need_command("claude", home), "-p", "ok", *options, "--model", "haiku"],
        env=sandbox_env(home),
        cwd=folder,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        start_new_session=True,
    )
    timer = threading.Timer(FIRST_MESSAGE_SECONDS, end_group, [process])
    timer.start()
    try:
        message = first_message(process.stdout)
    finally:
        timer.cancel()
        end_group(process)
        process.wait(timeout=10)
        if process.stdout:
            process.stdout.close()
    if message is None:
        return "", []
    return message["claude_code_version"], message["skills"]


def need_control(version: str, skills: list[str], name: str = "control") -> None:
    """Skip when the run says nothing about the added skill: an older Claude Code, or one that
    does not list a skill that is surely there."""
    if version and tuple(int(n) for n in re.findall(r"\d+", version)[:3]) < NEEDED:
        pytest.skip("needs Claude Code 2.1.349 or later")
    if not count(skills, name):
        pytest.skip(
            f"inconclusive: Claude Code {version or '(no version)'} did not list the control skill"
        )


def count(skills, name):
    return sum(s == name or s.endswith(f":{name}") for s in skills)


@pytest.mark.parametrize("where", ["worktree", "main"])
def test_an_added_skill_is_listed_once(site, where):
    add_probe(site.home, site.repo)
    version, skills = skills_in(site.home, site.worktree if where == "worktree" else site.repo)
    need_control(version, skills)
    assert count(skills, "probe") == 1, (version, skills)


def test_a_worktree_with_no_skills_of_its_own_lists_it_once(site):
    # Claude Code then reads the main folder's skills itself; the link must not make a second.
    git(site.repo, "rm", "-rq", "--cached", ".claude/skills")
    git(site.repo, "commit", "-qm", "Keep skills out of git")
    git(site.repo, "worktree", "add", "-q", ".claude/worktrees/w2", "-b", "w2")
    worktree = site.repo / ".claude/worktrees/w2"
    assert not (worktree / ".claude/skills").exists()
    add_probe(site.home, site.repo)
    version, skills = skills_in(site.home, worktree)
    need_control(version, skills)
    assert count(skills, "probe") == 1, (version, skills)


def test_what_a_worktree_lists_when_the_skill_is_in_git(site, record_property):
    # This first list is not promised: only recorded (the design's "Known limits").
    add_probe(site.home, site.repo)
    git(site.repo, "add", ".claude/skills/probe")
    git(site.repo, "commit", "-qm", "Add probe")
    git(site.worktree, "merge", "-q", "main")
    version, skills = skills_in(site.home, site.worktree)
    need_control(version, skills)
    found = [s for s in skills if count([s], "probe")]
    record_property("probe in a worktree that has it in git", f"{version}: {found}")
    print(f"Claude Code {version} lists {found}")
    # Recorded above, promised from here: with the link taken it is there once.
    take_duplicate(site.home, site.repo)
    version, skills = skills_in(site.home, site.worktree)
    need_control(version, skills)
    print(f"With the link taken it lists {[s for s in skills if count([s], 'probe')]}")
    assert count(skills, "probe") == 1, (version, skills)
