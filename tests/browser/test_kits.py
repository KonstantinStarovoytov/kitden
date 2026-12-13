"""Open a Kit… in the Library's add panel: a Kit file written by the test is compared with one
project and one client of the demo sample, read-only. The rows come from /api/kits/compare;
nothing is staged, stored or put in the address. Share setup… in the Library's head: the sender
ticks items of one project and client, reads what is shared and left out (/api/kits/export) and
saves the server's text as kitden-kit.json, in the browser."""

import contextlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from playwright.sync_api import expect

from kitden import cli, discovery
from kitden.gateways import data_dir
from kitden.update.check import cached_latest
from kitden.views.inventory import build_inventory
from kitden.web.app import create_app
from tests.browser.conftest import START, new_tab, open_tab, origin, serving
from tests.conftest import guarded_lookups
from tests.offline import STAND_INS, canned_download
from tests.unit.test_kit_sources import (
    COMMIT,
    MARK,
    PRIVATE_SKILL,
    PUBLIC,
    make_sandbox_a,
    make_sandbox_b,
)

pytestmark = pytest.mark.browser

ADD = "Add plugins, skills or servers from the catalogs"
GITHUB_NOTICE = "Kitden will contact GitHub to download the public copy."
COMPARE = "/api/kits/compare"
NAMES = ["release-notes", "brandkit", "code-review", "format"]


def skill(name: str) -> dict:
    return {
        "kind": "skill",
        "name": name,
        "repo": "demo-owner/review-skills",
        "commit": "a" * 40,
        "path": f"skills/{name}",
    }


KIT = {
    "version": 1,
    "items": [
        *map(skill, NAMES),
        {"kind": "plugin", "name": "team-tools", "repo": "demo-owner/team-tools"},
        {"kind": "mcp", "registry": "org.example/reviews"},
    ],
}
ROWS = [*NAMES, "team-tools", "org.example/reviews"]


@pytest.fixture
def before_start():
    """A second brandkit in atlas: Claude Code there has two skills of that name."""

    def write(home):
        folder = home / "work/atlas/.claude/skills/brandkit"
        folder.mkdir(parents=True)
        (folder / "SKILL.md").write_text("---\nname: brandkit\ndescription: A copy.\n---\nCopy.\n")

    return write


@pytest.fixture
def kit_file(tmp_path):
    """The Kit as a sender's download: outside the sample's home."""
    path = tmp_path / "download" / "kitden-kit.json"
    path.parent.mkdir()
    path.write_text(json.dumps(KIT, indent=2))
    return path


def asked(page) -> list:
    """Every compare request the page sends, as it goes."""
    requests: list = []
    page.on("request", lambda r: r.url.endswith(COMPARE) and requests.append(r))
    return requests


def open_add(page):
    page.get_by_role("link", name="Library", exact=True).click()
    page.get_by_role("button", name=ADD).click()
    panel = page.locator("#drawer")
    panel.get_by_role("button", name="On this computer").click()
    expect(panel.get_by_role("heading", name="Add a plugin or skill")).to_be_visible()
    return panel


def pick_file(page, panel, path, label="Open a Kit…"):
    with page.expect_file_chooser() as chooser:
        panel.get_by_role("button", name=label).click()
    chooser.value.set_files(str(path))


def rows(panel):
    return panel.get_by_role("list", name="Kit items").get_by_role("listitem")


def pick_page_project(page, demo, name: str):
    """The page's own project, by the address, as Back or a link sets it. The top bar's menu is
    drawn again while the first reads end, which can close it under a test's press (seen in
    Firefox); the Kit panel's own menu is tested by pressing it."""
    projects = page.request.get(f"{origin(demo)}/api/projects").json()
    project = next(p["id"] for p in projects if p["path"].endswith(f"/{name}"))
    page.evaluate(f"location.hash = '#library?project={project}'")
    expect(page.locator("#where-picked")).to_have_text(name)


def pick_project(panel, name: str):
    panel.locator("#kit-where").click()
    panel.get_by_role("option", name=re.compile(rf"^{name}\b")).click()


