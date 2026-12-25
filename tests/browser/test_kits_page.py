"""The Kits page on the medium sample with the Kit draft's nine example skills in Claude Code: a
shelf with a card for each kind of work, and the one Kit a card starts, which another project or
client never clears without a question. On sandbox A of test_kits.py, the Kit's file: asked for
after the picks, read on the rows and in Details, saved, and put in a gist by a fake `gh`."""

import contextlib
import json
import re
import shutil
import threading

import pytest
from playwright.sync_api import expect

from kitden.demo.sample import PUBLIC_SKILL
from kitden.kits import KitSkill, parse_kit
from kitden.views.kit_sources import FILES_TOO_LARGE
from kitden.views.tasks import TASK_WORDS
from tests.browser.conftest import new_tab, origin
from tests.browser.test_kits import (
    EXPORT,
    GIST_LINK,
    LINK,
    PRIVATE_FOLDER,
    TOKEN_NOTE,
    client_files,
    clipboard_tab,
    exports,
    held_first,
    linker,
    make_private_folder,
    mixed,
    refusing_tab,
    sandbox_page,
    tab_key,
    tab_to,
)
from tests.unit.test_kit_sources import (
    COMMIT,
    MARK,
    PRIVATE_SKILL,
    PUBLIC,
    edit_json,
    make_sandbox_a,
    write_skill,
)

pytestmark = pytest.mark.browser

# Fixtures: sandbox A with a fake gh; sandbox A with more skills of its own.
__all__ = ["linker", "mixed"]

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

LIST = "**/api/library-list?*"
MAP = "**/api/library-map?*"
RESCAN = "/api/rescan"
UPDATE = "/api/kits/mine/update"


@contextlib.contextmanager
def kits_tab(browser, site, refusals: tuple[int, ...] = (), says: tuple = ()):
    """A tab as open_tab's. An export that answers 422 (nothing can be shared), or one of
    `refusals` (a Rescan's too), is an answer here, but Chromium and WebKit log it in the console
    ("Failed to load resource: the server responded with a status of 422 …"): one such line for
    each is no error.
    Any other refused request, and any other line, fails the test. `says`: how other lines a test
    causes on purpose start, one line for each (a tuple: any of these)."""
    context = browser.new_context(viewport={"width": 1280, "height": 800})
    page, errors = new_tab(context, site.url)
    refused: list = []
    page.on("response", lambda r: r.status >= 400 and refused.append((r.url, r.status)))
    yield page
    context.close()
    known = [s for url, s in refused if url.endswith(EXPORT) and s in (422, *refusals)]
    known += [s for url, s in refused if url.endswith(RESCAN) and s in refusals]
    assert len(known) == len(refused), refused
    lines = [f"Failed to load resource: the server responded with a status of {s} " for s in known]
    for line in (*lines, *says):
        said = next((e for e in errors if e.startswith(line)), None)
        if said is not None:
            errors.remove(said)
    if errors:
        pytest.fail("The page had errors:\n" + "\n".join(errors))


@pytest.fixture
def page(browser, demo):
    with kits_tab(browser, demo) as tab:
        yield tab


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


def project_id(page, name: str) -> str:
    return next(
        p["id"]
        for p in page.evaluate("fetch('/api/projects').then(r => r.json())")
        if p["path"].endswith(f"/work/{name}")
    )


def key(page, name: str):
    return page.locator(f'#main [data-focus="{name}"]')


def open_kits(page, project: str = "atlas"):
    """The Kits page on `project`, its cards in and the page's first read over: the UI & design
    card."""
    page.evaluate(f"location.hash = '#kits?project={project_id(page, project)}'")
    card = key(page, "kits:card:ui-design")
    expect(card).to_be_visible()
    expect(page.locator("#scanned")).not_to_contain_text("…")
    return card


def pick_project(page, name: str) -> None:
    page.locator("#where").click()
    page.get_by_role("listbox", name="Projects").get_by_role(
        "option", name=re.compile(rf"^{name}\b")
    ).first.click()


def start_and_leave(page) -> None:
    """A Kit from the UI & design card, then back on the shelf with its card."""
    open_kits(page).click()
    expect(key(page, "kits:name")).to_have_value("UI & design")
    expect(key(page, "kits:back")).to_be_focused()
    key(page, "kits:back").click()
    expect(key(page, "kits:resume")).to_have_text("UI & design4 items")


def test_the_shelf_lists_kinds_with_counts(page, demo):
    card = open_kits(page)
    expect(card).to_have_text("UI & design4 skills")
    expect(key(page, "kits:new")).to_have_text("New Kit")
    expect(page.get_by_role("heading", name="From your skills")).to_be_visible()
    clients = page.locator("#main").get_by_role("group", name="Client")
    expect(clients.get_by_role("button")).to_have_text(["Claude Code", "Codex", "Cursor"])
    expect(key(page, "kits:client")).to_have_text("Claude Code")

    # Another client, with no Kit, changes the cards at once and keeps the focus.
    clients.get_by_role("button", name="Codex").click()
    expect(key(page, "kits:client")).to_have_text("Codex")
    expect(card).to_have_count(0)
    expect(key(page, "kits:new")).to_be_visible()
    expect(page.locator("#main .kit-ask")).to_have_count(0)


def test_all_projects_asks_for_a_project(page, demo):
    page.evaluate("location.hash = '#kits'")
    expect(page.locator("#main")).to_contain_text("Choose a project.")
    expect(page.locator("#main .kit-card")).to_have_count(0)


def test_a_direct_load_shows_empty_places_until_the_cards_come(page, demo):
    """The page opened on a project's address never asks for a project."""
    atlas = project_id(page, "atlas")
    held: list = []
    page.route("**/api/projects", lambda route: held.append(route))
    page.evaluate(f"history.replaceState(null, '', '#kits?project={atlas}')")
    page.reload()
    places = page.locator("#main .kit-shelf .sk")
    expect(places).to_have_count(3)
    expect(page.get_by_role("heading", name="From your skills")).to_be_visible()
    expect(page.locator("#main")).not_to_contain_text("Choose a project.")
    page.route("**/api/projects", lambda route: route.continue_())
    for route in held:
        route.continue_()
    expect(key(page, "kits:card:ui-design")).to_be_visible()
    expect(places).to_have_count(0)


def test_another_project_asks_before_clearing_a_kit(page, demo):
    start_and_leave(page)
    atlas = project_id(page, "atlas")
    main = page.locator("#main")

    pick_project(page, "website")
    expect(main).to_contain_text("Clear this Kit and switch?")
    expect(main.locator(".kit-card")).to_have_count(0)
    press(page, main.get_by_role("button", name="Cancel"))
    expect(key(page, "kits:resume")).to_have_text("UI & design4 items")
    expect(key(page, "kits:resume")).to_be_focused()
    assert f"project={atlas}" in page.url

    pick_project(page, "website")
    main.get_by_role("button", name="Clear and switch").click()
    expect(key(page, "kits:new")).to_be_visible()
    expect(key(page, "kits:resume")).to_have_count(0)
    assert f"project={atlas}" not in page.url


def test_the_question_shows_over_the_build_screen_too(page, demo):
    open_kits(page).click()
    expect(key(page, "kits:back")).to_be_visible()
    main = page.locator("#main")
    pick_project(page, "website")
    expect(main).to_contain_text("Clear this Kit and switch?")
    press(page, main.get_by_role("button", name="Cancel"))
    expect(main.locator(".kit-ask")).to_have_count(0)
    expect(key(page, "kits:back")).to_be_focused()
    expect(key(page, "kits:name")).to_have_value("UI & design")


def test_another_client_or_card_asks_before_clearing_a_kit(page, demo):
    start_and_leave(page)
    main = page.locator("#main")
    codex = main.get_by_role("group", name="Client").get_by_role("button", name="Codex")
    for pressed in (codex, key(page, "kits:card:testing"), key(page, "kits:new")):
        pressed.click()
        expect(main).to_contain_text("Clear this Kit and switch?")
        expect(key(page, "kit:switch")).to_be_focused()
        main.get_by_role("button", name="Cancel").click()
        expect(key(page, "kits:resume")).to_be_focused()
        expect(key(page, "kits:client")).to_have_text("Claude Code")
    codex.click()
    main.get_by_role("button", name="Clear and switch").click()
    expect(key(page, "kits:client")).to_have_text("Codex")
    expect(key(page, "kits:client")).to_be_focused()
    expect(key(page, "kits:resume")).to_have_count(0)


def test_an_empty_kit_goes_without_a_question(page, demo):
    open_kits(page)
    key(page, "kits:new").click()
    expect(key(page, "kits:name")).to_have_value("")
    key(page, "kits:back").click()
    expect(key(page, "kits:new")).to_be_focused()
    expect(key(page, "kits:resume")).to_have_count(0)


def test_a_new_kit_never_takes_the_folders_name(browser, tmp_path, monkeypatch):
    """The folder's name can be private, and the Kit's name goes where the Kit goes."""
    folder = PRIVATE_FOLDER
    with (
        sandbox_page(make_private_folder, tmp_path / "a", monkeypatch) as site,
        kits_tab(browser, site) as page,
    ):
        open_site(page, folder)
        expect(page.locator("#where-picked")).to_have_text(folder)
        sent = exports(page)
        key(page, "kits:new").click()
        title = key(page, "kits:name")
        expect(title).to_have_value("")
        expect(title).to_have_attribute("placeholder", "Kitden Kit")
        for name in ("review", PRIVATE_SKILL):
            add(page, name).click()
        expect(room(page)).to_have_text("1 of 2 included")
        page.get_by_role("switch", name="Include files").click()
        expect(room(page)).to_have_text("2 of 2 included · 1 as files")
        file, text = saved(page, tmp_path / "kit.json")
        assert file == "kitden-kit.json"
        assert folder.encode() not in text and b"Kitden Kit" not in text
        assert len(sent) >= 2
        assert {r.post_data_json["name"] for r in sent} == {""}
        assert not [r for r in sent if folder in r.post_data or "Kitden Kit" in r.post_data]
        expect(title).to_have_value("")
        key(page, "kits:back").click()
        expect(key(page, "kits:resume")).to_have_text("Kitden Kit2 items")


def test_a_kit_whose_client_is_gone_offers_only_clear(page, demo):
    start_and_leave(page)

    def without_claude(route):
        found = route.fetch().json()
        for client in found:
            if client["id"] == "claude_code":
                client["status"] = "off"
        route.fulfill(json=found)

    page.route("**/api/clients", without_claude)
    page.locator("#rescan").click()
    main = page.locator("#main")
    expect(main).to_contain_text("Its project or client is not here any more.")
    expect(main.get_by_role("button")).to_have_text(["Clear Kit"])
    main.get_by_role("button", name="Clear Kit").click()
    expect(key(page, "kits:client")).to_have_text("Codex")


def test_a_failed_read_says_so_and_tries_again(page, demo):
    open_kits(page)
    # A 200 that is not JSON: a refused read would be a console error, which fails the test.
    page.route(LIST, lambda route: route.fulfill(body="no"))
    pick_project(page, "website")
    expect(page.locator("#main")).to_contain_text("Could not read the items.")
    page.unroute(LIST)
    page.locator("#main").get_by_role("button", name="Try again").click()
    expect(key(page, "kits:new")).to_be_visible()


def test_a_client_whose_skills_need_their_own_press_still_offers_new_kit(page, demo):
    """No plugin, and one skill that no card takes: another source has its name too."""
    left = ["design-tokens"]

    def only(route):
        found = route.fetch().json()
        for group in found["groups"]:
            group["items"] = [i for i in group["items"] if i["name"] in left]
            for item in group["items"]:
                item["same_name"] = True
        route.fulfill(json=found)

    for url in (LIST, MAP):
        page.route(url, only)
    main = page.locator("#main")
    page.evaluate(f"location.hash = '#kits?project={project_id(page, 'atlas')}'")
    expect(main.locator(".kit-card")).to_have_text(["New Kit", "Open a Kit…"])
    expect(main).not_to_contain_text("No plugins or skills here.")
    expect(page.locator("#scanned")).not_to_contain_text("…")
    key(page, "kits:new").click()
    expect(main.locator(".mirror-note")).to_have_text("Another source has a skill with this name")
    add(page, "design-tokens").click()
    expect(in_kit(page)).to_have_text("1")
    add(page, "design-tokens").click()
    key(page, "kits:back").click()
    # With nothing at all the sentence stands alone.
    left.clear()
    page.locator("#rescan").click()
    expect(main).to_contain_text("No plugins or skills here.")
    expect(main.locator(".kit-card")).to_have_text(["Open a Kit…"])


def test_the_shelf_posts_nothing(page, demo):
    sent: list[str] = []
    page.on("request", lambda request: request.method != "GET" and sent.append(request.url))
    open_kits(page)
    key(page, "kits:new").click()
    expect(in_kit(page)).to_have_text("0")
    page.wait_for_timeout(500)
    key(page, "kits:back").click()
    expect(key(page, "kits:new")).to_be_visible()
    assert sent == []


def test_the_cards_stand_in_one_column_in_a_narrow_window(page, demo):
    page.set_viewport_size({"width": 390, "height": 900})
    open_kits(page)
    boxes = [card.bounding_box() for card in page.locator("#main .kit-card").all()]
    assert len(boxes) > 2 and len({box["x"] for box in boxes}) == 1
    assert all(box["x"] >= 0 and box["x"] + box["width"] <= 390 for box in boxes)


# The builder ------------------------------------------------------------------------------------


def cells(page, pressed: bool | None = None):
    """The Kit column's cells: all, or those with their item in (or not in) the Kit."""
    state = "" if pressed is None else f'[aria-pressed="{str(pressed).lower()}"]'
    return page.locator(f"#main button.mirror-cell{state}")


def card_cells(page):
    """The UI & design group's cells with their skill in the Kit."""
    return page.locator(
        '#main [data-focus^="kits:row:ui-design:"][aria-pressed="true"]',
    )


def in_kit(page):
    return page.locator("#main .kit-mark")


def add(page, name: str):
    return page.locator("#main").get_by_role("button", name=f"Add {name} to Kit", exact=True)


def room(page):
    return page.locator("#main .kit-room-line")


def new_kit(page) -> None:
    open_kits(page)
    key(page, "kits:new").click()
    expect(in_kit(page)).to_have_text("0")
    expect(cells(page)).not_to_have_count(0)


def test_a_plus_puts_a_skill_in_the_kit_and_a_second_press_takes_it_out(page, demo):
    new_kit(page)
    plus = add(page, "design-tokens")
    expect(plus).to_have_attribute("aria-pressed", "false")
    plus.click()
    expect(plus).to_have_attribute("aria-pressed", "true")
    expect(cells(page, True)).to_have_count(1)
    expect(in_kit(page)).to_have_text("1")
    plus.click()
    expect(plus).to_have_attribute("aria-pressed", "false")
    expect(in_kit(page)).to_have_text("0")


def test_a_card_opens_the_builder_with_its_skills_in(page, demo):
    open_kits(page).click()
    expect(card_cells(page)).to_have_count(4)
    expect(in_kit(page)).to_have_text("4")
    heads = page.locator("#main .kit-mirror > .mirror-client")
    expect(heads).to_have_text(["Claude Code", "Kit4"])
    # Each row is the client's item, an arrow and the Kit's cell; the group's name stands over them.
    expect(page.get_by_role("heading", name="UI & design", level=2)).to_be_visible()
    expect(page.locator("#main span.mirror-cell").filter(has_text="design-tokens")).to_have_count(1)


def test_a_failed_read_keeps_the_picks_and_empty_rows_stand_while_it_runs_again(page, demo):
    open_kits(page).click()
    expect(card_cells(page)).to_have_count(4)
    main = page.locator("#main")
    # A 200 that is not JSON: a refused read would be a console error, which fails the test.
    page.route(LIST, lambda route: route.fulfill(body="no"))
    page.locator("#rescan").click()
    expect(main).to_contain_text("Could not read the items.")
    expect(cells(page)).to_have_count(0)

    held: list = []
    page.route(LIST, lambda route: held.append(route))
    main.get_by_role("button", name="Try again").click()
    empty = main.locator(".kit-mirror > .sk")
    expect(empty).to_have_count(6)
    page.route(LIST, lambda route: route.continue_())
    for route in held:
        route.continue_()
    expect(empty).to_have_count(0)
    expect(card_cells(page)).to_have_count(4)


def test_a_group_button_and_select_all(page, demo):
    new_kit(page)
    group = key(page, "kits:group:ui-design")
    expect(group).to_have_accessible_name("Add UI & design to Kit")
    group.click()
    expect(in_kit(page)).to_have_text("4")
    expect(group).to_have_accessible_name("Remove UI & design from Kit")
    # The name says the state: "pressed" beside "Remove" would say the opposite.
    assert group.get_attribute("aria-pressed") is None
    group.click()
    expect(in_kit(page)).to_have_text("0")
    expect(group).to_have_accessible_name("Add UI & design to Kit")

    every = key(page, "kits:all")
    expect(every).to_have_text("Select all")
    every.click()
    expect(every).to_have_text("Clear selection")
    expect(cells(page, True)).not_to_have_count(0)
    expect(group).to_have_accessible_name("Remove UI & design from Kit")
    every.click()
    expect(every).to_have_text("Select all")
    expect(cells(page, True)).to_have_count(0)
    expect(in_kit(page)).to_have_text("0")


def test_a_skill_with_two_kinds_turns_in_both_groups(page, demo):
    atlas = project_id(page, "atlas")
    page.evaluate(
        """async (project) => {
          const url = `/api/library-list?project=${project}&kind=plugin&show=mine`;
          const list = await fetch(url).then((r) => r.json());
          const items = list.groups.flatMap((group) => group.items);
          const { id } = items.find((item) => item.name === "design-tokens");
          const skills = { [id]: ["ui-design", "testing"] };
          localStorage.setItem("kitden-skill-tasks", JSON.stringify({ v: 1, skills }));
        }""",
        atlas,
    )
    new_kit(page)
    both = add(page, "design-tokens")
    expect(both).to_have_count(2)
    both.first.click()
    for one in both.all():
        expect(one).to_have_attribute("aria-pressed", "true")
    expect(in_kit(page)).to_have_text("1")
    both.last.click()
    expect(cells(page, True)).to_have_count(0)
    expect(in_kit(page)).to_have_text("0")


def test_a_row_says_why_it_cannot_go_in(page, demo):
    """A skill another source has by name too goes in only by its own plus; one that is off here
    has none."""

    def changed(route):
        found = route.fetch().json()
        for item in (item for group in found["groups"] for item in group["items"]):
            if item["name"] == "design-tokens":
                item["same_name"] = True
            if item["name"] == "frontend-design":
                item["cells"]["claude_code"]["state"] = "off"
        route.fulfill(json=found)

    page.route(LIST, changed)
    new_kit(page)
    same = page.locator("#main .mirror-note").filter(has_text="Another source has a skill")
    expect(same).to_be_visible()
    expect(
        page.locator("#main span.mirror-cell").filter(has_text="frontend-design")
    ).to_be_visible()
    expect(add(page, "frontend-design")).to_have_count(0)
    expect(page.locator("#main")).to_contain_text("Kitden cannot tell which copy loads here")

    key(page, "kits:group:ui-design").click()
    expect(in_kit(page)).to_have_text("2")
    plus = add(page, "design-tokens")
    expect(plus).to_have_attribute("aria-pressed", "false")
    plus.click()
    expect(in_kit(page)).to_have_text("3")
    expect(same).to_be_hidden()


def test_a_pick_keeps_the_other_rows_nodes(page, demo):
    new_kit(page)
    page.locator("#main").evaluate("main => { main.querySelector('h1').dataset.flag = '1'; }")
    other = add(page, "frontend-design")
    other.evaluate("node => { node.dataset.flag = '1'; }")
    # The answer would put the warning in the check's place.
    hold(page, f"**{EXPORT}")
    plus = add(page, "design-tokens")
    press(page, plus)
    expect(plus).to_have_attribute("aria-pressed", "true")
    # The arrow has turned into the check: its shaft is gone.
    shaft = plus.locator("xpath=preceding-sibling::*[1]").locator("path").first
    expect(shaft).to_have_css("opacity", "0")
    expect(page.locator("#main [data-flag]")).to_have_count(2)
    expect(plus).to_be_focused()
    # A redraw of the page puts the same nodes back.
    # The read after the rescan is held, so the draw counted is the one its answer makes.
    held: list = []
    page.route(LIST, lambda route: held.append(route))
    page.locator("#rescan").click()
    for _ in range(150):
        if held:
            break
        page.wait_for_timeout(100)
    assert held, "the rescan read no items"
    page.evaluate(
        """() => {
          window.draws = 0;
          new MutationObserver(() => { window.draws += 1; })
            .observe(document.querySelector("#main"), { childList: true });
        }"""
    )
    page.route(LIST, lambda route: route.continue_())
    for route in held:
        route.continue_()
    page.wait_for_function("() => window.draws > 0", timeout=15_000)
    expect(page.locator("#main [data-flag]")).to_have_count(2)
    expect(plus).to_have_attribute("aria-pressed", "true")


def test_a_row_pressed_while_a_read_ends_goes_in(page, demo):
    """The page draws again with its items' answer after a rescan: that draw waits for the click."""
    new_kit(page)
    held = hold(page, MAP)
    page.locator("#rescan").click()
    wait_held(page, held)
    # The other reads end and draw; the held one is all that is left.
    expect(page.locator("#rescan")).not_to_have_attribute("data-working", "1")
    page.wait_for_timeout(1000)
    page.evaluate(
        """() => {
          window.draws = 0;
          new MutationObserver(() => { window.draws += 1; })
            .observe(document.querySelector("#main"), { childList: true });
        }"""
    )
    plus = add(page, "design-tokens")
    plus.hover()
    page.mouse.down()
    let_go(page, MAP, held)
    page.wait_for_timeout(700)
    # The answer is in, and the page has not drawn under the press.
    assert page.evaluate("window.draws") == 0
    page.mouse.up()
    expect(plus).to_have_attribute("aria-pressed", "true")
    # Then the page draws with the answer.
    page.wait_for_function("() => window.draws > 0", timeout=15_000)
    expect(plus).to_have_attribute("aria-pressed", "true")


def test_the_kit_stays_after_a_visit_to_the_library(page, demo):
    new_kit(page)
    answer = hold(page, f"**{EXPORT}")
    # The page is left while the arrow is still on its way: it comes back as a whole check.
    page.evaluate(
        """() => {
          document.querySelector('#main [aria-label="Add design-tokens to Kit"]').click();
          document.querySelector('.nav [data-view="library"]').click();
        }"""
    )
    expect(page.locator("#main h1")).to_have_text("Library")
    page.get_by_role("link", name="Kits", exact=True).click()
    plus = add(page, "design-tokens")
    expect(plus).to_have_attribute("aria-pressed", "true")
    expect(in_kit(page)).to_have_text("1")
    shaft = plus.locator("xpath=preceding-sibling::*[1]").locator("path").first
    expect(shaft).to_have_css("opacity", "0")
    # The answer leaves this skill out.
    wait_held(page, answer)
    let_go(page, f"**{EXPORT}", answer)
    expect_mark(page, "design-tokens", "warning")


def test_leaving_kits_and_a_reload_keep_nothing(page, demo):
    """The Kit lives in the page's memory only: not in the address, the history or storage."""

    def kept() -> dict[str, str]:
        return page.evaluate(
            """() => {
              const all = { history: JSON.stringify(history.state), address: location.href };
              all.cookies = document.cookie;
              for (const key of Object.keys(localStorage)) all[`local ${key}`] = localStorage[key];
              const tab = sessionStorage;
              for (const key of Object.keys(tab)) all[`tab ${key}`] = tab[key];
              return all;
            }"""
        )

    posts: list[str] = []
    page.on("request", lambda r: r.method != "GET" and posts.append(r.url))
    new_kit(page)
    before = kept()
    # With files on, the Kit's text holds its name and a skill's own text.
    name = "zqxname4417"
    key(page, "kits:name").fill(name)
    page.get_by_role("switch", name="Include files").click()
    with page.expect_response(lambda r: r.url.endswith(EXPORT)) as made:
        add(page, "brandkit").click()
    expect(download(page)).to_be_enabled()
    [picked] = made.value.request.post_data_json["items"]
    text = made.value.json()["kit"]
    assert name in text and "brandkit" in text
    built = kept()
    page.get_by_role("link", name="Library", exact=True).click()
    expect(page.locator("#main h1")).to_have_text("Library")
    for now in (built, kept()):
        new = json.dumps([[k, v] for k, v in now.items() if before.get(k) != v])
        for held in (picked, name, "brandkit", "kitden-kit", json.dumps(text)[1:-1]):
            assert held not in new, held
    # Only the question to Kitden on this computer: what of these can go in a file.
    assert posts and all(url.endswith(EXPORT) for url in posts)
    page.reload()
    open_kits(page)
    expect(key(page, "kits:resume")).to_have_count(0)
    key(page, "kits:new").click()
    expect(in_kit(page)).to_have_text("0")
    expect(cells(page, True)).to_have_count(0)


