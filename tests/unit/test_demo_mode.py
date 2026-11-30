"""The page server in demo mode: the sample's home, stand-ins for everything that would leave it,
and `/api/about`."""

import json
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import pytest
from starlette.testclient import TestClient

import kitden
from kitden.changes.actions import KITDEN_GATEWAY
from kitden.clients import version_cache
from kitden.context.claude_log import last_claude_list
from kitden.demo import (
    CANNED_TOOLS,
    NOT_IN_DEMO,
    VERSIONS,
    build_demo_home,
    demo_build,
    keychain_file,
)
from kitden.demo.sample import CHAT_AT
from kitden.gateways import data_dir
from kitden.local_gateway.settings import load_settings
from kitden.system import secret_store_name
from kitden.views import inventory as inventory_module
from kitden.views.inventory import Inventory, build_inventory
from kitden.web.app import create_app
from tests.conftest import make_home

ORIGIN = "http://127.0.0.1:47800"
POST = {"Origin": ORIGIN, "X-Tool-Request": "1"}


@contextmanager
def demo_page(root, size="medium", **options):
    home = build_demo_home(root, size)
    app = create_app(demo_build(home), token="tok", port=47800, home=home, demo=True, **options)
    with TestClient(app, base_url=ORIGIN, follow_redirects=False) as page:
        page.get("/?token=tok")
        page.home = home
        yield page


def until(ready, seconds=5.0):
    end = time.monotonic() + seconds
    while not ready():
        assert time.monotonic() < end, "gave up waiting"
        time.sleep(0.05)


def scan_done(page):
    """The first scan and everything after it (versions, marketplaces) are done."""
    view = page.get("/api/progress").json()
    return view["ready"] and all(step["done"] for step in view["steps"])


def preview(page, action, targets, params):
    body = {"action": action, "targets": targets, "params": params}
    answer = page.post("/api/changes/preview", json=body, headers=POST)
    assert answer.status_code == 200, answer.text
    return answer.json()


def test_about_says_the_version_and_whether_it_is_a_demo(tmp_path):
    with demo_page(tmp_path / "demo") as page:
        assert page.get("/api/about").json() == {
            "version": kitden.__version__,
            "demo": True,
            "secrets": secret_store_name(),
        }
    home = make_home(tmp_path, "claude_code/2.1.283")
    app = create_app(lambda: build_inventory(home), token="tok", port=47800, home=home)
    with TestClient(app, base_url=ORIGIN) as page:
        page.get("/?token=tok")
        assert page.get("/api/about").json()["demo"] is False


def test_about_answers_before_the_first_scan(tmp_path):
    gate = threading.Event()

    def slow(**options):
        gate.wait(10)
        return Inventory()

    app = create_app(slow, token="tok", port=47800, first_scan_later=True)
    with TestClient(app, base_url=ORIGIN) as page:
        page.get("/?token=tok")
        try:
            assert page.get("/api/about").json()["demo"] is False
            # The scan is still waiting: had /api/about waited for it, it would be done now.
            assert page.get("/api/progress").json()["ready"] is False
        finally:
            gate.set()


def test_a_demo_needs_the_sample_home():
    with pytest.raises(ValueError, match=r"Demo mode needs the sample's home folder\."):
        create_app(lambda: Inventory(), token="tok", port=47800, demo=True)


def test_the_demo_shows_the_sample_versions_and_reads_none(tmp_path, monkeypatch):
    # Recorded, not raised: the page swallows an error of the version read.
    calls = []

    def recorder(name):
        def called(*args, **kwargs):
            calls.append(name)
            return {}

        return called

    for name in ("stale_clients", "refresh_versions", "cached_version"):
        monkeypatch.setattr(version_cache, name, recorder(name))
    # As `kitden serve` starts the page: the scan, then the versions, in the background.
    with demo_page(tmp_path, first_scan_later=True, quick_first=True) as page:
        until(lambda: scan_done(page))
        assert {c["id"]: c["version"] for c in page.get("/api/clients").json()} == VERSIONS
    assert calls == []


def test_the_demo_ignores_codex_home(tmp_path, monkeypatch):
    real = tmp_path / "real-codex"
    real.mkdir()
    (real / "config.toml").write_text('[mcp_servers.from-real-codex]\nurl = "https://r.test/mcp"\n')
    monkeypatch.setenv("CODEX_HOME", str(real))
    with demo_page(tmp_path / "demo") as page:
        assert "from-real-codex" not in page.get("/api/items").text
        # A change goes into the sample's Codex file too, not into CODEX_HOME.
        tools = next(
            i
            for i in page.get("/api/items?kind=mcp_server").json()
            if (i["client"], i["name"]) == ("cursor", "browser-tools")
        )
        change = preview(page, "mcp.add", [{"client": "codex"}], {"item": tools["id"]})
        assert [s["client"] for s in change["steps"]] == ["codex"]
        assert Path(change["steps"][0]["path"]).is_relative_to(page.home)


