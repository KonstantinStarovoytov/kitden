"""Open a Kit… and Open a Kit link… on the Kits page: a Kit someone sent is compared with the top
bar's project and one client, read-only, on the medium sample with the two brandkits of
test_kits.py. A link's file comes from a table, never from GitHub."""

import contextlib
import json
import re
import shutil

import pytest
from playwright.sync_api import expect

from kitden.discovery import Discovery
from kitden.kit_files import PackageSkill, export_package, package_file
from kitden.views.words import KIT_STATUS
from tests.browser.conftest import new_tab, open_tab
from tests.browser.test_kits import (
    COMPARE,
    EXPORT,
    FETCH,
    GIST_ID,
    GIST_RAW,
    GITHUB_FILES,
    GONE_SHA,
    KIT,
    KIT_REPO,
    KIT_SHA,
    OTHER_TIDY,
    RESOLVE,
    REVISION,
    ROWS,
    SKILLS,
    add_kit,
    asked,
    before_start,
    github_asks,
    held_first,
    kit_file,
    kit_site,
    kit_skill,
    kit_tab,
    link_recipient,
    mixed,
    mixed_kit,
    recorded_github,
    refusing_tab,
    resolves,
    sandbox_page,
    save_kit,
    skill,
    tab_key,
    tab_to,
    tree,
    watch_dock,
)
from tests.browser.test_kits_page import (
    CLEAR,
    FAILED_SCAN,
    LONG,
    WIDTHS,
    broken_scans,
    build,
    cells,
    details,
    fits,
    hide_past_the_minute,
    hold,
    key,
    let_go,
    mouse_over,
    page,
    panel,
    pick_project,
    project_id,
    scan_elsewhere,
    scroll_stays_over_a_scan,
    sender,
    show_tab,
    slow_scans,
    tab,
    wait_held,
    wait_until,
)
from tests.browser.test_map_drag import still_box
from tests.unit.test_kit_sources import PRIVATE_SKILL, edit_json, make_sandbox_b, write_skill

pytestmark = pytest.mark.browser

# Fixtures: a second brandkit in atlas; the Kit as a file; a tab where a built Kit may have nothing
# to share; sandbox A, whose scans a test can hold; the sample with GitHub's table; a
# sender's home, and a home where a link's file comes from a table.
__all__ = [
    "before_start",
    "kit_file",
    "kit_site",
    "link_recipient",
    "mixed",
    "page",
    "sender",
    "tab",
]

CELL = ".mirror-cell"


def shelf(page, project: str = "atlas"):
    """The shelf on `project`, with the page's first read over; its Open a Kit… card."""
    page.evaluate(f"location.hash = '#kits?project={project_id(page, project)}'")
    card = key(page, "kits:open")
    expect(card).to_have_text("Open a Kit…")
    expect(key(page, "kits:new")).to_be_enabled()
    expect(page.locator("#scanned")).not_to_contain_text("…")
    return card


def by_key(page, node) -> None:
    """`node` pressed by Enter, for a test that looks at the focus after it: a click gives a button
    no focus in WebKit, as in Safari."""
    node.focus()
    page.keyboard.press("Enter")


def pick(page, path, by: str = "kits:open", keys: bool = False) -> None:
    with page.expect_file_chooser() as chooser:
        if keys:
            by_key(page, key(page, by))
        else:
            key(page, by).click()
    chooser.value.set_files(str(path))


def rows(page):
    return page.get_by_role("list", name="Kit items").get_by_role("listitem")


def client(page, name: str):
    clients = page.locator("#main").get_by_role("group", name="Client")
    return clients.get_by_role("button", name=name)


def title(page):
    return page.locator("#main h1")


def test_an_opened_kit_keeps_every_row_in_file_order(page, kit_file):
    shelf(page)
    sent: list = []
    page.on("request", lambda r: sent.append(r))
    pick(page, kit_file)
    expect(rows(page)).to_have_count(len(ROWS))
    expect(title(page)).to_have_text("Compare a Kit")
    expect(key(page, "kits:back")).to_be_focused()
    assert [r.locator(".cut").first.inner_text() for r in rows(page).all()] == ROWS
    brandkit = rows(page).nth(1)
    expect(brandkit).to_contain_text("Multiple copies · More than one skill here has this name.")
    plugin = rows(page).nth(4)
    expect(plugin).to_contain_text("Review separately · Plugins are not checked here.")
    expect(plugin.locator(CELL)).to_have_count(1)
    server = rows(page).nth(5)
    expect(server).to_contain_text("Check access · Servers are not checked here.")
    # The kind is a picture with a name.
    for row, icon, kind in (
        (brandkit, "sparkles", "Skill"),
        (plugin, "puzzle", "Plugin"),
        (server, "server", "MCP server"),
    ):
        shown = row.locator(CELL).first.get_by_role("img", name=kind, exact=True)
        expect(shown).to_have_attribute("title", kind)
        expect(shown.locator("svg")).to_have_attribute("data-icon", icon)
    # The words can be selected and copied.
    picked = "n => getComputedStyle(n).userSelect || getComputedStyle(n).webkitUserSelect"
    for words in (brandkit.locator(".mirror-note"), server.locator(".kit-flat")):
        assert words.evaluate(picked) in ("text", "auto")
    # Nothing can be pressed in the rows, nothing is offered or put in the tray, and only the
    # comparison was asked for.
    expect(rows(page).get_by_role("button")).to_have_count(0)
    offers = page.locator("#main").get_by_role("button", name=re.compile("Add|Preview|Install"))
    expect(offers).to_have_count(0)
    page.wait_for_timeout(300)
    expect(page.locator("#dock .tray")).to_have_count(0)
    # (The client's mark is a picture of the page's own.)
    sent = [r for r in sent if "/static/" not in r.url]
    assert [r.url.endswith(COMPARE) for r in sent] == [True]
    assert sent[0].headers["content-type"] == "application/json"
    body = sent[0].post_data_json
    assert body == {
        "project": project_id(page, "atlas"),
        "client": "claude_code",
        "text": kit_file.read_text(),
    }


# The look of each status: the client's place, the sign's or the mark's icon, the words.
LOOKS = {
    "here": (2, "equal", ""),
    "same": (2, "equal", "{reason}"),
    "source": (2, "equal-not", "{status} · {reason}"),
    "edits": (2, "equal-not", "{status} · {reason}"),
    "yours": (2, "equal-not", "{status} · {reason}"),
    "copies": (2, "triangle-alert", "{status} · {reason}"),
    "off": (2, "triangle-alert", "{status} · {reason}"),
    "unsure": (2, "triangle-alert", "{status} · {reason}"),
}
FLAT = (1, None, "{status} · {reason}")


def test_each_status_has_its_look(page, kit_file):
    statuses = {**KIT_STATUS, "later": "Something new"}
    # Names that would be markup if the page read them as HTML.
    hostile, kit_name = "<img src=x onerror=alert(1)>", "<b>Ours</b>"
    given = [
        {
            "ordinal": n,
            "name": hostile if k in ("copies", "missing") else f"item-{k}",
            "kind": "skill",
            "key": k,
            "status": s,
            "reason": f"Why {k}.",
        }
        for n, (k, s) in enumerate(statuses.items(), 1)
    ]
    page.route(f"**{COMPARE}", lambda route: route.fulfill(json={"rows": given, "name": kit_name}))
    shelf(page)
    pick(page, kit_file)
    expect(rows(page)).to_have_count(len(given))
    expect(title(page)).to_have_text(kit_name)
    expect(page.locator("#main .kit-items .cut", has_text=hostile)).to_have_count(3)
    expect(page.locator("#main .kit-items img")).to_have_count(0)
    warn = page.evaluate(
        """() => { const n = document.createElement('i'); n.style.color = 'var(--lamp-warn)';
          document.body.append(n); const c = getComputedStyle(n).color; n.remove(); return c; }"""
    )
    for row in given:
        shown = page.locator(f'#main [role="listitem"][data-kit="{row["key"]}"]')
        cells, sign, words = LOOKS.get(row["key"], FLAT)
        expect(shown.locator(CELL)).to_have_count(cells)
        words = words.format(**row)
        if cells == 1:
            # No sign and no mark: only the kind.
            expect(shown.get_by_role("img")).to_have_count(1)
            expect(shown.get_by_role("img", name="Skill", exact=True)).to_be_visible()
            expect(shown.locator(".kit-flat")).to_have_text(words)
            expect(shown.locator(".mirror-note")).to_have_count(0)
            continue
        mark = shown.get_by_role("img", name=row["status"], exact=True)
        expect(mark).to_have_attribute("title", row["status"])
        expect(mark.locator("svg")).to_have_attribute("data-icon", sign)
        # The warning mark stands in the client's cell; a sign stands between the two.
        in_cell = shown.locator(CELL).nth(1).get_by_role("img")
        expect(in_cell).to_have_count(1 if sign == "triangle-alert" else 0)
        note = shown.locator(".mirror-note")
        if not words:
            expect(note).to_have_count(0)
            continue
        expect(note).to_have_text(words)
        amber = note.evaluate("n => getComputedStyle(n).color") == warn
        assert amber is (sign != "equal"), row["key"]


def test_an_unavailable_place_says_so_on_every_row(page, kit_file):
    """The route refuses a place it knows is gone (409), so only a place that goes while it answers
    gives these rows: the test gives them, for the file's own items."""
    status, reason = KIT_STATUS["unavailable"], "Codex's files could not be read."

    def unavailable(route):
        found = route.fetch().json()
        for row in found["rows"]:
            row.update(key="unavailable", status=status, reason=reason)
        route.fulfill(json=found)

    page.route(f"**{COMPARE}", unavailable)
    shelf(page)
    pick(page, kit_file)
    expect(rows(page)).to_have_count(len(ROWS))
    expect(rows(page).locator(".cut")).to_have_text(ROWS)
    expect(rows(page).locator(".kit-flat")).to_have_text([f"{status} · {reason}"] * len(ROWS))
    expect(rows(page).locator(".kit-sign")).to_have_count(0)


def test_another_client_compares_again_and_leaves_the_shelfs_client(page, kit_file):
    shelf(page)
    sent = asked(page)
    pick(page, kit_file)
    expect(rows(page)).to_have_count(len(ROWS))
    expect(page.locator("#main .mirror-client")).to_have_text(["Kit", "Claude Code"])
    held: list = []
    page.route(f"**{COMPARE}", lambda route: held.append(route))
    by_key(page, client(page, "Codex"))
    # Another client's rows are not these: empty places stand until they come.
    expect(page.locator("#main .mirror .sk")).to_have_count(6)
    expect(rows(page)).to_have_count(0)
    expect(key(page, "kits:opened-client")).to_have_text("Codex")
    expect(key(page, "kits:opened-client")).to_be_focused()
    held[0].continue_()
    expect(rows(page)).to_have_count(len(ROWS))
    expect(rows(page).nth(1)).not_to_contain_text("Multiple copies")
    expect(page.locator("#main .mirror-client")).to_have_text(["Kit", "Codex"])
    assert [r.post_data_json["client"] for r in sent] == ["claude_code", "codex"]
    key(page, "kits:back").click()
    expect(key(page, "kits:open")).to_be_focused()
    expect(key(page, "kits:client")).to_have_text("Claude Code")


def test_an_opened_kit_does_not_clear_the_one_being_built(page, kit_file):
    shelf(page)
    key(page, "kits:new").click()
    empty = page.locator('#main button.mirror-cell[aria-pressed="false"]')
    for count in ("1", "2"):
        empty.first.click()
        expect(page.locator("#main .kit-mark")).to_have_text(count)
    key(page, "kits:back").click()
    resume = key(page, "kits:resume")
    expect(resume).to_contain_text("2 items")
    pick(page, kit_file)
    expect(rows(page)).to_have_count(len(ROWS))
    client(page, "Codex").click()
    expect(key(page, "kits:opened-client")).to_have_text("Codex")
    expect(rows(page)).to_have_count(len(ROWS))
    key(page, "kits:back").click()
    expect(resume).to_contain_text("2 items")
    expect(page.locator("#main .kit-ask")).to_have_count(0)
    expect(key(page, "kits:client")).to_have_text("Claude Code")


def test_a_cancelled_pick_leaves_the_shelf(page):
    sent = asked(page)
    card = shelf(page)
    with page.expect_file_chooser():
        card.click()
    page.wait_for_timeout(300)
    expect(card).to_be_visible()
    expect(key(page, "kits:new")).to_be_visible()
    assert sent == []


def test_a_file_over_2_mib_is_refused_before_it_is_sent(page, tmp_path):
    sent = asked(page)
    shelf(page)
    big = tmp_path / "big.json"
    big.write_text(json.dumps({**KIT, "pad": " " * (2 * 1024 * 1024)}))
    pick(page, big)
    line = page.locator("#main .kit-say")
    expect(line).to_have_text("The file is larger than 2 MiB.")
    expect(line).to_have_class(re.compile(r"\berror\b"))
    expect(page.locator("#main .mirror")).to_be_hidden()
    assert sent == []


# Each read of a picked file waits in `held` until the test ends it, well or badly.
HOLD_READS = """() => {
  window.held = [];
  const read = Blob.prototype.arrayBuffer;
  File.prototype.arrayBuffer = function () {
    return new Promise((ok, no) => held.push({
      read: () => read.call(this).then(ok, no),
      fail: () => no(new Error('held')),
    }));
  };
}"""


@pytest.mark.parametrize("end", ["read", "fail"])
@pytest.mark.parametrize("way", ["newer pick", "library", "new kit", "project", "client"])
def test_a_slow_file_opens_only_where_it_was_picked(page, kit_file, tmp_path, way, end):
    shelf(page)
    sent = asked(page)
    page.evaluate(HOLD_READS)
    pick(page, kit_file)
    page.wait_for_function("held.length === 1")
    newer = tmp_path / "newer.json"
    newer.write_text(json.dumps({"version": 1, "items": [skill("newer")]}))
    where = page.locator("#where-picked")
    if way == "newer pick":
        pick(page, newer)
        page.wait_for_function("held.length === 2")
    elif way == "library":
        page.get_by_role("link", name="Library", exact=True).click()
        expect(title(page)).to_have_text("Library")
        page.get_by_role("link", name="Kits", exact=True).click()
    elif way == "new kit":
        key(page, "kits:new").click()
        key(page, "kits:back").click()
    elif way == "project":
        for name in ("website", "atlas"):
            pick_project(page, name)
            expect(where).to_have_text(name)
            expect(page.locator("#main")).not_to_have_class(re.compile("pending"))
    else:
        for name in ("Codex", "Claude Code"):
            client(page, name).click()
            expect(key(page, "kits:client")).to_have_text(name)
    expect(key(page, "kits:open")).to_be_visible()
    focused = "document.activeElement.dataset.focus || document.activeElement.tagName"
    before = page.evaluate(focused)
    page.evaluate(f"held[0].{end}()")
    page.wait_for_timeout(300)
    expect(key(page, "kits:open")).to_be_visible()
    expect(key(page, "kits:opened-client")).to_have_count(0)
    assert page.evaluate(focused) == before
    assert sent == []
    if way == "newer pick":
        page.evaluate("held[1].read()")
        expect(rows(page).locator(".cut")).to_have_text(["newer"])


@pytest.mark.parametrize("end", ["read", "fail"])
def test_an_older_file_that_ends_last_does_not_replace_the_newer_one(page, kit_file, tmp_path, end):
    newer = tmp_path / "newer.json"
    newer.write_text(json.dumps({"version": 1, "items": [skill("newer")]}))
    shelf(page)
    sent = asked(page)
    page.evaluate(HOLD_READS)
    for count, path in enumerate((kit_file, newer), 1):
        pick(page, path)
        page.wait_for_function(f"held.length === {count}")
    page.evaluate("held[1].read()")
    expect(rows(page).locator(".cut")).to_have_text(["newer"])
    page.evaluate(f"held[0].{end}()")
    page.wait_for_timeout(300)
    expect(rows(page).locator(".cut")).to_have_text(["newer"])
    expect(line(page)).to_have_text("")
    assert [r.post_data_json["text"] for r in sent] == [newer.read_text()]


def test_leaving_an_opened_kit_keeps_nothing(page, kit_file):
    shelf(page)
    before = page.url
    for leave in ("back", "library"):
        pick(page, kit_file)
        expect(rows(page)).to_have_count(len(ROWS))
        assert page.url == before
        if leave == "back":
            key(page, "kits:back").click()
        else:
            page.get_by_role("link", name="Library", exact=True).click()
            expect(title(page)).to_have_text("Library")
            page.get_by_role("link", name="Kits", exact=True).click()
        expect(key(page, "kits:open")).to_be_visible()
        expect(rows(page)).to_have_count(0)
        kept = page.evaluate(
            "JSON.stringify([{...localStorage}, {...sessionStorage}, history.state, location.href])"
        )
        for word in ("brandkit", "team-tools", "review-skills", "kitden-kit", "reviews"):
            assert word not in kept, word


def test_a_client_with_nothing_can_still_open_a_kit(page, kit_file):
    def empty(route):
        found = route.fetch().json()
        for group in found["groups"]:
            group["items"] = []
        route.fulfill(json=found)

    for url in ("**/api/library-list?*", "**/api/library-map?*"):
        page.route(url, empty)
    page.evaluate(f"location.hash = '#kits?project={project_id(page, 'atlas')}'")
    main = page.locator("#main")
    expect(main).to_contain_text("No plugins or skills here.")
    expect(main.locator(".kit-card")).to_have_text(["Open a Kit…"])
    pick(page, kit_file)
    expect(rows(page)).to_have_count(len(ROWS))


# Reads of the setup, Compare again and Replace file… ----------------------------------------------

