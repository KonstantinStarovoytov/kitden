"""The page, the Overview, `kitden scan`, `kitden show` and the MCP answers read one chat, the
one `default_chat` picks, and say whose it was (chat-choice step 1)."""

import asyncio
import inspect
import json

import pytest

from kitden.cli import main
from kitden.mcp_server import create_server
from kitden.model import Project
from kitden.views.inventory import build_inventory
from tests.unit.test_context_claude_log import assistant, list_entry, stamp, turn, write_chat
from tests.unit.test_mcp_server import call
from tests.unit.test_true_removals import _add_project, _skill, page  # noqa: F401 - fixture
from tests.unit.test_worktree_chats import make_worktree

POST = {"Origin": "http://127.0.0.1:47800", "X-Tool-Request": "1"}
YOURS, AGENTS = "2026-11-26T12:00:00Z", "2026-11-29T12:00:00Z"


def answers(page, monkeypatch, capsys, homes: str) -> dict:  # noqa: F811
    """Every answer about atlas's chat, for a home with (a) a chat of yours and a newer agent's
    chat, (b) the agent's chat alone, or (c) as (a) with your chat in a git worktree of atlas.
    In all, beta showed only a name."""
    home = page.home
    atlas = _add_project(home, "work/atlas", {})
    for name in ("alpha", "beta"):
        _skill(home, ".claude/skills", name)
    (atlas / ".git").mkdir(exist_ok=True)
    tree = make_worktree(atlas, atlas / ".claude/worktrees/w") if homes == "c" else atlas
    chats = [("agents", AGENTS, "peer", atlas)]
    chats += [("yours", YOURS, "human", tree)] if homes in "ac" else []
    for name, at, origin, folder in chats:
        listed = list_entry(
            ["alpha", "beta"], "- alpha: The alpha skill.\n- beta", folder=str(folder)
        )
        entries = [
            listed | {"timestamp": at},
            assistant("claude-opus-5-5"),
            turn(origin, folder=str(folder), at=at),
        ]
        write_chat(home, "atlas", name, entries, stamp(at))
    page.post("/api/rescan", headers=POST)
    project = Project(str(atlas), True).id
    cards = page.get(f"/api/context?project={project}").json()["clients"]
    [card] = [c for c in cards if c["client"] == "claude_code"]
    overview = page.get(f"/api/overview?project={project}").json()["cards"]
    monkeypatch.chdir(atlas)
    capsys.readouterr()
    assert main(["show", "context", "--home", str(home)]) == 0
    shown = {c["client"]: c for c in json.loads(capsys.readouterr().out)["clients"]}
    assert main(["scan", "--home", str(home)]) == 0
    scan = capsys.readouterr().out.splitlines()
    server = create_server(lambda: build_inventory(home), cwd=lambda: str(atlas), home=home)
    found = asyncio.run(call(server, "list_findings", client="claude_code"))["findings"]
    return {
        "card": card,
        "overview": [c for c in overview if c["name"] == "Skill list in Claude Code"],
        "shown": shown["claude_code"],
        "scan": scan,
        "finding": [f for f in found if f["type"] == "skill_list"],
    }


@pytest.mark.parametrize(
    ("homes", "kind", "date", "lead"),
    [
        ("a", "you", "Nov 26", "In your last chat"),
        ("b", "agent", "Nov 29", "In the last chat here"),
        ("c", "you", "Nov 26", "In your last chat"),
    ],
)
def test_page_overview_scan_show_and_mcp_agree_on_one_chat(
    page,  # noqa: F811
    monkeypatch,
    capsys,
    homes,
    kind,
    date,
    lead,
):
    got = answers(page, monkeypatch, capsys, homes)
    assert (got["card"]["fact"]["chat_kind"], got["card"]["fact"]["date"]) == (kind, date)
    assert len(got["overview"]) == 1
    assert (got["shown"]["fact"]["chat_kind"], got["shown"]["fact"]["date"]) == (kind, date)
    verdict = f"  {lead} on {date}, 1 of 2 skills showed only a name."
    assert any(line.startswith(verdict) for line in got["scan"])
    [finding] = got["finding"]
    assert finding["chat_kind"] == kind


def test_an_agents_chat_says_so_in_every_answer(page, monkeypatch, capsys):  # noqa: F811
    got = answers(page, monkeypatch, capsys, "b")
    said = "That chat was started by an agent."
    assert got["card"]["windows"][0]["tag"] == "Last chat · Nov 29 · started by an agent"
    assert got["overview"][0]["line"].endswith(f". {said}")
    assert f"    {said}" in got["scan"]
    assert got["finding"][0]["explanation"].endswith(f". {said}")


@pytest.mark.parametrize("homes", ["a", "c"])
def test_your_chat_changes_no_word(page, monkeypatch, capsys, homes):  # noqa: F811
    got = answers(page, monkeypatch, capsys, homes)
    assert got["card"]["windows"][0]["tag"] == "Last chat · Nov 26"
    everything = json.dumps(got)
    for words in ("started by an agent", "scheduled task", "run by a script", "That chat was"):
        assert words not in everything


def test_a_picked_chat_changes_nothing_outside_context(page, monkeypatch, capsys):  # noqa: F811
    """A look at another chat on Context: the Overview, `kitden show`, the scan and the MCP
    answers still read the default chat, and nothing is kept."""
    home = page.home
    before = answers(page, monkeypatch, capsys, "a")
    project = Project(str(home / "work/atlas"), True).id
    picked = page.get(f"/api/context?project={project}&chat=agents").json()["clients"]
    [card] = [c for c in picked if c["client"] == "claude_code"]
    assert (card["chat"]["picked"], card["fact"]["chat_kind"]) == (True, "agent")
    got = answers(page, monkeypatch, capsys, "a")
    assert (got["card"]["fact"]["chat_kind"], got["card"]["fact"]["date"]) == ("you", "Nov 26")
    for part in ("overview", "shown", "scan", "finding"):
        assert got[part] == before[part]
    assert got["shown"]["fact"]["chat_kind"] == "you"
    assert got["finding"][0]["chat_kind"] == "you"
    plain = page.get(f"/api/overview?project={project}").json()
    assert page.get(f"/api/overview?project={project}&chat=agents").json() == plain
    logs = home / ".claude/projects"
    for path in home.rglob("*"):
        if path.is_file() and logs not in path.parents:
            assert b"chat=agents" not in path.read_bytes()
            assert b'"agents"' not in path.read_bytes(), path
    from kitden import cli
    from kitden.views.answers import context_answer

    assert "chat" not in inspect.signature(context_answer).parameters
    assert "chat=" not in inspect.getsource(cli)
