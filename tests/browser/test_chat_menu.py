"""Context's chat menu on the medium sample (chat-choice step 2): the window card's label opens the
client's recent chats; a pick shows that chat on Context only, keeps it in the address, and the
line under the cards goes back to the default."""

import json
import re
import time

import pytest
from playwright.sync_api import expect

from tests.browser.conftest import new_tab
from tests.browser.test_one_state import project_id

pytestmark = pytest.mark.browser

DEFAULT = "Last chat · Oct 1 · in atlas"


def context(page):
    """Context, once the read it starts on opening is in: the page draws again with it, and a
    slow engine could press a key on the label that draw replaced. Every step of the first scan
    is done first, for the same reason."""
    progress = page.url.split("#")[0].split("?")[0] + "api/progress"
    deadline = time.monotonic() + 30
    while not all(step["done"] for step in page.request.get(progress).json()["steps"]):
        assert time.monotonic() < deadline, "the first scan did not finish"
        time.sleep(0.1)
    with page.expect_response(lambda answer: "/api/context" in answer.url):
        page.evaluate("location.hash = '#context'")
    main = page.get_by_role("main")
    label = main.locator(".chat-tag")
    expect(label).to_have_text(DEFAULT)
    # The page draws again once its opening reads are in (Context and the Library's map): the
    # test goes on when the label has stayed the same node for a moment.
    deadline = time.monotonic() + 15
    while True:
        page.evaluate("document.querySelector('.chat-tag').dataset.seen = '1'")
        page.wait_for_timeout(700)
        if page.evaluate("document.querySelector('.chat-tag').dataset.seen === '1'"):
            break
        assert time.monotonic() < deadline, "the page kept drawing"
    return main, label


def pick(page, main, label, row: str):
    """Open the menu with a press on the label, and press the row that starts with `row`."""
    label.click()
    main.get_by_role("option", name=re.compile(rf"^{re.escape(row)}")).click()


def test_pick_a_chat_and_go_back(page, demo):
    main, label = context(page)
    # By keys: ArrowDown on the label opens the menu, the arrows move, Enter picks. (WebKit does
    # not Tab to a button by default, so the test puts focus on the label itself.)
    listbox = main.get_by_role("listbox", name="Chats")
    label.focus()
    page.keyboard.press("ArrowDown")
    expect(listbox).to_be_focused()
    expect(listbox.get_by_role("option")).to_have_count(11)
    expect(listbox.get_by_role("option").first).to_contain_text("you wrote here last")
    # The time of day tells the chats of one day apart.
    expect(listbox.get_by_role("option").first).to_contain_text(
        re.compile(r"^Oct 1, \d\d:\d\d · Sonnet 4.6 · atlas")
    )
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Enter")
    expect(label).to_have_text("Chat · Sep 29 · in sandbox")
    expect(main.locator(".ctx-verdict")).to_contain_text(re.compile(r"^In this chat on Sep 29, "))
    line = main.locator(".ctx-other")
    expect(line).to_contain_text("Another chat, not your last one.")
    expect(label).to_be_focused()
    line.get_by_role("button", name="Back to your last chat").click()
    expect(label).to_have_text(DEFAULT)
    expect(main.locator(".ctx-other")).to_have_count(0)
    verdict = main.locator(".ctx-verdict")
    expect(verdict).to_contain_text(re.compile(r"^In your last chat on Oct 1, "))
    expect(label).to_be_focused()


def test_escape_closes_the_menu(page, demo):
    main, label = context(page)
    label.click()
    listbox = main.get_by_role("listbox", name="Chats")
    expect(listbox).to_be_visible()
    page.keyboard.press("Escape")
    expect(listbox).to_be_hidden()
    expect(label).to_be_focused()
    expect(label).to_have_attribute("aria-expanded", "false")


def test_back_and_reload_keep_the_pick(page, demo):
    main, label = context(page)
    pick(page, main, label, "Sep 28")
    expect(label).to_have_text("Chat · Sep 28 · in atlas · started by an agent")
    assert "chat=" in page.url
    page.reload()
    main = page.get_by_role("main")
    label = main.locator(".chat-tag")
    expect(label).to_have_text("Chat · Sep 28 · in atlas · started by an agent")
    page.go_back()
    expect(label).to_have_text(DEFAULT)
    expect(main.locator(".ctx-other")).to_have_count(0)
    page.go_forward()
    expect(label).to_have_text("Chat · Sep 28 · in atlas · started by an agent")
    expect(main.locator(".ctx-other")).to_be_visible()


