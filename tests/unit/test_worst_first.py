"""Step 5 of the UX audit: lead to the worst problem and the simplest fix."""

import json
from datetime import datetime

from kitden.views import words
from kitden.views.context_view import _before, context_view
from kitden.views.inventory import build_inventory
from tests.unit.test_overview import _claude_chat_with_names_only, _context_home


def _claude_card(home):
    clients = context_view(build_inventory(home), home, home / ".codex", None, {})["clients"]
    return next(c for c in clients if c["client"] == "claude_code")


def test_your_skills_have_no_group_switch_and_no_line_on_how_to_use_the_page(tmp_path):
    # The owner, 2026-12-03: no "each has a switch in its Details" in the card.
    home = _context_home(tmp_path)
    _claude_chat_with_names_only(home)
    [own] = [g for g in _claude_card(home)["groups"] if g["kind"] == "own"]
    assert own["switch"] is None
    assert own["why"] is None


def test_a_skill_says_how_often_claude_code_used_it(tmp_path):
    # 05-P4: Kitden read the use counts and showed them nowhere.
    home = _context_home(tmp_path)
    _claude_chat_with_names_only(home)
    at = int(datetime(2026, 10, 1, 12).astimezone().timestamp() * 1000)
    state = home / ".claude.json"
    data = json.loads(state.read_text()) if state.exists() else {}
    data["skillUsage"] = {"alpha": {"usageCount": 6, "lastUsedAt": at}}
    state.write_text(json.dumps(data))
    used = {s["name"]: s["used"] for s in _claude_card(home)["skills"]}
    assert used["alpha"] == "6 times, last on Oct 1"
    assert used["beta"] == "Claude Code has no record of its use"
    # Round 4, B4 (J-02): the pills carry it, so picking the unused ones is one pass.
    unused = {s["name"]: s["unused"] for s in _claude_card(home)["skills"]}
    assert unused["beta"] is True and unused["alpha"] is False


def test_with_no_use_record_at_all_no_skill_is_marked_unused(tmp_path):
    # Claude Code keeps no skillUsage yet: "not used" on every pill would say nothing.
    home = _context_home(tmp_path)
    _claude_chat_with_names_only(home)
    assert not any(s["unused"] for s in _claude_card(home)["skills"])


def test_how_this_is_counted_does_not_repeat_the_unmeasured_rest(tmp_path):
    # 05-P6: the picture's own label says what is not measured; How does not say it again.
    home = _context_home(tmp_path)
    _claude_chat_with_names_only(home)
    assert not [line for line in _claude_card(home)["how"] if "not measured" in line]


def test_the_estimate_before_apply_shows_only_when_it_differs_from_the_chat():
    # 02-N13: "57 of 72" in the chat against "about 54 of 71" after Apply read as one skill
    # freeing three. The estimate without the change is said beside it when it differs.
    chat = [{"result": {"misfit": {"n": 57}}}]
    differs = {"say": "Without the change, estimate: 55 of 72", "misfit": {"n": 55}}
    assert _before(differs, chat) == differs["say"]
    assert _before({"say": "x", "misfit": {"n": 57}}, chat) is None
    assert _before(differs, []) is None


def test_a_use_time_kitden_cannot_read_keeps_the_card_and_the_count():
    # Lantern on #231: a lastUsedAt far out of range broke the whole Claude Code card.
    from kitden.views.context_view import _used

    assert _used({"alpha": (6, 1e18)}, "alpha") == "6 times"
    assert _used({"alpha": (1, -1e300)}, "alpha") == "Once"
    assert _used({"alpha": (float("nan"), 0)}, "alpha") == words.USED_NONE


def test_not_used_is_never_a_guess(tmp_path):
    # Round 4 (02 N8): a built-in skill (whether Claude Code records its use is not checked) and
    # a skill the last chat did not list (it had no chance) carry no "not used" mark.
    from tests.unit.test_context_view import claude_chat, skill

    home = tmp_path / "home"
    for root in (".claude", ".codex", ".cursor"):
        (home / root).mkdir(parents=True)
    for name in ("alpha", "beta"):
        skill(home / ".claude/skills", name, f"Does {name}.")
    claude_chat(home, {"alpha": "Does alpha.", "beta": "Does beta.", "code-review": "Reviews."})
    skill(home / ".claude/skills", "fresh", "Came after the chat.")
    state = home / ".claude.json"
    data = json.loads(state.read_text()) if state.exists() else {}
    data["skillUsage"] = {"alpha": {"usageCount": 2, "lastUsedAt": 1_700_000_000_000}}
    state.write_text(json.dumps(data))
    card = _claude_card(home)
    unused = {s["name"]: s["unused"] for s in card["skills"]}
    assert unused["beta"] is True
    assert unused["alpha"] is False
    assert unused["code-review"] is False
    assert unused["fresh"] is False
