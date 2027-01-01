"""The top bar of the page: the search box and the project switch."""

import pytest
from playwright.sync_api import expect

pytestmark = pytest.mark.browser


@pytest.fixture
def narrow_tab(browser, demo):
    """A tab 800 px wide, with reduced motion."""
    context = browser.new_context(viewport={"width": 800, "height": 900}, reduced_motion="reduce")
    tab = context.new_page()
    tab.goto(demo.url)
    tab.locator(".search svg").wait_for()
    yield tab
    context.close()


@pytest.fixture
def phone_tab(browser, demo):
    """A tab 375 px wide, with reduced motion."""
    context = browser.new_context(viewport={"width": 375, "height": 800}, reduced_motion="reduce")
    tab = context.new_page()
    tab.goto(demo.url)
    tab.locator(".search svg").wait_for()
    yield tab
    context.close()


def gaps(page) -> dict:
    """The room around the search box's icon and "/", and how the project switch lines up.
    All four are measured at once in the page: the switch is drawn again as the project list
    comes in, and four separate reads could catch it between its old and new node."""
    box, icon, slash, where = page.evaluate(
        """() => [".search", ".search svg", ".search .kbd", ".where"].map((s) => {
            const r = document.querySelector(s).getBoundingClientRect();
            return { x: r.x, y: r.y, width: r.width, height: r.height };
        })"""
    )
    return {
        "left": icon["x"] - box["x"],
        "right": box["x"] + box["width"] - (slash["x"] + slash["width"]),
        "middle": where["y"] + where["height"] / 2 - (box["y"] + box["height"] / 2),
    }


def test_the_magnifier_and_slash_sit_ten_pixels_inside_the_box(page):
    g = gaps(page)
    assert abs(g["left"] - 10) <= 0.5 and abs(g["right"] - 10) <= 0.5
    assert abs(g["middle"]) <= 1  # the top bar still lines up


def test_the_chip_and_slash_keep_their_room_while_a_search_counts(page):
    page.evaluate("location.hash = '#gateway'")
    page.locator("#q").fill("docs")  # a Codex server of the demo sample (demo/sample.py)
    expect(page.locator("#find-chip")).not_to_be_empty()
    assert abs(gaps(page)["right"] - 10) <= 0.5


def test_at_800_px_the_search_box_keeps_its_room_and_the_page_does_not_scroll_sideways(narrow_tab):
    g = gaps(narrow_tab)
    assert abs(g["left"] - 10) <= 0.5 and abs(g["right"] - 10) <= 0.5
    assert narrow_tab.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_at_375_px_the_search_folds_into_its_loupe_and_opens_in_the_projects_row(phone_tab):
    tab = phone_tab
    expect(tab.locator(".where-name")).not_to_have_text("…")

    def boxes() -> dict:
        return tab.evaluate(
            """() => {
                const parts = { bar: "#topbar", search: ".search", input: "#q", where: "#where" };
                parts.name = ".where-name";
                return Object.fromEntries(Object.entries(parts).map(([key, s]) => {
                    const node = document.querySelector(s);
                    const r = node.getBoundingClientRect();
                    const cut = node.scrollWidth > node.clientWidth;
                    return [key, { x: r.x, y: r.y, width: r.width, height: r.height, cut }];
                }));
            }"""
        )

    def middle(box: dict) -> float:
        return box["y"] + box["height"] / 2

    folded = boxes()
    assert folded["search"]["width"] <= 40 and folded["input"]["width"] == 0
    assert abs(middle(folded["search"]) - middle(folded["where"])) <= 1
    expect(tab.locator(".where-word")).to_be_hidden()

    tab.locator(".search svg").click()
    expect(tab.locator("#q")).to_be_focused()
    opened = boxes()
    assert opened["search"]["width"] >= 150
    assert opened["bar"]["height"] == folded["bar"]["height"]
    assert not opened["name"]["cut"]

    tab.keyboard.type("docs")
    tab.evaluate("document.activeElement.blur()")
    expect(tab.locator("#q")).to_have_value("docs")
    assert boxes()["search"]["width"] >= 150

    tab.locator("#q").press("Escape")
    tab.evaluate("document.activeElement.blur()")
    expect(tab.locator("#q")).to_have_value("")
    assert boxes()["search"]["width"] <= 40
    assert tab.evaluate("document.documentElement.scrollWidth <= innerWidth")