def test_a_kit_compares_with_a_project_and_keeps_every_row(page, kit_file):
    sent = asked(page)
    panel = open_add(page)
    pick_file(page, panel, kit_file)
    expect(panel.get_by_role("heading", name="Compare a Kit")).to_be_visible()
    # All projects is not a place to compare: the panel asks for one and sends nothing.
    expect(panel.locator(".kit-note")).to_have_text("Choose a project.")
    expect(panel.locator("#kit-where .where-name")).to_have_text("—")
    assert sent == []
    pick_project(panel, "atlas")
    expect(rows(panel)).to_have_count(len(ROWS))
    expect(panel.locator(".kit-list")).not_to_have_class(re.compile("kit-wait"))
    # File order, every row kept: the conflict, the missing skill, the plugin and the server.
    names = [r.locator("b").inner_text() for r in rows(panel).all()]
    assert names == ROWS
    brandkit = rows(panel).nth(1)
    expect(brandkit).to_contain_text("Multiple copies")
    expect(brandkit).to_contain_text("Skill · More than one skill here has this name.")
    expect(rows(panel).nth(3)).to_contain_text("Missing")
    expect(rows(panel).nth(4)).to_contain_text("Plugin · Plugins are not checked here.")
    expect(rows(panel).nth(4)).to_contain_text("Review separately")
    expect(rows(panel).nth(5)).to_contain_text("MCP server · Servers are not checked here.")
    expect(panel.locator(".kit-list")).to_have_attribute("data-look", "conflict")
    # A row only reads: its words can be selected and copied.
    picked = "n => getComputedStyle(n).userSelect || getComputedStyle(n).webkitUserSelect"
    assert rows(panel).nth(5).evaluate(picked) in ("text", "auto")
    # The request reached the route as JSON, with the file's text as it was written.
    body = sent[-1].post_data_json
    assert sent[-1].headers["content-type"] == "application/json"
    assert body["client"] == "claude_code" and body["text"] == kit_file.read_text()
    # Nothing to add, nothing promised.
    expect(panel.get_by_role("button", name=re.compile("Add|Preview|Install"))).to_have_count(0)
    # Another project in the panel compares again; the page's own project stays.
    pick_project(panel, "web")
    expect(brandkit).not_to_contain_text("Multiple copies")
    expect(panel.locator(".kit-list")).to_have_attribute("data-look", "partial")
    assert sent[-1].post_data_json["project"] != body["project"]
    expect(page.locator("#where-picked")).to_have_text("All projects")
    # Another client compares again.
    panel.get_by_role("group", name="Client").get_by_role("button", name="Codex").click()
    expect(panel.locator(".kit-list")).not_to_have_class(re.compile("kit-wait"))
    assert sent[-1].post_data_json["client"] == "codex"
    expect(page.locator("#dock").get_by_role("button", name="Apply")).to_be_hidden()


def test_a_cancelled_pick_leaves_the_add_panel_as_it_was(page):
    sent = asked(page)
    panel = open_add(page)
    with page.expect_file_chooser():
        panel.get_by_role("button", name="Open a Kit…").click()
    # No file chosen: the add panel stays, nothing is asked.
    expect(panel.get_by_role("heading", name="Add a plugin or skill")).to_be_visible()
    expect(panel.get_by_role("button", name="Open a Kit…")).to_be_visible()
    assert sent == []


def tab_to(page, test: str, limit: int = 80) -> None:
    """Tab until `test` (a script on document.activeElement, `a`) is true. WebKit on a Mac, as
    Safari, moves to buttons with Option+Tab (test_context_groups.py)."""
    key = "Alt+Tab" if page.context.browser.browser_type.name == "webkit" else "Tab"
    for _ in range(limit):
        page.keyboard.press(key)
        if page.evaluate(
            f"(() => {{ const a = document.activeElement; return Boolean({test}); }})()"
        ):
            return
    raise AssertionError(f"Tab never reached: {test}")


def focused_text(page) -> str:
    return page.evaluate("document.activeElement.innerText || document.activeElement.textContent")


def test_keys_only_open_pick_read_the_rows_and_escape_back(page, kit_file):
    page.get_by_role("link", name="Library", exact=True).click()
    expect(page.get_by_role("button", name=ADD)).to_be_visible()
    page.locator("body").click(position={"x": 5, "y": 5})
    tab_to(
        page, f"a.getAttribute('aria-label') === {json.dumps(ADD)} || a.title === {json.dumps(ADD)}"
    )
    page.keyboard.press("Enter")
    panel = page.locator("#drawer")
    tab_to(page, "a.textContent === 'On this computer'")
    page.keyboard.press("Enter")
    expect(panel.get_by_role("heading", name="Add a plugin or skill")).to_be_visible()
    tab_to(page, "a.textContent === 'Open a Kit…'")
    with page.expect_file_chooser() as chooser:
        page.keyboard.press("Enter")
    chooser.value.set_files(str(kit_file))
    expect(panel.get_by_role("heading", name="Compare a Kit")).to_be_visible()
    tab_to(page, "a.id === 'kit-where'")
    page.keyboard.press("Enter")
    page.keyboard.type("atlas")
    page.keyboard.press("Enter")
    expect(rows(panel)).to_have_count(len(ROWS))
    expect(page.locator("#kit-where")).to_be_focused()
    # The list is one stop; the arrows move through its rows.
    tab_to(page, "a.getAttribute('role') === 'listitem'")
    assert focused_text(page).startswith("release-notes")
    page.keyboard.press("ArrowDown")
    assert focused_text(page).startswith("brandkit")
    page.keyboard.press("End")
    assert focused_text(page).startswith("org.example/reviews")
    page.keyboard.press("Home")
    assert focused_text(page).startswith("release-notes")
    page.keyboard.press("Escape")
    expect(panel.get_by_role("heading", name="Compare a Kit")).to_have_count(0)
    expect(page.get_by_role("button", name=ADD)).to_be_focused()


