"""A Codex list that has names only, which Codex 0.176.0 and later sends by default: Context, the
Overview and `kitden scan` do not blame the limit for it. The list's opening sentence tells it from
one whose descriptions the limit removed."""

import json
from pathlib import Path

import pytest

from kitden.cli import main
from kitden.context.rules import CodexSkill, codex_rule
from kitden.context.tables import CODEX_INTRO
from kitden.views.context_view import context_view
from kitden.views.inventory import build_inventory
from kitden.views.overview import overview, skill_list_cards
from tests.unit.test_context_codex_log import meta, turn, write_log
from tests.unit.test_context_codex_log import skills as codex_list_entry
from tests.unit.test_context_view import (
    CODEX_A,
    CODEX_B,
    CODEX_C,
    before_the_chat,
    codex_chat,
    codex_home,
    home,  # noqa: F401
    skill,
    turn_started,
    view,
    window_for,
)

# The opening words of a real list of Codex 0.179.0 (2026-12-22), and the same with descriptions.
NAMES = (
    "A skill is a set of local instructions to follow that is stored in a `SKILL.md` file. "
    "Below is the list of skills that can be used. Each entry includes a name and a short path "
    "that can be expanded into an absolute path using the skill roots table."
)
DESCRIBED = NAMES.replace("a name and a short", "a name, description, and a short")
NOT_TOLD = "For `name [r0]` or `plugin:name [r0]`, read `r0/name/SKILL.md`."
AT = "2026-12-22T12:00:00Z"
FIVE = ("ant", "bee", "cat", "dog", "eel")


def names_chat(home, listed, *, omitted=0, intro=NAMES):  # noqa: F811
    """A chat of Codex 0.179.0 with its real block, its skills in ~/.agents/skills by name only."""
    marker = [f"- {omitted} additional skills omitted from this bounded skills list."]
    rows = [
        "## Host skills",
        "",
        "## Skills",
        intro,
        "### Skill roots",
        _root(home),
        "### Available skills",
        *[f"- {name}: (file: r0/{name}/SKILL.md)" for name in listed],
        *(marker if omitted else []),
    ]
    text = "<skills_instructions>\n" + "\n".join(rows) + "\n</skills_instructions>"
    started = [meta(version="0.179.0"), turn_started(258_400), turn()]
    write_log(home / ".codex", "a", [*started, codex_list_entry(text, at=AT)], 100)


def _root(home):  # noqa: F811
    return f"- `r0` = `{(home / '.agents/skills').resolve()}`"


def small_home(home, listed=3):  # noqa: F811
    """Five skills written before the chat, on a window where Codex lists only `listed` names."""
    codex_home(home)
    for name in ("alpha", "beta", "gamma"):
        (home / f".agents/skills/{name}/SKILL.md").unlink()
    for name in FIVE:
        before_the_chat(skill(home / ".agents/skills", name, CODEX_A))
    lines = [CodexSkill(n, "", f"r0/{n}/SKILL.md") for n in FIVE]

    def fits(budget):
        sent = codex_rule(lines, budget, (_root(home),)).sent
        return sum(kept is not None for kept in sent.values()) == listed

    window = window_for(next(b for b in range(1, 2000) if fits(b)))
    model = {"slug": "gpt-6-astra", "display_name": "gpt-6-astra", "context_window": window}
    (home / ".codex/models_cache.json").write_text(json.dumps({"models": [model]}))


def gauge(home):  # noqa: F811
    inventory = build_inventory(home)
    clients = context_view(inventory, home, home / ".codex", None, {})["clients"]
    cards = overview(inventory, None, context_cards=clients)["cards"]
    return [c for c in cards if c["icon"] == "gauge"], skill_list_cards(clients)


def scan(home, capsys):  # noqa: F811
    capsys.readouterr()
    assert main(["scan", "--home", str(home)]) == 0
    return capsys.readouterr().out


def flat(text):
    return " ".join(text.split())


def nothing_was_cut(card):
    """No word of the card says that a description was cut, removed or may come."""
    said = json.dumps({k: v for k, v in card.items() if k != "skills"}).lower()
    said += json.dumps([s["note"] for s in card["skills"]]).lower()
    for word in ("cut", "removed", "full description", "every description", "could not rebuild"):
        assert word not in said, word


