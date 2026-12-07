"""The gateway inside `kitden mcp`: the tools of moved servers, per project.

Most tests start `kitden mcp` with the SDK's stdio client, on a sandbox home whose gateway
settings hold the fake server in tests/fixtures/fake_mcp.
"""

import hashlib
import json
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import anyio
import pytest
from mcp import Client, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp_types import ListRootsResult, Root
from starlette.testclient import TestClient

import kitden.clients.codex as codex
import kitden.clients.version_cache as version_cache
from kitden import mcp_server
from kitden.gateways import data_dir
from kitden.local_gateway import keychain, proxy
from kitden.local_gateway.proxy import UpstreamError, Upstreams, exposed_names
from kitden.local_gateway.settings import (
    CALLS_FILE,
    SETTINGS_FILE,
    load_calls,
    load_refused,
    load_settings,
    load_since,
    load_tools,
    mark_refused,
    save_tools,
)
from kitden.mcp_server import create_server
from kitden.views.inventory import Inventory, build_inventory
from kitden.web.app import create_app
from tests.conftest import make_home, write_cursor_fixture_state
from tests.unit.fake_oauth import FakeOAuth
from tests.unit.test_sign_in_flow import own_app_sign_in

ECHO = Path(__file__).parents[1] / "fixtures/fake_mcp/echo_server.py"
KITDEN = "/opt/kitden/bin/kitden"
READ_ONLY = {"show_setup", "list_findings", "explain_item", "list_projects"}
# macOS words and `security` command lines; Linux has its own tests.
pytestmark = [pytest.mark.anyio, pytest.mark.usefixtures("as_mac")]


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def home(tmp_path):
    """A sandbox home where Claude Code knows the project work/website."""
    return make_home(tmp_path, "claude_code/2.1.283")


def echo(name, *args):
    """A gateway entry that runs the fake server as `name`."""
    return {"command": sys.executable, "args": [str(ECHO), name, *args]}


def tool(name):
    return {"name": name, "description": f"The {name} tool", "inputSchema": {"type": "object"}}


def write_settings(home, servers, rules=None, **extra):
    path = data_dir(home) / SETTINGS_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"servers": servers, "rules": rules or {}, **extra}))


def roots_of(folder):
    async def answer(context):
        return ListRootsResult(roots=[Root(uri=folder.as_uri())])

    return answer


def gateway(home, cwd=None, env=None, roots=None, errlog=None, mode="legacy", flags=()):
    """A client for `kitden mcp` started on `home`, as a client app starts it."""
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "kitden", "mcp", *flags, "--home", str(home)],
        env=env,
        cwd=cwd or home,
    )
    server = stdio_client(params, errlog=errlog) if errlog else params
    return Client(server, mode=mode, list_roots_callback=roots, read_timeout_seconds=60)


async def names_offered(client):
    return {t.name for t in (await client.list_tools()).tools}


def text(result):
    return result.content[0].text


async def test_upstream_tools_are_offered_beside_the_read_only_ones(home, tmp_path):
    started = tmp_path / "cached-started"
    write_settings(home, {"echo": echo("echo"), "cached": echo("cached", "--mark", str(started))})
    save_tools(home, "cached", [{**tool("from_cache"), "description": "Kept in the cache"}])

    async with gateway(home, mode="auto") as client:
        tools = {t.name: t for t in (await client.list_tools()).tools}

    assert set(tools) == READ_ONLY | {"echo", "slow", "clash", "refuse", "where", "from_cache"}
    assert tools["echo"].input_schema["required"] == ["text"]
    # A known list is offered from the cache, and the server is not started for it.
    assert tools["from_cache"].description == "Kept in the cache"
    assert not started.exists()
    # A server whose list was not known yet was asked at once, and its list was kept.
    listed = [t["name"] for t in load_tools(home)["echo"]]
    assert listed == ["echo", "slow", "clash", "refuse", "where"]


def test_the_gateway_reads_known_projects_without_client_commands(tmp_path, monkeypatch):
    home = make_home(tmp_path, "claude_code/2.1.283", "codex/0.159.2", "cursor/3.21.16")
    write_cursor_fixture_state(home)
    write_settings(home, {"echo": echo("echo")})
    served, ran = {}, []

    def record(args, *rest, **options):
        ran.append(args)
        return subprocess.CompletedProcess(args, 0, "", "")

    # Every client command would be found and run.
    monkeypatch.setattr(subprocess, "run", record)
    monkeypatch.setattr(version_cache, "version_command", lambda client: ["/bin/false"])
    monkeypatch.setattr(codex, "version_command", lambda client: ["/bin/false"])
    monkeypatch.setattr(proxy, "run", lambda home, own, known: served.update(known=known))

    mcp_server.run(home)
    known = served["known"]()

    assert ran == []
    assert sorted(known) == sorted(p.path for p in build_inventory(home).projects)
    assert str(home / "work/website") in known


async def test_without_servers_kitden_mcp_is_unchanged(home):
    asked = []

    async def roots(context):
        asked.append("roots")
        return ListRootsResult(roots=[])

    async with gateway(home, roots=roots) as client:
        assert await names_offered(client) == READ_ONLY
    assert asked == []


async def test_read_only_offers_only_kitdens_own_tools(home):
    # The kitden plugin starts the server this way: servers in the gateway add nothing.
    write_settings(home, {"echo": echo("echo")})
    async with gateway(home, flags=["--read-only"]) as client:
        assert await names_offered(client) == READ_ONLY


def test_read_only_keeps_the_plain_instructions_and_starts_no_gateway(home, monkeypatch):
    write_settings(home, {"echo": echo("echo")})
    made = {}

    class Server:
        def run(self):
            made["ran"] = True

    def create(build, **options):
        made.update(options)
        return Server()

    monkeypatch.setattr(mcp_server, "create_server", create)
    monkeypatch.setattr(proxy, "run", lambda *args: made.update(gateway=True))
    mcp_server.run(home, read_only=True)
    assert (
        made.pop("instructions", mcp_server.server_instructions())
        == mcp_server.server_instructions()
    )
    assert (
        made.pop("ruled")() == frozenset()
    )  # read-only mode still reads the rules; this home has none
    assert made.pop("home") == home
    assert "claude_code" in made.pop("found")()
    assert made == {"ran": True}


