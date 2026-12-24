"""Two clients compared on the Library map: press one client and then another, and the map keeps
only what those two do not have the same, as the server's Differences say it."""

import re
import time

import pytest
from playwright.sync_api import expect

from tests.browser.conftest import origin, wait_until
from tests.browser.test_map_drag import still_box
from tests.browser.test_one_state import project_id

pytestmark = pytest.mark.browser

CLIENTS = {"claude_code": "Claude Code", "codex": "Codex", "cursor": "Cursor"}
PAIRS = [("claude_code", "codex"), ("claude_code", "cursor"), ("codex", "cursor")]
SELECTED = re.compile(r"\bselected\b")
OPEN = re.compile(r"\bopen\b")
FLOATING = re.compile(r"\bfloating\b")
# The sample's plugin that Claude Code has and Codex has not, and Codex can take.
PLUGIN = "superpowers"


def client(page, name: str):
    return page.locator(f'[data-focus="block:client:{name}"]')


def details(page):
    return page.get_by_role("complementary", name="Details")


def settled(page) -> None:
    """Every motion of the page has ended: cards that leave are gone, the others stand still."""
    page.wait_for_function("() => document.getAnimations().every(a => a.playState !== 'running')")


def done_reading(page) -> None:
    """The page has asked its server for nothing for 700 ms, so a reload cuts no read off: the page
    rightly logs a read that fails. It reads for a pair in the address, and it reads everything
    again when the scan that follows a change ends."""
    last = time.monotonic()

    def note(_request) -> None:
        nonlocal last
        last = time.monotonic()

    deadline = last + 15
    page.on("request", note)
    try:
        while time.monotonic() - last < 0.7:
            assert time.monotonic() < deadline, "the page kept reading"
            page.wait_for_timeout(100)
    finally:
        page.remove_listener("request", note)


def stacks(page, *ends: str):
    return page.locator(
        ", ".join(f'[data-focus^="block:stack:"][data-focus$=":{end}"]' for end in ends)
    )


def press_until_none(page, more, step=lambda: None) -> None:
    for _ in range(60):
        settled(page)
        step()
        if not more.count():
            return
        more.first.click()
        page.mouse.move(5, 5)  # off the stack, so no glance lights a client
    raise AssertionError("the map's stacks did not end")


def map_items(page) -> set[str]:
    """The ids of the item cards on the map, on every page of every group: each folded group opens
    and goes back to its first page, then the stack after its cards turns the pages to its last."""
    seen: set[str] = set()

    def note() -> None:
        cards = page.locator('[data-focus^="block:item:"]:not(.leaving)')
        seen.update(focus.removeprefix("block:item:") for focus in cards.evaluate_all(FOCUS))

    press_until_none(page, stacks(page, "all", "before"))
    press_until_none(page, stacks(page, "after"), note)
    return seen


FOCUS = "(nodes) => nodes.map((node) => node.dataset.focus)"


def server_diff(page, demo, pair) -> set[str]:
    """What the server's Differences keep for the pair, with the other client hidden, less the
    rows the map does not draw (the List's "From your Claude account" rows)."""
    hidden = ",".join(c for c in CLIENTS if c not in pair)
    url = f"{origin(demo)}/api/library-list?show=diff&hidden={hidden}"
    answer = page.request.get(url).json()
    return {e["id"] for g in answer["groups"] for e in g["items"] if not e.get("account")}


def every_item(page, demo) -> set[str]:
    answer = page.request.get(f"{origin(demo)}/api/library-map").json()
    return {item["id"] for group in answer["groups"] for item in group["items"]}


def pair_card(page, pair):
    """The pair's Details once the answer is in: its title, and a count or "Nothing differs."."""
    panel = details(page)
    expect(panel.get_by_role("heading", level=1)).to_have_text(
        f"{CLIENTS[pair[0]]} ↔ {CLIENTS[pair[1]]}"
    )
    answered = panel.locator("dl.facts dt").first.or_(panel.get_by_text("Nothing differs."))
    expect(answered).to_be_visible()
    return panel


