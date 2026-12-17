"""Add a direct MCP server one client has to another client (spec 3.4)."""

import json
import tomllib

import pytest

from kitden.gateways import data_dir
from kitden.views.inventory import default_adapters
from tests.conftest import make_home, write_cursor_fixture_state
from tests.unit.test_api_changes import FakeClaude
from tests.unit.test_local_gateway_move import add_claude, add_cursor
from tests.unit.test_local_gateway_views import POST, add_kitden, page_for


@pytest.fixture
def home(tmp_path, monkeypatch):
    home = make_home(tmp_path, "claude_code/2.1.283", "codex/0.159.2", "cursor/3.21.16")
    write_cursor_fixture_state(home)
    return home


def _add(page, item_id, *clients):
    body = {
        "action": "mcp.add",
        "targets": [{"client": c} for c in clients],
        "params": {"item": item_id},
    }
    return page.post("/api/changes/preview", json=body, headers=POST)


def _item(page, who, name, scope="user"):
    items = page.get("/api/items?kind=mcp_server").json()
    return next(i for i in items if (i["client"], i["name"], i["scope"]) == (who, name, scope))


def _offers(page, name):
    """What the page decides for "Add to <client>" (`outsideCard` in gateway-details.js): the
    row's server is outside the gateway, the clients without it are the ones that can get it,
    and `cannot_add` names the reason a client cannot. Returns {client: item id or reason}."""
    view = page.get("/api/gateway-view").json()["groups"]
    assert any(row["name"] == name for group in ("move", "local") for row in view[group])
    definitions = page.get(f"/api/explain?name={name}&kind=mcp_server").json()["definitions"]
    source = next(
        d for d in definitions if d["scope"] == "user" and "mcp.remove_direct" in d["actions"]
    )
    have = {d["client"] for d in definitions}
    columns = [c["id"] for c in page.get("/api/map").json()["columns"]]
    return {c: source["cannot_add"].get(c) or source["id"] for c in columns if c not in have}


def test_the_page_offers_add_for_a_direct_server_another_client_lacks(home):
    with page_for(home) as page:
        github = _item(page, "claude_code", "github")["id"]
        assert _offers(page, "github") == {"codex": github, "cursor": github}
        # A local server is copied too.
        n8n = _item(page, "cursor", "n8n-mcp")["id"]
        assert _offers(page, "n8n-mcp") == {"claude_code": n8n, "codex": n8n}
        # Names match exactly: Cursor's Neon is not Codex's neon.
        neon = _item(page, "codex", "neon")["id"]
        assert _offers(page, "neon")["cursor"] == neon
        # The offered Add is one the preview accepts.
        assert _add(page, github, "codex").status_code == 200
        # A server that is turned off has no source to copy: a reason, and a 422 with it.
        off = "The entry is turned off; turn it on first."
        assert _offers(page, "aseprite") == {"claude_code": off, "cursor": off}
        refused = _add(page, _item(page, "codex", "aseprite")["id"], "claude_code")
        assert (refused.status_code, refused.json()["detail"]) == (422, off)
        # A project entry is no source: it is not offered anywhere.
        names = [
            r["name"] for g in page.get("/api/gateway-view").json()["groups"].values() for r in g
        ]
        assert "docs" not in names


def test_adding_a_server_to_another_client_previews_applies_and_undoes(home):
    config = home / ".codex/config.toml"
    before = config.read_bytes()
    with page_for(home) as page:
        change = _add(page, _item(page, "claude_code", "github")["id"], "codex").json()
        assert [(s["client"], s["name"]) for s in change["steps"]] == [("codex", "github")]
        assert "http_headers" in change["steps"][0]["diff"]
        assert "[secret]" in change["steps"][0]["diff"]
        assert "SENTINEL" not in json.dumps(change)
        assert change["after"] == [
            {
                "client": "codex",
                "state": "on",
                "word": "On",
                "note": "This makes a second copy of a secret in ~/.codex/config.toml.",
            }
        ]
        applied = page.post(f"/api/changes/{change['id']}/apply", headers=POST).json()
        assert applied["state"] == "verified"
        assert "SENTINEL" not in json.dumps(applied)
        text = config.read_text()
        assert tomllib.loads(text)["mcp_servers"]["github"] == {
            "url": "https://api.githubcopilot.com/mcp/",
            "http_headers": {"Authorization": "Bearer SENTINEL_SECRET_GITHUB"},
        }
        assert "# Owner comment: keep me" in text
        github_row = next(r for r in page.get("/api/map").json()["rows"] if r["name"] == "github")
        assert github_row["cells"]["codex"]["state"] == "on"
        assert "SENTINEL" not in page.get("/api/changes").text
        undone = page.post(f"/api/changes/{change['id']}/undo", headers=POST).json()
        assert undone["state"] == "undone"
    assert config.read_bytes() == before
    records = list((data_dir(home) / "changes").glob("*/change.json"))
    assert records and all(
        "SENTINEL" not in json.dumps([s.get("command") for s in json.loads(r.read_text())["steps"]])
        for r in records
    )


