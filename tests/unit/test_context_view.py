"""The Context read model, from sandbox homes with small fixture chat logs (spec "States")."""

import json
import os
from datetime import UTC, datetime
from pathlib import Path

import pytest

from kitden.context.rules import CodexSkill, codex_rule
from kitden.context.tables import CLAUDE_ALWAYS_FULL, CODEX_INTRO
from kitden.system import claude_desktop_dir
from kitden.views import words
from kitden.views.context_view import _codex_cap, _codex_estimate, _seen, context_view
from kitden.views.inventory import build_inventory
from kitden.views.overview import overview
from kitden.views.skills import short_description
from tests.unit.test_context_claude_log import assistant, list_entry, write_chat
from tests.unit.test_context_claude_tools import FIND, OPEN, SEARCH, delta, shape
from tests.unit.test_context_codex_log import meta, turn, write_log
from tests.unit.test_context_codex_log import skills as codex_list_entry

LONG = "Use it when the task needs a careful plan. " * 30  # 1,290 characters


@pytest.fixture
def home(tmp_path):
    home = tmp_path / "home"
    for root in (".claude", ".codex", ".cursor"):
        (home / root).mkdir(parents=True)
    return home


def skill(folder: Path, name: str, description: str, extra: str = "") -> Path:
    path = folder / name / "SKILL.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\nname: {name}\ndescription: {description}\n{extra}---\nBody.\n")
    return path


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value))


def usage(home: Path, counts: dict[str, int], at_ms: int = 1_762_400_000_000) -> None:
    usage = {n: {"usageCount": c, "lastUsedAt": at_ms} for n, c in counts.items()}
    write_json(home / ".claude.json", {"skillUsage": usage})


def view(home: Path, folder: str | None = None, draft: dict | None = None) -> dict:
    inventory = build_inventory(home)
    answer = context_view(inventory, home, home / ".codex", folder, draft or {})
    return {c["client"]: c for c in answer["clients"]}


def claude_chat(home, skills, *, model="claude-opus-5-5", at="2026-11-06T12:00:00Z", **kw):
    """A chat whose list sends `skills` (name -> sent text, None = name only)."""
    names = list(skills)
    content = "\n".join(f"- {n}: {t}" if t is not None else f"- {n}" for n, t in skills.items())
    entry = list_entry(names, content, at=at, **kw)
    write_chat(home, "p", "chat", [entry, assistant(model)], 100)


def claude_card(home: Path, *records) -> dict:
    """The Claude Code card for a last chat whose log holds a skill list, then `records`. Claude
    Code has the user servers github, sentry and linear."""
    servers = {name: {"command": name} for name in ("github", "sentry", "linear")}
    write_json(home / ".claude.json", {"mcpServers": servers})
    skill(home / ".claude/skills", "alpha", "Does alpha.")
    entries = [list_entry(["alpha"], "- alpha: Does alpha."), *records, assistant()]
    write_chat(home, "p", "chat", entries, 100)
    return view(home)["claude_code"]


# Claude Code


def test_the_card_holds_what_the_chat_sent_for_mcp_tools(home):
    postgres = {"name": "postgres", "error": "x", "errorCode": "ECONNREFUSED"}
    names = delta(
        ["mcp__github__list_issues", "mcp__sentry__find"],
        needsAuthMcpServers=["linear"],
        failedMcpServers=[postgres],
    )
    card = claude_card(home, names, shape(SEARCH, OPEN, FIND))
    assert card["tools"] == {
        "names": {"n": 2, "chars": 43},
        "full": {"n": 2, "chars": 159, "start": 1, "loaded": 1},
        "chars": 202,
        "search": "on",
        "servers": [
            {"name": "linear", "names": 0, "full": 0, "chars": 0, "known": True, "why": "sign_in"},
            {
                "name": "postgres",
                "names": 0,
                "full": 0,
                "chars": 0,
                "known": False,
                "why": "no_answer",
            },
            {"name": "browser", "names": 0, "full": 1, "chars": 91, "known": False, "why": None},
            {"name": "sentry", "names": 1, "full": 1, "chars": 86, "known": True, "why": None},
            {"name": "github", "names": 1, "full": 0, "chars": 25, "known": True, "why": None},
        ],
        "failed": [{"name": "linear", "why": "sign_in"}, {"name": "postgres", "why": "no_answer"}],
    }


def test_mcp_tools_names_alone_and_tools_in_full_alone(home):
    names_only = claude_card(home, delta(["mcp__github__list_issues"]))["tools"]
    assert names_only | {"servers": None} == {
        "names": {"n": 1, "chars": 25},
        "full": None,
        "chars": 25,
        "search": None,
        "servers": None,
        "failed": [],
    }
    only_full = claude_card(home, shape(SEARCH, OPEN))["tools"]
    assert only_full["names"] is None
    assert only_full["full"] == {"n": 1, "chars": 91, "start": 1, "loaded": 0}


def test_the_card_says_off(home):
    assert claude_card(home, shape(OPEN))["tools"]["search"] == "off"


def test_a_chat_with_no_tools_record_has_no_tools_and_other_clients_never_do(home):
    assert claude_card(home)["tools"] is None
    codex_chat(home, ["- a: Does A. (file: /s/a/SKILL.md)"])
    cards = view(home)
    assert set(cards) == {"claude_code", "codex", "cursor"}
    assert all(card["tools"] is None for card in cards.values())


def test_no_chat_has_no_tools(home):
    assert view(home)["claude_code"]["tools"] is None


def test_claude_everything_fits_is_a_fact_and_the_room_is_an_estimate(home):
    own = home / ".claude/skills"
    for name in ("alpha", "beta", "gamma"):
        skill(own, name, f"Does {name}.")
    claude_chat(home, {"alpha": "Does alpha.", "beta": "Does beta.", "gamma": "Does gamma."})
    cc = view(home)["claude_code"]
    # The limit's share is said at the bar (the window card's `share`), so the lede does not
    # say it again.
    assert cc["lede"] == (
        "Every chat starts with a list of your skills. The agent reads it to choose the right "
        "skill."
    )
    assert [w["share"] for w in cc["windows"]] == ["1%", "1%"]
    assert (cc["lamp"], cc["checked"], cc["message"], cc["unit"]) == (
        "ok",
        True,
        None,
        "characters",
    )
    assert cc["fact"] == {
        "date": "Nov 6",
        "surface": "in the Claude app",
        "folder": "/work/a",
        "version": "2.1.311",
        "chat_kind": "you",
    }
    fact, other = cc["windows"]
    assert (fact["title"], fact["models"], fact["tag"], fact["budget"]) == (
        "1M window",
        "Opus 5.5 · in the Claude app",
        "Last chat · Nov 6 · in a",
        30_000,
    )
    assert fact["result"]["say"] == (
        "In your last chat on Nov 6, all 3 skills were sent with their descriptions."
    )
    assert fact["result"]["short"] == "All 3 sent"
    used = fact["result"]["used"]
    assert (
        fact["result"]["room"]
        == f"Estimate: about {30_000 - used:,} characters left before the limit."
    )
    assert (other["title"], other["models"], other["tag"], other["budget"]) == (
        "200K window",
        "",  # no model names written into Kitden
        "Estimate",
        8_000,
    )
    assert (
        other["result"]["say"]
        == "Estimate: On a 200K window, every skill would keep its description."
    )
    assert cc["sides"] == ["Description sent", "Name only"]
    assert [s["side"] for s in cc["skills"]] == [0, 0, 0]
    assert cc["after"] is None
    assert cc["how"][0] == (
        "Last chat: the list Claude Code 2.1.311 sent on Nov 6 in the Claude app, "
        "read from its chat log."
    )


def test_the_command_in_brackets_counts_in_the_size_of_the_list(home):
    # Claude Code sends `alpha-local (alpha)`: Kitden counts the text it sent, name only or not.
    for name in ("alpha-local", "beta"):
        skill(home / ".claude/skills", name, f"Does {name}.")
    entry = "- alpha-local (alpha): Does alpha-local."
    content = f"{entry}\n- beta: Does beta."
    write_chat(home, "p", "chat", [list_entry(["alpha-local", "beta"], content), assistant()], 100)
    fact, other = view(home)["claude_code"]["windows"]
    assert (fact["result"]["sent"]["alpha-local"], fact["result"]["used"]) == (
        len(entry),
        len(content),
    )
    assert (other["result"]["sent"]["alpha-local"], other["result"]["used"]) == (
        len(entry),
        len(content),
    )
    content = "- alpha-local (alpha)\n- beta: Does beta."
    write_chat(home, "p", "chat", [list_entry(["alpha-local", "beta"], content), assistant()], 100)
    assert view(home)["claude_code"]["windows"][0]["result"]["used"] == len(content)


def test_claude_too_many_names_the_count(home):
    own = home / ".claude/skills"
    for name in ("alpha", "beta", "gamma", "delta"):
        skill(own, name, LONG[:1000])
    write_json(home / ".claude/settings.json", {"env": {"SLASH_COMMAND_TOOL_CHAR_BUDGET": "2100"}})
    usage(home, {"alpha": 9, "beta": 5, "gamma": 2, "delta": 1})
    claude_chat(
        home,
        {"alpha": LONG[:1000], "beta": LONG[:1000], "gamma": None, "delta": None},
        model="claude-sonnet-4-6",
        at="2026-11-07T12:00:00Z",
    )
    cc = view(home)["claude_code"]
    assert (cc["lamp"], cc["checked"], cc["message"]) == ("warn", True, None)
    [fact] = cc["windows"]
    assert (fact["title"], fact["models"], fact["budget"]) == (
        "2,100 characters",
        "Set in Claude Code settings",
        2100,
    )
    assert fact["result"]["say"] == (
        "In your last chat on Nov 7, 2 of 4 skills showed only a name. "
        "The agent may not have used them."
    )
    assert fact["result"]["short"] == "2 of 4 showed only a name"
    assert fact["result"]["misfit"] == {"kind": "name", "n": 2, "names": ["gamma", "delta"]}
    assert fact["result"]["room"] is None
    assert set(fact["result"]["sent"]) == {"alpha", "beta"}
    assert fact["result"]["over"] == {"gamma": 1002, "delta": 1002}
    assert {s["name"]: s["side"] for s in cc["skills"]} == {
        "alpha": 0,
        "beta": 0,
        "gamma": 1,
        "delta": 1,
    }


def test_skills_set_to_name_only_after_the_chat_keep_the_last_chat_result(home):
    own = home / ".claude/skills"
    for name in ("alpha", "beta", "gamma", "delta"):
        skill(own, name, LONG[:1000])
    settings = {
        "env": {"SLASH_COMMAND_TOOL_CHAR_BUDGET": "2100"},
        "skillOverrides": {"gamma": "name-only", "delta": "name-only"},
    }
    write_json(home / ".claude/settings.json", settings)
    usage(home, {"alpha": 9, "beta": 5, "gamma": 2, "delta": 1})
    claude_chat(home, {"alpha": LONG[:1000], "beta": LONG[:1000], "gamma": None, "delta": None})
    cc = view(home)["claude_code"]
    # The fact, the lamp, the hatched part and the room all come from the last chat.
    result = cc["windows"][0]["result"]
    assert result["say"].startswith("In your last chat on Nov 6, 2 of 4 skills showed only a name.")
    assert cc["lamp"] == "warn"
    assert result["over"] == {"gamma": 1002, "delta": 1002}
    assert result["room"] is None


def before_the_chat(path: Path) -> None:
    """The settings file last changed on Nov 1, before the chats of these tests (Nov 6)."""
    when = datetime(2026, 11, 1, tzinfo=UTC).timestamp()
    os.utime(path, (when, when))


def chosen_home(home, overrides):
    """Four long skills, a limit of 2,100 characters, and these skills set to Name only."""
    own = home / ".claude/skills"
    for name in ("alpha", "beta", "gamma", "delta"):
        skill(own, name, LONG[:1000])
    settings = {"env": {"SLASH_COMMAND_TOOL_CHAR_BUDGET": "2100"}, "skillOverrides": overrides}
    write_json(home / ".claude/settings.json", settings)
    usage(home, {"alpha": 9, "beta": 5, "gamma": 2, "delta": 1})


def test_skills_set_to_name_only_before_the_chat_are_a_choice_not_a_misfit(home):
    chosen_home(home, {"gamma": "name-only", "delta": "name-only"})
    before_the_chat(home / ".claude/settings.json")
    claude_chat(home, {"alpha": LONG[:1000], "beta": LONG[:1000], "gamma": None, "delta": None})
    cc = view(home)["claude_code"]
    result = cc["windows"][0]["result"]
    assert result["say"] == (
        "In your last chat on Nov 6, all 4 skills were sent; 2 showed only a name, as you chose."
    )
    assert (cc["lamp"], result["misfit"], result["over"]) == ("ok", None, {})
    assert result["short"] == "All 4 sent"
    assert result["room"] is not None
    # The Overview has no card for a choice.
    clients = context_view(build_inventory(home), home, home / ".codex", None, {})["clients"]
    cards = overview(build_inventory(home), [], None, context_cards=clients)["cards"]
    assert not [c for c in cards if c["icon"] == "gauge"]


def test_a_choice_and_a_misfit_are_told_apart(home):
    chosen_home(home, {"delta": "name-only"})
    before_the_chat(home / ".claude/settings.json")
    claude_chat(home, {"alpha": LONG[:1000], "beta": LONG[:1000], "gamma": None, "delta": None})
    cc = view(home)["claude_code"]
    result = cc["windows"][0]["result"]
    assert result["say"] == (
        "In your last chat on Nov 6, 1 of 4 skills showed only a name. The agent may not have "
        "used it. 1 more showed only a name, as you chose."
    )
    assert (cc["lamp"], result["misfit"], result["over"]) == (
        "warn",
        {"kind": "name", "n": 1, "names": ["gamma"]},
        {"gamma": 1002},
    )


def test_name_only_the_rule_needs_to_rebuild_the_list_is_a_choice(home):
    # The settings changed after the chat, but with gamma on, the rule would have sent its
    # description: only its Name only setting explains the list.
    own = home / ".claude/skills"
    for name in ("alpha", "beta", "gamma"):
        skill(own, name, f"Does {name}.")
    write_json(home / ".claude/settings.json", {"skillOverrides": {"gamma": "name-only"}})
    claude_chat(home, {"alpha": "Does alpha.", "beta": "Does beta.", "gamma": None})
    cc = view(home)["claude_code"]
    assert cc["checked"] is True
    assert cc["windows"][0]["result"]["say"] == (
        "In your last chat on Nov 6, all 3 skills were sent; 1 showed only a name, as you chose."
    )
    assert cc["lamp"] == "ok"