def test_an_older_answer_never_replaces_the_newer_rows(page, demo, kit_file):
    held: list = []

    def hold_first(route):
        if not held:
            held.append(route)
        else:
            route.continue_()

    page.route(f"**{COMPARE}", hold_first)
    # Atlas picked on the page: the panel starts on it and asks at once.
    page.get_by_role("link", name="Library", exact=True).click()
    pick_page_project(page, demo, "atlas")
    expect(page.locator("#where-picked")).to_have_text("atlas")
    panel = open_add(page)
    # Wait on the request itself: the progress bar shows in the same task as the fetch, before
    # the route handler has heard of it.
    with page.expect_request(lambda r: r.url.endswith(COMPARE)) as first:
        pick_file(page, panel, kit_file)
    assert first.value.post_data_json["client"] == "claude_code"
    expect(panel.locator("#kit-where .where-name")).to_have_text("atlas")
    expect(panel.get_by_role("progressbar", name="Comparing")).to_be_visible()
    panel.get_by_role("group", name="Client").get_by_role("button", name="Codex").click()
    expect(rows(panel)).to_have_count(len(ROWS))
    expect(rows(panel).first).to_contain_text("Missing")
    # Route events come in order: Codex's answer was let through, so the first one was held
    # before it, and it is still held.
    assert len(held) == 1 and held[0].request.post_data_json["client"] == "claude_code"
    # Any row the late answer draws is seen.
    page.evaluate(
        """() => { window.sawOld = false; new MutationObserver(() => {
          if (document.querySelector('.kit-row b')?.textContent === 'late') window.sawOld = true;
        }).observe(document.querySelector('.kit-list'), { childList: true, subtree: true }); }"""
    )
    late = {"ordinal": 1, "name": "late", "kind": "skill", "key": "here"}
    with page.expect_response(lambda r: r.url.endswith(COMPARE)) as answer:
        held[0].fulfill(json={"rows": [{**late, "status": "Already here", "reason": "Late."}]})
    answer.value.finished()
    # A newer ask after it: its rows come after the late answer was read.
    panel.get_by_role("group", name="Client").get_by_role("button", name="Cursor").click()
    expect(panel.locator(".kit-list")).not_to_have_class(re.compile("kit-wait"))
    expect(rows(panel)).to_have_count(len(ROWS))
    assert page.evaluate("window.sawOld") is False
    expect(panel.locator(".kit-row b", has_text="late")).to_have_count(0)


def test_closing_drops_the_kit_and_a_new_open_starts_fresh(page, kit_file):
    panel = open_add(page)
    before = page.evaluate("location.hash")
    pick_file(page, panel, kit_file)
    pick_project(panel, "atlas")
    expect(rows(panel)).to_have_count(len(ROWS))
    panel.get_by_role("button", name="Close").click()
    expect(panel.get_by_role("heading", name="Compare a Kit")).to_have_count(0)
    # Nothing about the Kit stays in the address, the history or the browser's storage.
    assert page.evaluate("location.hash") == before
    kept = page.evaluate(
        "JSON.stringify([{...localStorage}, {...sessionStorage}, history.state, location.href])"
    )
    for word in ("brandkit", "team-tools", "review-skills", "kitden-kit", "reviews"):
        assert word not in kept, word
    # Open again: the add list, then a new Kit asks for its project again.
    panel = open_add(page)
    pick_file(page, panel, kit_file)
    expect(panel.locator(".kit-note")).to_have_text("Choose a project.")
    expect(rows(panel)).to_have_count(0)


@contextlib.contextmanager
def refusing_tab(browser, demo):
    """A tab as open_tab's, for a test where the route refuses a file on purpose: Chromium and
    WebKit log a refused request in the console (test_gone_preview.py own_errors), so only the
    page's own errors fail it, and every refusal is listed as (path, status)."""
    context = browser.new_context(viewport={"width": 1280, "height": 800})
    page, errors = new_tab(context, demo.url)
    refused: list = []
    page.on(
        "response", lambda r: r.status >= 400 and refused.append((r.url.split("?")[0], r.status))
    )
    yield page, refused
    context.close()
    own = [e for e in errors if not e.startswith("Failed to load resource:")]
    if own:
        pytest.fail("The page had errors:\n" + "\n".join(own))


def test_an_invalid_file_says_why_and_another_file_replaces_it(browser, demo, kit_file, tmp_path):
    with refusing_tab(browser, demo) as (page, refused):
        invalid_then_replaced(page, demo, kit_file, tmp_path)
        assert [(url.endswith(COMPARE), status) for url, status in refused] == [(True, 422)]


def invalid_then_replaced(page, demo, kit_file, tmp_path):
    sent = asked(page)
    page.get_by_role("link", name="Library", exact=True).click()
    pick_page_project(page, demo, "atlas")
    panel = open_add(page)
    repeated = tmp_path / "repeated.json"
    repeated.write_text('{"version": 1, "version": 1, "items": []}')
    pick_file(page, panel, repeated)
    expect(panel.locator(".kit-note")).to_have_text("The top level repeats a field.")
    expect(panel.locator(".kit-note")).to_have_class(re.compile(r"\berror\b"))
    expect(rows(panel)).to_have_count(0)
    assert len(sent) == 1
    # Bad bytes are said at once, with no request.
    bad = tmp_path / "bad.json"
    bad.write_bytes(b'{"version": 1, "items": ["\xff"]}')
    pick_file(page, panel, bad, "Replace file…")
    expect(panel.locator(".kit-note")).to_have_text("The file is not valid UTF-8.")
    assert len(sent) == 1
    pick_file(page, panel, kit_file, "Replace file…")
    expect(rows(panel)).to_have_count(len(ROWS))
    expect(panel.locator(".kit-note")).to_be_hidden()


