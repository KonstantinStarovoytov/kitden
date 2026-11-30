"""Round 5's last tails on the medium sample, whose last Claude Code chat was in atlas.

N1: woff is off in website's settings, poff in atlas's; website has no chat of its own, so
Context shows atlas's chat with website's states. N4: cxproj and cxplain are in ~/.agents/skills
and ~/.codex/skills; atlas's .codex/config.toml has a `[[skills.config]]` entry for cxproj's
first copy, so only cxplain offers Keep this one…."""

import json
import re

import pytest
from playwright.sync_api import expect

from tests.browser.conftest import window_card
from tests.browser.test_one_state import project_id

pytestmark = pytest.mark.browser


def _skill(folder, name: str) -> None:
    path = folder / name / "SKILL.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\nname: {name}\ndescription: The {name} skill.\n---\n")


@pytest.fixture
def before_start():
    def write(home):
        for name in ("woff", "poff"):
            _skill(home / ".claude/skills", name)
        for name, off in (("work/website", "woff"), ("work/atlas", "poff")):
            settings = home / name / ".claude/settings.json"
            settings.parent.mkdir(parents=True, exist_ok=True)
            old = json.loads(settings.read_text()) if settings.exists() else {}
            settings.write_text(json.dumps({**old, "skillOverrides": {off: "off"}}))
        for name in ("cxproj", "cxplain"):
            for folder in (".agents/skills", ".codex/skills"):
                _skill(home / folder, name)
        config = home / "work/atlas/.codex/config.toml"
        config.parent.mkdir(parents=True, exist_ok=True)
        old = config.read_text() if config.exists() else ""
        path = home / ".agents/skills/cxproj/SKILL.md"
        config.write_text(f'{old}\n[[skills.config]]\npath = "{path}"\nenabled = false\n')

    return write


def pill(page, name: str):
    return page.get_by_role("main").locator(f'.ctx-pill[data-skill="{name}"]').first


def test_a_picked_project_with_no_chat_shows_its_own_states(page, demo):
    website = project_id(page, demo, "website")
    page.evaluate(f"location.hash = '#context?project={website}'")
    main = page.get_by_role("main")
    window = window_card(main, re.compile(r"^200K window, Last chat"))
    expect(window).to_contain_text("in atlas")
    # website's own settings turn woff off: plain Off, as the Library says for website.
    expect(pill(page, "woff").locator(".ctx-tag")).to_have_text("Off")
    # poff is off only in atlas: on here, with no word of atlas.
    expect(pill(page, "poff")).to_be_visible()
    expect(pill(page, "poff")).not_to_contain_text("Off")
    # The sample's website turns superpowers off: its group says so, as the Library does.
    group = main.locator('.ctx-group[data-group="plugin:superpowers@demo-market"]')
    expect(group).to_contain_text("website's own settings set this plugin")
    # All projects: the chat's folder decides, as before (round 4, B2).
    page.evaluate("location.hash = '#context'")
    expect(pill(page, "poff").locator(".ctx-tag")).to_have_text("Off in atlas")
    expect(pill(page, "woff")).not_to_contain_text("Off")


def test_keep_is_not_offered_where_a_codex_skills_config_names_a_copy(page, demo):
    for name, keeps in (("cxproj", 0), ("cxplain", 2)):
        page.keyboard.press("Escape")
        page.evaluate(f"location.hash = '#library?kind=skill&view=list&sel=skill:{name}'")
        details = page.get_by_role("complementary", name="Details")
        expect(details).to_contain_text(name)
        copies = details.get_by_role("list", name="Copies in Codex")
        # The copies and what brings each stay; only the button goes.
        expect(copies.get_by_role("listitem")).to_have_count(2)
        expect(copies.get_by_role("button", name="Keep this one…")).to_have_count(keeps)
