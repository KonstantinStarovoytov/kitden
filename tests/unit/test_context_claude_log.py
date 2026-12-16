"""Claude Code's last skill list, read from chat logs written into a sandbox home."""

import json
import math
import os
import time
from datetime import datetime
from pathlib import Path

import pytest

from kitden.context import claude_log
from kitden.context.claude_log import (
    SentList,
    Unreadable,
    chat_id_ok,
    earlier_descriptions,
    find_claude_chat,
    last_claude_list,
    last_entry,
)
from tests.conftest import quick


def list_entry(
    names,
    content,
    *,
    folder="/work/a",
    version="2.1.311",
    entrypoint="claude-desktop",
    sidechain=False,
    at="2026-11-09T10:00:00Z",
    **attachment,
):
    return {
        "type": "attachment",
        "timestamp": at,
        "version": version,
        "entrypoint": entrypoint,
        "cwd": folder,
        "isSidechain": sidechain,
        "attachment": {
            "type": "skill_listing",
            "isInitial": True,
            "skillCount": len(names),
            "names": names,
            "content": content,
            **attachment,
        },
    }


def assistant(model="claude-opus-5-5"):
    return {"type": "assistant", "message": {"model": model}}


def turn(origin, *, folder="/work/a", at="2026-11-09T10:00:00Z", entrypoint="claude-desktop"):
    """A `user` entry that starts a turn, marked with who started it (no mark when None)."""
    entry = {
        "type": "user",
        "message": {"role": "user", "content": "Do it."},
        "timestamp": at,
        "cwd": folder,
        "entrypoint": entrypoint,
    }
    return entry | ({} if origin is None else {"turnOrigin": origin})


def write_chat(home: Path, slug, name, entries, mtime, raw_tail=""):
    path = home / ".claude/projects" / slug / f"{name}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(e) + "\n" for e in entries) + raw_tail)
    os.utime(path, (mtime, mtime))
    return path


def test_reads_names_and_sent_text_from_the_last_full_list(tmp_path):
    first = list_entry(["a"], "- a: Old.", at="2026-11-08T09:00:00Z")
    second = list_entry(["a", "b"], "- a: Does A.\n- b")
    write_chat(
        tmp_path, "p", "chat", [first, assistant("claude-sonnet-4-6"), second, assistant()], 100
    )
    got = last_claude_list(tmp_path / ".claude", None)
    assert got == SentList(
        client="claude_code",
        at="2026-11-09T10:00:00Z",
        version="2.1.311",
        surface="in the Claude app",
        model="claude-opus-5-5",
        folder="/work/a",
        skills=(("a", "Does A."), ("b", None)),
    )


def test_a_description_with_a_dash_line_stays_whole(tmp_path):
    entry = list_entry(["a", "b"], "- a: One.\n- not a skill\n- b: Two.")
    write_chat(tmp_path, "p", "chat", [entry], 100)
    assert last_claude_list(tmp_path / ".claude", None).skills == (
        ("a", "One.\n- not a skill"),
        ("b", "Two."),
    )


def test_a_name_that_starts_another_name_is_not_mixed_up(tmp_path):
    entry = list_entry(["ab", "a"], "- ab: Long.\n- a: Short.")
    write_chat(tmp_path, "p", "chat", [entry], 100)
    assert last_claude_list(tmp_path / ".claude", None).skills == (("ab", "Long."), ("a", "Short."))


def test_the_command_in_brackets_after_a_name_is_not_its_description(tmp_path):
    # Claude Code adds the word you type when it is not the skill's name (seen on 2.1.330).
    entry = list_entry(["a", "b-local", "c"], "- a: One.\n- b-local (b): Two.\n- c")
    write_chat(tmp_path, "p", "chat", [entry], 100)
    got = last_claude_list(tmp_path / ".claude", None)
    assert got.skills == (("a", "One."), ("b-local", "Two."), ("c", None))
    assert got.shown == {"b-local": "b-local (b)"}


def test_a_skill_by_name_only_can_have_a_command_in_brackets(tmp_path):
    for content in ("- a: One.\n- b-local (b)\n- c: Two.", "- a: One.\n- c: Two.\n- b-local (b)"):
        names = ["a", "b-local", "c"] if content.endswith("Two.") else ["a", "c", "b-local"]
        write_chat(tmp_path, "p", "chat", [list_entry(names, content)], 100)
        got = last_claude_list(tmp_path / ".claude", None)
        assert dict(got.skills) == {"a": "One.", "b-local": None, "c": "Two."}
        assert got.shown == {"b-local": "b-local (b)"}


def test_a_dash_line_with_other_words_in_brackets_stays_in_its_description(tmp_path):
    text = "One.\n- b (not a command): no.\n- b (x) and more\n- c (x): not a skill"
    entry = list_entry(["a", "b"], f"- a: {text}\n- b: Two.")
    write_chat(tmp_path, "p", "chat", [entry], 100)
    got = last_claude_list(tmp_path / ".claude", None)
    assert got.skills == (("a", text), ("b", "Two."))
    assert got.shown == {}


def test_a_dash_line_like_a_command_is_not_the_entry_of_a_skill_listed_by_its_name(tmp_path):
    for line in ("- b (x)", "- b (x): no."):
        for own, text in (("- b: Two.", "Two."), ("- b", None)):
            content = f"- a: One.\n{line}\n{own}\n- c (d): Three."
            write_chat(tmp_path, "p", "chat", [list_entry(["a", "b", "c"], content)], 100)
            got = last_claude_list(tmp_path / ".claude", None)
            assert got.skills == (("a", f"One.\n{line}"), ("b", text), ("c", "Three."))
            assert got.shown == {"c": "c (d)"}


