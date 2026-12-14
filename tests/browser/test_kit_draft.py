"""The Library List's Kit draft, by keys only, on the medium sample with the plan's nine example
skills in Claude Code: a task's skills go in at once, a row's own button adds one more, the Kit
line opens, removes a pick and closes with Escape, and the rows still move with the arrows and
open their Details with Enter. On the Atlas sandbox, a same-name skill is added from its Details.
Nothing is posted, so no Kit is made and nothing is installed."""

import json

import pytest
from playwright.sync_api import expect

from tests.browser.conftest import open_tab
from tests.browser.test_kits import (
    atlas_list,
    make_atlas,
    press_task,
    refusing_tab,
    sandbox_page,
    tab_to,
)
from tests.browser.test_task_menu import choose, settled

pytestmark = pytest.mark.browser

EXAMPLE = (
    "frontend-design",
    "a11y-check",
    "ui-review",
    "design-tokens",
    "pr-review",
    "test-plan",
    "webapp-testing",
    "write-docs",
    "changelog",
)


@pytest.fixture
def before_start():
    def add(home) -> None:
        for name in EXAMPLE:
            skill = home / ".claude/skills" / name / "SKILL.md"
            skill.parent.mkdir(parents=True, exist_ok=True)
            skill.write_text(f"---\nname: {name}\ndescription: The {name} skill.\n---\n")

    return add


def press(page, locator) -> None:
    locator.focus()
    page.keyboard.press("Enter")


def shown_row(page) -> str:
    return page.evaluate("document.activeElement.querySelector('.words.name')?.textContent || ''")


def stands_still(page, node) -> None:
    """Details may be drawn again as the page's late reads come in: wait until `node` stays."""
    expect(node).to_be_visible()
    for _ in range(20):
        node.evaluate("node => { node.dataset.seen = '1'; }")
        page.wait_for_timeout(500)
        if node.evaluate("node => node.dataset.seen === '1'"):
            return
    pytest.fail("Details were still being drawn again after 10 s")


def walk_to(page, main, name: str) -> None:
    """Focus the List's first item row, then go down with the arrows to the row `name`."""
    main.locator('[role="row"][data-row^="item:"]').first.focus()
    for _ in range(40):
        if shown_row(page) == name:
            return
        page.keyboard.press("ArrowDown")
    raise AssertionError(f"no row {name}")


