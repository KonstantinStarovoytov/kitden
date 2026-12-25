"""A link from another page, or a skill's name in the address, opens the card it is about on the
Library's map, also when two cards have one name. An add says when the client has the plugin from
another marketplace."""

import re

import pytest
from playwright.sync_api import expect

from tests.browser.conftest import origin, wait_until
from tests.browser.test_library_address import (
    NOTE_WRITES,
    address,
    close,
    follow,
    named,
    opened,
    plain,
    written,
)
from tests.browser.test_library_compare import SELECTED, client, details, settled
from tests.browser.test_map_drag import still_box
from tests.browser.test_one_state import project_id
from tests.unit.test_library_map import SECOND, one_name_twice, superpowers_twice

pytestmark = pytest.mark.browser

ACCOUNT = "Claude account plugins and connectors"
# Every title Details show, in order, so one that shows for a moment is seen too.
NOTE_TITLES = """() => {
  window.titles = [];
  const drawer = document.querySelector("#drawer");
  const look = () => {
    const title = drawer.classList.contains("open") && drawer.querySelector("h1");
    if (title && window.titles.at(-1) !== title.textContent) window.titles.push(title.textContent);
  };
  new MutationObserver(look).observe(drawer, { childList: true, subtree: true, attributes: true });
}"""


@pytest.fixture
def before_start(request):
    return request.param


def as_it_is(home) -> None:
    """The plain sample."""


def one_name_twice_unread(home) -> None:
    """The same, and Kitden cannot read On or Off: a note names each of those skills."""
    one_name_twice(home)
    (home / ".claude/settings.json").write_text("{")


def notes(page):
    """The notes of the Overview, all in sight: the fold and each row of many are open."""
    page.locator('.nav a[data-view="overview"]').click()
    fold = page.get_by_role("button", name=re.compile(r"^(Show|Hide) \d+ notes?"))
    if fold.get_attribute("aria-expanded") == "false":
        fold.click()
    expect(page.locator(".ov-notes .ov-note").first).to_be_visible()
    folded = page.locator('.ov-note-group[aria-expanded="false"]')
    while folded.count():
        folded.first.click()
    settled(page)
    return page.locator(".ov-note:not(.ov-note-group)")


def press_note(page, name: str) -> None:
    page.evaluate(NOTE_TITLES)
    notes(page).filter(has_text=re.compile(rf"^{re.escape(name)} ")).first.click()
    wait_until(lambda: address(page).startswith("#library"))


def titles(page) -> list[str]:
    return page.evaluate("window.titles")


def selected(page):
    return page.locator(".map .block.selected")


@pytest.mark.parametrize("before_start", [one_name_twice_unread], indirect=True)
def test_a_note_opens_the_card_it_is_about(page, demo):
    for name, plugin, folder in (
        ("brainstorming", "superpowers", "brainstorming"),
        ("planning", "superpowers", "alias-folder"),
        ("different-skill", "pr-review", "planning"),
    ):
        card = f"part:{plugin}@demo-market/skills/{folder}"
        press_note(page, name)
        opened(page, folder)
        assert titles(page)[0] == folder
        for again in (False, True):
            if again:
                page.reload()
                opened(page, folder)
            assert named(page) == card
            assert "view=list" not in address(page)
            expect(selected(page)).to_have_count(1)
            focus = selected(page).get_attribute("data-focus")
            assert focus.startswith("block:part:") and focus.endswith(f":skills:{folder}")
            expect(details(page)).to_contain_text(plugin)


@pytest.mark.parametrize("before_start", [one_name_twice_unread], indirect=True)
def test_a_note_on_a_second_version_opens_its_plugin(page, demo):
    press_note(page, "old-skill")
    for again in (False, True):
        if again:
            page.reload()
        opened(page, "superpowers")
        assert named(page) == "plugin:superpowers@demo-market"
        assert "view=list" not in address(page)
        expect(selected(page)).to_have_count(1)


@pytest.mark.parametrize("before_start", [as_it_is], indirect=True)
def test_the_account_note_opens_claude_codes_card(page, demo):
    kept = details(page).get_by_role("heading", name="From your Claude account")
    for height in (800, 500):
        page.set_viewport_size({"width": 1280, "height": height})
        press_note(page, ACCOUNT)
        opened(page, "Claude Code")
        settled(page)
        assert named(page) == "client:claude_code"
        assert "view=list" not in address(page)
        expect(details(page)).to_contain_text(ACCOUNT)
        expect(kept).to_be_in_viewport(ratio=1)
    page.reload()
    opened(page, "Claude Code")
    assert named(page) == "client:claude_code"
    # In a narrow window Details are the drawer over the page.
    close(page)
    page.set_viewport_size({"width": 390, "height": 800})
    press_note(page, ACCOUNT)
    opened(page, "Claude Code")
    settled(page)
    assert named(page) == "client:claude_code"
    drawer = page.get_by_role("dialog", name="Claude Code")
    expect(drawer).to_contain_text(ACCOUNT)
    expect(drawer.get_by_role("heading", name="From your Claude account")).to_be_in_viewport(
        ratio=1
    )