def test_an_added_skill_keeps_its_command_in_brackets(tmp_path):
    full = list_entry(["a", "b-local"], "- a: One.\n- b-local (b)")
    added = list_entry(["c-local"], "- c-local (c): Three.", isInitial=False)
    write_chat(tmp_path, "p", "chat", [full, added], 100)
    got = last_claude_list(tmp_path / ".claude", None)
    assert got.skills == (("a", "One."), ("b-local", None), ("c-local", "Three."))
    assert got.shown == {"b-local": "b-local (b)", "c-local": "c-local (c)"}
    # Sent again with no command, it is shown by its name.
    again = list_entry(["b-local"], "- b-local: Two.", isInitial=False)
    write_chat(tmp_path, "p", "chat", [full, added, again], 100)
    assert last_claude_list(tmp_path / ".claude", None).shown == {"c-local": "c-local (c)"}


def test_skips_subagent_logs_and_sidechains_and_reads_sdk_runs(tmp_path):
    plain = list_entry(["a"], "- a: Plain.")
    write_chat(tmp_path, "p", "chat", [plain], 100)
    sub = list_entry(["a"], "- a: Subagent.")
    write_chat(tmp_path, "p/chat/subagents", "agent", [sub], 200)
    side = list_entry(["a"], "- a: Side.", sidechain=True)
    write_chat(tmp_path, "p", "side", [side], 300)
    sdk = list_entry(["a"], "- a: Run.", entrypoint="sdk-cli")
    write_chat(tmp_path, "p", "run", [sdk], 400)
    got = last_claude_list(tmp_path / ".claude", None)
    assert (got.skills, got.kind) == ((("a", "Run."),), "sdk")
    assert last_claude_list(tmp_path / ".claude", None, mine=True).skills == (("a", "Plain."),)


def test_a_chat_with_a_human_turn_is_yours_and_typed_is_its_last_one(tmp_path):
    entries = [
        turn("human", at="2026-11-09T09:00:00Z"),
        list_entry(["a"], "- a: A."),
        turn("human", at="2026-11-09T11:00:00Z"),
        turn("peer", at="2026-11-09T12:00:00Z"),
    ]
    write_chat(tmp_path, "p", "chat", entries, 100)
    got = last_claude_list(tmp_path / ".claude", None)
    assert (got.kind, got.typed) == ("you", "2026-11-09T11:00:00Z")


@pytest.mark.parametrize(
    ("origins", "entrypoint", "kind"),
    [
        (["peer"], "claude-desktop", "agent"),
        (["host_synthetic", "task_notification"], "claude-desktop", "agent"),
        (["auto_continuation"], "claude-desktop", "agent"),
        (["scheduled", "peer"], "claude-desktop", "scheduled"),
        (["sdk"], "claude-desktop", "sdk"),
        ([], "sdk-cli", "sdk"),
        (["human"], "sdk-ts", "sdk"),
        (["peer", None], "claude-desktop", "agent"),
    ],
)
def test_the_kind_of_a_chat_nobody_typed_in(tmp_path, origins, entrypoint, kind):
    turns = [turn(origin, entrypoint=entrypoint) for origin in origins]
    listed = list_entry(["a"], "- a: A.", entrypoint=entrypoint)
    write_chat(tmp_path, "p", "chat", [listed, *turns], 100)
    assert last_claude_list(tmp_path / ".claude", None).kind == kind
    assert last_claude_list(tmp_path / ".claude", None, mine=True) is None


def test_a_log_with_no_marks_is_yours_and_ranked_by_its_list(tmp_path):
    listed = list_entry(["a"], "- a: A.", at="2026-11-09T10:00:00Z")
    write_chat(tmp_path, "p", "old", [listed], 100)
    got = last_claude_list(tmp_path / ".claude", None, mine=True)
    assert (got.kind, got.typed) == ("you", "")
    assert claude_log.chat_rank(got) == stamp("2026-11-09T10:00:00Z")


def test_an_sdk_run_with_no_marks_is_read_as_sdk_and_is_not_yours(tmp_path):
    write_chat(tmp_path, "p", "run", [list_entry(["a"], "- a: Run.", entrypoint="sdk-cli")], 100)
    assert last_claude_list(tmp_path / ".claude", None).kind == "sdk"
    assert last_claude_list(tmp_path / ".claude", None, mine=True) is None


def test_a_human_turn_counts_only_in_the_folder_it_was_typed_in(tmp_path):
    entries = [
        list_entry(["a"], "- a: In A.", folder="/work/a", at="2026-11-09T09:00:00Z"),
        turn("human", folder="/work/a", at="2026-11-09T09:30:00Z"),
        list_entry(["a"], "- a: In B.", folder="/work/b", at="2026-11-09T10:00:00Z"),
        turn("human", folder="/work/b", at="2026-11-09T10:30:00Z"),
    ]
    write_chat(tmp_path, "p", "moved", entries, 100)
    a = last_claude_list(tmp_path / ".claude", "/work/a", mine=True)
    assert (a.skills, a.typed) == ((("a", "In A."),), "2026-11-09T09:30:00Z")
    b = last_claude_list(tmp_path / ".claude", "/work/b", mine=True)
    assert b.typed == "2026-11-09T10:30:00Z"
    write_chat(tmp_path, "p", "moved", entries[:3], 100)  # no human turn in /work/b
    assert last_claude_list(tmp_path / ".claude", "/work/b", mine=True) is None
    assert last_claude_list(tmp_path / ".claude", "/work/b").kind == "you"


