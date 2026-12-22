"""Flow 22: Gateway tools picked in a server's Details, through the pick module Context shares.
Cmd or Ctrl and a click picks a tool, Escape lets the pick go, and a drag across rows picks the
rows it crosses; the click that ends the drag picks nothing more. The pick's bar takes the place
of the head over the list, so no row moves when it comes or goes. The medium sample's "files"
server has four tools."""

import re

import pytest
from playwright.sync_api import expect

from tests.browser.test_limit_line import center
from tests.browser.test_one_state import list_row

pytestmark = pytest.mark.browser


def files_tools(page):
    """The Details of "files" on the Gateway: the panel, its tool rows and the pick's bar."""
    page.evaluate("location.hash = '#gateway?view=list'")
    list_row(page, "files").click()
    details = page.get_by_role("complementary", name="Details")
    rows = details.locator(".sw-row:not(.whole)")
    expect(rows).to_have_count(4)
    return details, rows, details.locator(".sw-picked")


def test_cmd_click_and_a_drag_pick_gateway_tools(page, demo):
    details, rows, bar = files_tools(page)
    rows.nth(0).locator(".sw-name").click(modifiers=["ControlOrMeta"])
    rows.nth(1).locator(".sw-name").click(modifiers=["ControlOrMeta"])
    expect(bar).to_contain_text("2 selected")
    page.keyboard.press("Escape")
    expect(bar).to_be_hidden()
    expect(details).to_be_visible()
    # One straight drag from the first row to the third picks the three it crosses. All three are
    # in view first: past the panel's edge the browser scrolls the list under the pointer.
    rows.nth(2).scroll_into_view_if_needed()
    x0, y0 = center(rows.nth(0).locator(".sw-name"))
    x2, y2 = center(rows.nth(2).locator(".sw-name"))
    page.mouse.move(x0, y0)
    page.mouse.down()
    page.mouse.move(x2, y2, steps=8)
    page.mouse.up()
    expect(bar).to_contain_text("3 selected")
    page.wait_for_timeout(200)
    expect(details.locator(".sw-row.picked")).to_have_count(3)
    expect(bar).to_contain_text(re.compile(r"^3 selected"))


def test_the_first_pick_and_clear_move_no_row(page, demo):
    details, rows, bar = files_tools(page)
    head = details.get_by_role("heading", name="Tools · All projects")
    expect(head).to_be_visible()
    every = details.locator(".sw-row")

    def places():
        return [every.nth(i).bounding_box() for i in range(every.count())]

    def same(now, before):
        for one, other in zip(now, before, strict=True):
            for side in ("x", "y", "width", "height"):
                assert abs(one[side] - other[side]) <= 0.5, (side, one, other)

    # The pointer goes to the row first: the panel has come to rest and scrolled the row in.
    rows.nth(0).locator(".sw-name").hover()
    before = places()
    rows.nth(0).locator(".sw-name").click(modifiers=["ControlOrMeta"])
    expect(bar).to_contain_text("1 selected")
    same(places(), before)
    bar.get_by_role("button", name="Clear").click()
    expect(bar).to_be_hidden()
    expect(head).to_be_visible()
    same(places(), before)


def test_the_bar_stays_in_view_when_the_panel_scrolls(page, demo):
    # A short window, so the panel has more than it shows.
    page.set_viewport_size({"width": 1280, "height": 430})
    details, rows, bar = files_tools(page)
    rows.nth(0).locator(".sw-name").click(modifiers=["ControlOrMeta"])
    expect(bar).to_contain_text("1 selected")
    details.evaluate("(n) => { n.scrollTop = n.scrollHeight; }")
    page.wait_for_timeout(100)
    panel, slot, last = details.bounding_box(), bar.locator("..").bounding_box(), rows.nth(3)
    assert panel and slot
    # The bar's line is at the panel's top edge, with no room over it for a row to show.
    assert abs(slot["y"] - panel["y"]) <= 1.5, (slot, panel)
    expect(bar).to_be_in_viewport()
    expect(last).to_be_in_viewport()
