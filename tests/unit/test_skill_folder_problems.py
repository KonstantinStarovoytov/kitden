"""A place where a skill may sit but that could not be read is a problem of the client, so a
Kit row never reads "Missing" while the skill is on disk. Sandbox homes only."""

import json
import os
from contextlib import contextmanager
from pathlib import Path

import pytest

from kitden.clients.base import Reader
from kitden.clients.claude_code import ClaudeCodeAdapter
from kitden.clients.claude_folder import claude_folder
from kitden.clients.codex import CodexAdapter
from kitden.clients.cursor import INSTALLED_PREFIX, CursorAdapter
from kitden.model import ItemKind, UnknownReason
from kitden.views.inventory import build_inventory
from tests.conftest import make_home, write_cursor_fixture_state, write_cursor_state

needs_limits = pytest.mark.skipif(
    hasattr(os, "geteuid") and os.geteuid() == 0, reason="root reads any folder"
)
NO_ACCESS = UnknownReason.NO_ACCESS
NOT_IN_FULL = UnknownReason.NOT_READ_IN_FULL


@contextmanager
def locked(*paths: Path):
    """The paths with no permissions while inside; put back after, so they can be removed."""
    modes = [(p, p.stat().st_mode) for p in paths]
    for p in paths:
        p.chmod(0)
    try:
        yield
    finally:
        for p, mode in reversed(modes):
            p.chmod(mode)


def write_skill(folder: Path, name: str | None = None) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "SKILL.md"
    path.write_text(f"---\nname: {name or folder.name}\ndescription: Does it.\n---\n")
    return path


@pytest.fixture
def home(tmp_path):
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    (home / ".codex").mkdir()
    (home / ".cursor").mkdir()
    project = home / "work/api"
    project.mkdir(parents=True)
    (home / ".claude.json").write_text(json.dumps({"projects": {str(project): {}}}))
    (home / ".codex/config.toml").write_text(f'[projects."{project}"]\ntrust_level = "trusted"\n')
    return home


def scan(client: str, home: Path):
    if client == "claude_code":
        adapter = ClaudeCodeAdapter(
            home,
            read_version=lambda: None,
            folder=claude_folder(home, {}),
            managed=home / "managed",
        )
    elif client == "codex":
        adapter = CodexAdapter(home, read_version=lambda: None)
    else:
        adapter = CursorAdapter(home, read_version=lambda: None)
    return adapter.scan()


def problems(client: str, home: Path) -> set[tuple[str, str]]:
    return {
        (str(Path(p.path).relative_to(home)), str(p.unknown_reason))
        for p in scan(client, home).problems
        if p.owner_client == client
    }


# The user's skills folder each client reads, under the home folder.
ROOT = {"claude_code": ".claude/skills", "codex": ".agents/skills", "cursor": ".cursor/skills"}
CLIENTS = list(ROOT)


@needs_limits
@pytest.mark.parametrize("client", CLIENTS)
def test_a_skills_folder_that_cannot_be_listed_is_a_problem(home, client):
    root = home / ROOT[client]
    write_skill(root / "inside")
    with locked(root):
        assert problems(client, home) == {(ROOT[client], "no_access")}


@needs_limits
@pytest.mark.parametrize("client", CLIENTS)
def test_a_skills_folder_inside_a_closed_folder_is_a_problem(home, client):
    root = home / ROOT[client]
    write_skill(root / "inside")
    with locked(root.parent):
        found = problems(client, home)
    assert (ROOT[client], "no_access") in found


@needs_limits
@pytest.mark.parametrize("client", CLIENTS)
def test_a_skill_folder_that_cannot_be_opened_is_a_problem(home, client):
    root = home / ROOT[client]
    write_skill(root / "fine")
    write_skill(root / "closed")
    with locked(root / "closed"):
        assert problems(client, home) == {(f"{ROOT[client]}/closed", "no_access")}