def test_a_half_written_human_turn_is_skipped_and_the_one_before_counts(tmp_path):
    whole = [list_entry(["a"], "- a: A."), turn("human", at="2026-11-09T11:00:00Z")]
    tail = json.dumps(turn("human", at="2026-11-09T12:00:00Z"))[:-5]  # no newline, cut
    assert '"turnOrigin"' in tail
    write_chat(tmp_path, "p", "live", whole, 100, raw_tail=tail)
    got = last_claude_list(tmp_path / ".claude", None, mine=True)
    assert (got.kind, got.typed) == ("you", "2026-11-09T11:00:00Z")


def test_a_tool_result_entry_is_no_turn(tmp_path):
    result = {
        "type": "user",
        "timestamp": "2026-11-09T11:00:00Z",
        "cwd": "/work/a",
        "message": {"role": "user", "content": [{"type": "tool_result", "content": "ok"}]},
    }
    entries = [turn("peer"), list_entry(["a"], "- a: A."), result]
    write_chat(tmp_path, "p", "chat", entries, 100)
    got = last_claude_list(tmp_path / ".claude", None)
    assert (got.kind, got.typed) == ("agent", "")


def test_an_unknown_entrypoint_is_read_without_a_surface(tmp_path):
    entry = list_entry(["a"], "- a: Hi.", entrypoint="claude-vscode")
    write_chat(tmp_path, "p", "chat", [entry], 100)
    got = last_claude_list(tmp_path / ".claude", None)
    assert got.surface is None
    assert got.skills == (("a", "Hi."),)


def test_the_terminal_surface_is_named(tmp_path):
    write_chat(tmp_path, "p", "chat", [list_entry(["a"], "- a: Hi.", entrypoint="cli")], 100)
    assert last_claude_list(tmp_path / ".claude", None).surface == "in the terminal"


def test_a_chat_with_no_list_yet_falls_back_to_the_next_older(tmp_path):
    write_chat(tmp_path, "p", "old", [list_entry(["a"], "- a: Old.")], 100)
    write_chat(tmp_path, "p", "new", [assistant()], 200)
    assert last_claude_list(tmp_path / ".claude", None).skills == (("a", "Old."),)


def stamp(at: str) -> float:
    return datetime.fromisoformat(at).timestamp()


def test_the_newest_list_wins_not_the_newest_file(tmp_path):
    # An old chat's file can change later with no new list (the app touched it).
    old = list_entry(["a"], "- a: Old.", at="2026-10-26T19:00:00Z")
    new = list_entry(["a"], "- a: New.", at="2026-11-11T23:00:00Z")
    write_chat(tmp_path, "p", "old", [old], stamp("2026-11-12T17:10:00Z"))
    write_chat(tmp_path, "p", "new", [new], stamp("2026-11-11T23:05:00Z"))
    got = last_claude_list(tmp_path / ".claude", None)
    assert (got.at, got.skills) == ("2026-11-11T23:00:00Z", (("a", "New."),))


def test_skills_added_to_an_old_chat_do_not_make_it_the_last_chat(tmp_path):
    # The app can add skills to a chat nobody is in: the chat with the newest full list wins.
    old = list_entry(["a"], "- a: Old.", at="2026-11-13T10:00:00Z")
    added = list_entry(["b"], "- b: New.", at="2026-11-23T12:00:00Z", isInitial=False)
    fresh = list_entry(["a", "b"], "- a\n- b", at="2026-11-23T09:00:00Z")
    write_chat(tmp_path, "p", "old", [old, added], stamp("2026-11-23T12:00:00Z"))
    write_chat(tmp_path, "p", "fresh", [fresh], stamp("2026-11-23T09:00:00Z"))
    got = last_claude_list(tmp_path / ".claude", None)
    assert got.skills == (("a", None), ("b", None))
    assert got.at == "2026-11-23T09:00:00Z"
    # Alone, the old chat is still read with what was added to it, at the time of that list.
    (tmp_path / ".claude/projects/p/fresh.jsonl").unlink()
    got = last_claude_list(tmp_path / ".claude", None)
    assert got.skills == (("a", "Old."), ("b", "New."))
    assert got.at == "2026-11-23T12:00:00Z"


def test_a_newer_unreadable_list_wins_over_an_older_good_one(tmp_path):
    good = list_entry(["a"], "- a: Old.", at="2026-11-10T09:00:00Z")
    odd = list_entry("a", "- a: New.", at="2026-11-11T09:00:00Z")
    write_chat(tmp_path, "p", "good", [good], stamp("2026-11-12T09:00:00Z"))
    write_chat(tmp_path, "p", "odd", [odd], stamp("2026-11-11T09:05:00Z"))
    assert isinstance(last_claude_list(tmp_path / ".claude", None), Unreadable)


def test_a_picked_folder_reads_only_its_own_chats(tmp_path):
    write_chat(tmp_path, "mine", "chat", [list_entry(["a"], "- a: Mine.", folder="/work/a")], 100)
    write_chat(tmp_path, "other", "chat", [list_entry(["a"], "- a: Other.", folder="/work/b")], 200)
    assert last_claude_list(tmp_path / ".claude", "/work/a").skills == (("a", "Mine."),)
    assert last_claude_list(tmp_path / ".claude", None).skills == (("a", "Other."),)
    assert last_claude_list(tmp_path / ".claude", "/work/none") is None


