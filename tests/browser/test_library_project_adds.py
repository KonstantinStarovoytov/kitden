"""With a project picked, every add on the Library's map goes into that project and nothing asks:
Codex trusts atlas, so it can take brandkit there; a Codex plugin is for all projects only.
A plugin's skills go to a client that cannot install the plugin."""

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


def test_a_plugins_skills_go_to_a_client_that_cannot_install_it(page, demo):
    def places(root):
        return [root / folder / "skills/ui-components" for folder in (".claude", ".agents")]

    def tick(client):
        box = details(page).get_by_role("checkbox", name=re.compile(f"^{client}, "))
        box.click()
        expect(box).to_be_checked()

    everywhere = places(demo.home)
    in_atlas = places(demo.home / "work/atlas")
    dock = page.locator("#dock")
    undo = page.get_by_role("button", name="Undo")
    add_skills = details(page).get_by_role("button", name="Add skills to Claude Code or Codex…")

    follow(page, on_map("plugin:ui-kit@cursor-public"))
    opened(page, "ui-kit")
    add_skills.click()
    tick("Claude Code")
    dock.get_by_role("button", name="Apply", exact=True).click()
    expect(undo).to_be_visible()
    assert (everywhere[0] / "SKILL.md").is_file()
    assert not everywhere[1].exists()
    undo.click()
    wait_until(lambda: not everywhere[0].exists(), 15)
    expect(undo).to_have_count(0)

    atlas = project_id(page, demo, "atlas")
    follow(page, on_map("plugin:ui-kit@cursor-public", project=atlas))
    opened(page, "ui-kit")
    add_skills.click()
    tick("Claude Code")
    tick("Codex")
    dock.get_by_role("button", name="Show changes").first.click()
    review = page.get_by_role("complementary").filter(has_text="Review change")
    expect(review).to_contain_text("Adds to atlas only.")
    assert not any(place.exists() for place in in_atlas)
    dock.get_by_role("button", name="Apply all").click()
    expect(undo).to_be_visible()
    assert all((place / "SKILL.md").is_file() for place in in_atlas)
    assert not any(place.exists() for place in everywhere)
    undo.click()
    wait_until(lambda: not any(place.exists() for place in in_atlas), 15)
    expect(undo).to_have_count(0)

    page.locator(".map .block.part").filter(has_text="ui-components").click()
    opened(page, "ui-components")
    details(page).get_by_role("button", name="Add to Claude Code or Codex…").click()
    tick("Codex")
    dock.get_by_role("button", name="Apply", exact=True).click()
    expect(undo).to_be_visible()
    assert (in_atlas[1] / "SKILL.md").is_file()
    assert not in_atlas[0].exists()
    assert not any(place.exists() for place in everywhere)