def fact(panel, label: str) -> int:
    """A count of the pair's Details; one left out is 0."""
    value = panel.locator("dl.facts dt", has_text=label).locator("+ dd")
    return int(value.inner_text()) if value.count() else 0


def test_two_presses_keep_what_the_two_clients_do_not_share(page, demo):
    asked: list[str] = []
    page.on("request", lambda request: asked.append(request.url))
    page.get_by_role("link", name="Library", exact=True).click()
    expect(client(page, "cursor")).to_be_visible()
    settled(page)
    everything = every_item(page, demo)

    def diffs() -> list[str]:
        return [url for url in asked if "/api/library-list" in url and "show=diff" in url]

    for first, second in PAIRS:
        client(page, first).click()
        if (first, second) == PAIRS[0]:
            # The map and one client pressed ask nothing for a pair: only a second press does.
            expect(client(page, first)).to_have_class(SELECTED)
            assert diffs() == []
        client(page, second).click()
        page.mouse.move(5, 5)
        pair_card(page, (first, second))
        for name in (first, second):
            expect(client(page, name)).to_have_class(SELECTED)
        assert f"compare={first},{second}" in page.url
        kept = map_items(page)
        assert kept == server_diff(page, demo, (first, second))
        assert kept < everything
        # With no card open, one Escape lets the pair go.
        page.keyboard.press("Escape")
        expect(details(page)).to_be_hidden()
        assert "compare=" not in page.url
        for name in (first, second):
            expect(client(page, name)).not_to_have_class(SELECTED)
        assert map_items(page) == everything


def tab_to(page, focus: str, *, back: bool = False) -> None:
    """Tab to a map control. From Details, go back into the map without leaving the page."""
    tab = "Alt+Tab" if page.context.browser.browser_type.name == "webkit" else "Tab"
    if back or page.locator("#drawer:focus-within").count():
        tab = "Shift+" + tab
    for _ in range(200):
        page.keyboard.press(tab)
        if (page.evaluate(ACTIVE) or "").startswith(focus):
            return
    raise AssertionError(f"Tab never reached {focus}")


ACTIVE = "() => document.activeElement && document.activeElement.dataset.focus"


def test_the_pair_is_kept_by_keys_reload_and_back(page, demo):
    page.get_by_role("link", name="Library", exact=True).click()
    expect(client(page, "codex")).to_be_visible()
    settled(page)
    tab_to(page, "block:client:claude_code")
    page.keyboard.press("Enter")
    expect(client(page, "claude_code")).to_have_class(SELECTED)
    tab_to(page, "block:client:codex")
    page.keyboard.press("Enter")
    # As after any press that opens Details, focus goes into them (panel.js openPanel).
    expect(pair_card(page, ("claude_code", "codex"))).to_be_focused()
    assert "compare=claude_code,codex" in page.url

    page.reload()
    for name in ("claude_code", "codex"):
        expect(client(page, name)).to_have_class(SELECTED)
    assert "compare=claude_code,codex" in page.url
    expect(client(page, "cursor")).not_to_have_class(SELECTED)

    # Another page, then Back: the Library comes with the pair.
    page.locator('.nav a[data-view="overview"]').click()
    expect(page.get_by_role("main").get_by_role("heading", level=1)).to_have_text("Overview")
    page.go_back()
    for name in ("claude_code", "codex"):
        expect(client(page, name)).to_have_class(SELECTED)
    assert "compare=claude_code,codex" in page.url
    settled(page)

    tab_to(page, "block:item:")
    card = page.locator(f'[data-focus="{page.evaluate(ACTIVE)}"]')
    name = card.locator(".block-name").inner_text()
    page.keyboard.press("Enter")
    expect(details(page).get_by_role("heading", level=1)).to_have_text(name)
    for each in ("claude_code", "codex"):
        expect(client(page, each)).to_have_class(SELECTED)
    assert "compare=claude_code,codex" in page.url

    # One Escape is one step back: the card, then the pair.
    page.keyboard.press("Escape")
    pair_card(page, ("claude_code", "codex"))
    assert "compare=claude_code,codex" in page.url
    page.keyboard.press("Escape")
    expect(details(page)).to_be_hidden()
    expect(client(page, "codex")).not_to_have_class(SELECTED)
    assert "compare=" not in page.url


