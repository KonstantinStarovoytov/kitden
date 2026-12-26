"""Where a Kit's references come from (sender) and what a project holds for one (recipient).

Sandbox homes only, with offline catalog answers. Sandbox A shares; sandbox B compares.
"""

import json
import logging
import os
import shutil
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from kitden import discovery, kits
from kitden.changes.backup import ChangeStore
from kitden.changes.engine import Engine
from kitden.clients.choice import set_client
from kitden.clients.cursor import REACTIVE_KEY
from kitden.discovery import Discovery
from kitden.gateways import data_dir
from kitden.kit_files import MAX_BYTES, MAX_FILES, PackageSkill, export_package, package_file
from kitden.kits import KitPlugin, KitServer, KitSkill, compare_kit, export_kit, parse_kit
from kitden.model import (
    ChangeState,
    ClientStatus,
    FolderRemoval,
    ItemKind,
    ReadStatus,
    Scope,
    UnknownReason,
)
from kitden.views import kit_sources
from kitden.views.inventory import build_inventory, default_adapters
from kitden.views.kit_sources import (
    CHANGED,
    DIFFERENT,
    MATCHES,
    NAME_TAKEN,
    NO_REFERENCE,
    NOT_DOWNLOADED,
    NOT_HERE,
    NOT_SHARED,
    NOT_THIS,
    PLUGIN_PART,
    READERS_UNKNOWN,
    RENAMED,
    TARGET_TAKEN,
    TARGET_UNKNOWN,
    TARGET_UNREAD,
    Candidate,
    Exclusion,
    kit_target,
    local_scope,
    match_public_copy,
    share_candidates,
    target_problem,
)
from kitden.web.app import create_app
from tests.conftest import (
    cursor_db,
    cursor_state_rows,
    make_home,
    write_cursor_fixture_state,
    write_cursor_state,
)

ORIGIN = "http://127.0.0.1:47800"
POST = {"Origin": ORIGIN, "X-Tool-Request": "1"}
PUBLIC = "demo-owner/review-skills"
COMMIT = "c0ffee" + "0" * 34
REVIEWS = "https://reviews.example.org/mcp"
# Invented private markers: none may appear in a candidate, a reason, an export or a log.
MARK = "zqx-private-marker-4417"
PRIVATE_REPO = "zqx-acme-private/zqx-secret-skills"
PRIVATE_SKILL = "zqx-private-skill-4417"
FILES = {
    "skills/review/SKILL.md": "---\nname: review\ndescription: Review a change.\n---\nRead it.\n",
    "skills/review/checklist.md": "1. Tests pass.\n",
    "skills/lint/SKILL.md": "---\nname: lint\ndescription: Lint the code.\n---\nRun lint.\n",
    # A public skill with no front matter: a client names it by its folder.
    "skills/plain/SKILL.md": "Keep it plain.\n",
    ".claude-plugin/marketplace.json": json.dumps(
        {"name": "demo-market", "plugins": [{"name": "team-tools", "description": "Tools."}]}
    ),
}
REGISTRY = "https://registry.modelcontextprotocol.io/v0.1/servers"
ACTIVE = {"io.modelcontextprotocol.registry/official": {"status": "active"}}
SERVER = {
    "name": "org.example/reviews",
    "version": "1.0.0",
    "description": "Reviews.",
    "remotes": [{"type": "streamable-http", "url": REVIEWS}],
}


def offline_catalog(monkeypatch):
    """The public repository and the registry, answered from the tables above."""

    def read(url):
        if url == f"https://api.github.com/repos/{PUBLIC}/commits/HEAD":
            return {"sha": COMMIT}
        if url == f"https://api.github.com/repos/{PUBLIC}/git/trees/{COMMIT}?recursive=1":
            return {"tree": [{"path": p, "type": "blob", "mode": "100644"} for p in FILES]}
        if url.startswith(REGISTRY):
            return {"servers": [{"server": SERVER, "_meta": ACTIVE}]}
        if url == discovery.raw_url(PUBLIC, COMMIT, ".claude-plugin/marketplace.json"):
            return json.loads(FILES[".claude-plugin/marketplace.json"])
        raise AssertionError(url)

    def fetch(url):
        for path, text in FILES.items():
            if url == discovery.raw_url(PUBLIC, COMMIT, path):
                return text.encode()
        raise AssertionError(url)

    monkeypatch.setattr(discovery, "read_json", read)
    monkeypatch.setattr(discovery, "download", fetch)


def install_from_catalog(home: Path, name: str, client: str) -> None:
    """Kitden's own add of a public catalog skill: search, preview, apply."""
    app = create_app(lambda: build_inventory(home), token="tok", port=47800, home=home)
    with TestClient(app, base_url=ORIGIN) as page:
        page.get("/?token=tok")
        found = page.post(
            "/api/discovery/search",
            json={"source": PUBLIC, "query": name, "kind": "skill"},
            headers=POST,
        )
        row = found.json()["results"][0]
        body = {
            "action": "skill.install",
            "targets": [{"client": client}],
            "params": {"skill": name, "discovery": row["id"]},
        }
        change = page.post("/api/changes/preview", json=body, headers=POST).json()
        applied = page.post(f"/api/changes/{change['id']}/apply", headers=POST).json()
        assert applied["state"] == "verified", applied


def public_files(name: str) -> dict[str, str]:
    prefix = f"skills/{name}/"
    return {p.removeprefix(prefix): t for p, t in FILES.items() if p.startswith(prefix)}


def write_skill(folder: Path, files: dict[str, str]) -> None:
    for rel, text in files.items():
        (folder / rel).parent.mkdir(parents=True, exist_ok=True)
        (folder / rel).write_text(text)


def edit_json(path: Path, change) -> None:
    data = json.loads(path.read_text())
    change(data)
    path.write_text(json.dumps(data))


def found(home: Path) -> dict:
    """What the server holds: inventory, client adapters, catalog cache and change history."""
    engine = Engine(ChangeStore(data_dir(home)), run=lambda *_: pytest.fail("no command"))
    return {
        "inventory": build_inventory(home),
        "adapters": {a.id: a for a in default_adapters(home)},
        "discovery": Discovery(home),
        "changes": list(engine.changes.values()),
    }


def item_id(inventory, client: str, name: str, kind: ItemKind = ItemKind.SKILL) -> str:
    (one,) = [
        i for i in inventory.items if i.client == client and i.kind is kind and i.name == name
    ]
    return one.id


def snapshot(home: Path) -> dict:
    return {
        str(p): (p.stat().st_size, p.stat().st_mtime_ns)
        for p in sorted(home.rglob("*"))
        if p.is_file() and not p.is_symlink()
    }


@pytest.fixture
def no_network_or_install(monkeypatch):
    """From here on: no catalog read, no download, no install or sign-in."""

    def refuse(*args, **kwargs):
        raise AssertionError("no network, install or sign-in here")

    for name in ("read_json", "download", "tree_nodes", "access_needed"):
        monkeypatch.setattr(discovery, name, refuse)
    for name in ("checkout", "skill", "plugin", "details", "search", "tree"):
        monkeypatch.setattr(Discovery, name, refuse)
    monkeypatch.setattr(Engine, "preview", refuse)
    monkeypatch.setattr(Engine, "apply", refuse)


# --- Sandbox A: the sender -------------------------------------------------------------------


def make_sandbox_a(root: Path, monkeypatch):
    """The sender's home: a skill added through Kitden, hand copies, private items."""
    offline_catalog(monkeypatch)
    home = make_home(root, "claude_code/2.1.283", "codex/0.159.2")
    Discovery(home).add_source(PUBLIC)
    install_from_catalog(home, "review", "claude_code")
    skills = home / ".claude/skills"
    # A copy made by hand: the same files as the public lint, with no record of where from.
    write_skill(skills / "lint", public_files("lint"))
    # A private skill whose text names a private repository like a public address.
    write_skill(
        skills / PRIVATE_SKILL,
        {
            "SKILL.md": f"---\nname: {PRIVATE_SKILL}\ndescription: {MARK} notes.\n---\n"
            f"From https://github.com/{PRIVATE_REPO} and {home}/{MARK}.\n"
        },
    )
    known = home / ".claude/plugins/known_marketplaces.json"
    edit_json(
        known,
        lambda d: d.update(
            {
                "demo-market": {"source": {"source": "github", "repo": PUBLIC}},
                "zqx-private-market": {"source": {"source": "github", "repo": PRIVATE_REPO}},
            }
        ),
    )
    edit_json(
        home / ".claude/plugins/installed_plugins.json",
        lambda d: d["plugins"].update(
            {"team-tools@demo-market": [], f"{MARK}@zqx-private-market": []}
        ),
    )
    edit_json(
        home / ".claude/settings.json",
        lambda d: d["enabledPlugins"].update(
            {"team-tools@demo-market": True, f"{MARK}@zqx-private-market": True}
        ),
    )
    edit_json(
        home / ".claude.json",
        lambda d: d["mcpServers"].update(
            {
                "reviews": {"type": "http", "url": REVIEWS},
                MARK: {"type": "http", "url": f"https://{MARK}.internal/mcp"},
            }
        ),
    )
    source = Discovery(home)
    rows = {
        "plugin": source.search(PUBLIC, "team", "plugin")["results"][0]["id"],
        "server": source.search("mcp-registry", "reviews", "mcp")["results"][0]["id"],
        "lint": source.search(PUBLIC, "lint", "skill")["results"][0]["id"],
        "review": source.search(PUBLIC, "review", "skill")["results"][0]["id"],
    }
    return home, home / "work/website", rows


@pytest.fixture
def sandbox_a(tmp_path, monkeypatch):
    return make_sandbox_a(tmp_path, monkeypatch)


def share(home: Path, project: Path, selected, chosen=None, client="claude_code"):
    held = found(home)
    return share_candidates(
        held["inventory"],
        held["adapters"],
        held["discovery"],
        held["changes"],
        str(project),
        client,
        selected,
        chosen,
    )


