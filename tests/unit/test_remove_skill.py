"""Removing a skill from the Library: back the folder up, remove it, Undo copies it back
(spec 3.2)."""

import pytest

from kitden.changes.copy_folder import digest
from kitden.gateways import data_dir
from tests.unit.test_api_skill_install import POST, TIDY, _client
from tests.unit.test_project_add import _links, _preview, _repo, _verb, pid


@pytest.fixture
def client(tmp_path, monkeypatch):
    """Claude Code, Codex and Cursor; Cursor reads the other clients' skill folders."""
    c = _client(tmp_path, monkeypatch)
    yield c
    c.__exit__(None, None, None)


def _skill_item(client, who, name, where=None):
    items = client.get(f"/api/items?client={who}&kind=skill").json()
    return next(
        i
        for i in items
        if i["name"] == name and (where is None or i["source"]["path"] == f"{where}/SKILL.md")
    )


def _remove(client, item_id):
    body = {"action": "skill.remove", "targets": [{"item": item_id}], "params": {}}
    return client.post("/api/changes/preview", json=body, headers=POST)


def _skills(client):
    groups = client.get("/api/library-list").json()["groups"]
    return [i for group in groups for i in group["items"] if i["kind"] == "skill"]


def _row(client, name):
    return next(r for r in _skills(client) if r["name"] == name)


def test_removing_a_skill_backs_it_up_and_undo_copies_it_back(client):
    home = client.home
    folder = home / ".claude/skills/brandkit"
    before = digest(folder)
    brandkit = _skill_item(client, "claude_code", "brandkit")
    assert "skill.remove" in brandkit["actions"]
    change = _remove(client, brandkit["id"]).json()
    step = change["steps"][0]
    assert (step["client"], step["name"], step["reaches"], step["command"]) == (
        "claude_code",
        "brandkit",
        ["claude_code", "cursor"],
        None,
    )
    assert step["path"] == str(folder) and step["diff"] == "-SKILL.md" and step["keeps"] == []
    assert change["after"] == [
        {"client": "claude_code", "state": "off", "word": "Removed"},
        {"client": "cursor", "state": "off", "word": "Removed"},
    ]
    applied = client.post(f"/api/changes/{change['id']}/apply", headers=POST).json()
    assert applied["state"] == "verified", applied.get("error")
    assert not folder.exists()
    copies = list((data_dir(home) / "changes" / change["id"]).glob("folder-brandkit"))
    assert len(copies) == 1 and digest(copies[0]) == before
    assert all(r["name"] != "brandkit" for r in _skills(client))
    undone = client.post(f"/api/changes/{change['id']}/undo", headers=POST).json()
    assert undone["state"] == "undone", undone.get("error")
    assert digest(folder) == before
    parts = client.get("/api/changes").json()[0]["title_parts"]
    assert (parts["action"], parts["steps"][0]["reaches"]) == (
        "skill.remove",
        ["claude_code", "cursor"],
    )


def test_a_plugin_skill_and_a_cross_loaded_skill_cannot_be_removed(client):
    assert (
        _remove(client, _skill_item(client, "claude_code", "brainstorming")["id"]).status_code
        == 422
    )
    assert _remove(client, _skill_item(client, "cursor", "brandkit")["id"]).status_code == 422
    # The shared folder is Codex's to remove.
    shared = _skill_item(
        client, "cursor", "docker-expert", where=str(client.home / ".agents/skills/docker-expert")
    )
    assert "skill.remove" not in shared["actions"]
    assert _remove(client, shared["id"]).status_code == 422


def test_a_linked_skill_folder_is_refused(client, tmp_path):
    real = tmp_path / "elsewhere/linked"
    real.mkdir(parents=True)
    (real / "SKILL.md").write_text("---\nname: linked\n---\n")
    (client.home / ".claude/skills/linked").symlink_to(real)
    client.post("/api/rescan", headers=POST)
    linked = _skill_item(client, "claude_code", "linked")
    assert "skill.remove" not in linked["actions"]
    assert _remove(client, linked["id"]).status_code == 422
    assert (client.home / ".claude/skills/linked").is_symlink() and (real / "SKILL.md").exists()


