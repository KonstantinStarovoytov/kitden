"""Check a new chat on Changes (plan F2), on the medium sample with invented skills and chats (fake
ids, no real logs): two Claude Code skills switched to Name only in the project `site` through the
page's own routes, then a later chat whose list shows one by name only and the other in full, and
an older chat with a message typed after the change. The chats are written once the verified time
is known."""

import re
import time
from pathlib import Path

import pytest
from playwright.sync_api import expect

from tests.browser.conftest import new_tab
from tests.browser.test_gone_preview import own_errors
from tests.unit.test_api_change_chat import _at
from tests.unit.test_chat_compare import claude_chat, project, skill, text
from tests.unit.test_context_claude_log import assistant, list_entry, turn, write_chat

pytestmark = pytest.mark.browser

NAMES = ["chk-a", "chk-b"]
AGAIN = "Start a new chat in this project, then check again."


@pytest.fixture
def before_start():
    def write(home):
        for name in NAMES:
            skill(home / ".claude/skills", name, text(name))
        site = Path(project(home, "work/site"))
        (site / ".claude").mkdir()
        (site / ".claude/settings.json").write_text("{}")

    return write


POST = """async ([url, body]) => {
  const answer = await fetch(url, { method: "POST", credentials: "same-origin",
    headers: { "X-Tool-Request": "1", "Content-Type": "application/json" },
    body: body === null ? undefined : JSON.stringify(body) });
  return { status: answer.status, data: await answer.json() };
}"""


def switch_in_site(page, demo) -> tuple[str, str, str]:
    """Both skills set to Name only in `site` by preview and Apply (the routes the tray uses); the
    change's id, its verified time and the project's folder."""
    deadline = time.monotonic() + 30
    while not all(
        step["done"] for step in page.request.get(f"{origin(page)}/api/progress").json()["steps"]
    ):
        assert time.monotonic() < deadline, "the first scan did not finish"
        time.sleep(0.1)
    site = str(demo.home / "work/site")
    projects = page.request.get(f"{origin(page)}/api/projects").json()
    pid = next(p["id"] for p in projects if p["path"] == site)
    items = page.request.get(f"{origin(page)}/api/items?client=claude_code&kind=skill").json()
    targets = [
        {"client": "claude_code", "item": next(i["id"] for i in items if i["name"] == n)}
        for n in NAMES
    ]
    request = {
        "id": "r1",
        "kind": "skill.rule",
        "title": "Switch",
        "targets": targets,
        "params": {"scope": "project", "project": pid, "state": "name-only"},
    }
    made = page.evaluate(POST, ["/api/batch/preview", {"requests": [request]}])
    assert made["status"] == 200, made
    change = made["data"]["id"]
    applied = page.evaluate(POST, [f"/api/changes/{change}/apply", None])
    assert applied["data"]["state"] == "verified", applied
    entry = next(
        e for e in page.request.get(f"{origin(page)}/api/changes").json() if e["id"] == change
    )
    assert entry["chat_check"]["project"] == pid
    return change, entry["chat_check"]["since"], site


def origin(page) -> str:
    return re.match(r"https?://[^/]+", page.url).group(0)


def write_chats(home, site, since):
    """`later`: a list sent two minutes after the change, chk-a by name only, chk-b in full.
    `older`: its list sent an hour before the change, and a message typed half an hour after it."""
    claude_chat(
        home, "later", site, {"chk-a": None, "chk-b": text("chk-b")}, _at(since, 2), slug="site"
    )
    before, after = _at(since, -60), _at(since, 30)
    entries = [
        list_entry(NAMES, "\n".join(f"- {n}: {text(n)}" for n in NAMES), folder=site, at=before),
        assistant("claude-sonnet-4-6"),
        turn("human", folder=site, at=before),
        turn("human", folder=site, at=after),
        assistant("claude-sonnet-4-6"),
    ]
    stamp = time.time() + 1800
    write_chat(home, "site", "older", entries, stamp)


def changes(page):
    """Changes with the newest change's Details open."""
    page.evaluate("location.hash = '#changes'")
    details = page.get_by_role("complementary", name="Details")
    expect(details.get_by_role("button", name="Check a new chat")).to_be_visible()
    return details


def pick(page, details, model: str):
    """Check a new chat, then the chat whose row names `model`."""
    details.get_by_role("button", name="Check a new chat").click()
    listbox = details.get_by_role("listbox", name="Chats")
    expect(listbox).to_be_visible()
    # Nothing is picked before the person picks.
    expect(listbox.locator('[aria-selected="true"]')).to_have_count(0)
    listbox.get_by_role("option").filter(has_text=model).click()


def settled(page, selector):
    """The box of `selector` once it stays the same for 300 ms (the page makes room for Details in
    240 ms)."""
    box = None
    deadline = time.monotonic() + 10
    while True:
        page.wait_for_timeout(300)
        now = page.locator(selector).bounding_box()
        if now == box:
            return box
        assert time.monotonic() < deadline, "the page kept moving"
        box = now


def state_and_history(details):
    facts = details.locator(".facts")
    return facts.inner_text()