def test_the_pill_keeps_the_client_in_force_while_a_project_is_read(page, demo):
    open_kits(page)
    held: list = []
    page.route("**/api/projects", lambda route: held.append(route))
    pick_project(page, "website")
    expect(page.locator("#main")).to_have_class(re.compile(r"\bpending\b"))
    codex = page.locator("#main").get_by_role("group", name="Client").get_by_role("button")
    press(page, codex.nth(1))
    page.wait_for_timeout(300)
    expect(page.locator("#main")).to_have_class(re.compile(r"\bpending\b"))
    expect(codex.nth(0)).to_have_attribute("aria-pressed", "true")
    expect(codex.nth(1)).to_have_attribute("aria-pressed", "false")
    page.route("**/api/projects", lambda route: route.continue_())
    for route in held:
        route.continue_()


# The Kit's file ---------------------------------------------------------------------------------


@pytest.fixture
def sender(tmp_path, monkeypatch):
    """Sandbox A of test_kits.py: review is a proven public skill, lint a hand copy of a public
    one, PRIVATE_SKILL a private one, team-tools a public plugin."""
    with sandbox_page(make_sandbox_a, tmp_path / "a", monkeypatch) as served:
        yield served


@pytest.fixture
def tab(browser, sender):
    with kits_tab(browser, sender) as page:
        yield page


def download(page):
    return key(page, "kits:download")


def words(page, name: str):
    """What stands under the Kit's cell of the item called `name`."""
    return page.locator("#main .kit-mirror > button", has_text=name).locator(
        "xpath=following-sibling::*[1]//*[contains(@class, 'kit-row-words')]"
    )


def copy_button(page, name: str):
    """Choose a public copy… on the row of the item called `name`."""
    return page.locator("#main").get_by_role(
        "button", name=f"Choose a public copy… for {name}", exact=True
    )


def expect_mark(page, name: str, state: str) -> None:
    """What stands between the row's cells: a "check", a "warning", or the plain "arrow"."""
    node = add(page, name).locator("xpath=preceding-sibling::*[1]")
    looks = {
        "check": r"mirror-arrow checked",
        "warning": r"kit-sign warn",
        "arrow": r"mirror-arrow",
    }
    expect(node).to_have_class(re.compile(rf"^{looks[state]}$"))


def open_site(page, project: str = "website") -> None:
    """The Kits page on sandbox A's `project`, its rows of now in and the first read over."""
    page.evaluate(f"location.hash = '#kits?project={project_id(page, project)}'")
    expect(page.locator("#scanned")).not_to_contain_text("…")
    expect(page.locator("#main .kit-card:not([aria-disabled])")).not_to_have_count(0)


def build(page, *names: str) -> None:
    """A New Kit on website with these items, its answer in."""
    open_site(page)
    key(page, "kits:new").click()
    with page.expect_response(lambda r: r.url.endswith(EXPORT)):
        for name in names:
            add(page, name).click()
    expect(room(page)).not_to_have_text("")


def copy_id(page, name: str) -> str:
    """The id of the copy of the skill `name` that Claude Code loads in website, from the map."""
    url = f"/api/library-map?project={project_id(page, 'website')}"
    found = page.evaluate("url => fetch(url).then(r => r.json())", url)
    [entry] = [i for g in found["groups"] for i in g["items"] if i["name"] == name]
    return entry["kit"]["claude_code"]["id"]


def hold(page, url: str) -> list:
    """Hold every request to `url` from now on; let_go sends them on."""
    held: list = []
    page.route(url, lambda route: held.append(route))
    return held


def let_go(page, url: str, held: list) -> None:
    page.route(url, lambda route: route.continue_())
    for route in held:
        route.continue_()


def wait_held(page, held: list) -> None:
    for _ in range(150):
        if held:
            return
        page.wait_for_timeout(100)
    raise AssertionError("no request came")


def saved(page, path):
    """Download pressed: the file's name and its bytes."""
    with page.expect_download() as saving:
        download(page).click()
    saving.value.save_as(path)
    return saving.value.suggested_filename, path.read_bytes()


def panel(page):
    return page.locator("#drawer.open")


def details(page, name: str):
    """The Details of the picked item called `name`, opened from its words. After a rescan the page
    reads the setup several times; a press that lands in such a read is lost, so it is pressed again
    (10 times at most)."""
    shown = panel(page)
    for _ in range(10):
        words(page, name).click()
        try:
            expect(shown.get_by_role("heading", name=name, exact=True)).to_be_visible(timeout=1000)
        except AssertionError:
            continue
        return shown
    pytest.fail(f"The Details of {name} did not open")


def find_copy(page, shown, name: str) -> None:
    """Choose a public copy… in the open Details, and the result called `name` picked."""
    shown.get_by_role("button", name="Choose a public copy…").click()
    expect(shown.get_by_role("heading", name="Choose a public copy")).to_be_visible()
    shown.get_by_role("button", name=PUBLIC, exact=True).click()
    shown.get_by_role("button", name="Search", exact=True).click()
    shown.locator(".discovery-results .res", has_text=name).first.click()
    expect(shown.get_by_role("button", name=f"Use for {name}")).to_be_visible()


def choose_copy(page, name: str) -> None:
    """The public copy of the picked `name` chosen in its Details; they stay open."""
    shown = details(page, name)
    find_copy(page, shown, name)
    with page.expect_response(lambda r: r.url.endswith(EXPORT)):
        shown.get_by_role("button", name=f"Use for {name}").click()
    expect(shown.get_by_role("heading", name=name, exact=True)).to_be_visible()


def reference(text: str, name: str) -> str:
    """The text of the item called `name` in a Kit file."""
    [found] = [row for row in re.findall(r"\{[^{}]*\}", text) if f'"name": "{name}"' in row]
    return found


def test_a_card_and_download_make_a_kit_file(tab, sender, tmp_path):
    def changes() -> list:
        return tab.request.get(f"{origin(sender)}/api/changes").json()

    files, recorded = client_files(sender.home), changes()
    open_site(tab)
    with tab.expect_response(lambda r: r.url.endswith(EXPORT)) as made:
        key(tab, "kits:card:other").click()
    expect(download(tab)).to_be_enabled()
    name, text = saved(tab, tmp_path / "kit.json")
    assert name == "kitden-kit-other.json"
    assert text == made.value.json()["kit"].encode()
    # The kind of work stays on the page: the file names no task.
    assert b'"task' not in text
    assert not [kind for kind in (*TASK_WORDS, "other") if f'"{kind}"'.encode() in text]
    # A Kit changes nothing here: no client's file, no change, nothing in preview.
    assert client_files(sender.home) == files
    assert changes() == recorded
    expect(tab.locator("#dock")).not_to_contain_text("in preview")


def test_a_private_skill_is_left_out_with_its_reason(tab, tmp_path):
    open_site(tab)
    key(tab, "kits:new").click()
    below = add(tab, "site-style")
    top = below.evaluate("n => n.offsetTop")
    for name in ("review", PRIVATE_SKILL):
        add(tab, name).click()
    expect(words(tab, PRIVATE_SKILL)).to_have_text("Left out · Source unknown")
    expect(room(tab)).to_have_text("1 of 2 included")
    # The words have a place of their own: no row moved.
    assert below.evaluate("n => n.offsetTop") == top
    _, text = saved(tab, tmp_path / "kit.json")
    assert [i["name"] for i in json.loads(text)["items"]] == ["review"]
    assert PRIVATE_SKILL.encode() not in text
    # With nothing to share the page says so, and the row still says why.
    with tab.expect_response(lambda r: r.url.endswith(EXPORT) and r.status == 422):
        add(tab, "review").click()
    expect(tab.locator("#main .kit-foot-asks")).to_contain_text(
        "None of these items can be shared."
    )
    expect(words(tab, PRIVATE_SKILL)).to_have_text("Left out · Source unknown")
    expect(download(tab)).to_be_disabled()


def test_include_files_marks_what_goes_as_files_before_download(tab, tmp_path):
    build(tab, "review", PRIVATE_SKILL)
    expect(download(tab)).to_be_enabled()
    held = hold(tab, f"**{EXPORT}")
    switch = tab.get_by_role("switch", name="Include files")
    expect(switch).to_have_attribute("aria-checked", "false")
    switch.click()
    expect(switch).to_have_attribute("aria-checked", "true")
    expect(download(tab)).to_be_disabled()
    wait_held(tab, held)
    expect(download(tab)).to_be_disabled()
    expect(words(tab, PRIVATE_SKILL)).to_have_text("")
    let_go(tab, f"**{EXPORT}", held)
    expect(words(tab, PRIVATE_SKILL)).to_have_text("Files included · 1 file")
    expect(words(tab, PRIVATE_SKILL)).to_have_accessible_name(
        f"{PRIVATE_SKILL}: Files included · 1 file"
    )
    expect(room(tab)).to_have_text("2 of 2 included · 1 as files")
    expect(download(tab)).to_be_enabled()
    _, text = saved(tab, tmp_path / "kit.json")
    assert [s["name"] for s in json.loads(text)["skills"]] == [PRIVATE_SKILL]
    # A new Kit starts with the switch off.
    key(tab, "kits:back").click()
    key(tab, "kits:new").click()
    tab.get_by_role("button", name="Clear and switch").click()
    expect(switch).to_have_attribute("aria-checked", "false")


def test_share_a_public_skill_and_plugin_and_leave_a_private_skill_out(tab, tmp_path):
    sent = exports(tab)
    build(tab, "review", "team-tools", PRIVATE_SKILL)
    expect(room(tab)).to_have_text("1 of 3 included")
    # The request holds the place, the items' ids and the name, here none; nothing else.
    body = sent[-1].post_data_json
    assert set(body) == {"project", "client", "items", "name"} and body["name"] == ""
    assert len(body["items"]) == 3
    assert all(re.fullmatch("[0-9a-f]{16}", i) for i in body["items"])
    # The plugin's public copy, chosen from the catalog.
    shown = details(tab, "team-tools")
    find_copy(tab, shown, "team-tools")
    with tab.expect_response(lambda r: r.url.endswith(EXPORT)) as made:
        shown.get_by_role("button", name="Use for team-tools").click()
    body = sent[-1].post_data_json
    assert set(body) == {"project", "client", "items", "chosen", "name"}
    expect(room(tab)).to_have_text("2 of 3 included")
    expect(words(tab, PRIVATE_SKILL)).to_have_text("Left out · Source unknown")
    # Saved by the browser: the route's text, byte for byte. A Kit with no name names no file.
    name, text = saved(tab, tmp_path / "kit.json")
    assert name == "kitden-kit.json"
    assert text == made.value.json()["kit"].encode()
    assert [i["name"] for i in json.loads(text)["items"]] == ["review", "team-tools"]
    assert PRIVATE_SKILL.encode() not in text and MARK.encode() not in text

    # The client may show the plugin by a name of its own: Details still find its fields.
    def renamed(route):
        found = route.fetch().json()
        for item in (item for group in found["groups"] for item in group["items"]):
            if item.get("plugin") == "team-tools@demo-market":
                item["name"] = "Team Studio"
        route.fulfill(json=found)

    tab.route(MAP, renamed)
    tab.locator("#rescan").click()
    expect(words(tab, "Team Studio")).not_to_have_text("")
    shown = details(tab, "Team Studio")
    shown.get_by_text("Technical details").click()
    fields = shown.locator(".tech-row")
    expect(fields).to_have_count(2)
    expect(fields.first).to_contain_text(PUBLIC)


def test_include_files_packs_an_own_skill_and_leaves_a_secret_out(browser, mixed, tmp_path):
    with kits_tab(browser, mixed) as page:
        sent = exports(page)
        build(page, "review", "lint", PRIVATE_SKILL, "tok")
        with page.expect_response(lambda r: r.url.endswith(EXPORT)) as made:
            page.get_by_role("switch", name="Include files").click()
        # The request: the place, the ids, the switch and the name; nothing else.
        body = sent[-1].post_data_json
        assert set(body) == {"project", "client", "items", "with_files", "name"}
        assert body["with_files"] is True and body["name"] == ""
        assert all(re.fullmatch("[0-9a-f]{16}", i) for i in body["items"])
        expect(room(page)).to_have_text("3 of 4 included · 2 as files")
        for name in ("lint", PRIVATE_SKILL):
            expect(words(page, name)).to_have_text("Files included · 1 file")
        expect(words(page, "tok")).to_have_text("Left out · May hold a secret")
        name, text = saved(page, tmp_path / "kit.json")
        assert name == "kitden-kit.json"
        assert text == made.value.json()["kit"].encode()
        assert TOKEN_NOTE.strip().encode() not in text
        assert "name" not in json.loads(text)


def test_a_copy_not_on_this_computer_goes_as_files_and_says_so(tab):
    build(tab, "lint")
    choose_copy(tab, "lint")
    expect(words(tab, "lint")).to_have_text(
        "Left out · This public copy is not on this computer yet"
    )
    tab.get_by_role("switch", name="Include files").click()
    expect(words(tab, "lint")).to_have_text("Files included · 1 file")
    expect(download(tab)).to_be_enabled()


def test_no_request_leaves_this_computer_before_the_github_button(tab, sender):
    sent = exports(tab)
    build(tab, "lint")
    get = key(tab, "kits:github")
    expect(get).to_be_hidden()
    choose_copy(tab, "lint")
    asked = len(sender.urls)
    expect(get).to_be_visible()
    expect(download(tab)).to_be_disabled()
    expect(
        tab.get_by_text("Kitden will contact GitHub to download the public copy.")
    ).to_be_visible()
    add(tab, "review").click()
    expect(room(tab)).to_have_text("1 of 2 included")
    expect(get).to_be_enabled()
    # The sandbox's guard fails a real connection; its catalog lists each address it answers.
    assert len(sender.urls) == asked
    assert not any("download" in r.post_data_json for r in sent)
    get.focus()
    tab.keyboard.press("Enter")
    expect(room(tab)).to_have_text("2 of 2 included")
    expect(words(tab, "lint")).to_have_text("Matches this public copy")
    assert [r.post_data_json.get("download") for r in sent][-1] is True
    expect(get).to_be_hidden()
    expect(download(tab)).to_be_focused()


def test_a_second_press_while_asking_sends_nothing_and_a_late_answer_leaves_no_rows(tab):
    build(tab, "lint")
    choose_copy(tab, "lint")
    sent = exports(tab)
    held: list = []
    tab.route(f"**{EXPORT}", held_first(held))
    get = key(tab, "kits:github")
    get.click()
    wait_held(tab, held)
    # While it is out neither the GitHub button nor the Details' button asks again.
    expect(get).to_have_attribute("aria-disabled", "true")
    expect(panel(tab).get_by_role("button", name="Choose a public copy…")).to_have_count(0)
    get.evaluate("node => node.click()")
    tab.wait_for_timeout(500)
    assert [r.post_data_json.get("download") for r in sent] == [True]
    # A rescan while it is out: the answer comes late, and shows nothing.
    scan = hold(tab, "**/api/rescan")
    tab.locator("#rescan").click()
    wait_held(tab, scan)
    with tab.expect_response(lambda r: r.url.endswith(EXPORT)):
        held[0].continue_()
    tab.wait_for_timeout(300)
    expect(room(tab)).to_have_text("")
    expect(words(tab, "lint")).to_have_text("")
    expect(download(tab)).to_be_disabled()
    let_go(tab, "**/api/rescan", scan)
    expect(words(tab, "lint")).to_have_text("Matches this public copy")
    expect(download(tab)).to_be_enabled()
    # Kitden asks again by itself, never with the yes.
    assert [bool(r.post_data_json.get("download")) for r in sent] == [True, False]


def test_a_file_text_can_be_read_in_details_before_download(tab, sender, tmp_path):
    file = sender.home / ".claude/skills" / PRIVATE_SKILL / "SKILL.md"
    # Spaces that a page could fold: an indent, two in a row, an empty line, a tab.
    file.write_text(f"{file.read_text()}\n  - Two  spaces.\n\n\tThen a tab.\n")
    build(tab, "review", PRIVATE_SKILL)
    tab.get_by_role("switch", name="Include files").click()
    row = words(tab, PRIVATE_SKILL)
    expect(row).to_have_text("Files included · 1 file")
    below = add(tab, "site-style")
    top = below.evaluate("n => n.offsetTop")
    text = file.read_text()
    shown = details(tab, PRIVATE_SKILL)
    expect(shown.locator(".kicker")).to_have_text("Kits")
    expect(shown).to_contain_text("Files included · 1 file")
    expect(shown).to_contain_text(f"SKILL.md · {len(text.encode())} B")
    expect(shown.locator("pre")).to_have_count(1)
    shown_text = shown.locator("pre").text_content()  # as it is: to_have_text folds spaces
    assert shown_text == text
    assert below.evaluate("n => n.offsetTop") == top
    # The words are said with the row's toggle, and a close gives them the focus back.
    expect(add(tab, PRIVATE_SKILL)).to_have_accessible_description("Files included · 1 file")
    shown.get_by_role("button", name="Close").click()
    expect(row).to_be_focused()
    expect(tab.locator("#drawer.open")).to_have_count(0)
    # A public one: its fields in the file, under Technical details; Escape gives the focus back.
    words(tab, "review").focus()
    tab.keyboard.press("Enter")
    shown.get_by_text("Technical details").click()
    for field in (PUBLIC, COMMIT, "skills/review"):
        expect(shown.locator(".tech")).to_contain_text(field)
    expect(shown.locator(".tech-row")).to_have_count(2)  # and the file's name
    tab.keyboard.press("Escape")
    expect(words(tab, "review")).to_be_focused()
    # The text read is the text saved.
    _, saved_text = saved(tab, tmp_path / "kit.json")
    [skill] = json.loads(saved_text)["skills"]
    assert [f["text"] for f in skill["files"]] == [shown_text]


def test_details_name_the_file_before_download(tab, tmp_path):
    build(tab, "review", PRIVATE_SKILL)
    shown = details(tab, PRIVATE_SKILL)
    expect(shown).to_contain_text("Left out")
    expect(shown.locator(".tech")).to_have_count(0)

    def named(name: str) -> str:
        """What the open Technical details of `name` call the file, its last field."""
        shown = details(tab, name)
        shown.get_by_text("Technical details").click()
        expect(shown.locator(".tech-row .name").last).to_have_text("File name")
        return shown.locator(".tech-row .mono").last.text_content()

    # Without files a new name asks nothing: the fields stay open and only the file's name changes.
    assert named("review") == "kitden-kit.json"
    title = key(tab, "kits:name")
    title.fill("Team Kit")
    title.press("Tab")
    file = shown.locator(".tech-row .mono").last
    expect(file).to_have_text("kitden-kit-team-kit.json")
    expect(file).to_be_visible()
    title.fill("x" * 61)
    title.press("Tab")
    expect(file).to_have_text("kitden-kit.json")
    assert saved(tab, tmp_path / "a.json")[0] == "kitden-kit.json"

    title.fill("Second")
    title.press("Tab")
    tab.get_by_role("switch", name="Include files").click()
    expect(room(tab)).to_have_text("2 of 2 included · 1 as files")
    assert named(PRIVATE_SKILL) == named("review") == "kitden-kit-second.json"
    # A Kit of files only.
    add(tab, "review").click()
    expect(room(tab)).to_have_text("1 of 1 included · 1 as files")
    title.fill("Third")
    title.press("Tab")
    expect(download(tab)).to_be_disabled()
    expect(download(tab)).to_be_enabled()
    assert named(PRIVATE_SKILL) == "kitden-kit-third.json"
    assert saved(tab, tmp_path / "b.json")[0] == "kitden-kit-third.json"


def test_open_details_follow_the_new_answer(tab):
    build(tab, "review", PRIVATE_SKILL)
    switch = tab.get_by_role("switch", name="Include files")
    switch.click()
    expect(words(tab, PRIVATE_SKILL)).to_have_text("Files included · 1 file")
    shown = details(tab, PRIVATE_SKILL)
    text = shown.locator("pre")
    wait = shown.get_by_role("progressbar", name="Making the Kit")
    expect(text).to_have_count(1)
    expect(wait).to_be_hidden()
    held = hold(tab, f"**{EXPORT}")
    switch.click()
    expect(text).to_have_count(0)
    expect(wait).to_be_visible()
    expect(download(tab)).to_be_disabled()
    wait_held(tab, held)
    let_go(tab, f"**{EXPORT}", held)
    expect(download(tab)).to_be_enabled()
    expect(wait).to_be_hidden()
    expect(text).to_have_count(0)
    expect(shown).to_contain_text("Left out · Source unknown")
    expect(shown).to_contain_text("Kitden hasn't matched this item to a public source.")
    expect(shown).to_contain_text("Include files can add eligible skills as text.")
    # A read of the setup: a wait until the answer after it.
    switch.click()
    expect(text).to_have_count(1)
    scan = hold(tab, "**/api/rescan")
    tab.locator("#rescan").click()
    wait_held(tab, scan)
    expect(wait).to_be_visible()
    expect(text).to_have_count(0)
    let_go(tab, "**/api/rescan", scan)
    expect(text).to_have_count(1)
    expect(download(tab)).to_be_enabled()
    # The item leaves the Kit: its Details close, and the focus stays on its toggle. By keys: a
    # click focuses no button in Safari.
    add(tab, PRIVATE_SKILL).focus()
    tab.keyboard.press("Enter")
    expect(tab.locator("#drawer.open")).to_have_count(0)
    expect(add(tab, PRIVATE_SKILL)).to_be_focused()


def test_choosing_a_public_copy_sends_the_name_only_on_search(tab, sender):
    searches: list = []
    tab.on("request", lambda r: "/api/discovery/search" in r.url and searches.append(r))
    build(tab, "review", PRIVATE_SKILL)
    sent = exports(tab)
    # From the row at once: the catalog with the name in, and Back to the row's button.
    direct = copy_button(tab, PRIVATE_SKILL)
    for close in ("Back", "Close"):
        direct.click()
        shown = panel(tab)
        expect(shown.get_by_role("heading", name="Choose a public copy")).to_be_visible()
        expect(shown.get_by_role("searchbox", name="Search catalogs")).to_have_value(PRIVATE_SKILL)
        tab.wait_for_timeout(300)
        shown.get_by_role("button", name=close, exact=True).click()
        expect(shown).to_have_count(0)
        expect(direct).to_be_focused()
    assert searches == [] and sent == []
    # It closes when its item leaves the Kit.
    direct.click()
    expect(shown.get_by_role("heading", name="Choose a public copy")).to_be_visible()
    for _ in range(2):
        with tab.expect_response(lambda r: r.url.endswith(EXPORT)):
            add(tab, PRIVATE_SKILL).click()
        expect(shown).to_have_count(0)
    sent.clear()
    shown = details(tab, PRIVATE_SKILL)
    choice = shown.get_by_role("button", name="Choose a public copy…")
    choice.click()
    expect(shown.get_by_role("heading", name="Choose a public copy")).to_be_visible()
    expect(shown.get_by_role("searchbox", name="Search catalogs")).to_have_value(PRIVATE_SKILL)
    expect(shown.get_by_role("button", name="Sources")).to_have_count(0)
    # A source or a filter sends nothing; only Search does.
    shown.get_by_role("button", name=PUBLIC, exact=True).click()
    shown.get_by_role("button", name="All", exact=True).click()
    tab.wait_for_timeout(500)
    assert searches == []
    assert not any(PRIVATE_SKILL in url for url in sender.urls)
    with tab.expect_response(lambda r: "/api/discovery/search" in r.url):
        shown.get_by_role("button", name="Search", exact=True).click()
    assert [r.post_data_json["query"] for r in searches] == [PRIVATE_SKILL]
    # Back: the Details again, with the focus on their button; the Kit is as it was.
    shown.get_by_role("button", name="Back", exact=True).click()
    expect(shown.get_by_role("heading", name=PRIVATE_SKILL, exact=True)).to_be_visible()
    expect(choice).to_be_focused()
    expect(download(tab)).to_be_enabled()
    assert sent == []
    # The item leaves the Kit while the catalog shows: the catalog closes too.
    choice.click()
    expect(shown.get_by_role("heading", name="Choose a public copy")).to_be_visible()
    # The next request asks for the other pick alone.
    with tab.expect_request(lambda r: r.url.endswith(EXPORT)) as asked:
        add(tab, PRIVATE_SKILL).click()
    expect(tab.locator("#drawer.open")).to_have_count(0)
    body = asked.value.post_data_json
    assert body["items"] == [copy_id(tab, "review")]
    assert "chosen" not in body
    expect(room(tab)).to_have_text("1 of 1 included")