def test_without_a_check_name_only_is_told_as_set_now(home):
    skill(home / ".claude/skills", "alpha", "Does alpha.")
    skill(home / ".claude/skills", "beta", "Does beta.")
    write_json(home / ".claude/settings.json", {"skillOverrides": {"beta": "name-only"}})
    claude_chat(home, {"alpha": "Does alpha.", "beta": None}, model="claude-new-9")
    cc = view(home)["claude_code"]
    assert cc["checked"] is False
    result = cc["windows"][0]["result"]
    assert result["say"] == (
        "In your last chat on Nov 6, all 2 skills were sent; 1 showed only a name and is set to "
        "Name only now."
    )
    # Kitden cannot judge that chat: grey, not green, and no Overview card.
    assert (cc["lamp"], result["misfit"]) == ("none", None)
    clients = context_view(build_inventory(home), home, home / ".codex", None, {})["clients"]
    cards = overview(build_inventory(home), [], None, context_cards=clients)["cards"]
    assert not [c for c in cards if c["icon"] == "gauge"]


def test_without_a_check_every_skill_sent_with_its_description_stays_green(home):
    skill(home / ".claude/skills", "alpha", "Does alpha.")
    claude_chat(home, {"alpha": "Does alpha."}, model="claude-new-9")
    cc = view(home)["claude_code"]
    assert (cc["checked"], cc["lamp"], cc["windows"][0]["result"]["misfit"]) == (False, "ok", None)


def test_the_check_that_never_ran_is_not_called_a_mismatch(home):
    skill(home / ".claude/skills", "alpha", "Does alpha.")
    claude_chat(home, {"alpha": "Does alpha."}, model="claude-new-9")
    how = view(home)["claude_code"]["how"]
    assert how[2].endswith("This time Kitden could not run the check, so it shows no estimate.")


def test_a_check_that_ran_and_differs_says_so(home):
    skill(home / ".claude/skills", "alpha", "Does alpha.")
    skill(home / ".claude/skills", "beta", "Does beta.")
    claude_chat(home, {"alpha": "Does alpha.", "beta": None})
    how = view(home)["claude_code"]["how"]
    assert how[2].endswith("This time it does not, so Kitden shows no estimate.")


def test_one_skill_and_a_bad_timestamp_read_plainly(home):
    skill(home / ".claude/skills", "alpha", "Does alpha.")
    claude_chat(home, {"alpha": "Does alpha."}, at="not a time")
    cc = view(home)["claude_code"]
    [fact, *_] = cc["windows"]
    assert fact["result"]["say"] == (
        "In your last chat, your one skill was sent with its description."
    )
    assert fact["tag"] == "Last chat · in a"
    assert cc["how"][0] == (
        "Last chat: the list Claude Code 2.1.311 sent in the Claude app, read from its chat log."
    )


def test_one_skill_with_only_a_name(home):
    claude_chat(home, {"alpha": None})
    say = view(home)["claude_code"]["windows"][0]["result"]["say"]
    assert say == (
        "In your last chat on Nov 6, 1 of 1 skill showed only a name. The agent may not have "
        "used it."
    )


def test_an_unreadable_log_with_no_version_names_no_version(home):
    skill(home / ".claude/skills", "alpha", "Does alpha.")
    entry = list_entry("alpha", "- alpha: A.", version=None)  # names in an unknown shape
    write_chat(home, "p", "chat", [entry], 100)
    assert view(home)["claude_code"]["message"] == (
        "Kitden cannot read chat logs of this version of Claude Code yet, so it shows no result "
        "and no estimate."
    )


def test_a_second_window_that_drops_skills(home):
    own = home / ".claude/skills"
    names = [f"s{i}" for i in range(1, 9)]
    for name in names:
        skill(own, name, LONG[:1000])
    claude_chat(home, dict.fromkeys(names, LONG[:1000]))
    cc = view(home)["claude_code"]
    assert cc["checked"] is True
    other = cc["windows"][1]["result"]
    assert other["say"] == (
        "Estimate: On a 200K window, 1 of 8 skills would show only a name. "
        "The agent may not use it."
    )
    assert other["short"] == "1 of 8 would show only a name"
    assert other["misfit"] == {"kind": "name", "n": 1}
    assert cc["windows"][0]["result"]["misfit"] is None


def test_a_rule_that_does_not_rebuild_the_list_shows_no_estimate(home):
    own = home / ".claude/skills"
    skill(own, "alpha", "Does alpha.")
    skill(own, "beta", "Does beta.")
    # Everything fits in 30,000 characters, yet the log shows beta as a name only.
    claude_chat(home, {"alpha": "Does alpha.", "beta": None})
    cc = view(home)["claude_code"]
    assert cc["checked"] is False
    assert cc["message"] is None  # the reason is under "How this is counted"
    assert [w["tag"] for w in cc["windows"]] == ["Last chat · Nov 6 · in a"]
    assert cc["windows"][0]["result"]["say"].startswith("In your last chat on Nov 6, 1 of 2")
    assert cc["after"] is None


def test_a_name_only_skill_with_no_file_means_no_check(home):
    claude_chat(home, {"plug:alpha": None})  # no file on disk: its size is not known
    cc = view(home)["claude_code"]
    assert (cc["checked"], cc["message"]) == (False, None)
    assert cc["windows"][0]["result"]["over"] == {}


def test_no_chat_yet(home):
    skill(home / ".claude/skills", "alpha", "Does alpha.")
    cc = view(home)["claude_code"]
    assert cc["message"] == (
        "No Claude Code chat yet. Open one chat, and Kitden will show what Claude Code sent."
    )
    assert (cc["lamp"], cc["fact"], cc["windows"], cc["checked"]) == ("none", None, [], False)
    assert cc["sides"] == ["Skills found", "Name only"]
    assert [(s["name"], s["side"]) for s in cc["skills"]] == [("alpha", 0)]


def test_unreadable_log(home):
    skill(home / ".claude/skills", "alpha", "Does alpha.")
    entry = list_entry("alpha", "- alpha: A.", version="2.2.0")  # names in an unknown shape
    write_chat(home, "p", "chat", [entry], 100)
    cc = view(home)["claude_code"]
    assert cc["message"] == (
        "Kitden cannot read chat logs of Claude Code 2.2.0 yet, so it shows no result and no "
        "estimate."
    )
    assert (cc["lamp"], cc["fact"], cc["windows"]) == ("none", None, [])
    assert [s["name"] for s in cc["skills"]] == ["alpha"]


def test_no_skills(home):
    views = view(home)
    for client in ("claude_code", "codex", "cursor"):
        assert views[client]["message"] == "There is nothing to fit."
        assert views[client]["skills"] == []
        assert views[client]["lamp"] == "none"


def test_a_picked_project_without_its_own_chat_says_no_chat_yet(home, tmp_path):
    skill(home / ".claude/skills", "alpha", "Does alpha.")
    claude_chat(home, {"alpha": "Does alpha."}, folder="/work/a")
    other = tmp_path / "work/b"
    other.mkdir(parents=True)
    cc = view(home, folder=str(other))["claude_code"]
    assert cc["message"].startswith("No Claude Code chat yet.")
    assert (cc["fact"], cc["windows"]) == (None, [])


def test_a_budget_setting_that_is_not_a_number_is_ignored(home):
    skill(home / ".claude/skills", "alpha", "Does alpha.")
    write_json(home / ".claude/settings.json", {"env": {"SLASH_COMMAND_TOOL_CHAR_BUDGET": "lots"}})
    claude_chat(home, {"alpha": "Does alpha."}, model="claude-sonnet-4-6")
    cc = view(home)["claude_code"]
    assert [(w["title"], w["budget"]) for w in cc["windows"]] == [
        ("200K window", 8_000),
        ("1M window", 30_000),
    ]


def budgets(home) -> list[int]:
    return [w["budget"] for w in view(home)["claude_code"]["windows"]]


def fraction_home(home, settings):
    skill(home / ".claude/skills", "alpha", "Does alpha.")
    write_json(home / ".claude/settings.json", settings)
    claude_chat(home, {"alpha": "Does alpha."}, model="claude-sonnet-4-6")


def test_a_budget_fraction_changes_the_limit_and_says_so(home):
    fraction_home(home, {"skillListingBudgetFraction": 0.02})
    cc = view(home)["claude_code"]
    assert [(w["title"], w["budget"]) for w in cc["windows"]] == [
        ("200K window", 16_000),
        ("1M window", 60_000),
    ]
    sentence = (
        "The limit is skillListingBudgetFraction in Claude Code's settings: 2% of the context "
        "window."
    )
    assert sentence in cc["how"]
    fraction_home(home, {"skillListingBudgetFraction": 0.015})
    assert budgets(home) == [12_000, 45_000]
    assert "1.5% of the context window." in " ".join(view(home)["claude_code"]["how"])


@pytest.mark.parametrize("value", [0, -0.5, 1.5, True, "0.02", None])
def test_a_budget_fraction_that_is_not_allowed_is_ignored(home, value):
    fraction_home(home, {"skillListingBudgetFraction": value})
    cc = view(home)["claude_code"]
    assert budgets(home) == [8_000, 30_000]
    assert not any("skillListingBudgetFraction" in line for line in cc["how"])


def test_the_fixed_budget_wins_over_the_fraction(home):
    settings = {"env": {"SLASH_COMMAND_TOOL_CHAR_BUDGET": "9000"}}
    fraction_home(home, settings | {"skillListingBudgetFraction": 0.05})
    cc = view(home)["claude_code"]
    assert budgets(home) == [9000]
    assert not any("skillListingBudgetFraction" in line for line in cc["how"])


def test_the_budget_fraction_of_a_project_applies_to_that_project_only(home, tmp_path):
    project = tmp_path / "work/a"
    skill(home / ".claude/skills", "alpha", "Does alpha.")
    write_json(home / ".claude/settings.json", {"skillListingBudgetFraction": 0.05})
    write_json(project / ".claude/settings.json", {"skillListingBudgetFraction": 0.02})
    claude_chat(home, {"alpha": "Does alpha."}, model="claude-sonnet-4-6", folder=str(project))
    assert budgets(home) == [16_000, 60_000]
    other = tmp_path / "work/b"
    claude_chat(home, {"alpha": "Does alpha."}, model="claude-sonnet-4-6", folder=str(other))
    assert budgets(home) == [40_000, 150_000]


def test_a_description_cap_setting_replaces_1536(home):
    own = home / ".claude/skills"
    skill(own, "alpha", "x" * 1000)
    write_json(home / ".claude/settings.json", {"skillListingMaxDescChars": 500})
    claude_chat(home, {"alpha": "x" * 500}, model="claude-sonnet-4-6")
    cc = view(home)["claude_code"]
    assert cc["windows"][0]["result"]["sent"] == {"alpha": len("alpha") + 4 + 500}
    assert "500 characters." in " ".join(cc["how"])
    for bad in (0, -5, 1.5, True, "500"):
        write_json(home / ".claude/settings.json", {"skillListingMaxDescChars": bad})
        how = " ".join(view(home)["claude_code"]["how"])
        assert "skillListingMaxDescChars" not in how


def test_the_project_settings_of_the_chat_set_the_limit(home, tmp_path):
    project = tmp_path / "work/a"
    skill(home / ".claude/skills", "alpha", "Does alpha.")
    write_json(home / ".claude/settings.json", {"env": {"SLASH_COMMAND_TOOL_CHAR_BUDGET": 9000}})
    write_json(project / ".claude/settings.json", {"env": {"SLASH_COMMAND_TOOL_CHAR_BUDGET": 7000}})
    claude_chat(home, {"alpha": "Does alpha."}, folder=str(project))
    assert view(home)["claude_code"]["windows"][0]["budget"] == 7000


def test_a_model_not_in_the_table_gets_the_fact_and_no_estimate(home):
    skill(home / ".claude/skills", "alpha", "Does alpha.")
    claude_chat(home, {"alpha": "Does alpha."}, model="claude-new-9")
    cc = view(home)["claude_code"]
    assert (cc["checked"], cc["message"]) == (False, None)
    [fact] = cc["windows"]
    assert fact["budget"] is None
    assert fact["result"]["say"] == (
        "In your last chat on Nov 6, your one skill was sent with its description."
    )
    assert fact["result"]["room"] is None


def draft_home(home):
    """x is set to Name only and used most; the room fits one long description."""
    own = home / ".claude/skills"
    skill(own, "x", LONG[:1000])
    skill(own, "a", LONG[:1000])
    skill(own, "b", LONG[:400])
    skill(own, "c", LONG[:400])
    write_json(
        home / ".claude/settings.json",
        {"env": {"SLASH_COMMAND_TOOL_CHAR_BUDGET": "1050"}, "skillOverrides": {"x": "name-only"}},
    )
    usage(home, {"x": 100, "a": 10, "b": 5, "c": 1})
    claude_chat(home, {"x": None, "a": LONG[:1000], "b": None, "c": None})


def test_a_draft_name_only_shows_after_apply_with_both_sides(home):
    draft_home(home)
    cc = view(home)["claude_code"]
    assert cc["checked"] is True
    assert {s["name"]: s["state"] for s in cc["skills"]}["x"] == "name-only"
    assert cc["after"] is None

    freed = view(home, draft={"claude_code": {"a": "name-only"}})["claude_code"]["after"]
    # The limit is the setting, not the window: the sentence does not name a window.
    assert freed["say"] == (
        "After Apply, estimate: With this limit, everything would fit. 2 skills show only a "
        "name, as you chose. b and c get descriptions."
    )
    assert (freed["gets"], freed["loses"]) == (["b", "c"], [])
    assert freed["say"].endswith("b and c get descriptions.")

    taken = view(home, draft={"claude_code": {"x": "on"}})["claude_code"]["after"]
    assert (taken["gets"], taken["loses"]) == ([], ["a"])
    assert taken["say"].endswith("a loses its description.")
    assert set(taken["result"]["sent"]) == {"x"}


def test_a_draft_that_changes_nothing_shows_no_after(home):
    draft_home(home)
    cc = view(home, draft={"claude_code": {"x": "name-only"}})["claude_code"]
    assert cc["after"] is None


def test_no_after_apply_when_the_check_fails(home):
    skill(home / ".claude/skills", "alpha", "Does alpha.")
    skill(home / ".claude/skills", "beta", "Does beta.")
    claude_chat(home, {"alpha": "Does alpha.", "beta": None})
    cc = view(home, draft={"claude_code": {"alpha": "off"}})["claude_code"]
    assert (cc["checked"], cc["after"]) == (False, None)


