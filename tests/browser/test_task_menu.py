"""The Library List's Task menu, by keys only, on the medium sample with two testing skills added:
a task narrows Installed with no request, Escape closes the menu, and Clear task keeps the
search and gives focus to the Task menu. A correction in a skill's Details moves the counts, and
Use automatic brings them back."""

import time
from pathlib import Path

import pytest
from playwright.sync_api import expect

from tests.browser.conftest import change_states

pytestmark = pytest.mark.browser

ADDED = ("test-plan", "webapp-testing")


@pytest.fixture
def before_start():
    def add(home: Path) -> None:
        for name in ADDED:
            skill = home / ".claude/skills" / name / "SKILL.md"
            skill.parent.mkdir(parents=True, exist_ok=True)
            skill.write_text(f"---\nname: {name}\ndescription: The {name} skill.\n---\n")

    return add


def settled(page, hash_: str):
    """The List at `hash_`, once it has stopped drawing (its opening reads come in after it
    shows), and its Task button."""
    page.evaluate(f"location.hash = '{hash_}'")
    button = page.locator('#main [data-focus="filter:task"]')
    expect(button).to_be_visible()
    deadline = time.monotonic() + 15
    while True:
        page.evaluate("document.querySelector('[data-focus=\"filter:task\"]').dataset.seen = '1'")
        page.wait_for_timeout(700)
        if page.evaluate("document.querySelector('[data-focus=\"filter:task\"]').dataset.seen"):
            return button
        assert time.monotonic() < deadline, "the page kept drawing"


def names(page) -> list[str]:
    return page.locator('#main [role="row"][data-row^="item:"] .words.name').all_inner_texts()


def choose(page, button, label: str) -> None:
    """Open the menu with Enter, walk to `label` with the arrows, and press Enter."""
    button.focus()
    page.keyboard.press("Enter")
    listbox = page.get_by_role("listbox", name="Tasks")
    expect(listbox).to_be_focused()
    labels = listbox.locator(".where-label").all_inner_texts()
    picked = listbox.locator('[aria-selected="true"] .where-label').inner_text()
    for _ in range(labels.index(label) - labels.index(picked)):
        page.keyboard.press("ArrowDown")
    page.keyboard.press("Enter")


def test_keys_pick_a_task_escape_and_clear_task(page, demo):
    button = settled(page, "#library?kind=plugin&view=list")
    expect(button).to_have_text("Task")
    everything = names(page)
    assert set(ADDED) <= set(everything) and "brandkit" in everything
    reads: list[str] = []
    page.on("request", lambda request: "/api/library-list" in request.url and reads.append(""))

    choose(page, button, "Testing")
    expect(button).to_have_text("Testing")
    expect(button).to_be_focused()
    shown = names(page)
    assert set(ADDED) <= set(shown) and "brandkit" not in shown
    assert len(shown) < len(everything)
    assert reads == [], "a task change asks the server nothing"

    # Escape closes the menu and gives focus back to its button; the task stays.
    page.keyboard.press("Enter")
    expect(page.get_by_role("listbox", name="Tasks")).to_be_focused()
    page.keyboard.press("Escape")
    expect(page.get_by_role("listbox", name="Tasks")).to_be_hidden()
    expect(button).to_be_focused()
    expect(button).to_have_text("Testing")

    # Other has nothing that matches the search: Clear task shows the search's rows.
    choose(page, button, "Other")
    expect(button).to_have_text("Other")
    button = settled(page, "#library?kind=plugin&view=list&q=test-plan")
    clear = page.get_by_role("button", name="Clear task")
    expect(page.locator("#main .empty")).to_contain_text("No skills to show")
    clear.focus()
    page.keyboard.press("Enter")
    expect(page.locator('#main [data-focus="filter:task"]')).to_have_text("Task")
    expect(page.locator('#main [data-focus="filter:task"]')).to_be_focused()
    assert names(page) == ["test-plan"]
    assert "q=test-plan" in page.url


def files_of(home: Path) -> dict:
    """Every file under the sample's home, with its bytes."""
    return {
        str(p.relative_to(home)): p.read_bytes()
        for p in sorted(home.rglob("*"))
        if p.is_file() and not p.is_symlink()
    }


def counts(page, button) -> dict[str, int]:
    """The Task menu's choices and their counts, read with the menu open; it closes again."""
    button.click()
    listbox = page.get_by_role("listbox", name="Tasks")
    expect(listbox).to_be_visible()
    labels = listbox.locator(".where-label").all_inner_texts()
    numbers = listbox.locator(".where-count").all_inner_texts()
    button.click()
    expect(listbox).to_be_hidden()
    return dict(zip(labels, map(int, numbers), strict=True))


def test_a_correction_in_details_moves_the_counts_and_use_automatic_brings_them_back(page, demo):
    button = settled(page, "#library?kind=plugin&view=list")
    before = files_of(demo.home)
    changes = change_states(page, demo)
    dock = page.locator("#dock").inner_text()
    automatic = counts(page, button)

    page.locator('#main [role="row"][data-row^="item:"] .words.name', has_text="test-plan").click()
    tasks = page.get_by_role("complementary", name="Details").get_by_role("group", name="Tasks")
    expect(tasks.get_by_role("button", name="Testing")).to_have_attribute("aria-pressed", "true")
    expect(tasks.get_by_role("button", name="Use automatic")).to_be_hidden()
    tasks.get_by_role("button", name="Docs").click()
    expect(tasks.get_by_role("button", name="Docs")).to_have_attribute("aria-pressed", "true")
    corrected = counts(page, button)
    assert corrected["Docs"] == automatic.get("Docs", 0) + 1
    assert corrected["Testing"] == automatic["Testing"]

    tasks.get_by_role("button", name="Use automatic").click()
    expect(tasks.get_by_role("button", name="Docs")).to_have_attribute("aria-pressed", "false")
    expect(tasks.get_by_role("button", name="UI & design")).to_be_focused()
    assert counts(page, button) == automatic
    # A correction lives in this browser only: no client file, change or preview row.
    assert files_of(demo.home) == before
    assert change_states(page, demo) == changes
    assert page.locator("#dock").inner_text() == dock


@pytest.mark.parametrize("width", [320, 390])
def test_the_open_menu_stays_inside_a_narrow_window(page, demo, width):
    page.set_viewport_size({"width": width, "height": 800})
    button = settled(page, "#library?kind=plugin&view=list")
    menu = page.locator("#main .task-pick > .where-menu")
    for label in ("Task", "UI & design", "Code review"):
        if label != "Task":
            choose(page, button, label)
        expect(button).to_have_text(label)
        button.focus()
        page.keyboard.press("Enter")
        expect(page.get_by_role("listbox", name="Tasks")).to_be_focused()
        deadline = time.monotonic() + 5
        while menu.evaluate("(node) => node.getAnimations().length"):
            assert time.monotonic() < deadline, "the menu kept moving"
            page.wait_for_timeout(50)
        box = menu.bounding_box()
        # Inside the window and inside the page's own scroll box, which has not moved sideways.
        content = page.evaluate(
            "((c) => ({scrollLeft: c.scrollLeft, left: c.getBoundingClientRect().left,"
            " clientWidth: c.clientWidth}))(document.getElementById('content'))"
        )
        right = content["left"] + content["clientWidth"]
        assert box["x"] >= 0 and box["x"] + box["width"] <= min(width, right), (label, box, content)
        assert content["scrollLeft"] == 0, (label, content)
        page.keyboard.press("Escape")
        expect(menu).to_be_hidden()