@pytest.mark.parametrize("width", [390, 520, 1280])
def test_keys_build_a_kit_from_two_tasks(page, demo, width):
    """Where a name has room (three clients: from 768 px) a row's own button adds a skill;
    elsewhere rows have none, and the bulk action, the Kit line and Details do it all."""
    wide = width >= 768
    page.set_viewport_size({"width": width, "height": 900})
    posts: list[str] = []
    page.on("request", lambda request: request.method != "GET" and posts.append(request.url))
    atlas = next(
        p["id"]
        for p in page.evaluate("fetch('/api/projects').then(r => r.json())")
        if p["path"].endswith("/work/atlas")
    )
    main = page.locator("#main")
    button = settled(page, f"#library?kind=plugin&view=list&project={atlas}")

    # The idle List: Share setup… and no Kit button on any row.
    expect(main.locator('[data-focus="share:open"]')).to_have_text("Share setup…")
    expect(main.locator(".kit-pick")).to_have_count(0)

    # A task in a project with three clients asks for the client first.
    choose(page, button, "UI & design")
    press(page, main.get_by_role("button", name="Choose project and client…"))
    drawer = page.locator("#drawer")
    press(page, drawer.get_by_role("button", name="Claude Code", exact=True))
    press(page, drawer.get_by_role("button", name="Choose", exact=True))
    add = main.locator('[data-focus="kit:add"]')
    expect(add).to_have_text("Add 4 to Kit")
    expect(main.locator('[data-focus="kit:client"]')).to_be_visible()

    press(page, add)
    expect(add).to_have_text("All added")
    line = main.locator('[data-focus="kit:line"]')
    expect(line).to_have_text("Kit · 4")
    expect(page.locator("#said")).to_have_text("4 skills added to the Kit")

    # Testing keeps the picks. Wide, a row's own button adds one more; narrow, rows have no
    # button to see or reach, and the skill's Details add it.
    choose(page, main.locator('[data-focus="filter:task"]'), "Testing")
    if wide:
        a11y = main.get_by_role("button", name="Remove a11y-check from Kit")
        expect(a11y).to_have_attribute("aria-pressed", "true")
        walk_to(page, main, "test-plan")
        page.keyboard.press("Tab")
        pick = main.get_by_role("button", name="Add test-plan to Kit")
        expect(pick).to_be_focused()
        page.keyboard.press("Enter")
        expect(line).to_have_text("Kit · 5")
        picked = main.get_by_role("button", name="Remove test-plan from Kit")
        expect(picked).to_have_attribute("aria-pressed", "true")
    else:
        assert main.locator(".kit-pick").count() > 0
        assert all(not b.is_visible() for b in main.locator(".kit-pick").all())
        walk_to(page, main, "test-plan")
        page.keyboard.press("Tab")
        assert "kit-pick" not in page.evaluate("document.activeElement.className")
        walk_to(page, main, "test-plan")
        page.keyboard.press("Enter")
        pick = drawer.get_by_role("button", name="Add test-plan to Kit")
        stands_still(page, pick)
        tab_to(page, "a.getAttribute('aria-label') === 'Add test-plan to Kit'")
        page.keyboard.press("Enter")
        expect(line).to_have_text("Kit · 5")
        expect(drawer.get_by_role("button", name="Remove test-plan from Kit")).to_be_focused()
        page.keyboard.press("Escape")
    picks = 5

    # The Kit line: open, remove one, Escape closes and gives focus back to Kit · N.
    press(page, line)
    expect(line).to_have_attribute("aria-expanded", "true")
    expect(main.locator(".kit-chip")).to_have_count(picks)
    press(page, main.locator(".kit-chips").get_by_role("button", name="Remove test-plan from Kit"))
    expect(line).to_have_text(f"Kit · {picks - 1}")
    expect(main.locator(".kit-chip")).to_have_count(picks - 1)
    assert page.evaluate("document.activeElement.dataset.focus").startswith("kit:remove:")
    page.keyboard.press("Escape")
    expect(line).to_have_attribute("aria-expanded", "false")
    expect(line).to_be_focused()

    # Escape also closes the list while focus is still on Kit · N.
    page.keyboard.press("Enter")
    expect(line).to_have_attribute("aria-expanded", "true")
    expect(line).to_be_focused()
    page.keyboard.press("Escape")
    expect(line).to_have_attribute("aria-expanded", "false")
    expect(line).to_be_focused()

    # The Kit's controls and each shown row button stay inside the window.
    for control in [add, line, *(main.locator(".kit-pick").all() if wide else [])]:
        box = control.bounding_box()
        assert box and box["x"] >= 0 and box["x"] + box["width"] <= width, control

    # Clear Kit, and the last pick's remove, give focus to the share slot.
    press(page, line)
    press(page, main.locator('[data-focus="kit:clear"]'))
    expect(main.locator(".kit-open")).to_have_count(0)
    expect(add).to_be_focused()
    if wide:
        walk_to(page, main, "test-plan")
        page.keyboard.press("Tab")
        page.keyboard.press("Enter")
    else:
        press(page, add)
    left = 1 if wide else 3
    expect(line).to_have_text(f"Kit · {left}")
    press(page, line)
    for _ in range(left):
        press(page, main.locator(".kit-chips .kit-x").first)
    expect(main.locator(".kit-open")).to_have_count(0)
    expect(add).to_be_focused()

    # The rows still move with the arrows and open their Details with Enter.
    first = main.locator('[role="row"][data-row^="item:"]').first
    first.focus()
    page.keyboard.press("ArrowDown")
    focused = page.evaluate("document.activeElement.dataset.row")
    assert focused and focused != first.get_attribute("data-row")
    name = page.evaluate("document.activeElement.querySelector('.words.name').textContent")
    page.keyboard.press("Enter")
    expect(drawer).to_contain_text(name)

    assert posts == [], "a Kit pick posts nothing"


def choose_claude_code(page, width: int):
    """The List on atlas at `width`, UI & design on, and Claude Code chosen as the Kit's client."""
    page.set_viewport_size({"width": width, "height": 900})
    atlas = next(
        p["id"]
        for p in page.evaluate("fetch('/api/projects').then(r => r.json())")
        if p["path"].endswith("/work/atlas")
    )
    main = page.locator("#main")
    choose(page, settled(page, f"#library?kind=plugin&view=list&project={atlas}"), "UI & design")
    press(page, main.get_by_role("button", name="Choose project and client…"))
    drawer = page.locator("#drawer")
    press(page, drawer.get_by_role("button", name="Claude Code", exact=True))
    press(page, drawer.get_by_role("button", name="Choose", exact=True))
    expect(main.locator('[data-focus="kit:client"]')).to_be_visible()
    return main


