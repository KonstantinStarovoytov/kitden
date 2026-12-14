"""Two chats of one client and project compared skill by skill (plan E1), on sandbox homes with
synthetic chat logs and fake ids. The outcomes follow examples/chat-cases.json."""

import errno
import json
import os
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

import pytest

from kitden.clients.choice import set_client
from kitden.clients.claude_folder import claude_folder
from kitden.context import chats, claude_log
from kitden.views import chat_compare as cc
from kitden.views import words
from kitden.views.inventory import build_inventory
from kitden.views.skills import list_text, read_skill
from tests.unit.test_context_claude_log import assistant, list_entry, turn, write_chat
from tests.unit.test_context_codex_log import meta, write_log
from tests.unit.test_context_codex_log import skills as codex_list
from tests.unit.test_context_codex_log import turn as codex_turn
from tests.unit.test_true_removals import _snapshot

LEFT_AT = "2026-11-05T10:00:00Z"
RIGHT_AT = "2026-11-10T10:00:00Z"
LATER_AT = "2026-11-09T10:00:00Z"  # a later list of the left chat
BEFORE = datetime(2026, 11, 1, tzinfo=UTC).timestamp()  # skill files last changed then
BETWEEN = datetime(2026, 11, 7, tzinfo=UTC).timestamp()

FULL = cc.Observation(words.SEEN_FULL)
NAME = cc.Observation(words.SEEN_NAME_ONLY)
SHORT = cc.Observation(words.SEEN_SHORTENED)
NOT_LISTED = cc.Observation(words.SEEN_NOT_LISTED)


def unknown(reason):
    return cc.Observation(words.SEEN_UNKNOWN, reason)


@pytest.fixture(autouse=True)
def _fresh():
    chats._rows.clear()
    claude_log._looked.clear()


@pytest.fixture
def home(tmp_path):
    home = tmp_path / "home"
    for root in (".claude", ".codex", ".cursor"):
        (home / root).mkdir(parents=True)
    return home


def project(home: Path, folder: str = "work/site") -> str:
    """A project Claude Code knows (a key under `projects` in ~/.claude.json)."""
    path = home / folder
    path.mkdir(parents=True, exist_ok=True)
    state_file = home / ".claude.json"
    state = json.loads(state_file.read_text()) if state_file.exists() else {"projects": {}}
    state["projects"][str(path)] = {}
    state_file.write_text(json.dumps(state))
    return str(path)


def skill(folder: Path, name: str, description: str, when: float = BEFORE) -> Path:
    path = folder / name / "SKILL.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\nname: {name}\ndescription: {description}\n---\nBody.\n")
    os.utime(path, (when, when))
    return path


def text(name: str) -> str:
    return f"Does {name} well."


def claude_chat(home, chat, folder, sent, at, origin="human", model="claude-opus-5-5", slug="p"):
    """A Claude Code chat whose list sent `sent` (name -> text, None = name only)."""
    content = "\n".join(f"- {n}: {t}" if t is not None else f"- {n}" for n, t in sent.items())
    entries = [list_entry(list(sent), content, folder=folder, at=at), assistant(model)]
    if origin is not None:
        entries.append(turn(origin, folder=folder, at=at))
    stamp = datetime.fromisoformat(at).timestamp()
    return write_chat(home, slug, chat, entries, stamp)


def codex_chat(home, name, folder, lines, at, window=None, model="gpt-6-astra", run="vscode"):
    """A Codex chat whose list holds `lines`; its log is `rollout-<name>`."""
    block = "<skills_instructions>\n" + "\n".join(lines) + "\n</skills_instructions>"
    started = (
        [{"type": "event_msg", "payload": {"type": "task_started", "model_context_window": window}}]
        if window
        else []
    )
    entries = [meta(folder=folder, run=run), *started, codex_turn(model), codex_list(block, at=at)]
    stamp = datetime.fromisoformat(at).timestamp()
    write_log(home / ".codex", name, entries, stamp)
    return f"rollout-{name}"


def compare(home, site, left, right, client="claude_code"):
    inventory = build_inventory(home)
    return cc.compare_chats(
        inventory, home, home / ".codex", claude_folder(home), client, site, left, right
    )


def results(found) -> dict[str, tuple]:
    return {r.name: (r.left, r.right, r.result) for r in found.rows}


def counts(found) -> tuple[int, int, int]:
    return found.changed, found.unchanged, found.unknown


# Which two chats: resolved exactly, or one fixed reason


def test_two_chats_are_found_by_their_ids(home):
    site = project(home)
    skill(home / ".claude/skills", "a", text("a"))
    claude_chat(home, "old", site, {"a": text("a")}, LEFT_AT)
    claude_chat(home, "new", site, {"a": text("a")}, RIGHT_AT)
    inventory = build_inventory(home)
    before = _snapshot(home)
    found = cc.compare_chats(
        inventory, home, home / ".codex", claude_folder(home), "claude_code", site, "old", "new"
    )
    assert isinstance(found, cc.Comparison)
    assert (found.left.chat, found.right.chat) == ("old", "new")
    assert _snapshot(home) == before  # nothing written


def test_one_chat_twice_is_unavailable(home):
    site = project(home)
    claude_chat(home, "old", site, {"a": text("a")}, LEFT_AT)
    assert compare(home, site, "old", "old") == cc.Unavailable(words.PAIR_SAME_CHAT)


def test_a_missing_gone_or_odd_id_is_never_replaced_by_the_default_chat(home):
    site = project(home)
    claude_chat(home, "old", site, {"a": text("a")}, LEFT_AT)
    claude_chat(home, "last", site, {"a": text("a")}, RIGHT_AT)  # Context's default chat
    for bad in ("gone", "../p/old", "*", "", "p/old"):
        assert compare(home, site, bad, "old") == cc.Unavailable(words.PAIR_NO_CHAT)
        assert compare(home, site, "old", bad) == cc.Unavailable(words.PAIR_NO_CHAT)
    # A stale id: the chat was in the menu, and its log is gone since.
    (home / ".claude/projects/p/old.jsonl").unlink()
    assert compare(home, site, "old", "last") == cc.Unavailable(words.PAIR_NO_CHAT)


def test_two_ids_of_one_log_are_one_chat(home):
    """A second name for the same log (here a link; on a disk that ignores case, `OLD`)."""
    site = project(home)
    log = claude_chat(home, "old", site, {"a": text("a")}, LEFT_AT)
    (log.parent / "alias.jsonl").symlink_to(log)
    assert compare(home, site, "old", "alias") == cc.Unavailable(words.PAIR_SAME_CHAT)


def test_a_log_gone_while_it_is_read_is_no_chat(home, monkeypatch):
    site = project(home)
    claude_chat(home, "old", site, {"a": text("a")}, LEFT_AT)
    claude_chat(home, "new", site, {"a": text("a")}, RIGHT_AT)

    def gone(*_):
        raise FileNotFoundError("removed")

    monkeypatch.setattr(cc, "picked_chat", gone)
    assert compare(home, site, "old", "new") == cc.Unavailable(words.PAIR_NO_CHAT)


def test_a_chat_in_another_folder_of_the_same_name_is_another_project(home):
    site = project(home, "work/site")
    other = project(home, "other/site")  # the same basename
    claude_chat(home, "here", site, {"a": text("a")}, LEFT_AT)
    claude_chat(home, "there", other, {"a": text("a")}, RIGHT_AT)
    assert compare(home, site, "here", "there") == cc.Unavailable(words.PAIR_NO_CHAT)
    # Its own project reads it, and nothing falls back to another folder's chat.
    assert compare(home, other, "here", "there") == cc.Unavailable(words.PAIR_NO_CHAT)