def test_a_card_leaves_once_the_two_clients_have_it(page, demo):
    page.get_by_role("link", name="Library", exact=True).click()
    expect(client(page, "codex")).to_be_visible()
    settled(page)
    client(page, "claude_code").click()
    client(page, "codex").click()
    panel = pair_card(page, ("claude_code", "codex"))
    before = fact(panel, "Only in Claude Code")
    settled(page)

    card = page.get_by_role("button", name=re.compile(rf"^{PLUGIN}, "))
    start, end = still_box(card), still_box(client(page, "codex"))
    page.mouse.move(start["x"] + start["width"] / 3, start["y"] + start["height"] / 2)
    page.mouse.down()
    page.mouse.move(end["x"] + end["width"] / 2, end["y"] + end["height"] / 2, steps=20)
    page.mouse.up()
    dock = page.locator("#dock")
    expect(dock).to_contain_text(PLUGIN)
    dock.get_by_role("button", name="Apply").click()
    undo = page.get_by_role("button", name="Undo")
    expect(undo).to_be_visible()

    expect(card).to_have_count(0)
    panel = pair_card(page, ("claude_code", "codex"))
    wait_until(lambda: fact(panel, "Only in Claude Code") == before - 1, seconds=15)
    for name in ("claude_code", "codex"):
        expect(client(page, name)).to_have_class(SELECTED)

    undo.click()
    expect(card).to_be_visible()
    wait_until(lambda: fact(details(page), "Only in Claude Code") == before, seconds=15)


def drawer_pair(page):
    """The pair's Details as the drawer, once the answer is in: Claude Code and Codex."""
    drawer = page.locator("#drawer")
    expect(drawer).to_have_class(OPEN)
    expect(drawer).to_have_attribute("role", "dialog")
    expect(drawer).not_to_have_class(FLOATING)
    expect(drawer.get_by_role("heading", level=1)).to_have_text("Claude Code ↔ Codex")
    expect(drawer.locator("dl.facts dt").first).to_be_visible()
    return drawer


def both_selected(page) -> None:
    for name in ("claude_code", "codex"):
        expect(client(page, name)).to_have_class(SELECTED)


def none_selected(page) -> None:
    for name in ("claude_code", "codex"):
        expect(client(page, name)).not_to_have_class(SELECTED)


@pytest.mark.parametrize("width", [390, 1023])
def test_a_narrow_window_fills_a_gap_from_the_pair(page, demo, width):
    # Under 1024 px Details are the drawer over the map: a client alone opens none, the pair does.
    drawer = page.locator("#drawer")
    made = demo.home / ".agents/skills/brandkit/SKILL.md"
    page.set_viewport_size({"width": width, "height": 800})
    page.get_by_role("link", name="Library", exact=True).click()
    expect(client(page, "codex")).to_be_visible()
    settled(page)
    client(page, "claude_code").click()
    expect(client(page, "claude_code")).to_have_class(SELECTED)
    expect(drawer).not_to_have_class(OPEN)
    assert page.evaluate(ACTIVE) == "block:client:claude_code"
    client(page, "codex").click()
    drawer_pair(page)
    assert "compare=claude_code,codex" in page.url
    before = fact(drawer, "Only in Claude Code")
    settled(page)
    box = drawer.bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= width
    assert box["y"] >= 0 and box["y"] + box["height"] <= 800
    assert page.evaluate(
        "() => document.documentElement.scrollWidth <= document.documentElement.clientWidth"
    )

    gap = drawer.get_by_role("button", name="Add brandkit to Codex")
    gap.click()
    drawer.get_by_role("button", name="Preview (1)").click()
    expect(drawer.get_by_text("Review change", exact=True)).to_be_visible()
    assert not made.exists()
    page.locator("#dock").get_by_role("button", name="Apply").click()
    undo = page.get_by_role("button", name="Undo")
    expect(undo).to_be_visible()
    assert made.is_file()
    drawer_pair(page)
    wait_until(lambda: fact(drawer, "Only in Claude Code") == before - 1, 15)
    expect(gap).to_have_count(0)
    undo.click()
    wait_until(lambda: not made.exists(), 15)
    wait_until(lambda: fact(drawer, "Only in Claude Code") == before, 15)

    drawer.get_by_role("button", name="Close").click()
    expect(drawer).not_to_have_class(OPEN)
    none_selected(page)
    assert "compare=" not in page.url
    assert page.evaluate(ACTIVE) == "block:client:codex"

    # The address with the pair: the filtered map, and nothing over it.
    page.goto(f"{origin(demo)}/#library?view=map&compare=claude_code,codex")
    done_reading(page)
    page.reload()
    both_selected(page)
    settled(page)
    expect(drawer).not_to_have_class(OPEN)
    assert map_items(page) < every_item(page, demo)


