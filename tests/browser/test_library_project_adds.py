"""With a project picked, every add on the Library's map goes into that project and nothing asks:
Codex trusts atlas, so it can take brandkit there; a Codex plugin is for all projects only."""

import re

import pytest
from playwright.sync_api import expect

from tests.browser.conftest import wait_until
from tests.browser.test_library_address import follow, on_map, opened
from tests.browser.test_library_compare import details
from tests.browser.test_one_state import project_id

pytestmark = pytest.mark.browser


def test_an_add_in_a_project_goes_into_it(page, demo):
    there = demo.home / "work/atlas/.agents/skills/brandkit"
    everywhere = demo.home / ".agents/skills/brandkit"
    atlas = project_id(page, demo, "atlas")
    follow(page, on_map("skill:brandkit", project=atlas))
    opened(page, "brandkit")
    details(page).get_by_role("button", name="Add to Codex…").click()
    details(page).get_by_role("checkbox", name=re.compile("^Codex, ")).click()
    dock = page.locator("#dock")
    dock.get_by_role("button", name="Show changes").click()
    review = page.get_by_role("complementary").filter(has_text="Review change")
    expect(review).to_contain_text("Adds to atlas only.")
    assert not there.exists()

    dock.get_by_role("button", name="Apply").click()
    undo = page.get_by_role("button", name="Undo")
    expect(undo).to_be_visible()
    assert (there / "SKILL.md").is_file()
    assert not everywhere.exists()
    undo.click()
    wait_until(lambda: not there.exists(), 15)
    assert not everywhere.exists()

    follow(page, on_map("plugin:superpowers@demo-market", project=atlas))
    opened(page, "superpowers")
    expect(details(page)).to_contain_text("Codex plugins are for all projects.")
    expect(details(page).get_by_role("button", name=re.compile("^Add to"))).to_have_count(0)
