"""Flow 23: a gateway server's Details say how many of its tools were called and since when, mark
a tool that is on and never called "not used", and turn those off with one button. The medium
sample's "tracker" has counted since 2 Oct 2026 (more than 14 days before any day this runs):
list_issues has calls, create_issue is on with none, and export_report is off (strict mode)."""

import pytest
from playwright.sync_api import expect

from kitden.gateways import data_dir
from kitden.local_gateway.settings import SETTINGS_FILE, load_settings
from tests.browser.conftest import wait_until
from tests.browser.test_one_state import list_row

pytestmark = pytest.mark.browser


def test_the_tools_nobody_calls_turn_off_together(page, demo):
    settings = data_dir(demo.home) / SETTINGS_FILE
    page.evaluate("location.hash = '#gateway?view=list'")
    list_row(page, "tracker").click()
    details = page.get_by_role("complementary", name="Details")
    expect(details.locator("dt:text-is('Calls') + dd")).to_have_text("1 of 2 tools · since 2 Oct")
    rows = details.locator(".sw-row:not(.whole)")
    expect(rows).to_have_count(3)
    create = rows.filter(has_text="create_issue")
    expect(create.locator("small").first).to_have_text("May write · not used")
    # Called, and off: neither says "not used".
    expect(rows.filter(has_text="list_issues")).not_to_contain_text("not used")
    expect(rows.filter(has_text="export_report")).not_to_contain_text("not used")
    button = details.get_by_role("button", name="Turn off 1 not used")
    expect(button).to_be_visible()
    # Picked tools hide the button; letting the pick go brings it back.
    rows.filter(has_text="list_issues").locator(".sw-name").click(modifiers=["ControlOrMeta"])
    expect(details.locator(".sw-picked")).to_contain_text("1 selected")
    expect(button).to_be_hidden()
    page.keyboard.press("Escape")
    expect(button).to_be_visible()
    before = settings.read_bytes()
    button.click()
    # One row in the preview: the bar offers Apply and Cancel, not Apply all.
    dock = page.locator("#dock")
    apply = dock.get_by_role("button", name="Apply", exact=True)
    expect(apply).to_be_visible()
    expect(dock.get_by_role("button", name="Cancel", exact=True)).to_be_visible()
    expect(dock).to_contain_text("Turn off 1 tool of tracker in all projects")
    # A preview: nothing written before Apply.
    assert settings.read_bytes() == before
    apply.click()
    expect(page.get_by_role("button", name="Undo")).to_be_visible()
    wait_until(
        lambda: (
            load_settings(demo.home)["rules"]["global"]["tracker"]["tools"].get("create_issue")
            == "off"
        ),
        15,
    )
    expect(create.get_by_role("switch")).to_have_attribute("aria-checked", "false")
    expect(create.locator("small").first).to_have_text("May write")
    expect(details.get_by_role("button", name="Turn off 1 not used")).to_have_count(0)
