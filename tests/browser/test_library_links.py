"""A link from another page opens the card it is about on the Library's map, also when two cards
have one name; an item with no card on the map opens on the List."""

import json
import re
import shutil

import pytest
from playwright.sync_api import expect

from tests.browser.conftest import origin, wait_until
from tests.browser.test_library_address import LIST, address, follow, named, opened
from tests.browser.test_library_compare import SELECTED, details, settled
from tests.browser.test_one_state import project_id
from tests.unit.test_context_view import skill

pytestmark = pytest.mark.browser

CACHE = ".claude/plugins/cache/demo-market"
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


def one_name_twice(home) -> None:
    """Skills of one name in two plugins, a folder that is not named as its skill, an older
    install of superpowers with a skill of its own, and a copy of Codex's own skill in atlas."""
    superpowers = home / CACHE / "superpowers/7.0.0/skills"
    pr_review = home / CACHE / "pr-review/1.0.0/skills"
    shutil.copytree(superpowers / "brainstorming", pr_review / "brainstorming")
    (superpowers / "planning").rename(superpowers / "alias-folder")
    skill(pr_review, "planning", "Use it in a test.")
    declared = pr_review / "planning/SKILL.md"
    declared.write_text(declared.read_text().replace("name: planning", "name: different-skill"))
    older = home / CACHE / "superpowers/6.0.0"
    skill(older / "skills", "old-skill", "Use it in a test.")
    installed = home / ".claude/plugins/installed_plugins.json"
    record = json.loads(installed.read_text())
    installs = record["plugins"]["superpowers@demo-market"]
    installs.append({**installs[0], "installPath": str(older), "version": "6.0.0"})
    installed.write_text(json.dumps(record))
    skill(home / "work/atlas/.agents/skills", "skill-installer", "Use it in a test.")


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
def test_a_note_kitden_cannot_place_opens_the_list(page, demo):
    with page.expect_response(LIST):
        press_note(page, "old-skill")
    # The rows are in: what they open, they open now.
    expect(page.get_by_role("main").get_by_role("row").first).to_be_visible()
    page.wait_for_timeout(300)
    assert "view=list" in address(page)
    assert named(page) == "skill:old-skill"
    assert set(titles(page)) <= {"old-skill"}


@pytest.mark.parametrize("before_start", [as_it_is], indirect=True)
def test_the_account_note_opens_the_list(page, demo):
    press_note(page, ACCOUNT)
    for again in (False, True):
        if again:
            page.reload()
        opened(page, ACCOUNT)
        assert "view=list" in address(page)
        assert named(page) == f"plugin:{ACCOUNT}"
        expect(details(page)).to_contain_text("Stored in your Claude account.")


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

    follow(page, "#library?view=map&sel=built_in:skill-installer")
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
