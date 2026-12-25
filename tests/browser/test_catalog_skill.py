"""Flow 5: add a skill found in a catalog to Claude Code, then remove it. The catalog and the
skill's files answer from tests/offline.py."""

import re

import pytest
from playwright.sync_api import expect

from tests.browser.conftest import wait_until
from tests.browser.test_one_state import map_card

pytestmark = pytest.mark.browser

SKILL = "mcp-builder"


def test_read_more_shows_a_long_description_once(sample_page):
    page = sample_page
    page.get_by_role("link", name="Library", exact=True).click()
    page.get_by_role("button", name="Add plugins, skills or servers from the catalogs").click()
    panel = page.get_by_role("complementary", name="Details")
    panel.get_by_role("searchbox", name="Search catalogs").fill("mcp")
    panel.get_by_role("button", name="Search").click()
    panel.get_by_role("button", name=f"{SKILL} anthropics/skills 137.3K installs").click()
    item = page.get_by_role("region", name="Item details")
    about = item.locator("p", has_text="Guide for creating high-quality MCP")
    expect(about).to_have_text(re.compile(r"…$"))
    item.get_by_text("Read more").click()
    expect(about).to_have_count(1)
    expect(about).to_have_text(re.compile(r"\(MCP SDK\)\.$"))
    item.get_by_text("Read more").click()
    expect(about).to_have_text(re.compile(r"…$"))


def test_a_skill_from_the_catalog_is_added_to_claude_code_and_removed(sample_page, sample):
    page = sample_page
    skill_file = sample.home / f".claude/skills/{SKILL}/SKILL.md"
    assert not skill_file.exists()
    page.get_by_role("link", name="Library", exact=True).click()
    page.get_by_role("button", name="Add plugins, skills or servers from the catalogs").click()
    panel = page.get_by_role("complementary", name="Details")
    panel.get_by_role("searchbox", name="Search catalogs").fill("mcp")
    panel.get_by_role("button", name="Search").click()
    panel.get_by_role("button", name=f"{SKILL} anthropics/skills 137.3K installs").click()
    item = page.get_by_role("region", name="Item details")
    # The label, as a person clicks it: the box itself is drawn over.
    item.get_by_role("group", name="Add to").get_by_text("Claude Code", exact=True).click()
    expect(item.get_by_role("checkbox", name="Claude Code")).to_be_checked()
    item.get_by_role("button", name="Preview").click()
    dock = page.locator("#dock")
    expect(dock).to_contain_text(f"Add {SKILL} to Claude Code")
    assert not skill_file.exists()
    dock.get_by_role("button", name="Apply").click()
    expect(page.get_by_role("button", name="Undo")).to_be_visible()
    wait_until(skill_file.exists, 15)
    assert skill_file.read_text().startswith(f"---\nname: {SKILL}\n")
    # Remove it again, from its card on the Library's map, whose group the add has opened.
    panel.get_by_role("button", name="Close").click()
    card = map_card(page, SKILL)
    card.click()
    details = page.get_by_role("complementary", name="Details")
    details.get_by_role("button", name="Remove from Claude Code…").click()
    expect(dock).to_contain_text(f"Remove {SKILL} from Claude Code")
    dock.get_by_role("button", name="Apply").click()
    wait_until(lambda: not skill_file.parent.exists(), 15)
    # Its group is still open: the card is gone, not folded away.
    expect(map_card(page, "brandkit")).to_be_visible()
    expect(card).to_have_count(0)
