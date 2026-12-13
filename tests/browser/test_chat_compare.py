"""Compare with… on Context, on the medium sample with synthetic chats written in before the page
starts (fake ids, no real logs): in `site20` the 20-to-16 example of examples/chat-cases.json
(old: 20 skills in full; new: 16 in full and 4 by name only); in `lab` a skill whose file changed
between the two chats; in `solo` one chat only."""

import re
import time

import pytest
from playwright.sync_api import expect

from tests.browser.conftest import new_tab
from tests.browser.test_gone_preview import own_errors
from tests.browser.test_one_state import project_id
from tests.unit.test_chat_compare import (
    BETWEEN,
    LEFT_AT,
    RIGHT_AT,
    claude_chat,
    project,
    skill,
    text,
)

pytestmark = pytest.mark.browser

NAMES = [f"s{n:02}" for n in range(20)]


def compare_chats(home):
    """The synthetic projects and chats; the skills' files were last changed before both chats,
    but `u1`'s, changed between them."""
    skills = home / ".claude/skills"
    for name in [*NAMES, "k1"]:
        skill(skills, name, text(name))
    skill(skills, "u1", text("u1"), BETWEEN)
    site = project(home, "work/site20")
    claude_chat(home, "old", site, {n: text(n) for n in NAMES}, LEFT_AT, slug="site20")
    later = {n: (None if n in NAMES[-4:] else text(n)) for n in NAMES}
    claude_chat(home, "new", site, later, RIGHT_AT, slug="site20")
    lab = project(home, "work/lab")
    both = {"k1": text("k1"), "u1": text("u1")}
    claude_chat(home, "lab-old", lab, both, LEFT_AT, model="claude-sonnet-4-6", slug="lab")
    claude_chat(home, "lab-new", lab, both, RIGHT_AT, slug="lab")
    solo = project(home, "work/solo")
    claude_chat(home, "solo-one", solo, {"k1": text("k1")}, RIGHT_AT, slug="solo")


@pytest.fixture
def before_start():
    return compare_chats


def context(page, demo, folder: str):
    """Context on Claude Code in the project `folder`, once its read is in and the page has
    stopped drawing (as test_chat_menu.context)."""
    progress = page.url.split("#")[0].split("?")[0] + "api/progress"
    deadline = time.monotonic() + 30
    while not all(step["done"] for step in page.request.get(progress).json()["steps"]):
        assert time.monotonic() < deadline, "the first scan did not finish"
        time.sleep(0.1)
    pid = project_id(page, demo, folder)
    with page.expect_response(lambda answer: "/api/context" in answer.url):
        page.evaluate(f"location.hash = '#context?project={pid}&sel=client%3Aclaude_code'")
    main = page.get_by_role("main")
    control = main.get_by_role("button", name="Compare with…")
    expect(control).to_be_visible()
    deadline = time.monotonic() + 15
    while True:
        page.evaluate("document.querySelector('.cmp-tag').dataset.seen = '1'")
        page.wait_for_timeout(700)
        if page.evaluate("document.querySelector('.cmp-tag').dataset.seen === '1'"):
            break
        assert time.monotonic() < deadline, "the page kept drawing"
    return main, control


def compare(page, main, control, row: str):
    """Open Compare with… with a press and pick the row that starts with `row`."""
    control.click()
    main.get_by_role("listbox", name="Chats to compare").get_by_role(
        "option", name=re.compile(rf"^{re.escape(row)}")
    ).click()
    return page.locator("#drawer")


def body_rows(panel):
    return panel.get_by_role("row").filter(has=panel.page.get_by_role("rowheader"))


def test_twenty_then_sixteen_shows_four_changed_and_show_all_the_rest(page, demo):
    main, control = context(page, demo, "site20")
    panel = compare(page, main, control, "Nov 5")
    expect(panel).to_contain_text("Claude Code")
    expect(panel.locator(".facts")).to_contain_text(
        re.compile(r"Earlier\s*Nov 5, \d\d:00 · Opus 5.5")
    )
    expect(panel.locator(".facts")).to_contain_text(
        re.compile(r"Later\s*Nov 10, \d\d:00 · Opus 5.5")
    )
    expect(panel.locator(".cmp-counts")).to_have_text("4 changed")
    rows = body_rows(panel)
    expect(rows).to_have_count(4)
    expect(rows.get_by_role("rowheader")).to_have_text(["s16", "s17", "s18", "s19"])
    cells = rows.first.get_by_role("cell")
    expect(cells.first).to_have_accessible_name("Full description")
    expect(cells.last).to_have_accessible_name("Name only")
    headers = panel.get_by_role("columnheader")
    expect(headers).to_have_text(["Skill", "Earlier", "Later"])
    show_all = panel.get_by_role("button", name="Show all")
    show_all.click()
    expect(show_all).to_have_attribute("aria-pressed", "true")
    expect(rows).to_have_count(20)
    show_all.click()
    expect(rows).to_have_count(4)
    # The chat shown and the address stay as they were.
    expect(main.locator(".chat-tag").first).to_have_text("Last chat · Nov 10")
    assert "chat=" not in page.url


def test_the_rows_that_could_not_be_checked(page, demo):
    main, control = context(page, demo, "lab")
    panel = compare(page, main, control, "Nov 5")
    expect(panel.locator(".cmp-verdict")).to_have_text("No confirmed changes")
    expect(panel.locator(".cmp-note")).to_have_text("Models differ.")
    expect(panel.locator(".cmp-counts")).to_have_text("0 changed · 1 unknown")
    rows = body_rows(panel)
    expect(rows).to_have_count(1)
    expect(rows.get_by_role("rowheader")).to_have_text("u1")
    expect(rows.get_by_role("cell").first).to_have_accessible_name("Unknown File changed since")
    panel.get_by_role("button", name="Show all").click()
    expect(rows).to_have_count(2)


