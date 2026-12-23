"""The Library map's open item in the address: another address followed and another page opened
let the item go, and neither writes it into an entry that is not its own."""

import re
from contextlib import contextmanager

import pytest
from playwright.sync_api import expect

from tests.browser.conftest import new_tab, turn_off, wait_until
from tests.browser.test_library_compare import (
    ACTIVE,
    OPEN,
    PLUGIN,
    SELECTED,
    client,
    details,
    pair_card,
    settled,
)
from tests.browser.test_one_state import project_id

pytestmark = pytest.mark.browser

MAP = "**/api/library-map*"
LIST = "**/api/library-list*"
CODEX = "sel=client%3Acodex"
GROUP = '.ctx-group[data-group="plugin:superpowers@demo-market"]'


def address(page) -> str:
    return page.evaluate("location.hash")


def rail(page, name: str) -> None:
    page.get_by_role("link", name=name, exact=True).click()


def open_map(page) -> None:
    """The Library's map by the rail, once it stands still (the Overview has client blocks too)."""
    rail(page, "Library")
    wait_until(lambda: address(page) == "#library")
    expect(client(page, "codex")).to_be_visible()
    settled(page)


def context_client(page, name: str):
    chips = page.get_by_role("main").get_by_role("group", name="Client")
    return chips.get_by_role("button", name=name)


def card(page):
    return page.get_by_role("button", name=re.compile(rf"^{PLUGIN}, "))


@contextmanager
def held(page, *urls: str):
    """The reads of `urls` wait until the block ends; it gives the ones that wait."""
    waiting: list = []
    free: list = []

    def hold(route) -> None:
        if free:
            route.continue_()
        else:
            waiting.append(route)

    for url in urls:
        page.route(url, hold)
    yield waiting
    free.append(True)
    for route in waiting:
        route.continue_()


def wait_held(page, waiting: list) -> None:
    """A read waits. wait_for_timeout lets the page's requests come in; a plain sleep does not."""
    for _ in range(100):
        if waiting:
            return
        page.wait_for_timeout(50)
    raise AssertionError("no read came")


def test_leaving_the_map_leaves_context_its_client(page, demo, browser):
    page.evaluate("location.hash = '#context'")
    chips = page.get_by_role("main").get_by_role("group", name="Client")
    pressed = chips.locator('[aria-pressed="true"]')
    expect(pressed).to_have_count(1)
    first = pressed.get_attribute("aria-label")
    assert first not in (None, "Codex", "Cursor")
    context_client(page, "Cursor").click()
    expect(context_client(page, "Cursor")).to_have_attribute("aria-pressed", "true")
    rail(page, "Library")
    client(page, "codex").click()
    wait_until(lambda: CODEX in address(page))
    # A plain visit: Context opens as `#context` does.
    rail(page, "Context")
    expect(context_client(page, first)).to_have_attribute("aria-pressed", "true")
    assert address(page) == "#context"
    # Each entry left keeps its own item.
    page.go_back()
    wait_until(lambda: address(page).startswith("#library"))
    assert CODEX in address(page)
    page.go_back()
    wait_until(lambda: address(page).startswith("#context"))
    assert "sel=client%3Acursor" in address(page)
    expect(context_client(page, "Cursor")).to_have_attribute("aria-pressed", "true")

    # The Library's map cannot be read from the start: the visit still brings no item.
    context = browser.new_context(viewport={"width": 1280, "height": 800})
    context.route(MAP, lambda route: route.fulfill(status=500, json={"error": "offline"}))
    tab, _ = new_tab(context, f"{demo.url}#context?sel=client:codex")
    expect(context_client(tab, "Codex")).to_have_attribute("aria-pressed", "true")
    rail(tab, "Library")
    retry = tab.get_by_role("main").get_by_role("button", name="Retry")
    expect(retry).to_be_visible()
    assert address(tab) == "#library"
    context.unroute(MAP)
    retry.click()
    tab.get_by_role("button", name="Open demo-market").click()
    card(tab).click()
    details(tab).get_by_role("button", name=re.compile(r"^Show in Context")).first.click()
    # The link names its own client.
    wait_until(lambda: address(tab).startswith("#context"))
    assert "sel=client%3Aclaude_code" in address(tab)
    expect(context_client(tab, "Claude Code")).to_have_attribute("aria-pressed", "true")
    expect(tab.locator(GROUP).locator(".ctx-gtoggle")).to_be_focused()
    context.close()


# Every address the page writes, so one that shows for a moment only is seen too.
NOTE_WRITES = """() => {
  window.written = [];
  for (const name of ["pushState", "replaceState"]) {
    const write = history[name].bind(history);
    history[name] = (data, title, hash) => { window.written.push(hash); write(data, title, hash); };
  }
}"""


