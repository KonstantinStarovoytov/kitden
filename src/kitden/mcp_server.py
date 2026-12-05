"""Read-only "show my setup" MCP server (US5, contracts/mcp-tools.md, research R9).

Runs over stdio when a client starts `kitden mcp`. It answers with the same redacted model and
the same project view as the page, and it has no tools that change anything (FR-030, FR-031).
When servers are moved into the Kitden gateway, it also offers their tools (local_gateway.proxy).
"""

import os
import re
import sys
from collections.abc import Callable, Collection, Sequence
from pathlib import Path
from typing import Annotated, Any

from mcp.server import Server
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import CallToolResult, TextContent, ToolAnnotations
from pydantic import Field

from kitden import __version__
from kitden.clients.base import found_clients
from kitden.clients.claude_code import ClaudeCodeAdapter
from kitden.clients.codex import CodexAdapter
from kitden.clients.cursor import CursorAdapter
from kitden.local_gateway import proxy, resume
from kitden.local_gateway.settings import load_settings
from kitden.update import install
from kitden.views import answers
from kitden.views.answers import no_changes, no_edits, read_setup, resolve_project
from kitden.views.inventory import Inventory, build_inventory
from kitden.views.project_rows import own_rule_paths

READ_ONLY = ToolAnnotations(
    read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False
)
# The same words for project_path on every tool that takes one (Glama's TDQS asked, 2026-11-09).
ProjectPath = Annotated[
    str | None,
    Field(
        description=(
            "A folder, absolute or relative to the current folder; the current folder by "
            "default. The project is the known project that is or contains the folder. Outside "
            "any known project the answer shows the user-level setup."
        )
    ),
]
# The same words for `client` and `kind`; a value Kitden does not know is an error naming them.
# `client` names the clients found on this computer, read when the server starts.
Kind = Annotated[
    str | None,
    Field(
        description=(
            "Only this kind: mcp_server, skill, plugin, hook, marketplace or instructions."
        )
    ),
]
ABOUT = (
    "Shows which MCP servers, skills, plugins, hooks, marketplaces and instruction files "
    "(CLAUDE.md, AGENTS.md, rules, commands, agents) Claude Code, Codex and Cursor have on this "
    "computer, where each comes from, which skills the last chat cut, and problems such as "
    "duplicates. Call show_setup first, with no arguments: a short summary of what each client "
    "loads and what needs attention, which says how to ask for more. "
)


# Codex shows a model only the first 250 characters of the instructions; the sentence that names
# the held servers comes first and stays well inside them.
HOLDS_LIMIT = 160
# A server's name is text from a settings file, and the instructions speak to a model in Kitden's
# own voice: only a name that cannot read as a sentence is written there.
PLAIN_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")


def holds_line(names: Sequence[str]) -> str:
    """The sentence naming the servers the gateway holds, at most HOLDS_LIMIT characters: as many
    plain names from the front as fit, the rest as "and N more"; with none to write, just how
    many."""
    plain = [name for name in names if PLAIN_NAME.fullmatch(name)]
    plural = "s" if len(names) > 1 else ""
    for shown in range(len(plain), 0, -1):
        rest = len(names) - shown
        if rest:
            listed = f"{', '.join(plain[:shown])} and {rest} more"
        elif plural:
            listed = f"{', '.join(plain[:-1])} and {plain[-1]}"
        else:
            listed = plain[0]
        line = f"Holds the tools of the MCP server{plural} {listed}."
        if len(line) <= HOLDS_LIMIT:
            return line
    return f"Holds the tools of {len(names)} MCP server{plural}."


def server_instructions(held: Sequence[str] = ()) -> str:
    """The server's instructions. With servers in the Kitden gateway (`held`, their names), they
    start by naming them, and the same server also offers their tools."""
    if not held:
        return ABOUT + no_changes()
    return (
        holds_line(held)
        + " "
        + ABOUT
        + "Kitden's own tools (show_setup, list_findings, explain_item, list_projects) only "
        "read: they cannot change settings. "
        + no_edits()
        + " The other tools come from MCP servers moved into the Kitden gateway and do what "
        "those servers do."
    )


# Each tool answers with an object (its output schema), sent as compact JSON text.
Answer = Annotated[CallToolResult, dict[str, Any]]