def test_a_chat_in_a_linked_worktree_is_its_projects(home):
    site = project(home)
    (Path(site) / ".git/worktrees/x").mkdir(parents=True)
    tree = home / "trees/x"
    tree.mkdir(parents=True)
    (tree / ".git").write_text(f"gitdir: {site}/.git/worktrees/x\n")
    (Path(site) / ".git/worktrees/x/gitdir").write_text(f"{tree}/.git\n")
    claude_chat(home, "main", site, {"a": text("a")}, LEFT_AT)
    claude_chat(home, "tree", str(tree), {"a": text("a")}, RIGHT_AT)
    found = compare(home, site, "main", "tree")
    assert isinstance(found, cc.Comparison)
    assert (found.left.chat, found.right.chat) == ("main", "tree")


def test_a_chat_of_another_client_and_a_client_kitden_does_not_read(home):
    site = project(home)
    claude_chat(home, "old", site, {"a": text("a")}, LEFT_AT)
    claude_chat(home, "new", site, {"a": text("a")}, RIGHT_AT)
    assert compare(home, site, "old", "new", "codex") == cc.Unavailable(words.PAIR_NO_CHAT)
    assert compare(home, site, "old", "new", "cursor") == cc.Unavailable(words.PAIR_NOT_READ)
    assert compare(home, site, "old", "new", "other") == cc.Unavailable(words.PAIR_NOT_READ)


def test_a_client_turned_off_in_kitden_is_unavailable(home):
    site = project(home)
    claude_chat(home, "old", site, {"a": text("a")}, LEFT_AT)
    claude_chat(home, "new", site, {"a": text("a")}, RIGHT_AT)
    set_client(home, "claude_code", False)
    assert compare(home, site, "old", "new") == cc.Unavailable(words.PAIR_CLIENT_OFF)


def test_an_unknown_project_is_unavailable(home):
    site = project(home)
    claude_chat(home, "old", site, {"a": text("a")}, LEFT_AT)
    claude_chat(home, "new", site, {"a": text("a")}, RIGHT_AT)
    for wanted in (str(home / "work/nowhere"), "site", str(home / "work")):
        assert compare(home, wanted, "old", "new") == cc.Unavailable(words.PAIR_UNKNOWN_PROJECT)


# How each chat showed each skill, and what changed


def test_twenty_full_then_sixteen_full_and_four_by_name_only(home):
    """examples/chat-cases.json, "Four changed descriptions"."""
    site = project(home)
    names = [f"s{n:02}" for n in range(20)]
    for name in names:
        skill(home / ".claude/skills", name, text(name))
    claude_chat(home, "old", site, {n: text(n) for n in names}, LEFT_AT)
    later = {n: (None if n in names[-4:] else text(n)) for n in names}
    claude_chat(home, "new", site, later, RIGHT_AT)
    found = compare(home, site, "old", "new")
    assert counts(found) == (4, 16, 0)
    got = results(found)
    assert [n for n, (_, _, r) in got.items() if r == "changed"] == names[-4:]
    assert got["s19"] == (FULL, NAME, "changed")
    assert got["s00"] == (FULL, FULL, "unchanged")


@pytest.mark.parametrize(
    ("left", "right", "expected"),
    [
        (NAME, FULL, "changed"),  # One skill became visible
        (FULL, SHORT, "changed"),  # A description was shortened
        (FULL, FULL, "unchanged"),  # No visibility change
        (FULL, unknown(words.UNKNOWN_NO_FILE), "unknown"),  # No evidence about a row
        (unknown(words.UNKNOWN_NO_FILE), unknown(words.UNKNOWN_NO_FILE), "unknown"),
        (FULL, NOT_LISTED, "changed"),  # Absent from a complete list
    ],
)
def test_each_case_of_the_table(left, right, expected):
    def side(seen):
        lines = () if seen == NOT_LISTED else (cc.Seen("a", "", seen),)
        return cc.Observed(lines, True)

    [row] = cc.compare_rows(side(left), side(right))
    assert (row.left, row.right, row.result) == (left, right, expected)


def test_a_duplicate_identity_is_unknown_on_both_sides():
    left = cc.Observed(
        (cc.Seen("a", "/x/a/SKILL.md", FULL), cc.Seen("a", "/y/a/SKILL.md", FULL)), True
    )
    right = cc.Observed((cc.Seen("a", "/x/a/SKILL.md", FULL),), True)
    [row] = cc.compare_rows(left, right)
    assert row == cc.Row(
        "a", unknown(words.UNKNOWN_REPEATED), unknown(words.UNKNOWN_NO_MATCH), "unknown"
    )


def test_a_name_only_one_side_lists_is_not_listed_only_in_a_complete_list():
    full = cc.Observed((cc.Seen("a", "", FULL), cc.Seen("b", "", FULL)), True)
    complete = cc.Observed((cc.Seen("a", "", FULL),), True)
    partial = cc.Observed((cc.Seen("a", "", FULL),), False)
    assert cc.compare_rows(full, complete)[1] == cc.Row("b", FULL, NOT_LISTED, "changed")
    assert cc.compare_rows(full, partial)[1] == cc.Row(
        "b", FULL, unknown(words.UNKNOWN_LIST_INCOMPLETE), "unknown"
    )
    # The right chat's order first, then what only the left one listed.
    assert [r.name for r in cc.compare_rows(complete, full)] == ["a", "b"]
    assert [r.name for r in cc.compare_rows(full, complete)] == ["a", "b"]


def test_the_same_chats_show_no_change(home):
    site = project(home)
    for name in ("a", "b"):
        skill(home / ".claude/skills", name, text(name))
    sent = {"a": text("a"), "b": None}
    claude_chat(home, "old", site, sent, LEFT_AT)
    claude_chat(home, "new", site, sent, RIGHT_AT)
    found = compare(home, site, "old", "new")
    assert counts(found) == (0, 2, 0)
    assert results(found) == {"a": (FULL, FULL, "unchanged"), "b": (NAME, NAME, "unchanged")}


def test_transitions_both_ways_and_a_skill_absent_from_a_complete_list(home):
    site = project(home)
    for name in ("up", "down", "gone", "new"):
        skill(home / ".claude/skills", name, text(name))
    claude_chat(
        home, "old", site, {"up": None, "down": text("down"), "gone": text("gone")}, LEFT_AT
    )
    later = {"up": text("up"), "down": None, "new": text("new")}
    claude_chat(home, "new", site, later, RIGHT_AT)
    got = results(compare(home, site, "old", "new"))
    assert got == {
        "up": (NAME, FULL, "changed"),
        "down": (FULL, NAME, "changed"),
        "new": (NOT_LISTED, FULL, "changed"),
        "gone": (FULL, NOT_LISTED, "changed"),
    }


def test_a_description_cut_at_the_cap_is_shortened(home):
    site = project(home)
    long = "The long skill does a great many careful things."
    skill(home / ".claude/skills", "long", long)
    claude_chat(home, "old", site, {"long": long[:20]}, LEFT_AT)
    found = compare_one(home, site, {"long": long[:20]})
    assert results(found)["long"][:2] == (SHORT, SHORT)


def chat_with_an_added_list(home, site, sent):
    """The left chat: its full list on Nov 5 sent `sent`, and the app added a skill on Nov 9."""
    content = "\n".join(f"- {n}: {t}" for n, t in sent.items())
    full = list_entry(list(sent), content, folder=site, at=LEFT_AT)
    later = "2026-11-09T10:00:00Z"
    added = list_entry(["extra"], "- extra", folder=site, at=later, isInitial=False)
    stamp = datetime.fromisoformat(later).timestamp()
    write_chat(home, "p", "old", [full, assistant(), turn("human", folder=site), added], stamp)