async def test_project_rules_decide_the_tools_of_a_session(home):
    website = home / "work/website"
    inside = website / "src"
    inside.mkdir()
    rules = {
        "global": {"echo": {"tools": {"slow": "off"}}},
        "projects": {str(website): {"echo": {"tools": {"slow": "on", "clash": "off"}}}},
    }
    write_settings(home, {"echo": echo("echo")}, rules)
    save_tools(home, "echo", [tool("echo"), tool("slow"), tool("clash")])

    async def offered(**how):
        async with gateway(home, **how) as client:
            return await names_offered(client) - READ_ONLY

    # Claude Code names the project in the env.
    assert await offered(env={"CLAUDE_PROJECT_DIR": str(website)}) == {"echo", "slow"}
    # Cursor names it as the first root; a folder inside a project belongs to it.
    assert await offered(roots=roots_of(inside)) == {"echo", "slow"}
    # Codex starts the gateway in the session folder.
    assert await offered(cwd=inside) == {"echo", "slow"}
    # Started in the home folder: no project, so the global rules.
    assert await offered() == {"echo", "clash"}
    # Started in a folder Kitden does not know (a Codex chat folder): the global rules too.
    chat = home.parent / "codex-chats/chat-1"
    chat.mkdir(parents=True)
    assert await offered(cwd=chat) == {"echo", "clash"}


async def test_kitdens_own_tools_see_the_servers_in_the_gateway(home, monkeypatch):
    website = home / "work/website"
    state = json.loads((home / ".claude.json").read_text())
    state["mcpServers"]["kitden"] = {"type": "stdio", "command": KITDEN, "args": ["mcp"]}
    # files is in the gateway, on only in website, and Claude Code has a direct copy too.
    state["mcpServers"]["files"] = {"type": "stdio", **echo("files")}
    (home / ".claude.json").write_text(json.dumps(state))
    rules = {
        "global": {"files": {"server": "off"}},
        "projects": {str(website): {"files": {"server": "on"}}},
    }
    write_settings(home, {"files": echo("files")}, rules)
    # `kitden mcp` as a client starts it, in this process so no client command runs.
    served = {}
    monkeypatch.setattr(proxy, "run", lambda home, own, known: served.update(own=own))
    mcp_server.run(home)
    here = {"project_path": str(website)}
    setup = await served["own"].call_tool("show_setup", {"client": "claude_code", **here})
    # Every finding of Claude Code, the one client this home has.
    found = await served["own"].call_tool("list_findings", {"client": "claude_code", **here})

    views = setup.structured_content["views"]
    items = [i for view in views for i in view["items"] if i["name"] == "files"]
    assert [(i["scope"], i["via_gateway"]) for i in items] == [("project", "kitden")]
    # The page says the same.
    app = create_app(lambda: build_inventory(home), token="tok", port=47800, home=home)
    with TestClient(app, base_url="http://127.0.0.1:47800") as page:
        page.get("/?token=tok")
        shown = page.get("/api/findings", params={"project": str(website)}).json()
    # The page's notes leave out a server outside the gateway; an agent still hears of it.
    every = found.structured_content["findings"]
    # The skill list and unreadable files are the page's cards, not its notes.
    cards = ("bypasses_gateway", "skill_list", "unreadable")
    assert {f["id"] for f in every if f["type"] not in cards} == {f["id"] for f in shown}


async def test_a_server_with_a_start_folder_starts_there(home):
    website, own = home / "work/website", home / "work/agents"
    own.mkdir(parents=True)
    write_settings(home, {"echo": {**echo("echo", "${workspaceFolder}"), "cwd": str(own)}})
    save_tools(home, "echo", [tool("where")])
    env = {"CLAUDE_PROJECT_DIR": str(website)}

    async with gateway(home, env=env) as client:
        where = json.loads(text(await client.call_tool("where", {})))

    # It starts in its own folder; a project folder in its arguments is still the project's.
    assert Path(where["cwd"]).resolve() == own.resolve()
    assert where["args"][1:] == [str(website)]


async def test_a_call_reaches_the_upstream_server(home):
    website = home / "work/website"
    entry = echo("echo", "${workspaceFolder}", "${CLAUDE_PROJECT_DIR}", "${CLAUDE_PROJECT_DIR:-.}")
    entry["env"] = {"ECHO_TOKEN": "SENTINEL_SECRET_GATEWAY_ENV"}
    write_settings(home, {"echo": entry}, path="/usr/bin:/bin")
    save_tools(home, "echo", [tool("echo"), tool("where"), tool("refuse")])
    env = {"CLAUDE_PROJECT_DIR": str(website), "LANG": "en_US.UTF-8", "KITDEN_OTHER": "x"}

    async with gateway(home, env=env) as client:
        await client.list_tools()
        said = await client.call_tool("echo", {"text": "hello"})
        where = json.loads(text(await client.call_tool("where", {})))
        refused = await client.call_tool("refuse", {"reason": "Give the text to look for."})
        projects = await client.call_tool("list_projects", {})

    assert not said.is_error and text(said) == "hello"
    # The server's own error answer reaches the model as it is, so the model can fix its call.
    assert refused.is_error and text(refused) == "Give the text to look for."
    # Kitden's read-only tools answer as they do without servers.
    assert not projects.is_error
    assert "~/work/website" in {p["path"] for p in projects.structured_content["projects"]}
    # The server runs in the project, with the project in its arguments.
    assert Path(where["cwd"]).resolve() == website.resolve()
    assert where["args"][1:] == [str(website)] * 3
    # Its env: the home folder, the saved PATH, USER and LANG, and its own env; nothing else of
    # the client's env.
    assert where["home"] == str(home)
    assert where["path"] == "/usr/bin:/bin"
    assert {"HOME", "PATH", "USER", "LANG", "ECHO_TOKEN"} <= set(where["env"])
    assert "KITDEN_OTHER" not in where["env"] and "CLAUDE_PROJECT_DIR" not in where["env"]


async def test_a_tool_turned_off_during_a_session_is_refused_on_its_next_call(home):
    write_settings(home, {"echo": echo("echo")})
    save_tools(home, "echo", [tool("echo"), tool("where")])

    async with gateway(home) as client:
        await client.list_tools()
        said = await client.call_tool("echo", {"text": "hi"})
        off = {"global": {"echo": {"tools": {"echo": "off"}}}}
        write_settings(home, {"echo": echo("echo")}, off)
        answer = await client.call_tool("echo", {"text": "hi"})
        other = await client.call_tool("where", {})
        offered = await names_offered(client)

    assert not said.is_error and text(said) == "hi"
    assert answer.is_error and text(answer) == "echo is turned off in Kitden."
    # Only the switched-off tool is refused; the list stays as the session found it.
    assert not other.is_error
    assert {"echo", "where"} <= offered


async def test_strict_mode_offers_and_allows_only_the_tools_set_on(home):
    rules = {"global": {"echo": {"mode": "strict", "tools": {"echo": "on", "where": "on"}}}}
    write_settings(home, {"echo": echo("echo")}, rules)
    save_tools(home, "echo", [tool("echo"), tool("where"), tool("clash")])

    async with gateway(home) as client:
        offered = await names_offered(client) - READ_ONLY
        allowed = await client.call_tool("echo", {"text": "hi"})
        refused = await client.call_tool("clash", {})

    assert offered == {"echo", "where"}
    assert not allowed.is_error and text(allowed) == "hi"
    assert refused.is_error


