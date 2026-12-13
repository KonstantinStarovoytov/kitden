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


def test_a_picked_project_with_no_chat_shows_its_own_states(page):  # noqa: F811
    """website has no chat: the list is atlas's chat, each skill's state website's (round 5, N1).
    woff is off in website's settings; poff and loff only in atlas's files; uoff for the user."""
    home = page.home
    atlas = _add_project(home, "work/atlas", {"skillOverrides": {"poff": "off"}})
    (atlas / ".claude/settings.local.json").write_text(
        json.dumps({"skillOverrides": {"loff": "off"}})
    )
    names = ("uoff", "poff", "woff", "loff", "plain")
    for name in names:
        _skill(home, ".claude/skills", name)
    settings = home / ".claude/settings.json"
    settings.write_text(
        json.dumps({**json.loads(settings.read_text()), "skillOverrides": {"uoff": "off"}})
    )
    own = home / "work/website/.claude/settings.json"
    own.write_text(json.dumps({**json.loads(own.read_text()), "skillOverrides": {"woff": "off"}}))
    listed = ["woff", "plain"]
    content = "\n".join(f"- {n}: The {n} skill." for n in listed)
    entry = list_entry(listed, content, folder=str(atlas), at="2026-11-06T12:00:00Z")
    write_chat(home, "atlas", "chat", [entry, assistant("claude-opus-5-5")], 100_000)
    page.post("/api/rescan", headers={"Origin": "http://127.0.0.1:47800", "X-Tool-Request": "1"})

    def states(project: str | None) -> dict:
        query = f"?project={Project(project, True).id}" if project else ""
        cards = page.get(f"/api/context{query}").json()["clients"]
        [claude] = [c for c in cards if c["client"] == "claude_code"]
        return {s["name"]: (s["state"], s["held"]) for s in claude["skills"] if s["name"] in names}

    website = states(str(home / "work/website"))
    assert website["woff"] == ("off", True)  # website's own settings
    assert website["uoff"] == ("off", False)
    assert website["poff"][0] == website["loff"][0] == website["plain"][0] == "on"
    # A project with its own chat, and all projects, show what they showed: atlas's states.
    for there in (states(str(atlas)), states(None)):
        assert there["poff"] == there["loff"] == ("off", True)
        assert there["woff"][0] == "on"


def test_a_skill_only_the_chats_project_has_is_off_in_a_picked_project(page):  # noqa: F811
    """Round 5, Lantern: atlas's own skill was in atlas's chat; website does not load it, so with
    website picked it is not on the page, as in its Library."""
    home = page.home
    atlas = _add_project(home, "work/atlas", {})
    _skill(home, "work/atlas/.claude/skills", "atlasonly")
    _skill(home, ".claude/skills", "shared")
    listed = ["atlasonly", "shared"]
    content = "\n".join(f"- {n}: The {n} skill." for n in listed)
    entry = list_entry(listed, content, folder=str(atlas), at="2026-11-06T12:00:00Z")
    write_chat(home, "atlas", "chat", [entry, assistant("claude-opus-5-5")], 100_000)
    page.post("/api/rescan", headers={"Origin": "http://127.0.0.1:47800", "X-Tool-Request": "1"})

    def states(project: str) -> dict:
        query = f"?project={Project(project, True).id}"
        cards = page.get(f"/api/context{query}").json()["clients"]
        [claude] = [c for c in cards if c["client"] == "claude_code"]
        return {s["name"]: s["state"] for s in claude["skills"] if s["name"] in listed}

    assert states(str(atlas)) == {"atlasonly": "on", "shared": "on"}
    # Not on website's page, as in its Library; off in its estimate.
    assert states(str(home / "work/website")) == {"shared": "on"}


def test_a_picked_projects_own_copy_of_an_off_skill_is_off_as_in_the_library(page):  # noqa: F811
    """Round 5, Lantern: dup was listed in atlas's chat and is off for the user since; website has
    its own dup. The user's copy wins over a project's and `skillOverrides` goes by name, so
    website loads neither (as its Library says): with website picked, dup is off too."""
    home = page.home
    atlas = _add_project(home, "work/atlas", {})
    _skill(home, ".claude/skills", "dup")
    _skill(home, "work/website/.claude/skills", "dup")
    content = "- dup: The dup skill."
    entry = list_entry(["dup"], content, folder=str(atlas), at="2026-11-06T12:00:00Z")
    write_chat(home, "atlas", "chat", [entry, assistant("claude-opus-5-5")], 100_000)
    settings = home / ".claude/settings.json"
    user = json.loads(settings.read_text())
    settings.write_text(json.dumps({**user, "skillOverrides": {"dup": "off"}}))
    page.post("/api/rescan", headers={"Origin": "http://127.0.0.1:47800", "X-Tool-Request": "1"})

    def state(project: str) -> str:
        cards = page.get(f"/api/context?project={Project(project, True).id}").json()["clients"]
        [claude] = [c for c in cards if c["client"] == "claude_code"]
        return next(s["state"] for s in claude["skills"] if s["name"] == "dup")

    assert state(str(atlas)) == "off"
    assert state(str(home / "work/website")) == "off"
    # The function the Library reads loads no dup in website either.
    from kitden.views.effective import effective_view
    from kitden.views.inventory import build_inventory

    view = effective_view(build_inventory(home), "claude_code", str(home / "work/website"))
    assert not [i for i in view.items if i.name == "dup"]


def test_the_page_says_a_picked_project_has_no_chat_of_its_own(page):  # noqa: F811
    """Plan 01 B3: the chat shown is another folder's, so the page says so before the verdict, by
    the folder's name only. The project's own chat, All projects, and `kitden show context` (the
    scan and MCP read the same cards) say nothing new."""
    from kitden.views.answers import context_answer, read_setup

    home = page.home
    atlas = _add_project(home, "work/atlas", {})
    _skill(home, ".claude/skills", "alpha")
    entry = list_entry(["alpha"], "- alpha: The alpha skill.", folder=str(atlas))
    write_chat(home, "atlas", "chat", [entry, assistant("claude-opus-5-5")], 100)
    page.post("/api/rescan", headers={"Origin": "http://127.0.0.1:47800", "X-Tool-Request": "1"})

    def claude(project=None):
        query = f"?project={Project(str(project), True).id}" if project else ""
        cards = page.get(f"/api/context{query}").json()["clients"]
        return next(c for c in cards if c["client"] == "claude_code")

    said = claude(home / "work/website")
    assert said["elsewhere"] == "No chat in this project yet. This chat was in atlas."
    assert str(home) not in said["elsewhere"]
    assert "elsewhere" not in claude(atlas)
    assert "elsewhere" not in claude()
    shown = context_answer(read_setup(home), home, str(home / "work/website"), anywhere=True)
    assert all("elsewhere" not in c for c in shown["clients"])