def test_names_only_by_the_setting_fits(home, capsys):  # noqa: F811
    names_chat(home, codex_home(home, window=272_000))
    cx = view(home)["codex"]
    fact = cx["windows"][0]["result"]
    assert (cx["lamp"], cx["checked"], cx["names_only"]) == ("ok", True, True)
    assert fact["short"] == "All 3 listed by name"
    assert fact["say"] == (
        "In your last chat on Dec 22, Codex listed all 3 skills by name only, its default now."
    )
    assert (fact["misfit"], fact["over"], fact["kept"], fact["links"]) == (None, {}, {}, [])
    assert fact["room"].endswith(" tokens left before the limit.")
    assert cx["sides"] == ["Name only", "Left out"]
    assert [(s["side"], s["note"]) for s in cx["skills"]] == [(0, None)] * 3
    # Details show the file's description, all of it as text the agent did not get.
    rows = {s["name"]: s for s in cx["skills"]}
    assert (rows["gamma"]["description"], rows["gamma"]["seen"]) == (CODEX_C, 0)
    # Nothing changed since: no estimate for the next chat, and no new limit to offer.
    assert (cx["changed"], cx["now"], cx["limit"]["offer"], cx["limit"]["why"]) == (
        [],
        None,
        None,
        None,
    )
    assert cx["windows"][1]["result"]["say"] == (
        "Estimate: On a 500K window, every skill would be listed."
    )
    nothing_was_cut(cx)
    assert gauge(home) == ([], [])
    out = scan(home, capsys)
    assert fact["say"] in flat(out)
    assert "alpha" not in out
    assert "To make" not in out
    assert "cut" not in out


def test_one_skill_by_name_only(home):  # noqa: F811
    codex_home(home, window=272_000)
    names_chat(home, ["alpha"])
    fact = view(home)["codex"]["windows"][0]["result"]
    assert fact["short"] == "1 listed by name"
    assert fact["say"] == (
        "In your last chat on Dec 22, Codex listed your one skill by name only, its default now."
    )


def test_a_skill_the_names_list_does_not_hold_was_not_left_out(home):  # noqa: F811
    for path in codex_home(home, window=272_000).values():
        before_the_chat(Path(path))
    names_chat(home, ["alpha", "beta"])
    cx = view(home)["codex"]
    gamma = {s["name"]: s for s in cx["skills"]}["gamma"]
    assert (gamma["side"], gamma["note"]) == (None, "It was not in the list of your last chat.")
    assert cx["windows"][0]["result"]["short"] == "All 2 listed by name"
    # The next list holds it, by name too.
    assert cx["changed"][-1] == "Estimate: On a 272K window, every skill would be listed."
    assert gauge(home) == ([], [])


def test_names_only_with_the_skills_files_gone(home):  # noqa: F811
    codex_home(home, window=272_000)
    names_chat(home, ["alpha", "gone"])
    cx = view(home)["codex"]
    gone = {s["name"]: s for s in cx["skills"]}["gone"]
    assert (cx["lamp"], cx["checked"]) == ("ok", True)
    assert (gone["side"], gone["note"]) == (0, None)


def test_names_only_with_skills_left_out(home, capsys):  # noqa: F811
    small_home(home)
    names_chat(home, FIVE[:3], omitted=2)
    cx = view(home)["codex"]
    fact = cx["windows"][0]["result"]
    assert (cx["lamp"], cx["checked"]) == ("warn", True)
    assert fact["short"] == "2 left out"
    assert fact["say"] == (
        "In your last chat on Dec 22, Codex left 2 of 5 skills out of the list. "
        "The agent did not see them at all."
    )
    assert fact["links"] == [
        {"words": "left 2 of 5 skills out of the list", "skills": ["dog", "eel"]}
    ]
    assert fact["misfit"] == {"kind": "out", "n": 2, "names": ["dog", "eel"]}
    assert set(fact["over"]) == {"dog", "eel"}
    assert cx["sides"] == ["Name only", "Left out"]
    rows = [(s["name"], s["side"], s["note"]) for s in cx["skills"]]
    assert rows == [(n, int(n in ("dog", "eel")), None) for n in FIVE]
    limit = cx["limit"]
    assert limit["offer"]["say"] == "500 tokens: no skill is left out"
    assert limit["steps"][0]["say"].endswith(" tokens now · 2 of 5 left out")
    assert " · all 5 fit" in limit["steps"][1]["say"]
    nothing_was_cut(cx)
    [card], [shared] = gauge(home)
    assert card["line"] == "2 skills were left out of the last chat."
    assert card["action"]["label"] == "See 2 skills"
    assert shared["line"].startswith(
        "2 skills were left out of your last Codex chat. Set to 500 tokens fits them: about "
    )
    out = scan(home, capsys)
    assert fact["say"] in flat(out)
    assert "    dog, eel\n" in out
    assert "To make the skills fit, open Context and press Set to 500 tokens for Codex" in flat(out)


def test_the_estimate_of_a_names_list_says_left_out(home):  # noqa: F811
    small_home(home)
    names_chat(home, FIVE[:3], omitted=2)
    after = view(home, draft={"codex": {"ant": "off"}})["codex"]["after"]
    assert after["say"].startswith("After Apply, estimate: On a ")
    assert after["say"].endswith(" window, 1 of 4 skills would be left out. dog is listed.")
    assert after["result"]["short"] == "1 of 4 would be left out"