def test_sandbox_a_shares_a_public_skill_and_reminders_and_leaves_out_private_items(
    sandbox_a, no_network_or_install, caplog
):
    home, project, rows = sandbox_a
    caplog.set_level(logging.DEBUG)
    inventory = build_inventory(home)
    ids = {
        "review": item_id(inventory, "claude_code", "review"),
        "lint": item_id(inventory, "claude_code", "lint"),
        "private": item_id(inventory, "claude_code", PRIVATE_SKILL),
        "plugin": item_id(inventory, "claude_code", "team-tools@demo-market", ItemKind.PLUGIN),
        "private plugin": item_id(
            inventory, "claude_code", f"{MARK}@zqx-private-market", ItemKind.PLUGIN
        ),
        "server": item_id(inventory, "claude_code", "reviews", ItemKind.MCP_SERVER),
        "private server": item_id(inventory, "claude_code", MARK, ItemKind.MCP_SERVER),
        "project skill": item_id(inventory, "claude_code", "site-style"),
    }
    hooks = [i.id for i in inventory.items if i.kind is ItemKind.HOOK and i.client == "claude_code"]
    before = snapshot(home)
    chosen = {
        ids["plugin"]: rows["plugin"],
        ids["server"]: rows["server"],
        # The sender picks the public plugin for the private one too: it does not match.
        ids["private plugin"]: rows["plugin"],
        ids["private server"]: rows["server"],
    }
    out = share(home, project, [*ids.values(), hooks[0]], chosen)

    assert [c.ref for c in out.candidates] == [
        KitSkill("review", PUBLIC, COMMIT, "skills/review"),
        kit_sources.KitPlugin("team-tools", PUBLIC),
        kit_sources.KitServer("org.example/reviews"),
    ]
    assert all(c.label is None for c in out.candidates)
    assert {e.item: e.reason for e in out.excluded} == {
        ids["lint"]: NO_REFERENCE,  # same files as the public copy, but no record
        ids["private"]: NO_REFERENCE,
        ids["private plugin"]: NOT_THIS,
        ids["private server"]: NOT_THIS,
        ids["project skill"]: NO_REFERENCE,
        hooks[0]: NOT_SHARED,
    }
    exported = export_kit([c.ref for c in out.candidates])
    assert exported == (
        '{\n  "version": 1,\n  "items": [\n'
        '    {\n      "kind": "skill",\n      "name": "review",\n'
        f'      "repo": "{PUBLIC}",\n      "commit": "{COMMIT}",\n'
        '      "path": "skills/review"\n    },\n'
        f'    {{\n      "kind": "plugin",\n      "name": "team-tools",\n      "repo": "{PUBLIC}"\n'
        "    },\n"
        '    {\n      "kind": "mcp",\n      "registry": "org.example/reviews"\n    }\n  ]\n}\n'
    )
    shown = repr(out) + exported + caplog.text
    for marker in (MARK, PRIVATE_REPO, PRIVATE_SKILL, str(home), "zqx"):
        assert marker not in shown
    # A catalog result's id stays on the server.
    for row in rows.values():
        assert row not in shown
    assert snapshot(home) == before


def test_a_plugins_skill_is_not_shared_on_its_own(sandbox_a):
    home, _, rows = sandbox_a
    part = item_id(build_inventory(home), "claude_code", "brainstorming")
    # Claude Code loads superpowers in this project; its skill goes with the plugin.
    out = share(home, home / "work/api", [part], {part: rows["review"]})
    assert out.excluded == (Exclusion(part, PLUGIN_PART),)


def test_without_a_pick_the_source_of_a_plugin_or_server_is_unknown(sandbox_a):
    home, project, _ = sandbox_a
    inventory = build_inventory(home)
    plugin = item_id(inventory, "claude_code", "team-tools@demo-market", ItemKind.PLUGIN)
    server = item_id(inventory, "claude_code", "reviews", ItemKind.MCP_SERVER)
    out = share(home, project, [plugin, server])
    assert out.candidates == ()
    assert out.excluded == (Exclusion(plugin, NO_REFERENCE), Exclusion(server, NO_REFERENCE))


def test_a_plugin_from_another_marketplace_source_is_not_that_catalog_plugin(sandbox_a):
    home, project, rows = sandbox_a
    edit_json(
        home / ".claude/plugins/known_marketplaces.json",
        lambda d: d.update({"demo-market": {"source": {"source": "github", "repo": PRIVATE_REPO}}}),
    )
    inventory = build_inventory(home)
    plugin = item_id(inventory, "claude_code", "team-tools@demo-market", ItemKind.PLUGIN)
    out = share(home, project, [plugin], {plugin: rows["plugin"]})
    assert out.excluded == (Exclusion(plugin, NOT_THIS),)


def test_an_older_install_matches_a_public_copy_the_sender_picks(sandbox_a, monkeypatch):
    home, project, rows = sandbox_a
    lint = item_id(build_inventory(home), "claude_code", "lint")
    # Not on this computer yet: nothing is downloaded to check it.
    out = share(home, project, [lint], {lint: rows["lint"]})
    assert out.excluded == (Exclusion(lint, NOT_DOWNLOADED),)
    # Once the catalog has downloaded that commit (as a preview does), the files are compared.
    held = Discovery(home)
    held.checkout(PUBLIC, COMMIT, "skills/lint")
    out = share(home, project, [lint], {lint: rows["lint"]})
    assert out.candidates == (
        Candidate(lint, KitSkill("lint", PUBLIC, COMMIT, "skills/lint"), MATCHES),
    )
    # Different local files: skipped.
    (home / ".claude/skills/lint/SKILL.md").write_text("---\nname: lint\n---\nMine.\n")
    out = share(home, project, [lint], {lint: rows["lint"]})
    assert out.excluded == (Exclusion(lint, DIFFERENT),)


def test_the_explicit_match_needs_a_pinned_catalog_skill(sandbox_a):
    home, _, rows = sandbox_a
    inventory = build_inventory(home)
    lint = next(i for i in inventory.items if i.name == "lint")
    source = Discovery(home)
    assert match_public_copy(source, lint, rows["plugin"]) == Exclusion(lint.id, NOT_THIS)
    assert match_public_copy(source, lint, "0" * 24).reason == "Search the catalog again"
    assert match_public_copy(source, lint, "not an id").reason == "Search the catalog again"


def test_a_change_between_selecting_and_assembling(sandbox_a):
    home, project, rows = sandbox_a
    inventory = build_inventory(home)
    review = item_id(inventory, "claude_code", "review")
    server = item_id(inventory, "claude_code", "reviews", ItemKind.MCP_SERVER)
    assert len(share(home, project, [review]).candidates) == 1
    # After the choice: the skill's files are edited and the server entry is gone.
    (home / ".claude/skills/review/checklist.md").write_text("1. Ship it.\n")
    edit_json(home / ".claude.json", lambda d: d["mcpServers"].pop("reviews"))
    out = share(home, project, [review, server], {server: rows["server"]})
    assert out.candidates == ()
    assert out.excluded == (Exclusion(review, CHANGED), Exclusion(server, NOT_HERE))


def test_a_changed_download_is_not_trusted(sandbox_a):
    home, project, _ = sandbox_a
    review = item_id(build_inventory(home), "claude_code", "review")
    cached = Discovery(home).cached(PUBLIC, COMMIT, "skills/review")
    assert cached is not None
    (cached / "checklist.md").write_text("changed\n")
    assert share(home, project, [review]).excluded == (
        Exclusion(review, "Its files could not be checked"),
    )


def test_undone_stale_and_unsure_history_is_ignored(sandbox_a):
    home, project, _ = sandbox_a
    held = found(home)
    review = item_id(held["inventory"], "claude_code", "review")
    (installed,) = held["changes"]
    assert installed.state is ChangeState.VERIFIED

    def with_changes(changes):
        return share_candidates(
            held["inventory"],
            held["adapters"],
            held["discovery"],
            changes,
            str(project),
            "claude_code",
            [review],
        )

    assert len(with_changes([installed]).candidates) == 1
    for state in (ChangeState.UNDONE, ChangeState.UNDO_BLOCKED, ChangeState.PREVIEWED):
        out = with_changes([replace(installed, state=state)])
        assert out.excluded == (Exclusion(review, NO_REFERENCE),), state
    # A later applied change at the same folder that is not this install (a removal).
    (step,) = installed.steps
    assert step.copy is not None
    removal = FolderRemoval(path=step.copy.target, content_hash=None)
    later = replace(
        installed,
        id="z-later",
        action="skill.remove",
        applied_order=installed.applied_order + 1,
        steps=[replace(step, copy=None, removal=removal)],
    )
    assert with_changes([installed, later]).excluded == (Exclusion(review, NO_REFERENCE),)
    # Two records applied as one cannot tell which one is there.
    twin = replace(installed, id=installed.id + "x")
    assert with_changes([installed, twin]).excluded == (Exclusion(review, NO_REFERENCE),)
    # A request that names no catalog result.
    plain = replace(installed, request=[{"action": "skill.install", "params": {}}])
    assert with_changes([plain]).excluded == (Exclusion(review, NO_REFERENCE),)


def test_a_project_and_client_must_be_known_and_on(sandbox_a):
    home, project, _ = sandbox_a
    review = item_id(build_inventory(home), "claude_code", "review")
    with pytest.raises(ValueError, match="project Kitden knows"):
        share(home, home / "work/unknown", [review])
    with pytest.raises(ValueError, match="no longer on this computer"):
        share(home, home / "work/deleted-project", [review])
    with pytest.raises(ValueError, match="Cursor is not on this computer"):
        share(home, project, [review], client="cursor")
    # Another client's item is not in this client's place.
    out = share(home, home / "work/api", [review], client="codex")
    assert out.excluded == (Exclusion(review, NOT_HERE),)


def test_only_the_selected_folders_are_read(sandbox_a, monkeypatch):
    home, project, _ = sandbox_a
    review = item_id(build_inventory(home), "claude_code", "review")
    read = []
    real = kit_sources.digest

    def counted(folder):
        read.append(Path(folder).name)
        return real(folder)

    monkeypatch.setattr(kit_sources, "digest", counted)
    share(home, project, [review])
    # The local folder and the downloaded copy at the recorded commit, nothing else.
    assert sorted(read) == ["review", "review"]


# --- Sandbox B: the recipient ----------------------------------------------------------------


def make_sandbox_b(root: Path, monkeypatch):
    """The recipient's home: review added through Kitden, a lint with its own files."""
    offline_catalog(monkeypatch)
    home = make_home(root, "claude_code/2.1.283", "codex/0.159.2")
    Discovery(home).add_source(PUBLIC)
    install_from_catalog(home, "review", "codex")  # the identical skill, added by Kitden
    project = home / "work/api"
    skills = project / ".agents/skills"
    # The public lint was downloaded once (a preview did it); the local one has other files.
    Discovery(home).checkout(PUBLIC, COMMIT, "skills/lint")
    write_skill(skills / "lint", {"SKILL.md": "---\nname: lint\n---\nMy own rules.\n"})
    return home, project


@pytest.fixture
def sandbox_b(tmp_path, monkeypatch):
    return make_sandbox_b(tmp_path, monkeypatch)


def recipient_kit():
    rows = [
        KitSkill("review", PUBLIC, COMMIT, "skills/review"),  # identical
        KitSkill("lint", PUBLIC, COMMIT, "skills/lint"),  # conflicting same name
        KitSkill("api-style", PUBLIC, COMMIT, "skills/api-style"),  # unknown, unmanaged
        KitSkill("pixel-art", PUBLIC, COMMIT, "skills/pixel-art"),  # turned off
        KitSkill("docker-expert", PUBLIC, COMMIT, "skills/docker-expert"),  # two copies
        KitSkill("absent", PUBLIC, COMMIT, "skills/absent"),  # genuinely missing
        kit_sources.KitPlugin("team-tools", PUBLIC),
        kit_sources.KitServer("org.example/reviews"),
    ]
    return parse_kit(export_kit(rows))


