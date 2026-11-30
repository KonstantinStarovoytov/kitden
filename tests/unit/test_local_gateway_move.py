"""Moving servers from the clients into the Kitden gateway, in one review with Undo."""

import json
import re
import shutil
import socket
import stat
import sys
import threading
import tomllib
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from kitden.changes import json_splice
from kitden.changes.actions import (
    KITDEN_GATEWAY,
    TOKEN_FIELD,
    NeedsAccess,
    access_needed,
    local_move_steps,
    needs_sign_in,
    signed_in_server,
)
from kitden.changes.backup import ChangeStore
from kitden.changes.client_cli import CommandResult
from kitden.changes.engine import ChangeRefusedError, Engine
from kitden.clients.entries import OWN_SIGN_IN
from kitden.gateways import data_dir
from kitden.local_gateway import keychain
from kitden.local_gateway.settings import (
    SETTINGS_FILE,
    load_settings,
    load_tools,
    save_tools,
    servers_on,
)
from kitden.sign_in import SignIn
from kitden.views.inventory import build_inventory, default_adapters
from kitden.views.setup_server import setup_server_state, with_entry
from kitden.views.words import INSTALL_FIRST
from kitden.web.app import create_app
from tests.conftest import make_home, write_cursor_fixture_state

# macOS words and `security` command lines; Linux has its own tests.
pytestmark = pytest.mark.usefixtures("as_mac")

KITDEN = "/opt/kitden/bin/kitden"
FILES = {"command": "npx", "args": ["files-mcp"], "env": {"FILES_TOKEN": "SENTINEL_SECRET_FILES"}}
REFERENCE = {"keychain": "files/FILES_TOKEN"}
HELD_FILES = {**FILES, "env": {"FILES_TOKEN": REFERENCE}}  # as the gateway keeps it
TO_KEYCHAIN = "The token goes to your Keychain; the settings file keeps a reference."
CODEX_FILES = """command = "npx"
args = ["files-mcp"]
env = { FILES_TOKEN = "SENTINEL_SECRET_FILES" }"""
ORIGIN = "http://127.0.0.1:47800"
POST = {"Origin": ORIGIN, "X-Tool-Request": "1"}
ECHO = Path(__file__).parents[1] / "fixtures/fake_mcp/echo_server.py"
SWITCHES = "Cursor's own switches for these tools do not carry over."


class FakeClaude:
    """Acts like `claude mcp add-json` and `claude mcp remove` on the sandbox ~/.claude.json."""

    def __init__(self, home):
        self.path = home / ".claude.json"

    def __call__(self, command, cwd):
        text = self.path.read_text()
        if command[1:3] == ["mcp", "add-json"]:
            text = json_splice.set_value(text, ("mcpServers", command[-2]), json.loads(command[-1]))
        else:  # claude mcp remove -s <scope> <name>, run in the project for local scope
            scope, name = command[-2], command[-1]
            key = ("mcpServers", name)
            if scope == "local":
                key = ("projects", cwd, *key)
            text = json_splice.delete_value(text, key)
        self.path.write_text(text)
        return CommandResult(0, "")


class FakeRemote(ThreadingHTTPServer):
    """An MCP address that answers every request with `status` and keeps what it got."""

    def __init__(self, status, location=None, token=None):
        """With `token`, it answers 200 to `Authorization: Bearer <token>` and `status` to
        anything else."""
        self.got = []
        got = self.got

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length) if length else b""
                got.append({"method": self.command, "headers": dict(self.headers), "body": body})
                given = self.headers.get("Authorization")
                answer = 200 if token and given == f"Bearer {token}" else status
                self.send_response(answer)
                if location:
                    self.send_header("Location", location)
                if answer == 401:
                    self.send_header("WWW-Authenticate", 'Bearer resource_metadata="x"')
                self.send_header("Content-Length", "0")
                self.end_headers()

            do_GET = do_POST

            def log_message(self, *args):
                pass

        super().__init__(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.serve_forever, daemon=True).start()

    @property
    def url(self):
        return f"http://127.0.0.1:{self.server_port}/mcp"


def stop(*servers):
    for server in servers:
        server.shutdown()
        server.server_close()


def new_home(folder):
    home = make_home(folder, "claude_code/2.1.283", "codex/0.159.2", "cursor/3.21.16")
    write_cursor_fixture_state(home)
    return home


@pytest.fixture
def home(tmp_path, fake_keychain):
    """A sandbox home; Keychain calls go to the stand-in."""
    return new_home(tmp_path)


def add_claude(home, name, entry, project=None):
    path = home / ".claude.json"
    data = json.loads(path.read_text())
    where = data if project is None else data["projects"][str(project)]
    where.setdefault("mcpServers", {})[name] = entry
    path.write_text(json.dumps(data, indent=2))


def add_codex(home, name, lines):
    path = home / ".codex/config.toml"
    path.write_text(path.read_text() + f"\n[mcp_servers.{name}]\n{lines}\n")


def add_cursor(home, name, entry):
    path = home / ".cursor/mcp.json"
    data = json.loads(path.read_text())
    data["mcpServers"][name] = entry
    path.write_text(json.dumps(data, indent=2))


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2))


def move(home, *wanted, command=KITDEN, headers=None):
    """local_move_steps for the (client, name) or (client, name, scope) entries, as the page
    calls it."""
    inventory = build_inventory(home)
    items = [
        i
        for i in inventory.items
        if str(i.kind) == "mcp_server"
        and ((i.client, i.name) in wanted or (i.client, i.name, str(i.scope)) in wanted)
    ]
    assert items, wanted
    adapters = {a.id: a for a in default_adapters(home)}
    added = with_entry(inventory)
    known = [p.path for p in inventory.projects]
    return local_move_steps(
        adapters, items, home, known, command, added_clients=added, headers=headers
    )


def apply(home, steps):
    engine = Engine(ChangeStore(data_dir(home)), run=FakeClaude(home))
    change = engine.preview("gateway.move", steps)
    engine.apply(change.id)
    assert str(change.state) == "verified", change.error
    return engine, change


@contextmanager
def page_for(home, command=KITDEN):
    """The local page on `home`, as `kitden open` serves it."""
    app = create_app(
        lambda: build_inventory(home),
        token="tok",
        port=47800,
        home=home,
        run=FakeClaude(home),
        setup_command=lambda: command,
    )
    with TestClient(app, base_url=ORIGIN, follow_redirects=False) as page:
        page.get("/?token=tok")
        yield page


def preview(page, home, *wanted):
    """Ask the page to review moving the (client, name) entries into the Kitden gateway."""
    ids = [
        i.id
        for i in build_inventory(home).items
        if str(i.kind) == "mcp_server" and (i.client, i.name) in wanted
    ]
    body = {
        "action": "gateway.move",
        "targets": [{"item": i} for i in ids],
        "params": {"gateway": "kitden"},
    }
    return page.post("/api/changes/preview", json=body, headers=POST)


def gateway_file(home):
    return data_dir(home) / SETTINGS_FILE


def claude(home):
    return json.loads((home / ".claude.json").read_text())


def codex(home):
    return tomllib.loads((home / ".codex/config.toml").read_text())


def cursor(home):
    return json.loads((home / ".cursor/mcp.json").read_text())


def tool(name):
    return {"name": name, "description": f"The {name} tool", "inputSchema": {"type": "object"}}


def test_moving_adds_the_server_removes_the_entries_and_adds_kitden_where_missing(
    home, monkeypatch
):
    monkeypatch.setenv("PATH", "/opt/tools/bin:/usr/bin:/bin")
    add_claude(home, "files", {"type": "stdio", **FILES})
    add_codex(home, "files", CODEX_FILES)
    add_cursor(home, "files", FILES)
    add_cursor(home, "kitden", {"command": KITDEN, "args": ["mcp"]})

    steps = move(home, ("claude_code", "files"), ("codex", "files"), ("cursor", "files"))
    assert KITDEN_GATEWAY == "kitden"
    assert [(s.client, s.name) for s in steps] == [
        ("kitden", "files"),
        ("kitden", "PATH"),
        ("claude_code", "files"),
        ("codex", "files"),
        ("cursor", "files"),
        ("claude_code", "kitden"),
        ("codex", "kitden"),
    ]
    assert steps[0].edit.key == ("servers", "files")
    apply(home, steps)

    # The gateway holds the server as the clients had it, without client-only keys.
    path = gateway_file(home)
    assert json.loads(path.read_text()) == {
        "version": 1,
        "servers": {"files": HELD_FILES},
        "path": "/opt/tools/bin:/usr/bin:/bin",
    }
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert "SENTINEL_SECRET_FILES" not in steps[0].edit.masked_diff
    assert "SENTINEL_SECRET_FILES" not in (data_dir(home) / "changes.log").read_text()

    # Each client lost its own entry; the clients without `kitden` got it.
    assert "files" not in claude(home)["mcpServers"]
    assert claude(home)["mcpServers"]["kitden"] == {
        "type": "stdio",
        "command": KITDEN,
        "args": ["mcp"],
    }
    assert "files" not in codex(home)["mcp_servers"]
    assert codex(home)["mcp_servers"]["kitden"] == {
        "command": KITDEN,
        "args": ["mcp"],
        "startup_timeout_sec": 30,
        "tool_timeout_sec": 300,
    }
    assert "files" not in cursor(home)["mcpServers"]
    assert cursor(home)["mcpServers"]["kitden"] == {"command": KITDEN, "args": ["mcp"]}


