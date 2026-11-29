"""Let agents read this setup: Add says what it does, and an added entry can be removed there
(round 3, A7)."""

import pytest
from playwright.sync_api import expect

pytestmark = pytest.mark.browser


def test_add_says_what_it_does_and_the_added_entry_can_be_removed(page, demo):
    page.get_by_role("link", name="Let agents read this setup").click()
    page.get_by_role("button", name="Add…").first.click()
    dock = page.locator("#dock")
    expect(dock).to_contain_text("agent read this setup")
    # The same entry is the gateway's, but this page does not connect a gateway.
    expect(dock).not_to_contain_text("to the gateway")
    dock.get_by_role("button", name="Apply").click()
    expect(page.get_by_role("button", name="Undo")).to_be_visible()
    remove = page.locator("#main").get_by_role("button", name="Remove…").first
    expect(remove).to_be_visible()
    remove.click()
    expect(dock).to_contain_text("agent reading this setup")