def compare(home: Path, project: Path, kit, client="codex"):
    held = found(home)
    scope = local_scope(
        held["inventory"],
        held["discovery"],
        held["changes"],
        str(project),
        client,
        kit,
        held["adapters"],
    )
    return scope, {r.name: (r.status, r.can_proceed) for r in compare_kit(kit, scope)}


def test_sandbox_b_compares_each_kind_of_local_copy(sandbox_b, no_network_or_install, caplog):
    home, project = sandbox_b
    caplog.set_level(logging.DEBUG)
    before = snapshot(home)
    scope, rows = compare(home, project, recipient_kit())
    assert scope.complete and scope.unavailable is None
    assert rows == {
        "review": ("Already here", False),
        "lint": ("Cannot verify", False),  # other files, from nowhere Kitden knows
        "api-style": ("Cannot verify", False),
        "pixel-art": ("Off", False),
        "docker-expert": ("Multiple copies", False),
        "absent": ("Missing", True),
        "team-tools": ("Review separately", False),
        "org.example/reviews": ("Check access", False),
    }
    assert caplog.text == ""
    assert snapshot(home) == before


def test_an_unmanaged_copy_with_the_public_files_is_same_files(sandbox_b):
    home, project = sandbox_b
    write_skill(project / ".agents/skills/lint", public_files("lint"))
    _, rows = compare(home, project, recipient_kit())
    assert rows["lint"] == ("Same files", False)


def test_a_folder_installed_from_another_commit_is_a_different_source(sandbox_b):
    home, project = sandbox_b
    other = parse_kit(export_kit([KitSkill("review", PUBLIC, "d" * 40, "skills/review")]))
    _, rows = compare(home, project, other)
    assert rows == {"review": ("Different source", False)}


def test_an_unread_client_file_makes_missing_unsure(sandbox_b):
    home, project = sandbox_b
    (project / ".codex/config.toml").write_text("not = [toml")
    scope, rows = compare(home, project, recipient_kit())
    assert not scope.complete
    assert rows["absent"] == ("Cannot verify", False)


def test_a_turned_off_client_or_a_missing_project_is_unavailable(sandbox_b, monkeypatch):
    home, project = sandbox_b
    monkeypatch.setattr(kit_sources, "digest", lambda _: pytest.fail("nothing is read"))
    set_client(home, "codex", on=False)
    scope, rows = compare(home, project, recipient_kit())
    assert scope.unavailable == "Codex is turned off in Kitden."
    assert {status for status, _ in rows.values()} == {"Unavailable"}
    set_client(home, "codex", on=True)
    for place in (home / "work/nowhere", home / "work/deleted-project"):
        scope, rows = compare(home, place, recipient_kit())
        assert scope.unavailable is not None and scope.skills == {}
        assert not any(proceed for _, proceed in rows.values())


def test_only_the_kits_skill_names_are_read(sandbox_b, monkeypatch):
    home, project = sandbox_b
    read = []
    real = kit_sources.digest

    def counted(folder):
        read.append(Path(folder).name)
        return real(folder)

    monkeypatch.setattr(kit_sources, "digest", counted)
    compare(home, project, parse_kit(export_kit([KitSkill("lint", PUBLIC, COMMIT, "skills/lint")])))
    assert sorted(read) == ["lint", "lint"]  # the local folder and the downloaded copy


def test_one_folder_listed_twice_is_one_copy(sandbox_b):
    home, project = sandbox_b
    # The user's skills folder links to the project's lint: one folder, read twice.
    (home / ".agents/skills/lint").symlink_to(project / ".agents/skills/lint")
    inventory = build_inventory(home)
    listed = [i for i in inventory.items if i.client == "codex" and i.name == "lint"]
    assert len(listed) == 2
    _, rows = compare(home, project, recipient_kit())
    assert rows["lint"] == ("Cannot verify", False)
    # A second folder with other files is a second copy.
    shutil.copytree(project / ".agents/skills/lint", home / ".codex/skills/lint")
    _, rows = compare(home, project, recipient_kit())
    assert rows["lint"] == ("Multiple copies", False)


def test_two_items_with_one_name_are_shared_once(sandbox_b):
    home, project = sandbox_b
    copy = project / ".agents/skills/review"
    write_skill(copy, public_files("review"))
    inventory = build_inventory(home)
    mine, theirs = (
        i.id
        for i in sorted(
            (i for i in inventory.items if i.client == "codex" and i.name == "review"),
            key=lambda i: i.scope != "user",
        )
    )
    held = found(home)
    pick = Discovery(home).search(PUBLIC, "review", "skill")["results"][0]["id"]
    out = share_candidates(
        held["inventory"],
        held["adapters"],
        held["discovery"],
        held["changes"],
        str(project),
        "codex",
        [mine, theirs],
        {theirs: pick},
    )
    assert [c.item for c in out.candidates] == [mine]
    assert out.excluded == (Exclusion(theirs, kit_sources.REPEATED),)


# --- Fix round 1: public names and Apply all ------------------------------------------------


def test_a_renamed_copy_never_exports_its_local_folder_name(sandbox_a, caplog):
    home, project, _ = sandbox_a
    caplog.set_level(logging.DEBUG)
    source = Discovery(home)
    pick = source.search(PUBLIC, "plain", "skill")["results"][0]["id"]
    source.checkout(PUBLIC, COMMIT, "skills/plain")
    # The same public files in a folder named after a private marker.
    write_skill(home / ".claude/skills" / MARK, public_files("plain"))
    renamed = item_id(build_inventory(home), "claude_code", MARK)
    out = share(home, project, [renamed], {renamed: pick})
    assert out.candidates == ()
    assert out.excluded == (Exclusion(renamed, RENAMED),)
    assert MARK not in repr(out) + RENAMED + caplog.text
    # In a folder with the public name, the public name is shared.
    shutil.rmtree(home / ".claude/skills" / MARK)
    write_skill(home / ".claude/skills/plain", public_files("plain"))
    plain = item_id(build_inventory(home), "claude_code", "plain")
    out = share(home, project, [plain], {plain: pick})
    (one,) = out.candidates
    assert one.ref == KitSkill("plain", PUBLIC, COMMIT, "skills/plain")
    assert MARK not in export_kit([one.ref]) + caplog.text


def add_all(home: Path, names: list[str], client: str) -> str:
    """Kitden's preview tray: search each catalog skill, then one Apply all. The change id."""
    app = create_app(lambda: build_inventory(home), token="tok", port=47800, home=home)
    with TestClient(app, base_url=ORIGIN) as page:
        page.get("/?token=tok")
        requests = []
        for name in names:
            found_rows = page.post(
                "/api/discovery/search",
                json={"source": PUBLIC, "query": name, "kind": "skill"},
                headers=POST,
            ).json()["results"]
            row = next(r for r in found_rows if r["name"] == name)
            requests.append(
                {
                    "id": f"row-{name}",
                    "kind": "skill.install",
                    "title": f"Add {name}",
                    "targets": [{"client": client}],
                    "params": {"skill": name, "discovery": row["id"]},
                }
            )
        made = page.post("/api/batch/preview", json={"requests": requests}, headers=POST)
        assert made.status_code == 200, made.text
        change = made.json()
        applied = page.post(f"/api/changes/{change['id']}/apply", headers=POST).json()
        assert applied["state"] == "verified", applied
        return change["id"]


def undo(home: Path, change_id: str) -> None:
    app = create_app(lambda: build_inventory(home), token="tok", port=47800, home=home)
    with TestClient(app, base_url=ORIGIN) as page:
        page.get("/?token=tok")
        undone = page.post(f"/api/changes/{change_id}/undo", headers=POST).json()
        assert undone["state"] == "undone", undone


@pytest.fixture
def tray_home(tmp_path, monkeypatch):
    offline_catalog(monkeypatch)
    home = make_home(tmp_path, "claude_code/2.1.283", "codex/0.159.2")
    Discovery(home).add_source(PUBLIC)
    return home


def test_a_skill_added_with_apply_all_is_reused(tray_home):
    home = tray_home
    change_id = add_all(home, ["review", "lint"], "claude_code")
    held = found(home)
    (change,) = held["changes"]
    assert change.action == "batch" and change.id == change_id
    inventory = held["inventory"]
    review = item_id(inventory, "claude_code", "review")
    lint = item_id(inventory, "claude_code", "lint")
    out = share(home, home / "work/website", [review, lint])
    assert [c.ref for c in out.candidates] == [
        KitSkill("review", PUBLIC, COMMIT, "skills/review"),
        KitSkill("lint", PUBLIC, COMMIT, "skills/lint"),
    ]
    assert out.excluded == ()


def test_apply_all_undone_is_not_reused(tray_home):
    home = tray_home
    change_id = add_all(home, ["review", "lint"], "claude_code")
    undo(home, change_id)
    # The same public files put back by hand: no record says where they came from.
    write_skill(home / ".claude/skills/review", public_files("review"))
    review = item_id(build_inventory(home), "claude_code", "review")
    out = share(home, home / "work/website", [review])
    assert out.excluded == (Exclusion(review, NO_REFERENCE),)


def test_apply_all_reuse_needs_a_record_that_ties_the_step_to_its_row(tray_home):
    home = tray_home
    add_all(home, ["review", "lint"], "claude_code")
    held = found(home)
    (change,) = held["changes"]
    review = item_id(held["inventory"], "claude_code", "review")
    assert change.rows is not None and change.request is not None

    def outcome(record):
        return share_candidates(
            held["inventory"],
            held["adapters"],
            held["discovery"],
            [record],
            str(home / "work/website"),
            "claude_code",
            [review],
        )

    assert len(outcome(change).candidates) == 1
    rows, request = change.rows, change.request
    index = next(n for n, s in enumerate(change.steps) if s.name == "review")
    owner = next(n for n, r in enumerate(rows) if index in r["steps"])
    unsure = [
        replace(change, rows=None),  # no rows: the step cannot be tied to a row
        replace(change, rows=rows[:1]),  # rows and requests do not line up
        replace(change, rows=[{**r, "steps": []} for r in rows]),  # no row holds the step
        replace(change, rows=[{**r, "steps": [index]} for r in rows]),  # two rows hold it
        replace(  # its row is another kind of change
            change,
            request=[
                {**b, "action": "plugin.install"} if n == owner else b
                for n, b in enumerate(request)
            ],
        ),
        replace(  # its row names no catalog result
            change,
            request=[{**b, "params": {}} if n == owner else b for n, b in enumerate(request)],
        ),
    ]
    for record in unsure:
        assert outcome(record).excluded == (Exclusion(review, NO_REFERENCE),)


# --- Carried fixes (Task C3a) ----------------------------------------------------------------


