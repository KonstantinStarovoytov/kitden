"""A project skill Kitden did not link, and one that is in git too: what its card may offer and
what each change does (Claude Code)."""

import os

import pytest

from kitden.changes.copy_folder import digest
from kitden.changes.shared_folder import move
from kitden.local_gateway.project import place_of, worktree_skills
from kitden.model import SkillLink
from kitden.views.words import SHARED_FOLDER
from tests.unit.test_project_add import POST, _home, _links, _page, _repo, _verb, pid

STYLE = "site-style"  # the fixture's own project skill in work/website


@pytest.fixture
def client(tmp_path):
    with _page(_home(tmp_path)) as c:
        yield c


def add_tree(root, name, *skills, own=True):
    """A worktree beside the project, as `git worktree add` lists it; `own`: it has a
    `.claude/skills` of its own."""
    tree, listed = root.parent / name, root / ".git/worktrees" / name
    listed.mkdir(parents=True)
    tree.mkdir()
    (tree / ".git").write_text(f"gitdir: {listed}\n")
    (listed / "gitdir").write_text(f"{tree}/.git\n")
    if own:
        (tree / ".claude/skills").mkdir(parents=True)
    for skill in skills:
        (tree / ".claude/skills" / skill).mkdir()
    return tree


TREES = {
    "none": [],
    "gone": ["gone"],
    "no skills of its own": ["bare"],
    "lacks": ["lacks"],
    "has": ["has"],
    "mixed": ["has", "lacks"],
    "has, and one with none of its own": ["has", "bare"],
    "has, and one gone": ["has", "gone"],
}


def make_trees(root, kinds):
    for kind in kinds:
        tree = add_tree(root, kind, *([STYLE] if kind == "has" else []), own=kind != "bare")
        if kind == "gone":
            tree.rename(root.parent / "moved-away")


def card(client, root, name=STYLE):
    params = {"project": pid(client, str(root))}
    groups = client.get("/api/library-map", params=params).json()["groups"]
    return next(i for g in groups for i in g["items"] if i["name"] == name)


def ask(client, action, item_id):
    body = {"action": action, "targets": [{"item": item_id}], "params": {}}
    return client.post("/api/changes/preview", json=body, headers=POST)


def test_the_look_reads_only_worktrees_with_skills_of_their_own(tmp_path):
    root = tmp_path / "atlas"
    (root / ".git").mkdir(parents=True)
    assert worktree_skills(str(root)) == []
    make_trees(root, ["gone", "bare", "lacks", "has"])
    assert sorted(worktree_skills(str(root)), key=len) == [set(), {STYLE}]


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads every folder")
def test_one_worktree_that_cannot_be_read_means_nothing_is_known(tmp_path):
    root = tmp_path / "atlas"
    (root / ".git").mkdir(parents=True)
    make_trees(root, ["has", "lacks"])
    closed = root.parent / "lacks/.claude/skills"
    closed.chmod(0)
    try:
        assert worktree_skills(str(root)) == []
    finally:
        closed.chmod(0o755)
    assert len(worktree_skills(str(root))) == 2


def test_a_worktree_named_by_a_relative_path_counts(tmp_path):
    root = tmp_path / "atlas"
    (root / ".git").mkdir(parents=True)
    tree = add_tree(root, "near", STYLE)
    (root / ".git/worktrees/near/gitdir").write_text("../../../../near/.git\n")
    assert place_of(str(root)).worktrees == {str(tree)}
    assert worktree_skills(str(root)) == [{STYLE}]


@pytest.mark.parametrize("linked", [False, True])
@pytest.mark.parametrize("trees", TREES)
def test_each_action_goes_ahead_only_where_it_changes_something(client, trees, linked):
    root = _repo(client.home)
    make_trees(root, TREES[trees])
    if linked:
        move(SkillLink(str(root), STYLE))
        may = {"skill.unlink"} if trees.startswith("has") else set()
    else:
        may = {"skill.link"} if trees in ("lacks", "mixed") else set()
    item = card(client, root)["items"]["claude_code"][0]
    assert card(client, root)["can"].get("worktrees") == next(iter(may), None)
    said = {
        "skill.link": f"{STYLE} cannot be added to worktrees here",
        "skill.unlink": f"{STYLE} has no duplicate to remove here",
    }
    for action, words in said.items():
        answer = ask(client, action, item)
        if action in may:
            assert answer.status_code == 200, answer.text
            assert [s["mechanism"] for s in answer.json()["steps"]] == ["link_skill"]
        else:
            assert (answer.status_code, answer.json()["detail"]) == (422, words)