def test_a_client_with_only_the_kitden_plugin_gets_its_own_entry_on_a_move(home):
    """The plugin's server only reads (`kitden mcp --read-only`): it offers no moved server."""
    cache = home / ".claude/plugins/cache/kitden/kitden/0.1.0"
    shutil.copytree(Path(__file__).parents[2] / "plugins/kitden", cache)
    write_json(
        home / ".claude/plugins/installed_plugins.json",
        {"version": 2, "plugins": {"kitden@kitden": [{"installPath": str(cache)}]}},
    )
    add_claude(home, "files", {"type": "stdio", **FILES})
    with page_for(home) as page:
        steps = preview(page, home, ("claude_code", "files")).json()["steps"]
    assert ("claude_code", "kitden") in [(s["client"], s["name"]) for s in steps]


def test_apply_then_undo_puts_every_file_back(home):
    add_claude(home, "files", {"type": "stdio", **FILES})
    add_codex(home, "files", CODEX_FILES)
    files = [home / ".claude.json", home / ".codex/config.toml", home / ".cursor/mcp.json"]
    before = {path: path.read_bytes() for path in files}

    engine, change = apply(home, move(home, ("claude_code", "files"), ("codex", "files")))
    assert gateway_file(home).exists()
    assert {path: path.read_bytes() for path in files} != before

    engine.undo(change.id)
    assert str(change.state) == "undone", change.error
    assert {path: path.read_bytes() for path in files} == before
    assert not gateway_file(home).exists()


def test_a_move_into_an_old_gateway_file_adds_the_version_and_undo_puts_it_back(home):
    """A gateway file from before the version: the move adds it; Undo restores every byte."""
    write_json(gateway_file(home), {"servers": {"linear": {"url": "https://mcp.linear.app/mcp"}}})
    add_claude(home, "files", {"type": "stdio", **FILES})
    files = [gateway_file(home), home / ".claude.json"]
    before = {path: path.read_bytes() for path in files}

    engine, change = apply(home, move(home, ("claude_code", "files")))
    saved = json.loads(gateway_file(home).read_text())
    assert saved["version"] == 1
    assert set(saved["servers"]) == {"linear", "files"}

    engine.undo(change.id)
    assert str(change.state) == "undone", change.error
    assert {path: path.read_bytes() for path in files} == before


def refused(home, wanted, words):
    before = {p: p.read_bytes() for p in home.rglob("*") if p.is_file()}
    with pytest.raises(ValueError, match=f"^{re.escape(words)}$"):
        move(home, wanted)
    assert {p: p.read_bytes() for p in home.rglob("*") if p.is_file()} == before


def test_project_file_entries_and_shell_values_are_refused_with_reasons(home):
    for client, name in (("claude_code", "docs"), ("cursor", "site-db"), ("codex", "api-docs")):
        refused(
            home,
            (client, name),
            f"{name} is in the project's own files, so it cannot move into the Kitden gateway.",
        )

    shell = "{} needs values its client fills in when it starts; it stays direct for now."
    api = {"type": "http", "url": "https://api.invalid/mcp"}
    add_claude(home, "api", {**api, "headers": {"Authorization": "Bearer ${API_KEY}"}})
    add_claude(home, "helped", {**api, "headersHelper": "/opt/bin/headers.sh"})
    add_codex(home, "tokened", 'url = "https://t.invalid/mcp"\nbearer_token_env_var = "TOKEN"')
    add_codex(home, "headed", 'url = "https://e.invalid/mcp"\nenv_http_headers = { X = "X_KEY" }')
    add_codex(home, "helper", 'url = "https://p.invalid/mcp"\nhttp_headers_helper = "/opt/h.sh"')
    add_codex(home, "passes", 'command = "npx"\nenv_vars = ["HOME_TOKEN"]')
    add_cursor(home, "dotenv", {"command": "npx", "envFile": "/opt/app/.env"})
    add_cursor(home, "envref", {"command": "npx", "env": {"KEY": "${env:KEY}"}})
    for client, name in (
        ("claude_code", "api"),
        ("claude_code", "helped"),
        ("codex", "tokened"),
        ("codex", "headed"),
        ("codex", "helper"),
        ("codex", "passes"),
        ("cursor", "dotenv"),
        ("cursor", "envref"),
    ):
        refused(home, (client, name), shell.format(name))

    add_codex(home, "folder", 'command = "npx"\ncwd = "app"')
    own = "folder must start in its own folder, app; it stays direct for now."
    refused(home, ("codex", "folder"), own)
    add_codex(home, "gone", 'command = "npx"\ncwd = "/opt/gone"')
    gone = "gone must start in its own folder, gone, which is not on this computer; "
    refused(home, ("codex", "gone"), gone + "it stays direct for now.")

    add_claude(home, "stream", {"type": "sse", "url": "https://s.invalid/sse"})
    refused(
        home,
        ("claude_code", "stream"),
        "stream uses a connection the Kitden gateway does not support yet; "
        "it stays direct for now.",
    )

    add_cursor(home, "broken", {"command": "npx", "env": ["KEY=1"]})
    refused(home, ("cursor", "broken"), "broken could not be read from its file.")
    add_cursor(home, "kitden", {"command": KITDEN, "args": ["mcp"]})
    refused(home, ("cursor", "kitden"), "Kitden's own entry stays in each client.")

    # A trusted project changes Codex's neon in its own .codex/config.toml.
    words = "neon is in the project's own files, so it cannot move into the Kitden gateway."
    refused(home, ("codex", "neon", "user"), words)

    # A project placeholder in the arguments is filled in by the gateway, so it may move.
    add_cursor(home, "per-project", {"command": "npx", "args": ["p-mcp", "${workspaceFolder}"]})
    steps = move(home, ("cursor", "per-project"))
    assert steps[0].edit.after == {"command": "npx", "args": ["p-mcp", "${workspaceFolder}"]}


def test_a_server_with_a_start_folder_on_this_computer_moves_with_it(home):
    # Cursor has no start folder setting, so the gateway is where such a server can run.
    folder = home / "work/agents"
    folder.mkdir(parents=True)
    entry = {"command": "uv", "args": ["run", "python", "run_mcp.py"], "cwd": str(folder)}
    add_cursor(home, "agents", entry)
    steps = move(home, ("cursor", "agents"))
    assert steps[0].edit.after == entry


def test_an_entry_with_its_own_sign_in_client_stays_direct(home):
    signs = {"type": "http", "url": "https://s.invalid/mcp", "oauth": {"clientId": "x"}}
    add_claude(home, "signs", signs)
    table = 'url = "https://t.invalid/mcp"\n[mcp_servers.table.oauth]\nclient_id = "x"'
    add_codex(home, "table", table)
    add_cursor(home, "static", {"url": "https://c.invalid/mcp", "auth": {"CLIENT_ID": "x"}})
    for client, name in (("claude_code", "signs"), ("codex", "table"), ("cursor", "static")):
        refused(home, (client, name), OWN_SIGN_IN.format(name))


def test_two_different_entries_with_one_name_are_refused(home):
    add_claude(home, "files", {"type": "stdio", **FILES})
    add_codex(home, "files", CODEX_FILES.replace('["files-mcp"]', '["files-mcp", "--fast"]'))
    before = {p: p.read_bytes() for p in home.rglob("*") if p.is_file()}

    words = "files is set up differently in Claude Code and Codex; keep one first."
    with pytest.raises(ValueError, match=f"^{re.escape(words)}$"):
        move(home, ("claude_code", "files"), ("codex", "files"))
    # Nothing is half-moved: no step was made, no file changed.
    assert {p: p.read_bytes() for p in home.rglob("*") if p.is_file()} == before
    assert not gateway_file(home).exists()

    # Two entries in one client: the user's and one project's own.
    add_claude(home, "local-db", FILES)
    refused(
        home,
        ("claude_code", "local-db"),
        "local-db is set up differently in two places in Claude Code; keep one first.",
    )


def test_a_different_server_under_a_name_the_gateway_holds_is_refused(home):
    write_json(gateway_file(home), {"servers": {"files": FILES}, "rules": {}})
    words = "files is set up differently in the Kitden gateway and Cursor; keep one first."
    # Another program under the same name.
    add_cursor(home, "files", {"command": "npx", "args": ["other-files"]})
    refused(home, ("cursor", "files"), words)
    # The same program without the token the gateway has: moving it in would drop the token.
    add_cursor(home, "files", {"command": "npx", "args": ["files-mcp"]})
    refused(home, ("cursor", "files"), words)
    # A remote server under that name.
    add_cursor(home, "files", {"url": "https://files.invalid/mcp"})
    refused(home, ("cursor", "files"), words)


def waits(home, wanted, **options):
    """The move waits for access: NeedsAccess, and nothing written."""
    before = {p: p.read_bytes() for p in home.rglob("*") if p.is_file()}
    with pytest.raises(NeedsAccess) as error:
        move(home, wanted, **options)
    assert {p: p.read_bytes() for p in home.rglob("*") if p.is_file()} == before
    return error.value