def test_a_chat_from_another_folder_is_not_read_line_by_line(tmp_path, monkeypatch):
    # A project whose last chat is far down must not read every newer log in full.
    names_it = {"type": "user", "cwd": "/work/b", "message": {"content": "see /work/a"}}
    other = [list_entry(["a"], "- a: Other.", folder="/work/b"), names_it, {"cwd": "/work/a"}]
    write_chat(tmp_path, "other", "chat", other, 200)
    write_chat(tmp_path, "other", "empty", [], 300)
    write_chat(tmp_path, "mine", "chat", [list_entry(["a"], "- a: Mine.", folder="/work/a")], 100)
    read = []
    whole = claude_log._read_chat
    monkeypatch.setattr(
        claude_log, "_read_chat", lambda p, f, *m: read.append(p.stem) or whole(p, f, *m)
    )
    assert last_claude_list(tmp_path / ".claude", "/work/a").skills == (("a", "Mine."),)
    assert read == ["chat"]  # only the picked folder's


def test_a_folder_with_other_letters_is_found_however_the_log_spells_it(tmp_path):
    folder = '/work/проект "один"'
    entry = list_entry(["a"], "- a: Mine.", folder=folder)
    for n, plain in enumerate((True, False)):
        path = write_chat(tmp_path, f"p{n}", "chat", [], 100)
        path.write_text(json.dumps(entry, ensure_ascii=plain) + "\n", encoding="utf-8")
        os.utime(path, (100, 100))
    for n in (0, 1):
        only = tmp_path / ".claude/projects" / f"p{1 - n}" / "chat.jsonl"
        kept = only.read_bytes()
        only.write_bytes(b"")
        assert last_claude_list(tmp_path / ".claude", folder).skills == (("a", "Mine."),)
        only.write_bytes(kept)


def test_a_chat_that_moved_to_another_folder_keeps_the_picked_folders_list(tmp_path):
    # The Claude app can change a chat's folder; the chat then sends a list from there too.
    here = list_entry(["a"], "- a: Here.", folder="/work/a", at="2026-11-21T11:00:00Z")
    there = list_entry(["a"], "- a: There.", folder="/work/b", at="2026-11-22T12:00:00Z")
    older = list_entry(["a"], "- a: Older.", folder="/work/a", at="2026-11-19T10:00:00Z")
    write_chat(tmp_path, "p", "moved", [here, assistant(), there], stamp("2026-11-22T12:00:00Z"))
    write_chat(tmp_path, "p", "older", [older], stamp("2026-11-19T10:00:00Z"))
    assert last_claude_list(tmp_path / ".claude", "/work/a").skills == (("a", "Here."),)
    assert last_claude_list(tmp_path / ".claude", "/work/b").skills == (("a", "There."),)
    assert last_claude_list(tmp_path / ".claude", None).skills == (("a", "There."),)


def test_no_chats_at_all_is_none(tmp_path):
    assert last_claude_list(tmp_path / ".claude", None) is None


def test_a_list_with_an_unknown_shape_is_unreadable_on_any_version(tmp_path):
    for version in ("2.0.5", "2.1.311", "9.9.9"):
        write_chat(tmp_path, "p", "old", [list_entry(["a"], "- a: Old.")], 100)
        odd = list_entry(["a"], "- a: New.", version=version)
        del odd["attachment"]["names"]
        write_chat(tmp_path, "p", "new", [odd], 200)
        assert last_claude_list(tmp_path / ".claude", None) == Unreadable("claude_code", version)


def test_a_good_list_after_an_odd_one_is_read(tmp_path):
    odd = list_entry(["a"], "- a: Odd.")
    del odd["attachment"]["content"]
    write_chat(tmp_path, "p", "chat", [odd, list_entry(["a"], "- a: Good.")], 100)
    assert last_claude_list(tmp_path / ".claude", None).skills == (("a", "Good."),)


def test_added_skills_alone_fall_back_to_the_next_older(tmp_path):
    write_chat(tmp_path, "p", "old", [list_entry(["a"], "- a: Old.")], 100)
    odd = list_entry(["a"], "- a: New.", isInitial=False)
    write_chat(tmp_path, "p", "new", [odd], 200)
    assert last_claude_list(tmp_path / ".claude", None).skills == (("a", "Old."),)


def test_skills_added_during_a_chat_are_marked_until_the_next_full_list(tmp_path):
    # Claude Code sends an added skill with its description whatever the limit, so the rule
    # must not count it (checked 2026-11-12, real log of Claude Code 2.1.309).
    first = list_entry(["a"], "- a")
    more = list_entry(["c"], "- c: Does C.", isInitial=False, at="2026-11-09T11:00:00Z")
    write_chat(tmp_path, "p", "chat", [first, more], 100)
    got = last_claude_list(tmp_path / ".claude", None)
    assert (got.skills, got.added) == ((("a", None), ("c", "Does C.")), frozenset({"c"}))
    again = list_entry(["a", "c"], "- a\n- c", at="2026-11-09T12:00:00Z")
    write_chat(tmp_path, "p", "chat", [first, more, again], 100)
    assert last_claude_list(tmp_path / ".claude", None).added == frozenset()