def test_an_edited_kitden_install_has_local_edits(sandbox_b):
    home, project = sandbox_b
    # review was added by Kitden from this public copy; then its files were edited by hand.
    (home / ".agents/skills/review/checklist.md").write_text("1. Ship it.\n")
    _, rows = compare(home, project, recipient_kit())
    assert rows["review"] == ("Local edits", False)


def test_a_catalog_result_file_that_is_not_an_object_leaves_the_item_out(sandbox_a):
    home, project, _ = sandbox_a
    lint = item_id(build_inventory(home), "claude_code", "lint")
    broken = "b" * 24
    (Discovery(home).root / "results" / f"{broken}.json").write_text("[1, 2]")
    out = share(home, project, [lint], {lint: broken})
    assert out.excluded == (Exclusion(lint, kit_sources.SEARCH_AGAIN),)


def test_an_unreadable_client_is_said_so(sandbox_a):
    home, project, _ = sandbox_a
    inventory = build_inventory(home)
    inventory.clients = [
        replace(c, status=ClientStatus.UNREADABLE) if c.id == "claude_code" else c
        for c in inventory.clients
    ]
    said = kit_sources.place_problem(inventory, str(project), "claude_code")
    assert said == "Claude Code's files could not be read."


def test_an_unreadable_copy_that_is_off_reads_as_unreadable_and_off(sandbox_b):
    home, _ = sandbox_b
    held = found(home)
    (item,) = [i for i in held["inventory"].items if i.client == "codex" and i.name == "review"]
    ref = KitSkill("review", PUBLIC, COMMIT, "skills/review")
    unread = replace(
        item,
        source=replace(
            item.source,
            read_status=ReadStatus.UNKNOWN,
            unknown_reason=UnknownReason.NO_ACCESS,
        ),
        skill_state="off",
    )
    local = kit_sources._local_skill(held["discovery"], {}, unread, ref)
    assert (local.readable, local.enabled) == (False, False)


@pytest.fixture
def shadowed(sandbox_a):
    """Claude Code: the user's review wins over a project copy with the same name."""
    home, project, rows = sandbox_a
    write_skill(project / ".claude/skills/review", public_files("review"))
    inventory = build_inventory(home)
    (loser,) = [
        i
        for i in inventory.items
        if i.client == "claude_code" and i.name == "review" and i.project == str(project)
    ]
    return home, project, rows, loser.id


def test_a_copy_that_another_copy_hides_is_left_out_with_a_true_reason(shadowed):
    home, project, _, loser = shadowed
    winner = next(
        i.id
        for i in build_inventory(home).items
        if i.client == "claude_code" and i.name == "review" and i.project is None
    )
    out = share(home, project, [loser, winner])
    assert out.excluded == (Exclusion(loser, kit_sources.SHADOWED),)
    assert [c.item for c in out.candidates] == [winner]


def test_a_hidden_same_name_copy_makes_multiple_copies(shadowed):
    home, project, _, _ = shadowed
    kit = parse_kit(export_kit([KitSkill("review", PUBLIC, COMMIT, "skills/review")]))
    _, rows = compare(home, project, kit, client="claude_code")
    assert rows == {"review": ("Multiple copies", False)}


def test_a_downloaded_copy_outside_the_cache_folder_is_not_read(sandbox_b, tmp_path, monkeypatch):
    home, project = sandbox_b
    source = Discovery(home)
    folder = source._cache_folder(PUBLIC, COMMIT, "skills/lint")
    # The cached folder is a link to a folder outside Kitden's cache, holding the local files.
    outside = tmp_path / "outside"
    shutil.copytree(folder, outside)
    shutil.rmtree(folder)
    write_skill(outside / "skills/lint", {"SKILL.md": "---\nname: lint\n---\nMy own rules.\n"})
    folder.symlink_to(outside)
    read = []
    real = kit_sources.digest

    def counted(where):
        read.append(str(where))
        return real(where)

    monkeypatch.setattr(kit_sources, "digest", counted)
    kit = parse_kit(export_kit([KitSkill("lint", PUBLIC, COMMIT, "skills/lint")]))
    _, rows = compare(home, project, kit)
    # Without the check, the same files would read as "Same files".
    assert rows == {"lint": ("Cannot verify", False)}
    assert not any(str(outside) in where for where in read)


def test_a_stored_row_whose_steps_are_not_a_list_gives_no_origin(tray_home):
    home = tray_home
    add_all(home, ["review", "lint"], "claude_code")
    held = found(home)
    (change,) = held["changes"]
    review = item_id(held["inventory"], "claude_code", "review")
    for steps in (5, "0", {"0": 1}):
        record = replace(change, rows=[{**r, "steps": steps} for r in change.rows or []])
        out = share_candidates(
            held["inventory"],
            held["adapters"],
            held["discovery"],
            [record],
            str(home / "work/website"),
            "claude_code",
            [review],
        )
        assert out.excluded == (Exclusion(review, NO_REFERENCE),), steps


# --- Fix round 1: a folder Kitden could not open is not "Missing" ----------------------------

needs_limits = pytest.mark.skipif(
    hasattr(os, "geteuid") and os.geteuid() == 0, reason="root reads any folder"
)


@contextmanager
def locked(folder: Path):
    """The folder with no permissions while inside; put back after, so it can be removed."""
    folder.chmod(0)
    try:
        yield folder
    finally:
        folder.chmod(0o755)


@needs_limits
def test_an_unopened_folder_named_like_the_skill_is_not_missing(sandbox_b):
    home, project = sandbox_b
    write_skill(project / ".agents/skills/absent", {"SKILL.md": "---\nname: absent\n---\nHi.\n"})
    with locked(project / ".agents/skills/absent"):
        scope, rows = compare(home, project, recipient_kit())
    assert not scope.complete
    assert rows["absent"] == ("Cannot verify", False)


@needs_limits
def test_an_unopened_skills_folder_is_not_missing(sandbox_b):
    home, project = sandbox_b
    with locked(project / ".agents/skills"):
        scope, rows = compare(home, project, recipient_kit())
    assert not scope.complete
    assert rows["absent"] == ("Cannot verify", False)


def test_a_readable_folder_that_is_not_the_skill_leaves_it_missing(sandbox_b):
    home, project = sandbox_b
    (project / ".agents/skills/absent").mkdir()  # a folder, but no SKILL.md in it
    scope, rows = compare(home, project, recipient_kit())
    assert scope.complete
    assert rows["absent"] == ("Missing", True)


def test_a_skill_folder_the_inventory_does_not_hold_is_not_missing(sandbox_b):
    home, project = sandbox_b
    held = found(home)  # read before the folder is there, or a scan that skipped it
    write_skill(project / ".agents/skills/absent", {"SKILL.md": "---\nname: absent\n---\nHi.\n"})
    kit = recipient_kit()
    scope = local_scope(
        held["inventory"],
        held["discovery"],
        held["changes"],
        str(project),
        "codex",
        kit,
        held["adapters"],
    )
    rows = {r.name: (r.status, r.can_proceed) for r in compare_kit(kit, scope)}
    assert not scope.complete
    assert rows["absent"] == ("Cannot verify", False)


def test_names_with_two_copies_are_not_looked_for(sandbox_b, monkeypatch):
    home, project = sandbox_b
    asked = []
    real = kit_sources._unread

    def counted(root, name, known):
        asked.append(name)
        return real(root, name, known)

    monkeypatch.setattr(kit_sources, "_unread", counted)
    compare(home, project, recipient_kit())
    assert set(asked) == {"absent", "review", "lint", "api-style", "pixel-art"}


@pytest.mark.parametrize(
    ("folder", "shared"),
    [(".claude/skills", True), ("x/.git", False), ("x/.GiT", False)],
)
def test_a_recorded_path_through_a_hidden_folder_is_shared_but_not_through_dot_git(
    tmp_path, monkeypatch, folder, shared
):
    path = f"{folder}/hidden"
    monkeypatch.setitem(
        FILES, f"{path}/SKILL.md", "---\nname: hidden\ndescription: Hidden.\n---\nRead it.\n"
    )
    home, project, _ = make_sandbox_a(tmp_path, monkeypatch)
    install_from_catalog(home, "hidden", "claude_code")
    hidden = item_id(build_inventory(home), "claude_code", "hidden")
    out = share(home, project, [hidden])
    if shared:
        assert [c.ref for c in out.candidates] == [KitSkill("hidden", PUBLIC, COMMIT, path)]
        assert f'"path": "{path}"' in export_kit([c.ref for c in out.candidates])
    else:
        assert not out.candidates
        assert {e.item: e.reason for e in out.excluded} == {
            hidden: "This reference cannot be shared yet"
        }


# --- A true "Missing": places the client's scan could not read ------------------------------


@needs_limits
def test_an_unopened_category_folder_is_not_missing(sandbox_b):
    home, project = sandbox_b
    write_skill(project / ".agents/skills/team/absent", {"SKILL.md": "---\nname: absent\n---\n"})
    with locked(project / ".agents/skills/team"):
        scope, rows = compare(home, project, recipient_kit())
    assert not scope.complete
    assert rows["absent"] == ("Cannot verify", False)


@needs_limits
def test_a_renamed_folder_with_an_unread_skill_md_is_not_missing(sandbox_b):
    home, project = sandbox_b
    folder = project / ".agents/skills/other-folder"
    write_skill(folder, {"SKILL.md": "---\nname: absent\n---\nHi.\n"})
    with locked(folder / "SKILL.md"):
        scope, rows = compare(home, project, recipient_kit())
    assert not scope.complete
    assert rows["absent"] == ("Cannot verify", False)


@needs_limits
def test_an_unread_skill_md_of_the_users_own_claude_skill_is_not_missing(sandbox_b):
    home, project = sandbox_b
    folder = home / ".claude/skills/other-folder"
    write_skill(folder, {"SKILL.md": "---\nname: absent\n---\nHi.\n"})
    with locked(folder / "SKILL.md"):
        scope, rows = compare(home, project, recipient_kit(), client="claude_code")
    assert not scope.complete
    assert rows["absent"] == ("Cannot verify", False)


@pytest.mark.parametrize("limit", ["MAX_SKILL_FOLDERS", "MAX_SKILL_ENTRIES"])
def test_a_codex_walk_stopped_by_a_limit_is_not_missing(sandbox_b, monkeypatch, limit):
    home, project = sandbox_b
    for n in range(6):
        write_skill(home / f".agents/skills/s{n}", {"SKILL.md": f"---\nname: s{n}\n---\n"})
    monkeypatch.setattr(f"kitden.clients.codex.{limit}", 4)
    scope, rows = compare(home, project, recipient_kit())
    assert not scope.complete
    assert rows["absent"] == ("Cannot verify", False)


def test_a_skill_past_codexs_own_depth_is_missing(sandbox_b):
    # Codex goes no deeper than 6 folders, so it does not load this copy: Missing is true.
    home, project = sandbox_b
    deep = project / ".agents/skills/1/2/3/4/5/6/absent"
    write_skill(deep, {"SKILL.md": "---\nname: absent\n---\n"})
    scope, rows = compare(home, project, recipient_kit())
    assert scope.complete
    assert rows["absent"] == ("Missing", True)


