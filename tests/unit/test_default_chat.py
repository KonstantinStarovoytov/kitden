"""The default chat: the one the user typed in last, else the latest chat of any kind, by the
four steps in `default_chat` (chat-choice step 1)."""

from kitden.context import claude_log
from kitden.context.chats import default_chat
from kitden.model import Project
from tests.unit.test_context_claude_log import assistant, list_entry, stamp, turn, write_chat
from tests.unit.test_context_codex_log import LIST, meta, skills, write_log
from tests.unit.test_true_removals import _add_project, _skill, page  # noqa: F401 - fixture

POST = {"Origin": "http://127.0.0.1:47800", "X-Tool-Request": "1"}


def chat(home, name, folder, said, at, origin=None, typed=None):
    """A chat in `folder` that sent one list at `at`, with a turn marked `origin` at `typed`.
    The file last changed when its last line was written."""
    entries = [list_entry(["a"], f"- a: {said}", folder=folder, at=at), assistant()]
    if origin is not None:
        entries.append(turn(origin, folder=folder, at=typed or at))
    return write_chat(home, "p", name, entries, stamp(max(at, typed or at)))


def claude(home, folder, anywhere=True):
    """The default chat, read with no quick look kept, then again with them all kept: the two
    answers are the same."""
    claude_log._looked.clear()
    found = default_chat("claude_code", home / ".claude", folder, anywhere)
    assert repr(default_chat("claude_code", home / ".claude", folder, anywhere)) == repr(found)
    assert claude_log._looked or found is None
    return found


def test_a_chat_you_typed_in_days_ago_wins_over_an_agents_chat_from_a_minute_ago(tmp_path):
    chat(tmp_path, "yours", "/work/a", "Yours.", "2026-11-26T10:00:00Z", "human")
    chat(tmp_path, "agents", "/work/a", "Agent.", "2026-11-29T10:00:00Z", "peer")
    got = claude(tmp_path, "/work/a")
    assert (got.kind, got.skills) == ("you", (("a", "Yours."),))


def test_the_four_steps_in_order(tmp_path):
    yours_a = chat(tmp_path, "ya", "/work/a", "Yours A.", "2026-11-20T10:00:00Z", "human")
    agent_a = chat(tmp_path, "aa", "/work/a", "Agent A.", "2026-11-25T10:00:00Z", "peer")
    yours_b = chat(tmp_path, "yb", "/work/b", "Yours B.", "2026-11-22T10:00:00Z", "human")
    chat(tmp_path, "ac", "/work/c", "Agent C.", "2026-11-28T10:00:00Z", "peer")
    assert claude(tmp_path, "/work/a").skills == (("a", "Yours A."),)
    yours_a.unlink()
    got = claude(tmp_path, "/work/a")
    assert (got.kind, got.skills) == ("agent", (("a", "Agent A."),))
    agent_a.unlink()
    got = claude(tmp_path, "/work/a")
    assert (got.kind, got.skills) == ("you", (("a", "Yours B."),))
    assert claude(tmp_path, "/work/a", anywhere=False) is None
    yours_b.unlink()
    got = claude(tmp_path, "/work/a")
    assert (got.kind, got.skills) == ("agent", (("a", "Agent C."),))


def test_all_projects_takes_your_chat_anywhere_before_any_chat(tmp_path):
    chat(tmp_path, "yb", "/work/b", "Yours B.", "2026-11-22T10:00:00Z", "human")
    chat(tmp_path, "ac", "/work/c", "Agent C.", "2026-11-28T10:00:00Z", "peer")
    got = claude(tmp_path, None)
    assert (got.kind, got.skills) == ("you", (("a", "Yours B."),))


def test_a_chat_that_moved_ranks_by_its_last_turn_in_the_picked_folder(tmp_path):
    moved = [
        list_entry(["a"], "- a: X in A.", folder="/work/a", at="2026-11-09T08:00:00Z"),
        turn("human", folder="/work/a", at="2026-11-09T09:00:00Z"),
        list_entry(["a"], "- a: X in B.", folder="/work/b", at="2026-11-09T11:00:00Z"),
        turn("human", folder="/work/b", at="2026-11-09T12:00:00Z"),
    ]
    write_chat(tmp_path, "p", "x", moved, stamp("2026-11-09T12:00:00Z"))
    chat(tmp_path, "y", "/work/a", "Y.", "2026-11-09T09:30:00Z", "human", "2026-11-09T10:00:00Z")
    assert claude(tmp_path, "/work/a").skills == (("a", "Y."),)
    got = claude(tmp_path, "/work/b")
    assert (got.skills, got.typed) == ((("a", "X in B."),), "2026-11-09T12:00:00Z")