def test_a_list_cut_short_is_not_a_full_list(tmp_path):
    write_chat(tmp_path, "p", "old", [list_entry(["a"], "- a: Old.")], 100)
    short = list_entry(["a"], "- a: New.", skillCount=3)
    write_chat(tmp_path, "p", "new", [short], 200)
    assert last_claude_list(tmp_path / ".claude", None).skills == (("a", "Old."),)


def test_a_list_whose_names_are_not_all_text_is_unreadable(tmp_path):
    write_chat(tmp_path, "p", "old", [list_entry(["a"], "- a: Old.")], 100)
    odd = list_entry(["a", 7], "- a: New.\n- 7: Seven.")
    write_chat(tmp_path, "p", "new", [odd], 200)
    assert last_claude_list(tmp_path / ".claude", None) == Unreadable("claude_code", "2.1.311")


def test_a_half_written_last_line_is_skipped(tmp_path):
    entry = list_entry(["a"], "- a: Whole.")
    write_chat(
        tmp_path,
        "p",
        "chat",
        [entry],
        100,
        raw_tail='{"type": "attachment", "attachment": {"type": "skill_listing", "na',
    )
    assert last_claude_list(tmp_path / ".claude", None).skills == (("a", "Whole."),)


def test_only_list_lines_are_parsed(tmp_path):
    path = tmp_path / ".claude/projects/p/big.jsonl"
    path.parent.mkdir(parents=True)
    other = json.dumps({"type": "user", "message": {"content": "x" * 200}})
    big = json.dumps(
        {
            "type": "assistant",
            "version": "2.1.311",
            "message": {"model": "claude-opus-5-5", "content": [{"text": "y" * 20_000}]},
        }
    )
    lines = [other] * 50_000 + [big] * 2_000
    lines.insert(25_000, json.dumps(list_entry(["a"], "- a: Hi.")))
    path.write_text("\n".join(lines) + "\n")
    start = time.perf_counter()
    got = last_claude_list(tmp_path / ".claude", None)
    assert time.perf_counter() - start < quick(1)
    assert got.skills == (("a", "Hi."),)
    assert got.model == "claude-opus-5-5"


def test_a_chat_with_no_list_falls_back_whatever_its_version(tmp_path):
    for version in ("2.0.5", "9.9.9"):
        write_chat(tmp_path, "p", "old", [list_entry(["a"], "- a: Old.")], 100)
        bare = {"type": "user", "version": version, "cwd": "/work/a", "isSidechain": False}
        write_chat(tmp_path, "p", "new", [bare, assistant()], 200)
        assert last_claude_list(tmp_path / ".claude", None).skills == (("a", "Old."),)


def test_a_file_that_cannot_be_read_is_skipped(tmp_path):
    write_chat(tmp_path, "p", "ok", [list_entry(["a"], "- a: Fine.")], 100)
    (tmp_path / ".claude/projects/p/dir.jsonl").mkdir()  # opening it fails
    (tmp_path / ".claude/projects/p/gone.jsonl").symlink_to(tmp_path / "missing")  # stat fails
    assert last_claude_list(tmp_path / ".claude", None).skills == (("a", "Fine."),)


def test_a_list_with_no_entrypoint_is_read_without_a_surface(tmp_path):
    entry = list_entry(["a"], "- a: Hi.")
    del entry["entrypoint"]
    write_chat(tmp_path, "p", "chat", [entry], 100)
    got = last_claude_list(tmp_path / ".claude", None)
    assert got.surface is None
    assert got.skills == (("a", "Hi."),)


def test_a_list_with_no_version_has_an_empty_version(tmp_path):
    entry = list_entry(["a"], "- a: Hi.")
    del entry["version"]
    write_chat(tmp_path, "p", "chat", [entry], 100)
    assert last_claude_list(tmp_path / ".claude", None).version == ""


def added_entry(names, content, **kw):
    """A list of skills added in the middle of a chat."""
    return list_entry(names, content, isInitial=False, **kw)


def test_skills_added_in_the_middle_of_a_chat_join_the_list(tmp_path):
    full = list_entry(["a", "b"], "- a: Does A.\n- b", at="2026-11-09T10:00:00Z")
    added = added_entry(["p:c"], "- p:c: Does C.", at="2026-11-09T11:00:00Z")
    write_chat(tmp_path, "p", "chat", [full, assistant(), added], 100)
    got = last_claude_list(tmp_path / ".claude", None)
    assert got.skills == (("a", "Does A."), ("b", None), ("p:c", "Does C."))
    assert got.at == "2026-11-09T11:00:00Z"


def test_an_added_skill_already_in_the_list_takes_its_new_text(tmp_path):
    full = list_entry(["a", "b"], "- a\n- b: Does B.")
    write_chat(tmp_path, "p", "chat", [full, added_entry(["a"], "- a: Does A.")], 100)
    assert last_claude_list(tmp_path / ".claude", None).skills == (
        ("a", "Does A."),
        ("b", "Does B."),
    )


def test_a_full_list_after_added_skills_stands_alone(tmp_path):
    full = list_entry(["a"], "- a: Does A.")
    again = list_entry(["a", "c"], "- a: Does A.\n- c")
    write_chat(tmp_path, "p", "chat", [full, added_entry(["c"], "- c: Does C."), again], 100)
    assert last_claude_list(tmp_path / ".claude", None).skills == (("a", "Does A."), ("c", None))


