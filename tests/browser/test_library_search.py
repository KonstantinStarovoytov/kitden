"""A search on the Library map counts every match, on any page, and a stack says how many it holds.
The large sample has 120 skills named bench-skill, five on a page."""

import re

import pytest
from playwright.sync_api import expect

from tests.browser.conftest import wait_until
from tests.browser.test_library_address import open_map
from tests.browser.test_library_compare import client, settled
from tests.browser.test_map_stacks import stack

pytestmark = pytest.mark.browser

LIT = '.map .block.found[data-focus^="block:item:"]'
FOUND = re.compile(r"\bfound\b")


@pytest.fixture
def demo_size() -> str:
    return "large"


def pill(node):
    return node.locator(".stack-pill")


def in_stacks(page) -> int:
    """The matches the stacks' pills count, all together."""
    words = page.locator(".map .block.stack.found .stack-pill").all_inner_texts()
    return sum(int(re.fullmatch(r"(\d+) match(?:es)?", text)[1]) for text in words)


def test_a_search_counts_every_match(page, demo):
    open_map(page)
    chip = page.locator("#find-chip")
    page.locator("#q").fill("bench-skill")
    expect(chip).to_have_text("120 matches")
    expect(page.locator(LIT)).to_have_count(5)
    below = stack(page, "skills", "after")
    expect(pill(below)).to_have_text("115 matches")
    expect(below).to_have_class(FOUND)
    settled(page)
    first = below.locator(".stack-strip .stack-name").first.bounding_box()
    count = pill(below).bounding_box()
    assert first["x"] + first["width"] <= count["x"]

    # The pointer goes over a client and leaves: the stack still counts the matches.
    name = below.get_attribute("aria-label")
    assert re.search(r"\. 115 matches: .+ and 112 more", name)
    client(page, "claude_code").hover()
    expect(page.locator(".map")).to_have_class(re.compile(r"\bfocus\b"))
    expect(pill(below)).to_have_text("115 matches")
    assert below.get_attribute("aria-label") == name
    page.mouse.move(5, 5)
    expect(page.locator(".map")).not_to_have_class(re.compile(r"\bfocus\b"))
    expect(pill(below)).to_have_text("115 matches")
    assert below.get_attribute("aria-label") == name

    # The next page: the chip stays, and the lit rows and the pills still make all of them.
    below.click()
    page.mouse.move(5, 5)
    expect(pill(stack(page, "skills", "before"))).to_have_text("5 matches")
    settled(page)
    expect(chip).to_have_text("120 matches")
    wait_until(lambda: page.locator(LIT).count() + in_stacks(page) == 120)

    page.locator("#q").fill("")
    expect(chip).to_be_empty()
    for role in ("before", "after"):
        expect(pill(stack(page, "skills", role))).to_have_text(re.compile(r"^\+\d+$"))
