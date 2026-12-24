"""Codex's last skill list and window, read from logs written into a sandbox codex home."""

import json
import os
import time
from datetime import datetime
from pathlib import Path

import pytest

from kitden.context.claude_log import SentList, Unreadable
from kitden.context.codex_log import (
    CodexSent,
    codex_window,
    codex_windows,
    find_codex_log,
    last_codex_list,
)
from tests.conftest import quick

LIST = (
    "<skills_instructions>\n"
    "- a: Does A. (file: /s/a/SKILL.md)\n"
    "- b: (file: /s/b/SKILL.md)\n"
    "</skills_instructions>"
)


def meta(folder="/work/a", version="0.163.0-alpha.11", source="user", run="vscode"):
    payload = {
        "timestamp": "2026-11-08T08:00:00Z",
        "cwd": folder,
        "thread_source": source,
        "cli_version": version,
        "source": run,
    }
    return {"type": "session_meta", "payload": payload}


def turn(model="gpt-6-astra"):
    return {"type": "turn_context", "payload": {"model": model}}


def skills(text=LIST, at="2026-11-09T10:00:00Z", role="developer"):
    content = [{"type": "input_text", "text": text}]
    payload = {"type": "message", "role": role, "content": content}
    return {"timestamp": at, "type": "response_item", "payload": payload}


def write_log(home: Path, name, entries, mtime, raw_tail="", day="2026/11/08"):
    path = home / "sessions" / day / f"rollout-{name}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(e) + "\n" for e in entries) + raw_tail)
    os.utime(path, (mtime, mtime))
    return path


def test_reads_each_line_with_its_path(tmp_path):
    write_log(tmp_path, "a", [meta(), turn(), skills()], 100)
    got = last_codex_list(tmp_path, None)
    assert got == CodexSent(
        list=SentList(
            client="codex",
            at="2026-11-09T10:00:00Z",
            version="0.163.0-alpha.11",
            surface=None,
            model="gpt-6-astra",
            folder="/work/a",
            skills=(("a", "Does A."), ("b", "")),
        ),
        paths=("/s/a/SKILL.md", "/s/b/SKILL.md"),
        shown=("/s/a/SKILL.md", "/s/b/SKILL.md"),
        roots=(),
    )


def started(window):
    payload = {"type": "task_started", "model_context_window": window}
    return {"type": "event_msg", "payload": payload}


def test_reads_the_window_each_turn_start_records(tmp_path):
    # checked 2026-12-03 (codex-rs protocol.rs TurnStartedEvent, rollout/src/policy.rs): a
    # turn's start is kept in the log as `task_started` with the model's usable window.
    write_log(tmp_path, "a", [meta(), started(258_400), turn(), skills(), started(258_400)], 100)
    got = last_codex_list(tmp_path, None)
    assert got is not None and not isinstance(got, Unreadable)
    assert got.window == 258_400


def test_a_chat_whose_turns_had_two_windows_has_none(tmp_path):
    write_log(tmp_path, "a", [meta(), started(258_400), turn(), skills(), started(950_000)], 100)
    got = last_codex_list(tmp_path, None)
    assert got is not None and not isinstance(got, Unreadable)
    assert got.window is None


def test_two_lines_of_one_name_keep_each_its_own_path(tmp_path):
    text = (
        "<skills_instructions>\n"
        "- a: Does A. (file: /s/a/SKILL.md)\n"
        "- a: Does A too. (file: /t/a/SKILL.md)\n"
        "</skills_instructions>"
    )
    write_log(tmp_path, "a", [meta(), skills(text)], 100)
    got = last_codex_list(tmp_path, None)
    assert got.list.skills == (("a", "Does A."), ("a", "Does A too."))
    assert got.paths == ("/s/a/SKILL.md", "/t/a/SKILL.md")