def test_from_1024_px_the_pair_floats_beside_the_map(page, demo):
    page.set_viewport_size({"width": 1024, "height": 800})
    page.get_by_role("link", name="Library", exact=True).click()
    expect(client(page, "codex")).to_be_visible()
    settled(page)
    client(page, "claude_code").click()
    client(page, "codex").click()
    pair_card(page, ("claude_code", "codex"))
    expect(page.locator("#drawer")).to_have_class(FLOATING)
    expect(page.locator("#drawer")).to_have_attribute("role", "complementary")


def test_a_pair_in_a_project_says_what_does_not_go(page, demo):
    there = demo.home / "work/atlas/.agents/skills/brandkit"
    everywhere = demo.home / ".agents/skills/brandkit"
    atlas = project_id(page, demo, "atlas")
    page.goto(f"{origin(demo)}/#library?view=map&project={atlas}")
    expect(client(page, "codex")).to_be_visible()
    settled(page)
    client(page, "claude_code").click()
    client(page, "codex").click()
    panel = pair_card(page, ("claude_code", "codex"))
    expect(panel).to_contain_text("Codex plugins are for all projects.")
    gap = panel.get_by_role("button", name="Add brandkit to Codex")
    expect(gap).to_be_visible()
    expect(panel.get_by_role("button", name=re.compile(PLUGIN, re.I))).to_have_count(0)
    before = fact(panel, "Only in Claude Code")
    # superpowers has no plus, and the map and the count keep it.
    url = f"{origin(demo)}/api/library-list?show=diff&hidden=cursor&project={atlas}"
    rows = [e for g in page.request.get(url).json()["groups"] for e in g["items"]]
    states = [
        (e["name"], *(e["cells"][c]["state"] for c in ("claude_code", "codex"))) for e in rows
    ]
    only = [name for name, first, second in states if (first, second) == ("on", "none")]
    assert PLUGIN in only
    assert before == len(only)

    gap.click()
    panel.get_by_role("button", name="Preview (1)").click()
    expect(panel.get_by_text("Review change", exact=True)).to_be_visible()
    page.locator("#dock").get_by_role("button", name="Apply").click()
    undo = page.get_by_role("button", name="Undo")
    expect(undo).to_be_visible()
    assert (there / "SKILL.md").is_file()
    assert not everywhere.exists()
    panel = pair_card(page, ("claude_code", "codex"))
    wait_until(lambda: fact(panel, "Only in Claude Code") == before - 1, 15)
    undo.click()
    wait_until(lambda: not there.exists(), 15)
    wait_until(lambda: fact(panel, "Only in Claude Code") == before, 15)
    assert not everywhere.exists()


