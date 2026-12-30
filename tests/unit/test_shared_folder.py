"""The folder that gives a project's skills to its worktrees: a link, a .gitignore, a string."""

import json
import os
import subprocess

import pytest

from kitden.changes import shared_folder
from kitden.changes.json_splice import UnrecognizedFormatError
from kitden.changes.shared_folder import (
    link_of,
    linked,
    listed,
    move,
    ours,
    previews,
    refusal,
    reverse,
    wrong,
)
from kitden.model import SkillLink


@pytest.fixture
def project(tmp_path):
    root = tmp_path.resolve() / "atlas"
    for name in ("tidy", "deploy"):
        (root / ".claude/skills" / name).mkdir(parents=True)
        (root / ".claude/skills" / name / "SKILL.md").write_text(f"---\nname: {name}\n---\n")
    return root


def link(project, name="tidy", take=False):
    return SkillLink(str(project), name, take=take)


def settings(project):
    return project / ".claude/settings.local.json"


def test_the_first_link_makes_everything_and_the_last_one_takes_it(project):
    shared = project / ".claude/kitden-shared"
    move(link(project))
    assert os.readlink(shared / ".claude/skills/tidy") == "../../../skills/tidy"
    assert (shared / ".claude/skills/tidy/SKILL.md").is_file()
    assert (shared / ".gitignore").read_text() == "*\n"
    before = settings(project).read_bytes()
    assert json.loads(before) == {"permissions": {"additionalDirectories": [str(shared)]}}
    assert linked(link(project)) and listed(str(project)) and wrong(link(project)) is None
    move(link(project))  # twice changes nothing more
    move(link(project, "deploy"))
    move(link(project, take=True))
    assert settings(project).read_bytes() == before
    assert not linked(link(project)) and linked(link(project, "deploy"))
    assert wrong(link(project, take=True)) is None  # the string stays for the other link
    move(link(project, "deploy", take=True))
    assert not shared.exists() and not settings(project).exists()
    assert (project / ".claude/skills/tidy/SKILL.md").is_file()


def test_the_rest_of_the_settings_and_of_the_list_stays(project):
    text = (
        '{\n  "model":   "opus",\n  "permissions": {\n    "allow": ["Bash(ls:*)"],\n'
        '    "additionalDirectories": [\n      "../docs"\n    ]\n  }\n}\n'
    )
    settings(project).write_text(text)
    move(link(project))
    now = json.loads(settings(project).read_text())["permissions"]["additionalDirectories"]
    assert now == ["../docs", str(project / ".claude/kitden-shared")]
    assert '"model":   "opus"' in settings(project).read_text()
    move(link(project, take=True))
    assert settings(project).read_text() == text


def test_a_string_or_a_folder_lost_by_hand_is_put_right(project):
    move(link(project))
    settings(project).unlink()
    assert wrong(link(project))
    move(link(project, "deploy"))
    assert listed(str(project))
    # `git clean -fdx` takes the folder and leaves the string.
    subprocess.run(["rm", "-rf", str(project / ".claude/kitden-shared")], check=True, timeout=30)
    move(link(project, take=True))
    assert not listed(str(project))


def test_finder_files_go_with_the_folder_and_a_persons_file_stays(project):
    shared = project / ".claude/kitden-shared"
    move(link(project))
    (shared / ".DS_Store").write_bytes(b"x")
    (shared / ".claude/.DS_Store").write_bytes(b"x")
    move(link(project, take=True))
    assert not shared.exists()
    move(link(project))
    (shared / "mine.txt").write_text("mine")
    move(link(project, take=True))
    assert (shared / "mine.txt").read_text() == "mine"
    assert (shared / ".gitignore").read_text() == "*\n"
    assert not listed(str(project)) and wrong(link(project, take=True)) is None
    assert refusal(link(project)) is None


@pytest.mark.parametrize(
    "place",
    [
        ".claude",
        ".claude/skills",
        ".claude/kitden-shared",
        ".claude/kitden-shared/.claude",
        ".claude/kitden-shared/.claude/skills",
    ],
)
def test_a_folder_that_is_a_link_is_refused(project, tmp_path, place):
    real = tmp_path / "elsewhere"
    if (project / place).exists():
        (project / place).rename(real)
    else:
        real.mkdir()
        (real / ".gitignore").write_text("*\n")
        (project / place).parent.mkdir(parents=True, exist_ok=True)
    (project / place).symlink_to(real)
    assert refusal(link(project)) == f"{project / place} is a link"
    assert refusal(link(project, take=True)) == f"{project / place} is a link"


@pytest.mark.parametrize(
    "text",
    [
        "{ // mine\n}",
        "[]",
        '{"permissions": []}',
        '{"permissions": {"additionalDirectories": "x"}}',
    ],
)
def test_settings_kitden_cannot_edit_are_refused(project, text):
    settings(project).write_text(text)
    assert refusal(link(project)) and refusal(link(project, take=True))
    assert not listed(str(project))