def find_from_row(page, name: str):
    """Choose a public copy… on the row, and the result called `name` picked: its Use button."""
    copy_button(page, name).click()
    shown = panel(page)
    shown.get_by_role("button", name=PUBLIC, exact=True).click()
    shown.get_by_role("button", name="Search", exact=True).click()
    shown.locator(".discovery-results .res", has_text=name).first.click()
    return shown.get_by_role("button", name=f"Use for {name}")


def test_a_copy_chosen_from_the_row_leaves_the_focus_on_it(tab):
    build(tab, "lint")
    use = find_from_row(tab, "lint")
    with tab.expect_request(lambda r: r.url.endswith(EXPORT)) as asked:
        use.click()
    body = asked.value.post_data_json
    assert list(body["chosen"]) == body["items"]
    expect(tab.locator("#drawer.open")).to_have_count(0)
    # Another reason now: the button went, and its way out is in Details.
    expect(words(tab, "lint")).to_have_text(
        "Left out · This public copy is not on this computer yet"
    )
    expect(copy_button(tab, "lint")).to_have_count(0)
    expect(add(tab, "lint")).to_be_focused()
    expect(add(tab, "lint")).to_have_attribute("aria-pressed", "true")
    expect_mark(tab, "lint", "warning")


def test_a_copy_chosen_after_a_rescan_gave_the_row_another_one_is_not_taken(tab, sender):
    files = {"SKILL.md": "---\nname: lint\ndescription: Two copies.\n---\n"}
    write_skill(sender.home / "work/website/.claude/skills/lint", files)
    home_copy = sender.home / ".claude/skills/lint"
    kept = sender.home / "kept"
    home_copy.rename(kept)
    open_site(tab)
    tab.locator("#rescan").click()
    build(tab, "lint")
    use = find_from_row(tab, "lint")
    kept.rename(home_copy)
    with tab.expect_response(lambda r: r.url.endswith(EXPORT)):
        rescan_in_place(tab)
    hidden = "Left out · Another copy with this name loads instead"
    expect(words(tab, "lint")).to_have_text(hidden)
    sent = exports(tab)
    use.click()
    expect(tab.locator("#drawer.open")).to_have_count(0)
    expect(add(tab, "lint")).to_be_focused()
    tab.wait_for_timeout(600)
    assert not any("chosen" in r.post_data_json for r in sent)
    expect(words(tab, "lint")).to_have_text(hidden)


def test_a_rescan_moves_the_focus_from_the_rows_button_to_its_cell(tab):
    build(tab, "review", PRIVATE_SKILL)
    direct = copy_button(tab, PRIVATE_SKILL)
    direct.focus()
    below = add(tab, "site-style")
    top = below.evaluate("n => n.offsetTop")
    scan = hold(tab, "**/api/rescan")
    rescan_in_place(tab)
    wait_held(tab, scan)
    expect(direct).to_have_count(0)
    expect(add(tab, PRIVATE_SKILL)).to_be_focused()
    assert below.evaluate("n => n.offsetTop") == top
    let_go(tab, "**/api/rescan", scan)
    expect(direct).to_be_visible()
    expect(add(tab, PRIVATE_SKILL)).to_be_focused()
    assert below.evaluate("n => n.offsetTop") == top


def test_back_during_a_rescan_gives_the_focus_to_the_rows_cell(tab):
    build(tab, PRIVATE_SKILL)
    copy_button(tab, PRIVATE_SKILL).click()
    back = panel(tab).get_by_role("button", name="Back", exact=True)
    expect(back).to_be_visible()
    scan = hold(tab, "**/api/rescan")
    rescan_in_place(tab)
    wait_held(tab, scan)
    expect(copy_button(tab, PRIVATE_SKILL)).to_have_count(0)
    press(tab, back)
    expect(tab.locator("#drawer.open")).to_have_count(0)
    expect(add(tab, PRIVATE_SKILL)).to_be_focused()
    let_go(tab, "**/api/rescan", scan)


@pytest.mark.parametrize("control", ["kits:all", "kits:group:other"])
def test_a_press_that_closes_the_rows_catalog_keeps_its_own_focus(tab, control):
    """A second Enter would put the item back if the focus went to its row."""
    open_site(tab)
    key(tab, "kits:new").click()
    pressed = key(tab, control)
    pressed.click()
    copy_button(tab, PRIVATE_SKILL).click()
    # Its search box takes the focus once the catalogs are read.
    expect(panel(tab).get_by_role("searchbox", name="Search catalogs")).to_be_focused()
    press(tab, pressed)
    expect(tab.locator("#drawer.open")).to_have_count(0)
    expect(add(tab, PRIVATE_SKILL)).to_have_attribute("aria-pressed", "false")
    expect(pressed).to_be_focused()


def test_a_press_beside_the_catalog_gives_the_focus_to_the_rows_cell(tab):
    """In a window too narrow for both, a press on the shade leaves the focus nowhere; the row's
    button is away, as a rescan is out."""
    tab.set_viewport_size({"width": 900, "height": 800})
    build(tab, PRIVATE_SKILL)
    copy_button(tab, PRIVATE_SKILL).click()
    # Its search box takes the focus once the catalogs are read.
    expect(panel(tab).get_by_role("searchbox", name="Search catalogs")).to_be_focused()
    scan = hold(tab, "**/api/rescan")
    rescan_in_place(tab)
    wait_held(tab, scan)
    expect(copy_button(tab, PRIVATE_SKILL)).to_have_count(0)
    box = panel(tab).bounding_box()
    tab.mouse.move(box["x"] / 2, 400)
    tab.mouse.down()
    expect(tab.locator("body")).to_be_focused()
    tab.mouse.up()
    expect(tab.locator("#drawer.open")).to_have_count(0)
    expect(add(tab, PRIVATE_SKILL)).to_be_focused()
    let_go(tab, "**/api/rescan", scan)


def test_a_file_refused_as_a_whole_has_no_check(tab):
    """What the server says when the items kept from a shared Kit are too large by themselves: it
    looks at no pick."""
    build(tab, "review", PRIVATE_SKILL)
    expect_mark(tab, "review", "check")
    expect_mark(tab, PRIVATE_SKILL, "warning")
    refused = {"detail": FILES_TOO_LARGE, "kept": [], "excluded": []}
    tab.route(f"**{EXPORT}", lambda route: route.fulfill(status=422, json=refused))
    add(tab, "lint").click()
    expect(tab.locator("#main .kit-foot-asks")).to_contain_text(FILES_TOO_LARGE)
    for name in ("review", "lint", PRIVATE_SKILL):
        expect_mark(tab, name, "arrow")
    expect(room(tab)).to_have_text("")


def test_details_name_include_files_only_while_it_is_off(tab):
    build(tab, "review", PRIVATE_SKILL)
    fact = "Include files can add eligible skills as text."
    shown = details(tab, PRIVATE_SKILL)
    expect(shown).to_contain_text(fact)
    # With the switch on, an answer that still leaves the skill out for its source.
    with tab.expect_response(lambda r: r.url.endswith(EXPORT)) as made:
        add(tab, "lint").click()
    answer = made.value.json()
    tab.route(f"**{EXPORT}", lambda route: route.fulfill(json={**answer, "packed": []}))
    switch = tab.get_by_role("switch", name="Include files")
    switch.click()
    expect(switch).to_have_attribute("aria-checked", "true")
    expect(shown).to_contain_text("Left out · Source unknown")
    expect(shown).to_contain_text("Kitden hasn't matched this item to a public source.")
    expect(shown).not_to_contain_text(fact)
    switch.click()
    expect(shown).to_contain_text(fact)


def test_another_pick_does_not_restart_the_arrow_of_a_fresh_one(tab):
    """The frames run by hand, at times counted from the press: nothing here waits."""
    open_site(tab)
    key(tab, "kits:new").click()
    hold(tab, f"**{EXPORT}")
    seen = add(tab, "review").evaluate(
        """(cell) => {
          const other = document.querySelector('#main [aria-label="Add lint to Kit"]');
          const mark = cell.previousElementSibling;
          const real = [window.requestAnimationFrame, window.cancelAnimationFrame];
          let frames = [];
          let cancelled = 0;
          window.requestAnimationFrame = (step) => frames.push(step);
          window.cancelAnimationFrame = () => { cancelled += 1; };
          const run = (time) => {
            const steps = frames;
            frames = [];
            for (const step of steps) step(time);
            return Number(mark.firstElementChild.style.opacity);
          };
          cell.click();
          const pressed = performance.now();
          const first = run(pressed + 30);
          other.click();
          const second = run(pressed + 60);
          const last = run(pressed + 2000);
          [window.requestAnimationFrame, window.cancelAnimationFrame] = real;
          return { first, second, last, cancelled, same: cell.previousElementSibling === mark };
        }"""
    )
    # The shaft fades on its way to the check: not at its end at once, and on from where it was.
    assert 1 > seen["first"] > seen["second"] > seen["last"] == 0
    assert seen["cancelled"] == 0 and seen["same"]
    expect_mark(tab, "review", "check")


def test_the_mark_between_the_cells_follows_the_answer(tab):
    """The pick stays; only what the answer says of it changes."""
    open_site(tab)
    key(tab, "kits:new").click()
    held = hold(tab, f"**{EXPORT}")
    expect_mark(tab, PRIVATE_SKILL, "arrow")
    for name in ("review", PRIVATE_SKILL):
        add(tab, name).click()
        # A fresh pick has its check at once.
        expect_mark(tab, name, "check")
    wait_held(tab, held)
    let_go(tab, f"**{EXPORT}", held)
    expect_mark(tab, PRIVATE_SKILL, "warning")
    expect_mark(tab, "review", "check")
    switch = tab.get_by_role("switch", name="Include files")
    for after, says in (
        ("check", "Files included · 1 file"),
        ("warning", "Left out · Source unknown"),
    ):
        held = hold(tab, f"**{EXPORT}")
        switch.click()
        # One that was left out is no check while it is asked again; one in the file still is.
        expect_mark(tab, PRIVATE_SKILL, "arrow" if after == "check" else "check")
        wait_held(tab, held)
        expect(room(tab)).to_have_text("")
        let_go(tab, f"**{EXPORT}", held)
        expect(words(tab, PRIVATE_SKILL)).to_have_text(says)
        expect_mark(tab, PRIVATE_SKILL, after)
    expect(add(tab, PRIVATE_SKILL)).to_have_attribute("aria-pressed", "true")
    expect(in_kit(tab)).to_have_text("2")


def test_a_failed_answer_marks_nothing_as_in_the_file(browser, sender):
    with kits_tab(browser, sender, refusals=(500,)) as page:
        build(page, "review", PRIVATE_SKILL)
        expect_mark(page, "review", "check")
        page.route(f"**{EXPORT}", lambda route: route.fulfill(status=500, json={"detail": "No."}))
        page.get_by_role("switch", name="Include files").click()
        expect(page.locator("#main .kit-foot-asks")).to_contain_text("No.")
        for name in ("review", PRIVATE_SKILL):
            expect_mark(page, name, "arrow")
        expect(room(page)).to_have_text("")
        expect(copy_button(page, PRIVATE_SKILL)).to_have_count(0)


def test_a_late_catalog_leaves_the_focus_where_the_person_put_it(tab, sender):
    searches: list = []
    tab.on("request", lambda r: "/api/discovery/search" in r.url and searches.append(r))
    build(tab, "review", PRIVATE_SKILL)
    shown = details(tab, PRIVATE_SKILL)
    box = shown.get_by_role("searchbox", name="Search catalogs")
    sources = "**/api/discovery/sources"

    def open_held() -> list:
        held = hold(tab, sources)
        shown.get_by_role("button", name="Choose a public copy…").click()
        wait_held(tab, held)
        return held

    def enter_sends_nothing() -> None:
        tab.keyboard.press("Enter")
        tab.wait_for_timeout(500)
        assert searches == []
        assert not any(PRIVATE_SKILL in url for url in sender.urls)

    # The person goes on to the page while the catalogs load: the focus stays there.
    held = open_held()
    title = key(tab, "kits:name")
    title.focus()
    let_go(tab, sources, held)
    expect(box).to_have_value(PRIVATE_SKILL)
    expect(title).to_be_focused()
    enter_sends_nothing()
    expect(box).to_be_visible()
    # The same on a button of the panel itself: Enter presses that button, here Close.
    shown.get_by_role("button", name="Back", exact=True).click()
    held = open_held()
    close = shown.get_by_role("button", name="Close")
    close.focus()
    let_go(tab, sources, held)
    expect(box).to_have_value(PRIVATE_SKILL)
    expect(close).to_be_focused()
    enter_sends_nothing()
    expect(tab.locator("#drawer.open")).to_have_count(0)
    # The person did not move: the search box has the focus. The Enter still held from the press
    # that opened the catalog is no search; an Enter typed in the box is.
    shown = details(tab, PRIVATE_SKILL)
    shown.get_by_role("button", name="Choose a public copy…").focus()
    tab.keyboard.down("Enter")
    expect(box).to_be_focused()
    tab.keyboard.down("Enter")
    tab.keyboard.up("Enter")
    tab.wait_for_timeout(500)
    assert searches == []
    with tab.expect_response(lambda r: "/api/discovery/search" in r.url):
        tab.keyboard.press("Enter")
    assert [r.post_data_json["query"] for r in searches] == [PRIVATE_SKILL]


def test_a_chosen_copy_reads_as_the_server_says(tab):
    build(tab, "lint")
    choose_copy(tab, "lint")
    lint = words(tab, "lint")
    not_here = "Left out · This public copy is not on this computer yet"
    get = tab.get_by_role("button", name="Download from GitHub")
    expect(lint).to_have_text(not_here)
    expect(panel(tab)).to_contain_text(not_here)
    expect(get).to_be_visible()
    switch = tab.get_by_role("switch", name="Include files")
    switch.click()
    expect(lint).to_have_text("Files included · 1 file")
    expect(panel(tab).locator("pre")).to_have_count(1)
    expect(get).to_be_hidden()
    switch.click()
    expect(lint).to_have_text(not_here)
    get.click()
    expect(lint).to_have_text("Matches this public copy")
    expect(panel(tab)).to_contain_text("Matches this public copy")
    panel(tab).get_by_text("Technical details").click()
    expect(panel(tab).locator(".tech")).to_contain_text("skills/lint")


def test_a_copy_chosen_during_a_rescan_waits_for_it(tab):
    build(tab, "lint")
    shown = details(tab, "lint")
    find_copy(tab, shown, "lint")
    sent = exports(tab)
    scan = hold(tab, "**/api/rescan")
    tab.locator("#rescan").click()
    wait_held(tab, scan)
    shown.get_by_role("button", name="Use for lint").click()
    expect(shown.get_by_role("progressbar", name="Making the Kit")).to_be_visible()
    tab.wait_for_timeout(600)
    assert sent == []
    let_go(tab, "**/api/rescan", scan)
    expect(words(tab, "lint")).to_have_text(
        "Left out · This public copy is not on this computer yet"
    )
    assert (
        len(sent) == 1 and list(sent[0].post_data_json["chosen"]) == sent[0].post_data_json["items"]
    )


def test_a_chosen_public_copy_stays_after_a_later_pick(tab, sender):
    build(tab, "lint")
    choose_copy(tab, "lint")
    with tab.expect_response(lambda r: r.url.endswith(EXPORT)) as answer:
        tab.get_by_role("button", name="Download from GitHub").click()
    before = reference(answer.value.json()["kit"], "lint")
    expect(words(tab, "lint")).to_have_text("Matches this public copy")
    asked = len(sender.urls)
    sent = exports(tab)
    with tab.expect_response(lambda r: r.url.endswith(EXPORT)) as answer:
        add(tab, "review").click()
    expect(room(tab)).to_have_text("2 of 2 included")
    expect(words(tab, "lint")).to_have_text("Matches this public copy")
    assert reference(answer.value.json()["kit"], "lint") == before
    # The sandbox's guard fails a real connection; its catalog lists each address it answers.
    assert len(sender.urls) == asked
    assert not any("download" in r.post_data_json for r in sent)


def test_details_of_a_held_or_gone_pick_show_the_answer_for_the_picked_copy(tab, sender):
    second_copy(tab, sender)
    hidden = "Left out · Another copy with this name loads instead"
    shown = details(tab, "twocopy")
    expect(shown).to_contain_text(hidden)
    expect(shown.get_by_role("button", name="Choose a public copy…")).to_have_count(0)
    # Also with files: the copy that loads now has them, the picked one does not go.
    tab.get_by_role("switch", name="Include files").click()
    expect(download(tab)).to_be_disabled()
    expect(shown).to_contain_text(hidden)
    expect(shown.locator("pre")).to_have_count(0)
    # Both copies gone: the row and its Details say what the server does.
    for folder in (sender.home / ".claude/skills", sender.home / "work/website/.claude/skills"):
        shutil.rmtree(folder / "twocopy")
    with tab.expect_response(lambda r: r.url.endswith(EXPORT)):
        tab.locator("#rescan").click()
    gone = "Left out · Not in this project and client"
    expect(words(tab, "twocopy")).to_have_text(gone)
    expect(shown).to_contain_text(gone)
    shown.get_by_role("button", name="Close").click()
    expect(words(tab, "twocopy")).to_be_focused()


def test_a_picked_plugin_turned_off_since_says_what_the_server_does(tab, sender):
    """It has no row of its own any more, but it is installed: the row never says it is not."""
    build(tab, "review", "team-tools")
    main = tab.locator("#main")
    names = main.locator("button.mirror-cell").all_inner_texts()
    settings = sender.home / ".claude/settings.json"
    edit_json(settings, lambda d: d["enabledPlugins"].update({"team-tools@demo-market": False}))
    held = hold(tab, f"**{EXPORT}")
    tab.locator("#rescan").click()
    wait_held(tab, held)
    # Its left cell went, the row stands where it was, and says nothing before the answer.
    expect(main.locator("span.mirror-cell", has_text="team-tools")).to_have_count(0)
    assert main.locator("button.mirror-cell").all_inner_texts() == names
    expect(words(tab, "team-tools")).to_have_text("")
    let_go(tab, f"**{EXPORT}", held)
    left = "Left out · Source unknown"
    expect(words(tab, "team-tools")).to_have_text(left)
    expect(main).not_to_contain_text("Not installed")
    expect(add(tab, "team-tools")).to_have_attribute("aria-pressed", "true")
    shown = details(tab, "team-tools")
    expect(shown.locator(".kit-say")).to_have_text(left)
    # A plugin has no files to include.
    expect(shown).to_contain_text("Kitden hasn't matched this item to a public source.")
    expect(shown).not_to_contain_text("Include files")


def test_the_files_of_a_pick_turned_off_since_can_be_read_too(tab, sender):
    build(tab, "review", "lint")
    tab.get_by_role("switch", name="Include files").click()
    expect(words(tab, "lint")).to_have_text("Files included · 1 file")
    settings = sender.home / ".claude/settings.json"
    edit_json(settings, lambda d: d.update({"skillOverrides": {"lint": "off"}}))
    tab.locator("#rescan").click()
    expect(tab.locator("#main .mirror-note", has_text="Turned off here")).to_be_visible()
    expect(room(tab)).to_have_text("2 of 2 included · 1 as files")
    expect(words(tab, "lint")).to_have_text("Files included · 1 file")
    text = (sender.home / ".claude/skills/lint/SKILL.md").read_text()
    expect(details(tab, "lint").locator("pre").first).to_have_text(text)


def test_a_left_out_pick_turned_off_since_still_opens_its_details(tab, sender):
    """The row's own reason and the server's stand side by side, and no row moves for them."""
    build(tab, "review", PRIVATE_SKILL)
    below = add(tab, "site-style")
    top = below.evaluate("n => n.offsetTop")
    settings = sender.home / ".claude/settings.json"
    edit_json(settings, lambda d: d.update({"skillOverrides": {PRIVATE_SKILL: "off"}}))
    tab.locator("#rescan").click()
    why = tab.locator("#main .mirror-note", has_text="Turned off here")
    expect(why).to_be_visible()
    row = words(tab, PRIVATE_SKILL)
    expect(row).to_have_text("Left out · Source unknown")
    assert below.evaluate("n => n.offsetTop") == top
    note, said_here = why.bounding_box(), row.bounding_box()
    assert note["y"] == said_here["y"] and note["height"] == said_here["height"]
    assert note["x"] + note["width"] <= said_here["x"]
    shown = details(tab, PRIVATE_SKILL)
    expect(shown).to_contain_text("Left out · Source unknown")
    expect(shown.get_by_role("button", name="Choose a public copy…")).to_be_visible()
    shown.get_by_role("button", name="Close").click()
    expect(row).to_be_focused()
    details(tab, PRIVATE_SKILL)


def share(page):
    return key(page, "kits:link")


def said(page):
    """What the page says of Share link."""
    return page.locator("#main .kit-check .kit-say")


def test_share_link_copies_a_gist_address_or_says_why(browser, linker):
    github = linker.github
    with clipboard_tab(browser, linker.url) as page:
        open_site(page, PRIVATE_FOLDER)
        key(page, "kits:new").click()
        expect(share(page)).to_be_disabled()
        with page.expect_response(lambda r: r.url.endswith(EXPORT)) as made:
            add(page, "review").click()
        kit = made.value.json()["kit"]
        expect(share(page)).to_be_enabled()
        expect(share(page)).to_have_text("Share link")
        expect(page.get_by_text(LINK_FACT)).to_be_visible()
        # No gist scope: one fact line, the command behind Details; the file still downloads.
        github.fail("create", err="This command requires the gist scope.")
        with page.expect_request(lambda r: r.url.endswith(LINK)) as asked:
            share(page).click()
        assert asked.value.post_data_json == {"text": kit, "name": ""}
        expect(said(page)).to_have_text("The GitHub CLI cannot make gists yet.")
        more = page.locator("#main .kit-check .kit-more")
        where = more.locator(".mono:visible")
        expect(where).to_have_count(0)
        more.locator("summary").click()
        expect(where).to_have_text("gh auth refresh -h github.com -s gist")
        expect(download(page)).to_be_enabled()
        # Signed in with the scope: the link is made and copied, with no revision in it.
        with page.expect_response(lambda r: r.url.endswith(LINK)) as answer:
            press(page, share(page))
        ((gist, there),) = github.gists.items()
        link = f"https://gist.github.com/someone/{gist}"
        saved_kit = answer.value.json()
        assert (saved_kit["link"], saved_kit["revision"]) == (link, there["versions"][0])
        # The Kit has no name, and the folder's private one is nowhere.
        assert there["description"] == "Kitden Kit"
        assert list(there["texts"].values()) == [kit]
        assert PRIVATE_FOLDER not in str(github.runs)
        expect(said(page)).to_have_text("Link copied")
        assert page.copied() == link
        # Update takes the place of Share link, its focus too; Download is the quiet one now.
        expect(share(page)).to_be_hidden()
        expect(page.get_by_text(LINK_FACT)).to_be_hidden()
        expect(update(page)).to_be_focused()
        expect(update(page)).to_be_disabled()
        expect(update(page)).to_have_class(re.compile(r"\bprimary\b"))
        expect(download(page)).not_to_have_class(re.compile(r"\bprimary\b"))
        expect(room(page)).to_have_text("1 of 1 included · Shared")
        # Details stay as they were left: the address now.
        expect(where).to_have_text(link)
        expect(more).to_contain_text("GitHub keeps earlier versions")
        assert [(url.endswith(LINK), status) for url, status in page.refused] == [(True, 409)]
        # A change of the Kit: the link is for what was shared.
        add(page, "lint").click()
        expect(said(page)).to_be_hidden()
        key(page, "kits:copy").click()
        expect(said(page)).to_have_text("Link to shared version copied")
        assert page.copied() == link