def test_a_description_with_a_colon_keeps_it(tmp_path):
    text = "<skills_instructions>\n- a: Use: when X. (file: /p)\n</skills_instructions>"
    write_log(tmp_path, "a", [meta(), skills(text)], 100)
    assert last_codex_list(tmp_path, None).list.skills == (("a", "Use: when X."),)


def test_a_plugin_skill_keeps_its_prefix(tmp_path):
    text = (
        "<skills_instructions>\n"
        "- plugin:skill: Does B. (file: /p/b/SKILL.md)\n"
        "- plugin:other: (file: /p/o/SKILL.md)\n"
        "</skills_instructions>"
    )
    write_log(tmp_path, "a", [meta(), skills(text)], 100)
    got = last_codex_list(tmp_path, None)
    assert got.list.skills == (("plugin:skill", "Does B."), ("plugin:other", ""))
    assert got.paths == ("/p/b/SKILL.md", "/p/o/SKILL.md")


def test_a_name_may_have_spaces(tmp_path):
    text = (
        "<skills_instructions>\n"
        "- Word Word Word: Does C: with a colon. (file: /s/c/SKILL.md)\n"
        "- Name With Spaces: (file: /s/n/SKILL.md)\n"
        "- `alias` = `/Users/x/.codex/skills`\n"
        "</skills_instructions>"
    )
    write_log(tmp_path, "a", [meta(), skills(text)], 100)
    got = last_codex_list(tmp_path, None)
    assert got.list.skills == (
        ("Word Word Word", "Does C: with a colon."),
        ("Name With Spaces", ""),
    )
    assert got.paths == ("/s/c/SKILL.md", "/s/n/SKILL.md")


def test_roots_lines_are_ignored(tmp_path):
    text = (
        "<skills_instructions>\n"
        "### Skill roots\n"
        "- `alias` = `/Users/x/.codex/skills`\n"
        "- `plug` = `/Users/x/.codex/plugins/cache`\n"
        "### Available skills\n"
        "- a: Does A. (file: /s/a/SKILL.md)\n"
        "</skills_instructions>"
    )
    write_log(tmp_path, "a", [meta(), skills(text)], 100)
    assert last_codex_list(tmp_path, None).list.skills == (("a", "Does A."),)


def test_a_path_under_a_root_alias_becomes_absolute(tmp_path):
    text = (
        "<skills_instructions>\n"
        "### Skill roots\n"
        "- `r2` = `/Users/x/.codex/skills`\n"
        "### Available skills\n"
        "- a: Does A. (file: r2/a/SKILL.md)\n"
        "- b: (file: /s/b/SKILL.md)\n"
        "- c: Does C. (file: r9/c/SKILL.md)\n"
        "</skills_instructions>"
    )
    write_log(tmp_path, "a", [meta(), skills(text)], 100)
    got = last_codex_list(tmp_path, None)
    assert got.paths == (
        "/Users/x/.codex/skills/a/SKILL.md",  # the alias is resolved
        "/s/b/SKILL.md",  # an absolute path stays
        "r9/c/SKILL.md",  # an unknown alias is left as it is
    )
    assert got.shown[0] == "r2/a/SKILL.md"  # as the line shows it, for Codex's own count
    assert got.roots == ("- `r2` = `/Users/x/.codex/skills`",)


def test_a_mixed_block_parses_every_skill_line(tmp_path):
    skill_lines = [
        "- a: Does A. (file: /s/a/SKILL.md)",
        "- b: (file: /s/b/SKILL.md)",
        "- superpowers:brainstorming: Use when: creating things. (file: /p/br/SKILL.md)",
        "- superpowers:debug: (file: /p/d/SKILL.md)",
    ]
    roots = ["- `alias` = `/Users/x/.codex/skills`", "- `p` = `/Users/x/plugins`"]
    lines = [roots[0], skill_lines[0], skill_lines[1], roots[1], *skill_lines[2:], "Use them well."]
    text = "<skills_instructions>\n" + "\n".join(lines) + "\n</skills_instructions>"
    write_log(tmp_path, "a", [meta(), skills(text)], 100)
    got = last_codex_list(tmp_path, None)
    assert len(got.list.skills) == len(skill_lines)
    assert [name for name, _ in got.list.skills] == [
        "a",
        "b",
        "superpowers:brainstorming",
        "superpowers:debug",
    ]
    assert got.list.skills[2] == ("superpowers:brainstorming", "Use when: creating things.")