def test_open_and_close_by_keyboard_puts_focus_back(page, demo):
    main, control = context(page, demo, "site20")
    page.evaluate("window.scrollTo(0, 40)")
    scrolled = page.evaluate("[window.scrollY, document.querySelector('#main').scrollTop]")
    listbox = main.get_by_role("listbox", name="Chats to compare")
    control.focus()
    page.keyboard.press("ArrowDown")
    expect(listbox).to_be_focused()
    expect(listbox.get_by_role("option")).to_have_count(1)
    page.keyboard.press("Escape")
    expect(listbox).to_be_hidden()
    expect(control).to_be_focused()
    page.keyboard.press("ArrowDown")
    expect(listbox).to_be_focused()
    page.keyboard.press("Enter")
    panel = page.locator("#drawer")
    expect(panel.locator(".cmp-counts")).to_have_text("4 changed")
    panel.get_by_role("button", name="Close").focus()
    page.keyboard.press("Enter")
    expect(panel).to_be_hidden()
    expect(control).to_be_focused()
    assert page.evaluate("[window.scrollY, document.querySelector('#main').scrollTop]") == scrolled
    expect(main.locator(".chat-tag").first).to_have_text("Last chat · Nov 10")


def test_a_narrow_screen_shows_stacked_pairs(browser, demo):
    phone = browser.new_context(viewport={"width": 400, "height": 860})
    try:
        page = phone.new_page()
        page.goto(demo.url)
        main, control = context(page, demo, "site20")
        panel = compare(page, main, control, "Nov 5")
        rows = body_rows(panel)
        expect(rows).to_have_count(4)
        expect(rows.first.get_by_role("cell")).to_have_text(
            ["Earlier: Full description", "Later: Name only"]
        )
        expect(panel.locator(".cmp-head")).to_be_hidden()
        # Each skill is one column: the name over its two sides, and nothing scrolls sideways.
        boxes = [
            rows.first.locator(part).bounding_box() for part in (".cmp-name", ".cmp-cell >> nth=0")
        ]
        assert boxes[0] and boxes[1] and boxes[1]["y"] > boxes[0]["y"]
        wide = "e => e.scrollWidth <= e.clientWidth"
        assert page.evaluate(f"({wide})(document.documentElement)")
        assert panel.evaluate(wide)
    finally:
        phone.close()


def test_a_log_gone_since_the_menu_listed_it(browser, demo):
    tab = browser.new_context(viewport={"width": 1280, "height": 800})
    # The log goes while the menu is open: the rescan that follows must not reach the page
    # meanwhile (it would drop the answer, as it should), so this tab hears no live events.
    tab.route("**/api/events", lambda route: route.abort())
    page, errors = new_tab(tab, demo.url)
    try:
        main, control = context(page, demo, "site20")
        control.click()
        listbox = main.get_by_role("listbox", name="Chats to compare")
        expect(listbox.get_by_role("option")).to_have_count(1)
        (demo.home / ".claude/projects/site20/old.jsonl").unlink()
        listbox.get_by_role("option").first.click()
        panel = page.locator("#drawer")
        expect(panel.locator("#panel-title")).to_have_text("Chat not found in this project")
        # Compare with… again: the panel closes and the menu reads the chats afresh.
        panel.get_by_role("button", name="Compare with…").click()
        expect(panel).to_be_hidden()
        expect(control).to_have_attribute("aria-expanded", "true")
        expect(listbox.get_by_role("option")).to_have_count(0)
        expect(main.locator(".where-empty")).to_have_text(
            "Needs two Claude Code chats in this project."
        )
        expect(main.locator(".where-empty")).to_be_visible()
    finally:
        tab.close()
    # The 409 is the one refused request, and the blocked event stream fails; some engines log
    # those in the console (Firefox names the stream).
    assert [e for e in own_errors(errors) if "/api/events" not in e] == []


def test_an_answer_after_another_client_is_dropped(page, demo):
    main, control = context(page, demo, "site20")
    held = []
    page.route("**/api/context/compare?*", lambda route: held.append(route))
    control.click()
    main.get_by_role("option").first.click()
    deadline = time.monotonic() + 10
    while not held:
        assert time.monotonic() < deadline, "the comparison was not asked"
        page.wait_for_timeout(50)
    main.get_by_role("button", name="Codex").click()
    expect(main.get_by_role("button", name="Compare with…")).to_have_count(0)
    held[0].continue_()
    page.wait_for_timeout(1000)
    expect(page.locator("#drawer .cmp")).to_have_count(0)
    page.unroute("**/api/context/compare?*")


def test_page_load_sends_no_comparison_and_one_chat_says_what_is_needed(page, demo):
    asked = []
    page.on("request", lambda request: "/api/context/compare" in request.url and asked.append(1))
    page.evaluate("location.hash = '#context'")
    main = page.get_by_role("main")
    expect(main.locator(".chat-tag").first).to_be_visible()
    # All projects: no one project, so no Compare with….
    expect(main.get_by_role("button", name="Compare with…")).to_have_count(0)
    main, control = context(page, demo, "solo")
    page.reload()
    main, control = context(page, demo, "solo")
    control.click()
    expect(
        main.get_by_role("listbox", name="Chats to compare").get_by_role("option")
    ).to_have_count(0)
    expect(main.locator(".where-empty")).to_have_text(
        "Needs two Claude Code chats in this project."
    )
    expect(main.locator(".where-empty")).to_be_visible()
    page.keyboard.press("Escape")
    expect(control).to_be_focused()
    assert asked == []