# The rows on screen are of an older setup, or asked for again: they are faded.
IS_OLD = "document.querySelector('#main .kit-mirror').classList.contains('kit-old')"


def old(page) -> None:
    expect(page.locator("#main .kit-mirror")).to_have_class(re.compile(r"\bkit-old\b"))
    expect(rows(page)).to_have_count(len(ROWS))


def current(page) -> None:
    expect(page.locator("#main .kit-mirror")).not_to_have_class(re.compile(r"\bkit-old\b"))
    expect(page.locator("#main .kit-mirror")).to_have_attribute("aria-busy", "false")
    expect(rows(page)).to_have_count(len(ROWS))


def line(page):
    return page.locator("#main .kits-opened-say")


def open_kit(page, path, project: str = "atlas") -> None:
    shelf(page, project)
    pick(page, path)
    current(page)


def compare_again(page) -> None:
    with page.expect_response(lambda r: r.url.endswith(COMPARE)):
        key(page, "kits:compare").click()


def add_first(sender) -> None:
    """The Kit's first skill, Missing until now, is put in the home by hand."""
    folder = sender.home / f".claude/skills/{ROWS[0]}"
    write_skill(folder, {"SKILL.md": f"---\nname: {ROWS[0]}\ndescription: Mine.\n---\nMine.\n"})


def test_a_rescan_compares_again_by_itself(page, kit_file):
    open_kit(page, kit_file)
    rows(page).first.evaluate("n => { n.dataset.kept = '1'; }")
    answers: list = []
    page.on("response", lambda r: r.url.endswith(COMPARE) and answers.append(r))
    page.locator("#rescan").click()
    wait_until(page, lambda: answers, "the Kit was not compared again")
    expect(page.locator("#topbar")).not_to_have_class(re.compile(r"\bscanning\b"))
    page.wait_for_timeout(800)
    current(page)
    last = answers[-1].json()
    assert "rescanning" not in last
    assert [r.get_attribute("data-kit") for r in rows(page).all()] == [
        r["key"] for r in last["rows"]
    ]
    # The same rows: the same nodes.
    expect(rows(page).first).to_have_attribute("data-kept", "1")


def test_a_comparison_from_before_a_scan_is_never_current(tab, sender, kit_file):
    open_kit(tab, kit_file, "website")
    answers: list = []

    def late(route) -> None:
        # Not unroute: that would let the held request go on.
        if answers:
            route.continue_()
        else:
            answers.append((route, route.fetch()))

    tab.route(f"**{COMPARE}", late)
    client(tab, "Codex").click()
    wait_until(tab, lambda: answers, "the Kit was not compared")
    with slow_scans(sender) as (began, _):
        scan_elsewhere(sender)
        assert began.wait(15)
        expect(tab.locator("#topbar")).to_have_class(re.compile(r"\bscanning\b"))
        route, response = answers[0]
        assert "rescanning" not in response.json()
        route.fulfill(response=response)
        old(tab)
        tab.wait_for_timeout(500)
        old(tab)
    current(tab)


def test_a_scan_the_stream_did_not_tell_of_keeps_the_rows_old(tab, sender, kit_file):
    shelf(tab, "website")
    hold(tab, "**/api/events")
    tab.reload()
    open_kit(tab, kit_file, "website")
    state = sender.app.state.inventory
    with slow_scans(sender) as (began, go):
        scan_elsewhere(sender)
        assert began.wait(15)
        compare_again(tab)
        old(tab)
        tab.wait_for_timeout(500)
        old(tab)
        go.set()
        wait_until(tab, lambda: not state.rescanning, "the scan did not end")
    old(tab)
    with tab.expect_response(lambda r: r.url.endswith(COMPARE)):
        by_key(tab, key(tab, "kits:compare"))
    current(tab)
    expect(key(tab, "kits:compare")).to_be_focused()


@pytest.mark.parametrize("back", ["in the scan", "after it"])
def test_a_tab_that_comes_back_marks_the_rows_old_at_once(tab, sender, kit_file, back, monkeypatch):
    # The scan below is the only one: another by the file watcher would end unheard.
    monkeypatch.setattr("kitden.watch.is_relevant", lambda path: False)
    tab.clock.install()
    tab.reload()
    open_kit(tab, kit_file, "website")
    expect(rows(tab).first).to_have_attribute("data-kit", "missing")
    hide_past_the_minute(tab, sender)
    state = sender.app.state.inventory
    before = state.inventory
    events = hold(tab, "**/api/events")
    with slow_scans(sender) as (began, go):
        add_first(sender)
        scan_elsewhere(sender)
        assert began.wait(15)
        if back == "after it":
            go.set()
            wait_until(
                tab, lambda: state.inventory is not before and not state.rescanning, "no scan"
            )
        assert tab.evaluate(IS_OLD) is False
        # The rows fade in the same task as the tab comes back, before any read or answer.
        tab.evaluate(
            f"""document.addEventListener("visibilitychange",
              () => {{ window.fadedAtOnce = {IS_OLD}; }}, {{ once: true }})"""
        )
        show_tab(tab, True)
        assert tab.evaluate("fadedAtOnce") is True
        if back == "in the scan":
            old(tab)
            tab.wait_for_timeout(800)
            old(tab)
            go.set()
            wait_until(tab, lambda: not state.rescanning, "the scan did not end")
            old(tab)
            let_go(tab, "**/api/events", events)
    current(tab)
    expect(rows(tab).first).not_to_have_attribute("data-kit", "missing")


def test_a_failed_scan_is_said_until_a_good_one(tab, sender, kit_file):
    open_kit(tab, kit_file, "website")
    bars = tab.locator("#main").get_by_role("progressbar")
    with broken_scans(sender):
        scan_elsewhere(sender)
        expect(tab.locator("#dock .toast")).to_contain_text(FAILED_SCAN)
        expect(line(tab)).to_have_text(FAILED_SCAN)
    expect(tab.locator("#dock .toast")).to_have_count(0)
    expect(line(tab)).to_have_text(FAILED_SCAN)
    old(tab)
    expect(bars).to_have_count(0)
    # Nothing is on its way.
    expect(tab.locator("#main .kit-mirror")).to_have_attribute("aria-busy", "false")
    # Compare again leaves the words: they do not even go for a moment.
    line(tab).evaluate(
        """node => { window.said = [];
          new MutationObserver(() => said.push(node.textContent))
            .observe(node, { childList: true, characterData: true, subtree: true }); }"""
    )
    compare_again(tab)
    tab.wait_for_timeout(300)
    old(tab)
    expect(line(tab)).to_have_text(FAILED_SCAN)
    assert tab.evaluate("said") == []
    tab.locator("#rescan").click()
    expect(line(tab)).to_have_text("")
    current(tab)


def test_an_older_answer_never_replaces_the_newer_rows(page, kit_file):
    held: list = []
    page.route(f"**{COMPARE}", held_first(held))
    shelf(page)
    pick(page, kit_file)
    wait_held(page, held)
    expect(page.locator("#main .mirror .sk")).to_have_count(6)
    client(page, "Codex").click()
    current(page)
    assert held[0].request.post_data_json["client"] == "claude_code"
    # Any row the late answer draws is seen.
    page.evaluate(
        """() => { window.sawOld = false; new MutationObserver(() => {
          if (document.querySelector('.kit-items .cut')?.textContent === 'late') sawOld = true;
        }).observe(document.querySelector('.kit-items'), { childList: true, subtree: true }); }"""
    )
    late = {"ordinal": 1, "name": "late", "kind": "skill", "key": "here"}
    with page.expect_response(lambda r: r.url.endswith(COMPARE)) as answer:
        held[0].fulfill(json={"rows": [{**late, "status": "Already here", "reason": "Late."}]})
    answer.value.finished()
    client(page, "Cursor").click()
    expect(page.locator("#main .mirror-client")).to_have_text(["Kit", "Cursor"])
    current(page)
    assert page.evaluate("sawOld") is False


def test_replace_file_takes_the_old_rows_at_once(browser, demo, kit_file, tmp_path):
    named, repeated, bad = (tmp_path / f"{name}.json" for name in ("named", "repeated", "bad"))
    packed = PackageSkill("packed", (package_file("SKILL.md", "---\nname: packed\n---\nDo it.\n"),))
    five = json.dumps({**KIT, "items": KIT["items"][1:]})
    named.write_text(export_package(five, [packed], "Ours"))
    repeated.write_text('{"version": 1, "version": 1, "items": []}')
    bad.write_bytes(b'{"version": 1, "items": ["\xff"]}')
    grid = "#main .kit-mirror"
    error = re.compile(r"\berror\b")
    with refusing_tab(browser, demo) as (page, refused):
        sent = asked(page)
        shelf(page)
        pick(page, named)
        current(page)
        expect(title(page)).to_have_text("Ours")
        # A cancelled choice changes nothing.
        with page.expect_file_chooser():
            key(page, "kits:replace").click()
        page.wait_for_timeout(300)
        current(page)
        expect(title(page)).to_have_text("Ours")
        assert len(sent) == 1
        # While the new file is read, nothing of the old Kit is on screen.
        page.evaluate(HOLD_READS)
        pick(page, repeated, "kits:replace", keys=True)
        page.wait_for_function("held.length === 1")
        expect(rows(page)).to_have_count(0)
        expect(title(page)).to_have_text("Compare a Kit")
        expect(key(page, "kits:compare")).to_be_hidden()
        expect(key(page, "kits:replace")).to_be_focused()
        assert len(sent) == 1
        page.evaluate("held[0].read()")
        expect(line(page)).to_have_text("The top level repeats a field.")
        expect(line(page)).to_have_class(error)
        expect(page.locator(grid)).to_be_hidden()
        assert len(sent) == 2
        # Bad bytes are said with no request.
        pick(page, bad, "kits:replace")
        page.wait_for_function("held.length === 2")
        page.evaluate("held[1].read()")
        expect(line(page)).to_have_text("The file is not valid UTF-8.")
        expect(line(page)).to_have_class(error)
        expect(page.locator(grid)).to_be_hidden()
        assert len(sent) == 2
        for n, (path, name) in enumerate(((named, "Ours"), (kit_file, "Compare a Kit")), 2):
            pick(page, path, "kits:replace")
            page.wait_for_function(f"held.length === {n + 1}")
            page.evaluate(f"held[{n}].read()")
            current(page)
            expect(title(page)).to_have_text(name)
            expect(line(page)).to_have_text("")
            expect(line(page)).not_to_have_class(error)
        assert [(url.endswith(COMPARE), status) for url, status in refused] == [(True, 422)]


@pytest.mark.parametrize("end", ["read", "fail"])
@pytest.mark.parametrize("way", ["project", "client"])
def test_a_slow_replacement_does_not_follow_another_project(page, kit_file, tmp_path, way, end):
    open_kit(page, kit_file)
    sent = asked(page)
    page.evaluate(HOLD_READS)
    newer = tmp_path / "newer.json"
    newer.write_text(json.dumps({"version": 1, "items": [skill("newer")]}))
    pick(page, newer, "kits:replace")
    page.wait_for_function("held.length === 1")
    if way == "project":
        for name in ("website", "atlas"):
            pick_project(page, name)
            expect(page.locator("#where-picked")).to_have_text(name)
            expect(page.locator("#main")).not_to_have_class(re.compile("pending"))
            current(page)
    else:
        for name in ("Codex", "Claude Code"):
            client(page, name).click()
            expect(page.locator("#main .mirror-client")).to_have_text(["Kit", name])
            current(page)
    page.evaluate(f"held[0].{end}()")
    page.wait_for_timeout(300)
    current(page)
    expect(line(page)).to_have_text("")
    expect(rows(page).nth(1)).to_contain_text("Multiple copies")
    assert sent and all(r.post_data_json["text"] == kit_file.read_text() for r in sent)


def build_two(page) -> None:
    """A New Kit with two items, then back on the shelf."""
    key(page, "kits:new").click()
    for count in ("1", "2"):
        cells(page, False).first.click()
        expect(page.locator("#main .kit-mark")).to_have_text(count)
    key(page, "kits:back").click()
    expect(key(page, "kits:resume")).to_contain_text("2 items")


def test_another_project_is_followed_and_a_built_kit_waits(page, kit_file):
    shelf(page)
    build_two(page)
    pick(page, kit_file)
    current(page)
    expect(rows(page).nth(1)).to_contain_text("Multiple copies")
    atlas = project_id(page, "atlas")
    sent = asked(page)
    question = page.locator("#main .kit-ask")
    said = page.locator("#dock .toast")

    pick_project(page, "web")
    expect(page.locator("#where-picked")).to_have_text("web")
    expect(rows(page).nth(1)).not_to_contain_text("Multiple copies")
    current(page)
    expect(question).to_have_count(0)
    expect(said).to_have_count(0)
    assert sent and all(r.post_data_json["project"] not in ("", atlas) for r in sent)

    sent.clear()
    pick_project(page, "All projects")
    expect(line(page)).to_have_text("Choose a project.")
    expect(line(page)).not_to_have_class(re.compile(r"\berror\b"))
    expect(page.locator("#main .kit-mirror")).to_be_hidden()
    expect(key(page, "kits:compare")).to_be_hidden()
    expect(page.locator("#main")).not_to_have_class(re.compile("pending"))
    page.wait_for_timeout(300)
    expect(question).to_have_count(0)
    expect(said).to_have_count(0)
    assert sent == []

    key(page, "kits:back").click()
    expect(question).to_contain_text("Clear this Kit and switch?")
    # The shelf has no Open a Kit… card here: its first control has the focus.
    expect(key(page, "kit:switch")).to_be_focused()
    question.get_by_role("button", name="Cancel").click()
    expect(page.locator("#where-picked")).to_have_text("atlas")
    expect(key(page, "kits:resume")).to_contain_text("2 items")


def test_back_with_all_projects_keeps_the_focus_on_the_page(page, kit_file):
    open_kit(page, kit_file)
    pick_project(page, "All projects")
    expect(line(page)).to_have_text("Choose a project.")
    expect(page.locator("#main")).not_to_have_class(re.compile("pending"))
    key(page, "kits:back").click()
    expect(title(page)).to_have_text("Kits")
    expect(page.locator("#main")).to_contain_text("Choose a project.")
    expect(key(page, "kits:open")).to_have_count(0)
    # Nothing on this shelf takes a press: the page itself has the focus, not the body.
    expect(page.locator("#main")).to_be_focused()


def test_a_lost_client_says_the_servers_words_and_another_can_be_chosen(browser, demo, kit_file):
    said = "Codex is turned off in Kitden."

    def refuse_codex(route) -> None:
        if route.request.post_data_json["client"] == "codex":
            route.fulfill(status=409, json={"detail": said})
        else:
            route.continue_()

    with refusing_tab(browser, demo) as (page, refused):
        page.route(f"**{COMPARE}", refuse_codex)
        open_kit(page, kit_file)
        client(page, "Codex").click()
        expect(line(page)).to_have_text(said)
        expect(line(page)).to_have_class(re.compile(r"\berror\b"))
        expect(page.locator("#main .kit-mirror")).to_be_hidden()
        # The one way to try again is Compare again.
        compare_again(page)
        expect(line(page)).to_have_text(said)
        expect(page.get_by_role("button", name="Try again")).to_have_count(0)
        client(page, "Cursor").click()
        current(page)
        expect(line(page)).to_have_text("")
        assert {status for _, status in refused} == {409}


# Kitden reads Cursor again, with no press on the page.
CURSOR_ON = """async () => {
  const { postJson } = await import('/static/js/api.js');
  await postJson('/api/clients/choice', { client: 'cursor', on: true });
  await (await import('/static/js/store.js')).reload();
}"""


def turn_client(page, name: str) -> None:
    """The client's switch under Clients, pressed; the page has read the setup after it."""
    page.locator("#clients").click()
    page.locator("#drawer").get_by_role("switch", name=f"Kitden reads {name}").click()
    expect(dock(page).locator(".toast")).to_contain_text(name)
    page.locator("#drawer").get_by_role("button", name="Close").first.click()
    expect(page.locator("#drawer.open")).to_have_count(0)


def test_the_client_choice_follows_the_clients_kitden_reads(browser, kit_site):
    choices = "#main .kits-opened-acts .seg button"
    with kit_tab(browser, kit_site, (409,)) as page:
        shelf(page)
        turn_client(page, "Cursor")
        open_for(page, kit_site.kit)
        expect(page.locator(choices)).to_have_text(["Claude Code", "Codex"])
        sent = asked(page)
        turn_client(page, "Cursor")
        expect(page.locator(choices)).to_have_text(["Claude Code", "Codex", "Cursor"])
        settled(page)
        # The same client is compared.
        expect(key(page, "kits:opened-client")).to_have_text("Codex")
        assert sent and {r.post_data_json["client"] for r in sent} == {"codex"}
        client(page, "Cursor").click()
        expect(page.locator("#main .mirror-client")).to_have_text(["Kit", "Cursor"])
        settled(page)
        # The picked client goes: the page says so, and picks no other one.
        turn_client(page, "Cursor")
        expect(page.locator(choices)).to_have_text(["Claude Code", "Codex"])
        expect(line(page)).to_have_text("Cursor is turned off in Kitden.")
        expect(page.locator(f'{choices}[aria-pressed="true"]')).to_have_count(0)
        client(page, "Codex").click()
        settled(page)
        expect(line(page)).to_have_text("")
        # A choice that has the focus keeps it as the list changes, also with no Kit yet.
        key(page, "kits:back").click()
        key(page, "kits:open-link").click()
        expect(field(page)).to_be_focused()
        client(page, "Codex").focus()
        page.evaluate(CURSOR_ON)
        expect(page.locator(choices)).to_have_text(["Claude Code", "Codex", "Cursor"])
        expect(client(page, "Codex")).to_be_focused()