def test_a_cap_raised_after_the_full_list_does_not_change_its_word(home):
    """The cap was 20 when the full list was sent and 100 from Nov 7: the text sent is a cut of
    the unchanged file, whatever today's cap."""
    site = project(home)
    long = "The long skill does a great many careful things."
    skill(home / ".claude/skills", "long", long)
    settings = home / ".claude/settings.json"
    settings.write_text(json.dumps({"skillListingMaxDescChars": 100}))
    os.utime(settings, (BETWEEN, BETWEEN))
    chat_with_an_added_list(home, site, {"long": long[:20]})
    found = compare_one(home, site, {"long": long[:20]})
    assert results(found)["long"][0] == SHORT


def test_a_file_changed_after_the_full_list_is_no_proof_for_its_text(home):
    """The skill was sent whole; its file grew past the cap on Nov 7, before an added list."""
    site = project(home)
    settings = home / ".claude/settings.json"
    settings.write_text(json.dumps({"skillListingMaxDescChars": 20}))
    os.utime(settings, (BEFORE, BEFORE))
    skill(home / ".claude/skills", "a", "The a skill grew a great deal longer since.", when=BETWEEN)
    chat_with_an_added_list(home, site, {"a": "Does a."})
    found = compare_one(home, site, {"a": "Does a."})
    assert results(found)["a"][0] == unknown(words.UNKNOWN_FILE_CHANGED)


def test_a_text_shorter_than_its_unchanged_file_under_the_cap_is_unknown(home):
    """The same list sent another text longer than this file, so its cap let this file through
    whole; yet the chat sent less of it: the log does not show the whole description."""
    site = project(home)
    long = "The long skill does a great many careful things."
    longer = "The longer skill does even more careful things, and every one of them well."
    skill(home / ".claude/skills", "long", long)
    skill(home / ".claude/skills", "b", longer)
    claude_chat(home, "old", site, {"long": long[:20], "b": longer}, LEFT_AT)
    found = compare_one(home, site, {"long": long, "b": longer})
    assert results(found)["long"] == (unknown(words.UNKNOWN_SHORTER), FULL, "unknown")


def test_an_added_skill_sent_shorter_than_its_unchanged_file_is_unknown(home):
    site = project(home)
    skill(home / ".claude/skills", "a", text("a"))
    skill(home / ".claude/skills", "extra", "The extra skill does a great many things.")
    full = list_entry(["a"], f"- a: {text('a')}", folder=site, at=LEFT_AT)
    later = "2026-11-09T10:00:00Z"
    added = list_entry(["extra"], "- extra: The extra", folder=site, at=later, isInitial=False)
    stamp = datetime.fromisoformat(later).timestamp()
    write_chat(home, "p", "old", [full, assistant(), turn("human", folder=site), added], stamp)
    found = compare_one(home, site, {"a": text("a")})
    assert results(found)["extra"][0] == unknown(words.UNKNOWN_SHORTER)
    assert results(found)["a"][0] == FULL


def test_a_skill_file_with_no_description_is_unknown(home):
    """Claude Code then sends the start of the skill's body (docs/clients.md), which Kitden does
    not read."""
    site = project(home)
    path = home / ".claude/skills/nodesc/SKILL.md"
    path.parent.mkdir(parents=True)
    path.write_text("---\nname: nodesc\n---\nThe body starts here.\n")
    os.utime(path, (BEFORE, BEFORE))
    claude_chat(home, "old", site, {"nodesc": "The body starts here."}, LEFT_AT)
    found = compare_one(home, site, {"nodesc": None})
    assert results(found)["nodesc"] == (unknown(words.UNKNOWN_NO_DESCRIPTION), NAME, "unknown")


def test_a_skill_file_with_only_when_to_use_is_unknown(home):
    """No description but a when_to_use: the list still starts with the skill's body."""
    site = project(home)
    path = home / ".claude/skills/nd/SKILL.md"
    path.parent.mkdir(parents=True)
    path.write_text(
        "---\nname: nd\nwhen_to_use: When nd.\n---\nThe body starts here and goes on.\n"
    )
    os.utime(path, (BEFORE, BEFORE))
    sent = "The body starts here and goes on. - When nd."
    claude_chat(home, "old", site, {"nd": sent}, LEFT_AT)
    found = compare_one(home, site, {"nd": sent})
    no_description = unknown(words.UNKNOWN_NO_DESCRIPTION)
    assert results(found)["nd"] == (no_description, no_description, "unknown")


def test_a_file_over_the_cap_sent_cut_is_shortened(home):
    """Cap 20, a file longer than it: a text cut at 20 or a little before reads Shortened, as
    before Shorter than the file was added (that is for a text that should have been whole)."""
    site = project(home)
    long = "The long skill does a great many careful things."
    skill(home / ".claude/skills", "long", long)
    settings = home / ".claude/settings.json"
    settings.write_text(json.dumps({"skillListingMaxDescChars": 20}))
    os.utime(settings, (BEFORE, BEFORE))
    claude_chat(home, "old", site, {"long": long[:20]}, LEFT_AT)
    found = compare_one(home, site, {"long": long[:18]})
    assert results(found)["long"] == (SHORT, SHORT, "unchanged")


def compare_one(home, site, sent):
    claude_chat(home, "new", site, sent, RIGHT_AT)
    return compare(home, site, "old", "new")


def test_partial_evidence_mixed_known_and_unknown(home):
    """A skill with no file now, sent with a description: whether it was whole is not known."""
    site = project(home)
    skill(home / ".claude/skills", "a", text("a"))
    claude_chat(home, "old", site, {"a": text("a"), "lost": "Was here."}, LEFT_AT)
    found = compare_one(home, site, {"a": None, "lost": None})
    assert counts(found) == (1, 0, 1)
    assert results(found)["lost"] == (unknown(words.UNKNOWN_NO_FILE), NAME, "unknown")
    assert results(found)["a"] == (FULL, NAME, "changed")


def test_a_file_changed_since_a_chat_is_no_proof_for_it(home):
    site = project(home)
    skill(home / ".claude/skills", "a", text("a"), when=BETWEEN)  # after the left chat
    claude_chat(home, "old", site, {"a": text("a")}, LEFT_AT)
    found = compare_one(home, site, {"a": text("a")})
    assert results(found)["a"] == (unknown(words.UNKNOWN_FILE_CHANGED), FULL, "unknown")


def test_todays_settings_do_not_change_what_a_chat_showed(home):
    """The skill is Off and Name only now; both chats sent it whole."""
    site = project(home)
    skill(home / ".claude/skills", "a", text("a"))
    skill(home / ".claude/skills", "b", text("b"))
    claude_chat(home, "old", site, {"a": text("a"), "b": text("b")}, LEFT_AT)
    claude_chat(home, "new", site, {"a": text("a"), "b": text("b")}, RIGHT_AT)
    settings = home / ".claude/settings.json"
    settings.write_text(json.dumps({"skillOverrides": {"a": "off", "b": "name-only"}}))
    os.utime(settings, (BEFORE, BEFORE))
    got = results(compare(home, site, "old", "new"))
    assert got == {"a": (FULL, FULL, "unchanged"), "b": (FULL, FULL, "unchanged")}


def test_the_same_name_from_two_plugins_is_two_skills(home):
    site = project(home)
    claude_chat(home, "old", site, {"one:review": None, "two:review": None}, LEFT_AT)
    found = compare_one(home, site, {"one:review": None})
    assert results(found) == {
        "one:review": (NAME, NAME, "unchanged"),
        "two:review": (NAME, NOT_LISTED, "changed"),
    }


