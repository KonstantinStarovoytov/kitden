"""The Kits page on the medium sample with the Kit draft's nine example skills in Claude Code: a
shelf with a card for each kind of work, and the one Kit a card starts, which another project or
client never clears without a question. Nothing is posted: a pick stays on the page."""

import re

import pytest
from playwright.sync_api import expect

from tests.browser.test_kit_draft import before_start, press

pytestmark = pytest.mark.browser

__all__ = ["before_start"]  # the fixture: the example skills

LIST = "**/api/library-list?*"


def project_id(page, name: str) -> str:
    return next(
        p["id"]
        for p in page.evaluate("fetch('/api/projects').then(r => r.json())")
        if p["path"].endswith(f"/work/{name}")
    )


def key(page, name: str):
    return page.locator(f'#main [data-focus="{name}"]')


def open_kits(page, project: str = "atlas"):
    """The Kits page on `project`, its cards in and the page's first read over: the UI & design
    card."""
    page.evaluate(f"location.hash = '#kits?project={project_id(page, project)}'")
    card = key(page, "kits:card:ui-design")
    expect(card).to_be_visible()
    expect(page.locator("#scanned")).not_to_contain_text("…")
    return card


def pick_project(page, name: str) -> None:
    page.locator("#where").click()
    page.get_by_role("listbox", name="Projects").get_by_role(
        "option", name=re.compile(rf"^{name}\b")
    ).first.click()


def start_and_leave(page) -> None:
    """A Kit from the UI & design card, then back on the shelf with its card."""
    open_kits(page).click()
    expect(page.locator("#main h1")).to_have_text("UI & design")
    expect(key(page, "kits:back")).to_be_focused()
    key(page, "kits:back").click()
    expect(key(page, "kits:resume")).to_have_text("UI & design4 items")


def test_the_shelf_lists_kinds_with_counts(page, demo):
    card = open_kits(page)
    expect(card).to_have_text("UI & design4 skills")
    expect(key(page, "kits:new")).to_have_text("New Kit")
    expect(page.get_by_role("heading", name="From your skills")).to_be_visible()
    clients = page.locator("#main").get_by_role("group", name="Client")
    expect(clients.get_by_role("button")).to_have_text(["Claude Code", "Codex", "Cursor"])
    expect(key(page, "kits:client")).to_have_text("Claude Code")

    # Another client, with no Kit, changes the cards at once and keeps the focus.
    clients.get_by_role("button", name="Codex").click()
    expect(key(page, "kits:client")).to_have_text("Codex")
    expect(card).to_have_count(0)
    expect(key(page, "kits:new")).to_be_visible()
    expect(page.locator("#main .kit-ask")).to_have_count(0)


def test_all_projects_asks_for_a_project(page, demo):
    page.evaluate("location.hash = '#kits'")
    expect(page.locator("#main")).to_contain_text("Choose a project.")
    expect(page.locator("#main .kit-card")).to_have_count(0)


def test_a_direct_load_shows_empty_places_until_the_cards_come(page, demo):
    """The page opened on a project's address never asks for a project."""
    atlas = project_id(page, "atlas")
    held: list = []
    page.route("**/api/projects", lambda route: held.append(route))
    page.evaluate(f"history.replaceState(null, '', '#kits?project={atlas}')")
    page.reload()
    places = page.locator("#main .kit-shelf .sk")
    expect(places).to_have_count(3)
    expect(page.get_by_role("heading", name="From your skills")).to_be_visible()
    expect(page.locator("#main")).not_to_contain_text("Choose a project.")
    page.route("**/api/projects", lambda route: route.continue_())
    for route in held:
        route.continue_()
    expect(key(page, "kits:card:ui-design")).to_be_visible()
    expect(places).to_have_count(0)


