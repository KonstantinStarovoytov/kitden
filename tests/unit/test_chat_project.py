"""A chat's folder names its project: a git worktree's main checkout, so a chat in
`kitden/.claude/worktrees/x` is "in kitden" on the window card, in the chat menu and in the scan."""

from kitden.context.claude_log import SentList
from kitden.local_gateway.project import chat_project
from kitden.views.context_view import _menu_row, _tag, context_view
from kitden.views.inventory import build_inventory
from tests.unit.test_context_claude_log import assistant, list_entry, write_chat

WORKTREE_FOLDER = "/work/kitden/.claude/worktrees/app-ux-consistency-testing-a37d02"


def worktree(tmp_path, name="x"):
    """A main checkout `kitden` and a worktree of it outside, as `git worktree add` makes it."""
    main = tmp_path / "kitden"
    (main / ".git/worktrees" / name).mkdir(parents=True)
    tree = tmp_path / "trees" / name
    tree.mkdir(parents=True)
    (tree / ".git").write_text(f"gitdir: {main}/.git/worktrees/{name}\n")
    return main, tree


def test_a_worktree_names_its_main_checkout(tmp_path):
    main, tree = worktree(tmp_path)
    assert chat_project(str(tree)) == str(main)
    assert chat_project(str(main)) == str(main)


def test_a_folder_that_is_no_worktree_names_itself(tmp_path):
    (tmp_path / "plain").mkdir()
    assert chat_project(str(tmp_path / "plain")) == str(tmp_path / "plain")
    assert chat_project("/gone/work/atlas") == "/gone/work/atlas"


def test_a_gone_claude_code_worktree_names_its_project_by_its_place():
    assert chat_project(WORKTREE_FOLDER) == "/work/kitden"


def test_the_answer_is_kept_per_folder(tmp_path):
    main, tree = worktree(tmp_path, "kept")
    assert chat_project(str(tree)) == str(main)
    (tree / ".git").write_text("gitdir: /elsewhere/.git/worktrees/kept\n")
    assert chat_project(str(tree)) == str(main)  # .git is not read again


def test_the_label_names_the_project_of_a_worktree():
    assert _tag("Nov 30", WORKTREE_FOLDER) == "Last chat · Nov 30 · in kitden"
    assert _tag("Nov 30", WORKTREE_FOLDER, "/work/atlas") == "Last chat · Nov 30 · in kitden"


def test_with_its_project_picked_a_worktree_chat_is_in_a_worktree():
    # Not "in kitden" while kitden is picked, as if it were another place.
    assert _tag("Nov 30", WORKTREE_FOLDER, "/work/kitden") == "Last chat · Nov 30 · in a worktree"


def test_a_menu_row_names_the_project_of_a_worktree():
    sent = SentList(
        client="claude_code",
        at="2026-11-30T10:00:00Z",
        version="2.1.330",
        surface=None,
        model="claude-opus-5-5",
        folder=WORKTREE_FOLDER,
        skills=(("a", None),),
        chat="c1",
    )
    assert _menu_row(sent, False)["label"] == "Nov 30 · Opus 5.5 · kitden"


def test_a_project_with_no_chat_of_its_own_shows_its_worktree_chat_as_in_a_worktree(tmp_path):
    home = tmp_path / "home"
    for root in (".claude", ".codex", ".cursor"):
        (home / root).mkdir(parents=True)
    entry = list_entry(["a"], "- a: Does a.", folder=WORKTREE_FOLDER, at="2026-11-30T10:00:00Z")
    write_chat(home, "p", "chat", [entry, assistant()], 100)
    inventory = build_inventory(home)
    picked = context_view(inventory, home, home / ".codex", "/work/kitden", {}, anywhere=True)
    everywhere = context_view(inventory, home, home / ".codex", None, {})
    tags = [
        next(c for c in answer["clients"] if c["client"] == "claude_code")["windows"][0]["tag"]
        for answer in (picked, everywhere)
    ]
    assert tags == ["Last chat · Nov 30 · in a worktree", "Last chat · Nov 30 · in kitden"]
