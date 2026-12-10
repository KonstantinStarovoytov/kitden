"""Apply on a preview the page server no longer has. Previews live in the server's memory: after
a restart (here a new page on the same port, token and session, as an update starts one) Apply
says the preview is gone and nothing was changed, and Preview again makes a new one that
applies. The medium sample, with dup-skill in Claude Code's and Cursor's folders."""

import asyncio
import re
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import expect

from kitden import cli
from kitden.demo import build_demo_home, demo_build
from kitden.web.app import create_app
from tests.browser.conftest import START, Demo, Switch, change_states, new_tab, serving, wait_until

pytestmark = pytest.mark.browser

FOLDERS = (".claude/skills", ".cursor/skills")


@pytest.fixture
def restartable(tmp_path, monkeypatch):
    """The sample served through a Switch, and `restart()`: a new page with the same port, token
    and session takes every later request, its first scan done."""
    home = build_demo_home(tmp_path / "demo", "medium")
    for folder in FOLDERS:
        skill = home / folder / "dup-skill/SKILL.md"
        skill.parent.mkdir(parents=True, exist_ok=True)
        skill.write_text("---\nname: dup-skill\ndescription: Use when copied.\n---\n")
    token, session = "tok-gone", "session-gone"
    made = cli._page(
        create_app, demo_build(home), home, START, token=token, session=session, demo=True
    )
    assert made is not None, f"no free port from {START}"
    app, port, _, url = made
    switch = Switch(app)
    holders: list[asyncio.Task] = []

    async def take_over(new) -> None:
        async with new.router.lifespan_context(new):
            switch.target.state.events.close()
            switch.target = new
            await asyncio.Event().wait()

    def restart(new_session: str = session) -> None:
        # The port is still served: its check would refuse it (as the sample fixture does).
        monkeypatch.setattr(cli, "pick_port", lambda start, tries=20: port)
        new = cli._page(
            create_app,
            demo_build(home),
            home,
            START,
            port=port,
            token=token,
            session=new_session,
            demo=True,
        )
        assert new is not None
        loop = app.state.inventory.loop
        started = asyncio.run_coroutine_threadsafe(_start(take_over, new[0], holders), loop)
        started.result(10)
        wait_until(lambda: switch.target is new[0], 10)
        wait_until(lambda: new[0].state.inventory.ready.is_set(), 15)

    with serving(switch, port):
        yield Demo(home=home, url=url), restart
        for task in holders:
            task.get_loop().call_soon_threadsafe(task.cancel)


async def _start(take_over, new, holders) -> None:
    holders.append(asyncio.ensure_future(take_over(new)))


APPLY = re.compile(r"/api/changes/[^/]+/apply")


def refusals(page) -> list[tuple[str, int]]:
    """Every request of the page the server refused, as (path, status), collected from now on.
    The same in every engine: Chromium and WebKit also log a refused request in the console,
    Firefox does not (2026-11-30, Playwright 1.64.1)."""
    refused: list[tuple[str, int]] = []
    page.on(
        "response",
        lambda answer: (
            answer.status >= 400 and refused.append((urlsplit(answer.url).path, answer.status))
        ),
    )
    return refused


def own_errors(errors: list[str]) -> list[str]:
    """The page's console errors without the line some engines add for a refused request."""
    return [error for error in errors if not error.startswith("Failed to load resource:")]


def test_apply_on_a_gone_preview_changes_nothing_and_offers_preview_again(browser, restartable):
    demo, restart = restartable
    context = browser.new_context(viewport={"width": 1280, "height": 800})
    page, errors = new_tab(context, demo.url)
    refused = refusals(page)
    try:
        card = page.locator("[data-card]").filter(has_text="dup-skill")
        card.get_by_role("button", name="Keep one…").click()
        details = page.get_by_role("complementary", name="Details")
        copies = details.get_by_role("list", name="Copies in Cursor")
        claudes = copies.get_by_role("listitem").filter(has_text="~/.claude/skills")
        claudes.get_by_role("button", name="Keep this one…").click()
        dock = page.locator("#dock")
        apply = dock.get_by_role("button", name="Apply")
        expect(apply).to_be_visible()
        restart()
        apply.click()
        expect(dock).to_contain_text("Nothing was changed")
        expect(dock).to_contain_text("Kitden restarted, so this preview is gone.")
        expect(dock.get_by_role("button", name="Open Changes")).to_have_count(0)
        # The server refused the Apply as a preview it does not have, and recorded no change.
        assert [(bool(APPLY.fullmatch(path)), status) for path, status in refused] == [(True, 404)]
        assert change_states(page, demo) == []
        assert all((demo.home / f / "dup-skill").exists() for f in FOLDERS)
        dock.get_by_role("button", name="Preview again").click()
        dock.get_by_role("button", name="Apply").click()
        expect(page.get_by_role("button", name="Undo")).to_be_visible()
        wait_until(lambda: change_states(page, demo) == ["verified"], 15)
        assert not (demo.home / ".cursor/skills/dup-skill").exists()
    finally:
        context.close()
    assert len(refused) == 1, refused  # the new preview's Apply went through
    assert own_errors(errors) == []


def test_apply_after_a_restart_with_a_new_link_says_the_link_expired(browser, restartable):
    """Round 4 (01 N6): a normal re-run of kitden open gives a new session, so the old tab's
    Apply gets a 401. Nothing is written; the dock says the link expired, not "Could not
    confirm the result"."""
    demo, restart = restartable
    context = browser.new_context(viewport={"width": 1280, "height": 800})
    page, errors = new_tab(context, demo.url)
    refused = refusals(page)
    try:
        card = page.locator("[data-card]").filter(has_text="dup-skill")
        card.get_by_role("button", name="Keep one…").click()
        details = page.get_by_role("complementary", name="Details")
        copies = details.get_by_role("list", name="Copies in Cursor")
        claudes = copies.get_by_role("listitem").filter(has_text="~/.claude/skills")
        expect(claudes).to_be_visible()
        page.evaluate("window.__drawn = document.querySelector('#drawer header')")
        claudes.get_by_role("button", name="Keep this one…").click()
        dock = page.locator("#dock")
        apply = dock.get_by_role("button", name="Apply")
        expect(apply).to_be_visible()
        # The preview's rescan draws the open Details again (they read Context): the restart
        # comes after it, so the Apply is the first request the new session refuses.
        wait_until(lambda: page.evaluate("!window.__drawn.isConnected"), 15)
        restart("session-new")
        apply.click()
        expect(dock).to_contain_text("Nothing was changed")
        expect(dock).to_contain_text(
            "This tab's link expired. Open the link Kitden printed in the terminal."
        )
        expect(dock).not_to_contain_text("Could not confirm the result")
        expect(dock.get_by_role("button", name="Open Changes")).to_have_count(0)
        assert all((demo.home / f / "dup-skill").exists() for f in FOLDERS)
        # The server refused the Apply first, then the tab's later reads, all as the old link.
        # The update button's own look can come before it: on the demo it asks GET /api/update
        # every 3 seconds for its first 30, as the demo never hears the latest version.
        asked = [path for path, _ in refused if path != "/api/update"]
        assert APPLY.fullmatch(asked[0]), refused
        assert {status for _, status in refused} == {401}, refused
    finally:
        context.close()
    assert own_errors(errors) == []