def update(page):
    return key(page, "kits:update")


def shared(page, *names: str) -> None:
    """A New Kit on website with these items, shared, and its new file there."""
    build(page, *names)
    share(page).click()
    expect(said(page)).to_have_text("Link copied")
    expect(room(page)).to_contain_text("included · Shared")


def add_files(page) -> None:
    """lint goes in too, as files."""
    page.get_by_role("switch", name="Include files").click()
    add(page, "lint").click()
    expect(room(page)).to_have_text("2 of 2 included · 1 as files")
    expect(update(page)).to_be_enabled()


def held_update(page, github) -> None:
    """A press of Update whose write waits for `let_go`."""
    github.forget_runs()
    github.hold("patch")
    press(page, update(page))
    wait_until(page, lambda: "patch" in github.names, "gh was not started")


def only_gist(github) -> dict:
    (gist,) = github.gists.values()
    return gist


def newest(gist: dict) -> str:
    return gist["texts"][gist["versions"][0]]


def slow_press(page, linker) -> None:
    """A press of Share link whose gh waits for `gh_answers` before it makes the gist."""
    linker.github.forget_runs()
    linker.github.hold("create")
    expect(share(page)).to_be_enabled()
    share(page).click()
    wait_until(page, lambda: "create" in linker.github.names, "gh was not started")
    expect(share(page)).to_be_disabled()
    expect(said(page)).to_be_hidden()


def gh_answers(page, linker) -> None:
    with page.expect_response(lambda r: r.url.endswith(LINK)) as answer:
        linker.github.let_go()
    assert answer.value.ok
    page.wait_for_timeout(300)


def test_a_link_never_stands_for_an_earlier_name(browser, linker):
    """The name goes to GitHub beside the file, and a Kit of references keeps its file."""
    github = linker.github
    with clipboard_tab(browser, linker.url) as page:
        build(page, "review")
        title = key(page, "kits:name")
        title.fill("Team Kit")
        # Renamed while gh works: the gist has the name before, and the words say so.
        slow_press(page, linker)
        title.fill("Other")
        gh_answers(page, linker)
        expect(said(page)).to_have_text("Link to shared version copied")
        assert only_gist(github)["description"] == "Kitden Kit: Team Kit"
        link = page.copied()
        title.fill("Team Kit")
        expect(said(page)).to_be_hidden()
        copy = key(page, "kits:copy")
        copy.click()
        expect(said(page)).to_have_text("Link copied")
        # The same name to send: the words stand. Another one: they go.
        title.fill("Team Kit ")
        page.wait_for_timeout(300)
        expect(said(page)).to_have_text("Link copied")
        title.fill("Third")
        expect(said(page)).to_be_hidden()
        # Renamed while the mouse is held down: nothing is sent.
        expect(update(page)).to_be_enabled()
        github.forget_runs()
        mouse_over(page, update(page))
        page.mouse.down()
        title.evaluate("n => { n.value = 'Fourth'; n.dispatchEvent(new Event('input')); }")
        page.mouse.up()
        page.wait_for_timeout(500)
        assert github.names == []
        update(page).click()
        expect(room(page)).to_have_text("1 of 1 included · Updated")
        assert only_gist(github)["description"] == "Kitden Kit: Fourth"
        copy.click()
        expect(said(page)).to_have_text("Link copied")
        assert page.copied() == link and page.refused == []


def rescan(page) -> None:
    """A scan from its start until the file of the new setup is there."""
    with page.expect_response(lambda r: r.url.endswith(EXPORT)):
        page.locator("#rescan").click()
    expect(download(page)).to_be_enabled()


def test_a_gist_that_came_out_public_stays_named(browser, linker):
    github = linker.github
    with clipboard_tab(browser, linker.url) as page:
        build(page, "review")
        github.before("facts", public=True)
        share(page).click()
        opens = page.get_by_role("link", name="Open on GitHub")
        expect(opens).to_be_visible()
        (gist,) = github.gists

        def stays() -> None:
            expect(said(page)).to_have_text("Another change was detected. Review on GitHub.")
            expect(opens).to_be_visible()
            expect(opens).to_have_attribute("href", f"https://gist.github.com/someone/{gist}")
            expect(page.get_by_role("button", name="Copy again")).to_be_hidden()

        stays()
        rescan(page)
        stays()
        key(page, "kits:name").fill("Other")
        page.wait_for_timeout(300)
        stays()
        # A new gist: its link takes the line's place, and the line does not come back.
        share(page).click()
        expect(said(page)).to_have_text("Link copied")
        assert not page.copied().endswith(gist)
        rescan(page)
        expect(said(page)).to_have_text("Link copied")
        expect(opens).to_be_hidden()
        assert [status for _, status in page.refused] == [502]


def test_a_link_with_no_name_does_not_stand_under_a_refused_one(browser, linker):
    with clipboard_tab(browser, linker.url) as page:
        build(page, "review")
        title = key(page, "kits:name")
        # Typed while gh works.
        slow_press(page, linker)
        title.fill("...")
        gh_answers(page, linker)
        expect(page.get_by_text("This name cannot be used.")).to_be_visible()
        expect(said(page)).to_have_text("Link to shared version copied")
        assert only_gist(linker.github)["description"] == "Kitden Kit"
        expect(update(page)).to_be_disabled()
        title.fill("")
        expect(said(page)).to_be_hidden()
        key(page, "kits:copy").click()
        expect(said(page)).to_have_text("Link copied")
        title.fill("...")
        expect(said(page)).to_be_hidden()
        expect(room(page)).to_have_text("1 of 1 included")
        assert page.refused == []


def test_share_link_sends_the_checked_name(browser, linker):
    with clipboard_tab(browser, linker.url) as page:
        build(page, "review")
        key(page, "kits:name").fill("  Team Kit ")
        with page.expect_request(lambda r: r.url.endswith(LINK)) as asked:
            share(page).click()
        assert asked.value.post_data_json["name"] == "Team Kit"
        expect(said(page)).to_have_text("Link copied")
        (gist,) = linker.github.gists.values()
        assert gist["description"] == "Kitden Kit: Team Kit"
        assert page.refused == []


def test_a_changed_kit_updates_the_same_gist(browser, linker):
    github = linker.github
    with clipboard_tab(browser, linker.url) as page:
        shared(page, "review")
        expect(update(page)).to_be_disabled()
        expect(room(page)).to_have_text("1 of 1 included · Shared")
        link = page.copied()
        add_files(page)
        with page.expect_request(lambda r: r.url.endswith(UPDATE)) as sent:
            update(page).click()
        expect(room(page)).to_have_text("2 of 2 included · 1 as files · Updated")
        expect(update(page)).to_be_disabled()
        gist = only_gist(github)
        assert len(gist["versions"]) == 2 and newest(gist) == sent.value.post_data_json["text"]
        assert "Run lint." in newest(gist)
        key(page, "kits:copy").click()
        expect(said(page)).to_have_text("Link copied")
        assert page.copied() == link == f"https://gist.github.com/someone/{gist['id']}"
        raw = f"https://gist.githubusercontent.com/someone/{gist['id']}/raw/kitden-kit.json"
        assert github.get(raw).decode() == newest(gist)
        # Taken out and put back: the same Kit, by other presses.
        add(page, "review").click()
        expect(room(page)).to_have_text("1 of 1 included · 1 as files")
        add(page, "review").click()
        expect(room(page)).to_have_text("2 of 2 included · 1 as files · No local changes")
        assert page.refused == []


def test_a_partial_share_keeps_update_off(browser, linker):
    with clipboard_tab(browser, linker.url) as page:
        shared(page, "review", PRIVATE_SKILL)
        expect(room(page)).to_have_text("1 of 2 included · Shared")
        expect(update(page)).to_be_disabled()
        key(page, "kits:back").click()
        expect(key(page, "kits:resume")).to_have_text("Kitden KitChanges not sent")
        client(page, "Codex").click()
        expect(page.locator("#main")).to_contain_text("Clear this Kit and switch?")


def client(page, name: str):
    return (
        page.locator("#main").get_by_role("group", name="Client").get_by_role("button", name=name)
    )


def test_a_rename_updates_the_gist_without_files(browser, linker):
    with clipboard_tab(browser, linker.url) as page:
        shared(page, "review")
        sent = exports(page)
        key(page, "kits:name").fill("Team Kit")
        expect(update(page)).to_be_enabled()
        page.wait_for_timeout(600)
        assert sent == []
        update(page).click()
        expect(room(page)).to_have_text("1 of 1 included · Updated")
        page.wait_for_timeout(600)
        assert len(sent) == 1
        gist = only_gist(linker.github)
        assert gist["description"] == "Kitden Kit: Team Kit"
        assert "Team Kit" not in newest(gist)


def test_a_title_typed_just_before_the_press_is_sent(browser, linker):
    github = linker.github
    with clipboard_tab(browser, linker.url) as page:
        build(page, "review")
        title = key(page, "kits:name")
        for name, button, command in (("One", share, "create"), ("Two", update, "patch")):
            expect(download(page)).to_be_enabled()
            box = button(page).bounding_box() or download(page).bounding_box()
            title.fill("")
            page.keyboard.type(name)
            page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
            wait_until(page, lambda c=command: c in github.names, "nothing was sent")
            expect(room(page)).to_contain_text("Shared" if name == "One" else "Updated")
            assert only_gist(github)["description"] == f"Kitden Kit: {name}"
            assert github.names.count(command) == 1


def test_nothing_moves_while_an_update_runs(browser, linker):
    github = linker.github
    with clipboard_tab(browser, linker.url) as page:
        shared(page, "review")
        add_files(page)
        held_update(page, github)
        sent = exports(page)
        switch = page.get_by_role("switch", name="Include files")
        controls = [add(page, "lint"), add(page, "review"), switch]
        controls += [key(page, name) for name in ("kits:group:other", "kits:all")]
        for control in controls:
            expect(control).to_have_attribute("aria-disabled", "true")
            control.evaluate("n => n.click()")
        expect(in_kit(page)).to_have_text("2")
        expect(switch).to_have_attribute("aria-checked", "true")
        fresh = {"SKILL.md": "---\nname: fresh-one\ndescription: New.\n---\n"}
        write_skill(linker.home / ".claude/skills/fresh-one", fresh)
        with page.expect_response(MAP):
            rescan_in_place(page)
        page.wait_for_timeout(500)
        expect(add(page, "fresh-one")).to_have_count(0)
        assert sent == []
        expect(update(page)).to_be_focused()
        github.let_go()
        expect(add(page, "fresh-one")).to_be_visible()
        expect(room(page)).to_have_text("2 of 2 included · 1 as files · Updated")
        expect(update(page)).to_be_focused()
        for control in controls:
            expect(control).not_to_have_attribute("aria-disabled", "true")
        assert len(sent) == 1 and github.names.count("patch") == 1


def test_the_name_can_be_typed_while_an_update_runs(browser, linker):
    with clipboard_tab(browser, linker.url) as page:
        shared(page, "review")
        title = key(page, "kits:name")
        title.fill("Team Kit")
        held_update(page, linker.github)
        title.focus()
        page.keyboard.press("End")
        page.keyboard.type("s here")
        for _ in range(5):
            page.keyboard.press("ArrowLeft")
        expect(title).to_have_value("Team Kits here")
        linker.github.let_go()
        expect(update(page)).to_be_enabled()
        expect(title).to_be_focused()
        assert title.evaluate("n => [n.value, n.selectionStart]") == ["Team Kits here", 9]
        assert only_gist(linker.github)["description"] == "Kitden Kit: Team Kit"
        page.keyboard.type("!")
        expect(title).to_have_value("Team Kits! here")


def test_a_held_enter_never_writes_after_a_check(browser, linker):
    github = linker.github
    with clipboard_tab(browser, linker.url) as page:
        # GitHub did not say what the new gist is: the first press of Update only reads it.
        github.fail("facts")
        shared(page, "review")
        add_files(page)
        github.forget_runs()
        update(page).focus()
        page.keyboard.down("Enter")
        wait_until(page, lambda: "facts" in github.names, "the check was not started")
        expect(update(page)).to_be_enabled()
        for _ in range(5):
            page.keyboard.down("Enter")  # the key repeats
            page.wait_for_timeout(100)
        assert "patch" not in github.names
        page.keyboard.up("Enter")
        page.keyboard.press("Enter")
        expect(room(page)).to_contain_text("Updated")
        assert github.names.count("patch") == 1

        def holds(change) -> None:
            """The mouse goes down on Update, `change` comes, and the mouse goes up."""
            github.forget_runs()
            mouse_over(page, update(page))
            page.mouse.down()
            change()
            expect(update(page)).to_be_enabled()
            page.mouse.up()
            page.wait_for_timeout(400)
            assert github.names == []

        def rename(name: str) -> None:
            code = "(n, name) => { n.value = name; n.dispatchEvent(new Event('input')); }"
            with page.expect_response(lambda r: r.url.endswith(EXPORT)):
                key(page, "kits:name").evaluate(code, name)

        expect(update(page)).to_be_disabled()
        holds(lambda: rename("On now"))
        holds(lambda: rename("Another"))


def test_each_press_is_sent_once(browser, linker):
    """A double click, Enter held down, and a click with Enter under it."""
    github = linker.github

    def twice(page, node) -> None:
        mouse_over(page, node)
        page.mouse.dblclick(*centre(node))

    def held(page, node) -> None:
        node.focus()
        for _ in range(4):
            page.keyboard.down("Enter")
        page.keyboard.up("Enter")

    def both(page, node) -> None:
        mouse_over(page, node)
        page.mouse.down()
        node.focus()
        page.keyboard.press("Enter")
        page.mouse.up()

    with clipboard_tab(browser, linker.url) as page:
        for way in (twice, held, both):
            build(page, "review")
            for button, command in ((share, "create"), (update, "patch")):
                expect(button(page)).to_be_enabled()
                github.forget_runs()
                way(page, button(page))
                expect(room(page)).to_contain_text("Shared" if button is share else "Updated")
                page.wait_for_timeout(300)
                assert github.names.count(command) == 1, (way.__name__, github.names)
                key(page, "kits:name").fill("Team Kit")
            key(page, "kits:back").click()
            page.reload()
        assert len(github.gists) == 3


def centre(node) -> tuple[float, float]:
    box = node.bounding_box()
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def test_an_item_lost_in_a_rescan_stays_in_the_shared_kit(browser, linker):
    github = linker.github
    with clipboard_tab(browser, linker.url) as page:
        build(page, "review", "lint")
        page.get_by_role("switch", name="Include files").click()
        expect(room(page)).to_have_text("2 of 2 included · 1 as files")
        share(page).click()
        expect(room(page)).to_contain_text("Shared")
        [before] = json.loads(newest(only_gist(github)))["skills"]
        assert before["name"] == "lint"
        add(page, "lint").focus()
        shutil.rmtree(linker.home / ".claude/skills/lint")
        rescan_in_place(page)
        kept = key(page, "kits:row:kept:skill:lint")
        expect(kept).to_have_attribute("aria-pressed", "true")
        expect(page.get_by_role("heading", name="Kept from this Kit")).to_be_visible()
        # The focus went with it.
        expect(kept).to_be_focused()
        more = key(page, "kits:more:kept:skill:lint")
        reason = "Kept as shared · Not in this project and client"
        expect(more).to_have_text(reason)
        # It is still true after another scan.
        with page.expect_response(MAP):
            rescan_in_place(page)
        page.wait_for_timeout(500)
        expect(more).to_have_text(reason)
        expect(room(page)).to_have_text("2 of 2 included · 1 as files · Shared")
        more.click()
        expect(panel(page).locator("pre")).to_contain_text("Run lint.")
        panel(page).get_by_role("button", name="Close").click()
        key(page, "kits:name").fill("Team Kit")
        # The end of the scan may be heard only now, and its read waits while a field has the focus.
        page.keyboard.press("Tab")
        update(page).click()
        expect(room(page)).to_contain_text("Updated")
        [after] = json.loads(newest(only_gist(github)))["skills"]
        assert after == before
        assert only_gist(github)["description"] == "Kitden Kit: Team Kit"


def test_a_skill_that_came_back_does_not_say_that_it_is_away(browser, linker):
    folder = linker.home / ".claude/skills/lint"
    with clipboard_tab(browser, linker.url) as page:
        one_read_a_scan(page)
        lint_shared(page)
        text = (folder / "SKILL.md").read_text()
        shutil.rmtree(folder)
        rescan(page)
        expect(key(page, "kits:more:kept:skill:lint")).to_have_text(
            "Kept as shared · Not in this project and client"
        )
        write_skill(folder, {"SKILL.md": text})
        rescan(page)
        expect(key(page, "kits:row:kept:skill:lint")).to_have_count(0)
        expect(words(page, "lint")).to_have_text("Kept as shared")
        assert len(page.refused) == 1 and page.refused[0][0].endswith(EXPORT), page.refused


def test_another_local_copy_is_said_before_the_reason(browser, linker):
    with clipboard_tab(browser, linker.url) as page:
        one_read_a_scan(page)
        lint_shared(page)
        (linker.home / ".claude/skills/lint/notes.md").write_text(TOKEN_NOTE)
        rescan(page)
        expect(words(page, "lint")).to_have_text("Kept as shared · Local copy differs")
        expect(update(page)).to_be_disabled()
        assert len(page.refused) == 1 and page.refused[0][0].endswith(EXPORT), page.refused


def test_a_press_on_a_row_that_went_to_its_shared_form_takes_it_out(browser, linker):
    """lint can no longer go as it is here while the mouse is down on it: the press is for what the
    row had, and adds no other copy."""
    with clipboard_tab(browser, linker.url) as page:
        build(page, "review", "lint")
        page.get_by_role("switch", name="Include files").click()
        expect(room(page)).to_have_text("2 of 2 included · 1 as files")
        share(page).click()
        expect(room(page)).to_contain_text("Shared")
        row = add(page, "lint")
        mouse_over(page, row)
        page.mouse.down()
        row.focus()  # a mouse press takes the focus off a button in WebKit, as in Safari
        (linker.home / ".claude/skills/lint/notes.md").write_text(TOKEN_NOTE)
        expect(words(page, "lint")).to_contain_text("Kept as shared")
        expect(update(page)).to_be_disabled()
        page.mouse.up()
        expect(in_kit(page)).to_have_text("1")
        expect(row).to_have_attribute("aria-pressed", "false")
        expect(row).to_be_focused()


def put_in_clipboard(page, text: str) -> None:
    """By a press: WebKit writes the clipboard only then."""
    page.evaluate(
        """text => {
          const node = document.createElement("button");
          node.id = "writes";
          node.style.cssText = "position: fixed; top: 0; left: 0; z-index: 999";
          node.textContent = "write";
          node.onclick = () => navigator.clipboard.writeText(text).then(() => node.remove());
          document.body.append(node);
        }""",
        text,
    )
    page.locator("#writes").click()
    expect(page.locator("#writes")).to_have_count(0)


def test_a_share_that_ends_after_the_page_was_left_is_still_this_kit(browser, linker):
    with clipboard_tab(browser, linker.url) as page:
        put_in_clipboard(page, "before")
        build(page, "review")
        slow_press(page, linker)
        page.get_by_role("link", name="Library", exact=True).click()
        expect(page.get_by_role("heading", name="Library", level=1)).to_be_visible()
        gh_answers(page, linker)
        page.get_by_role("link", name="Kits", exact=True).click()
        expect(room(page)).to_have_text("1 of 1 included · Shared")
        expect(update(page)).to_be_visible()
        expect(share(page)).to_be_hidden()
        expect(said(page)).to_be_hidden()
        assert page.copied() == "before"
        assert len(linker.github.gists) == 1


def test_a_kit_cleared_while_it_is_shared_says_and_copies_nothing(browser, linker):
    with clipboard_tab(browser, linker.url) as page:
        put_in_clipboard(page, "before")
        build(page, "review")
        slow_press(page, linker)
        key(page, "kits:back").click()
        client(page, "Codex").click()
        page.get_by_role("button", name="Clear and switch").click()
        expect(key(page, "kits:resume")).to_have_count(0)
        gh_answers(page, linker)
        expect(key(page, "kits:resume")).to_have_count(0)
        assert page.copied() == "before"
        expect(page.locator("#main")).not_to_contain_text("copied")
        assert page.refused == []


def test_the_sign_in_command_is_copied_from_a_button(browser, linker):
    with clipboard_tab(browser, linker.url) as page:
        build(page, "review")
        linker.github.fail("who", code=4, err="To get started with GitHub CLI, run: gh auth login")
        share(page).click()
        expect(said(page)).to_have_text("The GitHub CLI is not signed in.")
        command = page.locator("#main .kit-check .kit-more .mono", has_text="gh auth login")
        expect(command).to_be_hidden()
        copy = page.get_by_role("button", name="Copy sign-in command")
        copy.click()
        expect(said(page)).to_have_text(
            "The GitHub CLI is not signed in. Run this in your terminal, then try again."
        )
        assert page.copied() == "gh auth login"
        expect(command).to_be_hidden()
        # The browser refuses the clipboard: Details open, with the command to copy by hand.
        page.evaluate("() => { navigator.clipboard.writeText = async () => { throw 0; }; }")
        copy.click()
        expect(said(page)).to_have_text("The GitHub CLI is not signed in. Could not copy")
        expect(command).to_be_visible()
        # Nothing goes on by itself; the next press shares.
        assert linker.github.gists == {}
        share(page).click()
        expect(update(page)).to_be_visible()
        expect(copy).to_be_hidden()


def test_a_kit_changed_on_github_is_not_overwritten(browser, linker):
    github = linker.github
    with clipboard_tab(browser, linker.url) as page:
        shared(page, "review")
        gist = only_gist(github)
        other = newest(gist).replace("skills/review", "skills/lint")
        github.edit(gist["id"], text=other)
        add_files(page)
        sent = exports(page)
        update(page).click()
        expect(said(page)).to_have_text("Changed on GitHub since you opened it. No changes made.")
        assert newest(only_gist(github)) == other and "patch" not in github.names
        expect(room(page)).to_have_text("2 of 2 included · 1 as files")
        expect(in_kit(page)).to_have_text("2")
        page.wait_for_timeout(500)
        assert sent == []
        expect(add(page, "lint")).not_to_have_attribute("aria-disabled", "true")


def test_an_update_that_is_not_certain_is_checked_first(browser, linker):
    github = linker.github
    with clipboard_tab(browser, linker.url) as page:
        shared(page, "review")
        add_files(page)
        github.forget_runs()
        github.fail("patch", err="boom", after=True)
        update(page).click()
        unsure = "Could not tell whether the update was saved."
        expect(said(page)).to_have_text(unsure)

        def paused() -> None:
            expect(update(page)).to_be_disabled()
            row = add(page, "lint")
            expect(row).to_have_attribute("aria-disabled", "true")
            row.evaluate("n => n.click()")
            expect(in_kit(page)).to_have_text("2")

        paused()
        page.get_by_role("link", name="Library", exact=True).click()
        expect(page.get_by_role("heading", name="Library", level=1)).to_be_visible()
        page.get_by_role("link", name="Kits", exact=True).click()
        expect(said(page)).to_have_text(unsure)
        paused()
        # A read that fails leaves all as it is; the next one says what happened.
        check = page.get_by_role("button", name="Check on GitHub")
        github.fail("facts", err="boom")
        press(page, check)
        expect(said(page)).to_have_text(f"{unsure} GitHub did not answer.")
        expect(check).to_be_focused()
        paused()
        press(page, check)
        expect(room(page)).to_have_text("2 of 2 included · 1 as files · Updated")
        expect(check).to_be_hidden()
        expect(update(page)).to_be_focused()
        assert github.names.count("patch") == 1 and len(github.gists) == 1


