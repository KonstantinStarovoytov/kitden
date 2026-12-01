"""Keep this one… only in the plain case. The medium sample, with brainstorming in Claude Code's
and Cursor's folders beside superpowers' copy (which atlas and website turn off), and px in
~/.agents/skills and in atlas's own .agents/skills. Neither offers a button: keeping the
plugin's copy or atlas's copy would delete a user folder that other projects still need."""

import re

import pytest
from playwright.sync_api import expect

from tests.browser.conftest import origin

pytestmark = pytest.mark.browser


@pytest.fixture
def before_start():
    def write(home):
        for folder, name in (
            (".claude/skills", "brainstorming"),
            (".cursor/skills", "brainstorming"),
            (".agents/skills", "px"),
            ("work/atlas/.agents/skills", "px"),
        ):
            skill = home / folder / name / "SKILL.md"
            skill.parent.mkdir(parents=True, exist_ok=True)
            skill.write_text(f"---\nname: {name}\ndescription: The {name} skill.\n---\n")

    return write


def test_a_plugins_copy_offers_no_keep(page, demo):
    page.evaluate("location.hash = '#library?kind=skill&view=list'")
    row = page.get_by_role("row", name=re.compile(r"^brainstorming ")).filter(has_text="twice")
    row.get_by_role("gridcell").first.click()
    details = page.get_by_role("complementary", name="Details")
    # Cursor can keep one: removing its own copy leaves it Claude Code's folder.
    cursor = details.get_by_role("list", name="Copies in Cursor")
    expect(cursor.get_by_role("button", name="Keep this one…")).to_have_count(1)
    copies = details.get_by_role("list", name="Copies in Claude Code")
    expect(copies.get_by_role("listitem")).to_have_count(2)
    expect(copies).to_contain_text("a plugin's")
    expect(copies.get_by_role("button", name="Keep this one…")).to_have_count(0)


def test_a_projects_copy_offers_no_keep(page, demo):
    projects = page.request.get(f"{origin(demo)}/api/projects").json()
    atlas = next(p["id"] for p in projects if p["path"].endswith("/atlas"))
    page.evaluate(f"location.hash = '#library?kind=skill&view=list&project={atlas}&sel=skill:px'")
    details = page.get_by_role("complementary", name="Details")
    copies = details.get_by_role("list", name="Copies in Codex")
    expect(copies.get_by_role("listitem")).to_have_count(2)
    expect(copies.get_by_role("button", name="Keep this one…")).to_have_count(0)


def test_remove_names_the_projects_left_without_the_skill(page, demo):
    """Round 4 (01 N1): Remove from Claude Code… on the user copy previewed "Loads once" though
    website, which turns superpowers off, then had none."""
    page.evaluate("location.hash = '#library?kind=skill&view=list'")
    row = page.get_by_role("row", name=re.compile(r"^brainstorming ")).filter(has_text="twice")
    row.get_by_role("gridcell").first.click()
    details = page.get_by_role("complementary", name="Details")
    details.get_by_role("button", name="More").click()
    label = "Remove from Claude Code…"
    page.get_by_role("menuitem", name=label).or_(page.get_by_role("button", name=label)).click()
    dock = page.locator("#dock")
    expect(dock).to_contain_text("Remove brainstorming from Claude Code")
    expect(dock).to_contain_text("Claude Code: None in website.")
    expect(dock).not_to_contain_text("Claude Code: Loads once")
    dock.get_by_role("button", name="Show changes").click()
    review = page.get_by_role("complementary").filter(has_text="Review change")
    expect(review).to_contain_text(
        "Claude Code still loads another copy of brainstorming, but none in website."
    )


def test_a_projects_copy_is_named_as_that_projects_with_a_line_where_to_remove(page, demo):
    """Round 4 (01 N7): with atlas picked, atlas's copy said "Codex's own", and nothing to press."""
    projects = page.request.get(f"{origin(demo)}/api/projects").json()
    atlas = next(p["id"] for p in projects if p["path"].endswith("/atlas"))
    page.evaluate(f"location.hash = '#library?kind=skill&view=list&project={atlas}&sel=skill:px'")
    details = page.get_by_role("complementary", name="Details")
    copies = details.get_by_role("list", name="Copies in Codex")
    expect(copies).to_contain_text("atlas's own")
    expect(details).to_contain_text("To remove the copy all projects load, pick All projects.")
    expect(details).to_contain_text("Codex loads a copy from atlas.")


def test_remove_names_the_project_that_keeps_its_own_copy(page, demo):
    """Round 5 (N6): Remove from Codex… on ~/.agents/skills/px said "Codex and Cursor: Removed."
    though both still load atlas's own copy in atlas."""
    page.evaluate("location.hash = '#library?kind=skill&view=list&sel=skill:px'")
    details = page.get_by_role("complementary", name="Details")
    details.get_by_role("button", name="Remove from Codex…").click()
    dock = page.locator("#dock")
    expect(dock).to_contain_text("Remove px from Codex and Cursor for all projects")
    expect(dock).to_contain_text("Codex and Cursor: Removed, except in atlas.")
    dock.get_by_role("button", name="Show changes").click()
    review = page.get_by_role("complementary").filter(has_text="Review change")
    expect(review).to_contain_text("Codex still loads another copy of px in atlas.")
    expect(review).to_contain_text("Cursor still loads another copy of px in atlas.")
    dock.get_by_role("button", name="Apply").click()
    expect(dock).to_contain_text("Removed px from Codex and Cursor for all projects")
    assert not (demo.home / ".agents/skills/px").exists()
    assert (demo.home / "work/atlas/.agents/skills/px/SKILL.md").is_file()


def test_a_review_opened_while_details_read_again_stays(page, demo):
    """A skill removal's preview rescans, and the page reads Context again before it draws the open
    Details again. "Show changes" pressed during that read opened the review, then Details covered
    it (WebKit on CI). Here Context's read waits until the review is open."""
    page.evaluate("location.hash = '#library?kind=skill&view=list&sel=skill:px'")
    details = page.get_by_role("complementary", name="Details")
    remove = details.get_by_role("button", name="Remove from Codex…")
    expect(remove).to_be_visible()
    held = []
    page.route("**/api/context*", lambda route: held.append(route))
    try:
        with page.expect_request(re.compile(r"/api/context")):
            remove.click()
        dock = page.locator("#dock")
        expect(dock).to_contain_text("Codex and Cursor: Removed, except in atlas.")
        dock.get_by_role("button", name="Show changes").click()
        review = page.get_by_role("complementary").filter(has_text="Review change")
        expect(review).to_contain_text("Codex still loads another copy of px in atlas.")
        with page.expect_response(re.compile(r"/api/context")) as read:
            while held:
                held.pop().continue_()
        read.value.finished()
    finally:
        page.unroute("**/api/context*")
        while held:
            held.pop().continue_()
    # The page draws after it has read the answer: two frames later it has.
    page.evaluate("new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))")
    expect(review).to_contain_text("Codex still loads another copy of px in atlas.")