# What ends while the person does something else ---------------------------------------------------


def test_a_file_read_while_the_question_shows_is_dropped(page, kit_file):
    shelf(page)
    build_two(page)
    sent = asked(page)
    page.evaluate(HOLD_READS)
    pick(page, kit_file)
    page.wait_for_function("held.length === 1")
    client(page, "Codex").click()
    question = page.locator("#main .kit-ask")
    expect(question).to_contain_text("Clear this Kit and switch?")
    page.evaluate("held[0].read()")
    page.wait_for_timeout(300)
    expect(question).to_be_visible()
    expect(key(page, "kit:switch")).to_be_focused()
    question.get_by_role("button", name="Cancel").click()
    expect(key(page, "kits:resume")).to_contain_text("2 items")
    page.wait_for_timeout(300)
    expect(key(page, "kits:open")).to_be_visible()
    assert sent == []


@pytest.mark.parametrize("press", ["on nothing", "on New Kit"])
def test_a_file_read_during_a_press_waits_for_it(page, kit_file, press):
    shelf(page)
    sent = asked(page)
    page.evaluate(HOLD_READS)
    pick(page, kit_file)
    page.wait_for_function("held.length === 1")
    mouse_over(page, title(page) if press == "on nothing" else key(page, "kits:new"))
    page.mouse.down()
    page.evaluate("held[0].read()")
    page.wait_for_timeout(300)
    expect(key(page, "kits:open")).to_be_visible()
    assert sent == []
    page.mouse.up()
    if press == "on nothing":
        current(page)
        return
    # The press counts: a Kit is started, and the file does not open over it.
    expect(key(page, "kits:name")).to_be_visible()
    page.wait_for_timeout(300)
    expect(key(page, "kits:name")).to_be_visible()
    assert sent == []


def test_a_comparison_that_ends_during_a_press_is_drawn_after_it(page, kit_file):
    open_kit(page, kit_file)
    held = hold(page, f"**{COMPARE}")
    client(page, "Codex").click()
    wait_held(page, held)
    places = page.locator("#main .mirror .sk")
    expect(places).to_have_count(6)
    mouse_over(page, title(page))
    page.mouse.down()
    with page.expect_response(lambda r: r.url.endswith(COMPARE)):
        let_go(page, f"**{COMPARE}", held)
    page.wait_for_timeout(300)
    expect(places).to_have_count(6)
    expect(rows(page)).to_have_count(0)
    page.mouse.up()
    current(page)
    expect(rows(page).nth(1)).not_to_contain_text("Multiple copies")


# A failed scan, and a Kit that comes back ---------------------------------------------------------


@pytest.mark.parametrize("other", ["client", "project"])
def test_a_failed_scan_stays_said_while_another_place_is_compared(tab, sender, kit_file, other):
    open_kit(tab, kit_file, "website")
    with broken_scans(sender):
        scan_elsewhere(sender)
        expect(line(tab)).to_have_text(FAILED_SCAN)
    old(tab)
    expect(tab.locator("#topbar")).not_to_have_class(re.compile(r"\bscanning\b"))
    tab.wait_for_timeout(800)
    line(tab).evaluate(
        """node => { window.said = [];
          new MutationObserver(() => said.push(node.textContent))
            .observe(node, { childList: true, characterData: true, subtree: true }); }"""
    )
    held = hold(tab, f"**{COMPARE}")
    if other == "client":
        client(tab, "Codex").click()
    else:
        pick_project(tab, "api")
        expect(tab.locator("#where-picked")).to_have_text("api")
    wait_held(tab, held)
    expect(tab.locator("#main .mirror .sk")).to_have_count(6)
    expect(line(tab)).to_have_text(FAILED_SCAN)
    let_go(tab, f"**{COMPARE}", held)
    old(tab)
    expect(line(tab)).to_have_text(FAILED_SCAN)
    assert tab.evaluate("said") == []


def test_a_read_after_a_failed_scan_is_busy_at_once(tab, sender, kit_file):
    open_kit(tab, kit_file, "website")
    grid = tab.locator("#main .kit-mirror")
    with broken_scans(sender):
        scan_elsewhere(sender)
        expect(line(tab)).to_have_text(FAILED_SCAN)
    expect(tab.locator("#topbar")).not_to_have_class(re.compile(r"\bscanning\b"))
    tab.wait_for_timeout(800)
    expect(grid).to_have_attribute("aria-busy", "false")
    # Looked at in the same task as the read starts.
    at_once = tab.evaluate(
        """async () => {
          const { reload } = await import('/static/js/store.js');
          const read = reload();
          const busy = document.querySelector('#main .kit-mirror').getAttribute('aria-busy');
          await read;
          return busy;
        }"""
    )
    assert at_once == "true"
    expect(grid).to_have_attribute("aria-busy", "false")
    old(tab)


def test_a_kit_that_comes_back_keeps_its_name(page, kit_file, tmp_path):
    named = tmp_path / "named.json"
    packed = PackageSkill("packed", (package_file("SKILL.md", "---\nname: packed\n---\nDo it.\n"),))
    five = json.dumps({**KIT, "items": KIT["items"][1:]})
    named.write_text(export_package(five, [packed], "Ours"))
    open_kit(page, named)
    expect(title(page)).to_have_text("Ours")
    page.evaluate(HOLD_READS)
    pick(page, kit_file, "kits:replace")
    page.wait_for_function("held.length === 1")
    expect(title(page)).to_have_text("Compare a Kit")
    pick_project(page, "All projects")
    expect(line(page)).to_have_text("Choose a project.")
    expect(title(page)).to_have_text("Ours")
    expect(page.locator("#main")).not_to_have_class(re.compile("pending"))
    page.wait_for_timeout(300)
    pick_project(page, "web")
    current(page)
    expect(title(page)).to_have_text("Ours")


# Pick the missing skills and check them -----------------------------------------------------------
# The Kit of test_kits.py's kit_site, compared with Codex in atlas; GitHub answers from its table.

NOTICE = "Kitden will contact GitHub to check the selected public revisions."
NOT_SAFE = "A check shows which files would be added, not whether they are safe."
WAITS_FOR_TRAY = "Apply or cancel the changes in preview first."
# The page's own read of everything, as after a scan.
READ = "async () => { await (await import('/static/js/store.js')).reload(); }"
# A change of another kind joins the tray, as a press elsewhere on the page puts it there.
FILL_TRAY = """async () => {
  const { addToTray } = await import('/static/js/tray.js');
  await addToTray({ action: 'skill.limit', targets: [{ client: 'claude_code' }],
    params: { fraction: 0.02 } });
}"""


def settled(page) -> None:
    """The rows on screen are of now."""
    expect(page.locator("#main .kit-mirror")).not_to_have_class(re.compile(r"\bkit-old\b"))
    expect(page.locator("#main .kit-mirror")).to_have_attribute("aria-busy", "false")
    expect(rows(page)).not_to_have_count(0)


def faded(page) -> None:
    expect(page.locator("#main .kit-mirror")).to_have_class(re.compile(r"\bkit-old\b"))


def open_for(page, path, project: str = "atlas", name: str = "Codex") -> None:
    """The Kit opened and compared with the client called `name`."""
    shelf(page, project)
    pick(page, path)
    settled(page)
    client(page, name).click()
    expect(page.locator("#main .mirror-client")).to_have_text(["Kit", name])
    settled(page)


def want(page, name: str, to: str = "Codex"):
    return page.locator("#main").get_by_role("button", name=f"Add {name} to {to}", exact=True)


def item(page, name: str):
    exact = re.compile(rf"^{re.escape(name)}$")
    return rows(page).filter(has=page.locator(f"{CELL}:first-child .cut", has_text=exact))


def picked(page, *names: str) -> None:
    """Exactly these skills are picked."""
    on = page.locator('#main button.mirror-cell[aria-pressed="true"]')
    expect(on.locator(".cut")).to_have_text(list(names))


def words(page):
    return page.locator("#main .kit-build-foot .kit-room-line")


def off(page, name: str) -> None:
    expect(key(page, name)).to_have_attribute("aria-disabled", "true")


def on(page, name: str) -> None:
    expect(key(page, name)).to_be_visible()
    expect(key(page, name)).not_to_have_attribute("aria-disabled", "true")


def notice(page) -> None:
    """Check selected sources, pressed; the notice shows."""
    on(page, "kits:check")
    key(page, "kits:check").click()
    expect(words(page)).to_contain_text(NOTICE)
    on(page, "kits:confirm")


def check(page):
    """The yes after the notice: the resolve answer."""
    with page.expect_response(lambda r: r.url.endswith(RESOLVE)) as answer:
        key(page, "kits:confirm").click()
    return answer.value


def state_of(page, name: str):
    return item(page, name).locator(".kit-item-state")


def read_again(page) -> None:
    """The page reads the setup, and the Kit is compared after it."""
    with page.expect_response(lambda r: r.url.endswith(COMPARE)):
        page.evaluate(READ)


def rescan(page) -> None:
    with page.expect_response(lambda r: r.url.endswith(COMPARE)):
        page.locator("#rescan").click()
    expect(page.locator("#topbar")).not_to_have_class(re.compile(r"\bscanning\b"))
    page.wait_for_timeout(800)
    settled(page)


def file_skill(name: str, text: str = "Do it.\n") -> PackageSkill:
    text = f"---\nname: {name}\ndescription: About {name}.\n---\n{text}"
    return PackageSkill(name, (package_file("SKILL.md", text),))


def with_files(site, items: list | None, *skills: PackageSkill) -> None:
    """The site's Kit file holds these items and carries these skills."""
    kit = None if items is None else json.dumps({"version": 1, "items": items})
    site.kit.write_text(export_package(kit, list(skills)))


@pytest.fixture
def scan_site(tmp_path, monkeypatch):
    """Sandbox B, whose scans a test can hold, and GitHub's table, put in once the page is made.
    The Kit's tidy is Missing there, and Kitden has no copy of it."""
    with sandbox_page(make_sandbox_b, tmp_path / "b", monkeypatch) as site:
        site.seen = recorded_github(monkeypatch)
        site.kit = add_kit(tmp_path)
        yield site


def test_only_missing_skills_have_a_plus_and_a_pick_asks_nothing(browser, kit_site):
    mixed_kit(kit_site)
    with kit_tab(browser, kit_site) as page:
        open_for(page, kit_site.kit)
        asks = [resolves(page), asked(page)]
        expect(rows(page)).to_have_count(6)
        presses = rows(page).get_by_role("button")
        expect(presses).to_have_count(2)
        for name in ("tidy", "fmt"):
            expect(want(page, name)).to_have_attribute("aria-pressed", "false")
        sign = item(page, "api-style").get_by_role("img", name="Same files")
        expect(sign).to_have_attribute("title", "Same files")
        expect(item(page, "code-review")).to_contain_text("Multiple copies")
        off(page, "kits:check")
        want(page, "tidy").click()
        expect(want(page, "tidy")).to_have_attribute("aria-pressed", "true")
        expect(item(page, "tidy").locator(".mirror-arrow")).to_have_class(re.compile("checked"))
        picked(page, "tidy")
        on(page, "kits:check")
        want(page, "tidy").click()
        picked(page)
        off(page, "kits:check")
        page.wait_for_timeout(300)
        assert asks == [[], []] and kit_site.seen == []


def test_the_notice_comes_before_github_and_cancel_sends_nothing(browser, kit_site):
    with kit_tab(browser, kit_site) as page:
        sent = resolves(page)
        open_for(page, kit_site.kit)
        for name in ("tidy", "fmt"):
            want(page, name).click()
        notice(page)
        expect(words(page)).to_have_text(f"2 sources to check. {NOTICE}")
        expect(key(page, "kits:check")).to_be_hidden()
        refs = page.locator("#main .kit-build-foot details.tech")
        refs.locator("summary").click()
        for said in (KIT_REPO, KIT_SHA, "skills/tidy", "skills/fmt"):
            expect(refs).to_contain_text(said)
        key(page, "kits:cancel").click()
        expect(words(page)).to_have_text("")
        expect(refs).to_have_count(0)
        on(page, "kits:check")
        page.wait_for_timeout(300)
        assert sent == [] and kit_site.seen == []
        picked(page, "tidy", "fmt")
        notice(page)
        check(page)
        for name in ("tidy", "fmt"):
            expect(state_of(page, name)).to_have_text("Checked")
        expect(words(page)).to_have_text(NOT_SAFE)
        assert [r.post_data_json for r in sent] == [
            {
                "project": project_id(page, "atlas"),
                "client": "codex",
                "text": kit_site.kit.read_text(),
                "rows": [1, 2],
            }
        ]
        assert set(kit_site.seen) == github_asks("tidy", "fmt")


def test_select_all_picks_only_the_missing_skills(browser, kit_site):
    mixed_kit(kit_site)
    notes = file_skill("notes")
    with_files(kit_site, json.loads(kit_site.kit.read_text())["items"], notes)
    with kit_tab(browser, kit_site) as page:
        sent = resolves(page)
        open_for(page, kit_site.kit)
        expect(rows(page)).to_have_count(7)
        every = key(page, "kits:want-all")
        expect(every).to_have_text("Select all")
        every.click()
        picked(page, "tidy", "fmt", "notes")
        expect(every).to_have_text("Clear selection")
        every.click()
        picked(page)
        expect(every).to_have_text("Select all")
        every.click()
        notice(page)
        expect(words(page)).to_have_text(f"2 sources to check. {NOTICE}")
        check(page)
        expect(state_of(page, "notes")).to_have_text("Checked")
        assert [r.post_data_json["rows"] for r in sent] == [[1, 2, 7]]

        # notes is put in the project by hand, with the same files.
        folder = kit_site.home / "work/atlas" / SKILLS / "notes"
        write_skill(folder, {f.path: f.text for f in notes.files})
        rescan(page)
        expect(want(page, "notes")).to_have_count(0)
        expect(item(page, "notes")).to_have_attribute("data-kit", re.compile("here|same"))
        picked(page, "tidy", "fmt")
        expect(every).to_have_text("Clear selection")

        with_files(kit_site, [{"kind": "mcp", "registry": "org.example/reviews"}], notes)
        pick(page, kit_site.kit, "kits:replace")
        expect(rows(page)).to_have_count(2)
        off(page, "kits:want-all")
        off(page, "kits:check")


def test_only_the_picked_reference_is_asked_from_github(browser, kit_site):
    with kit_tab(browser, kit_site) as page:
        open_for(page, kit_site.kit)
        want(page, "tidy").click()
        notice(page)
        expect(words(page)).to_have_text(f"1 source to check. {NOTICE}")
        expect(page.locator("#main .kit-build-foot")).not_to_contain_text("skills/fmt")
        answer = check(page)
        assert [row["ordinal"] for row in answer.json()["rows"]] == [1]
        assert set(kit_site.seen) == github_asks("tidy")
        expect(state_of(page, "tidy")).to_have_text("Checked")
        expect(state_of(page, "fmt")).to_have_count(0)


def test_a_checked_rows_details_show_what_would_be_added(browser, kit_site):
    with kit_tab(browser, kit_site) as page:
        open_for(page, kit_site.kit)
        key(page, "kits:want-all").click()
        notice(page)
        check(page)
        expect(words(page)).to_have_text(NOT_SAFE)
        for name in ("tidy", "fmt"):
            shown = item(page, name).locator("details")
            expect(shown).not_to_have_attribute("open", "")
            shown.locator("summary").click()
            expect(shown.locator("summary + *")).to_have_text(name)
            expect(shown).to_contain_text(f"/work/atlas/{SKILLS}/{name}Read by")
            expect(shown).to_contain_text(re.compile("Read by.*Codex"))
            expect(shown.get_by_role("link", name="Open on GitHub")).to_have_attribute(
                "href", f"https://github.com/{KIT_REPO}/tree/{KIT_SHA}/skills/{name}"
            )
        cut = "Only the start of SKILL.md is shown."
        expect(item(page, "fmt")).to_contain_text("run.sh · Script")
        expect(item(page, "fmt")).to_contain_text(cut)
        expect(item(page, "tidy")).not_to_contain_text(cut)


def test_a_skill_the_file_carries_is_checked_at_once_offline(browser, kit_site):
    plain = file_skill("notes", "Two  spaces,\n\ta tab & <b>markup</b>.\n")
    runs = file_skill("runner", "!`date`\n")
    with_files(kit_site, None, plain, runs)
    with kit_tab(browser, kit_site) as page:
        sent = resolves(page)
        open_for(page, kit_site.kit)
        page.evaluate(
            """() => { window.said = [];
              const foot = document.querySelector('#main .kit-build-foot');
              new MutationObserver(() => said.push(foot.textContent))
                .observe(foot, { childList: true, characterData: true, subtree: true }); }"""
        )
        key(page, "kits:want-all").click()
        key(page, "kits:check").click()
        for name in ("notes", "runner"):
            expect(state_of(page, name)).to_have_text("Checked")
            item(page, name).locator("summary").click()
        shown = item(page, "notes")
        assert shown.locator("pre").evaluate("n => n.textContent") == plain.files[0].text
        expect(shown).to_contain_text("SourceKit file")
        expect(shown.get_by_role("link")).to_have_count(0)
        fact = "Claude Code can run commands from this skill by itself."
        expect(item(page, "runner")).to_contain_text(fact)
        expect(shown).not_to_contain_text(fact)
        assert len(sent) == 1 and kit_site.seen == []
        assert not any("GitHub" in said for said in page.evaluate("said"))


