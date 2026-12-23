"""Open a Kit… on the Kits page: a file someone sent is compared with the top bar's project and one
client, read-only, on the medium sample with the two brandkits of test_kits.py."""

import json
import re

import pytest
from playwright.sync_api import expect

from kitden.kit_files import PackageSkill, export_package, package_file
from kitden.views.words import KIT_STATUS
from tests.browser.test_kits import (
    COMPARE,
    KIT,
    ROWS,
    asked,
    before_start,
    held_first,
    kit_file,
    refusing_tab,
    skill,
)
from tests.browser.test_kits_page import (
    FAILED_SCAN,
    broken_scans,
    cells,
    hide_past_the_minute,
    hold,
    key,
    let_go,
    mouse_over,
    page,
    pick_project,
    project_id,
    scan_elsewhere,
    sender,
    show_tab,
    slow_scans,
    tab,
    wait_held,
    wait_until,
)
from tests.unit.test_kit_sources import write_skill

pytestmark = pytest.mark.browser

# Fixtures: a second brandkit in atlas; the Kit as a file; a tab where a built Kit may have nothing
# to share; sandbox A, whose scans a test can hold.
__all__ = ["before_start", "kit_file", "page", "sender", "tab"]

CELL = ".mirror-cell"


def shelf(page, project: str = "atlas"):
    """The shelf on `project`, with the page's first read over; its Open a Kit… card."""
    page.evaluate(f"location.hash = '#kits?project={project_id(page, project)}'")
    card = key(page, "kits:open")
    expect(card).to_have_text("Open a Kit…")
    expect(key(page, "kits:new")).to_be_enabled()
    expect(page.locator("#scanned")).not_to_contain_text("…")
    return card


def pick(page, path, by: str = "kits:open") -> None:
    with page.expect_file_chooser() as chooser:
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
    # The words can be selected and copied.
    picked = "n => getComputedStyle(n).userSelect || getComputedStyle(n).webkitUserSelect"
    for words in (brandkit.locator(".mirror-note"), plugin.locator(".kit-flat")):
        assert words.evaluate(picked) in ("text", "auto")
    # Nothing can be pressed in the rows, and only the comparison was asked for.
    expect(rows(page).get_by_role("button")).to_have_count(0)
    page.wait_for_timeout(300)
    # (The client's mark is a picture of the page's own.)
    sent = [r for r in sent if "/static/" not in r.url]
    assert [r.url.endswith(COMPARE) for r in sent] == [True]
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
    given = [
        {
            "ordinal": n,
            "name": f"item-{k}",
            "kind": "skill",
            "key": k,
            "status": s,
            "reason": f"Why {k}.",
        }
        for n, (k, s) in enumerate(statuses.items(), 1)
    ]
    page.route(f"**{COMPARE}", lambda route: route.fulfill(json={"rows": given, "name": "Ours"}))
    shelf(page)
    pick(page, kit_file)
    expect(rows(page)).to_have_count(len(given))
    expect(title(page)).to_have_text("Ours")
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
            expect(shown.get_by_role("img")).to_have_count(0)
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
    expect(rows(page).get_by_role("img")).to_have_count(0)


def test_another_client_compares_again_and_leaves_the_shelfs_client(page, kit_file):
    shelf(page)
    sent = asked(page)
    pick(page, kit_file)
    expect(rows(page)).to_have_count(len(ROWS))
    expect(page.locator("#main .mirror-client")).to_have_text(["Kit", "Claude Code"])
    held: list = []
    page.route(f"**{COMPARE}", lambda route: held.append(route))
    client(page, "Codex").click()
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
    compare_again(tab)
    current(tab)
    expect(key(tab, "kits:compare")).to_be_focused()


@pytest.mark.parametrize("back", ["in the scan", "after it"])
def test_a_tab_that_comes_back_marks_the_rows_old_at_once(tab, sender, kit_file, back):
    tab.clock.install()
    tab.reload()
    open_kit(tab, kit_file, "website")
    expect(rows(tab).first).to_contain_text("Missing")
    hide_past_the_minute(tab, sender)
    state = sender.app.state.inventory
    before = state.inventory
    events = hold(tab, "**/api/events")
    with slow_scans(sender) as (began, go):
        add_first(sender)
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
    expect(rows(tab).first).not_to_contain_text("Missing")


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
        pick(page, repeated, "kits:replace")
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