def test_added_skills_with_no_full_list_before_them_are_no_list(tmp_path):
    write_chat(tmp_path, "p", "chat", [added_entry(["c"], "- c: Does C."), assistant()], 100)
    assert last_claude_list(tmp_path / ".claude", None) is None


def test_added_skills_from_another_version_keep_the_list_readable(tmp_path):
    full = list_entry(["a"], "- a: Does A.", version="2.2.0")
    added = added_entry(["c"], "- c: Does C.", version="2.2.0")
    write_chat(tmp_path, "p", "chat", [full, added], 100)
    assert last_claude_list(tmp_path / ".claude", None).skills == (
        ("a", "Does A."),
        ("c", "Does C."),
    )


def test_the_model_is_the_one_that_answered_the_list_not_a_later_one(tmp_path):
    entries = [
        assistant("claude-sonnet-4-6"),
        list_entry(["a"], "- a: Does A."),
        assistant("claude-fable-5-1"),
        assistant("claude-opus-5-5"),
    ]
    write_chat(tmp_path, "p", "chat", entries, 100)
    assert last_claude_list(tmp_path / ".claude", None).model == "claude-fable-5-1"


def test_a_list_with_no_answer_yet_takes_the_model_before_it(tmp_path):
    entries = [assistant("claude-sonnet-4-6"), list_entry(["a"], "- a: Does A.")]
    write_chat(tmp_path, "p", "chat", entries, 100)
    assert last_claude_list(tmp_path / ".claude", None).model == "claude-sonnet-4-6"


# A built-in skill's description from an earlier chat's list


def test_the_newest_list_with_a_description_wins(tmp_path):
    old = list_entry(["init"], "- init: Old.", at="2026-11-01T10:00:00Z")
    write_chat(tmp_path, "p", "old", [old], 50)
    first = list_entry(["init"], "- init: Older in this chat.", at="2026-11-02T10:00:00Z")
    last = list_entry(["init", "a"], "- init: New.\n- a: Does A.", at="2026-11-03T10:00:00Z")
    write_chat(tmp_path, "q", "new", [first, assistant(), last], 100)
    assert earlier_descriptions(tmp_path / ".claude", ["init"]) == {"init": "New."}


def test_a_list_that_shows_the_skill_by_name_only_is_passed_over(tmp_path):
    write_chat(tmp_path, "p", "old", [list_entry(["init"], "- init: Sets up.")], 50)
    # The newest lists, in another folder, show it by name only: the older one counts.
    named = list_entry(["init", "a"], "- init\n- a: Does A.", folder="/work/b")
    write_chat(tmp_path, "q", "new", [named, named], 100)
    assert earlier_descriptions(tmp_path / ".claude", ["init", "missing"]) == {"init": "Sets up."}


def test_a_skill_shown_with_its_command_is_read_by_its_name(tmp_path):
    entry = list_entry(["ship-local", "init"], "- ship-local (ship): Ships it.\n- init: Sets up.")
    write_chat(tmp_path, "p", "chat", [entry], 100)
    assert earlier_descriptions(tmp_path / ".claude", ["ship-local", "init"]) == {
        "ship-local": "Ships it.",
        "init": "Sets up.",
    }


def spy_reads(monkeypatch) -> list[str]:
    """The logs `earlier_descriptions` reads, by file name."""
    read = []
    real = claude_log._earlier_in

    def spy(path, wanted, found):
        read.append(path.stem)
        real(path, wanted, found)

    monkeypatch.setattr(claude_log, "_earlier_in", spy)
    return read


def test_reading_stops_once_every_skill_is_found(tmp_path, monkeypatch):
    write_chat(tmp_path, "p", "old", [list_entry(["init"], "- init: Old.")], 50)
    write_chat(tmp_path, "p", "mid", [list_entry(["code-review"], "- code-review: Reviews.")], 70)
    write_chat(tmp_path, "p", "new", [list_entry(["init"], "- init: New.")], 100)
    read = spy_reads(monkeypatch)
    assert earlier_descriptions(tmp_path / ".claude", ["init"]) == {"init": "New."}
    assert read == ["new"]
    read.clear()
    got = earlier_descriptions(tmp_path / ".claude", ["init", "code-review"])
    assert got == {"init": "New.", "code-review": "Reviews."} and read == ["new", "mid"]


def test_only_the_forty_newest_logs_are_read(tmp_path, monkeypatch):
    write_chat(tmp_path, "p", "oldest", [list_entry(["init"], "- init: Sets up.")], 10)
    for i in range(40):
        write_chat(tmp_path, "p", f"chat{i:02}", [list_entry(["a"], "- a: Does A.")], 100 + i)
    read = spy_reads(monkeypatch)
    assert earlier_descriptions(tmp_path / ".claude", ["init"]) == {}
    assert len(read) == 40 and "oldest" not in read


def test_a_log_or_a_line_kitden_cannot_read_is_passed_over(tmp_path):
    good = list_entry(["init"], "- init: Sets up.")
    bad_shape = list_entry(["init"], "- init: Wrong.", isInitial="yes")
    cut = list_entry(["init"], "- init: Cut.", skillCount=2)
    broken = '{"type": "attachment", "attachment": {"type": "skill_listing", "con'
    write_chat(tmp_path, "p", "chat", [good, bad_shape, cut], 50, raw_tail=broken)
    # Not text, an empty log, and a folder with a log's name.
    path = tmp_path / ".claude/projects/p/binary.jsonl"
    path.write_bytes(b'\xff\xfe"skill_listing"\xff\n')
    os.utime(path, (60, 60))
    empty = tmp_path / ".claude/projects/p/empty.jsonl"
    empty.write_text("")
    os.utime(empty, (70, 70))
    (tmp_path / ".claude/projects/p/folder.jsonl").mkdir()
    assert earlier_descriptions(tmp_path / ".claude", ["init"]) == {"init": "Sets up."}