def test_access_needed_tells_sign_in_token_and_open(home):
    signs, plain, open_ = FakeRemote(401), FakeRemote(403), FakeRemote(200)
    try:
        assert access_needed(signs.url, {}) == "sign-in"
        assert access_needed(plain.url, {}) == "token"  # 403 and no sign-in metadata
        assert access_needed(open_.url, {}) == "open"
        # The metadata ask carries no header of the move.
        access_needed(plain.url, {"Authorization": "Bearer SENTINEL_SECRET_META"})
        gets = [g for g in plain.got if g["method"] == "GET"]
        assert gets and all("Authorization" not in g["headers"] for g in gets)
    finally:
        stop(signs, plain, open_)


def test_a_server_that_needs_access_waits_after_a_401(home):
    oauth, forbidden, plain = FakeRemote(401), FakeRemote(403), FakeRemote(200)
    try:
        add_claude(home, "linear", {"type": "http", "url": oauth.url})
        waiting = waits(home, ("claude_code", "linear"))
        assert waiting.answer() == {
            "server": "linear",
            "kind": "sign-in",
            "fields": [TOKEN_FIELD],
            "reason": "linear needs sign-in.",
            "refused": False,
        }
        assert json.loads(oauth.got[0]["body"])["method"] == "initialize"
        add_claude(home, "closed", {"type": "http", "url": forbidden.url})
        waiting = waits(home, ("claude_code", "closed"))
        assert (waiting.kind, str(waiting)) == ("token", "closed needs a token.")

        # An explicit type wins over the address: this one is streamable HTTP.
        add_claude(home, "streamed", {"type": "http", "url": plain.url[:-4] + "/sse"})
        assert move(home, ("claude_code", "streamed"))[0].edit.after["url"].endswith("/sse")

        secret = {"Authorization": "Bearer SENTINEL_SECRET_PLAIN"}
        add_codex(home, "plain", f'url = "{plain.url}"\nhttp_headers = {json_inline(secret)}')
        steps = move(home, ("codex", "plain"))
        held = {"Authorization": {"keychain": "plain/Authorization"}}
        assert steps[0].edit.after == {"url": plain.url, "headers": held}
        assert plain.got[-1]["headers"]["Authorization"] == "Bearer SENTINEL_SECRET_PLAIN"
    finally:
        stop(oauth, forbidden, plain)


def json_inline(table):
    return "{ " + ", ".join(f'{k} = "{v}"' for k, v in table.items()) + " }"


def closed_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def test_the_sign_in_check_sends_the_headers_to_the_servers_own_address_only(home, monkeypatch):
    elsewhere, proxy = FakeRemote(200), FakeRemote(200)
    # Python follows a 302 of a POST with the same headers, unless told not to.
    moved = FakeRemote(302, location=elsewhere.url)
    for name in ("no_proxy", "NO_PROXY"):
        monkeypatch.delenv(name, raising=False)
    for name in ("http_proxy", "HTTP_PROXY", "https_proxy", "HTTPS_PROXY", "all_proxy"):
        monkeypatch.setenv(name, f"http://127.0.0.1:{proxy.server_port}")
    secret = {"Authorization": "Bearer SENTINEL_SECRET_PROBE"}
    try:
        # A redirect: the gateway would not follow it either, so it counts as no answer.
        with pytest.raises(OSError):
            needs_sign_in(moved.url, secret)
        assert len(moved.got) == 1
        assert moved.got[0]["headers"]["Authorization"] == "Bearer SENTINEL_SECRET_PROBE"
        assert moved.got[0]["headers"]["User-Agent"] == "kitden"
        assert elsewhere.got == [] and proxy.got == []  # no redirect followed, no proxy used
        add_claude(home, "moved", {"type": "http", "url": moved.url})
        refused(home, ("claude_code", "moved"), "Kitden could not reach moved.")
    finally:
        stop(elsewhere, proxy, moved)

    with pytest.raises(OSError):
        needs_sign_in("file:///etc/hosts", {})

    far = f"http://127.0.0.1:{closed_port()}/mcp"
    add_claude(home, "far", {"type": "http", "url": far, "headers": secret})
    with pytest.raises(ValueError) as error:
        move(home, ("claude_code", "far"))
    assert str(error.value) == "Kitden could not reach far."
    assert error.value.__cause__ is None


def test_a_refused_token_on_a_move_says_so(home):
    remote = FakeRemote(401, token="SENTINEL_SECRET_RIGHT")
    try:
        add_claude(home, "neon", {"type": "http", "url": remote.url})
        given = {"Authorization": "Bearer SENTINEL_SECRET_WRONG"}
        waiting = waits(home, ("claude_code", "neon"), headers=given)
        assert waiting.refused and str(waiting) == "neon did not accept this token."
        assert "SENTINEL" not in json.dumps(waiting.answer())
    finally:
        stop(remote)


def test_a_move_takes_only_an_authorization_header(home):
    remote = FakeRemote(200)
    try:
        add_claude(home, "neon", {"type": "http", "url": remote.url})
        with pytest.raises(
            ValueError, match=r"^Only the server's declared access fields can be set\.$"
        ):
            move(home, ("claude_code", "neon"), headers={"X-Key": "SENTINEL_SECRET_X"})
    finally:
        stop(remote)


def test_a_working_token_goes_to_the_keychain_not_the_settings(home, fake_keychain):
    remote = FakeRemote(401, token="SENTINEL_SECRET_RIGHT")
    try:
        add_claude(home, "neon", {"type": "http", "url": remote.url})
        given = {"Authorization": "Bearer SENTINEL_SECRET_RIGHT"}
        steps = move(home, ("claude_code", "neon"), headers=given)
        held = {"Authorization": {"keychain": "neon/Authorization"}}
        assert steps[0].edit.after == {"url": remote.url, "headers": held}
        assert [i.value for i in steps[0].keychain] == ["Bearer SENTINEL_SECRET_RIGHT"]
        engine, change = apply(home, steps)
        assert keychain_items(fake_keychain) == {
            "kitden neon/Authorization": "Bearer SENTINEL_SECRET_RIGHT"
        }
        engine.undo(change.id)
        assert keychain_items(fake_keychain) == {}
    finally:
        stop(remote)


def batch_move(page, home, name, params=None):
    [item] = [
        i.id for i in build_inventory(home).items if str(i.kind) == "mcp_server" and i.name == name
    ]
    request = {
        "id": "r1",
        "kind": "gateway.move",
        "title": "Move it",
        "targets": [{"item": item}],
        "params": {"gateway": "kitden", **(params or {})},
    }
    return page.post("/api/batch/preview", json={"requests": [request]}, headers=POST)


def test_batch_preview_answers_needs_for_the_row(home):
    remote = FakeRemote(401)
    try:
        add_claude(home, "keyed", {"type": "http", "url": remote.url})
        with page_for(home) as page:
            answer = batch_move(page, home, "keyed")
        assert answer.status_code == 422
        body = answer.json()
        assert body["row"] == "r1" and body["needs"]["kind"] == "sign-in"
        assert body["detail"] == body["needs"]["reason"] == "keyed needs sign-in."
        assert body["needs"]["sign_in"]
    finally:
        stop(remote)


def test_needs_answer_holds_no_secret(home):
    remote = FakeRemote(401, token="SENTINEL_SECRET_RIGHT")
    try:
        add_claude(home, "keyed", {"type": "http", "url": remote.url})
        given = {"headers": {"Authorization": "Bearer SENTINEL_SECRET_WRONG"}}
        with page_for(home) as page:
            answer = batch_move(page, home, "keyed", given)
            assert answer.status_code == 422
            assert answer.json()["needs"]["refused"] is True
            assert "SENTINEL" not in answer.text
            checked = page.post(
                "/api/batch/check",
                json={
                    "requests": [
                        {
                            "id": "r1",
                            "kind": "gateway.move",
                            "title": "Move it",
                            "targets": [
                                {"item": i.id}
                                for i in build_inventory(home).items
                                if str(i.kind) == "mcp_server"
                                and (i.client, i.name) == ("claude_code", "keyed")
                            ],
                            "params": {"gateway": "kitden", **given},
                        }
                    ]
                },
                headers=POST,
            ).json()
            assert checked["ok"] is False and checked["needs"]["refused"] is True
            assert "SENTINEL" not in json.dumps(checked)
            ok = batch_move(
                page, home, "keyed", {"headers": {"Authorization": "Bearer SENTINEL_SECRET_RIGHT"}}
            )
            assert ok.status_code == 200, ok.text
            assert "SENTINEL" not in ok.text
    finally:
        stop(remote)


