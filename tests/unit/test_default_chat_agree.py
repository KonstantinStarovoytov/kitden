"""The page, the Overview, `kitden scan`, `kitden show` and the MCP answers read one chat, the
one `default_chat` picks, and say whose it was (chat-choice step 1)."""

import asyncio
import json

import pytest

from kitden.cli import main
from kitden.mcp_server import create_server
from kitden.model import Project
from kitden.views.inventory import build_inventory
from tests.unit.test_context_claude_log import assistant, list_entry, stamp, turn, write_chat
from tests.unit.test_mcp_server import call
from tests.unit.test_true_removals import _add_project, _skill, page  # noqa: F401 - fixture

POST = {"Origin": "http://127.0.0.1:47800", "X-Tool-Request": "1"}
YOURS, AGENTS = "2026-11-26T12:00:00Z", "2026-11-29T12:00:00Z"


def answers(page, monkeypatch, capsys, homes: str) -> dict:  # noqa: F811
    """Every answer about atlas's chat, for a home with (a) a chat of yours and a newer agent's
    chat, or (b) the agent's chat alone. In both, beta showed only a name."""
    home = page.home
    atlas = _add_project(home, "work/atlas", {})
    for name in ("alpha", "beta"):
        _skill(home, ".claude/skills", name)
    listed = list_entry(["alpha", "beta"], "- alpha: The alpha skill.\n- beta", folder=str(atlas))
    chats = [("agents", AGENTS, "peer")] + ([("yours", YOURS, "human")] if homes == "a" else [])
    for name, at, origin in chats:
        entries = [
            listed | {"timestamp": at},
            assistant("claude-opus-5-5"),
            turn(origin, folder=str(atlas), at=at),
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
    ("homes", "kind", "date"), [("a", "you", "Nov 26"), ("b", "agent", "Nov 29")]
)
def test_page_overview_scan_show_and_mcp_agree_on_one_chat(
    page,  # noqa: F811
    monkeypatch,
    capsys,
    homes,
    kind,
    date,
):
    got = answers(page, monkeypatch, capsys, homes)
    assert (got["card"]["fact"]["chat_kind"], got["card"]["fact"]["date"]) == (kind, date)
    assert len(got["overview"]) == 1
    assert (got["shown"]["fact"]["chat_kind"], got["shown"]["fact"]["date"]) == (kind, date)
    verdict = f"  In your last chat on {date}, 1 of 2 skills showed only a name. The agent may"
    assert verdict in got["scan"]
    [finding] = got["finding"]
    assert finding["chat_kind"] == kind


def test_an_agents_chat_says_so_in_every_answer(page, monkeypatch, capsys):  # noqa: F811
    got = answers(page, monkeypatch, capsys, "b")
    said = "That chat was started by an agent."
    assert got["card"]["windows"][0]["tag"] == "Last chat · Nov 29 · started by an agent"
    assert got["overview"][0]["line"].endswith(f". {said}")
    assert f"    {said}" in got["scan"]
    assert got["finding"][0]["explanation"].endswith(f". {said}")


def test_your_chat_changes_no_word(page, monkeypatch, capsys):  # noqa: F811
    got = answers(page, monkeypatch, capsys, "a")
    assert got["card"]["windows"][0]["tag"] == "Last chat · Nov 26"
    everything = json.dumps(got)
    for words in ("started by an agent", "scheduled task", "run by a script", "That chat was"):
        assert words not in everything
