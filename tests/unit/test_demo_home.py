"""The demo's sample homes, and the cases later parts name in them."""

import json
import shutil
from pathlib import Path

import pytest

from kitden import discovery, system
from kitden.changes.backup import ChangeStore
from kitden.changes.engine import Engine
from kitden.context.claude_tools import read_tools
from kitden.demo import (
    DEMO_SECRET,
    VERSIONS,
    build_demo_home,
    demo_adapters,
    demo_build,
    keychain_file,
)
from kitden.demo.sample import CODE_REVIEW_SKILL, DESCRIPTIONS, PUBLIC_SKILL, tool_lines
from kitden.discovery import Discovery
from kitden.gateways import data_dir
from kitden.kits import KitSkill
from kitden.local_gateway.project import project_chain
from kitden.local_gateway.settings import (
    deciding_project,
    load_calls,
    load_settings,
    load_since,
    load_tools,
)
from kitden.local_gateway.views import held_servers, tools_view
from kitden.model import ClientStatus, Enabled, ItemKind, Scope
from kitden.views.catalog import market_servers
from kitden.views.context_view import context_view
from kitden.views.effective import effective_view
from kitden.views.inventory import build_inventory
from kitden.views.kit_sources import CHANGED, NO_REFERENCE, UNCHECKED, share_candidates
from kitden.views.setup_server import setup_server_state
from kitden.views.skills import front_matter


def _found(inventory):
    return {c.id for c in inventory.clients if c.status is ClientStatus.FOUND}


def _rel(home, path):
    return Path(path).relative_to(home).as_posix()


def test_the_small_sample_is_claude_code_and_one_project(tmp_path):
    home = build_demo_home(tmp_path, "small")
    inventory = demo_build(home)()
    assert home == tmp_path / "home"
    assert _found(inventory) == {"claude_code"}
    assert [_rel(home, p.path) for p in inventory.projects] == ["work/atlas"]
    kinds = [i.kind for i in inventory.items]
    assert kinds.count(ItemKind.MCP_SERVER) >= 2 and kinds.count(ItemKind.SKILL) >= 2
    assert ItemKind.PLUGIN in kinds