def test_skips_threads_not_started_by_a_person_and_zst_files(tmp_path):
    write_log(tmp_path, "person", [meta(), skills(LIST.replace("Does A.", "Mine."))], 100)
    write_log(tmp_path, "sub", [meta(source="subagent"), skills()], 200)
    zst = tmp_path / "sessions/2026/11/08/rollout-old.jsonl.zst"
    zst.write_bytes(b"\x28\xb5\x2f\xfd not json")
    os.utime(zst, (300, 300))
    assert last_codex_list(tmp_path, None).list.skills[0] == ("a", "Mine.")


def test_a_chat_handed_over_from_chatgpt_counts(tmp_path):
    write_log(tmp_path, "old", [meta(), skills(at="2026-11-01T09:00:00Z")], 100)
    handoff = [meta(source="chatgpt_handoff"), skills(LIST.replace("Does A.", "New."))]
    write_log(tmp_path, "handoff", handoff, 200)
    assert last_codex_list(tmp_path, None).list.skills[0] == ("a", "New.")


def test_a_codex_exec_run_is_read_as_a_script(tmp_path):
    write_log(tmp_path, "chat", [meta(), skills(at="2026-11-01T09:00:00Z")], 100)
    write_log(tmp_path, "exec", [meta(run="exec"), skills(LIST.replace("Does A.", "Run."))], 200)
    got = last_codex_list(tmp_path, None)
    assert (got.list.skills[0], got.kind) == (("a", "Run."), "script")
    mine = last_codex_list(tmp_path, None, mine=True)
    assert (mine.list.skills[0], mine.kind) == (("a", "Does A."), "you")


def test_an_unreadable_exec_list_is_a_script(tmp_path):
    odd = "<skills_instructions>\n- a | Does A. | /s/a/SKILL.md\n</skills_instructions>"
    write_log(tmp_path, "exec", [meta(run="exec"), skills(odd)], 200)
    got = last_codex_list(tmp_path, None)
    assert (isinstance(got, Unreadable), got.kind) == (True, "script")
    assert last_codex_list(tmp_path, None, mine=True) is None


def test_the_date_is_the_list_entry_not_the_file(tmp_path):
    write_log(tmp_path, "a", [meta(), skills(at="2026-11-01T09:00:00Z")], time.time())
    assert last_codex_list(tmp_path, None).list.at == "2026-11-01T09:00:00Z"


def stamp(at: str) -> float:
    return datetime.fromisoformat(at).timestamp()


def test_the_newest_list_wins_not_the_newest_file(tmp_path):
    # Codex rewrites an old chat's file when the app opens it, with no new list.
    old = skills(LIST.replace("Does A.", "Old."), at="2026-10-26T19:00:00Z")
    write_log(tmp_path, "old", [meta(), old], stamp("2026-11-12T17:10:00Z"))
    write_log(
        tmp_path, "new", [meta(), skills(at="2026-11-11T23:00:00Z")], stamp("2026-11-11T23:05:00Z")
    )
    got = last_codex_list(tmp_path, None).list
    assert (got.at, got.skills[0]) == ("2026-11-11T23:00:00Z", ("a", "Does A."))


def test_a_newer_unreadable_list_wins_over_an_older_good_one(tmp_path):
    odd = skills(
        "<skills_instructions>\n- a | Does A.\n</skills_instructions>", at="2026-11-11T09:00:00Z"
    )
    write_log(
        tmp_path, "good", [meta(), skills(at="2026-11-10T09:00:00Z")], stamp("2026-11-12T09:00:00Z")
    )
    write_log(tmp_path, "odd", [meta(), odd], stamp("2026-11-11T09:05:00Z"))
    assert isinstance(last_codex_list(tmp_path, None), Unreadable)


