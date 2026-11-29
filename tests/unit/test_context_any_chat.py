"""A project with no chat of its own: Context and the Overview show the last chat there is, and
the card's tag says whose project it was (round 4, 02 N2)."""

import json

from kitden.model import Project
from tests.unit.test_context_claude_log import assistant, list_entry, write_chat
from tests.unit.test_true_removals import _add_project, _skill, page  # noqa: F401 - fixture


def test_a_project_with_no_chat_shows_the_last_chat_of_another(page):  # noqa: F811
    home = page.home
    atlas = _add_project(home, "work/atlas", {})
    for name in ("alpha", "beta", "gamma"):
        _skill(home, ".claude/skills", name)
    settings = home / ".claude/settings.json"
    user = json.loads(settings.read_text())
    user["skillOverrides"] = {"gamma": "off"}
    settings.write_text(json.dumps(user))
    # A tiny limit: the chat in atlas sent beta with only its name.
    content = "- alpha: The alpha skill.\n- beta"
    entry = list_entry(["alpha", "beta"], content, folder=str(atlas), at="2026-11-06T12:00:00Z")
    write_chat(home, "atlas", "chat", [entry, assistant("claude-opus-5-5")], 100)
    page.post("/api/rescan", headers={"Origin": "http://127.0.0.1:47800", "X-Tool-Request": "1"})

    website = Project(str(home / "work/website"), True).id
    cards = page.get(f"/api/context?project={website}").json()["clients"]
    [claude] = [c for c in cards if c["client"] == "claude_code"]
    assert claude.get("message") is None
    assert claude["windows"][0]["tag"] == "Last chat · Nov 6 · in atlas"
    states = {s["name"]: s["state"] for s in claude["skills"]}
    assert states["gamma"] == "off"  # off skills stay, with their switch
    assert next(s for s in claude["skills"] if s["name"] == "gamma")["switch"]
    overview = page.get(f"/api/overview?project={website}").json()
    assert [c["name"] for c in overview["cards"] if c["icon"] == "gauge"] == [
        "Skill list in Claude Code"
    ]


def test_a_picked_projects_own_share_still_decides_its_lede_and_offer(page):  # noqa: F811
    """website sets its own share: atlas's chat is shown, but the lede is website's and no limit
    in the user's file is offered for it (website's file wins)."""
    home = page.home
    atlas = _add_project(home, "work/atlas", {})
    for name in ("alpha", "beta"):
        _skill(home, ".claude/skills", name)
    entry = list_entry(["alpha", "beta"], "- alpha: The alpha skill.\n- beta", folder=str(atlas))
    write_chat(home, "atlas", "chat", [entry, assistant("claude-opus-5-5")], 100)
    own = home / "work/website/.claude/settings.json"
    own.write_text(json.dumps({**json.loads(own.read_text()), "skillListingBudgetFraction": 0.015}))
    page.post("/api/rescan", headers={"Origin": "http://127.0.0.1:47800", "X-Tool-Request": "1"})
    website = Project(str(home / "work/website"), True).id
    cards = page.get(f"/api/context?project={website}").json()["clients"]
    [claude] = [c for c in cards if c["client"] == "claude_code"]
    assert "1.5% of the context window" in claude["lede"]
    assert claude["limit"]["offer"] is None
    assert claude["limit"]["why"].startswith("Kitden does not offer a new skill list limit: ")
    assert "website/.claude/settings.json sets it for this project" in claude["limit"]["why"]