def test_codex_a_shortened_line_and_a_name_only_line(home):
    site = project(home)
    folder = home / ".agents/skills"
    long = "Turns rough notes into a tidy plan with steps and owners."
    a = skill(folder, "a", long).resolve()
    b = skill(folder, "b", text("b")).resolve()
    left = codex_chat(home, "old", site, [f"- a: {long} (file: {a})", f"- b: (file: {b})"], LEFT_AT)
    lines = [f"- a: {long[:20]} (file: {a})", f"- b: {text('b')} (file: {b})"]
    right = codex_chat(home, "new", site, lines, RIGHT_AT)
    got = results(compare(home, site, left, right, "codex"))
    assert got == {"a": (FULL, SHORT, "changed"), "b": (NAME, FULL, "changed")}


def test_codex_an_omitted_count_does_not_say_who_was_left_out(home):
    site = project(home)
    folder = home / ".agents/skills"
    a = skill(folder, "a", text("a")).resolve()
    b = skill(folder, "b", text("b")).resolve()
    both = [f"- a: {text('a')} (file: {a})", f"- b: {text('b')} (file: {b})"]
    left = codex_chat(home, "old", site, both, LEFT_AT)
    one = [
        f"- a: {text('a')} (file: {a})",
        "- 1 additional skill omitted from this bounded skills list.",
    ]
    right = codex_chat(home, "new", site, one, RIGHT_AT)
    got = results(compare(home, site, left, right, "codex"))
    assert got["b"] == (FULL, unknown(words.UNKNOWN_LIST_INCOMPLETE), "unknown")
    # With no count either: whether a Codex list leaves skills out without saying so is not
    # established (docs/clients.md), so b may have been left out.
    right = codex_chat(home, "new", site, one[:1], RIGHT_AT)
    got = results(compare(home, site, left, right, "codex"))
    assert got["b"] == (FULL, unknown(words.UNKNOWN_LIST_INCOMPLETE), "unknown")


def test_codex_a_list_of_names_only_is_not_complete(home):
    site = project(home)
    folder = home / ".agents/skills"
    a = skill(folder, "a", text("a")).resolve()
    b = skill(folder, "b", text("b")).resolve()
    left = codex_chat(home, "old", site, [f"- a: (file: {a})", f"- b: (file: {b})"], LEFT_AT)
    right = codex_chat(home, "new", site, [f"- a: (file: {a})"], RIGHT_AT)
    got = results(compare(home, site, left, right, "codex"))
    assert got["b"] == (NAME, unknown(words.UNKNOWN_LIST_INCOMPLETE), "unknown")


def test_codex_two_lines_of_one_name_and_a_moved_skill_cannot_be_matched(home):
    site = project(home)
    a = skill(home / ".agents/skills", "a", text("a")).resolve()
    other = skill(Path(site) / ".agents/skills", "a", text("a")).resolve()
    c = skill(home / ".agents/skills", "c", text("c")).resolve()
    c2 = skill(Path(site) / ".agents/skills", "c", text("c")).resolve()
    lines = [f"- a: {text('a')} (file: {a})", f"- a: {text('a')} (file: {other})"]
    left = codex_chat(home, "old", site, [*lines, f"- c: {text('c')} (file: {c})"], LEFT_AT)
    later = [f"- a: {text('a')} (file: {a})", f"- c: {text('c')} (file: {c2})"]
    right = codex_chat(home, "new", site, later, RIGHT_AT)
    got = results(compare(home, site, left, right, "codex"))
    no_match = unknown(words.UNKNOWN_NO_MATCH)
    assert got["a"] == (unknown(words.UNKNOWN_REPEATED), no_match, "unknown")
    moved = unknown(words.UNKNOWN_SOURCE_CHANGED)
    assert got["c"] == (moved, moved, "unknown")


def test_a_plugins_new_version_is_the_same_skill():
    plugin = "/h/.codex/plugins/cache/market/tools/{}/skills/a/SKILL.md"
    left = cc.Observed((cc.Seen("tools:a", plugin.format("1.0.0"), FULL),), True)
    right = cc.Observed((cc.Seen("tools:a", plugin.format("1.1.0"), NAME),), True)
    assert cc.compare_rows(left, right)[0].result == "changed"


# What each side says of its chat


def test_each_side_says_its_date_who_started_it_and_its_model(home):
    site = project(home)
    claude_chat(home, "old", site, {"a": None}, LEFT_AT, origin="peer", model="claude-sonnet-4-6")
    claude_chat(home, "new", site, {"a": None}, RIGHT_AT)
    found = compare(home, site, "old", "new")
    assert found.left.started_by == "agent" and found.right.started_by == "you"
    assert (found.left.model, found.right.model) == ("Sonnet 4.6", "Opus 5.5")
    assert found.left.date.startswith("Nov ") and ", " in found.left.date
    assert (found.left.window, found.right.window) == (None, None)
    assert found.model_differs and not found.window_differs
    assert found.earlier == "left"
    assert compare(home, site, "new", "old").earlier == "right"
    # A log with no marks: who started it is not told.
    claude_chat(home, "new", site, {"a": None}, RIGHT_AT, origin=None)
    assert compare(home, site, "old", "new").right.started_by is None


def test_a_long_model_name_is_cut_to_64_characters(home):
    """The page shows the model: a log's model id is display text, bounded before it leaves."""
    site = project(home)
    claude_chat(home, "old", site, {"a": None}, LEFT_AT, model="m" * 300)
    claude_chat(home, "new", site, {"a": None}, RIGHT_AT, model="n" * 65)
    found = compare(home, site, "old", "new")
    assert (found.left.model, found.right.model) == ("m" * 64, "n" * 64)
    assert found.model_differs
    a = skill(home / ".agents/skills", "a", text("a")).resolve()
    line = [f"- a: {text('a')} (file: {a})"]
    left = codex_chat(home, "o", site, line, LEFT_AT, model="g" * 64)
    right = codex_chat(home, "n", site, line, RIGHT_AT, model="g" * 64 + "x")
    found = compare(home, site, left, right, "codex")
    assert (found.left.model, found.right.model) == ("g" * 64, "g" * 64)


def test_order_is_not_known_when_the_chats_overlap(home):
    site = project(home)
    full = list_entry(["a"], "- a", folder=site, at=LEFT_AT)
    added = list_entry(["b"], "- b: Added.", folder=site, at=RIGHT_AT, isInitial=False)
    write_chat(home, "p", "long", [full, added, assistant()], 100)
    claude_chat(home, "mid", site, {"a": None}, "2026-11-07T10:00:00Z")
    assert compare(home, site, "long", "mid").earlier is None


def test_order_is_not_known_when_the_dates_shown_read_the_other_way(home):
    """`long` sent its list on Nov 5 and was typed in on Nov 12; `short` is of Nov 10. The lists
    are in order, the dates shown are not: the sides are named by their dates only."""
    site = project(home)
    full = list_entry(["a"], "- a", folder=site, at=LEFT_AT)
    typed = turn("human", folder=site, at="2026-11-12T10:00:00Z")
    write_chat(home, "p", "long", [full, assistant(), typed], 100)
    claude_chat(home, "short", site, {"a": None}, RIGHT_AT)
    found = compare(home, site, "long", "short")
    assert found.left.date.startswith("Nov 12") and found.right.date.startswith("Nov 10")
    assert found.earlier is None
    assert compare(home, site, "short", "long").earlier is None


def test_codex_sides_give_the_window_from_the_log_and_say_when_it_differs(home):
    site = project(home)
    a = skill(home / ".agents/skills", "a", text("a")).resolve()
    line = [f"- a: {text('a')} (file: {a})"]
    left = codex_chat(home, "old", site, line, LEFT_AT, window=258_400, run="exec")
    right = codex_chat(home, "new", site, line, RIGHT_AT, window=950_000)
    found = compare(home, site, left, right, "codex")
    assert (found.left.window, found.right.window) == (258_400, 950_000)
    assert found.window_differs and not found.model_differs
    # A `codex exec` run is a script; whether a person started the other is not told.
    assert (found.left.started_by, found.right.started_by) == ("script", None)