def test_plugin_skills_have_no_switch_in_claude_code(home):
    install = home / ".claude/plugins/cache/market/plug/1.0.0"
    skill(install / "skills", "tool", "Does tool.")
    write_json(
        home / ".claude/plugins/installed_plugins.json",
        {"plugins": {"plug@market": [{"installPath": str(install)}]}},
    )
    skill(home / ".claude/skills", "own", "Does own.")
    claude_chat(home, {"plug:tool": "Does tool.", "own": "Does own.", "dataviz": "Charts."})
    rows = {s["name"]: s for s in view(home)["claude_code"]["skills"]}
    assert rows["plug:tool"]["shown"] == "tool"
    # The plugin part comes from the model, so the page does not cut names apart.
    assert rows["plug:tool"]["plugin"] == "plug"
    assert rows["own"]["plugin"] is None and rows["dataviz"]["plugin"] is None
    assert rows["plug:tool"]["item"] is not None
    assert rows["plug:tool"]["switch"] == []
    assert "plugin" in rows["plug:tool"]["note"]
    assert rows["own"]["switch"] == ["on", "name-only", "off"]
    assert rows["dataviz"]["item"] is None
    assert rows["dataviz"]["switch"] == ["on", "name-only", "off"]
    assert rows["dataviz"]["note"] == (
        "Name only frees 9 characters. The agent no longer sees when to use it."
    )
    assert rows["dataviz"]["built_in"] is True
    assert rows["own"]["built_in"] is False
    assert rows["plug:tool"]["built_in"] is False


def test_a_built_in_skill_shows_the_state_its_settings_give_it(home):
    write_json(home / ".claude/settings.json", {"skillOverrides": {"dataviz": "name-only"}})
    claude_chat(home, {"dataviz": None, "loop": "Loops.", "schedule": "Runs later."})
    rows = {s["name"]: s for s in view(home)["claude_code"]["skills"]}
    assert (rows["dataviz"]["state"], rows["loop"]["state"]) == ("name-only", "on")
    assert rows["dataviz"]["note"] == words.NOTE_NAME_ONLY
    # Built in, but nobody checked that a rule reaches it: no switch, and the note says so.
    assert (rows["schedule"]["switch"], rows["schedule"]["built_in"]) == ([], True)
    assert rows["schedule"]["note"] == words.NOTE_BUILT_IN


def test_a_project_file_decides_a_built_in_skills_state_over_the_users(home):
    project = home / "work/a"
    write_json(home / ".claude/settings.json", {"skillOverrides": {"dataviz": "off"}})
    write_json(project / ".claude/settings.local.json", {"skillOverrides": {"dataviz": "on"}})
    claude_chat(home, {"dataviz": "Charts."}, folder=str(project))
    rows = {s["name"]: s for s in view(home)["claude_code"]["skills"]}
    assert rows["dataviz"]["state"] == "on"


def test_a_built_in_skill_that_is_off_stays_on_the_page_after_a_new_chat(home):
    skill(home / ".claude/skills", "alpha", "Does alpha.")
    rules = {"dataviz": "off", "loop": "name-only", "no-such-skill": "off", "schedule": "off"}
    write_json(home / ".claude/settings.json", {"skillOverrides": rules})
    claude_chat(home, {"alpha": "Does alpha."})
    rows = {s["name"]: s for s in view(home)["claude_code"]["skills"]}
    # Only what a switch here can turn on again; a rule for another name is not a skill we know.
    assert set(rows) == {"alpha", "dataviz"}
    off = rows["dataviz"]
    assert (off["side"], off["state"], off["built_in"]) == (None, "off", True)
    assert off["switch"] == ["on", "name-only", "off"]
    assert off["note"] == words.NOTE_OFF


def test_a_skill_off_in_settings_but_in_the_last_list_says_it_is_off(home):
    write_json(home / ".claude/settings.json", {"skillOverrides": {"dataviz": "off"}})
    claude_chat(home, {"dataviz": "Charts."})
    (row,) = view(home)["claude_code"]["skills"]
    assert (row["side"], row["state"], row["note"]) == (0, "off", words.NOTE_OFF)


def test_a_built_in_set_to_name_only_in_the_tray_is_in_the_estimate(home):
    skill(home / ".claude/skills", "alpha", LONG[:1000])
    built_in = ("dataviz", "simplify", "loop", "run", "code-review")
    claude_chat(
        home, dict.fromkeys(built_in, "x" * 1536) | {"alpha": None}, model="claude-sonnet-4-6"
    )
    draft = {"claude_code": {"dataviz": "name-only"}}
    cc = view(home, draft=draft)["claude_code"]
    assert cc["checked"] is True
    assert cc["after"]["gets"] == ["alpha"]


def plugin(home, name="plug", market="market", *, on=True, skills=("tool",), enabled=None):
    """An installed user plugin with skills, a command, an agent and a server."""
    key = f"{name}@{market}"
    folder = home / ".claude/plugins/cache" / market / name / "1.0"
    for one in skills:
        skill(folder / "skills", one, f"Does {one}.")
    for part in ("commands/start.md", "agents/helper.md"):
        (folder / part).parent.mkdir(parents=True, exist_ok=True)
        (folder / part).write_text("---\ndescription: Starts.\n---\n")
    write_json(folder / ".mcp.json", {"mcpServers": {"docs": {"command": "docs"}}})
    path = home / ".claude/plugins/installed_plugins.json"
    known = json.loads(path.read_text())["plugins"] if path.exists() else {}
    write_json(path, {"plugins": known | {key: [{"installPath": str(folder)}]}})
    settings = home / ".claude/settings.json"
    data = json.loads(settings.read_text()) if settings.exists() else {}
    data["enabledPlugins"] = data.get("enabledPlugins", {}) | {key: on}
    write_json(settings, data)
    return key


def test_mcp_tools_of_a_plugins_server_and_a_server_by_its_wire_name_are_known(home):
    plugin(home)
    failed = {"name": "plugin:plug:docs", "error": "x", "errorCode": "CONNECTION_CLOSED"}
    names = delta(["mcp__plugin_plug_docs__search"], failedMcpServers=[failed])
    servers = claude_card(home, names)["tools"]["servers"]
    assert [(s["name"], s["names"], s["known"], s["why"]) for s in servers] == [
        ("plugin:plug:docs", 1, True, "closed")
    ]


def rows_of(home, **kw):
    return {s["name"]: s for s in view(home, **kw)["claude_code"]["skills"]}


def test_your_own_skill_that_is_off_is_not_lost(home):
    # In the last list, and turned off since.
    skill(home / ".claude/skills", "alpha", "Does alpha.")
    # Off before the last chat.
    skill(home / ".claude/skills", "beta", "Does beta.")
    write_json(home / ".claude/settings.json", {"skillOverrides": {"alpha": "off", "beta": "off"}})
    claude_chat(home, {"alpha": "Does alpha.", "dataviz": "Charts."})
    rows = rows_of(home)
    for name, side in (("alpha", 0), ("beta", None)):
        row = rows[name]
        assert (row["side"], row["state"], row["note"]) == (side, "off", words.NOTE_OFF)
        assert row["item"] is not None and row["switch"] == ["on", "name-only", "off"]
        assert row["source"] == "Your skills"


def test_a_skill_turned_off_after_the_chat_keeps_the_chats_check(home):
    eight_skills(home, model="claude-sonnet-4-6")
    assert view(home)["claude_code"]["checked"] is True
    before = view(home)["claude_code"]["windows"][0]["result"]
    write_json(home / ".claude/settings.json", {"skillOverrides": {"s1": "off"}})
    cc = view(home)["claude_code"]
    # The chat listed it, so it was not off then: the rule still rebuilds that list.
    assert cc["checked"] is True
    assert cc["windows"][0]["result"] == before


def test_a_skill_set_to_name_only_after_the_chat_keeps_the_chats_check(home):
    eight_skills(home, model="claude-sonnet-4-6")
    write_json(home / ".claude/settings.json", {"skillOverrides": {"s1": "name-only"}})
    cc = view(home)["claude_code"]
    # The chat sent its description, so it was not Name only then.
    assert cc["checked"] is True
    # The limit now has room for the one that had none.
    assert cc["windows"][0]["budget"] == 8_000


def test_a_rule_in_a_projects_file_is_not_one_this_switch_can_change(home):
    project = home / "work/a"
    skill(home / ".claude/skills", "beta", "Does beta.")
    skill(home / ".claude/skills", "gamma", "Does gamma.")
    rules = {"dataviz": "off", "beta": "off", "loop": "on"}
    write_json(project / ".claude/settings.local.json", {"skillOverrides": rules})
    write_json(home / ".claude.json", {"projects": {str(project): {}}})
    claude_chat(home, {"loop": "Loops.", "gamma": "Does gamma."}, folder=str(project))
    rows = rows_of(home, folder=str(project))
    for name in ("dataviz", "beta", "loop"):
        assert rows[name]["switch"] == []
        assert rows[name]["note"] == words.NOTE_PROJECT_RULE.format("a")
        assert rows[name]["held"] is True  # the page says "Off in a" by it (round 4, B2)
    assert rows["gamma"]["switch"] == ["on", "name-only", "off"]
    assert rows["gamma"]["held"] is False


def test_a_skill_the_users_file_turns_off_is_not_held_by_the_chats_project(home):
    # Round 4, B2 (J-08): off for all projects, it read "Off in a" where the chat was in a.
    project = home / "work/a"
    skill(home / ".claude/skills", "beta", "Does beta.")
    skill(home / ".claude/skills", "gamma", "Does gamma.")
    write_json(home / ".claude/settings.json", {"skillOverrides": {"beta": "off"}})
    claude_chat(home, {"gamma": "Does gamma."}, folder=str(project))
    row = rows_of(home)["beta"]
    assert row["state"] == "off" and row["held"] is False


def test_a_command_of_a_plugin_that_is_off_is_off(home):
    plugin(home, on=False)
    claude_chat(home, {"plug:start": "Starts."})
    row = rows_of(home)["plug:start"]
    assert (row["state"], row["note"]) == ("off", words.NOTE_OFF)
    assert row["plugin_switch"]["action"] == "plugin.enable"


def test_your_own_skill_turned_on_again_is_in_the_estimate(home):
    for name in ("alpha", "beta"):
        skill(home / ".claude/skills", name, f"Does {name}.")
    write_json(home / ".claude/settings.json", {"skillOverrides": {"beta": "off"}})
    claude_chat(home, {"alpha": "Does alpha."})
    # Off, it counts for nothing.
    cc = view(home)["claude_code"]
    assert cc["checked"] is True
    assert cc["windows"][1]["result"]["short"] == "All 1 would fit"
    cc = view(home, draft={"claude_code": {"beta": "on"}})["claude_code"]
    assert set(cc["after"]["result"]["sent"]) == {"alpha", "beta"}


def test_a_built_in_skill_turned_on_again_gives_no_estimate_that_leaves_it_out(home):
    skill(home / ".claude/skills", "alpha", "Does alpha.")
    skill(home / ".claude/skills", "beta", "Does beta.")
    write_json(home / ".claude/settings.json", {"skillOverrides": {"dataviz": "off"}})
    claude_chat(home, {"alpha": "Does alpha.", "beta": "Does beta."})
    draft = {"beta": "name-only"}
    assert view(home, draft={"claude_code": draft})["claude_code"]["after"] is not None
    # Its description is in no file, so its size is not known.
    draft |= {"dataviz": "on"}
    assert view(home, draft={"claude_code": draft})["claude_code"]["after"] is None
    # By name only its size is known.
    draft |= {"dataviz": "name-only"}
    after = view(home, draft={"claude_code": draft})["claude_code"]["after"]
    assert (
        after["result"]["used"] == len("alpha") + 4 + 11 + len("beta") + 2 + len("dataviz") + 2 + 2
    )


def test_a_plugins_command_names_its_plugin(home):
    plugin(home)
    claude_chat(home, {"plug:tool": "Does tool.", "plug:start": "Starts."})
    rows = rows_of(home)
    assert rows["plug:tool"]["source"] == rows["plug:start"]["source"] == "Plugin plug"
    assert rows["plug:start"]["item"] is None
    assert rows["plug:start"]["note"] == rows["plug:tool"]["note"] == words.NOTE_PLUGIN_SWITCH


def test_a_skill_from_outside_says_where_it_comes_from_and_why_it_has_no_switch(home):
    sent = {"venture:review": "Reviews.", "anthropic-skills:pdf": "PDF.", "mystery": "What."}
    claude_chat(home, sent | {"ship-local": None, "security-review": None})
    rows = rows_of(home)
    assert rows["venture:review"]["source"] == "venture"
    assert rows["venture:review"]["note"] == words.NOTE_OTHER_PLUGIN.format("venture")
    assert rows["anthropic-skills:pdf"]["source"] == words.SOURCE_APP
    assert rows["anthropic-skills:pdf"]["note"] == words.NOTE_APP
    # Not built in, no plugin and no file: gone since the chat, so not on the page.
    assert "mystery" not in rows
    assert (
        rows["ship-local"]["source"]
        == rows["security-review"]["source"]
        == ("Built into Claude Code")
    )
    assert rows["ship-local"]["switch"] == []
    assert rows["security-review"]["switch"] == ["on", "name-only", "off"]
    # Every skill with no switch says why.
    assert all(r["note"] for r in rows.values() if not r["switch"])


def test_a_plugins_skill_offers_to_turn_its_plugin_off_and_says_what_goes(home):
    plugin(home, skills=("tool", "other"))
    claude_chat(home, {"plug:tool": "Does tool.", "plug:other": None, "plug:start": "Starts."})
    inventory = build_inventory(home)
    (item,) = [i for i in inventory.items if i.name == "plug@market" and i.client == "claude_code"]
    rows = rows_of(home)
    offer = rows["plug:tool"]["plugin_switch"]
    assert offer == rows["plug:start"]["plugin_switch"]
    assert offer == {
        "item": item.id,
        "action": "plugin.disable",
        "label": "Turn off plug",
        # What goes with it, for its tray row too.
        "goes": "Turns off all of plug: 2 skills, 1 command, 1 agent and 1 MCP server.",
        # The three lines of the last list: 24, 13 and 22 characters.
        "say": "Turns off all of plug: 2 skills, 1 command, 1 agent and 1 MCP server. "
        "About 59 fewer characters in the list.",
    }
    assert rows["plug:tool"]["switch"] == []


def test_a_plugin_turned_off_after_the_chat_is_turned_on_again_from_its_skill(home):
    plugin(home, on=False)
    claude_chat(home, {"plug:tool": "Does tool."})
    row = rows_of(home)["plug:tool"]
    assert (row["side"], row["state"], row["source"]) == (0, "off", "Plugin plug")
    assert row["plugin_switch"]["action"] == "plugin.enable"
    assert row["plugin_switch"]["label"] == "Turn on plug"
    # What comes back with it: the switch is the plugin's.
    turns_on = "Turns on all of plug: 1 skill, 1 command, 1 agent and 1 MCP server."
    assert row["plugin_switch"]["say"] == row["plugin_switch"]["goes"] == turns_on
    assert row["note"] == words.NOTE_OFF