def test_a_followed_address_stays_as_it_is(page, demo):
    atlas = project_id(page, demo, "atlas")
    drawer = page.locator("#drawer")
    open_map(page)
    page.evaluate(NOTE_WRITES)

    def edit(to: str):
        return lambda: page.evaluate("(to) => { location.hash = to; }", to)

    def back() -> None:
        page.evaluate("history.back()")

    def forward() -> None:
        page.evaluate("history.forward()")

    def as_it_was(to: str) -> None:
        assert address(page) == to
        assert set(page.evaluate("window.written")) <= {to}

    def move(step, to: str) -> None:
        """Go to `to`, another project's address: the old Details are gone while it is read."""
        page.evaluate("window.written = []")
        expect(drawer).to_have_class(OPEN)
        with held(page, MAP, LIST) as waiting:
            step()
            wait_held(page, waiting)
            assert not OPEN.search(drawer.get_attribute("class") or "")
            page.wait_for_timeout(200)
            as_it_was(to)
        expect(page.get_by_role("main")).not_to_have_attribute("aria-busy", "true")

    def map_is_in() -> None:
        expect(client(page, "codex")).to_be_visible()
        settled(page)

    pair = "#library?view=map&compare=claude_code,codex"
    other = f"#library?view=map&project={atlas}"
    in_list = "#library?kind=plugin&view=list&sel=plugin%3Asuperpowers%40demo-market"
    edit("#library?view=map")()
    client(page, "claude_code").click()
    client(page, "codex").click()
    pair_card(page, ("claude_code", "codex"))
    assert address(page) == pair

    # Edited addresses.
    move(edit(other), other)
    map_is_in()
    as_it_was(other)
    client(page, "codex").click()
    other += f"&{CODEX}"
    wait_until(lambda: address(page) == other)
    move(edit(in_list), in_list)
    expect(details(page).get_by_role("heading", level=1)).to_have_text(PLUGIN)
    as_it_was(in_list)

    # Back, then Forward, each with Details open.
    move(back, other)
    map_is_in()
    as_it_was(other)
    page.locator('[data-focus="block:group:marketplace:demo-market"]').click()
    client(page, "codex").click()
    wait_until(lambda: address(page) == other)
    move(back, pair)
    map_is_in()
    as_it_was(pair)
    for name in ("claude_code", "codex"):
        expect(client(page, name)).to_have_class(SELECTED)
    card(page).click()
    expect(details(page).get_by_role("heading", level=1)).to_have_text(PLUGIN)
    move(forward, other)
    map_is_in()
    as_it_was(other)

    # A card opened under a filter belongs to that entry only.
    bare, kind = "#library", "#library?task=code-review"
    edit(bare)()
    map_is_in()
    edit(kind)()
    expect(page.locator(".filter-chip")).to_be_visible()
    settled(page)
    page.locator('[data-focus^="block:item:"]').first.click()
    for step, to in ((back, bare), (forward, kind)):
        page.evaluate("window.written = []")
        step()
        wait_until(lambda to=to: address(page) == to)
        expect(details(page)).to_be_hidden()
        map_is_in()
        as_it_was(to)
        expect(page.locator(".map .block.selected")).to_have_count(0)


def test_a_redraw_of_the_map_keeps_the_focus(page, demo):
    open_map(page)
    rescan = page.locator("#rescan")
    with held(page, MAP) as waiting:
        rescan.click()
        wait_held(page, waiting)
        client(page, "codex").focus()
        assert page.evaluate(ACTIVE) == "block:client:codex"
        page.evaluate(
            "() => { window.draws = 0; new MutationObserver(() => { window.draws += 1; })"
            ".observe(document.querySelector('#main'), { childList: true }); }"
        )
    page.wait_for_function("() => window.draws > 0")
    expect(rescan).not_to_have_attribute("aria-busy", "true")
    assert page.evaluate(ACTIVE) == "block:client:codex"


def test_a_review_closed_in_a_narrow_window_leaves_the_client_its_name(page, demo):
    open_map(page)
    turn_off(page, f"{PLUGIN}@demo-market")
    page.keyboard.press("Escape")
    drawer = page.locator("#drawer")
    expect(drawer).not_to_have_class(OPEN)
    # Under 1024 px a client opens no Details; the review of a tray row is the drawer.
    page.set_viewport_size({"width": 900, "height": 800})
    settled(page)
    client(page, "codex").click()
    wait_until(lambda: CODEX in address(page))
    expect(drawer).not_to_have_class(OPEN)
    page.locator("#dock").get_by_role("button", name="Show changes").click()
    expect(drawer).to_have_class(OPEN)
    drawer.get_by_role("button", name="Close").click()
    expect(drawer).not_to_have_class(OPEN)
    expect(client(page, "codex")).to_have_class(SELECTED)
    wait_until(lambda: CODEX in address(page))