def test_no_private_text_reaches_the_comparison(tmp_path):
    """A marker in a prompt, in a description and in the home path is in no field: only the
    skill's name and the fixed words are."""
    marker = "PRIVATE-7f3a"
    home = tmp_path / f"home-{marker}"
    for root in (".claude", ".codex", ".cursor"):
        (home / root).mkdir(parents=True)
    site = project(home)
    said = f"Secret {marker} text."
    skill(home / ".claude/skills", "a", said)
    for chat, at in (("old", LEFT_AT), ("new", RIGHT_AT)):
        prompt = turn("human", folder=site, at=at) | {
            "message": {"role": "user", "content": marker}
        }
        entry = list_entry(["a", "lost"], f"- a: {said}\n- lost: {said}", folder=site, at=at)
        write_chat(home, "p", chat, [entry, assistant(), prompt], 100)
    folder = home / ".agents/skills"
    path = skill(folder, "c", said).resolve()
    line = [f"- c: {said} (file: {path})"]
    codex = [
        codex_chat(home, name, site, line, at) for name, at in (("o", LEFT_AT), ("n", RIGHT_AT))
    ]
    answers = [
        compare(home, site, *codex, "codex"),
        compare(home, site, "old", "new"),
        compare(home, site, "old", "old"),
        compare(home, site, "old", "gone"),
        compare(home, str(home / "nowhere"), "old", "new"),
    ]
    assert isinstance(answers[0], cc.Comparison) and answers[0].unchanged == 1
    assert isinstance(answers[1], cc.Comparison) and answers[1].unknown == 1
    for answer in answers:
        assert marker not in repr(asdict(answer))


def test_the_unknown_words_say_no_more_than_is_known():
    assert words.UNKNOWN_LIST_INCOMPLETE == "List may be incomplete"
    assert words.UNKNOWN_SOURCE_CHANGED == "Other file"
    assert words.UNKNOWN_SHORTER == "Shorter than the file"
    assert words.UNKNOWN_OTHER_TEXT == "Not the file's text"
    assert words.UNKNOWN_NO_DESCRIPTION == "No description in the file"


# What the log does not prove (second review)


def test_a_name_the_list_holds_no_line_for_leaves_no_comparison(home):
    """The list names two skills and holds a line for one: the other is not a bare name."""
    site = project(home)
    for name in ("a", "b"):
        skill(home / ".claude/skills", name, text(name))
    entry = list_entry(["a", "b"], f"- a: {text('a')}", folder=site, at=LEFT_AT)
    stamp = datetime.fromisoformat(LEFT_AT).timestamp()
    write_chat(home, "p", "old", [entry, assistant(), turn("human", folder=site)], stamp)
    found = compare_one(home, site, {"a": text("a"), "b": text("b")})
    assert found == cc.Unavailable(words.PAIR_NO_CHAT)


def chat_then(home, site, *later):
    """The left chat `old`: a good full list of a and b on Nov 5, typed in then, and `later`."""
    for name in ("a", "b", "c", "x"):
        skill(home / ".claude/skills", name, text(name))
    content = f"- a: {text('a')}\n- b: {text('b')}"
    full = list_entry(["a", "b"], content, folder=site, at=LEFT_AT)
    first = [full, assistant(), turn("human", folder=site, at=LEFT_AT)]
    write_chat(home, "p", "old", [*first, *later], datetime.fromisoformat(LATER_AT).timestamp())


def test_a_later_full_list_kitden_could_not_read_leaves_no_list(home):
    site = project(home)
    chat_then(home, site, list_entry(["a"], "- a", folder=site, at=LATER_AT, skillCount=3))
    claude_chat(home, "new", site, {"a": text("a"), "b": text("b")}, RIGHT_AT)
    assert compare(home, site, "old", "new") == cc.Unavailable(words.PAIR_NO_CHAT)


def test_a_later_added_list_kitden_could_not_read_leaves_no_comparison(home):
    site = project(home)
    added = list_entry(["c"], "- c", folder=site, at=LATER_AT, isInitial=False, skillCount=2)
    chat_then(home, site, added)
    sent = {"a": text("a"), "b": text("b"), "c": text("c")}
    assert compare_one(home, site, sent) == cc.Unavailable(words.PAIR_NO_CHAT)


@pytest.mark.parametrize("initial", [False, True])
def test_a_name_twice_in_one_list_leaves_no_comparison(home, initial):
    site = project(home)
    twice = list_entry(["x", "x"], "- x: One.\n- x: Two.", folder=site, at=LATER_AT)
    chat_then(home, site, twice | {"attachment": twice["attachment"] | {"isInitial": initial}})
    found = compare_one(home, site, {"a": text("a"), "b": text("b"), "x": text("x")})
    assert found == cc.Unavailable(words.PAIR_NO_CHAT)


def test_a_text_of_the_same_length_but_not_the_files_is_unknown(home):
    site = project(home)
    skill(home / ".claude/skills", "a", "Does a well.")
    claude_chat(home, "old", site, {"a": "Does b well."}, LEFT_AT)
    found = compare_one(home, site, {"a": "Does a well."})
    assert results(found)["a"] == (unknown(words.UNKNOWN_OTHER_TEXT), FULL, "unknown")


def test_a_shorter_text_that_is_no_cut_of_the_file_is_unknown(home):
    """Cap 20 and a longer file: a text of 20 that is not the file's start is no cut of it."""
    site = project(home)
    long = "The long skill does a great many careful things."
    skill(home / ".claude/skills", "long", long)
    settings = home / ".claude/settings.json"
    settings.write_text(json.dumps({"skillListingMaxDescChars": 20}))
    os.utime(settings, (BEFORE, BEFORE))
    claude_chat(home, "old", site, {"long": "Another text, twenty"}, LEFT_AT)
    found = compare_one(home, site, {"long": long[:20]})
    assert results(found)["long"] == (unknown(words.UNKNOWN_OTHER_TEXT), SHORT, "unknown")


def test_a_skill_file_whose_time_does_not_read_is_unknown(home, monkeypatch):
    """The scan found the file; then its time does not read: it was removed while it was read.
    (On Python 3.13 `is_file` reads the time too, so the file is not read at all: Unknown for
    the same reason.)"""
    site = project(home)
    path = skill(home / ".claude/skills", "a", text("a"))
    claude_chat(home, "old", site, {"a": text("a")}, LEFT_AT)
    claude_chat(home, "new", site, {"a": text("a")}, RIGHT_AT)
    inventory = build_inventory(home)
    stat = Path.stat

    def no_time(self, *args, **kw):
        if self == path:
            raise FileNotFoundError(errno.ENOENT, "removed")
        return stat(self, *args, **kw)

    monkeypatch.setattr(Path, "stat", no_time)
    found = cc.compare_chats(
        inventory, home, home / ".codex", claude_folder(home), "claude_code", site, "old", "new"
    )
    got = results(found)["a"]
    assert got == (unknown(words.UNKNOWN_NO_FILE), unknown(words.UNKNOWN_NO_FILE), "unknown")


def test_codex_a_text_of_the_same_length_but_not_the_files_is_unknown(home):
    site = project(home)
    a = skill(home / ".agents/skills", "a", "Does a well.").resolve()
    left = codex_chat(home, "old", site, [f"- a: Does b well. (file: {a})"], LEFT_AT)
    right = codex_chat(home, "new", site, [f"- a: Does a well. (file: {a})"], RIGHT_AT)
    got = results(compare(home, site, left, right, "codex"))
    assert got["a"] == (unknown(words.UNKNOWN_OTHER_TEXT), FULL, "unknown")


