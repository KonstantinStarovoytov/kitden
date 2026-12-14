"""The Library List's Kit draft, by keys only, on the medium sample with the plan's nine example
skills in Claude Code: a task's skills go in at once, a row's own button adds one more, the Kit
line opens, removes a pick and closes with Escape, and the rows still move with the arrows and
open their Details with Enter. Nothing is posted, so no Kit is made and nothing is installed."""

import pytest
from playwright.sync_api import expect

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
    """From 520 px up a row's own button adds a skill; under 520 px rows have none, and the bulk
    action and the Kit line do it all."""
    wide = width >= 520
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
    expect(add).to_have_text("Add 4 to kit")
    expect(main.locator('[data-focus="kit:client"]')).to_be_visible()

    press(page, add)
    expect(add).to_have_text("All added")
    line = main.locator('[data-focus="kit:line"]')
    expect(line).to_have_text("Kit · 4")
    expect(page.locator("#said")).to_have_text("4 skills added to the Kit")

    # Testing keeps the picks. Wide, a row's own button adds one more; narrow, rows have no
    # button to see or reach, and the bulk action adds the rest.
    choose(page, main.locator('[data-focus="filter:task"]'), "Testing")
    if wide:
        a11y = main.get_by_role("button", name="Remove a11y-check from kit")
        expect(a11y).to_have_attribute("aria-pressed", "true")
        walk_to(page, main, "test-plan")
        page.keyboard.press("Tab")
        pick = main.get_by_role("button", name="Add test-plan to kit")
        expect(pick).to_be_focused()
        page.keyboard.press("Enter")
        expect(line).to_have_text("Kit · 5")
        picked = main.get_by_role("button", name="Remove test-plan from kit")
        expect(picked).to_have_attribute("aria-pressed", "true")
    else:
        assert main.locator(".kit-pick").count() > 0
        assert all(not b.is_visible() for b in main.locator(".kit-pick").all())
        walk_to(page, main, "test-plan")
        page.keyboard.press("Tab")
        assert "kit-pick" not in page.evaluate("document.activeElement.className")
        expect(add).to_have_text("Add 2 more")
        press(page, add)
        expect(line).to_have_text("Kit · 6")
    picks = 5 if wide else 6

    # The Kit line: open, remove one, Escape closes and gives focus back to Kit · N.
    press(page, line)
    expect(line).to_have_attribute("aria-expanded", "true")
    expect(main.locator(".kit-chip")).to_have_count(picks)
    press(page, main.locator(".kit-chips").get_by_role("button", name="Remove test-plan from kit"))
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

    # Clear kit, and the last pick's remove, give focus to the share slot.
    press(page, line)
    press(page, main.locator('[data-focus="kit:clear"]'))
    expect(main.locator(".kit-line")).to_have_count(0)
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
    expect(main.locator(".kit-line")).to_have_count(0)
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
