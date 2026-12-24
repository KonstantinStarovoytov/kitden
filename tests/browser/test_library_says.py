"""The Library map says what the List says: a card with a warning, or one that needs a review, has
the amber lamp, and its Details say why on top; so does a client with a file Kitden could not read.
release-notes is in Claude Code's, Cursor's and the
shared skills folder, each with other text, so Cursor loads it three times and Codex has another."""

import re
import shutil

import pytest
from playwright.sync_api import expect

from tests.browser.conftest import wait_until
from tests.browser.test_library_address import (
    card,
    close,
    follow,
    on_map,
    open_map,
    opened,
    rescan,
)
from tests.browser.test_library_compare import OPEN, SELECTED, client, details, pair_card, settled
from tests.browser.test_limit_line import open_context
from tests.browser.test_map_stacks import cards, let_go
from tests.browser.test_one_state import project_id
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


CLIENTS = {"claude_code": "Claude Code", "codex": "Codex", "cursor": "Cursor"}
# What a client's Details say of what it loads, once every file is read.
CLAIMS = re.compile(r"On:|Nothing loaded|Nothing yet|Loads in")


def amber_clients(page, *names: str) -> None:
    """These clients have the amber lamp, and no other."""
    for name in CLIENTS:
        lamp = client(page, name).locator(".lamp")
        if name in names:
            expect(lamp).to_have_class(AMBER)
        else:
            expect(lamp).not_to_have_class(AMBER)


def press_client(page, name: str):
    """The client's Details, opened by a press on its card."""
    settled(page)
    client(page, name).click()
    opened(page, CLIENTS[name])
    return page.locator("#drawer")


def let_client_go(page, name: str) -> None:
    let_go(page, name)
    expect(page.locator("#drawer")).not_to_have_class(OPEN)


def rows_of(section):
    return section.locator(".sw-name")


def claims_nothing(page, why: str) -> None:
    """Claude Code's and Cursor's Details say `why` and claim nothing of what they load. Cursor's
    rows are there: its own ui-kit, but not pr-review of Claude Code, whose state is unknown."""
    amber_clients(page, "claude_code", "cursor")
    for name in ("claude_code", "cursor"):
        drawer = press_client(page, name)
        expect(drawer.locator(".callout")).to_have_count(1)
        expect(drawer.locator(".callout")).to_contain_text(why)
        expect(drawer).not_to_contain_text(CLAIMS)
        if name == "cursor":
            expect(rows_of(drawer).filter(has_text="ui-kit")).to_have_count(1)
            expect(rows_of(drawer).filter(has_text="pr-review")).to_have_count(0)
        let_client_go(page, name)


def words_inside(page, name: str) -> None:
    """The words of the client's card end inside its box."""
    box = client(page, name).bounding_box()
    words = client(page, name).locator(".block-words").bounding_box()
    assert words["y"] + words["height"] <= box["y"] + box["height"]
    assert words["x"] + words["width"] <= box["x"] + box["width"]


def test_a_client_says_which_file_could_not_be_read(page, demo):
    atlas = project_id(page, demo, "atlas")
    open_map(page)
    codex = client(page, "codex")
    counts = codex.locator(".block-words").inner_text()
    config = demo.home / ".codex/config.toml"
    was = config.read_text()
    try:
        config.write_text("= broken")
        rescan(page)
        expect(codex.locator(".block-words")).to_have_text("Could not read config.toml")
        amber_clients(page, "codex")
        settled(page)
        words_inside(page, "codex")
        drawer = press_client(page, "codex")
        expect(drawer.locator(".callout")).to_have_count(1)
        expect(drawer.locator(".callout > span").last).to_have_text("Could not read config.toml.")
        # No count under the name.
        expect(drawer.locator("header p")).to_have_count(0)
        let_client_go(page, "codex")
    finally:
        config.write_text(was)
        rescan(page)
    expect(codex.locator(".block-words")).to_have_text(counts)
    expect(codex.locator(".lamp")).to_have_class(re.compile(r"\bon\b"))
    amber_clients(page)

    settings = demo.home / ".claude/settings.json"
    was = settings.read_text()
    cursor = client(page, "cursor")
    try:
        settings.write_text("{")
        rescan(page)
        claims_nothing(page, "Could not read settings.json.")
        follow(page, on_map(project=atlas))
        expect(page.locator(".scope-bar.project")).to_contain_text("atlas")
        claims_nothing(page, "Could not read settings.json.")
        follow(page, on_map())
        expect(page.locator(".scope-bar.project")).to_have_count(0)
        # A narrow window: the card says the same, and a press opens no Details.
        page.set_viewport_size({"width": 390, "height": 800})
        settled(page)
        expect(cursor.locator(".block-words")).to_have_text("Could not read settings.json")
        words_inside(page, "cursor")
        cursor.click()
        expect(cursor).to_have_class(SELECTED)
        settled(page)
        expect(page.locator("#drawer")).not_to_have_class(OPEN)
        let_client_go(page, "cursor")
        page.set_viewport_size({"width": 1280, "height": 800})
    finally:
        settings.write_text(was)
        rescan(page)
    amber_clients(page)
    loads = press_client(page, "cursor").locator(".tool-list")
    expect(loads.get_by_role("heading", name="Loads in every project")).to_be_visible()
    plugins = loads.locator(".sw-row").filter(has_text="Plugin")
    expect(plugins).to_have_count(2)
    assert sorted(rows_of(plugins).all_inner_texts()) == ["superpowers", "ui-kit"]


def test_claude_code_lists_the_accounts_plugins(page, demo):
    name = "Claude account plugins and connectors"
    open_map(page)
    section = (
        press_client(page, "claude_code")
        .locator(".tool-list")
        .filter(has=page.get_by_role("heading", name="From your Claude account"))
    )
    expect(rows_of(section)).to_have_text([name])
    expect(section.locator(".sw-row")).to_contain_text("Unknown · Stored in your Claude account.")
    expect(page.locator(".map .block", has_text=name)).to_have_count(0)