# --- Who reads the folder an added skill goes to ----------------------------------------------


@pytest.fixture
def reader_home(tmp_path, monkeypatch):
    """Claude Code, Codex and Cursor in one home, with the project work/api."""
    offline_catalog(monkeypatch)
    home = make_home(tmp_path, "claude_code/2.1.283", "codex/0.159.2", "cursor/3.21.16")
    write_cursor_fixture_state(home)
    return home, home / "work/api"


def one_row_kit():
    return parse_kit(export_kit([KitSkill("absent", PUBLIC, COMMIT, "skills/absent")]))


def scope_of(home: Path, project: Path, client: str):
    scope, _ = compare(home, project, one_row_kit(), client=client)
    return scope


def third_party(home: Path, on: bool) -> None:
    cursor_db(home).unlink()
    flags = {"thirdPartyExtensibilityEnabled": on}
    write_cursor_state(home, {**cursor_state_rows(home), REACTIVE_KEY: flags})


def test_codex_and_cursor_both_read_the_folder_a_codex_skill_goes_to(reader_home):
    home, project = reader_home
    scope = scope_of(home, project, "codex")
    assert scope.target == str(project / ".agents/skills")
    assert (scope.readers, scope.readers_known) == (("codex", "cursor"), True)


def test_cursor_reads_claude_codes_folder_only_with_third_party_on(reader_home):
    home, project = reader_home
    scope = scope_of(home, project, "claude_code")
    assert scope.target == str(project / ".claude/skills")
    assert (scope.readers, scope.readers_known) == (("claude_code", "cursor"), True)
    third_party(home, on=False)
    scope = scope_of(home, project, "claude_code")
    assert (scope.readers, scope.readers_known) == (("claude_code",), True)


def test_cursor_alone_reads_its_own_folder(reader_home):
    home, project = reader_home
    scope = scope_of(home, project, "cursor")
    assert scope.target == str(project / ".cursor/skills")
    assert (scope.readers, scope.readers_known) == (("cursor",), True)


def test_without_cursor_codex_reads_its_folder_alone(sandbox_b):
    home, project = sandbox_b
    scope, _ = compare(home, project, one_row_kit())
    assert (scope.readers, scope.readers_known) == (("codex",), True)


def test_readers_are_unknown_when_cursors_switch_cannot_be_read(reader_home):
    home, project = reader_home
    cursor_db(home).unlink()
    cursor_db(home).write_text("not a database")
    scope = scope_of(home, project, "claude_code")
    assert scope.readers_known is False
    assert scope_of(home, project, "codex").readers_known is True  # Cursor reads it anyway


def test_readers_are_unknown_when_cursor_is_off_in_kitden(reader_home):
    home, project = reader_home
    set_client(home, "cursor", on=False)
    for client in ("claude_code", "codex"):
        scope = scope_of(home, project, client)
        assert scope.readers_known is False, client
        assert "cursor" not in scope.readers


def test_an_unavailable_place_has_no_target_and_no_known_readers(reader_home):
    home, _ = reader_home
    scope = scope_of(home, home / "work/nowhere", "codex")
    assert (scope.target, scope.readers, scope.readers_known, scope.taken) == (
        None,
        (),
        False,
        None,
    )


# --- The target check ----------------------------------------------------------------------


def test_the_target_is_free_for_a_new_name(reader_home):
    home, project = reader_home
    assert target_problem(scope_of(home, project, "codex"), "absent", "absent") is None


def test_the_target_path_taken_by_a_file_a_folder_or_a_dangling_link(reader_home):
    home, project = reader_home
    target = project / ".agents/skills"
    target.mkdir(parents=True, exist_ok=True)
    (target / "a-file").write_text("x")
    (target / "a-folder").mkdir()
    (target / "a-link").symlink_to(home / "nowhere")
    scope = scope_of(home, project, "codex")
    for name in ("a-file", "a-folder", "a-link"):
        assert target_problem(scope, name, name) == TARGET_TAKEN, name


@pytest.mark.parametrize(
    ("client", "name"),
    [
        ("codex", "docker-expert"),  # inherited from the user's own skills
        ("codex", "pixel-art"),  # turned off
        ("codex", "Docker-Expert"),  # case does not count
        ("claude_code", "brainstorming"),  # in a plugin
        ("claude_code", "brandkit"),  # also in Cursor, which reads the folder
    ],
)
def test_a_skill_with_that_name_in_any_reader_takes_the_name(reader_home, client, name):
    home, project = reader_home
    assert target_problem(scope_of(home, project, client), name, name) == NAME_TAKEN


def test_a_skill_only_cursor_has_takes_the_name_for_codex_too(reader_home):
    home, project = reader_home
    write_skill(home / ".cursor/skills/cursor-only", {"SKILL.md": "---\nname: cursor-only\n---\n"})
    assert (
        target_problem(scope_of(home, project, "codex"), "cursor-only", "cursor-only") == NAME_TAKEN
    )
    assert (
        target_problem(scope_of(home, project, "claude_code"), "cursor-only", "cursor-only")
        == NAME_TAKEN
    )
    third_party(home, on=False)  # then Cursor does not read Claude Code's folder
    assert (
        target_problem(scope_of(home, project, "claude_code"), "cursor-only", "cursor-only") is None
    )


def test_an_incomplete_place_or_reader_has_no_free_target(reader_home):
    home, project = reader_home
    (project / ".codex").mkdir(exist_ok=True)
    (project / ".codex/config.toml").write_text("not = [toml")
    assert target_problem(scope_of(home, project, "codex"), "absent", "absent") == TARGET_UNREAD
    # Cursor reads the Codex folder too: its own unread file leaves the target unsure.
    (project / ".codex/config.toml").unlink()
    (home / ".cursor/mcp.json").write_text("{ not json")
    assert target_problem(scope_of(home, project, "codex"), "absent", "absent") == TARGET_UNREAD