@pytest.mark.parametrize("before_start", [one_name_twice], indirect=True)
def test_a_skills_name_opens_the_right_plugin(page, demo):
    card = "part:superpowers@demo-market/skills/brainstorming"
    page.evaluate(NOTE_WRITES)
    for old in ("", "view=list&"):
        page.evaluate("window.written = []")
        follow(page, f"#library?{old}sel=skill:brainstorming")
        opened(page, "brainstorming")
        wait_until(lambda: named(page) == card)
        assert "pushState" not in [method for method, _ in written(page)]
        for step in (lambda: None, page.reload, lambda: (notes(page), page.go_back())):
            step()
            opened(page, "brainstorming")
            assert named(page) == card
            expect(selected(page)).to_have_count(1)
            expect(details(page)).to_contain_text("superpowers")
        page.evaluate(NOTE_WRITES)
        follow(page, "#library")
        plain(page)
    # Its folder is named planning, and no client has a skill row of its own name.
    follow(page, "#library?sel=skill:different-skill")
    plain(page)


@pytest.mark.parametrize("before_start", [one_name_twice], indirect=True)
def test_a_projects_own_skill_comes_before_codexs(page, demo):
    atlas = project_id(page, demo, "atlas")
    page.evaluate(NOTE_WRITES)
    for old in ("", "view=list&"):
        page.evaluate("window.written = []")
        follow(page, f"#library?{old}project={atlas}&sel=skill:skill-installer")
        opened(page, "skill-installer")
        assert "pushState" not in [method for method, _ in written(page)]
        for again in (False, True):
            if again:
                page.reload()
            opened(page, "skill-installer")
            assert named(page) == "skill:skill-installer"
            expect(details(page)).not_to_contain_text("Built into Codex")
        page.evaluate(NOTE_WRITES)
        follow(page, f"#library?{old}project={atlas}&sel=built_in:skill-installer")
        expect(details(page)).to_contain_text("Built into Codex")
        opened(page, "skill-installer")
        assert named(page) == "built_in:skill-installer"
        assert "pushState" not in [method for method, _ in written(page)]
        follow(page, "#library")
        plain(page)


@pytest.mark.parametrize("before_start", [superpowers_twice], indirect=True)
def test_an_add_says_the_second_source(page, demo):
    dock = page.locator("#dock")
    install = {
        "kind": "plugin.install",
        "targets": [{"client": "codex"}],
        "params": {"plugin": "superpowers@demo-market"},
    }

    def asks(add) -> None:
        """`add` asks for the install in Codex, and its review says the second source."""
        with page.expect_request("**/api/batch/preview") as asked:
            add()
        (request,) = asked.value.post_data_json["requests"]
        assert {key: request[key] for key in install} == install
        dock.get_by_role("button", name="Show changes").click()
        review = page.get_by_role("complementary").filter(has_text="Review change")
        expect(review).to_contain_text(SECOND)

    follow(page, "#library?sel=plugin:superpowers@demo-market")
    opened(page, "superpowers")
    details(page).get_by_role("button", name="Add to Codex…").click()
    asks(details(page).get_by_role("checkbox", name=re.compile("^Codex, ")).click)
    dock.get_by_role("button", name="Cancel", exact=True).click()
    expect(dock.get_by_role("button", name="Show changes")).to_have_count(0)
    follow(page, "#library")
    plain(page)

    def drop() -> None:
        # The other superpowers, from other-market, holds nothing.
        start = still_box(page.get_by_role("button", name=re.compile("^superpowers, 2 items")))
        end = still_box(client(page, "codex"))
        page.mouse.move(start["x"] + start["width"] / 3, start["y"] + start["height"] / 2)
        page.mouse.down()
        page.mouse.move(end["x"] + end["width"] / 2, end["y"] + end["height"] / 2, steps=20)
        page.mouse.up()

    asks(drop)


@pytest.mark.parametrize("before_start", [one_name_twice], indirect=True)
def test_a_change_to_a_built_in_skill_opens_the_built_in_card(page, demo):
    atlas = project_id(page, demo, "atlas")
    answer = page.request.get(f"{origin(demo)}/api/library-map?project={atlas}").json()
    ids = {
        group["key"]: item["id"]
        for group in answer["groups"]
        for item in group["items"]
        if item["name"] == "skill-installer"
    }
    assert set(ids) == {"built_in_codex", "project"}

    def block(key: str):
        return page.locator(f'[data-focus="block:item:{ids[key]}"]')

    follow(page, "#library?sel=built_in:skill-installer")
    opened(page, "skill-installer")
    details(page).get_by_role("button", name="Off", exact=True).click()
    page.locator("#dock").get_by_role("button", name="Apply").click()
    expect(page.get_by_role("button", name="Undo")).to_be_visible()
    follow(page, f"#changes?project={atlas}")
    page.locator("[data-change]").first.click()
    page.evaluate(NOTE_TITLES)
    details(page).get_by_role("button", name="See it on the map").click()
    wait_until(lambda: named(page) == "built_in:skill-installer")
    opened(page, "skill-installer")
    expect(block("built_in_codex")).to_have_class(SELECTED)
    expect(selected(page)).to_have_count(1)
    expect(details(page)).to_contain_text("Built into Codex")
    # The project's own skill of that name is another card.
    settled(page)
    folded = page.locator('[data-focus="block:stack:group:project:all"]')
    if folded.count():
        folded.click()
    block("project").click()
    wait_until(lambda: named(page) == "skill:skill-installer")
    for again in (False, True):
        if again:
            page.reload()
        opened(page, "skill-installer")
        expect(block("project")).to_have_class(SELECTED)
        expect(details(page)).not_to_contain_text("Built into Codex")
        assert named(page) == "skill:skill-installer"