def test_a_home_with_only_agents_chats_shows_the_newest_with_its_kind(tmp_path):
    chat(tmp_path, "peer", "/work/a", "Peer.", "2026-11-27T10:00:00Z", "peer")
    chat(tmp_path, "task", "/work/a", "Task.", "2026-11-28T10:00:00Z", "scheduled")
    got = claude(tmp_path, "/work/a")
    assert (got.kind, got.skills) == ("scheduled", (("a", "Task."),))
    for log in (tmp_path / ".claude/projects/p").glob("*.jsonl"):
        log.unlink()
    run = list_entry(["a"], "- a: Run.", entrypoint="sdk-cli")
    write_chat(tmp_path, "p", "run", [run], stamp("2026-11-09T10:00:00Z"))
    assert claude(tmp_path, None).kind == "sdk"


def test_an_unmarked_log_and_a_marked_one_are_ranked_by_their_own_times(tmp_path):
    def both(unmarked_at, typed_at):
        chat(tmp_path, "old", "/work/a", "Unmarked.", unmarked_at, None)
        chat(tmp_path, "new", "/work/a", "Marked.", "2026-11-09T09:00:00Z", "human", typed_at)
        return claude(tmp_path, "/work/a").skills

    assert both("2026-11-09T12:00:00Z", "2026-11-09T11:00:00Z") == (("a", "Unmarked."),)
    assert both("2026-11-09T11:00:00Z", "2026-11-09T12:00:00Z") == (("a", "Marked."),)


def test_an_agents_unreadable_log_does_not_hide_your_chat(tmp_path):
    odd = list_entry("a", "- a: Odd.", at="2026-11-29T10:00:00Z")
    peer = turn("peer", at="2026-11-29T10:00:00Z")
    write_chat(tmp_path, "p", "odd", [odd, peer], stamp("2026-11-29T10:00:00Z"))
    chat(tmp_path, "yours", "/work/a", "Yours.", "2026-11-26T10:00:00Z", "human")
    got = claude(tmp_path, "/work/a")
    assert (got.kind, got.skills) == ("you", (("a", "Yours."),))


def test_codex_takes_your_chat_before_a_newer_exec_run(tmp_path):
    write_log(tmp_path, "chat", [meta(), skills(at="2026-11-01T09:00:00Z")], 100)
    run = [meta(run="exec"), skills(LIST.replace("Does A.", "Run."))]
    exec_log = write_log(tmp_path, "exec", run, 200)
    got = default_chat("codex", tmp_path, "/work/a", True)
    assert (got.kind, got.list.skills[0]) == ("you", ("a", "Does A."))
    (tmp_path / "sessions/2026/11/08/rollout-chat.jsonl").unlink()
    assert exec_log.exists()
    assert default_chat("codex", tmp_path, "/work/a", True).kind == "script"


def test_context_names_the_chat_default_chat_picks(page):  # noqa: F811
    home = page.home
    atlas = _add_project(home, "work/atlas", {})
    _skill(home, ".claude/skills", "alpha")
    listed = list_entry(["alpha"], "- alpha: The alpha skill.", folder=str(atlas))
    project = Project(str(atlas), True).id

    def tag(origin):
        yours = [
            listed | {"timestamp": "2026-11-24T12:00:00Z"},
            assistant("claude-opus-5-5"),
            *(
                []
                if origin is None
                else [turn(origin, folder=str(atlas), at="2026-11-26T12:00:00Z")]
            ),
        ]
        write_chat(home, "atlas", "yours", yours, stamp("2026-11-26T12:00:00Z"))
        agents = [
            listed | {"timestamp": "2026-11-29T12:00:00Z"},
            assistant("claude-haiku-5-5"),
            turn("peer", folder=str(atlas), at="2026-11-29T12:00:00Z"),
        ]
        write_chat(home, "atlas", "agents", agents, stamp("2026-11-29T12:00:00Z"))
        page.post("/api/rescan", headers=POST)
        cards = page.get(f"/api/context?project={project}").json()["clients"]
        [card] = [c for c in cards if c["client"] == "claude_code"]
        return card["windows"][0]["tag"], card["fact"]["date"]

    assert tag("human") == ("Last chat · Nov 26", "Nov 26")
    assert tag(None) == ("Last chat · Nov 24", "Nov 24")