@pytest.mark.parametrize("width", [390, 768, 1280])
def test_the_kits_client_keeps_its_whole_name_in_its_column_head(page, demo, width):
    main = choose_claude_code(page, width)
    mark = main.locator('[data-focus="kit:client"]')
    head = main.locator('.tg-head .col-head:has([data-focus="kit:client"])')
    name = head.locator(".who > span:last-child")
    expect(name).to_have_text("Claude Code")
    assert name.evaluate("n => n.scrollWidth <= n.clientWidth"), name.evaluate(
        "n => [n.scrollWidth, n.clientWidth]"
    )
    cell, box = head.bounding_box(), mark.bounding_box()
    assert (
        cell
        and box
        and cell["x"] <= box["x"]
        and box["x"] + box["width"] <= cell["x"] + cell["width"]
    )
    assert box["width"] >= 24 and box["height"] >= 24
    # The mark still changes the client, by keys.
    press(page, mark)
    expect(
        page.locator("#drawer").get_by_role("heading", name="Choose project and client")
    ).to_be_visible()


UNDER = """([x, y]) => {
  const hit = document.elementFromPoint(x, y);
  const pick = hit && hit.closest('.kit-pick');
  return pick ? pick.getAttribute('aria-label') : String(hit && hit.className);
}"""


def pressed(main) -> list[str]:
    return [
        b.get_attribute("aria-label") or ""
        for b in main.locator('.kit-pick[aria-pressed="true"]').all()
    ]


def list_top(main) -> float:
    return main.locator('[role="treegrid"]').evaluate("n => n.getBoundingClientRect().top")


@pytest.mark.parametrize("motion", ["no-preference", "reduce"])
@pytest.mark.parametrize("width", [768, 1280])
def test_two_presses_on_one_spot_never_pick_the_neighbour(page, demo, width, motion):
    """The first pick and the last removal move no row: two presses at one point, 165 ms or
    320 ms apart, both land on the same row's button, so the Kit holds that skill or nothing."""
    page.emulate_media(reduced_motion=motion)
    main = choose_claude_code(page, width)
    # The List's own motion after the client was chosen ends first.
    page.wait_for_function("() => document.getAnimations().every(a => a.playState !== 'running')")
    target = main.get_by_role("button", name="Add ui-review to Kit")
    box = target.bounding_box()
    assert box
    spot = [box["x"] + box["width"] / 2, box["y"] + box["height"] / 2]
    zero = list_top(main)

    def twice(gap: int) -> None:
        for _ in range(2):
            assert "ui-review" in page.evaluate(UNDER, spot), page.evaluate(UNDER, spot)
            page.mouse.click(*spot)
            page.wait_for_timeout(gap)
        page.wait_for_function(
            "() => document.getAnimations().every(a => a.playState !== 'running')"
        )
        assert "ui-review" in page.evaluate(UNDER, spot), page.evaluate(UNDER, spot)
        assert set(pressed(main)) <= {"Remove ui-review from Kit"}, pressed(main)

    for gap in (165, 320):
        # The first pick, then its removal.
        twice(gap)
        expect(main.locator(".kit-open")).to_have_count(0)
        assert list_top(main) == zero
        # One pick in, then the last removal and a pick again.
        page.mouse.click(*spot)
        expect(main.locator('[data-focus="kit:line"]')).to_have_text("Kit · 1")
        page.wait_for_function(
            "() => document.getAnimations().every(a => a.playState !== 'running')"
        )
        assert list_top(main) == zero
        twice(gap)
        expect(main.locator('[data-focus="kit:line"]')).to_have_text("Kit · 1")
        page.mouse.click(*spot)
        expect(main.locator(".kit-open")).to_have_count(0)


@pytest.mark.parametrize("width", [1280, 1600])
def test_review_kit_ends_where_the_list_ends(page, demo, width):
    """The Kit line is no wider than the List it belongs to."""
    main = choose_claude_code(page, width)
    press(page, main.locator('[data-focus="kit:add"]'))
    review = main.locator('[data-focus="kit:review"]')
    expect(review).to_be_visible()
    page.wait_for_function("() => document.getAnimations().every(a => a.playState !== 'running')")
    end = review.evaluate("n => n.getBoundingClientRect().right")
    table = main.locator('[role="treegrid"]').evaluate("n => n.getBoundingClientRect().right")
    assert abs(end - table) < 1, (end, table)


