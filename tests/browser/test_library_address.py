"""The Library map's open item in the address: the map opens the item its address names, once.
Another address followed and another page opened let the item go, and neither writes it into an
entry that is not its own."""

import re
from contextlib import contextmanager
from urllib.parse import parse_qs, quote

import pytest
from playwright.sync_api import expect

from tests.browser.conftest import new_tab, origin, turn_off, wait_until
from tests.browser.test_library_compare import (
    ACTIVE,
    FLOATING,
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
CONTEXT = "**/api/context*"
STACK = '[data-focus="block:stack:group:marketplace:demo-market:all"]'
SUPERPOWERS = "plugin:superpowers@demo-market"
PART = "part:superpowers@demo-market/skills/brainstorming"
LAST = "skill:zz-last"
GROUP = '.ctx-group[data-group="plugin:superpowers@demo-market"]'


@pytest.fixture
def before_start():
    """Skills of your own, so "Your skills" has pages and zz-last is on the last one. Cursor has
    a copy of zz-last too, so the Overview has a card about it."""
    from tests.unit.test_context_view import skill

    def write(home):
        for name in [*(f"zy-{n}" for n in range(8)), "zz-last"]:
            skill(home / ".claude/skills", name, "Use it in a test.")
        skill(home / ".cursor/skills", "zz-last", "Use it in a test.")

    return write


def address(page) -> str:
    return page.evaluate("location.hash")


def rail(page, name: str) -> None:
    page.get_by_role("link", name=name, exact=True).click()


def overview(page) -> None:
    """The Overview by the rail, whose link there ends with a count."""
    page.locator('.nav a[data-view="overview"]').click()
    wait_until(lambda: address(page).startswith("#overview"))


def open_map(page) -> None:
    """The Library's map by the rail, once it stands still (the Overview has client blocks too)."""
    rail(page, "Library")
    wait_until(lambda: address(page) == "#library")
    expect(client(page, "codex")).to_be_visible()
    settled(page)


def context_client(page, name: str):
    chips = page.get_by_role("main").get_by_role("group", name="Client")
    return chips.get_by_role("button", name=name)


def card(page, name: str = PLUGIN):
    return page.get_by_role("button", name=re.compile(rf"^{name}, "))


def part(page):
    """The brainstorming skill inside superpowers, as a card of the Inside column."""
    return page.locator('[data-focus^="block:part:"][data-focus$=":skills:brainstorming"]')


def named(page) -> str | None:
    """The item the address names."""
    return parse_qs(address(page).partition("?")[2]).get("sel", [None])[0]


def follow(page, to: str) -> None:
    page.evaluate("(to) => { location.hash = to; }", to)


def on_map(sel: str = "", **more: str) -> str:
    words = [*(f"{key}={value}" for key, value in more.items()), *([f"sel={sel}"] if sel else [])]
    return f"#library?{'&'.join(words)}" if words else "#library"


def opened(page, name: str) -> None:
    """The Details of `name` are open, beside the page or as the drawer."""
    drawer = page.locator("#drawer")
    expect(drawer).to_have_class(OPEN)
    expect(drawer.get_by_role("heading", level=1)).to_have_text(name)


def plain(page) -> None:
    """The map with no item: no Details, no card selected, no name in the address."""
    expect(client(page, "codex")).to_be_visible()
    wait_until(lambda: named(page) is None)
    settled(page)
    expect(page.locator("#drawer")).not_to_have_class(OPEN)
    expect(page.locator(".map .block.selected")).to_have_count(0)


def close(page) -> None:
    page.locator("#drawer").get_by_role("button", name="Close").click()
    expect(page.locator("#drawer")).not_to_have_class(OPEN)


def rescan(page) -> None:
    """Rescan, until the page has drawn what it read."""
    with page.expect_response(MAP):
        page.locator("#rescan").click()
    expect(page.locator("#rescan")).not_to_have_attribute("aria-busy", "true")


@contextmanager
def own_tab(browser, demo, to: str):
    """A tab whose reads may fail: a failed read is a console error, which fails the `page` one."""
    context = browser.new_context(viewport={"width": 1280, "height": 800})
    try:
        tab, _ = new_tab(context, f"{demo.url}{to}")
        yield tab
    finally:
        context.close()


def fail_map(tab) -> None:
    tab.route(MAP, lambda route: route.fulfill(status=500, json={"error": "offline"}))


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
    try:
        yield waiting
    finally:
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
    context_client(page, "Cursor").click()
    expect(context_client(page, "Cursor")).to_have_attribute("aria-pressed", "true")
    rail(page, "Library")
    client(page, "codex").click()
    wait_until(lambda: CODEX in address(page))
    # Context has its own client again, not the map's.
    rail(page, "Context")
    expect(context_client(page, "Cursor")).to_have_attribute("aria-pressed", "true")
    assert "sel=client%3Acursor" in address(page)
    assert CODEX not in address(page)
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


# Every address the page writes and how, so one that shows for a moment only is seen too.
NOTE_WRITES = """() => {
  window.written = [];
  for (const name of ["pushState", "replaceState"]) {
    const write = history[name].bind(history);
    history[name] = (data, title, hash) => {
      window.written.push([name, hash]);
      write(data, title, hash);
    };
  }
}"""


def written(page) -> list[list[str]]:
    return page.evaluate("window.written")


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
        assert {hash_ for _, hash_ in written(page)} <= {to}

    def move(step, to: str) -> None:
        """Go to another project's address, which reads `to` then: the old Details are gone while
        it is read."""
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

    pair = "#library?compare=claude_code,codex"
    other = f"#library?project={atlas}"
    # An old address: it takes its new form at once.
    old = "#library?kind=plugin&view=list&sel=plugin%3Asuperpowers%40demo-market"
    plugin = "#library?sel=plugin%3Asuperpowers%40demo-market"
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
    move(edit(old), plugin)
    expect(details(page).get_by_role("heading", level=1)).to_have_text(PLUGIN)
    as_it_was(plugin)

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


def test_an_address_opens_an_item_inside_a_folded_stack(page, demo):
    page.set_viewport_size({"width": 1280, "height": 500})
    follow(page, on_map(LAST))
    opened(page, "zz-last")
    last = card(page, "zz-last")
    expect(last).to_have_class(SELECTED)
    expect(last).to_be_in_viewport(ratio=1)
    expect(page.locator(STACK)).to_be_visible()
    assert named(page) == LAST
    close(page)
    expect(last).to_be_focused()


def test_a_press_is_kept_by_reload_and_back(page, demo):
    open_map(page)
    entries = page.evaluate("history.length")
    page.locator(STACK).click()
    for press, name, title in (
        (card(page), SUPERPOWERS, PLUGIN),
        (part(page), PART, "brainstorming"),
        (client(page, "codex"), "client:codex", "Codex"),
    ):
        press.click()
        opened(page, title)
        wait_until(lambda name=name: named(page) == name)
        page.reload()
        opened(page, title)
        assert named(page) == name
        assert page.evaluate("history.length") == entries
        settled(page)
    overview(page)
    expect(page.locator("#drawer")).not_to_have_class(OPEN)
    page.go_back()
    opened(page, "Codex")
    assert named(page) == "client:codex"
    overview(page)
    open_map(page)
    plain(page)


def test_a_name_with_no_item_leaves_the_plain_map(page, demo):
    follow(page, on_map("skill:gone"))
    plain(page)
    follow(page, on_map(LAST))
    opened(page, "zz-last")
    # Details take the focus from the card. With none to open, it does not stay in the closed ones.
    follow(page, on_map("skill:zy-0"))
    opened(page, "zy-0")
    expect(page.locator("#drawer")).to_be_focused()
    follow(page, on_map("skill:gone"))
    plain(page)
    assert page.evaluate("document.activeElement === document.body")
    follow(page, on_map(LAST))
    opened(page, "zz-last")
    close(page)
    expect(card(page, "zz-last")).to_be_focused()


def test_a_pair_or_a_filter_in_the_address_wins_over_an_item(page, demo):
    for words in ({"compare": "claude_code,codex"}, {"task": "code-review"}):
        follow(page, on_map(LAST, **words))
        for again in (False, True):
            if again:
                page.reload()
            if "task" in words:
                expect(page.locator(".filter-chip")).to_be_visible()
            else:
                for name in ("claude_code", "codex"):
                    expect(client(page, name)).to_have_class(SELECTED)
            settled(page)
            expect(page.locator("#drawer")).not_to_have_class(OPEN)
            assert named(page) is None
            ((key, value),) = words.items()
            assert f"{key}={value}" in address(page)


def test_back_to_another_project_never_shows_the_old_details(page, demo, browser):
    atlas, website = project_id(page, demo, "atlas"), project_id(page, demo, "website")
    entries = [
        (on_map(SUPERPOWERS, project=atlas), PLUGIN),
        (on_map("skill:zy-0", project=website), "zy-0"),
        (on_map("skill:zy-0", project=atlas), "zy-0"),
        (on_map(project=website), None),
    ]
    drawer = page.locator("#drawer")

    def shows(title: str | None) -> None:
        if title:
            opened(page, title)
            assert named(page) in (SUPERPOWERS, "skill:zy-0")
        else:
            plain(page)

    def move(step: str, title: str | None) -> None:
        with held(page, MAP) as waiting:
            page.evaluate(f"history.{step}()")
            wait_held(page, waiting)
            assert not OPEN.search(drawer.get_attribute("class") or "")
        shows(title)

    for to, title in entries:
        follow(page, to)
        shows(title)
    for _, title in reversed(entries[:-1]):
        move("back", title)
    # A step of the Details is open.
    drawer.get_by_role("button", name="More").click()
    drawer.get_by_role("button", name="Commands…").click()
    expect(drawer.get_by_role("button", name="Done")).to_be_visible()
    for _, title in entries[1:]:
        move("forward", title)

    with own_tab(browser, demo, entries[0][0]) as tab:
        opened(tab, PLUGIN)
        fail_map(tab)
        follow(tab, entries[1][0])
        retry = tab.get_by_role("main").get_by_role("button", name="Retry")
        expect(retry).to_be_visible()
        expect(tab.locator("#drawer")).not_to_have_class(OPEN)
        assert named(tab) == "skill:zy-0"
        tab.unroute(MAP)
        retry.click()
        opened(tab, "zy-0")
        assert named(tab) == "skill:zy-0"


def test_a_rescan_neither_drops_nor_reopens_details(page, demo, browser):
    follow(page, on_map(LAST))
    opened(page, "zz-last")
    rescan(page)
    opened(page, "zz-last")
    assert named(page) == LAST
    # The Details are read again for the last item; the one followed meanwhile stays.
    with held(page, CONTEXT) as waiting:
        page.locator("#rescan").click()
        wait_held(page, waiting)
        follow(page, on_map("skill:zy-0"))
        opened(page, "zy-0")
    expect(page.locator("#rescan")).not_to_have_attribute("aria-busy", "true")
    page.wait_for_timeout(300)
    opened(page, "zy-0")
    assert named(page) == "skill:zy-0"
    close(page)
    rescan(page)
    plain(page)

    with own_tab(browser, demo, on_map()) as tab:
        plain(tab)
        fail_map(tab)
        rescan(tab)
        follow(tab, on_map(LAST))
        tab.wait_for_timeout(300)
        expect(tab.locator("#drawer")).not_to_have_class(OPEN)
        assert named(tab) == LAST
        tab.unroute(MAP)
        rescan(tab)
        opened(tab, "zz-last")
        assert named(tab) == LAST


def test_an_old_list_address_opens_the_map(page, demo, browser):
    atlas = project_id(page, demo, "atlas")
    encoded = quote(SUPERPOWERS, safe="")
    # Each old address, the one it becomes and the Details it opens.
    cases = [
        ("#library?view=list", "#library", None),
        (f"#library?view=list&q=zy&project={atlas}", f"#library?project={atlas}&q=zy", None),
        ("#library?kind=skill", "#library", None),
        ("#library?show=diff&attention=1", "#library", None),
        ("#map?only=problems", "#library", None),
        (f"#library?view=list&sel={SUPERPOWERS}", f"#library?sel={encoded}", PLUGIN),
        ("#library?view=list&sel=skill:gone", "#library", None),
        (f"#library?view=list&task=testing&sel={SUPERPOWERS}", f"#library?sel={encoded}", PLUGIN),
    ]
    # Reload and Back for these three: the others end as the same plain new forms.
    kept = [cases[1][0], cases[5][0], cases[6][0]]

    def shows(tab, to: str, title: str | None) -> None:
        if title:
            opened(tab, title)
        else:
            plain(tab)
        wait_until(lambda: address(tab) == to)
        expect(tab.locator(".filter-chip")).to_have_count(0)

    def stays(tab, old: str, to: str, title: str | None) -> None:
        """It is written in place, and a reload and Back keep it."""
        shows(tab, to, title)
        assert "pushState" not in [method for method, _ in written(tab)]
        if old not in kept:
            return
        tab.reload()
        shows(tab, to, title)
        overview(tab)
        expect(tab.locator("#drawer")).not_to_have_class(OPEN)
        tab.go_back()
        shows(tab, to, title)

    context = browser.new_context(viewport={"width": 1280, "height": 800})
    context.add_init_script(f"({NOTE_WRITES})()")
    try:
        first, _ = new_tab(context, demo.url)
        for old, to, title in cases:
            # An edit in place, on the Overview.
            overview(first)
            expect(first.locator("#drawer")).not_to_have_class(OPEN)
            first.evaluate("window.written = []")
            follow(first, old)
            stays(first, old, to, title)
            # A first load.
            tab = context.new_page()
            tab.goto(f"{origin(demo)}/{old}")
            stays(tab, old, to, title)
            tab.close()

        # While the map is read the address is in its new form, with the item.
        tab, new = context.new_page(), f"#library?sel={quote(LAST, safe='')}"
        with held(tab, MAP) as waiting:
            tab.goto(f"{origin(demo)}/#library?view=list&sel={LAST}")
            wait_held(tab, waiting)
            assert address(tab) == new
            waiting.clear()
            tab.reload()
            wait_held(tab, waiting)
            assert address(tab) == new
            expect(tab.locator("#drawer")).not_to_have_class(OPEN)
        opened(tab, "zz-last")
        assert address(tab) == new
        assert "pushState" not in [method for method, _ in written(tab)]
    finally:
        context.close()


def test_an_old_account_address_opens_claude_code(page, demo):
    account = quote("plugin:Claude account plugins and connectors")
    follow(page, f"#library?view=list&sel={account}")
    opened(page, "Claude Code")
    wait_until(lambda: address(page) == "#library?sel=client%3Aclaude_code")
    expect(client(page, "claude_code")).to_have_class(SELECTED)


def test_an_item_in_a_narrow_window(page, demo):
    page.set_viewport_size({"width": 390, "height": 800})
    follow(page, on_map(LAST))
    opened(page, "zz-last")
    follow(page, on_map("skill:zy-0"))
    opened(page, "zy-0")
    settled(page)
    close(page)
    expect(card(page, "zy-0")).to_be_focused()
    follow(page, on_map(LAST))
    opened(page, "zz-last")
    root = "document.documentElement"
    assert page.evaluate(f"{root}.scrollWidth <= {root}.clientWidth")


@pytest.mark.parametrize("width", [390, 1023])
def test_a_client_link_opens_details_in_a_narrow_window(page, demo, width):
    page.set_viewport_size({"width": width, "height": 800})
    drawer = page.locator("#drawer")

    def pressed(name: str) -> None:
        """The client is pressed and selected, and no Details open."""
        client(page, name).click()
        wait_until(lambda: named(page) == f"client:{name}")
        settled(page)
        expect(client(page, name)).to_have_class(SELECTED)
        expect(drawer).not_to_have_class(OPEN)

    # A link opens them; Close lets the client go.
    follow(page, on_map("client:codex"))
    opened(page, "Codex")
    settled(page)
    close(page)
    expect(client(page, "codex")).to_be_focused()
    plain(page)
    # A press opens none, and a second one makes the pair.
    pressed("claude_code")
    client(page, "codex").click()
    wait_until(lambda: "compare=claude_code,codex" in address(page))
    expect(drawer).to_have_class(OPEN)
    settled(page)
    close(page)
    wait_until(lambda: "compare=" not in address(page))
    # A reload opens the client pressed before it.
    settled(page)
    pressed("claude_code")
    page.reload()
    opened(page, "Claude Code")
    settled(page)
    page.keyboard.press("Escape")
    expect(drawer).not_to_have_class(OPEN)
    expect(client(page, "claude_code")).to_be_focused()
    # A pair of the address opens none: one of the two pressed leaves the other.
    follow(page, on_map(compare="codex,cursor"))
    for name in ("codex", "cursor"):
        expect(client(page, name)).to_have_class(SELECTED)
    settled(page)
    expect(drawer).not_to_have_class(OPEN)
    client(page, "cursor").click()
    wait_until(lambda: named(page) == "client:codex")
    settled(page)
    expect(drawer).not_to_have_class(OPEN)
    # Another link, Back and Forward each open their own client.
    follow(page, on_map())
    plain(page)
    follow(page, on_map("client:codex"))
    opened(page, "Codex")
    follow(page, on_map("client:cursor"))
    opened(page, "Cursor")
    page.go_back()
    opened(page, "Codex")
    page.go_forward()
    opened(page, "Cursor")
    settled(page)
    close(page)
    # From 1024 px Details stand beside the map, for a link and for a press.
    page.set_viewport_size({"width": 1024, "height": 800})
    follow(page, on_map("client:codex"))
    opened(page, "Codex")
    expect(drawer).to_have_class(FLOATING)
    settled(page)
    client(page, "codex").click()
    plain(page)
    client(page, "codex").click()
    opened(page, "Codex")
    expect(drawer).to_have_class(FLOATING)


def test_details_do_not_cover_the_item_an_address_opens(page, demo):
    page.set_viewport_size({"width": 1024, "height": 800})
    follow(page, on_map(PART))
    opened(page, "brainstorming")
    settled(page)

    def clear() -> bool:
        block, drawer = part(page).bounding_box(), page.locator("#drawer").bounding_box()
        return block["x"] + block["width"] <= drawer["x"]

    wait_until(clear)
    area = page.locator("div.map")
    assert area.evaluate("(map) => map.scrollLeft") > 0
    close(page)
    wait_until(lambda: area.evaluate("(map) => map.scrollLeft") == 0)
    expect(area).not_to_have_class(re.compile(r"\bbeside\b"))


# Links from the other pages ---------------------------------------------------------------------


def test_see_it_on_the_map_from_changes(page, demo):
    turn_off(page, f"{PLUGIN}@demo-market")
    page.locator("#dock").get_by_role("button", name="Apply").click()
    expect(page.get_by_role("button", name="Undo")).to_be_visible()
    rail(page, "Changes")
    page.locator("[data-change]").first.click()
    details(page).get_by_role("button", name="See it on the map").click()
    wait_until(lambda: named(page) == SUPERPOWERS)
    opened(page, PLUGIN)
    expect(card(page)).to_have_class(SELECTED)
    assert address(page).startswith("#library?sel=")
    page.go_back()
    wait_until(lambda: address(page).startswith("#changes"))
    expect(page.locator("[data-change]").first).to_be_visible()


def test_a_client_on_the_gateway_opens_on_the_library_map(page, demo):
    rail(page, "Gateway")
    wait_until(lambda: address(page).startswith("#gateway"))
    client(page, "codex").click()
    details(page).get_by_role("button", name="See what it loads in Library").click()
    wait_until(lambda: address(page) == f"#library?{CODEX}")
    opened(page, "Codex")
    expect(client(page, "codex")).to_have_class(SELECTED)
    # The Library's Details, not the Gateway's.
    expect(details(page).get_by_role("button", name="See what it loads in Library")).to_have_count(
        0
    )


def test_a_link_from_a_cold_context_has_the_filter(page, demo, browser):
    with own_tab(browser, demo, "#context") as tab:
        group = tab.locator(GROUP)
        group.get_by_role("button", name="superpowers: Details in the Library").click()
        opened(tab, PLUGIN)
        expect(card(tab)).to_have_class(SELECTED)
        assert named(tab) == SUPERPOWERS
        filters = tab.locator("label.search").get_by_role("button", name="Filter", exact=True)
        expect(filters).to_be_visible()


def test_a_slow_link_does_not_pull_the_person_back(page, demo):
    overview_card = page.locator("[data-card]").filter(has_text="zz-last")
    with held(page, LIST) as waiting:
        overview_card.get_by_role("button", name="Keep one…").click()
        rail(page, "Changes")
        wait_until(lambda: address(page).startswith("#changes"))
        wait_held(page, waiting)
    page.wait_for_timeout(600)
    assert address(page) == "#changes"
    expect(page.get_by_role("heading", level=1, name="Changes")).to_be_visible()