def test_codex_and_claude_rules_carry_over(home):
    website = str(home / "work/website")
    config = home / ".codex/config.toml"
    old = 'args = ["run", "aseprite-mcp"]\nenabled = false\n'
    new = old + 'enabled_tools = ["draw", "export"]\ndisabled_tools = ["export"]\n'
    config.write_text(config.read_text().replace(old, new))
    save_tools(home, "aseprite", [tool("draw"), tool("export"), tool("delete_all"), tool("layers")])
    user = json.loads((home / ".claude/settings.json").read_text())
    user["permissions"] = {"deny": ["mcp__aseprite__layers", "Bash(rm:*)", "mcp__other__x"]}
    write_json(home / ".claude/settings.json", user)
    write_json(
        home / "work/website/.claude/settings.json", {"permissions": {"deny": ["mcp__aseprite"]}}
    )
    write_json(
        home / "work/website/.claude/settings.local.json",
        {"permissions": {"deny": ["mcp__aseprite__draw"]}},
    )
    # Turned off for one project in Claude Code's /mcp.
    deleted = str(home / "work/deleted-project")
    state = claude(home)
    state["projects"][deleted]["disabledMcpServers"] = ["aseprite", "other"]
    write_json(home / ".claude.json", state)

    apply(home, move(home, ("codex", "aseprite")))
    saved = json.loads(gateway_file(home).read_text())
    assert saved["servers"] == {"aseprite": {"command": "uv", "args": ["run", "aseprite-mcp"]}}
    assert saved["rules"] == {
        "global": {
            "aseprite": {
                "server": "off",  # Codex had it turned off
                # Codex kept only some tools on: strict mode, and those tools on.
                "tools": {"draw": "on", "delete_all": "off", "layers": "off", "export": "off"},
                "mode": "strict",
            }
        },
        "projects": {
            website: {"aseprite": {"server": "off", "tools": {"draw": "off"}}},
            deleted: {"aseprite": {"server": "off"}},
        },
    }


def test_a_local_scope_server_is_on_only_in_its_project(home, tmp_path):
    website = str(home / "work/website")
    apply(home, move(home, ("claude_code", "local-db")))
    settings = load_settings(home)
    # The password argument went to the Keychain.
    args = ["mcp-db", "--password", {"keychain": "local-db/args.2"}]
    assert settings["servers"] == {"local-db": {"command": "uvx", "args": args}}
    assert settings["rules"] == {
        "global": {"local-db": {"server": "off"}},
        "projects": {website: {"local-db": {"server": "on"}}},
    }
    assert servers_on(settings, [website]) == ["local-db"]
    assert servers_on(settings, []) == []
    assert "local-db" not in claude(home)["projects"][website]["mcpServers"]

    # The same server at user level too: it is on everywhere, so no rule is needed.
    other = new_home(tmp_path / "other")
    local = claude(other)["projects"][str(other / "work/website")]["mcpServers"]["local-db"]
    add_claude(other, "local-db", local)
    both = (("claude_code", "local-db", "user"), ("claude_code", "local-db", "local"))
    apply(other, move(other, *both))
    assert load_settings(other)["rules"] == {"global": {}, "projects": {}}
    assert claude(other)["mcpServers"].keys() == {"github", "kitden"}


def test_an_existing_codex_kitden_entry_gets_the_timeouts_it_lacks(home):
    add_codex(home, "kitden", f'command = "{KITDEN}"\nargs = ["mcp"]\nstartup_timeout_sec = 45')
    files = [home / ".claude.json", home / ".codex/config.toml", home / ".cursor/mcp.json"]
    before = {path: path.read_bytes() for path in files}
    steps = move(home, ("cursor", "n8n-mcp"))
    # Claude Code has no entry to move, so it gets no `kitden` entry here.
    assert [(s.client, s.name) for s in steps if s.client != "kitden"] == [
        ("cursor", "n8n-mcp"),
        ("cursor", "kitden"),
        ("codex", "kitden"),
    ]
    engine, change = apply(home, steps)
    assert codex(home)["mcp_servers"]["kitden"] == {
        "command": KITDEN,
        "args": ["mcp"],
        "startup_timeout_sec": 45,
        "tool_timeout_sec": 300,
    }
    assert "# Owner comment: keep me" in (home / ".codex/config.toml").read_text()

    engine.undo(change.id)
    assert str(change.state) == "undone", change.error
    assert {path: path.read_bytes() for path in files} == before
    assert not gateway_file(home).exists()


def test_a_server_the_gateway_holds_is_updated_from_a_changed_direct_entry(home):
    old = {**FILES, "env": {"FILES_TOKEN": "SENTINEL_SECRET_OLD"}}
    rules = {"global": {"files": {"tools": {"search": "off"}}}, "projects": {}}
    write_json(gateway_file(home), {"servers": {"files": old}, "rules": rules, "path": "/bin"})
    # A new token in Cursor; Codex also turns a tool off, which does not carry over.
    add_cursor(home, "files", FILES)
    add_cursor(home, "kitden", {"command": KITDEN, "args": ["mcp"]})
    add_codex(home, "files", CODEX_FILES + '\ndisabled_tools = ["write"]')
    files = [gateway_file(home), home / ".codex/config.toml", home / ".cursor/mcp.json"]
    before = {path: path.read_bytes() for path in files}

    with page_for(home) as page:
        answer = preview(page, home, ("codex", "files"), ("cursor", "files"))
        assert answer.status_code == 200, answer.json()
        change = answer.json()
        # One settings step replaces the held entry; the rules stay as they are.
        assert [(s["client"], s["name"]) for s in change["steps"]] == [
            ("kitden", "files"),
            ("codex", "files"),
            ("cursor", "files"),
            ("codex", "kitden"),
        ]
        assert "servers > files" in change["steps"][0]["diff"]
        assert "SENTINEL" not in answer.text
        assert change["after"][0]["note"] == (
            "Codex and Cursor will offer its tools through Kitden. "
            f"files in the Kitden gateway gets the new token. {TO_KEYCHAIN} "
            "Applies to new sessions. "
            "Codex's own switches for files do not carry over; the gateway keeps its rules."
        )

        applied = page.post(f"/api/changes/{change['id']}/apply", headers=POST).json()
        assert applied["state"] == "verified", applied
        saved = load_settings(home)
        assert saved["servers"] == {"files": HELD_FILES}
        assert (saved["rules"], saved["path"]) == (rules, "/bin")
        assert "files" not in cursor(home)["mcpServers"]
        assert "files" not in codex(home)["mcp_servers"]

        undone = page.post(f"/api/changes/{change['id']}/undo", headers=POST).json()
        assert undone["state"] == "undone", undone
    assert {path: path.read_bytes() for path in files} == before


def test_a_server_the_gateway_holds_as_it_is_only_leaves_the_clients(home):
    write_json(gateway_file(home), {"servers": {"files": FILES}, "rules": {}})
    add_cursor(home, "files", FILES)
    add_cursor(home, "kitden", {"command": KITDEN, "args": ["mcp"]})
    files = [gateway_file(home), home / ".cursor/mcp.json"]
    before = {path: path.read_bytes() for path in files}

    with page_for(home) as page:
        answer = preview(page, home, ("cursor", "files"))
        assert answer.status_code == 200, answer.json()
        change = answer.json()
        assert [(s["client"], s["name"]) for s in change["steps"]] == [("cursor", "files")]
        assert [(a["client"], a["word"]) for a in change["after"]] == [("cursor", "Via gateway")]
        assert change["after"][0]["note"] == (
            "Cursor will offer its tools through Kitden. files is in the Kitden gateway "
            "already. Applies to new sessions. " + SWITCHES
        )

        applied = page.post(f"/api/changes/{change['id']}/apply", headers=POST).json()
        assert applied["state"] == "verified", applied
        assert gateway_file(home).read_bytes() == before[gateway_file(home)]
        assert "files" not in cursor(home)["mcpServers"]

        undone = page.post(f"/api/changes/{change['id']}/undo", headers=POST).json()
        assert undone["state"] == "undone", undone
    assert {path: path.read_bytes() for path in files} == before


def test_a_held_server_keeps_the_gateways_rules_and_says_the_clients_switches_go(home):
    write_json(gateway_file(home), {"servers": {"files": FILES}, "rules": {}})
    add_claude(home, "files", {"type": "stdio", **FILES})
    add_codex(home, "files", CODEX_FILES + '\ndisabled_tools = ["write"]')
    user = json.loads((home / ".claude/settings.json").read_text())
    user["permissions"] = {"deny": ["mcp__files__write"]}
    write_json(home / ".claude/settings.json", user)
    # Cursor offers the gateway's tools but has no entry of its own to lose: no note for it.
    add_cursor(home, "kitden", {"command": KITDEN, "args": ["mcp"]})

    with page_for(home) as page:
        answer = preview(page, home, ("claude_code", "files"), ("codex", "files"))
        assert answer.status_code == 200, answer.json()
        change = answer.json()
        assert [(a["client"], a["word"], a.get("note")) for a in change["after"]] == [
            (
                "claude_code",
                "Via gateway",
                "Claude Code, Codex and Cursor will offer its tools through Kitden. files is in "
                "the Kitden gateway already. Applies to new sessions. Claude Code's own switches "
                "for files do not carry over; the gateway keeps its rules.",
            ),
            (
                "codex",
                "Via gateway",
                "Codex's own switches for files do not carry over; the gateway keeps its rules.",
            ),
            ("cursor", "Via gateway", None),
        ]
        applied = page.post(f"/api/changes/{change['id']}/apply", headers=POST).json()
        assert applied["state"] == "verified", applied
    assert load_settings(home)["rules"] == {"global": {}, "projects": {}}


