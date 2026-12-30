"""Adding a skill from the Library: the fewest copies, one review, verify, Undo."""

import json
import logging
import os
import threading

import pytest
from starlette.testclient import TestClient

from kitden import discovery
from kitden.changes.client_cli import CommandResult
from kitden.changes.copy_folder import digest
from kitden.changes.engine import Engine
from kitden.clients.choice import set_client
from kitden.clients.codex import CodexAdapter
from kitden.clients.cursor import REACTIVE_KEY
from kitden.discovery import KIT_AGAIN, Discovery, row_key
from kitden.kits import KitSkill
from kitden.views.inventory import build_inventory
from kitden.views.kit_sources import (
    NAME_TAKEN,
    READERS_UNKNOWN,
    TARGET_UNKNOWN,
    TARGET_UNREAD,
    recorded_origins,
)
from kitden.views.words import KIT_REASON, KIT_STATUS
from kitden.web import app as app_module
from kitden.web.app import KIT_PLACE, KIT_READERS, State, create_app
from tests.conftest import make_home, write_cursor_fixture_state
from tests.unit.test_api_kits import (
    KIT_FILES,
    compare,
    kit_page,
    kit_text,
    make_kit_home,
    ordinal,
    outside_kitden,
    project_id,
    resolve,
    skill_row,
)
from tests.unit.test_discovery import KIT_REPO, NEWER, SHA
from tests.unit.test_kit_sources import (
    edit_json,
    found,
    locked,
    needs_limits,
    third_party,
    write_skill,
)
from tests.unit.test_skills_catalog import (
    GLEAN,
    PLUGIN,
    add_cursor_plugin,
    add_skills_marketplace,
    install_in_cursor,
)

ORIGIN = "http://127.0.0.1:47800"
POST = {"Origin": ORIGIN, "X-Tool-Request": "1"}
TIDY = f"tidy@{PLUGIN}"


def _no_run(command, cwd):
    return CommandResult(1, "a skill copy runs no command")


def _client(tmp_path, monkeypatch, third_party=True):
    home = make_home(tmp_path, "claude_code/2.1.283", "codex/0.159.2", "cursor/3.21.16")
    flags = {} if third_party else {REACTIVE_KEY: {"thirdPartyExtensibilityEnabled": False}}
    write_cursor_fixture_state(home, flags)
    add_skills_marketplace(home)
    app = create_app(lambda: build_inventory(home), token="tok", port=47800, home=home, run=_no_run)
    c = TestClient(app, base_url=ORIGIN, follow_redirects=False)
    c.__enter__()
    c.get("/?token=tok")
    c.home = home
    return c