def test_a_shared_kit_stays_on_the_shelf(browser, linker):
    with clipboard_tab(browser, linker.url) as page:
        shared(page, "review")
        key(page, "kits:name").fill("Team Kit")
        update(page).click()
        expect(room(page)).to_have_text("1 of 1 included · Updated")
        resume = key(page, "kits:resume")
        key(page, "kits:back").click()
        date = page.evaluate(
            "d => new Date(d).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })",
            only_gist(linker.github)["updated"],
        )
        expect(resume).to_have_text(f"Team Kit{date}")
        resume.click()
        add(page, "review").click()
        expect(room(page)).to_have_text("A Kit needs one item.")
        expect(update(page)).to_be_disabled()
        for _ in range(2):
            key(page, "kits:back").click()
            expect(resume).to_have_text("Team KitChanges not sent")
            expect(resume).to_be_focused()
            resume.click()
            expect(key(page, "kits:copy")).to_be_visible()
        key(page, "kits:back").click()
        key(page, "kits:new").click()
        expect(page.locator("#main")).to_contain_text("Clear this Kit and switch?")
        page.locator("#main").get_by_role("button", name="Cancel").click()
        expect(resume).to_be_focused()


def test_a_clean_shared_kit_goes_without_a_question(browser, linker):
    with clipboard_tab(browser, linker.url) as page:
        shared(page, "review")
        key(page, "kits:back").click()
        expect(key(page, "kits:resume")).to_be_visible()
        client(page, "Codex").click()
        expect(key(page, "kits:client")).to_have_text("Codex")
        expect(key(page, "kits:resume")).to_have_count(0)
        expect(page.locator("#main .kit-ask")).to_have_count(0)


def test_a_shared_kit_in_a_narrow_window(browser, linker):
    with clipboard_tab(browser, linker.url) as page:
        page.set_viewport_size({"width": 390, "height": 844})
        build(page, "review")
        key(page, "kits:name").fill("Team Kit " + "for reviews " * 4)
        share(page).click()
        expect(room(page)).to_have_text("1 of 1 included · Shared")
        # In a wide one Copy link stays over the Kit's column, also with a long name.
        page.set_viewport_size({"width": 1280, "height": 844})
        ends = [
            node.bounding_box()["x"] + node.bounding_box()["width"]
            for node in (key(page, "kits:copy"), page.locator("#main .kit-mirror"))
        ]
        assert ends[0] <= ends[1] + 1
        page.set_viewport_size({"width": 390, "height": 844})
        parts = [key(page, f"kits:{name}") for name in ("copy", "download", "update")]
        for part in (*parts, room(page)):
            expect(part).to_be_in_viewport(ratio=1)
        fits(page)
        page.locator("#main .kit-check .kit-more > summary").click()
        fits(page)
        expect(update(page)).to_be_in_viewport(ratio=1)


# The ways out of a conflict, and the "…" menu ----------------------------------------------------

UNSURE = "Could not tell whether the update was saved."
CHANGED = "Changed on GitHub since you opened it."
OTHER_ACCOUNT = "A new Kit will use the current GitHub account."
LOST = "Your changes here will be lost."


def act(page, name: str):
    """A button beside what the last press said."""
    return page.locator("#main .kit-acts").get_by_role("button", name=name, exact=True)


def open_again(page) -> None:
    """Open again from the "…" menu."""
    key(page, "kits:more").click()
    page.get_by_role("option", name="Open again", exact=True).click()


def question(page):
    return page.locator("#main .kit-ask")


def one_read_a_scan(page) -> None:
    """With no event stream each Rescan is one read: once the Kit's file is there, it stays."""
    hold(page, "**/api/events")
    page.reload()


def lint_shared(page) -> None:
    """A New Kit on website with lint as files, shared."""
    open_site(page)
    key(page, "kits:new").click()
    page.get_by_role("switch", name="Include files").click()
    add(page, "lint").click()
    expect(room(page)).to_have_text("1 of 1 included · 1 as files")
    share(page).click()
    expect(room(page)).to_have_text("1 of 1 included · 1 as files · Shared")
    expect(said(page)).to_have_text("Link copied")


def test_a_kit_of_kept_items_alone_works_whole(browser, linker, tmp_path):
    clean = "1 of 1 included · 1 as files · No local changes"
    with clipboard_tab(browser, linker.url) as page:
        one_read_a_scan(page)
        lint_shared(page)
        for folder in (linker.home, linker.home / "work/website"):
            shutil.rmtree(folder / ".claude/skills", ignore_errors=True)
        edit_json(linker.home / ".claude/settings.json", lambda d: d["enabledPlugins"].clear())
        edit_json(
            linker.home / ".claude/plugins/installed_plugins.json", lambda d: d["plugins"].clear()
        )
        rescan(page)
        kept = key(page, "kits:row:kept:skill:lint")
        expect(kept).to_have_attribute("aria-pressed", "true")
        expect(cells(page)).to_have_count(1)
        # Until the file is there the Kit counts as not sent, and Open again would ask.
        expect(room(page)).to_have_text(re.compile(r"^1 of 1 included · 1 as files · \w"))
        open_again(page)
        expect(question(page)).to_have_count(0)
        expect(room(page)).to_have_text(clean)
        expect(kept).to_have_attribute("aria-pressed", "true")
        key(page, "kits:name").fill("Team Kit")
        expect(download(page)).to_be_enabled()
        name, data = saved(page, tmp_path / "kit.json")
        assert name == "kitden-kit-team-kit.json"
        assert "Run lint." in data.decode() and '"Team Kit"' in data.decode()
        resume = key(page, "kits:resume")
        key(page, "kits:back").click()
        resume.click()
        press(page, kept)
        expect(kept).to_have_attribute("aria-pressed", "false")
        key(page, "kits:back").click()
        expect(resume).to_have_text("Team KitChanges not sent")
        resume.click()
        expect(room(page)).to_have_text("A Kit needs one item.")
        open_again(page)
        expect(question(page)).to_contain_text(LOST)
        question(page).get_by_role("button", name="Open again").click()
        expect(kept).to_have_attribute("aria-pressed", "true")
        expect(room(page)).to_have_text(clean)
        expect(key(page, "kits:name")).to_have_value("")
        # After the scan nothing here could go: lint then went back to its shared form.
        assert len(page.refused) == 1 and page.refused[0][0].endswith(EXPORT), page.refused
        assert page.refused[0][1] == 422


def test_this_computers_copy_is_sent_only_after_two_presses(browser, linker):
    github = linker.github
    with clipboard_tab(browser, linker.url) as page:
        lint_shared(page)
        open_again(page)
        expect(words(page, "lint")).to_have_text("Kept as shared")
        before = newest(only_gist(github))
        lint = linker.home / ".claude/skills/lint/SKILL.md"
        lint.write_text(lint.read_text() + "\nA line of today.\n")
        rescan(page)
        expect(words(page, "lint")).to_have_text("Kept as shared · Local copy differs")
        expect(update(page)).to_be_disabled()
        switch = page.get_by_role("switch", name="Include files")
        expect(switch).to_have_attribute("aria-checked", "false")
        add(page, "lint").click()
        expect(in_kit(page)).to_have_text("0")
        switch.click()
        add(page, "lint").click()
        # The shared one stands apart now, out of the Kit.
        expect(words(page, "lint").first).to_contain_text("Files included")
        expect(update(page)).to_be_enabled()
        assert newest(only_gist(github)) == before
        update(page).click()
        expect(room(page)).to_have_text("1 of 1 included · 1 as files · Updated")
        after = newest(only_gist(github))
        assert "A line of today." in after and "A line of today." not in before


@pytest.mark.parametrize("way", ["Share as new Kit", "Open again"])
def test_a_kit_changed_on_github_has_two_ways_out(browser, linker, way):
    github = linker.github
    with clipboard_tab(browser, linker.url) as page:
        shared(page, "review")
        first = only_gist(github)
        other = newest(first).replace("skills/review", "skills/lint")
        other = other.replace('"name": "review"', '"name": "lint"')
        github.edit(first["id"], text=other, description="Kitden Kit: Theirs")
        add_files(page)
        update(page).click()
        expect(said(page)).to_have_text(f"{CHANGED} No changes made.")
        github.forget_runs()
        act(page, way).focus()
        page.keyboard.press("Enter")
        if way == "Share as new Kit":
            expect(said(page)).to_have_text("Link copied")
            expect(room(page)).to_have_text("2 of 2 included · 1 as files · Shared")
            expect(update(page)).to_be_focused()
            [second] = [g for g in github.gists.values() if g["id"] != first["id"]]
            assert page.copied().endswith(second["id"]) and "Run lint." in newest(second)
            assert "patch" not in github.names
        else:
            expect(question(page)).to_contain_text(LOST)
            yes = question(page).get_by_role("button", name="Open again")
            expect(yes).to_be_focused()
            assert github.names == []
            press(page, question(page).get_by_role("button", name="Cancel"))
            expect(act(page, way)).to_be_focused()
            expect(in_kit(page)).to_have_text("2")
            press(page, act(page, way))
            page.keyboard.press("Enter")
            expect(key(page, "kits:name")).to_have_value("Theirs")
            expect(room(page)).to_have_text("1 of 1 included · No local changes")
            expect(add(page, "lint")).to_have_attribute("aria-pressed", "true")
            expect(update(page)).to_be_focused()
            assert set(github.names) <= {"who", "facts"} and len(github.gists) == 1
        assert newest(github.gists[first["id"]]) == other


def unsure_update(page, github) -> None:
    """A shared Kit whose update reached GitHub with no answer, and a check that failed."""
    shared(page, "review")
    key(page, "kits:name").fill("Team Kit")
    github.fail("patch", err="boom", after=True)
    update(page).click()
    expect(said(page)).to_have_text(UNSURE)
    expect(act(page, "Keep editing")).to_be_hidden()
    github.fail("facts", err="boom")
    press(page, act(page, "Check on GitHub"))
    expect(said(page)).to_have_text(f"{UNSURE} GitHub did not answer.")


def test_an_update_that_cannot_be_checked_leaves_the_draft(browser, linker):
    github = linker.github
    with clipboard_tab(browser, linker.url) as page:
        unsure_update(page, github)
        first = only_gist(github)
        # The menu has no way round it.
        key(page, "kits:more").click()
        expect(page.get_by_role("option")).to_have_text(["Open on GitHub"])
        page.keyboard.press("Escape")
        github.forget_runs()
        press(page, act(page, "Keep editing"))
        expect(act(page, "Open again")).to_be_focused()
        expect(said(page)).to_have_text(UNSURE)
        page.get_by_role("switch", name="Include files").click()
        add(page, "lint").click()
        key(page, "kits:name").fill("Mine")

        def stands() -> None:
            expect(said(page)).to_have_text(UNSURE)
            expect(room(page)).to_have_text("2 of 2 included · 1 as files")
            expect(act(page, "Share as new Kit")).to_be_enabled()
            expect(act(page, "Open again")).to_be_enabled()
            expect(update(page)).to_be_disabled()
            expect(key(page, "kits:name")).to_have_value("Mine")

        stands()
        key(page, "kits:back").click()
        expect(key(page, "kits:resume")).to_have_text("MineChanges not sent")
        key(page, "kits:resume").click()
        stands()
        assert github.names == []
        github.fail("facts", err="boom")
        press(page, act(page, "Open again"))
        press(page, question(page).get_by_role("button", name="Open again"))
        expect(said(page)).to_have_text(f"{UNSURE} GitHub did not answer.")
        expect(act(page, "Open again")).to_be_focused()
        expect(act(page, "Share as new Kit")).to_be_enabled()
        expect(in_kit(page)).to_have_text("2")
        expect(key(page, "kits:name")).to_have_value("Mine")
        press(page, act(page, "Share as new Kit"))
        expect(said(page)).to_have_text("Link copied")
        [second] = [g for g in github.gists.values() if g["id"] != first["id"]]
        assert second["description"] == "Kitden Kit: Mine"
        assert "skills/review" in newest(second) and "Run lint." in newest(second)
        assert not {"patch", "delete"} & set(github.names)
        assert github.gists[first["id"]] == first
        # Each row is its own item.
        expect(room(page)).to_have_text("2 of 2 included · 1 as files · Shared")
        add(page, "lint").click()
        expect(in_kit(page)).to_have_text("1")
        expect(add(page, "review")).to_have_attribute("aria-pressed", "true")


def test_keep_editing_during_a_second_check_brings_the_ways_out_back(browser, linker):
    github = linker.github
    with clipboard_tab(browser, linker.url) as page:
        unsure_update(page, github)
        github.forget_runs()
        github.hold("facts")
        press(page, act(page, "Check on GitHub"))
        wait_until(page, lambda: "facts" in github.names, "the check was not started")
        press(page, act(page, "Keep editing"))
        for name in ("Open again", "Share as new Kit"):
            expect(act(page, name)).to_be_disabled()
        expect(act(page, "Open again")).to_be_focused()
        expect(add(page, "lint")).not_to_have_attribute("aria-disabled", "true")
        github.let_go()
        for name in ("Open again", "Share as new Kit"):
            expect(act(page, name)).to_be_enabled()
        expect(act(page, "Open again")).to_be_focused()
        # The answer to the given up check changed nothing.
        expect(said(page)).to_have_text(UNSURE)


def test_another_account_is_said_before_a_new_share(browser, linker):
    github = linker.github
    with clipboard_tab(browser, linker.url) as page:
        shared(page, "review")
        first = only_gist(github)
        key(page, "kits:name").fill("Team Kit")
        github.switch(2002, "other")
        line = page.locator("#main .kit-acts").get_by_text(OTHER_ACCOUNT)
        expect(line).to_have_count(0)
        update(page).click()
        expect(said(page)).to_have_text("The GitHub account changed. No changes made.")
        expect(line).to_be_visible()
        fresh = act(page, "Share as new Kit")
        expect(fresh).to_have_accessible_description(OTHER_ACCOUNT)
        fresh.click()
        expect(said(page)).to_have_text("Link copied")
        expect(line).to_have_count(0)
        [second] = [g for g in github.gists.values() if g["id"] != first["id"]]
        assert second["owner"] == 2002 and github.gists[first["id"]] == first
        # A new Kit names the account of the last share.
        key(page, "kits:back").click()
        key(page, "kits:new").click()
        github.switch(1001, "someone")
        add(page, "review").click()
        expect(share(page)).to_be_enabled()
        share(page).click()
        expect(said(page)).to_contain_text("The GitHub account changed.")
        expect(line).to_be_visible()
        assert len(github.gists) == 2
        fresh.click()
        expect(said(page)).to_have_text("Link copied")
        assert [g["owner"] for g in github.gists.values()] == [1001, 2002, 1001]


def test_a_name_cannot_be_typed_while_open_again_reads(browser, linker):
    github = linker.github
    with clipboard_tab(browser, linker.url) as page:
        shared(page, "review")
        title = key(page, "kits:name")
        title.fill("Saved")
        update(page).click()
        expect(room(page)).to_contain_text("Updated")
        title.fill("Typed")
        ink = title.evaluate("n => getComputedStyle(n).color")
        open_again(page)
        github.forget_runs()
        github.hold("facts")
        press(page, question(page).get_by_role("button", name="Open again"))
        wait_until(page, lambda: "facts" in github.names, "the read was not started")
        title.focus()
        page.keyboard.type("more")
        expect(title).to_have_value("Typed")
        expect(title).to_have_js_property("readOnly", True)
        expect(title).not_to_have_css("color", ink)
        expect(add(page, "lint")).to_have_attribute("aria-disabled", "true")
        github.let_go()
        expect(title).to_have_value("Saved")
        expect(title).to_have_css("color", ink)
        expect(title).to_be_focused()
        page.keyboard.press("End")
        page.keyboard.type(" too")
        expect(title).to_have_value("Saved too")
        expect(update(page)).to_be_enabled()


def test_the_more_menu_by_keys(browser, linker):
    with clipboard_tab(browser, linker.url) as page:
        shared(page, "review")
        more = key(page, "kits:more")
        expect(more).to_have_accessible_name("More")
        rows = page.get_by_role("option")
        active = page.locator("#main .where-option.active")
        press(page, more)
        expect(rows).to_have_text(["Open on GitHub", "Open again"])
        expect(active).to_have_text("Open on GitHub")
        page.keyboard.press("ArrowDown")
        expect(active).to_have_text("Open again")
        page.keyboard.press("Escape")
        expect(rows).to_have_count(0)
        expect(more).to_be_focused()
        # Nothing leaves this computer: the address is answered here.
        asked: list = []

        def answer(route) -> None:
            asked.append(route.request.url)
            route.fulfill(body="a gist", content_type="text/plain")

        page.context.route(re.compile(r"^https://gist\.github\.com/"), answer)
        page.keyboard.press("Enter")
        expect(rows.first).to_be_visible()
        with page.context.expect_page() as opened:
            page.keyboard.press("Enter")
        opened.value.wait_for_load_state()
        gist = f"https://gist.github.com/someone/{only_gist(linker.github)['id']}"
        assert opened.value.url == gist and asked == [gist]
        opened.value.close()
        expect(more).to_be_focused()
        # A key held down opens the menu and no more.
        for _ in range(5):
            page.keyboard.down("Enter")
            page.wait_for_timeout(50)
        page.keyboard.up("Enter")
        expect(rows.first).to_be_visible()
        assert asked == [gist]
        page.keyboard.press("End")
        page.keyboard.press("Space")
        expect(room(page)).to_contain_text("No local changes")
        expect(more).to_be_focused()


def test_a_kit_with_no_items_can_be_opened_again(browser, linker):
    with clipboard_tab(browser, linker.url) as page:
        shared(page, "review")
        expect(act(page, "Open again")).to_be_hidden()
        add(page, "review").click()
        expect(room(page)).to_have_text("A Kit needs one item.")
        expect(act(page, "Open again")).to_be_enabled()
        expect(key(page, "kits:more")).to_be_visible()
        act(page, "Open again").click()
        question(page).get_by_role("button", name="Open again").click()
        expect(room(page)).to_have_text("1 of 1 included · No local changes")
        expect(act(page, "Open again")).to_be_hidden()
        expect(key(page, "kits:more")).to_be_visible()


def test_each_way_out_is_pressed_once(browser, linker):
    """A double click and Enter held down, counted in the fake gh's own record."""
    github = linker.github

    def twice(page, node) -> None:
        mouse_over(page, node)
        page.mouse.dblclick(*centre(node))

    def held(page, node) -> None:
        node.focus()
        for _ in range(6):
            page.keyboard.down("Enter")
            page.wait_for_timeout(50)
        page.keyboard.up("Enter")

    with clipboard_tab(browser, linker.url) as page:
        for way in (twice, held):
            unsure_update(page, github)
            press(page, act(page, "Keep editing"))
            expect(act(page, "Open again")).to_be_enabled()
            github.forget_runs()
            # The question's own button is not pressed by the same press.
            way(page, act(page, "Open again"))
            expect(question(page)).to_be_visible()
            page.wait_for_timeout(300)
            assert github.names == [], way.__name__
            github.fail("facts", err="boom")
            way(page, question(page).get_by_role("button", name="Open again"))
            expect(said(page)).to_have_text(f"{UNSURE} GitHub did not answer.")
            page.wait_for_timeout(300)
            expect(question(page)).to_have_count(0)
            assert github.names.count("facts") == 1, (way.__name__, github.names)
            github.forget_runs()
            before = github.gists
            way(page, act(page, "Share as new Kit"))
            expect(said(page)).to_have_text("Link copied")
            page.wait_for_timeout(300)
            assert github.names.count("create") == 1, (way.__name__, github.names)
            assert not {"patch", "delete"} & set(github.names)
            after = github.gists
            assert len(after) == len(before) + 1
            assert {gist: after[gist] for gist in before} == before
            page.reload()


def test_kept_words_and_the_menu_in_a_narrow_window(browser, linker):
    with clipboard_tab(browser, linker.url) as page:
        page.set_viewport_size({"width": 390, "height": 844})
        lint_shared(page)
        lint = linker.home / ".claude/skills/lint/SKILL.md"
        open_again(page)
        lint.write_text(lint.read_text() + "\nA line of today.\n")
        rescan(page)
        line = words(page, "lint").locator("span")
        expect(line).to_have_text("Kept as shared · Local copy differs")
        wide, high, room_for, tall = line.evaluate(
            "n => [n.scrollWidth, n.scrollHeight, n.clientWidth, n.clientHeight]"
        )
        assert wide <= room_for and high <= tall
        # The menu stays in the window, with a short name and a long one.
        for name in ("A", "Team Kit " + "for reviews " * 4):
            key(page, "kits:name").fill(name)
            for width in (390, 1280):
                page.set_viewport_size({"width": width, "height": 844})
                key(page, "kits:more").click()
                expect(page.locator("#main .where-menu")).to_be_in_viewport(ratio=1)
                fits(page)
                page.keyboard.press("Escape")


def test_a_gist_that_is_not_the_kits_is_said_before_the_kit_goes(browser, linker):
    github = linker.github
    race = "Another change was detected. Review on GitHub."
    with clipboard_tab(browser, linker.url) as page:
        main = page.locator("#main")
        opens = page.get_by_role("link", name="Open on GitHub")
        build(page, "review")
        slow_press(page, linker)
        github.before("facts", public=True)
        key(page, "kits:back").click()
        with page.expect_response(lambda r: r.url.endswith(LINK)):
            github.let_go()
        resume = key(page, "kits:resume")
        expect(resume).to_have_text("Kitden Kit1 item")
        (gist,) = github.gists

        def asks() -> None:
            key(page, "kits:new").click()
            expect(main).to_contain_text("Clear this Kit and switch?")
            expect(main).to_contain_text(race)
            expect(opens).to_have_attribute("href", f"https://gist.github.com/someone/{gist}")
            assert opens.bounding_box()["y"] < question(page).bounding_box()["y"]
            expect(key(page, "kit:switch")).to_be_focused()

        asks()
        main.get_by_role("button", name="Cancel").click()
        resume.click()
        expect(said(page)).to_have_text(race)
        add(page, "review").click()
        key(page, "kits:back").click()
        asks()
        main.get_by_role("button", name="Clear and switch").click()
        expect(key(page, "kits:name")).to_have_value("")
        expect(main).not_to_contain_text(race)


def test_the_head_waits_while_a_question_stands(browser, linker):
    github = linker.github
    with clipboard_tab(browser, linker.url) as page:
        shared(page, "review")
        key(page, "kits:name").fill("Team Kit")
        github.forget_runs()
        head = [key(page, "kits:copy"), key(page, "kits:more")]
        cancel = page.locator("#main").get_by_role("button", name="Cancel")

        def off() -> None:
            for node in head:
                expect(node).to_have_attribute("aria-disabled", "true")
                mouse_over(page, node)
                page.mouse.down()
                page.mouse.up()
                press(page, node)
            page.wait_for_timeout(200)
            expect(page.get_by_role("option")).to_have_count(0)

        pick_project(page, "api")
        expect(question(page)).to_contain_text("Clear this Kit and switch?")
        off()
        expect(question(page)).to_contain_text("Clear this Kit and switch?")
        cancel.click()
        for node in head:
            expect(node).not_to_have_attribute("aria-disabled", "true")
        open_again(page)
        expect(question(page)).to_contain_text(LOST)
        off()
        press(page, cancel)
        expect(key(page, "kits:more")).to_be_focused()
        expect(key(page, "kits:name")).to_have_value("Team Kit")
        assert github.names == []


def client_goes(page) -> None:
    """Claude Code is not on this computer any more."""

    def without_claude(route):
        found = route.fetch().json()
        for client in found:
            if client["id"] == "claude_code":
                client["status"] = "off"
        route.fulfill(json=found)

    page.route("**/api/clients", without_claude)
    page.locator("#rescan").click()
    expect(page.locator("#main")).to_contain_text("Its project or client is not here any more.")


def test_the_head_is_off_while_only_clear_kit_is_offered(browser, linker):
    github = linker.github
    with clipboard_tab(browser, linker.url) as page:
        shared(page, "review")
        key(page, "kits:name").fill("Team Kit")
        github.forget_runs()
        client_goes(page)
        for node in (key(page, "kits:copy"), key(page, "kits:more")):
            expect(node).to_have_attribute("aria-disabled", "true")
            node.click(force=True)
            press(page, node)
        expect(page.get_by_role("option")).to_have_count(0)
        expect(key(page, "kits:clear")).to_be_visible()
        assert github.names == []


