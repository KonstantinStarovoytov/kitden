"""The verdict's counting words name the skills they count (`links`): the page makes them a
link that opens those skills' groups. The sentence (`say`) stays the same words."""

from pathlib import Path

import pytest

from kitden.context.rules import CodexSkill, codex_rule
from kitden.views.context_view import _codex_estimate
from tests.unit.test_context_view import (
    CODEX_A,
    CODEX_B,
    CODEX_C,
    LONG,
    a_budget,
    before_the_chat,
    chosen_home,
    claude_chat,
    codex_chat,
    codex_home,
    rule_skills,
    skill,
    view,
    window_for,
)


@pytest.fixture
def home(tmp_path):
    home = tmp_path / "home"
    for root in (".claude", ".codex", ".cursor"):
        (home / root).mkdir(parents=True)
    return home


def in_order(result: dict) -> list[dict]:
    """The links, after a check that each one's words are in the sentence, in order."""
    at = 0
    for link in result["links"]:
        found = result["say"].find(link["words"], at)
        assert found >= 0, (link["words"], result["say"])
        at = found + len(link["words"])
    return result["links"]


def test_a_choice_names_the_skills_set_to_name_only(home):
    chosen_home(home, {"gamma": "name-only", "delta": "name-only"})
    before_the_chat(home / ".claude/settings.json")
    claude_chat(home, {"alpha": LONG[:1000], "beta": LONG[:1000], "gamma": None, "delta": None})
    result = view(home)["claude_code"]["windows"][0]["result"]
    assert in_order(result) == [{"words": "2 showed only a name", "skills": ["gamma", "delta"]}]


def test_a_misfit_and_a_choice_are_two_links(home):
    chosen_home(home, {"delta": "name-only"})
    before_the_chat(home / ".claude/settings.json")
    claude_chat(home, {"alpha": LONG[:1000], "beta": LONG[:1000], "gamma": None, "delta": None})
    result = view(home)["claude_code"]["windows"][0]["result"]
    assert in_order(result) == [
        {"words": "1 of 4 skills showed only a name", "skills": ["gamma"]},
        {"words": "1 more showed only a name", "skills": ["delta"]},
    ]


def test_a_list_that_fit_has_no_link(home):
    own = home / ".claude/skills"
    for name in ("alpha", "beta"):
        skill(own, name, f"Does {name}.")
    claude_chat(home, {"alpha": "Does alpha.", "beta": "Does beta."})
    cc = view(home)["claude_code"]
    assert [w["result"]["links"] for w in cc["windows"]] == [[], []]


def test_an_estimate_names_the_skills_that_would_show_only_a_name(home):
    own = home / ".claude/skills"
    names = [f"s{n:02d}" for n in range(12)]
    for name in names:
        skill(own, name, LONG)
    claude_chat(home, dict.fromkeys(names, LONG[:1024]))
    other = view(home)["claude_code"]["windows"][1]["result"]
    assert other["say"].startswith("Estimate: On a 200K window, ")
    [link] = in_order(other)
    missed = [n for n in names if n not in other["sent"]]
    assert missed and link == {
        "words": f"{len(missed)} of 12 skills would show only a name",
        "skills": missed,
    }


def test_a_codex_cut_names_the_cut_skills(home):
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
    result = view(home)["codex"]["windows"][0]["result"]
    assert in_order(result) == [
        {
            "words": f"2 of 3 descriptions were cut to {cap - 1}–{cap} characters",
            "skills": ["alpha", "beta"],
        }
    ]


def test_a_codex_list_that_left_skills_out_names_them(home):
    paths = codex_home(home, window=1)
    budget = a_budget(paths, lambda fit: fit.sent == {"alpha": 0, "beta": 0, "gamma": None})
    codex_home(home, window=window_for(budget))
    before_the_chat(Path(paths["gamma"]))
    codex_chat(
        home,
        [f"- alpha: (file: {paths['alpha']})", f"- beta: (file: {paths['beta']})"],
        at="2026-11-07T12:00:00Z",
    )
    result = view(home)["codex"]["windows"][0]["result"]
    assert in_order(result) == [
        {"words": "left 1 of 3 skills out of the list", "skills": ["gamma"]}
    ]


def test_a_codex_estimate_names_the_cut_and_the_left_out_skills():
    skills = [CodexSkill("alpha", CODEX_A, "/a", "alpha"), CodexSkill("beta", CODEX_B, "/b")]

    def first(wanted):
        """The rule's fit at the smallest budget whose fit passes `wanted`."""
        return next(fit for b in range(1, 400) if wanted(fit := codex_rule(skills, b)))

    cut = first(lambda fit: (fit.cap or 0) >= 30)
    result = _codex_estimate(skills, cut, "On a 9K window", "Estimate: {}")
    [link] = in_order(result)
    assert link["words"].startswith("2 of 2 descriptions would be cut to about ")
    assert link["skills"] == ["alpha", "beta"]
    out = first(lambda fit: None in fit.sent.values())
    result = _codex_estimate(skills, out, "On a 1K window", "Estimate: {}")
    gone = [s.id for s in skills if out.sent.get(s.id) is None]
    assert in_order(result) == [
        {"words": f"{len(gone)} of 2 skills would be left out", "skills": gone}
    ]
