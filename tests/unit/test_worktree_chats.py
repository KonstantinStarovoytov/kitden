"""A chat in a git worktree of a project is that project's chat (fix 4): the project picker's
rule (`chat_project`) decides it for Context too, for Claude Code and Codex."""

import shutil
from pathlib import Path

import pytest

from kitden.context import chats, claude_log
from kitden.context.chats import default_chat, picked_chat, recent_chats
from kitden.views.context_view import chat_menu, context_view
from kitden.views.inventory import build_inventory
from tests.unit.test_context_claude_log import assistant, list_entry, stamp, turn, write_chat
from tests.unit.test_context_codex_log import meta, skills, write_log
from tests.unit.test_context_codex_log import turn as codex_turn

YOURS, OLDER = "2026-11-30T10:00:00Z", "2026-11-20T10:00:00Z"


@pytest.fixture(autouse=True)
def _fresh():
    chats._rows.clear()
    claude_log._looked.clear()


def make_worktree(main: Path, tree: Path) -> Path:
    """`tree` as `git worktree add` makes it: a `.git` file that names the main checkout, and
    git's own entry for it there."""
    name = tree.name
    (main / ".git/worktrees" / name).mkdir(parents=True, exist_ok=True)
    tree.mkdir(parents=True, exist_ok=True)
    (tree / ".git").write_text(f"gitdir: {main}/.git/worktrees/{name}\n")
    (main / ".git/worktrees" / name / "gitdir").write_text(f"{tree}/.git\n")
    return tree


@pytest.fixture
def home(tmp_path):
    home = tmp_path / "home"
    for root in (".claude", ".codex", ".cursor"):
        (home / root).mkdir(parents=True)
    (home / "work/kitden/.git").mkdir(parents=True)
    (home / "work/atlas").mkdir(parents=True)
    return home


def claude(home, name, folder, at, origin="human", said="Does a."):
    entries = [list_entry(["a"], f"- a: {said}", folder=str(folder), at=at), assistant()]
    if origin:
        entries.append(turn(origin, folder=str(folder), at=at))
    write_chat(home, Path(folder).name, name, entries, stamp(at))


def card(home, folder, client="claude_code", anywhere=True):
    answer = context_view(build_inventory(home), home, home / ".codex", str(folder), {}, anywhere)
    return next(c for c in answer["clients"] if c["client"] == client)


def test_a_projects_chat_in_its_worktree_is_the_projects_chat(home):
    kitden = home / "work/kitden"
    tree = make_worktree(kitden, kitden / ".claude/worktrees/fix-it")
    claude(home, "yours", tree, OLDER)
    claude(home, "atlas", home / "work/atlas", YOURS)  # newer, in another project
    cc = card(home, kitden)
    assert cc["fact"]["date"] == "Nov 20"
    assert cc["windows"][0]["tag"] == "Last chat · Nov 20"
    # With All projects the newest chat anywhere, named by its project (fix 3).
    assert card(home, None)["windows"][0]["tag"] == "Last chat · Nov 30 · in atlas"
    claude(home, "atlas", home / "work/atlas", "2026-11-10T10:00:00Z")
    assert card(home, None)["windows"][0]["tag"] == "Last chat · Nov 20 · in kitden"


def test_a_worktree_outside_the_project_counts_too(home):
    kitden = home / "work/kitden"
    tree = make_worktree(kitden, home / "trees/kitden-x")
    claude(home, "yours", tree, OLDER)
    claude(home, "atlas", home / "work/atlas", YOURS)
    assert card(home, kitden)["windows"][0]["tag"] == "Last chat · Nov 20"


def test_a_turn_typed_in_a_worktree_is_typed_in_the_project(home):
    kitden = home / "work/kitden"
    tree = make_worktree(kitden, kitden / ".claude/worktrees/fix-it")
    claude(home, "agents", kitden, YOURS, origin="peer")
    claude(home, "yours", tree, OLDER)
    found = default_chat("claude_code", home / ".claude", str(kitden), False)
    assert (found.chat, found.kind) == ("yours", "you")


def test_a_subfolder_of_the_project_is_not_the_project(home):
    kitden = home / "work/kitden"
    (kitden / "src").mkdir()
    claude(home, "yours", kitden / "src", YOURS)
    assert default_chat("claude_code", home / ".claude", str(kitden), False) is None


def test_a_gone_claude_code_worktree_still_counts(home):
    kitden = home / "work/kitden"
    claude(home, "yours", kitden / ".claude/worktrees/gone-one", YOURS)
    assert default_chat("claude_code", home / ".claude", str(kitden), False).chat == "yours"
    # Not a subfolder of one, and not another place that is not Claude Code's.
    claude(home, "deeper", kitden / ".claude/worktrees/gone-two/src", YOURS)
    claude(home, "other", kitden / "worktrees/gone-three", YOURS)
    rows = recent_chats("claude_code", home / ".claude", str(kitden), "")
    assert [r.sent.chat for r in rows] == ["yours"]


def test_the_menu_and_a_picked_chat_read_the_worktrees(home):
    kitden = home / "work/kitden"
    tree = make_worktree(kitden, kitden / ".claude/worktrees/fix-it")
    claude(home, "yours", tree, YOURS)
    claude(home, "older", kitden, OLDER, said="Older.")
    claude(home, "atlas", home / "work/atlas", OLDER)
    rows = chat_menu(home, home / ".codex", _claude_folder(home), "claude_code", str(kitden))
    assert [r["id"] for r in rows] == ["yours", "older"]
    assert rows[0]["label"].startswith("Nov 30, ")
    assert rows[0]["label"].endswith(" · Opus 5.5 · kitden")
    assert picked_chat("claude_code", home / ".claude", "older", str(kitden)).chat == "older"


def test_a_worktree_added_while_kitden_runs_counts_at_the_next_read(home):
    kitden = home / "work/kitden"
    tree = home / "trees/later"
    claude(home, "yours", tree, YOURS)
    claude(home, "older", kitden, OLDER)
    first = recent_chats("claude_code", home / ".claude", str(kitden), "")
    assert [r.sent.chat for r in first] == ["older"]
    make_worktree(kitden, tree)
    again = recent_chats("claude_code", home / ".claude", str(kitden), "")
    assert [r.sent.chat for r in again] == ["yours", "older"]
    # Removed again: git's entry and the folder go, and the chat is no longer the project's.
    shutil.rmtree(tree)
    shutil.rmtree(kitden / ".git/worktrees/later")
    last = recent_chats("claude_code", home / ".claude", str(kitden), "")
    assert [r.sent.chat for r in last] == ["older"]


def test_a_codex_chat_in_a_worktree_is_the_projects_chat(home):
    kitden = home / "work/kitden"
    tree = make_worktree(kitden, kitden / ".claude/worktrees/fix-it")
    write_log(home / ".codex", "a", [meta(folder=str(tree)), codex_turn(), skills()], 100)
    found = default_chat("codex", home / ".codex", str(kitden), False)
    assert found is not None and found.list.folder == str(tree)


def _claude_folder(home):
    from kitden.clients.claude_folder import claude_folder

    return claude_folder(home)
