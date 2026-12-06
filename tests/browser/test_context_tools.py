"""The MCP tools of the last Claude Code chat, on the page: the fact beside "Context window" on
Context, its Details with a row per server, and the Overview card when servers did not connect.
The medium sample: its last chat names every tool of the gateway's cache."""

import json
import re

import pytest
from playwright.sync_api import expect

from kitden.demo.sample import tool_lines
from tests.browser.test_context_numbers import codex_tab
from tests.browser.test_limit_line import open_context

pytestmark = pytest.mark.browser

OPEN = {
    "name": "mcp__browser__open",
    "description": "Open a page.",
    "input_schema": {"type": "object"},
}
FIND = {
    "name": "mcp__browser__find",
    "description": "Find text on the page.",
    "input_schema": {"type": "object"},
}
REST = (
    "Rest of the window: not measured "
    "(system prompt, MCP tools, instruction files, hooks, the chat)"
)
REST_CLAUDE = "Rest of the window: not measured (system prompt, instruction files, hooks, the chat)"


@pytest.fixture
def before_start(request):
    return getattr(request, "param", lambda home: None)


def group(details, head):
    """The list of servers right under the head."""
    return details.locator(f'h2.sw-head:text-is("{head}") + .sw-list')


def sample_log(home):
    return home / ".claude/projects/-sample-work-atlas/3f6c2a1e-5b7d-4c8e-9a0b-1d2e3f4a5b6c.jsonl"


def replace_tools(home, tools):
    """The sample's last chat again, its tool records replaced by `tools`."""
    log = sample_log(home)
    entries = [json.loads(line) for line in log.read_text().splitlines()]
    kept = [
        e
        for e in entries
        if e["type"] != "api-request-shape"
        and e.get("attachment", {}).get("type") != "deferred_tools_delta"
    ]
    lines = [*kept[:-1], *tools, kept[-1]]  # the tool records before the answer, as the sample
    log.write_text("".join(json.dumps(e) + "\n" for e in lines))


def servers_failed(home):
    """One tool in full, linear needs sign-in and postgres did not answer."""
    entries = [json.loads(line) for line in sample_log(home).read_text().splitlines()]
    names = next(
        e["attachment"]["addedNames"]
        for e in entries
        if e.get("attachment", {}).get("type") == "deferred_tools_delta"
    )
    failed = [{"name": "postgres", "error": "x", "errorCode": "ECONNREFUSED"}]
    replace_tools(home, tool_lines(names, full=[OPEN], needs_auth=["linear"], failed=failed))


def search_off(home):
    """Tool search off: no names, two tools in full."""
    replace_tools(home, tool_lines([], full=[OPEN, FIND], search=False))


def test_the_fact_opens_the_servers_and_only_claude_code_has_it(page, demo):
    open_context(page)
    fact = page.locator("button.ctx-fact")
    expect(fact).to_have_text(re.compile(r"^MCP tools: \d+ names · [\d,]+ characters$"))
    expect(fact).not_to_have_class(re.compile(r"\bwarn\b"))
    rest = page.locator(".ctx-window p")
    expect(rest).to_have_text(REST_CLAUDE)
    # By keyboard: in WebKit a click does not focus a button, so focus would have nowhere to
    # come back to.
    fact.focus()
    page.keyboard.press("Enter")
    details = page.get_by_role("complementary", name="Details")
    expect(details.locator(".kicker")).to_have_text("MCP tools")
    expect(group(details, "Servers").locator(".sw-name")).to_contain_text(["kitden"])
    details.get_by_role("button", name="Close").click()
    expect(fact).to_be_focused()
    # Codex: no fact, and the strip says MCP tools are among what is not measured.
    codex_tab(page)
    expect(page.locator("main")).to_contain_text("All 4 sent in full")
    expect(page.locator("button.ctx-fact")).to_have_count(0)
    expect(rest).to_have_text(REST)


@pytest.mark.parametrize("before_start", [servers_failed], indirect=True)
def test_servers_that_did_not_connect_come_first_in_amber(page, demo):
    open_context(page)
    fact = page.locator("button.ctx-fact")
    expect(fact).to_contain_text(" · 1 in full · ")
    fact.click()
    details = page.get_by_role("complementary", name="Details")
    # None of the three is in the sample's settings: they stand under their own head.
    rows = group(details, "Not in your settings").locator(".sw-row")
    expect(rows.nth(0).locator(".sw-name")).to_have_text("linear")
    expect(rows.nth(0).locator("small")).to_have_class("warn")
    expect(rows.nth(0).locator("small")).to_contain_text("Needs sign-in")
    expect(rows.nth(1).locator(".sw-name")).to_have_text("postgres")
    expect(rows.nth(1).locator("small")).to_have_class("warn")
    expect(rows.nth(1).locator("small")).to_contain_text("Did not answer")
    expect(rows.nth(2).locator(".sw-name")).to_have_text("browser")
    expect(rows.nth(2).locator("small")).not_to_have_class("warn")
    expect(group(details, "Servers").locator(".sw-name")).to_contain_text(["kitden"])
    expect(details.locator(".sw-row").filter(has_text="not in your settings")).to_have_count(0)


@pytest.mark.parametrize("before_start", [servers_failed], indirect=True)
def test_the_overview_says_which_servers_did_not_connect(page, demo):
    attention = page.locator('.ov-group[data-group="attention"]')
    card = attention.locator(".ov-card").filter(has_text="2 servers did not connect")
    expect(card).to_contain_text(
        "In your last Claude Code chat: linear needs sign-in, postgres did not answer."
    )
    lede = page.locator(".ov-lede")
    expect(lede).to_contain_text("need your attention")
    # The sample as built has 2 cards there; this one makes 3.
    number = int(re.search(r"\d+", lede.inner_text()).group())
    assert number == attention.locator(":scope > .ov-cards > *").count() == 3


def amber(page) -> str:
    """The computed colour of --lamp-warn in this page's theme."""
    return page.evaluate(
        """() => {
            const probe = document.createElement("i");
            probe.style.color = "var(--lamp-warn)";
            document.body.append(probe);
            const color = getComputedStyle(probe).color;
            probe.remove();
            return color;
        }"""
    )


@pytest.mark.parametrize("before_start", [search_off], indirect=True)
def test_a_chat_with_tool_search_off_is_amber_and_on_the_overview(page, demo):
    card = page.locator(".ov-card").filter(has_text="2 MCP tools were sent in full")
    card.get_by_role("button", name="Open in Context").click()
    main = page.locator("main")
    claude = main.get_by_role("group", name="Client").get_by_role("button", name="Claude Code")
    expect(claude).to_have_attribute("aria-pressed", "true")
    fact = page.locator("button.ctx-fact")
    expect(fact).to_have_text(
        re.compile(r"^MCP tools: 2 in full · [\d,]+ characters · tool search off$")
    )
    expect(fact).to_have_class(re.compile(r"\bwarn\b"))
    expect(fact).to_have_css("color", amber(page))