# A Kit row's name with its button and without it (the button taken out for a moment), and
# whether the button shows.
ROOM = """row => {
  const name = row.querySelector('.words.name');
  const pick = row.querySelector('.kit-pick');
  const shown = getComputedStyle(pick).display !== 'none';
  const room = name.getBoundingClientRect().width;
  const [cell, next] = [pick.parentNode, pick.nextSibling];
  pick.remove();
  const alone = name.getBoundingClientRect().width;
  cell.insertBefore(pick, next);
  return [shown, room, alone];
}"""


def kit_buttons_shown(main) -> list[bool]:
    """Whether each Kit row shows its button; where it does, the name keeps the room it had
    without it, or 96 px at least."""
    shown = []
    for row in main.locator('[role="row"][data-row^="item:"]:has(.kit-pick)').all():
        visible, room, alone = row.evaluate(ROOM)
        if visible:
            assert room >= min(alone, 96) - 0.5, (row.inner_text(), room, alone)
        shown.append(visible)
    return shown


@pytest.mark.parametrize("width", [520, 768])
def test_a_rows_kit_button_shows_only_where_the_name_keeps_its_room_three_clients(
    page, demo, width
):
    """Three clients: at 520 px a name has no room to spare and no row shows the button; at
    768 px each does, and each name keeps its room."""
    main = choose_claude_code(page, width)
    assert kit_buttons_shown(main) == [width >= 768] * 4


FLAGGED = """(row, [text, kind]) => {
  const flag = document.createElement('span');
  flag.className = kind ? `flag ${kind}` : 'flag';
  flag.textContent = text;
  row.querySelector('.words.name').after(flag);
  const name = row.querySelector('.words.name');
  const pick = row.querySelector('.kit-pick');
  const shown = getComputedStyle(pick).display !== 'none';
  const room = name.getBoundingClientRect().width;
  const cell = row.querySelector('.tg-name');
  // The container query measures the cell without its padding.
  const style = getComputedStyle(cell);
  const box = cell.getBoundingClientRect().width
    - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight);
  const [parent, next] = [pick.parentNode, pick.nextSibling];
  pick.remove();
  const alone = name.getBoundingClientRect().width;
  parent.insertBefore(pick, next);
  flag.remove();
  return { shown, room, alone, cell: box };
}"""


@pytest.mark.parametrize("width", [768, 1280])
def test_a_flagged_rows_kit_button_shows_only_where_its_name_keeps_its_room(page, demo, width):
    """A row with a flag (the name, its flags, "Skill", then the button): where the name cell is
    narrow the row shows no button, and Details still pick it; where it shows, the name keeps
    its room."""
    main = choose_claude_code(page, width)
    row = main.locator('[role="row"][data-row^="item:"]:has(.kit-pick)').first
    for text, kind in (
        ("Codex loads it 2 times", ""),
        ("From the last good read at 14:02", "info"),
    ):
        seen = row.evaluate(FLAGGED, [text, kind])
        if seen["shown"]:
            assert seen["room"] >= min(seen["alone"], 96) - 0.5, (text, seen)
        # Shown only where the name cell, without its padding, is 380 px or more.
        assert seen["shown"] == (seen["cell"] >= 380), (text, seen)
        if width == 768:
            assert not seen["shown"], (text, seen)


@pytest.fixture
def codex_only(tmp_path, monkeypatch):
    """The Atlas sandbox: Codex only."""
    with sandbox_page(make_atlas, tmp_path / "atlas", monkeypatch) as served:
        yield served


def test_a_rows_kit_button_shows_only_where_the_name_keeps_its_room_one_client(browser, codex_only):
    """One client at 520 px: the name has room, so each row shows the button."""
    with open_tab(browser, codex_only.url) as page:
        page.set_viewport_size({"width": 520, "height": 900})
        main = page.locator("#main")
        atlas_list(page, codex_only)
        press_task(page, "UI & design")
        expect(main.locator('[data-focus="kit:add"]')).to_have_text("Add 4 to Kit")
        assert kit_buttons_shown(main) == [True] * 4


