"""Which chat Context reads, step 1, on the medium sample: the sample's last chat, in atlas, is
the user's; an agent's chat in website, a day later, is written in before the page starts. With
website picked the page shows the agent's chat and says so; with All projects it shows yours."""

import json
import re

import pytest
from playwright.sync_api import expect

from kitden.demo.sample import CHAT_AT
from tests.browser.conftest import window_card
from tests.browser.test_one_state import project_id

pytestmark = pytest.mark.browser

AGENTS_AT = "2026-10-02T12:00:00Z"


def agents_chat(home):
    """A copy of the sample's atlas list, sent in website a day after it, in a chat an agent
    started (a `peer` turn)."""
    atlas = home / ".claude/projects/-sample-work-atlas/3f6c2a1e-5b7d-4c8e-9a0b-1d2e3f4a5b6c.jsonl"
    listed = next(e for e in map(json.loads, atlas.read_text().splitlines()) if "attachment" in e)
    website = str(home / "work/website")
    peer = {
        "type": "user",
        "timestamp": AGENTS_AT,
        "cwd": website,
        "entrypoint": "claude-desktop",
        "turnOrigin": "peer",
        "message": {"role": "user", "content": "Check the build."},
    }
    model = {"type": "assistant", "timestamp": AGENTS_AT, "message": {"model": "claude-haiku-5-5"}}
    chat = home / ".claude/projects/-sample-work-website/agent.jsonl"
    chat.parent.mkdir(parents=True, exist_ok=True)
    lines = [peer, listed | {"timestamp": AGENTS_AT, "cwd": website}, model]
    chat.write_text("".join(json.dumps(line) + "\n" for line in lines))
    assert AGENTS_AT > CHAT_AT


@pytest.fixture
def before_start():
    return agents_chat


def window(page):
    main = page.get_by_role("main")
    return window_card(main, re.compile(r"window, Last chat")).first


def test_an_agents_chat_says_so_on_context_and_the_overview(page, demo):
    website = project_id(page, demo, "website")
    page.evaluate(f"location.hash = '#context?project={website}'")
    expect(window(page)).to_contain_text("Last chat · Oct 2 · started by an agent")
    page.evaluate(f"location.hash = '#overview?project={website}'")
    card = page.locator("[data-card]").filter(has_text="Skill list in Claude Code")
    expect(card).to_contain_text("That chat was started by an agent.")


def test_all_projects_still_shows_your_chat(page, demo):
    page.evaluate("location.hash = '#context'")
    expect(window(page)).to_contain_text("Last chat · Oct 1 · in atlas")
    expect(window(page)).not_to_contain_text("agent")