def test_a_failed_check_beside_a_passed_one_says_why(browser, kit_site):
    doc = json.loads(kit_site.kit.read_text())
    doc["items"][1] = kit_skill("fmt", GONE_SHA)
    kit_site.kit.write_text(json.dumps(doc))
    with kit_tab(browser, kit_site) as page:
        sent = resolves(page)
        open_for(page, kit_site.kit)
        key(page, "kits:want-all").click()
        notice(page)
        reason = check(page).json()["rows"][1]["reason"]
        assert reason == "GitHub has no public copy of this skill at this commit."
        expect(item(page, "fmt")).to_contain_text(reason)
        expect(state_of(page, "fmt")).to_be_hidden()
        expect(state_of(page, "tidy")).to_have_text("Checked")
        expect(page.get_by_role("button", name=re.compile("^Preview"))).to_have_count(0)
        # The step stands again; the reason goes with its result.
        on(page, "kits:check")
        want(page, "fmt").click()
        expect(item(page, "fmt")).not_to_contain_text(reason)
        expect(state_of(page, "tidy")).to_have_count(0)
        notice(page)
        check(page)
        expect(state_of(page, "tidy")).to_have_text("Checked")
        assert [r.post_data_json["rows"] for r in sent] == [[1, 2], [1]]
        # Only the one that passed goes to the tray.
        batches = asks_to(page, BATCH)
        preview(page, 1)
        assert [len(r.post_data_json["requests"]) for r in batches] == [1]
        expect(dock(page)).to_contain_text("Add tidy to Codex")


def test_a_read_that_a_newer_one_overtook_is_ignored(browser, kit_site):
    with kit_tab(browser, kit_site) as page:
        open_for(page, kit_site.kit)
        want(page, "tidy").click()
        held: list = []
        page.route("**/api/overview*", held_first(held))
        page.evaluate(
            """async () => { const { reload } = await import('/static/js/store.js');
              window.first = reload().then(() => { window.firstOver = true; }); }"""
        )
        wait_held(page, held)
        read_again(page)
        settled(page)
        notice(page)
        check(page)
        expect(state_of(page, "tidy")).to_have_text("Checked")
        compared = asked(page)
        held[0].continue_()
        wait_until(page, lambda: page.evaluate("window.firstOver === true"), "the read did not end")
        page.wait_for_timeout(500)
        expect(state_of(page, "tidy")).to_have_text("Checked")
        assert compared == []


def test_a_read_ends_the_notice_and_drops_a_check_on_its_way(browser, kit_site):
    with kit_tab(browser, kit_site) as page:
        sent = resolves(page)
        open_for(page, kit_site.kit)
        want(page, "tidy").click()
        notice(page)
        rescan(page)
        expect(words(page)).to_have_text("")
        expect(key(page, "kits:confirm")).to_be_hidden()
        picked(page, "tidy")
        assert sent == [] and kit_site.seen == []

        held = hold(page, f"**{RESOLVE}")
        notice(page)
        key(page, "kits:confirm").click()
        wait_held(page, held)
        rescan(page)
        with page.expect_response(lambda r: r.url.endswith(RESOLVE)):
            let_go(page, f"**{RESOLVE}", held)
        page.wait_for_timeout(300)
        expect(state_of(page, "tidy")).to_have_count(0)
        expect(words(page)).to_have_text("")
        picked(page, "tidy")
        on(page, "kits:check")


def test_a_scan_the_page_did_not_hear_of_stops_the_check(browser, scan_site):
    with kit_tab(browser, scan_site) as page:
        page.evaluate(f"location.hash = '#kits?project={project_id(page, 'api')}'")
        hold(page, "**/api/events")
        page.reload()
        open_for(page, scan_site.kit, "api")
        sent = resolves(page)
        state = scan_site.app.state.inventory
        want(page, "tidy").click()
        notice(page)
        with slow_scans(scan_site) as (began, go):
            scan_elsewhere(scan_site)
            assert began.wait(15)
            expect(words(page)).to_contain_text(NOTICE)
            answer = check(page)
            assert answer.json() == {"rows": [], "rescanning": True}
            faded(page)
            page.wait_for_timeout(300)
            assert len(sent) == 1 and scan_site.seen == []
            picked(page, "tidy")
            off(page, "kits:check")
            expect(key(page, "kits:confirm")).to_be_hidden()
            go.set()
            wait_until(page, lambda: not state.rescanning, "the scan did not end")
        compare_again(page)
        settled(page)
        picked(page, "tidy")
        notice(page)
        check(page)
        expect(state_of(page, "tidy")).to_have_text("Checked")
        assert set(scan_site.seen) == github_asks("tidy")


def press_down(page, node, way: str) -> None:
    if way == "mouse":
        mouse_over(page, node)
        page.mouse.down()
    else:
        node.focus()
        page.keyboard.down("Space")


def press_up(page, way: str) -> None:
    if way == "mouse":
        page.mouse.up()
    else:
        page.keyboard.up("Space")
    page.wait_for_timeout(300)


@pytest.mark.parametrize("way", ["mouse", "space"])
def test_a_press_that_a_read_crosses(browser, kit_site, way):
    items = json.loads(kit_site.kit.read_text())["items"]
    with_files(kit_site, items, file_skill("notes"))
    other = {"on": False}

    def compared(route) -> None:
        found = route.fetch().json()
        if other["on"]:
            found["rows"][2].update(key="here", status="Already here", reason="Now.")
        route.fulfill(json=found)

    with kit_tab(browser, kit_site) as page:
        page.route(f"**{COMPARE}", compared)
        sent = resolves(page)
        open_for(page, kit_site.kit)
        # A plus counts: the skill is still Missing.
        other["on"] = way == "mouse"
        press_down(page, want(page, "notes"), way)
        read_again(page)
        page.wait_for_timeout(300)
        press_up(page, way)
        picked(page, "notes")
        settled(page)
        if way == "mouse":
            expect(item(page, "team-tools")).to_have_attribute("data-kit", "here")

        # A step does nothing: its comparison is another one now.
        press_down(page, key(page, "kits:check"), way)
        read_again(page)
        page.wait_for_timeout(300)
        press_up(page, way)
        assert sent == []
        picked(page, "notes")
        on(page, "kits:check")

        want(page, "notes").click()
        want(page, "tidy").click()
        notice(page)
        press_down(page, key(page, "kits:confirm"), way)
        read_again(page)
        page.wait_for_timeout(300)
        press_up(page, way)
        assert sent == [] and kit_site.seen == []
        expect(key(page, "kits:confirm")).to_be_hidden()
        picked(page, "tidy")
        # The next press counts.
        notice(page)
        check(page)
        expect(state_of(page, "tidy")).to_have_text("Checked")


def test_a_step_that_was_off_at_the_press_does_nothing(browser, kit_site):
    with kit_tab(browser, kit_site) as page:
        sent = resolves(page)
        open_for(page, kit_site.kit)
        want(page, "tidy").click()
        held = hold(page, f"**{COMPARE}")
        key(page, "kits:compare").click()
        wait_held(page, held)
        off(page, "kits:check")
        press_down(page, key(page, "kits:check"), "mouse")
        with page.expect_response(lambda r: r.url.endswith(COMPARE)):
            let_go(page, f"**{COMPARE}", held)
        page.wait_for_timeout(300)
        press_up(page, "mouse")
        settled(page)
        expect(words(page)).to_have_text("")
        notice(page)
        assert sent == []


def test_a_held_enter_stops_at_the_notice(browser, kit_site):
    with kit_tab(browser, kit_site) as page:
        sent = resolves(page)
        open_for(page, kit_site.kit)
        want(page, "tidy").click()
        key(page, "kits:check").focus()
        for _ in range(6):
            page.keyboard.down("Enter")  # each one after the first is a repeat
            page.wait_for_timeout(60)
        expect(words(page)).to_contain_text(NOTICE)
        expect(key(page, "kits:confirm")).to_be_focused()
        page.keyboard.up("Enter")
        page.wait_for_timeout(300)
        assert sent == [] and kit_site.seen == []
        with page.expect_response(lambda r: r.url.endswith(RESOLVE)):
            page.keyboard.press("Enter")
        expect(state_of(page, "tidy")).to_have_text("Checked")


def test_a_held_enter_keeps_what_an_offline_check_said(browser, kit_site):
    items = json.loads(kit_site.kit.read_text())["items"]
    with_files(kit_site, items, file_skill("notes"))
    with kit_tab(browser, kit_site) as page:
        sent = resolves(page)
        open_for(page, kit_site.kit)
        want(page, "notes").click()
        key(page, "kits:check").focus()
        page.keyboard.down("Enter")
        expect(state_of(page, "notes")).to_have_text("Checked")
        # The step went: the focus is on Preview (1) while Enter is still down.
        expect(key(page, "kits:preview")).to_be_focused()
        for _ in range(5):  # an odd count: presses that pass would not undo each other
            page.keyboard.down("Enter")
            page.wait_for_timeout(60)
        page.keyboard.up("Enter")
        page.wait_for_timeout(300)
        expect(state_of(page, "notes")).to_have_text("Checked")
        picked(page, "notes")
        assert len(sent) == 1 and kit_site.seen == []
        expect(page.locator("#dock .tray")).to_have_count(0)
        # A press of its own works.
        page.keyboard.press("Enter")
        expect(state_of(page, "notes")).to_have_text("In preview")


@pytest.mark.parametrize("name", ["Enter", "Space"])
def test_a_held_key_presses_a_plus_once(browser, kit_site, name):
    with kit_tab(browser, kit_site) as page:
        open_for(page, kit_site.kit)
        plus = want(page, "tidy")
        plus.evaluate(
            """n => { window.turns = 0;
              new MutationObserver((all) => { turns += all.length; })
                .observe(n, { attributes: true, attributeFilter: ['aria-pressed'] }); }"""
        )
        plus.focus()
        for _ in range(6):
            page.keyboard.down(name)
            page.wait_for_timeout(60)
        page.keyboard.up(name)
        page.wait_for_timeout(300)
        assert page.evaluate("turns") == 1
        picked(page, "tidy")
        page.keyboard.press(name)
        picked(page)


def test_a_double_click_stops_at_the_notice(browser, kit_site):
    with kit_tab(browser, kit_site) as page:
        sent = resolves(page)
        # So low that the foot stands at the window's end: its last row stays in one place.
        page.set_viewport_size({"width": 1280, "height": 420})
        open_for(page, kit_site.kit)
        want(page, "tidy").click()
        first = key(page, "kits:check").bounding_box()
        notice(page)
        then = key(page, "kits:confirm").bounding_box()
        key(page, "kits:cancel").click()
        on(page, "kits:check")
        # A place that both buttons cover, one after the other.
        x, y = then["x"] + then["width"] / 2, then["y"] + then["height"] / 2
        assert first["x"] < x < first["x"] + first["width"]
        assert first["y"] < y < first["y"] + first["height"]
        page.mouse.dblclick(x, y)
        page.wait_for_timeout(500)
        expect(words(page)).to_contain_text(NOTICE)
        assert sent == [] and kit_site.seen == []
        check(page)
        expect(state_of(page, "tidy")).to_have_text("Checked")


@pytest.mark.parametrize("when", ["before", "notice", "press", "check out"])
def test_a_filled_tray_keeps_the_kit_out(browser, kit_site, when):
    dock_title = "#dock b"
    with kit_tab(browser, kit_site) as page:
        sent = resolves(page)
        if when == "before":
            page.evaluate(FILL_TRAY)
            expect(page.locator(dock_title).first).to_be_visible()
        open_for(page, kit_site.kit)
        want(page, "tidy").click()
        held: list = []
        if when != "before":
            notice(page)
            if when == "press":
                press_down(page, key(page, "kits:confirm"), "mouse")
            elif when == "check out":
                held = hold(page, f"**{RESOLVE}")
                key(page, "kits:confirm").click()
                wait_held(page, held)
            page.evaluate(FILL_TRAY)
            if when == "press":
                page.wait_for_timeout(300)
                press_up(page, "mouse")
            elif when == "check out":
                with page.expect_response(lambda r: r.url.endswith(RESOLVE)):
                    let_go(page, f"**{RESOLVE}", held)
                expect(state_of(page, "tidy")).to_have_text("Checked")
        expect(words(page)).to_have_text(WAITS_FOR_TRAY)
        shown = page.locator(dock_title).first
        said = shown.inner_text()
        assert said and "tidy" not in said
        for name in ("check", "confirm", "cancel"):
            expect(key(page, f"kits:{name}")).to_be_hidden()
        expect(page.locator("#main").get_by_role("button", name="Preview")).to_have_count(0)
        assert len(sent) == (1 if when == "check out" else 0)
        page.wait_for_timeout(300)
        expect(shown).to_have_text(said)
        page.locator("#dock").get_by_role("button", name="Cancel").click()
        picked(page, "tidy")
        if when == "check out":
            expect(words(page)).to_have_text(NOT_SAFE)
            expect(state_of(page, "tidy")).to_have_text("Checked")
            preview_button(page, 1)
            return
        assert kit_site.seen == []
        if when == "before":
            notice(page)
        expect(words(page)).to_contain_text(NOTICE)
        check(page)
        expect(state_of(page, "tidy")).to_have_text("Checked")
        preview_button(page, 1)


def test_a_slow_check_hands_the_focus_to_the_preview(browser, kit_site):
    with kit_tab(browser, kit_site) as page:
        sent = resolves(page)
        open_for(page, kit_site.kit)
        want(page, "tidy").click()
        key(page, "kits:check").focus()
        page.keyboard.press("Enter")
        confirm = key(page, "kits:confirm")
        expect(confirm).to_be_focused()
        held = hold(page, f"**{RESOLVE}")
        page.keyboard.press("Enter")
        wait_held(page, held)
        page.wait_for_timeout(400)
        off(page, "kits:confirm")
        off(page, "kits:cancel")
        assert confirm.evaluate("n => n.disabled") is False
        expect(confirm).to_be_focused()
        expect(words(page)).to_have_text(f"1 source to check. {NOTICE}")
        page.keyboard.press("Enter")
        page.wait_for_timeout(300)
        assert len(sent) == 1
        let_go(page, f"**{RESOLVE}", held)
        expect(state_of(page, "tidy")).to_have_text("Checked")
        expect(key(page, "kits:preview")).to_be_focused()
        expect(key(page, "kits:preview")).to_have_text("Preview (1)")


SAME_START = "a-very-long-name-of-a-skill-with-the-same-start-as"
TWINS = [f"{SAME_START}-one", f"{SAME_START}-two"]
LONG_SERVER = "org.example/a-very-long-name-of-a-server-that-does-not-fit-here"


@pytest.fixture
def twin_files(monkeypatch):
    """GitHub has two skills whose names differ only at their ends."""
    for name in TWINS:
        text = f"---\nname: {name}\ndescription: One of two.\n---\nDo it.\n"
        monkeypatch.setitem(GITHUB_FILES, f"skills/{name}/SKILL.md", text)


# Whether the words of `n` show whole, inside the cell that holds them and inside the window.
SHOWN_WHOLE = """n => {
  const range = document.createRange();
  range.selectNodeContents(n);
  const words = range.getBoundingClientRect();
  const cell = n.closest('.mirror-cell').getBoundingClientRect();
  return words.width > 0 && words.left >= cell.left && words.right <= cell.right
    && words.top >= cell.top && words.bottom <= cell.bottom && cell.left >= 0
    && cell.right <= innerWidth && n.scrollWidth <= n.clientWidth
    && getComputedStyle(n).opacity === '1';
}"""


def test_two_long_names_can_be_told_apart_at_390(browser, twin_files, kit_site):
    assert len(SAME_START) == 50
    items = [*map(kit_skill, TWINS), {"kind": "mcp", "registry": LONG_SERVER}]
    kit_site.kit.write_text(json.dumps({"version": 1, "items": items}))
    context = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True)
    page, errors = new_tab(context, kit_site.url)

    def told_apart() -> None:
        for name in (*TWINS, LONG_SERVER):
            cut = item(page, name).locator(f"{CELL}:first-child .cut")
            expect(cut).to_have_text(name)
            assert cut.evaluate(SHOWN_WHOLE), f"{name} is not whole"
        for name in TWINS:
            expect(want(page, name)).to_be_visible()
        fits(page)
        assert not page.evaluate("document.documentElement.scrollWidth > innerWidth")

    try:
        open_for(page, kit_site.kit)
        told_apart()
        key(page, "kits:want-all").tap()
        key(page, "kits:check").tap()
        expect(words(page)).to_have_text(f"2 sources to check. {NOTICE}")
        page.locator("#main .kit-build-foot details.tech summary").tap()
        told_apart()
        # Two rows, the words first.
        line_box = words(page).bounding_box()
        for name in ("confirm", "cancel"):
            box = key(page, f"kits:{name}").bounding_box()
            assert box["y"] >= line_box["y"] + line_box["height"]
            assert box["x"] + box["width"] <= 390
        key(page, "kits:confirm").tap()
        for name in TWINS:
            expect(state_of(page, name)).to_have_text("Checked")
            shown = item(page, name).locator("details")
            shown.locator("summary").tap()
            expect(shown.locator("summary + *")).to_have_text(name)
        told_apart()
    finally:
        context.close()
    assert errors == []