def test_an_off_plugins_skills_wait_off_after_a_new_chat_with_the_way_back(home):
    plugin(home, on=False)
    skill(home / ".claude/skills", "alpha", "Does alpha.")
    claude_chat(home, {"alpha": "Does alpha."})
    rows = rows_of(home)
    assert set(rows) == {"alpha", "plug:tool"}
    # Not in the list: it waits off, and its plugin's switch turns it on again.
    row = rows["plug:tool"]
    assert (row["side"], row["state"], row["note"]) == (None, "off", words.NOTE_OFF)
    assert row["plugin_switch"]["label"] == "Turn on plug"


def test_turning_an_off_plugin_on_in_the_preview_counts_its_skills(home):
    plugin(home, on=False)
    skill(home / ".claude/skills", "alpha", "Does alpha.")
    claude_chat(home, {"alpha": "Does alpha."})
    card = view(home, draft={"claude_code": {"plug:tool": "on"}})["claude_code"]
    assert "plug:tool" in card["after"]["result"]["sent"]


def test_two_plugins_with_one_name_offer_no_switch_for_a_command(home):
    plugin(home, market="one")
    plugin(home, market="two")
    claude_chat(home, {"plug:start": "Starts."})
    row = rows_of(home)["plug:start"]
    assert row["plugin_switch"] is None
    assert (row["source"], row["note"]) == ("Plugin plug", words.NOTE_PLUGIN)


def test_a_plugin_a_project_turns_on_itself_has_no_switch_for_all_projects(home):
    plugin(home)
    project = home / "work/a"
    write_json(project / ".claude/settings.json", {"enabledPlugins": {"plug@market": True}})
    write_json(home / ".claude.json", {"projects": {str(project): {}}})
    claude_chat(home, {"plug:tool": "Does tool."}, folder=str(project))
    row = rows_of(home, folder=str(project))["plug:tool"]
    assert (row["plugin_switch"], row["note"]) == (None, words.NOTE_PLUGIN)


def test_a_plugin_of_the_account_is_not_one_the_library_can_turn_off(home):
    write_json(home / ".claude/settings.json", {"enabledPlugins": {"venture@synced": True}})
    claude_chat(home, {"venture:review": "Reviews."})
    row = rows_of(home)["venture:review"]
    assert row["note"] == words.NOTE_OTHER_PLUGIN.format("venture")
    assert row["plugin_switch"] is None


def test_a_plugins_skill_that_was_not_listed_has_its_switch_too(home):
    plugin(home)
    skill(home / ".claude/skills", "alpha", "Does alpha.")
    claude_chat(home, {"alpha": "Does alpha."})
    row = rows_of(home)["plug:tool"]
    assert row["side"] is None
    assert row["plugin_switch"]["label"] == "Turn off plug"
    assert "fewer characters" not in row["plugin_switch"]["say"]


def test_other_skills_and_clients_have_no_plugin_switch(home):
    codex_home(home)
    skill(home / ".claude/skills", "own", "Does own.")
    claude_chat(home, {"own": "Does own.", "dataviz": "Charts."})
    cards = view(home)
    assert all(s["plugin_switch"] is None for c in cards.values() for s in c["skills"])


def test_a_skill_not_in_the_last_list_is_shown_apart(home):
    skill(home / ".claude/skills", "alpha", "Does alpha.")
    skill(home / ".claude/skills", "later", "Added after the chat.")
    claude_chat(home, {"alpha": "Does alpha."})
    rows = {s["name"]: s for s in view(home)["claude_code"]["skills"]}
    assert rows["later"]["side"] is None
    assert rows["later"]["note"] == "It was not in the list of your last chat."


# Codex

CODEX_A = "Turns rough notes into a tidy plan with steps, owners and dates for the week ahead."
CODEX_B = "Checks a pull request for bugs, missing tests and unclear names, then writes a review."
CODEX_C = "Says hello."


def codex_home(home, *, window=None, limit=None):
    """Three skills in ~/.agents/skills; the model cache gives gpt-6-astra `window`."""
    folder = home / ".agents/skills"
    paths = {
        "alpha": str(skill(folder, "alpha", CODEX_A).resolve()),
        "beta": str(skill(folder, "beta", CODEX_B).resolve()),
        "gamma": str(skill(folder, "gamma", CODEX_C).resolve()),
    }
    models = [{"slug": "gpt-6-astra", "display_name": "gpt-6-astra", "context_window": window}]
    if window:
        models.append(
            {"slug": "gpt-6.1-sol", "display_name": "gpt-6.1-sol", "context_window": 500_000}
        )
    write_json(home / ".codex/models_cache.json", {"models": models})
    if limit is not None:
        (home / ".codex/config.toml").write_text(f"[skills]\nmax_context_tokens = {limit}\n")
    return paths


def codex_chat(home, lines, at="2026-10-30T12:00:00Z", windows=(), intro=CODEX_INTRO):
    """`windows`: the model's window each turn's start in the log records. `intro`: the list's
    opening words, which say if descriptions are on; "" for a list with none."""
    rows = [intro, *lines] if intro else lines
    text = "<skills_instructions>\n" + "\n".join(rows) + "\n</skills_instructions>"
    started = [turn_started(w) for w in windows]
    write_log(home / ".codex", "a", [meta(), *started, turn(), codex_list_entry(text, at=at)], 100)


def turn_started(window):
    return {
        "type": "event_msg",
        "payload": {"type": "task_started", "model_context_window": window},
    }


def rule_skills(paths):
    return [
        CodexSkill("alpha", CODEX_A, paths["alpha"]),
        CodexSkill("beta", CODEX_B, paths["beta"]),
        CodexSkill("gamma", CODEX_C, paths["gamma"]),
    ]


def a_budget(paths, wanted):
    """The smallest budget whose rule result passes `wanted`."""
    return next(b for b in range(1, 2000) if wanted(codex_rule(rule_skills(paths), b)))


def window_for(budget):
    """A window whose 2% is `budget`."""
    return next(w for w in range(budget * 50, budget * 50 + 50) if int(w * 0.02) == budget)


def test_codex_cut_short(home):
    paths = codex_home(home, window=1)
    budget = a_budget(paths, lambda fit: fit.cap is not None and fit.cap >= 30)
    cap = codex_rule(rule_skills(paths), budget).cap
    codex_home(home, window=window_for(budget))
    # Codex cut alpha to the shared length; beta one shorter, as a cut can end on a space.
    codex_chat(
        home,
        [
            f"- alpha: {CODEX_A[:cap]} (file: {paths['alpha']})",
            f"- beta: {CODEX_B[: cap - 1]} (file: {paths['beta']})",
            f"- gamma: {CODEX_C} (file: {paths['gamma']})",
        ],
    )
    cx = view(home)["codex"]
    assert cx["lede"].endswith("to choose the right skill.")
    assert (cx["lamp"], cx["unit"], cx["checked"], cx["message"]) == ("warn", "tokens", True, None)
    fact = cx["windows"][0]
    assert fact["share"] == "2%"
    assert fact["tag"] == "Last chat · Oct 30 · in a"
    assert fact["result"]["say"] == (
        f"In your last chat on Oct 30, 2 of 3 descriptions were cut to {cap - 1}–{cap} "
        "characters. The agent saw only their start."
    )
    assert fact["result"]["short"] == "2 of 3 cut short"
    assert fact["result"]["misfit"] == {"kind": "cut", "n": 2, "names": ["alpha", "beta"]}
    assert set(fact["result"]["over"]) == {"alpha", "beta"}
    assert fact["result"]["kept"] == {"alpha": cap, "beta": cap - 1}  # characters the chat sent
    other = cx["windows"][1]
    assert (other["title"], other["tag"], other["budget"]) == ("500K window", "Estimate", 10_000)
    assert other["result"]["say"] == (
        "Estimate: On a 500K window, every skill would keep its full description."
    )
    assert cx["sides"] == ["Full description", "Cut short"]
    rows = {s["name"]: s for s in cx["skills"]}
    assert {n: r["side"] for n, r in rows.items()} == {"alpha": 1, "beta": 1, "gamma": 0}
    assert rows["alpha"]["switch"] == ["on", "off"]
    assert rows["alpha"]["size"] == len(CODEX_A)
    assert cx["how"][2] == (
        "Before it shows an estimate, Kitden checks that the rule cuts the same skills as your "
        "last chat. It does: the same 2."
    )


def test_codex_left_out(home):
    paths = codex_home(home, window=1)
    budget = a_budget(paths, lambda fit: fit.sent == {"alpha": 0, "beta": 0, "gamma": None})
    codex_home(home, window=window_for(budget))
    before_the_chat(Path(paths["gamma"]))
    codex_chat(
        home,
        [f"- alpha: (file: {paths['alpha']})", f"- beta: (file: {paths['beta']})"],
        at="2026-11-07T12:00:00Z",
    )
    cx = view(home)["codex"]
    assert cx["checked"] is True
    fact = cx["windows"][0]
    assert fact["result"]["say"] == (
        "In your last chat on Nov 7, Codex removed every description and left 1 of 3 skills out "
        "of the list. The agent did not see it at all."
    )
    assert fact["result"]["short"] == "1 left out, the rest name only"
    assert fact["result"]["misfit"] == {"kind": "out", "n": 1, "names": ["gamma"]}
    assert "gamma" not in fact["result"]["sent"]
    assert {s["name"]: s["side"] for s in cx["skills"]}["gamma"] == 1


def test_codex_everything_fits_and_a_new_skill_is_not_left_out(home):
    paths = codex_home(home, window=272_000)
    codex_chat(
        home,
        [
            f"- alpha: {CODEX_A} (file: {paths['alpha']})",
            f"- beta: {CODEX_B} (file: {paths['beta']})",
        ],
    )
    cx = view(home)["codex"]
    fact = cx["windows"][0]
    # gamma came after the chat: it was not left out, it was not there.
    assert fact["result"]["say"] == (
        "In your last chat on Oct 30, all 2 skills were sent with full descriptions."
    )
    assert fact["result"]["room"].startswith("Estimate: about ")
    assert fact["result"]["room"].endswith(" tokens left before the limit.")
    assert {s["name"]: s["side"] for s in cx["skills"]}["gamma"] is None


def test_codex_one_skill_and_a_bad_timestamp_read_plainly(home):
    paths = codex_home(home, window=272_000)
    codex_chat(home, [f"- alpha: {CODEX_A} (file: {paths['alpha']})"], at="not a time")
    cx = view(home)["codex"]
    fact = cx["windows"][0]
    assert fact["result"]["say"] == (
        "In your last chat, your one skill was sent with its full description."
    )
    assert fact["tag"] == "Last chat · in a"
    assert cx["how"][0] == (
        "Last chat: the list Codex 0.163.0-alpha.11 sent, read from its chat log."
    )
    assert cx["how"][-2] == (
        "Full sizes come from your skill files today. They may have changed since the chat."
    )
    assert not any("every description fits" in line for line in cx["how"])


def test_codex_check_that_never_ran_is_not_called_a_mismatch(home):
    paths = codex_home(home)  # the model cache gives no window: no limit to run the rule with
    codex_chat(home, [f"- alpha: {CODEX_A} (file: {paths['alpha']})"])
    cx = view(home)["codex"]
    assert cx["checked"] is False
    assert cx["how"][2].endswith(
        "This time Kitden could not run the check, so it shows no estimate."
    )


def test_codex_with_no_files_found_gives_no_full_or_cut_verdict(home):
    codex_home(home, window=272_000)
    codex_chat(
        home,
        [
            # Both about as long: either may be cut (see the tests below).
            f"- north: {CODEX_B[:-2]} (file: /gone/north/SKILL.md)",
            f"- south: {CODEX_B} (file: /gone/south/SKILL.md)",
        ],
        at="2026-10-29T12:00:00Z",
    )
    cx = view(home)["codex"]
    assert (cx["lamp"], cx["checked"], cx["message"]) == ("none", False, None)
    fact = cx["windows"][0]["result"]
    assert fact["say"] == (
        "In your last chat on Oct 29, Codex sent 2 skills. Kitden cannot tell if they were cut: "
        "their files are gone or changed."
    )
    assert fact["links"] == [{"words": "2 skills", "skills": ["north", "south"]}]
    assert fact["room"] is None
    assert fact["over"] == {}
    # No pill on the full or the cut side either.
    rows = {s["name"]: s for s in cx["skills"] if s["name"] in ("north", "south")}
    assert {n: r["side"] for n, r in rows.items()} == {"north": None, "south": None}
    assert rows["north"]["note"] == "Kitden cannot find its file, so it cannot tell if it was cut."


NO_FILE_WHOLE = "Kitden cannot find its file, but it was sent in full."


def gone_lines(sent: dict[str, str]) -> list[str]:
    """Chat lines whose files are gone, each with the text sent."""
    return [f"- {name}: {text} (file: /gone/{name}/SKILL.md)" for name, text in sent.items()]


def sides(cx) -> dict:
    return {s["name"]: (s["side"], s["note"]) for s in cx["skills"]}


def test_a_gone_skill_sent_clearly_shorter_than_another_was_not_cut(home):
    # Codex cuts by adding one character to each description in turn while a token is left:
    # every cut one ends within 4 characters of the longest sent. north is 56 shorter than
    # south, so it went whole; south is the longest, so it may be cut.
    codex_home(home, window=272_000)
    codex_chat(home, gone_lines({"north": CODEX_A[:30], "south": CODEX_B}))
    cx = view(home)["codex"]
    got = sides(cx)
    assert got["north"] == (0, NO_FILE_WHOLE)
    assert got["south"] == (None, "Kitden cannot find its file, so it cannot tell if it was cut.")
    # The verdict leads with what is known, and names the rest.
    fact = cx["windows"][0]["result"]
    assert fact["say"] == (
        "In your last chat on Oct 30, 1 of 2 skills was sent in full. "
        "Kitden cannot tell for the other one: its file is gone or changed."
    )
    assert fact["links"] == [{"words": "the other one", "skills": ["south"]}]
    assert cx["lamp"] == "none"


def test_the_verdict_counts_the_skills_it_cannot_tell(home):
    codex_home(home, window=272_000)
    sent = {"north": CODEX_A[:30], "south": CODEX_B, "east": CODEX_B[:-1], "west": CODEX_B[:-3]}
    codex_chat(home, gone_lines(sent))
    fact = view(home)["codex"]["windows"][0]["result"]
    assert fact["say"] == (
        "In your last chat on Oct 30, 1 of 4 skills was sent in full. "
        "Kitden cannot tell for the other 3: their files are gone or changed."
    )
    assert fact["links"] == [{"words": "the other 3", "skills": ["south", "east", "west"]}]