def test_a_gist_that_is_not_the_kits_is_said_over_clear_kit(browser, linker):
    github = linker.github
    race = "Another change was detected. Review on GitHub."
    with clipboard_tab(browser, linker.url) as page:
        main = page.locator("#main")
        opens = page.get_by_role("link", name="Open on GitHub")
        build(page, "review")
        github.before("facts", public=True)
        share(page).click()
        expect(said(page)).to_have_text(race)
        (gist,) = github.gists
        client_goes(page)
        expect(main).to_contain_text(race)
        expect(opens).to_have_attribute("href", f"https://gist.github.com/someone/{gist}")
        clear = key(page, "kits:clear")
        assert opens.bounding_box()["y"] < clear.bounding_box()["y"]
        clear.click()
        expect(main).not_to_contain_text(race)


def test_an_open_menu_does_nothing_once_a_question_stands(browser, linker):
    github = linker.github
    with clipboard_tab(browser, linker.url) as page:
        shared(page, "review")
        key(page, "kits:name").fill("Team Kit")
        github.forget_runs()
        other = project_id(page, "api")
        page.evaluate("window.opened = 0; window.open = () => { window.opened += 1; }; 0")
        for name in ("Open again", "Open on GitHub"):
            key(page, "kits:more").click()
            row = page.get_by_role("option", name=name, exact=True)
            expect(row).to_be_visible()
            # The project changes by itself, as with Back in the browser.
            page.evaluate(f"location.hash = '#kits?project={other}'")
            expect(question(page)).to_contain_text("Clear this Kit and switch?")
            row.click()
            expect(question(page)).to_contain_text("Clear this Kit and switch?")
            question(page).get_by_role("button", name="Cancel").click()
            expect(question(page)).to_have_count(0)
        assert page.evaluate("window.opened") == 0
        assert github.names == []


def test_copy_link_works_while_an_answer_comes_under_the_press(browser, linker):
    with clipboard_tab(browser, linker.url) as page:
        shared(page, "review")
        add_files(page)
        expect(said(page)).to_be_hidden()
        held = hold(page, f"**{EXPORT}")
        add(page, "lint").click()
        wait_held(page, held)
        mouse_over(page, key(page, "kits:copy"))
        page.mouse.down()
        let_go(page, f"**{EXPORT}", held)
        expect(room(page)).to_have_text("1 of 1 included · No local changes")
        page.mouse.up()
        expect(said(page)).to_have_text("Link copied")


@pytest.mark.parametrize("way", ["row", "details"])
def test_an_open_catalog_closes_when_a_share_begins(browser, linker, way):
    """No choice could be taken while the share is out."""
    with clipboard_tab(browser, linker.url) as page:
        build(page, "review", PRIVATE_SKILL)
        if way == "row":
            press(page, copy_button(page, PRIVATE_SKILL))
        else:
            shown = details(page, PRIVATE_SKILL)
            press(page, shown.get_by_role("button", name="Choose a public copy…"))
        search = panel(page).get_by_role("searchbox", name="Search catalogs")
        expect(search).to_be_focused()
        linker.github.hold("create")
        share(page).click()
        expect(panel(page)).to_have_count(0)
        expect(share(page)).to_be_focused()
        linker.github.let_go()
        expect(room(page)).to_contain_text("1 of 2 included · Shared")


def test_cancel_after_a_mouse_press_gives_the_focus_back(browser, linker):
    """WebKit gives a button no focus on a press."""
    github = linker.github
    with clipboard_tab(browser, linker.url) as page:
        shared(page, "review")
        github.edit(only_gist(github)["id"], description="Kitden Kit: Theirs")
        key(page, "kits:name").fill("Team Kit")
        update(page).click()
        expect(said(page)).to_have_text(f"{CHANGED} No changes made.")
        act(page, "Open again").click()
        question(page).get_by_role("button", name="Cancel").click()
        expect(act(page, "Open again")).to_be_focused()


def test_a_new_kits_long_name_has_the_pages_width(browser, linker):
    with clipboard_tab(browser, linker.url) as page:
        build(page, "review")
        title = key(page, "kits:name")
        title.fill("Team Kit " + "for reviews " * 4)
        whole = "n => n.scrollWidth <= n.clientWidth"
        assert title.evaluate("n => n.offsetWidth") > 720 and title.evaluate(whole)
        share(page).click()
        expect(room(page)).to_contain_text("Shared")
        assert title.evaluate("n => n.offsetWidth") < 720


def test_a_long_skill_name_wraps_in_the_foot_of_a_narrow_window(browser, linker):
    name = "averylongskillname" * 3
    write_skill(
        linker.home / ".claude/skills" / name,
        {"SKILL.md": f"---\nname: {name}\ndescription: Long.\n---\n"},
    )
    with clipboard_tab(browser, linker.url) as page:
        page.set_viewport_size({"width": 390, "height": 844})
        open_site(page)
        rescan_in_place(page)
        key(page, "kits:new").click()
        page.get_by_role("switch", name="Include files").click()
        add(page, name).click()
        expect(room(page)).to_have_text("1 of 1 included · 1 as files")
        words_of = f"{name} cannot be sent. Take it out."
        refusal = {"detail": words_of, "state": "blocked", "row": 1, "reason": "May hold a secret"}
        page.route(f"**{LINK}", lambda route: route.fulfill(status=422, json=refusal))
        share(page).click()
        whole = "n => n.scrollWidth <= n.clientWidth && n.scrollHeight <= n.clientHeight"
        expect(said(page)).to_have_text(words_of)
        assert said(page).evaluate(whole)
        fits(page)
        # After a change the count line says it.
        key(page, "kits:name").fill("Team Kit")
        expect(room(page)).to_contain_text(words_of)
        assert room(page).evaluate(whole)
        fits(page)


def test_ten_quick_picks_send_one_export_request(page, demo):
    new_kit(page)
    sent = exports(page)
    page.evaluate(
        """() => {
          const cells = new Map();
          // A skill in two groups has two cells: one press for each skill.
          for (const cell of document.querySelectorAll("#main button.mirror-cell")) {
            if (!cells.has(cell.title)) cells.set(cell.title, cell);
          }
          for (const cell of [...cells.values()].slice(0, 10)) cell.click();
        }"""
    )
    expect(room(page)).to_contain_text(" of 10 included")
    page.wait_for_timeout(600)
    assert len(sent) == 1
    assert len(sent[0].post_data_json["items"]) == 10
    expect(in_kit(page)).to_have_text("10")


def test_a_rename_without_files_asks_nothing_and_with_files_asks_once(tab, tmp_path):
    build(tab, "review", PRIVATE_SKILL)
    sent = exports(tab)
    title = key(tab, "kits:name")
    title.fill("Team Kit")
    title.press("Tab")
    tab.wait_for_timeout(600)
    assert sent == []
    assert saved(tab, tmp_path / "a.json")[0] == "kitden-kit-team-kit.json"

    tab.get_by_role("switch", name="Include files").click()
    expect(room(tab)).to_have_text("2 of 2 included · 1 as files")
    assert [r.post_data_json["name"] for r in sent] == ["Team Kit"]
    title.fill("Second")
    title.press("Tab")
    expect(download(tab)).to_be_disabled()
    expect(download(tab)).to_be_enabled()
    tab.wait_for_timeout(600)
    assert [r.post_data_json["name"] for r in sent] == ["Team Kit", "Second"]
    name, text = saved(tab, tmp_path / "b.json")
    assert (name, json.loads(text)["name"]) == ("kitden-kit-second.json", "Second")


def test_a_refused_name_says_so_and_names_no_file(tab, tmp_path):
    build(tab, "review")
    title = key(tab, "kits:name")
    why = tab.locator("#main .kits-name-why")
    for name, said in (
        ("x" * 61, "This name cannot be used."),
        ("password=hunter2abc99", "This name may hold a secret."),
        ("", ""),
    ):
        title.fill(name)
        # The focus is still in the title.
        expect(why).to_have_text(said)
        # A refused name is not shared; no name is.
        (expect(share(tab)).to_be_disabled if said else expect(share(tab)).to_be_enabled)()
        assert saved(tab, tmp_path / "kit.json")[0] == "kitden-kit.json"
    title.fill("Good")
    expect(share(tab)).to_be_enabled()
    assert saved(tab, tmp_path / "kit.json")[0] == "kitden-kit-good.json"


def test_a_refused_name_sends_nothing_to_github(browser, linker):
    with refusing_tab(browser, linker) as (page, _):
        build(page, "review")
        links: list = []
        page.on("request", lambda r: r.url.endswith(LINK) and links.append(r))
        title = key(page, "kits:name")
        for name in ("x" * 61, "password=hunter2abc99"):
            title.fill(name)
            expect(share(page)).to_be_disabled()
            mouse_over(page, share(page))
            page.mouse.down()
            page.mouse.up()
            page.wait_for_timeout(300)
            assert links == [], "a click sent it"
            press(page, share(page))
            page.wait_for_timeout(300)
            assert links == [], "Enter sent it"
            assert linker.github.runs == []
        # The same press sends once the name can be used.
        title.fill("Good")
        expect(share(page)).to_be_enabled()
        with page.expect_response(lambda r: r.url.endswith(LINK)):
            press(page, share(page))
        assert len(links) == 1 and linker.github.names.count("create") == 1


def test_no_export_starts_during_a_rescan(tab):
    build(tab, "review")
    expect(download(tab)).to_be_enabled()
    sent = exports(tab)
    order: list[str] = []
    tab.on("requestfinished", lambda r: "/api/library-map" in r.url and order.append("rows"))
    tab.on("request", lambda r: r.url.endswith(EXPORT) and order.append("export"))
    held = hold(tab, "**/api/rescan")
    tab.locator("#rescan").click()
    wait_held(tab, held)
    expect(download(tab)).to_be_disabled()
    add(tab, PRIVATE_SKILL).click()
    tab.get_by_role("switch", name="Include files").click()
    tab.wait_for_timeout(800)
    assert sent == []
    expect(download(tab)).to_be_disabled()
    let_go(tab, "**/api/rescan", held)
    expect(download(tab)).to_be_enabled()
    expect(words(tab, PRIVATE_SKILL)).to_have_text("Files included · 1 file")
    tab.wait_for_timeout(600)
    assert len(sent) == 1 and sent[0].post_data_json["with_files"] is True
    assert order[0] == "rows" and order[-1] == "export"


def test_an_answer_from_before_a_scan_never_enables_download(tab):
    open_site(tab)
    key(tab, "kits:new").click()
    asked = hold(tab, f"**{EXPORT}")
    add(tab, "review").click()
    wait_held(tab, asked)
    scan = hold(tab, "**/api/rescan")
    tab.locator("#rescan").click()
    wait_held(tab, scan)
    with tab.expect_response(lambda r: r.url.endswith(EXPORT)):
        let_go(tab, f"**{EXPORT}", asked)
    tab.wait_for_timeout(300)
    expect(download(tab)).to_be_disabled()
    expect(room(tab)).to_have_text("")
    with tab.expect_response(lambda r: r.url.endswith(EXPORT)):
        let_go(tab, "**/api/rescan", scan)
    expect(download(tab)).to_be_enabled()


def stream(route, *events: str, retry: int = 600_000) -> None:
    """The page's event stream says these events, then breaks; the page opens it again after
    `retry` ms."""
    said = "".join(f"event: {event}\ndata: {{}}\n\n" for event in events)
    route.fulfill(
        status=200,
        headers={"Content-Type": "text/event-stream"},
        body=f"retry: {retry}\n: connected\n\n{said}",
    )


def held_stream(tab) -> list:
    """A Kit with review on a page whose event streams are all held: the test says what they do."""
    open_site(tab)
    events = hold(tab, "**/api/events")
    tab.reload()
    build(tab, "review")
    expect(download(tab)).to_be_enabled()
    wait_held(tab, events)
    return events


def test_a_read_from_before_a_scan_does_not_end_the_wait(tab):
    """The page's own read runs; a scan starts; the read ends. The Kit still waits: the read is
    of the setup before the scan."""
    events = held_stream(tab)
    reads = hold(tab, "**/api/overview*")
    tab.locator("#rescan").click()
    wait_held(tab, reads)
    stream(events.pop(), "rescan_started", retry=300)
    expect(tab.locator("#topbar")).to_have_class(re.compile(r"\bscanning\b"))
    expect(download(tab)).to_be_disabled()
    sent = exports(tab)
    # The read ends, and with it the page's read of its rows: the scan still runs.
    with tab.expect_response(lambda r: "/api/library-map" in r.url):
        let_go(tab, "**/api/overview*", reads)
    add(tab, "lint").click()
    tab.wait_for_timeout(800)
    assert sent == []
    expect(download(tab)).to_be_disabled()
    wait_held(tab, events)
    stream(events.pop(), "rescan_finished")
    expect(download(tab)).to_be_enabled()
    expect(room(tab)).to_have_text("1 of 2 included")


def test_a_read_that_starts_in_a_scan_does_not_end_the_wait(tab):
    """A scan runs, and the gateway's tools make the page read everything again meanwhile."""
    events = held_stream(tab)
    sent = exports(tab)
    with tab.expect_response(lambda r: "/api/library-map" in r.url):
        stream(events.pop(), "rescan_started", "gateway_tools", retry=300)
    tab.wait_for_timeout(800)
    assert sent == []
    expect(tab.locator("#topbar")).to_have_class(re.compile(r"\bscanning\b"))
    expect(download(tab)).to_be_disabled()
    wait_held(tab, events)
    stream(events.pop(), "rescan_finished")
    expect(download(tab)).to_be_enabled()
    expect(room(tab)).to_have_text("1 of 1 included")


def test_a_stream_that_breaks_in_a_scan_does_not_hold_the_kit(tab):
    events = held_stream(tab)
    stream(events.pop(), "rescan_started", retry=300)
    expect(download(tab)).to_be_disabled()
    wait_held(tab, events)
    # Open again: the end of the scan was said while nobody listened.
    stream(events.pop())
    expect(download(tab)).to_be_enabled()
    expect(room(tab)).to_have_text("1 of 1 included")


@pytest.mark.parametrize("broken", ["a break", "a hidden tab"])
def test_a_stream_opened_again_in_a_scan_keeps_the_kit_waiting(tab, sender, broken):
    """A scan this tab did not ask for still runs when its event stream opens again."""
    if broken == "a hidden tab":
        tab.clock.install()
        tab.reload()
    build(tab, "review")
    expect(download(tab)).to_be_enabled()
    state, events = sender.app.state.inventory, sender.app.state.events
    with slow_scans(sender) as (began, _):
        if broken == "a hidden tab":
            show_tab(tab, False)
            tab.clock.fast_forward(61_000)
        scan_elsewhere(sender)
        assert began.wait(15)
        if broken == "a break":
            expect(tab.locator("#topbar")).to_have_class(re.compile(r"\bscanning\b"))
            expect(download(tab)).to_be_disabled()
        sent = exports(tab)
        # The list and the map answer meanwhile, from the setup of before.
        with tab.expect_response(lambda r: "/api/library-map" in r.url):
            if broken == "a break":
                state.loop.call_soon_threadsafe(events.close)
            else:
                show_tab(tab, True)
        tab.wait_for_timeout(800)
        assert sent == []
        expect(download(tab)).to_be_disabled()
        expect(share(tab)).to_be_disabled()
        expect(room(tab)).to_have_text("")
    expect(download(tab)).to_be_enabled()
    expect(share(tab)).to_be_enabled()
    expect(room(tab)).to_have_text("1 of 1 included")
    assert len(sent) == 1


@pytest.mark.parametrize("body", ["no", '{"failed_at": null}'])
def test_a_failed_rescan_says_so(browser, sender, body):
    """Rescan is answered with an error that names no failed scan: the server had none."""
    failed = "The scan failed. Showing the setup from before."
    with kits_tab(browser, sender, refusals=(500,)) as page:
        build(page, "review")
        page.route(f"**{RESCAN}", lambda route: route.fulfill(status=500, body=body))
        page.locator("#rescan").click()
        expect(page.locator("#dock .toast")).to_contain_text(failed)
        expect(page.locator("#said")).to_have_text(failed)
        expect(download(page)).to_be_enabled()
        expect(room(page)).to_have_text("1 of 1 included")
        add(page, "lint").click()
        expect(room(page)).to_have_text("1 of 2 included")
        # A scan that works says nothing.
        page.unroute(f"**{RESCAN}")
        page.locator("#dock .toast").evaluate("node => node.remove()")
        with page.expect_response(lambda r: r.url.endswith(EXPORT)):
            page.locator("#rescan").click()
        expect(download(page)).to_be_enabled()
        expect(page.locator("#dock .toast")).to_have_count(0)


# Scans the page may not hear of -----------------------------------------------------------------


NEW_LINE = "A line written after the pick."


def show_tab(tab, now: bool) -> None:
    """The browser hides the tab, or shows it again."""
    tab.evaluate(
        """(now) => {
          Object.defineProperty(document, "hidden", { configurable: true, get: () => !now });
          document.dispatchEvent(new Event("visibilitychange"));
        }""",
        now,
    )


def wait_until(tab, true, why: str) -> None:
    for _ in range(200):
        if true():
            return
        tab.wait_for_timeout(100)
    raise AssertionError(why)


def hide_past_the_minute(tab, sender) -> None:
    """The tab is hidden so long that it lets its event stream go (`tab.clock` is installed)."""
    show_tab(tab, False)
    tab.clock.fast_forward(61_000)
    wait_until(tab, lambda: sender.app.state.events.count == 0, "the stream stays open")


def write_lint(sender) -> None:
    """lint's own text changes; the server sees it and scans."""
    skill = sender.home / ".claude/skills/lint/SKILL.md"
    skill.write_text(f"{skill.read_text()}\n{NEW_LINE}\n")


def scanned_lint(tab, sender) -> None:
    """The same, and that scan is over."""
    state = sender.app.state.inventory
    before = state.inventory
    write_lint(sender)
    wait_until(tab, lambda: state.inventory is not before and not state.rescanning, "no scan came")


@contextlib.contextmanager
def slow_scans(sender):
    """Each scan waits for `go` (60 seconds at most); `began` says that one runs."""
    state = sender.app.state.inventory
    real, began, go = state.build, threading.Event(), threading.Event()

    def slow(**options):
        began.set()
        go.wait(60)
        return real(**options)

    state.build = slow
    try:
        yield began, go
    finally:
        go.set()
        state.build = real


@contextlib.contextmanager
def broken_scans(sender):
    state = sender.app.state.inventory
    real = state.build

    def broken(**options):
        raise RuntimeError("no scan")

    state.build = broken
    try:
        yield
    finally:
        state.build = real


def scan_elsewhere(sender) -> None:
    """A scan no tab asked for."""
    state = sender.app.state.inventory
    state.loop.call_soon_threadsafe(state._scan_again)


def build_files(tab) -> None:
    """A Kit of review and lint, lint as files."""
    build(tab, "review", "lint")
    tab.get_by_role("switch", name="Include files").click()
    expect(room(tab)).to_have_text("2 of 2 included · 1 as files")
    expect(download(tab)).to_be_enabled()


def taken(tab) -> dict[str, list[str]]:
    """The text of each file the page saves ("download") or sends for a link ("link"). No link
    is made: the page's request ends here."""
    out: dict[str, list[str]] = {"download": [], "link": []}

    def sent(route) -> None:
        sent = route.request.post_data_json
        out["link"].append(sent["text"])
        kit = {
            "id": GIST_LINK.rpartition("/")[2],
            "link": GIST_LINK,
            "account": 1001,
            "name": sent["name"],
            "description": f"Kitden Kit: {sent['name']}" if sent["name"] else "Kitden Kit",
            "updated": "2026-12-25T10:00:00Z",
            "revision": "a" * 40,
            "rows": [
                {"row": n, "kind": "skill", "name": name, "files": []}
                for n, name in enumerate(("review", "lint"), 1)
            ],
        }
        route.fulfill(json=kit)

    tab.route(f"**{LINK}", sent)
    # The page saves a file by a click on a link of its own to the file's text.
    tab.expose_function("savedText", lambda text: out["download"].append(text))
    tab.evaluate(
        """() => {
          const make = URL.createObjectURL;
          URL.createObjectURL = (file) => { file.text().then(savedText); return make(file); };
        }"""
    )
    return out


def mouse_over(tab, node) -> None:
    """The mouse over the middle of `node`. The test presses by hand: Playwright's own click waits
    for a button that is off."""
    box = node.bounding_box()
    tab.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)


def button_for(tab, way: str):
    return download(tab) if way == "download" else share(tab)


def press_new(tab, way: str, out: dict) -> None:
    """A press now takes the file with lint's new text."""
    expect(room(tab)).to_have_text("2 of 2 included · 1 as files")
    expect(button_for(tab, way)).to_be_enabled()
    button_for(tab, way).click()
    wait_until(tab, lambda: out[way], "nothing was taken")
    assert len(out[way]) == 1 and NEW_LINE in out[way][0]


@pytest.mark.parametrize("way", ["download", "link"])
@pytest.mark.parametrize("away", ["a hidden tab", "a break"])
def test_the_first_press_after_a_return_never_takes_the_old_file(tab, sender, away, way):
    """A scan ran while the page had no event stream, and the focus stays in the name: the page
    draws nothing yet, but the file is old at once."""
    if away == "a hidden tab":
        tab.clock.install()
        tab.reload()
        build_files(tab)
        key(tab, "kits:name").focus()
        hide_past_the_minute(tab, sender)
        scanned_lint(tab, sender)
        out = taken(tab)
        show_tab(tab, True)
    else:
        events = held_stream(tab)
        add(tab, "lint").click()
        tab.get_by_role("switch", name="Include files").click()
        expect(room(tab)).to_have_text("2 of 2 included · 1 as files")
        key(tab, "kits:name").focus()
        out = taken(tab)
        stream(events.pop(), retry=300)
        wait_held(tab, events)
        scanned_lint(tab, sender)
        tab.unroute("**/api/events")
        events.pop().continue_()
        wait_until(tab, lambda: sender.app.state.events.count == 1, "the stream stays closed")
        tab.wait_for_timeout(300)
    expect(key(tab, "kits:name")).to_be_focused()
    mouse_over(tab, button_for(tab, way))
    tab.mouse.down()
    tab.mouse.up()
    tab.wait_for_timeout(500)
    assert out == {"download": [], "link": []}
    press_new(tab, way, out)


FAILED_SCAN = "The scan failed. Showing the setup from before."


def count_toasts(tab) -> None:
    tab.evaluate(
        """() => {
          window.toasts = 0;
          new MutationObserver((all) => {
            for (const one of all) window.toasts += one.addedNodes.length;
          }).observe(document.querySelector("#dock"), { childList: true });
        }"""
    )


def test_a_scan_that_fails_elsewhere_says_so_and_keeps_the_file_back(tab, sender):
    build_files(tab)
    out = taken(tab)
    count_toasts(tab)
    shown = details(tab, "lint")
    making = shown.get_by_role("progressbar", name="Making the Kit")
    with broken_scans(sender), tab.expect_response(lambda r: r.url.endswith(EXPORT)):
        scan_elsewhere(sender)
        expect(tab.locator("#dock .toast")).to_contain_text(FAILED_SCAN)
    tab.wait_for_timeout(500)
    for way in out:
        expect(button_for(tab, way)).to_be_disabled()
    # The words stay when the toast is gone, and nothing looks like a Kit being made.
    expect(tab.locator("#dock .toast")).to_have_count(0)
    expect(room(tab)).to_have_text(FAILED_SCAN)
    expect(shown).to_contain_text(FAILED_SCAN)
    expect(making).to_be_hidden()
    # The setup of before stays, and picks go on; a new answer lets nothing go.
    with tab.expect_response(lambda r: r.url.endswith(EXPORT)):
        add(tab, PRIVATE_SKILL).click()
    expect(room(tab)).to_have_text(FAILED_SCAN)
    expect(download(tab)).to_be_disabled()
    add(tab, PRIVATE_SKILL).click()
    # The next scan ends well.
    scanned_lint(tab, sender)
    press_new(tab, "download", out)
    expect(shown).to_contain_text("Files included · 1 file")
    expect(shown).not_to_contain_text(FAILED_SCAN)
    assert tab.evaluate("window.toasts") == 1


