"""Adding a skill or a plugin into one project: the project place, verify, Undo."""

import json
import os
import shutil
from contextlib import contextmanager

import pytest
from starlette.testclient import TestClient

from kitden.clients.base import same_place
from kitden.discovery import Discovery, row_key
from kitden.views.inventory import build_inventory
from kitden.views.words import CODEX_PROJECT, PROJECT_TRUST, SHARED_FOLDER, SHARED_PLACE
from kitden.web.app import create_app
from tests.conftest import make_home, write_cursor_fixture_state
from tests.unit.test_api_kits import outside_kitden
from tests.unit.test_api_plugin_install import LINTER, FakeCli
from tests.unit.test_catalog import add_marketplaces
from tests.unit.test_claude_config_dir import _move
from tests.unit.test_demo_mode import demo_page, scan_done, until
from tests.unit.test_skills_catalog import PLUGIN, add_skills_marketplace

ORIGIN = "http://127.0.0.1:47800"
POST = {"Origin": ORIGIN, "X-Tool-Request": "1"}
TIDY = f"tidy@{PLUGIN}"
MARKETPLACE = ".claude/plugins/marketplaces/claude-plugins-official/.claude-plugin/marketplace.json"
HOUSE = "---\nname: house-style\ndescription: Our style.\n---\nKeep it plain.\n"


def _home(tmp_path):
    home = make_home(tmp_path, "claude_code/2.1.283", "codex/0.159.2", "cursor/3.21.16")
    write_cursor_fixture_state(home, {})
    add_marketplaces(home)
    linter = json.loads((home / MARKETPLACE).read_text())["plugins"]
    add_skills_marketplace(home)
    # Both helpers write the same marketplace file: list the plugins of both.
    listed = json.loads((home / MARKETPLACE).read_text())
    listed["plugins"] += linter
    (home / MARKETPLACE).write_text(json.dumps(listed))
    return home


@contextmanager
def _page(home):
    run = FakeCli(home)
    app = create_app(lambda: build_inventory(home), token="tok", port=47800, home=home, run=run)
    with TestClient(app, base_url=ORIGIN, follow_redirects=False) as c:
        c.get("/?token=tok")
        c.home, c.run = home, run
        yield c


@pytest.fixture
def client(tmp_path):
    with _page(_home(tmp_path)) as c:
        yield c


def pid(client, folder):
    return next(p["id"] for p in client.get("/api/projects").json() if p["path"] == folder)


def _preview(client, action, chosen, params):
    body = {"action": action, "targets": [{"client": c} for c in chosen], "params": params}
    return client.post("/api/changes/preview", json=body, headers=POST)


def _items(client, kind, project=None, group_key=None):
    params = {"project": project} if project else {}
    groups = client.get("/api/library-list", params=params).json()["groups"]
    return [
        item
        for group in groups
        if group_key is None or group["key"] == group_key
        for item in group["items"]
        if item["kind"] == kind
    ]


def _apply_install(client, kind, actor, item, project=None):
    params = {kind: item}
    if project:
        params["project"] = project
    preview = _preview(client, f"{kind}.install", [actor], params)
    assert preview.status_code == 200, preview.text
    change = preview.json()
    applied = client.post(f"/api/changes/{change['id']}/apply", headers=POST).json()
    assert applied["state"] == "verified", applied.get("error")


def test_a_skill_goes_into_the_project_folder(client):
    home, website = client.home, str(client.home / "work/website")
    params = {"skill": TIDY, "project": pid(client, website)}
    change = _preview(client, "skill.install", ["claude_code"], params).json()
    step = change["steps"][0]
    assert (step["scope"], step["path"], step["reaches"]) == (
        "project",
        f"{website}/.claude/skills/tidy",
        ["claude_code", "cursor"],
    )
    assert change["shared_file_warning"] is True
    apply = client.post(f"/api/changes/{change['id']}/apply", headers=POST).json()
    assert apply["state"] == "verified"
    rows = _items(client, "skill", pid(client, website), group_key="project")
    tidy = next(r for r in rows if r["name"] == "tidy")
    cell = tidy["cells"]["claude_code"]
    assert (cell["state"], cell["where"]) == ("on", "Only this project")
    assert all(r["name"] != "tidy" for r in _items(client, "skill"))
    offers = client.get("/api/library-offers").json()["offers"]
    assert next(r for r in offers if r["id"] == TIDY)["installed"] == []
    undo = client.post(f"/api/changes/{change['id']}/undo", headers=POST).json()
    assert undo["state"] == "undone"
    assert not (home / "work/website/.claude/skills/tidy").exists()