def test_a_gone_skill_within_4_characters_of_the_longest_stays_unknown(home):
    codex_home(home, window=272_000)
    codex_chat(home, gone_lines({"north": CODEX_B[:-4], "south": CODEX_B}))
    got = sides(view(home)["codex"])
    assert (got["north"][0], got["south"][0]) == (None, None)
    codex_chat(home, gone_lines({"north": CODEX_B[:-5], "south": CODEX_B}))
    assert sides(view(home)["codex"])["north"][0] == 0


def test_a_gone_skill_sent_at_the_1024_cap_was_not_cut(home):
    codex_home(home, window=272_000)
    codex_chat(home, gone_lines({"delta": LONG[:1021] + "..."}))
    assert sides(view(home)["codex"])["delta"] == (0, NO_FILE_WHOLE)


def settled_before_the_chat(home) -> None:
    """Codex's settings last changed before the chat (Oct 30)."""
    when = datetime(2026, 10, 1, tzinfo=UTC).timestamp()
    if not (home / ".codex/config.toml").exists():
        (home / ".codex/config.toml").write_text('model = "gpt-6-astra"\n')
    os.utime(home / ".codex/config.toml", (when, when))


# The window the log records for a 272K model: what is left after Codex's headroom (95%).
USABLE = 258_400


def test_a_list_that_used_less_than_its_limit_had_nothing_cut(home):
    # A cut uses up the room. The chat's limit is at least 2% of the window its log records, so
    # a list under it (5,168 tokens) cut nothing, the longest description too.
    codex_home(home, window=272_000)
    codex_chat(home, gone_lines({"north": CODEX_A[:30], "south": CODEX_B}), windows=[USABLE])
    settled_before_the_chat(home)
    cx = view(home)["codex"]
    assert cx["windows"][0]["result"]["say"] == (
        "In your last chat on Oct 30, all 2 skills were sent with full descriptions."
    )
    assert sides(cx)["south"] == (0, NO_FILE_WHOLE)
    assert cx["lamp"] == "ok"


def test_a_limit_in_the_settings_is_the_chats_limit(home):
    codex_home(home, window=272_000, limit=4_000)
    codex_chat(home, gone_lines({"north": CODEX_A[:30], "south": CODEX_B}))
    settled_before_the_chat(home)
    assert sides(view(home)["codex"])["south"][0] == 0


def test_the_limit_says_nothing_when_the_log_has_no_window(home):
    codex_home(home, window=272_000)
    codex_chat(home, gone_lines({"north": CODEX_A[:30], "south": CODEX_B}))
    settled_before_the_chat(home)
    # The model cache has a window, but it may be another than the chat's.
    assert sides(view(home)["codex"])["south"][0] is None


def test_the_limit_says_nothing_when_the_settings_changed_since(home):
    # They may have held a lower limit in the chat.
    codex_home(home, window=272_000)
    codex_chat(home, gone_lines({"north": CODEX_A[:30], "south": CODEX_B}), windows=[USABLE])
    (home / ".codex/config.toml").write_text('model = "gpt-6-astra"\n')
    assert sides(view(home)["codex"])["south"][0] is None


def test_the_limit_says_nothing_when_the_settings_file_is_gone(home):
    codex_home(home, window=272_000)
    codex_chat(home, gone_lines({"north": CODEX_A[:30], "south": CODEX_B}), windows=[USABLE])
    settled_before_the_chat(home)
    (home / ".codex/config.toml").unlink()
    assert sides(view(home)["codex"])["south"][0] is None


def test_the_limit_says_nothing_when_a_cut_is_seen(home):
    # A cut means the list was at its limit: a list under Kitden's limit then had another one
    # (a profile, a project's settings, `-c`), and the limit proves nothing.
    paths = codex_home(home, window=272_000)
    lines = [f"- alpha: {CODEX_A[:20]} (file: {paths['alpha']})", *gone_lines({"delta": "x" * 18})]
    codex_chat(home, lines, windows=[USABLE])
    settled_before_the_chat(home)
    when = (home / ".codex/config.toml").stat().st_mtime
    os.utime(home / ".codex/models_cache.json", (when, when))  # every other way, it is known
    assert sides(view(home)["codex"])["delta"][0] is None


def test_the_limit_says_nothing_of_a_names_only_list(home):
    # Codex removes every description when the names alone barely fit; the list may then use
    # less than its limit.
    codex_home(home, window=272_000)
    codex_chat(home, gone_lines({"north": "", "south": ""}))
    settled_before_the_chat(home)
    assert {s["side"] for s in view(home)["codex"]["skills"]} == {None}


def test_codex_sends_at_most_1024_characters_and_that_is_not_a_cut(home):
    paths = codex_home(home, window=272_000)
    long = "Plans" * 300  # 1,500 characters
    paths["delta"] = str(skill(home / ".agents/skills", "delta", long).resolve())
    lines = [f"- {s.name}: {s.description} (file: {s.path})" for s in rule_skills(paths)]
    codex_chat(home, [*lines, f"- delta: {long[:1024]} (file: {paths['delta']})"])
    cx = view(home)["codex"]
    assert (cx["lamp"], cx["checked"]) == ("ok", True)
    fact = cx["windows"][0]["result"]
    assert fact["say"] == (
        "In your last chat on Oct 30, all 4 skills were sent with full descriptions."
    )
    assert fact["misfit"] is None
    delta = {s["name"]: s for s in cx["skills"]}["delta"]
    assert delta["side"] == 0
    assert delta["note"] == (
        "Codex sends only the first 1,024 characters of a description. "
        "Off frees room, so long descriptions get cut less."
    )


def test_codex_a_known_cut_is_told_when_another_file_is_gone(home):
    paths = codex_home(home, window=272_000)
    codex_chat(
        home,
        [
            f"- alpha: {CODEX_A[:29]} (file: {paths['alpha']})",
            f"- delta: {CODEX_B[:27]} (file: /gone/delta/SKILL.md)",
        ],
        at="2026-10-29T12:00:00Z",
    )
    cx = view(home)["codex"]
    assert cx["lamp"] == "warn"
    fact = cx["windows"][0]["result"]
    assert fact["say"] == (
        "In your last chat on Oct 29, 1 of 2 descriptions was cut to 29 characters. "
        "The agent saw only its start. Kitden cannot tell for 1 more: its file is gone or changed."
    )
    assert fact["links"][1] == {"words": "1 more", "skills": ["delta"]}
    assert fact["misfit"] == {"kind": "cut", "n": 1, "names": ["alpha"]}
    assert {s["name"]: s["side"] for s in cx["skills"]}["alpha"] == 1


def test_codex_a_skill_written_after_a_names_only_chat_was_not_left_out(home):
    paths = codex_home(home, window=272_000)
    after = datetime(2026, 11, 8, tzinfo=UTC).timestamp()
    os.utime(paths["gamma"], (after, after))
    codex_chat(
        home,
        [f"- alpha: (file: {paths['alpha']})", f"- beta: (file: {paths['beta']})"],
        at="2026-11-07T12:00:00Z",
    )
    cx = view(home)["codex"]
    fact = cx["windows"][0]["result"]
    assert fact["say"] == (
        "In your last chat on Nov 7, Codex removed every description. The agent saw only the names."
    )
    assert fact["misfit"] == {"kind": "cut", "n": 2, "names": ["alpha", "beta"]}
    gamma = {s["name"]: s for s in cx["skills"]}["gamma"]
    assert (gamma["side"], gamma["note"]) == (None, "It was not in the list of your last chat.")


def a_small_window(home, paths, wanted):
    """A 272K last chat that sent everything in full, and a small second window whose rule
    result passes `wanted`."""
    budget = a_budget(paths, wanted)
    small = window_for(budget)
    models = [
        {"slug": "gpt-6-astra", "display_name": "gpt-6-astra", "context_window": 272_000},
        {"slug": "gpt-tiny", "display_name": "gpt-tiny", "context_window": small},
    ]
    write_json(home / ".codex/models_cache.json", {"models": models})
    codex_chat(home, [f"- {s.name}: {s.description} (file: {s.path})" for s in rule_skills(paths)])
    cx = view(home)["codex"]
    assert cx["checked"] is True
    return codex_rule(rule_skills(paths), budget), _size_of(small), cx["windows"][1]["result"]


def _size_of(window):
    return f"{round(window / 1000)}K"


def test_codex_estimate_cut(home):
    paths = codex_home(home)
    fit, size, other = a_small_window(home, paths, lambda f: f.cap is not None and f.cap >= 30)
    about = round(fit.cap / 10) * 10
    assert other["say"] == (
        f"Estimate: On a {size} window, 2 of 3 descriptions would be cut to about {about} "
        "characters."
    )
    assert other["short"] == "2 of 3 would be cut short"
    assert other["misfit"] == {"kind": "cut", "n": 2}
    whole = {s.name: len(s.description) for s in rule_skills(paths)}
    cut = {n: kept for n, kept in fit.sent.items() if kept is not None and kept < whole[n]}
    assert other["kept"] == cut and len(cut) == 2


def test_a_plugin_skill_whose_version_folder_is_gone_is_read_from_the_newer_one(home):
    # Codex removes a plugin's old version folder when it updates it (checked 2026-11-13: an
    # app plugin went from 2.2.1 to 2.2.2 after the chat).
    codex_home(home, window=272_000)
    plugin = home / ".codex/plugins/cache/market/tools"
    skill(plugin / "2.2.2/skills", "helper", "Helps with things.")
    # Codex takes no folder with other characters for a version, nor a file.
    skill(plugin / "2.10 old/skills", "helper", "Not a version folder.")
    (plugin / ".codex-remote-plugin-install.json").write_text("{}")
    gone = plugin / "2.2.1/skills/helper/SKILL.md"
    codex_chat(home, [f"- tools:helper: Helps with things. (file: {gone})"])
    cx = view(home)["codex"]
    row = next(s for s in cx["skills"] if s["name"] == "tools:helper")
    assert (row["side"], row["size"]) == (0, len("Helps with things."))
    assert row["note"] == "Its plugin was updated after the chat; Kitden reads the new version."
    assert cx["checked"] is True


def newer_helper(home, *versions: str) -> str:
    """A plugin skill in these version folders; the chat's line names a version that is gone."""
    plugin = home / ".codex/plugins/cache/market/tools"
    for version in versions:
        skill(plugin / version / "skills", "helper", f"Helps from {version}.")
    return f"- tools:helper: Helps. (file: {plugin / '2.2.1/skills/helper/SKILL.md'})"


def helper_text(home, *versions: str) -> str | None:
    codex_home(home, window=272_000)
    codex_chat(home, [newer_helper(home, *versions)])
    cx = view(home)["codex"]
    return next(s for s in cx["skills"] if s["name"] == "tools:helper")["description"]


def test_a_version_folder_of_any_name_is_found(home):
    # checked 2026-12-03 (codex-rs core-plugins store.rs): the folder is the version in
    # plugin.json, `local` when it has none, and an install replaces the plugin's whole folder.
    assert helper_text(home, "0f3a9c1") == "Helps from 0f3a9c1."


def test_codex_takes_the_local_version_folder_first(home):
    # checked 2026-12-03 (codex-rs core-plugin-common installed.rs active_plugin_version)
    assert helper_text(home, "3.0.0", "local") == "Helps from local."


def test_of_two_version_folders_the_higher_number_is_taken(home):
    assert helper_text(home, "2.2.2", "2.10.0") == "Helps from 2.10.0."


def test_two_version_folders_codex_may_order_otherwise_are_not_guessed(home):
    # Codex orders by semantic version, else by text: "1.10" comes before "1.9" for it.
    assert helper_text(home, "1.9", "1.10") == "Helps."


def test_a_skill_whose_file_moved_is_read_from_its_new_place(home):
    # The chat's file is gone; the skill Codex loads by that name now is elsewhere.
    codex_home(home, window=272_000)
    codex_chat(home, [f"- alpha: {CODEX_A} (file: /old/skills/alpha/SKILL.md)"])
    cx = view(home)["codex"]
    row = next(s for s in cx["skills"] if s["name"] == "alpha")
    assert (row["side"], row["size"]) == (0, len(CODEX_A))
    assert row["note"] == (
        "Its file moved after the chat; Kitden reads the new one. "
        "Off frees room, so long descriptions get cut less."
    )
    assert cx["windows"][0]["result"]["say"] == (
        "In your last chat on Oct 30, your one skill was sent with its full description."
    )


def test_a_moved_skill_whose_description_changed_is_not_read_as_then(home):
    codex_home(home, window=272_000)
    codex_chat(home, ["- alpha: Plans the week. (file: /old/skills/alpha/SKILL.md)"])
    row = next(s for s in view(home)["codex"]["skills"] if s["name"] == "alpha")
    assert (row["side"], row["note"]) == (
        None,
        "Its file moved after the chat and its description changed, so Kitden cannot tell if "
        "it was cut.",
    )


def test_the_newer_version_note_stays_beside_the_skills_own_note(home):
    # A skill that matches an installed one gets its own note too; the newer-version one stays.
    codex_home(home, window=272_000)
    skill(home / ".agents/skills", "helper", "Helps with things.")
    plugin = home / ".codex/plugins/cache/market/tools"
    skill(plugin / "2.2.2/skills", "helper", "Helps with things.")
    gone = plugin / "2.2.1/skills/helper/SKILL.md"
    codex_chat(home, [f"- helper: Helps with things. (file: {gone})"])
    row = next(s for s in view(home)["codex"]["skills"] if s["name"] == "helper")
    assert row["note"] == (
        "Its plugin was updated after the chat; Kitden reads the new version. "
        "Off frees room, so long descriptions get cut less."
    )


def _changed_helper(home):
    """A plugin skill whose update changed its description; its line as the chat sent it."""
    plugin = home / ".codex/plugins/cache/market/tools"
    skill(plugin / "2.2.2/skills", "helper", "Helps with many more things than before.")
    gone = plugin / "2.2.1/skills/helper/SKILL.md"
    return f"- tools:helper: Helps with things. (file: {gone})"


CHANGED = "Kitden cannot tell if it was cut: its file is gone or changed."