def test_left_out_skills_kitden_does_not_find_get_no_estimate(home, capsys):  # noqa: F811
    small_home(home)
    names_chat(home, FIVE[:3], omitted=4)
    cx = view(home)["codex"]
    fact = cx["windows"][0]["result"]
    # The list's own number, whatever Kitden finds on disk.
    assert fact["short"] == "4 left out"
    assert "Codex left 4 of 7 skills out of the list." in fact["say"]
    assert (fact["misfit"]["n"], fact["misfit"]["names"]) == (4, ["dog", "eel"])
    # A limit that fits the two it finds may not fit the other two.
    assert (cx["lamp"], cx["checked"], cx["limit"]["offer"]) == ("warn", False, None)
    nothing_was_cut(cx)
    [card], _ = gauge(home)
    assert card["line"] == (
        "4 skills were left out of the last chat. Kitden does not offer a new skill list limit: "
        "there is no estimate for this chat, so it cannot tell what would fit."
    )
    assert card["action"]["label"] == "Open in Context"
    assert "To make room in the skill list, turn some skills off" in flat(scan(home, capsys))


def test_more_skills_missing_than_left_out_names_none(home):  # noqa: F811
    small_home(home)
    names_chat(home, FIVE[:3], omitted=1)
    cx = view(home)["codex"]
    assert cx["windows"][0]["result"]["misfit"] == {"kind": "out", "n": 1, "names": []}
    assert [s["side"] for s in cx["skills"]] == [0, 0, 0, None, None]
    [card], _ = gauge(home)
    assert card["line"].startswith("1 skill was left out of the last chat.")


@pytest.mark.parametrize("omitted", [0, 2])
def test_a_list_that_does_not_say_gives_no_cause(home, capsys, omitted):  # noqa: F811
    small_home(home, listed=3 if omitted else 5)
    names_chat(home, FIVE[: 5 - omitted], omitted=omitted, intro=NOT_TOLD)
    cx = view(home)["codex"]
    fact = cx["windows"][0]["result"]
    nothing_was_cut(cx)
    if omitted:
        assert (cx["lamp"], fact["short"]) == ("warn", "2 left out")
        assert "Codex left 2 of 5 skills out of the list." in fact["say"]
        return
    assert (cx["lamp"], fact["short"]) == ("none", "All 5 listed by name")
    assert fact["say"] == "In your last chat on Dec 22, Codex listed all 5 skills by name only."
    assert gauge(home) == ([], [])
    assert "To make" not in scan(home, capsys)


def test_a_limit_too_low_for_the_names_offers_no_words_on_descriptions(home):  # noqa: F811
    # 10,000 tokens, the most Codex allows, do not hold these names.
    from kitden.views.context_view import _codex_limit_card

    skills = [CodexSkill(f"s{i:04}", "", f"/skills/{'x' * 100}{i:04}/SKILL.md") for i in range(500)]

    def limit_card(budget):
        now = codex_rule(skills, budget)
        sizes = {s.id: 0 for s in skills}
        base = (skills, now)
        return _codex_limit_card(
            272_000, None, budget, base, True, sizes, lambda b: codex_rule(skills, b), bare=True
        )

    some = limit_card(5_440)["offer"]
    out = sum(kept is None for kept in codex_rule(skills, 10_000).sent.values())
    assert some["say"] == f"10,000 tokens: {out} of 500 skills left out"
    none = limit_card(10_000)
    assert none["offer"] is None
    assert none["why"].endswith("would not fit every name. Turn some skills off.")


@pytest.mark.parametrize("intro", [DESCRIBED, CODEX_INTRO, "Each has a name and description."])
def test_descriptions_on_and_every_line_bare_is_the_limits_doing(home, intro):  # noqa: F811
    intro = intro.replace("Each has", "Each entry includes")
    names_chat(home, codex_home(home, window=272_000), intro=intro)
    cx = view(home)["codex"]
    fact = cx["windows"][0]["result"]
    assert (cx["lamp"], cx["names_only"], fact["short"]) == ("warn", False, "3 of 3 cut short")
    assert fact["say"] == (
        "In your last chat on Dec 22, Codex removed every description. "
        "The agent saw only the names."
    )
    assert cx["sides"] == ["Full description", "Cut short"]
    [card], _ = gauge(home)
    assert card["name"] == "Skill list in Codex"


def test_a_list_with_descriptions_that_does_not_say_reads_as_before(home):  # noqa: F811
    paths = codex_home(home, window=272_000)
    lines = [
        f"- alpha: {CODEX_A[:20]} (file: {paths['alpha']})",
        f"- beta: {CODEX_B[:20]} (file: {paths['beta']})",
        f"- gamma: {CODEX_C} (file: {paths['gamma']})",
    ]
    codex_chat(home, lines, intro="")
    fact = view(home)["codex"]["windows"][0]["result"]
    assert "2 of 3 descriptions were cut to 20 characters" in fact["say"]
