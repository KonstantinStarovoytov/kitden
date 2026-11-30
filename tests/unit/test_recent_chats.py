"""The recent chats of a client, for Context's chat menu (chat-choice step 2)."""

from datetime import datetime, timedelta

import pytest

from kitden.context import chats, claude_log
from kitden.context.chats import RECENT, picked_chat, recent_chats
from kitden.context.claude_log import SentList
from tests.unit.test_context_claude_log import assistant, list_entry, stamp, turn, write_chat
from tests.unit.test_context_codex_log import LIST, meta, skills, write_log


def day(n: int) -> str:
    """Nov <n>, 2026, at 10:00."""
    return (datetime(2026, 11, 1, 10) + timedelta(days=n - 1)).strftime("%Y-%m-%dT%H:%M:%SZ")


def chat(home, name, said, at, origin="human", folder="/work/a", mtime=None, slug="p"):
    """A chat that sent one list at `at`, with a turn marked `origin` at the same time. The file
    last changed when its last line was written, unless `mtime` says otherwise."""
    entries = [list_entry(["a"], f"- a: {said}", folder=folder, at=at), assistant()]
    if origin is not None:
        entries.append(turn(origin, folder=folder, at=at))
    return write_chat(home, slug, name, entries, stamp(at) if mtime is None else mtime)


def recent(home, folder=None, skip=""):
    found = recent_chats("claude_code", home / ".claude", folder, skip)
    return [(row.sent.chat, row.active) for row in found]


@pytest.fixture(autouse=True)
def _fresh():
    chats._rows.clear()
    claude_log._looked.clear()


def test_the_ten_newest_other_chats_by_last_activity(tmp_path):
    for n in range(1, 13):
        chat(tmp_path, f"c{n:02}", f"C{n}.", day(n))
    chat(tmp_path, "d", "Default.", day(20))
    got = recent(tmp_path, "/work/a", skip="d")
    assert RECENT == 10
    assert got == [(f"c{n:02}", stamp(day(n))) for n in range(12, 2, -1)]


def test_ties_go_by_id(tmp_path):
    chat(tmp_path, "b", "B.", day(5))
    chat(tmp_path, "a", "A.", day(5))
    assert [c for c, _ in recent(tmp_path)] == ["a", "b"]


def test_a_rewritten_old_file_ranks_by_its_last_entry(tmp_path):
    # The app rewrote an old chat's file on Nov 30: its file is the newest, its last entry old.
    chat(tmp_path, "old", "Old.", day(1), mtime=stamp(day(30)))
    for n in range(20, 30):
        chat(tmp_path, f"c{n}", f"C{n}.", day(n))
    got = recent(tmp_path)
    assert [c for c, _ in got] == [f"c{n}" for n in range(29, 19, -1)]
    # A clock set back: the file is the oldest, its last entry the newest. With fewer than ten
    # rows, every log is read.
    for n in range(20, 26):
        (tmp_path / f".claude/projects/p/c{n}.jsonl").unlink()
    chat(tmp_path, "back", "Back.", day(30), mtime=stamp(day(2)))
    assert recent(tmp_path)[0] == ("back", stamp(day(30)))


def test_a_file_older_than_ten_rows_but_newer_inside_is_found(tmp_path):
    # Ten old chats the app rewrote on Nov 28, and one more with an old file of its own.
    for n in range(10, 21):
        chat(tmp_path, f"c{n}", f"C{n}.", day(n), mtime=stamp(day(28)))
    chat(tmp_path, "old", "Old.", day(2))
    # Its file changed before those ten, but after the tenth row's activity.
    late = [list_entry(["a"], "- a: Late.", at=day(9)), turn("human", at=day(22))]
    write_chat(tmp_path, "p", "late", late, stamp(day(22)))
    got = recent(tmp_path)
    assert got[0] == ("late", stamp(day(22)))
    assert [c for c, _ in got[1:]] == [f"c{n}" for n in range(20, 11, -1)]


def test_sidechains_empty_logs_and_cut_lines_give_no_row(tmp_path):
    chat(tmp_path, "yours", "Yours.", day(5))
    side = list_entry(["a"], "- a: Side.", sidechain=True, at=day(6))
    write_chat(tmp_path, "p", "side", [side], stamp(day(6)))
    write_chat(tmp_path, "p", "empty", [], stamp(day(7)))
    write_chat(tmp_path, "p", "nolist", [assistant(), turn("human", at=day(8))], stamp(day(8)))
    cut = [list_entry(["a"], "- a: Cut.", at=day(9))]
    write_chat(tmp_path, "p", "cut", cut, stamp(day(10)), raw_tail='{"type":"user","timest')
    odd = list_entry("a", "- a: Odd.", at=day(11))
    write_chat(tmp_path, "p", "odd", [odd], stamp(day(11)))
    # A list with no skills: nothing to look at, and the menu would lead to a card with no way
    # back.
    write_chat(tmp_path, "p", "none", [list_entry([], "", at=day(12))], stamp(day(12)))
    got = recent(tmp_path)
    assert got == [("cut", stamp(day(9))), ("yours", stamp(day(5)))]