def test_a_description_the_update_changed_is_not_counted_as_cut(home):
    # checked 2026-11-22 (real log, Codex 0.169.0): a plugin update made a description longer
    # (139 to 149 characters). The chat had sent the old one whole; Kitden called it cut.
    codex_home(home, window=272_000)
    codex_chat(home, [_changed_helper(home)])
    cx = view(home)["codex"]
    fact = cx["windows"][0]["result"]
    assert fact["say"] == f"In your last chat on Oct 30, Codex sent 1 skill. {CHANGED}"
    assert (fact["misfit"], fact["kept"], fact["over"]) == (None, {}, {})
    row = next(s for s in cx["skills"] if s["name"] == "tools:helper")
    assert (row["side"], row.get("seen")) == (None, None)
    assert row["note"] == (
        "Its plugin was updated after the chat and its description changed, so Kitden cannot "
        "tell if it was cut."
    )
    assert cx["lamp"] == "none"


def _longer_helper(home, new, sent):
    """A plugin skill read from its newer version, where it says `new`; the chat sent `sent`."""
    plugin = home / ".codex/plugins/cache/market/tools"
    skill(plugin / "2.2.2/skills", "helper", new)
    gone = plugin / "2.2.1/skills/helper/SKILL.md"
    return f"- tools:helper: {sent} (file: {gone})"


def test_text_an_update_added_to_a_description_is_not_a_cut(home):
    # The new text starts with what the chat sent, as a cut one does. No skill read from the
    # chat's own file was cut, so this is no cut either.
    codex_home(home, window=272_000)
    line = _longer_helper(home, "Helps with things. And with more.", "Helps with things.")
    codex_chat(home, [line])
    cx = view(home)["codex"]
    fact = cx["windows"][0]["result"]
    assert fact["say"] == f"In your last chat on Oct 30, Codex sent 1 skill. {CHANGED}"
    assert (fact["misfit"], cx["lamp"]) == (None, "none")


def test_a_newer_version_cut_where_the_others_were_cut_is_a_cut(home):
    paths = codex_home(home, window=272_000)
    new = "Helps with things of many kinds, large and small, all week."
    cut = f"- alpha: {CODEX_A[:29]} (file: {paths['alpha']})"
    codex_chat(home, [cut, _longer_helper(home, new, new[:29])])
    fact = view(home)["codex"]["windows"][0]["result"]
    assert fact["say"] == (
        "In your last chat on Oct 30, 2 of 2 descriptions were cut to 29 characters. "
        "The agent saw only their start."
    )
    # At another length it is not known to be a cut.
    codex_chat(home, [cut, _longer_helper(home, new, new[:18])])
    fact = view(home)["codex"]["windows"][0]["result"]
    assert fact["misfit"] == {"kind": "cut", "n": 1, "names": ["alpha"]}


def test_a_changed_description_does_not_fail_the_check_of_the_others(home):
    paths = codex_home(home, window=272_000)
    lines = [f"- {s.name}: {s.description} (file: {s.path})" for s in rule_skills(paths)]
    codex_chat(home, [*lines, _changed_helper(home)])
    cx = view(home)["codex"]
    assert cx["checked"] is True
    fact = cx["windows"][0]["result"]
    # helper's old text is far shorter than beta's: Codex's rule shows it was not cut.
    assert (
        fact["say"] == "In your last chat on Oct 30, all 4 skills were sent with full descriptions."
    )
    assert sides(cx)["tools:helper"] == (
        0,
        "Its description changed after the chat; it was sent in full.",
    )


def test_a_known_cut_is_told_beside_a_changed_description(home):
    paths = codex_home(home, window=272_000)
    # helper sent 18 characters, within 4 of the cut: it may have been cut too.
    codex_chat(home, [f"- alpha: {CODEX_A[:20]} (file: {paths['alpha']})", _changed_helper(home)])
    fact = view(home)["codex"]["windows"][0]["result"]
    assert fact["say"] == (
        "In your last chat on Oct 30, 1 of 2 descriptions was cut to 20 characters. "
        "The agent saw only its start. Kitden cannot tell for 1 more: its file is gone or changed."
    )
    assert fact["misfit"] == {"kind": "cut", "n": 1, "names": ["alpha"]}


def test_codex_estimate_left_out(home):
    paths = codex_home(home)
    wanted = {"alpha": 0, "beta": 0, "gamma": None}
    _, size, other = a_small_window(home, paths, lambda f: f.sent == wanted)
    assert other["say"] == (
        f"Estimate: On a {size} window, 1 of 3 skills would be left out and no description sent."
    )
    assert other["misfit"] == {"kind": "out", "n": 1}


def test_codex_names_only_with_nothing_left_out(home):
    paths = codex_home(home, window=272_000)
    codex_chat(home, [f"- {n}: (file: {paths[n]})" for n in ("alpha", "beta", "gamma")])
    fact = view(home)["codex"]["windows"][0]["result"]
    assert fact["say"] == (
        "In your last chat on Oct 30, Codex removed every description. The agent saw only the "
        "names."
    )


def test_codex_unreadable_log(home):
    codex_home(home, window=272_000)
    odd = codex_list_entry("<skills_instructions>\n- alpha | Does A.\n</skills_instructions>")
    write_log(home / ".codex", "a", [meta(version="0.200.0"), turn(), odd], 100)
    cx = view(home)["codex"]
    assert cx["message"] == (
        "Kitden cannot read chat logs of Codex 0.200.0 yet, so it shows no result and no estimate."
    )
    assert (cx["lamp"], cx["fact"], cx["windows"]) == ("none", None, [])


def test_a_codex_plugin_skill_from_the_log_has_no_item_to_switch(home):
    # Codex's scan has no plugin skill items, and skill.rule refuses a plugin-scope Codex skill,
    # so a plugin skill of the list has no switch; its own skills have On and Off.
    paths = codex_home(home, window=272_000)
    codex_chat(
        home,
        [
            f"- alpha: {CODEX_A} (file: {paths['alpha']})",
            "- plug:tool: Does tool. (file: /p/tool/SKILL.md)",
        ],
    )
    rows = {s["name"]: s for s in view(home)["codex"]["skills"]}
    assert (rows["plug:tool"]["item"], rows["plug:tool"]["switch"]) == (None, [])
    assert rows["alpha"]["switch"] == ["on", "off"]


def test_codex_limit_from_config_toml(home):
    paths = codex_home(home, window=272_000, limit=900)
    codex_chat(
        home,
        [
            f"- {n}: {d} (file: {paths[n]})"
            for n, d in (("alpha", CODEX_A), ("beta", CODEX_B), ("gamma", CODEX_C))
        ],
    )
    cx = view(home)["codex"]
    # One card, by the limit that is set: no estimate at a default limit that is not (round 5, N3).
    [fact] = cx["windows"]
    assert (fact["title"], fact["models"], fact["tag"], fact["budget"]) == (
        "900 tokens",
        "Set in config.toml",
        "Last chat · Oct 30 · in a",
        900,
    )
    # The card says the limit and where it is set: the lede does not, and there is no share.
    assert fact["share"] is None
    assert cx["lede"].endswith("to choose the right skill.")


def test_codex_draft_off_shows_after_apply(home):
    paths = codex_home(home, window=1)
    budget = a_budget(paths, lambda fit: fit.cap is not None and fit.cap >= 30)
    cap = codex_rule(rule_skills(paths), budget).cap
    codex_home(home, window=window_for(budget))
    codex_chat(
        home,
        [
            f"- alpha: {CODEX_A[:cap]} (file: {paths['alpha']})",
            f"- beta: {CODEX_B[:cap]} (file: {paths['beta']})",
            f"- gamma: {CODEX_C} (file: {paths['gamma']})",
        ],
    )
    after = view(home, draft={"codex": {"beta": "off"}})["codex"]["after"]
    assert after["say"].startswith("After Apply, estimate:")
    assert after["gets"] == ["alpha"]
    # Every skill keeps its description: the verdict says the gain, once (04-F19c).
    assert after["say"].endswith("every skill would keep its full description.")


# Cursor


def test_cursor_has_no_verdict(home):
    folder = home / ".cursor/skills"
    skill(folder, "free", "Picks itself.")
    skill(folder, "asked", "Only on request.", "disable-model-invocation: true\n")
    cu = view(home)["cursor"]
    assert cu["message"] == (
        "Kitden cannot see what Cursor sends, so it cannot tell if your skills fit."
    )
    assert cu["lede"].endswith("Cursor does not publish a limit for this list.")
    assert (cu["lamp"], cu["fact"], cu["windows"], cu["checked"], cu["after"]) == (
        "none",
        None,
        [],
        False,
        None,
    )
    assert cu["sides"] == ["The agent can pick it", "Only when you ask"]
    assert {s["name"]: s["side"] for s in cu["skills"]} == {"asked": 1, "free": 0}


def test_cursor_skills_have_no_switch(home):
    skill(home / ".cursor/skills", "free", "Picks itself.")
    [row] = view(home)["cursor"]["skills"]
    assert row["switch"] == []
    assert row["item"] is not None


def test_a_skill_says_its_source_and_a_project_skill_names_its_project(home, tmp_path):
    # A rule for a project's own skill must name that project (changes/actions.py), so the page
    # gets its id; a user skill has none.
    from kitden.model import Project

    project = tmp_path / "work/a"
    write_json(home / ".claude.json", {"projects": {str(project): {}}})
    skill(project / ".claude/skills", "local", "Does local.")
    skill(home / ".claude/skills", "own", "Does own.")
    install = home / ".claude/plugins/cache/market/plug/1.0.0"
    skill(install / "skills", "tool", "Does tool.")
    write_json(
        home / ".claude/plugins/installed_plugins.json",
        {"plugins": {"plug@market": [{"installPath": str(install)}]}},
    )
    sent = {"local": "Does local.", "own": "Does own.", "plug:tool": "Does tool.", "dataviz": "x"}
    claude_chat(home, sent, folder=str(project))
    rows = {s["name"]: (s["project"], s["source"]) for s in view(home)["claude_code"]["skills"]}
    assert rows["local"] == (Project(str(project), True).id, "Project a")
    assert rows["own"] == (None, "Your skills")
    assert rows["plug:tool"] == (None, "Plugin plug")
    assert rows["dataviz"] == (None, "Built into Claude Code")


def test_a_codex_skill_that_is_off_offers_on(home):
    # A skill that is off is not loaded: its item is the one that is off, so it keeps its switch
    # and On sets its `[[skills.config]]` entry back to `enabled = true`.
    paths = codex_home(home, window=272_000)
    with (home / ".codex/config.toml").open("a") as config:
        config.write(f'\n[[skills.config]]\npath = "{paths["beta"]}"\nenabled = false\n')
    codex_chat(
        home,
        [
            f"- alpha: {CODEX_A} (file: {paths['alpha']})",
            f"- beta: {CODEX_B} (file: {paths['beta']})",
        ],
    )
    rows = {s["name"]: s for s in view(home)["codex"]["skills"]}
    assert rows["beta"]["item"] is not None
    assert (rows["beta"]["state"], rows["beta"]["switch"]) == ("off", ["on", "off"])
    assert rows["alpha"]["switch"] == ["on", "off"]


# The window worked out from the list


def eight_skills(home, *, model, sent=7):
    """Eight skills of 1,000 characters; the log sent the first `sent` with a description.
    A limit of 8,000 characters (a 200K window at 4 per token) keeps 7, 6,000 keeps 5, and a
    1M window keeps all 8."""
    names = [f"s{i}" for i in range(1, 9)]
    for name in names:
        skill(home / ".claude/skills", name, LONG[:1000])
    claude_chat(
        home, {n: LONG[:1000] if i < sent else None for i, n in enumerate(names)}, model=model
    )


def test_a_model_not_in_the_table_gets_the_one_window_that_gives_its_list(home):
    eight_skills(home, model="claude-new-9")
    cc = view(home)["claude_code"]
    assert (cc["checked"], cc["message"]) == (True, None)
    fact, other = cc["windows"]
    assert (fact["title"], fact["budget"]) == ("200K window", 8000)
    assert fact["models"] == "New 9 · in the Claude app · worked out from the list"
    assert other["title"] == "1M window"
    assert (
        "The chat log does not say the window. Only a 200K window gives this list, "
        "so Kitden shows it."
    ) in cc["how"]


def test_a_model_that_ran_with_the_other_window_than_the_table_says(home):
    eight_skills(home, model="claude-opus-5-5")
    cc = view(home)["claude_code"]
    assert cc["checked"] is True
    assert cc["windows"][0]["title"] == "200K window"
    assert cc["windows"][0]["models"].endswith("worked out from the list")


@pytest.mark.parametrize(
    ("model", "name"),
    [
        ("claude-sonnet-5-5", "Sonnet 5.5"),
        ("claude-fable-5-2", "Fable 5.2"),
        ("claude-haiku-5-5", "Haiku 5.5"),
    ],
)
def test_the_current_models_are_in_the_table_with_a_1m_window(home, model, name):
    eight_skills(home, model=model, sent=8)
    cc = view(home)["claude_code"]
    assert cc["checked"] is True
    fact, other = cc["windows"]
    assert (fact["title"], fact["models"], fact["budget"]) == (
        "1M window",
        f"{name} · in the Claude app",
        30_000,
    )
    assert (other["title"], other["budget"]) == ("200K window", 8_000)


def test_a_window_with_two_limits_that_give_the_list_shows_no_estimate(home):
    skill(home / ".claude/skills", "alpha", LONG[:1000])
    built_in = ("dataviz", "simplify", "loop", "schedule", "run", "code-review")
    sent = dict.fromkeys(built_in, "x" * 1536) | {"alpha": None}
    # The built-in skills alone pass 8,000 characters: alpha shows a name at 6,000 and at 8,000.
    claude_chat(home, sent, model="claude-new-9")
    cc = view(home)["claude_code"]
    assert cc["checked"] is False
    assert cc["message"] == (
        "Two limits give the list of your last chat, so Kitden shows no estimate."
    )
    [fact] = cc["windows"]
    assert (fact["title"], fact["budget"]) == ("200K window", None)
    assert cc["after"] is None


def test_a_list_every_window_gives_keeps_the_window_unknown(home):
    skill(home / ".claude/skills", "alpha", "Does alpha.")
    claude_chat(home, {"alpha": "Does alpha."}, model="claude-new-9")
    cc = view(home)["claude_code"]
    assert cc["windows"][0]["title"] == "Unknown window"
    assert cc["windows"][0]["models"] == "New 9 · in the Claude app"


def test_a_skill_of_unknown_size_does_not_hide_the_window_when_no_size_changes_the_list(home):
    built_in = ("dataviz", "simplify", "loop", "schedule", "run", "code-review")
    # ghost has no file. The built-in skills alone pass 8,000 characters, so it shows only a
    # name on a 200K window whatever its size, and gets a description on a 1M window.
    claude_chat(
        home, dict.fromkeys(built_in, "x" * 1536) | {"plug:ghost": None}, model="claude-new-9"
    )
    cc = view(home)["claude_code"]
    assert cc["windows"][0]["title"] == "200K window"
    assert cc["checked"] is False