def test_the_last_list_in_a_thread_wins(tmp_path):
    old = LIST.replace("Does A.", "Old.")
    entries = [meta(), turn("m1"), skills(old), turn("m2"), skills()]
    write_log(tmp_path, "a", entries, 100)
    got = last_codex_list(tmp_path, None).list
    assert got.skills[0] == ("a", "Does A.")
    assert got.model == "m2"


def test_only_a_developer_message_counts(tmp_path):
    write_log(tmp_path, "a", [meta(), skills(role="user")], 100)
    assert last_codex_list(tmp_path, None) is None


def test_a_picked_folder_reads_only_its_own_logs(tmp_path):
    write_log(tmp_path, "mine", [meta("/work/a"), skills(LIST.replace("Does A.", "Mine."))], 100)
    write_log(tmp_path, "other", [meta("/work/b"), skills(LIST.replace("Does A.", "Other."))], 200)
    assert last_codex_list(tmp_path, "/work/a").list.skills[0] == ("a", "Mine.")
    assert last_codex_list(tmp_path, None).list.skills[0] == ("a", "Other.")
    assert last_codex_list(tmp_path, "/work/none") is None


def test_no_logs_at_all_is_none(tmp_path):
    assert last_codex_list(tmp_path, None) is None


def test_a_log_with_no_list_yet_falls_back_to_the_next_older(tmp_path):
    write_log(tmp_path, "old", [meta(), skills(LIST.replace("Does A.", "Old."))], 100)
    write_log(tmp_path, "new", [meta(), turn()], 200)
    assert last_codex_list(tmp_path, None).list.skills[0] == ("a", "Old.")


def test_a_half_written_last_line_is_skipped(tmp_path):
    tail = '{"type": "response_item", "payload": {"content": [{"text": "<skills_instructions>\\n- a'
    write_log(tmp_path, "a", [meta(), skills()], 100, raw_tail=tail)
    assert last_codex_list(tmp_path, None).list.skills[0] == ("a", "Does A.")


def test_a_list_with_unknown_lines_is_unreadable_on_any_version(tmp_path):
    for version in ("0.150.0", "0.163.0-alpha.11", "9.9.9"):
        write_log(tmp_path, "old", [meta(), skills()], 100)
        odd = "<skills_instructions>\n- a | Does A. | /s/a/SKILL.md\n</skills_instructions>"
        write_log(tmp_path, "new", [meta(version=version), skills(odd)], 200)
        assert last_codex_list(tmp_path, None) == Unreadable("codex", version)


def test_a_list_block_with_no_skill_lines_is_no_list(tmp_path):
    write_log(tmp_path, "old", [meta(), skills()], 100)
    empty = "<skills_instructions>\nUse a skill when it fits.\n</skills_instructions>"
    write_log(tmp_path, "new", [meta(), skills(empty)], 200)
    assert last_codex_list(tmp_path, None).list.skills[0] == ("a", "Does A.")


def test_a_good_list_after_an_odd_one_is_read(tmp_path):
    odd = "<skills_instructions>\n- a | Does A.\n</skills_instructions>"
    write_log(tmp_path, "a", [meta(), skills(odd), skills()], 100)
    assert last_codex_list(tmp_path, None).list.skills[0] == ("a", "Does A.")


def test_a_log_with_no_list_falls_back_whatever_its_version(tmp_path):
    for version in ("0.150.0", "9.9.9"):
        write_log(tmp_path, "old", [meta(), skills()], 100)
        write_log(tmp_path, "new", [meta(version=version), turn()], 200)
        assert last_codex_list(tmp_path, None).list.skills[0] == ("a", "Does A.")