def test_only_an_opened_kit_wraps_a_long_name(browser, kit_site):
    skill_file = {"SKILL.md": f"---\nname: {LONG}\ndescription: Unit testing.\n---\n"}
    write_skill(kit_site.home / ".claude/skills" / LONG, skill_file)
    kit_site.kit.write_text(json.dumps({"version": 1, "items": [kit_skill(LONG)]}))

    def lines(cut) -> tuple[float, bool]:
        """How many lines the name takes, and whether it is cut."""
        expect(cut).to_be_visible()
        return cut.evaluate(
            """n => { const range = document.createRange(); range.selectNodeContents(n);
              const tops = new Set([...range.getClientRects()].map((r) => Math.round(r.top)));
              return [tops.size, n.scrollWidth > n.clientWidth]; }"""
        )

    with kit_tab(browser, kit_site) as page:
        open_for(page, kit_site.kit)
        assert lines(item(page, LONG).locator(".cut").first) == [2, False]
        key(page, "kits:back").click()
        client(page, "Claude Code").click()
        key(page, "kits:new").click()
        built = page.locator("#main .kit-mirror .mirror-cell .cut", has_text=LONG).first
        assert lines(built) == [1, True]
        page.get_by_role("link", name="Library", exact=True).click()
        for name in ("claude_code", "codex"):
            page.locator(f'[data-focus="block:client:{name}"]').click()
        compared = page.locator("#drawer .mirror-cell .cut", has_text=LONG).first
        assert lines(compared) == [1, True]


def test_an_opened_kit_fits_every_width(browser, twin_files, kit_site):
    items = [*map(kit_skill, TWINS), {"kind": "mcp", "registry": LONG_SERVER}]
    kit_site.kit.write_text(json.dumps({"version": 1, "items": items}))
    with kit_tab(browser, kit_site) as page:

        def every_width() -> None:
            for width in WIDTHS:
                page.set_viewport_size({"width": width, "height": 800})
                fits(page)
                assert not page.evaluate("document.documentElement.scrollWidth > innerWidth"), width

        open_for(page, kit_site.kit)
        every_width()
        for name in TWINS:
            want(page, name).click()
        notice(page)
        page.locator("#main .kit-build-foot details.tech summary").click()
        every_width()
        check(page)
        for name in TWINS:
            expect(state_of(page, name)).to_have_text("Checked")
            item(page, name).locator("details summary").click()
        every_width()


@pytest.mark.parametrize("width", [390, 1280])
def test_the_opened_kits_foot_stays_in_view(browser, kit_site, width):
    items = [kit_skill(f"long-{number:02}") for number in range(50)]
    kit_site.kit.write_text(json.dumps({"version": 1, "items": items}))
    with kit_tab(browser, kit_site) as page:
        page.set_viewport_size({"width": width, "height": 800})
        open_for(page, kit_site.kit)
        expect(rows(page)).to_have_count(50)
        content = page.locator("#content")
        assert content.evaluate("n => n.scrollHeight > 2 * n.clientHeight")
        for end in (0, 1):
            content.evaluate("(n, end) => { n.scrollTop = end * n.scrollHeight; }", end)
            expect(key(page, "kits:check")).to_be_in_viewport(ratio=1)
        # A row reached by Tab, down or up, is never under the foot or the top bar.
        content.evaluate("n => { n.scrollTop = 0; }")
        want(page, "long-00").focus()
        for back in ("", "Shift+"):
            for _ in range(30):
                page.keyboard.press(back + tab_key(page))
                assert page.evaluate(CLEAR), page.evaluate("document.activeElement.outerHTML")


def test_a_scan_keeps_the_scroll_away_from_the_opened_kits_row_in_focus(browser, kit_site):
    items = [kit_skill(f"long-{number:02}") for number in range(50)]
    kit_site.kit.write_text(json.dumps({"version": 1, "items": items}))
    with kit_tab(browser, kit_site) as page:
        page.set_viewport_size({"width": 1280, "height": 800})
        open_for(page, kit_site.kit)
        expect(rows(page)).to_have_count(50)
        want(page, "long-00").focus()
        scroll_stays_over_a_scan(page)


def test_reduced_motion_changes_an_opened_kit_at_once(browser, kit_site):
    with kit_tab(browser, kit_site) as page:
        page.emulate_media(reduced_motion="reduce")
        open_for(page, kit_site.kit)
        page.wait_for_function("() => document.getAnimations().length === 0", timeout=15_000)
        plus = want(page, "tidy")
        plus.focus()
        arrow = plus.locator("xpath=preceding-sibling::*[1]")
        running, shaft = plus.evaluate(
            """async (node) => {
              const seen = [];
              const look = () => seen.push(document.getAnimations().length);
              node.click();
              look();
              // The page draws the arrow by itself, not as an animation: a check at once.
              const shaft = node.previousElementSibling.firstElementChild.style.opacity;
              for (let n = 0; n < 5; n++) {
                await new Promise(requestAnimationFrame);
                look();
              }
              return [seen, shaft];
            }"""
        )
        assert running == [0] * 6
        assert shaft == "0"
        expect(arrow).to_have_class(re.compile(r"\bchecked\b"))
        picked(page, "tidy")


def test_the_project_changes_at_390_while_a_kit_is_open(page, kit_file):
    page.set_viewport_size({"width": 390, "height": 844})
    open_kit(page, kit_file)
    expect(rows(page).nth(1)).to_contain_text("Multiple copies")
    pick_project(page, "web")
    expect(page.locator("#where-picked")).to_have_text("web")
    expect(rows(page).nth(1)).not_to_contain_text("Multiple copies")
    current(page)
    expect(title(page)).to_have_text("Compare a Kit")
    expect(key(page, "kits:back")).to_be_visible()
    fits(page)
    assert not page.evaluate("document.documentElement.scrollWidth > innerWidth")


def test_a_pick_keeps_focus_and_the_other_rows_nodes(browser, kit_site):
    with kit_tab(browser, kit_site) as page:
        open_for(page, kit_site.kit)
        for row in rows(page).all():
            row.evaluate("n => { n.dataset.kept = '1'; }")
        fmt = want(page, "fmt")
        fmt.focus()
        page.keyboard.press("Space")
        picked(page, "fmt")
        expect(fmt).to_be_focused()
        expect(page.locator("#main .kit-item[data-kept]")).to_have_count(4)
        # A read with the same rows leaves them too.
        read_again(page)
        settled(page)
        picked(page, "fmt")
        expect(fmt).to_be_focused()
        expect(page.locator("#main .kit-item[data-kept]")).to_have_count(4)


def test_a_focused_row_that_is_here_now_hands_the_focus_on(browser, kit_site):
    here = {"on": False}

    def compared(route) -> None:
        found = route.fetch().json()
        if here["on"]:
            found["rows"][0].update(key="here", status="Already here", reason="Now.")
        route.fulfill(json=found)

    with kit_tab(browser, kit_site) as page:
        page.route(f"**{COMPARE}", compared)
        open_for(page, kit_site.kit)
        want(page, "tidy").focus()
        here["on"] = True
        read_again(page)
        settled(page)
        expect(want(page, "tidy")).to_have_count(0)
        expect(want(page, "fmt")).to_be_focused()


def test_the_demo_never_checks_a_source(page, kit_file):
    sent = resolves(page)
    open_kit(page, kit_file)
    expect(rows(page).nth(3)).to_contain_text("Missing")
    expect(rows(page).get_by_role("button")).to_have_count(0)
    expect(page.locator("#main .kit-build-foot")).to_be_hidden()
    expect(page.locator("#main")).not_to_contain_text("GitHub")
    assert sent == []


# Preview the checked skills, and Apply ------------------------------------------------------------
# "Preview (N)" hands the checked skills to the tray; only the tray's Apply writes.

BATCH = "/api/batch/preview"
TIDY = f"work/atlas/{SKILLS}/tidy"
ADDED = {
    TIDY,
    f"{TIDY}/SKILL.md",
    f"work/atlas/{SKILLS}/fmt",
    f"work/atlas/{SKILLS}/fmt/SKILL.md",
    f"work/atlas/{SKILLS}/fmt/run.sh",
}
# What the dock says of a preview that went stale or was lost, or of an Apply that failed.
DOCK_TROUBLE = (
    "Settings changed since this preview",
    "Preview again",
    "Nothing was changed",
    "Could not confirm",
    "Check Changes",
    "Could not prepare",
)
# Whether the focus is ever on nothing, looked at in every frame from now on.
WATCH_FOCUS = """() => {
  window.lostFocus = 0;
  const look = () => {
    if (!document.activeElement || document.activeElement === document.body) window.lostFocus += 1;
    requestAnimationFrame(look);
  };
  look();
}"""
FOCUSED = """() => { const at = document.activeElement;
  return at.dataset.focus || at.id || at.tagName; }"""


def dock(page):
    return page.locator("#dock")


def tray_apply(page):
    return page.locator('#dock [data-focus="tray:apply"]')


def asks_to(page, end: str) -> list:
    """Every request whose address ends so, from now on."""
    sent: list = []
    page.on("request", lambda r: r.url.endswith(end) and sent.append(r))
    return sent


def answer_to(page, end: str):
    return page.expect_response(lambda r: r.url.endswith(end))


def preview_button(page, count: int):
    """Preview (N), which takes a press."""
    node = key(page, "kits:preview")
    expect(node).to_be_visible()
    expect(node).to_have_text(f"Preview ({count})")
    expect(node).not_to_have_attribute("aria-disabled", "true")
    return node


def pick_and_check(page, *names: str, to: str = "Codex"):
    """Exactly these skills picked and checked: the resolve answer."""
    for name in names:
        if want(page, name, to).get_attribute("aria-pressed") == "false":
            want(page, name, to).click()
    picked(page, *names)
    notice(page)
    answer = check(page)
    preview_button(page, len(names))
    return answer


def open_checked(page, path, *names: str):
    open_for(page, path)
    return pick_and_check(page, *names)


def preview(page, count: int) -> None:
    """Preview (N), pressed; the adds are in the tray."""
    with answer_to(page, BATCH):
        preview_button(page, count).click()
    expect(tray_apply(page)).to_be_focused()


def added_to(home, before: dict) -> set:
    after = tree(home)
    assert set(before) <= set(after)
    return {path for path in after if after[path] != before.get(path)}


@pytest.mark.parametrize("names", [("tidy",), ("tidy", "fmt")], ids=["one", "two"])
def test_a_held_enter_stops_before_apply(browser, kit_site, names):
    before = tree(kit_site.home)
    with kit_tab(browser, kit_site) as page:
        sent, applied = asks_to(page, BATCH), asks_to(page, "/apply")
        open_checked(page, kit_site.kit, *names)
        preview_button(page, len(names)).focus()
        page.keyboard.down("Enter")
        expect(tray_apply(page)).to_be_focused()
        expect(tray_apply(page)).to_have_text("Apply" if len(names) == 1 else "Apply all")
        for _ in range(6):
            page.keyboard.down("Enter")  # a repeat
            page.wait_for_timeout(60)
        page.keyboard.up("Enter")
        page.wait_for_timeout(300)
        assert len(sent) == 1 and applied == []
        assert tree(kit_site.home) == before
        expect(tray_apply(page)).to_be_focused()
        # A press of its own applies.
        with answer_to(page, "/apply"):
            page.keyboard.press("Enter")
        expect(dock(page).get_by_role("button", name=re.compile("^Undo"))).to_be_visible()
        assert len(sent) == 1 and len(applied) == 1


def middle_of_both(one: dict, two: dict) -> tuple[float, float]:
    """The middle of the place that two boxes share."""
    left, top = max(one["x"], two["x"]), max(one["y"], two["y"])
    right = min(one["x"] + one["width"], two["x"] + two["width"])
    bottom = min(one["y"] + one["height"], two["y"] + two["height"])
    assert right - left > 4 and bottom - top > 4, (one, two)
    return (left + right) / 2, (top + bottom) / 2


@pytest.mark.parametrize("names", [("tidy",), ("tidy", "fmt")], ids=["one", "two"])
def test_a_double_click_on_preview_stops_before_apply(browser, kit_site, names):
    before = tree(kit_site.home)
    count = len(names)
    with kit_tab(browser, kit_site) as page:
        open_checked(page, kit_site.kit, *names)
        # The tray stands on the window's foot and Preview in the page: at this height the
        # tray's Apply comes over Preview (N) by 20 px or more, with one item and with two.
        page.set_viewport_size({"width": 390, "height": 900})
        page.wait_for_timeout(400)
        # Where the tray's Apply comes over Preview (N), seen once and cancelled.
        first = preview_button(page, count).bounding_box()
        preview(page, count)
        page.wait_for_timeout(400)
        x, y = middle_of_both(first, tray_apply(page).bounding_box())
        page.locator('#dock [data-focus="tray:cancel"]').click()
        expect(dock(page).locator(".tray")).to_have_count(0)
        page.wait_for_timeout(400)
        assert preview_button(page, count).bounding_box() == first

        sent, applied = asks_to(page, BATCH), asks_to(page, "/apply")
        page.evaluate(
            """() => { window.clicks = [];
              addEventListener('click', (e) => clicks.push(
                [e.target.closest('[data-focus]')?.dataset.focus, e.detail]), true); }"""
        )
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.up()
        expect(tray_apply(page)).to_be_focused()
        page.wait_for_timeout(150)
        # The system counts the clicks of a real mouse; here the test says that this is the second.
        page.mouse.down(click_count=2)
        page.mouse.up(click_count=2)
        page.wait_for_timeout(600)
        assert page.evaluate("clicks") == [["kits:preview", 1], ["tray:apply", 2]]
        assert len(sent) == 1 and applied == []
        assert tree(kit_site.home) == before
        # A click of its own applies.
        with answer_to(page, "/apply"):
            page.mouse.click(x, y)
        expect(dock(page).get_by_role("button", name=re.compile("^Undo"))).to_be_visible()
        assert len(sent) == 1 and len(applied) == 1


def test_check_preview_apply_and_undo(browser, kit_site):
    before = tree(kit_site.home)
    with kit_tab(browser, kit_site) as page:
        sent = asks_to(page, BATCH)
        ids = [row["id"] for row in open_checked(page, kit_site.kit, "tidy", "fmt").json()["rows"]]
        assert tree(kit_site.home) == before
        preview(page, 2)
        atlas = project_id(page, "atlas")
        assert [
            (r["kind"], r["targets"], r["params"]) for r in sent[0].post_data_json["requests"]
        ] == [
            ("skill.install", [{"client": "codex"}], {"discovery": i, "project": atlas})
            for i in ids
        ]
        for name in ("tidy", "fmt"):
            expect(state_of(page, name)).to_have_text("In preview")
        expect(key(page, "kits:preview")).to_be_hidden()
        assert tree(kit_site.home) == before

        expect(tray_apply(page)).to_have_text("Apply all")
        watch_dock(page)
        page.evaluate(WATCH_FOCUS)
        with answer_to(page, "/apply"):
            page.keyboard.press("Enter")
        expect(dock(page).get_by_role("button", name="Undo all")).to_be_visible()
        for name in ("tidy", "fmt"):
            expect(item(page, name).get_by_role("img", name="Already here")).to_be_visible()
            expect(want(page, name)).to_have_count(0)
        settled(page)
        expect(key(page, "kits:preview")).to_be_hidden()
        said = page.evaluate("window.dockWords")
        for trouble in DOCK_TROUBLE:
            assert not any(trouble in text for text in said), (trouble, said)
        assert any("Applied" in text for text in said), said
        assert page.evaluate("window.lostFocus") == 0
        assert added_to(kit_site.home, before) == ADDED

        page.get_by_role("link", name="Changes", exact=True).click()
        change = page.get_by_role("listitem").filter(has_text="Added tidy")
        with answer_to(page, "/undo"):
            change.get_by_role("button", name="Undo").click()
        expect(page.locator("#dock .toast")).to_contain_text("The previous settings are back.")
    assert tree(kit_site.home) == before


def test_cancel_in_the_tray_writes_nothing_and_the_rows_stay_checked(browser, kit_site):
    before = tree(kit_site.home)
    with kit_tab(browser, kit_site) as page:
        sent, applied = resolves(page), asks_to(page, "/apply")
        open_checked(page, kit_site.kit, "tidy", "fmt")
        preview(page, 2)
        dock(page).get_by_role("button", name="Cancel all").click()
        expect(tray_apply(page)).to_have_count(0)
        for name in ("tidy", "fmt"):
            expect(state_of(page, name)).to_have_text("Checked")
        picked(page, "tidy", "fmt")
        preview_button(page, 2)
        assert len(sent) == 1 and applied == []
    assert tree(kit_site.home) == before


def test_undo_from_the_toast_makes_the_rows_missing_again(browser, kit_site):
    before = tree(kit_site.home)
    with kit_tab(browser, kit_site) as page:
        open_checked(page, kit_site.kit, "tidy")
        preview(page, 1)
        with answer_to(page, "/apply"):
            tray_apply(page).click()
        undo = dock(page).get_by_role("button", name="Undo")
        expect(undo).to_be_visible()
        expect(item(page, "tidy").get_by_role("img", name="Already here")).to_be_visible()
        with answer_to(page, "/undo"):
            undo.click()
        expect(want(page, "tidy")).to_have_attribute("aria-pressed", "false")
        settled(page)
        expect(item(page, "tidy")).to_have_attribute("data-kit", "missing")
    assert tree(kit_site.home) == before


@pytest.mark.parametrize("way", ["mouse", "space"])
def test_a_preview_held_while_the_setup_is_read_adds_nothing(browser, kit_site, way):
    with kit_tab(browser, kit_site) as page:
        sent = asks_to(page, BATCH)
        open_checked(page, kit_site.kit, "tidy")
        press_down(page, preview_button(page, 1), way)
        with answer_to(page, COMPARE):
            page.evaluate("document.querySelector('#rescan').click()")
        expect(page.locator("#topbar")).not_to_have_class(re.compile(r"\bscanning\b"))
        page.wait_for_timeout(800)
        press_up(page, way)
        settled(page)
        assert sent == []
        expect(dock(page).locator(".tray")).to_have_count(0)
        expect(key(page, "kits:preview")).to_be_hidden()
        picked(page, "tidy")
        on(page, "kits:check")