def test_another_project_asks_before_clearing_a_kit(page, demo):
    start_and_leave(page)
    atlas = project_id(page, "atlas")
    main = page.locator("#main")

    pick_project(page, "website")
    expect(main).to_contain_text("Clear this Kit and switch?")
    expect(main.locator(".kit-card")).to_have_count(0)
    press(page, main.get_by_role("button", name="Cancel"))
    expect(key(page, "kits:resume")).to_have_text("UI & design4 items")
    expect(key(page, "kits:resume")).to_be_focused()
    assert f"project={atlas}" in page.url

    pick_project(page, "website")
    main.get_by_role("button", name="Clear and switch").click()
    expect(key(page, "kits:new")).to_be_visible()
    expect(key(page, "kits:resume")).to_have_count(0)
    assert f"project={atlas}" not in page.url


def test_the_question_shows_over_the_build_screen_too(page, demo):
    open_kits(page).click()
    expect(key(page, "kits:back")).to_be_visible()
    main = page.locator("#main")
    pick_project(page, "website")
    expect(main).to_contain_text("Clear this Kit and switch?")
    press(page, main.get_by_role("button", name="Cancel"))
    expect(main.locator(".kit-ask")).to_have_count(0)
    expect(key(page, "kits:back")).to_be_focused()
    expect(main.locator("h1")).to_have_text("UI & design")


def test_another_client_or_card_asks_before_clearing_a_kit(page, demo):
    start_and_leave(page)
    main = page.locator("#main")
    codex = main.get_by_role("group", name="Client").get_by_role("button", name="Codex")
    for pressed in (codex, key(page, "kits:card:testing"), key(page, "kits:new")):
        pressed.click()
        expect(main).to_contain_text("Clear this Kit and switch?")
        expect(key(page, "kit:switch")).to_be_focused()
        main.get_by_role("button", name="Cancel").click()
        expect(key(page, "kits:resume")).to_be_focused()
        expect(key(page, "kits:client")).to_have_text("Claude Code")
    codex.click()
    main.get_by_role("button", name="Clear and switch").click()
    expect(key(page, "kits:client")).to_have_text("Codex")
    expect(key(page, "kits:client")).to_be_focused()
    expect(key(page, "kits:resume")).to_have_count(0)


def test_an_empty_kit_goes_without_a_question(page, demo):
    open_kits(page)
    key(page, "kits:new").click()
    expect(page.locator("#main h1")).to_have_text("atlas")
    key(page, "kits:back").click()
    expect(key(page, "kits:new")).to_be_focused()
    expect(key(page, "kits:resume")).to_have_count(0)


def test_a_kit_whose_client_is_gone_offers_only_clear(page, demo):
    start_and_leave(page)

    def without_claude(route):
        found = route.fetch().json()
        for client in found:
            if client["id"] == "claude_code":
                client["status"] = "off"
        route.fulfill(json=found)

    page.route("**/api/clients", without_claude)
    page.locator("#rescan").click()
    main = page.locator("#main")
    expect(main).to_contain_text("Its project or client is not here any more.")
    expect(main.get_by_role("button")).to_have_text(["Clear Kit"])
    main.get_by_role("button", name="Clear Kit").click()
    expect(key(page, "kits:client")).to_have_text("Codex")


def test_a_failed_read_says_so_and_tries_again(page, demo):
    open_kits(page)
    # A 200 that is not JSON: a refused read would be a console error, which fails the test.
    page.route(LIST, lambda route: route.fulfill(body="no"))
    pick_project(page, "website")
    expect(page.locator("#main")).to_contain_text("Could not read the items.")
    page.unroute(LIST)
    page.locator("#main").get_by_role("button", name="Try again").click()
    expect(key(page, "kits:new")).to_be_visible()


def test_the_shelf_posts_nothing(page, demo):
    sent: list[str] = []
    page.on("request", lambda request: request.method != "GET" and sent.append(request.url))
    start_and_leave(page)
    assert sent == []