async def test_a_known_tool_left_off_is_refused_in_kitdens_words(home, tmp_path):
    website = home / "work/website"
    started = tmp_path / "echo-started"
    entry = echo("echo", "--mark", str(started))
    rules = {
        "global": {"echo": {"mode": "strict", "tools": {"echo": "on", "where": "on"}}},
        "projects": {str(website): {"echo": {"tools": {"where": "off"}}}},
    }
    write_settings(home, {"echo": entry}, rules)
    save_tools(home, "echo", [tool("echo"), tool("where"), tool("clash")])

    async with gateway(home, env={"CLAUDE_PROJECT_DIR": str(website)}) as client:
        offered = await names_offered(client) - READ_ONLY
        strict = await client.call_tool("clash", {})
        project = await client.call_tool("where", {})
        unknown = await client.call_tool("nothing", {})
        # Refused before the server: it never started, and no call was counted.
        assert not started.exists()
        assert load_calls(home) == {}
        # The rules decide each call: one turned on during the session works, as offered ones do.
        rules["global"]["echo"]["tools"]["clash"] = "on"
        write_settings(home, {"echo": entry}, rules)
        later = await client.call_tool("clash", {})

    assert offered == {"echo"}
    assert not later.is_error and text(later) == "echo"
    # Strict mode and a project rule: the gateway knows the tool, so it says it is off.
    assert strict.is_error and text(strict) == "clash is turned off in Kitden."
    assert project.is_error and text(project) == "where is turned off in Kitden."
    # A name the gateway does not know keeps the MCP SDK's answer.
    assert unknown.is_error and text(unknown) == "Unknown tool: nothing"


async def test_a_tool_not_offered_stays_off_when_its_server_is_off_or_the_rules_break(
    home, tmp_path
):
    website = home / "work/website"
    marks = {name: tmp_path / f"{name}-started" for name in ("echo", "other")}
    servers = {name: echo(name, "--mark", str(mark)) for name, mark in marks.items()}
    # `other` is off for the project, by its server's rule; `echo` is strict with `clash` off.
    rules = {
        "global": {"echo": {"mode": "strict", "tools": {"echo": "on"}}},
        "projects": {str(website): {"other": {"server": "off"}}},
    }
    write_settings(home, servers, rules)
    save_tools(home, "echo", [tool("echo"), tool("clash")])
    save_tools(home, "other", [tool("where")])
    settings = data_dir(home) / SETTINGS_FILE

    async with gateway(home, env={"CLAUDE_PROJECT_DIR": str(website)}) as client:
        offered = await names_offered(client) - READ_ONLY
        server_off = await client.call_tool("where", {})
        # The rules file gone, then unreadable: the rules the session started with decide.
        settings.unlink()
        gone = await client.call_tool("clash", {})
        settings.write_text("{ not json")
        broken = await client.call_tool("clash", {})

    assert offered == {"echo"}
    assert server_off.is_error and text(server_off) == "where is turned off in Kitden."
    assert gone.is_error and text(gone) == "clash is turned off in Kitden."
    assert broken.is_error and text(broken) == "clash is turned off in Kitden."
    # Nothing reached a server: neither started, and no call was counted.
    assert not any(mark.exists() for mark in marks.values())
    assert load_calls(home) == {}


async def test_a_server_removed_during_a_session_is_refused(home):
    write_settings(home, {"echo": echo("echo")})
    save_tools(home, "echo", [tool("echo")])

    async with gateway(home) as client:
        await client.list_tools()
        write_settings(home, {})
        answer = await client.call_tool("echo", {"text": "hi"})

    assert answer.is_error and text(answer) == "echo is turned off in Kitden."


async def test_a_broken_rules_file_keeps_the_rules_the_session_started_with(home):
    off = {"global": {"echo": {"tools": {"echo": "off"}}}}
    write_settings(home, {"echo": echo("echo")}, off)
    save_tools(home, "echo", [tool("echo"), tool("where")])

    async with gateway(home) as client:
        await client.list_tools()
        (data_dir(home) / SETTINGS_FILE).write_text("{ not json")
        refused = await client.call_tool("echo", {"text": "hi"})
        works = await client.call_tool("where", {})

    assert refused.is_error
    assert not works.is_error


async def test_the_gateway_says_once_that_the_tool_list_changed(home):
    write_settings(home, {"echo": echo("echo")})
    save_tools(home, "echo", [tool("echo"), tool("where")])
    heard = []

    async def listen(message):
        heard.append(repr(message))

    params = StdioServerParameters(
        command=sys.executable, args=["-m", "kitden", "mcp", "--home", str(home)], cwd=home
    )
    async with Client(params, mode="legacy", message_handler=listen) as client:
        await client.list_tools()
        await client.call_tool("where", {})
        off = {"global": {"echo": {"tools": {"echo": "off"}}}}
        write_settings(home, {"echo": echo("echo")}, off)
        await client.call_tool("where", {})
        await client.call_tool("where", {})

    assert sum("tools/list_changed" in h for h in heard) == 1


async def test_a_local_server_starts_in_the_folder_the_session_names(home):
    website = home / "work/website"
    (website / ".git" / "worktrees" / "fix").mkdir(parents=True)
    worktree = home / "work/website-fix"
    worktree.mkdir()
    (worktree / ".git").write_text(f"gitdir: {website}/.git/worktrees/fix\n")
    # On only in website: a worktree of it gets its rules.
    rules = {
        "global": {"echo": {"server": "off"}},
        "projects": {str(website): {"echo": {"server": "on"}}},
    }
    entry = echo("echo", "${workspaceFolder}", "${CLAUDE_PROJECT_DIR}")
    write_settings(home, {"echo": entry}, rules)
    save_tools(home, "echo", [tool("where")])

    async def where(**how):
        async with gateway(home, **how) as client:
            assert "where" in await names_offered(client)
            found = json.loads(text(await client.call_tool("where", {})))
        return [Path(folder).resolve() for folder in (found["cwd"], *found["args"][1:])]

    # Claude Code names the worktree; Codex starts the gateway in it.
    assert await where(env={"CLAUDE_PROJECT_DIR": str(worktree)}) == [worktree.resolve()] * 3
    inside = worktree / "src"
    inside.mkdir()
    assert await where(cwd=inside) == [inside.resolve()] * 3

    # No folder named (Codex started in the home folder): the server starts in the home folder.
    write_settings(home, {"echo": echo("echo", "${workspaceFolder}")})
    assert await where() == [home.resolve()] * 2