def test_at_390_px_keys_review_the_kit_and_resume_it_from_the_map(browser, demo):
    """Narrow, rows have no Kit button: the bulk action adds; Review Kit stays inside the
    window above the rows, and Edit Kit gives focus back to it. Resume Kit from
    the Map focuses Kit · N once the List is drawn."""
    # The demo has no public skills: the export route refuses with a 422, which the console logs.
    with refusing_tab(browser, demo) as (page, refused):
        main = choose_claude_code(page, 390)
        drawer = page.locator("#drawer")
        add = main.locator('[data-focus="kit:add"]')
        press(page, add)
        line = main.locator('[data-focus="kit:line"]')
        expect(line).to_have_text("Kit · 4")

        # Review Kit: inside the window, above the rows; Edit Kit gives focus back.
        review = main.locator('[data-focus="kit:review"]')
        box, rows = review.bounding_box(), main.locator(".table-scroll").bounding_box()
        assert box and rows and box["x"] >= 0 and box["x"] + box["width"] <= 390
        assert box["y"] + box["height"] <= rows["y"]
        with page.expect_response(lambda r: r.url.endswith("/api/kits/export")):
            press(page, review)
        expect(drawer.get_by_role("heading", name="Review Kit")).to_be_visible()
        press(page, drawer.get_by_role("button", name="Edit Kit"))
        expect(review).to_be_focused()
        expect(line).to_have_text("Kit · 4")

        # Resume Kit from the Map: the List draws, then Kit · N takes focus.
        page.evaluate("location.hash = location.hash.replace('view=list', 'view=map')")
        share = main.locator('[data-focus="share:open"]')
        expect(share).to_be_visible()
        press(page, share)
        press(page, drawer.get_by_role("button", name="Resume Kit"))
        expect(line).to_be_focused()
        expect(line).to_have_attribute("aria-expanded", "true")
    assert [status for url, status in refused if url.endswith("/api/kits/export")] == [422]


AT_ITS_CENTRE = """node => {
  const box = node.getBoundingClientRect();
  const hit = document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2);
  return Boolean(hit) && node.contains(hit);
}"""


def first_project_is_in_sight(page, opener) -> None:
    """Open the project menu by keys: its first project row is what a pointer at its centre hits."""
    press(page, opener)
    first = page.locator("#drawer .where-menu [role='option']").first
    expect(first).to_be_visible()
    page.wait_for_timeout(300)  # the menu's own opening motion
    assert first.evaluate(AT_ITS_CENTRE), first.inner_text()
    page.keyboard.press("Escape")


@pytest.mark.parametrize("width", [390, 1280])
def test_the_project_menu_shows_whole_in_share_setup_and_the_kit_chooser(page, demo, width):
    """Under All projects the project menu of Share setup… and of Choose project and client…
    is not cut by the Kit line's place text: its first row can be pressed where it is seen."""
    page.set_viewport_size({"width": width, "height": 900})
    main = page.locator("#main")
    drawer = page.locator("#drawer")
    button = settled(page, "#library?kind=plugin&view=list")
    press(page, main.locator('[data-focus="share:open"]'))
    expect(drawer.get_by_role("heading", name="Share setup")).to_be_visible()
    first_project_is_in_sight(page, drawer.locator("#share-where"))
    page.keyboard.press("Escape")
    expect(drawer.get_by_role("heading", name="Share setup")).to_have_count(0)
    choose(page, button, "UI & design")
    press(page, main.get_by_role("button", name="Choose project and client…"))
    first_project_is_in_sight(page, drawer.locator("#kit-where"))
    # A project picked by keys: the menu is drawn again with it, and focus stays on its button.
    press(page, drawer.locator("#kit-where"))
    expect(drawer.locator(".where-menu [role='option']").first).to_be_visible()
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Enter")
    expect(drawer.locator("#kit-where")).not_to_have_text("Choose a project")
    expect(drawer.locator("#kit-where")).to_be_focused()


TWIN = "test-runner"
LONG = "frontend-design-system-accessibility-review-and-ui-checklists"


