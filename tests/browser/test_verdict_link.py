"""The verdict's counting words are a link to the skills they count: a press opens the groups that
hold them, lights them and puts focus on the first. The medium sample's last Claude Code chat: 4 of
20 skills showed only a name; superpowers brings two of them, your own skills the others."""

import re

import pytest
from playwright.sync_api import expect

from tests.browser.conftest import origin
from tests.browser.test_chat_menu import context

pytestmark = pytest.mark.browser

COUNT = "4 of 20 skills showed only a name"


def counted(page, demo) -> tuple[list[str], set[str]]:
    """The skills the count names, by key, and the groups that hold them, as the server says."""
    answer = page.request.get(f"{origin(demo)}/api/context").json()
    card = next(c for c in answer["clients"] if c["client"] == "claude_code")
    [link] = card["windows"][0]["result"]["links"]
    assert link["words"] == COUNT
    groups = {s["key"]: s["group"] for s in card["skills"]}
    return link["skills"], {groups[key] for key in link["skills"]}


def close_every_group(main) -> None:
    opened = main.locator('.ctx-gtoggle[aria-expanded="true"]')
    for _ in range(opened.count()):
        opened.first.click()
    expect(opened).to_have_count(0)


def test_the_count_opens_the_groups_of_its_skills_and_focuses_the_first(page, demo):
    main, _ = context(page)
    keys, holders = counted(page, demo)
    assert len(keys) == 4 and len(holders) == 2
    close_every_group(main)
    verdict = main.locator(".ctx-verdict")
    expect(verdict).to_have_text(re.compile(rf"^In your last chat on Oct 1, {COUNT}\. "))
    link = verdict.get_by_role("button", name=COUNT)
    link.focus()
    page.keyboard.press("Enter")
    for group in main.locator(".ctx-group").all():
        expected = "true" if group.get_attribute("data-group") in holders else "false"
        expect(group.locator(".ctx-gtoggle")).to_have_attribute("aria-expanded", expected)
    lit = main.locator(".ctx-pill.arrive")
    expect(lit).to_have_count(4)
    first = main.locator(".ctx-group.open .ctx-pill.arrive").first
    expect(first).to_be_focused()
    expect(first).to_be_in_viewport()


def test_with_reduced_motion_the_link_still_focuses_and_nothing_moves(page, demo):
    page.emulate_media(reduced_motion="reduce")
    main, _ = context(page)
    close_every_group(main)
    main.locator(".ctx-verdict").get_by_role("button", name=COUNT).click()
    first = main.locator(".ctx-group.open .ctx-pill.arrive").first
    expect(first).to_be_focused()
    assert first.evaluate("node => getComputedStyle(node).animationName") == "none"
    assert page.evaluate("getComputedStyle(document.scrollingElement).scrollBehavior") == "auto"


def see_four(page):
    """The Overview's skill list card and its one button."""
    card = page.locator("[data-card]").filter(has_text="Skill list in Claude Code")
    expect(card).to_contain_text("4 skills appeared by name only in the last chat.")
    return card.get_by_role("button", name="See 4 skills", exact=True)


def changes_asked(page) -> list[str]:
    """Every request the tab sends from now on that would preview or make a change."""
    asked: list[str] = []
    words = ("/api/changes", "/api/batch", "preview")
    page.on(
        "request",
        lambda r: (
            asked.append(r.url) if r.method != "GET" and any(w in r.url for w in words) else None
        ),
    )
    return asked


@pytest.mark.parametrize(("press", "motion"), [("mouse", "no-preference"), ("Enter", "reduce")])
def test_see_on_the_overview_shows_the_four_skills_on_context(page, demo, press, motion):
    # Slice B: one press on the Overview shows the skills the last chat cut, and changes nothing.
    page.emulate_media(reduced_motion=motion)
    keys, holders = counted(page, demo)
    asked = changes_asked(page)
    see = see_four(page)
    with page.expect_response(lambda answer: "/api/context" in answer.url):
        if press == "mouse":
            see.click()
        else:
            see.focus()
            page.keyboard.press("Enter")
    expect(page).to_have_url(re.compile(r"#context\?sel=client%3Aclaude_code$"))
    main = page.get_by_role("main")
    first = main.locator(".ctx-group.open .ctx-pill.arrive").first
    expect(first).to_be_focused()
    expect(first).to_be_in_viewport()
    # The sample has three groups, so every group starts open; the two that hold the four are.
    for key in holders:
        toggle = main.locator(f'.ctx-group[data-group="{key}"] .ctx-gtoggle')
        expect(toggle).to_have_attribute("aria-expanded", "true")
    shown = main.locator(".ctx-group.open .ctx-pill.arrive")
    assert sorted(shown.evaluate_all("nodes => nodes.map(n => n.dataset.skill)")) == sorted(keys)
    if motion == "reduce":
        assert first.evaluate("node => getComputedStyle(node).animationName") == "none"
    # The limit stays on Context, offered, not in the preview.
    expect(main.locator(".ctx-fix").get_by_role("button", name="Set to 1.1%")).to_be_visible()
    expect(page.locator("#dock").get_by_role("button", name="Apply")).to_have_count(0)
    assert asked == []


def test_a_rescan_after_see_does_not_show_the_skills_again(page, demo):
    see = see_four(page)
    with page.expect_response(lambda answer: "/api/context" in answer.url):
        see.click()
    main = page.get_by_role("main")
    expect(main.locator(".ctx-group.open .ctx-pill.arrive").first).to_be_focused()
    # The person moves on, then Kitden scans again and reads Context again. The press goes to
    # Rescan without moving the focus (WebKit does not focus a pressed button).
    count = main.locator(".ctx-verdict").get_by_role("button", name=COUNT)
    count.focus()
    with page.expect_response(lambda answer: "/api/context" in answer.url, timeout=15000):
        page.locator("#rescan").dispatch_event("click")
    page.wait_for_timeout(500)
    expect(count).to_be_focused()
