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