def test_a_file_over_64_kib_is_refused_before_it_is_sent(page, demo, kit_file, tmp_path):
    sent = asked(page)
    page.get_by_role("link", name="Library", exact=True).click()
    pick_page_project(page, demo, "atlas")
    panel = open_add(page)
    big = tmp_path / "big.json"
    big.write_text(json.dumps({**KIT, "pad": " " * 70_000}))
    pick_file(page, panel, big)
    expect(panel.locator(".kit-note")).to_have_text("The file is larger than 64 KiB.")
    expect(rows(panel)).to_have_count(0)
    assert sent == []


def test_a_rescan_marks_the_rows_and_compare_again_reads_them(page, kit_file):
    panel = open_add(page)
    pick_file(page, panel, kit_file)
    pick_project(panel, "atlas")
    expect(rows(panel)).to_have_count(len(ROWS))
    # The rows shown now; only a fresh answer draws rows without this mark.
    rows(panel).first.evaluate("n => { n.dataset.old = '1'; }")
    with page.expect_response(lambda r: "/api/overview" in r.url, timeout=15000):
        page.locator("#rescan").click()
    expect(panel.locator(".kit-note")).to_have_text("Your setup was read again.")
    expect(panel.locator(".kit-list")).to_have_class(re.compile("kit-stale"))
    expect(rows(panel)).to_have_count(len(ROWS))
    with page.expect_response(lambda r: r.url.endswith(COMPARE)):
        panel.get_by_role("button", name="Compare again").click()
    expect(panel.locator(".kit-row[data-old]")).to_have_count(0)
    expect(rows(panel)).to_have_count(len(ROWS))
    expect(panel.locator(".kit-note")).to_be_hidden()
    expect(panel.locator(".kit-list")).not_to_have_class(re.compile("kit-stale"))
    expect(panel.get_by_role("button", name="Compare again")).to_be_hidden()


def held_first(held: list):
    """A route handler that holds the first request in `held` and lets the others through."""

    def handle(route):
        if held:
            route.continue_()
        else:
            held.append(route)

    return handle


def test_a_rescan_while_comparing_leaves_no_old_rows(page, kit_file):
    panel = open_add(page)
    pick_file(page, panel, kit_file)
    pick_project(panel, "atlas")
    expect(rows(panel)).to_have_count(len(ROWS))
    held: list = []
    page.route(f"**{COMPARE}", held_first(held))
    with page.expect_request(lambda r: r.url.endswith(COMPARE)):
        panel.get_by_role("group", name="Client").get_by_role("button", name="Codex").click()
    with page.expect_response(lambda r: "/api/overview" in r.url, timeout=15000):
        page.locator("#rescan").click()
    assert len(held) == 1
    with page.expect_response(lambda r: r.url.endswith(COMPARE)):
        held[0].continue_()
    # Claude Code's rows are not Codex's: none stay; the answer is stale, so none come.
    expect(panel.locator(".kit-note")).to_have_text("Your setup was read again.")
    expect(rows(panel)).to_have_count(0)
    with page.expect_response(lambda r: r.url.endswith(COMPARE)):
        panel.get_by_role("button", name="Compare again").click()
    expect(rows(panel)).to_have_count(len(ROWS))


def test_a_narrow_window_compares_in_the_drawer(browser, demo, kit_file):
    context = browser.new_context(viewport={"width": 390, "height": 844})
    page, errors = new_tab(context, demo.url)
    try:
        panel = open_add(page)
        pick_file(page, panel, kit_file)
        expect(page.get_by_role("dialog", name="Compare a Kit")).to_be_visible()
        # The project menu opens inside the drawer; the drawer stays open and keeps the Kit.
        pick_project(panel, "atlas")
        expect(rows(panel)).to_have_count(len(ROWS))
        expect(page.get_by_role("dialog", name="Compare a Kit")).to_be_visible()
        assert not page.evaluate("document.documentElement.scrollWidth > innerWidth")
        page.keyboard.press("Escape")
        expect(page.get_by_role("dialog")).to_have_count(0)
    finally:
        context.close()
    assert errors == []


# --- Share setup… (the sender) -------------------------------------------------------------------
# Sandbox A shares and sandbox B compares (tests/unit/test_kit_sources.py): homes from the test
# fixtures with an offline catalog, served as `kitden open` serves a home, with the network guard
# on. In A, review was added through Kitden (a proven public copy), lint is a hand copy of the
# public lint, a private skill has no public reference, and team-tools is a public plugin.

EXPORT = "/api/kits/export"
SHARE = "Share setup…"