def create_server(
    build: Callable[[], Inventory],
    cwd: Callable[[], str] = os.getcwd,
    instructions: str | None = None,
    ruled: Callable[[], Collection[str]] = frozenset,
    home: Path | None = None,
    found: Callable[[], list[str]] | None = None,
) -> MCPServer:
    """`home`: where the clients keep their chats, for the skill list of the last chat. `found`:
    the clients found on this computer, for the `client` argument's words; by default those of
    `build`."""
    server = MCPServer(
        name="kitden", instructions=instructions or server_instructions(), version=__version__
    )
    root = home or Path.home()
    known = ", ".join(found() if found else found_clients(build()))
    Client = Annotated[str | None, Field(description=f"Only this client: {known}.")]

    def said(make: Callable[[], dict[str, Any]]) -> CallToolResult:
        """The answer as short as it can be, or the reason it cannot be given, for the agent
        to read and correct."""
        try:
            data = answers.small(make(), root)
        except ValueError as error:
            raise ToolError(str(error)) from error
        text = TextContent(type="text", text=answers.compact_json(data))
        return CallToolResult(content=[text], structured_content=data)

    @server.tool(
        annotations=READ_ONLY,
        description=(
            "Show what each AI coding client loads for a project: MCP servers, skills, plugins, "
            "hooks, marketplaces and instruction files. Start here: with no client and no kind "
            "it returns a short summary, how many items of each kind each client loads and what "
            "needs attention (a skill list the last chat cut, a file Kitden could not read, a "
            "duplicate). With client or kind it returns those items with source, scope and "
            "on/off state. It does not compare the copies of one name: when the request names "
            "one item, use explain_item; list_findings lists the problems. " + no_changes()
        ),
    )
    def show_setup(
        project_path: ProjectPath = None,
        client: Client = None,  # pyright: ignore[reportInvalidTypeForm] (made per home)
        kind: Kind = None,
    ) -> Answer:
        folder = project_path or cwd()
        return said(lambda: answers.setup_answer(build(), folder, client, kind, home))

    @server.tool(
        annotations=READ_ONLY,
        description=(
            "List problems for a project. First, as on the page: the skills the last chat cut "
            "or showed by name only, and why, with the fix the page offers; files Kitden could "
            "not read. Then duplicates, items loaded from another client's folder, the same name "
            "from another source, overrides, unknown states, untested versions, and MCP servers "
            "that bypass the gateway. With no client and no kind it returns a short summary; "
            "with client or kind every finding about it, each naming its clients. show_setup "
            "lists everything that loads, and explain_item follows one name. " + no_changes()
        ),
    )
    def list_findings(
        project_path: ProjectPath = None,
        client: Client = None,  # pyright: ignore[reportInvalidTypeForm] (made per home)
        kind: Kind = None,
    ) -> Answer:
        folder = project_path or cwd()
        return said(lambda: answers.findings_answer(build(), folder, client, kind, home))

    @server.tool(
        annotations=READ_ONLY,
        description=(
            "Show every definition of one named item (for example the skill pdf or the MCP "
            "server github) across clients and scopes, which one loads in the project, and why. "
            "Use it whenever the request names one item, even if it asks to show every "
            "definition; show_setup lists all items. Returns each definition with its client, "
            "scope, source file, whether it loads, and for a skill the switch the page offers "
            "(On, Name only, Off). " + no_changes()
        ),
    )
    def explain_item(
        name: Annotated[
            str, Field(description="The item name as the clients show it, for example pdf.")
        ],
        kind: Kind = None,
        project_path: ProjectPath = None,
    ) -> Answer:
        folder = project_path or cwd()
        return said(lambda: answers.item_answer(build(), folder, name, kind))

    @server.tool(
        annotations=READ_ONLY,
        description=(
            "List each project once, with the clients that know it and whether its folder "
            "exists: a git worktree is part of its main checkout, and a folder that is gone is "
            "left out unless it still holds a setting. Use it to find a project_path for "
            "show_setup, list_findings and explain_item. " + no_changes()
        ),
    )
    def list_projects() -> Answer:
        return said(lambda: answers.projects_answer(build(), ruled()))

    return server


def run(home: Path | None = None, read_only: bool = False) -> None:
    """Serve over stdio until the client closes the connection.

    With servers moved into the Kitden gateway, the same server also offers their tools. With
    `read_only` it offers only its own tools. After an update
    from the page it moves to the new version in the same process (local_gateway.resume).
    """
    # A wrong argument's error, without the link to pydantic's pages that ends it. Pydantic reads
    # this once, before its first validation error.
    os.environ.setdefault("PYDANTIC_ERRORS_INCLUDE_URL", "0")
    root = home or Path.home()
    held = {} if read_only else load_settings(root)["servers"]

    def make() -> MCPServer:
        return create_server(
            lambda: read_setup(root),
            instructions=server_instructions(tuple(held)),
            ruled=lambda: own_rule_paths(load_settings(root)),
            home=root,
            # A quick read: the start does not wait for a slow client answer (codex plugin list).
            found=lambda: found_clients(build_inventory(root, quick=True)),
        )

    # Only a uv tool or Homebrew install is updated in place, so only such a gateway watches
    # for updates. One that an update started again goes on with the agent's session.
    watch = install.detect() is not None
    if (watch or resume.RESUME in os.environ) and resume.stdin_can_wait():

        def make_low_level() -> Server:
            if held:
                return proxy.gateway_server(root, make(), lambda: known_projects(root))
            # MCPServer.run() serves this low-level server (mcp 2.3.0, checked 2026-11-11).
            return make()._lowlevel_server

        resume.serve_stdio(make_low_level, root, sys.argv[1:], watch)
        return
    server = make()
    if not held:
        server.run()
        return
    proxy.run(root, server, lambda: known_projects(root))


def known_projects(home: Path) -> list[str]:
    """The project folders the clients know, read from their files: no client command runs."""

    def no_version() -> None:
        return None

    adapters = [
        ClaudeCodeAdapter(home, read_version=no_version),
        CodexAdapter(home, read_version=no_version),
        CursorAdapter(home, read_version=no_version),
    ]
    return [p.path for p in build_inventory(home, adapters, apps=[]).projects]


__all__ = ["create_server", "resolve_project", "run", "server_instructions"]
