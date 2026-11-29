"""Keep this one… only in the plain case. The medium sample, with brainstorming in Claude Code's
and Cursor's folders beside superpowers' copy (which atlas and website turn off), and px in
~/.agents/skills and in atlas's own .agents/skills. Neither offers a button: keeping the
plugin's copy or atlas's copy would delete a user folder that other projects still need."""

import re

import pytest
from playwright.sync_api import expect

from tests.browser.conftest import origin

pytestmark = pytest.mark.browser


@pytest.fixture
def before_start():
    def write(home):
        for folder, name in (
            (".claude/skills", "brainstorming"),
            (".cursor/skills", "brainstorming"),
            (".agents/skills", "px"),
            ("work/atlas/.agents/skills", "px"),
        ):
            skill = home / folder / name / "SKILL.md"
            skill.parent.mkdir(parents=True, exist_ok=True)
            skill.write_text(f"---\nname: {name}\ndescription: The {name} skill.\n---\n")

    return write


def test_a_plugins_copy_offers_no_keep(page, demo):
    page.evaluate("location.hash = '#library?kind=skill&view=list'")
    row = page.get_by_role("row", name=re.compile(r"^brainstorming ")).filter(has_text="twice")
    row.get_by_role("gridcell").first.click()
    details = page.get_by_role("complementary", name="Details")
    # Cursor can keep one: removing its own copy leaves it Claude Code's folder.
    cursor = details.get_by_role("list", name="Copies in Cursor")
    expect(cursor.get_by_role("button", name="Keep this one…")).to_have_count(1)
    copies = details.get_by_role("list", name="Copies in Claude Code")
    expect(copies.get_by_role("listitem")).to_have_count(2)
    expect(copies).to_contain_text("a plugin's")
    expect(copies.get_by_role("button", name="Keep this one…")).to_have_count(0)


def test_a_projects_copy_offers_no_keep(page, demo):
    projects = page.request.get(f"{origin(demo)}/api/projects").json()
    atlas = next(p["id"] for p in projects if p["path"].endswith("/atlas"))
    page.evaluate(f"location.hash = '#library?kind=skill&view=list&project={atlas}&sel=skill:px'")
    details = page.get_by_role("complementary", name="Details")
    copies = details.get_by_role("list", name="Copies in Codex")
    expect(copies.get_by_role("listitem")).to_have_count(2)
    expect(copies.get_by_role("button", name="Keep this one…")).to_have_count(0)