def test_each_tab_says_a_failed_scan_once(browser, sender):
    """The tab that pressed Rescan hears of it twice: in its answer and by the event."""
    with (
        kits_tab(browser, sender, refusals=(500,)) as page,
        kits_tab(browser, sender) as other,
    ):
        build(page, "review")
        for one in (page, other):
            count_toasts(one)
        with (
            broken_scans(sender),
            page.expect_response(lambda r: r.url.endswith(RESCAN)),
            page.expect_response(lambda r: r.url.endswith(EXPORT)),
        ):
            page.locator("#rescan").click()
        for one in (page, other):
            expect(one.locator("#dock .toast")).to_contain_text(FAILED_SCAN)
            one.wait_for_timeout(500)
            assert one.evaluate("window.toasts") == 1
        expect(download(page)).to_be_disabled()
        expect(share(page)).to_be_disabled()
        # A tab opened after it is told too: it shows the same setup.
        other.reload()
        expect(other.locator("#dock .toast")).to_contain_text(FAILED_SCAN)
        page.locator("#rescan").click()
        expect(download(page)).to_be_enabled()
        assert page.evaluate("window.toasts") == 1


@pytest.mark.parametrize("opens", ["in the scan", "after it", "before the late answer"])
def test_a_scan_the_stream_did_not_tell_of_keeps_the_file_back(tab, sender, opens):
    """The tab comes back in a scan, and its new event stream opens only later."""
    tab.clock.install()
    tab.reload()
    build_files(tab)
    out = taken(tab)
    hide_past_the_minute(tab, sender)
    state = sender.app.state.inventory
    answers: list = []

    def late(route) -> None:
        answers.append((route, route.fetch()))

    with slow_scans(sender) as (began, go):
        write_lint(sender)
        assert began.wait(15)
        events = hold(tab, "**/api/events")
        if opens == "before the late answer":
            tab.route(f"**{EXPORT}", late)
            show_tab(tab, True)
            wait_until(tab, lambda: answers, "the Kit was not asked for")
            tab.unroute(f"**{EXPORT}", late)
        else:
            with tab.expect_response(lambda r: r.url.endswith(EXPORT)):
                show_tab(tab, True)
        tab.wait_for_timeout(800)
        assert state.rescanning
        for way in out:
            expect(button_for(tab, way)).to_be_disabled()
        expect(room(tab)).to_have_text("")
        if opens == "in the scan":
            let_go(tab, "**/api/events", events)
            expect(tab.locator("#topbar")).to_have_class(re.compile(r"\bscanning\b"))
            expect(download(tab)).to_be_disabled()
        go.set()
        wait_until(tab, lambda: not state.rescanning, "the scan did not end")
    if opens != "in the scan":
        let_go(tab, "**/api/events", events)
        wait_until(tab, lambda: sender.app.state.events.count == 1, "the stream stays closed")
        tab.wait_for_timeout(300)
    # The page asked again when the stream opened: the late answer changes nothing.
    for route, response in answers:
        expect(download(tab)).to_be_enabled()
        route.fulfill(response=response)
        tab.wait_for_timeout(300)
    press_new(tab, "download", out)


@pytest.mark.parametrize("way", ["download", "link"])
def test_a_press_held_while_the_file_changes_takes_nothing(tab, sender, way):
    """The person has not seen the text that came under the press."""
    build_files(tab)
    out = taken(tab)
    mouse_over(tab, button_for(tab, way))
    tab.mouse.down()
    with tab.expect_response(lambda r: r.url.endswith(EXPORT)) as made:
        write_lint(sender)
    assert NEW_LINE in made.value.json()["kit"]
    expect(button_for(tab, way)).to_be_enabled()
    tab.mouse.up()
    tab.wait_for_timeout(500)
    assert out == {"download": [], "link": []}
    press_new(tab, way, out)


# Firefox says in the console that a stream ended for good (two lines); the others say nothing.
STREAM_ENDED = '[JavaScript Error: "Firefox can’t establish a connection to the server at'


def test_rescan_brings_the_file_back_when_the_stream_is_dead(browser, sender):
    """The stream ends for good in a scan: no event will say that the scan ended."""
    with kits_tab(browser, sender, says=(STREAM_ENDED, STREAM_ENDED)) as tab:
        events = held_stream(tab)
        stream(events.pop(), "rescan_started", retry=300)
        expect(download(tab)).to_be_disabled()
        wait_held(tab, events)
        # 204: the browser does not open the stream again.
        events.pop().fulfill(status=204)
        tab.wait_for_timeout(500)
        expect(download(tab)).to_be_disabled()
        tab.locator("#rescan").click()
        expect(download(tab)).to_be_enabled()
        expect(share(tab)).to_be_enabled()
        expect(room(tab)).to_have_text("1 of 1 included")
        expect(tab.locator("#topbar")).not_to_have_class(re.compile(r"\bscanning\b"))
        assert events == []


def test_a_press_on_a_rows_words_opens_details_when_a_read_begins_under_it(tab, sender):
    build(tab, "review", "lint")
    old = "Left out · Source unknown"
    lint = words(tab, "lint")
    expect(lint).to_have_text(old)
    with slow_scans(sender) as (began, _):
        # The end of the words: with none the button is narrow.
        box = lint.bounding_box()
        tab.mouse.move(box["x"] + box["width"] - 10, box["y"] + box["height"] / 2)
        tab.mouse.down()
        scan_elsewhere(sender)
        assert began.wait(15)
        expect(download(tab)).to_be_disabled()
        expect(lint).to_have_text("")
        expect(lint).to_have_attribute("tabindex", "-1")
        tab.mouse.up()
        shown = panel(tab)
        expect(shown.get_by_role("heading", name="lint", exact=True)).to_be_visible()
        expect(shown.get_by_role("progressbar", name="Making the Kit")).to_be_visible()
        expect(shown).not_to_contain_text(old)
        shown.get_by_role("button", name="Close").click()
        expect(shown).to_have_count(0)
        # A press that begins now is on no words.
        tab.mouse.move(box["x"] + 4, box["y"] + box["height"] / 2)
        tab.mouse.down()
        tab.mouse.up()
        tab.wait_for_timeout(300)
        expect(shown).to_have_count(0)
    expect(lint).to_have_text(old)
    lint.click()
    expect(shown).to_contain_text(old)


# What the console says of a request with no answer: the browser's line (Chromium only), then the
# page's error in the words of Chromium, WebKit and Firefox (which gives no words).
NO_ANSWER = (
    "Failed to load resource: net::ERR_FAILED",
    ("TypeError: Failed to fetch", "TypeError: Load failed", "JSHandle@object"),
)


def test_a_rescan_with_no_answer_does_not_hold_the_kit(browser, sender):
    """The request of the Rescan button fails; the page says so and reads the setup again."""
    with kits_tab(
        browser,
        sender,
        says=NO_ANSWER,
    ) as page:
        build(page, "review")
        expect(download(page)).to_be_enabled()
        page.route("**/api/rescan", lambda route: route.abort())
        page.evaluate(
            """() => {
              window.states = [];
              const line = document.querySelector("#scanned");
              new MutationObserver(() => window.states.push(line.textContent))
                .observe(line, { childList: true, characterData: true, subtree: true });
            }"""
        )
        with page.expect_request("**/api/rescan"):
            page.locator("#rescan").click()
        # The line says the error until the page draws again with its new rows.
        page.wait_for_function("() => window.states.includes('error')", timeout=15_000)
        expect(download(page)).to_be_enabled()
        expect(room(page)).to_have_text("1 of 1 included")
        key(page, "kits:back").click()
        expect(key(page, "kits:new")).to_be_enabled()


def test_a_failed_read_of_the_rows_keeps_the_kit_waiting_until_it_works(tab):
    build(tab, "review")
    sent = exports(tab)
    # A 200 that is not JSON: a refused read would be a console error, which fails the test.
    tab.route(LIST, lambda route: route.fulfill(body="no"))
    tab.locator("#rescan").click()
    expect(tab.locator("#main")).to_contain_text("Could not read the items.")
    tab.wait_for_timeout(600)
    assert sent == []
    tab.unroute(LIST)
    tab.locator("#main").get_by_role("button", name="Try again").click()
    expect(download(tab)).to_be_enabled()
    expect(room(tab)).to_have_text("1 of 1 included")
    assert len(sent) == 1


def test_a_scan_seen_from_another_page_lets_the_kit_go_on_its_return(tab):
    build(tab, "review")
    tab.get_by_role("link", name="Changes", exact=True).click()
    expect(tab.locator("#main h1")).to_have_text("Changes")
    with tab.expect_response(lambda r: "/api/overview" in r.url):
        tab.locator("#rescan").click()
    expect(tab.locator("#rescan")).not_to_have_attribute("data-working", "1")
    tab.get_by_role("link", name="Kits", exact=True).click()
    expect(download(tab)).to_be_enabled()
    expect(room(tab)).to_have_text("1 of 1 included")


def test_no_kit_starts_from_the_cards_of_before_a_scan(page, demo):
    open_kits(page).click()
    key(page, "kits:back").click()
    card = key(page, "kits:card:testing")
    card.click()
    clear = page.get_by_role("button", name="Clear and switch")
    expect(clear).to_be_visible()
    held = hold(page, "**/api/rescan")
    page.locator("#rescan").click()
    wait_held(page, held)
    # The Kit goes as asked; the card's own ids are of before the scan, so none starts.
    clear.click()
    expect(card).to_be_disabled()
    expect(key(page, "kits:resume")).to_have_count(0)
    press(page, card)
    press(page, key(page, "kits:new"))
    page.wait_for_timeout(300)
    expect(page.locator("#main h1")).to_have_text("Kits")
    let_go(page, "**/api/rescan", held)
    expect(card).to_be_enabled()
    card.click()
    expect(key(page, "kits:name")).to_have_value("Testing")


def test_a_direct_load_reads_the_items_once(page, demo):
    open_kits(page)
    reads: list[str] = []
    page.on("request", lambda r: "/api/library-map" in r.url and reads.append(r.url))
    page.reload()
    expect(key(page, "kits:card:ui-design")).to_be_enabled()
    expect(page.locator("#scanned")).not_to_contain_text("…")
    page.wait_for_timeout(500)
    assert len(reads) == 1


def test_a_picked_skill_that_is_gone_says_so(tab, sender):
    build(tab, "review", "lint", PRIVATE_SKILL)
    for name in ("lint", PRIVATE_SKILL):
        shutil.rmtree(sender.home / ".claude/skills" / name)
    tab.locator("#rescan").click()
    for name in ("lint", PRIVATE_SKILL):
        expect(words(tab, name)).to_have_text("Left out · Not in this project and client")
        expect(add(tab, name)).to_have_attribute("aria-pressed", "true")
        expect(tab.locator("#main span.mirror-cell", has_text=name)).to_have_count(0)
    # In its old place: between brandkit and review.
    names = tab.locator("#main button.mirror-cell").all_inner_texts()
    assert names.index("brandkit") < names.index("lint") < names.index("review")
    expect(in_kit(tab)).to_have_text("3")
    expect(download(tab)).to_be_enabled()
    add(tab, "lint").focus()
    tab.keyboard.press("Enter")
    # Nothing can put it back: its button goes, and the focus moves on to one that is there.
    expect(add(tab, "lint")).to_have_count(0)
    expect(in_kit(tab)).to_have_text("2")
    expect(tab.locator("#main button.mirror-cell:focus")).to_have_count(1)
    # The rest of the rows in, then all out: the pick with no row goes too.
    every = key(tab, "kits:all")
    every.click()
    expect(every).to_have_text("Clear selection")
    every.click()
    expect(in_kit(tab)).to_have_text("0")
    expect(cells(tab, True)).to_have_count(0)


def test_a_pick_that_can_no_longer_go_in_keeps_its_row_and_says_why(tab, sender):
    """A picked skill turned off since: its one row says so, not that it is not installed."""
    build(tab, "review", "lint")
    settings = sender.home / ".claude/settings.json"
    edit_json(settings, lambda d: d.update({"skillOverrides": {"lint": "off"}}))
    tab.locator("#rescan").click()
    main = tab.locator("#main")
    why = main.locator(".mirror-note", has_text="Turned off here")
    expect(why).to_be_visible()
    expect(main).not_to_contain_text("Not installed")
    expect(main.locator("span.mirror-cell", has_text="lint")).to_have_count(1)
    lint = add(tab, "lint")
    expect(lint).to_have_count(1)
    expect(lint).to_have_attribute("aria-pressed", "true")
    expect(room(tab)).to_have_text("1 of 2 included")
    expect(words(tab, "lint")).to_have_text("Left out · Source unknown")
    lint.focus()
    tab.keyboard.press("Enter")
    # An ordinary row again: nothing here can go in. The focus goes to the next one that can.
    expect(lint).to_have_count(0)
    expect(in_kit(tab)).to_have_text("1")
    expect(why).to_be_visible()
    expect(add(tab, "review")).to_be_focused()


def second_copy(tab, sender) -> str:
    """A Kit with the project's twocopy in; then a copy in the home folder hides that one. The id
    in the Kit."""
    files = {"SKILL.md": "---\nname: twocopy\ndescription: Two copies.\n---\n"}
    write_skill(sender.home / "work/website/.claude/skills/twocopy", files)
    open_site(tab)
    tab.locator("#rescan").click()
    build(tab, "twocopy")
    sent = exports(tab)
    write_skill(sender.home / ".claude/skills/twocopy", files)
    with tab.expect_response(lambda r: r.url.endswith(EXPORT)):
        tab.locator("#rescan").click()
    expect(room(tab)).not_to_have_text("")
    [old] = sent[-1].post_data_json["items"]
    return old


def test_a_pick_hidden_by_a_second_copy_stays_on_its_one_row(tab, sender):
    old = second_copy(tab, sender)
    main = tab.locator("#main")
    twocopy = add(tab, "twocopy")
    expect(twocopy).to_have_count(1)
    expect(main.locator("span.mirror-cell", has_text="twocopy")).to_have_count(1)
    expect(main).not_to_contain_text("Not installed")
    expect(twocopy).to_have_attribute("aria-pressed", "true")
    expect(in_kit(tab)).to_have_text("1")
    # The server's own words for the picked copy.
    expect(words(tab, "twocopy")).to_have_text(
        "Left out · Another copy with this name loads instead"
    )
    twocopy.click()
    expect(twocopy).to_have_attribute("aria-pressed", "false")
    expect(in_kit(tab)).to_have_text("0")
    # The plus puts in the copy that loads now, and only that one.
    with tab.expect_request(f"**{EXPORT}") as sent:
        twocopy.click()
    [now] = sent.value.post_data_json["items"]
    assert now != old
    expect(in_kit(tab)).to_have_text("1")


def rescan_in_place(page) -> None:
    """Rescan as from another tab: the focus stays where it is."""
    page.locator("#rescan").evaluate("node => node.click()")


def test_new_rows_after_a_read_keep_the_focus(tab, sender):
    build(tab, "review")
    plus = add(tab, "review")
    plus.evaluate("node => { node.dataset.flag = '1'; }")
    plus.focus()
    write_skill(
        sender.home / ".claude/skills/fresh-one",
        {"SKILL.md": "---\nname: fresh-one\ndescription: New.\n---\n"},
    )
    rescan_in_place(tab)
    expect(add(tab, "fresh-one")).to_be_visible()
    # Other rows: the grid was made again, and the focus came back by the row's key.
    expect(tab.locator("#main [data-flag]")).to_have_count(0)
    expect(plus).to_be_focused()


def kept_kit(page, *names: str) -> None:
    """A New Kit on website whose base holds the skills `names`, each kept as files. Nothing on the
    page sets a base yet: the page's own Kit is caught as it is made, and its session is used."""
    page.add_init_script(
        """const assign = Object.assign;
        Object.assign = (to, ...from) => {
          const made = assign(to, ...from);
          if (made?.session?.adopt) window.madeKit = made;
          return made;
        };"""
    )
    page.reload()
    open_site(page)
    key(page, "kits:new").click()
    file = {"path": "SKILL.md", "size": 5, "text": "kept\n"}
    rows = [
        {"row": n, "kind": "skill", "name": name, "files": [file]}
        for n, name in enumerate(names, 1)
    ]
    page.evaluate("rows => madeKit.session.adopt({ text: 'BASE', rows, name: 'Kept' })", rows)
    expect(in_kit(page)).to_have_text(str(len(names)))


@pytest.mark.parametrize("part", ["row", "more"])
@pytest.mark.parametrize("move", ["gone", "second copy", "installed"])
def test_a_kept_item_that_moves_in_a_read_keeps_the_focus(tab, sender, move, part):
    name = "fresh-one" if move == "installed" else "lint"
    kept_kit(tab, name)
    cell = tab.locator('#main [data-focus^="kits:row:"][aria-pressed="true"]')
    apart = f"kits:{part}:kept:skill:{name}"
    here = tab.locator(f'#main [data-focus^="kits:{part}:other:"]', has_text="Kept as shared")
    if part == "row":
        here = tab.locator('#main [data-focus^="kits:row:other:"][aria-pressed="true"]')
    before, after = (key(tab, apart), here) if move == "installed" else (here, key(tab, apart))
    expect(before).to_have_count(1)
    before.focus()
    if move == "gone":
        shutil.rmtree(sender.home / ".claude/skills/lint")
    elif move == "installed":
        write_skill(
            sender.home / ".claude/skills/fresh-one",
            {"SKILL.md": "---\nname: fresh-one\ndescription: New.\n---\n"},
        )
    else:

        def twice(route):
            """lint once more, as another skill of this computer that can be picked."""
            found = route.fetch().json()
            for group in found["groups"]:
                for item in [i for i in group["items"] if i["name"] == "lint"]:
                    other = json.loads(json.dumps(item)) | {"id": "another-lint"}
                    if "kit" in other:
                        other["kit"]["claude_code"] = {"id": "0" * 16}
                        other["items"]["claude_code"] = ["0" * 16]
                    group["items"].append(other)
            route.fulfill(json=found)

        for url in (LIST, MAP):
            tab.route(url, twice)
    rescan_in_place(tab)
    expect(after).to_have_count(1)
    expect(before).to_have_count(0)
    expect(cell).to_have_count(1)
    expect(after).to_be_focused()


def test_details_of_a_kept_item_that_moves_close_to_its_new_place(tab, sender):
    kept_kit(tab, "lint")
    words(tab, "lint").click()
    close = panel(tab).get_by_role("button", name="Close")
    close.focus()
    shutil.rmtree(sender.home / ".claude/skills/lint")
    rescan_in_place(tab)
    more = key(tab, "kits:more:kept:skill:lint")
    expect(more).to_be_visible()
    expect(close).to_be_focused()
    tab.keyboard.press("Enter")
    expect(more).to_be_focused()


def test_details_of_a_pick_that_goes_back_give_the_focus_to_its_row(browser, linker):
    with clipboard_tab(browser, linker.url) as page:
        lint_shared(page)
        details(page, "lint").get_by_role("button", name="Close").focus()
        shutil.rmtree(linker.home / ".claude/skills/lint")
        rescan_in_place(page)
        expect(panel(page)).to_have_count(0)
        expect(key(page, "kits:more:kept:skill:lint")).to_be_focused()


FOCUS_LOG = """() => {
  window.focused = [];
  const add = ({ target }) => window.focused.push(target.dataset.focus || target.tagName);
  document.addEventListener("focusin", add);
}"""


def test_a_kept_item_beside_a_new_pick_moves_the_focus_once(tab, sender):
    """Its old row still stands, for this computer's copy: the focus never goes there. The pick
    comes through the session: no press adds it while the kept item is on that row (a press there
    takes the kept one out, and the group's button and Select all pass that row by)."""
    kept_kit(tab, "lint")
    here = tab.locator('#main [data-focus^="kits:row:other:"][aria-pressed="true"]')
    here.focus()
    tab.evaluate(FOCUS_LOG)
    # This computer's lint too: the kept one stands apart.
    tab.evaluate(
        """async () => {
          const id = madeKit.drawn.flatMap((g) => g.rows).find((r) => r.name === "lint").id;
          madeKit.session.addMany([{ id, kind: "skill", name: "lint" }]);
        }"""
    )
    apart = "kits:row:kept:skill:lint"
    expect(key(tab, apart)).to_be_focused()
    assert tab.evaluate("window.focused") == [apart]


@pytest.mark.parametrize("part", ["row", "more", "let go beside"])
def test_a_mouse_held_through_a_read_keeps_the_focus(tab, sender, part):
    kept_kit(tab, "lint")
    here = tab.locator('#main [data-focus^="kits:row:other:"][aria-pressed="true"]')
    pressed = words(tab, "lint") if part == "more" else here
    mouse_over(tab, pressed)
    tab.mouse.down()
    pressed.focus()  # a mouse press takes the focus off a button in WebKit, as in Safari
    shutil.rmtree(sender.home / ".claude/skills/lint")
    with tab.expect_response(MAP):
        rescan_in_place(tab)
    tab.wait_for_timeout(500)
    if part == "let go beside":
        tab.mouse.move(5, 5)
    tab.mouse.up()
    apart = key(tab, "kits:row:kept:skill:lint")
    expect(apart).to_have_attribute("aria-pressed", str(part != "row").lower())
    if part != "more":
        expect(apart).to_be_focused()
    else:
        panel(tab).get_by_role("button", name="Close").click()
        expect(key(tab, "kits:more:kept:skill:lint")).to_be_focused()


def test_a_groups_button_with_nothing_left_gives_the_focus_to_the_way_back(tab):
    """Every skill of the group is kept, and this computer's lint is picked beside its own."""
    open_site(tab)
    key(tab, "kits:new").click()
    skills = tab.locator('#main [data-focus^="kits:row:other:"] > .cut').all_text_contents()
    kept_kit(tab, *skills)
    # The kept item out, this computer's copy in, and the kept item in again.
    press(tab, add(tab, "lint"))
    press(tab, add(tab, "lint"))
    kept = key(tab, "kits:row:kept:skill:lint")
    press(tab, kept)
    expect(kept).to_have_attribute("aria-pressed", "true")
    group = key(tab, "kits:group:other")
    press(tab, group)
    expect(kept).to_have_count(0)
    expect(group).to_be_hidden()
    expect(key(tab, "kits:back")).to_be_focused()


def test_a_held_row_taken_out_keeps_the_focus_after_a_read(tab, sender):
    second_copy(tab, sender)
    twocopy = add(tab, "twocopy")
    press(tab, twocopy)
    expect(twocopy).to_have_attribute("aria-pressed", "false")
    twocopy.evaluate("node => { node.dataset.flag = '1'; }")
    write_skill(
        sender.home / ".claude/skills/fresh-one",
        {"SKILL.md": "---\nname: fresh-one\ndescription: New.\n---\n"},
    )
    rescan_in_place(tab)
    expect(add(tab, "fresh-one")).to_be_visible()
    expect(tab.locator("#main [data-flag]")).to_have_count(0)
    expect(twocopy).to_be_focused()


def test_all_presses_count_a_pick_hidden_by_a_second_copy_once(tab, sender):
    old = second_copy(tab, sender)
    every = key(tab, "kits:all")
    with tab.expect_request(f"**{EXPORT}") as sent:
        every.click()
    expect(every).to_have_text("Clear selection")
    items = sent.value.post_data_json["items"]
    assert old in items
    expect(add(tab, "twocopy")).to_have_count(1)
    pressed = cells(tab, True).count()
    assert len(items) == len(set(items)) == pressed == cells(tab).count()
    expect(in_kit(tab)).to_have_text(str(pressed))
    every.click()
    expect(in_kit(tab)).to_have_text("0")
    expect(cells(tab, True)).to_have_count(0)