def test_no_names_reads_nothing(tmp_path, monkeypatch):
    write_chat(tmp_path, "p", "chat", [list_entry(["init"], "- init: Sets up.")], 100)
    read = spy_reads(monkeypatch)
    assert earlier_descriptions(tmp_path / ".claude", []) == {} and read == []


def test_newer_agents_logs_are_not_read_line_by_line_when_looking_for_yours(tmp_path, monkeypatch):
    yours = [list_entry(["a"], "- a: Mine."), turn("human", at="2026-11-09T10:00:00Z")]
    write_chat(tmp_path, "p", "yours", yours, stamp("2026-11-09T10:00:00Z"))
    for n in range(20):
        at = f"2026-11-{10 + n}T10:00:00Z"
        agents = [list_entry(["a"], "- a: Agent.", at=at), turn("peer", at=at)]
        write_chat(tmp_path, "p", f"agent{n}", agents, stamp(at))
    read = []
    whole = claude_log._read_chat
    monkeypatch.setattr(
        claude_log, "_read_chat", lambda p, f, *m: read.append(p.stem) or whole(p, f, *m)
    )
    assert last_claude_list(tmp_path / ".claude", None, mine=True).skills == (("a", "Mine."),)
    assert read == ["yours"]


def test_the_quick_look_never_skips_an_unmarked_log(tmp_path):
    # The unmarked log's file is older, but its list is newer than the marked log's last turn.
    unmarked = [list_entry(["a"], "- a: Unmarked.", at="2026-11-09T12:00:00Z")]
    write_chat(tmp_path, "p", "unmarked", unmarked, stamp("2026-11-09T12:30:00Z"))
    marked = [
        list_entry(["a"], "- a: Marked.", at="2026-11-09T09:00:00Z"),
        turn("human", at="2026-11-09T11:00:00Z"),
        assistant(),
    ]
    write_chat(tmp_path, "p", "marked", marked, stamp("2026-11-09T13:00:00Z"))
    assert last_claude_list(tmp_path / ".claude", None, mine=True).skills == (("a", "Unmarked."),)


def test_the_quick_look_reads_a_log_whose_last_human_line_is_cut(tmp_path):
    whole = [list_entry(["a"], "- a: Live."), turn("human", at="2026-11-09T11:00:00Z")]
    cut = '{"type": "user", "turnOrigin": "human", "message": {"content": "Do'
    path = write_chat(tmp_path, "p", "live", whole, stamp("2026-11-09T12:00:00Z"), raw_tail=cut)
    assert claude_log._latest_mine(path, None) == math.inf
    got = last_claude_list(tmp_path / ".claude", None, mine=True)
    assert (got.skills, got.typed) == ((("a", "Live."),), "2026-11-09T11:00:00Z")


def test_the_quick_look_finds_a_folder_however_the_log_spells_it(tmp_path):
    folder = '/work/проект "один"'
    entries = [list_entry(["a"], "- a: Mine.", folder=folder), turn("human", folder=folder)]
    for n, plain in enumerate((True, False)):
        path = write_chat(tmp_path, f"p{n}", "chat", [], 100)
        path.write_text("".join(json.dumps(e, ensure_ascii=plain) + "\n" for e in entries))
        os.utime(path, (stamp("2026-11-09T10:00:00Z"),) * 2)
        assert claude_log._latest_mine(path, folder) == stamp("2026-11-09T10:00:00Z")
        assert claude_log._latest_mine(path, "/work/other") is None
    assert last_claude_list(tmp_path / ".claude", folder, mine=True).skills == (("a", "Mine."),)


def test_a_terminal_chat_with_human_turns_is_yours(tmp_path):
    # Seen 2026-11-30 (Claude Code 2.1.311): a terminal chat marks its typed turns `human`.
    entries = [
        turn("human", at="2026-11-09T09:00:00Z", entrypoint="cli"),
        list_entry(["a"], "- a: A.", entrypoint="cli"),
        turn("human", at="2026-11-09T11:00:00Z", entrypoint="cli"),
    ]
    write_chat(tmp_path, "p", "term", entries, stamp("2026-11-09T11:00:00Z"))
    got = last_claude_list(tmp_path / ".claude", None, mine=True)
    assert (got.kind, got.typed, got.surface) == ("you", "2026-11-09T11:00:00Z", "in the terminal")


def spy_looks(monkeypatch) -> list[str]:
    """The logs the quick look searches, by name."""
    looked = []
    search = claude_log._search_mine
    monkeypatch.setattr(
        claude_log, "_search_mine", lambda p, f: looked.append(p.stem) or search(p, f)
    )
    return looked