async def test_a_slow_server_does_not_hold_up_the_list_or_other_servers(
    home, tmp_path, monkeypatch
):
    # Nothing here races the clock. While the rest is checked, the gateway's own times are two
    # minutes, more than all the bounds below together (70 s), so a pending call cannot end
    # early on a slow machine, and one held up would wait those minutes, far past each bound.
    # Short times come only once that is proven.
    monkeypatch.setattr(proxy, "START_TIMEOUT", 120)
    monkeypatch.setattr(proxy, "CALL_TIMEOUT", 120)
    started, waiting = tmp_path / "stuck-started", tmp_path / "slow-waiting"
    write_settings(
        home, {"alpha": echo("alpha"), "stuck": echo("stuck", "--mark", str(started), "--hang")}
    )
    save_tools(home, "alpha", [tool("echo"), tool("slow")])
    save_tools(home, "stuck", [tool("wait")])
    server = proxy.gateway_server(home, create_server(Inventory), known=list)
    results = {}

    async def until(path):
        while not path.exists():
            await anyio.sleep(0.05)

    async with Client(server, mode="legacy") as client:
        # Every list is known: the list comes at once and no server starts for it.
        with anyio.fail_after(10):
            await client.list_tools()
        assert not started.exists()

        async def call(name, arguments):
            results[name] = await client.call_tool(name, arguments)

        async with anyio.create_task_group() as calls:
            calls.start_soon(call, "wait", {})
            with anyio.fail_after(30):
                await until(started)
            # While stuck hangs at start, alpha starts and a slow call of it runs...
            calls.start_soon(call, "slow", {"seconds": 300, "note": str(waiting)})
            with anyio.fail_after(30):
                await until(waiting)
            # ...and the rest answers at once.
            with anyio.fail_after(10):
                said = await client.call_tool("echo", {"text": "hi"})
                await client.list_tools()
            assert results == {}
            calls.cancel_scope.cancel()
        assert text(said) == "hi"

        # A start that hangs and a call that runs long each end at their own time, with a
        # plain sentence. Each waits far past that time: stuck forever, slow 300 seconds.
        monkeypatch.setattr(proxy, "START_TIMEOUT", 2)
        monkeypatch.setattr(proxy, "CALL_TIMEOUT", 2)
        with anyio.fail_after(30):
            async with anyio.create_task_group() as calls:
                calls.start_soon(call, "wait", {})
                calls.start_soon(call, "slow", {"seconds": 300})

    assert [(results[name].is_error, text(results[name])) for name in ("wait", "slow")] == [
        (True, "stuck did not start in 2 seconds."),
        (True, "alpha did not answer in 2 seconds."),
    ]


async def test_two_servers_with_one_tool_name_both_work_with_stable_names(home):
    write_settings(home, {"beta": echo("beta"), "alpha": echo("alpha")})

    async with gateway(home) as client:
        first = await names_offered(client)
        alpha = await client.call_tool("clash", {})
        beta = await client.call_tool("beta_clash", {})
    assert {"clash", "beta_clash", "echo", "beta_echo"} <= first
    assert (text(alpha), text(beta)) == ("alpha", "beta")

    # The next session, with the servers saved in the other order, gets the same names.
    write_settings(home, {"alpha": echo("alpha"), "beta": echo("beta")})
    async with gateway(home) as client:
        assert await names_offered(client) == first


async def test_a_tool_turned_off_in_a_project_does_not_rename_another(home, monkeypatch):
    website = home / "work/website"
    rules = {"global": {}, "projects": {str(website): {"alpha": {"tools": {"clash": "off"}}}}}
    write_settings(home, {"alpha": echo("alpha"), "beta": echo("beta")}, rules)
    save_tools(home, "alpha", [tool("clash"), tool("echo")])
    save_tools(home, "beta", [tool("clash")])

    async def offered(folder):
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(folder))
        own = create_server(Inventory)
        server = proxy.gateway_server(home, own, known=lambda: [str(website)])
        async with Client(server, mode="legacy") as client:
            return await names_offered(client) - READ_ONLY

    assert await offered(home / "work") == {"clash", "echo", "beta_clash"}
    # beta's clash keeps its name where alpha's is off: one name is always one tool.
    assert await offered(website) == {"echo", "beta_clash"}


async def test_tools_keep_their_title_and_hints(home):
    hints = {"readOnlyHint": True, "destructiveHint": False}
    write_settings(home, {"docs": echo("docs")})
    save_tools(home, "docs", [{**tool("search"), "title": "Search docs", "annotations": hints}])
    server = proxy.gateway_server(home, create_server(Inventory), known=list)
    async with Client(server, mode="legacy") as client:
        listed = {t.name: t for t in (await client.list_tools()).tools}
    assert listed["search"].title == "Search docs"
    assert listed["search"].annotations.read_only_hint is True
    assert listed["search"].annotations.destructive_hint is False


async def test_a_server_gets_the_start_time_its_codex_entry_had(home, monkeypatch):
    monkeypatch.setattr(proxy, "START_TIMEOUT", 1.5)
    stuck = {**echo("stuck", "--hang"), "startup_timeout_sec": 2}
    quick = {**echo("quick", "--hang"), "startup_timeout_sec": 0.5}
    async with Upstreams(home, {"servers": {"stuck": stuck, "quick": quick}}) as upstreams:
        waited = [await upstreams.call(name, "wait", {}) for name in ("stuck", "quick")]
    # The longer of the gateway's own time and the entry's own.
    assert [text(answer) for answer in waited] == [
        "stuck did not start in 2 seconds.",
        "quick did not start in 1.5 seconds.",
    ]


def test_a_server_name_with_other_characters_gets_a_clean_prefix():
    names = exposed_names({"a": [tool("clash")], "my.docs server": [tool("clash")]})
    assert names == {"clash": ("a", "clash"), "my_docs_server_clash": ("my.docs server", "clash")}


def test_a_server_added_later_does_not_take_a_bare_name():
    from kitden.local_gateway.proxy import bare_names

    first = exposed_names({"zeta": [tool("search")]})
    kept = bare_names(first, {}, ["zeta"])
    assert kept == {"search": "zeta"}
    later = {"acme": [tool("search")], "zeta": [tool("search")]}
    names = exposed_names(later, kept=kept)
    assert names == {"search": ("zeta", "search"), "acme_search": ("acme", "search")}
    # While zeta's tools are not known, its name is kept free and stays zeta's.
    names = exposed_names({"acme": [tool("search")]}, kept=kept)
    assert names == {"acme_search": ("acme", "search")}
    assert bare_names(names, kept, ["acme"]) == {"search": "zeta"}