def settings_now(home, how):
    """Today's settings file: none, one older than the chats, or one changed since them."""
    settings = home / ".claude/settings.json"
    if how is None:
        return
    settings.write_text(json.dumps({"skillListingMaxDescChars": 20}))
    when = BEFORE if how == "old" else BETWEEN
    os.utime(settings, (when, when))


@pytest.mark.parametrize("how", [None, "old", "new"])
def test_todays_settings_file_does_not_decide_a_past_chat(home, how):
    site = project(home)
    long = "The long skill does a great many careful things."
    skill(home / ".claude/skills", "long", long)
    skill(home / ".claude/skills", "a", text("a"))
    settings_now(home, how)
    claude_chat(home, "old", site, {"long": long[:20], "a": text("a")}, LEFT_AT)
    found = compare_one(home, site, {"long": None, "a": text("a")})
    assert results(found) == {
        "long": (SHORT, NAME, "changed"),
        "a": (FULL, FULL, "unchanged"),
    }


@pytest.mark.parametrize("config", [False, True])
def test_codex_todays_config_does_not_decide_a_past_chat(home, config):
    """A line whose file is gone: only the log could tell it went whole, and it does not."""
    site = project(home)
    if config:
        path = home / ".codex/config.toml"
        path.write_text('model = "gpt-6-astra"\n')
        os.utime(path, (BEFORE, BEFORE))
    gone = home / ".agents/skills/gone/SKILL.md"
    left = codex_chat(
        home, "old", site, [f"- gone: {text('gone')} (file: {gone})"], LEFT_AT, window=258_400
    )
    right = codex_chat(home, "new", site, [f"- gone: (file: {gone})"], RIGHT_AT, window=258_400)
    got = results(compare(home, site, left, right, "codex"))
    assert got["gone"] == (unknown(words.UNKNOWN_NO_FILE), NAME, "unknown")


def codex_then(home, site, later_lines):
    """The left Codex chat: a list of a on Nov 5, then a block of `later_lines` on Nov 9."""
    a = skill(home / ".agents/skills", "a", text("a")).resolve()
    first = "<skills_instructions>\n" + f"- a: {text('a')} (file: {a})" + "\n</skills_instructions>"
    then = "<skills_instructions>\n" + "\n".join(later_lines) + "\n</skills_instructions>"
    entries = [
        meta(folder=site),
        codex_turn(),
        codex_list(first, at=LEFT_AT),
        codex_list(then, at="2026-11-09T10:00:00Z"),
    ]
    write_log(home / ".codex", "old", entries, datetime.fromisoformat(RIGHT_AT).timestamp())
    right = codex_chat(home, "new", site, [f"- a: {text('a')} (file: {a})"], RIGHT_AT)
    return "rollout-old", right


@pytest.mark.parametrize(
    "later", [["- 3 additional skills omitted from this bounded skills list."], []]
)
def test_codex_a_later_block_with_no_skill_lines_leaves_no_list(home, later):
    site = project(home)
    left, right = codex_then(home, site, later)
    assert compare(home, site, left, right, "codex") == cc.Unavailable(words.PAIR_NO_CHAT)


# The bullets of the "How to use skills" part of a Codex skills block, as the second review
# read them in Codex 0.177.4's program (not checked by Kitden; docs/clients.md).
HOW_TO_USE = [
    "- Discovery: the list above is the skills available in this session.",
    "- Trigger rules: use a skill when the task matches its description.",
    "- Missing/blocked: if a named skill is not in the list, say so briefly.",
    "- How to use a skill (progressive disclosure): open its SKILL.md first.",
    "- Context hygiene: keep the context small.",
    "- Safety and fallback: if a skill cannot be applied cleanly, say so.",
    "- Root aliases: a path may start with an alias of a root.",
]


def test_codex_bullets_that_are_no_skill_line_lose_nothing(home):
    site = project(home)
    a = skill(home / ".agents/skills", "a", text("a")).resolve()
    lines = [f"- a: {text('a')} (file: {a})", *HOW_TO_USE]
    left = codex_chat(home, "old", site, lines, LEFT_AT)
    right = codex_chat(home, "new", site, lines, RIGHT_AT)
    found = compare(home, site, left, right, "codex")
    assert counts(found) == (0, 1, 0)
    assert not found.lost  # the page can say "The same skills appeared in the same form."


def test_codex_a_line_kitden_does_not_know_means_the_list_lost_evidence(home):
    """A line with a skill line's mark (`(file:`) that Kitden cannot read."""
    site = project(home)
    a = skill(home / ".agents/skills", "a", text("a")).resolve()
    lines = [f"- a: {text('a')} (file: {a})", "- b (file: /x/b/SKILL.md) of a shape not known"]
    left = codex_chat(home, "old", site, lines, LEFT_AT)
    right = codex_chat(home, "new", site, lines[:1], RIGHT_AT)
    found = compare(home, site, left, right, "codex")
    assert counts(found) == (0, 1, 0)
    assert found.lost
    same = compare(home, site, right, codex_chat(home, "two", site, lines[:1], RIGHT_AT), "codex")
    assert not same.lost


def test_codex_lists_that_left_skills_out_never_read_as_the_same_form(home):
    """Both lists hold the same lines and say one more skill was left out: which, is not known."""
    site = project(home)
    a = skill(home / ".agents/skills", "a", text("a")).resolve()
    whole = [f"- a: {text('a')} (file: {a})"]
    cut = [*whole, "- 1 additional skill omitted from this bounded skills list."]
    left = codex_chat(home, "old", site, cut, LEFT_AT)
    right = codex_chat(home, "new", site, cut, RIGHT_AT)
    found = compare(home, site, left, right, "codex")
    assert counts(found) == (0, 1, 0)
    assert found.lost  # the page says "No confirmed changes", not the same form
    one = compare(home, site, left, codex_chat(home, "two", site, whole, RIGHT_AT), "codex")
    assert one.lost


def two_folder_chat(home, site, there, full_there=False):
    """The left chat: a full list of a in `site` on Nov 5, then on Nov 9 a list from `there`:
    another full list, or one that adds b."""
    for name in ("a", "b"):
        skill(home / ".claude/skills", name, text(name))
    full = list_entry(["a"], f"- a: {text('a')}", folder=site, at=LEFT_AT)
    then = "2026-11-09T10:00:00Z"
    later = list_entry(
        ["a", "b"] if full_there else ["b"],
        f"- a: {text('a')}\n- b: {text('b')}" if full_there else f"- b: {text('b')}",
        folder=there,
        at=then,
        isInitial=full_there,
    )
    stamp = datetime.fromisoformat(then).timestamp()
    write_chat(home, "p", "old", [full, assistant(), turn("human", folder=site), later], stamp)
    claude_chat(home, "new", site, {"a": text("a"), "b": text("b")}, RIGHT_AT)


@pytest.mark.parametrize("full_there", [False, True])
def test_a_chat_whose_lists_came_from_another_folder_is_not_compared(home, full_there):
    """All projects shows this chat with what the other folder's list added (or its later full
    list); the project alone holds less. The comparison would judge another list."""
    site = project(home)
    other = project(home, "other/place")
    two_folder_chat(home, site, other, full_there)
    shown = chats.picked_chat("claude_code", home / ".claude", "old", None)
    scoped = chats.picked_chat("claude_code", home / ".claude", "old", site)
    assert shown != scoped  # the card and a scoped read differ
    assert compare(home, site, "old", "new") == cc.Unavailable(words.PAIR_FOLDERS)


