"""Open a Kit… in the Library's add panel: a Kit file written by the test is compared with one
project and one client of the demo sample, read-only. The rows come from /api/kits/compare;
nothing is staged, stored or put in the address. Share setup… in the Library's head: the sender
ticks items of one project and client, reads what is shared and left out (/api/kits/export) and
saves the server's text as kitden-kit.json, in the browser."""

import contextlib
import json
import re
import time
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from playwright.sync_api import expect

from kitden import cli, discovery, kit_link
from kitden.gateways import data_dir
from kitden.update.check import cached_latest
from kitden.views.inventory import build_inventory
from kitden.web.app import create_app
from tests.browser.conftest import START, new_tab, open_tab, origin, serving, wait_until
from tests.conftest import guarded_lookups
from tests.offline import STAND_INS, canned_download
from tests.unit.test_kit_link import fake_gh
from tests.unit.test_kit_sources import (
    COMMIT,
    MARK,
    PRIVATE_SKILL,
    PUBLIC,
    make_sandbox_a,
    make_sandbox_b,
    write_skill,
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
    drawn(page)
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


def drawn(page) -> None:
    """Wait until the Library has stopped drawing. Each late read puts new buttons in its head,
    and a press during which its button is replaced is no click (seen in WebKit)."""
    share = page.locator('#main [data-focus="share:open"]')
    expect(share).to_be_visible()
    deadline = time.monotonic() + 15
    while True:
        share.evaluate("n => { n.dataset.seen = '1'; }")
        page.wait_for_timeout(700)
        if share.get_attribute("data-seen"):
            return
        assert time.monotonic() < deadline, "the page kept drawing"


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


def test_a_file_over_2_mib_is_refused_before_it_is_sent(page, demo, kit_file, tmp_path):
    sent = asked(page)
    page.get_by_role("link", name="Library", exact=True).click()
    pick_page_project(page, demo, "atlas")
    panel = open_add(page)
    big = tmp_path / "big.json"
    big.write_text(json.dumps({**KIT, "pad": " " * (2 * 1024 * 1024)}))
    pick_file(page, panel, big)
    expect(panel.locator(".kit-note")).to_have_text("The file is larger than 2 MiB.")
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
def sandbox_page(make, root, monkeypatch, **options):
    """A sandbox home made by `make` and served on a free port, until the block ends. `options`
    go to create_app (`find`: a fake `gh`)."""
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
    quiet = {"fetch": canned_download, "version_refresh": dict, "processes": list, **options}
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
    drawn(page)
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
        expect(panel.locator(".add-group", has_text="In file")).to_have_text("In file · 1")
        expect(panel.locator(".add-group", has_text="Left out")).to_have_text("Left out · 2")
        expect(listed(panel, "Left out").filter(has_text=PRIVATE_SKILL)).to_contain_text(
            "Skill · No public reference"
        )
        # The plugin's public copy, chosen from the catalog.
        made = pick_public_copy(page, panel, "team-tools", PUBLIC, "team-tools")
        assert sent[-1].post_data_json["chosen"] and "download" not in sent[-1].post_data_json
        kit = made.json()["kit"]
        expect(panel.locator(".add-group", has_text="In file")).to_have_text("In file · 2")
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
        assert saving.value.suggested_filename == "kitden-kit-website.json"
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
        expect(listed(panel, "In file").first).to_contain_text("Skill · Matches this public copy")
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
        expect(listed(panel, "In file").first).to_contain_text("Skill · Matches this public copy")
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
        tab_to(page, f"a.getAttribute('aria-label') === {json.dumps(SHARE)}")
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
        expect(listed(panel, "In file")).to_have_count(1)
        tab_to(page, "a.textContent === 'Download'")
        with page.expect_download() as saving:
            page.keyboard.press("Enter")
        assert saving.value.suggested_filename == "kitden-kit-website.json"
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
        listed(panel, "In file").first.evaluate("n => { n.dataset.old = '1'; }")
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
        # While the new selection's ask is out, nothing of the Kit before shows.
        held = []
        page.route("**" + EXPORT, lambda route: held.append(route))
        with page.expect_request(lambda r: r.url.endswith(EXPORT)):
            panel.get_by_role("button", name="Make Kit").click()
        expect(panel.get_by_role("switch", name="Include files")).to_be_visible()
        expect(note(panel)).to_be_hidden()
        expect(download).to_be_hidden()
        with page.expect_response(lambda r: r.url.endswith(EXPORT)):
            held[0].continue_()
        page.unroute("**" + EXPORT)
        expect(panel.locator(".kit-list.kit-wait")).to_have_count(0)
        assert len(sent[-1].post_data_json["items"]) == 2
        expect(panel.locator(".add-group", has_text="Left out")).to_have_text("Left out · 1")
        # Another client: the items are read again, none ticked.
        panel.get_by_role("button", name="Back").click()
        panel.get_by_role("group", name="Client").get_by_role("button", name="Codex").click()
        expect(panel.get_by_role("checkbox", checked=True)).to_have_count(0)
        expect(panel.get_by_role("button", name="Make Kit")).to_be_disabled()


PANEL_SEEN = """() => [...document.querySelector('#drawer').children].map((n) => ({
  name: n.className.split(' ').pop(),
  opacity: getComputedStyle(n).opacity,
  held: n.getAnimations().length,
}))"""
PANEL_STILL = """() => [...document.querySelector('#drawer').children].every(
  (n) => n.getAnimations().every((a) => a.playState === 'finished'))"""


def panel_shows(page):
    """Once no animation runs: each child of the panel is fully there, with no animation."""
    page.wait_for_function(PANEL_STILL)
    seen = page.evaluate(PANEL_SEEN)
    assert seen
    assert [s for s in seen if s["opacity"] != "1" or s["held"]] == [], seen


def test_the_panel_keeps_its_content_after_make_kit_and_back(browser, sender):
    with open_tab(browser, sender.url) as page:
        panel = open_share(page, sender)
        tick(panel, "review")
        for _ in range(2):
            make_kit(page, panel)
            expect(panel.get_by_role("button", name="Back", exact=True)).to_be_visible()
            panel_shows(page)
            panel.get_by_role("button", name="Back", exact=True).click()
            expect(panel.get_by_role("button", name="Make Kit")).to_be_visible()
            panel_shows(page)
            expect(panel.get_by_role("checkbox", name=re.compile("^review"))).to_be_checked()


def make_long_list(root, monkeypatch):
    """Sandbox A with 40 more personal skills: a list longer than the panel."""
    made = make_sandbox_a(root, monkeypatch)
    for at in range(40):
        name = f"long-{at:02d}"
        write_skill(
            made[0] / ".claude/skills" / name,
            {"SKILL.md": f"---\nname: {name}\ndescription: Step {at}.\n---\n"},
        )
    return made


@pytest.fixture
def long_list(tmp_path, monkeypatch):
    with sandbox_page(make_long_list, tmp_path / "long", monkeypatch) as served:
        yield served


# The panel, its scroller (the floating panel scrolls as a whole, the drawer its body), the
# foot, and `target` (a selector in the panel, or ":focus"), read at once. `end` scrolls the
# scroller to its end first.
FOOT_BOXES = """([target, end]) => {
  const panel = document.querySelector('#drawer');
  const floating = panel.classList.contains('floating');
  const scroller = floating ? panel : panel.querySelector(':scope > .body');
  if (end) scroller.scrollTop = scroller.scrollHeight;
  const foot = panel.querySelector('.share-foot');
  const node = target === ':focus' ? document.activeElement : panel.querySelector(target);
  const box = (n) => {
    const r = n.getBoundingClientRect();
    return { top: r.top, bottom: r.bottom, left: r.left, right: r.right, height: r.height };
  };
  return {
    panel: box(panel), foot: box(foot), target: box(node), window: [innerWidth, innerHeight],
    top: scroller.scrollTop, end: scroller.scrollHeight - scroller.clientHeight,
    floating, focused: node.textContent,
    footColor: getComputedStyle(foot).backgroundColor,
    panelColor: getComputedStyle(panel).backgroundColor,
  };
}"""


# No motion runs on the page: the drawer has slid in.
ALL_STILL = "() => document.getAnimations().every((a) => a.playState !== 'running')"


def in_view(seen: dict) -> bool:
    """The target is inside the panel's visible box and the window."""
    t, p = seen["target"], seen["panel"]
    width, height = seen["window"]
    inside = t["top"] >= p["top"] and t["bottom"] <= p["bottom"]
    return inside and t["top"] >= 0 and t["bottom"] <= height and t["right"] <= width


def opaque(color: str) -> bool:
    """A computed colour with no transparency."""
    return color.startswith("rgb(") or color.endswith(", 1)")


@pytest.mark.parametrize("width", [1280, 390])
def test_make_kit_stays_in_view_in_a_long_list(browser, long_list, width):
    """40 skills more than the panel holds: Make Kit is in view without scrolling, a row reached
    by Tab is never under it, and the last row clears it at the end. Its foot is opaque, in the
    panel's background, and Make Kit, Back keep the panel's content shown (as #367 left it)."""
    with open_tab(browser, long_list.url) as page:
        page.set_viewport_size({"width": width, "height": 800})
        pick_page_project(page, long_list, "website")
        panel = open_share(page, long_list, None)
        make = panel.get_by_role("button", name="Make Kit")
        expect(make).to_be_visible()
        panel_shows(page)
        page.wait_for_function(ALL_STILL)
        seen = page.evaluate(FOOT_BOXES, [".share-make", False])
        assert seen["floating"] == (width == 1280), seen
        assert seen["top"] == 0 and seen["end"] > 0, seen
        assert in_view(seen), seen
        assert opaque(seen["footColor"]) and seen["footColor"] == seen["panelColor"], seen
        ticks = panel.locator(".picks > [role='checkbox']")
        count = ticks.count()
        assert count > 40
        ticks.first.focus()
        page.keyboard.press("Space")
        expect(ticks.first).to_be_checked()
        assert page.evaluate(FOOT_BOXES, [".picks", False])["top"] == 0
        for at in range(1, count):
            page.keyboard.press(tab_key(page))
            if at >= count - 5:
                seen = page.evaluate(FOOT_BOXES, [":focus", False])
                assert seen["focused"] == ticks.nth(at).text_content(), seen
                assert seen["target"]["bottom"] <= seen["foot"]["top"] + 0.5, seen
        seen = page.evaluate(FOOT_BOXES, [".picks > :last-child", True])
        assert seen["top"] >= seen["end"] - 1, seen
        assert seen["target"]["bottom"] <= seen["foot"]["top"] + 0.5, seen
        # A public skill too, so the Kit is made.
        tick(panel, "review")
        make_kit(page, panel)
        expect(panel.get_by_role("button", name="Back", exact=True)).to_be_visible()
        panel_shows(page)
        panel.get_by_role("button", name="Back", exact=True).click()
        expect(make).to_be_visible()
        panel_shows(page)
        expect(panel.get_by_role("heading", name="Share setup")).to_be_visible()
        expect(ticks.first).to_be_visible()
        expect(panel.get_by_role("checkbox", name=re.compile("^review"))).to_be_checked()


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


# --- A Kit with files -----------------------------------------------------------------------------
# A as above, with lint changed by hand and a skill `tok` whose notes hold a token: lint and the
# private skill go as files, tok is left out. B as it is: its lint is its own.

LINT_TEXT = "---\nname: lint\ndescription: Lint the code.\n---\nRun lint, then fix it.\n"
TOKEN_NOTE = "ghp_" + "b" * 36 + "\n"


def make_mixed(root: Path, monkeypatch):
    made = make_sandbox_a(root, monkeypatch)
    skills = made[0] / ".claude/skills"
    (skills / "lint/SKILL.md").write_text(LINT_TEXT)
    write_skill(skills / "tok", {"SKILL.md": "---\nname: tok\n---\nHi.\n", "notes.md": TOKEN_NOTE})
    return made


@pytest.fixture
def mixed(tmp_path, monkeypatch):
    with sandbox_page(make_mixed, tmp_path / "a", monkeypatch) as served:
        yield served


def include_files(page, panel):
    """Website's review, lint, the private skill and tok ticked; Include files on: the answer."""
    for name in ("review", "lint", PRIVATE_SKILL, "tok"):
        tick(panel, name)
    make_kit(page, panel)
    switch = panel.get_by_role("switch", name="Include files")
    expect(switch).to_have_attribute("aria-checked", "false")
    with page.expect_response(lambda r: r.url.endswith(EXPORT)) as answer:
        switch.click()
    expect(switch).to_have_attribute("aria-checked", "true")
    expect(panel.locator(".kit-list.kit-wait")).to_have_count(0)
    return answer.value


def test_include_files_packs_an_own_skill_and_leaves_a_secret_out(browser, mixed, tmp_path):
    with open_tab(browser, mixed.url) as page:
        sent = exports(page)
        panel = open_share(page, mixed)
        made = include_files(page, panel)
        expect(panel.get_by_role("textbox", name="Name")).to_have_value("website")
        # The request: the ids, the switch and the name; nothing else.
        body = sent[-1].post_data_json
        assert set(body) == {"project", "client", "items", "with_files", "name"}
        assert body["with_files"] is True and body["name"] == "website"
        assert all(re.fullmatch("[0-9a-f]{16}", i) for i in body["items"])
        expect(note(panel)).to_have_text("3 ready · 1 left out")
        expect(panel.locator(".add-group")).to_have_text(
            ["Left out · 1", "Files included · 2", "In file · 1"]
        )
        packed = listed(panel, "Files included")
        expect(packed).to_have_count(2)
        expect(packed.nth(0)).to_contain_text("lint")
        expect(packed.nth(0)).to_contain_text("Skill · 1 file")
        expect(packed.nth(1)).to_contain_text(PRIVATE_SKILL)
        left = listed(panel, "Left out")
        expect(left).to_have_count(1)
        expect(left.first).to_contain_text("tok")
        expect(left.first).to_contain_text("Skill · May hold a secret")
        # What leaves the computer, read before the download: the private skill's text as written.
        text = (mixed.home / ".claude/skills" / PRIVATE_SKILL / "SKILL.md").read_text()
        packed.nth(1).get_by_text("Details", exact=True).click()
        expect(packed.nth(1).locator("pre")).to_have_text(text)
        expect(packed.nth(1)).to_contain_text(f"SKILL.md · {len(text.encode())} B")
        panel.get_by_text("Technical details").click()
        expect(panel.locator(".tech")).to_contain_text("kitden-kit-website.json")
        # Saved by the browser: the route's text, byte for byte, named from the Kit.
        with page.expect_download() as saving:
            panel.get_by_role("button", name="Download", exact=True).click()
        assert saving.value.suggested_filename == "kitden-kit-website.json"
        saved = tmp_path / "saved.json"
        saving.value.save_as(saved)
        kit = made.json()["kit"]
        assert saved.read_bytes() == kit.encode()
        assert TOKEN_NOTE.strip() not in kit
        assert json.loads(kit)["name"] == "website"
        # Back, then Make Kit: the review starts with the switch off again.
        panel.get_by_role("button", name="Back", exact=True).click()
        make_kit(page, panel)
        expect(panel.get_by_role("switch", name="Include files")).to_have_attribute(
            "aria-checked", "false"
        )
        assert "with_files" not in sent[-1].post_data_json


LINK = "/api/kits/link"
GIST_LINK = "https://gist.github.com/someone/0123456789abcdef0123"
REVISION = "a" * 40
NO_SCOPE = "echo 'This command requires the gist scope.' >&2; exit 1"


@pytest.fixture
def linker(tmp_path, monkeypatch):
    """Sandbox A with a fake `gh` (fake_gh, in tmp_path) as the page's `find` finds it."""
    monkeypatch.setenv("GH_CONFIG_DIR", str(tmp_path / "gh-config"))
    ran = tmp_path / "fake"
    script = fake_gh(ran, NO_SCOPE)
    find = lambda name, home: str(script) if name == "gh" else None  # noqa: E731
    with sandbox_page(make_sandbox_a, tmp_path / "a", monkeypatch, find=find) as served:
        served.ran = ran
        yield served


@contextlib.contextmanager
def clipboard_tab(browser, url: str):
    """A tab whose clipboard the test can read: Chromium grants reading and writing, WebKit
    reading only (it writes on a press). Firefox grants neither: it gets a stand-in for writeText
    that keeps the text, and the test reads that."""
    context = browser.new_context(viewport={"width": 1280, "height": 800})
    grants = {"chromium": ["clipboard-read", "clipboard-write"], "webkit": ["clipboard-read"]}
    granted = browser.browser_type.name in grants
    if granted:
        context.grant_permissions(grants[browser.browser_type.name])
    else:
        context.add_init_script(
            "navigator.clipboard.writeText = async (t) => { window.copiedText = t; };"
        )
    tab, errors = new_tab(context, url)
    tab.copied = lambda: tab.evaluate(
        "navigator.clipboard.readText()" if granted else "window.copiedText"
    )
    # A refusal on purpose is logged by Chromium and WebKit (refusing_tab): listed, not failed.
    tab.refused = []
    tab.on("response", lambda r: r.status >= 400 and tab.refused.append((r.url, r.status)))
    yield tab
    context.close()
    own = [e for e in errors if not e.startswith("Failed to load resource:")]
    if own:
        pytest.fail("The page had errors:\n" + "\n".join(own))


def test_share_link_copies_a_gist_address_or_says_why(browser, linker):
    with clipboard_tab(browser, linker.url) as page:
        panel = open_share(page, linker)
        tick(panel, "review")
        kit = make_kit(page, panel).json()["kit"]
        share = panel.get_by_role("button", name="Share link", exact=True)
        expect(share).to_be_visible()
        fact = panel.get_by_text(
            "Saves to your GitHub account. Anyone with the link can read it.", exact=True
        )
        expect(fact).to_be_visible()
        said = panel.locator(".kit-say[aria-live]")
        # No gist scope: one fact line, the command behind Details; the file still downloads.
        with page.expect_request(lambda r: r.url.endswith(LINK)) as asked:
            share.click()
        assert asked.value.post_data_json == {"text": kit}
        expect(said).to_have_text("The GitHub CLI cannot make gists yet.")
        expect(panel.get_by_role("button", name="Copy again")).to_be_hidden()
        panel.locator(".kit-check .kit-more > summary").click()
        expect(panel.locator(".kit-check .kit-more .mono")).to_have_text(
            "gh auth refresh -h github.com -s gist"
        )
        expect(panel.get_by_role("button", name="Download", exact=True)).to_be_visible()
        assert (linker.ran / "stdin").read_bytes() == kit.encode()
        # Signed in with the scope: the link to the revision is made and copied.
        fake_gh(linker.ran, f'echo "{GIST_LINK}"')
        with page.expect_response(lambda r: r.url.endswith(LINK)) as answer:
            share.click()
        assert answer.value.json() == {"link": f"{GIST_LINK}/{REVISION}"}
        expect(said).to_have_text("Link copied")
        assert page.copied() == f"{GIST_LINK}/{REVISION}"
        expect(panel.get_by_role("button", name="Copy again")).to_be_visible()
        opens = panel.get_by_role("link", name="Open on GitHub")
        expect(opens).to_have_attribute("href", f"{GIST_LINK}/{REVISION}")
        expect(opens).to_have_attribute("target", "_blank")
        expect(fact).to_be_visible()
        panel.locator(".kit-check .kit-more > summary").click()
        expect(panel.locator(".kit-check .kit-more .mono")).to_have_text(f"{GIST_LINK}/{REVISION}")
        panel.get_by_role("button", name="Copy again").click()
        expect(said).to_have_text("Link copied")
        assert [(url.endswith(LINK), status) for url, status in page.refused] == [(True, 409)]
        assert "gist create" in " ".join((linker.ran / "args").read_text().split("\0"))


def test_a_kit_with_files_adds_a_skill_and_undo_takes_it_away(browser, mixed, recipient, tmp_path):
    saved = tmp_path / "download" / "kitden-kit-website.json"
    saved.parent.mkdir()
    with open_tab(browser, mixed.url) as page:
        panel = open_share(page, mixed)
        include_files(page, panel)
        with page.expect_download() as saving:
            panel.get_by_role("button", name="Download", exact=True).click()
        saving.value.save_as(saved)
    skills = recipient.home / "work/api/.agents/skills"
    before = files_of(skills)
    text = (mixed.home / ".claude/skills" / PRIVATE_SKILL / "SKILL.md").read_text()
    with open_tab(browser, recipient.url) as page:
        checks = resolves(page)
        page.get_by_role("link", name="Library", exact=True).click()
        pick_page_project(page, recipient, "api")
        panel = open_add(page)
        pick_file(page, panel, saved)
        with page.expect_response(lambda r: r.url.endswith(COMPARE)):
            panel.get_by_role("group", name="Client").get_by_role("button", name="Codex").click()
        expect(panel.locator(".kit-list.kit-wait")).to_have_count(0)
        expect(panel.locator("header p.muted")).to_have_text("website")
        mine = kit_row(panel, PRIVATE_SKILL)
        expect(mine.locator(".st")).to_have_text("Missing")
        expect(kit_tick(panel, PRIVATE_SKILL)).to_be_visible()
        expect(kit_row(panel, "lint").locator(".st")).to_have_text("Yours differs")
        expect(kit_tick(panel, "lint")).to_have_count(0)
        # A skill the file carries is checked at once, offline: no notice, no GitHub words.
        kit_tick(panel, PRIVATE_SKILL).click()
        with page.expect_response(lambda r: r.url.endswith(RESOLVE)):
            panel.get_by_role("button", name="Check selected sources").click()
        expect(mine.locator(".st")).to_have_text("Checked")
        expect(panel.get_by_text("Kitden will contact GitHub", exact=False)).to_have_count(0)
        expect(panel.locator(".kit-check details.tech")).to_have_count(0)
        expect(panel.get_by_role("button", name="Check", exact=True)).to_be_hidden()
        assert len(checks) == 1 and checks[0].post_data_json["rows"] == [3]
        mine.get_by_text("Details", exact=True).click()
        expect(mine).to_contain_text("Kit file")
        expect(mine.locator("pre")).to_have_text(text)
        expect(mine.get_by_role("link", name="Open on GitHub")).to_have_count(0)
        # Preview, Apply: the skill is added; compared again, its files are here.
        with page.expect_response(lambda r: r.url.endswith("/api/batch/preview")):
            panel.get_by_role("button", name="Preview selected").click()
        dock = page.locator("#dock")
        expect(dock).to_contain_text(f"Add {PRIVATE_SKILL} to Codex in api")
        with page.expect_response(lambda r: r.url.endswith("/apply")):
            dock.get_by_role("button", name="Apply", exact=True).click()
        expect(dock.get_by_role("button", name="Undo", exact=True)).to_be_visible()
        assert (skills / PRIVATE_SKILL / "SKILL.md").read_text() == text
        with page.expect_response(lambda r: r.url.endswith(COMPARE)):
            panel.get_by_role("button", name="Compare again").click()
        expect(kit_row(panel, PRIVATE_SKILL).locator(".st")).to_have_text("Same files")
        panel.get_by_role("button", name="Close").click()
        # Undo from Changes: the client folder is as it was, byte for byte.
        page.get_by_role("link", name="Changes", exact=True).click()
        undo = page.get_by_role("listitem").filter(has_text=PRIVATE_SKILL)
        with page.expect_response(lambda r: r.url.endswith("/undo")):
            undo.get_by_role("button", name="Undo", exact=True).click()
        wait_until(lambda: files_of(skills) == before, 15)
    assert files_of(skills) == before


FETCH = "/api/kits/fetch"
GIST_ID = "0123456789abcdef0123"
GIST_RAW = f"https://gist.githubusercontent.com/someone/{GIST_ID}/raw/{REVISION}/kitden-kit.json"


@pytest.fixture
def link_recipient(tmp_path, monkeypatch):
    """Sandbox B; a Kit link's file is read from `served.gists` (address to bytes), and each
    address asked is listed in `served.asked`. Nothing goes to the network."""
    gists: dict[str, bytes] = {}
    asked: list[str] = []

    def get(address: str) -> bytes:
        asked.append(address)
        if address not in gists:
            raise kit_link.Status(404)
        return gists[address]

    with sandbox_page(make_sandbox_b, tmp_path / "b", monkeypatch, get_link=get) as served:
        served.gists, served.asked = gists, asked
        yield served


def test_a_gist_link_from_the_start_address_waits_for_open(
    browser, mixed, link_recipient, tmp_path
):
    # L109's file, as the sender downloads it, is the gist's file at its revision.
    saved = tmp_path / "download" / "kitden-kit-website.json"
    saved.parent.mkdir()
    with open_tab(browser, mixed.url) as page:
        panel = open_share(page, mixed)
        include_files(page, panel)
        with page.expect_download() as saving:
            panel.get_by_role("button", name="Download", exact=True).click()
        saving.value.save_as(saved)
    link_recipient.gists[GIST_RAW] = saved.read_bytes()
    link = f"https://gist.github.com/someone/{GIST_ID}/{REVISION}"
    # As `kitden open <link>` opens it: the start link, through its redirect, with the fragment.
    context = browser.new_context(viewport={"width": 1280, "height": 800})
    fetches: list = []
    context.on("request", lambda r: r.url.endswith(FETCH) and fetches.append(r))
    page, errors = new_tab(context, f"{link_recipient.url}#kit=someone/{GIST_ID}/{REVISION}")
    try:
        panel = page.locator("#drawer")
        expect(panel.get_by_role("heading", name="Compare a Kit")).to_be_visible()
        field = panel.get_by_role("textbox", name="Kit link")
        expect(field).to_have_value(link)
        expect(page.get_by_role("link", name="Library", exact=True)).to_have_attribute(
            "aria-current", "page"
        )
        assert GIST_ID not in page.url
        # Nothing is read before Open, also once the project and the client are picked.
        pick_project(panel, "api")
        panel.get_by_role("group", name="Client").get_by_role("button", name="Codex").click()
        assert fetches == [] and link_recipient.asked == []
        with (
            page.expect_response(lambda r: r.url.endswith(COMPARE)),
            page.expect_response(lambda r: r.url.endswith(FETCH)) as fetched,
        ):
            panel.get_by_role("button", name="Open", exact=True).click()
        assert fetched.value.request.post_data_json == {"link": link}
        assert link_recipient.asked == [GIST_RAW]
        # The same rows as L109.
        expect(panel.locator(".kit-list.kit-wait")).to_have_count(0)
        expect(panel.locator("header p.muted")).to_have_text("website")
        expect(kit_row(panel, PRIVATE_SKILL).locator(".st")).to_have_text("Missing")
        expect(kit_tick(panel, PRIVATE_SKILL)).to_be_visible()
        expect(kit_row(panel, "lint").locator(".st")).to_have_text("Yours differs")
        expect(kit_tick(panel, "lint")).to_have_count(0)
        # Open is off only while its read runs.
        expect(panel.get_by_role("button", name="Open", exact=True)).to_be_enabled()
        assert len(fetches) == 1
        assert GIST_ID not in page.url
        # An edit of the link drops the rows and the name at once; nothing is read before Open.
        field.fill(f"https://gist.github.com/someone/{GIST_ID}")
        expect(kit_row(panel, PRIVATE_SKILL)).to_have_count(0)
        expect(panel.locator("header p.muted")).to_be_hidden()
        assert len(fetches) == 1
        # A Kit link put in the address later leaves it at once and waits in the field too.
        page.evaluate(f"location.hash = '#kit=someone/{GIST_ID}'")
        expect(page).to_have_url(re.compile(r"#library$"))
        expect(panel.get_by_role("textbox", name="Kit link")).to_have_value(
            f"https://gist.github.com/someone/{GIST_ID}"
        )
        assert len(fetches) == 1 and link_recipient.asked == [GIST_RAW]
    finally:
        context.close()
    if errors:
        pytest.fail("The page had errors:\n" + "\n".join(errors))


def test_a_link_put_in_the_address_while_the_page_starts_wins(browser, link_recipient):
    # The start read of /api/about is held, so the page is still starting when B is put in.
    context = browser.new_context(viewport={"width": 1280, "height": 800})
    held: list = []
    context.route("**/api/about", lambda route: held.append(route))
    fetches: list = []
    context.on("request", lambda r: r.url.endswith(FETCH) and fetches.append(r))
    other = "f" * 32
    page, errors = new_tab(context, f"{link_recipient.url}#kit=someone/{GIST_ID}")
    try:
        deadline = time.monotonic() + 15
        while not held:  # Playwright hands over the held request while it waits
            assert time.monotonic() < deadline, "the page did not ask /api/about"
            page.wait_for_timeout(50)
        # One change of the address: the browser sends popstate and hashchange.
        page.evaluate(f"location.hash = '#kit=other/{other}'")
        expect(page).to_have_url(re.compile(r"#library$"))
        held[0].continue_()
        panel = page.locator("#drawer")
        field = panel.get_by_role("textbox", name="Kit link")
        expect(field).to_have_value(f"https://gist.github.com/other/{other}")
        expect(page).to_have_url(re.compile(r"#library$"))
        assert fetches == [] and link_recipient.asked == []
    finally:
        context.close()
    if errors:
        pytest.fail("The page had errors:\n" + "\n".join(errors))


# --- Pick missing skills, check their sources, add them through the tray --------------------------
# The sample served as `kitden open` serves a home (the `sample` fixture: offline stand-ins and the
# network guard), with GitHub answering from a table at fixed commits. The Kit is compared with
# Codex in atlas, whose skills folder (.agents/skills) is there already.

RESOLVE = "/api/kits/resolve"
KIT_REPO = "acme/kit-skills"
KIT_SHA = "a" * 40
GONE_SHA = "c" * 40
TIDY_TEXT = "---\nname: tidy\ndescription: Tidy files.\n---\nRead before editing.\n"
# Longer than the 20000 characters the page is given: the panel says it shows only the start.
FMT_TEXT = "---\nname: fmt\ndescription: Format files.\n---\n" + "Format each file.\n" * 1300
GITHUB_FILES = {
    "skills/tidy/SKILL.md": TIDY_TEXT,
    "skills/fmt/SKILL.md": FMT_TEXT,
    "skills/fmt/run.sh": "#!/bin/sh\necho fmt\n",
}
SKILLS = ".agents/skills"
# A tidy of the person's own, in another client's folder that reads the same project.
OTHER_TIDY = "---\nname: tidy\ndescription: Mine.\n---\nMine.\n"


def kit_skill(name: str, commit: str = KIT_SHA) -> dict:
    return {
        "kind": "skill",
        "name": name,
        "repo": KIT_REPO,
        "commit": commit,
        "path": f"skills/{name}",
    }


ADD_KIT = {
    "version": 1,
    "items": [
        kit_skill("tidy"),
        kit_skill("fmt"),
        {"kind": "plugin", "name": "team-tools", "repo": "demo-owner/team-tools"},
        {"kind": "mcp", "registry": "org.example/reviews"},
    ],
}


def github_table() -> dict:
    """GitHub at KIT_SHA, the tests/unit/test_discovery.py way: exact addresses only."""
    from tests.unit.test_discovery import archive, blob_node

    table = {
        f"https://api.github.com/repos/{KIT_REPO}/git/trees/{KIT_SHA}?recursive=1": json.dumps(
            {"tree": [blob_node(p, t) for p, t in GITHUB_FILES.items()]}
        ).encode(),
        f"https://codeload.github.com/{KIT_REPO}/zip/{KIT_SHA}": archive(
            {f"kit-skills-{KIT_SHA}/{p}": t for p, t in GITHUB_FILES.items()}
        ),
    }
    for path, text in GITHUB_FILES.items():
        table[discovery.raw_url(KIT_REPO, KIT_SHA, path)] = text.encode()
    return table


@pytest.fixture
def kit_site(sample, monkeypatch, tmp_path):
    """The sample with GitHub's table: every address the server asks for goes in `seen`."""
    table = github_table()
    seen: list[str] = []

    def fetch(url):
        if "github" in url:
            seen.append(url)
            if url in table:
                return table[url]
            from tests.unit.test_discovery import not_found

            raise not_found(url)
        return canned_download(url)

    monkeypatch.setattr(discovery, "download", fetch)
    # The sample's broken Cursor file is in another project (website): it does not stop an add.
    path = tmp_path / "download" / "kitden-kit.json"
    path.parent.mkdir()
    path.write_text(json.dumps(ADD_KIT, indent=2))
    return SimpleNamespace(home=sample.home, url=sample.url, seen=seen, kit=path, tmp=tmp_path)


@contextlib.contextmanager
def kit_tab(browser, site, answers: tuple[int, ...] = ()):
    """A 1280 by 800 tab on the Kit site, once the page read the setup. Any console or page
    error fails the test, except the browser's own line for an answer with a status in
    `answers` (an Apply the server refused or put back answers 409 or 500)."""
    context = browser.new_context(viewport={"width": 1280, "height": 800})
    page, errors = new_tab(context, site.url)
    try:
        with page.expect_response(lambda r: "/api/overview" in r.url, timeout=15000):
            page.locator("#rescan").click()
        yield page
    finally:
        context.close()
    allowed = [f"the server responded with a status of {code} " for code in answers]
    left = [e for e in errors if not any(a in e for a in allowed)]
    if left:
        pytest.fail("The page had errors:\n" + "\n".join(left))


def github_asks(*names: str) -> set[str]:
    """The addresses a check of these skills asks GitHub for: the file list at the commit and
    each of their files (no archive: none of them is at the repository's root)."""
    asks = {f"https://api.github.com/repos/{KIT_REPO}/git/trees/{KIT_SHA}?recursive=1"}
    for path in GITHUB_FILES:
        if any(path.startswith(f"skills/{name}/") for name in names):
            asks.add(discovery.raw_url(KIT_REPO, KIT_SHA, path))
    return asks


def project_id(page, site, name: str) -> str:
    projects = page.request.get(f"{origin(site)}/api/projects").json()
    return next(p["id"] for p in projects if p["path"].endswith(f"/{name}"))


def watch_dock(page) -> None:
    """Every text the dock shows from now on, kept in the page (window.dockWords)."""
    page.evaluate(
        """() => {
            const dock = document.querySelector('#dock');
            window.dockWords = [dock.textContent];
            new MutationObserver(() => window.dockWords.push(dock.textContent))
                .observe(dock, { childList: true, subtree: true, characterData: true });
        }"""
    )


def tab_key(page) -> str:
    """Tab to the next button: WebKit on a Mac, as Safari, uses Option+Tab (tab_to)."""
    return "Alt+Tab" if page.context.browser.browser_type.name == "webkit" else "Tab"


def tree(home: Path) -> dict:
    """Every path under the home outside Kitden's own folder: folders, links and file bytes."""
    own = data_dir(home)
    out = {}
    for p in sorted(home.rglob("*")):
        if p == own or own in p.parents:
            continue
        key = p.relative_to(home).as_posix()
        if p.is_symlink():
            out[key] = ("link", str(p.readlink()))
        elif p.is_dir():
            out[key] = ("dir",)
        else:
            out[key] = ("file", p.read_bytes())
    return out


def resolves(page) -> list:
    """Every source check the page asks for, as it goes."""
    requests: list = []
    page.on("request", lambda r: r.url.endswith(RESOLVE) and requests.append(r))
    return requests


def open_kit(page, path: Path, project: str = "atlas", client: str = "Codex"):
    """The Kit compared with `client` in `project`, its rows in."""
    panel = open_add(page)
    pick_file(page, panel, path)
    pick_project(panel, project)
    with page.expect_response(lambda r: r.url.endswith(COMPARE)):
        panel.get_by_role("group", name="Client").get_by_role("button", name=client).click()
    expect(panel.locator(".kit-list.kit-wait")).to_have_count(0)
    return panel


def kit_tick(panel, name: str):
    return panel.get_by_role("checkbox", name=name, exact=True)


def check_sources(page, panel):
    """Check selected sources, then the yes after the notice: the resolve answer."""
    panel.get_by_role("button", name="Check selected sources").click()
    expect(
        panel.get_by_text("Kitden will contact GitHub to check the selected public revisions.")
    ).to_be_visible()
    with page.expect_response(lambda r: r.url.endswith(RESOLVE)) as answer:
        panel.get_by_role("button", name="Check", exact=True).click()
    expect(panel.get_by_role("button", name="Check", exact=True)).to_be_hidden()
    return answer.value


def kit_row(panel, name: str):
    return rows(panel).filter(
        has=panel.page.locator("b", has_text=re.compile(rf"^{re.escape(name)}$"))
    )


def checked_and_previewed(page, site):
    """Compare, tick tidy and fmt, check, preview: the panel and the dock."""
    panel = open_kit(page, site.kit)
    kit_tick(panel, "tidy").click()
    kit_tick(panel, "fmt").click()
    check_sources(page, panel)
    with page.expect_response(lambda r: r.url.endswith("/api/batch/preview")):
        panel.get_by_role("button", name="Preview selected").click()
    dock = page.locator("#dock")
    expect(dock).to_contain_text("2 changes in preview")
    return panel, dock


def test_a_checked_kit_previews_in_the_tray_and_cancel_writes_nothing(browser, kit_site):
    before = tree(kit_site.home)
    with kit_tab(browser, kit_site) as page:
        sent = resolves(page)
        panel = open_kit(page, kit_site.kit)
        # Only the two missing skills can be ticked; none is at first; a tick asks nothing.
        expect(panel.get_by_role("checkbox")).to_have_count(2)
        expect(panel.get_by_role("checkbox", checked=True)).to_have_count(0)
        expect(panel.get_by_role("button", name="Check selected sources")).to_be_hidden()
        kit_tick(panel, "tidy").click()
        kit_tick(panel, "fmt").focus()
        kit_tick(panel, "fmt").click()
        expect(kit_tick(panel, "fmt")).to_be_checked()
        # The notice before any request: how many, GitHub, the exact references behind Details.
        panel.get_by_role("button", name="Check selected sources").click()
        expect(panel.get_by_text("2 sources to check.", exact=False)).to_be_visible()
        refs = panel.locator(".kit-check details.tech")
        expect(refs).to_contain_text(KIT_REPO)
        expect(refs).to_contain_text(KIT_SHA)
        expect(refs).to_contain_text("skills/fmt")
        panel.get_by_role("button", name="Cancel", exact=True).click()
        assert sent == [] and kit_site.seen == []
        answer = check_sources(page, panel)
        atlas = project_id(page, kit_site, "atlas")
        assert sent[0].post_data_json == {
            "project": atlas,
            "client": "codex",
            "text": kit_site.kit.read_text(),
            "rows": [1, 2],
        }
        assert [row.get("id", "")[:4] for row in answer.json()["rows"]] == ["kit-", "kit-"], (
            answer.json()
        )
        # Only the two references, at their commit: the file list and their own files.
        assert set(kit_site.seen) == github_asks("tidy", "fmt")
        expect(
            panel.get_by_text(
                "A check shows which files would be added, not whether they are safe."
            )
        ).to_be_visible()
        fmt = kit_row(panel, "fmt")
        expect(fmt.locator(".st")).to_have_text("Checked")
        fmt.get_by_text("Details", exact=True).click()
        expect(fmt).to_contain_text("run.sh · Script")
        expect(fmt).to_contain_text("Only the start of SKILL.md is shown.")
        expect(fmt).to_contain_text("Codex")
        expect(fmt).to_contain_text(f"work/atlas/{SKILLS}/fmt")
        link = fmt.get_by_role("link", name="Open on GitHub")
        expect(link).to_have_attribute(
            "href", f"https://github.com/{KIT_REPO}/tree/{KIT_SHA}/skills/fmt"
        )
        expect(kit_row(panel, "tidy")).not_to_contain_text("Only the start of SKILL.md is shown.")
        # Preview selected: the ordinary tray, with the ids and the project.
        with page.expect_request(lambda r: r.url.endswith("/api/batch/preview")) as asked_tray:
            panel.get_by_role("button", name="Preview selected").click()
        bodies = asked_tray.value.post_data_json["requests"]
        ids = [row["id"] for row in answer.json()["rows"]]
        assert [(b["kind"], b["targets"], b["params"]) for b in bodies] == [
            ("skill.install", [{"client": "codex"}], {"discovery": i, "project": atlas})
            for i in ids
        ]
        dock = page.locator("#dock")
        expect(dock).to_contain_text("2 changes in preview")
        expect(kit_row(panel, "tidy").locator(".st")).to_have_text("In preview")
        dock.get_by_role("button", name="Cancel all").click()
        expect(dock).not_to_contain_text("in preview")
        expect(kit_row(panel, "tidy").locator(".st")).to_have_text("Checked")
        assert len(sent) == 1
    assert tree(kit_site.home) == before


def test_a_kit_add_applies_reads_again_and_undo_restores_the_home(browser, kit_site):
    before = tree(kit_site.home)
    with kit_tab(browser, kit_site) as page:
        panel, dock = checked_and_previewed(page, kit_site)
        # The server reads the setup again before this Apply, while the page waits for it: the
        # bar never says the preview went stale or was lost, and focus stays on the page.
        watch_dock(page)
        # By keys, so focus starts on Apply in every engine (WebKit does not focus a clicked
        # button, as Safari).
        dock.get_by_role("button", name="Apply all").focus()
        with page.expect_response(lambda r: r.url.endswith("/apply")):
            page.keyboard.press("Enter")
        expect(page.get_by_role("button", name="Undo all")).to_be_visible()
        seen = page.evaluate("window.dockWords")
        for words in (
            "Settings changed since this preview",
            "Preview again",
            "Nothing was changed",
            "Could not confirm",
            "Check Changes",
            "Could not prepare",
        ):
            assert not any(words in text for text in seen), (words, seen)
        assert any("Applied" in text for text in seen), seen
        assert page.evaluate("document.activeElement && document.activeElement !== document.body")
        # The page read the setup again: the results went, the rows are older than the setup.
        expect(panel.locator(".kit-note")).to_have_text("Your setup was read again.")
        expect(kit_tick(panel, "tidy")).to_be_disabled()
        expect(panel.get_by_role("button", name="Preview selected")).to_be_hidden()
        after = tree(kit_site.home)
        added = {k for k in after if k not in before or after[k] != before[k]}
        assert added == {
            f"work/atlas/{SKILLS}/tidy",
            f"work/atlas/{SKILLS}/tidy/SKILL.md",
            f"work/atlas/{SKILLS}/fmt",
            f"work/atlas/{SKILLS}/fmt/SKILL.md",
            f"work/atlas/{SKILLS}/fmt/run.sh",
        }
        assert set(before) <= set(after)
        with page.expect_response(lambda r: r.url.endswith(COMPARE)):
            panel.get_by_role("button", name="Compare again").click()
        for name in ("tidy", "fmt"):
            expect(kit_row(panel, name).locator(".st")).to_have_text("Already here")
        expect(panel.get_by_role("checkbox")).to_have_count(0)
        panel.get_by_role("button", name="Close").click()
        # Undo from Changes: the home is as it was, folders included.
        page.get_by_role("link", name="Changes", exact=True).click()
        row = page.get_by_role("listitem").filter(has_text="Added tidy")
        with page.expect_response(lambda r: r.url.endswith("/undo")):
            row.get_by_role("button", name="Undo").click()
        expect(page.locator("#dock .toast")).to_contain_text("The previous settings are back.")
        wait_until(lambda: tree(kit_site.home) == before, 15)
    assert tree(kit_site.home) == before


def test_a_failed_second_step_is_put_back_and_said_as_the_engine_says(
    browser, kit_site, monkeypatch
):
    from kitden.changes import engine

    real = engine.copy_folder

    def second_fails(source, target):
        if Path(target).name == "fmt":
            raise OSError(13, "Permission denied", str(target))
        return real(source, target)

    monkeypatch.setattr(engine, "copy_folder", second_fails)
    before = tree(kit_site.home)
    with kit_tab(browser, kit_site, (500,)) as page:
        _, dock = checked_and_previewed(page, kit_site)
        with page.expect_response(lambda r: r.url.endswith("/apply")) as applied:
            dock.get_by_role("button", name="Apply all").click()
        result = applied.value.json()
        assert result["state"] == "restored"
        assert result["error"].endswith("The original settings were restored.")
        expect(dock).to_contain_text("Nothing was changed")
        expect(dock).to_contain_text("did not go through.")
        expect(dock).to_contain_text("Kitden put the files back.")
        expect(dock.get_by_role("button", name="Try again")).to_be_visible()
    assert tree(kit_site.home) == before


def test_undo_keeps_a_newer_edit_of_the_added_skill(browser, kit_site):
    with kit_tab(browser, kit_site, (409,)) as page:
        _, dock = checked_and_previewed(page, kit_site)
        with page.expect_response(lambda r: r.url.endswith("/apply")):
            dock.get_by_role("button", name="Apply all").click()
        expect(page.get_by_role("button", name="Undo all")).to_be_visible()
        edited = kit_site.home / f"work/atlas/{SKILLS}/tidy/SKILL.md"
        edited.write_text(TIDY_TEXT + "My own line.\n")
        with page.expect_response(lambda r: r.url.endswith("/undo")) as undone:
            page.get_by_role("button", name="Undo all").click()
        assert undone.value.json()["state"] == "undo_blocked"
        expect(page.locator("#dock .toast")).to_contain_text("Undo stopped: ")
    assert edited.read_text() == TIDY_TEXT + "My own line.\n"


def test_the_demo_never_checks_a_source(page, kit_file):
    sent = resolves(page)
    panel = open_add(page)
    pick_file(page, panel, kit_file)
    pick_project(panel, "atlas")
    expect(rows(panel)).to_have_count(len(ROWS))
    rows(panel).first.focus()
    expect(panel.get_by_role("checkbox")).to_have_count(0)
    expect(panel.get_by_role("button", name="Check selected sources")).to_have_count(0)
    expect(panel).not_to_contain_text("GitHub")
    assert sent == []


def test_an_occupied_tray_is_kept_and_the_kit_waits_for_it(browser, kit_site):
    with kit_tab(browser, kit_site) as page:
        sent = resolves(page)
        panel = open_add(page)
        # An unrelated change in the tray first: an add from this computer's list.
        panel.locator(".add-list .res").first.click()
        dock = page.locator("#dock")
        expect(dock.get_by_role("button", name="Apply")).to_be_visible()
        title = dock.locator("b").first.inner_text()
        pick_file(page, panel, kit_site.kit)
        pick_project(panel, "atlas")
        with page.expect_response(lambda r: r.url.endswith(COMPARE)):
            panel.get_by_role("group", name="Client").get_by_role("button", name="Codex").click()
        kit_tick(panel, "tidy").click()
        expect(panel.get_by_text("Apply or cancel the changes in preview first.")).to_be_visible()
        expect(panel.get_by_role("button", name="Check selected sources")).to_be_hidden()
        assert sent == []
        expect(dock.locator("b").first).to_have_text(title)
        # Cleared: the check can go.
        dock.get_by_role("button", name="Cancel").click()
        expect(panel.get_by_role("button", name="Check selected sources")).to_be_visible()
        expect(panel.get_by_text("Apply or cancel the changes in preview first.")).to_have_count(0)
        check_sources(page, panel)
        expect(kit_row(panel, "tidy").locator(".st")).to_have_text("Checked")
        expect(panel.get_by_role("button", name="Preview selected")).to_be_enabled()


def test_a_failed_row_beside_a_passed_one_waits_to_be_unticked(browser, kit_site):
    doc = json.loads(kit_site.kit.read_text())
    doc["items"][1] = kit_skill("fmt", GONE_SHA)
    kit_site.kit.write_text(json.dumps(doc))
    with kit_tab(browser, kit_site) as page:
        sent = resolves(page)
        panel = open_kit(page, kit_site.kit)
        kit_tick(panel, "tidy").click()
        kit_tick(panel, "fmt").click()
        answer = check_sources(page, panel)
        reason = answer.json()["rows"][1]["reason"]
        assert reason == "GitHub has no public copy of this skill at this commit."
        expect(kit_row(panel, "fmt")).to_contain_text(reason)
        expect(kit_row(panel, "tidy").locator(".st")).to_have_text("Checked")
        expect(panel.get_by_role("button", name="Preview selected")).to_be_disabled()
        # Unticked, the rest is checked again (from Kitden's copy) and can be previewed.
        kit_tick(panel, "fmt").click()
        expect(kit_row(panel, "fmt")).not_to_contain_text(reason)
        check_sources(page, panel)
        assert sent[-1].post_data_json["rows"] == [1]
        with page.expect_request(lambda r: r.url.endswith("/api/batch/preview")) as asked_tray:
            panel.get_by_role("button", name="Preview selected").click()
        assert len(asked_tray.value.post_data_json["requests"]) == 1
        expect(page.locator("#dock")).to_contain_text("Add tidy to Codex")


def test_a_rescan_after_the_check_drops_the_results(browser, kit_site):
    with kit_tab(browser, kit_site) as page:
        panel = open_kit(page, kit_site.kit)
        kit_tick(panel, "tidy").click()
        check_sources(page, panel)
        expect(kit_row(panel, "tidy").locator(".st")).to_have_text("Checked")
        with page.expect_response(lambda r: "/api/overview" in r.url, timeout=15000):
            page.locator("#rescan").click()
        expect(panel.locator(".kit-note")).to_have_text("Your setup was read again.")
        expect(kit_row(panel, "tidy").locator(".st")).to_have_text("Missing")
        expect(panel.get_by_role("button", name="Preview selected")).to_be_hidden()
        expect(kit_tick(panel, "tidy")).to_be_disabled()
        expect(kit_tick(panel, "tidy")).to_be_checked()
        with page.expect_response(lambda r: r.url.endswith(COMPARE)):
            panel.get_by_role("button", name="Compare again").click()
        expect(kit_tick(panel, "tidy")).to_be_checked()
        expect(panel.get_by_role("button", name="Check selected sources")).to_be_visible()


def test_keys_only_tick_check_preview_and_cancel(browser, kit_site):
    with kit_tab(browser, kit_site) as page:
        panel = open_kit(page, kit_site.kit)
        kit_tick(panel, "tidy").focus()
        page.keyboard.press("Space")
        expect(kit_tick(panel, "tidy")).to_be_checked()
        tab_to(page, "a.textContent === 'Check selected sources'")
        page.keyboard.press("Enter")
        expect(page.locator(":focus")).to_have_text("Check")
        page.keyboard.press(tab_key(page))
        expect(page.locator(":focus")).to_have_text("Cancel")
        page.keyboard.press("Enter")
        expect(page.locator(":focus")).to_have_text("Check selected sources")
        page.keyboard.press("Enter")
        with page.expect_response(lambda r: r.url.endswith(RESOLVE)):
            page.keyboard.press("Enter")
        expect(page.locator(":focus")).to_have_text("Preview selected")
        with page.expect_response(lambda r: r.url.endswith("/api/batch/preview")):
            page.keyboard.press("Enter")
        expect(page.locator(":focus")).to_have_text("Apply")
        page.keyboard.press(f"Shift+{tab_key(page)}")
        expect(page.locator(":focus")).to_have_text("Cancel")
        page.keyboard.press("Enter")
        expect(page.locator("#dock")).not_to_contain_text("Add tidy")
        expect(kit_row(panel, "tidy").locator(".st")).to_have_text("Checked")
        # Escape closes the panel, as everywhere in it.
        page.keyboard.press("Escape")
        expect(page.get_by_role("heading", name="Compare a Kit")).to_have_count(0)


def test_a_mixed_kit_lets_only_its_missing_skills_be_ticked(browser, kit_site):
    home = kit_site.home
    # A matching skill: the local api-style is the same as its public copy Kitden holds.
    local = home / "work/atlas" / SKILLS / "api-style"
    cache = discovery.Discovery(home)._cache_folder(KIT_REPO, KIT_SHA, "skills/api-style")
    held = cache / "skills/api-style"
    held.parent.mkdir(parents=True)
    import shutil

    shutil.copytree(local, held)
    # A same-name conflict: a second code-review in atlas, beside the one for all projects.
    (home / "work/atlas" / SKILLS / "code-review").mkdir()
    (home / "work/atlas" / SKILLS / "code-review/SKILL.md").write_text(
        "---\nname: code-review\ndescription: Another review.\n---\nReview.\n"
    )
    doc = json.loads(kit_site.kit.read_text())
    doc["items"] = [
        doc["items"][0],
        doc["items"][1],
        kit_skill("api-style"),
        kit_skill("code-review"),
        *doc["items"][2:],
    ]
    kit_site.kit.write_text(json.dumps(doc))
    with kit_tab(browser, kit_site) as page:
        sent = resolves(page)
        panel = open_kit(page, kit_site.kit)
        expect(rows(panel)).to_have_count(6)
        expect(kit_row(panel, "api-style").locator(".st")).to_have_text("Same files")
        expect(kit_row(panel, "code-review").locator(".st")).to_have_text("Multiple copies")
        expect(panel.get_by_role("checkbox")).to_have_count(2)
        for name in ("api-style", "code-review", "team-tools", "org.example/reviews"):
            expect(kit_row(panel, name).get_by_role("checkbox")).to_have_count(0)
        assert sent == []


def test_a_refused_apply_keeps_the_draft_and_says_why(browser, kit_site):
    before = tree(kit_site.home)
    with kit_tab(browser, kit_site, (409,)) as page:
        panel, dock = checked_and_previewed(page, kit_site)
        # Between preview and Apply, Cursor (which reads that folder too) gets a tidy of its own.
        other = kit_site.home / "work/atlas/.cursor/skills/tidy"
        other.mkdir(parents=True)
        (other / "SKILL.md").write_text(OTHER_TIDY)
        made = tree(kit_site.home)
        with page.expect_response(lambda r: r.url.endswith("/apply")) as applied:
            dock.get_by_role("button", name="Apply all").click()
        assert applied.value.status == 409
        said = applied.value.json()["detail"]
        expect(dock).to_contain_text("Nothing was changed")
        expect(dock).to_contain_text(said)
        expect(dock.get_by_role("button", name="Preview again")).to_be_visible()
        expect(dock.get_by_role("listitem")).to_have_count(2)
        # The panel: the results went with the read, the ticks stay, nothing to preview from it.
        expect(panel.locator(".kit-note")).to_have_text("Your setup was read again.")
        expect(kit_tick(panel, "tidy")).to_be_checked()
        expect(panel.get_by_role("button", name="Preview selected")).to_be_hidden()
        assert tree(kit_site.home) == made
    assert {k: v for k, v in made.items() if k not in before} == {
        "work/atlas/.cursor": ("dir",),
        "work/atlas/.cursor/skills": ("dir",),
        "work/atlas/.cursor/skills/tidy": ("dir",),
        "work/atlas/.cursor/skills/tidy/SKILL.md": ("file", OTHER_TIDY.encode()),
    }
    assert {k: v for k, v in made.items() if k in before} == before


def test_only_the_ticked_reference_is_asked_from_github(browser, kit_site):
    with kit_tab(browser, kit_site) as page:
        panel = open_kit(page, kit_site.kit)
        # fmt is missing too, and stays unticked: nothing of it is asked for.
        expect(kit_tick(panel, "fmt")).not_to_be_checked()
        kit_tick(panel, "tidy").click()
        answer = check_sources(page, panel)
        assert [row["ordinal"] for row in answer.json()["rows"]] == [1]
        assert set(kit_site.seen) == github_asks("tidy")
        assert not any("skills/fmt" in url for url in kit_site.seen)
        expect(kit_row(panel, "fmt").locator(".st")).to_have_text("Missing")


def test_a_tray_filled_while_the_check_is_out_keeps_the_kit_out(browser, kit_site):
    with kit_tab(browser, kit_site) as page:
        panel = open_kit(page, kit_site.kit)
        kit_tick(panel, "tidy").click()
        held = []
        page.route(f"**{RESOLVE}", lambda route: held.append(route))
        panel.get_by_role("button", name="Check selected sources").click()
        panel.get_by_role("button", name="Check", exact=True).click()
        wait_until(lambda: held, 10)
        # While it is out, a link's Delete on the Library map adds an unrelated change.
        dock = page.locator("#dock")
        hits = page.locator("#main .map-hit .hit")
        for index in range(hits.count()):
            hits.nth(index).focus()
            page.keyboard.press("Delete")
            if dock.get_by_role("button", name="Apply").count():
                break
        expect(dock.get_by_role("button", name="Apply")).to_be_visible()
        title = dock.locator("b").first.inner_text()
        expect(panel.get_by_role("heading", name="Compare a Kit")).to_be_visible()
        with page.expect_response(lambda r: r.url.endswith(RESOLVE)):
            held[0].continue_()
        expect(kit_row(panel, "tidy").locator(".st")).to_have_text("Checked")
        # The sentence stands in place of the buttons: no Preview selected, not even disabled.
        expect(panel.get_by_text("Apply or cancel the changes in preview first.")).to_be_visible()
        expect(panel.get_by_role("button", name="Preview selected")).to_be_hidden()
        expect(panel.get_by_role("button", name="Check selected sources")).to_be_hidden()
        expect(dock.locator("b").first).to_have_text(title)
        page.unroute(f"**{RESOLVE}")


def test_a_preview_refused_for_one_row_says_so_on_that_row(browser, kit_site):
    import shutil

    with kit_tab(browser, kit_site, (422,)) as page:
        panel = open_kit(page, kit_site.kit)
        kit_tick(panel, "tidy").click()
        kit_tick(panel, "fmt").click()
        answer = check_sources(page, panel)
        # After the check, tidy's checked copy goes (as after a cache clean-up): the server
        # refuses that row of the preview and names it.
        place = discovery.Discovery(kit_site.home)
        shutil.rmtree(place._cache_folder(KIT_REPO, KIT_SHA, "skills/tidy"))
        shutil.rmtree(place.root / "skills" / answer.json()["rows"][0]["id"], ignore_errors=True)
        with page.expect_response(lambda r: r.url.endswith("/api/batch/preview")) as asked:
            panel.get_by_role("button", name="Preview selected").click()
        assert asked.value.status == 422
        said = asked.value.json()["detail"]
        assert said == "Check this skill's source again."
        assert asked.value.json()["row"] == asked.value.request.post_data_json["requests"][0]["id"]
        expect(kit_row(panel, "tidy")).to_contain_text(said)
        expect(kit_row(panel, "tidy").locator(".st")).to_have_text("Missing")
        expect(kit_row(panel, "fmt").locator(".st")).to_have_text("Checked")
        # No silent partial batch: nothing joined, and nothing goes until tidy is dealt with.
        dock = page.locator("#dock")
        expect(dock).not_to_contain_text("in preview")
        expect(panel.get_by_role("button", name="Preview selected")).to_be_disabled()
        # Unticked: fmt alone is checked again and previewed.
        kit_tick(panel, "tidy").click()
        check_sources(page, panel)
        with page.expect_response(lambda r: r.url.endswith("/api/batch/preview")):
            panel.get_by_role("button", name="Preview selected").click()
        expect(dock).to_contain_text("Add fmt to Codex")
        dock.get_by_role("button", name="Cancel").click()


def test_a_row_refused_at_preview_can_be_checked_again_at_once(browser, kit_site):
    import shutil

    with kit_tab(browser, kit_site, (422,)) as page:
        panel = open_kit(page, kit_site.kit)
        kit_tick(panel, "tidy").click()
        kit_tick(panel, "fmt").click()
        answer = check_sources(page, panel)
        place = discovery.Discovery(kit_site.home)
        shutil.rmtree(place._cache_folder(KIT_REPO, KIT_SHA, "skills/tidy"))
        shutil.rmtree(place.root / "skills" / answer.json()["rows"][0]["id"], ignore_errors=True)
        with page.expect_response(lambda r: r.url.endswith("/api/batch/preview")):
            panel.get_by_role("button", name="Preview selected").click()
        expect(kit_row(panel, "tidy")).to_contain_text("Check this skill's source again.")
        # The row says to check again, and the button for it is there: both rows stay ticked.
        check_sources(page, panel)
        expect(kit_row(panel, "tidy").locator(".st")).to_have_text("Checked")
        expect(kit_row(panel, "fmt").locator(".st")).to_have_text("Checked")
        with page.expect_response(lambda r: r.url.endswith("/api/batch/preview")):
            panel.get_by_role("button", name="Preview selected").click()
        dock = page.locator("#dock")
        expect(dock).to_contain_text("2 changes in preview")
        dock.get_by_role("button", name="Cancel").click()


# --- Review Kit: the plan's ten-skill run ------------------------------------------------------
# A sandbox home with Codex only and a fake Atlas project. Nine skills were added through Kitden
# from one offline public repository, so each has its own valid public reference; design-tokens was
# edited afterwards; skill-creator is built into Codex. The Library's Kit draft picks by task and
# Review Kit asks /api/kits/export, as Share setup… does.

ATLAS_REPO = "demo-owner/atlas-skills"
ATLAS_COMMIT = "a7145" + "0" * 35
ATLAS_SKILLS = {
    "frontend-design": "Builds pages and components for the web.",
    "a11y-check": "Checks a page against the accessibility rules.",
    "ui-review": "Reads a screen and says what to change.",
    "design-tokens": "Keeps colours, type and spacing in one place.",
    "pr-review": "Reads a change before it is merged.",
    "test-plan": "Writes the plan of what to check.",
    "webapp-testing": "Drives a web app in a browser.",
    "write-docs": "Writes the guide for a feature.",
    "changelog": "Writes what changed, for release automation.",
}
ATLAS_FILES = {
    f"skills/{name}/SKILL.md": f"---\nname: {name}\ndescription: {words}\n---\n\n# {name}\n"
    for name, words in ATLAS_SKILLS.items()
}
LIST_HASH = "#library?kind=plugin&view=list"


def atlas_catalog(monkeypatch):
    """The public repository of the nine skills, answered from ATLAS_FILES."""

    def read(url):
        if url == f"https://api.github.com/repos/{ATLAS_REPO}/commits/HEAD":
            return {"sha": ATLAS_COMMIT}
        if url == f"https://api.github.com/repos/{ATLAS_REPO}/git/trees/{ATLAS_COMMIT}?recursive=1":
            return {"tree": [{"path": p, "type": "blob", "mode": "100644"} for p in ATLAS_FILES]}
        raise AssertionError(url)

    def fetch(url):
        for path, text in ATLAS_FILES.items():
            if url == discovery.raw_url(ATLAS_REPO, ATLAS_COMMIT, path):
                return text.encode()
        raise AssertionError(url)

    monkeypatch.setattr(discovery, "read_json", read)
    monkeypatch.setattr(discovery, "download", fetch)


def make_atlas(root: Path, monkeypatch):
    """Codex only, the ten skills and the Atlas project; nothing else of the fixture's skills."""
    import shutil

    from starlette.testclient import TestClient

    from tests.conftest import make_home
    from tests.unit.test_kit_sources import ORIGIN, POST

    atlas_catalog(monkeypatch)
    home = make_home(root, "codex/0.159.2")
    for folder in (".agents/skills", ".codex/skills", "work/api/.agents/skills"):
        shutil.rmtree(home / folder, ignore_errors=True)
    atlas = home / "work/atlas"
    atlas.mkdir(parents=True)
    config = home / ".codex/config.toml"
    config.write_text(config.read_text() + f'\n[projects."{atlas}"]\ntrust_level = "trusted"\n')
    discovery.Discovery(home).add_source(ATLAS_REPO)
    app = create_app(lambda: build_inventory(home), token="tok", port=47800, home=home)
    with TestClient(app, base_url=ORIGIN) as client:
        client.get("/?token=tok")
        for name in ATLAS_SKILLS:
            search = {"source": ATLAS_REPO, "query": name, "kind": "skill"}
            found = client.post("/api/discovery/search", json=search, headers=POST).json()
            row = next(r for r in found["results"] if r["name"] == name)
            body = {
                "action": "skill.install",
                "targets": [{"client": "codex"}],
                "params": {"skill": name, "discovery": row["id"]},
            }
            change = client.post("/api/changes/preview", json=body, headers=POST).json()
            done = client.post(f"/api/changes/{change['id']}/apply", headers=POST).json()
            assert done["state"] == "verified", done
    tokens = home / ".agents/skills/design-tokens/SKILL.md"
    tokens.write_text(tokens.read_text() + "A local edit.\n")
    built = home / ".codex/skills/.system/skill-creator/SKILL.md"
    built.parent.mkdir(parents=True)
    built.write_text(
        "---\nname: skill-creator\ndescription: Makes a new skill from a description.\n---\n"
    )
    return home, atlas, None


@pytest.fixture
def atlas(tmp_path, monkeypatch):
    with sandbox_page(make_atlas, tmp_path / "atlas", monkeypatch) as served:
        yield served


def client_files(home: Path) -> dict:
    """Every file under the home but Kitden's own folder: the clients' files."""
    own = data_dir(home).relative_to(home).as_posix()
    return {k: v for k, v in files_of(home).items() if not k.startswith(f"{own}/")}


def atlas_id(page, site) -> str:
    projects = page.request.get(f"{origin(site)}/api/projects").json()
    return next(p["id"] for p in projects if p["path"].endswith("/work/atlas"))


def codex_copies(page, site) -> dict:
    """Each skill's id of the copy Codex loads in Atlas, from the Library's map."""
    map_ = page.request.get(f"{origin(site)}/api/library-map?project={atlas_id(page, site)}")
    entries = [i for g in map_.json()["groups"] for i in g["items"] if i["kind"] == "skill"]
    return {i["name"]: i["kit"]["codex"].get("id") for i in entries}


def atlas_list(page, site):
    """Library → List → Installed on Atlas, settled, and its Task button."""
    from tests.browser.test_task_menu import settled

    return settled(page, f"{LIST_HASH}&project={atlas_id(page, site)}")


def press_task(page, label: str) -> None:
    """The Task menu by keys: Enter, the arrows to `label`, Enter."""
    page.locator('#main [data-focus="filter:task"]').focus()
    page.keyboard.press("Enter")
    listbox = page.get_by_role("listbox", name="Tasks")
    expect(listbox).to_be_focused()
    labels = listbox.locator(".where-label").all_inner_texts()
    picked = listbox.locator('[aria-selected="true"] .where-label').inner_text()
    steps = labels.index(label) - labels.index(picked)
    for _ in range(abs(steps)):
        page.keyboard.press("ArrowDown" if steps > 0 else "ArrowUp")
    page.keyboard.press("Enter")


def review_kit(page):
    """Review Kit, once its answer is in: the panel and the response."""
    with page.expect_response(lambda r: r.url.endswith(EXPORT)) as answer:
        page.locator('#main [data-focus="kit:review"]').click()
    panel = page.locator("#drawer")
    expect(panel.get_by_role("heading", name="Review Kit")).to_be_visible()
    expect(panel.locator(".kit-list.kit-wait")).to_have_count(0)
    return panel, answer.value


def picks_shown(page) -> list[str]:
    return page.locator("#main .kit-chips .kit-name").all_inner_texts()


def test_all_skills_adds_nine_and_their_review_has_eight_ready(browser, atlas):
    from tests.browser.test_task_menu import counts

    with open_tab(browser, atlas.url) as page:
        sent = exports(page)
        button = atlas_list(page, atlas)
        assert counts(page, button)["All skills"] == 10
        press_task(page, "All skills")
        add = page.locator('#main [data-focus="kit:add"]')
        expect(add).to_have_text("Add 9 to Kit")
        add.click()
        expect(page.locator('#main [data-focus="kit:line"]')).to_have_text("Kit · 9")
        assert sent == []
        panel, answer = review_kit(page)
        expect(note(panel)).to_have_text("8 ready · 1 left out")
        left = listed(panel, "Left out")
        expect(left).to_have_count(1)
        expect(left.first).to_contain_text("design-tokens")
        expect(left.first).to_contain_text("Skill · Changed since it was added")
        expect(listed(panel, "In file")).to_have_count(8)
        assert answer.status == 200 and len(sent) == 1


def test_the_ten_skill_run_reviews_and_downloads_five_references(browser, atlas, tmp_path):
    from tests.browser.test_task_menu import counts

    before, changes = client_files(atlas.home), None
    with open_tab(browser, atlas.url) as page:
        sent = exports(page)
        changes = page.request.get(f"{origin(atlas)}/api/changes").json()
        main = page.locator("#main")
        button = atlas_list(page, atlas)
        line = main.locator('[data-focus="kit:line"]')
        add = main.locator('[data-focus="kit:add"]')
        # 1. The idle List: no Kit line.
        expect(main.locator(".kit-line")).to_have_count(0)
        automatic = counts(page, button)
        assert automatic["All skills"] == 10
        copies = codex_copies(page, atlas)

        # 2. UI & design adds four; Testing shows three, one picked; Add 2 more makes six.
        press_task(page, "UI & design")
        expect(add).to_have_text("Add 4 to Kit")
        add.click()
        expect(line).to_have_text("Kit · 4")
        press_task(page, "Testing")
        expect(main.locator('[role="row"][data-row^="item:"]')).to_have_count(3)
        expect(main.get_by_role("button", name="Remove a11y-check from Kit")).to_have_attribute(
            "aria-pressed", "true"
        )
        expect(add).to_have_text("Add 2 more")
        add.click()
        expect(line).to_have_text("Kit · 6")
        expect(add).to_have_text("All added")
        add.focus()
        page.keyboard.press("Enter")
        expect(line).to_have_text("Kit · 6")

        # 3. A search keeps the picks: all six are listed and removable.
        page.locator("#q").fill("test-plan")
        expect(main.locator('[role="row"][data-row^="item:"] .words.name')).to_have_text(
            ["test-plan"]
        )
        line.click()
        # In the order they were added: the List's order under each task.
        six = ["a11y-check", "design-tokens", "frontend-design", "ui-review", "test-plan"]
        six.append("webapp-testing")
        assert picks_shown(page) == six
        expect(main.locator(".kit-chips .kit-x")).to_have_count(6)
        line.click()
        page.locator("#q").fill("")
        press_task(page, "All items")
        expect(button).to_have_text("Task")
        expect(line).to_have_text("Kit · 6")
        assert sent == [], "a pick asks the export route nothing"

        panel, _ = review_kit(page)
        expect(note(panel)).to_have_text("5 ready · 1 left out")
        expect(listed(panel, "Left out").first).to_contain_text("design-tokens")
        # The place and the six ids in the order they were picked; no choice, no download flag.
        assert sent[-1].post_data_json == {
            "project": atlas_id(page, atlas),
            "client": "codex",
            "items": [copies[name] for name in six],
        }
        # Edit Kit: back to the same List, focus on Review Kit.
        panel.get_by_role("button", name="Edit Kit").click()
        review = main.locator('[data-focus="kit:review"]')
        expect(review).to_be_focused()
        expect(button).to_have_text("Task")
        expect(page.locator("#q")).to_have_value("")
        line.click()
        main.locator(".kit-chips").get_by_role(
            "button", name="Remove design-tokens from Kit"
        ).click()
        expect(line).to_have_text("Kit · 5")
        panel, made = review_kit(page)
        expect(note(panel)).to_have_text("5 ready")
        expect(listed(panel, "Left out")).to_have_count(0)
        with page.expect_download() as saving:
            panel.get_by_role("button", name="Download", exact=True).click()
        assert saving.value.suggested_filename == "kitden-kit-atlas.json"
        saved = tmp_path / "kitden-kit.json"
        saving.value.save_as(saved)
        assert saved.read_bytes() == made.json()["kit"].encode()
        kit = json.loads(saved.read_text())
        assert set(kit) == {"version", "items"}
        five = {"frontend-design", "a11y-check", "ui-review", "test-plan", "webapp-testing"}
        assert {
            (i["kind"], i["name"], i["repo"], i["commit"], i["path"]) for i in kit["items"]
        } == {("skill", name, ATLAS_REPO, ATLAS_COMMIT, f"skills/{name}") for name in five}
        # No task in the file; one request per Review Kit, none with the download flag.
        assert "ui-design" not in saved.read_text() and "task" not in saved.read_text()
        assert len(sent) == 2
        assert all(set(r.post_data_json) == {"project", "client", "items"} for r in sent)
        panel.get_by_role("button", name="Edit Kit").click()

        # 4. A correction in Details moves the counts; Use automatic brings them back.
        main.locator('[role="row"][data-row^="item:"] .words.name', has_text="write-docs").click()
        tasks = page.get_by_role("complementary", name="Details").get_by_role("group", name="Tasks")
        docs = tasks.get_by_role("button", name="Docs")
        expect(docs).to_have_attribute("aria-pressed", "true")
        tasks.get_by_role("button", name="Testing").click()
        docs.click()
        expect(tasks.get_by_role("button", name="Testing")).to_have_attribute(
            "aria-pressed", "true"
        )
        expect(docs).to_have_attribute("aria-pressed", "false")
        corrected = counts(page, button)
        assert corrected["Testing"] == automatic["Testing"] + 1
        assert corrected["Docs"] == automatic["Docs"] - 1
        tasks.get_by_role("button", name="Use automatic").click()
        expect(tasks.get_by_role("button", name="Testing")).to_have_attribute(
            "aria-pressed", "false"
        )
        assert counts(page, button) == automatic
        # Client files and the recorded changes are as they were; nothing waits in the tray.
        assert page.request.get(f"{origin(atlas)}/api/changes").json() == changes
        expect(page.locator("#dock")).not_to_contain_text("in preview")
        # The address and the page's storage hold none of the picks' ids.
        kept = page.evaluate(
            "JSON.stringify([location.href, {...localStorage}, {...sessionStorage}])"
        )
        assert not [name for name in six if copies[name] in kept], kept
    assert client_files(atlas.home) == before


def test_a_review_with_nothing_to_share_says_why_and_offers_no_download(browser, atlas):
    with refusing_tab(browser, atlas) as (page, refused):
        atlas_list(page, atlas)
        press_task(page, "UI & design")
        page.get_by_role("button", name="Add design-tokens to Kit").click()
        panel, answer = review_kit(page)
        assert answer.status == 422
        expect(note(panel)).to_have_text("None of these items can be shared.")
        expect(listed(panel, "Left out").first).to_contain_text(
            "Skill · Changed since it was added"
        )
        expect(panel.get_by_role("button", name="Download", exact=True)).to_be_hidden()
        panel.get_by_role("button", name="Edit Kit").click()
        expect(page.locator('#main [data-focus="kit:review"]')).to_be_focused()
        expect(page.locator('#main [data-focus="kit:line"]')).to_have_text("Kit · 1")
        assert [status for url, status in refused if url.endswith(EXPORT)] == [422]


def test_an_obsolete_review_answer_never_offers_download(browser, atlas):
    with open_tab(browser, atlas.url) as page:
        sent = exports(page)
        main = page.locator("#main")
        panel = page.locator("#drawer")
        download = panel.get_by_role("button", name="Download", exact=True)
        atlas_list(page, atlas)
        press_task(page, "Testing")
        main.locator('[data-focus="kit:add"]').click()
        review = main.locator('[data-focus="kit:review"]')

        # An answer that comes after Edit Kit is dropped.
        held: list = []
        page.route(f"**{EXPORT}", held_first(held))
        with page.expect_request(lambda r: r.url.endswith(EXPORT)):
            review.click()
        panel.get_by_role("button", name="Edit Kit").click()
        expect(panel.get_by_role("heading", name="Review Kit")).to_have_count(0)
        with page.expect_response(lambda r: r.url.endswith(EXPORT)):
            held[0].continue_()
        page.wait_for_timeout(300)
        expect(panel.get_by_role("heading", name="Review Kit")).to_have_count(0)

        # A pick removed while the answer waits closes the review; its answer is dropped.
        page.unroute(f"**{EXPORT}")
        held = []
        page.route(f"**{EXPORT}", held_first(held))
        with page.expect_request(lambda r: r.url.endswith(EXPORT)):
            review.click()
        main.get_by_role("button", name="Remove test-plan from Kit").click()
        expect(panel.get_by_role("heading", name="Review Kit")).to_have_count(0)
        with page.expect_response(lambda r: r.url.endswith(EXPORT)):
            held[0].continue_()
        page.wait_for_timeout(300)
        expect(panel.get_by_role("heading", name="Review Kit")).to_have_count(0)

        # A rescan while it loads: the answer comes stale, with no rows and no Download.
        page.unroute(f"**{EXPORT}")
        held = []
        page.route(f"**{EXPORT}", held_first(held))
        with page.expect_request(lambda r: r.url.endswith(EXPORT)):
            review.click()
        with page.expect_response(lambda r: "/api/overview" in r.url, timeout=15000):
            page.locator("#rescan").click()
        with page.expect_response(lambda r: r.url.endswith(EXPORT)):
            held[0].continue_()
        expect(note(panel)).to_have_text("Your setup was read again.")
        expect(panel.locator(".kit-row")).to_have_count(0)
        expect(download).to_be_hidden()
        # Asked again, the fresh answer can be downloaded.
        with page.expect_response(lambda r: r.url.endswith(EXPORT)):
            panel.get_by_role("button", name="Review Kit").click()
        expect(download).to_be_visible()
        assert len(sent) == 4
        assert not any(r.post_data_json.get("download") for r in sent)


def test_a_pick_removed_while_a_public_copy_is_chosen_is_asked_again(browser, atlas):
    """Choose a public copy… is open when its pick leaves the Kit: coming back asks again for the
    picks there are now, or, with none left, closes the review; no old row or dead Download."""
    with open_tab(browser, atlas.url) as page:
        sent = exports(page)
        main = page.locator("#main")
        line = main.locator('[data-focus="kit:line"]')
        atlas_list(page, atlas)
        press_task(page, "Testing")
        main.locator('[data-focus="kit:add"]').click()
        expect(line).to_have_text("Kit · 3")
        copies = codex_copies(page, atlas)

        def to_catalog(name: str):
            """Review Kit, with an answer that offers a public copy for `name`; then its catalog."""

            def offer_copy(route):
                answer = route.fetch().json()
                item = copies[name]
                answer["shared"] = [row for row in answer["shared"] if row["item"] != item]
                left = {"item": item, "reason": "No public reference", "download": False}
                answer["excluded"] = [{**left, "pick": True}]
                route.fulfill(json=answer)

            page.route(f"**{EXPORT}", offer_copy)
            panel, _ = review_kit(page)
            page.unroute(f"**{EXPORT}")
            row = listed(panel, "Left out").filter(has_text=name)
            row.get_by_role("button", name="Choose a public copy…").click()
            expect(panel.get_by_role("heading", name="Choose a public copy")).to_be_visible()
            panel.get_by_role("button", name=ATLAS_REPO, exact=True).click()
            panel.get_by_role("button", name="Search", exact=True).click()
            panel.locator(".discovery-results .res", has_text=name).first.click()
            use = panel.get_by_role("button", name=f"Use for {name}")
            expect(use).to_be_visible()
            return panel, use

        def by_keys(locator):
            locator.focus()
            page.keyboard.press("Enter")

        # The pick leaves the Kit while the catalog is open; Use for test-plan asks again.
        panel, use = to_catalog("test-plan")
        by_keys(main.get_by_role("button", name="Remove test-plan from Kit"))
        expect(line).to_have_text("Kit · 2")
        with page.expect_response(lambda r: r.url.endswith(EXPORT), timeout=10000):
            use.click()
        expect(panel.get_by_role("heading", name="Review Kit")).to_be_visible()
        expect(note(panel)).to_have_text("2 ready")
        expect(panel.locator(".kit-row", has_text="test-plan")).to_have_count(0)
        expect(panel.get_by_role("button", name="Download", exact=True)).to_be_visible()
        assert sent[-1].post_data_json["items"] == [copies["a11y-check"], copies["webapp-testing"]]
        assert len(sent) == 2
        panel.get_by_role("button", name="Edit Kit").click()

        # The Kit cleared while the catalog is open: Use closes the review and asks nothing.
        panel, use = to_catalog("a11y-check")
        by_keys(line)
        by_keys(main.locator('[data-focus="kit:clear"]'))
        expect(main.locator(".kit-open")).to_have_count(0)
        use.click()
        expect(panel.get_by_role("heading", name="Review Kit")).to_have_count(0)
        expect(panel.get_by_role("button", name="Download", exact=True)).to_have_count(0)
        assert len(sent) == 3


def focused(page) -> str:
    return page.evaluate("document.activeElement?.dataset?.focus || ''")


def test_resume_kit_focuses_kit_line_once_a_held_list_is_in(browser, atlas):
    """Resume Kit from Differences: Kit · N takes focus once the List read is in, not before; a
    List drawn after the person left for another view takes no focus."""
    with open_tab(browser, atlas.url) as page:
        main = page.locator("#main")
        drawer = page.locator("#drawer")
        line = main.locator('[data-focus="kit:line"]')
        atlas_list(page, atlas)
        press_task(page, "Testing")
        main.locator('[data-focus="kit:add"]').click()
        expect(line).to_have_text("Kit · 3")

        def resume_held():
            main.get_by_role("button", name="Differences").click()
            expect(main.locator(".kit-line")).to_have_count(0)
            held: list = []
            page.route("**/api/library-list*", held_first(held))
            main.locator('[data-focus="share:open"]').click()
            drawer.get_by_role("button", name="Resume Kit").click()
            wait_until(lambda: held, 10)
            return held

        # The List's answer comes after Resume Kit: then Kit · N takes focus.
        held = resume_held()
        assert focused(page) != "kit:line"
        with page.expect_response(lambda r: "/api/library-list" in r.url):
            held[0].continue_()
        expect(line).to_be_focused()
        expect(line).to_have_attribute("aria-expanded", "true")
        page.unroute("**/api/library-list*")

        # Left for another view before the answer: the List drawn later takes no focus.
        held = resume_held()
        page.get_by_role("link", name="Overview", exact=True).click()
        with page.expect_response(lambda r: "/api/library-list" in r.url):
            held[0].continue_()
        page.unroute("**/api/library-list*")
        atlas_list(page, atlas)
        expect(line).to_be_visible()
        assert focused(page) != "kit:line"


def test_a_view_on_its_way_takes_no_kit_add(browser, atlas):
    """Installed → Differences while that List is held: the old bulk action and row buttons add
    nothing, by mouse or by Enter, until the choice settles, and a removal still works; back on
    Installed nothing was added."""
    with open_tab(browser, atlas.url) as page:
        main = page.locator("#main")
        atlas_list(page, atlas)
        press_task(page, "Testing")
        add = main.locator('[data-focus="kit:add"]')
        expect(add).to_have_text("Add 3 to Kit")
        # The rows stop moving before a spot is taken from them.
        page.wait_for_function(
            "() => document.getAnimations().every(a => a.playState !== 'running')"
        )
        row = main.locator(".kit-pick").first
        box = row.bounding_box()
        assert box
        picked = main.locator(".kit-pick").last
        picked.focus()
        page.keyboard.press("Enter")
        line = main.locator('[data-focus="kit:line"]')
        expect(line).to_have_text("Kit · 1")
        held: list = []
        page.route("**/api/library-list*show=diff*", held_first(held))
        main.get_by_role("button", name="Differences").click()
        # The page's own wait lets the route handler run (a plain sleep does not).
        for _ in range(100):
            if held:
                break
            page.wait_for_timeout(100)
        assert held, "the Differences List"
        expect(main.get_by_role("button", name="Differences")).to_have_attribute(
            "aria-pressed", "true"
        )
        add.click()
        add.focus()
        page.keyboard.press("Enter")
        page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        row.focus()
        page.keyboard.press("Enter")
        page.wait_for_timeout(300)
        expect(line).to_have_text("Kit · 1")
        picked.focus()
        page.keyboard.press("Enter")
        expect(line).to_have_count(0)
        with page.expect_response(lambda r: "show=diff" in r.url):
            held[0].continue_()
        page.unroute("**/api/library-list*show=diff*")
        expect(main.locator(".kit-line")).to_have_count(0)
        main.get_by_role("button", name="Installed").click()
        expect(add).to_have_text("Add 3 to Kit")
        expect(line).to_have_count(0)


@pytest.mark.parametrize("way", ["review kit", "share setup"])
def test_a_rescan_drops_the_document_before_its_reads_end(browser, atlas, tmp_path, way):
    """A document on screen, then Rescan with the setup's reads held: Download saves nothing, by
    mouse or by keys, until a review asked after the reads gives the new document. Review Kit
    pressed in the review while the place is read waits: no export, the panel stays."""
    with open_tab(browser, atlas.url) as page:
        # The edit below starts a live scan too, whose read would drop the new document as well.
        # With the page's event stream held, only the Rescan button reads.
        atlas_list(page, atlas)
        page.route("**/api/events", lambda r: None)
        page.reload()
        sent = exports(page)
        saved: list = []
        page.on("download", lambda d: saved.append(d))
        main = page.locator("#main")
        panel = page.locator("#drawer")
        download = panel.get_by_role("button", name="Download", exact=True)
        atlas_list(page, atlas)
        if way == "review kit":
            press_task(page, "Testing")
            main.locator('[data-focus="kit:add"]').click()
            review_kit(page)
        else:
            main.locator('[data-focus="share:open"]').click()
            for name in ("a11y-check", "test-plan", "webapp-testing"):
                tick(panel, name)
            make_kit(page, panel)
        expect(note(panel)).to_have_text("3 ready")
        box = download.bounding_box()
        assert box
        # A local edit the next scan reads: test-plan can no longer be shared.
        skill = atlas.home / ".agents/skills/test-plan/SKILL.md"
        skill.write_text(skill.read_text() + "A local edit.\n")
        held: list = []
        free: list = []
        page.route("**/api/projects*", lambda r: r.continue_() if free else held.append(r))
        page.locator("#rescan").click()
        for _ in range(150):
            if held:
                break
            page.wait_for_timeout(100)
        assert held, "the reads after the scan"
        page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        # By keys too: the button as it was, focused, then Enter and Space.
        panel.locator(".share-foot button", has_text="Download").evaluate("n => n.focus()")
        page.keyboard.press("Enter")
        page.keyboard.press("Space")
        page.wait_for_timeout(300)
        assert saved == []
        expect(download).to_be_hidden()
        if way == "review kit":
            # Review Kit in the review while the place is read: it waits.
            asks = len(sent)
            again = panel.get_by_role("button", name="Review Kit")
            expect(again).to_have_attribute("aria-disabled", "true")
            spot = again.bounding_box()
            assert spot
            page.mouse.click(spot["x"] + spot["width"] / 2, spot["y"] + spot["height"] / 2)
            again.focus()
            page.keyboard.press("Enter")
            expect(panel.get_by_role("heading", name="Review Kit")).to_be_visible()
            assert len(sent) == asks
        free.append(True)
        for route in held:
            route.continue_()
        # Asked again once the reads are in: the new document, without test-plan.
        remake = "Review Kit" if way == "review kit" else "Make Kit"
        if way == "review kit":
            # It waits, said to a screen reader, until the reads are in.
            expect(again).not_to_have_attribute("aria-disabled", "true", timeout=15000)
        with page.expect_response(lambda r: r.url.endswith(EXPORT)) as made:
            panel.get_by_role("button", name=remake).click()
        expect(note(panel)).to_have_text("2 ready · 1 left out")
        with page.expect_download() as saving:
            download.click()
        file = tmp_path / "kit.json"
        saving.value.save_as(file)
        assert file.read_bytes() == made.value.json()["kit"].encode()
        assert {i["name"] for i in json.loads(file.read_text())["items"]} == {
            "a11y-check",
            "webapp-testing",
        }


def test_a_review_made_while_the_server_scan_ran_goes_stale_when_it_ends(browser, atlas):
    """A document made while the server's scan ran was read from the old setup: when the scan
    ends it is dropped, even while an open menu holds back the page's own read."""
    with open_tab(browser, atlas.url) as page:
        # The first load settles before the reload, so no read of it is cut off midway.
        atlas_list(page, atlas)
        held: list = []
        page.route("**/api/events", lambda r: held.append(r))
        page.reload()
        main = page.locator("#main")
        panel = page.locator("#drawer")
        download = panel.get_by_role("button", name="Download", exact=True)
        atlas_list(page, atlas)
        press_task(page, "Testing")
        main.locator('[data-focus="kit:add"]').click()
        review_kit(page)
        expect(note(panel)).to_have_text("3 ready")
        expect(download).to_be_visible()
        # An open menu in the List holds back the page's read after the scan.
        page.locator('#main [data-focus="filter:task"]').focus()
        page.keyboard.press("Enter")
        expect(page.get_by_role("listbox", name="Tasks")).to_be_visible()
        assert held, "the page's event stream"
        held[-1].fulfill(
            status=200,
            headers={"Content-Type": "text/event-stream"},
            body="retry: 600000\nevent: rescan_finished\ndata: {}\n\n",
        )
        expect(download).to_be_hidden()
        expect(panel.get_by_role("button", name="Review Kit")).to_be_visible()


LINE_AND_LIST = """() => [
  document.querySelector('#main .kit-line').getBoundingClientRect().height,
  document.querySelector('#main [role="treegrid"]').getBoundingClientRect().top,
]"""


@pytest.mark.parametrize("width", [390, 1280])
def test_a_pick_that_no_longer_fits_is_named_on_the_line(browser, atlas, width):
    """A picked skill gone after a rescan: its name and why stand where Review Kit stood, in the
    line's own height, and are said once; the list of picks stays shut."""
    import shutil

    with open_tab(browser, atlas.url) as page:
        page.set_viewport_size({"width": width, "height": 900})
        main = page.locator("#main")
        atlas_list(page, atlas)
        press_task(page, "Testing")
        main.locator('[data-focus="kit:add"]').focus()
        page.keyboard.press("Enter")
        expect(main.locator('[data-focus="kit:review"]')).to_be_visible()
        height, top = page.evaluate(LINE_AND_LIST)
        shutil.rmtree(atlas.home / ".agents/skills/test-plan")
        page.locator("#rescan").click()
        out = main.locator(".kit-line .kit-out")
        expect(out).to_have_text("test-plan · Not installed", timeout=15000)
        expect(page.locator("#said")).to_have_text("test-plan · Not installed")
        expect(main.locator('[data-focus="kit:review"]')).to_have_count(0)
        expect(main.locator('[data-focus="kit:line"]')).to_have_attribute("aria-expanded", "false")
        # Measured in one step on the page as drawn now: a node taken first may be redrawn away.
        assert page.evaluate(LINE_AND_LIST) == [height, top]
