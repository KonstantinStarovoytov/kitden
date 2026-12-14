"""Context can show a chat the user picks from the chat menu, not the default one, until they go
back (chat-choice step 2). Nothing else reads the pick."""

import json

import pytest

from kitden.model import Project
from tests.unit.test_context_claude_log import assistant, list_entry, stamp, turn, write_chat
from tests.unit.test_context_codex_log import meta, skills, write_log
from tests.unit.test_true_removals import _add_project, _skill, page  # noqa: F401 - fixture

POST = {"Origin": "http://127.0.0.1:47800", "X-Tool-Request": "1"}
YOURS, AGENTS = "2026-11-26T12:00:00Z", "2026-11-27T12:00:00Z"


def chat(home, folder, name, at, origin, said="The alpha skill.", **kw):
    """A chat in `folder` that sent alpha with `said` and beta by name only."""
    listed = list_entry(["alpha", "beta"], f"- alpha: {said}\n- beta", folder=str(folder), **kw)
    entries = [listed | {"timestamp": at}, assistant("claude-opus-5-5")]
    entries.append(turn(origin, folder=str(folder), at=at))
    return write_chat(home, "atlas", name, entries, stamp(at))


def setup(page, yours=True):  # noqa: F811
    """atlas with your chat of Nov 26 (the default) and an agent's chat of Nov 27, `agentchat`."""
    home = page.home
    atlas = _add_project(home, "work/atlas", {})
    for name in ("alpha", "beta"):
        _skill(home, ".claude/skills", name)
    if yours:
        chat(home, atlas, "yours", YOURS, "human")
    chat(home, atlas, "agentchat", AGENTS, "peer", said="The agent's alpha.")
    page.post("/api/rescan", headers=POST)
    return home, atlas


def card(page, project, chat="", client="claude_code"):  # noqa: F811
    query = f"?project={Project(str(project), True).id}" if project else "?"
    got = page.get(f"/api/context{query}&chat={chat}")
    assert got.status_code == 200
    [found] = [c for c in got.json()["clients"] if c["client"] == client]
    return found


def test_context_shows_the_picked_chat(page):  # noqa: F811
    _, atlas = setup(page)
    got = card(page, atlas, "agentchat")
    assert got["windows"][0]["tag"] == "Chat · Nov 27 · started by an agent"
    assert got["windows"][0]["result"]["say"].startswith("In this chat on Nov 27, ")
    assert got["chat"] == {
        "id": "agentchat",
        "picked": True,
        "say": "Another chat, not your last one.",
        "back": "Back to your last chat",
        "listed": got["chat"]["listed"],
    }
    assert got["chat"]["listed"].startswith("2026-11-27T")  # the time of the list shown
    assert got["fact"]["chat_kind"] == "agent"
    # Not picked: the default, as before.
    plain = card(page, atlas)
    assert plain["windows"][0]["tag"] == "Last chat · Nov 26"
    assert plain["windows"][0]["result"]["say"].startswith("In your last chat on Nov 26, ")
    listed = plain["chat"].pop("listed")
    assert listed.startswith("2026-11-26T") and listed != got["chat"]["listed"]
    assert plain["chat"] == {"id": "yours", "picked": False, "say": None, "back": None}


def test_a_picked_chat_says_this_chat_in_its_notes(page):  # noqa: F811
    _, atlas = setup(page)
    beta = next(s for s in card(page, atlas, "agentchat")["skills"] if s["name"] == "beta")
    default = next(s for s in card(page, atlas)["skills"] if s["name"] == "beta")
    assert "your last chat" not in json.dumps(beta)
    assert default["note"] is None or "this chat" not in default["note"]


@pytest.mark.parametrize(
    "bad",
    ["../atlas/agentchat", "*", "x[1]", "..", "", "a" * 129, "gone", "side", "rollout-x", "yours"],
)
def test_a_wrong_or_stale_id_shows_the_default_quietly(page, bad):  # noqa: F811
    home, atlas = setup(page)
    chat(home, atlas, "gone", AGENTS, "peer").unlink()
    chat(home, atlas, "side", "2026-11-28T12:00:00Z", "peer", sidechain=True)
    write_log(home / ".codex", "x", [meta(folder=str(atlas)), skills()], 100)
    got = card(page, atlas, bad)
    assert got["windows"][0]["tag"] == "Last chat · Nov 26"
    assert got["chat"]["picked"] is False
    assert got["chat"]["id"] == "yours"


def test_a_picked_chat_from_another_folder_when_the_project_has_none(page):  # noqa: F811
    home, _ = setup(page)
    website = home / "work/website"
    own = website / ".claude/settings.json"
    own.write_text(json.dumps({**json.loads(own.read_text()), "skillOverrides": {"beta": "off"}}))
    page.post("/api/rescan", headers=POST)
    default = card(page, website)
    assert default["windows"][0]["tag"] == "Last chat · Nov 26 · in atlas"
    got = card(page, website, "agentchat")
    assert got["windows"][0]["tag"] == "Chat · Nov 27 · in atlas · started by an agent"
    states = {s["name"]: s["state"] for s in got["skills"]}
    assert states == {s["name"]: s["state"] for s in default["skills"]}
    assert states["beta"] == "off"  # website's own setting, as for the default


def test_a_default_that_is_not_yours_is_the_last_chat_here(page):  # noqa: F811
    home, atlas = setup(page, yours=False)
    got = card(page, atlas)
    assert got["windows"][0]["result"]["say"].startswith("In the last chat here on Nov 27, ")
    chat(home, atlas, "other", "2026-11-20T12:00:00Z", "scheduled")
    got = card(page, atlas, "other")
    assert got["chat"]["say"] == "Another chat, not the last one here."
    assert got["chat"]["back"] == "Back to the last chat"
    assert got["windows"][0]["tag"] == "Chat · Nov 20 · a scheduled task"


def test_a_codex_chat_can_be_picked(page):  # noqa: F811
    home, atlas = setup(page)
    write_log(home / ".codex", "older", [meta(folder=str(atlas)), skills(at=AGENTS)], 100)
    run = [meta(folder=str(atlas), run="exec"), skills(at="2026-11-28T12:00:00Z")]
    write_log(home / ".codex", "run", run, 200)
    write_log(home / ".codex", "yours", [meta(folder=str(atlas)), skills(at=YOURS)], 300)
    page.post("/api/rescan", headers=POST)
    default = card(page, atlas, client="codex")
    assert default["chat"]["id"] == "rollout-yours"
    assert "of this chat." not in json.dumps(default)
    got = card(page, atlas, "rollout-run", client="codex")
    assert got["chat"]["picked"] is True
    assert got["windows"][0]["tag"] == "Chat · Nov 28 · run by a script"
    assert got["windows"][0]["result"]["say"].startswith("In this chat on Nov 28, ")
    # A Claude Code id on the Codex card is no pick.
    assert card(page, atlas, "agentchat", client="codex")["chat"]["picked"] is False


def test_cursor_and_a_card_with_no_list_have_no_chat(page):  # noqa: F811
    home = page.home
    atlas = _add_project(home, "work/atlas", {})
    page.post("/api/rescan", headers=POST)
    cards = page.get(f"/api/context?project={Project(str(atlas), True).id}&chat=x").json()
    assert cards["clients"]
    for found in cards["clients"]:
        assert found["chat"] is None