def test_linked_settings_a_foreign_folder_and_a_foreign_link_are_refused(project, tmp_path):
    other = tmp_path / "other.json"
    other.write_text("{}")
    os.link(other, settings(project))
    assert refusal(link(project)) == f"{settings(project)} has a hard link"
    settings(project).unlink()
    settings(project).symlink_to(other)
    assert refusal(link(project)) == f"{settings(project)} is a link"
    settings(project).unlink()
    shared = project / ".claude/kitden-shared"
    shared.mkdir()
    assert refusal(link(project)) == f"{shared} was not made by Kitden"
    (shared / ".gitignore").write_text("*\n")
    assert refusal(link(project)) is None
    (shared / ".claude/skills").mkdir(parents=True)
    (shared / ".claude/skills/tidy").symlink_to("../../../skills/deploy")
    assert refusal(link(project)) == f"{shared}/.claude/skills/tidy was not made by Kitden"


def test_previews_name_the_string_once(project):
    line = "kitden-shared/.claude/skills/{0} -> ../../../skills/{0}"
    string = f'"{project}/.claude/kitden-shared"'
    first, second = previews([link(project), link(project, "deploy")])
    assert first.splitlines() == [
        "+" + line.format("tidy"),
        "+kitden-shared/.gitignore",
        "settings.local.json > permissions > additionalDirectories",
        "+" + string,
    ]
    assert second == "+" + line.format("deploy")
    move(link(project))
    move(link(project, "deploy"))
    one, last = previews([link(project, take=True), link(project, "deploy", take=True)])
    assert one == "-" + line.format("tidy")
    assert last.splitlines()[-1] == "-" + string
    # An add beside a remove: the string stays, so neither names it.
    move(link(project, "deploy", take=True))
    assert not any(
        string in d for d in previews([link(project, take=True), link(project, "deploy")])
    )
    assert linked(link(project))  # nothing was written


def test_link_of_reads_only_the_path():
    assert link_of("/w/atlas/.claude/skills/tidy") == SkillLink("/w/atlas", "tidy")
    assert reverse(SkillLink("/w/atlas", "tidy")).take is True
    assert link_of("/w/atlas/.agents/skills/tidy") is None


def test_git_does_not_list_the_folder(project):
    env = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}
    git = ["git", "-C", str(project)]
    subprocess.run([*git, "init", "-q"], env=env, check=True, timeout=30)
    move(link(project))
    seen = subprocess.run(
        [*git, "status", "--porcelain", "-uall"],
        env=env,
        check=True,
        timeout=30,
        capture_output=True,
        text=True,
    ).stdout
    assert ".claude/skills/tidy/SKILL.md" in seen and "kitden-shared" not in seen


@pytest.mark.parametrize("take", [False, True])
def test_settings_that_cannot_be_edited_stop_the_move_before_it_starts(project, take):
    if take:
        move(link(project))
    settings(project).write_text("{ // mine\n}")
    with pytest.raises(UnrecognizedFormatError):
        move(link(project, take=take))
    assert linked(link(project)) is take
    assert (project / ".claude/kitden-shared").exists() is take


def test_a_gitignore_that_cannot_be_read_is_refused(project):
    move(link(project))
    ignore = project / ".claude/kitden-shared/.gitignore"
    ignore.chmod(0)
    try:
        assert refusal(link(project, "deploy")) == f"{ignore} cannot be read"
    finally:
        ignore.chmod(0o600)


@pytest.mark.parametrize("place", [".claude", ".claude/skills"])
def test_a_file_in_place_of_a_folder_is_refused(project, place):
    shared = project / ".claude/kitden-shared"
    (shared / place).parent.mkdir(parents=True)
    (shared / ".gitignore").write_text("*\n")
    (shared / place).write_text("mine")
    assert refusal(link(project)) == f"{shared / place} is not a folder"


def test_a_directory_the_client_adds_between_two_reads_stays(project, monkeypatch):
    read, added = shared_folder._read, []

    def client_writes_first(path):
        added.append(f"../{len(added)}")
        text = json.dumps({"permissions": {"additionalDirectories": added}})
        settings(project).write_text(text)
        return read(path)

    monkeypatch.setattr(shared_folder, "_read", client_writes_first)
    move(link(project))
    now = json.loads(settings(project).read_text())["permissions"]["additionalDirectories"]
    assert now == [*added, str(project / ".claude/kitden-shared")]


def test_taking_leaves_a_persons_own_link_and_the_string(project):
    move(link(project, "deploy"))
    own = project / ".claude/kitden-shared/.claude/skills/tidy"
    own.symlink_to("../../../skills/deploy")
    move(link(project, "deploy", take=True))
    move(link(project, take=True))
    assert os.readlink(own) == "../../../skills/deploy"
    assert listed(str(project)) and wrong(link(project, take=True)) is None


def test_only_the_link_kitden_makes_is_ours(project):
    assert not ours(link(project))  # nothing there
    move(link(project))
    assert ours(link(project)) and ours(link(project, take=True))
    path = project / ".claude/kitden-shared/.claude/skills/tidy"
    path.unlink()
    path.symlink_to("../../../skills/deploy")
    assert not ours(link(project))
    path.unlink()
    path.write_text("mine")
    assert not ours(link(project))