def test_a_chat_whose_list_was_put_together_in_two_folders_of_a_project_is_not_compared(home):
    site = project(home)
    (Path(site) / ".git/worktrees/x").mkdir(parents=True)
    tree = home / "trees/x"
    tree.mkdir(parents=True)
    (tree / ".git").write_text(f"gitdir: {site}/.git/worktrees/x\n")
    (Path(site) / ".git/worktrees/x/gitdir").write_text(f"{tree}/.git\n")
    two_folder_chat(home, site, str(tree))
    assert compare(home, site, "old", "new") == cc.Unavailable(words.PAIR_FOLDERS)


@pytest.mark.parametrize("full_at", ["2026-11-09T10:00:00Z", "", "not a time"])
def test_a_list_that_runs_backwards_or_borrows_a_time_leaves_no_comparison(home, full_at):
    """The full list is after its added list, or has no time and would take the added list's."""
    site = project(home)
    full = list_entry(["a"], "- a", folder=site, at=full_at)
    added = list_entry(["b"], "- b", folder=site, at="2026-11-06T10:00:00Z", isInitial=False)
    write_chat(home, "p", "odd", [full, assistant(), added], 100)
    claude_chat(home, "new", site, {"a": None}, RIGHT_AT)
    assert compare(home, site, "odd", "new") == cc.Unavailable(words.PAIR_NO_CHAT)


def test_codex_a_model_a_later_turn_may_have_set_is_left_out(home):
    site = project(home)
    a = skill(home / ".agents/skills", "a", text("a")).resolve()
    block = f"<skills_instructions>\n- a: {text('a')} (file: {a})\n</skills_instructions>"
    stamp = datetime.fromisoformat(LEFT_AT).timestamp()
    for name, models in (
        ("one", ["gpt-6-astra", "gpt-6-astra"]),
        ("two", ["gpt-6-astra", "gpt-7"]),
    ):
        entries = [meta(folder=site), codex_turn(models[0]), codex_list(block, at=LEFT_AT)]
        write_log(home / ".codex", name, [*entries, codex_turn(models[1])], stamp)
    right = codex_chat(home, "new", site, [f"- a: {text('a')} (file: {a})"], RIGHT_AT)
    assert compare(home, site, "rollout-one", right, "codex").left.model == "gpt-6-astra"
    found = compare(home, site, "rollout-two", right, "codex")
    assert found.left.model is None
    assert not found.model_differs


def test_two_logs_with_one_id_are_not_compared(home):
    """Two files answer to the id: the comparison never picks the newest."""
    site = project(home)
    claude_chat(home, "old", site, {"a": text("a")}, LEFT_AT)
    claude_chat(home, "old", site, {"a": None}, "2026-11-06T10:00:00Z", slug="q")
    claude_chat(home, "new", site, {"a": text("a")}, RIGHT_AT)
    assert compare(home, site, "old", "new") == cc.Unavailable(words.PAIR_NO_CHAT)
    assert compare(home, site, "new", "old") == cc.Unavailable(words.PAIR_NO_CHAT)


def test_codex_two_logs_with_one_id_are_not_compared(home):
    site = project(home)
    a = skill(home / ".agents/skills", "a", text("a")).resolve()
    line = [f"- a: {text('a')} (file: {a})"]
    left = codex_chat(home, "old", site, line, LEFT_AT)
    block = "<skills_instructions>\n" + line[0] + "\n</skills_instructions>"
    entries = [meta(folder=site), codex_turn(), codex_list(block, at=LEFT_AT)]
    write_log(home / ".codex", "old", entries, 100, day="2026/11/09")
    right = codex_chat(home, "new", site, line, RIGHT_AT)
    assert compare(home, site, left, right, "codex") == cc.Unavailable(words.PAIR_NO_CHAT)


def test_a_cut_shorter_than_another_text_of_its_list_is_no_cap_cut(home):
    """One cap for every description, at least 40 here (a 40-character text went whole): a
    20-character cut of a 48-character file is no cap cut."""
    site = project(home)
    long = "The long skill does a great many careful things."
    forty = "Does b with care, and does it every time"
    skill(home / ".claude/skills", "long", long)
    skill(home / ".claude/skills", "b", forty)
    claude_chat(home, "old", site, {"long": long[:20], "b": forty}, LEFT_AT)
    found = compare_one(home, site, {"long": None, "b": forty})
    assert results(found)["long"] == (unknown(words.UNKNOWN_SHORTER), NAME, "unknown")
    assert counts(found) == (0, 1, 1)


def test_a_cut_alone_in_its_list_is_shortened(home):
    """The scenario before the wave: the chat sent 20 of a 48-character file, the only text of
    its list. The log shows the file's start, and nothing in it contradicts a cap of 20."""
    site = project(home)
    long = "The long skill does a great many careful things."
    skill(home / ".claude/skills", "long", long)
    claude_chat(home, "old", site, {"long": long[:20]}, LEFT_AT)
    found = compare_one(home, site, {"long": long})
    assert results(found)["long"] == (SHORT, FULL, "changed")


# Compared only when every skill list of each chat was read cleanly (third review)


@pytest.mark.parametrize("initial", [True, False])
def test_a_list_kitden_skipped_in_another_folder_leaves_no_comparison(home, initial):
    """A later list from another folder with a bad count: a replacement or an addition."""
    site = project(home)
    other = project(home, "other/place")
    content = f"- a: {text('a')}\n- b: {text('b')}"
    bad = list_entry(
        ["a", "b"], content, folder=other, at=LATER_AT, isInitial=initial, skillCount=3
    )
    chat_then(home, site, bad)
    claude_chat(home, "new", site, {"a": None, "b": text("b")}, RIGHT_AT)
    assert compare(home, site, "old", "new") == cc.Unavailable(words.PAIR_NO_CHAT)


def test_a_turn_typed_in_another_folder_leaves_no_comparison(home):
    """The two reads give two dates: only the project's read would give an order."""
    site = project(home)
    other = project(home, "other/place")
    chat_then(home, site, turn("human", folder=other, at="2026-11-12T10:00:00Z"))
    claude_chat(home, "new", site, {"a": text("a"), "b": text("b")}, RIGHT_AT)
    assert compare(home, site, "old", "new") == cc.Unavailable(words.PAIR_FOLDERS)


def test_a_skipped_added_list_that_names_a_listed_skill_again_leaves_no_comparison(home):
    """The addition sent a by name only, and its count is wrong: a's Full is no longer known."""
    site = project(home)
    added = list_entry(["a"], "- a", folder=site, at=LATER_AT, isInitial=False, skillCount=2)
    chat_then(home, site, added)
    claude_chat(home, "new", site, {"a": None, "b": text("b")}, RIGHT_AT)
    assert compare(home, site, "old", "new") == cc.Unavailable(words.PAIR_NO_CHAT)


@pytest.mark.parametrize("line", ["- a:", "- a:   "])
def test_a_colon_with_no_text_leaves_no_comparison(home, line):
    site = project(home)
    skill(home / ".claude/skills", "a", text("a"))
    entry = list_entry(["a"], line, folder=site, at=LEFT_AT)
    write_chat(home, "p", "old", [entry, assistant(), turn("human", folder=site, at=LEFT_AT)], 100)
    claude_chat(home, "new", site, {"a": text("a")}, RIGHT_AT)
    assert compare(home, site, "old", "new") == cc.Unavailable(words.PAIR_NO_CHAT)


def test_a_line_for_a_name_the_list_does_not_announce_leaves_no_comparison(home):
    """The list names a and b; its lines are a and c."""
    site = project(home)
    entry = list_entry(["a", "b"], "- a\n- c", folder=site, at=LEFT_AT)
    write_chat(home, "p", "old", [entry, assistant(), turn("human", folder=site, at=LEFT_AT)], 100)
    claude_chat(home, "new", site, {"a": None, "b": None, "c": None}, RIGHT_AT)
    assert compare(home, site, "old", "new") == cc.Unavailable(words.PAIR_NO_CHAT)


