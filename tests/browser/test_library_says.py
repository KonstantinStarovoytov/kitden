"""The Library map says what the List says: a card with a warning, or one that needs a review, has
the amber lamp, and its Details say why on top. release-notes is in Claude Code's, Cursor's and the
shared skills folder, each with other text, so Cursor loads it three times and Codex has another."""

import re
import shutil

import pytest
from playwright.sync_api import expect

from tests.browser.conftest import wait_until
from tests.browser.test_library_address import card, close, open_map, opened, rescan
from tests.browser.test_library_compare import client, details, pair_card, settled
from tests.browser.test_limit_line import open_context
from tests.browser.test_map_stacks import cards, let_go
from tests.unit.test_context_view import skill

pytestmark = pytest.mark.browser

NAME = "release-notes"
AMBER = re.compile(r"\bwarn\b")
SAYS = "Cursor loads it 3 times. Same name, another source."
YOURS = '[data-focus="block:stack:group:skills:all"]'


@pytest.fixture
def before_start():
    def write(home):
        for folder in (".claude", ".cursor", ".agents"):
            skill(home / folder / "skills", NAME, f"Write the notes, as {folder} says.")

    return write


def open_yours(page) -> None:
    """The map with Your skills open."""
    open_map(page)
    page.locator(YOURS).click()
    expect(card(page, NAME)).to_be_visible()
    settled(page)


def state(page):
    return details(page).locator("dl.facts dt", has_text="State").locator("+ dd")


def one_warning(page) -> None:
    """The drawer has one callout, first in its body, and Cursor's three copies right under it."""
    drawer = page.locator("#drawer")
    expect(drawer.locator(".callout")).to_have_count(1)
    expect(drawer.locator(".body > :nth-child(1).callout")).to_contain_text(SAYS)
    copies = drawer.locator(".body > :nth-child(2).copies")
    rows = copies.get_by_role("list", name="Copies in Cursor").get_by_role("listitem")
    expect(rows).to_have_count(3)


def test_a_card_with_a_warning_has_an_amber_lamp(page, demo):
    open_yours(page)
    warned = card(page, NAME)
    expect(warned.locator(".mark")).to_have_class(AMBER)
    expect(warned).to_have_accessible_name(
        re.compile("Cursor loads it 3 times, Needs review in Codex")
    )
    expect(card(page, "brandkit").locator(".mark")).not_to_have_class(AMBER)
    warned.click()
    opened(page, NAME)
    expect(details(page).get_by_role("note").first).to_contain_text(SAYS)
    one_warning(page)
    expect(state(page)).to_have_text("On in Claude Code, Cursor · Needs review in Codex")


def test_a_folded_stack_shows_its_warned_card(page, demo):
    open_map(page)
    node = page.locator(YOURS)
    mark = node.locator(".stack-face .mark")

    def warned_in_front() -> None:
        wait_until(
            lambda: [c["name"] for c in cards(node)] == ["brandkit", "code-review", NAME],
        )
        expect(mark).to_have_class(AMBER)
        expect(node).to_have_accessible_name(
            re.compile(f"{NAME}: Cursor loads it 3 times, Needs review in Codex$")
        )

    warned_in_front()
    answer = page.evaluate("fetch('/api/library-map').then((answer) => answer.json())")
    items = next(g for g in answer["groups"] if g["key"] == "skills")["items"]
    mine = [item["name"] for item in items if item["by"].get("claude_code") == "on"]
    client(page, "claude_code").click()
    expect(node.locator(".stack-pill")).to_have_text(f"{len(mine)} of {len(items)}")
    lit = [c["name"] for c in cards(node) if not c["dim"]]
    # Its own cards, the warned one last among them.
    assert lit == [*[name for name in mine if name != NAME][:2], NAME]
    let_go(page, "claude_code")
    expect(node.locator(".stack-pill")).to_have_text(f"+{len(items) - 3}")
    warned_in_front()


def test_a_review_the_list_shows_is_amber_on_the_map(page, demo):
    name = "brainstorming"
    open_yours(page)
    skill(demo.home / ".agents/skills", name, "Another way to think.")
    try:
        rescan(page)
        warned = card(page, name)
        expect(warned.locator(".mark")).to_have_class(AMBER)
        settled(page)
        warned.click()
        opened(page, name)
        expect(details(page).locator(".callout")).to_contain_text("Same name, another source.")
        expect(state(page)).to_have_text("Needs review in Codex, Cursor")
        close(page)
        client(page, "claude_code").click()
        client(page, "codex").click()
        page.mouse.move(5, 5)
        pair_card(page, ("claude_code", "codex"))
        settled(page)
        expect(warned.locator(".lamp")).to_have_class(AMBER)
        expect(warned).to_contain_text("Needs review in Codex")
    finally:
        shutil.rmtree(demo.home / ".agents/skills" / name)


def test_a_warning_is_said_once_wherever_details_open(page, demo):
    page.evaluate(f"location.hash = '#library?kind=skill&view=list&sel=skill:{NAME}'")
    opened(page, NAME)
    one_warning(page)
    close(page)
    open_context(page)
    page.locator(f'.ctx-pill[data-skill="{NAME}"]').first.click()
    wait_until(lambda: page.evaluate("location.hash").startswith("#context"))
    opened(page, NAME)
    one_warning(page)