def answering(real, urls: list):
    """The sandbox's catalog, and an empty answer from the other catalogs the search panel reads
    first (skills.sh, Claude plugins), so a search there is no error. Each address asked goes in
    `urls`."""

    def read(url):
        urls.append(url)
        try:
            return real(url)
        except AssertionError:
            if url.startswith("https://skills.sh/"):
                return {"skills": []}
            if url.endswith("/commits/HEAD"):
                return {"sha": "0" * 40}
            if "/git/trees/" in url:
                return {"tree": []}
            raise

    return read


@contextlib.contextmanager
def sandbox_page(make, root, monkeypatch):
    """A sandbox home made by `make` and served on a free port, until the block ends."""
    guard = guarded_lookups(monkeypatch)
    next(guard)
    for module, name, value in STAND_INS:
        if name != "download":
            monkeypatch.setattr(module, name, value)
    made_home = make(root, monkeypatch)
    home, project = made_home[0], made_home[1]
    urls: list[str] = []
    monkeypatch.setattr(discovery, "read_json", answering(discovery.read_json, urls))
    # No update check, client version or process list from outside the sandbox. Today's version
    # check is done before the page starts, so the page writes no file of its own for it.
    cached_latest(home, "uv", datetime.now(UTC), canned_download)
    quiet = {"fetch": canned_download, "version_refresh": dict, "processes": list}
    made = cli._page(create_app, lambda **more: build_inventory(home, **more), home, START, **quiet)
    assert made is not None, f"no free port from {START}"
    app, port, _, url = made
    try:
        with serving(app, port):
            yield SimpleNamespace(home=home, project=project, url=url, urls=urls)
    finally:
        next(guard, None)  # fails the test when it tried to connect outside


@pytest.fixture
def sender(tmp_path, monkeypatch):
    with sandbox_page(make_sandbox_a, tmp_path / "a", monkeypatch) as served:
        yield served


@pytest.fixture
def recipient(tmp_path, monkeypatch):
    with sandbox_page(make_sandbox_b, tmp_path / "b", monkeypatch) as served:
        yield served


def files_of(home: Path) -> dict:
    """Every file under a home, with its bytes."""
    return {
        str(p.relative_to(home)): p.read_bytes()
        for p in sorted(home.rglob("*"))
        if p.is_file() and not p.is_symlink()
    }


def unchanged(home: Path, before: dict) -> None:
    """Every file the home had is there with the same bytes, and nothing else was written but the
    catalog results that + Add's first search keeps (it opens on the catalogs; Open a Kit… is a
    step inside it)."""
    after = files_of(home)
    results = (data_dir(home) / "discovery" / "results").relative_to(home).as_posix()
    assert [k for k in set(after) - set(before) if not k.startswith(f"{results}/")] == []
    assert {k: after.get(k) for k in before} == before


def exports(page) -> list:
    """Every export request the page sends, as it goes."""
    requests: list = []
    page.on("request", lambda r: r.url.endswith(EXPORT) and requests.append(r))
    return requests


def open_share(page, site, project: str | None = "website"):
    """Library on `project` (by the address), then Share setup…."""
    if "#library" not in page.url:
        page.get_by_role("link", name="Library", exact=True).click()
    if project:
        pick_page_project(page, site, project)
    page.get_by_role("button", name=SHARE).click()
    panel = page.locator("#drawer")
    expect(panel.get_by_role("heading", name="Share setup")).to_be_visible()
    return panel


def note(panel):
    """The panel's message line (the GitHub notice is a line of its own)."""
    return panel.locator(".kit-note[aria-live]")


def tick(panel, name: str):
    panel.get_by_role("checkbox", name=re.compile(rf"^{re.escape(name)}\b")).click()


def make_kit(page, panel):
    """Make Kit, once its answer is in: the response."""
    with page.expect_response(lambda r: r.url.endswith(EXPORT)) as answer:
        panel.get_by_role("button", name="Make Kit").click()
    expect(panel.locator(".kit-list.kit-wait")).to_have_count(0)
    return answer.value


def listed(panel, name: str):
    return panel.get_by_role("list", name=name).get_by_role("listitem")


def pick_public_copy(page, panel, item: str, source: str, result: str):
    """Choose a public copy… for a left-out item: search the sandbox's catalog, use the result."""
    row = listed(panel, "Left out").filter(has_text=item)
    row.get_by_role("button", name="Choose a public copy…").click()
    expect(panel.get_by_role("heading", name="Choose a public copy")).to_be_visible()
    panel.get_by_role("button", name=source, exact=True).click()
    panel.get_by_role("button", name="Search", exact=True).click()
    panel.locator(".discovery-results .res", has_text=result).first.click()
    with page.expect_response(lambda r: r.url.endswith(EXPORT)) as answer:
        panel.get_by_role("button", name=f"Use for {item}").click()
    expect(panel.get_by_role("heading", name="Share setup")).to_be_visible()
    expect(panel.locator(".kit-list.kit-wait")).to_have_count(0)
    return answer.value


