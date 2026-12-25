"""The Library map's filter by kind of work: the funnel in the top search box, its menu of kinds
and the chip of the kind on, alone and with two clients compared."""

import re

import pytest
from playwright.sync_api import expect

from tests.browser.conftest import change_states, origin
from tests.browser.test_kits import client_files
from tests.browser.test_library_compare import (
    SELECTED,
    client,
    details,
    every_item,
    map_items,
    pair_card,
    server_diff,
    settled,
    tab_to,
)
from tests.unit.test_context_view import skill

pytestmark = pytest.mark.browser

# The kinds in the menu's order, then Other (skills with no kind).
KINDS = {
    "ui-design": "UI & design",
    "code-review": "Code review",
    "testing": "Testing",
    "docs": "Docs",
    "automation": "Automation",
    "other": "Other",
}
CHOSEN = re.compile(r"\bchosen\b")
ADD = "Add plugins, skills or servers from the catalogs"


@pytest.fixture
def before_start():
    """Give each task a skill, Testing two pages and UI a skill Claude Code and Cursor share."""

    def add(home):
        folder = home / ".claude/skills"
        skill(folder, "ui-docs", "Write about the interface.")
        skill(folder, "ci", "Run the checks.")
        for n in range(7):
            skill(folder, f"test-{n}", "Test a change.")

    return add


def funnel(page):
    return page.locator("label.search").get_by_role("button", name="Filter", exact=True)


def chip(page):
    return page.locator("label.search .filter-chip")


def kinds_list(page):
    return page.get_by_role("listbox", name="Filter", exact=True)


def kind_row(page, kind: str):
    label = page.locator(".where-label", has_text=re.compile(rf"^{re.escape(KINDS[kind])}$"))
    return kinds_list(page).get_by_role("option").filter(has=label)


def choose(page, kind: str) -> None:
    """Open the menu with a press and press the kind's row."""
    funnel(page).click()
    kind_row(page, kind).click()
    expect(kinds_list(page)).to_be_hidden()


def counts(page) -> dict[str, int]:
    """The menu's kinds and their counts, read with the menu open; it closes again."""
    funnel(page).click()
    expect(kinds_list(page)).to_be_visible()
    labels = kinds_list(page).locator(".where-label").all_inner_texts()
    numbers = kinds_list(page).locator(".where-count").all_inner_texts()
    page.keyboard.press("Escape")
    expect(kinds_list(page)).to_be_hidden()
    return dict(zip(labels, map(int, numbers), strict=True))


def arrow_to(page, kind: str) -> None:
    """With the menu open by keys, move its active row to the kind."""
    expect(kinds_list(page)).to_be_focused()
    for _ in range(len(KINDS) + 1):
        active = kinds_list(page).get_attribute("aria-activedescendant")
        if page.locator(f"#{active} .where-label").inner_text() == KINDS[kind]:
            return
        page.keyboard.press("ArrowDown")
    raise AssertionError(f"The menu has no row {KINDS[kind]}")


def open_map(page) -> None:
    page.get_by_role("link", name="Library", exact=True).click()
    expect(funnel(page)).to_be_visible()
    settled(page)


def skills_by_kind(page, demo) -> dict[str, set[str]]:
    """Each kind's skills as the server gives them; Other is the skills with no kind."""
    answer = page.request.get(f"{origin(demo)}/api/library-list").json()
    skills = [e for g in answer["groups"] for e in g["items"] if e["kind"] == "skill"]
    kept = {kind: {e["id"] for e in skills if kind in e["tasks"]} for kind in KINDS}
    kept["other"] = {e["id"] for e in skills if not e["tasks"]}
    return kept


def expect_on(page, kind: str) -> None:
    """The kind is on: the pressed funnel, the chip that names it, and the address."""
    expect(funnel(page)).to_have_class(CHOSEN)
    expect(chip(page).locator("#filter-kind")).to_have_text(KINDS[kind])
    assert f"task={kind}" in page.url


def expect_off(page) -> None:
    expect(chip(page)).to_have_count(0)
    expect(funnel(page)).not_to_have_class(CHOSEN)
    assert "task=" not in page.url