def test_the_cards_stand_in_one_column_in_a_narrow_window(page, demo):
    page.set_viewport_size({"width": 390, "height": 900})
    open_kits(page)
    boxes = [card.bounding_box() for card in page.locator("#main .kit-card").all()]
    assert len(boxes) > 2 and len({box["x"] for box in boxes}) == 1
    assert all(box["x"] >= 0 and box["x"] + box["width"] <= 390 for box in boxes)


# The builder ------------------------------------------------------------------------------------


def cells(page, pressed: bool | None = None):
    """The Kit column's cells: all, or those with their item in (or not in) the Kit."""
    state = "" if pressed is None else f'[aria-pressed="{str(pressed).lower()}"]'
    return page.locator(f"#main button.mirror-cell{state}")


def card_cells(page):
    """The UI & design group's cells with their skill in the Kit."""
    return page.locator(
        '#main [data-focus^="kits:row:ui-design:"][aria-pressed="true"]',
    )


def in_kit(page):
    return page.locator("#main .kit-mark")


def add(page, name: str):
    return page.locator("#main").get_by_role("button", name=f"Add {name} to Kit", exact=True)


def room(page):
    return page.locator("#main .kit-room-line")


def new_kit(page) -> None:
    open_kits(page)
    key(page, "kits:new").click()
    expect(in_kit(page)).to_have_text("0")
    expect(cells(page)).not_to_have_count(0)


def test_a_plus_puts_a_skill_in_the_kit_and_a_second_press_takes_it_out(page, demo):
    new_kit(page)
    plus = add(page, "design-tokens")
    expect(plus).to_have_attribute("aria-pressed", "false")
    plus.click()
    expect(plus).to_have_attribute("aria-pressed", "true")
    expect(cells(page, True)).to_have_count(1)
    expect(in_kit(page)).to_have_text("1")
    plus.click()
    expect(plus).to_have_attribute("aria-pressed", "false")
    expect(in_kit(page)).to_have_text("0")


def test_a_card_opens_the_builder_with_its_skills_in(page, demo):
    open_kits(page).click()
    expect(card_cells(page)).to_have_count(4)
    expect(in_kit(page)).to_have_text("4")
    heads = page.locator("#main .kit-mirror > .mirror-client")
    expect(heads).to_have_text(["Claude Code", "Kit4"])
    # Each row is the client's item, an arrow and the Kit's cell; the group's name stands over them.
    expect(page.get_by_role("heading", name="UI & design", level=2)).to_be_visible()
    expect(page.locator("#main span.mirror-cell").filter(has_text="design-tokens")).to_have_count(1)


def test_a_failed_read_keeps_the_picks_and_empty_rows_stand_while_it_runs_again(page, demo):
    open_kits(page).click()
    expect(card_cells(page)).to_have_count(4)
    main = page.locator("#main")
    # A 200 that is not JSON: a refused read would be a console error, which fails the test.
    page.route(LIST, lambda route: route.fulfill(body="no"))
    page.locator("#rescan").click()
    expect(main).to_contain_text("Could not read the items.")
    expect(cells(page)).to_have_count(0)

    held: list = []
    page.route(LIST, lambda route: held.append(route))
    main.get_by_role("button", name="Try again").click()
    empty = main.locator(".kit-mirror > .sk")
    expect(empty).to_have_count(6)
    page.route(LIST, lambda route: route.continue_())
    for route in held:
        route.continue_()
    expect(empty).to_have_count(0)
    expect(card_cells(page)).to_have_count(4)


def test_a_group_button_and_select_all(page, demo):
    new_kit(page)
    group = key(page, "kits:group:ui-design")
    expect(group).to_have_accessible_name("Add UI & design to Kit")
    group.click()
    expect(in_kit(page)).to_have_text("4")
    expect(group).to_have_accessible_name("Remove UI & design from Kit")
    group.click()
    expect(in_kit(page)).to_have_text("0")
    expect(group).to_have_accessible_name("Add UI & design to Kit")

    every = key(page, "kits:all")
    expect(every).to_have_text("Select all")
    every.click()
    expect(every).to_have_text("Clear selection")
    expect(cells(page, True)).not_to_have_count(0)
    expect(group).to_have_accessible_name("Remove UI & design from Kit")
    every.click()
    expect(every).to_have_text("Select all")
    expect(cells(page, True)).to_have_count(0)
    expect(in_kit(page)).to_have_text("0")


