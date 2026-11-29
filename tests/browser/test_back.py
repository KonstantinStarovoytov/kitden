"""The browser's Back to the first page, whose address has no #place, opens the Overview."""

import pytest
from playwright.sync_api import expect

pytestmark = pytest.mark.browser


def test_back_to_the_first_page_opens_the_overview(page, demo):
    main = page.get_by_role("main")
    expect(main.get_by_role("heading", level=1)).to_have_text("Overview")
    page.locator('.nav a[data-view="library"]').click()
    expect(main.get_by_role("heading", level=1)).to_have_text("Library")
    page.go_back()
    expect(main.get_by_role("heading", level=1)).to_have_text("Overview")
    expect(page.locator('.nav a[data-view="overview"]')).to_have_attribute("aria-current", "page")