def test_share_a_public_skill_and_plugin_and_leave_a_private_skill_out(browser, sender, tmp_path):
    with open_tab(browser, sender.url) as page:
        sent = exports(page)
        panel = open_share(page, sender)
        # Nothing is ticked at first, and nothing is asked.
        expect(panel.get_by_role("checkbox", checked=True)).to_have_count(0)
        expect(panel.get_by_role("button", name="Make Kit")).to_be_disabled()
        for name in ("review", "team-tools", PRIVATE_SKILL):
            tick(panel, name)
        make_kit(page, panel)
        assert set(sent[-1].post_data_json) == {"project", "client", "items"}
        assert all(re.fullmatch("[0-9a-f]{16}", i) for i in sent[-1].post_data_json["items"])
        expect(panel.locator(".add-group", has_text="Shared")).to_have_text("Shared · 1")
        expect(panel.locator(".add-group", has_text="Left out")).to_have_text("Left out · 2")
        expect(listed(panel, "Left out").filter(has_text=PRIVATE_SKILL)).to_contain_text(
            "Skill · No public reference"
        )
        # The plugin's public copy, chosen from the catalog.
        made = pick_public_copy(page, panel, "team-tools", PUBLIC, "team-tools")
        assert sent[-1].post_data_json["chosen"] and "download" not in sent[-1].post_data_json
        kit = made.json()["kit"]
        expect(panel.locator(".add-group", has_text="Shared")).to_have_text("Shared · 2")
        expect(panel.locator(".add-group", has_text="Left out")).to_have_text("Left out · 1")
        left = listed(panel, "Left out")
        expect(left).to_have_count(1)
        expect(left.first).to_contain_text(PRIVATE_SKILL)
        expect(left.first).to_contain_text("Skill · No public reference")
        # The fields the file holds, before it is saved.
        panel.get_by_text("Technical details").click()
        for field in (PUBLIC, COMMIT, "skills/review"):
            expect(panel.locator(".tech")).to_contain_text(field)
        # Saved by the browser: the route's text, byte for byte.
        with page.expect_download() as saving:
            panel.get_by_role("button", name="Download", exact=True).click()
        assert saving.value.suggested_filename == "kitden-kit.json"
        saved = tmp_path / "saved.json"
        saving.value.save_as(saved)
        assert saved.read_bytes() == kit.encode()
        assert PRIVATE_SKILL not in kit and MARK not in kit


def test_a_skill_is_checked_against_github_only_after_a_yes(browser, sender):
    with refusing_tab(browser, sender) as (page, refused):
        sent = exports(page)
        panel = open_share(page, sender)
        tick(panel, "lint")
        make_kit(page, panel)
        expect(listed(panel, "Left out").first).to_contain_text("Skill · No public reference")
        expect(panel.get_by_text(GITHUB_NOTICE)).to_be_hidden()
        pick_public_copy(page, panel, "lint", PUBLIC, "lint")
        # Not on this computer yet: the page says first that Kitden will contact GitHub.
        expect(listed(panel, "Left out").first).to_contain_text(
            "Skill · This public copy is not on this computer yet"
        )
        expect(panel.get_by_text(GITHUB_NOTICE)).to_be_visible()
        expect(panel.get_by_role("button", name="Download", exact=True)).to_be_hidden()
        assert not any(r.post_data_json.get("download") for r in sent)
        with page.expect_response(lambda r: r.url.endswith(EXPORT)) as answer:
            panel.get_by_role("button", name="Download from GitHub").click()
        assert answer.value.ok and answer.value.request.post_data_json["download"] is True
        expect(listed(panel, "Shared").first).to_contain_text("Skill · Matches this public copy")
        expect(panel.get_by_text(GITHUB_NOTICE)).to_be_hidden()
        expect(panel.get_by_role("button", name="Download", exact=True)).to_be_visible()
        # Refused twice (nothing public, then not on this computer yet); the third ask shared it.
        assert [status for url, status in refused if url.endswith(EXPORT)] == [422, 422]


def test_a_second_press_while_asking_sends_nothing_and_a_late_answer_leaves_no_rows(
    browser, sender
):
    with refusing_tab(browser, sender) as (page, refused):
        sent = exports(page)
        panel = open_share(page, sender)
        tick(panel, "lint")
        make_kit(page, panel)
        pick_public_copy(page, panel, "lint", PUBLIC, "lint")
        held: list = []
        page.route(f"**{EXPORT}", held_first(held))
        get = panel.get_by_role("button", name="Download from GitHub")
        with page.expect_request(lambda r: r.url.endswith(EXPORT)):
            get.click()
        # While it loads, neither the GitHub button nor the row's button asks again.
        expect(get).to_be_disabled()
        choose = listed(panel, "Left out").first.get_by_role("button", name="Choose a public copy…")
        expect(choose).to_be_disabled()
        get.click(force=True)
        page.wait_for_timeout(300)
        assert [r.post_data_json.get("download") for r in sent] == [None, None, True]
        # A rescan while it loads: the answer comes stale, and the rows asked before it go.
        with page.expect_response(lambda r: "/api/overview" in r.url, timeout=15000):
            page.locator("#rescan").click()
        assert len(held) == 1
        with page.expect_response(lambda r: r.url.endswith(EXPORT)):
            held[0].continue_()
        expect(note(panel)).to_have_text("Your setup was read again.")
        expect(panel.locator(".kit-row")).to_have_count(0)
        expect(panel.get_by_text(GITHUB_NOTICE)).to_be_hidden()
        expect(panel.get_by_role("button", name="Download", exact=True)).to_be_hidden()
        with page.expect_response(lambda r: r.url.endswith(EXPORT)):
            panel.get_by_role("button", name="Make Kit").click()
        expect(listed(panel, "Shared").first).to_contain_text("Skill · Matches this public copy")
        assert [status for url, status in refused if url.endswith(EXPORT)] == [422, 422]