def test_codex_and_cursor_project_folders(client):
    api = str(client.home / "work/api")  # Codex trusts it
    params = {"skill": TIDY, "project": pid(client, api)}
    codex = _preview(client, "skill.install", ["codex"], params).json()
    assert (codex["steps"][0]["path"], codex["steps"][0]["reaches"]) == (
        f"{api}/.agents/skills/tidy",
        ["codex", "cursor"],
    )
    cursor = _preview(client, "skill.install", ["cursor"], params).json()
    assert (cursor["steps"][0]["path"], cursor["steps"][0]["reaches"]) == (
        f"{api}/.cursor/skills/tidy",
        ["cursor"],
    )


def test_a_codex_project_copy_needs_trust(client):
    website = str(client.home / "work/website")
    params = {"skill": TIDY, "project": pid(client, website)}
    answer = _preview(client, "skill.install", ["codex"], params)
    assert (answer.status_code, answer.json()["detail"]) == (
        422,
        "Codex does not trust website yet, so it would not load the skill there.",
    )


def test_a_claude_code_plugin_goes_into_the_project(client):
    website = str(client.home / "work/website")
    settings = client.home / "work/website/.claude/settings.json"
    params = {"plugin": LINTER, "project": pid(client, website)}
    change = _preview(client, "plugin.install", ["claude_code"], params).json()
    step = change["steps"][0]
    assert step["command"] == f"claude plugin install {LINTER} -s project --json"
    assert (step["scope"], step["path"]) == ("project", f"{website}/.claude/settings.json")
    assert change["shared_file_warning"] is True
    # Cursor imports a project's Claude Code plugins too, in that project.
    assert [a["client"] for a in change["after"]] == ["claude_code", "cursor"]
    apply = client.post(f"/api/changes/{change['id']}/apply", headers=POST).json()
    assert apply["state"] == "verified"
    assert json.loads(settings.read_text())["enabledPlugins"][LINTER] is True
    assert client.run.calls[-1][-4:] == [LINTER, "-s", "project", "--json"]
    undo = client.post(f"/api/changes/{change['id']}/undo", headers=POST).json()
    assert undo["state"] == "undone"
    assert client.run.calls[-1][1:3] == ["plugin", "uninstall"]
    assert LINTER not in json.loads(settings.read_text())["enabledPlugins"]


def test_codex_has_no_project_place_for_a_plugin(client):
    website = str(client.home / "work/website")
    params = {"plugin": LINTER, "project": pid(client, website)}
    answer = _preview(client, "plugin.install", ["codex"], params)
    assert (answer.status_code, answer.json()["detail"]) == (
        422,
        "Codex has no project place for a plugin here; add it for all projects.",
    )
    unknown = _preview(client, "plugin.install", ["codex"], {"plugin": LINTER, "project": "nope"})
    assert (unknown.status_code, unknown.json()["detail"]) == (422, "Unknown project.")


@pytest.mark.parametrize(
    ("installer", "actor", "project_only"),
    [("codex", "claude_code", False), ("claude_code", "cursor", True)],
)
def test_skill_cells_offer_a_project_place(client, installer, actor, project_only):
    website = pid(client, str(client.home / "work/website"))
    _apply_install(client, "skill", installer, TIDY, website if project_only else None)
    tidy = next(r for r in _items(client, "skill", website) if r["name"] == "tidy")
    assert tidy["cells"][actor]["add"]["project_place"] is True


@pytest.mark.parametrize(
    ("installer", "actor", "expected"),
    [
        ("codex", "claude_code", (True, None)),
        ("claude_code", "codex", (False, "Codex plugins are for all projects.")),
    ],
)
def test_plugin_cells_say_which_adds_have_a_project_place(client, installer, actor, expected):
    website = pid(client, str(client.home / "work/website"))
    _apply_install(client, "plugin", installer, LINTER)
    linter = next(r for r in _items(client, "plugin", website) if r["name"] == "linter")
    add = linter["cells"][actor]["add"]
    assert (add["project_place"], add["project_hint"]) == expected


def test_cursor_plugin_cells_say_where_to_add_per_project(client):
    """Cursor keeps its plugins in its own database: in a project view its cell says where."""
    website = pid(client, str(client.home / "work/website"))
    _apply_install(client, "plugin", "codex", LINTER)
    plugins = _items(client, "plugin", website)
    cursor = [
        r["cells"]["cursor"]
        for r in plugins
        if r["cells"]["cursor"]["state"] in ("none", "via", "done")
    ]
    assert cursor
    for cell in cursor:
        said = (cell["add"] or {}).get("project_hint") or cell["reason"] or ""
        assert "Customize → Plugins, Install, then choose the project scope." in said, cell
    everywhere = _items(client, "plugin")
    assert everywhere
    for row in everywhere:
        cell = row["cells"]["cursor"]
        assert "Customize" not in ((cell["add"] or {}).get("project_hint") or cell["reason"] or "")


def test_an_add_without_a_project_stays_for_all_projects(client):
    change = _preview(client, "skill.install", ["claude_code"], {"skill": TIDY}).json()
    assert change["steps"][0]["path"] == f"{client.home}/.claude/skills/tidy"
    assert change["steps"][0]["scope"] == "user"