def test_the_medium_sample_has_three_clients_five_projects_and_about_60_items(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    inventory = demo_build(home)()
    assert {c.id: c.version for c in inventory.clients} == VERSIONS
    assert 50 <= len(inventory.items) <= 75
    assert {_rel(home, p.path): p.exists for p in inventory.projects} == {
        "work/atlas": True,
        "work/atlas/web": True,
        "work/website": True,
        "work/sandbox": True,
        "work/old-app": False,
    }
    codex = next(a for a in demo_adapters(home) if a.id == "codex")
    assert codex.trusts(str(home / "work/atlas"))
    assert not codex.trusts(str(home / "work/sandbox"))


def test_the_medium_sample_contract(tmp_path):
    """The cases later parts name; read as any test reads a home, under the conftest guards."""
    home = build_demo_home(tmp_path, "medium")
    inventory = build_inventory(home)
    items = inventory.items
    assert _found(inventory) == {"claude_code", "codex", "cursor"}
    for name, clients in (
        ("code-review", {"codex", "cursor"}),
        ("brandkit", {"claude_code", "cursor"}),
    ):
        shared = [i for i in items if i.kind is ItemKind.SKILL and i.name == name]
        assert {i.client for i in shared} == clients
        assert len({i.source.path for i in shared}) == 1  # one folder, read by two clients
    docs = [
        i
        for i in items
        if i.kind is ItemKind.MCP_SERVER and i.name == "docs" and i.scope is Scope.USER
    ]
    assert sorted(i.client for i in docs) == ["claude_code", "codex"]
    fields = {tuple(p for p in i.summary if p[0] in ("command", "args", "url")) for i in docs}
    assert len(fields) == 2  # same name, two sources
    for client in ("claude_code", "codex"):  # and it loads in both, for all projects
        assert "docs" in {i.name for i in effective_view(inventory, client, None).items}
    view = effective_view(inventory, "claude_code", str(home / "work/atlas"))
    assert [(w.scope, lo.scope, m) for w, lo, m in view.shadowed if w.name == "docs"] == [
        (Scope.PROJECT, Scope.USER, "override")
    ]
    website = str(home / "work/website")
    plugin = [i for i in items if i.name == "superpowers@demo-market" and i.project == website]
    assert [(i.client, i.scope, i.enabled) for i in plugin] == [
        ("claude_code", Scope.PROJECT, Enabled.OFF),
        ("cursor", Scope.PROJECT, Enabled.OFF),  # it follows the project's settings too
    ]
    settings, tools = load_settings(home), load_tools(home)
    search = next(
        t for t in tools_view(settings, tools, "files", [])["tools"] if t["name"] == "search_files"
    )
    assert (search["hint"], search["state"]) == ("unknown", "on")
    assert [(_rel(home, p.path), str(p.unknown_reason)) for p in inventory.problems] == [
        ("work/website/.cursor/mcp.json", "parse_error")
    ]
    names = {i.name for i in items if i.kind is ItemKind.INSTRUCTIONS}
    assert {"CLAUDE.md", "AGENTS.md", "review", "reviewer"} <= names
    agent = (home / ".claude/agents/reviewer.md").read_text()
    assert "name: reviewer" in agent and "description:" in agent
    states = {s["client"]: s["state"] for s in setup_server_state(inventory)}
    assert states == {"claude_code": "added", "codex": "added", "cursor": "missing"}
    assert any(i.client == "cursor" and i.name == "files" and i.via_gateway is None for i in items)


def test_the_medium_sample_has_a_kitden_gateway_with_rules_and_tools(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    inventory = demo_build(home)()
    settings, tools = load_settings(home), load_tools(home)
    held = {s["name"]: (s["kind"], s["plain_secrets"]) for s in held_servers(settings, [], tools)}
    assert held == {"files": ("local", True), "tracker": ("remote", False)}
    hints = {t["name"]: t["hint"] for t in tools_view(settings, tools, "files", [])["tools"]}
    assert hints == {
        "read_file": "reads",
        "write_file": "writes",
        "delete_file": "may write",
        "search_files": "unknown",
    }
    new = {t["name"]: t["new"] for t in tools_view(settings, tools, "tracker", [])["tools"]}
    assert new == {"list_issues": False, "create_issue": False, "export_report": True}
    web, atlas = str(home / "work/atlas/web"), str(home / "work/atlas")
    chain = project_chain(web, home, [p.path for p in inventory.projects])
    assert chain == [web, atlas]
    assert deciding_project(settings, chain, "files", "write_file") == atlas  # parent's rule
    assert deciding_project(settings, chain, "files", "search_files") == web  # its own rule
    assert settings.get("path")
    assert load_calls(home)["files"]["read_file"]["count"] == 12
    assert load_since(home) == {"files": "2026-10-02T09:00Z", "tracker": "2026-10-02T09:00Z"}
    assert json.loads(keychain_file(home).read_text()) == {
        "kitden tracker/Authorization": "Bearer DEMO_SECRET_TRACKER"
    }


def test_the_small_sample_keeps_its_own_path_and_an_empty_keychain(tmp_path):
    home = build_demo_home(tmp_path, "small")
    assert load_settings(home) == {
        "version": 1,
        "path": "/usr/local/bin:/usr/bin:/bin",
        "servers": {},
        "rules": {"global": {}, "projects": {}},
    }
    assert json.loads(keychain_file(home).read_text()) == {}


def test_the_large_sample_has_hundreds_of_items_long_names_and_many_projects(tmp_path):
    home = build_demo_home(tmp_path, "large")
    inventory = demo_build(home)()
    assert len(inventory.items) >= 300
    assert len(inventory.projects) > 10
    assert max(len(i.name) for i in inventory.items) >= 60
    assert max(len(Path(p.path).name) for p in inventory.projects) >= 60
    servers = [
        i
        for i in inventory.items
        if i.kind is ItemKind.MCP_SERVER and i.name.startswith("bench-server-")
    ]
    assert len(servers) == 150 and {i.client for i in servers} == {"claude_code", "codex", "cursor"}
    plugins = [
        i
        for i in inventory.items
        if i.kind is ItemKind.PLUGIN
        and i.client == "claude_code"
        and i.name.endswith("@bench-market")
    ]
    assert len(plugins) == 30
    folders = (".claude/skills", ".agents/skills", ".cursor/skills")
    skills = [p for f in folders for p in (home / f).glob("bench-skill-*/SKILL.md")]
    assert len(skills) == 120 and all(list((home / f).glob("bench-skill-*")) for f in folders)
    direct = {
        i.name for i in inventory.items if i.kind is ItemKind.MCP_SERVER and i.via_gateway is None
    }
    held = load_settings(home)["servers"]
    assert len(direct) > 6 and len(held) > 6
    assert {"files", "tracker"} <= set(held)  # medium's cases stay
    assert max(len(name) for name in held) > 40
    assert all(load_tools(home).get(name) for name in held)


@pytest.mark.parametrize("size", ["small", "medium", "large"])
def test_a_sample_holds_demo_secrets_and_no_sentinel(tmp_path, size):
    build_demo_home(tmp_path, size)
    files = [p for p in tmp_path.rglob("*") if p.is_file() and not p.is_symlink()]
    text = "".join(p.read_text(errors="ignore") for p in files)
    assert text.count(DEMO_SECRET) >= (2 if size == "small" else 6)
    assert "SENTINEL" not in text


def test_the_same_size_writes_the_same_files(tmp_path):
    def files(home):
        return {
            p.relative_to(home.parent).as_posix(): p.read_text().replace(str(home), "~")
            for p in sorted(home.parent.rglob("*"))
            if p.is_file() and not p.is_symlink() and p.suffix != ".vscdb"
        }

    assert files(build_demo_home(tmp_path / "a", "medium")) == files(
        build_demo_home(tmp_path / "b", "medium")
    )


def test_an_unknown_size_is_refused(tmp_path):
    with pytest.raises(ValueError, match=r"Choose small, medium or large\."):
        build_demo_home(tmp_path, "huge")


def test_a_home_that_exists_is_not_written_over(tmp_path):
    (tmp_path / "home").mkdir()
    with pytest.raises(FileExistsError):
        build_demo_home(tmp_path, "small")


def test_the_demo_marketplace_has_two_servers_the_gateway_can_add(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    inventory = demo_build(home)()
    adapters = {a.id: a for a in demo_adapters(home)}
    rows = market_servers(inventory, adapters, set())
    free = {(r["name"], r["kind"]) for r in rows if r["refusal"] is None}
    assert free == {("db-query", "local"), ("test-status", "remote")}


def test_the_linux_sample_stays_inside_its_folder(tmp_path, system, monkeypatch):
    system("linux")
    outside = tmp_path / "outside"
    monkeypatch.setenv("XDG_CONFIG_HOME", str(outside))
    build_demo_home(tmp_path / "demo", "medium")  # medium has Cursor
    assert not outside.exists()


def _context(home):
    cards = context_view(demo_build(home)(), home, home / ".codex", None, {})["clients"]
    return {card["client"]: card for card in cards}


def test_the_medium_sample_has_a_last_chat_in_claude_code_and_codex(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    cards = _context(home)
    claude, codex = cards["claude_code"], cards["codex"]
    assert claude["checked"] and codex["checked"]
    # Claude Code's own skills fill a 200K window's list: most of the user's show only a name.
    assert claude["fact"]["folder"] == str(home / "work/atlas")
    assert [w["title"] for w in claude["windows"]] == ["200K window", "1M window"]
    misfit = claude["windows"][0]["result"]["misfit"]
    assert (misfit["kind"], misfit["n"], len(misfit["names"])) == ("name", 4, 4)
    assert claude["windows"][1]["result"]["misfit"] is None
    assert len(claude["skills"]) == 20
    assert sorted(s["name"] for s in claude["skills"] if s["side"] == 1) == [
        "brandkit",
        "release-notes",
        "shared-style",
        "superpowers:planning",
    ]
    # Codex has room for all five; its own imagegen is turned off, so its chat did not list it.
    assert codex["windows"][0]["result"]["misfit"] is None
    on = [s for s in codex["skills"] if s["state"] == "on"]
    assert sorted(s["name"] for s in on) == [
        "api-style",
        "code-review",
        "docker-expert",
        "langfuse",
        "skill-installer",
    ]
    assert all(s["side"] == 0 and s["size"] > 40 for s in on)
    (off,) = (s for s in codex["skills"] if s["state"] == "off")
    assert (off["name"], off["group"], off["side"]) == ("imagegen", "built_in", None)


def test_the_medium_sample_chat_lists_the_gateway_tools(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    log = "-sample-work-atlas/3f6c2a1e-5b7d-4c8e-9a0b-1d2e3f4a5b6c.jsonl"
    sent = read_tools(home / ".claude/projects" / log)
    assert sent is not None
    cached = [t["name"] for tools in load_tools(home).values() for t in tools]
    assert sent.names == tuple(sorted(f"mcp__kitden__{name}" for name in cached))
    assert (sent.full, sent.search, sent.failed) == ((), True, ())


def test_tool_lines_can_leave_out_tool_search(tmp_path):
    tool = {"name": "mcp__browser__open", "description": "Open a page.", "input_schema": {}}
    log = tmp_path / "chat.jsonl"
    lines = tool_lines([], full=[tool], search=False)
    log.write_text("".join(json.dumps(line) + "\n" for line in lines))
    sent = read_tools(log)
    assert sent is not None
    assert sent.search is False


@pytest.mark.parametrize("size", ["small", "large"])
def test_each_sample_has_a_chat_that_lists_every_skill_it_holds(tmp_path, size):
    home = build_demo_home(tmp_path, size)
    for card in _context(home).values():
        if card["client"] == "cursor":
            continue
        assert card["checked"]
        # Each skill on disk that is on is in the list, and each listed skill that is not built
        # in is on disk.
        assert all(s["side"] is not None or s["state"] == "off" for s in card["skills"])
        assert all(s["item"] or s["source"] for s in card["skills"])


def test_the_demo_never_reads_the_real_org_folder(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    claude = next(a for a in demo_adapters(home) if a.id == "claude_code")
    assert claude.managed != system.claude_managed_dir() and not claude.managed.exists()


# --- The sample's public skill: code-review, shareable in a Kit ------------------------------

PUBLIC_PATH = "examples/skills/code-review"
PINNED = "1a5d8915fe1f36e8db390beca4033ef56df42c6f"  # a commit that holds this file
PUBLIC_FILE = Path(__file__).parents[2] / PUBLIC_PATH / "SKILL.md"


def _held(home):
    """What the server holds for the sample: inventory, adapters, catalog and change records."""
    engine = Engine(ChangeStore(data_dir(home)), run=lambda *_: pytest.fail("no command"))
    return demo_build(home)(), demo_adapters(home), Discovery(home), list(engine.changes.values())


def _share(home, client, names):
    inventory, adapters, source, changes = _held(home)
    atlas = str(home / "work/atlas")
    view = effective_view(inventory, client, atlas)
    items = [
        next(i.id for i in view.items + view.off if i.kind is ItemKind.SKILL and i.name == name)
        for name in names
    ]
    found = share_candidates(inventory, adapters, source, changes, atlas, client, items)
    by_id = {i.id: i.name for i in inventory.items}
    shared = [c.ref for c in found.candidates]
    return shared, [(by_id[e.item], e.reason) for e in found.excluded]


def test_the_sample_code_review_is_the_public_file(tmp_path):
    assert PUBLIC_FILE.read_text() == CODE_REVIEW_SKILL
    home = build_demo_home(tmp_path, "medium")
    skill_md = home / ".agents/skills/code-review/SKILL.md"
    assert skill_md.read_bytes() == PUBLIC_FILE.read_bytes()
    assert front_matter(skill_md)["description"] == DESCRIPTIONS["code-review"]


def test_the_sample_shares_its_code_review_skill(tmp_path, monkeypatch):
    monkeypatch.setattr(discovery, "download", lambda *a: pytest.fail("no download"))
    home = build_demo_home(tmp_path, "medium")
    ref = KitSkill(*PUBLIC_SKILL)
    assert ref == KitSkill("code-review", "KonstantinStarovoytov/kitden", PINNED, PUBLIC_PATH)
    assert _share(home, "cursor", ["code-review", "ui-polish"]) == (
        [ref],
        [("ui-polish", NO_REFERENCE)],
    )
    assert _share(home, "codex", ["code-review"]) == ([ref], [])


def test_an_edited_sample_skill_is_left_out(tmp_path):
    home = build_demo_home(tmp_path, "medium")
    with (home / ".agents/skills/code-review/SKILL.md").open("a") as skill_md:
        skill_md.write("\n")
    assert _share(home, "cursor", ["code-review"]) == ([], [("code-review", CHANGED)])


def test_a_missing_cached_copy_is_left_out_and_nothing_is_fetched(tmp_path, monkeypatch):
    monkeypatch.setattr(discovery, "download", lambda *a: pytest.fail("no download"))
    home = build_demo_home(tmp_path, "medium")
    _, repo, commit, path = PUBLIC_SKILL
    cached = Discovery(home).cached(repo, commit, path)
    assert cached is not None
    shutil.rmtree(cached)
    assert _share(home, "cursor", ["code-review"]) == ([], [("code-review", UNCHECKED)])


def test_the_sample_lists_no_change_of_its_own(tmp_path):
    home = build_demo_home(tmp_path / "m", "medium")
    assert ChangeStore(data_dir(home)).entries() == []
    small = build_demo_home(tmp_path / "s", "small")
    assert not (data_dir(small) / "discovery").exists()
    assert not (data_dir(small) / "changes").exists()
