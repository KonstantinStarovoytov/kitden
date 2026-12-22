"""A project rule only describes calls through the gateway. The medium sample
also has a direct entry named files. A cancelled preview must leave both alone."""

import pytest
from playwright.sync_api import expect

from kitden.gateways import data_dir
from kitden.local_gateway.settings import SETTINGS_FILE
from tests.browser.test_one_state import project_id

pytestmark = pytest.mark.browser


def test_project_tool_scope_and_cancel(page, demo):
    atlas = project_id(page, demo, "atlas")
    settings = data_dir(demo.home) / SETTINGS_FILE
    before = settings.read_bytes()
    page.evaluate(f"location.hash = '#gateway?view=map&project={atlas}'")
    expect(page.locator("#where-picked")).to_have_text("atlas")
    page.locator('[data-focus="block:held:kitden:files"]').click()
    # The server's Details take the focus as they come: a key pressed just before goes to them.
    details = page.get_by_role("complementary", name="Details")
    expect(details).to_contain_text("Tools · atlas")
    write = page.locator('[data-focus="block:tool:files/write_file"]')
    write.press("Enter")
    expect(details).to_contain_text("can't call this tool through Kitden in atlas")
    page.keyboard.press("Escape")
    expect(write).to_be_focused()

    page.locator('[data-focus="block:tool:files/read_file"]').press("Enter")
    details.get_by_role("button", name="Turn off in atlas…", exact=True).click()
    dock = page.locator("#dock")
    expect(dock).to_contain_text("read_file")
    expect(dock).to_contain_text("atlas")
    expect(dock).to_contain_text("Claude Code and Codex: Off through Kitden.")
    assert settings.read_bytes() == before
    dock.get_by_role("button", name="Cancel", exact=True).click()
    expect(dock).not_to_contain_text("read_file")
    assert settings.read_bytes() == before