def test_a_later_chat_shows_each_skill_beside_an_unchanged_state(page, demo):
    _, since, site = switch_in_site(page, demo)
    write_chats(demo.home, site, since)
    asked = []
    page.on("request", lambda r: asked.append((r.method, r.url)) if "/api/" in r.url else None)
    details = changes(page)
    before = state_and_history(details)
    assert "Applied and checked" in before
    timeline = settled(page, ".tl")
    pick(page, details, "Opus 5.5")
    answer = details.locator(".chatcheck-answer")
    expect(answer.locator(".chatcheck-head")).to_have_text(
        re.compile(r"^Claude Code · .+ · Opus 5\.5$")
    )
    rows = answer.get_by_role("row").filter(has=page.get_by_role("rowheader"))
    expect(rows.get_by_role("rowheader")).to_have_text(NAMES)
    expect(rows.nth(0).get_by_role("cell")).to_have_accessible_name(re.compile("Name only"))
    expect(rows.nth(1).get_by_role("cell")).to_have_accessible_name(re.compile("Full description"))
    expect(answer).to_be_focused()
    # The change's own state and history are as they were, and the timeline did not move.
    assert state_and_history(details) == before
    assert page.locator(".tl").bounding_box() == timeline
    for word in ("restored", "fixed", "works", "failed"):
        assert word not in details.inner_text().lower()
    # One check, read only; nothing kept in the address.
    checks = [(m, u) for m, u in asked if "/chat?" in u]
    assert len(checks) == 1 and checks[0][0] == "GET"
    assert all(m == "GET" for m, u in asked), asked
    assert "chat" not in page.url.split("#", 1)[-1]
    kept = page.evaluate("JSON.stringify([{ ...localStorage }, { ...sessionStorage }])")
    assert "later" not in kept and "chk-" not in kept


def test_an_older_chat_with_newer_activity_says_to_start_a_new_chat(browser, demo):
    context = browser.new_context(viewport={"width": 1280, "height": 800})
    page, errors = new_tab(context, demo.url)
    try:
        _, since, site = switch_in_site(page, demo)
        write_chats(demo.home, site, since)
        details = changes(page)
        pick(page, details, "Sonnet 4.6")
        answer = details.locator(".chatcheck-answer")
        expect(answer).to_have_text("No skill list since the change" + AGAIN)
        # The two sentences read as one: no more room between them than between the answer's
        # parts.
        say, again = (answer.locator(s).bounding_box() for s in (".chatcheck-say", ".why"))
        assert say and again and again["y"] - (say["y"] + say["height"]) <= 10
        expect(details.locator(".facts")).to_contain_text("Applied and checked")
        expect(page.locator(".row.selected .state")).not_to_have_class(re.compile("warn"))
    finally:
        context.close()
    # The 409 is the one refused request; some engines log it in the console.
    assert own_errors(errors) == []


def test_undo_during_a_check_drops_the_answer(browser, demo):
    context = browser.new_context(viewport={"width": 1280, "height": 800})
    page, errors = new_tab(context, demo.url)
    try:
        _, since, site = switch_in_site(page, demo)
        write_chats(demo.home, site, since)
        held = []
        # The first check is held; any later one (the page may ask again after a reload) goes on.
        page.route(
            "**/api/changes/*/chat?*",
            lambda route: route.continue_() if held else held.append(route),
        )
        checks = {"asked": 0, "done": 0}

        def count(key):
            return lambda request: "/chat?" in request.url and checks.update({key: checks[key] + 1})

        page.on("request", count("asked"))
        page.on("requestfinished", count("done"))
        page.on("requestfailed", count("done"))
        details = changes(page)
        pick(page, details, "Opus 5.5")
        deadline = time.monotonic() + 10
        while not held:
            assert time.monotonic() < deadline, "the check was not asked"
            page.wait_for_timeout(50)
        details.get_by_role("button", name="Undo", exact=True).click()
        expect(details.locator(".facts")).to_contain_text("Undone")
        # Every check asked has its answer on the page, and the page has handled it.
        with page.expect_response("**/api/changes/*/chat?*"):
            held[0].continue_()
        deadline = time.monotonic() + 10
        while checks["done"] < checks["asked"]:
            assert time.monotonic() < deadline, "a check did not answer"
            page.wait_for_timeout(20)
        page.evaluate("new Promise((done) => setTimeout(done, 0))")
        page.evaluate("new Promise((done) => setTimeout(done, 0))")
        expect(details.locator(".chatcheck-head")).to_have_count(0)
        expect(details.get_by_role("button", name="Check a new chat")).to_have_count(0)
        expect(details.get_by_text("Change not in place")).to_have_count(0)
    finally:
        context.close()
    # The held check reaches the server after the Undo: its 409 may be logged.
    assert own_errors(errors) == []


@pytest.mark.parametrize(("width", "theme"), [(1280, "dark"), (400, "light"), (400, "dark")])
def test_the_answer_fits_every_width_and_theme(browser, demo, width, theme):
    context = browser.new_context(viewport={"width": width, "height": 860}, color_scheme=theme)
    page, errors = new_tab(context, demo.url)
    try:
        _, since, site = switch_in_site(page, demo)
        write_chats(demo.home, site, since)
        page.evaluate("location.hash = '#changes'")
        if width < 1024:  # a narrow window only selects the first row
            page.locator(".row.selected").click()
        details = page.locator("#drawer")
        pick(page, details, "Opus 5.5")
        rows = (
            details.locator(".chatcheck-answer")
            .get_by_role("row")
            .filter(has=page.get_by_role("rowheader"))
        )
        expect(rows).to_have_count(2)
        # One chat: its date is the column's header and the line above, never in every cell.
        sides = details.locator(".chatcheck-answer .cmp-side")
        expect(sides).to_have_count(2)
        for i in range(2):
            expect(sides.nth(i)).to_be_hidden()
        wide = "e => e.scrollWidth <= e.clientWidth"
        assert page.evaluate(f"({wide})(document.documentElement)")
        assert details.evaluate(wide)
    finally:
        context.close()
    assert not errors, errors
