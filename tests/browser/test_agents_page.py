"""Let agents read this setup: Add and Remove keep one name, the row says what comes or goes with
the entry, and an added entry can be removed there (round 3, A7; round 4, R4C-2)."""

import pytest
from playwright.sync_api import expect

pytestmark = pytest.mark.browser


def test_add_and_remove_say_all_they_do_in_one_name(page, demo):
    page.get_by_role("link", name="Let agents read this setup").click()
    page.get_by_role("button", name="Add…").first.click()
    dock = page.locator("#dock")
    # The entry is the gateway's: the row has the name the review, the toast and Changes give it,
    # and says what comes with it.
    expect(dock).to_contain_text("Connect Cursor to the gateway")
    expect(dock).to_contain_text("Cursor gets the Kitden gateway's")
    expect(dock).to_contain_text("Kitden's own read of your setup")
    dock.get_by_role("button", name="Apply").click()
    expect(page.get_by_role("button", name="Undo")).to_be_visible()
    expect(page.locator("body")).to_contain_text("Connected Cursor to the gateway")
    remove = page.locator("#main").get_by_role("button", name="Remove…").first
    expect(remove).to_be_visible()
    remove.click()
    expect(dock).to_contain_text("from the gateway")
    expect(dock).to_contain_text("loses the Kitden gateway's")