def test_an_unchanged_log_is_not_searched_again(tmp_path, monkeypatch):
    yours = [list_entry(["a"], "- a: Mine."), turn("human", at="2026-11-09T10:00:00Z")]
    write_chat(tmp_path, "p", "yours", yours, stamp("2026-11-09T10:00:00Z"))
    for n in range(20):
        at = f"2026-11-{10 + n}T10:00:00Z"
        agents = [list_entry(["a"], "- a: Agent.", at=at), turn("peer", at=at)]
        write_chat(tmp_path, "p", f"agent{n}", agents, stamp(at))
    looked = spy_looks(monkeypatch)
    first = last_claude_list(tmp_path / ".claude", None, mine=True)
    assert len(looked) == 21
    looked.clear()
    assert last_claude_list(tmp_path / ".claude", None, mine=True) == first
    assert looked == []
    # A log that grew is searched again: here the user typed in an agent's chat.
    path = tmp_path / ".claude/projects/p/agent19.jsonl"
    typed = turn("human", at="2026-11-30T10:00:00Z")
    with path.open("a") as log:
        log.write(json.dumps(typed) + "\n")
    os.utime(path, (stamp("2026-11-30T10:00:00Z"),) * 2)
    got = last_claude_list(tmp_path / ".claude", None, mine=True)
    assert looked == ["agent19"]
    assert (got.skills, got.typed) == ((("a", "Agent."),), "2026-11-30T10:00:00Z")


def test_the_quick_look_of_one_log_is_kept_apart_for_each_folder(tmp_path, monkeypatch):
    entries = [
        list_entry(["a"], "- a: In A.", folder="/work/a"),
        turn("human", folder="/work/a", at="2026-11-09T10:00:00Z"),
    ]
    path = write_chat(tmp_path, "p", "chat", entries, stamp("2026-11-09T10:00:00Z"))
    assert claude_log._latest_mine(path, "/work/a") == stamp("2026-11-09T10:00:00Z")
    assert claude_log._latest_mine(path, "/work/b") is None
    assert claude_log._latest_mine(path, None) == stamp("2026-11-09T10:00:00Z")


def test_logs_no_longer_listed_leave_the_memo(tmp_path):
    entries = [list_entry(["a"], "- a: A."), turn("human", at="2026-11-09T10:00:00Z")]
    path = write_chat(tmp_path, "p", "gone", entries, stamp("2026-11-09T10:00:00Z"))
    last_claude_list(tmp_path / ".claude", None, mine=True)
    assert any(key[0] == path for key in claude_log._looked)
    path.unlink()
    assert last_claude_list(tmp_path / ".claude", None, mine=True) is None
    assert not any(key[0] == path for key in claude_log._looked)


def test_a_chat_is_named_by_its_file(tmp_path):
    name = "3f6c2a10-5b7e-4c1d-9f00-aa11bb22cc33"
    write_chat(tmp_path, "p", name, [list_entry(["a"], "- a: A.")], 100)
    assert last_claude_list(tmp_path / ".claude", None).chat == name
    odd = list_entry(["a"], "- a: A.", isInitial="no")
    write_chat(tmp_path, "p", "odd", [odd], 200)
    got = last_claude_list(tmp_path / ".claude", None)
    assert (type(got), got.chat) == (Unreadable, "odd")


def test_last_entry_is_the_newest_time_at_the_end_of_the_log(tmp_path):
    entries = [list_entry(["a"], "- a: A.", at="2026-11-09T10:00:00Z")]
    entries.append(turn("peer", at="2026-11-09T12:00:00Z"))
    path = write_chat(tmp_path, "p", "chat", entries, 100)
    assert last_entry(path) == stamp("2026-11-09T12:00:00Z")
    # Lines with no time after it, more than one part of the file long.
    result = {"type": "user", "message": {"content": [{"type": "tool_result", "x": "y" * 1000}]}}
    tail = "".join(json.dumps(result) + "\n" for _ in range(200))
    path = write_chat(tmp_path, "p", "long", entries, 100, raw_tail=tail)
    assert path.stat().st_size > 200_000
    assert last_entry(path) == stamp("2026-11-09T12:00:00Z")
    # A last line still being written.
    cut = '{"type":"user","timestamp":"2026-11-09T13:0'
    path = write_chat(tmp_path, "p", "cut", entries, 100, raw_tail=cut)
    assert last_entry(path) == stamp("2026-11-09T12:00:00Z")
    empty = write_chat(tmp_path, "p", "empty", [], 100)
    assert last_entry(empty) == 0.0


@pytest.mark.parametrize("chat", ["../p/x", "*", "x[1]", "..", "", "a" * 129, "a..b", "/x"])
def test_a_chat_is_found_by_its_id_and_never_by_a_path(tmp_path, monkeypatch, chat):
    write_chat(tmp_path, "p", "x", [list_entry(["a"], "- a: A.")], 100)
    globbed = []
    real = Path.glob
    monkeypatch.setattr(Path, "glob", lambda self, *a, **kw: globbed.append(a) or real(self, *a))
    assert not chat_id_ok(chat)
    assert find_claude_chat(tmp_path / ".claude", chat) is None
    assert globbed == []


def test_a_chat_id_finds_its_file_the_one_changed_last(tmp_path):
    name = "3f6c2a10-5b7e-4c1d-9f00-aa11bb22cc33"
    write_chat(tmp_path, "p", name, [list_entry(["a"], "- a: A.")], 100)
    assert chat_id_ok(name)
    assert find_claude_chat(tmp_path / ".claude", name) == (
        tmp_path / ".claude/projects/p" / f"{name}.jsonl"
    )
    newer = write_chat(tmp_path, "q", name, [list_entry(["a"], "- a: A.")], 200)
    assert find_claude_chat(tmp_path / ".claude", name) == newer
    assert find_claude_chat(tmp_path / ".claude", "nothing-here") is None