def test_a_held_server_review_says_where_the_gateway_has_it_on(home):
    website = str(home / "work/website")
    rules = {
        "global": {"files": {"server": "off"}},
        "projects": {website: {"files": {"server": "on"}}},
    }
    write_json(gateway_file(home), {"servers": {"files": FILES}, "rules": rules})
    add_cursor(home, "files", FILES)
    add_cursor(home, "kitden", {"command": KITDEN, "args": ["mcp"]})

    def review():
        with page_for(home) as page:
            answer = preview(page, home, ("cursor", "files"))
        assert answer.status_code == 200, answer.json()
        return [(a["client"], a["state"], a["word"], a["note"]) for a in answer.json()["after"]]

    assert review() == [
        (
            "cursor",
            "gw",
            "Via gateway",
            "Cursor will offer its tools through Kitden. files is in the Kitden gateway already. "
            "files is on only in website. Applies to new sessions. " + SWITCHES,
        )
    ]
    # Off for all projects with no project of its own: no client offers it.
    rules["projects"] = {}
    write_json(gateway_file(home), {"servers": {"files": FILES}, "rules": rules})
    assert review() == [
        (
            "cursor",
            "off",
            "Off",
            "files is in the Kitden gateway already. files stays off in every client. "
            "Applies to new sessions. " + SWITCHES,
        )
    ]


def test_a_held_entry_keeps_the_longer_start_time(home):
    old = {**FILES, "env": {"FILES_TOKEN": "SENTINEL_SECRET_OLD"}, "startup_timeout_sec": 60}
    write_json(gateway_file(home), {"servers": {"files": old}, "rules": {}})
    add_codex(home, "files", CODEX_FILES + "\nstartup_timeout_sec = 45")
    assert move(home, ("codex", "files"))[0].edit.after == {
        **HELD_FILES,
        "startup_timeout_sec": 60,
    }
    add_claude(home, "files", {"type": "stdio", **FILES})
    assert move(home, ("claude_code", "files"))[0].edit.after == {
        **HELD_FILES,
        "startup_timeout_sec": 60,
    }
    old["startup_timeout_sec"] = 30
    write_json(gateway_file(home), {"servers": {"files": old}, "rules": {}})
    assert move(home, ("codex", "files"))[0].edit.after == {
        **HELD_FILES,
        "startup_timeout_sec": 45,
    }


def test_a_missing_kitden_command_is_refused(home):
    words = "The setup server needs the absolute path of the kitden command"
    refused_without = pytest.raises(ValueError, match=f"^{re.escape(words)}$")
    with refused_without:
        move(home, ("cursor", "n8n-mcp"), command=None)
    # Where every client has `kitden` already, the command is not needed.
    add_cursor(home, "kitden", {"command": KITDEN, "args": ["mcp"]})
    assert move(home, ("cursor", "n8n-mcp"), command=None)


def test_the_review_names_every_client_that_offers_the_tools(home):
    add_claude(home, "kitden", {"type": "stdio", "command": KITDEN, "args": ["mcp"]})
    original = {n: (home / n).read_bytes() for n in (".claude.json", ".cursor/mcp.json")}
    with page_for(home) as page:
        answer = preview(page, home, ("cursor", "n8n-mcp"))
        assert answer.status_code == 200, answer.json()
        change = answer.json()
        assert "SENTINEL" not in json.dumps(change)
        assert [(a["client"], a["word"]) for a in change["after"]] == [
            ("claude_code", "Via gateway"),
            ("cursor", "Via gateway"),
        ]
        assert [a.get("note") for a in change["after"]] == [
            f"Claude Code and Cursor will offer its tools through Kitden. {TO_KEYCHAIN} "
            "Applies to new sessions.",
            SWITCHES,
        ]

        applied = page.post(f"/api/changes/{change['id']}/apply", headers=POST).json()
        assert applied["state"] == "verified"
        assert load_settings(home)["servers"]["n8n-mcp"]["env"] == {
            "N8N_API_KEY": {"keychain": "n8n-mcp/N8N_API_KEY"}
        }
        undone = page.post(f"/api/changes/{change['id']}/undo", headers=POST).json()
        assert undone["state"] == "undone"
    assert {n: (home / n).read_bytes() for n in original} == original
    assert not gateway_file(home).exists()


def test_the_review_says_where_a_server_stays_on_or_off(home):
    with page_for(home) as page:
        wanted = (("claude_code", "local-db"), ("codex", "aseprite"))
        change = preview(page, home, *wanted).json()
    assert [(a["client"], a["word"]) for a in change["after"]] == [
        ("claude_code", "Via gateway"),
        ("codex", "Via gateway"),
    ]
    assert change["after"][0]["note"] == (
        "Claude Code and Codex will offer the tools of local-db through Kitden. "
        "local-db is on only in its project. aseprite stays off, as it was. "
        "The token goes to your Keychain; the settings file keeps a reference. "
        "Applies to new sessions."
    )


def test_the_review_says_when_a_carried_rule_turns_off_what_a_client_had_on(
    tmp_path, fake_keychain
):
    def review(home, *wanted):
        with page_for(home) as page:
            answer = preview(page, home, *wanted)
        assert answer.status_code == 200, answer.json()
        return answer.json()["after"]

    # Codex had files off, Claude Code had it on: it will be off in Claude Code too.
    home = new_home(tmp_path / "server")
    add_claude(home, "files", {"type": "stdio", **FILES})
    add_codex(home, "files", CODEX_FILES + "\nenabled = false")
    after = review(home, ("claude_code", "files"), ("codex", "files"))
    assert [(a["client"], a["state"], a["word"]) for a in after] == [
        ("claude_code", "off", "Off"),
        ("codex", "off", "Off"),
    ]
    assert after[0]["note"] == (
        f"files will be off in every client, as Codex had it. {TO_KEYCHAIN} "
        "Applies to new sessions."
    )

    # A tool Codex turned off will be off in Claude Code too.
    home = new_home(tmp_path / "tool")
    add_claude(home, "files", {"type": "stdio", **FILES})
    add_codex(home, "files", CODEX_FILES + '\ndisabled_tools = ["search"]')
    after = review(home, ("claude_code", "files"), ("codex", "files"))
    assert after[0]["note"] == (
        "Claude Code and Codex will offer its tools through Kitden. "
        "search of files will be off in every client, as Codex had it. "
        f"{TO_KEYCHAIN} Applies to new sessions."
    )

    # Claude Code turned files off in one project: there it will be off in Cursor too.
    home = new_home(tmp_path / "project")
    website = str(home / "work/website")
    add_claude(home, "files", {"type": "stdio", **FILES})
    add_cursor(home, "files", FILES)
    state = claude(home)
    state["projects"][website]["disabledMcpServers"] = ["files"]
    write_json(home / ".claude.json", state)
    after = review(home, ("claude_code", "files"), ("cursor", "files"))
    assert [a.get("note") for a in after] == [
        "Claude Code and Cursor will offer its tools through Kitden. "
        "files will be off in website for every client, as Claude Code had it. "
        f"{TO_KEYCHAIN} Applies to new sessions.",
        SWITCHES,
    ]


def test_the_review_says_when_claude_code_allows_every_kitden_tool(tmp_path, fake_keychain):
    words = (
        "Claude Code allows every Kitden tool without asking; after the move that includes the "
        "tools of n8n-mcp."
    )
    for where, rule in ((".claude/settings.json", "mcp__kitden"), (None, "mcp__kitden__*")):
        home = new_home(tmp_path / rule.replace("*", "all"))
        add_claude(home, "kitden", {"type": "stdio", "command": KITDEN, "args": ["mcp"]})
        path = home / (where or "work/website/.claude/settings.local.json")
        data = json.loads(path.read_text()) if path.exists() else {}
        data["permissions"] = {"allow": [rule]}
        write_json(path, data)
        with page_for(home) as page:
            note = preview(page, home, ("cursor", "n8n-mcp")).json()["after"][0]["note"]
        assert words in note, note

    # Allowing only some of its tools is not every tool. The kitden plugin's server only reads,
    # so allowing all of its tools (mcp__plugin_kitden_kitden) is not it either.
    for rule in ("mcp__kitden__show_setup", "mcp__plugin_kitden_kitden"):
        home = new_home(tmp_path / rule)
        add_claude(home, "kitden", {"type": "stdio", "command": KITDEN, "args": ["mcp"]})
        write_json(home / ".claude/settings.json", {"permissions": {"allow": [rule]}})
        with page_for(home) as page:
            note = preview(page, home, ("cursor", "n8n-mcp")).json()["after"][0]["note"]
        assert "allows every Kitden tool" not in note


def test_a_codex_entry_keeps_its_own_start_time(home):
    add_claude(home, "files", {"type": "stdio", **FILES})
    add_codex(home, "files", CODEX_FILES + "\nstartup_timeout_sec = 45")
    steps = move(home, ("claude_code", "files"), ("codex", "files"))
    assert steps[0].edit.after == {**HELD_FILES, "startup_timeout_sec": 45}


def test_a_codex_entry_that_keeps_some_tools_on_has_its_tools_read_first(home):
    command = json.dumps(sys.executable)
    args = json.dumps([str(ECHO), "echo"])
    add_codex(home, "echo", f'command = {command}\nargs = {args}\nenabled_tools = ["echo"]')
    add_codex(home, "broken", 'command = "/nonexistent/kitden-test/server"\nenabled_tools = []')
    with page_for(home) as page:
        answer = preview(page, home, ("codex", "broken"))
        assert answer.status_code == 422
        assert answer.json()["detail"] == (
            "Kitden could not read the tools of broken; it stays direct for now."
        )

        answer = preview(page, home, ("codex", "echo"))
        assert answer.status_code == 200, answer.json()
        assert sorted(t["name"] for t in load_tools(home)["echo"]) == [
            "clash",
            "echo",
            "refuse",
            "slow",
            "where",
        ]
        applied = page.post(f"/api/changes/{answer.json()['id']}/apply", headers=POST).json()
        assert applied["state"] == "verified"
    tools = {"echo": "on", "clash": "off", "refuse": "off", "slow": "off", "where": "off"}
    assert load_settings(home)["rules"]["global"] == {"echo": {"tools": tools, "mode": "strict"}}