async def test_the_gateway_keeps_bare_names_between_sessions(home):
    write_settings(home, {"zeta": echo("zeta")})
    save_tools(home, "zeta", [tool("search")])
    async with gateway(home) as client:
        assert "search" in [t.name for t in (await client.list_tools()).tools]
    write_settings(home, {"acme": echo("acme"), "zeta": echo("zeta")})
    save_tools(home, "acme", [tool("search")])
    async with gateway(home) as client:
        offered = sorted(t.name for t in (await client.list_tools()).tools)
    assert "search" in offered and "acme_search" in offered


def test_servers_whose_names_clean_to_one_name_keep_every_tool():
    # All four become "a_b_" in front; Kitden's own list_projects is taken too.
    servers = ("a b", "a,b", "a.b", "a_b")
    tools = {server: [tool("search"), tool("list_projects")] for server in servers}
    names = exposed_names(tools, taken={"list_projects"})
    assert sorted(names.values()) == sorted(
        (s, t) for s in servers for t in ("search", "list_projects")
    )
    assert all(len(name) <= 54 for name in names)


async def test_the_instructions_say_which_tools_only_read(home):
    async with gateway(home) as client:
        plain = client.instructions
    write_settings(home, {"echo": echo("echo")})
    save_tools(home, "echo", [tool("echo")])
    async with gateway(home) as client:
        held = client.instructions
    assert plain == mcp_server.server_instructions()
    assert "Read-only: this tool cannot change settings." in plain
    assert "Read-only" not in held
    assert held.startswith("Holds the tools of the MCP server echo. ")
    assert (
        "Kitden's own tools (show_setup, list_findings, explain_item, list_projects) only read"
        in held
    )
    assert "The other tools come from MCP servers moved into the Kitden gateway" in held


