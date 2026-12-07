"""The skill list rules of Claude Code and Codex: which descriptions fit the context limit."""

import pytest

from kitden.context.rules import (
    ClaudeSkill,
    CodexSkill,
    claude_budget,
    claude_rule,
    claude_weight,
    codex_budget,
    codex_catalog,
    codex_line,
    codex_rule,
    codex_table,
    codex_tokens,
)
from kitden.context.tables import CODEX_MAX_LIMIT

DAY_MS = 86_400_000


def skill(name, description="d" * 20, *, full=False, only=False, weight=0.0):
    return ClaudeSkill(name, description, full, only, weight)


def test_claude_all_fit_sends_every_description():
    skills = [skill("a"), skill("b"), skill("c")]
    fit = claude_rule(skills, 10_000)
    assert fit.full == {"a", "b", "c"}
    assert fit.name_only == set()


def test_claude_built_ins_and_name_only_keep_their_place_then_the_most_used():
    # A full entry is 1 + 4 + 20 = 25, a name is 3, there are 4 separators.
    skills = [
        skill("a", full=True),
        skill("b", full=True),
        skill("n", only=True),
        skill("x", weight=5.0),
        skill("y", weight=1.0),
    ]
    # Fixed part: 25 + 25 + 3 + 3 + 3 + 4 = 63; one more description costs 22.
    fit = claude_rule(skills, 85)
    assert fit.full == {"a", "b", "x"}
    assert fit.name_only == {"n", "y"}
    assert fit.used == 85
    assert fit.size == 25 * 4 + 3 + 4


def test_claude_counts_the_command_shown_after_a_name():
    # "- a-local (a): " + 20 is 35 and "- a-local (a)" is 13. A skill set to Name only shows no
    # command: "- a-local" is 9.
    on = ClaudeSkill("a-local", "d" * 20, False, False, 0.0, "a-local (a)")
    assert claude_rule([on], 100).used == 35
    assert claude_rule([on], 34).used == 13
    only = ClaudeSkill("a-local", "d" * 20, False, True, 0.0, "a-local (a)")
    assert claude_rule([only], 100).used == 9


def test_claude_built_ins_alone_can_pass_the_limit():
    skills = [skill("a", full=True), skill("b", full=True), skill("c")]
    fit = claude_rule(skills, 20)
    assert fit.full == {"a", "b"}
    assert fit.name_only == {"c"}
    assert fit.used > 20


def test_claude_caps_a_description_at_1536():
    fit = claude_rule([skill("abc", "x" * 3000)], 100_000)
    assert fit.size == len("abc") + 4 + 1536


def test_claude_caps_a_description_at_the_given_length():
    fit = claude_rule([skill("abc", "x" * 3000)], 100_000, 500)
    assert fit.size == len("abc") + 4 + 500


def test_claude_budget_is_a_share_of_the_window_in_characters():
    assert claude_budget(1_000_000, 3) == 30_000
    assert claude_budget(1_000_000, 3, 0.02) == 60_000


def test_claude_entry_sizes():
    skills = [skill("ab", "x" * 10), skill("cde", only=True)]
    # (2 + 4 + 10) + (3 + 2) + 1 separator
    assert claude_rule(skills, 1000).size == 22


def test_claude_weight_halves_every_week_and_stops_at_a_tenth():
    t = 1_700_000_000_000
    assert claude_weight(8, t, t + 7 * DAY_MS) == 4.0
    assert claude_weight(8, t, t + 70 * DAY_MS) == 0.8


def test_claude_weight_of_a_use_after_the_chat_is_the_full_count():
    # A lastUsedAt in microseconds, not ms, lies far in the future: no overflow.
    t = 1_700_000_000_000
    assert claude_weight(8, t * 1000, t) == 8.0


def test_claude_needs_a_description_unless_name_only():
    assert claude_rule([skill("a", None, only=True)], 100).name_only == {"a"}
    with pytest.raises(ValueError):
        claude_rule([skill("a", None)], 100)


def codex(name, description):
    return CodexSkill(name, description, f"/s/{name}/SKILL.md")


def test_codex_sends_every_description_whole_when_they_fit():
    skills = [codex("a", "x" * 500), codex("b", "short one")]
    fit = codex_rule(skills, 10_000)
    assert fit.sent == {"a": 500, "b": 9}
    assert fit.used == fit.size == sum(codex_tokens(codex_line(s, s.description)) for s in skills)


def test_codex_shares_the_room_one_character_at_a_time():
    # Worked by hand from codex-rs/ext/skills/src/render.rs (allocate_description_chars):
    # each name line `- a: (file: p)` costs 4 tokens, so 12 leaves 4 tokens for descriptions.
    # Each turn gives every skill one more character while the tokens it adds still fit:
    # "a" ends whole at 4, "b" stops at 12 (a 13th character would cost a 5th token).
    skills = [CodexSkill("a", "xxxx", "p"), CodexSkill("b", "y" * 40, "p")]
    fit = codex_rule(skills, 12)
    assert fit.sent == {"a": 4, "b": 12}
    assert (fit.used, fit.size, fit.cap) == (12, 19, 12)


