"""Compare with… on Context, on the medium sample with synthetic chats written in before the page
starts (fake ids, no real logs): in `site20` the 20-to-16 example of examples/chat-cases.json
(old: 20 skills in full; new: 16 in full and 4 by name only); in `lab` a skill whose file changed
between the two chats; in `solo` one chat only; in `fresh` the newest chat of all, so All projects
shows it."""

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
NEWEST_AT = "2026-11-12T10:00:00Z"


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
    fresh = project(home, "work/fresh")
    claude_chat(home, "fresh-old", fresh, {"k1": text("k1")}, LEFT_AT, slug="fresh")
    claude_chat(home, "fresh-new", fresh, {"k1": text("k1")}, NEWEST_AT, slug="fresh")


@pytest.fixture
def before_start():
    return compare_chats


def context(page, demo, folder: str | None, again: bool = False):
    """Context on Claude Code in the project `folder` (None: All projects), once its read is in
    and the page has stopped drawing (as test_chat_menu.context). `again`: the page is there
    already and loads anew; the same address set once more would ask for nothing."""
    progress = page.url.split("#")[0].split("?")[0] + "api/progress"
    deadline = time.monotonic() + 30
    while not all(step["done"] for step in page.request.get(progress).json()["steps"]):
        assert time.monotonic() < deadline, "the first scan did not finish"
        time.sleep(0.1)
    scope = f"project={project_id(page, demo, folder)}&" if folder else ""
    with page.expect_response(lambda answer: "/api/context" in answer.url):
        if again:
            page.reload()
        else:
            page.evaluate(f"location.hash = '#context?{scope}sel=client%3Aclaude_code'")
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
    page, errors = new_tab(tab, demo.url)
    try:
        main, control = context(page, demo, "site20")
        control.click()
        listbox = main.get_by_role("listbox", name="Chats to compare")
        expect(listbox.get_by_role("option")).to_have_count(1)
        # The log goes while the menu is open: the rescan that follows (held while the menu is
        # open, run on the pick) asks once more, and the answer is shown.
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
    # The 409 is the one refused request; some engines log it in the console.
    assert own_errors(errors) == []


def test_a_pick_right_after_a_held_refresh_shows_the_comparison(page, demo):
    main, control = context(page, demo, "site20")
    control.click()
    listbox = main.get_by_role("listbox", name="Chats to compare")
    expect(listbox.get_by_role("option")).to_have_count(1)
    # A setup file changes while the menu is open: the live refresh waits, and runs on the pick.
    state = demo.home / ".claude.json"
    state.write_text(state.read_text())
    page.wait_for_timeout(1500)
    asked = []
    page.on("request", lambda request: "/api/context/compare" in request.url and asked.append(1))
    listbox.get_by_role("option").first.click()
    panel = page.locator("#drawer")
    expect(panel.locator(".cmp-counts")).to_have_text("4 changed")
    # The first answer was asked before the rescan: it is not shown, and the pair is asked again.
    assert len(asked) == 2


def test_a_slow_comparison_keeps_the_focus_on_compare_with(page, demo):
    main, control = context(page, demo, "site20")
    held = []
    page.route("**/api/context/compare?*", lambda route: held.append(route))
    try:
        control.focus()
        page.keyboard.press("ArrowDown")
        listbox = main.get_by_role("listbox", name="Chats to compare")
        expect(listbox).to_be_focused()
        page.keyboard.press("Enter")
        deadline = time.monotonic() + 10
        while not held:
            assert time.monotonic() < deadline, "the comparison was not asked"
            page.wait_for_timeout(50)
        page.wait_for_timeout(800)
        expect(control).to_have_attribute("aria-busy", "true")
        expect(control).to_be_focused()
        held[0].continue_()
        panel = page.locator("#drawer")
        expect(panel.locator(".cmp-counts")).to_have_text("4 changed")
        # Details takes the focus as it always does, from Compare with…, which got it back.
        expect(panel).to_be_focused()
        expect(control).not_to_have_attribute("aria-busy", "true")
        panel.get_by_role("button", name="Close").focus()
        page.keyboard.press("Enter")
        expect(panel).to_be_hidden()
        expect(control).to_be_focused()
    finally:
        page.unroute("**/api/context/compare?*")


def test_all_projects_compares_in_the_shown_chats_own_project(page, demo):
    main, control = context(page, demo, None)
    expect(main.locator(".chat-tag").first).to_have_text("Last chat · Nov 12 · in fresh")
    control.click()
    options = main.get_by_role("listbox", name="Chats to compare").get_by_role("option")
    expect(options).to_have_count(1)
    expect(options.first).to_have_accessible_name(re.compile(r"^Nov 5, .* · fresh$"))
    options.first.click()
    panel = page.locator("#drawer")
    expect(panel.locator(".cmp-verdict")).to_have_text("The same skills appeared in the same form.")
    expect(panel.get_by_text("Nov 12", exact=False).first).to_be_visible()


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
    main, control = context(page, demo, None)
    main, control = context(page, demo, "solo")
    main, control = context(page, demo, "solo", again=True)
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


def test_back_to_another_chat_closes_the_comparison(page, demo):
    main, _ = context(page, demo, "site20")
    label = main.locator(".chat-tag").first
    label.click()
    main.get_by_role("listbox", name="Chats").get_by_role(
        "option", name=re.compile(r"^Nov 5")
    ).click()
    expect(label).to_have_text(re.compile(r"^Chat · Nov 5"))
    assert "chat=old" in page.url
    panel = compare(page, main, main.get_by_role("button", name="Compare with…"), "Nov 10")
    expect(panel.locator(".cmp-counts")).to_have_text("4 changed")
    page.go_back()
    expect(label).to_have_text("Last chat · Nov 10")
    expect(panel).to_be_hidden()


def test_on_a_narrow_screen_the_needs_two_note_keeps_its_width(browser, demo):
    phone = browser.new_context(viewport={"width": 400, "height": 860})
    try:
        page = phone.new_page()
        page.goto(demo.url)
        main, control = context(page, demo, "solo")
        control.click()
        note = main.locator(".where-empty")
        expect(note).to_be_visible()
        # At most two lines, and inside the screen.
        lines = note.evaluate(
            "e => { const s = getComputedStyle(e);"
            " const pad = parseFloat(s.paddingTop) + parseFloat(s.paddingBottom);"
            " const inner = e.clientHeight - pad;"
            " return inner / parseFloat(s.lineHeight || 15); }"
        )
        box = note.bounding_box()
        assert box and box["x"] >= 0 and box["x"] + box["width"] <= 400
        assert lines <= 2.1, lines
    finally:
        phone.close()
