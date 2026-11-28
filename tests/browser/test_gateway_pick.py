"""Flow 22: Gateway tools picked in a server's Details, through the pick module Context shares.
Cmd or Ctrl and a click picks a tool, Escape lets the pick go, and a drag across rows picks the
rows it crosses; the click that ends the drag picks nothing more. The bar comes in over the
rows when the first is picked, so the rows move down while the drag goes on. The medium sample's
"files" server has four tools."""

import re

import pytest
from playwright.sync_api import expect

from tests.browser.test_limit_line import center
from tests.browser.test_one_state import list_row

pytestmark = pytest.mark.browser


def test_cmd_click_and_a_drag_pick_gateway_tools(page, demo):
    page.evaluate("location.hash = '#gateway?view=list'")
    list_row(page, "files").click()
    details = page.get_by_role("complementary", name="Details")
    rows = details.locator(".sw-row:not(.whole)")
    expect(rows).to_have_count(4)
    bar = details.locator(".sw-picked")
    rows.nth(0).locator(".sw-name").click(modifiers=["ControlOrMeta"])
    rows.nth(1).locator(".sw-name").click(modifiers=["ControlOrMeta"])
    expect(bar).to_contain_text("2 selected")
    page.keyboard.press("Escape")
    expect(bar).to_have_count(0)
    expect(details).to_be_visible()
    x0, y0 = center(rows.nth(0).locator(".sw-name"))
    x1, y1 = center(rows.nth(1).locator(".sw-name"))
    page.mouse.move(x0, y0)
    page.mouse.down()
    page.mouse.move(x1, y1, steps=4)
    # The bar comes in over the rows once one is picked, so the third row is read where it is now.
    expect(bar).to_be_visible()
    x2, y2 = center(rows.nth(2).locator(".sw-name"))
    page.mouse.move(x2, y2, steps=4)
    page.mouse.up()
    expect(bar).to_contain_text("3 selected")
    page.wait_for_timeout(200)
    expect(details.locator(".sw-row.picked")).to_have_count(3)
    expect(bar).to_contain_text(re.compile(r"^3 selected"))