@pytest.mark.parametrize("demo_size", ["medium", "large"])
def test_a_kind_keeps_its_skills(page, demo, demo_size):
    open_map(page)
    expected = skills_by_kind(page, demo)
    # Both samples, with the skills before_start adds, have a skill of each kind and of Other.
    shown = list(KINDS)
    assert all(expected[kind] for kind in shown), {k: len(v) for k, v in expected.items()}

    # The menu: each kind with a skill here, its name and count, no icons, a line before Other.
    funnel(page).click()
    rows = kinds_list(page).get_by_role("option")
    expect(rows.locator(".where-label")).to_have_text([KINDS[kind] for kind in shown])
    expect(rows.locator(".where-count")).to_have_text([str(len(expected[k])) for k in shown])
    expect(kinds_list(page).locator("svg")).to_have_count(0)
    expect(kinds_list(page).locator(".where-line")).to_have_count(1)
    expect(kinds_list(page).locator(".where-line + [role=option] .where-label")).to_have_text(
        "Other"
    )
    page.keyboard.press("Escape")
    expect(kinds_list(page)).to_be_hidden()

    asked: list[str] = []
    page.on("request", lambda request: asked.append(request.url))
    for kind in shown:
        choose(page, kind)
        expect_on(page, kind)
        settled(page)
        assert map_items(page) == expected[kind], kind
        chip(page).get_by_role("button", name="Remove filter", exact=True).click()
        expect_off(page)
        expect(funnel(page)).to_be_focused()
        settled(page)
    # The row of the kind on is marked, and a press on it turns the filter off.
    choose(page, shown[0])
    funnel(page).click()
    expect(kind_row(page, shown[0])).to_have_attribute("aria-selected", "true")
    kind_row(page, shown[0]).click()
    expect_off(page)
    settled(page)
    # The page checks for updates on its own timer. Google Chrome asks for the tab icon again
    # each time the address changes, as no answer of the page may be stored.
    own = ("/api/update", "/static/brand/kitden.svg")
    assert [url for url in asked if not url.endswith(own)] == []
    assert map_items(page) == every_item(page, demo)


def test_a_filter_narrows_a_pair_and_stays_by_keys_and_reload(page, demo):
    open_map(page)
    tab_to(page, "filter:kind")
    page.keyboard.press("Enter")
    arrow_to(page, "ui-design")
    page.keyboard.press("Enter")
    expect(funnel(page)).to_be_focused()
    expect_on(page, "ui-design")
    pair = ("claude_code", "cursor")
    for name in pair:
        tab_to(page, f"block:client:{name}")
        page.keyboard.press("Enter")
        expect(client(page, name)).to_have_class(SELECTED)
    pair_card(page, pair)
    skills = skills_by_kind(page, demo)["ui-design"]
    kept = skills & server_diff(page, demo, pair)
    assert kept and kept < skills

    def check_pair():
        expect_on(page, "ui-design")
        # The funnel drawn afresh, with no pointer or focus on it, is described by the chip's name.
        expect(funnel(page)).to_have_attribute("aria-describedby", "filter-kind")
        for name in pair:
            expect(client(page, name)).to_have_class(SELECTED)
        # A reload can show both design skills while the pair's answer is on the way.
        expect(page.locator('[data-focus^="block:item:"]:not(.leaving)')).to_have_count(len(kept))
        assert map_items(page) == kept

    check_pair()

    # Docs has no difference for these two. Both map and Details say so.
    tab_to(page, "filter:kind")
    page.keyboard.press("Enter")
    arrow_to(page, "docs")
    page.keyboard.press("Space")
    expect(funnel(page)).to_be_focused()
    expect(page.get_by_role("main").get_by_text("Nothing differs", exact=True)).to_be_visible()
    expect(details(page)).to_contain_text("Nothing differs.")
    choose(page, "ui-design")
    expect(funnel(page)).to_be_focused()
    settled(page)
    page.reload()
    check_pair()

    page.locator('.nav a[data-view="overview"]').click()
    expect(page.get_by_role("main").get_by_role("heading", level=1)).to_have_text("Overview")
    page.go_back()
    check_pair()

    tab_to(page, "block:client:cursor")
    page.keyboard.press("Escape")
    assert "compare=" not in page.url and "task=ui-design" in page.url
    assert map_items(page) == skills
    tab_to(page, "filter:remove", back=True)
    page.keyboard.press("Enter")
    expect_off(page)
    expect(funnel(page)).to_be_focused()