def test_a_picked_folder_keeps_only_its_chats_and_a_moved_chat_shows_that_folders_list(tmp_path):
    chat(tmp_path, "a1", "A1.", day(3))
    chat(tmp_path, "b1", "B1.", day(4), folder="/work/b")
    moved = [
        list_entry(["a"], "- a: X in A.", folder="/work/a", at=day(5)),
        list_entry(["a"], "- a: X in B.", folder="/work/b", at=day(6)),
        turn("human", folder="/work/b", at=day(6)),
    ]
    write_chat(tmp_path, "p", "x", moved, stamp(day(6)))
    assert [c for c, _ in recent(tmp_path, "/work/a")] == ["x", "a1"]
    rows = recent_chats("claude_code", tmp_path / ".claude", "/work/b", "")
    assert [(r.sent.chat, r.sent.skills) for r in rows] == [
        ("x", (("a", "X in B."),)),
        ("b1", (("a", "B1."),)),
    ]
    assert [c for c, _ in recent(tmp_path)] == ["x", "b1", "a1"]


def test_each_kind_is_listed(tmp_path):
    chat(tmp_path, "you", "You.", day(1))
    chat(tmp_path, "agent", "Agent.", day(2), origin="peer")
    chat(tmp_path, "task", "Task.", day(3), origin="scheduled")
    run = list_entry(["a"], "- a: Run.", entrypoint="sdk-cli", at=day(4))
    write_chat(tmp_path, "p", "run", [run], stamp(day(4)))
    rows = recent_chats("claude_code", tmp_path / ".claude", None, "")
    assert [(r.sent.chat, r.sent.kind) for r in rows] == [
        ("run", "sdk"),
        ("task", "scheduled"),
        ("agent", "agent"),
        ("you", "you"),
    ]
    # The helper's `session_meta` is from Nov 8, so the lists come after it.
    write_log(tmp_path / "codex", "chat", [meta(), skills(at=day(10))], stamp(day(10)))
    run = [meta(run="exec"), skills(LIST, at=day(11))]
    write_log(tmp_path / "codex", "exec", run, stamp(day(11)))
    rows = recent_chats("codex", tmp_path / "codex", "/work/a", "rollout-nothing")
    assert [(r.sent.chat, r.sent.kind, r.active) for r in rows] == [
        ("rollout-exec", "script", stamp(day(11))),
        ("rollout-chat", "you", stamp(day(10))),
    ]
    assert recent_chats("codex", tmp_path / "codex", None, "rollout-exec")[0].sent.chat == (
        "rollout-chat"
    )


def test_unchanged_logs_are_not_read_again(tmp_path, monkeypatch):
    for n in range(1, 4):
        chat(tmp_path, f"c{n}", f"C{n}.", day(n))
    first = recent(tmp_path)
    reads = []
    real = claude_log._read_chat
    monkeypatch.setattr(claude_log, "_read_chat", lambda *a, **kw: reads.append(a) or real(*a))
    monkeypatch.setattr(chats, "_read_chat", claude_log._read_chat)
    assert recent(tmp_path) == first
    assert reads == []
    chat(tmp_path, "c4", "C4.", day(4))
    (tmp_path / ".claude/projects/p/c1.jsonl").unlink()
    assert [c for c, _ in recent(tmp_path)] == ["c4", "c3", "c2"]
    assert len(reads) == 1
    assert all(key[0].name != "c1.jsonl" for key in chats._rows["claude_code"])


def test_picked_chat(tmp_path):
    chat(tmp_path, "yours", "Yours.", day(5))
    chat(tmp_path, "agents", "Agent.", day(6), origin="peer", folder="/work/b")
    side = list_entry(["a"], "- a: Side.", sidechain=True, at=day(7))
    write_chat(tmp_path, "p", "side", [side], stamp(day(7)))
    write_chat(tmp_path, "p", "odd", [list_entry("a", "- a: Odd.", at=day(8))], stamp(day(8)))
    root = tmp_path / ".claude"
    got = picked_chat("claude_code", root, "agents", None)
    assert isinstance(got, SentList)
    assert (got.chat, got.kind, got.skills) == ("agents", "agent", (("a", "Agent."),))
    in_b = picked_chat("claude_code", root, "agents", "/work/b")
    assert in_b is not None and in_b.chat == "agents"
    write_chat(tmp_path, "p", "none", [list_entry([], "", at=day(9))], stamp(day(9)))
    for bad in ("../p/agents", "*", "nothing", "side", "odd", "none"):
        assert picked_chat("claude_code", root, bad, None) is None
    assert picked_chat("claude_code", root, "agents", "/work/a") is None  # no list there
    write_log(tmp_path / "codex", "chat", [meta(), skills(at=day(1))], 100)
    found = picked_chat("codex", tmp_path / "codex", "rollout-chat", "/work/a")
    assert found is not None and found.chat == "rollout-chat"
    assert picked_chat("codex", tmp_path / "codex", "agents", None) is None
    assert picked_chat("claude_code", root, "rollout-chat", None) is None


def test_each_clients_rows_are_kept_apart(tmp_path, monkeypatch):
    """Reading one client's menu keeps the other's rows: no log is read again."""
    for n in range(1, 4):
        chat(tmp_path, f"c{n}", f"C{n}.", day(n))
    write_log(tmp_path / "codex", "x", [meta(), skills(at=day(10))], stamp(day(10)))
    recent(tmp_path)
    recent_chats("codex", tmp_path / "codex", None, "")
    reads = []
    real = claude_log._read_chat
    monkeypatch.setattr(chats, "_read_chat", lambda *a, **kw: reads.append(a) or real(*a))
    assert [c for c, _ in recent(tmp_path)] == ["c3", "c2", "c1"]
    assert reads == []
