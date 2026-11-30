"""The window card's label names the project of a chat in a worktree, a project's chats include
its worktrees', and a long label never breaks the card: the title stays on one line and the label
ends in "…" on a desktop width."""

import json
import time

import pytest
from playwright.sync_api import expect

from tests.browser.test_one_state import project_id
from tests.unit.test_worktree_chats import make_worktree

pytestmark = pytest.mark.browser

DEFAULT_LOG = ".claude/projects/-sample-work-atlas/3f6c2a1e-5b7d-4c8e-9a0b-1d2e3f4a5b6c.jsonl"
LONG = "app-ux-consistency-testing-and-a-much-longer-project-folder-name"


def move_default_chat(home, folder) -> None:
    """The sample's default chat (Oct 1, atlas) as if it ran in `folder`."""
    log = home / DEFAULT_LOG
    lines = [json.loads(line) for line in log.read_text().splitlines()]
    for line in lines:
        if "cwd" in line:
            line["cwd"] = str(folder)
    log.write_text("".join(json.dumps(line) + "\n" for line in lines))


@pytest.fixture
def before_start(request):
    return request.param


def in_a_gone_worktree(home):
    move_default_chat(home, home / "work/atlas/.claude/worktrees/app-ux-consistency-testing-a37d02")


def in_a_worktree(home):
    atlas = home / "work/atlas"
    (atlas / ".git").mkdir()
    move_default_chat(home, make_worktree(atlas, atlas / ".claude/worktrees/fix-it"))


def in_a_long_folder(home):
    (home / "work" / LONG).mkdir(parents=True)
    move_default_chat(home, home / "work" / LONG)


def label_on_context(page):
    """Context's chat label, once the opening reads are in and the page stops drawing."""
    progress = page.url.split("#")[0].split("?")[0] + "api/progress"
    deadline = time.monotonic() + 30
    while not all(step["done"] for step in page.request.get(progress).json()["steps"]):
        assert time.monotonic() < deadline, "the first scan did not finish"
        time.sleep(0.1)
    page.evaluate("location.hash = '#context'")
    label = page.get_by_role("main").locator(".chat-tag")
    expect(label).to_be_visible()
    page.wait_for_timeout(700)
    return label


@pytest.mark.parametrize("before_start", [in_a_gone_worktree], indirect=True)
def test_a_chat_in_a_worktree_is_in_its_project(page, demo):
    label = label_on_context(page)
    expect(label).to_have_text("Last chat · Oct 1 · in atlas")
    # A label that fits is not cut.
    assert label.locator("span").first.evaluate("node => node.scrollWidth <= node.clientWidth")


@pytest.mark.parametrize("before_start", [in_a_worktree], indirect=True)
def test_a_projects_chats_include_its_worktrees(page, demo):
    label = label_on_context(page)
    expect(label).to_have_text("Last chat · Oct 1 · in atlas")
    atlas = project_id(page, demo, "atlas")
    page.evaluate(f"location.hash = '#context?project={atlas}'")
    # atlas's own chat, not its older one in atlas itself (Sep 30), and no place named.
    expect(label).to_have_text("Last chat · Oct 1")
    page.locator(".chat-tag").click()
    rows = page.get_by_role("listbox", name="Chats").get_by_role("option")
    expect(rows.first).to_contain_text("Oct 1")
    expect(rows.first).to_contain_text("atlas")


@pytest.mark.parametrize("before_start", [in_a_long_folder], indirect=True)
def test_a_long_label_ends_in_dots_and_the_title_stays_on_one_line(page, demo):
    label = label_on_context(page)
    expect(label).to_have_text(f"Last chat · Oct 1 · in {LONG}")
    card = page.locator(".ctx-win").first
    title = card.locator("b")
    height = title.evaluate("node => node.getBoundingClientRect().height")
    line = title.evaluate("node => parseFloat(getComputedStyle(node).lineHeight) || 0")
    assert height < 1.5 * (line or 20)
    words = label.locator("span").first
    assert words.evaluate("node => getComputedStyle(node).textOverflow") == "ellipsis"
    assert words.evaluate("node => node.scrollWidth > node.clientWidth")
    box, tag = card.bounding_box(), label.bounding_box()
    assert box and tag and tag["x"] + tag["width"] <= box["x"] + box["width"]
    # The whole label stays reachable in its hover words.
    label.hover()
    expect(label).to_have_attribute("title", f"Last chat · Oct 1 · in {LONG}")