def test_the_search_keys_with_a_kind_on(page, demo):
    """The "/" key goes to the search box and Escape clears its text, with a kind on as on another
    page; Escape in the open menu closes only the menu."""
    search = page.locator("#q")
    open_map(page)
    choose(page, "ui-design")
    expect(page.locator("label.search .kbd")).to_be_hidden()
    # Its tip leaves the funnel described by the kind on, after a hover and on keyboard focus.
    tip = page.locator("#tip")
    # The shorter map gets its height after its motions end. WebKit had scrolled to press the
    # row, so the page scrolls back then, and a scroll hides the tip.
    page.wait_for_function(
        "() => { const c = document.querySelector('.content');"
        " return c.scrollTop === 0 && c.scrollHeight <= c.clientHeight; }"
    )
    funnel(page).hover()
    expect(tip).to_have_text("Filter")
    page.locator("#main h1").hover()
    expect(tip).to_be_hidden()
    search.focus()
    tab_to(page, "filter:kind")
    expect(tip).to_have_text("Filter")
    expect(funnel(page)).to_have_attribute("aria-describedby", "filter-kind")
    page.locator("#main h1").click()
    page.keyboard.press("/")
    expect(search).to_be_focused()
    page.keyboard.type("ui")
    expect(search).to_have_value("ui")
    expect(page).to_have_url(re.compile(r"q=ui"))
    expect_on(page, "ui-design")

    funnel(page).click()
    expect(kinds_list(page)).to_be_focused()
    page.keyboard.press("Escape")
    expect(kinds_list(page)).to_be_hidden()
    expect(funnel(page)).to_be_focused()
    expect(search).to_have_value("ui")
    expect_on(page, "ui-design")

    search.focus()
    page.keyboard.press("Escape")
    expect(search).to_have_value("")
    expect(page).not_to_have_url(re.compile(r"q="))
    expect_on(page, "ui-design")

    page.locator('.nav a[data-view="gateway"]').click()
    expect(page.get_by_role("main").get_by_role("heading", level=1)).to_have_text("Gateway")
    expect(funnel(page)).to_have_count(0)
    expect(page.locator("label.search .kbd")).to_be_visible()
    page.locator("#main h1").click()
    page.keyboard.press("/")
    expect(search).to_be_focused()
    page.keyboard.type("e")
    expect(page).to_have_url(re.compile(r"#gateway.*q=e"))
    page.keyboard.press("Escape")
    expect(search).to_have_value("")
    expect(page).not_to_have_url(re.compile(r"q="))


def overlap(a, b):
    """Whether two boxes share any area."""
    across = a["x"] < b["x"] + b["width"] and b["x"] < a["x"] + a["width"]
    down = a["y"] < b["y"] + b["height"] and b["y"] < a["y"] + a["height"]
    return across and down


def inside(box, width: int, height: int) -> bool:
    return (
        box["x"] >= 0
        and box["y"] >= 0
        and box["x"] + box["width"] <= width
        and box["y"] + box["height"] <= height
    )


@pytest.mark.parametrize("width", [1000, 800])
def test_the_filter_in_a_narrow_window(page, demo, width):
    height = 800
    page.set_viewport_size({"width": width, "height": height})
    open_map(page)
    assert inside(funnel(page).bounding_box(), width, height)
    funnel(page).click()
    expect(kinds_list(page)).to_be_visible()
    settled(page)
    assert inside(page.locator(".filter-pick .where-menu").bounding_box(), width, height)
    kind_row(page, "ui-design").click()
    expect_on(page, "ui-design")
    settled(page)
    assert map_items(page) == skills_by_kind(page, demo)["ui-design"]

    # With a search typed, the text box keeps a few letters of room beside the chip and the funnel.
    search = page.locator("#q")
    search.fill("ui")
    expect(page).to_have_url(re.compile(r"q=ui"))
    boxes = {
        "search": search.bounding_box(),
        "chip": chip(page).bounding_box(),
        "funnel": funnel(page).bounding_box(),
    }
    letter = search.evaluate("n => parseFloat(getComputedStyle(n).fontSize)")
    assert boxes["search"]["width"] >= 3 * letter, boxes
    assert not overlap(boxes["search"], boxes["chip"]), boxes
    assert not overlap(boxes["search"], boxes["funnel"]), boxes
    assert not overlap(boxes["chip"], boxes["funnel"]), boxes
    assert inside(page.locator("label.search").bounding_box(), width, height)


