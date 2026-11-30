"""The restart strip after an Apply: the client's short words and Done. Kitden cannot see a
/reload-plugins, so the person says Done; a strip got with "Got it" before stays hidden."""

import json
from datetime import datetime

import pytest
from playwright.sync_api import expect

from kitden.clients import claude_code
from kitden.views.restarts_view import pending_restarts

pytestmark = pytest.mark.browser


def strips():
    """The server's strips for a Claude Code change and a Codex change, with a process of each
    running from before them."""
    applied = datetime(2026, 11, 30, 10).astimezone()
    old = datetime(2026, 11, 30, 9).astimezone()
    log = [
        {"id": "c1", "time": applied.isoformat(), "state": "verified",
         "steps": [{"client": "claude_code", "restart_note": claude_code.RELOAD}]},
        {"id": "c0", "time": applied.isoformat(), "state": "verified",
         "steps": [{"client": "codex", "restart_note": "Restart Codex."}]},
    ]  # fmt: skip
    return pending_restarts(log, [(old, "claude --resume"), (old, "codex")])


def test_done_hides_the_strip_and_a_strip_got_before_stays_hidden(page):
    answer = json.dumps(strips())
    page.route(
        "**/api/restarts",
        lambda route: route.fulfill(body=answer, content_type="application/json"),
    )
    # Codex's strip was got with "Got it" before: the same key keeps it hidden.
    page.evaluate("localStorage.setItem('kitden-restarts-got-it', JSON.stringify(['c0:codex']))")
    page.reload()
    strip = page.locator(".restart-strip")
    expect(strip).to_have_count(1)
    note = "Run /reload-plugins in open Claude Code sessions."
    expect(strip).to_contain_text(note)
    done = strip.get_by_role("button", name=f"Done: {note}")
    expect(done).to_have_text("Done")
    done.click()
    expect(strip).to_have_count(0)
    kept = page.evaluate("JSON.parse(localStorage.getItem('kitden-restarts-got-it'))")
    assert kept == ["c0:codex", "c1:claude_code"]