def test_a_full_list_with_no_time_of_its_own_leaves_no_comparison(home):
    """It would borrow the later addition's time, and a's file (Nov 7) would pass as unchanged."""
    site = project(home)
    skill(home / ".claude/skills", "a", text("a"), when=BETWEEN)
    full = list_entry(["a"], f"- a: {text('a')}", folder=site, at="")
    added = list_entry(["x"], "- x", folder=site, at=LATER_AT, isInitial=False)
    write_chat(home, "p", "old", [full, assistant(), turn("human", folder=site), added], 100)
    claude_chat(home, "new", site, {"a": None}, RIGHT_AT)
    assert compare(home, site, "old", "new") == cc.Unavailable(words.PAIR_NO_CHAT)


def test_added_lists_whose_times_run_backwards_leave_no_comparison(home):
    """The full list on Nov 5, additions on Nov 12 and Nov 9; the other chat is of Nov 10."""
    site = project(home)
    later = [
        list_entry(["x"], "- x", folder=site, at="2026-11-12T10:00:00Z", isInitial=False),
        list_entry(["c"], "- c", folder=site, at=LATER_AT, isInitial=False),
    ]
    chat_then(home, site, *later)
    claude_chat(home, "new", site, {"a": text("a"), "b": text("b")}, RIGHT_AT)
    assert compare(home, site, "old", "new") == cc.Unavailable(words.PAIR_NO_CHAT)


def codex_gone(home, site, lines):
    """A left Codex chat whose list holds `lines`, and a right one that sends `gone` by name."""
    gone = home / ".agents/skills/gone/SKILL.md"
    left = codex_chat(home, "old", site, [line.format(gone=gone) for line in lines], LEFT_AT)
    right = codex_chat(home, "new", site, [f"- gone: (file: {gone})"], RIGHT_AT)
    return results(compare(home, site, left, right, "codex"))


def test_codex_a_text_at_the_cap_is_not_full_without_its_file(home):
    site = project(home)
    got = codex_gone(home, site, ["- gone: " + "w" * 1024 + " (file: {gone})"])
    assert got["gone"] == (unknown(words.UNKNOWN_NO_FILE), NAME, "unknown")


def test_codex_a_text_shorter_than_another_is_not_full_without_its_file(home):
    site = project(home)
    long = "Turns rough notes into a tidy plan with steps and owners."
    b = skill(home / ".agents/skills", "b", long).resolve()
    lines = ["- gone: Short text. (file: {gone})", f"- b: {long} (file: {b})"]
    got = codex_gone(home, site, lines)
    assert got["gone"] == (unknown(words.UNKNOWN_NO_FILE), NAME, "unknown")


def test_codex_a_plugins_replaced_file_is_not_the_chats_file(home):
    """The chat's version of the plugin is gone; its new version has a file of the same text,
    dated before the chat."""
    site = project(home)
    cache = home / ".codex/plugins/cache/market/tools"
    skill(cache / "1.1.0/skills", "a", text("a"))
    logged = cache / "1.0.0/skills/a/SKILL.md"
    left = codex_chat(home, "old", site, [f"- tools:a: {text('a')} (file: {logged})"], LEFT_AT)
    right = codex_chat(home, "new", site, [f"- tools:a: (file: {logged})"], RIGHT_AT)
    got = results(compare(home, site, left, right, "codex"))
    assert got["tools:a"] == (unknown(words.UNKNOWN_NO_FILE), NAME, "unknown")


def test_an_ordinary_pair_reads_the_same_skills_in_the_same_form(home):
    """Plain, name only, when_to_use, folded, quoted, cut at the cap, and a skill added during
    the chat by a clean list: both chats sent the same."""
    site = project(home)
    folder = home / ".claude/skills"
    files = {
        "plain": "description: Does plain well.\n",
        "bare": "description: Sent by name only.\n",
        "when": "description: Does when well.\nwhen_to_use: When it is time.\n",
        "folded": "description: >\n  Folds two\n  lines.\n",
        "quoted": 'description: "Quoted: with a colon."\n',
        "long": "description: The long skill does a great many careful things.\n",
        "extra": "description: Added during the chat.\n",
    }
    for name, front in files.items():
        path = folder / name / "SKILL.md"
        path.parent.mkdir(parents=True)
        path.write_text(f"---\nname: {name}\n{front}---\nBody.\n")
        os.utime(path, (BEFORE, BEFORE))
    sent = {n: list_text(read_skill(folder / n)) for n in files}
    cap = max(len(t) for n, t in sent.items() if n not in ("long", "extra"))
    assert len(sent["long"]) > cap
    sent |= {"bare": None, "long": sent["long"][:cap]}
    extra = sent.pop("extra")
    for chat, at, then in (("old", LEFT_AT, LATER_AT), ("new", RIGHT_AT, "2026-11-11T10:00:00Z")):
        content = "\n".join(f"- {n}: {t}" if t is not None else f"- {n}" for n, t in sent.items())
        entries = [
            list_entry(list(sent), content, folder=site, at=at),
            assistant(),
            turn("human", folder=site, at=at),
            list_entry(["extra"], f"- extra: {extra}", folder=site, at=then, isInitial=False),
        ]
        write_chat(home, "p", chat, entries, datetime.fromisoformat(then).timestamp())
    found = compare(home, site, "old", "new")
    assert isinstance(found, cc.Comparison)
    assert (counts(found), found.lost) == ((0, 7, 0), False)
    got = results(found)
    assert (got["long"][0], got["bare"][0], got["extra"][0]) == (SHORT, NAME, FULL)
    assert {got[n][0] for n in ("plain", "when", "folded", "quoted")} == {FULL}


@pytest.mark.parametrize(
    "line", ["- a:    (file: {a})", "- a [r]: ", "- a:    (executor package: p/a)"]
)
def test_codex_a_colon_with_no_text_leaves_no_comparison(home, line):
    site = project(home)
    a = skill(home / ".agents/skills", "a", text("a")).resolve()
    roots = [f"- `r` = `{a.parent.parent}`"]
    left = codex_chat(home, "old", site, [*roots, line.format(a=a)], LEFT_AT)
    right = codex_chat(home, "new", site, [*roots, f"- a: (file: {a})"], RIGHT_AT)
    assert compare(home, site, left, right, "codex") == cc.Unavailable(words.PAIR_NO_CHAT)
    # A name-only line has nothing after its colon, or no colon.
    for name_only in (f"- a: (file: {a})", "- a [r]"):
        left = codex_chat(home, "old", site, [*roots, name_only], LEFT_AT)
        assert isinstance(compare(home, site, left, right, "codex"), cc.Comparison)


@pytest.mark.parametrize("times", [("",), ("not a time",), ("2026-11-09T10:00:00Z", LEFT_AT)])
def test_codex_a_list_with_no_time_or_blocks_that_run_backwards_leave_no_comparison(home, times):
    """The list used has no time of its own, or the last block is dated before the one before."""
    site = project(home)
    a = skill(home / ".agents/skills", "a", text("a")).resolve()
    block = f"<skills_instructions>\n- a: {text('a')} (file: {a})\n</skills_instructions>"
    entries = [meta(folder=site), codex_turn(), *(codex_list(block, at=at) for at in times)]
    write_log(home / ".codex", "old", entries, datetime.fromisoformat(RIGHT_AT).timestamp())
    right = codex_chat(home, "new", site, [f"- a: {text('a')} (file: {a})"], RIGHT_AT)
    assert compare(home, site, "rollout-old", right, "codex") == cc.Unavailable(words.PAIR_NO_CHAT)