def test_a_correction_moves_a_skill_into_a_task(page, demo):
    def recorded() -> tuple:
        dock = page.locator("#dock").inner_text()
        return client_files(demo.home), change_states(page, demo), dock

    open_map(page)
    choose(page, "ui-design")
    automatic, before = counts(page), recorded()
    card = page.get_by_role("button", name=re.compile(r"^ui-polish, "))
    card.click()
    tasks = details(page).get_by_role("group", name="Tasks")
    docs = tasks.get_by_role("button", name="Docs")
    expect(docs).to_have_attribute("aria-pressed", "false")
    docs.click()
    expect(docs).to_have_attribute("aria-pressed", "true")
    page.keyboard.press("Escape")
    expect(details(page)).to_be_hidden()
    assert counts(page) == {**automatic, "Docs": automatic["Docs"] + 1}
    # A correction lives in this browser only: no client file, change or preview row.
    assert recorded() == before
    choose(page, "docs")
    settled(page)
    card.click()
    tasks.get_by_role("button", name="Use automatic").click()
    expect(card).to_have_count(0)
    expect(details(page)).to_be_hidden()
    expect(funnel(page)).to_be_focused()
    expect_on(page, "docs")
    assert map_items(page) == skills_by_kind(page, demo)["docs"]
    assert counts(page) == automatic
    assert recorded() == before


def test_the_funnel_is_the_maps_and_add_is_an_icon(page, demo):
    """The funnel is on the Library map only, and the Map has no line under its title. Add is
    an icon that says its name and opens the catalogs."""
    main = page.locator("#main")
    drawer = page.locator("#drawer")
    open_map(page)
    expect(main.locator(".lede")).to_have_count(0)

    add = main.get_by_role("button", name=ADD, exact=True)
    expect(add).to_have_attribute("title", ADD)
    expect(add).to_have_text("")
    add.click()
    expect(drawer.get_by_role("button", name="On this computer")).to_be_visible()
    page.keyboard.press("Escape")
    expect(drawer.get_by_role("button", name="On this computer")).to_have_count(0)

    main.locator('[data-focus="view:list"]').click()
    expect(main.locator('[data-focus="view:list"]')).to_have_attribute("aria-pressed", "true")
    expect(main.locator(".lede")).to_have_count(1)
    expect(funnel(page)).to_have_count(0)
    main.locator('[data-focus="view:map"]').click()
    expect(funnel(page)).to_be_visible()
    for view, title in [
        ("gateway", "Gateway"),
        ("overview", "Overview"),
        ("context", "Do your skills fit?"),
        ("changes", "Changes"),
    ]:
        page.locator(f'.nav a[data-view="{view}"]').click()
        expect(main.get_by_role("heading", level=1)).to_have_text(title)
        expect(funnel(page)).to_have_count(0)


def test_the_library_head_has_no_share_setup(page, demo):
    """A Kit is built on the Kits page: the head of the Map and of the List has only Add and the
    Map | List switch, also with a task on."""
    main = page.locator("#main")
    head = main.locator(".head-actions")

    def only_add_and_the_switch() -> None:
        expect(head.locator("button")).to_have_count(3)
        assert [n.get_attribute("data-focus") for n in head.locator("button").all()] == [
            "add:plugins",
            "view:map",
            "view:list",
        ]
        expect(main.get_by_role("button", name=re.compile("^Share"))).to_have_count(0)

    open_map(page)
    only_add_and_the_switch()
    main.locator('[data-focus="view:list"]').click()
    task = main.locator('[data-focus="filter:task"]')
    expect(task).to_be_visible()
    only_add_and_the_switch()
    task.click()
    page.get_by_role("listbox", name="Tasks").get_by_role(
        "option", name=re.compile("^Docs")
    ).click()
    expect(main.locator(".kit-bulk")).to_have_count(1)
    only_add_and_the_switch()
