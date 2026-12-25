"""Focus after Details close on the Library's map."""

import pytest
from playwright.sync_api import expect

from tests.browser.test_one_state import map_card

pytestmark = pytest.mark.browser


@pytest.fixture
def demo_size():
    return "medium"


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