@pytest.fixture
def client(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    yield c
    c.__exit__(None, None, None)


@pytest.fixture
def strict_cursor(tmp_path, monkeypatch):
    """Cursor with Include Third-Party Plugins off: it reads only its own folders."""
    c = _client(tmp_path, monkeypatch, third_party=False)
    yield c
    c.__exit__(None, None, None)


def _preview(client, skill, clients):
    body = {
        "action": "skill.install",
        "targets": [{"client": c} for c in clients],
        "params": {"skill": skill},
    }
    return client.post("/api/changes/preview", json=body, headers=POST)


def _targets(change):
    return [(s["client"], s["path"].split("/home/")[1], s["reaches"]) for s in change["steps"]]


def test_one_client_gets_one_copy_in_its_own_folder(client):
    for chosen, where, reaches in (
        (["claude_code"], ".claude/skills/tidy", ["claude_code", "cursor"]),
        (["codex"], ".agents/skills/tidy", ["codex", "cursor"]),
        (["cursor"], ".cursor/skills/tidy", ["cursor"]),
    ):
        change = _preview(client, TIDY, chosen).json()
        assert _targets(change) == [(chosen[0], where, reaches)], chosen
        assert change["steps"][0]["diff"].splitlines() == [
            "+SKILL.md",
            "+references/rules.md",
            "+scripts/check",
            "+scripts/run.sh",
        ]
        assert change["steps"][0]["command"] is None
        client.post(f"/api/changes/{change['id']}/cancel", headers=POST)


def test_codex_and_cursor_share_one_copy(client):
    change = _preview(client, TIDY, ["codex", "cursor"]).json()
    assert _targets(change) == [("codex", ".agents/skills/tidy", ["codex", "cursor"])]
    assert change["after"] == [
        {"client": "codex", "state": "on", "word": "On"},
        {"client": "cursor", "state": "on", "word": "On"},
    ]


def test_cursor_reads_claude_codes_folder_so_two_copies_make_it_load_twice(client):
    one = _preview(client, TIDY, ["claude_code", "cursor"]).json()
    assert _targets(one) == [("claude_code", ".claude/skills/tidy", ["claude_code", "cursor"])]
    assert [e["word"] for e in one["after"]] == ["On", "On"]
    client.post(f"/api/changes/{one['id']}/cancel", headers=POST)

    both = _preview(client, TIDY, ["claude_code", "codex"]).json()
    assert [t[1] for t in _targets(both)] == [".claude/skills/tidy", ".agents/skills/tidy"]
    cursor = next(e for e in both["after"] if e["client"] == "cursor")
    assert cursor["word"] == "Loads twice"
    assert cursor["note"] == (
        "Cursor reads two folders that hold this skill, so it loads the skill twice."
    )
    assert "note" not in next(e for e in both["after"] if e["client"] == "codex")


def test_with_third_party_off_cursor_gets_its_own_copy(strict_cursor):
    change = _preview(strict_cursor, TIDY, ["claude_code", "cursor"]).json()
    assert _targets(change) == [
        ("claude_code", ".claude/skills/tidy", ["claude_code"]),
        ("cursor", ".cursor/skills/tidy", ["cursor"]),
    ]
    assert [e["word"] for e in change["after"]] == ["On", "On"]


def test_a_skill_that_needs_its_plugin_is_refused(client):
    answer = _preview(client, f"rooted@{PLUGIN}", ["claude_code"])
    assert answer.status_code == 422
    assert answer.json()["detail"] == (
        "This skill needs the rest of its plugin. Add the plugin instead."
    )


def test_a_search_offers_no_add_to_the_desktop_code_tab(client, monkeypatch):
    # The Code tab loads what Claude Code loads: an add goes to Claude Code.
    monkeypatch.setattr(discovery, "read_json", lambda url: {"skills": []})
    assert "claude_desktop_code_tab" in {c["id"] for c in client.get("/api/clients").json()}
    body = {"source": "skills.sh", "query": "test", "kind": "skill"}
    answer = client.post("/api/discovery/search", json=body, headers=POST)
    assert answer.status_code == 200, answer.text
    assert answer.json()["clients"] == ["claude_code", "codex", "cursor"]


def test_a_refusal_names_the_desktop_code_tab_in_words(client):
    # It loads Claude Code's skills and takes no copy of its own.
    answer = _preview(client, "brandkit@skills", ["claude_desktop_code_tab"])
    assert answer.status_code == 422
    assert answer.json()["detail"] == "Claude Desktop (Code tab) cannot get brandkit"


def test_a_client_that_has_the_skill_is_refused(client):
    answer = _preview(client, "brandkit@skills", ["claude_code"])
    assert answer.status_code == 422
    assert "Claude Code already has brandkit" in answer.json()["detail"]
    # Cursor loads it from Claude Code's folder already.
    answer = _preview(client, "brandkit@skills", ["cursor"])
    assert answer.status_code == 422
    assert "Cursor already has brandkit" in answer.json()["detail"]
    assert _preview(client, "nothing@nowhere", ["codex"]).status_code == 422


def test_apply_copies_then_undo_removes_and_a_changed_copy_stays(client):
    home = client.home
    source = (
        home / ".claude/plugins/marketplaces/claude-plugins-official/plugins/toolbox/skills/tidy"
    )
    change = _preview(client, TIDY, ["claude_code", "codex"]).json()
    assert not (home / ".claude/skills/tidy").exists()

    applied = client.post(f"/api/changes/{change['id']}/apply", headers=POST).json()
    assert applied["state"] == "verified", applied.get("error")
    for folder in (home / ".claude/skills/tidy", home / ".agents/skills/tidy"):
        assert digest(folder) == digest(source)
    offers = client.get("/api/library-offers").json()["offers"]
    tidy = next(r for r in offers if r["kind"] == "skill" and r["id"] == TIDY)
    assert tidy["installed"] == ["claude_code", "codex", "cursor"]
    assert tidy["routes"] == {}

    undone = client.post(f"/api/changes/{change['id']}/undo", headers=POST).json()
    assert undone["state"] == "undone", undone.get("error")
    assert not (home / ".claude/skills/tidy").exists()
    assert not (home / ".agents/skills/tidy").exists()
    assert source.is_dir()

    change = _preview(client, TIDY, ["codex"]).json()
    assert (
        client.post(f"/api/changes/{change['id']}/apply", headers=POST).json()["state"]
        == "verified"
    )
    (home / ".agents/skills/tidy/SKILL.md").write_text("my notes\n")
    blocked = client.post(f"/api/changes/{change['id']}/undo", headers=POST)
    assert blocked.status_code == 409
    assert blocked.json()["state"] == "undo_blocked"
    assert "changed after the change was applied" in blocked.json()["error"]
    assert (home / ".agents/skills/tidy/SKILL.md").read_text() == "my notes\n"


def test_a_copied_skill_is_a_change_on_the_changes_page(client):
    change = _preview(client, TIDY, ["cursor"]).json()
    client.post(f"/api/changes/{change['id']}/apply", headers=POST)
    entry = client.get("/api/changes").json()[0]
    assert (entry["title_parts"]["action"], entry["state"]) == ("skill.install", "verified")
    assert entry["title_parts"]["steps"][0]["reaches"] == ["cursor"]
    assert entry["technical"]["paths"][0].endswith(".cursor/skills/tidy")


# Add skills: a plugin's self-contained skills, copied into one client in one change -------

BRAINSTORMING = f"brainstorming@{PLUGIN}"
LEFT_OUT = [
    {"name": "reaching", "why": "needs the rest of the plugin"},
    {"name": "rooted", "why": "needs the rest of the plugin"},
]


def _add_skills(client, clients, plugin=PLUGIN):
    body = {
        "action": "plugin.skills",
        "targets": [{"client": c} for c in clients],
        "params": {"plugin": plugin},
    }
    return client.post("/api/changes/preview", json=body, headers=POST)


def _apply(client, change):
    return client.post(f"/api/changes/{change['id']}/apply", headers=POST).json()


def test_add_skills_is_one_change_that_undo_removes_whole(client):
    home = client.home
    change = _add_skills(client, ["codex"]).json()
    assert [(s["client"], s["name"]) for s in change["steps"]] == [
        ("codex", "brainstorming"),
        ("codex", "tidy"),
    ]
    assert change["left_out"] == LEFT_OUT
    # Claude Code loads a skill named brainstorming from the superpowers plugin already. Cursor
    # loads it from there too, and reads the shared folder the copies go to.
    assert change["after"] == [
        {"client": "claude_code", "state": "on", "word": "On"},
        {"client": "codex", "state": "on", "word": "On"},
        {
            "client": "cursor",
            "state": "on",
            "word": "Loads twice",
            "note": "Cursor would load brainstorming twice, from two folders.",
        },
    ]
    assert not (home / ".agents/skills/tidy").exists()

    assert _apply(client, change)["state"] == "verified"
    for name in ("brainstorming", "tidy"):
        assert (home / ".agents/skills" / name / "SKILL.md").is_file()
    # The same plugin has nothing left to add there.
    again = _add_skills(client, ["codex"])
    assert again.status_code == 422
    assert again.json()["detail"] == "Codex has every skill in toolbox it can use"

    undone = client.post(f"/api/changes/{change['id']}/undo", headers=POST).json()
    assert undone["state"] == "undone", undone.get("error")
    assert not (home / ".agents/skills/tidy").exists()
    assert not (home / ".agents/skills/brainstorming").exists()
    entry = client.get("/api/changes").json()[0]
    assert (entry["title_parts"]["action"], entry["state"]) == ("plugin.skills", "undone")


def test_add_skills_skips_what_the_client_has_and_undo_leaves_that_alone(client):
    home = client.home
    earlier = _preview(client, BRAINSTORMING, ["codex"]).json()
    assert _apply(client, earlier)["state"] == "verified"
    kept = digest(home / ".agents/skills/brainstorming")

    change = _add_skills(client, ["codex"]).json()
    assert [s["name"] for s in change["steps"]] == ["tidy"]
    assert change["steps"][0]["reaches"] == ["codex", "cursor"]
    assert change["left_out"] == [
        {"name": "brainstorming", "why": "Codex already has it"},
        *LEFT_OUT,
    ]
    assert change["after"] == [
        {"client": "codex", "state": "on", "word": "On"},
        {"client": "cursor", "state": "on", "word": "On"},
    ]
    assert _apply(client, change)["state"] == "verified"
    assert (home / ".agents/skills/tidy/SKILL.md").is_file()

    undone = client.post(f"/api/changes/{change['id']}/undo", headers=POST).json()
    assert undone["state"] == "undone", undone.get("error")
    assert not (home / ".agents/skills/tidy").exists()
    assert digest(home / ".agents/skills/brainstorming") == kept


def test_add_skills_says_when_a_client_would_load_a_skill_twice(client):
    # Cursor already reads Codex's copy of tidy; Claude Code's folder would be a second one.
    assert _apply(client, _preview(client, TIDY, ["codex"]).json())["state"] == "verified"
    change = _add_skills(client, ["claude_code"]).json()
    assert [s["name"] for s in change["steps"]] == ["tidy"]
    cursor = next(e for e in change["after"] if e["client"] == "cursor")
    assert cursor["word"] == "Loads twice"
    assert cursor["note"] == (
        "Cursor reads two folders that hold this skill, so it loads the skill twice."
    )


def test_add_skills_leaves_out_a_skill_the_client_loads_from_another_plugin(client):
    # Claude Code loads brainstorming from the superpowers plugin, so it takes no copy of it.
    change = _add_skills(client, ["claude_code"]).json()
    assert [s["name"] for s in change["steps"]] == ["tidy"]
    assert change["left_out"] == [
        {"name": "brainstorming", "why": "Claude Code already has it"},
        *LEFT_OUT,
    ]
    assert change["after"] == [
        {"client": "claude_code", "state": "on", "word": "On"},
        {"client": "cursor", "state": "on", "word": "On"},
    ]


def test_add_skills_from_a_cursor_plugin_says_cursor_loads_them_twice(client):
    # Cursor has glean (skills a and b) and reads Claude Code's folder too.
    add_cursor_plugin(client.home)
    install_in_cursor(client.home, GLEAN)
    client.post("/api/rescan", headers=POST)
    change = _add_skills(client, ["claude_code"], GLEAN).json()
    assert [(s["name"], s["reaches"]) for s in change["steps"]] == [
        ("a", ["claude_code", "cursor"]),
        ("b", ["claude_code", "cursor"]),
    ]
    assert change["after"] == [
        {"client": "claude_code", "state": "on", "word": "On"},
        {
            "client": "cursor",
            "state": "on",
            "word": "Loads twice",
            "note": "Cursor would load a, b twice, from two folders.",
        },
    ]
    # One skill copied on its own: the same.
    one = _preview(client, f"a@{GLEAN}", ["claude_code"]).json()
    assert one["after"][1]["word"] == "Loads twice"


def test_add_skills_leaves_nothing_out_when_every_skill_is_copied(client):
    change = _add_skills(client, ["codex"], "superpowers@claude-plugins-official").json()
    assert [s["name"] for s in change["steps"]] == ["brainstorming"]
    assert change["left_out"] == []
    # Only this action says what it leaves out.
    assert "left_out" not in _preview(client, TIDY, ["codex"]).json()


def test_add_skills_needs_one_client_and_a_plugin_with_skills(client):
    both = _add_skills(client, ["codex", "cursor"])
    assert (both.status_code, both.json()["detail"]) == (422, "Choose one client.")
    none = _add_skills(client, [])
    assert (none.status_code, none.json()["detail"]) == (422, "Choose one client.")
    unknown = _add_skills(client, ["codex"], "nothing@nowhere")
    assert unknown.status_code == 422
    assert unknown.json()["detail"] == "This plugin has no skills on this computer."


def test_a_folder_that_appears_just_before_the_copy_is_left_alone(client, monkeypatch):
    import kitden.changes.engine as engine

    home = client.home
    real_copy = engine.copy_folder

    def someone_else_first(source, target):
        # Between the check and the copy, another program makes the tidy folder.
        if target.endswith("/tidy"):
            mine = home / ".agents/skills/tidy"
            mine.mkdir(parents=True)
            (mine / "notes.md").write_text("mine\n")
        real_copy(source, target)

    monkeypatch.setattr(engine, "copy_folder", someone_else_first)
    change = _add_skills(client, ["codex"]).json()
    assert [s["name"] for s in change["steps"]] == ["brainstorming", "tidy"]
    applied = _apply(client, change)
    assert applied["state"] == "restored", applied
    # The copy Kitden made is taken back; the folder it did not make stays as it was.
    assert not (home / ".agents/skills/brainstorming").exists()
    assert (home / ".agents/skills/tidy/notes.md").read_text() == "mine\n"


def test_add_skills_counts_each_skills_copies_in_the_note(client):
    """Cursor has a in its own folder and ~/.agents/skills, b in its own: copying both into
    Claude Code's folder makes a load 3 times and b twice. The word and the note agree."""
    add_cursor_plugin(client.home)
    for folder, name in ((".cursor/skills", "a"), (".agents/skills", "a"), (".cursor/skills", "b")):
        skill = client.home / folder / name / "SKILL.md"
        skill.parent.mkdir(parents=True, exist_ok=True)
        skill.write_text(f"---\nname: {name}\ndescription: The {name} skill.\n---\n")
    client.post("/api/rescan", headers=POST)
    change = _add_skills(client, ["claude_code"], GLEAN).json()
    cursor = next(e for e in change["after"] if e["client"] == "cursor")
    assert cursor["word"] == "Loads 3 times"
    assert cursor["note"] == "Cursor would load a 3 times and b twice."


# --- A skill from a Kit: one project only, through the same preview, Apply and Undo -----------


@pytest.fixture
def kit_home(tmp_path, monkeypatch):
    return make_kit_home(tmp_path, monkeypatch)


def _kit_add(page, key, project, client="codex", **more):
    params = {"discovery": key, **({} if project is None else {"project": project}), **more}
    body = {"action": "skill.install", "targets": [{"client": client}], "params": params}
    return page.post("/api/changes/preview", json=body, headers=POST)


def _kit_row(key, project, row_id="r1", client="codex"):
    params = {"discovery": key, **({} if project is None else {"project": project})}
    return {
        "id": row_id,
        "kind": "skill.install",
        "title": "Add tidy",
        "targets": [{"client": client}],
        "params": params,
    }


def _checked(page, name="tidy", project=None, client="codex"):
    text = kit_text(skill_row(name))
    (row,) = resolve(page, text, [1], client=client, project=project).json()["rows"]
    assert "id" in row, row
    return row["id"]


def _do(page, change_id, verb):
    return page.post(f"/api/changes/{change_id}/{verb}", headers=POST).json()


def _tree(folder):
    return {
        p.relative_to(folder).as_posix(): p.read_text() for p in folder.rglob("*") if p.is_file()
    }


TIDY_FILES = {"SKILL.md": KIT_FILES["skills/tidy/SKILL.md"], "notes.md": "More.\n"}


def test_a_kit_skill_goes_into_its_project_only_and_undo_restores_the_tree(kit_home):
    before = outside_kitden(kit_home.home)
    added = kit_home.project / ".agents/skills/tidy"
    with kit_page(kit_home) as page:
        project = project_id(kit_home.home, kit_home.project)
        change = _kit_add(page, _checked(page), project).json()
        assert change["target"] == {
            "scope": "project",
            "project": str(kit_home.project),
            "others_unchanged": change["target"]["others_unchanged"],
        }
        (step,) = change["steps"]
        # The folder resolve showed, and who else reads it, as every add names them.
        assert (step["path"], step["reaches"]) == (str(added), ["codex", "cursor"])
        assert step["diff"].splitlines() == ["+SKILL.md", "+notes.md"]
        assert not added.exists()
        assert _do(page, change["id"], "apply")["state"] == "verified"
        assert _tree(added) == TIDY_FILES
        after = outside_kitden(kit_home.home)
        changed = {p for p in set(before) | set(after) if before.get(p) != after.get(p)}
        assert changed == {str(added), *(str(added / name) for name in TIDY_FILES)}
        assert _do(page, change["id"], "undo")["state"] == "undone"
    assert outside_kitden(kit_home.home) == before


def test_a_kit_skill_without_its_project_is_refused_everywhere(kit_home):
    with kit_page(kit_home) as page:
        key = _checked(page)
        for project in (None, ""):
            made = _kit_add(page, key, project)
            assert (made.status_code, made.json()) == (422, {"detail": "Choose a project."})
            batch = {"requests": [_kit_row(key, project)]}
            for route in ("/api/batch/check", "/api/batch/preview"):
                made = page.post(route, json=batch, headers=POST)
                assert made.json()["reason" if route.endswith("check") else "detail"] == (
                    "Choose a project."
                )
    assert not (kit_home.home / ".agents/skills/tidy").exists()


def test_a_kit_id_works_only_for_its_own_project_and_client(kit_home):
    with kit_page(kit_home) as page:
        key = _checked(page)
        other = project_id(kit_home.home, kit_home.home / "work/website")
        project = project_id(kit_home.home, kit_home.project)
        assert _kit_add(page, key, other).json() == {"detail": KIT_AGAIN}
        assert _kit_add(page, key, project, client="cursor").json() == {"detail": KIT_AGAIN}
        assert _kit_add(page, key, project, client="claude_code").json() == {"detail": KIT_AGAIN}
        body = {
            "action": "skill.install",
            "targets": [{"client": "codex"}, {"client": "cursor"}],
            "params": {"discovery": key, "project": project},
        }
        made = page.post("/api/changes/preview", json=body, headers=POST)
        assert made.json() == {"detail": "Choose one client."}
        # Without the Kit prefix it is no catalog result either.
        assert _kit_add(page, key.removeprefix("kit-"), project).json() == {
            "detail": "Search this source again before adding the item."
        }


def test_a_catalog_id_in_its_place_is_an_ordinary_catalog_add(kit_home):
    source = Discovery(kit_home.home)
    row = {"kind": "skill", "name": "tidy", "repo": KIT_REPO, "commit": SHA, "path": "skills/tidy"}
    key = row_key(row)
    (source.root / "results").mkdir(parents=True)
    (source.root / "results" / f"{key}.json").write_text(json.dumps({**row, "id": key}))
    with kit_page(kit_home) as page:
        _checked(page)
        change = _kit_add(page, key, None).json()
    # As today: with no project, a catalog add is for all projects.
    assert change["target"]["scope"] == "all"
    assert change["steps"][0]["path"] == str(kit_home.home / ".agents/skills/tidy")


def test_a_copy_changed_after_its_check_is_refused_and_nothing_is_staged(kit_home):
    with kit_page(kit_home) as page:
        key = _checked(page)
        cache = Discovery(kit_home.home).cached(KIT_REPO, SHA, "skills/tidy")
        (cache / "notes.md").write_text("Changed.\n")
        made = _kit_add(page, key, project_id(kit_home.home, kit_home.project))
    assert made.json() == {"detail": KIT_AGAIN}
    assert not (Discovery(kit_home.home).root / "skills").exists()


def test_a_kit_copy_changed_before_apply_is_stale_and_nothing_is_written(kit_home):
    added = kit_home.project / ".agents/skills/tidy"
    with kit_page(kit_home) as page:
        key = _checked(page)
        change = _kit_add(page, key, project_id(kit_home.home, kit_home.project)).json()
        prepared = Discovery(kit_home.home).root / "skills" / key / "tidy"
        (prepared / "notes.md").write_text("Changed after the review.\n")
        assert _do(page, change["id"], "apply")["state"] == "stale"
    assert not added.exists()


def test_a_kit_copy_that_differs_from_the_check_is_never_previewed(kit_home):
    with kit_page(kit_home) as page:
        key = _checked(page)
        prepared = Discovery(kit_home.home).root / "skills" / key / "tidy"
        write_skill(prepared, {**TIDY_FILES, "extra.md": "Not checked.\n"})
        change = _kit_add(page, key, project_id(kit_home.home, kit_home.project)).json()
        # Made again from the checked copy: the review lists the checked files only.
        assert change["steps"][0]["diff"].splitlines() == ["+SKILL.md", "+notes.md"]
        assert _tree(prepared) == TIDY_FILES


def test_the_engine_refuses_a_copy_other_than_the_checked_one(kit_home, monkeypatch):
    from kitden.discovery import Discovery as Real

    def unchecked(self, record):
        folder = self.root / "skills" / "other" / record.name
        write_skill(folder, {**TIDY_FILES, "extra.md": "Not checked.\n"})
        return folder

    with kit_page(kit_home) as page:
        key = _checked(page)
        monkeypatch.setattr(Real, "kit_copy", unchecked)
        made = _kit_add(page, key, project_id(kit_home.home, kit_home.project))
    assert made.status_code == 422
    assert made.json()["detail"].endswith("changed since its source was checked")


def test_a_folder_made_before_apply_is_never_overwritten(kit_home):
    added = kit_home.project / ".agents/skills/tidy"
    with kit_page(kit_home) as page:
        key = _checked(page)
        change = _kit_add(page, key, project_id(kit_home.home, kit_home.project)).json()
        write_skill(added, {"SKILL.md": "Mine.\n"})
        # Apply reads the setup again and finds the folder's skill (the engine's own check is
        # behind this one).
        made = page.post(f"/api/changes/{change['id']}/apply", headers=POST)
        assert (made.status_code, made.json()) == (409, {"detail": NAME_TAKEN})
    assert _tree(added) == {"SKILL.md": "Mine.\n"}


def test_a_later_edit_blocks_undo_and_stays(kit_home):
    added = kit_home.project / ".agents/skills/tidy"
    with kit_page(kit_home) as page:
        key = _checked(page)
        change = _kit_add(page, key, project_id(kit_home.home, kit_home.project)).json()
        assert _do(page, change["id"], "apply")["state"] == "verified"
        (added / "notes.md").write_text("My own notes.\n")
        assert _do(page, change["id"], "undo")["state"] == "undo_blocked"
    assert (added / "notes.md").read_text() == "My own notes.\n"


def test_after_apply_the_kit_row_is_here_and_not_offered_again(kit_home):
    text = kit_text(skill_row("tidy"))
    with kit_page(kit_home) as page:
        key = _checked(page)
        change = _kit_add(page, key, project_id(kit_home.home, kit_home.project)).json()
        assert _do(page, change["id"], "apply")["state"] == "verified"
        page.post("/api/rescan", headers=POST)
        (row,) = compare(page, text).json()["rows"]
        assert (row["status"], row["reason"]) == (KIT_STATUS["here"], KIT_REASON["here"])
        assert resolve(page, text, [1]).json()["rows"] == [
            {"ordinal": 1, "name": "tidy", "reason": KIT_STATUS["here"]}
        ]
    # After a restart too: the record is gone, the history still proves the source.
    with kit_page(kit_home) as page:
        (row,) = compare(page, text).json()["rows"]
        assert row["status"] == KIT_STATUS["here"]
        # Another commit of the same name is not this public version.
        other = kit_text(skill_row("tidy", commit=NEWER))
        assert compare(page, other).json()["rows"][0]["status"] != KIT_STATUS["here"]


def test_after_a_restart_an_old_kit_id_is_refused(kit_home):
    with kit_page(kit_home) as page:
        key = _checked(page)
    with kit_page(kit_home) as page:
        made = _kit_add(page, key, project_id(kit_home.home, kit_home.project))
    assert made.json() == {"detail": KIT_AGAIN}


def test_unknown_readers_at_preview_are_refused(kit_home):
    with kit_page(kit_home) as page:
        key = _checked(page)
        set_client(kit_home.home, "cursor", on=False)
        page.post("/api/rescan", headers=POST)
        made = _kit_add(page, key, project_id(kit_home.home, kit_home.project))
    assert made.json() == {"detail": READERS_UNKNOWN}


def test_a_project_codex_stops_trusting_is_refused_never_added_for_all(kit_home):
    config = kit_home.home / ".codex/config.toml"
    with kit_page(kit_home) as page:
        key = _checked(page)
        trusted = f'[projects."{kit_home.project}"]\ntrust_level = "trusted"'
        text = config.read_text()
        assert trusted in text
        config.write_text(text.replace(trusted, trusted.replace('"trusted"', '"untrusted"')))
        page.post("/api/rescan", headers=POST)
        made = _kit_add(page, key, project_id(kit_home.home, kit_home.project))
    assert made.json() == {
        "detail": "Codex does not trust api yet, so it would not load the skill there."
    }
    assert not (kit_home.home / ".agents/skills/tidy").exists()


def test_nothing_of_the_kit_or_the_setup_leaks(kit_home, caplog):
    caplog.set_level(logging.DEBUG)
    secret = "zq-kit-private-9"
    local = "zq-local-private-9"
    write_skill(kit_home.home / ".codex/skills" / local, {"SKILL.md": f"---\nname: {local}\n---\n"})
    text = kit_text(skill_row("tidy"), KitSkill(secret, f"{secret}/x", SHA, f"{secret}/s"))
    answers = []
    with kit_page(kit_home) as page:
        project = project_id(kit_home.home, kit_home.project)
        made = resolve(page, text, [ordinal(text, "tidy")])
        answers.append(made.text)
        key = made.json()["rows"][0]["id"]
        change = _kit_add(page, key, project)
        answers.append(change.text)
        answers.append(json.dumps(_do(page, change.json()["id"], "apply")))
        answers.append(page.get("/api/changes", headers=POST).text)
        answers.append(json.dumps(_do(page, change.json()["id"], "undo")))
        answers.append(_kit_add(page, "kit-" + "0" * 24, project).text)
    shown = "\n".join(answers) + caplog.text
    assert secret not in shown and local not in shown and text not in shown
    # Nothing of the Kit is written: not the text, not a row that was not picked.
    for path in kit_home.home.rglob("*"):
        if path.is_file() and not path.is_symlink():
            data = path.read_bytes()
            assert secret.encode() not in data and text.encode() not in data, path


def test_undo_leaves_only_the_skills_folder_the_add_made(kit_home):
    # The project has no Claude Code skills folder yet. Apply makes it; Undo removes the copy
    # and, as for every add (copy_folder makes the parent, Undo removes the copy only), leaves
    # the empty folder.
    skills = kit_home.project / ".claude/skills"
    assert not skills.exists()
    before = outside_kitden(kit_home.home)
    with kit_page(kit_home) as page:
        key = _checked(page, client="claude_code")
        project = project_id(kit_home.home, kit_home.project)
        change = _kit_add(page, key, project, client="claude_code").json()
        assert _do(page, change["id"], "apply")["state"] == "verified"
        assert _do(page, change["id"], "undo")["state"] == "undone"
    after = outside_kitden(kit_home.home)
    changed = {p for p in set(before) | set(after) if before.get(p) != after.get(p)}
    assert changed == {p for p in (str(skills.parent), str(skills)) if p not in before}
    assert list(skills.iterdir()) == []


def test_a_same_name_skill_found_before_preview_is_refused(kit_home):
    with kit_page(kit_home) as page:
        key = _checked(page)
        write_skill(kit_home.home / ".cursor/skills/tidy", {"SKILL.md": "---\nname: tidy\n---\n"})
        page.post("/api/rescan", headers=POST)
        made = _kit_add(page, key, project_id(kit_home.home, kit_home.project))
    assert (made.status_code, made.json()) == (422, {"detail": NAME_TAKEN})
    assert not (Discovery(kit_home.home).root / "skills").exists()


def test_a_client_turned_off_before_preview_is_refused(kit_home):
    # Claude Code knows the project too, so it stays a known project with Codex off.
    claude = kit_home.home / ".claude.json"
    edit_json(claude, lambda d: d["projects"].setdefault(str(kit_home.project), {}))
    with kit_page(kit_home) as page:
        key = _checked(page)
        project = project_id(kit_home.home, kit_home.project)
        set_client(kit_home.home, "codex", on=False)
        page.post("/api/rescan", headers=POST)
        made = _kit_add(page, key, project)
    assert (made.status_code, made.json()) == (422, {"detail": "Codex is turned off in Kitden."})
    assert not (Discovery(kit_home.home).root / "skills").exists()


def test_a_copy_that_cannot_be_made_gives_a_fixed_reason(kit_home, monkeypatch):
    with kit_page(kit_home) as page:
        key = _checked(page)
        prepared = Discovery(kit_home.home).root / "skills" / key / "tidy"
        write_skill(prepared, {"SKILL.md": "Made by another preview meanwhile.\n"})
        # As when a second preview made the folder between this one's removal and its copy.
        monkeypatch.setattr("kitden.discovery.remove_folder", lambda _: None)
        made = _kit_add(page, key, project_id(kit_home.home, kit_home.project))
    assert (made.status_code, made.json()) == (422, {"detail": KIT_AGAIN})
    assert str(kit_home.home) not in made.text


def _untrust(kit):
    config = kit.home / ".codex/config.toml"
    trusted = f'[projects."{kit.project}"]\ntrust_level = "trusted"'
    text = config.read_text()
    assert trusted in text
    config.write_text(text.replace(trusted, trusted.replace('"trusted"', '"untrusted"')))


@pytest.mark.parametrize(
    ("client", "change", "reason"),
    [
        ("codex", "trust", "Codex does not trust api yet, so it would not load the skill there."),
        ("codex", "same name", NAME_TAKEN),
        ("claude_code", "readers", KIT_READERS),
    ],
)
def test_a_place_that_changed_after_preview_stops_apply(kit_home, client, change, reason):
    with kit_page(kit_home) as page:
        key = _checked(page, client=client)
        project = project_id(kit_home.home, kit_home.project)
        preview = _kit_add(page, key, project, client=client).json()
        assert "id" in preview, preview
        if change == "trust":
            _untrust(kit_home)
        elif change == "same name":
            write_skill(
                kit_home.home / ".cursor/skills/tidy", {"SKILL.md": "---\nname: tidy\n---\n"}
            )
        else:
            third_party(kit_home.home, False)  # Cursor stops reading Claude Code's folder
        # No rescan here: Apply reads the setup again by itself.
        before = outside_kitden(kit_home.home)
        made = page.post(f"/api/changes/{preview['id']}/apply", headers=POST)
        assert (made.status_code, made.json()) == (409, {"detail": reason})
        assert outside_kitden(kit_home.home) == before
        # The draft stays previewed: it can be applied after a new preview, or cancelled.
        assert page.get(f"/api/changes/{preview['id']}").json()["state"] == "previewed"
        assert _do(page, preview["id"], "cancel")["state"] == "cancelled"


def test_a_same_name_skill_added_while_apply_waits_its_turn_stops_it(kit_home, monkeypatch):
    # Apply of `first` holds the lock and, like another change, adds tidy for Cursor, a reader
    # of the folder. The tidy add, previewed and waiting its turn, must check after that.
    checked = threading.Event()  # the tidy add's place was checked
    holding = threading.Event()  # `first` is in the engine, the lock held
    real_problem = app_module.target_problem
    real_apply = Engine.apply

    def watched(scope, name, folder):
        if name == "tidy":
            checked.set()
        return real_problem(scope, name, folder)

    def first_apply(engine, change_id):
        if change_id == first["id"]:
            holding.set()
            checked.wait(timeout=2)  # the old order checks now; the right one only after this
            write_skill(
                kit_home.home / ".cursor/skills/tidy", {"SKILL.md": "---\nname: tidy\n---\n"}
            )
        return real_apply(engine, change_id)

    monkeypatch.setattr(app_module, "target_problem", watched)
    monkeypatch.setattr(Engine, "apply", first_apply)
    added = kit_home.project / ".agents/skills/tidy"
    with kit_page(kit_home) as page:
        project = project_id(kit_home.home, kit_home.project)
        tidy = _kit_add(page, _checked(page), project).json()
        first = _kit_add(page, _checked(page, name="fmt"), project).json()
        assert "id" in tidy and "id" in first, (tidy, first)
        checked.clear()
        answers: dict[str, object] = {}

        def post(change):
            made = page.post(f"/api/changes/{change['id']}/apply", headers=POST)
            answers[change["id"]] = (made.status_code, made.json())

        one = threading.Thread(target=post, args=(first,))
        one.start()
        assert holding.wait(timeout=30)
        two = threading.Thread(target=post, args=(tidy,))
        two.start()
        for thread in (one, two):
            thread.join(timeout=30)
            assert not thread.is_alive()
        assert answers[tidy["id"]] == (409, {"detail": NAME_TAKEN})
        assert not added.exists()
        assert page.get(f"/api/changes/{tidy['id']}").json()["state"] == "previewed"


def _know_project(kit, folder):
    """Claude Code and Codex know `folder` as a trusted project."""
    edit_json(kit.home / ".claude.json", lambda d: d["projects"].setdefault(str(folder), {}))
    config = kit.home / ".codex/config.toml"
    config.write_text(config.read_text() + f'\n[projects."{folder}"]\ntrust_level = "trusted"\n')


def _link_folder(link, to):
    """`link` becomes a link to `to`; what was at `link` moves there first."""
    to.parent.mkdir(parents=True, exist_ok=True)
    if link.exists():
        link.rename(to)
    to.mkdir(parents=True, exist_ok=True)
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(to, target_is_directory=True)


@pytest.mark.parametrize("client", ["codex", "claude_code"])
def test_a_kit_skill_is_never_added_to_a_home_project(kit_home, client):
    _know_project(kit_home, kit_home.home)
    before = outside_kitden(kit_home.home)
    with kit_page(kit_home) as page:
        project = project_id(kit_home.home, kit_home.home)
        (row,) = resolve(page, kit_text(skill_row("tidy")), [1], client, project).json()["rows"]
    assert row == {"ordinal": 1, "name": "tidy", "reason": TARGET_UNKNOWN}
    assert outside_kitden(kit_home.home) == before


@pytest.mark.parametrize(
    ("client", "link", "to"),
    [
        # The final review's probe: the project's skills folder is the user's own.
        ("claude_code", ".claude/skills", ".claude/skills"),
        # A linked parent leads to another root.
        ("codex", ".agents", "elsewhere"),
        ("claude_code", ".claude", "elsewhere"),
    ],
)
def test_a_linked_skills_folder_or_parent_gets_no_kit_add(kit_home, client, link, to):
    _link_folder(kit_home.project / link, kit_home.home / to)
    before = outside_kitden(kit_home.home)
    with kit_page(kit_home) as page:
        (row,) = resolve(page, kit_text(skill_row("tidy")), [1], client).json()["rows"]
    assert row == {"ordinal": 1, "name": "tidy", "reason": TARGET_UNKNOWN}
    assert outside_kitden(kit_home.home) == before
    assert not (kit_home.home / ".claude/skills/tidy").exists()


@pytest.mark.parametrize("swap", ["preview", "apply"])
def test_a_link_made_after_the_check_stops_the_add(kit_home, swap):
    elsewhere = kit_home.home / "elsewhere"
    with kit_page(kit_home) as page:
        key = _checked(page)
        project = project_id(kit_home.home, kit_home.project)
        preview = _kit_add(page, key, project).json() if swap == "apply" else None
        _link_folder(kit_home.project / ".agents", elsewhere)
        before = outside_kitden(kit_home.home)
        if preview is None:
            made = _kit_add(page, key, project)
            assert (made.status_code, made.json()) == (422, {"detail": TARGET_UNKNOWN})
        else:
            made = page.post(f"/api/changes/{preview['id']}/apply", headers=POST)
            assert (made.status_code, made.json()) == (409, {"detail": TARGET_UNKNOWN})
            assert page.get(f"/api/changes/{preview['id']}").json()["state"] == "previewed"
    assert outside_kitden(kit_home.home) == before
    assert not (elsewhere / "skills/tidy").exists()


def test_apply_stops_when_the_place_differs_from_the_previewed_one(kit_home, monkeypatch):
    with kit_page(kit_home) as page:
        key = _checked(page)
        preview = _kit_add(page, key, project_id(kit_home.home, kit_home.project)).json()
        assert "id" in preview, preview
        # Codex would now add to another folder of the same project than the preview showed.
        monkeypatch.setattr(CodexAdapter, "skills_folder", ".agents/other")
        before = outside_kitden(kit_home.home)
        made = page.post(f"/api/changes/{preview['id']}/apply", headers=POST)
        assert (made.status_code, made.json()) == (409, {"detail": KIT_PLACE})
    assert outside_kitden(kit_home.home) == before


@pytest.mark.parametrize("moved", ["work/api", "work"])
def test_a_project_or_a_folder_above_it_moved_behind_a_link_stops_apply(kit_home, moved):
    # The project folder (or one above it) moves after the preview and a link takes its place:
    # the old path and the new folder agree with each other now, not with the previewed place.
    old = kit_home.home / moved
    new = kit_home.home / "elsewhere" / old.name
    with kit_page(kit_home) as page:
        key = _checked(page)
        preview = _kit_add(page, key, project_id(kit_home.home, kit_home.project)).json()
        assert "id" in preview, preview
        new.parent.mkdir()
        old.rename(new)
        old.symlink_to(new, target_is_directory=True)
        before = outside_kitden(kit_home.home)
        made = page.post(f"/api/changes/{preview['id']}/apply", headers=POST)
        assert (made.status_code, made.json()) == (409, {"detail": KIT_PLACE})
        assert page.get(f"/api/changes/{preview['id']}").json()["state"] == "previewed"
    assert outside_kitden(kit_home.home) == before
    assert not list(kit_home.home.rglob(".agents/skills/tidy"))


@needs_limits
def test_a_copy_with_an_unread_twin_is_never_offered_checked_or_added(kit_home):
    # One read copy of tidy and a same-name folder Kitden cannot open: Cannot verify, not Missing.
    copy = kit_home.home / ".agents/skills/tidy"
    twin = kit_home.project / ".agents/skills/tidy"
    with kit_page(kit_home) as page:
        project = project_id(kit_home.home, kit_home.project)
        preview = _kit_add(page, _checked(page), project).json()
        assert "id" in preview, preview
        write_skill(copy, {"SKILL.md": KIT_FILES["skills/tidy/SKILL.md"]})
        write_skill(twin, {"SKILL.md": "---\nname: tidy\n---\nOther.\n"})
        before = outside_kitden(kit_home.home)
        with locked(twin):
            page.post("/api/rescan", headers=POST)
            (row,) = compare(page, kit_text(skill_row("tidy"))).json()["rows"]
            (checked,) = resolve(page, kit_text(skill_row("tidy")), [1]).json()["rows"]
            made = page.post(f"/api/changes/{preview['id']}/apply", headers=POST)
            state = page.get(f"/api/changes/{preview['id']}").json()["state"]
        assert (row["key"], row["status"]) == ("unsure", KIT_STATUS["unsure"])
        assert row["reason"] == KIT_REASON["incomplete"]
        assert checked == {"ordinal": 1, "name": "tidy", "reason": KIT_STATUS["unsure"]}
        assert (made.status_code, made.json()) == (409, {"detail": TARGET_UNREAD})
        assert state == "previewed"
        assert outside_kitden(kit_home.home) == before


def test_an_ordinary_apply_reads_the_setup_once_after_it_as_before(client, monkeypatch):
    calls = []
    real = State.rescan

    async def counted(self):
        calls.append(1)
        return await real(self)

    monkeypatch.setattr(State, "rescan", counted)
    change = _preview(client, TIDY, ["codex"]).json()
    applied = client.post(f"/api/changes/{change['id']}/apply", headers=POST).json()
    assert applied["state"] == "verified", applied.get("error")
    assert len(calls) == 1  # the read after Apply only, none before it


def test_a_plugins_skills_each_get_their_link(client):
    root = client.home / "work/website"
    (root / ".git").mkdir()
    # Claude Code has brainstorming already: a second free skill beside tidy.
    toolbox = client.home / ".claude/plugins/marketplaces/claude-plugins-official/plugins/toolbox"
    write_skill(toolbox / "skills/plain", {"SKILL.md": "---\nname: plain\ndescription: P.\n---\n"})
    body = {
        "action": "plugin.skills",
        "targets": [{"client": "claude_code"}],
        "params": {"plugin": PLUGIN, "project": project_id(client.home, root)},
    }
    change = client.post("/api/changes/preview", json=body, headers=POST).json()
    assert [(s["mechanism"], s["name"]) for s in change["steps"]] == [
        ("copy_folder", "plain"),
        ("link_skill", "plain"),
        ("copy_folder", "tidy"),
        ("link_skill", "tidy"),
    ]
    assert {"rooted", "reaching"} <= {e["name"] for e in change["left_out"]}
    assert _apply(client, change)["state"] == "verified"
    links = root / ".claude/kitden-shared/.claude/skills"
    assert sorted(p.name for p in links.iterdir()) == ["plain", "tidy"]


def test_a_kit_skill_gets_its_link_and_keeps_its_source(kit_home):
    root = kit_home.project
    (root / ".git").mkdir()
    with kit_page(kit_home) as page:
        key = _checked(page, client="claude_code")
        project = project_id(kit_home.home, root)
        change = _kit_add(page, key, project, client="claude_code").json()
        assert [s["mechanism"] for s in change["steps"]] == ["copy_folder", "link_skill"]
        assert _do(page, change["id"], "apply")["state"] == "verified"
    assert (root / ".claude/kitden-shared/.claude/skills/tidy/SKILL.md").is_file()
    held, folder = found(kit_home.home), os.path.realpath(root / ".claude/skills/tidy")
    kit = ([skill_row("tidy")], "claude_code", str(root))
    origins = recorded_origins(held["discovery"], held["changes"], {folder}, kit)
    assert origins[folder] is not None
