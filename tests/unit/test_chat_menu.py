"""The chat menu's rows: the default chat first, then a client's other recent chats, newest first
(chat-choice step 2). `/api/chats` reads them only when the menu opens."""

import json

import pytest

from kitden.model import Project
from tests.unit.test_context_codex_log import meta, skills, write_log
from tests.unit.test_demo_mode import demo_page, scan_done, until
from tests.unit.test_picked_chat import AGENTS, chat, setup
from tests.unit.test_true_removals import page  # noqa: F401 - fixture


@pytest.fixture(scope="module")
def medium(tmp_path_factory):
    with demo_page(tmp_path_factory.mktemp("medium")) as got:
        until(lambda: scan_done(got))
        yield got


def rows(page, client="claude_code", project=None):  # noqa: F811
    query = f"&project={project}" if project else ""
    got = page.get(f"/api/chats?client={client}{query}")
    assert got.status_code == 200, got.text
    return got.json()["chats"]


def test_the_menu_on_the_medium_sample(medium):
    got = rows(medium)
    assert len(got) == 11
    assert got[0] == {
        "id": "3f6c2a1e-5b7d-4c8e-9a0b-1d2e3f4a5b6c",
        "label": "Oct 1 · Sonnet 4.6 · atlas",
        "sub": "you wrote here last",
        "kind": "you",
        "default": True,
    }
    assert not any(row["default"] for row in got[1:])
    assert {row["kind"] for row in got} == {"you", "agent", "scheduled", "sdk"}
    assert len({row["id"] for row in got}) == 11
    # Newest first, by the day in the label.
    days = [int(row["label"].split(" · ")[0].split()[1]) for row in got[1:]]
    assert days == sorted(days, reverse=True)
    assert got[1]["label"].startswith("Sep ")
    subs = {row["kind"]: row["sub"] for row in got[1:]}
    assert subs == {
        "you": None,
        "agent": "started by an agent",
        "scheduled": "a scheduled task",
        "sdk": "run by a script",
    }
    sidechain = medium.home / ".claude/projects/-sample-work-atlas"
    side = [p.stem for p in sidechain.glob("*.jsonl") if '"isSidechain": true' in p.read_text()]
    assert side
    assert not {row["id"] for row in got} & set(side)


def test_a_picked_project_lists_only_its_chats(medium):
    projects = medium.get("/api/projects").json()
    atlas = next(p["id"] for p in projects if p["path"].endswith("/atlas"))
    got = rows(medium, project=atlas)
    assert got[0]["default"] is True
    assert all(row["label"].endswith(" · atlas") for row in got)


def test_rows_hold_no_path(medium):
    for client in ("claude_code", "codex"):
        for row in rows(medium, client):
            for value in row.values():
                assert "/" not in str(value)
                assert str(medium.home) not in str(value)


def test_codex_rows_say_run_by_a_script(medium):
    got = rows(medium, "codex")
    assert got[0]["default"] is True
    assert got[0]["sub"] == "you wrote here last"
    assert got[0]["label"] == "Oct 1 · gpt-6-astra · atlas"
    assert {row["sub"] for row in got[1:]} == {None, "run by a script"}
    assert len(got) == 6


def test_cursor_has_no_menu(medium):
    got = medium.get("/api/chats?client=cursor")
    assert got.status_code == 422
    assert got.json()["detail"] == "Kitden lists chats of Claude Code and Codex only."
    assert medium.get("/api/chats").status_code == 422


def test_a_default_that_is_not_yours_says_last_chat_here(page):  # noqa: F811
    home, atlas = setup(page, yours=False)
    chat(home, atlas, "older", "2026-11-20T12:00:00Z", "scheduled")
    project = Project(str(atlas), True).id
    got = rows(page, project=project)
    assert [(r["id"], r["sub"], r["default"]) for r in got] == [
        ("agentchat", "last chat here · started by an agent", True),
        ("older", "a scheduled task", False),
    ]
    assert got[0]["label"] == "Nov 27 · Opus 5.5 · atlas"


def test_a_client_with_no_chat_has_no_rows(page):  # noqa: F811
    assert rows(page) == []
    assert rows(page, "codex") == []
    write_log(page.home / ".codex", "x", [meta(), skills(at=AGENTS)], 100)
    assert [r["id"] for r in rows(page, "codex")] == ["rollout-x"]
    assert json.dumps(rows(page, "codex")).count("rollout-x") == 1
