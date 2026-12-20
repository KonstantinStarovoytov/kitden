"""The Library map's filter by kind of work, alone and with two clients compared."""

import re

import pytest
from playwright.sync_api import expect

from tests.browser.conftest import origin
from tests.browser.test_library_compare import (
    SELECTED,
    client,
    details,
    every_item,
    map_items,
    pair_card,
    server_diff,
    settled,
    tab_to,
)
from tests.unit.test_context_view import skill

pytestmark = pytest.mark.browser

TASKS = {
    "ui-design": "UI & design",
    "code-review": "Code review",
    "testing": "Testing",
    "docs": "Docs",
    "automation": "Automation",
}


@pytest.fixture
def before_start():
    """Give each task a skill, Testing two pages and UI a skill Claude Code and Cursor share."""

    def add(home):
        folder = home / ".claude/skills"
        skill(folder, "ui-docs", "Write about the interface.")
        skill(folder, "ci", "Run the checks.")
        for n in range(7):
            skill(folder, f"test-{n}", "Test a change.")

    return add


def open_map(page):
    page.get_by_role("link", name="Library", exact=True).click()
    row = page.get_by_role("group", name="Filter", exact=True)
    expect(row).to_be_visible()
    settled(page)
    return row


def skills_by_task(page, demo):
    answer = page.request.get(f"{origin(demo)}/api/library-list").json()
    skills = [e for g in answer["groups"] for e in g["items"] if e["kind"] == "skill"]
    return {task: {e["id"] for e in skills if task in e["tasks"]} for task in TASKS}


@pytest.mark.parametrize("demo_size", ["medium", "large"])
def test_an_icon_keeps_the_skills_of_its_task(page, demo, demo_size):
    row = open_map(page)
    expected = skills_by_task(page, demo)
    expect(row.get_by_role("button")).to_have_count(len(TASKS))
    asked: list[str] = []
    page.on("request", lambda request: asked.append(request.url))
    for task, name in TASKS.items():
        icon = row.get_by_role("button", name=name, exact=True)
        expect(icon).to_have_attribute("title", name)
        icon.click()
        expect(icon).to_have_attribute("aria-pressed", "true")
        assert f"task={task}" in page.url
        assert expected[task]
        assert map_items(page) == expected[task]
        icon.click()
        expect(icon).to_have_attribute("aria-pressed", "false")
        assert "task=" not in page.url
        settled(page)
    # The page checks for updates on its own timer.
    assert [url for url in asked if not url.endswith("/api/update")] == []
    assert map_items(page) == every_item(page, demo)


def test_a_filter_narrows_a_pair_and_stays_by_keys_and_reload(page, demo):
    row = open_map(page)
    design = row.get_by_role("button", name="UI & design")
    tab_to(page, "task:ui-design")
    page.keyboard.press("Enter")
    expect(design).to_be_focused()
    pair = ("claude_code", "cursor")
    for name in pair:
        tab_to(page, f"block:client:{name}")
        page.keyboard.press("Enter")
        expect(client(page, name)).to_have_class(SELECTED)
    pair_card(page, pair)
    skills = skills_by_task(page, demo)["ui-design"]
    kept = skills & server_diff(page, demo, pair)
    assert kept and kept < skills

    def check_pair():
        expect(design).to_have_attribute("aria-pressed", "true")
        for name in pair:
            expect(client(page, name)).to_have_class(SELECTED)
        # A reload can show both design skills while the pair's answer is on the way.
        expect(page.locator('[data-focus^="block:item:"]:not(.leaving)')).to_have_count(len(kept))
        assert map_items(page) == kept

    check_pair()

    # Docs has no difference for these two. Both map and Details say so.
    tab_to(page, "task:docs")
    page.keyboard.press("Space")
    expect(page.get_by_role("main").get_by_text("Nothing differs", exact=True)).to_be_visible()
    expect(details(page)).to_contain_text("Nothing differs.")
    design.click()
    expect(design).to_be_focused()
    settled(page)
    page.reload()
    check_pair()

    page.locator('.nav a[data-view="overview"]').click()
    expect(page.get_by_role("main").get_by_role("heading", level=1)).to_have_text("Overview")
    page.go_back()
    check_pair()

    tab_to(page, "block:client:cursor")
    page.keyboard.press("Escape")
    assert "compare=" not in page.url and "task=ui-design" in page.url
    assert map_items(page) == skills
    tab_to(page, "task:ui-design", back=True)
    page.keyboard.press("Enter")
    expect(design).to_have_attribute("aria-pressed", "false")
    assert "task=" not in page.url


@pytest.mark.parametrize("width", [1000, 800])
def test_the_filter_in_a_narrow_window(page, demo, width):
    page.set_viewport_size({"width": width, "height": 800})
    row = open_map(page)
    icons = row.bounding_box()
    head = page.locator("#main .page-head").bounding_box()
    first = client(page, "claude_code").bounding_box()
    assert icons["x"] >= 0 and icons["x"] + icons["width"] <= width
    assert head["y"] + head["height"] <= icons["y"]
    assert icons["y"] + icons["height"] <= first["y"]
    row.get_by_role("button", name="UI & design").click()
    assert map_items(page) == skills_by_task(page, demo)["ui-design"]


def test_a_correction_moves_a_skill_into_a_task(page, demo):
    row = open_map(page)
    row.get_by_role("button", name="UI & design").click()
    card = page.get_by_role("button", name=re.compile(r"^ui-polish, "))
    card.click()
    tasks = details(page).get_by_role("group", name="Tasks")
    docs = tasks.get_by_role("button", name="Docs")
    expect(docs).to_have_attribute("aria-pressed", "false")
    docs.click()
    expect(docs).to_have_attribute("aria-pressed", "true")
    page.keyboard.press("Escape")
    expect(details(page)).to_be_hidden()
    row.get_by_role("button", name="Docs").click()
    settled(page)
    card.click()
    tasks.get_by_role("button", name="Use automatic").click()
    expect(card).to_have_count(0)
    expect(details(page)).to_be_hidden()
    assert map_items(page) == skills_by_task(page, demo)["docs"]
