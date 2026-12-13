"""The guide's "Try the sample" walk (docs/guide.md), on the medium sample: Context on Claude
Code shows the four skills its last chat sent by name only; release-notes' description is grey;
the limit's Details give the suggested limit, its cost and its scope; Set to 1.1% waits in the
preview; Cancel writes nothing. So the guide's steps and the page's words stay true. Then the
order of evidence and estimates on Context (plan 01 B3), wide and narrow."""

import re

import pytest
from playwright.sync_api import expect

from tests.browser.conftest import new_tab, window_card
from tests.browser.test_context import NAME_ONLY

pytestmark = pytest.mark.browser


def files(home) -> dict[str, bytes]:
    """Every file under the sample home, by its bytes; Kitden's own data left out."""
    return {
        str(path.relative_to(home)): path.read_bytes()
        for path in sorted(home.rglob("*"))
        if path.is_file() and "kitden" not in path.relative_to(home).parts[:2]
    }


def test_the_guides_sample_walk_shows_the_cut_skills_and_cancel_writes_nothing(page, demo):
    before = files(demo.home)
    # 1. Context → Claude Code: four skills showed only a name.
    page.get_by_role("link", name="Context", exact=True).click()
    main = page.get_by_role("main")
    main.get_by_role("group", name="Client").get_by_role("button", name="Claude Code").click()
    expect(main.locator(".ctx-verdict")).to_contain_text("4 of 20 skills showed only a name")
    pills = main.locator(".ctx-group .ctx-pill.lo")
    expect(pills).to_have_count(len(NAME_ONLY))
    for name in NAME_ONLY:
        expect(pills.filter(has_text=re.compile(rf"^{name}"))).to_have_count(1)
    # 2. release-notes: its description is grey, the chat got only its name.
    main.locator('.ctx-pill[data-skill="release-notes"]').click()
    details = page.get_by_role("complementary", name="Details")
    expect(details.locator(".ctx-cut")).not_to_be_empty()
    expect(details).to_contain_text("Grey: the part the agent did not get.")
    page.keyboard.press("Escape")
    # 3. The limit's label: the suggested limit, its cost in every chat, and its scope.
    flag = main.locator(".ctx-flag")
    expect(flag).to_have_text("Limit: 8,000 characters · 1%")
    flag.click()
    expect(details).to_contain_text("Suggested1.1%: all 20 skills fit")
    expect(details).to_contain_text("CostAbout 650 more characters in every chat")
    expect(details).to_contain_text("for all projects")
    # The same three under the verdict.
    fix = r"1\.1%: all 20 skills fit\. About 650 more characters in every chat .*For all projects\."
    expect(main.locator(".ctx-fix")).to_contain_text(re.compile(fix))
    details.get_by_role("button", name="Set to 1.1%").click()
    dock = page.locator("#dock")
    expect(dock).to_contain_text("Set the skill list limit of Claude Code to 1.1%")
    # 4. Cancel: nothing was written, the sample is as it was.
    dock.get_by_role("button", name="Cancel").click()
    expect(dock).not_to_contain_text("Set the skill list limit")
    expect(main.locator(".ctx-verdict")).to_contain_text("4 of 20 skills showed only a name")
    assert files(demo.home) == before


def boxes(main):
    chat = window_card(main, re.compile(r"^200K window, Last chat")).bounding_box()
    other = window_card(main, re.compile(r"^1M window, Estimate")).bounding_box()
    verdict = main.locator(".ctx-verdict").bounding_box()
    fix = main.locator(".ctx-fix").bounding_box()
    assert chat and other and verdict and fix
    return chat, other, verdict, fix


@pytest.mark.parametrize("width", [1280, 390])
def test_the_chats_evidence_comes_before_the_estimate(browser, demo, width):
    """Wide, the estimate's card stands beside the chat's; narrow, the chat's card, its verdict
    and the fix come first, then the estimate. The estimate says so beside its number."""
    context = browser.new_context(viewport={"width": width, "height": 844})
    page, errors = new_tab(context, demo.url)
    try:
        page.evaluate("location.hash = '#context?sel=client%3Aclaude_code'")
        main = page.get_by_role("main")
        expect(main.locator(".ctx-verdict")).to_contain_text("4 of 20 skills showed only a name")
        other = window_card(main, re.compile(r"^1M window, Estimate"))
        expect(other.locator(".ctx-short")).to_have_text("Estimate: All 20 would fit")
        chat, est, verdict, fix = boxes(main)
        if width == 1280:
            assert est["y"] == chat["y"] and est["x"] > chat["x"] + chat["width"]
            assert verdict["y"] > chat["y"] + chat["height"]
        else:
            assert chat["y"] < verdict["y"] < fix["y"] < est["y"]
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        # Keys reach the estimate's card after the verdict's count and the fix, in that order.
        order = page.evaluate(
            """() => [...document.querySelectorAll('#main button, #main [role=slider]')]
                .map((n) => n.dataset.focus || n.textContent.trim()).slice(0, 20)"""
        )
        count = next(i for i, name in enumerate(order) if name.startswith("count:"))
        assert order.index("limit:0.011") > count
        assert order.index("window:claude_code:1") > order.index("limit:0.011")
    finally:
        context.close()
    assert not errors