def test_header_values_stay_out_of_the_review_and_the_log(home, fake_keychain):
    plain = FakeRemote(200)
    secret = {"Authorization": "Bearer SENTINEL_SECRET_HEADER"}
    try:
        add_claude(home, "plain", {"type": "http", "url": plain.url, "headers": secret})
        with page_for(home) as page:
            answer = preview(page, home, ("claude_code", "plain"))
            assert answer.status_code == 200, answer.json()
            assert "SENTINEL_SECRET_HEADER" not in answer.text
            applied = page.post(f"/api/changes/{answer.json()['id']}/apply", headers=POST)
            assert applied.json()["state"] == "verified"
            assert "SENTINEL_SECRET_HEADER" not in applied.text
            assert "SENTINEL_SECRET_HEADER" not in page.get("/api/changes").text
        held = load_settings(home)["servers"]["plain"]["headers"]
        assert held == {"Authorization": {"keychain": "plain/Authorization"}}
        assert keychain_items(fake_keychain) == {
            "kitden plain/Authorization": "Bearer SENTINEL_SECRET_HEADER"
        }
    finally:
        stop(plain)


def test_without_the_kitden_command_the_page_says_to_install_it(home):
    with page_for(home, command=None) as page:
        answer = preview(page, home, ("cursor", "n8n-mcp"))
    assert answer.status_code == 422
    assert answer.json()["detail"] == INSTALL_FIRST


def test_a_codex_allowlist_turns_strict_on(home):
    add_codex(home, "github", 'command = "npx"\nenabled_tools = ["list_issues"]')
    save_tools(home, "github", [tool("list_issues"), tool("create_issue")])
    steps = move(home, ("codex", "github"))
    rules = [(s.edit.key, s.edit.after) for s in steps if s.edit and s.edit.key[0] == "rules"]
    assert rules == [
        (("rules", "global", "github", "tools", "list_issues"), "on"),
        (("rules", "global", "github", "tools", "create_issue"), "off"),
        (("rules", "global", "github", "mode"), "strict"),
    ]
    _, _change = apply(home, steps)
    assert servers_on(load_settings(home), []) == ["github"]


def test_a_codex_entry_without_an_allowlist_does_not_turn_strict_on(home):
    add_codex(home, "github", 'command = "npx"\ndisabled_tools = ["create_issue"]')
    save_tools(home, "github", [tool("list_issues"), tool("create_issue")])
    keys = [s.edit.key for s in move(home, ("codex", "github")) if s.edit]
    assert ("rules", "global", "github", "mode") not in keys


# Secrets go to the Keychain (spec 5.1) ----------------------------------------------------

REPLACED = "files/FILES_TOKEN is already in your Keychain; its value will be replaced."
REACH = "Kitden could not reach the Keychain."


def keychain_items(items_file):
    return json.loads(items_file.read_text()) if items_file.exists() else {}


def broken_security(folder, monkeypatch):
    """A `security` that always fails, in the sandbox."""
    binary = folder / "broken/security"
    binary.parent.mkdir(parents=True)
    binary.write_text("#!/bin/sh\nexit 1\n")
    binary.chmod(0o755)
    monkeypatch.setenv("KITDEN_SECURITY", str(binary))


def client_files(home):
    paths = [home / ".claude.json", home / ".codex/config.toml", home / ".cursor/mcp.json"]
    return {path: path.read_bytes() for path in [*paths, gateway_file(home)] if path.exists()}


def test_a_move_writes_references_and_keeps_the_values_in_memory(home):
    add_claude(home, "files", {"type": "stdio", **FILES})
    steps = move(home, ("claude_code", "files"))
    step = next(s for s in steps if s.client == "kitden" and s.edit.key[0] == "servers")
    assert step.edit.after["env"] == {"FILES_TOKEN": REFERENCE}
    assert [(i.server, i.key, i.value) for i in step.keychain] == [
        ("files", "FILES_TOKEN", "SENTINEL_SECRET_FILES")
    ]
    assert "SENTINEL" not in repr(step.keychain)


def test_apply_stores_the_items_and_undo_removes_them(home, fake_keychain):
    add_claude(home, "files", {"type": "stdio", **FILES})
    before = client_files(home)
    with page_for(home) as page:
        answer = preview(page, home, ("claude_code", "files"))
        assert answer.status_code == 200, answer.json()
        assert TO_KEYCHAIN in answer.json()["after"][0]["note"]
        assert "already in your Keychain" not in answer.text
        change_id = answer.json()["id"]
        applied = page.post(f"/api/changes/{change_id}/apply", headers=POST)
        assert applied.json()["state"] == "verified", applied.json()
        stored = {"kitden files/FILES_TOKEN": "SENTINEL_SECRET_FILES"}
        assert keychain_items(fake_keychain) == stored
        held = load_settings(home)["servers"]["files"]
        assert held == {**FILES, "env": {"FILES_TOKEN": REFERENCE}}
        assert "SENTINEL" not in gateway_file(home).read_text()
        # The gateway's step keeps only references; the client's removal step keeps the entry
        # it removed, as its backup does, so Undo can put it back.
        record = (data_dir(home) / "changes" / change_id / "change.json").read_text()
        step = next(s for s in json.loads(record)["steps"] if s["client"] == "kitden")
        assert "SENTINEL" not in json.dumps(step)
        assert step["keychain"] == [{"server": "files", "key": "FILES_TOKEN", "existed": False}]
        assert "SENTINEL" not in (data_dir(home) / "changes.log").read_text()
        assert "SENTINEL" not in page.get("/api/changes").text

        undone = page.post(f"/api/changes/{change_id}/undo", headers=POST).json()
        assert undone["state"] == "undone", undone
        assert undone["error"] is None
    assert keychain_items(fake_keychain) == {}
    assert client_files(home) == before


ARGS = {
    "type": "stdio",
    "command": "npx",
    "args": [
        "files-mcp",
        "--token=SENTINEL_SECRET_TOKEN",
        "-e",
        "NAME_API_KEY=SENTINEL_SECRET_KEY",
        "--password",
        "SENTINEL_SECRET_PASSWORD",
        "--level=debug",
    ],
}


def test_a_secret_in_the_arguments_goes_to_the_keychain_with_its_flag_kept(home, fake_keychain):
    add_claude(home, "files", ARGS)
    before = client_files(home)
    with page_for(home) as page:
        answer = preview(page, home, ("claude_code", "files"))
        assert answer.status_code == 200, answer.json()
        assert "SENTINEL" not in answer.text
        change_id = answer.json()["id"]
        applied = page.post(f"/api/changes/{change_id}/apply", headers=POST)
        assert applied.json()["state"] == "verified", applied.json()
        assert "SENTINEL" not in gateway_file(home).read_text()
        assert load_settings(home)["servers"]["files"]["args"] == [
            "files-mcp",
            {"keychain": "files/args.1", "prefix": "--token="},
            "-e",
            {"keychain": "files/args.3", "prefix": "NAME_API_KEY="},
            "--password",
            {"keychain": "files/args.5"},
            "--level=debug",
        ]
        assert keychain_items(fake_keychain) == {
            "kitden files/args.1": "SENTINEL_SECRET_TOKEN",
            "kitden files/args.3": "SENTINEL_SECRET_KEY",
            "kitden files/args.5": "SENTINEL_SECRET_PASSWORD",
        }
        # The gateway starts the server with the real values.
        held = load_settings(home)["servers"]["files"]
        assert keychain.resolve_entry(held)["args"] == ARGS["args"]
        assert "SENTINEL" not in (data_dir(home) / "changes.log").read_text()
        assert "SENTINEL" not in page.get("/api/changes").text
        undone = page.post(f"/api/changes/{change_id}/undo", headers=POST).json()
        assert undone["state"] == "undone", undone
    assert keychain_items(fake_keychain) == {}
    assert client_files(home) == before


def held_step(steps):
    return [s for s in steps if s.client == "kitden" and s.edit.key[0] == "servers"]


def test_a_held_server_with_the_same_secret_arguments_writes_no_secret_again(home, fake_keychain):
    add_claude(home, "files", ARGS)
    apply(home, move(home, ("claude_code", "files")))
    add_claude(home, "files", ARGS)
    assert held_step(move(home, ("claude_code", "files"))) == []
    # Another plain argument is another setup: refused, so the gateway's stays as it is.
    add_claude(home, "files", {**ARGS, "args": [*ARGS["args"][:-1], "--level=info"]})
    words = "files is set up differently in the Kitden gateway and Claude Code; keep one first."
    refused(home, ("claude_code", "files"), words)