def test_a_skill_whose_skill_md_is_a_link_is_not_offered(client, tmp_path):
    # Its real SKILL.md sits elsewhere; removing that folder would remove the wrong one.
    real = tmp_path / "elsewhere/inner"
    real.mkdir(parents=True)
    (real / "SKILL.md").write_text("---\nname: inner\n---\n")
    folder = client.home / ".claude/skills/inner"
    folder.mkdir()
    (folder / "SKILL.md").symlink_to(real / "SKILL.md")
    client.post("/api/rescan", headers=POST)
    assert "skill.remove" not in _skill_item(client, "claude_code", "inner")["actions"]


def test_undo_leaves_a_folder_that_came_back(client):
    folder = client.home / ".agents/skills/docker-expert"
    change = _remove(
        client, _skill_item(client, "codex", "docker-expert", where=str(folder))["id"]
    ).json()
    client.post(f"/api/changes/{change['id']}/apply", headers=POST)
    folder.mkdir(parents=True)
    (folder / "notes.md").write_text("mine\n")
    blocked = client.post(f"/api/changes/{change['id']}/undo", headers=POST)
    assert blocked.status_code == 409 and blocked.json()["state"] == "undo_blocked"
    assert "is back" in blocked.json()["error"] and (folder / "notes.md").read_text() == "mine\n"


def test_a_duplicate_skill_keeps_one(client):
    # Codex loads docker-expert from ~/.agents/skills and ~/.codex/skills.
    flag = next(f for f in _row(client, "docker-expert")["flags"] if f["level"] == "warning")
    assert (flag["fix"], flag["fix_action"]) == (
        "Remove one copy to keep the other.",
        "skill.remove",
    )
    definitions = client.get("/api/explain?name=docker-expert&kind=skill").json()["definitions"]
    assert [d["source"] for d in definitions if "skill.remove" in d["actions"]] == [
        str(client.home / ".agents/skills/docker-expert/SKILL.md"),
        str(client.home / ".codex/skills/docker-expert/SKILL.md"),
    ]
    own = _skill_item(
        client, "codex", "docker-expert", where=str(client.home / ".codex/skills/docker-expert")
    )
    change = _remove(client, own["id"]).json()
    assert change["steps"][0]["keeps"] == ["codex", "cursor"]
    # Cursor reads ~/.codex/skills too (Include Third-Party Plugins is on in the fixture). Both
    # still load the copy in ~/.agents/skills, so neither loses the skill.
    assert change["after"] == [
        {
            "client": "codex",
            "state": "on",
            "word": "Loads once",
            "note": "Codex still loads another copy of docker-expert.",
        },
        {
            "client": "cursor",
            "state": "on",
            "word": "Loads once",
            "note": "Cursor still loads another copy of docker-expert.",
        },
    ]
    client.post(f"/api/changes/{change['id']}/apply", headers=POST)
    parts = client.get("/api/changes").json()[0]["title_parts"]
    assert parts["steps"][0]["keeps"] == ["codex", "cursor"]
    assert not [f for f in _row(client, "docker-expert")["flags"] if f["level"] == "warning"]


def test_a_project_skill_removal_names_the_project(client):
    site = _skill_item(client, "claude_code", "site-style")
    change = _remove(client, site["id"]).json()
    assert (change["steps"][0]["scope"], change["shared_file_warning"]) == ("project", True)
    assert (
        client.post(f"/api/changes/{change['id']}/apply", headers=POST).json()["state"]
        == "verified"
    )
    assert (
        client.post(f"/api/changes/{change['id']}/undo", headers=POST).json()["state"] == "undone"
    )