def test_the_demo_reads_no_app_folder(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(inventory_module, "app_url", lambda client, roots: seen.append(roots))
    with demo_page(tmp_path) as page:
        page.get("/api/clients")
    assert seen and all(list(roots) == [] for roots in seen)


def test_a_marketplace_is_not_part_of_the_demo(tmp_path):
    with demo_page(tmp_path) as page:
        body = {
            "action": "marketplace.add",
            "targets": [{"client": "claude_code"}],
            "params": {"source": "team/market"},
        }
        market = page.post("/api/changes/preview", json=body, headers=POST)
    assert (market.status_code, market.json()) == (422, {"detail": NOT_IN_DEMO})


def test_moving_a_remote_server_in_uses_the_stand_ins(tmp_path):
    with demo_page(tmp_path) as page:
        home = page.home
        files = [home / ".claude.json", data_dir(home) / "gateway.json"]
        before = {p: p.read_bytes() for p in files}
        github = next(
            i
            for i in page.get("/api/items?kind=mcp_server").json()
            if (i["client"], i["name"]) == ("claude_code", "github")
        )
        change = preview(
            page, "gateway.move", [{"item": github["id"]}], {"gateway": KITDEN_GATEWAY}
        )
        done = page.post(f"/api/changes/{change['id']}/apply", headers=POST).json()
        assert done["state"] == "verified"
        stored = json.loads(keychain_file(home).read_text())
        assert stored["kitden github/Authorization"].startswith("Bearer DEMO_SECRET_")
        held = load_settings(home)["servers"]["github"]
        assert held["headers"]["Authorization"] == {"keychain": "github/Authorization"}
        names = [t["name"] for t in CANNED_TOOLS]
        until(
            lambda: (
                [t["name"] for t in page.get("/api/gateway/tools?server=github").json()["tools"]]
                == names
            )
        )
        undone = page.post(f"/api/changes/{change['id']}/undo", headers=POST).json()
        assert undone["state"] == "undone"
        assert "kitden github/Authorization" not in json.loads(keychain_file(home).read_text())
        assert {p: p.read_bytes() for p in files} == before


def test_put_back_reads_the_stand_in_keychain(tmp_path):
    with demo_page(tmp_path) as page:
        change = preview(page, "gateway.put_back", [{"client": "cursor"}], {"server": "tracker"})
    assert [s["client"] for s in change["steps"]] == ["cursor"]
    assert "DEMO_SECRET_" not in json.dumps(change)


def move_all_items(view):
    """The entries of "Move all N…" on the Kitden gateway's Details, by the card's rule written
    again (gateway-details.js kitdenCard): every move and local row with entries and nothing that
    keeps it out, but not a name in two outside groups, which moves on its own."""
    rows = [row for group in view["groups"].values() for row in group]
    twice = {row["name"] for row in rows if sum(r["name"] == row["name"] for r in rows) > 1}
    return [
        item
        for key in ("move", "local")
        for row in view["groups"][key]
        if row["items"] and not row["stays"] and row["name"] not in twice
        for item in row["items"]
    ]


def test_move_all_on_the_kitden_gateway_previews_the_medium_sample(tmp_path):
    # docs is remote in Claude Code and local in Codex: with it, the move is refused (422).
    # Cursor's files lacks the token the gateway's files has: it stays out too.
    with demo_page(tmp_path) as page:
        items = move_all_items(page.get("/api/gateway-view").json())
        assert len(items) == 4
        targets = [{"item": item} for item in items]
        change = preview(page, "gateway.move", targets, {"gateway": KITDEN_GATEWAY})
    assert change["state"] == "previewed"
    # The servers it takes out of a client (as parts.js movedNames): not the kitden entry it adds.
    leaving = [s for s in change["steps"] if s["client"] not in ("gateway", "kitden")]
    moved = {s["name"] for s in leaving if s["name"] != "kitden"}
    assert moved == {"analytics", "browser-tools", "github", "n8n"}


def test_about_names_the_keyring_on_linux(tmp_path, system):
    system("linux")
    with demo_page(tmp_path / "demo") as page:
        assert page.get("/api/about").json()["secrets"] == "keyring"


def test_the_samples_chat_is_yours(tmp_path):
    small = build_demo_home(tmp_path / "small", "small")
    got = last_claude_list(small / ".claude", None, mine=True)
    assert (got.kind, got.typed) == ("you", CHAT_AT)
    # The large sample also holds one older log with no marks at all.
    large = build_demo_home(tmp_path / "large", "large")
    logs = sorted((large / ".claude/projects").glob("*/*.jsonl"))
    unmarked = [p for p in logs if '"turnOrigin"' not in p.read_text()]
    assert len(logs) == 15  # and the older chats for the chat menu (see the test below)
    assert len(unmarked) == 1
    entry = json.loads(unmarked[0].read_text().splitlines()[0])
    assert entry["timestamp"] < CHAT_AT


def test_the_samples_other_chats_leave_the_default_as_it_was(tmp_path, monkeypatch, capsys):
    """The medium sample holds older chats for the chat menu; the default chat, and what
    `kitden show context` says, are the same as with the last chats alone."""
    from kitden.cli import main

    home = build_demo_home(tmp_path, "medium")
    got = last_claude_list(home / ".claude", None, mine=True)
    assert (got.kind, got.typed) == ("you", CHAT_AT)
    assert got.chat == "3f6c2a1e-5b7d-4c8e-9a0b-1d2e3f4a5b6c"
    claude = sorted((home / ".claude/projects").glob("*/*.jsonl"))
    codex = sorted((home / ".codex/sessions").glob("*/*/*/*.jsonl"))
    assert (len(claude), len(codex)) == (14, 6)
    monkeypatch.chdir(home / "work/atlas")

    def show() -> str:
        capsys.readouterr()
        assert main(["show", "context", "--home", str(home)]) == 0
        return capsys.readouterr().out

    with_all = show()
    for log in [*claude, *codex]:
        if not log.name.startswith(("3f6c2a1e-", "rollout-2026-10-01T12-00-00-sample")):
            log.unlink()
    assert show() == with_all