@pytest.mark.parametrize("end", ["joined", "refused"])
def test_a_slow_preview_keeps_its_button_and_the_focus(browser, kit_site, end):
    with kit_tab(browser, kit_site, (422,)) as page:
        sent = asks_to(page, BATCH)
        open_checked(page, kit_site.kit, "tidy")
        held = hold(page, f"**{BATCH}")
        node = key(page, "kits:preview")
        node.focus()
        page.keyboard.press("Enter")
        wait_held(page, held)
        page.wait_for_timeout(400)
        off(page, "kits:preview")
        expect(node).to_have_text("Preview (1)")
        expect(node).to_be_focused()
        assert node.evaluate("n => n.disabled") is False
        page.keyboard.press("Enter")
        page.wait_for_timeout(300)
        expect(node).to_be_focused()
        node.click(force=True)
        page.wait_for_timeout(300)
        assert len(sent) == 1
        node.focus()  # a click takes the focus off a button in WebKit, as in Safari
        if end == "joined":
            let_go(page, f"**{BATCH}", held)
            expect(tray_apply(page)).to_be_focused()
            expect(node).to_be_hidden()
            return
        held[0].fulfill(status=422, json={"detail": "Not now."})
        expect(words(page)).to_have_text("Not now.")
        expect(tray_apply(page)).to_have_count(0)
        expect(key(page, "kits:check")).to_be_focused()


@pytest.mark.parametrize(
    "to", ["kits:replace", "kits:opened-client", "kits:want-all", "nothing", "the page"]
)
def test_a_slow_preview_leaves_the_focus_where_the_person_moved_it(browser, kit_site, to):
    before = tree(kit_site.home)
    with kit_tab(browser, kit_site) as page:
        applied = asks_to(page, "/apply")
        open_checked(page, kit_site.kit, "tidy")
        held = hold(page, f"**{BATCH}")
        key(page, "kits:preview").focus()
        page.keyboard.press("Enter")
        wait_held(page, held)
        if to == "nothing":
            page.evaluate("document.activeElement.blur()")
        elif to == "the page":  # as Safari does at a click on a button
            page.locator("#main").focus()
        else:
            key(page, to).focus()
        with answer_to(page, BATCH):
            let_go(page, f"**{BATCH}", held)
        expect(tray_apply(page)).to_be_visible()
        expect(state_of(page, "tidy")).to_have_text("In preview")
        page.wait_for_timeout(300)
        if to in ("nothing", "the page"):
            expect(tray_apply(page)).to_be_focused()
            return
        expect(key(page, to)).to_be_focused()
        page.keyboard.press("Enter")
        page.wait_for_timeout(500)
        assert applied == []
        expect(tray_apply(page)).to_have_text("Apply")
    assert tree(kit_site.home) == before


@pytest.mark.parametrize("way", ["file", "project", "shelf"])
def test_a_late_preview_answer_does_not_take_the_focus(browser, kit_site, way):
    other = kit_site.tmp / "other.json"
    other.write_text(json.dumps({"version": 1, "items": [kit_skill("fmt")]}))
    with kit_tab(browser, kit_site) as page:
        open_checked(page, kit_site.kit, "tidy")
        held = hold(page, f"**{BATCH}")
        preview_button(page, 1).click()
        wait_held(page, held)
        if way == "file":
            pick(page, other, "kits:replace")
            expect(rows(page)).to_have_count(1)
            settled(page)
            put = key(page, "kits:replace")
        elif way == "project":
            pick_project(page, "web")
            expect(page.locator("#where-picked")).to_have_text("web")
            expect(page.locator("#main")).not_to_have_class(re.compile("pending"))
            settled(page)
            put = page.locator("#where")
        else:
            key(page, "kits:back").click()
            put = key(page, "kits:open")
        expect(put).to_be_visible()
        put.focus()
        where = page.evaluate(FOCUSED)
        with answer_to(page, BATCH):
            let_go(page, f"**{BATCH}", held)
        expect(tray_apply(page)).to_be_visible()
        page.wait_for_timeout(300)
        assert page.evaluate(FOCUSED) == where
        for said in ("tidy", "Codex", "atlas"):
            expect(dock(page)).to_contain_text(said)


@pytest.mark.parametrize("change", ["rescan", "client", "file"])
def test_a_preview_goes_only_for_the_comparison_on_screen(browser, kit_site, change):
    other = kit_site.tmp / "other.json"
    other.write_text(json.dumps({"version": 1, "items": [kit_skill("fmt"), kit_skill("tidy")]}))
    with kit_tab(browser, kit_site) as page:
        sent = asks_to(page, BATCH)
        open_checked(page, kit_site.kit, "tidy")
        to = "Codex"
        if change == "rescan":
            rescan(page)
            picked(page, "tidy")
        elif change == "client":
            to = "Claude Code"
            client(page, to).click()
            expect(page.locator("#main .mirror-client")).to_have_text(["Kit", to])
        else:
            pick(page, other, "kits:replace")
            expect(rows(page)).to_have_count(2)
        settled(page)
        expect(key(page, "kits:preview")).to_be_hidden()
        expect(state_of(page, "tidy")).to_have_count(0)
        pick_and_check(page, "tidy", to=to)
        assert sent == []


@pytest.mark.parametrize(("width", "height"), [(390, 844), (1280, 800)])
@pytest.mark.parametrize("count", [2, 30], ids=["short", "long"])
def test_the_open_tray_leaves_the_foot_free(browser, kit_site, count, width, height):
    names = ["tidy", "fmt", *(f"long-{number:02}" for number in range(count - 2))]
    kit_site.kit.write_text(json.dumps({"version": 1, "items": [*map(kit_skill, names)]}))
    with kit_tab(browser, kit_site) as page:
        page.set_viewport_size({"width": width, "height": height})
        open_checked(page, kit_site.kit, "tidy", "fmt")
        preview(page, 2)
        expect(words(page)).not_to_have_text("")
        page.wait_for_timeout(400)
        content = page.locator("#content")
        for end in (0, 1):
            content.evaluate("(n, end) => { n.scrollTop = end * n.scrollHeight; }", end)
            foot = page.locator("#main .kit-build-foot").bounding_box()
            bar = dock(page).locator(".bar").bounding_box()
            assert foot["y"] + foot["height"] <= bar["y"], (end, foot, bar)
            expect(words(page)).to_be_in_viewport(ratio=1)
            expect(key(page, "kits:want-all")).to_be_in_viewport(ratio=1)
            # No piece of a row shows under the foot, beside the bar.
            under = page.evaluate(
                """([x, top]) => { const seen = [];
                  for (let y = top; y < innerHeight; y += 8) {
                    seen.push(Boolean(document.elementFromPoint(x, y)?.closest('.kit-items')));
                  }
                  return seen; }""",
                [foot["x"] + foot["width"] - 2, foot["y"] + foot["height"] + 2],
            )
            assert under and not any(under), end
        # A row reached by Tab is not under the foot or the tray.
        content.evaluate("n => { n.scrollTop = 0; }")
        want(page, "tidy").focus()
        while page.evaluate("Boolean(document.activeElement.closest('.kit-items'))"):
            assert page.evaluate(CLEAR), page.evaluate("document.activeElement.outerHTML")
            page.keyboard.press(tab_key(page))
        expect(key(page, "kits:want-all")).to_be_focused()
        # A click there is its own: with other picks the tray keeps the Kit out.
        key(page, "kits:want-all").click()
        picked(page, *([] if count == 2 else names))


def middle(node) -> tuple[float, float]:
    box = node.bounding_box()
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def plus_behind(page, box: dict) -> dict:
    """The box of the plus that shares the most height with `box`. The rows have gaps between
    them, so the middle of a bar over the rows can have no plus behind it."""

    def shared(plus: dict) -> float:
        return min(box["y"] + box["height"], plus["y"] + plus["height"]) - max(box["y"], plus["y"])

    boxes = page.locator("button.mirror-cell").evaluate_all(
        """nodes => nodes.map((n) => {
          const b = n.getBoundingClientRect();
          return { x: b.x, y: b.y, width: b.width, height: b.height };
        })"""
    )
    return max(boxes, key=shared)


def thirty(site) -> list[str]:
    """The Kit file holds 30 Missing skills: their names."""
    names = ["tidy", "fmt", *(f"long-{number:02}" for number in range(28))]
    site.kit.write_text(json.dumps({"version": 1, "items": [*map(kit_skill, names)]}))
    return names


def test_a_plus_pressed_as_the_tray_comes_is_picked(browser, kit_site):
    thirty(kit_site)
    with kit_tab(browser, kit_site) as page:
        page.set_viewport_size({"width": 1280, "height": 844})
        open_checked(page, kit_site.kit, "tidy", "fmt")
        held = hold(page, f"**{BATCH}")
        preview_button(page, 2).click()
        wait_held(page, held)
        # A plus right over the foot, pressed beside the place where the tray comes.
        plus, foot = want(page, "long-05"), page.locator("#main .kit-build-foot")
        down = plus.bounding_box()["y"] - foot.bounding_box()["y"] + 60
        page.locator("#content").evaluate("(n, down) => { n.scrollTop += down; }", down)
        x, y = middle(plus)
        page.mouse.move(x + 40, y)
        page.mouse.down()
        before = foot.bounding_box()
        let_go(page, f"**{BATCH}", held)
        expect(dock(page).locator(".bar")).to_be_visible()
        page.wait_for_timeout(400)
        assert foot.bounding_box() == before
        page.mouse.up()
        expect(plus).to_have_attribute("aria-pressed", "true")
        # Then the foot stands above the tray.
        page.wait_for_function(
            """() => { const box = (at) => document.querySelector(at).getBoundingClientRect();
              return box('.kits-opened-foot').bottom <= box('#dock .bar').top; }"""
        )


def test_select_all_pressed_as_the_toast_goes_selects(browser, kit_site):
    names = thirty(kit_site)
    with kit_tab(browser, kit_site) as page:
        page.set_viewport_size({"width": 1280, "height": 844})
        open_checked(page, kit_site.kit, "tidy")
        preview(page, 1)
        with answer_to(page, "/apply"):
            tray_apply(page).click()
        toast = dock(page).locator(".toast")
        expect(toast).to_be_visible()
        expect(item(page, "tidy").get_by_role("img", name="Already here")).to_be_visible()
        settled(page)
        page.mouse.move(*middle(key(page, "kits:want-all")))
        page.mouse.down()
        expect(toast).to_be_visible()
        expect(toast).to_have_count(0)  # its 9 s end
        page.wait_for_timeout(400)
        page.mouse.up()
        picked(page, *names[1:])


@pytest.mark.parametrize("change", ["apply", "undo"])
def test_a_plus_held_while_a_change_lands_is_picked(browser, kit_site, change):
    thirty(kit_site)
    with kit_tab(browser, kit_site) as page:
        page.set_viewport_size({"width": 1280, "height": 844})
        open_checked(page, kit_site.kit, "tidy")
        preview(page, 1)

        def press(node) -> None:
            """By hand: Playwright's own click scrolls the rows in Firefox and WebKit, and the plus
            is then not where the mouse goes."""
            page.wait_for_timeout(400)  # the bar or the toast has come in
            page.mouse.move(*middle(node))
            page.mouse.down()
            page.mouse.up()

        plus = want(page, "long-03")
        plus.scroll_into_view_if_needed()
        node = tray_apply(page)
        if change == "undo":
            with answer_to(page, "/apply"):
                press(node)
            node = dock(page).get_by_role("button", name="Undo")
            expect(node).to_be_visible()
            settled(page)
        held = hold(page, f"**/{change}")
        press(node)
        wait_held(page, held)
        page.mouse.move(*middle(plus))
        page.mouse.down()
        let_go(page, f"**/{change}", held)
        expect(dock(page).locator(".toast")).to_contain_text(
            "Add" if change == "apply" else "Undid"
        )
        page.wait_for_timeout(600)
        page.mouse.up()
        expect(plus).to_have_attribute("aria-pressed", "true")
        picked(page, "long-03")
        # Then the rows show the change.
        settled(page)
        if change == "apply":
            expect(item(page, "tidy").get_by_role("img", name="Already here")).to_be_visible()
        else:
            expect(want(page, "tidy")).to_be_visible()


def test_the_foot_asks_for_nothing_while_an_apply_runs(browser, kit_site):
    with kit_tab(browser, kit_site) as page:
        open_checked(page, kit_site.kit, "tidy")
        preview(page, 1)
        # Every word the foot's live line says from now on.
        words(page).evaluate(
            """n => { window.said = [n.textContent];
              new MutationObserver(() => said.push(n.textContent))
                .observe(n, { childList: true, characterData: true, subtree: true }); }"""
        )
        with answer_to(page, "/apply"):
            tray_apply(page).click()
        expect(dock(page).locator(".toast")).to_be_visible()
        settled(page)
        said = page.evaluate("said")
        assert said[0] == NOT_SAFE and WAITS_FOR_TRAY not in said, said


def test_the_second_click_of_a_double_click_picks_nothing(browser, kit_site):
    names = thirty(kit_site)

    def click(count: int) -> None:
        page.mouse.down(click_count=count)
        page.mouse.up(click_count=count)

    with kit_tab(browser, kit_site) as page:
        page.set_viewport_size({"width": 390, "height": 844})
        open_checked(page, kit_site.kit, "tidy")
        preview(page, 1)
        # A double click on the tray's Cancel: the bar goes, and a plus is under the second click.
        # The bar is still coming in when Preview answers: its Cancel is read once it stands.
        cancel = still_box(page.locator('#dock [data-focus="tray:cancel"]'))
        x, y = middle_of_both(cancel, plus_behind(page, cancel))
        page.mouse.move(x, y)
        click(1)
        page.wait_for_function(
            "([x, y]) => Boolean(document.elementFromPoint(x, y)?.closest('button.mirror-cell'))",
            arg=[x, y],
        )
        click(2)
        page.wait_for_timeout(300)
        picked(page, "tidy")
        expect(state_of(page, "tidy")).to_have_text("Checked")
        # The same on Select all; a click of its own counts on both.
        page.mouse.move(*middle(key(page, "kits:want-all")))
        click(2)
        page.wait_for_timeout(300)
        picked(page, "tidy")
        click(1)
        picked(page, *names)
        want(page, "tidy").click()
        picked(page, *names[1:])


def test_the_tray_keeps_the_first_kits_adds_when_another_file_comes(browser, kit_site):
    before = tree(kit_site.home)
    other = kit_site.tmp / "other.json"
    other.write_text(json.dumps({"version": 1, "items": [kit_skill("fmt")]}))
    with kit_tab(browser, kit_site) as page:
        open_checked(page, kit_site.kit, "tidy")
        preview(page, 1)
        expect(dock(page)).to_contain_text("Add tidy to Codex")
        pick(page, other, "kits:replace")
        expect(rows(page)).to_have_count(1)
        settled(page)
        want(page, "fmt").click()
        picked(page, "fmt")
        expect(words(page)).to_have_text(WAITS_FOR_TRAY)
        for name in ("check", "preview"):
            expect(key(page, f"kits:{name}")).to_be_hidden()
        expect(dock(page)).to_contain_text("Add tidy to Codex")
        with answer_to(page, "/apply"):
            tray_apply(page).click()
        expect(dock(page).get_by_role("button", name="Undo")).to_be_visible()
        assert added_to(kit_site.home, before) == {TIDY, f"{TIDY}/SKILL.md"}
        # The tray is free: the new file's pick can be checked.
        picked(page, "fmt")
        on(page, "kits:check")


def test_an_apply_after_the_place_changed_writes_nothing(browser, kit_site):
    with kit_tab(browser, kit_site, (409,)) as page:
        open_checked(page, kit_site.kit, "tidy", "fmt")
        preview(page, 2)
        # Cursor, which reads that folder too, gets a tidy of its own.
        write_skill(kit_site.home / "work/atlas/.cursor/skills/tidy", {"SKILL.md": OTHER_TIDY})
        made = tree(kit_site.home)
        with answer_to(page, "/apply") as applied:
            tray_apply(page).click()
        assert applied.value.status == 409
        expect(dock(page)).to_contain_text("Nothing was changed")
        expect(dock(page)).to_contain_text(applied.value.json()["detail"])
        expect(dock(page).get_by_role("listitem")).to_have_count(2)
        expect(tray_apply(page)).to_have_text("Preview again")
        settled(page)
        picked(page, "tidy", "fmt")
        expect(key(page, "kits:preview")).to_be_hidden()
        assert tree(kit_site.home) == made


@pytest.mark.parametrize("way", ["mouse", "space"])
def test_an_apply_that_was_off_at_the_press_writes_nothing(browser, kit_site, way):
    """The press begins while Preview again waits, and ends once the new preview is in."""
    with kit_tab(browser, kit_site, (409,)) as page:
        open_checked(page, kit_site.kit, "tidy")
        preview(page, 1)
        # Cursor, which reads that folder too, gets a tidy of its own: Apply is refused.
        theirs = kit_site.home / "work/atlas/.cursor/skills/tidy"
        write_skill(theirs, {"SKILL.md": OTHER_TIDY})
        with answer_to(page, "/apply") as refused:
            tray_apply(page).click()
        assert refused.value.status == 409
        expect(tray_apply(page)).to_have_text("Preview again")
        shutil.rmtree(theirs)
        rescan(page)
        before = tree(kit_site.home)
        applied = asks_to(page, "/apply")
        held = hold(page, f"**{BATCH}")
        tray_apply(page).click()
        wait_held(page, held)
        expect(tray_apply(page)).to_have_attribute("aria-disabled", "true")
        press_down(page, tray_apply(page), way)
        let_go(page, f"**{BATCH}", held)
        expect(tray_apply(page)).to_have_text("Apply")
        expect(tray_apply(page)).not_to_have_attribute("aria-disabled", "true")
        press_up(page, way)
        assert applied == [] and tree(kit_site.home) == before
        expect(tray_apply(page)).not_to_have_attribute("aria-disabled", "true")
        # A press of its own writes, once.
        press_down(page, tray_apply(page), way)
        press_up(page, way)
        expect(dock(page).get_by_role("button", name="Undo")).to_be_visible()
        assert len(applied) == 1
        assert added_to(kit_site.home, before) == {TIDY, f"{TIDY}/SKILL.md"}


