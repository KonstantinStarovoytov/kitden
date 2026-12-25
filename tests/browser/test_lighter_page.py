"""Round 3, session C: focus after Details close, in the Library's List and on its map (02-R12 did
not reproduce on the medium sample; these keep it so)."""

import pytest
from playwright.sync_api import expect

from tests.browser.test_one_state import map_card

pytestmark = pytest.mark.browser


@pytest.fixture
def demo_size():
    return "medium"


def test_escape_gives_focus_back_to_the_row_not_to_its_add_cell(page, demo):
    # 02-R12: Esc closed Details and focus went to the row's "+" cell; Enter there would add.
    page.evaluate("location.hash = '#library?kind=plugin&view=list'")
    row = page.locator('[role="row"][data-row]').filter(has=page.locator("button.add")).first
    expect(row).to_be_visible()
    key = row.get_attribute("data-focus")
    row.focus()
    page.keyboard.press("Enter")
    expect(page.locator("#drawer")).to_be_visible()
    page.keyboard.press("Escape")
    focused = page.evaluate("document.activeElement.dataset.focus || ''")
    assert focused == key


def test_escape_gives_focus_back_to_the_card(page, demo):
    page.evaluate("location.hash = '#library'")
    page.get_by_role("button", name="Open demo-market").click()
    card = map_card(page, "superpowers")
    key = card.get_attribute("data-focus")
    card.click()
    expect(page.locator("#drawer")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator("#drawer")).to_be_hidden()
    assert page.evaluate("document.activeElement.dataset.focus || ''") == key
