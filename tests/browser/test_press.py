"""A press on the page is not lost: a read that ends while the button is held draws after the click,
and a page change stops taking presses once the old page is gone."""

import pytest
from playwright.sync_api import expect

from tests.browser.conftest import origin, wait_until
from tests.browser.test_library_address import settled
from tests.browser.test_page_change import SET_HASH, change_is_over

pytestmark = pytest.mark.browser

ADD = '#main [data-focus="add:plugins"]'


@pytest.mark.parametrize("read", ["library-list", "library-map", "overview"])
def test_a_read_that_ends_during_a_press_draws_after_the_click(page, demo, read):
    page.evaluate("location.hash = '#library'")
    add = page.locator(ADD)
    expect(add).to_be_visible()
    settled(page)
    projects = page.request.get(f"{origin(demo)}/api/projects").json()
    atlas = next(p["id"] for p in projects if p["path"].endswith("/work/atlas"))
    held: list = []
    holding = True
    page.route(
        f"**/api/{read}?*",
        lambda route: held.append(route) if holding else route.continue_(),
    )
    page.evaluate(f"location.hash = '#library?project={atlas}'")
    expect(page.locator("#where-picked")).to_have_text("atlas")
    # The other reads end and draw; the held one is all that is left.
    page.wait_for_timeout(1000)
    assert held
    add.evaluate("n => { n.dataset.old = '1'; }")
    add.hover()
    page.mouse.down()
    holding = False
    for route in held:
        route.continue_()
    page.wait_for_timeout(700)
    # The answer is in, and the pressed button is still the one on the page.
    expect(page.locator(f"{ADD}[data-old]")).to_have_count(1)
    page.mouse.up()
    drawer = page.locator("#drawer")
    expect(drawer.get_by_role("heading", name="Add a plugin or skill")).to_be_visible()
    # Then the page draws with the answer.
    expect(page.locator(f"{ADD}[data-old]")).to_have_count(0)
    expect(page.locator("#main")).not_to_have_attribute("aria-busy", "true")


# The parts of a page change that run an animation, in each of its first 20 frames.
PARTS = """async () => {
  const seen = new Set();
  for (let frame = 0; frame < 20; frame++) {
    await new Promise(requestAnimationFrame);
    for (const a of document.getAnimations()) {
      const part = a.effect.pseudoElement;
      if (part && part.startsWith('::view-transition')) seen.add(part);
    }
  }
  return [...seen].sort();
}"""


@pytest.mark.parametrize("to", ["#gateway", "#library", "#context"])
def test_a_page_change_runs_only_what_moves(page, to):
    """While a page change runs the browser sends every press to it: a part that shows nothing
    must not keep it going."""
    if not page.evaluate("'startViewTransition' in document"):
        pytest.skip("this engine runs no view transitions")
    page.evaluate(SET_HASH, to)
    parts = page.evaluate(PARTS)
    assert "::view-transition-old(page)" in parts, parts
    assert "::view-transition-group(root)" not in parts, parts
    wait_until(lambda: change_is_over(page))