def test_codex_leaves_skills_out_when_names_do_not_fit():
    skills = [codex(n, "x" * 100) for n in "abcdef"]
    names_only = [codex_tokens(codex_line(s, "")) for s in skills]
    budget = names_only[0] + names_only[1]
    fit = codex_rule(skills, budget)
    assert fit.sent == {"a": 0, "b": 0, "c": None, "d": None, "e": None, "f": None}
    assert fit.used == budget
    assert fit.cap is None


def test_codex_keeps_a_short_name_after_a_long_one_that_does_not_fit():
    skills = [codex("a", "x"), codex("b" * 200, "x"), codex("c", "x")]
    line = codex_tokens(codex_line(skills[0], ""))
    fit = codex_rule(skills, 2 * line)
    assert fit.sent == {"a": 0, "b" * 200: None, "c": 0}


def test_codex_spends_part_of_the_budget_on_the_skill_roots_table():
    # Short paths need the roots table; Codex takes its cost off the budget first: the tokens
    # of the list's text with the table and its own opening words, less those of the plain list
    # (451 bytes, 113 tokens). Its opening words are shorter, so one short root costs nothing.
    assert codex_table(()) == 0
    assert codex_table(("- `r0` = `/Users/me/.codex/skills`",)) == 0
    roots = tuple(
        f"- `r{i}` = `/Users/me/.codex/plugins/cache/market/plugin{i}/1.0.0/skills`"
        for i in range(4)
    )
    table = codex_table(roots)
    assert table == 35  # 590 bytes, 148 tokens
    skills = [CodexSkill("a", "xxxx", "r0/a/SKILL.md"), CodexSkill("b", "y" * 400, "r0/b")]
    fit = codex_rule(skills, 60, roots)
    assert fit.used <= 60
    assert fit.sent == codex_rule(skills, 60 - table).sent
    assert fit.used == codex_rule(skills, 60 - table).used + table


def test_codex_counts_bytes_so_russian_costs_more():
    assert codex_tokens("я" * 8) > codex_tokens("a" * 8)


def test_codex_never_sends_more_than_1024():
    assert codex_catalog("x" * 2000) == "x" * 1021 + "..."
    assert codex_catalog("x" * 1024) == "x" * 1024
    fit = codex_rule([codex("a", "x" * 2000)], 100_000)
    assert fit.sent == {"a": 1024}
    assert fit.cap == 1024


def test_codex_budget_uses_the_limit_or_two_percent_of_the_window():
    assert codex_budget(258_000, None) == 5160
    assert codex_budget(258_000, 3000) == 3000
    assert codex_budget(258_000, 50_000) == CODEX_MAX_LIMIT


def test_a_codex_line_with_only_a_root_is_the_short_form():
    # checked 2026-12-07 (codex-rs/ext/skills/src/render.rs render_with_description)
    short = CodexSkill("outline", "Plans.", "[r0]")
    assert codex_line(short, "Plans.") == "- outline [r0]: Plans."
    assert codex_line(short, "") == "- outline [r0]"
    full = CodexSkill("outline", "Plans.", "r0/outline/SKILL.md")
    assert codex_line(full, "") == "- outline: (file: r0/outline/SKILL.md)"


# 485 bytes, 122 tokens, less the plain list's 113.
COMPACT_TABLE = 9


def test_a_compressed_list_pays_its_own_opening_words_for_the_roots_table():
    # checked 2026-12-07 (codex-rs/ext/skills/src/catalog_prompt.rs COMPACT_HOST_PATHS,
    # render.rs aliased_metadata_overhead_cost): a list with a `[r0]` line opens with shorter
    # words, so its table costs less than the same table of a list with `file:` paths.
    roots = tuple(
        f"- `r{i}` = `/Users/me/.codex/plugins/cache/market/plugin{i}/1.0.0/skills`"
        for i in range(4)
    )
    assert codex_table(roots) == 35
    assert codex_table(roots, compact=True) == COMPACT_TABLE
    skills = [CodexSkill("a", "xxxx", "[r0]"), CodexSkill("b", "y" * 400, "r0/b/SKILL.md")]
    fit = codex_rule(skills, 60, roots)
    assert fit.sent == codex_rule(skills, 60 - COMPACT_TABLE).sent


def test_a_codex_line_of_a_package_keeps_its_locator():
    # checked 2026-12-07 (codex-rs/ext/skills/src/render.rs SkillLineFormat::Locator)
    cloud = CodexSkill("deck", "Makes decks.", "(cloud package: pkg_1)")
    assert codex_line(cloud, "Makes decks.") == "- deck: Makes decks. (cloud package: pkg_1)"
    assert codex_line(cloud, "") == "- deck: (cloud package: pkg_1)"