def test_another_version_with_a_readable_list_is_read(tmp_path):
    write_log(tmp_path, "new", [meta(version="0.164.0"), skills()], 100)
    assert last_codex_list(tmp_path, None).list.version == "0.164.0"


def test_a_newer_log_that_is_not_a_person_log_or_folder_is_skipped(tmp_path):
    write_log(tmp_path, "old", [meta(), skills()], 100)
    write_log(tmp_path, "sub", [meta(version="0.164.0", source="subagent")], 200)
    write_log(tmp_path, "elsewhere", [meta("/work/b", version="0.164.0")], 300)
    assert last_codex_list(tmp_path, "/work/a").list.skills[0] == ("a", "Does A.")


def test_a_file_that_cannot_be_read_is_skipped(tmp_path):
    write_log(tmp_path, "ok", [meta(), skills()], 100)
    (tmp_path / "sessions/2026/11/08/rollout-dir.jsonl").mkdir()  # opening it fails
    (tmp_path / "sessions/2026/11/08/rollout-gone.jsonl").symlink_to(tmp_path / "missing")
    assert last_codex_list(tmp_path, None).list.skills[0] == ("a", "Does A.")


def test_only_the_lines_that_can_matter_are_parsed(tmp_path):
    path = tmp_path / "sessions/2026/11/08/rollout-big.jsonl"
    path.parent.mkdir(parents=True)
    other = json.dumps({"type": "response_item", "payload": {"text": "x" * 200}})
    big = json.dumps({"type": "response_item", "payload": {"text": "y" * 20_000}})
    lines = [json.dumps(meta()), json.dumps(turn())] + [other] * 50_000 + [big] * 2_000
    lines.insert(25_000, json.dumps(skills()))
    path.write_text("\n".join(lines) + "\n")
    start = time.perf_counter()
    got = last_codex_list(tmp_path, None)
    assert time.perf_counter() - start < quick(1)
    assert got.list.skills == (("a", "Does A."), ("b", ""))
    assert got.list.model == "gpt-6-astra"


def cache(home: Path, models):
    (home / "models_cache.json").write_text(json.dumps({"models": models}))


def test_window_comes_from_the_model_cache(tmp_path):
    cache(
        tmp_path, [{"slug": "gpt-6-astra", "display_name": "GPT-6-Astra", "context_window": 272000}]
    )
    assert codex_window(tmp_path, "gpt-6-astra") == 272000
    assert codex_window(tmp_path, "other") is None
    assert codex_window(tmp_path, None) is None


def test_no_or_broken_model_cache_is_no_window(tmp_path):
    assert codex_window(tmp_path, "gpt-6-astra") is None
    assert codex_windows(tmp_path) == []
    (tmp_path / "models_cache.json").write_text("{not json")
    assert codex_window(tmp_path, "gpt-6-astra") is None
    assert codex_windows(tmp_path) == []
    cache(tmp_path, [{"slug": "m"}, "odd", {"slug": "n", "context_window": "big"}])
    assert codex_window(tmp_path, "m") is None
    assert codex_window(tmp_path, "n") is None
    assert codex_windows(tmp_path) == []


def test_windows_group_display_names_by_size(tmp_path):
    cache(
        tmp_path,
        [
            {"slug": "a", "display_name": "GPT-6-Astra", "context_window": 272000},
            {"slug": "b", "display_name": "GPT-6-Mini", "context_window": 128000},
            {"slug": "c", "display_name": "GPT-6", "context_window": 272000},
            {"slug": "d", "context_window": 272000},
        ],
    )
    assert codex_windows(tmp_path) == [(128000, ["GPT-6-Mini"]), (272000, ["GPT-6-Astra", "GPT-6"])]


def test_a_model_cache_with_no_model_list_is_no_window(tmp_path):
    (tmp_path / "models_cache.json").write_text('{"models": null}')
    assert codex_window(tmp_path, "m") is None
    (tmp_path / "models_cache.json").write_text("[]")
    assert codex_windows(tmp_path) == []