def _broken(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("not = [toml" if path.suffix == ".toml" else "{ not json")


def _trust(home: Path, folder: Path) -> None:
    config = home / ".codex/config.toml"
    config.write_text(config.read_text() + f'\n[projects."{folder}"]\ntrust_level = "trusted"\n')


@pytest.mark.parametrize("client", ["codex", "claude_code", "cursor"])
def test_an_unread_file_in_another_project_does_not_refuse_the_add(reader_home, client):
    home, project = reader_home
    _broken(home / "work/site/.cursor/mcp.json")  # Cursor's, in a project Cursor knows
    _broken(home / "work/untrusted/.codex/config.toml")
    scope, rows = compare(home, project, one_row_kit(), client=client)
    assert {p.owner_client for p in build_inventory(home).problems} == {"codex", "cursor"}
    assert scope.complete and scope.taken is not None
    assert rows["absent"] == ("Missing", True)
    assert target_problem(scope, "absent", "absent") is None


@pytest.mark.parametrize(
    "where",
    ["work/api/.codex/config.toml", "work/.codex/config.toml", ".cursor/mcp.json"],
)
def test_an_unread_file_here_above_or_of_the_user_still_refuses(reader_home, where):
    # In the chosen project, in a known project folder above it, or in no project at all.
    home, project = reader_home
    _trust(home, home / "work")
    _broken(home / where)
    scope, rows = compare(home, project, one_row_kit(), client="codex")
    assert target_problem(scope, "absent", "absent") == TARGET_UNREAD
    if ".codex" in where:  # Codex's own place is unread: its row cannot be verified
        assert not scope.complete
        assert rows["absent"] == ("Cannot verify", False)
    else:  # Cursor's, a reader of the folder
        assert scope.taken is None


def test_a_name_that_is_not_one_folder_is_refused(reader_home):
    home, project = reader_home
    scope = scope_of(home, project, "codex")
    for bad in ("../x", "a/b", "", ".", "..", "a\x00b"):
        assert target_problem(scope, bad, "fine") == TARGET_UNKNOWN, bad
        assert target_problem(scope, "fine", bad) == TARGET_UNKNOWN, bad


def test_the_target_check_writes_nothing(reader_home):
    home, project = reader_home
    before = snapshot(home)
    target_problem(scope_of(home, project, "codex"), "absent", "absent")
    assert snapshot(home) == before


# --- Fix round 1: the target check takes the skill's name and its folder --------------------


def test_the_name_and_the_folder_are_checked_each_for_itself(reader_home):
    home, project = reader_home
    target = project / ".agents/skills"
    target.mkdir(parents=True, exist_ok=True)
    (target / "a-folder").mkdir()
    scope = scope_of(home, project, "codex")
    # A renamed copy: its folder is free, its name is taken by the user's own skill.
    assert target_problem(scope, "docker-expert", "free-folder") == NAME_TAKEN
    # The name is free, the folder is not.
    assert target_problem(scope, "fresh-name", "a-folder") == TARGET_TAKEN
    assert target_problem(scope, "fresh-name", "free-folder") is None


def test_an_unknown_reader_leaves_no_free_target(reader_home):
    home, project = reader_home
    write_skill(home / ".cursor/skills/cursor-only", {"SKILL.md": "---\nname: cursor-only\n---\n"})
    set_client(home, "cursor", on=False)  # still installed, but Kitden does not read it
    scope = scope_of(home, project, "codex")
    assert target_problem(scope, "cursor-only", "cursor-only") == READERS_UNKNOWN
    assert target_problem(scope, "absent", "absent") == READERS_UNKNOWN


def test_an_untrusted_codex_project_gives_codexs_own_refusal(reader_home):
    home, _ = reader_home
    untrusted = home / "work/untrusted"
    scope = scope_of(home, untrusted, "codex")
    assert target_problem(scope, "absent", "absent") == (
        "Codex does not trust untrusted yet, so it would not load the skill there."
    )


# --- Codex reads `.agents/skills` up to the repository root ----------------------------------


def _repo(folder: Path, git: str = "folder") -> None:
    """Make `folder` a repository root: a `.git` folder, or a `.git` file as a worktree has."""
    if git == "folder":
        (folder / ".git").mkdir(parents=True)
    else:
        (folder / ".git").write_text("gitdir: /elsewhere\n")


def _skill_at(folder: Path, name: str = "foo") -> None:
    write_skill(folder / ".agents/skills" / name, {"SKILL.md": f"---\nname: {name}\n---\nHi.\n"})


@pytest.mark.parametrize("git", ["folder", "file"])
@pytest.mark.parametrize("known", [False, True])
def test_a_codex_skill_above_the_project_in_its_repository_takes_the_name(reader_home, git, known):
    home, project = reader_home  # work/api, in the repository work
    _repo(home / "work", git)
    _skill_at(home / "work")
    if known:
        _trust(home, home / "work")
    assert target_problem(scope_of(home, project, "codex"), "foo", "foo") == NAME_TAKEN
    assert target_problem(scope_of(home, project, "codex"), "Foo", "Foo") == NAME_TAKEN


def test_a_skill_above_the_repository_root_does_not_count(reader_home):
    home, _ = reader_home
    project = home / "work/mono/svc"
    project.mkdir(parents=True)
    _trust(home, project)
    _repo(home / "work/mono")
    _skill_at(home / "work", "foo")  # above the root
    _skill_at(home / "work/mono", "bar")  # the root itself
    scope = scope_of(home, project, "codex")
    assert target_problem(scope, "foo", "foo") is None
    assert target_problem(scope, "bar", "bar") == NAME_TAKEN


def test_a_project_that_is_its_repository_root_reads_nothing_above(reader_home):
    home, project = reader_home
    _repo(project)
    _repo(home / "work")
    _skill_at(home / "work")
    assert target_problem(scope_of(home, project, "codex"), "foo", "foo") is None


def test_a_project_in_no_repository_reads_nothing_above(reader_home):
    home, project = reader_home
    _skill_at(home / "work")
    assert target_problem(scope_of(home, project, "codex"), "foo", "foo") is None


def test_the_home_folder_is_never_a_repository_root_above_a_project(reader_home):
    home, project = reader_home
    _repo(home)
    _skill_at(home / "work")
    assert target_problem(scope_of(home, project, "codex"), "foo", "foo") is None


@needs_limits
def test_an_unread_skills_folder_above_the_project_leaves_no_free_target(reader_home):
    home, project = reader_home
    _repo(home / "work")
    _skill_at(home / "work", "other")
    with locked(home / "work/.agents/skills"):
        scope = scope_of(home, project, "codex")
    assert target_problem(scope, "foo", "foo") == TARGET_UNREAD


def test_claude_codes_answer_for_a_codex_skill_above_is_unchanged(reader_home):
    home, project = reader_home
    _repo(home / "work")
    _skill_at(home / "work")
    assert target_problem(scope_of(home, project, "claude_code"), "foo", "foo") is None


# --- Fix round 2: one read copy is not proof when a same-name folder was not read ------------


def test_one_read_copy_alone_is_not_flagged(sandbox_b):
    home, project = sandbox_b
    scope, rows = compare(home, project, recipient_kit())
    assert scope.unread_twins == frozenset()
    assert rows["review"] == ("Already here", False)


@needs_limits
def test_an_unopened_twin_in_another_skills_folder_makes_the_copy_unsure(sandbox_b):
    home, project = sandbox_b
    twin = project / ".agents/skills/review"
    write_skill(twin, {"SKILL.md": "---\nname: review\n---\nOther.\n"})
    with locked(twin):
        scope, rows = compare(home, project, recipient_kit())
    assert scope.unread_twins == {"review"}
    assert rows["review"] == ("Cannot verify", False)
    # Only that name: the other rows keep their answers.
    assert rows["lint"] == ("Cannot verify", False)
    assert rows["pixel-art"] == ("Off", False)
    assert rows["docker-expert"] == ("Multiple copies", False)
    # The scan names the locked folder as a problem of the client, so a name with no copy is
    # not Missing either (see test_an_unopened_category_folder_is_not_missing); not a twin.
    assert not scope.complete
    assert "absent" not in scope.unread_twins
    assert rows["absent"] == ("Cannot verify", False)


@needs_limits
def test_an_unopened_skills_folder_makes_every_one_copy_name_unsure(sandbox_b):
    home, project = sandbox_b
    with locked(project / ".agents/skills"):
        scope, rows = compare(home, project, recipient_kit())
    assert "review" in scope.unread_twins
    assert rows["review"] == ("Cannot verify", False)


@needs_limits
def test_two_read_copies_stay_multiple_copies(sandbox_b):
    home, project = sandbox_b
    with locked(project / ".agents/skills"):
        scope, rows = compare(home, project, recipient_kit())
    assert "docker-expert" not in scope.unread_twins
    assert rows["docker-expert"] == ("Multiple copies", False)


def test_a_copy_installed_as_a_link_is_not_its_own_twin(sandbox_b):
    home, project = sandbox_b
    real = home / "elsewhere/tidy"
    write_skill(real, {"SKILL.md": "---\nname: tidy\n---\nTidy.\n"})
    (project / ".agents/skills/tidy").symlink_to(real)
    kit = parse_kit(export_kit([KitSkill("tidy", PUBLIC, COMMIT, "skills/tidy")]))
    scope, _ = compare(home, project, kit)
    assert len(scope.skills["tidy"]) == 1
    assert scope.unread_twins == frozenset()


def test_a_twin_the_inventory_does_not_hold_makes_the_copy_unsure(sandbox_b):
    home, project = sandbox_b
    held = found(home)  # read before the twin is there, or a scan that skipped it
    write_skill(project / ".agents/skills/review", {"SKILL.md": "---\nname: review\n---\nHi.\n"})
    kit = recipient_kit()
    scope = local_scope(
        held["inventory"],
        held["discovery"],
        held["changes"],
        str(project),
        "codex",
        kit,
        held["adapters"],
    )
    rows = {r.name: (r.status, r.can_proceed) for r in compare_kit(kit, scope)}
    assert scope.unread_twins == {"review"}
    assert rows["review"] == ("Cannot verify", False)
    assert rows["absent"] == ("Missing", True)


@needs_limits
def test_a_skills_folder_that_can_be_entered_but_not_listed_makes_the_copy_unsure(sandbox_b):
    home, project = sandbox_b
    held = found(home)  # read before the folder changed
    skills = project / ".agents/skills"
    # The same name in a folder of another name: not found by its name, and not listed.
    write_skill(skills / "renamed", {"SKILL.md": "---\nname: review\n---\nOther.\n"})
    mode = skills.stat().st_mode
    skills.chmod(0o100)
    try:
        kit = recipient_kit()
        scope = local_scope(
            held["inventory"],
            held["discovery"],
            held["changes"],
            str(project),
            "codex",
            kit,
            held["adapters"],
        )
    finally:
        skills.chmod(mode)
    rows = {r.name: (r.status, r.can_proceed) for r in compare_kit(kit, scope)}
    assert "review" in scope.unread_twins
    assert rows["review"] == ("Cannot verify", False)


@needs_limits
def test_an_unopened_twin_in_the_copys_own_folder_makes_it_unsure(sandbox_b):
    home, project = sandbox_b
    skills = project / ".agents/skills"
    write_skill(skills / "foo", {"SKILL.md": "---\nname: tidy\n---\nTidy.\n"})
    write_skill(skills / "tidy", {"SKILL.md": "---\nname: tidy\n---\nOther.\n"})
    kit = parse_kit(export_kit([KitSkill("tidy", PUBLIC, COMMIT, "skills/tidy")]))
    with locked(skills / "tidy"):
        scope, rows = compare(home, project, kit)
    assert len(scope.skills["tidy"]) == 1
    assert scope.unread_twins == {"tidy"}
    assert rows["tidy"] == ("Cannot verify", False)


def test_one_folder_linked_from_a_second_skills_folder_is_still_here(sandbox_b):
    home, project = sandbox_b
    (project / ".agents/skills/review").symlink_to(home / ".agents/skills/review")
    scope, rows = compare(home, project, recipient_kit())
    assert len(scope.skills["review"]) == 1
    assert scope.unread_twins == frozenset()
    assert rows["review"] == ("Already here", False)


def test_a_kit_name_that_differs_only_by_case_is_still_here(sandbox_b):
    home, project = sandbox_b
    kit = parse_kit(export_kit([KitSkill("Review", PUBLIC, COMMIT, "skills/review")]))
    scope, rows = compare(home, project, kit)
    assert len(scope.skills["Review"]) == 1
    assert scope.unread_twins == frozenset()
    assert rows == {"Review": ("Already here", False)}


# --- Follow-up: the home folder and the user-wide skills folder by identity -------------------


def _other_case(path: Path) -> Path:
    return path.with_name(path.name.swapcase())


def test_a_home_project_spelled_in_another_case_gets_no_target(reader_home):
    home, _ = reader_home
    spelled = _other_case(home)
    if not spelled.exists():
        pytest.skip("this disk tells names apart by case")
    edit_json(home / ".claude.json", lambda d: d["projects"].setdefault(str(spelled), {}))
    scope = scope_of(home, spelled, "claude_code")
    assert scope.unavailable is None
    assert scope.target is None
    assert target_problem(scope, "absent", "absent") == TARGET_UNKNOWN


@pytest.mark.parametrize("client", ["codex", "claude_code", "cursor"])
def test_an_identity_check_that_fails_gives_no_target(reader_home, monkeypatch, client):
    home, project = reader_home
    adapter = {a.id: a for a in default_adapters(home)}[client]
    assert kit_target(adapter, str(project)) is not None

    def fails(a, b):
        raise PermissionError("cannot tell")

    monkeypatch.setattr(os.path, "samefile", fails)
    assert kit_target(adapter, str(project)) is None


# --- A Kit with files: the sender packs a person's own skills ---------------------------------


def pack(home: Path, project: Path, selected, client="claude_code", name="", files=True, **more):
    held = found(home)
    return share_candidates(
        held["inventory"],
        held["adapters"],
        held["discovery"],
        held["changes"],
        str(project),
        client,
        selected,
        files=files,
        name=name,
        **more,
    )


def client_bytes(home: Path) -> dict[str, bytes]:
    """Every regular file's bytes in the client folders and the projects."""
    return {
        str(p): p.read_bytes()
        for top in (".claude", ".codex", ".agents", ".cursor", "work")
        for p in sorted((home / top).rglob("*"))
        if p.is_file() and not p.is_symlink()
    }


def reasons(out) -> dict[str, str]:
    return {e.item: e.reason for e in out.excluded}


def test_files_pack_an_own_skill_and_keep_references(sandbox_a, no_network_or_install):
    home, project, _ = sandbox_a
    inventory = build_inventory(home)
    review = item_id(inventory, "claude_code", "review")
    private = item_id(inventory, "claude_code", PRIVATE_SKILL)
    before = client_bytes(home)
    out = pack(home, project, [review, private])
    assert [c.ref for c in out.candidates] == [KitSkill("review", PUBLIC, COMMIT, "skills/review")]
    assert out.excluded == ()
    text = (home / ".claude/skills" / PRIVATE_SKILL / "SKILL.md").read_bytes().decode()
    assert [p.item for p in out.packed] == [private]
    assert out.packed[0].skill.name == PRIVATE_SKILL
    assert out.packed[0].skill.files == (package_file("SKILL.md", text),)
    assert client_bytes(home) == before


def test_files_off_is_today(sandbox_a):
    home, project, _ = sandbox_a
    inventory = build_inventory(home)
    selected = [item_id(inventory, "claude_code", n) for n in ("review", "lint", PRIVATE_SKILL)]
    today = share(home, project, selected)
    held = found(home)
    off = share_candidates(
        held["inventory"],
        held["adapters"],
        held["discovery"],
        held["changes"],
        str(project),
        "claude_code",
        selected,
        None,
        None,
        files=False,
        name="",
    )
    assert off == today
    assert off.packed == ()


@needs_limits
def test_a_skill_with_a_secret_or_a_script_is_left_out_whole(sandbox_a):
    home, project, _ = sandbox_a
    skills = home / ".claude/skills"

    def own(name: str, files: dict[str, str]) -> None:
        write_skill(skills / name, {"SKILL.md": f"---\nname: {name}\n---\nHi.\n", **files})

    own("tok", {"notes.md": "ghp_" + "b" * 36 + "\n"})
    own("run", {"run.sh": "echo hi\n"})
    own("lnk", {})
    (skills / "lnk/other.md").symlink_to(skills / "lnk/SKILL.md")
    write_skill(skills / "far", {"SKILL.md": "---\nname: far\n---\nSee ../../x.md\n"})
    write_skill(skills / "two", {"SKILL.md": "---\nname: two\nname: two\n---\nHi.\n"})
    own("bad", {})
    (skills / "bad/notes.md").write_bytes(b"\xff")
    own("ro", {f"{MARK}.md": "Hi.\n"})
    (skills / "ro" / f"{MARK}.md").chmod(0)
    inventory = build_inventory(home)
    names = ("tok", "run", "lnk", "far", "two", "bad", "ro")
    ids = {n: item_id(inventory, "claude_code", n) for n in names}
    out = pack(home, project, list(ids.values()))
    assert out.packed == ()
    assert reasons(out) == {
        ids["tok"]: kit_sources.FILES_SECRET,
        ids["run"]: kit_sources.FILES_KIND,
        ids["lnk"]: kit_sources.FILES_LINK,
        ids["far"]: kit_sources.FILES_OUTSIDE,
        ids["two"]: kit_sources.FILES_NAME,
        ids["bad"]: kit_sources.FILES_KIND,
        ids["ro"]: kit_sources.FILES_UNREAD,
    }
    assert not any(MARK in e.reason for e in out.excluded)


def test_linked_plugin_and_built_in_skills_do_not_travel(sandbox_a):
    home, _, _ = sandbox_a
    project = home / "work/api"
    skills = home / ".claude/skills"
    write_skill(home / "elsewhere/linked", {"SKILL.md": "---\nname: linked\n---\nHi.\n"})
    (skills / "linked").symlink_to(home / "elsewhere/linked")
    write_skill(home / "elsewhere", {"half.md": "---\nname: half\n---\nHi.\n"})
    (skills / "half").mkdir()
    (skills / "half/SKILL.md").symlink_to(home / "elsewhere/half.md")
    write_skill(home / ".codex/skills/.system/imagegen", {"SKILL.md": "---\nname: imagegen\n---\n"})
    inventory = build_inventory(home)
    linked = item_id(inventory, "claude_code", "linked")
    half = item_id(inventory, "claude_code", "half")
    part = item_id(inventory, "claude_code", "brainstorming")
    out = pack(home, project, [linked, half, part])
    assert out.packed == ()
    assert reasons(out) == {
        linked: kit_sources.FILES_LINKED,
        half: kit_sources.FILES_LINKED,
        part: PLUGIN_PART,
    }
    # A name that is taken is said first, also for a plugin's skill.
    write_skill(skills / "brainstorming", {"SKILL.md": "---\nname: brainstorming\n---\nMine.\n"})
    named = [i for i in build_inventory(home).items if i.name == "brainstorming"]
    (mine,) = [i.id for i in named if i.client == "claude_code" and i.id != part]
    out = pack(home, project, [mine, part])
    assert [p.item for p in out.packed] == [mine]
    assert reasons(out) == {part: "Another item here has this name"}
    built_in = item_id(inventory, "codex", "imagegen")
    out = pack(home, project, [built_in], client="codex")
    assert (out.packed, reasons(out)) == ((), {built_in: kit_sources.FILES_NOT_OWN})


def test_caps_leave_the_rest_out(sandbox_a):
    home, project, _ = sandbox_a
    skills = home / ".claude/skills"

    def three(name: str) -> None:
        write_skill(
            skills / name,
            {"SKILL.md": f"---\nname: {name}\n---\nHi.\n", "a.md": "A.\n", "b.md": "B.\n"},
        )

    many = [f"s{n:02}" for n in range(33)]
    for name in [*many, "over"]:
        three(name)
    write_skill(skills / "last", {"SKILL.md": "---\nname: last\n---\nHi.\n"})
    write_skill(skills / "big", {"SKILL.md": "Big.\n", "big.txt": "a" * MAX_BYTES})
    md = "---\nname: fits\n---\nHi.\n"

    def size(n: int, name: str = "") -> int:
        files = (package_file("SKILL.md", md), package_file("fill.txt", "a" * n))
        return len(export_package(None, [PackageSkill("fits", files)], name).encode())

    guess = MAX_BYTES - 1000
    n = guess + MAX_BYTES - 40 - size(guess)
    assert size(n) == MAX_BYTES - 40
    write_skill(skills / "fits", {"SKILL.md": md, "fill.txt": "a" * n})
    inventory = build_inventory(home)
    ids = {n: item_id(inventory, "claude_code", n) for n in [*many, "over", "last", "big", "fits"]}

    out = pack(home, project, [ids[n] for n in [*many, "over", "last"]])
    assert [p.item for p in out.packed] == [ids[n] for n in [*many, "last"]]
    assert sum(len(p.skill.files) for p in out.packed) == MAX_FILES
    assert reasons(out) == {ids["over"]: kit_sources.FILES_TOO_MANY}

    out = pack(home, project, [ids["big"]])
    assert (out.packed, reasons(out)) == ((), {ids["big"]: kit_sources.FILES_TOO_LARGE})
    # A smaller skill after a too large one still goes.
    out = pack(home, project, [ids["big"], ids["last"]])
    assert [p.item for p in out.packed] == [ids["last"]]
    assert reasons(out) == {ids["big"]: kit_sources.FILES_TOO_LARGE}

    assert [p.item for p in pack(home, project, [ids["fits"]]).packed] == [ids["fits"]]
    out = pack(home, project, [ids["fits"]], name="Ж" * 60)
    assert (out.packed, reasons(out)) == ((), {ids["fits"]: kit_sources.FILES_TOO_LARGE})


def test_a_nameless_skill_travels_under_its_folder_name(sandbox_a):
    home, project, _ = sandbox_a
    write_skill(home / ".claude/skills/plainly", {"SKILL.md": "Keep it plain.\n"})
    plainly = item_id(build_inventory(home), "claude_code", "plainly")
    out = pack(home, project, [plainly])
    assert out.excluded == ()
    assert [(p.item, p.skill.name) for p in out.packed] == [(plainly, "plainly")]


def test_a_folder_swapped_for_a_link_after_the_walk_is_not_followed(sandbox_a, monkeypatch):
    home, project, _ = sandbox_a
    folder = home / ".claude/skills/swap"
    write_skill(folder, {"SKILL.md": "---\nname: swap\n---\nHi.\n", "sub/x.md": "Inside.\n"})
    write_skill(home / "outside", {"x.md": "Outside.\n"})
    swap = item_id(build_inventory(home), "claude_code", "swap")
    real = kit_sources._listed

    def then_swapped(root, budget):
        listed = real(root, budget)
        shutil.rmtree(folder / "sub")
        (folder / "sub").symlink_to(home / "outside")
        return listed

    monkeypatch.setattr(kit_sources, "_listed", then_swapped)
    out = pack(home, project, [swap])
    assert (out.packed, reasons(out)) == ((), {swap: kit_sources.FILES_LINK})


@pytest.mark.parametrize("project_skill", [False, True])
def test_a_parent_swapped_for_a_link_after_the_scan_is_not_followed(sandbox_a, project_skill):
    home, project, _ = sandbox_a
    skills = (project if project_skill else home) / ".claude/skills"
    write_skill(skills / "notes", {"SKILL.md": "---\nname: notes\n---\nHi.\n"})
    held = found(home)
    notes = next(
        i.id
        for i in held["inventory"].items
        if (i.client, i.name) == ("claude_code", "notes")
        and (i.scope is Scope.PROJECT) is project_skill
    )

    def share_notes():
        return share_candidates(
            held["inventory"],
            held["adapters"],
            held["discovery"],
            held["changes"],
            str(project),
            "claude_code",
            [notes],
            files=True,
        )

    assert [p.item for p in share_notes().packed] == [notes]
    # After the scan the skills folder leads to another tree: same skill, one file more.
    other = home / "other-tree"
    write_skill(other / "notes", {"SKILL.md": "---\nname: notes\n---\nHi.\n", "extra.md": "X.\n"})
    skills.rename(home / "moved-away")
    skills.symlink_to(other)
    out = share_notes()
    assert (out.packed, reasons(out)) == ((), {notes: kit_sources.FILES_MOVED})


def test_a_skills_folder_linked_before_the_scan_still_travels(sandbox_a):
    home, project, _ = sandbox_a
    skills = home / ".claude/skills"
    write_skill(skills / "notes", {"SKILL.md": "---\nname: notes\n---\nHi.\n"})
    skills.rename(home / "dotfiles-skills")
    skills.symlink_to(home / "dotfiles-skills")
    notes = item_id(build_inventory(home), "claude_code", "notes")
    assert [p.item for p in pack(home, project, [notes]).packed] == [notes]


def test_codex_and_cursor_own_skills_travel(sandbox_a):
    home, project, _ = sandbox_a
    write_skill(home / ".agents/skills/cnotes", {"SKILL.md": "---\nname: cnotes\n---\nHi.\n"})
    write_skill(home / ".cursor/skills/pnotes", {"SKILL.md": "---\nname: pnotes\n---\nHi.\n"})
    inventory = build_inventory(home)
    cnotes = item_id(inventory, "codex", "cnotes")
    pnotes = item_id(inventory, "cursor", "pnotes")
    assert [p.item for p in pack(home, project, [cnotes], client="codex").packed] == [cnotes]
    assert [p.item for p in pack(home, project, [pnotes], client="cursor").packed] == [pnotes]


@pytest.mark.parametrize(
    "config",
    [
        '{"version": 1, "apiKey": "sample1234"}',
        '{"apiKey": "sample1234", "version": 1}',
        '{\n  "settings": [{"name": "a"}, {"token": "sample1234"}]\n}\n',
    ],
)
def test_a_secret_field_in_any_order_stays_home(sandbox_a, config):
    home, project, _ = sandbox_a
    write_skill(
        home / ".claude/skills/keys",
        {"SKILL.md": "---\nname: keys\n---\nHi.\n", "config.json": config},
    )
    keys = item_id(build_inventory(home), "claude_code", "keys")
    out = pack(home, project, [keys])
    assert (out.packed, reasons(out)) == ((), {keys: kit_sources.FILES_SECRET})


PADDED = [
    ("config.yaml", "api_key: sample1234\n"),
    ("config.yaml", "api_key: sample1234=\n"),
    ("config.yaml", "api_key: sample1234==\n"),
    ("config.yaml", 'api_key: "sample1234=="\n'),
    ("notes.md", "Authorization: Basic sample1234==\n"),
    ("config.json", '{"api_key":"sample1234=="}'),
]


@pytest.mark.parametrize(("path", "text"), PADDED)
def test_a_padded_secret_value_stays_home(sandbox_a, path, text):
    home, project, _ = sandbox_a
    write_skill(
        home / ".claude/skills/notes", {"SKILL.md": "---\nname: notes\n---\nHi.\n", path: text}
    )
    notes = item_id(build_inventory(home), "claude_code", "notes")
    out = pack(home, project, [notes])
    assert (out.packed, reasons(out)) == ((), {notes: kit_sources.FILES_SECRET})


def test_a_harmless_field_before_a_version_travels(sandbox_a):
    home, project, _ = sandbox_a
    write_skill(
        home / ".claude/skills/plain",
        {"SKILL.md": "---\nname: plain\n---\nHi.\n", "a.json": '{"token": "no", "v": "v2b3c4d5"}'},
    )
    plain = item_id(build_inventory(home), "claude_code", "plain")
    assert [p.item for p in pack(home, project, [plain]).packed] == [plain]


def test_a_secret_in_a_folder_name_or_a_file_path_stays_home(sandbox_a):
    home, project, _ = sandbox_a
    token = "ghp_" + "b" * 36
    write_skill(home / ".claude/skills" / token, {"SKILL.md": "Hi.\n"})
    write_skill(
        home / ".claude/skills/pathy",
        {"SKILL.md": "---\nname: pathy\n---\nHi.\n", f"{token}.md": "Hi.\n"},
    )
    inventory = build_inventory(home)
    named, pathy = (
        item_id(inventory, "claude_code", token),
        item_id(inventory, "claude_code", "pathy"),
    )
    out = pack(home, project, [named, pathy])
    assert out.packed == ()
    assert reasons(out) == {named: kit_sources.FILES_SECRET, pathy: kit_sources.FILES_SECRET}


def test_a_file_skill_named_like_a_shared_reference_is_repeated(sandbox_a):
    home, project, _ = sandbox_a
    write_skill(home / ".claude/skills/review-copy", {"SKILL.md": "---\nname: Review\n---\nHi.\n"})
    inventory = build_inventory(home)
    review = item_id(inventory, "claude_code", "review")
    copy = item_id(inventory, "claude_code", "Review")
    out = pack(home, project, [review, copy])
    assert [c.item for c in out.candidates] == [review]
    assert (out.packed, reasons(out)) == ((), {copy: kit_sources.REPEATED})


REVIEW = KitSkill("review", PUBLIC, COMMIT, "skills/review")


def own_skill(name: str, *more: str) -> PackageSkill:
    """A skill with files, `more` small ones besides its SKILL.md."""
    md = package_file("SKILL.md", f"---\nname: {name}\n---\nHi.\n")
    return PackageSkill(name, (md, *(package_file(path, "Hi.\n") for path in more)))


def write_own(home: Path, skill: PackageSkill) -> None:
    write_skill(home / ".claude/skills" / skill.name, {f.path: f.text for f in skill.files})


def test_the_first_eligible_pick_of_a_skill_wins(sandbox_a):
    home, project, _ = sandbox_a
    md = "---\nname: Review\n---\nMy own words.\n"
    write_skill(home / ".claude/skills/review-copy", {"SKILL.md": md})
    inventory = build_inventory(home)
    review = item_id(inventory, "claude_code", "review")
    copy = item_id(inventory, "claude_code", "Review")
    mine = PackageSkill("Review", (package_file("SKILL.md", md),))
    out = pack(home, project, [copy, review], name="Mine")
    assert out.text == export_package(None, [mine], "Mine")
    assert (out.candidates, [p.item for p in out.packed]) == ((), [copy])
    assert reasons(out) == {review: kit_sources.REPEATED}
    assert PUBLIC not in repr(out)
    out = pack(home, project, [review, copy], name="Mine")
    assert out.text == export_kit([REVIEW])
    assert (out.packed, reasons(out)) == ((), {copy: kit_sources.REPEATED})
    assert "My own words" not in repr(out)
    # Without files the copy cannot go, so the reference does in either order.
    for order in ([copy, review], [review, copy]):
        out = pack(home, project, order, files=False)
        assert out.text == export_kit([REVIEW])
        assert list(reasons(out)) == [copy]
    assert reasons(out) == {copy: "Another item here has this name"}  # review came first
    # Nor can a copy with a secret: it keeps no place.
    token = "ghp_" + "b" * 36
    (home / ".claude/skills/review-copy/SKILL.md").write_text(md + token + "\n")
    out = pack(home, project, [copy, review])
    assert out.text == export_kit([REVIEW])
    assert reasons(out) == {copy: kit_sources.FILES_SECRET}
    assert token not in repr(out)


def test_a_kept_identity_is_read_from_nowhere(sandbox_a, monkeypatch):
    home, project, rows = sandbox_a
    inventory = build_inventory(home)
    picks = [item_id(inventory, "claude_code", n) for n in ("review", "lint", PRIVATE_SKILL)]
    looked: list[object] = []

    def counted(name: str) -> None:
        real = getattr(kit_sources, name)

        def look(*args):
            looked.append(name)
            return real(*args)

        monkeypatch.setattr(kit_sources, name, look)

    for name in ("_folder", "_hash", "_open_skill"):
        counted(name)
    real_origins = kit_sources.recorded_origins

    def origins(source, changes, folders, *more):
        looked.extend(folders)
        return real_origins(source, changes, folders, *more)

    monkeypatch.setattr(kit_sources, "recorded_origins", origins)

    def fetch(*args):
        looked.append("fetch")
        raise OSError("no network")

    kept = (KitSkill("LINT", "other/repo", COMMIT, "x"), own_skill("Review"))
    kept = (*kept, own_skill(PRIVATE_SKILL.upper()))
    options = {"chosen": {picks[1]: rows["lint"]}, "fetch": fetch}
    for files in (False, True):
        out = pack(home, project, picks, files=files, kept=kept, **options)
        assert reasons(out) == dict.fromkeys(picks, kit_sources.REPEATED)
        assert out.text == export_package(export_kit(kept[:1]), kept[1:])
        assert looked == []
    # The same picks with nothing kept are looked at in every one of these ways.
    pack(home, project, picks, **options)
    assert {"_folder", "_hash", "_open_skill", "fetch"} < set(looked)
    assert os.path.realpath(home / ".claude/skills/review") in looked  # for recorded_origins


def test_a_kept_plugin_or_server_is_not_added_again(sandbox_a):
    home, project, rows = sandbox_a
    inventory = build_inventory(home)
    plugin = item_id(inventory, "claude_code", "team-tools@demo-market", ItemKind.PLUGIN)
    server = item_id(inventory, "claude_code", "reviews", ItemKind.MCP_SERVER)
    kept = (KitPlugin("Team-Tools", PUBLIC), KitServer("org.example/Reviews"))
    chosen = {plugin: rows["plugin"], server: rows["server"]}
    out = pack(home, project, [plugin, server], kept=kept, chosen=chosen)
    assert out.text == export_kit(kept)
    assert reasons(out) == {plugin: kit_sources.REPEATED, server: kit_sources.REPEATED}


def test_room_goes_in_the_order_sent(sandbox_a):
    home, project, _ = sandbox_a
    small = own_skill("small")
    write_own(home, small)
    inventory = build_inventory(home)
    review = item_id(inventory, "claude_code", "review")
    mine = item_id(inventory, "claude_code", "small")

    def big(n: int) -> PackageSkill:
        md = package_file("SKILL.md", "---\nname: big\n---\nHi.\n")
        return PackageSkill("big", (md, package_file("fill.txt", "a" * n)))

    def size(n: int, ref: bool, file: bool) -> int:
        skills = [big(n), *([small] if file else [])]
        return len(export_package(export_kit([REVIEW]) if ref else None, skills).encode())

    guess = MAX_BYTES - 3000
    n = guess + MAX_BYTES - max(size(guess, True, False), size(guess, False, True))
    assert max(size(n, True, False), size(n, False, True)) == MAX_BYTES
    for order in ([mine, review], [review, mine]):
        out = pack(home, project, order, kept=(big(n),))
        assert [x.item for x in (*out.candidates, *out.packed)] == order[:1]
        assert reasons(out) == {order[1]: kit_sources.FILES_TOO_LARGE}
        assert out.text is not None and len(out.text.encode()) <= MAX_BYTES


def test_references_past_their_limit_leave_only_the_last_out(sandbox_a, monkeypatch):
    home, project, rows = sandbox_a
    inventory = build_inventory(home)
    review = item_id(inventory, "claude_code", "review")
    plugin = item_id(inventory, "claude_code", "team-tools@demo-market", ItemKind.PLUGIN)
    server = item_id(inventory, "claude_code", "reviews", ItemKind.MCP_SERVER)
    chosen = {plugin: rows["plugin"], server: rows["server"]}
    two = export_kit([REVIEW, KitPlugin("team-tools", PUBLIC)])
    # 50 of the longest references are under the real 64 KiB, so the limit is lowered here.
    monkeypatch.setattr(kits, "MAX_BYTES", len(two))
    out = pack(home, project, [review, plugin, server], files=False, chosen=chosen)
    assert out.text == two
    assert [c.item for c in out.candidates] == [review, plugin]
    assert reasons(out) == {server: kit_sources.FILES_TOO_LARGE}


def test_kept_files_count_against_100_files(sandbox_a):
    home, project, _ = sandbox_a
    kept = own_skill("kept", *(f"f{n}.md" for n in range(MAX_FILES - 2)))
    assert len(kept.files) == MAX_FILES - 1
    write_own(home, own_skill("pair", "more.md"))
    write_own(home, own_skill("single"))
    inventory = build_inventory(home)
    pair, single = (item_id(inventory, "claude_code", n) for n in ("pair", "single"))
    out = pack(home, project, [pair, single], kept=(kept,))
    assert [p.item for p in out.packed] == [single]
    assert reasons(out) == {pair: kit_sources.FILES_TOO_MANY}


def test_files_leave_out_an_own_skill_that_names_a_home_folder_path(sandbox_a):
    home, project, _ = sandbox_a
    private = "Read /Users/alice/private.md\n"
    write_skill(
        home / ".claude/skills/homey",
        {"SKILL.md": "---\nname: homey\n---\nHi.\n", "notes.md": private},
    )
    inventory = build_inventory(home)
    homey = item_id(inventory, "claude_code", "homey")
    out = pack(home, project, [homey])
    assert out.packed == ()
    assert reasons(out) == {homey: kit_sources.FILES_OUTSIDE}
    assert out.candidates == ()
    assert "alice" not in repr(out.packed)