def test_codex_offers_no_project_place_in_a_project_it_does_not_trust(client):
    """website is not trusted by Codex: its skill add goes to all projects and says why."""
    website = pid(client, str(client.home / "work/website"))
    _apply_install(client, "skill", "claude_code", TIDY)
    rows = _items(client, "skill", website)
    add = next(r for r in rows if r["name"] == "tidy")["cells"]["codex"]["add"]
    assert (add["project_place"], add["project_hint"]) == (
        False,
        "Adds for all projects. To add it to website only, trust website in Codex first.",
    )
    api = pid(client, str(client.home / "work/api"))
    rows = _items(client, "skill", api)
    add = next(r for r in rows if r["name"] == "tidy")["cells"]["codex"]["add"]
    assert (add["project_place"], add["project_hint"]) == (True, None)


def test_a_skill_add_into_a_known_project_on_another_disk_previews(client, tmp_path):
    site = tmp_path / "other-disk/site"  # outside the home folder
    site.mkdir(parents=True)
    settings_path = client.home / ".claude.json"
    settings = json.loads(settings_path.read_text())
    settings.setdefault("projects", {})[str(site)] = {"hasTrustDialogAccepted": True}
    settings_path.write_text(json.dumps(settings))
    client.post("/api/rescan", headers=POST)  # a fixture home: no held servers to ask
    params = {"skill": TIDY, "project": pid(client, str(site))}
    change = _preview(client, "skill.install", ["claude_code"], params)
    assert change.status_code == 200
    assert all(step["path"].startswith(str(site)) for step in change.json()["steps"])


def _project_skill(client, project):
    """A skill in the project's own Claude Code folder; Claude Code knows the project."""
    folder = client.home / f"work/{project}/.claude/skills/house-style"
    folder.mkdir(parents=True)
    (folder / "SKILL.md").write_text(HOUSE)
    settings_path = client.home / ".claude.json"
    settings = json.loads(settings_path.read_text())
    known = {"hasTrustDialogAccepted": True}
    settings.setdefault("projects", {})[str(client.home / f"work/{project}")] = known
    settings_path.write_text(json.dumps(settings))
    client.post("/api/rescan", headers=POST)  # a fixture home: no held servers to ask


def test_a_project_skill_copies_into_the_same_project(client):
    _project_skill(client, "api")  # Codex trusts api
    api = str(client.home / "work/api")
    params = {"skill": "project/house-style", "project": pid(client, api)}
    change = _preview(client, "skill.install", ["codex"], params)
    assert change.json()["steps"][0]["path"] == f"{api}/.agents/skills/house-style"
    refused = _preview(client, "skill.install", ["codex"], {"skill": "project/house-style"})
    assert (refused.status_code, refused.json()["detail"]) == (
        422,
        "This skill is in one project only. Pick that project to add it.",
    )
    website = pid(client, str(client.home / "work/website"))
    elsewhere = {"skill": "project/house-style", "project": website}
    missing = _preview(client, "skill.install", ["codex"], elsewhere)
    assert (missing.status_code, missing.json()["detail"]) == (
        422,
        "This skill is not on this computer.",
    )


def test_a_project_skill_for_codex_in_an_untrusted_project_says_trust_first(client):
    _project_skill(client, "untrusted")
    untrusted = pid(client, str(client.home / "work/untrusted"))
    rows = _items(client, "skill", untrusted, group_key="project")
    codex = next(r for r in rows if r["name"] == "house-style")["cells"]["codex"]
    assert (codex["add"], codex["reason"]) == (
        None,
        "To add it to untrusted, trust untrusted in Codex first.",
    )


def test_a_project_skill_copy_says_when_cursor_would_load_it_twice(tmp_path):
    # The medium sample: Codex and Cursor load atlas/.agents/skills/api-style, and Cursor reads
    # Claude Code's project folder too, so a copy for Claude Code reaches Cursor a second time.
    with demo_page(tmp_path) as page:
        until(lambda: scan_done(page), 20)
        atlas = pid(page, str(page.home / "work/atlas"))
        params = {"skill": "project/api-style", "project": atlas}
        change = _preview(page, "skill.install", ["claude_code"], params).json()
        assert change["steps"][0]["reaches"] == ["claude_code", "cursor"]
        cursor = next(e for e in change["after"] if e["client"] == "cursor")
        assert (cursor["word"], cursor["note"]) == (
            "Loads twice",
            "Cursor reads two folders that hold this skill, so it loads the skill twice.",
        )
        page.post(f"/api/changes/{change['id']}/cancel", headers=POST)


