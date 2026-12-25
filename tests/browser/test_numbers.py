"""Numbers and copies: "Keep one…" on the Overview lands on the skill with its copies named and
a way to keep one of them that costs no client the skill, and every place counts the copies the
same. The medium sample, with `dup-skill` in `~/.claude/skills` and `~/.cursor/skills`: Cursor
reads both folders, so it loads two copies."""

import re

import pytest
from playwright.sync_api import expect

from tests.browser.conftest import change_states, wait_until

pytestmark = pytest.mark.browser

FOLDERS = (".claude/skills", ".cursor/skills")


@pytest.fixture
def before_start():
    def write(home):
        for folder in FOLDERS:
            skill = home / folder / "dup-skill/SKILL.md"
            skill.parent.mkdir(parents=True, exist_ok=True)
            skill.write_text("---\nname: dup-skill\ndescription: Use when copied.\n---\n")

    return write


def keep_one(page):
    """The Overview's card for dup-skill, "Keep one…": the Details it opens."""
    card = page.locator("[data-card]").filter(has_text="dup-skill")
    expect(card).to_contain_text("Two copies")
    card.get_by_role("button", name="Keep one…").click()
    return page.get_by_role("complementary", name="Details")


def test_keep_one_lands_on_the_skill_with_its_copies_named(page, demo):
    details = keep_one(page)
    expect(details).to_contain_text("dup-skill")
    expect(page.get_by_role("button", name=re.compile(r"^dup-skill, "))).to_be_in_viewport(ratio=1)
    copies = details.get_by_role("list", name="Copies in Cursor")
    expect(copies.get_by_role("listitem")).to_have_count(2)
    for folder in FOLDERS:
        expect(copies).to_contain_text(f"~/{folder}")


def test_keep_one_copy_goes_through_preview_apply_and_undo(page, demo):
    details = keep_one(page)
    copies = details.get_by_role("list", name="Copies in Cursor")
    # Keeping Cursor's own copy would take the skill from Claude Code: not offered.
    mine = copies.get_by_role("listitem").filter(has_text="~/.cursor/skills")
    expect(mine.get_by_role("button")).to_have_count(0)
    claudes = copies.get_by_role("listitem").filter(has_text="~/.claude/skills")
    before = {f: (demo.home / f / "dup-skill/SKILL.md").read_bytes() for f in FOLDERS}
    claudes.get_by_role("button", name="Keep this one…").click()
    # Nothing is written before Apply.
    assert all((demo.home / f / "dup-skill").exists() for f in FOLDERS)
    page.locator("#dock").get_by_role("button", name="Apply").click()
    undo = page.get_by_role("button", name="Undo")
    expect(undo).to_be_visible()
    wait_until(lambda: change_states(page, demo) == ["verified"], 15)
    assert (demo.home / ".claude/skills/dup-skill").exists()
    assert not (demo.home / ".cursor/skills/dup-skill").exists()
    undo.click()
    wait_until(lambda: change_states(page, demo) == ["undone"], 15)
    # Undo puts the folder back byte for byte, and only that file is in it.
    assert {f: (demo.home / f / "dup-skill/SKILL.md").read_bytes() for f in FOLDERS} == before
    assert [p.name for p in (demo.home / ".cursor/skills/dup-skill").iterdir()] == ["SKILL.md"]


def test_the_library_counts_the_copies_the_overview_counts(page, demo):
    keep_one(page)
    page.keyboard.press("Escape")
    page.evaluate("location.hash = '#library?sel=skill:dup-skill'")
    details = page.get_by_role("complementary", name="Details")
    expect(details).to_contain_text("Cursor loads it twice")