def test_a_skill_with_two_kinds_turns_in_both_groups(page, demo):
    atlas = project_id(page, "atlas")
    page.evaluate(
        """async (project) => {
          const url = `/api/library-list?project=${project}&kind=plugin&show=mine`;
          const list = await fetch(url).then((r) => r.json());
          const items = list.groups.flatMap((group) => group.items);
          const { id } = items.find((item) => item.name === "design-tokens");
          const skills = { [id]: ["ui-design", "testing"] };
          localStorage.setItem("kitden-skill-tasks", JSON.stringify({ v: 1, skills }));
        }""",
        atlas,
    )
    new_kit(page)
    both = add(page, "design-tokens")
    expect(both).to_have_count(2)
    both.first.click()
    for one in both.all():
        expect(one).to_have_attribute("aria-pressed", "true")
    expect(in_kit(page)).to_have_text("1")
    both.last.click()
    expect(cells(page, True)).to_have_count(0)
    expect(in_kit(page)).to_have_text("0")


def test_a_row_says_why_it_cannot_go_in(page, demo):
    """A skill another source has by name too goes in only by its own plus; one that is off here
    has none."""

    def changed(route):
        found = route.fetch().json()
        for item in (item for group in found["groups"] for item in group["items"]):
            if item["name"] == "design-tokens":
                item["same_name"] = True
            if item["name"] == "frontend-design":
                item["cells"]["claude_code"]["state"] = "off"
        route.fulfill(json=found)

    page.route(LIST, changed)
    new_kit(page)
    same = page.locator("#main .mirror-note").filter(has_text="Another source has a skill")
    expect(same).to_be_visible()
    expect(
        page.locator("#main span.mirror-cell").filter(has_text="frontend-design")
    ).to_be_visible()
    expect(add(page, "frontend-design")).to_have_count(0)
    expect(page.locator("#main")).to_contain_text("Kitden cannot tell which copy loads here")

    key(page, "kits:group:ui-design").click()
    expect(in_kit(page)).to_have_text("2")
    plus = add(page, "design-tokens")
    expect(plus).to_have_attribute("aria-pressed", "false")
    plus.click()
    expect(in_kit(page)).to_have_text("3")
    expect(same).to_be_hidden()


def test_a_pick_keeps_the_other_rows_nodes(page, demo):
    new_kit(page)
    page.locator("#main").evaluate("main => { main.querySelector('h1').dataset.flag = '1'; }")
    other = add(page, "frontend-design")
    other.evaluate("node => { node.dataset.flag = '1'; }")
    plus = add(page, "design-tokens")
    press(page, plus)
    expect(plus).to_have_attribute("aria-pressed", "true")
    # The arrow has turned into the check: its shaft is gone.
    shaft = plus.locator("xpath=preceding-sibling::*[1]").locator("path").first
    expect(shaft).to_have_css("opacity", "0")
    expect(page.locator("#main [data-flag]")).to_have_count(2)
    expect(plus).to_be_focused()
    # A redraw of the page puts the same nodes back.
    # The read after the rescan is held, so the draw counted is the one its answer makes.
    held: list = []
    page.route(LIST, lambda route: held.append(route))
    page.locator("#rescan").click()
    for _ in range(150):
        if held:
            break
        page.wait_for_timeout(100)
    assert held, "the rescan read no items"
    page.evaluate(
        """() => {
          window.draws = 0;
          new MutationObserver(() => { window.draws += 1; })
            .observe(document.querySelector("#main"), { childList: true });
        }"""
    )
    page.route(LIST, lambda route: route.continue_())
    for route in held:
        route.continue_()
    page.wait_for_function("() => window.draws > 0", timeout=15_000)
    expect(page.locator("#main [data-flag]")).to_have_count(2)
    expect(plus).to_have_attribute("aria-pressed", "true")


