"""The main menu in a narrow window, where the rail is a row of icons on top."""

from itertools import pairwise

import pytest

from tests.browser.conftest import new_tab, wait_until

pytestmark = pytest.mark.browser

ROLL = """async (value) => {
    const { rollTo } = await import('/static/js/motion.js');
    rollTo(document.querySelector('#nav-attention'), value);
}"""

# How far the mark is from the active link: the largest gap of its four sides.
MARK_OFF = """() => {
    const a = document.querySelector('.nav a[aria-current="page"]').getBoundingClientRect();
    const b = document.querySelector('.nav > .ink').getBoundingClientRect();
    const sides = ['left', 'right', 'top', 'bottom'];
    return Math.max(...sides.map((side) => Math.abs(a[side] - b[side])));
}"""

LINKS = """() => [...document.querySelectorAll(".nav a")].map((a) => {
    const { left, right, width } = a.getBoundingClientRect();
    return { left, right, width };
})"""


@pytest.fixture
def row(browser, demo):
    """A tab 800 px wide on the demo's Library, so the active link sits right of Overview."""
    context = browser.new_context(viewport={"width": 800, "height": 700})
    tab, _ = new_tab(context, demo.url + "#library")
    tab.locator('.nav a[aria-current="page"]').wait_for()
    # The demo's own count comes with the Overview's data; the test changes it only after that.
    wait_until(lambda: tab.locator("#nav-attention").inner_text().strip() != "", seconds=10)
    yield tab
    context.close()


def set_count(tab, value: str) -> None:
    """Change the Overview count the way the page does (motion.js rollTo)."""
    tab.evaluate(ROLL, value)


@pytest.mark.parametrize("values", [["3", ""], ["", "9", "10"], ["10", "9"]])
def test_the_mark_stays_on_its_link_when_the_count_changes(row, values):
    for value in values:
        set_count(row, value)
        row.wait_for_timeout(600)  # the old value goes after 140 ms, the mark glides in 300 ms
        wait_until(lambda: row.evaluate(MARK_OFF) <= 0.5, seconds=2)


def test_the_icons_are_spaced_evenly_with_no_count(row):
    set_count(row, "")
    row.wait_for_timeout(400)
    links = row.evaluate(LINKS)
    widths = [link["width"] for link in links]
    gaps = [b["left"] - a["right"] for a, b in pairwise(links)]
    assert max(widths) - min(widths) <= 0.5, widths
    assert max(gaps) - min(gaps) <= 0.5, gaps