def test_choosing_a_public_copy_sends_the_name_only_on_search(browser, sender):
    with refusing_tab(browser, sender) as (page, refused):
        searches: list = []
        page.on("request", lambda r: "/api/discovery/search" in r.url and searches.append(r))
        panel = open_share(page, sender)
        tick(panel, PRIVATE_SKILL)
        make_kit(page, panel)
        row = listed(panel, "Left out").filter(has_text=PRIVATE_SKILL)
        row.get_by_role("button", name="Choose a public copy…").click()
        expect(panel.get_by_role("heading", name="Choose a public copy")).to_be_visible()
        box = panel.get_by_role("searchbox", name="Search catalogs")
        expect(box).to_have_value(PRIVATE_SKILL)
        expect(panel.get_by_role("button", name="Sources")).to_have_count(0)
        # A source or a filter sends nothing; only Search does.
        panel.get_by_role("button", name=PUBLIC, exact=True).click()
        panel.get_by_role("button", name="All", exact=True).click()
        page.wait_for_timeout(500)
        assert searches == []
        assert not any(PRIVATE_SKILL in url for url in sender.urls)
        with page.expect_response(lambda r: "/api/discovery/search" in r.url):
            panel.get_by_role("button", name="Search", exact=True).click()
        assert [r.post_data_json["query"] for r in searches] == [PRIVATE_SKILL]
        # Back: the review again, the item still ticked, focus on its button.
        with page.expect_response(lambda r: r.url.endswith(EXPORT)):
            panel.get_by_role("button", name="Back", exact=True).click()
        expect(panel.get_by_role("heading", name="Share setup")).to_be_visible()
        row = listed(panel, "Left out").filter(has_text=PRIVATE_SKILL)
        expect(row.get_by_role("button", name="Choose a public copy…")).to_be_focused()
        panel.get_by_role("button", name="Back", exact=True).click()
        expect(panel.get_by_role("checkbox", name=re.compile(PRIVATE_SKILL))).to_be_checked()
        # Nothing here can be shared: each ask is the one 422.
        assert [(url.endswith(EXPORT), status) for url, status in refused] == [(True, 422)] * 2


def test_no_public_item_says_so_with_each_reason(browser, demo):
    with refusing_tab(browser, demo) as (page, refused):
        nothing_public(page, demo)
        assert [(url.endswith(EXPORT), status) for url, status in refused] == [(True, 422)]


def nothing_public(page, demo):
    sent = exports(page)
    panel = open_share(page, demo, "atlas")
    tick(panel, "brandkit")
    tick(panel, "release-notes")
    made = make_kit(page, panel)
    assert made.status == 422
    expect(note(panel)).to_have_text("None of these items can be shared.")
    expect(panel.locator(".add-group", has_text="Left out")).to_have_text("Left out · 2")
    expect(listed(panel, "Left out").first).to_contain_text("Skill · No public reference")
    # The demo never offers the catalog or GitHub, and there is nothing to download.
    expect(panel.get_by_role("button", name="Choose a public copy…")).to_have_count(0)
    expect(panel.get_by_text(GITHUB_NOTICE)).to_be_hidden()
    expect(panel.get_by_role("button", name="Download", exact=True)).to_be_hidden()
    assert len(sent) == 1


def test_closing_share_setup_sends_nothing_and_keeps_nothing(page, demo):
    sent = exports(page)
    page.get_by_role("link", name="Library", exact=True).click()
    expect(page.get_by_role("button", name=SHARE)).to_be_visible()
    before = page.evaluate("location.hash")
    panel = open_share(page, demo, None)
    # All projects: the panel asks for one first.
    expect(note(panel)).to_have_text("Choose a project.")
    panel.locator("#share-where").click()
    panel.get_by_role("option", name=re.compile(r"^atlas\b")).click()
    tick(panel, "brandkit")
    panel.get_by_role("button", name="Close").click()
    expect(panel.get_by_role("heading", name="Share setup")).to_have_count(0)
    assert sent == []
    expect(page.locator("#where-picked")).to_have_text("All projects")
    assert page.evaluate("location.hash") == before
    kept = page.evaluate(
        "JSON.stringify([{...localStorage}, {...sessionStorage}, history.state, location.href])"
    )
    assert "brandkit" not in kept and "kitden-kit" not in kept
    # Open again: nothing ticked.
    panel = open_share(page, demo, None)
    expect(note(panel)).to_have_text("Choose a project.")
    expect(panel.get_by_role("checkbox")).to_have_count(0)