def test_a_client_with_the_skill_folder_on_disk_gets_no_copy(client):
    # site is Cursor's project only: Cursor reads site/.claude/skills, Claude Code does not list
    # site, yet a copy for Claude Code would land on the folder that is there.
    folder = client.home / "work/site/.claude/skills/house-style"
    folder.mkdir(parents=True)
    (folder / "SKILL.md").write_text(HOUSE)
    client.post("/api/rescan", headers=POST)  # a fixture home: no held servers to ask
    site = pid(client, str(client.home / "work/site"))
    rows = _items(client, "skill", site, group_key="project")
    cells = next(r for r in rows if r["name"] == "house-style")["cells"]
    assert cells["cursor"]["state"] == "on"
    assert (cells["claude_code"]["add"], cells["claude_code"]["state"]) == (None, "on")


def test_cursor_gets_no_copy_of_a_skill_it_reads_from_claude_codes_project_folder(client):
    # website/.claude/skills/site-style is Claude Code's; Cursor reads that folder too.
    website = pid(client, str(client.home / "work/website"))
    rows = _items(client, "skill", website, group_key="project")
    cursor = next(r for r in rows if r["name"] == "site-style")["cells"]["cursor"]
    assert (cursor["add"], cursor["state"], cursor["route"]) == (
        None,
        "on",
        "through Claude Code's folder",
    )


CHANGED = "{} changed since preview; review the change again"


def _shared(name, actor):
    """The answer to an add that would not be for the project `name` alone."""
    who = {"claude_code": "Claude Code", "codex": "Codex", "cursor": "Cursor"}[actor]
    return (422, {"detail": SHARED_PLACE.format(name=name, client=who)})


def _rescan(client):
    client.post("/api/rescan", headers=POST)  # a fixture home: no held servers to ask


def _know(client, folder):
    """Claude Code knows this folder as a project."""
    path = client.home / ".claude.json"
    settings = json.loads(path.read_text())
    settings["projects"][str(folder)] = {"hasTrustDialogAccepted": True}
    path.write_text(json.dumps(settings))
    _rescan(client)


def _add(client, kind, actor, folder):
    """The preview of adding tidy or linter for one client into the project at `folder`."""
    item = TIDY if kind == "skill" else LINTER
    params = {kind: item, "project": pid(client, str(client.home / folder))}
    return _preview(client, f"{kind}.install", [actor], params)


def _said(answer):
    return (answer.status_code, answer.json())