def test_client_or_project_change_drops_the_pick(page, demo):
    main, label = context(page)
    pick(page, main, label, "Sep 28")
    expect(main.locator(".ctx-other")).to_be_visible()
    main.get_by_role("button", name="Codex").click()
    expect(main.locator(".chat-tag")).to_have_text(DEFAULT)
    assert "chat=" not in page.url
    main.get_by_role("button", name="Claude Code").click()
    expect(label).to_have_text(DEFAULT)
    # A project picked at the top: its own default, and Back returns to the pick.
    pick(page, main, label, "Sep 26")
    expect(label).to_have_text("Chat · Sep 26 · in sandbox · a scheduled task")
    page.locator("#where").click()
    page.get_by_role("option", name=re.compile(r"^atlas")).click()
    expect(label).to_have_text("Last chat · Oct 1")
    assert "chat=" not in page.url
    page.go_back()
    expect(label).to_have_text("Chat · Sep 26 · in sandbox · a scheduled task")


def test_a_stale_id_in_the_address_shows_the_default(page, demo):
    page.evaluate("location.hash = '#context?chat=nothing-here'")
    main = page.get_by_role("main")
    expect(main.locator(".chat-tag")).to_have_text(DEFAULT)
    expect(main.locator(".ctx-other")).to_have_count(0)
    expect(page).not_to_have_url(re.compile(r"chat="))


def test_the_overview_still_reads_the_default(page, demo):
    main, label = context(page)
    pick(page, main, label, "Sep 23")
    expect(label).to_have_text("Chat · Sep 23 · in sandbox")
    page.evaluate("location.hash = '#overview'")
    card = page.locator("[data-card]").filter(has_text="Skill list in Claude Code")
    expect(card).to_contain_text("4 skills showed only a name in your last Claude Code chat")
    website = project_id(page, demo, "website")
    page.evaluate(f"location.hash = '#overview?project={website}'")
    expect(card).to_contain_text("4 skills showed only a name in your last Claude Code chat")


def test_a_long_label_wraps_on_a_phone(browser, demo):
    phone = browser.new_context(viewport={"width": 400, "height": 900})
    page, errors = new_tab(phone, demo.url)
    try:
        main, label = context(page)
        pick(page, main, label, "Sep 26")
        expect(label).to_have_text("Chat · Sep 26 · in sandbox · a scheduled task")
        wide = page.evaluate("document.documentElement.scrollWidth - innerWidth")
        assert wide <= 0
        card = main.locator(".ctx-win").first.bounding_box()
        tag = label.bounding_box()
        assert card and tag
        assert tag["x"] >= card["x"] and tag["x"] + tag["width"] <= card["x"] + card["width"]
    finally:
        phone.close()
    assert not errors


def test_a_live_rescan_keeps_the_menu_open(page, demo):
    """A setup file changes while the menu is open: the page's redraw waits until it closes, as
    it waits while someone types, so the menu, its active row and the focus stay."""
    main, label = context(page)
    listbox = main.get_by_role("listbox", name="Chats")
    label.click()
    expect(listbox).to_be_focused()
    page.keyboard.press("ArrowDown")
    page.keyboard.press("ArrowDown")
    active = listbox.locator(".where-option.active")
    expect(active).to_contain_text("Sep 28")
    # The test hears the page's own events too, to know when the rescan has ended.
    page.evaluate(
        "window.__scans = 0;"
        "new EventSource('/api/events').addEventListener('rescan_finished', () => window.__scans++)"
    )
    page.wait_for_timeout(300)
    settings = demo.home / ".claude/settings.json"
    data = json.loads(settings.read_text())
    data["cleanupPeriodDays"] = 41
    settings.write_text(json.dumps(data, indent=2))
    deadline = time.monotonic() + 15
    while not page.evaluate("window.__scans"):
        assert time.monotonic() < deadline, "the watcher did not rescan"
        page.wait_for_timeout(100)
    page.wait_for_timeout(1000)
    expect(listbox).to_be_visible()
    expect(listbox).to_be_focused()
    expect(listbox.locator(".where-option.active")).to_contain_text("Sep 28")
    # Closed, the page catches up with the rescan.
    with page.expect_response(lambda answer: "/api/context" in answer.url):
        page.keyboard.press("Escape")
    expect(label).to_have_text(DEFAULT)