def test_a_codex_entry_goes_to_claude_code_with_its_type(home):
    original = (home / ".claude.json").read_bytes()
    with page_for(home, run=FakeClaude(home)) as page:
        change = _add(page, _item(page, "codex", "neon")["id"], "claude_code", "cursor").json()
        assert change["steps"][0]["command"] == (
            'claude mcp add-json -s user neon {"type": "http", "url": "https://mcp.neon.tech/mcp"}'
        )
        assert [a["client"] for a in change["after"]] == ["claude_code", "cursor"]
        assert all("note" not in a for a in change["after"])  # no secret in it
        applied = page.post(f"/api/changes/{change['id']}/apply", headers=POST).json()
        assert applied["state"] == "verified"
        cursor = json.loads((home / ".cursor/mcp.json").read_text())["mcpServers"]
        assert cursor["neon"] == {"url": "https://mcp.neon.tech/mcp"}
        assert cursor["Neon"] == {"url": "https://mcp.neon.tech/mcp"}  # its own entry stays
        undone = page.post(f"/api/changes/{change['id']}/undo", headers=POST).json()
        assert undone["state"] == "undone"
    assert (home / ".claude.json").read_bytes() == original


def test_a_reference_is_kept_or_refused(home):
    add_claude(
        home,
        "api",
        {
            "type": "http",
            "url": "https://api.invalid/mcp",
            "headers": {"Authorization": "Bearer ${API_KEY}"},
        },
    )
    add_claude(home, "shelled", {"type": "stdio", "command": "npx", "args": ["x", "${TOKEN}"]})
    with page_for(home) as page:
        change = _add(page, _item(page, "claude_code", "api")["id"], "codex").json()
        assert "bearer_token_env_var" in change["steps"][0]["diff"]
        assert "note" not in change["after"][0]  # a reference is no secret
        refused = _add(page, _item(page, "claude_code", "shelled")["id"], "codex")
        assert (refused.status_code, refused.json()["detail"]) == (
            422,
            "Codex cannot read `${TOKEN}` from your shell; put the value in.",
        )


def test_project_entries_and_kitdens_own_entry_are_refused(home):
    add_kitden(home, "claude_code")
    per_project = "It is already per project; copy the file into the project instead."
    with page_for(home) as page:
        docs = _item(page, "claude_code", "docs", scope="project")
        answer = _add(page, docs["id"], "codex")
        assert (answer.status_code, answer.json()["detail"]) == (422, per_project)
        local = _item(page, "claude_code", "local-db", scope="local")
        assert _add(page, local["id"], "codex").json()["detail"] == per_project
        kitden = _item(page, "claude_code", "kitden")
        assert _add(page, kitden["id"], "codex").json()["detail"] == (
            "Kitden's own entry stays in each client."
        )
        # Nothing offers it: the gateway view does not list Kitden's own entry.
        groups = page.get("/api/gateway-view").json()["groups"]
        assert "kitden" not in [r["name"] for g in groups.values() for r in g]


def test_an_unknown_item_or_no_client_is_refused(home):
    with page_for(home) as page:
        github = _item(page, "claude_code", "github")["id"]
        none = _add(page, github)
        assert (none.status_code, none.json()["detail"]) == (422, "Choose at least one client")
        unknown = _add(page, "nope", "codex")
        assert unknown.status_code == 422


def test_a_name_the_client_has_is_refused(home):
    add_cursor(home, "github", {"url": "https://other.invalid/mcp"})
    before = (home / ".cursor/mcp.json").read_bytes()
    with page_for(home) as page:
        answer = _add(page, _item(page, "claude_code", "github")["id"], "cursor")
    assert (answer.status_code, answer.json()["detail"]) == (422, "Cursor already has github.")
    assert (home / ".cursor/mcp.json").read_bytes() == before


def test_a_cursor_variable_is_not_copied(home):
    add_cursor(home, "notes", {"command": "npx", "args": ["notes-mcp", "${userHome}/notes"]})
    with page_for(home) as page:
        notes = _item(page, "cursor", "notes")["id"]
        for client, words in (("claude_code", "Claude Code"), ("codex", "Codex")):
            answer = _add(page, notes, client)
            assert (answer.status_code, answer.json()["detail"]) == (
                422,
                f"The entry uses a Cursor variable (`${{userHome}}`) that {words} cannot read.",
            )


def test_a_refusal_never_shows_a_default_value(home):
    secret = "sk-live-SENTINEL_SECRET_DEFAULT_0123456789"
    add_claude(
        home, "keyed", {"type": "stdio", "command": "npx", "args": [f"${{TOKEN:-{secret}}}"]}
    )
    with page_for(home) as page:
        answer = _add(page, _item(page, "claude_code", "keyed")["id"], "codex")
    assert answer.status_code == 422
    assert "SENTINEL" not in answer.text and "`${TOKEN}`" in answer.json()["detail"]


@pytest.mark.parametrize("client", ["claude_code", "codex", "cursor"])
def test_each_clients_add_step_is_a_file_edit(home, client):
    adapter = next(a for a in default_adapters(home) if a.id == client)
    step = adapter.add_server_step("files", {"command": "npx"})
    assert step.edit is not None and step.edit.after == {"command": "npx"}
