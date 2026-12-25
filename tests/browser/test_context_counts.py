"""Round 4, session B, on the page: Off names a project only when that project set it, a skill
with no record of use says so on its pill, the Overview's lede counts the cards it shows, and a
copies card for a skill a plugin also has opens the skill's own Details. The medium sample, with
brandkit turned off in the user's settings (the last Claude Code chat was in atlas), and
brainstorming and four more skills in `~/.claude/skills` and `~/.cursor/skills`, so the copies
cards fold into one row; brainstorming is in superpowers too."""

import json
import re

import pytest
from playwright.sync_api import expect

from tests.browser.test_limit_line import open_context

pytestmark = pytest.mark.browser


@pytest.fixture
def before_start():
    def write(home):
        path = home / ".claude/settings.json"
        data = json.loads(path.read_text())
        path.write_text(json.dumps({**data, "skillOverrides": {"brandkit": "off"}}))
        for name in ("brainstorming", "dup-a", "dup-b", "dup-c", "dup-d"):
            for folder in (".claude/skills", ".cursor/skills"):
                skill = home / folder / name / "SKILL.md"
                skill.parent.mkdir(parents=True, exist_ok=True)
                skill.write_text(f"---\nname: {name}\ndescription: Use before building.\n---\n")

    return write


def test_off_for_all_projects_reads_off_and_an_unused_skill_says_not_used(page, demo):
    open_context(page)
    off = page.locator('.ctx-pill[data-skill="brandkit"]').first
    expect(off).to_contain_text("Off")
    expect(off).not_to_contain_text("in atlas")
    # The sample's Claude Code used brandkit and brainstorming, not release-notes.
    expect(page.locator('.ctx-pill[data-skill="release-notes"]').first).to_contain_text("not used")
    used = page.locator('.ctx-pill[data-skill="superpowers:brainstorming"]').first
    expect(used).not_to_contain_text("not used")


def test_the_lede_counts_the_cards_it_shows(page, demo):
    lede = page.locator(".ov-lede")
    expect(lede).to_contain_text("need your attention")
    cards = page.locator('.ov-group[data-group="attention"] > .ov-cards > *')
    expect(cards.first).to_be_visible()
    number = int(re.search(r"\d+", lede.inner_text()).group())
    assert number == cards.count()
    # The folded row of copies is one card, as drawn (it read "N things" for each copy).
    expect(page.locator(".ov-card").filter(has_text="load more than once")).to_have_count(1)


def test_the_copies_card_of_a_skill_a_plugin_also_has_says_keep_one_only_where_it_can(page, demo):
    # Round 5, P4: brainstorming loads twice in Claude Code (a plugin's copy and the user's) and in
    # Cursor. Only Cursor has a copy to keep, so the card neither says "keep one" nor has a
    # button; dup-a, a plain pair, keeps its Keep one… and opens the skill's own Details.
    # The four plain pairs fold; brainstorming asks for nothing, so it stands under Can improve.
    row = page.locator(".ov-card").filter(has_text="4 skills load more than once")
    expect(row).to_contain_text("Each has a copy you can keep.")
    row.get_by_role("button", name="Show").click()
    card = page.locator('.ov-group[data-group="improve"] [data-card]').filter(
        has_text=re.compile(r"^\s*brainstorming")
    )
    expect(card).to_contain_text("Two copies load in Claude Code and Cursor.")
    expect(card).not_to_contain_text("keep one")
    expect(card.get_by_role("button", name="Keep one…")).to_have_count(0)
    plain = page.locator("[data-card]").filter(has_text=re.compile(r"^\s*dup-a"))
    plain.get_by_role("button", name="Keep one…").click()
    details = page.get_by_role("complementary", name="Details")
    copies = details.get_by_role("list", name="Copies in Cursor")
    expect(copies.get_by_role("listitem")).to_have_count(2)