ASTRA = {"slug": "gpt-6-astra", "display_name": "GPT-6-Astra", "context_window": 272000}


def test_the_window_set_in_config_is_used_up_to_the_models_most(tmp_path):
    # Codex's own rule: model_context_window replaces the window, but not above
    # max_context_window (codex-rs models-manager, checked 2026-11-12).
    cache(tmp_path, [ASTRA | {"max_context_window": 872000}, {"slug": "m", "context_window": 8}])
    (tmp_path / "config.toml").write_text("model_context_window = 1000000\n")
    assert codex_window(tmp_path, "gpt-6-astra") == 872000
    assert codex_window(tmp_path, "m") == 1000000  # no most: the setting as it is
    assert codex_windows(tmp_path) == [(872000, ["GPT-6-Astra"]), (1000000, [])]
    (tmp_path / "config.toml").write_text("model_context_window = 128000\n")
    assert codex_window(tmp_path, "gpt-6-astra") == 128000


def test_a_window_setting_that_is_not_a_whole_number_is_ignored(tmp_path):
    cache(tmp_path, [ASTRA | {"max_context_window": 872000}])
    for text in ('model_context_window = "big"\n', "model_context_window = 0\n", "not toml ["):
        (tmp_path / "config.toml").write_text(text)
        assert codex_window(tmp_path, "gpt-6-astra") == 272000


def test_the_path_a_list_would_give_a_skill_it_does_not_hold(tmp_path):
    home = tmp_path.resolve()
    roots = (f"- `r0` = `{home}/skills`", f"- `r1` = `{home}/skills/.system`")
    sent = CodexSent(None, (), (), roots)  # type: ignore[arg-type]
    assert sent.path_of(f"{home}/skills/new/SKILL.md") == "r0/new/SKILL.md"
    assert sent.path_of(f"{home}/skills/pack/deep/SKILL.md") == "r0/pack/deep/SKILL.md"
    assert sent.path_of(f"{home}/skills/.system/new/SKILL.md") == "r1/new/SKILL.md"
    # Codex would add a root for it, so Kitden cannot tell.
    assert sent.path_of(f"{home}/skills-two/new/SKILL.md") is None
    # A list with no roots writes the whole path.
    plain = CodexSent(None, (), (), ())  # type: ignore[arg-type]
    assert plain.path_of("/a/new/SKILL.md") == "/a/new/SKILL.md"


def test_a_root_is_found_through_a_link(tmp_path):
    real = tmp_path.resolve() / "real"
    real.mkdir()
    (tmp_path / "linked").symlink_to(real)
    sent = CodexSent(None, (), (), (f"- `r0` = `{tmp_path.resolve()}/linked`",))  # type: ignore[arg-type]
    assert sent.path_of(f"{real}/new/SKILL.md") == "r0/new/SKILL.md"


def test_a_codex_log_is_named_by_its_file(tmp_path):
    write_log(tmp_path, "a", [meta(), turn(), skills()], 100)
    assert last_codex_list(tmp_path, None).chat == "rollout-a"
    write_log(tmp_path, "odd", [meta(), skills("<skills_instructions>\n- odd\n")], 200)
    got = last_codex_list(tmp_path, None)
    assert (type(got), got.chat) == (Unreadable, "rollout-odd")


def test_find_codex_log(tmp_path):
    old = write_log(tmp_path, "a", [meta(), skills()], 100)
    assert find_codex_log(tmp_path, "rollout-a") == old
    newer = write_log(tmp_path, "a", [meta(), skills()], 200, day="2026/11/09")
    assert find_codex_log(tmp_path, "rollout-a") == newer
    assert find_codex_log(tmp_path, "rollout-b") is None
    assert find_codex_log(tmp_path, "../rollout-a") is None
    assert find_codex_log(tmp_path, "rollout-*") is None


