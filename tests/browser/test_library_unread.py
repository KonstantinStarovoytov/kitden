"""The Library when a settings file is broken before Kitden's first read: Claude Code's own, and the
one of a project whose folder has a long name with no break."""

import json

import pytest
from playwright.sync_api import expect

from tests.browser.test_library_address import follow, on_map, open_map
from tests.browser.test_library_compare import client, settled
from tests.browser.test_library_says import claims_nothing, press_client, words_inside
from tests.browser.test_one_state import project_id

pytestmark = pytest.mark.browser

LONG = "averylongfoldername" * 6


@pytest.fixture
def before_start():
    def write(home):
        folder = home / "work" / LONG
        (folder / ".claude").mkdir(parents=True)
        for place in (home, folder):
            (place / ".claude/settings.json").write_text("{")
        config = home / ".claude.json"
        claude = json.loads(config.read_text())
        claude["projects"][str(folder)] = {"mcpServers": {}, "hasTrustDialogAccepted": True}
        config.write_text(json.dumps(claude))

    return write


def test_a_file_broken_from_the_start_claims_nothing(page, demo):
    open_map(page)
    claims_nothing(page, "Could not read settings.json.")


def test_two_long_places_fit_in_details(page, demo):
    page.set_viewport_size({"width": 1024, "height": 800})
    follow(page, on_map(project=project_id(page, demo, LONG)))
    expect(client(page, "claude_code").locator(".block-words")).to_have_text(
        "Could not read settings.json and 1 more"
    )
    settled(page)
    words_inside(page, "claude_code")
    drawer = press_client(page, "claude_code")
    callout = drawer.locator(".callout")
    for place in ("~/.claude/settings.json", f"~/work/{LONG}/.claude/settings.json"):
        expect(callout).to_contain_text(f"Could not read {place}.")
    for node in (callout, drawer.locator(".body")):
        assert node.evaluate("(node) => node.scrollWidth <= node.clientWidth")
