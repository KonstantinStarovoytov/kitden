"""Codex's top limit (round 5, N2 and N3): the medium sample with 150 long skills more in
~/.agents/skills, in a Codex chat that sent only names. No limit fits every description; 10,000
tokens, the most Codex allows, leaves none out and cuts every one short. Context shows one
window and says it; the Overview's card says how many were shortened and opens Context."""

import re
import tomllib

import pytest
from playwright.sync_api import expect

from tests.browser.conftest import wait_until
from tests.browser.test_limit_line import open_codex

pytestmark = pytest.mark.browser

OFFER = re.compile(r"10,000 tokens: no skill is left out, (\d+) of \1 cut short")


@pytest.fixture
def before_start():
    from kitden.demo.sample import write_codex_chat

    def write(home):
        text = ("Use this when the task needs it. " * 60)[:1000]
        # Each line of Codex's list holds the skill's name twice (name and path) and the home
        # path once. Longer names on a shorter home keep the lines as long as on a 120-character
        # home, so names alone overflow the default limit on any machine.
        pad = "x" * max(0, (120 - len(str(home))) // 2)
        for n in range(150):
            name = f"cx-{n:03d}{pad}"
            path = home / f".agents/skills/{name}/SKILL.md"
            path.parent.mkdir(parents=True)
            path.write_text(f"---\nname: {name}\ndescription: {text}\n---\n")
        write_codex_chat(home)

    return write


def test_one_window_one_sentence_and_the_label_of_the_limit_set(page, demo):
    config = demo.home / ".codex/config.toml"
    before = config.read_bytes()
    main = page.get_by_role("main")
    open_codex(page)
    windows = main.locator(".ctx-win")
    # One estimate, on the chat's window: no card for another model's window beside it.
    expect(main).to_contain_text("Estimate: On a 272K window")
    expect(windows).to_have_count(1)
    expect(main).to_contain_text(OFFER)
    # The Overview's card says what the chat did, not that the cut ones are fixed. The chat sent
    # only names, so Context's count names no skills: the card opens Context (slice B).
    page.evaluate("location.hash = '#overview'")
    card = page.locator("[data-card]").filter(has_text="Skill list in Codex")
    expect(card).to_contain_text(re.compile(r"\d+ skills appeared by name only in the last chat\."))
    expect(card).not_to_contain_text("leaves none out")
    expect(card.get_by_role("button", name="Open in Context")).to_be_visible()
    open_codex(page)
    main.get_by_role("button", name="Set to 10,000 tokens").click()
    dock = page.locator("#dock")
    expect(dock).to_contain_text("Set the skill list limit of Codex to 10,000 tokens")
    dock.get_by_role("button", name="Apply").click()
    undo = page.get_by_role("button", name="Undo")
    expect(undo).to_be_visible()
    assert tomllib.loads(config.read_text())["skills"]["max_context_tokens"] == 10_000
    expect(main).to_contain_text("the limit is 10,000 tokens now")
    # The limit that is set is the only one shown: no card of a default limit.
    expect(windows).to_have_count(1)
    expect(main).not_to_contain_text("Default limit")
    undo.click()
    wait_until(lambda: config.read_bytes() == before, seconds=10)