# checked 2026-12-07 (codex-rs/ext/skills/src/render.rs render_with_description,
# host_aliases.rs compact_root; openai/codex#65791, feature compress_skill_paths): a host skill
# whose file is `<root>/<name>/SKILL.md` is listed as `- name [root]: description`, or
# `- name [root]` with no description; a plugin skill's folder is the part after `plugin:`.
COMPRESSED = (
    "<skills_instructions>\n"
    "### Skill roots\n"
    "- `r0` = `/Users/x/.agents/skills`\n"
    "- `r1` = `/Users/x/.codex/plugins/cache/curated`\n"
    "### Available skills\n"
    "- calendar:agenda: Reads the agenda. (file: r1/calendar/local/skills/agenda/SKILL.md)\n"
    "- outline [r0]: Plans an outline: steps first.\n"
    "- final-check [r0]\n"
    "- drive:sheets [r1]: Edits sheets.\n"
    "</skills_instructions>"
)


def test_a_compressed_line_is_read_with_its_file(tmp_path):
    write_log(tmp_path, "a", [meta(), skills(COMPRESSED)], 100)
    got = last_codex_list(tmp_path, None)
    assert got.list.skills == (
        ("calendar:agenda", "Reads the agenda."),
        ("outline", "Plans an outline: steps first."),
        ("final-check", ""),
        ("drive:sheets", "Edits sheets."),
    )
    assert got.paths == (
        "/Users/x/.codex/plugins/cache/curated/calendar/local/skills/agenda/SKILL.md",
        "/Users/x/.agents/skills/outline/SKILL.md",
        "/Users/x/.agents/skills/final-check/SKILL.md",
        "/Users/x/.codex/plugins/cache/curated/sheets/SKILL.md",
    )
    # As the line shows it: a compressed line shows only its root.
    assert got.shown == ("r1/calendar/local/skills/agenda/SKILL.md", "[r0]", "[r0]", "[r1]")


def test_a_compressed_list_gives_a_new_skill_its_short_line(tmp_path):
    home = tmp_path.resolve()
    roots = (f"- `r0` = `{home}/skills`",)
    sent = CodexSent(None, (), ("[r0]",), roots)  # type: ignore[arg-type]
    assert sent.path_of(f"{home}/skills/new/SKILL.md", "new") == "[r0]"
    assert sent.path_of(f"{home}/skills/new/SKILL.md", "plug:new") == "[r0]"
    # Only a file Codex can rebuild from the name and the root is shortened.
    assert sent.path_of(f"{home}/skills/pack/deep/SKILL.md", "deep") == "r0/pack/deep/SKILL.md"
    assert sent.path_of(f"{home}/skills/new/SKILL.md", "other") == "r0/new/SKILL.md"
    # A list with no short line keeps the `file:` path.
    full = CodexSent(None, (), ("r0/a/SKILL.md",), roots)  # type: ignore[arg-type]
    assert full.path_of(f"{home}/skills/new/SKILL.md", "new") == "r0/new/SKILL.md"


# checked 2026-12-07 (codex-rs/ext/skills/src/render.rs omission_marker): when skills are left
# out, the extension's list ends with one line that counts them.
def test_the_omitted_line_is_no_skill_and_gives_the_count(tmp_path):
    for count, word in ((3, "skills"), (1, "skill")):
        text = COMPRESSED.replace(
            "</skills_instructions>",
            f"- {count} additional {word} omitted from this bounded skills list.\n"
            "</skills_instructions>",
        )
        write_log(tmp_path, "a", [meta(), skills(text)], 100)
        got = last_codex_list(tmp_path, None)
        assert len(got.list.skills) == 4
        assert got.omitted == count


