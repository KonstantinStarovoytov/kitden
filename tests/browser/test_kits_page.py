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