def make_atlas_twin(root, monkeypatch):
    """The Atlas sandbox, plus a skill two plugins of one Codex marketplace have by name: Codex
    loads the user's copy, which is the first plugin's, so its exact copy is known. And a
    UI skill with a 61-character name."""
    home, project, extra = make_atlas(root, monkeypatch)
    text = f"---\nname: {TWIN}\ndescription: Runs the tests, from alpha.\n---\n"
    own = home / ".agents/skills" / TWIN / "SKILL.md"
    own.parent.mkdir(parents=True)
    own.write_text(text)
    market = home / "market"
    for plugin in ("alpha", "beta"):
        skill = market / "plugins" / plugin / "skills" / TWIN / "SKILL.md"
        skill.parent.mkdir(parents=True)
        skill.write_text(text.replace("alpha", plugin))
    listed = market / ".agents/plugins/marketplace.json"
    listed.parent.mkdir(parents=True)
    plugins = [{"name": p, "source": f"./plugins/{p}"} for p in ("alpha", "beta")]
    listed.write_text(json.dumps({"name": "team", "plugins": plugins}))
    config = home / ".codex/config.toml"
    added = f'\n[marketplaces.team]\nsource_type = "local"\nsource = "{market}"\n'
    config.write_text(config.read_text() + added)
    long = home / ".agents/skills" / LONG / "SKILL.md"
    long.parent.mkdir(parents=True)
    long.write_text(f"---\nname: {LONG}\ndescription: Checks a page's design.\n---\n")
    return home, project, extra


@pytest.fixture
def atlas_twin(tmp_path, monkeypatch):
    with sandbox_page(make_atlas_twin, tmp_path / "atlas", monkeypatch) as served:
        yield served


def test_at_390_px_keys_add_a_same_name_skill_from_its_details(browser, atlas_twin):
    """A skill another source has by name stays out of the bulk action; its Details add its known
    copy, by keys, in a narrow window."""
    with open_tab(browser, atlas_twin.url) as page:
        page.set_viewport_size({"width": 390, "height": 900})
        posts: list[str] = []
        page.on("request", lambda r: r.method != "GET" and posts.append(r.url))
        main = page.locator("#main")
        atlas_list(page, atlas_twin)
        press_task(page, "Testing")
        add = main.locator('[data-focus="kit:add"]')
        expect(add).to_have_text("Add 3 to Kit")
        press(page, add)
        line = main.locator('[data-focus="kit:line"]')
        expect(line).to_have_text("Kit · 3")

        walk_to(page, main, TWIN)
        page.keyboard.press("Enter")
        details = page.locator("#drawer")
        expect(details).to_contain_text("Another source has a skill with this name")
        pick = details.get_by_role("button", name=f"Add {TWIN} to Kit")
        # Details may be drawn again as the page's late reads come in: wait until they stand still.
        for _ in range(20):
            pick.evaluate("node => { node.dataset.seen = '1'; }")
            page.wait_for_timeout(500)
            if pick.evaluate("node => node.dataset.seen === '1'"):
                break
        tab_to(page, f"a.getAttribute('aria-label') === 'Add {TWIN} to Kit'")
        expect(pick).to_be_focused()
        page.keyboard.press("Enter")
        expect(line).to_have_text("Kit · 4")
        expect(details.get_by_role("button", name=f"Remove {TWIN} from Kit")).to_be_focused()
        page.keyboard.press("Escape")
        press(page, line)
        expect(main.locator(".kit-chips .kit-name")).to_contain_text([TWIN])
        assert posts == [], "a Kit pick posts nothing"


def test_at_390_px_a_long_name_in_the_kit_keeps_its_remove_in_the_window(browser, atlas_twin):
    """Kit · N's list in a narrow window: a 61-character name is cut, and every pick's remove
    stays inside the window."""
    with open_tab(browser, atlas_twin.url) as page:
        page.set_viewport_size({"width": 390, "height": 900})
        main = page.locator("#main")
        atlas_list(page, atlas_twin)
        press_task(page, "UI & design")
        add = main.locator('[data-focus="kit:add"]')
        expect(add).to_have_text("Add 5 to Kit")
        press(page, add)
        line = main.locator('[data-focus="kit:line"]')
        press(page, line)
        expect(main.locator(".kit-chip")).to_have_count(5)
        for chip in main.locator(".kit-chip").all():
            box = chip.bounding_box()
            remove = chip.locator(".kit-x").bounding_box()
            assert box and remove and box["x"] >= 0 and box["x"] + box["width"] <= 390, box
            assert remove["x"] + remove["width"] <= 390, remove
        name = main.locator(".kit-chip .kit-name", has_text=LONG)
        assert name.evaluate("n => n.scrollWidth > n.clientWidth")
        press(page, main.get_by_role("button", name=f"Remove {LONG} from Kit"))
        expect(line).to_have_text("Kit · 4")