def test_a_list_with_only_short_lines_and_the_omitted_line_is_read(tmp_path):
    text = (
        "<skills_instructions>\n"
        "- `r0` = `/s`\n"
        "- a [r0]\n"
        "- 2 additional skills omitted from this bounded skills list.\n"
        "</skills_instructions>"
    )
    write_log(tmp_path, "a", [meta(), skills(text)], 100)
    got = last_codex_list(tmp_path, None)
    assert (got.list.skills, got.paths, got.omitted) == ((("a", ""),), ("/s/a/SKILL.md",), 2)
    assert last_codex_list(tmp_path, None).omitted == 2
    # A list with no such line left nothing out by that count.
    write_log(tmp_path, "a", [meta(), skills()], 100)
    assert last_codex_list(tmp_path, None).omitted == 0


# checked 2026-12-07 (codex-rs/ext/skills/src/render.rs SkillLineFormat::Locator): a skill
# that is not a file on this computer names its kind in place of `file`.
def test_a_package_line_is_read_with_no_file(tmp_path):
    text = (
        "<skills_instructions>\n"
        "- deck: Makes decks. (cloud package: pkg_1)\n"
        "- run: (executor package: p0/run)\n"
        "- wiki: Reads the wiki. (custom resource: wiki://a)\n"
        "</skills_instructions>"
    )
    write_log(tmp_path, "a", [meta(), skills(text)], 100)
    got = last_codex_list(tmp_path, None)
    assert got.list.skills == (("deck", "Makes decks."), ("run", ""), ("wiki", "Reads the wiki."))
    assert got.paths == ("", "", "")
    assert got.shown == (
        "(cloud package: pkg_1)",
        "(executor package: p0/run)",
        "(custom resource: wiki://a)",
    )


def _described(home, *rows):
    text = "\n".join(["<skills_instructions>", *rows, "</skills_instructions>"])
    write_log(home, "a", [meta(), turn(), skills(text)], 100)
    return last_codex_list(home, None).described


BARE = "- a: (file: /s/a/SKILL.md)"


@pytest.mark.parametrize(
    ("sentence", "described"),
    [
        ("Each entry includes a name, description, and source locator.", True),
        ("Each entry includes a name, description, and a short path that can be expanded.", True),
        # "a name and" starts this one too: the word "description" tells.
        ("Each entry includes a name and description.", True),
        ("Each entry includes a name and a short path that can be expanded.", False),
        (
            "Each entry includes a name and source locator. `file` locators have a description.",
            False,
        ),
        ("Each entry includes a name.", False),
        ("For `name [r0]` or `plugin:name [r0]`, read `r0/name/SKILL.md`.", None),
    ],
)
def test_the_opening_sentence_says_if_descriptions_are_on(tmp_path, sentence, described):
    opening = f"Stored in a `SKILL.md` file. Below is the list. {sentence} More words."
    assert _described(tmp_path, "## Skills", opening, BARE) is described


def test_a_list_with_no_opening_words_does_not_say_if_descriptions_are_on(tmp_path):
    assert _described(tmp_path, "## Host skills update", BARE) is None


def test_a_skills_own_description_is_not_the_opening_sentence(tmp_path):
    line = "- a: Each entry includes a name and a date. (file: /s/a/SKILL.md)"
    assert _described(tmp_path, line) is None
    assert _described(tmp_path, "Each entry includes a name, description, and path.", line) is True


def test_two_blocks_that_disagree_do_not_say_if_descriptions_are_on(tmp_path):
    split = ("</skills_instructions>", "<skills_instructions>")
    on = "Each entry includes a name, description, and path."
    off = "Each entry includes a name and path."
    assert _described(tmp_path, on, BARE, *split, off, BARE) is None
    assert _described(tmp_path, off, BARE, *split, "## Host skills update", BARE) is False


def test_the_words_of_the_list_shown_count_not_an_earlier_one(tmp_path):
    texts = [
        "\n".join(["<skills_instructions>", words, BARE, "</skills_instructions>"])
        for words in ("Each entry includes a name, description, and path.", "## Host skills update")
    ]
    write_log(tmp_path, "a", [meta(), turn(), *(skills(t) for t in texts)], 100)
    assert last_codex_list(tmp_path, None).described is None