def test_keys_only_share_download_and_escape_back(browser, sender):
    with open_tab(browser, sender.url) as page:
        page.get_by_role("link", name="Library", exact=True).click()
        pick_page_project(page, sender, "website")
        page.locator("body").click(position={"x": 5, "y": 5})
        tab_to(page, "a.textContent === 'Share setup…'")
        page.keyboard.press("Enter")
        panel = page.locator("#drawer")
        expect(panel.get_by_role("heading", name="Share setup")).to_be_visible()
        expect(panel.get_by_role("checkbox", name=re.compile("^review"))).to_be_visible()
        tab_to(page, "a.getAttribute('role') === 'checkbox' && a.textContent.startsWith('review')")
        page.keyboard.press("Space")
        expect(panel.get_by_role("checkbox", name=re.compile("^review"))).to_be_checked()
        tab_to(page, "a.textContent === 'Make Kit'")
        with page.expect_response(lambda r: r.url.endswith(EXPORT)):
            page.keyboard.press("Enter")
        expect(listed(panel, "Shared")).to_have_count(1)
        tab_to(page, "a.textContent === 'Download'")
        with page.expect_download() as saving:
            page.keyboard.press("Enter")
        assert saving.value.suggested_filename == "kitden-kit.json"
        page.keyboard.press("Escape")
        expect(panel.get_by_role("heading", name="Share setup")).to_have_count(0)
        expect(page.get_by_role("button", name=SHARE)).to_be_focused()


def test_a_change_after_the_kit_was_made_asks_again(browser, sender):
    with open_tab(browser, sender.url) as page:
        sent = exports(page)
        panel = open_share(page, sender)
        tick(panel, "review")
        make_kit(page, panel)
        download = panel.get_by_role("button", name="Download", exact=True)
        expect(download).to_be_visible()
        # A rescan: the Kit is older than the setup now; it cannot be saved until made again.
        listed(panel, "Shared").first.evaluate("n => { n.dataset.old = '1'; }")
        with page.expect_response(lambda r: "/api/overview" in r.url, timeout=15000):
            page.locator("#rescan").click()
        expect(note(panel)).to_have_text("Your setup was read again.")
        expect(download).to_be_hidden()
        with page.expect_response(lambda r: r.url.endswith(EXPORT)):
            panel.get_by_role("button", name="Make Kit").click()
        expect(panel.locator(".kit-row[data-old]")).to_have_count(0)
        expect(download).to_be_visible()
        # Back and another tick: the old Kit is gone; Make Kit asks for the new selection.
        panel.get_by_role("button", name="Back").click()
        expect(panel.get_by_role("checkbox", name=re.compile("^review"))).to_be_checked()
        tick(panel, "lint")
        make_kit(page, panel)
        assert len(sent[-1].post_data_json["items"]) == 2
        expect(panel.locator(".add-group", has_text="Left out")).to_have_text("Left out · 1")
        # Another client: the items are read again, none ticked.
        panel.get_by_role("button", name="Back").click()
        panel.get_by_role("group", name="Client").get_by_role("button", name="Codex").click()
        expect(panel.get_by_role("checkbox", checked=True)).to_have_count(0)
        expect(panel.get_by_role("button", name="Make Kit")).to_be_disabled()


def test_a_kit_shared_in_one_home_is_all_here_in_another_and_both_stay_the_same(
    browser, sender, recipient, tmp_path
):
    a_before, b_before = files_of(sender.home), files_of(recipient.home)
    saved = tmp_path / "download" / "kitden-kit.json"
    saved.parent.mkdir()
    with open_tab(browser, sender.url) as page:
        panel = open_share(page, sender)
        tick(panel, "review")
        tick(panel, PRIVATE_SKILL)
        make_kit(page, panel)
        expect(panel.locator(".add-group", has_text="Left out")).to_have_text("Left out · 1")
        with page.expect_download() as saving:
            panel.get_by_role("button", name="Download", exact=True).click()
        saving.value.save_as(saved)
    with open_tab(browser, recipient.url) as page:
        page.get_by_role("link", name="Library", exact=True).click()
        pick_page_project(page, recipient, "api")
        panel = open_add(page)
        pick_file(page, panel, saved)
        panel.get_by_role("group", name="Client").get_by_role("button", name="Codex").click()
        expect(rows(panel)).to_have_count(1)
        expect(rows(panel).first).to_contain_text("review")
        expect(rows(panel).first).to_contain_text("Already here")
        expect(panel.locator(".kit-list")).to_have_attribute("data-look", "all")
        expect(rows(panel).first).to_have_class(re.compile(r"\bdone\b"))
        panel.get_by_role("button", name="Close").click()
    # Sharing and comparing read only: both homes are as they were, byte for byte.
    assert files_of(sender.home) == a_before
    assert not any(PRIVATE_SKILL in url for url in sender.urls + recipient.urls)
    unchanged(recipient.home, b_before)