def _link(path, to):
    """`path` becomes a link to `to`; what was at `path` goes."""
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.exists():
        shutil.rmtree(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.symlink_to(to)


def _stops(client, change, detail):
    """Apply refuses the change: it stays previewed, no file changes and no command runs."""
    before, calls = outside_kitden(client.home), list(client.run.calls)
    made = client.post(f"/api/changes/{change['id']}/apply", headers=POST)
    assert _said(made) == (409, {"detail": detail})
    assert client.get(f"/api/changes/{change['id']}").json()["state"] == "previewed"
    assert outside_kitden(client.home) == before
    assert client.run.calls == calls


@contextmanager
def _round_trip(client, preview):
    """Apply the previewed change, give its first step, then undo it."""
    assert preview.status_code == 200, preview.text
    change = preview.json()
    applied = client.post(f"/api/changes/{change['id']}/apply", headers=POST).json()
    assert applied["state"] == "verified", applied.get("error")
    yield change["steps"][0]
    undone = client.post(f"/api/changes/{change['id']}/undo", headers=POST).json()
    assert undone["state"] == "undone", undone.get("error")


def test_the_home_folder_as_a_project_takes_no_add(client, tmp_path, monkeypatch):
    home = client.home
    config = home / ".codex/config.toml"
    config.write_text(config.read_text() + f'\n[projects."{home}"]\ntrust_level = "trusted"\n')
    _know(client, home)
    before = outside_kitden(home)
    for actor in ("claude_code", "codex", "cursor"):
        assert _said(_add(client, "skill", actor, "")) == _shared(home.name, actor)
    refused = _shared(home.name, "claude_code")
    assert _said(_add(client, "plugin", "claude_code", "")) == refused

    # The same from an online catalog.
    folder = tmp_path / "online/fresh"
    folder.mkdir(parents=True)
    (folder / "SKILL.md").write_text(HOUSE)
    skill = {"name": "fresh", "kind": "skill", "repo": "acme/skills"}
    plugin = {"name": "fresh-plugin", "kind": "plugin", "repo": "acme/plugins"}
    online = {row_key(row): row for row in (skill, plugin)}
    ready = {
        "name": "fresh",
        "path": str(folder),
        "self_contained": True,
        "routes": {"claude_code": "ready"},
        "id": row_key(skill),
        "commit": "a" * 40,
    }
    market = {
        "name": "fresh-market",
        "source": str(tmp_path / "market"),
        "formats": ["claude"],
        "plugin": "fresh-plugin@fresh-market",
    }
    monkeypatch.setattr(Discovery, "get", lambda _, key: {**online[key], "id": key})
    monkeypatch.setattr(Discovery, "skill", lambda _, row, found: dict(ready))
    monkeypatch.setattr(Discovery, "plugin", lambda _, row: dict(market))
    for row in (skill, plugin):
        params = {
            row["kind"]: row["name"],
            "discovery": row_key(row),
            "project": pid(client, str(home)),
        }
        answer = _preview(client, f"{row['kind']}.install", ["claude_code"], params)
        assert _said(answer) == refused, row["kind"]
    assert outside_kitden(home) == before


@pytest.mark.parametrize(
    ("actor", "kind", "link", "target"),
    [
        # The user's own folder that Codex reads beside ~/.agents/skills.
        ("codex", "skill", "work/api/.agents/skills", ".codex/skills"),
        ("claude_code", "skill", "work/website/.claude/skills", ".agents/skills"),
        ("claude_code", "skill", "work/website/.claude/skills", "work/api/.agents/skills"),
        ("claude_code", "skill", "work/website/.claude/skills", ".claude/skills"),
        ("claude_code", "skill", "work/website/.claude/skills", "work/shared"),
        (
            "claude_code",
            "plugin",
            "work/website/.claude/settings.json",
            "work/other/settings.json",
        ),
    ],
)
def test_an_add_that_would_leave_the_project_is_refused(client, actor, kind, link, target):
    to = client.home / target
    if kind == "plugin":
        to.parent.mkdir(parents=True)
        to.write_text("{}\n")
    else:
        to.mkdir(parents=True, exist_ok=True)
    _link(client.home / link, to)
    _rescan(client)
    before = outside_kitden(client.home)
    project = "/".join(link.split("/")[:2])
    answer = _add(client, kind, actor, project)
    assert _said(answer) == _shared(project.split("/")[1], actor)
    assert outside_kitden(client.home) == before
    if link == "work/website/.claude/skills":  # only that add is refused
        plugin = _add(client, "plugin", "claude_code", project)
        assert plugin.status_code == 200, plugin.text
        settings = f"{client.home}/work/website/.claude/settings.json"
        assert plugin.json()["steps"][0]["path"] == settings


@pytest.mark.parametrize(
    ("user", "target", "made"),
    [
        (".codex/skills", "work/api/.agents/skills", True),
        (".agents/skills", "work/API/.agents/skills", True),
        (".agents/skills", "work/API/.agents/skills", False),  # no skills folder yet
        (".agents", "work/API/.agents", False),
        (".codex/skills", "work/api/.agents", True),  # the folder above
    ],
)
def test_a_users_folder_inside_the_project_takes_no_project_add(client, user, target, made):
    home = client.home
    if "API" in target and not (home / "work/API").exists():
        pytest.skip("this disk tells work/API from work/api")
    shutil.rmtree(home / "work/api/.agents")
    (home / "work/api/.agents").mkdir()
    if made:
        (home / "work/api/.agents/skills").mkdir()
    _link(home / user, home / target)
    _rescan(client)
    before = outside_kitden(home)
    assert _said(_add(client, "skill", "codex", "work/api")) == _shared("api", "codex")
    assert outside_kitden(home) == before


def test_a_moved_claude_folder_inside_a_project_takes_no_project_add(tmp_path, monkeypatch):
    home = _home(tmp_path)
    shutil.rmtree(home / "work/website/.claude")
    _move(home, home / "work/website/.claude", monkeypatch)
    with _page(home) as page:  # made last: the app keeps the folders it starts with
        for kind in ("skill", "plugin"):
            answer = _add(page, kind, "claude_code", "work/website")
            assert _said(answer) == _shared("website", "claude_code"), kind
        cursor = _add(page, "skill", "cursor", "work/website")
        assert cursor.status_code == 200, cursor.text


@pytest.mark.parametrize("kind", ["skill", "plugin", "batch"])
def test_a_place_that_changed_stops_apply(client, kind):
    home, website = client.home, client.home / "work/website"
    if kind == "batch":
        # The first row is good; it is not written either.
        rows = [("codex", "work/api"), ("claude_code", "work/website")]
        requests = [
            {
                "id": actor,
                "kind": "skill.install",
                "title": "Add tidy",
                "targets": [{"client": actor}],
                "params": {"skill": TIDY, "project": pid(client, str(home / folder))},
            }
            for actor, folder in rows
        ]
        made = client.post("/api/batch/preview", json={"requests": requests}, headers=POST)
    else:
        made = _add(client, kind, "claude_code", "work/website")
    assert made.status_code == 200, made.text
    if kind == "plugin":  # the same settings, so only the place is another one
        shutil.copytree(website / ".claude", home / "work/other")
        _link(website / ".claude", home / "work/other")
    else:
        (home / "work/shared").mkdir()
        _link(website / ".claude/skills", home / "work/shared")
    _stops(client, made.json(), _shared("website", "claude_code")[1]["detail"])


@pytest.mark.parametrize("kind", ["skill", "plugin"])
@pytest.mark.parametrize("moved", ["work/website", "work"])
def test_a_folder_moved_behind_a_link_stops_apply(client, kind, moved):
    # The old path and the new folder agree with each other now, not with the previewed place.
    made = _add(client, kind, "claude_code", "work/website")
    assert made.status_code == 200, made.text
    old = client.home / moved
    new = client.home / "elsewhere" / old.name
    new.parent.mkdir()
    old.rename(new)
    old.symlink_to(new, target_is_directory=True)
    place = "skills" if kind == "skill" else "settings.json"
    was = client.home / "work/website/.claude" / place
    _stops(client, made.json(), CHANGED.format(was))


def test_a_project_path_that_leads_elsewhere_stops_apply(client):
    work = client.home / "work"
    (work / "fresh").mkdir()
    _link(work / "link", work / "fresh")
    _know(client, work / "link")
    made = _add(client, "plugin", "claude_code", "work/link")
    assert made.status_code == 200, made.text
    _link(work / "link", work / "api")
    _stops(client, made.json(), CHANGED.format(work / "fresh/.claude/settings.json"))


def test_a_link_inside_the_project_is_the_projects_own(client):
    website = client.home / "work/website"
    (website / ".agents/skills").mkdir(parents=True)
    _link(website / ".claude/skills", "../.agents/skills")
    _rescan(client)
    with _round_trip(client, _add(client, "skill", "claude_code", "work/website")) as step:
        assert (step["scope"], step["path"]) == ("project", f"{website}/.agents/skills/tidy")
        assert (website / ".agents/skills/tidy/SKILL.md").is_file()
    assert not (website / ".agents/skills/tidy").exists()


def test_a_first_add_makes_the_folder(client):
    work = client.home / "work"
    shutil.rmtree(work / "website/.claude")
    shutil.rmtree(work / "api/.agents")
    assert not (work / "api/.cursor").exists()
    _rescan(client)
    for kind, actor, folder, place in [
        ("skill", "claude_code", "website", ".claude/skills/tidy"),
        ("skill", "codex", "api", ".agents/skills/tidy"),
        ("skill", "cursor", "api", ".cursor/skills/tidy"),
        ("plugin", "claude_code", "website", ".claude/settings.json"),
    ]:
        with _round_trip(client, _add(client, kind, actor, f"work/{folder}")) as step:
            assert step["path"] == str(work / folder / place)
            assert (work / folder / place).exists()
        if kind == "skill":
            assert not (work / folder / place).exists()
        else:
            assert LINTER not in (work / folder / place).read_text()


def _add_skills(client, actor, folder):
    """The preview of adding toolbox's skills for one client into the project at `folder`."""
    params = {"plugin": PLUGIN, "project": pid(client, str(client.home / folder))}
    return _preview(client, "plugin.skills", [actor], params)


@pytest.mark.parametrize(
    ("actor", "folder", "names"),
    [
        # Claude Code has brainstorming from superpowers.
        ("claude_code", ".claude/skills", ["tidy"]),
        ("codex", ".agents/skills", ["brainstorming", "tidy"]),
    ],
)
def test_a_plugins_skills_go_into_the_project(client, actor, folder, names):
    place, before = client.home / "work/api" / folder, outside_kitden(client.home / folder)
    preview = _add_skills(client, actor, "work/api")
    steps = preview.json()["steps"]
    assert [(s["name"], s["scope"]) for s in steps] == [(name, "project") for name in names]
    with _round_trip(client, preview):
        for name in names:
            assert (place / name / "SKILL.md").is_file()
        assert outside_kitden(client.home / folder) == before
        who = "Claude Code" if actor == "claude_code" else "Codex"
        assert _said(_add_skills(client, actor, "work/api")) == (
            422,
            {"detail": f"{who} has every skill in toolbox it can use"},
        )
    assert not any((place / name).exists() for name in names)


def test_a_plugins_skills_need_codexs_trust(client):
    assert _said(_add_skills(client, "codex", "work/website")) == (
        422,
        {"detail": "Codex does not trust website yet, so it would not load the skill there."},
    )


def test_a_plugins_skills_do_not_go_into_the_home_folder(client):
    home = client.home
    config = home / ".codex/config.toml"
    config.write_text(config.read_text() + f'\n[projects."{home}"]\ntrust_level = "trusted"\n')
    _know(client, home)
    for actor in ("claude_code", "codex"):
        assert _said(_add_skills(client, actor, "")) == _shared(home.name, actor)


def test_a_plugins_skills_do_not_leave_the_project(client):
    to = client.home / "work/shared"
    to.mkdir()
    _link(client.home / "work/website/.claude/skills", to)
    _rescan(client)
    before = outside_kitden(client.home)
    refused = _shared("website", "claude_code")
    assert _said(_add_skills(client, "claude_code", "work/website")) == refused
    assert outside_kitden(client.home) == before


def test_a_file_in_the_way_is_another_place_and_a_link_loop_counts_as_the_same(tmp_path):
    (tmp_path / "user").write_text("")
    (tmp_path / "project").mkdir()
    assert not same_place(tmp_path / "user/skills", tmp_path / "project/skills")
    (tmp_path / "loop").symlink_to(tmp_path / "loop")
    assert same_place(tmp_path / "loop", tmp_path / "project")


def test_a_plugins_skills_skip_what_the_project_has(client):
    tidy = client.home / "work/api/.agents/skills/tidy"
    tidy.mkdir(parents=True)
    (tidy / "SKILL.md").write_text(HOUSE)
    _rescan(client)
    preview = _add_skills(client, "codex", "work/api")
    change = preview.json()
    assert [s["name"] for s in change["steps"]] == ["brainstorming"]
    assert {"name": "tidy", "why": "Codex already has it"} in change["left_out"]
    with _round_trip(client, preview):
        assert (tidy.parent / "brainstorming").is_dir()
    assert not (tidy.parent / "brainstorming").exists()
    assert (tidy / "SKILL.md").read_text() == HOUSE


def test_the_pair_answer_says_what_the_project_cannot_take(tmp_path):
    pair = [{"client": "claude_code"}, {"client": "codex"}]
    changed = (422, {"detail": "The comparison changed. Compare the clients again."})

    def compared(page, project=None):
        """The rows the pair can fill, and those it cannot, by name."""
        params = {"show": "diff", "pair": "1", "hidden": "cursor"}
        if project:
            params["project"] = project
        answer = page.get("/api/library-list", params=params)
        assert answer.status_code == 200
        rows = [item for group in answer.json()["groups"] for item in group["items"]]
        assert not any("mirror" in row and "mirror_held" in row for row in rows)
        goes = {row["name"]: row["mirror"] for row in rows if "mirror" in row}
        held = {row["name"]: row["mirror_held"] for row in rows if "mirror_held" in row}
        return answer.json()["missing"], goes, held

    def preview(page, project, keys):
        body = {
            "action": "project.align",
            "targets": pair,
            "params": {"project": project, "chosen": keys},
        }
        return page.post("/api/changes/preview", json=body, headers=POST)

    with demo_page(tmp_path / "demo") as page:
        until(lambda: scan_done(page))
        atlas = pid(page, str(page.home / "work/atlas"))
        website = pid(page, str(page.home / "work/website"))
        _, goes, held = compared(page)
        assert held == {}
        old = goes["superpowers"]["key"]

        missing, goes, held = compared(page, website)
        trust = PROJECT_TRUST.format(name="website")
        assert missing is True
        assert held == {"brandkit": trust, "release-notes": trust}
        assert goes
        assert {offer["to"] for offer in goes.values()} == {"claude_code"}

        missing, goes, held = compared(page, atlas)
        assert missing is True
        assert held == {"superpowers": CODEX_PROJECT}
        good = [offer["key"] for offer in goes.values()]
        assert {offer["to"] for offer in goes.values()} == {"claude_code", "codex"}
        assert _said(preview(page, atlas, [old])) == changed
        assert _said(preview(page, atlas, [*good, old])) == changed

        made = preview(page, atlas, good)
        assert made.status_code == 200, made.text
        steps = made.json()["steps"]
        assert {step["scope"] for step in steps} == {"project"}

        # The copies that could go are there: only what atlas cannot take is left.
        applied = page.post(f"/api/changes/{made.json()['id']}/apply", headers=POST).json()
        assert applied["state"] == "verified", applied.get("error")
        assert compared(page, atlas) == (True, {}, {"superpowers": CODEX_PROJECT})
        assert _said(preview(page, atlas, [old])) == changed


def _repo(home, folder="work/website"):
    """That project as a repository's main folder."""
    root = home / folder
    (root / ".git").mkdir()
    return root


def _links(root):
    skills = root / ".claude/kitden-shared/.claude/skills"
    return sorted(p.name for p in skills.iterdir()) if skills.is_dir() else []


def _verb(client, change, verb):
    return client.post(f"/api/changes/{change['id']}/{verb}", headers=POST).json()


def test_a_skill_added_to_a_repository_gets_its_link_and_undo_takes_it(client):
    root = _repo(client.home)
    params = {"skill": TIDY, "project": pid(client, str(root))}
    change = _preview(client, "skill.install", ["claude_code"], params).json()
    assert [(s["mechanism"], s["name"]) for s in change["steps"]] == [
        ("copy_folder", "tidy"),
        ("link_skill", "tidy"),
    ]
    assert change["target"]["project"] == str(root)
    assert {"note": SHARED_FOLDER.format(folder="website")} in change["after"]
    assert _verb(client, change, "apply")["state"] == "verified"
    assert _links(root) == ["tidy"]
    rows = _items(client, "skill", pid(client, str(root)), group_key="project")
    assert [r["name"] for r in rows].count("tidy") == 1  # Kitden's own scan sees one copy
    assert _verb(client, change, "undo")["state"] == "undone"
    assert not (root / ".claude/kitden-shared").exists()


def test_two_skills_in_the_tray_and_two_removes_in_the_tray(client):
    root = _repo(client.home)
    place = pid(client, str(root))

    def row(name, kind, targets, params):
        return {"id": name, "kind": kind, "title": name, "targets": targets, "params": params}

    adds = [
        row(n, "skill.install", [{"client": "claude_code"}], {"skill": skill, "project": place})
        for n, skill in (("tidy", TIDY), ("docker-expert", "docker-expert@skills"))
    ]
    made = client.post("/api/batch/preview", json={"requests": adds}, headers=POST).json()
    assert _verb(client, made, "apply")["state"] == "verified"
    assert _links(root) == ["docker-expert", "tidy"]
    items = client.get("/api/items?client=claude_code&kind=skill").json()
    ids = {i["name"]: i["id"] for i in items if i.get("project") == str(root)}
    gone = [row(n, "skill.remove", [{"item": ids[n]}], {}) for n in ("tidy", "docker-expert")]
    out = client.post("/api/batch/preview", json={"requests": gone}, headers=POST).json()
    assert _verb(client, out, "apply")["state"] == "verified"
    assert not (root / ".claude/kitden-shared").exists()
    assert _verb(client, out, "undo")["state"] == "undone"
    assert _links(root) == ["docker-expert", "tidy"]


@pytest.mark.parametrize(
    "why",
    [
        "no git",
        "worktree",
        "bad json",
        "not a list",
        "hard link",
        "foreign folder",
        "linked skills",
    ],
)
def test_where_kitden_cannot_link_the_add_is_the_ordinary_add(client, why):
    root = client.home / "work/website"
    local, inside = root / ".claude/settings.local.json", root / ".claude"
    inside.mkdir(exist_ok=True)
    if why == "worktree":
        (root / ".git").write_text("gitdir: /elsewhere/.git/worktrees/website\n")
    elif why != "no git":
        (root / ".git").mkdir()
    if why == "bad json":
        local.write_text("{ // mine\n}")
    elif why == "not a list":
        local.write_text('{"permissions": {"additionalDirectories": "x"}}')
    elif why == "hard link":
        (root / "twin.json").write_text("{}")
        local.unlink(missing_ok=True)
        os.link(root / "twin.json", local)
    elif why == "foreign folder":
        (inside / "kitden-shared").mkdir()
    elif why == "linked skills":
        if (inside / "skills").exists():
            shutil.rmtree(inside / "skills")
        (root / "own-skills").mkdir()
        (inside / "skills").symlink_to(root / "own-skills")
    before = local.read_bytes() if local.exists() else None
    params = {"skill": TIDY, "project": pid(client, str(root))}
    change = _preview(client, "skill.install", ["claude_code"], params).json()
    assert [s["mechanism"] for s in change["steps"]] == ["copy_folder"]
    assert not any("kitden-shared" in (a.get("note") or "") for a in change["after"])
    assert _verb(client, change, "apply")["state"] == "verified"
    assert (local.read_bytes() if local.exists() else None) == before


def test_undo_of_a_rule_made_before_the_first_link_still_works(client):
    root = _repo(client.home)
    local, place = root / ".claude/settings.local.json", pid(client, str(root))
    items = client.get("/api/items?client=claude_code&kind=skill").json()
    style = next(i for i in items if i["name"] == "site-style" and i["project"] == str(root))
    row = {
        "id": "r1",
        "kind": "skill.rule",
        "title": "Turn it off",
        "targets": [{"client": "claude_code", "item": style["id"]}],
        "params": {"scope": "project", "off": True, "project": place},
    }
    rule = client.post("/api/batch/preview", json={"requests": [row]}, headers=POST).json()
    assert _verb(client, rule, "apply")["state"] == "verified"
    assert json.loads(local.read_text())["skillOverrides"] == {"site-style": "off"}
    params = {"skill": TIDY, "project": place}
    add = _preview(client, "skill.install", ["claude_code"], params).json()
    assert _verb(client, add, "apply")["state"] == "verified"
    shared = [f"{root}/.claude/kitden-shared"]
    assert json.loads(local.read_text())["permissions"]["additionalDirectories"] == shared
    assert _verb(client, rule, "undo")["state"] == "undone"
    left = json.loads(local.read_text())
    assert "site-style" not in left.get("skillOverrides", {})
    assert left["permissions"]["additionalDirectories"] == shared