def test_removing_a_nested_cursor_skill_keeps_its_category_folder(client):
    category = client.home / ".cursor/skills/shipping"
    skill_dir = category / "land-it"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text("---\nname: land-it\n---\n")
    before = digest(skill_dir)
    client.post("/api/rescan", headers=POST)

    land_it = _skill_item(client, "cursor", "land-it", where=str(skill_dir))
    assert "skill.remove" in land_it["actions"]
    change = _remove(client, land_it["id"]).json()
    assert change["steps"][0]["path"] == str(skill_dir)
    applied = client.post(f"/api/changes/{change['id']}/apply", headers=POST).json()
    assert applied["state"] == "verified", applied.get("error")
    assert not skill_dir.exists() and category.is_dir()

    undone = client.post(f"/api/changes/{change['id']}/undo", headers=POST).json()
    assert undone["state"] == "undone", undone.get("error")
    assert digest(skill_dir) == before


# A Codex skill inside another skill's folder: Codex lists both, Cursor only the outer one.


def _outer_and_inner(client, *inner):
    outer = client.home / ".codex/skills/qdrant"
    outer.mkdir(parents=True)
    (outer / "SKILL.md").write_text("---\nname: qdrant\n---\n")
    for name in inner:
        (outer / "parts" / name).mkdir(parents=True)
        (outer / "parts" / name / "SKILL.md").write_text(f"---\nname: {name}\n---\n")
    client.post("/api/rescan", headers=POST)
    return outer


def test_removing_a_skill_says_which_skills_inside_its_folder_go_with_it(client):
    outer = _outer_and_inner(client, "dense", "sparse")
    before = digest(outer)
    change = _remove(client, _skill_item(client, "codex", "qdrant", where=str(outer))["id"]).json()
    assert change["after"] == [
        {
            "client": "codex",
            "state": "off",
            "word": "Removed",
            "note": "This also removes dense and sparse, which are inside this folder.",
        },
        {"client": "cursor", "state": "off", "word": "Removed"},
    ]
    applied = client.post(f"/api/changes/{change['id']}/apply", headers=POST).json()
    assert applied["state"] == "verified", applied.get("error")
    names = {i["name"] for i in client.get("/api/items?client=codex&kind=skill").json()}
    assert not names & {"qdrant", "dense", "sparse"}
    undone = client.post(f"/api/changes/{change['id']}/undo", headers=POST).json()
    assert undone["state"] == "undone", undone.get("error")
    assert digest(outer) == before


def test_an_inner_skill_that_is_off_is_named_too(client):
    outer = _outer_and_inner(client, "dense", "sparse")
    off = (outer / "parts/dense/SKILL.md").resolve()
    with (client.home / ".codex/config.toml").open("a") as config:
        config.write(f'\n[[skills.config]]\npath = "{off}"\nenabled = false\n')
    client.post("/api/rescan", headers=POST)
    change = _remove(client, _skill_item(client, "codex", "qdrant", where=str(outer))["id"]).json()
    note = "This also removes dense and sparse, which are inside this folder."
    assert change["after"][0]["note"] == note


def test_removing_an_inner_skill_keeps_the_outer_one(client):
    outer = _outer_and_inner(client, "dense", "sparse")
    before = digest(outer)
    inner = _skill_item(client, "codex", "dense", where=str(outer / "parts/dense"))
    change = _remove(client, inner["id"]).json()
    # Cursor does not read inside a skill's folder, so it loses nothing.
    assert change["after"] == [{"client": "codex", "state": "off", "word": "Removed"}]
    client.post(f"/api/changes/{change['id']}/apply", headers=POST)
    names = {i["name"] for i in client.get("/api/items?client=codex&kind=skill").json()}
    assert {"qdrant", "sparse"} <= names and "dense" not in names
    undone = client.post(f"/api/changes/{change['id']}/undo", headers=POST).json()
    assert undone["state"] == "undone" and digest(outer) == before


def test_a_copy_inside_the_removed_folder_is_not_one_that_stays(client):
    outer = _outer_and_inner(client, "qdrant")  # the inner one has the same name
    change = _remove(client, _skill_item(client, "codex", "qdrant", where=str(outer))["id"]).json()
    assert change["steps"][0]["keeps"] == []
    assert [e["word"] for e in change["after"]] == ["Removed", "Removed"]
    # Both copies go, and the note does not say the same name again.
    assert all("note" not in e for e in change["after"])