async def test_unreadable_settings_leave_kitden_mcp_as_it_was(home):
    path = data_dir(home) / SETTINGS_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{ not json")
    async with gateway(home) as client:
        assert await names_offered(client) == READ_ONLY


def test_exposed_names_stay_within_cursors_limit():
    long_server = "zz-a-very-long-server-name-for-gateway-tests"
    long_tool = "x" * 60
    allowed = {
        long_server: [tool("list_issues"), tool("search")],
        "github": [tool("list_issues"), tool(long_tool)],
        "linear": [tool("list_projects")],
    }

    names = exposed_names(allowed, taken={"list_projects"})

    def cut(name):
        return name[:45] + "_" + hashlib.sha1(name.encode()).hexdigest()[:8]

    assert names == {
        "list_issues": ("github", "list_issues"),
        cut(long_tool): ("github", long_tool),
        # A name Kitden's own tools use gets the server in front, like a clash.
        "linear_list_projects": ("linear", "list_projects"),
        cut(f"{long_server}_list_issues"): (long_server, "list_issues"),
        "search": (long_server, "search"),
    }
    # Cursor allows 60 characters for server and tool; the entry is named "kitden".
    assert all(len("kitden" + name) <= 60 for name in names)
    # The order the servers come in does not change any name.
    assert exposed_names(dict(reversed(allowed.items())), taken={"list_projects"}) == names


def test_a_prefixed_name_never_replaces_another_tool():
    allowed = {
        "atlassian": [tool("jira_search"), tool("search")],
        "jira": [tool("search")],
    }

    names = exposed_names(allowed)

    jira_search = "jira_search_" + hashlib.sha1(b"jira_search").hexdigest()[:8]
    assert names == {
        "jira_search": ("atlassian", "jira_search"),
        "search": ("atlassian", "search"),
        jira_search: ("jira", "search"),
    }


class FailingServer(ThreadingHTTPServer):
    """An MCP address that answers every request with an error, and notes what it got."""

    def __init__(self, status=500):
        self.headers_seen = []
        self.agents = []
        server = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                server.headers_seen.append(self.headers.get("Authorization"))
                server.agents.append(self.headers.get("User-Agent"))
                self.send_response(status)
                self.send_header("Content-Length", "0")
                self.end_headers()

            do_GET = do_DELETE = do_POST

            def log_message(self, *args):
                pass

        super().__init__(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.serve_forever, daemon=True).start()


async def test_secrets_stay_out_of_errors_and_logs(home, tmp_path):
    remote = FailingServer()
    url = f"http://127.0.0.1:{remote.server_port}/mcp?key=SENTINEL_SECRET_GATEWAY_QUERY"
    headers = {"Authorization": "Bearer SENTINEL_SECRET_GATEWAY_HEADER"}
    write_settings(
        home,
        {
            "local": {
                "command": str(tmp_path / "no-such-server"),
                "env": {"LOCAL_TOKEN": "SENTINEL_SECRET_GATEWAY_ENV"},
            },
            "remote": {"url": url, "headers": headers},
            "remote-new": {"url": url, "headers": headers},
        },
    )
    save_tools(home, "local", [tool("local_tool")])
    save_tools(home, "remote", [tool("remote_tool")])
    log = tmp_path / "stderr.txt"

    try:
        with log.open("w") as errlog:
            async with gateway(home, errlog=errlog) as client:
                offered = await names_offered(client)
                answers = [
                    await client.call_tool("local_tool", {}),
                    await client.call_tool("remote_tool", {}),
                ]
    finally:
        remote.shutdown()

    assert offered == READ_ONLY | {"local_tool", "remote_tool"}
    assert [(a.is_error, text(a)) for a in answers] == [
        (True, "Kitden could not start local."),
        (True, "Kitden could not reach remote."),
    ]
    assert remote.headers_seen and set(remote.headers_seen) == {headers["Authorization"]}
    printed = log.read_text()
    # Each problem is one plain line on stderr.
    for line in (
        "Kitden could not reach remote-new.",
        "Kitden could not start local.",
        "Kitden could not reach remote.",
    ):
        assert f"{line}\n" in printed
    assert "SENTINEL" not in printed + json.dumps([text(a) for a in answers])


async def test_a_remote_that_turns_down_its_token_says_so(home, tmp_path):
    remote = FailingServer(401)
    url = f"http://127.0.0.1:{remote.server_port}/mcp"
    headers = {"Authorization": "Bearer SENTINEL_SECRET_REFUSED"}
    write_settings(home, {"remote": {"url": url, "headers": headers}})
    save_tools(home, "remote", [tool("remote_tool")])
    try:
        with (tmp_path / "stderr.txt").open("w") as errlog:
            async with gateway(home, errlog=errlog) as client:
                answer = await client.call_tool("remote_tool", {})
    finally:
        remote.shutdown()
    assert (answer.is_error, text(answer)) == (
        True,
        "remote turned down its access: its token is wrong or has ended.",
    )
    # The gateway names itself, as the access check does.
    assert set(remote.agents) == {"kitden"}


async def test_unreadable_projects_give_the_global_set(home, capsys):
    write_settings(home, {"echo": echo("echo")}, {"global": {"echo": {"tools": {"slow": "off"}}}})
    save_tools(home, "echo", [tool("echo"), tool("slow")])

    def unreadable():
        raise OSError("unreadable")

    server = proxy.gateway_server(home, create_server(Inventory), known=unreadable)
    async with Client(server, mode="legacy") as client:
        assert await names_offered(client) - READ_ONLY == {"echo"}
    line = "Kitden could not read the known projects; this session gets the global set of tools."
    assert f"{line}\n" in capsys.readouterr().err


async def test_upstreams_work_only_inside_async_with(home):
    upstreams = Upstreams(home, load_settings(home) | {"servers": {"echo": echo("echo")}})
    with pytest.raises(RuntimeError, match="async with"):
        await upstreams.list_tools("echo")
    with pytest.raises(RuntimeError, match="async with"):
        await upstreams.call("echo", "echo", {"text": "hi"})

    # An error in the block reaches the task group, as with any task group.
    with pytest.raises(ExceptionGroup) as raised:
        async with Upstreams(home, load_settings(home)):
            raise ValueError("in the block")
    assert raised.group_contains(ValueError)


class FakeHttpServer(ThreadingHTTPServer):
    """A streamable HTTP MCP server: it starts, answers `refuse` with its own JSON-RPC error and
    `moved` with a redirect to another address."""

    def __init__(self, moved_to):
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if "id" not in body:  # a notification
                    return self.answer(202)
                if body["method"] == "initialize":
                    version = body["params"]["protocolVersion"]
                    info = {"name": "fake", "version": "1"}
                    reply = {"protocolVersion": version, "capabilities": {}, "serverInfo": info}
                    return self.answer(200, {"result": reply}, body["id"])
                if body["method"] != "tools/call":
                    result = {"tools": []} if body["method"] == "tools/list" else {}
                    return self.answer(200, {"result": result}, body["id"])
                if body["params"]["name"] == "moved":
                    return self.answer(307, location=moved_to)
                if body["params"]["name"] == "locked":  # starts without a token, calls need one
                    return self.answer(401)
                if body["params"]["name"] == "fine":
                    content = [{"type": "text", "text": "done"}]
                    return self.answer(200, {"result": {"content": content}}, body["id"])
                error = {"code": -32602, "message": "Give the text to look for."}
                return self.answer(200, {"error": error}, body["id"])

            def do_GET(self):
                self.answer(405)

            do_DELETE = do_GET

            def answer(self, status, message=None, id=None, location=None):
                data = (
                    json.dumps({"jsonrpc": "2.0", "id": id, **message}).encode() if message else b""
                )
                self.send_response(status)
                if location:
                    self.send_header("Location", location)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        super().__init__(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.serve_forever, daemon=True).start()


async def test_a_servers_own_error_passes_but_a_transport_error_stays_plain(home):
    remote = FakeHttpServer("http://127.0.0.1:9/elsewhere?key=SENTINEL_SECRET_GATEWAY_REDIRECT")
    settings = {"servers": {"remote": {"url": f"http://127.0.0.1:{remote.server_port}/mcp"}}}
    try:
        async with Upstreams(home, settings) as upstreams:
            refused = await upstreams.call("remote", "refuse", {})
            moved = await upstreams.call("remote", "moved", {})
    finally:
        remote.shutdown()

    assert (refused.is_error, text(refused)) == (True, "Give the text to look for.")
    # The HTTP layer makes its own errors, and a refused redirect names the other address.
    assert (moved.is_error, text(moved)) == (True, "The call to remote failed.")


async def test_a_remote_that_starts_but_turns_down_a_call_needs_a_token(home):
    remote = FakeHttpServer("http://127.0.0.1:9/elsewhere")
    settings = {"servers": {"remote": {"url": f"http://127.0.0.1:{remote.server_port}/mcp"}}}
    try:
        async with Upstreams(home, settings) as upstreams:
            locked = await upstreams.call("remote", "locked", {})
            marked = load_refused(home)
            fine = await upstreams.call("remote", "fine", {})
    finally:
        remote.shutdown()

    assert (locked.is_error, text(locked)) == (
        True,
        "remote needs a token, or its token is wrong. Add it in Kitden: Gateway, remote, "
        "Add access.",
    )
    assert set(marked) == {"remote"}
    # It answered again, so the note goes.
    assert not fine.is_error and load_refused(home) == {}


async def test_a_remote_that_lists_its_tools_again_no_longer_needs_a_token(home):
    remote = FakeHttpServer("http://127.0.0.1:9/elsewhere")
    settings = {"servers": {"remote": {"url": f"http://127.0.0.1:{remote.server_port}/mcp"}}}
    mark_refused(home, "remote", True)
    try:
        async with Upstreams(home, settings) as upstreams:
            await upstreams.list_tools("remote")
    finally:
        remote.shutdown()
    assert load_refused(home) == {}


async def test_a_refused_call_beside_one_that_answers_still_says_it_needs_a_token(home):
    remote = FakeHttpServer("http://127.0.0.1:9/elsewhere")
    settings = {"servers": {"remote": {"url": f"http://127.0.0.1:{remote.server_port}/mcp"}}}
    try:
        async with Upstreams(home, settings) as upstreams:
            await upstreams.call("remote", "fine", {})  # it starts
            async with anyio.create_task_group() as group:
                answers = {}

                async def call(tool):
                    answers[tool] = await upstreams.call("remote", tool, {})

                group.start_soon(call, "locked")
                group.start_soon(call, "fine")
    finally:
        remote.shutdown()
    assert text(answers["locked"]).startswith("remote needs a token")
    assert not answers["fine"].is_error


async def test_a_call_is_counted(home):
    write_settings(home, {"echo": echo("echo")})
    save_tools(home, "echo", [tool("echo")])
    async with gateway(home) as client:
        await client.list_tools()
        await client.call_tool("echo", {"text": "hello"})
        await client.call_tool("list_projects", {})
    assert load_calls(home)["echo"]["echo"]["count"] == 1
    assert set(load_calls(home)) == {"echo"}
    assert "hello" not in (data_dir(home) / CALLS_FILE).read_text()


async def test_a_session_stamps_each_server_it_serves_once(home):
    write_settings(home, {"echo": echo("echo")})
    async with gateway(home) as client:
        await client.list_tools()
    first = load_since(home)["echo"]
    async with gateway(home) as client:
        await client.list_tools()
    assert load_since(home)["echo"] == first


async def test_a_server_known_from_the_cache_is_stamped_too(home):
    write_settings(home, {"echo": echo("echo")})
    save_tools(home, "echo", [tool("echo")])
    async with gateway(home) as client:
        await client.list_tools()
    assert set(load_since(home)) == {"echo"}


async def test_a_broken_calls_file_does_not_stop_a_call(home, tmp_path):
    write_settings(home, {"echo": echo("echo")})
    save_tools(home, "echo", [tool("echo")])
    (data_dir(home) / CALLS_FILE).mkdir()  # a folder: the write fails
    log = tmp_path / "stderr.txt"
    with log.open("w") as errlog:
        async with gateway(home, errlog=errlog) as client:
            await client.list_tools()
            answer = await client.call_tool("echo", {"text": "hello"})
    assert not answer.is_error and text(answer) == "hello"
    assert "Kitden could not count the call to echo." in log.read_text()
    assert "Kitden could not note when it began counting the calls to echo." in log.read_text()


async def test_a_plain_entry_runs_without_the_keychain(home, tmp_path):
    # No stand-in here: KITDEN_SECURITY points at nothing, so any Keychain call would fail.
    saved = tmp_path / "note.txt"
    entry = echo("echo", "--save-env", "NOTE", str(saved))
    entry["env"] = {"NOTE": "plain"}
    write_settings(home, {"echo": entry})
    save_tools(home, "echo", [tool("echo")])
    async with gateway(home) as client:
        await client.list_tools()
        answer = await client.call_tool("echo", {"text": "hello"})
    assert not answer.is_error and text(answer) == "hello"
    assert saved.read_text() == "plain"


async def test_a_reference_is_resolved_before_the_server_starts(home, tmp_path, fake_keychain):
    keychain.store("echo", "NOTE", "SENTINEL_SECRET_NOTE")
    saved = tmp_path / "note.txt"
    entry = echo("echo", "--save-env", "NOTE", str(saved))
    entry["env"] = {"NOTE": {"keychain": "echo/NOTE"}, "PLAIN": "x"}
    write_settings(home, {"echo": entry})
    save_tools(home, "echo", [tool("echo"), tool("where")])
    log = tmp_path / "stderr.txt"
    with log.open("w") as errlog:
        async with gateway(home, errlog=errlog) as client:
            await client.list_tools()
            where = json.loads(text(await client.call_tool("where", {})))
    # The server got the value from the Keychain; gateway.json holds only the reference.
    assert saved.read_text() == "SENTINEL_SECRET_NOTE"
    assert {"NOTE", "PLAIN"} <= set(where["env"])
    assert "SENTINEL" not in (data_dir(home) / SETTINGS_FILE).read_text() + log.read_text()


async def test_a_secret_argument_is_filled_in_before_the_server_starts(
    home, tmp_path, fake_keychain
):
    keychain.store("echo", "args.2", "SENTINEL_SECRET_ARG")
    entry = echo("echo")
    entry["args"].append({"keychain": "echo/args.2", "prefix": "--api-key="})
    write_settings(home, {"echo": entry})
    save_tools(home, "echo", [tool("echo"), tool("where")])
    async with gateway(home) as client:
        await client.list_tools()
        where = json.loads(text(await client.call_tool("where", {})))
    assert where["args"] == ["echo", "--api-key=SENTINEL_SECRET_ARG"]
    assert "SENTINEL" not in (data_dir(home) / SETTINGS_FILE).read_text()


async def test_a_missing_keychain_item_gives_a_plain_sentence(
    home, tmp_path, fake_keychain, capsys
):
    started = tmp_path / "started"
    entry = echo("echo", "--mark", str(started))
    entry["env"] = {"NOTE": {"keychain": "echo/NOTE"}}
    async with Upstreams(home, {"servers": {"echo": entry}}) as upstreams:
        answer = await upstreams.call("echo", "echo", {"text": "hello"})
        with pytest.raises(proxy.UpstreamError) as listed:
            await upstreams.list_tools("echo")
    line = "Kitden could not read a secret of echo from the Keychain."
    assert (answer.is_error, text(answer)) == (True, line)
    assert str(listed.value) == line
    assert not started.exists()
    # Said once for the call and once for the list, and nothing else.
    assert capsys.readouterr().err == f"{line}\n{line}\n"


@pytest.mark.parametrize("env", [None, {"LANG": "en_US.UTF-8"}])
async def test_kitden_mcp_in_a_test_never_reaches_the_real_keychain(home, env):
    # Without the stand-in, the child process gets the path that does not exist; the real
    # `security` would answer "not found" instead.
    entry = echo("echo")
    entry["env"] = {"NOTE": {"keychain": "echo/NOTE"}}
    write_settings(home, {"echo": entry})
    save_tools(home, "echo", [tool("echo")])
    async with gateway(home, env=env) as client:
        await client.list_tools()
        answer = await client.call_tool("echo", {"text": "hello"})
    assert (answer.is_error, text(answer)) == (True, "Kitden could not reach the Keychain.")


# Stored browser sign-ins (Part 3b) ---------------------------------------------------------


def stored_sign_in(items, fake, expires_at=None, refresh=True):
    """Put a sign-in for `fake` in the fake Keychain, as Apply would, and return its access
    token."""
    tokens = fake.new_tokens(refresh=refresh)
    value = {
        "tokens": tokens,
        "expires_at": expires_at,
        "client": {
            "client_id": "client-1",
            "redirect_uris": ["http://127.0.0.1:47800/sign-in/done"],
            "token_endpoint_auth_method": "none",
        },
    }
    data = json.loads(items.read_text()) if items.exists() else {}
    data["kitden signer/sign-in"] = json.dumps(value)
    items.write_text(json.dumps(data))
    return tokens


def signer_settings(fake):
    return {"servers": {"signer": {"url": fake.url, "sign_in": {"keychain": "signer/sign-in"}}}}


@pytest.fixture
def fake_sign_in():
    server = FakeOAuth()
    yield server
    server.stop()


async def test_stored_sign_in_lists_tools(home, fake_keychain, fake_sign_in):
    stored_sign_in(fake_keychain, fake_sign_in, expires_at=time.time() + 3600)
    async with Upstreams(home, signer_settings(fake_sign_in)) as upstreams:
        tools = await upstreams.list_tools("signer")
    assert [t["name"] for t in tools] == ["echo"]


async def test_expired_token_refreshes_and_saves(home, fake_keychain, fake_sign_in):
    old = stored_sign_in(fake_keychain, fake_sign_in, expires_at=time.time() - 10)
    fake_sign_in.issued.discard(old["access_token"])
    async with Upstreams(home, signer_settings(fake_sign_in)) as upstreams:
        tools = await upstreams.list_tools("signer")
    assert [t["name"] for t in tools] == ["echo"]
    assert fake_sign_in.refreshes == 1
    saved = json.loads(json.loads(fake_keychain.read_text())["kitden signer/sign-in"])
    assert saved["tokens"]["access_token"] != old["access_token"]
    assert saved["tokens"]["access_token"] in fake_sign_in.issued
    assert saved["tokens"]["refresh_token"] == old["refresh_token"]


async def test_refused_refresh_signs_out(home, fake_keychain):
    fake = FakeOAuth(refuse_refresh=True)
    try:
        old = stored_sign_in(fake_keychain, fake, expires_at=time.time() - 10)
        fake.issued.discard(old["access_token"])
        async with Upstreams(home, signer_settings(fake)) as upstreams:
            with pytest.raises(UpstreamError) as refused:
                await upstreams.list_tools("signer")
        assert str(refused.value) == "signer needs sign-in again."
    finally:
        fake.stop()


async def test_no_refresh_token_signs_out_on_401(home, fake_keychain):
    fake = FakeOAuth(no_refresh_token=True, expires_in=None)
    try:
        old = stored_sign_in(fake_keychain, fake, refresh=False)
        fake.issued.discard(old["access_token"])
        async with Upstreams(home, signer_settings(fake)) as upstreams:
            with pytest.raises(UpstreamError) as refused:
                await upstreams.list_tools("signer")
        assert str(refused.value) == "signer needs sign-in again."
    finally:
        fake.stop()


async def test_token_refreshed_elsewhere_is_picked_up(home, fake_keychain, monkeypatch):
    """Another gateway process refreshed (and so ended) the token this one loaded."""
    from kitden.local_gateway import oauth

    fake = FakeOAuth(rotate_refresh=True)
    try:
        stale = stored_sign_in(fake_keychain, fake, expires_at=time.time() - 10)
        fake.issued.discard(stale["access_token"])
        loads = []
        real = oauth.KeychainStorage.get_tokens

        async def first_load_then_elsewhere(self):
            tokens = await real(self)
            if not loads:
                # The other process: it refreshes, and its new tokens replace the item.
                fake.refresh_tokens.discard(stale["refresh_token"])
                stored_sign_in(fake_keychain, fake, expires_at=time.time() + 3600)
            loads.append(1)
            return tokens

        monkeypatch.setattr(oauth.KeychainStorage, "get_tokens", first_load_then_elsewhere)
        async with Upstreams(home, signer_settings(fake)) as upstreams:
            tools = await upstreams.list_tools("signer")
        assert [t["name"] for t in tools] == ["echo"]
        assert len(loads) == 2
    finally:
        fake.stop()


async def test_expiry_restored_on_load(fake_keychain, fake_sign_in):
    from kitden.local_gateway.oauth import StoredSignIn

    when = time.time() + 1234
    stored_sign_in(fake_keychain, fake_sign_in, expires_at=when)
    auth = StoredSignIn("signer", fake_sign_in.url, {"keychain": "signer/sign-in"})
    await auth._initialize()
    assert auth.context.token_expiry_time == when
    assert auth.context.current_tokens.access_token in fake_sign_in.issued


async def flow_sign_in(items, fake, client=None):
    """Sign in to `fake` through the browser flow and put the item in the fake Keychain, as
    Apply would, with its token already ended."""
    record = await own_app_sign_in(fake, client)
    value = json.loads(record.secret)
    fake.issued.discard(value["tokens"]["access_token"])
    value["expires_at"] = time.time() - 10
    items.write_text(json.dumps({"kitden signer/sign-in": json.dumps(value)}))


def saved_sign_in(items):
    return json.loads(json.loads(items.read_text())["kitden signer/sign-in"])


def refresh_forms(fake):
    return [form for form, _ in fake.token_requests if form.get("grant_type") == "refresh_token"]


async def test_refresh_goes_to_the_stored_token_endpoint(home, fake_keychain):
    fake = FakeOAuth(token_path="/oauth/token")
    try:
        await flow_sign_in(fake_keychain, fake)
        async with Upstreams(home, signer_settings(fake)) as upstreams:
            tools = await upstreams.list_tools("signer")
        assert [t["name"] for t in tools] == ["echo"]
        assert fake.refreshes == 1
        saved = saved_sign_in(fake_keychain)
        assert saved["tokens"]["access_token"] in fake.issued
        assert saved["metadata"]["token_endpoint"] == f"{fake.base}/oauth/token"
    finally:
        fake.stop()


async def test_own_app_refresh_sends_its_secret(home, fake_keychain):
    from kitden.local_gateway import oauth

    fake = FakeOAuth(
        no_registration=True,
        token_path="/oauth/token",
        client_secret="s3",
        auth_methods=["client_secret_post"],
    )
    try:
        await flow_sign_in(fake_keychain, fake, oauth.Client("app-1", "s3"))
        async with Upstreams(home, signer_settings(fake)) as upstreams:
            await upstreams.list_tools("signer")
        assert fake.refreshes == 1
        assert [form["client_secret"] for form in refresh_forms(fake)] == ["s3"]
    finally:
        fake.stop()


@pytest.mark.parametrize("metadata", [None, {"token_endpoint": "not a URL"}])
async def test_an_item_without_metadata_loads_as_before(
    home, fake_keychain, fake_sign_in, metadata
):
    from kitden.local_gateway.oauth import StoredSignIn

    old = stored_sign_in(fake_keychain, fake_sign_in, expires_at=time.time() - 10)
    fake_sign_in.issued.discard(old["access_token"])
    if metadata is not None:  # a broken entry is ignored the same way
        value = saved_sign_in(fake_keychain)
        value["metadata"] = metadata
        fake_keychain.write_text(json.dumps({"kitden signer/sign-in": json.dumps(value)}))
    auth = StoredSignIn("signer", fake_sign_in.url, {"keychain": "signer/sign-in"})
    await auth._initialize()
    assert auth.context.oauth_metadata is None
    async with Upstreams(home, signer_settings(fake_sign_in)) as upstreams:
        await upstreams.list_tools("signer")
    # The fake's token endpoint is `<origin>/token`, the SDK's guess without metadata.
    assert fake_sign_in.refreshes == 1


async def test_a_sign_in_that_ends_mid_session_says_so_on_the_call(
    home, fake_keychain, fake_sign_in
):
    stored_sign_in(fake_keychain, fake_sign_in, expires_at=time.time() + 3600, refresh=False)
    async with Upstreams(home, signer_settings(fake_sign_in)) as upstreams:
        await upstreams.list_tools("signer")
        fake_sign_in.issued.clear()  # the server ends the token while the gateway runs
        answer = await upstreams.call("signer", "echo", {})
    assert answer.is_error
    assert text(answer) == "signer needs sign-in again."