def test_a_skill_the_claude_app_gives_is_read_from_the_apps_folder(home):
    # The Claude app gives Claude Code its own skills (`anthropic-skills:docx`) from its folder;
    # without their size no window gives the list. Here only 30,000 characters (1M window, 3
    # per token) do: the built-ins and own skills take 28,564, helper's 1,538 do not fit.
    own = home / ".claude/skills"
    sent: dict[str, str | None] = dict.fromkeys(sorted(CLAUDE_ALWAYS_FULL), "x" * 1536)
    for i in range(4):
        skill(own, f"own{i}", "y" * 1300)
        sent[f"own{i}"] = "y" * 1300
    sent["app-skills:helper"] = None
    app = claude_desktop_dir(home) / "local-agent-mode-sessions/skills-plugin/org/id/skills"
    skill(app, "helper", "z" * 1536)
    claude_chat(home, sent, model="claude-new-9")
    cc = view(home)["claude_code"]
    assert (cc["checked"], cc["windows"][0]["title"]) == (True, "1M window")


def test_a_skill_added_during_the_chat_does_not_count_against_the_limit(home):
    names = [f"s{i}" for i in range(1, 9)]
    for name in [*names, "late"]:
        skill(home / ".claude/skills", name, LONG[:1000])
    content = "\n".join(f"- {n}: {LONG[:1000]}" if i < 7 else f"- {n}" for i, n in enumerate(names))
    first = list_entry(names, content)
    late = list_entry(["late"], f"- late: {LONG[:1000]}", isInitial=False)
    write_chat(home, "p", "chat", [first, late, assistant("claude-new-9")], 100)
    cc = view(home)["claude_code"]
    assert (cc["checked"], cc["windows"][0]["title"]) == (True, "200K window")


# Review of 2026-11-10


def test_a_window_worked_out_from_the_list_names_no_models_on_the_other_card(home):
    # The table says Opus 5.5 has a 1M window, yet this chat's list is the one of a 200K window.
    eight_skills(home, model="claude-opus-5-5")
    other = view(home)["claude_code"]["windows"][1]
    assert (other["title"], other["models"], other["budget"]) == ("1M window", "", 40_000)


def test_a_missing_description_the_limit_does_not_explain_is_not_blamed_on_room(home):
    own = home / ".claude/skills"
    skill(own, "alpha", "Does alpha.")
    skill(own, "beta", "Does beta.")
    claude_chat(home, {"alpha": "Does alpha.", "beta": None})
    cc = view(home)["claude_code"]
    assert cc["checked"] is False
    notes = {s["name"]: s["note"] for s in cc["skills"]}
    assert notes["beta"] == ("Its description was not sent in your last chat.")


def test_no_room_gives_advice_only_when_a_skill_can_be_switched(home):
    skill(home / ".claude/skills", "alpha", LONG[:1000])
    built_in = ("dataviz", "simplify", "loop", "schedule", "run", "code-review")
    sent = dict.fromkeys(built_in, "x" * 1536) | {"alpha": None}
    claude_chat(home, sent, model="claude-sonnet-4-6")
    cc = view(home)["claude_code"]
    assert cc["checked"] is True
    notes = {s["name"]: s["note"] for s in cc["skills"]}
    # Context suggests a limit: the note names it (round 3, row 7).
    assert notes["alpha"] == f"{words.NOTE_NO_ROOM} Set to 1.3% gives it room."
    # Nobody checked that a rule reaches these three, so none of them can free room.
    unchecked = ("artifact-design", "artifact-capabilities", "schedule")
    sent = dict.fromkeys(unchecked, "x" * 2000) | {"alpha": None}
    write_json(home / ".claude/settings.json", {"skillListingMaxDescChars": 3000})
    claude_chat(home, sent, model="claude-sonnet-4-6", at="2026-11-07T12:00:00Z")
    cc = view(home)["claude_code"]
    notes = {s["name"]: s["note"] for s in cc["skills"]}
    assert "Set a skill" not in notes["alpha"]


def test_no_room_names_the_suggested_limit_else_keeps_the_advice(home):
    eight_skills(home, model="claude-sonnet-4-6")
    notes = {s["name"]: s["note"] for s in view(home)["claude_code"]["skills"]}
    assert notes["s8"] == "No room for its description. Set to 1.1% gives it room."
    # A fixed limit in env: Kitden suggests none, and a skill to switch frees room.
    write_json(home / ".claude/settings.json", {"env": {"SLASH_COMMAND_TOOL_CHAR_BUDGET": "8000"}})
    before_the_chat(home / ".claude/settings.json")
    notes = {s["name"]: s["note"] for s in view(home)["claude_code"]["skills"]}
    assert notes["s8"] == (
        "No room for its description. Set a skill with a description to Name only or Off to "
        "free room."
    )


def test_a_claude_limit_from_settings_is_named_on_the_card_not_in_the_lede(home):
    skill(home / ".claude/skills", "alpha", "Does alpha.")
    write_json(home / ".claude/settings.json", {"env": {"SLASH_COMMAND_TOOL_CHAR_BUDGET": 9000}})
    claude_chat(home, {"alpha": "Does alpha."})
    cc = view(home)["claude_code"]
    [fact] = cc["windows"]
    assert (fact["title"], fact["models"], fact["budget"], fact["share"]) == (
        "9,000 characters",
        "Set in Claude Code settings",
        9_000,
        None,
    )
    assert cc["lede"] == (
        "Every chat starts with a list of your skills. The agent reads it to choose the right "
        "skill."
    )


def test_with_no_chat_the_lede_keeps_the_limit(home):
    skill(home / ".claude/skills", "alpha", "Does alpha.")
    write_json(home / ".claude/settings.json", {"skillListingBudgetFraction": 0.015})
    cc = view(home)["claude_code"]
    assert cc["windows"] == []
    assert cc["lede"].endswith(
        "Your Claude Code settings let this list use 1.5% of the context window."
    )


def test_a_codex_limit_above_the_most_codex_allows_says_so(home):
    paths = codex_home(home, window=272_000, limit=50_000)
    codex_chat(
        home,
        [
            f"- {n}: {d} (file: {paths[n]})"
            for n, d in (("alpha", CODEX_A), ("beta", CODEX_B), ("gamma", CODEX_C))
        ],
    )
    fact = view(home)["codex"]["windows"][0]
    assert (fact["title"], fact["models"], fact["budget"]) == (
        "10,000 tokens",
        "config.toml says 50,000; Codex allows 10,000 at most",
        10_000,
    )
    assert fact["share"] is None
    assert view(home)["codex"]["lede"].endswith("to choose the right skill.")


def test_codex_estimate_says_one_description_for_one_skill():
    one = [CodexSkill("alpha", CODEX_A, "/work/skills/alpha/SKILL.md")]
    budget = next(b for b in range(1, 400) if (codex_rule(one, b).cap or 0) >= 30)
    fit = codex_rule(one, budget)
    assert fit.cap < len(CODEX_A)
    say = _codex_estimate(one, fit, "On a 9K window", "Estimate: {}")["say"]
    about = round(fit.cap / 10) * 10
    assert say == (
        f"Estimate: On a 9K window, 1 of 1 description would be cut to about {about} characters."
    )


def test_codex_estimate_with_a_cut_of_a_few_characters_does_not_round_it_to_zero(home):
    paths = codex_home(home)
    # Which few characters fit depends on how long the test folder's path is.
    fit, size, other = a_small_window(home, paths, lambda f: f.cap is not None and 0 < f.cap < 10)
    characters = "character" if fit.cap == 1 else "characters"
    assert other["say"] == (
        f"Estimate: On a {size} window, 3 of 3 descriptions would be cut to about {fit.cap} "
        f"{characters}."
    )


def test_codex_estimate_that_removes_every_description_says_so():
    # `- ab: (file: p)` and its line break are 16 bytes, 4 tokens; one more character costs a
    # 5th token, so a budget of 4 keeps the name and no description.
    one = [CodexSkill("ab", CODEX_A, "p")]
    fit = codex_rule(one, 4)
    assert (fit.sent, fit.cap) == ({"ab": 0}, 0)
    say = _codex_estimate(one, fit, "On a 1K window", "Estimate: {}")["say"]
    assert say == (
        "Estimate: On a 1K window, Codex would remove every description. "
        "The agent would see only the names."
    )


# The description in a skill's Details


def test_a_skill_gives_its_description_and_how_much_of_it_the_agent_saw(home):
    # `seen`: how many characters of the description the agent got; None when it got all of it.
    paths = codex_home(home, window=272_000)
    codex_chat(
        home,
        [
            f"- alpha: {CODEX_A[:20]} (file: {paths['alpha']})",
            f"- beta: (file: {paths['beta']})",
            f"- gamma: {CODEX_C} (file: {paths['gamma']})",
        ],
    )
    rows = {s["name"]: (s["description"], s["seen"]) for s in view(home)["codex"]["skills"]}
    assert rows == {"alpha": (CODEX_A, 20), "beta": (CODEX_B, 0), "gamma": (CODEX_C, None)}


def test_a_name_only_claude_skill_saw_none_of_its_description(home):
    skill(home / ".claude/skills", "alpha", "Does alpha.")
    skill(home / ".claude/skills", "beta", "Does beta.")
    claude_chat(home, {"alpha": "Does alpha.", "beta": None})
    rows = {s["name"]: (s["description"], s["seen"]) for s in view(home)["claude_code"]["skills"]}
    assert rows["alpha"] == ("Does alpha.", None)
    assert rows["beta"] == ("Does beta.", 0)


def test_a_skill_with_no_chat_gives_its_description_and_no_seen(home):
    skill(home / ".cursor/skills", "free", "Picks itself.")
    [row] = view(home)["cursor"]["skills"]
    assert (row["description"], row["seen"]) == ("Picks itself.", None)


def test_a_description_past_the_client_cap_has_its_tail_grey(home):
    # Claude Code keeps 1,536 characters of a description; Codex 1,021 and `...`.
    long = "word " * 400  # 2,000 characters
    skill(home / ".claude/skills", "alpha", long.strip())
    claude_chat(home, {"alpha": long.strip()[:1536]})
    [row] = [s for s in view(home)["claude_code"]["skills"] if s["name"] == "alpha"]
    assert row["seen"] == 1536

    folder = home / ".agents/skills"
    path = str(skill(folder, "beta", long.strip()).resolve())
    write_json(home / ".codex/models_cache.json", {"models": []})
    codex_chat(home, [f"- beta: {long.strip()[:1021]}... (file: {path})"])
    [row] = [s for s in view(home)["codex"]["skills"] if s["name"] == "beta"]
    assert row["seen"] == 1021


def test_a_huge_cap_setting_does_not_make_a_huge_text(home, monkeypatch):
    # A model Kitden does not know, so it looks for the window whose limit rebuilds the list,
    # and a skill with no file it can find: the check tries that one empty and at the cap.
    skill(home / ".claude/skills", "alpha", "Short.")
    sent = {"alpha": "Short.", "ghost": "From a file Kitden cannot find."}
    claude_chat(home, sent, model="a-model-kitden-does-not-know")
    write_json(home / ".claude/settings.json", {"skillListingMaxDescChars": 10**12})
    from kitden.views import context_view as module

    sizes = []
    run = module._claude_run

    def watched(rows, states, weights, budget, unknown=None, **more):
        sizes.append(len(unknown or ""))
        return run(rows, states, weights, budget, unknown, **more)

    monkeypatch.setattr(module, "_claude_run", watched)
    view(home)
    assert 0 < max(sizes) < 10**7  # the long one was tried, and it was not the cap's size


def test_a_cap_lowered_after_the_chat_does_not_shrink_what_the_chat_sent(home):
    # The chat sent 1,000 characters under a cap of 1,000; the cap is 500 now.
    long = "word " * 400  # 2,000 characters
    skill(home / ".claude/skills", "alpha", long.strip())
    claude_chat(home, {"alpha": long.strip()[:1000]})
    write_json(home / ".claude/settings.json", {"skillListingMaxDescChars": 500})
    card = view(home)["claude_code"]
    [row] = [s for s in card["skills"] if s["name"] == "alpha"]
    assert row["seen"] == 1000
    assert card["windows"][0]["result"]["sent"]["alpha"] == len("alpha") + 4 + 1000


def test_a_skill_added_during_the_chat_got_its_whole_description_past_the_cap(home):
    # Claude Code sends a skill added mid-chat whole, even past 1,536 characters.
    long = ("word " * 400).strip()
    skill(home / ".claude/skills", "alpha", "Does alpha.")
    skill(home / ".claude/skills", "late", long)
    first = list_entry(["alpha"], "- alpha: Does alpha.")
    late = list_entry(["late"], f"- late: {long}", isInitial=False)
    write_chat(home, "p", "chat", [first, late, assistant("claude-opus-5-5")], 100)
    [row] = [s for s in view(home)["claude_code"]["skills"] if s["name"] == "late"]
    assert row["seen"] is None


def test_a_codex_description_of_up_to_1024_characters_is_sent_whole(home):
    # Codex cuts to 1,021 characters and `...` only a description longer than 1,024.
    text = ("word " * 205)[:1023]
    path = str(skill(home / ".agents/skills", "alpha", text).resolve())
    write_json(home / ".codex/models_cache.json", {"models": []})
    codex_chat(home, [f"- alpha: {text} (file: {path})"])
    [row] = view(home)["codex"]["skills"]
    assert (len(row["description"]), row["seen"]) == (1023, None)


@pytest.mark.parametrize(
    ("full", "sent", "side", "cap", "seen"),
    [
        (None, "x", 1, 10, None),  # no file: nothing to compare
        ("abcdef", "abcdef", 0, 10, None),  # sent whole
        ("abcdef", "abcdef", 0, 4, 4),  # past the client's cap
        ("abcdef", "abcdef", 0, None, None),  # no cap: added during the chat
        ("abcdef", "abc", 1, 10, 3),  # cut short
        ("abcdef", "", 1, 10, 0),  # name only
        ("abcdef", None, 1, 10, 0),  # left out
        ("abcdef", "abcdefgh", 1, 10, None),  # a longer sent text is not a cut
    ],
)
def test_seen_in_every_case(full, sent, side, cap, seen):
    assert _seen(full, sent, side, cap) == seen


def test_the_codex_cap_starts_past_1024_characters():
    assert (_codex_cap(None), _codex_cap("x" * 1024), _codex_cap("x" * 1025)) == (None, None, 1021)


