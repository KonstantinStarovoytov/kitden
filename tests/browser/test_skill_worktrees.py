"""A skill that was in a project before Kitden made links goes to the project's git worktrees by a
press on its card, and Undo takes only the link away."""

import pytest
from playwright.sync_api import expect

from tests.browser.conftest import wait_until
from tests.browser.test_library_address import follow, on_map, opened
from tests.browser.test_library_compare import details
from tests.browser.test_one_state import project_id

pytestmark = pytest.mark.browser


@pytest.fixture
def before_start():
    """atlas is a git repository with its own skill deploy-notes; its worktree fix-it has another
    skill only."""
    from tests.unit.test_context_view import skill
    from tests.unit.test_skill_worktrees import add_tree

    def write(home):
        atlas = home / "work/atlas"
        skill(atlas / ".claude/skills", "deploy-notes", "Use it in a test.")
        fix_it = add_tree(atlas, "fix-it")
        skill(fix_it / ".claude/skills", "other", "Use it in a test.")

    return write


def test_an_older_project_skill_goes_to_the_worktrees_and_back(page, demo):
    shared = demo.home / "work/atlas/.claude/kitden-shared"
    link = shared / ".claude/skills/deploy-notes"
    there = on_map("skill:deploy-notes", project=project_id(page, demo, "atlas"))
    row = details(page).get_by_role("button", name="Add to worktrees…")
    turn_off = details(page).get_by_role("button", name="Turn off in this project…")
    follow(page, there)
    opened(page, "deploy-notes")
    expect(turn_off).to_be_visible()
    row.click()
    dock = page.locator("#dock")
    dock.get_by_role("button", name="Show changes").click()
    review = page.get_by_role("complementary").filter(has_text="Review change")
    expect(review).to_contain_text("Add deploy-notes to worktrees in atlas")
    assert not shared.exists()

    dock.get_by_role("button", name="Apply").click()
    undo = page.get_by_role("button", name="Undo")
    expect(undo).to_be_visible()
    assert (link / "SKILL.md").is_file()
    assert link.is_symlink()
    follow(page, on_map())
    follow(page, there)
    opened(page, "deploy-notes")
    expect(turn_off).to_be_visible()  # the card has its rows, and this one is not there
    expect(row).to_have_count(0)

    undo.click()
    wait_until(lambda: not shared.exists(), 15)
    assert (demo.home / "work/atlas/.claude/skills/deploy-notes/SKILL.md").is_file()