def test_every_skill_inside_the_folder_is_named_from_disk(client):
    # Codex has langfuse on its own too, but this copy of it goes with the folder.
    outer = _outer_and_inner(client, "dense", "langfuse")
    change = _remove(client, _skill_item(client, "codex", "qdrant", where=str(outer))["id"]).json()
    note = "This also removes dense and langfuse, which are inside this folder."
    assert change["after"][0]["note"] == note


def test_a_skill_and_one_inside_its_folder_cannot_go_in_one_preview(client):
    outer = _outer_and_inner(client, "dense")
    ids = [
        _skill_item(client, "codex", "qdrant", where=str(outer))["id"],
        _skill_item(client, "codex", "dense", where=str(outer / "parts/dense"))["id"],
    ]
    for pair in (ids, ids[::-1]):
        requests = [
            {
                "id": f"r{n}",
                "kind": "skill.remove",
                "title": f"Remove {n}",
                "targets": [{"item": item}],
                "params": {},
            }
            for n, item in enumerate(pair)
        ]
        answer = client.post("/api/batch/check", json={"requests": requests}, headers=POST)
        assert "in the preview changes the same folder" in answer.json()["reason"]


def _linked_tidy(client):
    """tidy added to a repository through the page, with its link; returns the repository."""
    root = _repo(client.home)
    params = {"skill": TIDY, "project": pid(client, str(root))}
    change = _preview(client, "skill.install", ["claude_code"], params).json()
    assert _verb(client, change, "apply")["state"] == "verified"
    assert _links(root) == ["tidy"]
    return root


def _remove_tidy(client, root):
    item = _skill_item(client, "claude_code", "tidy", where=root / ".claude/skills/tidy")
    return _remove(client, item["id"]).json()


def test_removing_a_linked_project_skill_takes_its_link_and_undo_puts_it_back(client):
    root = _linked_tidy(client)
    change = _remove_tidy(client, root)
    assert [(s["mechanism"], s["name"]) for s in change["steps"]] == [
        ("remove_folder", "tidy"),
        ("link_skill", "tidy"),
    ]
    assert change["after"][0]["word"] == "Removed"
    assert _verb(client, change, "apply")["state"] == "verified"
    assert not (root / ".claude/kitden-shared").exists()
    assert _verb(client, change, "undo")["state"] == "undone"
    link = root / ".claude/kitden-shared/.claude/skills/tidy"
    assert link.is_symlink()
    own = root / ".claude/skills/tidy/SKILL.md"
    assert (link / "SKILL.md").read_text() == own.read_text()


def test_a_linked_skill_with_another_name_than_its_folder_loses_its_link(client):
    offered = next(
        client.home.glob(".claude/plugins/marketplaces/*/plugins/*/skills/tidy/SKILL.md")
    )
    offered.write_text(offered.read_text().replace("name: tidy\n", "name: Tidy up\n"))
    root = _linked_tidy(client)
    folder = root / ".claude/skills/tidy"
    assert "name: Tidy up\n" in (folder / "SKILL.md").read_text()
    item = _skill_item(client, "claude_code", "Tidy up", where=folder)
    change = _remove(client, item["id"]).json()
    assert [s["mechanism"] for s in change["steps"]] == ["remove_folder", "link_skill"]
    assert len({s["name"] for s in change["steps"]}) == 1
    assert _verb(client, change, "apply")["state"] == "verified"
    assert not folder.exists()
    assert not (root / ".claude/kitden-shared").exists()


def test_a_linked_skill_whose_settings_broke_is_still_removed(client):
    root = _linked_tidy(client)
    (root / ".claude/settings.local.json").write_text("{ //")
    change = _remove_tidy(client, root)
    assert [s["mechanism"] for s in change["steps"]] == ["remove_folder"]
    assert _verb(client, change, "apply")["state"] == "verified"
    assert not (root / ".claude/skills/tidy").exists()