@needs_limits
@pytest.mark.parametrize("client", CLIENTS)
def test_a_skill_md_that_cannot_be_read_is_a_problem(home, client):
    root = home / ROOT[client]
    skill_md = write_skill(root / "folder", name="other-name")
    with locked(skill_md):
        assert problems(client, home) == {(f"{ROOT[client]}/folder/SKILL.md", "no_access")}


@needs_limits
@pytest.mark.parametrize("client", ["claude_code", "codex"])  # Cursor's come from its database
def test_a_projects_skill_folder_that_cannot_be_opened_is_a_problem(home, client):
    root = home / "work/api" / ROOT[client]
    write_skill(root / "closed")
    with locked(root / "closed"):
        assert problems(client, home) == {(f"work/api/{ROOT[client]}/closed", "no_access")}


@needs_limits
@pytest.mark.parametrize("client", CLIENTS)
def test_no_skill_md_a_hidden_folder_and_a_missing_root_are_no_problem(home, client):
    root = home / ROOT[client]
    (root / "empty").mkdir(parents=True)
    write_skill(root / ".trash/old")
    with locked(root / ".trash"):
        assert problems(client, home) == set()
    # No skills folder at all: no problem either.
    for folder in sorted(root.rglob("*"), reverse=True):
        folder.rmdir() if folder.is_dir() else folder.unlink()
    root.rmdir()
    assert problems(client, home) == set()


@needs_limits
def test_a_cursor_category_that_cannot_be_listed_is_a_problem(home):
    root = home / ".cursor/skills"
    write_skill(root / "team/inside")
    with locked(root / "team"):
        assert problems("cursor", home) == {(".cursor/skills/team", "no_access")}


@needs_limits
def test_cursor_records_an_unread_folder_of_another_clients_skills(home):
    write_skill(home / ".claude/skills/closed")
    with locked(home / ".claude/skills/closed"):
        assert problems("cursor", home) == {(".claude/skills/closed", "no_access")}


def test_cursor_past_its_depth_says_the_folder_was_not_read_in_full(home):
    write_skill(home / ".cursor/skills/d1/d2/d3/d4/five-deep")
    write_skill(home / ".cursor/skills/e1/e2/e3/e4/also-deep")
    write_skill(home / ".cursor/skills/l1/l2/l3/four-deep")
    assert problems("cursor", home) == {(".cursor/skills", "not_read_in_full")}


def test_cursor_at_its_depth_with_only_skills_is_read_in_full(home):
    write_skill(home / ".cursor/skills/l1/l2/l3/four-deep")
    (home / ".cursor/skills/l1/l2/l3/four-deep/refs/more").mkdir(parents=True)
    assert problems("cursor", home) == set()


@pytest.mark.parametrize("root", [".cursor/skills", ".claude/skills", ".agents/skills"])
def test_a_plain_folder_past_cursors_depth_is_no_problem(home, root):
    # A cloned repository's docs: Kitden does not go that deep, but no skill sits there.
    docs = home / root / "some-repo/docs/a/b"
    docs.mkdir(parents=True)
    (docs / "readme.md").write_text("Notes.\n")
    (docs / "c/d/e").mkdir(parents=True)
    (docs / ".hidden").mkdir()
    (docs / ".hidden/SKILL.md").write_text("Cursor skips hidden folders.\n")
    assert problems("cursor", home) == set()
    write_skill(docs / "c/d/e/deep-skill")
    assert problems("cursor", home) == {(root, "not_read_in_full")}


def test_a_look_past_cursors_depth_that_stops_at_its_cap_is_a_problem(home, monkeypatch):
    docs = home / ".cursor/skills/some-repo/docs/a/b"
    for n in range(6):
        (docs / f"f{n}").mkdir(parents=True)
    assert problems("cursor", home) == set()
    monkeypatch.setattr("kitden.clients.cursor.MAX_LOOK", 4)
    assert problems("cursor", home) == {(".cursor/skills", "not_read_in_full")}


def test_a_link_past_cursors_depth_is_not_followed_and_is_a_problem(home):
    elsewhere = home / "elsewhere"
    elsewhere.mkdir()
    docs = home / ".cursor/skills/some-repo/docs/a/b"
    docs.mkdir(parents=True)
    (docs / "linked").symlink_to(elsewhere, target_is_directory=True)
    assert problems("cursor", home) == {(".cursor/skills", "not_read_in_full")}