@pytest.mark.parametrize("then", ["both again", "one"])
def test_a_row_refused_at_preview_says_so_on_that_row(browser, kit_site, then):
    with kit_tab(browser, kit_site, (422,)) as page:
        answer = open_checked(page, kit_site.kit, "tidy", "fmt")
        # The copy that was checked goes, as after a cache clean-up.
        found = Discovery(kit_site.home)
        shutil.rmtree(found._cache_folder(KIT_REPO, KIT_SHA, "skills/tidy"))
        shutil.rmtree(found.root / "skills" / answer.json()["rows"][0]["id"], ignore_errors=True)
        with answer_to(page, BATCH) as asked_tray:
            preview_button(page, 2).click()
        assert asked_tray.value.status == 422
        # The server names the refused row by its request.
        requests = asked_tray.value.request.post_data_json["requests"]
        assert asked_tray.value.json()["row"] == requests[0]["id"]
        expect(item(page, "tidy")).to_contain_text("Check this skill's source again.")
        expect(state_of(page, "tidy")).to_be_hidden()
        expect(state_of(page, "fmt")).to_have_text("Checked")
        expect(tray_apply(page)).to_have_count(0)
        expect(key(page, "kits:preview")).to_be_hidden()
        picked(page, "tidy", "fmt")
        if then == "both again":
            pick_and_check(page, "tidy", "fmt")
            preview(page, 2)
            expect(dock(page)).to_contain_text("2 changes in preview")
        else:
            want(page, "tidy").click()
            pick_and_check(page, "fmt")
            preview(page, 1)
            expect(dock(page)).to_contain_text("Add fmt to Codex")


def test_an_opened_kit_works_by_keys_only(browser, kit_site):
    before = tree(kit_site.home)
    with kit_tab(browser, kit_site) as page:

        def tab_on(name: str) -> None:
            tab_to(page, f"a.dataset.focus === '{name}'")

        def press_in(name: str) -> None:
            page.keyboard.press("Enter")
            expect(key(page, name)).to_be_focused()

        page.evaluate("location.hash = '#kits'")
        expect(page.locator("#main")).to_contain_text("project")
        expect(key(page, "kits:open")).to_have_count(0)
        tab_to(page, "a.closest('#where') !== null")
        page.keyboard.press("Enter")
        page.keyboard.type("atlas")
        page.keyboard.press("Enter")
        expect(page.locator("#where-picked")).to_have_text("atlas")
        expect(key(page, "kits:open")).to_be_visible()
        expect(key(page, "kits:new")).to_be_enabled()
        expect(page.locator("#main")).not_to_have_class(re.compile("pending"))
        tab_on("kits:open")
        with page.expect_file_chooser() as chooser:
            page.keyboard.press("Enter")
        chooser.value.set_files(str(kit_site.kit))
        settled(page)
        expect(key(page, "kits:back")).to_be_focused()
        tab_on("kits:opened-client:codex")
        page.keyboard.press("Enter")
        expect(page.locator("#main .mirror-client")).to_have_text(["Kit", "Codex"])
        settled(page)
        tab_on("kits:want:1")
        page.keyboard.press("Space")
        picked(page, "tidy")
        expect(want(page, "tidy")).to_be_focused()
        tab_on("kits:check")
        press_in("kits:confirm")
        page.keyboard.press(tab_key(page))
        expect(key(page, "kits:cancel")).to_be_focused()
        press_in("kits:check")
        press_in("kits:confirm")
        press_in("kits:preview")
        expect(key(page, "kits:preview")).to_have_text("Preview (1)")
        page.keyboard.press("Enter")
        expect(tray_apply(page)).to_be_focused()
        expect(tray_apply(page)).to_have_text("Apply")
        page.keyboard.press(f"Shift+{tab_key(page)}")
        expect(page.locator(":focus")).to_have_text("Cancel")
        page.keyboard.press("Enter")
        expect(tray_apply(page)).to_have_count(0)
        expect(state_of(page, "tidy")).to_have_text("Checked")
        key(page, "kits:back").focus()
        press_in("kits:open")
    assert tree(kit_site.home) == before


# Presses on the other controls --------------------------------------------------------------------


def test_select_all_does_nothing_when_its_rows_changed_under_the_press(browser, kit_site):
    here = {"on": False}

    def compared(route) -> None:
        found = route.fetch().json()
        if here["on"]:
            found["rows"][1].update(key="here", status="Already here", reason="Now.")
        route.fulfill(json=found)

    with kit_tab(browser, kit_site) as page:
        page.route(f"**{COMPARE}", compared)
        open_for(page, kit_site.kit)
        want(page, "tidy").click()
        every = key(page, "kits:want-all")
        expect(every).to_have_text("Select all")
        here["on"] = True
        press_down(page, every, "mouse")
        read_again(page)
        page.wait_for_timeout(300)
        press_up(page, "mouse")
        settled(page)
        picked(page, "tidy")
        expect(every).to_have_text("Clear selection")
        # A read that left the rows as they were takes no press away.
        press_down(page, every, "mouse")
        read_again(page)
        page.wait_for_timeout(300)
        press_up(page, "mouse")
        picked(page)


def test_a_click_with_no_press_before_it_goes_by_what_is_on_screen(browser, kit_site):
    """A screen reader clicks with no pointer or key before it."""
    with kit_tab(browser, kit_site) as page:
        sent = resolves(page)
        open_for(page, kit_site.kit)
        step = key(page, "kits:check")
        off(page, "kits:check")
        step.evaluate("n => n.click()")
        page.wait_for_timeout(300)
        expect(words(page)).to_have_text("")
        key(page, "kits:want-all").evaluate("n => n.click()")
        picked(page, "tidy", "fmt")
        # The last press was before a read: it says nothing of this click.
        read_again(page)
        settled(page)
        step.evaluate("n => n.click()")
        expect(words(page)).to_contain_text(NOTICE)
        assert sent == []


def test_a_held_space_presses_select_all_once(browser, kit_site):
    with kit_tab(browser, kit_site) as page:
        open_for(page, kit_site.kit)
        key(page, "kits:want-all").focus()
        for _ in range(6):
            page.keyboard.down("Space")
            page.wait_for_timeout(60)
        page.keyboard.up("Space")
        page.wait_for_timeout(300)
        picked(page, "tidy", "fmt")


def test_a_held_enter_compares_again_once(page, kit_file):
    open_kit(page, kit_file)
    sent = asked(page)
    key(page, "kits:compare").focus()
    for _ in range(6):
        page.keyboard.down("Enter")
        page.wait_for_timeout(60)
    page.keyboard.up("Enter")
    page.wait_for_timeout(300)
    current(page)
    assert len(sent) == 1


@pytest.mark.parametrize("name", ["Enter", "Space"])
def test_a_held_key_opens_the_file_chooser_once(page, kit_file, name):
    open_kit(page, kit_file)
    choosers: list = []
    page.on("filechooser", lambda chooser: choosers.append(chooser))
    key(page, "kits:replace").focus()
    for _ in range(6):
        page.keyboard.down(name)
        page.wait_for_timeout(60)
    page.keyboard.up(name)
    page.wait_for_timeout(500)
    assert len(choosers) == 1


def test_a_held_enter_on_back_opens_no_file_chooser(page, kit_file):
    open_kit(page, kit_file)
    choosers: list = []
    page.on("filechooser", lambda chooser: choosers.append(chooser))
    key(page, "kits:back").focus()
    page.keyboard.down("Enter")
    expect(key(page, "kits:open")).to_be_focused()
    for _ in range(6):
        page.keyboard.down("Enter")  # a repeat
        page.wait_for_timeout(60)
    page.keyboard.up("Enter")
    page.wait_for_timeout(500)
    assert choosers == []
    # A press of its own opens it.
    with page.expect_file_chooser():
        page.keyboard.press("Enter")


# Open a Kit link… ---------------------------------------------------------------------------------
# On sandbox B; the link names a gist whose file comes from link_recipient's table.

GIST = f"https://gist.github.com/someone/{GIST_ID}/{REVISION}"
GITHUB_READ = "Kitden will contact GitHub to read this Kit."


@contextlib.contextmanager
def link_tab(browser, site, parts: str = "", refuses: bool = False):
    """A tab at the site's start link and `parts`, and every request to read a Kit link, from the
    page's start on. `refuses`: a link is refused on purpose, which the browser logs."""
    context = browser.new_context(viewport={"width": 1280, "height": 800})
    fetches: list = []
    context.on("request", lambda r: r.url.endswith(FETCH) and fetches.append(r))
    page, errors = new_tab(context, f"{site.url}{parts}")
    try:
        yield page, fetches
    finally:
        context.close()
    own = [e for e in errors if not (refuses and e.startswith("Failed to load resource:"))]
    if own:
        pytest.fail("The page had errors:\n" + "\n".join(own))


# The link field, also when it is hidden.
RAW_FIELD = '#main .kits-link [data-focus="kits:link-field"]'


def field(page):
    return page.locator("#main").get_by_role("textbox", name="Kit link")


def by_card(page, project: str = "api") -> None:
    """The link screen, opened by its card on `project`'s shelf."""
    shelf(page, project)
    key(page, "kits:open-link").click()
    expect(field(page)).to_be_focused()


def read_link(page, link: str = GIST) -> None:
    """The link typed and opened by Enter: its Kit's rows are in, and the focus is in the field."""
    field(page).fill(link)
    with page.expect_response(lambda r: r.url.endswith(FETCH)):
        field(page).press("Enter")
    current(page)
    expect(field(page)).to_be_focused()


def link_ends(page, held: list) -> None:
    """The held reads of a link go on, and the page has had their answer for a moment."""
    with page.expect_response(lambda r: r.url.endswith(FETCH)) as answer:
        let_go(page, f"**{FETCH}", held)
    answer.value.finished()
    page.wait_for_timeout(300)


def test_a_gist_link_from_the_start_address_waits_for_open(
    browser, mixed, link_recipient, tmp_path
):
    # The file as the sender downloads it is the gist's file at its revision.
    saved = tmp_path / "download" / "kitden-kit-team-kit.json"
    saved.parent.mkdir()
    with open_tab(browser, mixed.url) as page:
        save_kit(page, saved, "review", "lint", PRIVATE_SKILL, "tok", files=True)
    link_recipient.gists[GIST_RAW] = saved.read_bytes()
    # As `kitden open <link>` opens it: the start link, through its redirect, with the fragment.
    parts = f"#kit=someone/{GIST_ID}/{REVISION}"
    with link_tab(browser, link_recipient, parts) as (page, fetches):
        expect(field(page)).to_have_value(GIST)
        expect(field(page)).to_be_focused()
        expect(title(page)).to_have_text("Compare a Kit")
        kits = page.get_by_role("link", name="Kits", exact=True)
        expect(kits).to_have_attribute("aria-current", "page")
        expect(page).to_have_url(re.compile(r"#kits$"))
        expect(page.get_by_text(GITHUB_READ)).to_be_visible()
        expect(key(page, "kits:link-open")).to_have_accessible_description(GITHUB_READ)
        # Nothing is read before Open: not for another client, another project or an edit.
        client(page, "Codex").click()
        expect(key(page, "kits:opened-client")).to_have_text("Codex")
        pick_project(page, "api")
        expect(page.locator("#where-picked")).to_have_text("api")
        expect(page.locator("#main")).not_to_have_class(re.compile("pending"))
        field(page).fill(f"{GIST}x")
        field(page).fill(GIST)
        page.wait_for_timeout(300)
        assert fetches == [] and link_recipient.asked == []
        with page.expect_response(lambda r: r.url.endswith(COMPARE)):
            key(page, "kits:link-open").click()
        assert [r.post_data_json for r in fetches] == [{"link": GIST}]
        assert link_recipient.asked == [GIST_RAW]
        settled(page)
        expect(title(page)).to_have_text("Team Kit")
        expect(want(page, PRIVATE_SKILL)).to_be_visible()
        expect(item(page, "lint")).to_contain_text("Yours differs")
        expect(want(page, "lint")).to_have_count(0)
        on(page, "kits:link-open")
        assert GIST_ID not in page.url
        # An edit drops the rows and the name at once.
        other = f"https://gist.github.com/someone/{GIST_ID}"
        field(page).fill(f"{other}/")
        expect(rows(page)).to_have_count(0)
        expect(title(page)).to_have_text("Compare a Kit")
        expect(key(page, "kits:compare")).to_be_hidden()
        # A link put in the address later leaves it at once and waits in the field too.
        page.evaluate(f"location.hash = '#kit=someone/{GIST_ID}'")
        expect(field(page)).to_have_value(other)
        assert page.url.endswith(f"#kits?project={project_id(page, 'api')}")
        page.wait_for_timeout(300)
        assert len(fetches) == 1 and link_recipient.asked == [GIST_RAW]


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
        wait_held(page, held)
        # One change of the address: the browser sends popstate and hashchange.
        page.evaluate(f"location.hash = '#kit=other/{other}'")
        expect(page).to_have_url(re.compile(r"#kits$"))
        expect(field(page)).to_have_count(0)
        held[0].continue_()
        expect(field(page)).to_have_value(f"https://gist.github.com/other/{other}")
        expect(field(page)).to_have_count(1)
        expect(page).to_have_url(re.compile(r"#kits$"))
        assert fetches == [] and link_recipient.asked == []
    finally:
        context.close()
    if errors:
        pytest.fail("The page had errors:\n" + "\n".join(errors))


@contextlib.contextmanager
def starting_tab(browser, site):
    """A tab at a start link, still starting: the read of /api/about is held until `ready()`."""
    context = browser.new_context(viewport={"width": 1280, "height": 800})
    held: list = []
    context.route("**/api/about", lambda route: held.append(route))
    fetches: list = []
    context.on("request", lambda r: r.url.endswith(FETCH) and fetches.append(r))
    page, errors = new_tab(context, f"{site.url}#kit=someone/{GIST_ID}/{REVISION}")

    def ready() -> None:
        with page.expect_response(lambda r: r.url.endswith("/api/about")):
            held[0].continue_()

    try:
        wait_held(page, held)
        expect(page.locator("#scanned")).not_to_contain_text("…")
        yield page, fetches, ready
    finally:
        context.close()
    if errors:
        pytest.fail("The page had errors:\n" + "\n".join(errors))


@pytest.mark.parametrize("moved", [False, True])
def test_a_late_start_link_takes_the_focus_only_from_nothing(browser, link_recipient, moved):
    with starting_tab(browser, link_recipient) as (page, fetches, ready):
        theme = page.locator("#theme")
        if moved:
            theme.focus()
        ready()
        expect(field(page)).to_have_value(GIST)
        page.wait_for_timeout(300)
        if not moved:
            expect(field(page)).to_be_focused()
            assert fetches == []
            return
        expect(theme).to_be_focused()
        before = page.evaluate("document.documentElement.dataset.theme || ''")
        page.keyboard.press("Enter")
        # The Enter did what it was meant for, and nothing else.
        page.wait_for_function(
            "b => (document.documentElement.dataset.theme || '') !== b", arg=before
        )
        page.wait_for_timeout(300)
        assert fetches == [] and link_recipient.asked == []


@pytest.mark.parametrize("way", ["library", "there and back", "during the press", "search"])
def test_a_waiting_link_goes_when_the_person_opens_another_page(browser, link_recipient, way):
    with starting_tab(browser, link_recipient) as (page, fetches, ready):
        # Any link screen is seen, also one that shows for a moment.
        page.evaluate(
            """() => { window.sawLink = false; new MutationObserver(() => {
              if (document.querySelector('.kits-link')) sawLink = true;
            }).observe(document.querySelector('#main'), { childList: true, subtree: true }); }"""
        )
        library = page.get_by_role("link", name="Library", exact=True)
        if way == "during the press":
            # The Library waits a moment for its rows, so the link has time to come first.
            held = hold(page, "**/api/library-map*")
            mouse_over(page, library)
            page.mouse.down()
            ready()
            page.wait_for_timeout(300)
            page.mouse.up()
            wait_held(page, held)
            page.wait_for_timeout(100)
            let_go(page, "**/api/library-map*", held)
        elif way == "search":
            page.locator("#q").fill("lint")
        else:
            library.click()
        expect(title(page)).to_have_text("Library")
        if way == "there and back":
            page.get_by_role("link", name="Kits", exact=True).click()
            expect(title(page)).to_have_text("Kits")
        if way != "during the press":
            ready()
        page.wait_for_timeout(500)
        expect(title(page)).to_have_text("Kits" if way == "there and back" else "Library")
        assert page.evaluate("sawLink") is False
        page.keyboard.press("Enter")
        page.wait_for_timeout(300)
        assert fetches == [] and link_recipient.asked == []
        # It is dropped, not kept for later.
        page.get_by_role("link", name="Kits", exact=True).click()
        expect(title(page)).to_have_text("Kits")
        page.wait_for_timeout(300)
        assert page.evaluate("sawLink") is False