def test_an_item_already_there_is_replaced_and_keeps_the_new_value_on_undo(home, fake_keychain):
    fake_keychain.write_text(json.dumps({"kitden files/FILES_TOKEN": "OLD"}))
    add_claude(home, "files", {"type": "stdio", **FILES})
    with page_for(home) as page:
        answer = preview(page, home, ("claude_code", "files"))
        note = answer.json()["after"][0]["note"]
        assert REPLACED in note and TO_KEYCHAIN in note
        change_id = answer.json()["id"]
        assert page.post(f"/api/changes/{change_id}/apply", headers=POST).json()["state"] == (
            "verified"
        )
        undone = page.post(f"/api/changes/{change_id}/undo", headers=POST).json()
    assert undone["state"] == "undone"
    assert undone["error"] == "files/FILES_TOKEN in your Keychain keeps the new value."
    assert keychain_items(fake_keychain) == {"kitden files/FILES_TOKEN": "SENTINEL_SECRET_FILES"}


def test_apply_after_a_restart_asks_for_a_new_review(home, fake_keychain):
    add_claude(home, "files", {"type": "stdio", **FILES})
    before = client_files(home)
    with page_for(home) as page:
        change_id = preview(page, home, ("claude_code", "files")).json()["id"]
    with page_for(home) as page:  # the page started again: previews are not kept
        answer = page.post(f"/api/changes/{change_id}/apply", headers=POST)
    assert (answer.status_code, answer.json()["detail"]) == (404, "Unknown change.")
    assert client_files(home) == before
    assert keychain_items(fake_keychain) == {}


def test_a_keychain_that_cannot_be_reached_refuses_the_review(home, tmp_path, monkeypatch):
    monkeypatch.setenv("KITDEN_SECURITY", str(tmp_path / "no-security"))
    add_claude(home, "files", {"type": "stdio", **FILES})
    before = client_files(home)
    with page_for(home) as page:
        answer = preview(page, home, ("claude_code", "files"))
    assert (answer.status_code, answer.json()["detail"]) == (422, REACH)
    assert client_files(home) == before


def test_a_failing_keychain_at_apply_restores_every_file(
    home, fake_keychain, tmp_path, monkeypatch
):
    add_claude(home, "files", {"type": "stdio", **FILES})
    before = client_files(home)
    engine = Engine(ChangeStore(data_dir(home)), run=FakeClaude(home))
    change = engine.preview("gateway.move", move(home, ("claude_code", "files")))
    broken_security(tmp_path, monkeypatch)
    engine.apply(change.id)
    assert str(change.state) == "restored"
    assert change.error.startswith(REACH)
    assert client_files(home) == before
    assert keychain_items(fake_keychain) == {}


def too_long(account: str, size: int) -> str:
    server, _, key = account.rpartition("/")
    return (
        f"The secret {account} is too long for the Keychain: {size:,} bytes, and Kitden can "
        f"store at most {keychain.longest(server, key):,}. Keep the server in the client's own "
        "settings, or use a shorter token."
    )


def test_a_secret_too_long_for_the_keychain_is_refused_at_preview(home, fake_keychain):
    token = "SENTINEL_" + "x" * 2000
    add_claude(home, "files", {"type": "stdio", **FILES, "env": {"FILES_TOKEN": token}})
    before = client_files(home)
    engine = Engine(ChangeStore(data_dir(home)), run=FakeClaude(home))
    with pytest.raises(ChangeRefusedError) as refused:
        engine.preview("gateway.move", move(home, ("claude_code", "files")))
    assert str(refused.value) == too_long("files/FILES_TOKEN", 2009)
    assert client_files(home) == before
    assert keychain_items(fake_keychain) == {}


@pytest.mark.parametrize("action", ["gateway.sign_in", "gateway.add"])
def test_a_sign_in_too_long_for_the_keychain_names_a_token_in_a_header(home, action):
    """No shorter sign-in can be chosen: the way out is a token in a header, as the gateway
    says when a refreshed sign-in does not fit."""
    signed = SignIn(id="i", url="https://x/mcp", name="signer", secret="SENTINEL_" + "s" * 2000)
    step = signed_in_server(home, "signer", {"url": "https://x/mcp"}, None, signed, None)
    engine = Engine(ChangeStore(data_dir(home)), run=FakeClaude(home))
    with pytest.raises(ChangeRefusedError) as refused:
        engine.preview(action, [step])
    most = keychain.longest("signer", "sign-in")
    assert str(refused.value) == (
        f"The secret signer/sign-in is too long for the Keychain: 2,009 bytes, and Kitden can "
        f"store at most {most:,}. Give signer a token in a header instead, if it takes one."
    )


def test_a_secret_too_long_at_apply_leaves_the_item_there_as_it_was(home, fake_keychain):
    add_claude(home, "files", {"type": "stdio", **FILES})
    apply(home, move(home, ("claude_code", "files")))
    add_claude(home, "files", {"type": "stdio", **FILES, "env": {"FILES_TOKEN": "SENTINEL_NEW"}})
    before = client_files(home)
    engine = Engine(ChangeStore(data_dir(home)), run=FakeClaude(home))
    change = engine.preview("gateway.move", move(home, ("claude_code", "files")))
    # Longer after the review than at it: `store` itself refuses it and writes nothing.
    [item] = [i for s in change.steps for i in s.keychain]
    item.value = "SENTINEL_" + "x" * 2000
    engine.apply(change.id)
    assert str(change.state) == "restored"
    assert change.error.startswith(too_long("files/FILES_TOKEN", 2009))
    assert client_files(home) == before
    assert keychain_items(fake_keychain) == {"kitden files/FILES_TOKEN": "SENTINEL_SECRET_FILES"}


def test_an_old_item_too_long_to_store_again_is_named_after_a_failed_apply(
    home, fake_keychain, monkeypatch
):
    """An item an earlier Kitden stored whole at 1,972 to 2,019 bytes is now too long to write
    back: a failed Apply says so, and the item keeps the new value."""
    add_claude(home, "files", {"type": "stdio", **FILES})
    apply(home, move(home, ("claude_code", "files")))
    old = "SENTINEL_" + "o" * 1990
    fake_keychain.write_text(json.dumps({"kitden files/FILES_TOKEN": old}))
    add_claude(home, "files", {"type": "stdio", **FILES, "env": {"FILES_TOKEN": "SENTINEL_NEW"}})
    engine = Engine(ChangeStore(data_dir(home)), run=FakeClaude(home))
    change = engine.preview("gateway.move", move(home, ("claude_code", "files")))

    def broken(*args, **kwargs):
        raise RuntimeError("The file could not be written.")

    monkeypatch.setattr(Engine, "_apply_step", broken)
    engine.apply(change.id)
    assert str(change.state) == "restored"
    assert change.error == (
        "The file could not be written. files/FILES_TOKEN in your Keychain was not put back."
    )
    assert keychain_items(fake_keychain) == {"kitden files/FILES_TOKEN": "SENTINEL_NEW"}


def test_an_item_that_cannot_be_read_blocks_the_undo_with_its_own_words(home, fake_keychain):
    add_claude(home, "files", {"type": "stdio", **FILES})
    engine, change = apply(home, move(home, ("claude_code", "files")))
    after = client_files(home)
    fake_keychain.write_text(json.dumps({"kitden files/FILES_TOKEN": ""}))  # `password: `
    engine.undo(change.id)
    assert str(change.state) == "undo_blocked"
    assert change.error == (
        "Kitden could not read a secret of files from the Keychain; nothing was changed."
    )
    assert client_files(home) == after


def test_a_keychain_item_that_cannot_be_removed_blocks_the_undo(
    home, fake_keychain, tmp_path, monkeypatch
):
    add_claude(home, "files", {"type": "stdio", **FILES})
    engine, change = apply(home, move(home, ("claude_code", "files")))
    after = client_files(home)
    broken_security(tmp_path, monkeypatch)
    engine.undo(change.id)
    assert str(change.state) == "undo_blocked"
    assert change.error == "Kitden could not reach the Keychain; nothing was changed."
    assert client_files(home) == after


def test_moving_a_held_server_again_with_a_new_token_updates_the_item(home, fake_keychain):
    add_claude(home, "files", {"type": "stdio", **FILES})
    apply(home, move(home, ("claude_code", "files")))
    held = gateway_file(home).read_bytes()

    # The same token again: the gateway entry and the Keychain stay as they are.
    add_claude(home, "files", {"type": "stdio", **FILES})
    steps = move(home, ("claude_code", "files"))
    assert not any(s.client == "kitden" and s.name == "files" for s in steps)

    # A new token: the entry keeps its reference, the item gets the new value.
    new = {**FILES, "env": {"FILES_TOKEN": "SENTINEL_SECRET_NEW"}}
    add_claude(home, "files", {"type": "stdio", **new})
    steps = move(home, ("claude_code", "files"))
    step = next(s for s in steps if s.client == "kitden" and s.name == "files")
    assert step.edit.after == {**FILES, "env": {"FILES_TOKEN": REFERENCE}}
    assert [(i.key, i.value) for i in step.keychain] == [("FILES_TOKEN", "SENTINEL_SECRET_NEW")]
    engine, change = apply(home, steps)
    assert [(i.key, i.existed) for i in step.keychain] == [("FILES_TOKEN", True)]
    assert keychain_items(fake_keychain) == {"kitden files/FILES_TOKEN": "SENTINEL_SECRET_NEW"}
    assert gateway_file(home).read_bytes() == held
    engine.undo(change.id)
    assert str(change.state) == "undone", change.error
    assert change.error == "files/FILES_TOKEN in your Keychain keeps the new value."