def test_codex_stopped_by_its_folder_limit_says_so(home, monkeypatch):
    root = home / ".agents/skills"
    for n in range(6):
        write_skill(root / f"s{n}")
    monkeypatch.setattr("kitden.clients.codex.MAX_SKILL_FOLDERS", 4)
    assert problems("codex", home) == {(".agents/skills", "not_read_in_full")}


def test_codex_stopped_by_its_entry_limit_says_so(home, monkeypatch):
    root = home / ".agents/skills"
    for n in range(6):
        write_skill(root / f"s{n}")
    monkeypatch.setattr("kitden.clients.codex.MAX_SKILL_ENTRIES", 8)
    assert problems("codex", home) == {(".agents/skills", "not_read_in_full")}


def test_codex_within_its_limits_has_no_problem(home):
    write_skill(home / ".agents/skills/1/2/3/4/5/six-deep")
    assert problems("codex", home) == set()


@needs_limits
def test_a_renamed_skill_with_an_unread_skill_md_keeps_its_folder_name_and_a_problem(home):
    skill_md = write_skill(home / ".claude/skills/folder", name="other-name")
    with locked(skill_md):
        found = scan("claude_code", home)
    names = {i.name for i in found.items if i.kind is ItemKind.SKILL}
    assert names == {"folder"}  # known only by its folder name, so the problem says so
    assert [(p.path, p.unknown_reason) for p in found.problems] == [(str(skill_md), NO_ACCESS)]


def test_the_new_reason_has_words():
    from kitden.views.overview import READ_PROBLEMS

    assert READ_PROBLEMS[NOT_IN_FULL] == "It was not read in full"


@pytest.mark.parametrize(
    "fixture",
    [
        "claude_code/2.1.283",
        "claude_code/2.1.325",
        "claude_code/2.1.340",
        "codex/0.159.2",
        "codex/0.169.0",
        "cursor/3.21.16",
    ],
)
def test_the_fixture_homes_gain_no_skill_problem(tmp_path, fixture):
    home = make_home(tmp_path, fixture)
    if fixture.startswith("cursor"):
        write_cursor_fixture_state(home)
    found = build_inventory(home).problems
    assert [
        p.path for p in found if "skills" in str(p.path) or p.unknown_reason is NOT_IN_FULL
    ] == []


# --- Fix round 1 ------------------------------------------------------------------------------


def test_codex_at_its_own_depth_records_no_problem(home):
    # Codex itself goes no deeper, so nothing it loads was left unread.
    write_skill(home / ".agents/skills/tool")
    (home / ".agents/skills/tool/scripts/node_modules/pkg/lib/x/y").mkdir(parents=True)
    assert problems("codex", home) == set()


@needs_limits
@pytest.mark.parametrize("client", ["codex", "cursor"])
def test_the_home_folder_as_a_project_records_one_problem_per_place(home, client):
    root = home / ROOT[client]
    write_skill(root / "closed")
    (home / ".codex/config.toml").write_text(f'[projects."{home}"]\ntrust_level = "trusted"\n')
    if client == "cursor":
        write_cursor_state(home, {f"{INSTALLED_PREFIX}team|file://{home}": []})
    with locked(root / "closed"):
        found = [
            (p.path, p.unknown_reason) for p in scan(client, home).problems if "closed" in p.path
        ]
    assert found == [(str(root / "closed"), NO_ACCESS)]


def test_a_reader_keeps_one_problem_per_path_and_reason():
    read = Reader("codex")
    read.problem(Path("/x"), NO_ACCESS)
    read.problem(Path("/x"), NO_ACCESS)
    read.problem(Path("/x"), NOT_IN_FULL)
    assert [(p.path, p.unknown_reason) for p in read.problems] == [
        ("/x", NO_ACCESS),
        ("/x", NOT_IN_FULL),
    ]