def make_atlas_full(root, monkeypatch):
    """The Atlas sandbox, plus 47 skills of no task (Other): with Testing's three, 50 and more."""
    home, project, extra = make_atlas(root, monkeypatch)
    for at in range(47):
        name = f"batch-{at:02d}"
        skill = home / ".agents/skills" / name / "SKILL.md"
        skill.parent.mkdir(parents=True)
        skill.write_text(f"---\nname: {name}\ndescription: Step {at}.\n---\n")
    return home, project, extra


@pytest.fixture
def atlas_full(tmp_path, monkeypatch):
    with sandbox_page(make_atlas_full, tmp_path / "atlas", monkeypatch) as served:
        yield served


@pytest.mark.parametrize("motion", ["no-preference", "reduce"])
@pytest.mark.parametrize("width", [768, 1280])
def test_the_fiftieth_pick_and_its_removal_move_no_row(browser, atlas_full, width, motion):
    """The room left is said on the Kit line itself: at the 50th pick and at the first removal
    from 50, two presses on one spot land on the same row's button, and the List stays put."""
    with open_tab(browser, atlas_full.url) as page:
        page.emulate_media(reduced_motion=motion)
        page.set_viewport_size({"width": width, "height": 900})
        main = page.locator("#main")
        line = main.locator('[data-focus="kit:line"]')
        atlas_list(page, atlas_full)
        press_task(page, "Other")
        add = main.locator('[data-focus="kit:add"]')
        expect(add).to_have_text("Add 47 to Kit")
        press(page, add)
        expect(line).to_have_text("Kit · 47")
        press_task(page, "Testing")
        for name in ("a11y-check", "test-plan"):
            press(page, main.get_by_role("button", name=f"Add {name} to Kit"))
        expect(line).to_have_text("Kit · 49")
        page.wait_for_function(
            "() => document.getAnimations().every(a => a.playState !== 'running')"
        )
        target = main.get_by_role("button", name="Add webapp-testing to Kit")
        box = target.bounding_box()
        assert box
        spot = [box["x"] + box["width"] / 2, box["y"] + box["height"] / 2]
        top = list_top(main)
        for gap in (165, 320):
            # The 50th pick, then its removal, at one spot.
            for count in (50, 49):
                assert "webapp-testing" in page.evaluate(UNDER, spot), page.evaluate(UNDER, spot)
                page.mouse.click(*spot)
                page.wait_for_timeout(gap)
                expect(line).to_have_text(f"Kit · {count}")
            page.wait_for_function(
                "() => document.getAnimations().every(a => a.playState !== 'running')"
            )
            assert list_top(main) == top
            assert "webapp-testing" in page.evaluate(UNDER, spot), page.evaluate(UNDER, spot)
        # At 50 the room is said on the Kit line.
        page.mouse.click(*spot)
        expect(main.locator(".kit-line")).to_contain_text("50 selected, the most a Kit holds.")
        assert list_top(main) == top


ROOM_SEEN = """() => {
  const place = document.querySelector('#main .kit-line .kit-place');
  const room = place.querySelector('.kit-room');
  const a = place.getBoundingClientRect(), b = room.getBoundingClientRect();
  const seen = Math.min(a.right, b.right) - Math.max(a.left, b.left);
  return { seen, start: b.left - a.left, title: place.title };
}"""


@pytest.mark.parametrize("width", [320, 390, 1280])
def test_the_room_words_start_where_they_show_at_50_picks(browser, atlas_full, width):
    """At 50 picks the room words stand at the start of the place text, so their start shows in
    a narrow window; the title holds them and the place in full; they are said once."""
    with open_tab(browser, atlas_full.url) as page:
        page.set_viewport_size({"width": width, "height": 900})
        main = page.locator("#main")
        line = main.locator('[data-focus="kit:line"]')
        atlas_list(page, atlas_full)
        press_task(page, "Other")
        press(page, main.locator('[data-focus="kit:add"]'))
        expect(line).to_have_text("Kit · 47")
        press_task(page, "Testing")
        press(page, main.locator('[data-focus="kit:add"]'))
        expect(line).to_have_text("Kit · 50")
        words = "50 selected, the most a Kit holds."
        room = page.evaluate(ROOM_SEEN)
        assert room["start"] <= 0.5 and room["seen"] >= 40, room
        assert room["title"] == f"{words} atlas · Codex", room
        expect(page.locator("#said")).to_have_text(f"3 skills added to the Kit. {words}")