def test_the_kit_stays_after_a_visit_to_the_library(page, demo):
    new_kit(page)
    # The page is left while the arrow is still on its way: it comes back as a whole check.
    page.evaluate(
        """() => {
          document.querySelector('#main [aria-label="Add design-tokens to Kit"]').click();
          document.querySelector('.nav [data-view="library"]').click();
        }"""
    )
    expect(page.locator("#main h1")).to_have_text("Library")
    page.get_by_role("link", name="Kits", exact=True).click()
    plus = add(page, "design-tokens")
    expect(plus).to_have_attribute("aria-pressed", "true")
    expect(in_kit(page)).to_have_text("1")
    shaft = plus.locator("xpath=preceding-sibling::*[1]").locator("path").first
    expect(shaft).to_have_css("opacity", "0")


def test_the_pill_keeps_the_client_in_force_while_a_project_is_read(page, demo):
    open_kits(page)
    held: list = []
    page.route("**/api/projects", lambda route: held.append(route))
    pick_project(page, "website")
    expect(page.locator("#main")).to_have_class(re.compile(r"\bpending\b"))
    codex = page.locator("#main").get_by_role("group", name="Client").get_by_role("button")
    press(page, codex.nth(1))
    page.wait_for_timeout(300)
    expect(page.locator("#main")).to_have_class(re.compile(r"\bpending\b"))
    expect(codex.nth(0)).to_have_attribute("aria-pressed", "true")
    expect(codex.nth(1)).to_have_attribute("aria-pressed", "false")
    page.route("**/api/projects", lambda route: route.continue_())
    for route in held:
        route.continue_()


class TestPastFifty:
    """51 skills of one kind: more than a Kit holds."""

    @pytest.fixture
    def before_start(self):
        def add_skills(home) -> None:
            for number in range(51):
                name = f"unit-testing-{number:02}"
                skill = home / ".claude/skills" / name / "SKILL.md"
                skill.parent.mkdir(parents=True, exist_ok=True)
                skill.write_text(f"---\nname: {name}\ndescription: Unit testing.\n---\n")

        return add_skills

    def test_past_fifty_a_bulk_press_adds_none(self, page, demo):
        page.evaluate(f"location.hash = '#kits?project={project_id(page, 'atlas')}'")
        card = key(page, "kits:card:testing")
        expect(card).to_have_text("Testing51 skills")
        card.click()
        empty = "0 selected. Choose up to 50 more."
        expect(room(page)).to_have_text(empty)
        expect(cells(page, True)).to_have_count(0)

        # A press that works takes the words away; a bulk press past the limit brings them back.
        first = add(page, "unit-testing-00")
        first.click()
        expect(room(page)).to_have_text("")
        first.click()
        for bulk in ("kits:all", "kits:group:testing"):
            key(page, bulk).click()
            expect(room(page)).to_have_text(empty)
            expect(in_kit(page)).to_have_text("0")
            first.click()
            expect(room(page)).to_have_text("")
            first.click()

        page.evaluate(
            """() => {
              for (let n = 0; n < 50; n++) {
                const name = `unit-testing-${String(n).padStart(2, "0")}`;
                document.querySelector(`#main [aria-label="Add ${name} to Kit"]`).click();
              }
            }"""
        )
        expect(in_kit(page)).to_have_text("50")
        last = add(page, "unit-testing-50")
        last.click()
        expect(room(page)).to_have_text("50 selected, the most a Kit holds.")
        expect(room(page)).to_be_in_viewport()
        expect(last).to_have_attribute("aria-pressed", "false")
        expect(in_kit(page)).to_have_text("50")
        first.click()
        expect(room(page)).to_have_text("")