def test_a_narrow_window_keeps_the_keyboard_on_the_pair(page, demo):
    size = {"width": 1000, "height": 800}
    page.set_viewport_size(size)
    page.get_by_role("link", name="Library", exact=True).click()
    expect(client(page, "codex")).to_be_visible()
    settled(page)
    client(page, "claude_code").click()
    tab_to(page, "block:client:codex")
    page.keyboard.press("Enter")
    expect(drawer_pair(page)).to_be_focused()
    both_selected(page)
    assert "compare=claude_code,codex" in page.url

    def from_link():
        """A page of its own on the address of the pair, with no Details open."""
        tab = page.context.new_page()
        tab.set_viewport_size(size)
        tab.goto(f"{origin(demo)}/#library?view=map&compare=claude_code,codex")
        both_selected(tab)
        settled(tab)
        expect(tab.locator("#drawer")).not_to_have_class(OPEN)
        return tab

    # A card opens its Details; closing them shows the pair's.
    tab = from_link()
    tab_to(tab, "block:item:")
    name = tab.locator(f'[data-focus="{tab.evaluate(ACTIVE)}"] .block-name').inner_text()
    tab.keyboard.press("Enter")
    drawer = tab.locator("#drawer")
    expect(drawer).to_have_class(OPEN)
    expect(drawer.get_by_role("heading", level=1)).to_have_text(name)
    drawer.get_by_role("button", name="Close").click()
    drawer_pair(tab)
    both_selected(tab)
    assert "compare=claude_code,codex" in tab.url
    tab.close()

    # Escape on the map lets the pair go.
    tab = from_link()
    tab_to(tab, "block:client:")
    tab.keyboard.press("Escape")
    none_selected(tab)
    expect(tab.locator("#drawer")).not_to_have_class(OPEN)
    assert "compare=" not in tab.url
    tab.close()


def test_mirror_previews_one_plugin_and_undo_restores_the_gap(page, demo):
    page.get_by_role("link", name="Library", exact=True).click()
    expect(client(page, "codex")).to_be_visible()
    settled(page)
    held = []
    page.route("**/api/library-list?**", lambda route: held.append(route), times=1)
    client(page, "claude_code").click()
    client(page, "codex").click()
    panel = details(page)
    status = panel.get_by_role("status")
    expect(status).to_have_text("Comparing plugins and skills…")
    expect(status).to_be_visible()
    heads = panel.locator(".mirror-client")
    expect(heads).to_have_text(["Claude Code", "Codex"])
    expect(panel.get_by_role("button", name="Preview")).to_have_count(0)
    held.pop().continue_()
    panel = pair_card(page, ("claude_code", "codex"))
    expect(status).to_have_count(0)
    expect(heads).to_have_text(["Claude Code", "Codex"])
    gap = panel.get_by_role("button", name=re.compile("Add superpowers to Codex", re.I))
    expect(gap).to_have_attribute("aria-pressed", "false")
    gap.press("Enter")
    expect(gap).to_have_attribute("aria-pressed", "true")
    expect(gap.locator(".ic")).to_have_attribute("data-icon", "puzzle")
    expect(panel.locator(".mirror-arrow.checked")).to_have_count(1)
    expect(panel.locator(".mirror-cell", has_text=re.compile(PLUGIN, re.I))).to_have_count(2)
    gap.press("Space")
    expect(panel.get_by_role("button", name="Preview", exact=True)).to_be_disabled()
    panel.get_by_role("button", name="Select all").click()
    panel.get_by_role("button", name="Clear selection").click()
    gap.click()
    panel.get_by_role("button", name="Preview (1)").click()
    expect(panel.get_by_text("Review change", exact=True)).to_be_visible()
    expect(panel.locator("input:checked")).to_have_count(1)
    expect(panel.get_by_text("Add to Cursor")).to_have_count(0)
    panel.get_by_role("button", name="Back", exact=True).click()
    expect(gap).to_have_attribute("aria-pressed", "true")
    panel.get_by_role("button", name="Show changes").click()
    expect(panel.get_by_text("Review change", exact=True)).to_be_visible()
    page.locator("#dock").get_by_role("button", name="Apply").click()
    undo = page.get_by_role("button", name="Undo")
    expect(undo).to_be_visible()
    pair_card(page, ("claude_code", "codex"))
    expect(gap).to_have_count(0)
    undo.click()
    expect(gap).to_have_attribute("aria-pressed", "false")
