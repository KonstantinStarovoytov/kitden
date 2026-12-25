"""Open Details after a rescan the page did by itself (the watcher's, not Apply all or Undo).
The medium sample with duo in Claude Code's and Cursor's skill folders: Cursor loads both."""

import pytest
from playwright.sync_api import expect

from tests.browser.conftest import wait_until

pytestmark = pytest.mark.browser

DUO = "#library?sel=skill:duo"


@pytest.fixture
def before_start():
    def write(home):
        for folder in (".claude/skills", ".cursor/skills"):
            skill = home / folder / "duo" / "SKILL.md"
            skill.parent.mkdir(parents=True, exist_ok=True)
            skill.write_text("---\nname: duo\ndescription: The duo skill.\n---\n")

    return write


def open_duo(page):
    page.evaluate(f"location.hash = '{DUO}'")
    details = page.get_by_role("complementary", name="Details")
    expect(details.get_by_role("list", name="Copies in Cursor")).to_contain_text(".claude/skills")
    return details


def another_skill(demo, name="other"):
    """A change the watcher sees that has nothing to do with duo."""
    skill = demo.home / ".claude/skills" / name / "SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text(f"---\nname: {name}\ndescription: The {name} skill.\n---\n")


def mark_drawn(page):
    """Remember the panel's nodes now; `redrawn` says once they are gone."""
    page.evaluate("window.__drawn = document.querySelector('#drawer header')")


def redrawn(page) -> bool:
    return page.evaluate("!window.__drawn.isConnected")


def test_a_copy_moved_out_leaves_open_details(page, demo, tmp_path):
    details = open_duo(page)
    expect(details.get_by_role("button", name="Keep this one…")).not_to_have_count(0)
    (demo.home / ".claude/skills/duo").rename(tmp_path / "duo-moved-out")
    expect(details).not_to_contain_text(".claude/skills")
    expect(details.get_by_role("button", name="Keep this one…")).to_have_count(0)
    # Cursor still has its own copy, so the Details stay open on duo.
    expect(details.get_by_role("heading", name="duo")).to_be_visible()


def test_details_of_a_thing_that_is_gone_close(page, demo, tmp_path):
    details = open_duo(page)
    for folder in (".claude/skills", ".cursor/skills"):
        (demo.home / folder / "duo").rename(tmp_path / folder.replace("/", "-"))
    expect(details).to_be_hidden()


def test_a_redraw_keeps_focus_and_scroll(page, demo):
    page.set_viewport_size({"width": 1280, "height": 420})
    details = open_duo(page)
    details.get_by_role("button", name="Keep this one…").first.focus()
    focused = page.evaluate("document.activeElement.dataset.focus")
    drawer = page.locator("#drawer")
    # Not to its end: the panel grows while the page scrolls to the card, which moves an end place.
    drawer.evaluate("d => { d.scrollTop = 200 }")
    top = drawer.evaluate("d => d.scrollTop")
    assert top > 0, "the panel must scroll for this test"
    mark_drawn(page)
    another_skill(demo)
    wait_until(lambda: redrawn(page), 20)
    assert drawer.evaluate("d => d.scrollTop") == top
    assert page.evaluate("document.activeElement.dataset.focus") == focused


def test_a_change_in_preview_stays(page, demo):
    details = open_duo(page)
    details.get_by_role("button", name="Keep this one…").click()
    dock = page.locator("#dock")
    expect(dock).to_contain_text("duo")
    before = dock.inner_text()
    mark_drawn(page)
    another_skill(demo)
    wait_until(lambda: redrawn(page), 20)
    copies = details.get_by_role("list", name="Copies in Cursor")
    expect(copies.get_by_role("button", name="In preview")).to_have_count(1)
    assert dock.inner_text() == before


def test_more_and_a_fold_stay_open(page, demo):
    details = open_duo(page)
    more = details.get_by_role("button", name="More")
    more.click()
    details.get_by_text("Technical details").click()
    mark_drawn(page)
    another_skill(demo)
    wait_until(lambda: redrawn(page), 20)
    expect(details.get_by_role("button", name="More")).to_have_attribute("aria-expanded", "true")
    assert details.locator("details", has_text="Technical details").evaluate("d => d.open")


def test_a_step_waits_and_the_card_is_drawn_again_after_back(page, demo, tmp_path):
    details = open_duo(page)
    details.get_by_role("button", name="Turn off in some projects…").click()
    back = details.get_by_role("button", name="Back")
    expect(back).to_be_visible()
    mark_drawn(page)
    (demo.home / ".claude/skills/duo").rename(tmp_path / "duo-moved-out")
    # The rescan comes within a few seconds; the step stays as it was.
    page.wait_for_timeout(5000)
    assert not redrawn(page)
    back.click()
    expect(details).not_to_contain_text(".claude/skills")
    expect(details.get_by_role("button", name="Keep this one…")).to_have_count(0)
