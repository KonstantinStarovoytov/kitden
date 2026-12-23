"""Open a Kit… on the Kits page: a file someone sent is compared with the top bar's project and one
client, read-only, on the medium sample with the two brandkits of test_kits.py."""

import json
import re

import pytest
from playwright.sync_api import expect

from kitden.views.words import KIT_STATUS
from tests.browser.test_kits import COMPARE, KIT, ROWS, asked, before_start, kit_file, skill
from tests.browser.test_kits_page import key, pick_project, project_id

pytestmark = pytest.mark.browser

# Fixtures: a second brandkit in atlas; the Kit as a file.
__all__ = ["before_start", "kit_file"]

CELL = ".mirror-cell"


def shelf(page, project: str = "atlas"):
    """The shelf on `project`, with the page's first read over; its Open a Kit… card."""
    page.evaluate(f"location.hash = '#kits?project={project_id(page, project)}'")
    card = key(page, "kits:open")
    expect(card).to_have_text("Open a Kit…")
    expect(key(page, "kits:new")).to_be_enabled()
    expect(page.locator("#scanned")).not_to_contain_text("…")
    return card


def pick(page, path) -> None:
    with page.expect_file_chooser() as chooser:
        key(page, "kits:open").click()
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