def test_a_link_in_the_address_keeps_the_project_and_the_built_kit(browser, kit_site):
    # The built Kit's two items cannot be shared: its export says so with a 422.
    with kit_tab(browser, kit_site, answers=(422,)) as page:
        refused: list = []
        page.on("response", lambda r: r.status >= 400 and refused.append(r.url))
        shelf(page)
        build_two(page)
        place = f"#kits?project={project_id(page, 'atlas')}"
        # From the shelf, over an opened Kit, and from another page with a search.
        for start in ("shelf", "opened", "library"):
            if start == "opened":
                pick(page, kit_site.kit)
                expect(rows(page)).not_to_have_count(0)
            elif start == "library":
                page.get_by_role("link", name="Library", exact=True).click()
                expect(title(page)).to_have_text("Library")
                page.locator("#q").fill("tidy")
                expect(page).to_have_url(re.compile("q=tidy"))
            page.evaluate(f"location.hash = '#kit=someone/{GIST_ID}'")
            expect(field(page)).to_have_value(f"https://gist.github.com/someone/{GIST_ID}")
            expect(field(page)).to_be_focused()
            expect(rows(page)).to_have_count(0)
            expect(page.locator("#where-picked")).to_have_text("atlas")
            assert page.url.endswith(place), start
            key(page, "kits:back").click()
            expect(key(page, "kits:open-link")).to_be_focused()
            expect(key(page, "kits:resume")).to_contain_text("2 items")
        assert all(url.endswith(EXPORT) for url in refused), refused


def test_a_link_in_the_address_closes_the_built_kits_details(tab):
    build(tab, PRIVATE_SKILL)
    details(tab, PRIVATE_SKILL)
    tab.evaluate(f"location.hash = '#kit=someone/{GIST_ID}'")
    expect(field(tab)).to_be_focused()
    expect(panel(tab)).to_have_count(0)
    # The built Kit waits on the shelf.
    key(tab, "kits:back").click()
    expect(key(tab, "kits:resume")).to_contain_text("1 item")


def test_the_link_card_says_github_before_open(browser, link_recipient):
    link_recipient.gists[GIST_RAW] = json.dumps(KIT).encode()
    with link_tab(browser, link_recipient) as (page, fetches):
        shelf(page, "api")
        card = key(page, "kits:open-link")
        expect(card).to_have_text("Open a Kit link…")
        expect(card.locator("svg")).to_have_attribute("data-icon", "globe")
        card.click()
        expect(page.get_by_text(GITHUB_READ)).to_be_visible()
        expect(field(page)).to_be_focused()
        expect(field(page)).to_have_value("")
        expect(rows(page)).to_have_count(0)
        # The words stand before the first letter, and typing reads nothing.
        field(page).press_sequentially(GIST)
        page.wait_for_timeout(300)
        assert fetches == []
        with page.expect_response(lambda r: r.url.endswith(FETCH)):
            field(page).press("Enter")
        current(page)
        assert [r.post_data_json for r in fetches] == [{"link": GIST}]
        # Going back forgets the link.
        key(page, "kits:back").click()
        expect(card).to_be_focused()
        card.click()
        expect(field(page)).to_have_value("")
        assert len(fetches) == 1


def test_a_held_enter_reads_a_link_once(browser, link_recipient):
    link_recipient.gists[GIST_RAW] = json.dumps(KIT).encode()

    def hold_enter(page) -> None:
        for _ in range(8):
            page.keyboard.down("Enter")
            page.wait_for_timeout(80)
        page.keyboard.up("Enter")
        page.wait_for_timeout(300)

    with link_tab(browser, link_recipient) as (page, fetches):
        shelf(page, "api")
        key(page, "kits:open-link").focus()
        hold_enter(page)
        # The held key opened the screen and went no further: the empty link was not tried.
        expect(field(page)).to_be_focused()
        expect(line(page)).to_have_text("")
        field(page).fill(GIST)
        for count, at in enumerate((field(page), key(page, "kits:link-open")), 1):
            at.focus()
            hold_enter(page)
            current(page)
            assert len(fetches) == count


def test_a_double_click_on_open_reads_a_link_once(browser, link_recipient):
    """The first click's answer comes before the second click."""
    link_recipient.gists[GIST_RAW] = json.dumps(KIT).encode()
    with link_tab(browser, link_recipient) as (page, fetches):
        by_card(page)
        field(page).fill(GIST)
        box = key(page, "kits:link-open").bounding_box()
        page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        page.mouse.down()
        page.mouse.up()
        current(page)
        on(page, "kits:link-open")
        page.mouse.down(click_count=2)
        page.mouse.up(click_count=2)
        page.wait_for_timeout(300)
        assert len(fetches) == 1
        # A click of its own reads it again.
        with page.expect_response(lambda r: r.url.endswith(FETCH)):
            page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        assert len(fetches) == 2


def test_replace_file_takes_the_link_field_away(browser, link_recipient, tmp_path):
    link_recipient.gists[GIST_RAW] = json.dumps(KIT).encode()
    newer = tmp_path / "newer.json"
    newer.write_text(json.dumps({"version": 1, "items": [skill("newer")]}))
    with link_tab(browser, link_recipient) as (page, fetches):
        by_card(page)
        read_link(page)
        page.evaluate(HOLD_READS)
        pick(page, newer, "kits:replace")
        page.wait_for_function("held.length === 1")
        # The file is not read yet: the link still stands.
        expect(field(page)).to_have_value(GIST)
        field(page).focus()
        page.evaluate("held[0].read()")
        expect(rows(page).locator(".cut").first).to_have_text("newer")
        expect(field(page)).to_have_count(0)
        expect(page.get_by_text(GITHUB_READ)).to_be_hidden()
        # Nor does the hidden field keep the old link.
        expect(page.locator(RAW_FIELD)).to_have_value("")
        expect(key(page, "kits:replace")).to_be_focused()
        assert len(fetches) == 1


def test_a_file_that_cannot_be_read_leaves_the_link_field(browser, link_recipient, tmp_path):
    link_recipient.gists[GIST_RAW] = json.dumps(KIT).encode()
    newer = tmp_path / "newer.json"
    newer.write_text("{}")
    with link_tab(browser, link_recipient) as (page, fetches):
        by_card(page)
        read_link(page)
        page.evaluate(HOLD_READS)
        pick(page, newer, "kits:replace")
        page.wait_for_function("held.length === 1")
        page.evaluate("held[0].fail()")
        expect(line(page)).to_have_text("Could not read this file.")
        expect(field(page)).to_have_value(GIST)
        # It opens again from there.
        with page.expect_response(lambda r: r.url.endswith(FETCH)):
            key(page, "kits:link-open").click()
        current(page)
        assert len(fetches) == 2


@pytest.mark.parametrize("end", ["read", "fail"])
@pytest.mark.parametrize("way", ["edit", "leave"])
def test_an_edit_while_a_link_is_read_drops_its_text(browser, link_recipient, way, end):
    if end == "read":
        link_recipient.gists[GIST_RAW] = json.dumps(KIT).encode()
    with link_tab(browser, link_recipient, refuses=end == "fail") as (page, fetches):
        by_card(page)
        sent = asked(page)
        held = hold(page, f"**{FETCH}")
        field(page).fill(GIST)
        field(page).press("Enter")
        wait_held(page, held)
        if way == "edit":
            field(page).fill(f"{GIST}x")
        else:
            page.get_by_role("link", name="Library", exact=True).click()
            expect(title(page)).to_have_text("Library")
            page.get_by_role("link", name="Kits", exact=True).click()
            expect(key(page, "kits:open-link")).to_be_visible()
        focused = "document.activeElement.dataset.focus || document.activeElement.tagName"
        before = page.evaluate(focused)
        link_ends(page, held)
        assert page.evaluate(focused) == before
        expect(rows(page)).to_have_count(0)
        if way == "edit":
            expect(field(page)).to_have_value(f"{GIST}x")
            expect(line(page)).to_have_text("")
            on(page, "kits:link-open")
        else:
            expect(field(page)).to_have_count(0)
            expect(key(page, "kits:open-link")).to_be_visible()
        assert sent == [] and len(fetches) == 1


def test_a_second_link_waits_until_the_first_read_ends(browser, link_recipient):
    link_recipient.gists[GIST_RAW] = json.dumps(KIT).encode()
    with link_tab(browser, link_recipient) as (page, fetches):
        by_card(page)
        sent = asked(page)
        held = hold(page, f"**{FETCH}")
        field(page).fill(GIST)
        field(page).press("Enter")
        wait_held(page, held)
        off(page, "kits:link-open")
        field(page).press("Enter")
        key(page, "kits:back").click()
        key(page, "kits:open-link").click()
        off(page, "kits:link-open")
        field(page).fill(GIST)
        field(page).press("Enter")
        page.wait_for_timeout(300)
        assert len(fetches) == 1
        link_ends(page, held)
        # The first read's Kit is not this screen's: nothing is drawn, and Open is on again.
        expect(rows(page)).to_have_count(0)
        expect(line(page)).to_have_text("")
        assert sent == []
        on(page, "kits:link-open")
        key(page, "kits:link-open").click()
        current(page)
        assert len(fetches) == 2


@pytest.mark.parametrize("way", ["mouse", "space"])
def test_an_open_that_was_off_at_the_press_reads_nothing(browser, link_recipient, way):
    """The press begins while a link is read, and ends once its Kit is in."""
    link_recipient.gists[GIST_RAW] = json.dumps(KIT).encode()
    with link_tab(browser, link_recipient) as (page, fetches):
        by_card(page)
        held = hold(page, f"**{FETCH}")
        field(page).fill(GIST)
        field(page).press("Enter")
        wait_held(page, held)
        off(page, "kits:link-open")
        press_down(page, key(page, "kits:link-open"), way)
        link_ends(page, held)
        press_up(page, way)
        current(page)
        on(page, "kits:link-open")
        assert len(fetches) == 1
        # A press that slid off the button takes nothing from Enter in the field.
        held = hold(page, f"**{FETCH}")
        field(page).press("Enter")
        wait_held(page, held)
        press_down(page, key(page, "kits:link-open"), "mouse")
        page.mouse.move(5, 5)
        page.mouse.up()
        link_ends(page, held)
        on(page, "kits:link-open")
        assert len(fetches) == 2
        with page.expect_response(lambda r: r.url.endswith(FETCH)):
            field(page).press("Enter")
        on(page, "kits:link-open")
        # A press of its own reads the link again.
        press_down(page, key(page, "kits:link-open"), way)
        with page.expect_response(lambda r: r.url.endswith(FETCH)):
            press_up(page, way)
        assert len(fetches) == 4


@pytest.mark.parametrize("end", ["read", "fail"])
def test_a_slow_link_does_not_follow_another_project(browser, link_recipient, end):
    if end == "read":
        link_recipient.gists[GIST_RAW] = json.dumps(KIT).encode()
    second = link_recipient.home / "work/second"
    second.mkdir(parents=True)
    edit_json(
        link_recipient.home / ".claude.json",
        lambda d: d.setdefault("projects", {}).setdefault(str(second), {}),
    )
    with link_tab(browser, link_recipient, refuses=end == "fail") as (page, fetches):
        with page.expect_response(lambda r: "/api/overview" in r.url, timeout=15000):
            page.locator("#rescan").click()
        by_card(page)
        sent = asked(page)
        held = hold(page, f"**{FETCH}")
        field(page).fill(GIST)
        key(page, "kits:link-open").click()
        wait_held(page, held)
        for name in ("second", "api"):
            pick_project(page, name)
            expect(page.locator("#where-picked")).to_have_text(name)
            expect(page.locator("#main")).not_to_have_class(re.compile("pending"))
        link_ends(page, held)
        assert sent == []
        expect(line(page)).to_have_text("")
        expect(rows(page)).to_have_count(0)
        expect(field(page)).to_have_value(GIST)
        # Open reads it for the project on screen.
        on(page, "kits:link-open")
        key(page, "kits:link-open").click()
        if end == "fail":
            expect(line(page)).to_have_text("No Kit at this link.")
            assert sent == []
        else:
            current(page)
            assert [r.post_data_json["project"] for r in sent] == [project_id(page, "api")]
        assert len(fetches) == 2


def test_a_rescan_while_a_link_is_read_cancels_nothing(browser, link_recipient):
    link_recipient.gists[GIST_RAW] = json.dumps(KIT).encode()
    with link_tab(browser, link_recipient) as (page, fetches):
        by_card(page)
        sent = asked(page)
        held = hold(page, f"**{FETCH}")
        field(page).fill(GIST)
        key(page, "kits:link-open").click()
        wait_held(page, held)
        with page.expect_response(lambda r: "/api/overview" in r.url):
            page.locator("#rescan").click()
        expect(page.locator("#topbar")).not_to_have_class(re.compile(r"\bscanning\b"))
        page.wait_for_timeout(800)
        assert sent == []
        link_ends(page, held)
        current(page)
        assert len(fetches) == 1


def test_compare_again_alone_brings_the_check_back(browser, link_recipient):
    link_recipient.gists[GIST_RAW] = json.dumps(KIT).encode()
    with link_tab(browser, link_recipient) as (page, fetches):
        by_card(page)
        read_link(page)
        scan_elsewhere(link_recipient)
        old(page)
        state = link_recipient.app.state.inventory
        wait_until(page, lambda: not state.rescanning, "the scan did not end")
        expect(page.locator("#topbar")).not_to_have_class(re.compile(r"\bscanning\b"))
        page.wait_for_timeout(300)
        # The focus is in the field, so the page's own read waits: the rows stay faded.
        old(page)
        expect(field(page)).to_be_focused()
        sent = asked(page)
        held = hold(page, "**/api/overview*")
        # Pressed as a person does: the read that the field held back starts at the press.
        key(page, "kits:compare").click(delay=100)
        wait_held(page, held)
        current(page)
        assert len(sent) == 1
        want(page, ROWS[0], "Claude Code").click()
        notice(page)
        page.wait_for_timeout(300)
        assert len(sent) == 1 and held and len(fetches) == 1
        let_go(page, "**/api/overview*", held)


def test_a_tab_that_comes_back_with_the_focus_in_the_field(browser, link_recipient):
    link_recipient.gists[GIST_RAW] = json.dumps(KIT).encode()
    with link_tab(browser, link_recipient) as (page, _):
        page.clock.install()
        page.reload()
        by_card(page)
        read_link(page)
        expect(rows(page).first).to_have_attribute("data-kit", "missing")
        hide_past_the_minute(page, link_recipient)
        state = link_recipient.app.state.inventory
        before = state.inventory
        add_first(link_recipient)
        wait_until(page, lambda: state.inventory is not before and not state.rescanning, "no scan")
        # The stream opens late: only the return says that the rows may be old.
        events = hold(page, "**/api/events")
        assert page.evaluate(IS_OLD) is False
        show_tab(page, True)
        assert page.evaluate(IS_OLD) is True
        page.wait_for_timeout(800)
        old(page)
        expect(field(page)).to_be_focused()
        let_go(page, "**/api/events", events)
        page.wait_for_timeout(500)
        old(page)
        key(page, "kits:replace").focus()
        current(page)
        expect(rows(page).first).not_to_have_attribute("data-kit", "missing")


def test_the_demo_has_no_link_card(page):
    shelf(page)
    expect(key(page, "kits:open-link")).to_have_count(0)
    # Nor does a link in the address open there; it leaves the address all the same.
    page.evaluate(f"location.hash = '#kit=someone/{GIST_ID}'")
    expect(page).to_have_url(re.compile(r"#kits\?project="))
    page.wait_for_timeout(300)
    expect(field(page)).to_have_count(0)
    expect(key(page, "kits:open")).to_be_visible()


def slow_start(page) -> list:
    """The tab starts again; its read of whether this is the demo is held."""
    held = hold(page, "**/api/about")
    page.reload()
    wait_held(page, held)
    return held


def test_a_demo_that_answers_late_offers_nothing_online(page, kit_file):
    held = slow_start(page)
    shelf(page)
    expect(key(page, "kits:open-link")).to_have_count(0)
    pick(page, kit_file)
    current(page)
    for answered in (False, True):
        if answered:
            with answer_to(page, "/api/about"):
                let_go(page, "**/api/about", held)
            expect(page.locator(".brand")).to_contain_text("Demo")
            page.wait_for_timeout(300)
        expect(rows(page).nth(3)).to_contain_text("Missing")
        expect(rows(page).get_by_role("button")).to_have_count(0)
        expect(page.locator("#main .kit-build-foot")).to_be_hidden()
    key(page, "kits:back").click()
    expect(key(page, "kits:open")).to_be_visible()
    expect(key(page, "kits:open-link")).to_have_count(0)


@pytest.mark.parametrize("end", ["read", "fail"])
def test_the_link_card_and_the_pluses_come_with_a_late_start(
    browser, link_recipient, kit_file, end
):
    """A start read that fails is taken as no demo, as on the rest of the page."""
    with link_tab(browser, link_recipient, refuses=end == "fail") as (page, _):

        def ends(held: list) -> None:
            if end == "read":
                let_go(page, "**/api/about", held)
            else:
                held[0].fulfill(status=500, json={})

        # On the shelf the card comes, and the focus stays where it was.
        held = slow_start(page)
        shelf(page, "api").focus()
        expect(key(page, "kits:open-link")).to_have_count(0)
        ends(held)
        expect(key(page, "kits:open-link")).to_be_visible()
        expect(key(page, "kits:open")).to_be_focused()
        page.unroute("**/api/about")
        # In an opened Kit the pluses come in place.
        held = slow_start(page)
        open_kit(page, kit_file, "api")
        expect(rows(page).first).to_have_attribute("data-kit", "missing")
        expect(rows(page).get_by_role("button")).to_have_count(0)
        ends(held)
        plus = want(page, ROWS[0], "Claude Code")
        plus.click()
        picked(page, ROWS[0])
        on(page, "kits:check")