def test_an_older_skill_gets_its_link_and_undo_takes_it(client):
    root = _repo(client.home)
    make_trees(root, ["lacks"])
    skill = root / ".claude/skills" / STYLE
    before = digest(skill)
    change = ask(client, "skill.link", card(client, root)["items"]["claude_code"][0]).json()
    assert change["target"]["project"] == str(root)
    assert change["after"][0] == {"client": "claude_code", "state": "on", "word": "Added"}
    assert {"note": SHARED_FOLDER.format(folder="website")} in change["after"]
    assert change["steps"][0]["restart_note"].startswith("Start a new Claude Code session")
    assert _verb(client, change, "apply")["state"] == "verified"
    assert _links(root) == [STYLE]
    # The loop is closed: neither action has anything to do now.
    item = card(client, root)["items"]["claude_code"][0]
    assert {ask(client, a, item).status_code for a in ("skill.link", "skill.unlink")} == {422}
    assert "worktrees" not in card(client, root)["can"]
    assert _verb(client, change, "undo")["state"] == "undone"
    assert card(client, root)["can"]["worktrees"] == "skill.link"
    assert not (root / ".claude/kitden-shared").exists()
    assert digest(skill) == before


def test_a_duplicate_goes_and_undo_puts_the_link_back(client):
    root = _repo(client.home)
    make_trees(root, ["has"])
    move(SkillLink(str(root), STYLE))
    change = ask(client, "skill.unlink", card(client, root)["items"]["claude_code"][0]).json()
    assert change["after"] == [{"client": "claude_code", "state": "on", "word": "Updated"}]
    assert _verb(client, change, "apply")["state"] == "verified"
    assert not (root / ".claude/kitden-shared").exists()
    assert (root / ".claude/skills" / STYLE / "SKILL.md").is_file()
    assert _verb(client, change, "undo")["state"] == "undone"
    assert _links(root) == [STYLE]


def test_worktrees_are_compared_by_the_folder_and_the_words_use_the_name(client):
    root = _repo(client.home)
    file = root / ".claude/skills" / STYLE / "SKILL.md"
    file.write_text(file.read_text().replace(f"name: {STYLE}", "name: House style"))
    client.post("/api/rescan", headers=POST)
    make_trees(root, ["has"])
    item = card(client, root, "House style")["items"]["claude_code"][0]
    assert ask(client, "skill.link", item).status_code == 422  # the folder is there
    add_tree(root, "lacks")
    assert ask(client, "skill.link", item).json()["steps"][0]["name"] == "House style"


@pytest.mark.parametrize("why", ["no git", "bad json", "foreign folder"])
def test_where_kitden_cannot_link_nothing_is_offered(client, why):
    root = client.home / "work/website"
    if why != "no git":
        make_trees(_repo(client.home), ["lacks"])
    if why == "bad json":
        (root / ".claude/settings.local.json").write_text("{ // mine\n}")
    elif why == "foreign folder":
        (root / ".claude/kitden-shared").mkdir()
    assert "worktrees" not in card(client, root)["can"]
    answer = ask(client, "skill.link", card(client, root)["items"]["claude_code"][0])
    said = f"{STYLE} cannot be added to worktrees here"
    assert (answer.status_code, answer.json()["detail"]) == (422, said)


def test_a_skill_of_all_projects_has_neither_action(client):
    root = _repo(client.home)
    make_trees(root, ["lacks"])
    items = client.get("/api/items?client=claude_code&kind=skill").json()
    item = next(i for i in items if i["scope"] == "user")
    assert "worktrees" not in card(client, root, item["name"])["can"]
    for action in ("skill.link", "skill.unlink"):
        assert ask(client, action, item["id"]).status_code == 422


def test_a_card_without_worktrees_does_not_change(client):
    root = _repo(client.home)
    before = card(client, root)
    assert "worktrees" not in before["can"]
    make_trees(root, ["bare"])
    assert card(client, root) == before


def test_the_map_looks_at_the_worktrees_once(client, monkeypatch):
    import kitden.views.library_map as module

    root, looks = _repo(client.home), []
    for name in ("one", "two"):
        folder = root / ".claude/skills" / name
        folder.mkdir()
        (folder / "SKILL.md").write_text(f"---\nname: {name}\ndescription: Test.\n---\n")
    client.post("/api/rescan", headers=POST)
    make_trees(root, ["lacks"])
    real = module.worktree_skills
    monkeypatch.setattr(module, "worktree_skills", lambda p: looks.append(p) or real(p))
    assert card(client, root, "two")["can"]["worktrees"] == "skill.link"
    assert looks == [str(root)]
    client.get("/api/library-map")
    assert looks == [str(root)]  # no project picked: no look
