"""Flow 2: Context shows what Claude Code's last chat loaded on a 200K window, and which of
the user's skills were cut to a name; Codex had room for all of its own."""

import re

import pytest
from playwright.sync_api import expect

from tests.browser.conftest import window_card
from tests.browser.test_limit_line import open_group

pytestmark = pytest.mark.browser

# The medium sample's last Claude Code chat (tests/unit/test_demo_home.py): 4 of 20 skills
# showed only a name. In its plugin's group a plugin's skill shows its own name.
NAME_ONLY = ["brandkit", "release-notes", "shared-style", "planning"]
# Its last Codex chat had room for all five of its skills; imagegen is off.
CODEX = ["api-style", "code-review", "docker-expert", "langfuse", "skill-installer"]


def test_context_shows_the_last_chat_and_the_skills_that_were_cut(page, demo):
    page.get_by_role("link", name="Context", exact=True).click()
    main = page.get_by_role("main")
    expect(main.get_by_role("heading", name="Do your skills fit?")).to_be_visible()
    window = window_card(main, re.compile(r"^200K window, Last chat"))
    expect(window.locator(".ctx-win-hit")).to_have_attribute("aria-pressed", "true")
    expect(window).to_contain_text("4 of 20 showed only a name")
    expect(main.get_by_text("4 of 20 skills showed only a name")).to_be_visible()
    # Only a name: these four, by name and size, and no other, each in the group of its source.
    pills = main.locator(".ctx-group .ctx-pill.lo")
    expect(pills).to_have_count(len(NAME_ONLY))
    # A skill Claude Code has no record of using says so after its size (round 4, B4).
    for name in NAME_ONLY:
        expect(pills.filter(has_text=re.compile(rf"^{name}[\d,]+(not used)?$"))).to_be_visible()
    expect(main.locator(".ctx-group")).to_have_count(3)
    # Codex: every skill that is on fits, each with its full description.
    codex = main.get_by_role("group", name="Client").get_by_role("button", name="Codex")
    codex.click()
    expect(codex).to_have_attribute("aria-pressed", "true")
    for name in ("Your skills", "Project atlas", "Built into Codex"):
        open_group(page, name)
    full = main.locator(".ctx-group .ctx-pill:not(.lo):not(.off)")
    expect(full).to_have_count(len(CODEX))
    for name in CODEX:
        expect(full.filter(has_text=re.compile(rf"^{name}[\d,]+$"))).to_be_visible()
    # Codex's own words: its last chat's window says all five were sent in full, none cut short.
    window = main.locator(".ctx-win.on")
    hit = window.locator(".ctx-win-hit")
    expect(hit).to_have_accessible_name(re.compile(r" window, Last chat"))
    expect(window).to_contain_text(f"All {len(CODEX)} sent in full")
    expect(main.locator(".ctx-group .ctx-pill.lo")).to_have_count(0)


def test_a_project_with_no_chat_of_its_own_shows_the_last_chat_there_is(page, demo):
    """Round 4 (02 N2): with website picked, Context said "No Claude Code chat yet" though the
    last chat was in atlas, and the Overview dropped the skill list card."""
    from tests.browser.conftest import origin

    projects = page.request.get(f"{origin(demo)}/api/projects").json()
    website = next(p["id"] for p in projects if p["path"].endswith("/website"))
    page.evaluate(f"location.hash = '#context?project={website}'")
    main = page.get_by_role("main")
    window = window_card(main, re.compile(r"^200K window, Last chat"))
    expect(window).to_contain_text("in atlas")
    # Plan 01 B3: the page says the project has no chat of its own, before the verdict.
    note = main.locator(".ctx-says > .ctx-other")
    expect(note).to_have_text("No chat in this project yet. This chat was in atlas.")
    assert note.bounding_box()["y"] < main.locator(".ctx-verdict").bounding_box()["y"]
    expect(main.get_by_text("4 of 20 skills showed only a name")).to_be_visible()
    expect(main).not_to_contain_text("No Claude Code chat yet")
    page.evaluate(f"location.hash = '#overview?project={website}'")
    expect(page.locator("[data-card]").filter(has_text="Skill list in Claude Code")).to_be_visible()