def test_an_answer_keeps_focus_and_a_name_being_typed(tab):
    open_site(tab)
    key(tab, "kits:new").click()
    held = hold(tab, f"**{EXPORT}")
    add(tab, "review").click()
    wait_held(tab, held)
    title = key(tab, "kits:name")
    title.focus()
    title.evaluate("n => n.setSelectionRange(n.value.length, n.value.length)")
    tab.keyboard.type("abc")
    # Typing asks again: the late answer to the first request changes nothing.
    with tab.expect_response(lambda r: r.url.endswith(EXPORT)):
        held.pop(0).continue_()
    wait_held(tab, held)
    expect(room(tab)).to_have_text("")
    expect(title).to_have_value("abc")
    expect(title).to_be_focused()
    assert held[-1].request.post_data_json["name"] == "abc"
    let_go(tab, f"**{EXPORT}", held)
    expect(room(tab)).to_have_text("1 of 1 included")
    expect(title).to_have_value("abc")
    expect(title).to_be_focused()


def test_letters_typed_slowly_ask_once_with_the_whole_name(tab):
    """Each letter comes before the wait of 300 ms ends, and starts it again. The page's clock
    stands still but for run_for, so a slow machine changes nothing."""
    tab.clock.install()
    tab.reload()
    build(tab, PRIVATE_SKILL)
    tab.get_by_role("switch", name="Include files").click()
    expect(room(tab)).to_have_text("1 of 1 included · 1 as files")
    sent = exports(tab)
    key(tab, "kits:name").focus()
    tab.clock.pause_at(tab.evaluate("Date.now()") + 1000)
    for letter in "abc":
        tab.keyboard.type(letter)
        tab.clock.run_for(200)
    assert sent == []
    with tab.expect_request(lambda r: r.url.endswith(EXPORT)):
        tab.clock.run_for(100)
    tab.clock.resume()
    expect(room(tab)).to_have_text("1 of 1 included · 1 as files")
    assert [r.post_data_json["name"] for r in sent] == ["abc"]


def test_a_failed_export_offers_try_again_and_a_lost_place_only_clear(browser, sender):
    with kits_tab(browser, sender, (500, 404)) as page:
        open_site(page)
        key(page, "kits:new").click()
        asks = page.locator("#main .kit-foot-asks")
        page.route(
            f"**{EXPORT}", lambda r: r.fulfill(status=500, json={"detail": "It did not work."})
        )
        add(page, "review").click()
        expect(asks).to_contain_text("It did not work.")
        expect(download(page)).to_be_disabled()
        page.unroute(f"**{EXPORT}")
        press(page, key(page, "kits:again"))
        expect(room(page)).to_have_text("1 of 1 included")
        expect(asks).to_be_hidden()
        expect(download(page)).to_be_focused()

        page.route(f"**{EXPORT}", lambda r: r.fulfill(status=404, json={"detail": "Not here."}))
        add(page, "lint").click()
        expect(asks).to_contain_text("Not here.")
        foot = page.locator("#main .kit-build-foot")
        expect(foot.get_by_role("button")).to_have_text(["Clear Kit"])
        foot.get_by_role("button", name="Clear Kit").click()
        expect(key(page, "kits:new")).to_be_visible()
        expect(key(page, "kits:resume")).to_have_count(0)


def test_presses_while_an_answer_is_out_end_in_the_last_state(tab):
    open_site(tab)
    key(tab, "kits:new").click()
    sent = exports(tab)
    held = hold(tab, f"**{EXPORT}")
    add(tab, "review").click()
    wait_held(tab, held)
    lint = add(tab, "lint")
    for _ in range(3):
        lint.click()
    expect(lint).to_have_attribute("aria-pressed", "true")
    first = held.pop()

    wait_held(tab, held)
    # The first answer comes while the second is out. It is of the Kit without lint: it says
    # nothing.
    with tab.expect_response(lambda r: r.url.endswith(EXPORT)):
        first.continue_()
    tab.wait_for_timeout(300)
    for name in ("review", "lint"):
        expect(words(tab, name)).to_have_text("")
    expect(room(tab)).to_have_text("")
    expect(download(tab)).to_be_disabled()
    let_go(tab, f"**{EXPORT}", held)
    expect(room(tab)).to_have_text("1 of 2 included")
    expect(words(tab, "lint")).to_have_text("Left out · Source unknown")
    tab.wait_for_timeout(600)
    assert [len(r.post_data_json["items"]) for r in sent] == [1, 2]
    expect(in_kit(tab)).to_have_text("2")


def test_the_demo_builds_a_kit_and_offers_no_github_button(page, demo, tmp_path):
    open_kits(page)
    page.locator("#main").get_by_role("group", name="Client").get_by_role(
        "button", name="Cursor"
    ).click()
    key(page, "kits:new").click()
    for name in ("code-review", "ui-polish"):
        add(page, name).click()
    expect(room(page)).to_have_text("1 of 2 included")
    expect(words(page, "ui-polish")).to_have_text("Left out · Source unknown")
    expect(key(page, "kits:github")).to_be_hidden()
    # Nor the catalog, which the demo cannot read.
    shown = details(page, "ui-polish")
    expect(shown).to_contain_text("Left out · Source unknown")
    expect(shown).to_contain_text("Kitden hasn't matched this item to a public source.")
    expect(shown.get_by_role("button", name="Choose a public copy…")).to_have_count(0)
    expect(copy_button(page, "ui-polish")).to_have_count(0)
    expect_mark(page, "ui-polish", "warning")
    _, text = saved(page, tmp_path / "kit.json")
    assert parse_kit(text).items == (KitSkill(*PUBLIC_SKILL),)


LINK_FACT = "Sends the Kit name and contents to GitHub. Anyone with the link can read them."


def slow_start(page) -> list:
    """The tab starts again; its read of whether this is the demo is held."""
    held = hold(page, "**/api/about")
    page.reload()
    wait_held(page, held)
    return held


def end_start(page, held: list, end: str) -> None:
    """That read answers, or fails, which is taken as no demo."""
    if end == "read":
        let_go(page, "**/api/about", held)
    else:
        held[0].fulfill(status=500, json={})


def test_a_demo_that_answers_late_shows_no_share_link(page, demo):
    held = slow_start(page)
    open_kits(page)
    page.locator("#main").get_by_role("group", name="Client").get_by_role(
        "button", name="Cursor"
    ).click()
    key(page, "kits:new").click()
    add(page, "code-review").click()
    for answered in (False, True):
        if answered:
            end_start(page, held, "read")
            expect(page.locator(".brand")).to_contain_text("Demo")
            page.wait_for_timeout(300)
        expect(download(page)).to_be_enabled()
        expect(share(page)).to_be_hidden()
        expect(page.get_by_text(LINK_FACT)).to_be_hidden()


@pytest.mark.parametrize("end", ["read", "fail"])
def test_share_link_comes_with_a_late_start(browser, sender, end):
    with refusing_tab(browser, sender) as (page, _):
        held = slow_start(page)
        build(page, "review")
        expect(download(page)).to_be_enabled()
        expect(share(page)).to_be_hidden()
        download(page).focus()
        end_start(page, held, end)
        expect(share(page)).to_be_enabled()
        expect(page.get_by_text(LINK_FACT)).to_be_visible()
        expect(download(page)).to_be_focused()


class TestPastFifty:
    """51 skills of one kind: more than a Kit holds."""

    @pytest.fixture
    def before_start(self):
        def add_skills(home) -> None:
            for number in range(51):
                name = f"unit-testing-{number:02}"
                skill = home / ".claude/skills" / name / "SKILL.md"
                skill.parent.mkdir(parents=True, exist_ok=True)
                skill.write_text(f"---\nname: {name}\ndescription: Unit testing.\n---\n")

        return add_skills

    def test_past_fifty_a_bulk_press_adds_none(self, page, demo):
        page.evaluate(f"location.hash = '#kits?project={project_id(page, 'atlas')}'")
        card = key(page, "kits:card:testing")
        expect(card).to_have_text("Testing51 skills")
        card.click()
        empty = "0 selected. Choose up to 50 more."
        expect(room(page)).to_have_text(empty)
        expect(cells(page, True)).to_have_count(0)

        # A press that works takes the words away; a bulk press past the limit brings them back.
        first = add(page, "unit-testing-00")
        first.click()
        expect(room(page)).not_to_contain_text("selected")
        first.click()
        for bulk in ("kits:all", "kits:group:testing"):
            key(page, bulk).click()
            expect(room(page)).to_have_text(empty)
            expect(in_kit(page)).to_have_text("0")
            first.click()
            expect(room(page)).not_to_contain_text("selected")
            first.click()

        page.evaluate(
            """() => {
              for (let n = 0; n < 50; n++) {
                const name = `unit-testing-${String(n).padStart(2, "0")}`;
                document.querySelector(`#main [aria-label="Add ${name} to Kit"]`).click();
              }
            }"""
        )
        expect(in_kit(page)).to_have_text("50")
        last = add(page, "unit-testing-50")
        last.click()
        full = "50 selected, the most a Kit holds."
        expect(room(page)).to_have_text(full)
        expect(room(page)).to_be_in_viewport()
        # The line says it once by itself; the same words again go to the page's own live line.
        expect(page.locator("#said")).not_to_have_text(full)
        last.click()
        expect(page.locator("#said")).to_have_text(full)
        expect(room(page)).to_have_text(full)
        expect(last).to_have_attribute("aria-pressed", "false")
        expect(in_kit(page)).to_have_text("50")
        first.click()
        expect(room(page)).not_to_contain_text("selected")

    def test_include_files_takes_the_words_of_a_refused_press_away(self, page, demo):
        page.evaluate(f"location.hash = '#kits?project={project_id(page, 'atlas')}'")
        expect(page.locator("#scanned")).not_to_contain_text("…")
        key(page, "kits:new").click()
        add(page, "unit-testing-00").click()
        expect(room(page)).to_have_text("0 of 1 included")
        key(page, "kits:group:testing").click()
        expect(room(page)).to_have_text("1 selected. Choose up to 49 more.")
        page.get_by_role("switch", name="Include files").click()
        expect(room(page)).to_have_text("1 of 1 included · 1 as files")


# A narrow window, keys and reduced motion ---------------------------------------------------------


WIDTHS = (390, 520, 1024, 1280)
# As long as a Kit's name and a skill's may be here.
LONG = "a-very-long-name-of-a-unit-testing-skill-that-does-not-fit-x"

# Whether nothing lies over the middle of the focused control and its lowest line.
CLEAR = """() => {
  const node = document.activeElement;
  const box = node.getBoundingClientRect();
  return [box.top + 1, box.top + box.height / 2, box.bottom - 1].every((y) =>
    node.contains(document.elementFromPoint(box.left + box.width / 2, y)));
}"""


def scroll_stays_over_a_scan(page) -> None:
    """The keys are on a row and the page is scrolled away from it; a scan's end draws the page
    again and gives the row its focus back, and the scroll stays."""
    page.keyboard.press(tab_key(page))
    page.keyboard.press(tab_key(page))
    assert page.evaluate("document.activeElement.matches('#main .mirror :focus-visible')")
    content = page.locator("#content")
    far = content.evaluate("n => { n.scrollTop = n.scrollHeight / 2; return n.scrollTop; }")
    assert not page.evaluate(CLEAR)
    page.evaluate(
        """() => {
          window.had = document.activeElement.dataset.focus;
          window.back = 0;
          document.addEventListener("focusin", (event) => {
            if (event.target.dataset.focus === window.had) window.back++;
          });
          document.querySelector("#rescan").click();
        }"""
    )
    page.wait_for_function("() => window.back > 0", timeout=15_000)
    expect(page.locator("#topbar")).not_to_have_class(re.compile(r"\bscanning\b"))
    page.wait_for_timeout(800)
    assert page.evaluate("document.activeElement.dataset.focus === window.had")
    assert content.evaluate("n => n.scrollTop") == far


def skills_before_start(names):
    def add_skills(home) -> None:
        for name in names:
            write_skill(
                home / ".claude/skills" / name,
                {"SKILL.md": f"---\nname: {name}\ndescription: Unit testing.\n---\n"},
            )

    return add_skills


def fits(page) -> None:
    wide, room_for = page.locator("#content").evaluate("n => [n.scrollWidth, n.clientWidth]")
    assert wide <= room_for


class TestLongName:
    @pytest.fixture
    def before_start(self):
        return skills_before_start([LONG])

    def test_no_sideways_scroll(self, page, demo):
        assert len(LONG) == 60
        page.evaluate(f"location.hash = '#kits?project={project_id(page, 'atlas')}'")
        card = key(page, "kits:card:testing")
        expect(card).to_be_enabled()
        for width in WIDTHS:
            page.set_viewport_size({"width": width, "height": 800})
            fits(page)
        card.click()
        plus = add(page, LONG)
        expect(plus).to_have_attribute("aria-pressed", "true")
        expect(plus).to_have_attribute("title", LONG)
        key(page, "kits:name").fill(LONG)
        expect(words(page, LONG)).not_to_have_text("")
        for width in WIDTHS:
            page.set_viewport_size({"width": width, "height": 800})
            fits(page)


class TestLongList:
    @pytest.fixture
    def before_start(self):
        return skills_before_start([f"unit-testing-{number:02}" for number in range(40)])

    @pytest.mark.parametrize("width", [390, 1280])
    def test_the_foot_stays_in_view_in_a_long_list(self, page, demo, width):
        page.set_viewport_size({"width": width, "height": 800})
        page.evaluate(f"location.hash = '#kits?project={project_id(page, 'atlas')}'")
        card = key(page, "kits:card:testing")
        expect(card).to_be_enabled()
        card.click()
        expect(room(page)).to_have_text("0 of 40 included")
        content = page.locator("#content")
        assert content.evaluate("n => n.scrollHeight > 2 * n.clientHeight")
        for end in (0, 1):
            content.evaluate("(n, end) => { n.scrollTop = end * n.scrollHeight; }", end)
            expect(download(page)).to_be_in_viewport(ratio=1)
        # A row reached by Tab, down or up, is never under the foot or the top bar.
        content.evaluate("n => { n.scrollTop = 0; }")
        cells(page).first.focus()
        for back in ("", "Shift+"):
            for _ in range(30):
                page.keyboard.press(back + tab_key(page))
                assert page.evaluate(CLEAR), page.evaluate("document.activeElement.outerHTML")

    def test_a_scan_keeps_the_scroll_away_from_the_row_in_focus(self, page, demo):
        page.evaluate(f"location.hash = '#kits?project={project_id(page, 'atlas')}'")
        card = key(page, "kits:card:testing")
        expect(card).to_be_enabled()
        card.click()
        expect(room(page)).to_have_text("0 of 40 included")
        cells(page).first.focus()
        scroll_stays_over_a_scan(page)


class TestPageEnd:
    @pytest.fixture
    def before_start(self):
        return skills_before_start([f"unit-testing-{number:02}" for number in range(40)])

    def test_a_press_at_the_pages_end_counts_as_a_toast_goes(self, page, demo):
        """The page's end keeps room for the toast; that room goes with it."""
        page.evaluate(f"location.hash = '#kits?project={project_id(page, 'atlas')}'")
        key(page, "kits:new").click()
        expect(in_kit(page)).to_have_text("0")
        page.evaluate("async () => (await import('/static/js/toast.js')).toast('Applied a change')")
        toast = page.locator("#dock .toast")
        expect(toast).to_be_visible()
        page.locator("#content").evaluate("n => { n.scrollTop = n.scrollHeight; }")
        plus = cells(page).last
        box = plus.bounding_box()
        page.mouse.move(box["x"] + box["width"] / 2, box["y"] + 4)
        page.mouse.down()
        expect(toast).to_be_visible()
        expect(toast).to_have_count(0)
        page.wait_for_timeout(400)
        page.mouse.up()
        expect(plus).to_have_attribute("aria-pressed", "true")


def test_keys_only_build_and_download(tab, tmp_path):
    open_site(tab)
    tab.locator('.nav [data-view="overview"]').click()
    expect(tab.locator("#main h1")).to_have_text("Overview")

    def go(name: str) -> None:
        tab_to(tab, f"a.dataset.focus === '{name}'")

    tab_to(tab, "a.dataset.view === 'kits'")
    tab.keyboard.press("Enter")
    expect(tab.locator("#main .kit-card:not([aria-disabled])")).not_to_have_count(0)
    go("kits:new")
    tab.keyboard.press("Enter")
    expect(key(tab, "kits:back")).to_be_focused()
    for name in ("review", PRIVATE_SKILL):
        tab_to(tab, f"a.getAttribute('aria-label') === 'Add {name} to Kit'")
        tab.keyboard.press("Enter")
        expect(add(tab, name)).to_have_attribute("aria-pressed", "true")
        expect(add(tab, name)).to_be_focused()
    expect(words(tab, PRIVATE_SKILL)).to_have_text("Left out · Source unknown")
    expect(add(tab, PRIVATE_SKILL)).to_be_focused()
    # The next stop is the row's words: they open its Details, and Escape gives the focus back.
    tab.keyboard.press(tab_key(tab))
    row = words(tab, PRIVATE_SKILL)
    expect(row).to_be_focused()
    tab.keyboard.press("Enter")
    expect(panel(tab).get_by_role("heading", name=PRIVATE_SKILL, exact=True)).to_be_visible()
    tab.keyboard.press("Escape")
    expect(tab.locator("#drawer.open")).to_have_count(0)
    expect(row).to_be_focused()
    go("kits:files")
    tab.keyboard.press("Enter")
    expect(room(tab)).to_have_text("2 of 2 included · 1 as files")
    go("kits:download")
    with tab.expect_download() as saving:
        tab.keyboard.press("Enter")
    saving.value.save_as(tmp_path / "kit.json")
    kit = json.loads((tmp_path / "kit.json").read_text())
    assert [i["name"] for i in kit["kit"]["items"]] == ["review"]
    assert [s["name"] for s in kit["skills"]] == [PRIVATE_SKILL]
    expect(download(tab)).to_be_focused()


def test_reduced_motion_changes_at_once(page, demo):
    page.emulate_media(reduced_motion="reduce")
    new_kit(page)
    page.wait_for_function("() => document.getAnimations().length === 0", timeout=15_000)
    hold(page, f"**{EXPORT}")
    plus = add(page, "design-tokens")
    plus.focus()
    running = plus.evaluate(
        """async (node) => {
          const seen = [];
          const name = (one) => one.transitionProperty || one.animationName || "script";
          const look = () => document.getAnimations().forEach((one) => seen.push(
            `${name(one)} on ${one.effect.target.getAttribute("class")}`));
          node.click();
          look();
          // Styles set late (the answer's words, a turned-on button) must not move either.
          for (let n = 0; n < 5; n++) {
            await new Promise(requestAnimationFrame);
            look();
          }
          return seen;
        }"""
    )
    assert running == []
    expect(in_kit(page)).to_have_text("1")
    shaft = plus.locator("xpath=preceding-sibling::*[1]").locator("path").first
    expect(shaft).to_have_css("opacity", "0")


def boxes(page, *names: str) -> list[dict]:
    return [key(page, f"kits:{name}").bounding_box() for name in names]


def test_the_foot_has_two_rows_in_a_narrow_window(tab):
    tab.set_viewport_size({"width": 390, "height": 844})
    build(tab, "review", PRIVATE_SKILL)
    line = room(tab).bounding_box()
    every, files, link, save = boxes(tab, "all", "files", "link", "download")

    def middle(box) -> float:
        return box["y"] + box["height"] / 2

    assert abs(middle(line) - middle(every)) <= 1 and line["x"] < every["x"]
    assert max(middle(b) for b in (files, link, save)) - middle(files) <= 1
    assert line["y"] + line["height"] <= link["y"]
    assert files["x"] < link["x"] < save["x"]
    # One line of words, and the buttons on the right edge of the rows.
    assert line["height"] < 24
    grid = tab.locator("#main .kit-mirror").bounding_box()
    assert abs(save["x"] + save["width"] - grid["x"] - grid["width"]) <= 1


def target_height(node) -> int:
    """How many pixels, down the middle of `node`, take its press."""
    return node.evaluate(
        """(node) => {
          const box = node.getBoundingClientRect();
          const x = box.left + box.width / 2;
          let count = 0;
          for (let y = box.top - 20.5; y < box.bottom + 20; y++) {
            if (node.contains(document.elementFromPoint(x, y))) count += 1;
          }
          return count;
        }"""
    )


def apart(one: dict, other: dict) -> bool:
    """Whether two boxes share no point."""
    return (
        one["x"] + one["width"] <= other["x"]
        or other["x"] + other["width"] <= one["x"]
        or one["y"] + one["height"] <= other["y"]
        or other["y"] + other["height"] <= one["y"]
    )


@pytest.mark.parametrize("width", [390, 1280])
def test_what_stands_under_a_row_takes_a_press_of_24_px(tab, width):
    tab.set_viewport_size({"width": width, "height": 844})
    build(tab, "review", PRIVATE_SKILL)
    row, direct = words(tab, PRIVATE_SKILL), copy_button(tab, PRIVATE_SKILL)
    expect(row).to_have_text("Left out · Source unknown")
    row.evaluate("node => node.scrollIntoView({ block: 'center' })")
    first, second = (add(tab, name).bounding_box() for name in ("review", "shared-style"))
    assert second["y"] - first["y"] == 62
    assert target_height(row) >= 24 and target_height(direct) >= 24
    assert apart(row.bounding_box(), direct.bounding_box())
    # Its words are whole.
    assert direct.evaluate("n => n.scrollWidth <= n.clientWidth")
    assert direct.bounding_box()["x"] >= 0


def test_a_held_row_keeps_a_line_for_its_button_in_a_narrow_window(tab, sender):
    """Its own reason stands on the left and the server's on the right, so the button is under
    them; its line is there before the answer and after the pick is another one."""
    tab.set_viewport_size({"width": 390, "height": 844})
    build(tab, "review", PRIVATE_SKILL)
    settings = sender.home / ".claude/settings.json"
    edit_json(settings, lambda d: d.update({"skillOverrides": {PRIVATE_SKILL: "off"}}))
    held = hold(tab, f"**{EXPORT}")
    tab.locator("#rescan").click()
    wait_held(tab, held)
    why = tab.locator("#main .mirror-note", has_text="Turned off here")
    expect(why).to_be_visible()
    row, direct = words(tab, PRIVATE_SKILL), copy_button(tab, PRIVATE_SKILL)
    expect(direct).to_have_count(0)
    # The rows were made again: what was left out before has no check meanwhile.
    expect_mark(tab, PRIVATE_SKILL, "arrow")
    below = add(tab, "site-style")
    top = below.evaluate("n => n.offsetTop")
    let_go(tab, f"**{EXPORT}", held)
    expect(direct).to_be_visible()
    expect(row).to_have_text("Left out · Source unknown")
    assert below.evaluate("n => n.offsetTop") == top
    row.evaluate("node => node.scrollIntoView({ block: 'center' })")
    assert target_height(row) >= 24 and target_height(direct) >= 24
    places = [node.bounding_box() for node in (why, row, direct)]
    assert all(apart(a, b) for n, a in enumerate(places) for b in places[n + 1 :])
    tab.get_by_role("switch", name="Include files").click()
    expect(row).to_have_text("Files included · 1 file")
    assert below.evaluate("n => n.offsetTop") == top


def test_a_rows_own_reason_is_whole_in_a_narrow_window(tab, sender):
    """It wraps beside the server's words, and no row moves when the pick goes out."""
    second_copy(tab, sender)
    tab.set_viewport_size({"width": 390, "height": 844})
    settings = sender.home / ".claude/settings.json"
    # The copy that loads is off too: the row says so, beside the server's words for the pick.
    edit_json(settings, lambda d: d.update({"skillOverrides": {"twocopy": "off"}}))
    with tab.expect_response(lambda r: r.url.endswith(EXPORT)):
        tab.locator("#rescan").click()
    expect(words(tab, "twocopy")).not_to_have_text("")
    note = tab.locator("#main .kit-row-note > .mirror-note")
    expect(note).to_have_count(1)
    long = "Another skill with this name loads here instead of this one"
    note.evaluate("(node, long) => { node.textContent = long; }", long)
    assert note.evaluate("n => n.scrollWidth <= n.clientWidth && n.scrollHeight <= n.clientHeight")
    assert note.bounding_box()["height"] > 20
    below = tab.locator("#main .kit-row-note:has(> .mirror-note) + .mirror-cell")
    top = below.evaluate("n => n.offsetTop")
    press(tab, add(tab, "twocopy"))
    expect(in_kit(tab)).to_have_text("0")
    assert below.evaluate("n => n.offsetTop") == top