class FailingClaude(FakeClaude):
    """FakeClaude, but `claude mcp <verb>` fails."""

    def __init__(self, home, verb):
        super().__init__(home)
        self.verb = verb

    def __call__(self, command, cwd):
        if command[1:3] == ["mcp", self.verb]:
            return CommandResult(1, "it failed")
        return super().__call__(command, cwd)


def security_that_cannot_delete(folder, monkeypatch, real):
    """The stand-in `security`, except that every delete fails."""
    binary = folder / "no-delete/security"
    binary.parent.mkdir(parents=True)
    binary.write_text(
        f'#!/bin/sh\n[ "$1" = delete-generic-password ] && exit 1\nexec "{real}" "$@"\n'
    )
    binary.chmod(0o755)
    monkeypatch.setenv("KITDEN_SECURITY", str(binary))


def test_an_undo_that_stops_at_an_inverse_command_keeps_the_keychain_items(home, fake_keychain):
    add_claude(home, "files", {"type": "stdio", **FILES})
    steps = move(home, ("claude_code", "files"))
    # Give the client's step an inverse command, as plugin steps have, and let it fail.
    step = next(s for s in steps if s.client == "claude_code")
    step.undo_command = ["claude", "mcp", "add-json", "files", json.dumps(FILES)]
    engine, change = apply(home, steps)
    after = client_files(home)
    engine.run = FailingClaude(home, "add-json")
    engine.undo(change.id)
    assert str(change.state) == "undo_blocked"
    assert client_files(home) == after
    # gateway.json still names the item, so it stays.
    assert keychain_items(fake_keychain) == {"kitden files/FILES_TOKEN": "SENTINEL_SECRET_FILES"}


def test_a_keychain_item_that_cannot_be_deleted_after_undo_is_named(
    home, fake_keychain, tmp_path, monkeypatch
):
    add_claude(home, "files", {"type": "stdio", **FILES})
    before = client_files(home)
    engine, change = apply(home, move(home, ("claude_code", "files")))
    security_that_cannot_delete(tmp_path, monkeypatch, tmp_path / "keychain/bin/security")
    engine.undo(change.id)
    assert str(change.state) == "undone", change.error
    assert change.error == "files/FILES_TOKEN stays in your Keychain."
    assert client_files(home) == before


def test_a_restore_puts_back_the_old_value_of_an_item_that_was_there(home, fake_keychain):
    fake_keychain.write_text(json.dumps({"kitden files/FILES_TOKEN": "OLD"}))
    add_claude(home, "files", {"type": "stdio", **FILES})
    before = client_files(home)
    engine = Engine(ChangeStore(data_dir(home)), run=FailingClaude(home, "remove"))
    change = engine.preview("gateway.move", move(home, ("claude_code", "files")))
    engine.apply(change.id)
    assert str(change.state) == "restored"
    assert change.error.endswith("The original settings were restored.")
    assert keychain_items(fake_keychain) == {"kitden files/FILES_TOKEN": "OLD"}
    assert client_files(home) == before


def test_an_empty_value_is_no_secret_and_stays_in_the_entry(home, fake_keychain):
    entry = {**FILES, "env": {"EMPTY": "", "FILES_TOKEN": "SENTINEL_SECRET_FILES"}}
    add_claude(home, "files", {"type": "stdio", **entry})
    steps = move(home, ("claude_code", "files"))
    apply(home, steps)
    assert load_settings(home)["servers"]["files"]["env"] == {"EMPTY": "", "FILES_TOKEN": REFERENCE}
    assert keychain_items(fake_keychain) == {"kitden files/FILES_TOKEN": "SENTINEL_SECRET_FILES"}


def test_a_held_entry_whose_env_is_not_a_map_is_refused(home):
    write_json(gateway_file(home), {"servers": {"files": {**FILES, "env": ["x"]}}, "rules": {}})
    add_claude(home, "files", {"type": "stdio", **FILES})
    refused(home, ("claude_code", "files"), "files in the gateway settings could not be read.")


def test_a_stale_apply_forgets_the_values(home):
    add_claude(home, "files", {"type": "stdio", **FILES})
    engine = Engine(ChangeStore(data_dir(home)), run=FakeClaude(home))
    change = engine.preview("gateway.move", move(home, ("claude_code", "files")))
    add_claude(home, "files", {**FILES, "args": ["other"]})  # changed since preview
    engine.apply(change.id)
    assert str(change.state) == "stale"
    assert [i.value for s in change.steps for i in s.keychain] == [""]


def test_a_web_page_at_the_metadata_path_is_not_sign_in():
    """A server that answers every address with its web page (200, HTML) does not sign in."""

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            self.send_response(401)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_GET(self):
            page = b"<!doctype html><title>Home</title>"
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(page)))
            self.end_headers()
            self.wfile.write(page)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        assert access_needed(f"http://127.0.0.1:{server.server_port}/mcp", {}) == "token"
    finally:
        stop(server)


LINUX_REACH = (
    "Kitden could not reach the keyring. Install libsecret-tools and sign in to your desktop "
    "session."
)


def test_on_linux_a_keyring_that_is_down_refuses_the_review(home, monkeypatch, system):
    system("linux")
    monkeypatch.setenv("FAKE_SECRET_TOOL_DOWN", "1")
    add_claude(home, "files", {"type": "stdio", **FILES})
    before = client_files(home)
    with page_for(home) as page:
        answer = preview(page, home, ("claude_code", "files"))
    assert (answer.status_code, answer.json()["detail"]) == (422, LINUX_REACH)
    assert client_files(home) == before


def test_on_linux_the_secrets_go_to_the_keyring_and_undo_says_so(
    home, fake_keychain, monkeypatch, system
):
    system("linux")
    add_claude(home, "files", {"type": "stdio", **FILES})
    with page_for(home) as page:
        answer = preview(page, home, ("claude_code", "files"))
    assert "The token goes to your keyring;" in answer.json()["after"][0]["note"]
    engine, change = apply(home, move(home, ("claude_code", "files")))
    assert keychain_items(fake_keychain) == {"kitden files/FILES_TOKEN": "SENTINEL_SECRET_FILES"}
    monkeypatch.setenv("FAKE_SECRET_TOOL_DOWN", "1")
    engine.undo(change.id)
    assert str(change.state) == "undo_blocked"
    assert change.error == "Kitden could not reach the keyring; nothing was changed."


def test_a_move_leaves_a_kitden_entry_whose_program_is_gone_alone(home, real_programs):
    """The client has its `kitden` entry, only its program moved: Update fixes the path. The
    move neither rewrites the entry nor adds it again."""
    gone = home / "gone/bin/kitden"
    add_codex(
        home,
        "kitden",
        f'command = "{gone}"\nargs = ["mcp"]\nenabled = false\n'
        "startup_timeout_sec = 45\ntool_timeout_sec = 600",
    )
    add_codex(home, "files", CODEX_FILES)
    add_claude(home, "kitden", {"type": "stdio", "command": str(gone), "args": ["mcp"]})
    add_claude(home, "files", {"type": "stdio", **FILES})
    states = {s["client"]: s for s in setup_server_state(build_inventory(home))}
    assert states["codex"]["moved"] and states["claude_code"]["moved"]
    entry = codex(home)["mcp_servers"]["kitden"]
    with page_for(home) as page:
        answer = preview(page, home, ("codex", "files"), ("claude_code", "files"))
        assert answer.status_code == 200, answer.json()
        change = answer.json()
        assert [s["client"] for s in change["steps"] if s["name"] == "kitden"] == []
        applied = page.post(f"/api/changes/{change['id']}/apply", headers=POST).json()
        assert applied["state"] == "verified", applied
    assert codex(home)["mcp_servers"]["kitden"] == entry
    assert claude(home)["mcpServers"]["kitden"]["command"] == str(gone)


def test_a_client_that_keeps_its_own_server_of_that_name_is_told(home):
    # Codex has the gateway and its own docs, a different server, which stays direct.
    add_claude(home, "files", {"type": "stdio", **FILES})
    add_codex(home, "kitden", f'command = "{KITDEN}"\nargs = ["mcp"]')
    add_codex(home, "files", 'command = "npx"\nargs = ["other-files"]')
    with page_for(home) as page:
        answer = preview(page, home, ("claude_code", "files"))
        assert answer.status_code == 200, answer.json()
        notes = {a["client"]: a.get("note", "") for a in answer.json()["after"]}
        both = "Codex keeps its own files too, so it will have two servers named files."
        assert both in notes["codex"]
        assert "two servers" not in notes["claude_code"]

    # Connecting Cursor, which has its own files, says the same.
    add_cursor(home, "files", {"command": "npx", "args": ["other-files"]})
    apply(home, move(home, ("claude_code", "files")))
    with page_for(home) as page:
        body = {"action": "setup_server.register", "targets": [{"client": "cursor"}], "params": {}}
        answer = page.post("/api/changes/preview", json=body, headers=POST)
        assert answer.status_code == 200, answer.json()
        [after] = answer.json()["after"]
        assert after["note"] == (
            "Cursor gets the Kitden gateway's server and Kitden's own read of your setup. "
            "Cursor keeps its own files too, so it will have two servers named files."
        )