def _wtu_home(home, wtu: bool, count: int = 15):
    """15 skills; with `wtu`, each has a short description and a long when_to_use, and the chat
    sent the two joined, cut at 1,536 (Claude Code 2.1.311, 2026-11-25)."""
    sent = {}
    for i in range(count):
        n = f"s{i:02d}"
        extra = f"when_to_use: {'W' * 1800}\n" if wtu else ""
        skill(home / ".claude/skills", n, "D" * 100, extra)
        sent[n] = ("D" * 100 + " - " + "W" * 1800)[:1535] + "…" if wtu else "D" * 100
    claude_chat(home, sent)


def test_name_only_frees_the_joined_size_and_the_page_keeps_the_description(home):
    _wtu_home(home, True)
    [row] = [s for s in view(home)["claude_code"]["skills"] if s["name"] == "s00"]
    assert row["note"].startswith("Name only frees 1,538 characters")
    assert row["description"] == "D" * 100


def test_a_skill_without_when_to_use_counts_its_description_alone(home):
    _wtu_home(home, False)
    claude = view(home)["claude_code"]
    assert claude["checked"] is True
    assert claude["windows"][0]["result"]["used"] == 15 * (3 + 4 + 100) + 14


def test_a_skill_with_only_when_to_use_counts_that_text(home):
    path = skill(home / ".claude/skills", "solo", "")
    path.write_text("---\nname: solo\nwhen_to_use: Use it.\n---\nBody.\n")
    [row] = [s for s in view(home)["claude_code"]["skills"] if s["name"] == "solo"]
    assert row["size"] == len("Use it.")


def test_codex_and_cursor_count_the_description_alone(home):
    skill(home / ".cursor/skills", "free", "Picks itself.", "when_to_use: Whenever.\n")
    [row] = view(home)["cursor"]["skills"]
    assert (row["size"], row["description"]) == (len("Picks itself."), "Picks itself.")


def test_the_rule_rebuilds_a_list_cut_by_the_joined_size_of_when_to_use(home):
    # 25 skills of 1,543 characters do not fit in 30,000: the chat sent the 19 most used whole and
    # the rest by name. Counted by the description alone (100), everything would fit.
    sent = {}
    for i in range(25):
        n = f"s{i:02d}"
        skill(home / ".claude/skills", n, "D" * 100, f"when_to_use: {'W' * 1800}\n")
        sent[n] = ("D" * 100 + " - " + "W" * 1800)[:1535] + "…" if i < 19 else None
    usage(home, {f"s{i:02d}": 100 - i for i in range(25)})
    claude_chat(home, sent)
    claude = view(home)["claude_code"]
    assert claude["checked"] is True
    assert len(claude["windows"][0]["result"]["sent"]) == 19


def test_a_user_skill_named_like_a_built_in_one_is_its_own_row_and_the_built_in_stays(home):
    """The chat lists `dataviz` twice: Claude Code's own and the user's. One row is built in."""
    skill(home / ".claude/skills", "dataviz", "My charts.")
    # The user's entry is the one with the user's text, first or last.
    for content in (
        "- dataviz: Charts.\n- dataviz: My charts.",
        "- dataviz: My charts.\n- dataviz: Charts.",
    ):
        entry = list_entry(["dataviz", "dataviz"], content)
        write_chat(home, "p", "chat", [entry, assistant("claude-opus-5-5")], 100)
        rows = [s for s in view(home)["claude_code"]["skills"] if s["name"] == "dataviz"]
        mine = {r["description"]: r["built_in"] for r in rows}
        assert mine == {"My charts.": False, "Charts.": True}, content


def codex_own_chat(home, *, linked=False):
    """A chat that lists Codex's own `imagegen` and alpha. `linked`: the Codex home is a link."""
    if linked:
        real = home.parent / "codex-real"
        real.mkdir()
        (home / ".codex").rmdir()
        (home / ".codex").symlink_to(real)
    paths = codex_home(home, window=20_000)
    system = str(skill(home / ".codex/skills/.system", "imagegen", "Makes images.").resolve())
    codex_chat(
        home,
        [
            f"- imagegen: Makes images. (file: {system})",
            f"- alpha: {CODEX_A} (file: {paths['alpha']})",
        ],
    )
    return system


def built_in_codex(cx: dict, name: str) -> tuple[dict, dict]:
    row = next(s for s in cx["skills"] if s["name"] == name and s["source"] == "Built into Codex")
    group = next(g for g in cx["groups"] if row["key"] in g["skills"])
    return row, group


@pytest.mark.parametrize("linked", [False, True])
def test_codex_own_skills_are_built_into_codex_with_a_switch(home, linked):
    # Round 3, row 6 (01-B1): Kitden read the file, so "did not find" was false.
    codex_own_chat(home, linked=linked)
    cx = view(home)["codex"]
    row, group = built_in_codex(cx, "imagegen")
    assert row["item"] is not None and row["switch"] == ["on", "off"]
    assert (group["kind"], group["name"], group["why"]) == ("built_in", "Built into Codex", None)
    assert "Kitden did not find" not in str(cx)


def test_a_codex_own_skill_line_is_not_your_skill_of_its_name(home):
    system = codex_own_chat(home)
    skill(home / ".codex/skills", "imagegen", "My images.")
    cx = view(home)["codex"]
    row, _ = built_in_codex(cx, "imagegen")
    assert row["description"] == "Makes images." and row["switch"] == ["on", "off"]
    # The line's file is gone: it stays Codex's own, with no switch, not paired with yours.
    Path(system).unlink()
    row, group = built_in_codex(view(home)["codex"], "imagegen")
    assert (row["item"], row["switch"], row["note"]) == (None, [], words.NOTE_NO_FILE_WHOLE)
    assert group["kind"] == "built_in"


def test_your_codex_skill_line_is_not_a_codex_own_skill_of_its_name(home):
    # The mirror: your `imagegen` is gone since the chat; Codex's own was not on its list.
    codex_home(home, window=20_000)
    mine = skill(home / ".codex/skills", "imagegen", "My images.").resolve()
    codex_chat(home, [f"- imagegen: My images. (file: {mine})"])
    mine.unlink()
    skill(home / ".codex/skills/.system", "imagegen", "Makes images.")
    rows = [s for s in view(home)["codex"]["skills"] if s["name"] == "imagegen"]
    line = next(s for s in rows if s["source"] != "Built into Codex")
    assert line["item"] is None and line["description"] == "My images."


def test_a_codex_skill_kept_for_when_asked_and_not_listed_says_so(home):
    codex_own_chat(home)
    for folder, name in (
        (home / ".codex/skills/.system", "create-statusline"),
        (home / ".agents/skills", "mine"),
    ):
        policy = skill(folder, name, "Only when asked.").parent / "agents/openai.yaml"
        policy.parent.mkdir()
        policy.write_text("policy:\n  allow_implicit_invocation: false\n")
    skills = {s["name"]: s for s in view(home)["codex"]["skills"]}
    for name in ("create-statusline", "mine"):
        assert skills[name]["note"] == words.NOTE_ONLY_ASKED, name


def test_codex_own_skills_turned_off_by_skills_bundled_have_no_switch(home):
    codex_own_chat(home)
    skill(home / ".codex/skills/.system", "openai-docs", "Reads the docs.")
    config = home / ".codex/config.toml"
    config.write_text("[skills.bundled]\nenabled = false\n")
    cx = view(home)["codex"]
    for name in ("imagegen", "openai-docs"):
        row, group = built_in_codex(cx, name)
        assert (row["state"], row["switch"], row["note"]) == ("off", [], words.NOTE_OFF), name
        assert group["kind"] == "built_in"


def test_a_codex_copy_only_one_project_has_names_its_folder(tmp_path):
    from kitden.demo import build_demo_home, demo_build

    home = build_demo_home(tmp_path, "medium")
    answer = context_view(demo_build(home)(), home, home / ".codex", None, {})
    codex = next(c for c in answer["clients"] if c["client"] == "codex")
    api = next(s for s in codex["skills"] if s["name"] == "api-style")
    assert api["copy_in"] == "atlas"
    review = next(s for s in codex["skills"] if s["name"] == "code-review")
    assert review["copy_in"] is None


def test_codex_shows_no_other_window_beside_an_estimate_for_now(home):
    """Round 5, N3: the skills changed after the chat, so the page says an estimate on the chat's
    window. A card for another window beside it would be a second estimate: there is none."""
    paths = codex_home(home, window=1)
    budget = a_budget(paths, lambda fit: fit.cap is not None and fit.cap >= 30)
    cap = codex_rule(rule_skills(paths), budget).cap
    codex_home(home, window=window_for(budget))
    codex_chat(
        home,
        [
            f"- alpha: {CODEX_A[:cap]} (file: {paths['alpha']})",
            f"- beta: {CODEX_B[: cap - 1]} (file: {paths['beta']})",
            f"- gamma: {CODEX_C} (file: {paths['gamma']})",
        ],
    )
    skill(home / ".agents/skills", "delta", CODEX_C)  # new since the chat
    cx = view(home)["codex"]
    assert cx["checked"] is True
    assert cx["now"] is not None
    assert [w["tag"] for w in cx["windows"]] == ["Last chat · Oct 30 · in a"]


# checked 2026-12-07 (codex-rs/skills/src/parser.rs, ext/skills/src/render.rs description):
# Codex's skills extension lists `metadata.short-description` from SKILL.md when there is one.
SHORT_A = "Plans the week."


def short_skill(home, paths):
    """alpha with a short description in its SKILL.md."""
    path = skill(
        home / ".agents/skills", "alpha", CODEX_A, f"metadata:\n  short-description: {SHORT_A}\n"
    )
    assert str(path.resolve()) == paths["alpha"]


def test_a_codex_short_description_sent_whole_is_not_cut(home):
    paths = codex_home(home, window=272_000)
    short_skill(home, paths)
    codex_chat(home, [f"- alpha: {SHORT_A} (file: {paths['alpha']})"])
    cx = view(home)["codex"]
    row = {s["name"]: s for s in cx["skills"]}["alpha"]
    assert (row["side"], row["description"], row["seen"]) == (0, SHORT_A, None)
    assert cx["windows"][0]["result"]["say"] == (
        "In your last chat on Oct 30, your one skill was sent with its full description."
    )


def test_a_codex_short_description_cut_is_cut_against_it(home):
    paths = codex_home(home, window=272_000)
    short_skill(home, paths)
    codex_chat(home, [f"- alpha: {SHORT_A[:6]} (file: {paths['alpha']})"])
    row = {s["name"]: s for s in view(home)["codex"]["skills"]}["alpha"]
    assert (row["description"], row["seen"]) == (SHORT_A, 6)


def test_a_codex_chat_that_sent_the_description_is_read_against_it(home):
    # An older Codex sent the description although the file has a short one.
    paths = codex_home(home, window=272_000)
    short_skill(home, paths)
    codex_chat(home, [f"- alpha: {CODEX_A} (file: {paths['alpha']})"])
    row = {s["name"]: s for s in view(home)["codex"]["skills"]}["alpha"]
    assert (row["side"], row["description"], row["seen"]) == (0, CODEX_A, None)


def test_a_codex_compressed_line_is_matched_to_its_file(home):
    paths = codex_home(home, window=272_000)
    root = str(Path(paths["alpha"]).parent.parent)
    codex_chat(
        home,
        [
            f"- `r0` = `{root}`",
            f"- alpha [r0]: {CODEX_A}",
            f"- beta [r0]: {CODEX_B[:20]}",
            "- gamma [r0]",
        ],
    )
    rows = {s["name"]: s for s in view(home)["codex"]["skills"]}
    got = {n: (r["description"], r["seen"]) for n, r in rows.items()}
    assert got == {"alpha": (CODEX_A, None), "beta": (CODEX_B, 20), "gamma": (CODEX_C, 0)}


def test_a_short_description_over_several_lines_is_joined(tmp_path):
    for mark in (">", "|", ">-"):
        path = skill(
            tmp_path,
            "a",
            "Long one.",
            f"metadata:\n  short-description: {mark}\n    Plans the\n    week.\n  other: x\n",
        )
        assert short_description(path) == "Plans the week."
    path = skill(tmp_path, "b", "Long one.", "metadata:\n  short-description: 'Plans  it.'\n")
    assert short_description(path) == "Plans it."
    assert short_description(skill(tmp_path, "c", "Long one.")) is None


def test_a_codex_package_line_has_no_file_and_is_judged_by_the_rule(home):
    paths = codex_home(home, window=272_000)
    codex_chat(
        home,
        [
            f"- alpha: {CODEX_A} (file: {paths['alpha']})",
            "- deck: Makes decks. (cloud package: pkg_1)",
        ],
    )
    rows = {s["name"]: s for s in view(home)["codex"]["skills"]}
    assert rows["alpha"]["side"] == 0
    # No file, but the list was under its limit, so nothing was cut.
    assert (rows["deck"]["side"], rows["deck"]["note"]) == (0, NO_FILE_WHOLE)


def test_a_package_with_no_description_does_not_make_a_names_only_list(home):
    # A package may have no description: its empty line says nothing of the limit, so the user's
    # skills missing from the list were not left out by it.
    paths = codex_home(home, window=272_000)
    for name in paths:
        before_the_chat(Path(paths[name]))
    codex_chat(home, ["- deck: (cloud package: pkg_1)"], at="2026-11-07T12:00:00Z")
    cx = view(home)["codex"]
    sides = {s["name"]: s["side"] for s in cx["skills"]}
    assert sides["alpha"] is None
    assert "left" not in cx["windows"][0]["result"]["say"]


def test_a_short_description_drops_a_yaml_comment(tmp_path):
    # checked 2026-12-07 (YAML 1.2 spec, comments): ` #` starts a comment after a value.
    for value in ("Plans the week. # brief", "'Plans the week.' # brief", "Plans the week.  #"):
        path = skill(tmp_path, "a", "Long one.", f"metadata:\n  short-description: {value}\n")
        assert short_description(path) == "Plans the week."
    path = skill(tmp_path, "b", "Long one.", "metadata:\n  short-description: Plans#week\n")
    assert short_description(path) == "Plans#week"
    block = "metadata:\n  short-description: > # brief\n    Plans the\n    week.\n"
    assert short_description(skill(tmp_path, "c", "Long one.", block)) == "Plans the week."


def test_a_package_is_not_taken_for_a_local_skill_of_its_name(home):
    # A package has no file here: a local `deck` is another skill, not the package's.
    paths = codex_home(home, window=272_000)
    skill(home / ".agents/skills", "deck", CODEX_C)
    codex_chat(
        home,
        [
            f"- alpha: {CODEX_A} (file: {paths['alpha']})",
            "- deck: Makes decks. (cloud package: pkg_1)",
        ],
    )
    decks = [s for s in view(home)["codex"]["skills"] if s["name"] == "deck"]
    assert sorted((d["side"], d["note"]) for d in decks if d["side"] == 0) == [(0, NO_FILE_WHOLE)]
    assert len(decks) == 2
