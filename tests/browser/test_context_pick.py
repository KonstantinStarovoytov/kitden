"""Flow 21: several skills picked on Context, as a person does it. Cmd or Ctrl and a click, Shift
and a click, Shift+Space or a drag across pills picks them; a bar says how many, and Turn off adds
one row per skill to the preview, applied together and undone together. A plain click still opens
Details. The medium sample's "Your skills": brandkit, release-notes and shared-style."""

import re

import pytest
from playwright.sync_api import expect

from tests.browser.conftest import SETTINGS, change_states, wait_until
from tests.browser.test_limit_line import center, open_context

pytestmark = pytest.mark.browser

OWN = '.ctx-group[data-group="own"]'
MOD = "ControlOrMeta"


def bar(page):
    return page.locator(".ctx-picked")


def picked(page) -> list[str]:
    return page.locator(".ctx-pill.picked").evaluate_all("(n) => n.map((p) => p.dataset.skill)")


def details_open(page) -> bool:
    return page.evaluate("document.querySelector('#drawer').classList.contains('open')")


def boxes(page) -> list[tuple[float, float, float, float]]:
    """Where every pill of the groups is now, in the window."""
    return page.locator(".ctx-group .ctx-pill").evaluate_all(
        "(n) => n.map((p) => { const r = p.getBoundingClientRect();"
        " return [r.x, r.y, r.width, r.height]; })"
    )


def same(a, b) -> bool:
    return len(a) == len(b) and all(
        abs(x - y) <= 0.5
        for one, two in zip(a, b, strict=True)
        for x, y in zip(one, two, strict=True)
    )


def test_a_drag_from_a_pill_picks_what_it_crosses_and_opens_no_details(page, demo):
    open_context(page)
    pills = page.locator(f"{OWN} .ctx-pill")
    expect(pills).to_have_count(3)
    pills.first.scroll_into_view_if_needed()
    x0, y0 = center(pills.nth(0))
    x2, y2 = center(pills.nth(2))
    page.mouse.move(x0, y0)
    page.mouse.down()
    page.mouse.move((x0 + x2) / 2, y0 + 2, steps=4)
    page.mouse.move(x2, y2, steps=4)
    page.mouse.up()
    expect(page.locator(f"{OWN} .ctx-pill.picked")).to_have_count(3)
    expect(bar(page)).to_contain_text("3 selected")
    assert not details_open(page)
    expect(page.locator(".sw-marquee")).to_have_count(0)


def test_cmd_click_and_shift_click_pick_and_a_plain_click_opens_details(page, demo):
    open_context(page)
    pills = page.locator(f"{OWN} .ctx-pill")
    pills.nth(0).click(modifiers=[MOD])
    expect(bar(page)).to_contain_text("1 selected")
    pills.nth(2).click(modifiers=["Shift"])
    expect(bar(page)).to_contain_text("3 selected")
    assert picked(page) == ["brandkit", "release-notes", "shared-style"]
    assert not details_open(page)
    page.locator('.ctx-pill[data-skill="dataviz"]').click()
    wait_until(lambda: details_open(page))
    expect(page.get_by_role("complementary", name="Details")).to_contain_text("dataviz")
    assert len(picked(page)) == 3


def test_shift_space_picks_from_the_keyboard_and_escape_lets_go(page, demo):
    open_context(page)
    pill = page.locator(f'{OWN} .ctx-pill[data-skill="release-notes"]')
    pill.scroll_into_view_if_needed()
    pill.focus()
    top = page.evaluate("document.querySelector('#content').scrollTop")
    page.keyboard.press("Shift+Space")
    expect(pill).to_have_class(re.compile(r"\bpicked\b"))
    expect(bar(page)).to_contain_text("1 selected")
    page.wait_for_timeout(300)
    assert not details_open(page)
    assert page.evaluate("document.querySelector('#content').scrollTop") == top
    page.keyboard.press("Escape")
    expect(page.locator(".ctx-pill.picked")).to_have_count(0)
    expect(bar(page)).to_be_hidden()
    # Space alone is the pill's own press: Details open.
    pill.focus()
    page.keyboard.press("Space")
    wait_until(lambda: details_open(page))


def test_picking_and_clearing_leave_every_pill_where_it_was(page, demo):
    open_context(page)
    pill = page.locator(f'{OWN} .ctx-pill[data-skill="brandkit"]')
    for place in ("start", "center"):
        page.locator(OWN).evaluate(f"(n) => n.scrollIntoView({{ block: '{place}' }})")
        page.wait_for_timeout(300)
        before = boxes(page)
        pill.click(modifiers=[MOD])
        expect(bar(page)).to_contain_text("1 selected")
        assert same(boxes(page), before), place
        bar(page).get_by_role("button", name="Clear").click()
        expect(bar(page)).to_be_hidden()
        assert same(boxes(page), before), place


def test_turn_off_two_skills_is_one_apply_and_one_undo(page, demo):
    before = SETTINGS(demo).read_bytes()
    open_context(page)
    previews = []
    page.on("request", lambda r: previews.append(r.url) if "/api/batch/preview" in r.url else None)
    page.locator(f'{OWN} .ctx-pill[data-skill="brandkit"]').click(modifiers=[MOD])
    page.locator(f'{OWN} .ctx-pill[data-skill="shared-style"]').click(modifiers=[MOD])
    expect(bar(page)).to_contain_text("2 selected")
    bar(page).get_by_role("button", name="Turn off").click()
    dock = page.locator("#dock")
    expect(dock.get_by_role("button", name="Apply all")).to_be_visible()
    assert len(previews) == 1
    for name in ("brandkit", "shared-style"):
        expect(page.locator(f'.ctx-pill[data-skill="{name}"]')).to_contain_text("in preview")
    dock.get_by_role("button", name="Apply all").click()
    undo = page.get_by_role("button", name="Undo")
    expect(undo).to_be_visible()
    for name in ("brandkit", "shared-style"):
        expect(page.locator(f'.ctx-pill.off[data-skill="{name}"]')).to_be_visible()
    # One change on Changes, with both skills in it.
    assert len(change_states(page, demo)) == 1
    undo.click()
    wait_until(lambda: SETTINGS(demo).read_bytes() == before, seconds=10)
    wait_until(lambda: change_states(page, demo) == ["undone"], 10)
    for name in ("brandkit", "shared-style"):
        expect(page.locator(f'.ctx-pill.off[data-skill="{name}"]')).to_have_count(0)
