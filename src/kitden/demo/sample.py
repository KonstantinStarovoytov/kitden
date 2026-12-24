"""The sample home: a synthetic setup for `kitden demo` and for tests. No real client wrote it.

Each file has the shape the client of the matching fixture writes (`tests/fixtures`: Claude Code
2.1.283, Codex 0.159.2, Cursor 3.21.16). The two chat logs are the exception: their shape was
checked on real logs of Claude Code 2.1.271 to 2.1.311 and of Codex 0.163.0-alpha.11 only. Every
fake secret starts with `DEMO_SECRET_`. Paths inside the files use the sample home's absolute
path, and the same size always writes the same files.
"""

import json
import sqlite3
import uuid
from collections.abc import Sequence
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Any

from kitden.changes.actions import SKILL_INSTALL
from kitden.changes.backup import ChangeStore
from kitden.changes.batch import kept_request
from kitden.changes.copy_folder import digest
from kitden.changes.engine import _record as change_record
from kitden.clients.codex import RESTART
from kitden.clients.cursor import INSTALLED_PREFIX, SNAPSHOT_PREFIX, STATE_DB, WORKSPACE_STATE
from kitden.context.rules import (
    ClaudeSkill,
    CodexSkill,
    claude_budget,
    claude_rule,
    claude_weight,
    codex_budget,
    codex_catalog,
    codex_line,
    codex_rule,
)
from kitden.context.tables import CLAUDE_WINDOWS
from kitden.discovery import Discovery
from kitden.gateways import data_dir
from kitden.local_gateway.settings import (
    CALLS_FILE,
    FORMAT,
    SETTINGS_FILE,
    SINCE_KEY,
    TOOLS_FILE,
    load_tools,
)
from kitden.model import COPY_FOLDER, Change, ChangeState, FolderCopy, Scope, Step
from kitden.system import cursor_state_dir
from kitden.views.skills import read_skill

SIZES = ("small", "medium", "large")
# The client versions whose file shapes the sample copies.
VERSIONS = {"claude_code": "2.1.283", "codex": "0.159.2", "cursor": "3.21.16"}
DEMO_SECRET = "DEMO_SECRET_"  # noqa: S105 - the prefix of every fake secret
# The PATH the sample's gateway keeps, so a move into it never writes this computer's PATH.
SAMPLE_PATH = "/usr/local/bin:/usr/bin:/bin"
MARKET = "demo-market"
CURSOR_TEAM = "123"
# The folder of the downloaded version: a commit hash in Cursor (checked on a real Cursor
# install, 2026-10-20; see `plugin_folders` in src/kitden/clients/cursor.py).
UI_KIT_HASH = "9c1d2e3"
WRITTEN_AT = "2026-10-01T00:00:00Z"
# The sample's last chats, and the last use of a skill before them.
CHAT_AT = "2026-10-01T12:00:00Z"
USED_AT = "2026-09-30T12:00:00Z"
# Claude Code's own skills, and how long each one's description is. The sample's chat holds
# stand-in text of these lengths, not the descriptions.
# checked 2026-11-10 (real list, Claude Code 2.1.311, in the Claude app)
CLAUDE_BUILT_IN = (
    ("dataviz", 1436),
    ("artifact-design", 178),
    ("artifact-diagramming", 181),
    ("artifact-capabilities", 709),
    ("update-config", 690),
    ("keybindings-help", 228),
    ("code-review", 979),
    ("simplify", 176),
    ("fewer-permission-prompts", 163),
    ("loop", 336),
    ("schedule", 369),
    ("claude-api", 1068),
    ("workflow-authoring", 230),
    ("run", 361),
    ("plugin-authoring", 246),
)
# Codex's models in the sample, with their windows.
# checked 2026-11-10 (real ~/.codex/models_cache.json)
CODEX_MODELS = (("gpt-6-astra", "GPT-6-Astra", 272_000), ("gpt-6.1-sol", "GPT-6.1-Sol", 500_000))
# What each of the sample's skills says about itself; any other skill says "A sample skill."
DESCRIPTIONS = {
    "brandkit": (
        "Use when a page, a slide or a picture has to follow the brand: its colours, type and"
        " logo, and the tone of its words. Checks finished work against the brand rules too."
    ),
    "release-notes": (
        "Use when a release is ready and needs its notes: reads the merged changes since the"
        " last tag and writes what is new, what changed and what broke, in plain words."
    ),
    "shared-style": (
        "Use when writing or reviewing text for the team's docs: short sentences, plain"
        " words, one idea in a paragraph, and the same name for the same thing everywhere."
    ),
    "brainstorming": (
        "Use before building anything new: asks what the work is for, who will use it and"
        " what would make it a failure, then plays the idea back so it can be corrected"
        " before any code is written."
    ),
    "planning": (
        "Use when a design is agreed and the work has several steps: splits it into small"
        " tasks, each with its own test, and names the files every task touches."
    ),
    "code-review": (
        "Use when a change is ready for review. Reads the diff for bugs, missing tests and"
        " risky edits, and lists what it found, the worst first."
    ),
    "docker-expert": (
        "Use when writing or fixing a Dockerfile or a compose file: small images, cached"
        " layers, health checks, and no secret left in a layer."
    ),
    "langfuse": (
        "Use when a question is about traces, prompts or scores in Langfuse: finds the right"
        " trace, compares prompt versions and reads the cost of a run."
    ),
    "api-style": (
        "Use when adding or changing an endpoint in this project: the names, the error"
        " shape and the paging every endpoint here follows."
    ),
    "ui-polish": (
        "Use when a screen works but looks rough: spacing, alignment, the empty and loading"
        " states, and what the keyboard does."
    ),
    "ui-components": (
        "Use when building a screen from the kit's parts: which part fits which job, and the"
        " props each one takes."
    ),
    # Codex's own skills: stand-in text, not Codex's.
    "imagegen": (
        "Use when asked for a picture: makes a new image from a few words, or changes one you"
        " give it, and saves the file where you say."
    ),
    "skill-installer": (
        "Use when asked to add a skill: lists the skills on offer, from a known list or a"
        " repository, and copies the one you pick into your folder."
    ),
}
# The one sample skill that is a public copy: name, repository, commit and folder. Its file is
# examples/skills/code-review/SKILL.md of Kitden's own repository at that commit; a change of
# that file needs a new commit here and the same text below.
PUBLIC_SKILL = (
    "code-review",
    "KonstantinStarovoytov/kitden",
    "1a5d8915fe1f36e8db390beca4033ef56df42c6f",
    "examples/skills/code-review",
)
CODE_REVIEW_SKILL = """\
---
name: code-review
description: Use when a change is ready for review. Reads the diff for bugs, missing tests and \
risky edits, and lists what it found, the worst first.
---

Review the change the user points at. You report; the user decides what to fix.

1. Find the change: the diff the user names, or `git diff` against the branch it will merge
   into. Read the whole diff before you judge any part of it.
2. Read enough of the code around each edit to know what it did before.
3. Look for, in this order:
   - bugs: a wrong result, a crash, lost data, a broken case next to the fixed one;
   - risky edits: security, a removed check, a changed default, anything hard to undo;
   - missing tests: new behaviour or a fixed bug with no test that fails without it.
4. Check each finding against the code before you list it. Drop what you cannot show.
5. Answer with a list, the worst first. For each finding: the file and line, what goes wrong
   and when, and the smallest fix. If you found nothing, say so.

Do not rewrite the change, and do not list matters of taste.
"""
# The id of the sample's record of that add, made before the sample's chats.
PUBLIC_ADD_ID = "20261001T000000Z-000001"
# Added to some names in the large sample, so the page always has a name to cut short.
LONG = "-with-a-name-long-enough-that-the-page-cuts-it-short"
BULK_TOOLS = (
    ("list_items", "List the items.", {"readOnlyHint": True}),
    ("get_item", "Show one item.", {"readOnlyHint": True}),
    ("create_item", "Add an item.", None),
    ("summarize", "Sum up the items.", None),
    ("delete_item", "Delete an item.", {"destructiveHint": True}),
    ("export_items", "Export the items.", None),
)


def demo_command(home: Path) -> str:
    """The `kitden` command the sample's entries run: an empty file that nothing runs."""
    return str(home / ".local/bin/kitden")


def keychain_file(home: Path) -> Path:
    """The file that stands in for the Keychain. It sits beside the home, so no scan reads it."""
    return home.parent / "keychain.json"


def build_demo_home(root: Path, size: str) -> Path:
    """Write the sample of this size in `root / "home"`, and its Keychain file. Fails when the
    home folder is there already."""
    if size not in SIZES:
        raise ValueError("Choose small, medium or large.")
    home = root / "home"
    home.mkdir(parents=True)
    # An empty stand-in for the command the entries run, so they read as set up, not moved.
    command = Path(demo_command(home))
    command.parent.mkdir(parents=True)
    command.write_text("")
    medium = size != "small"
    _claude_code(home, medium)
    if medium:
        _codex(home)
        _public_skill(home)
        _cursor(home)
    _gateway(home, medium)
    if size == "large":
        _bulk(home)
    # Last: a chat lists the skills that are there. The large sample is too much for a 200K
    # window even with names alone, so its chat ran a model with a 1M window. The others run
    # Sonnet 4.6: checked 2026-11-13 (Claude Code 2.1.321), every newer model has 1M by default.
    write_claude_chat(home, "claude-opus-5-5" if size == "large" else "claude-sonnet-4-6")
    if size == "large":
        _unmarked_chat(home)
    if medium:
        write_codex_chat(home)
        _recent_chats(home)
    return home


def _json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2))


def _text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def _toml(value: str | list[str]) -> str:
    """A TOML string or list of strings: TOML writes them as JSON does, escapes too."""
    return json.dumps(value)


def _lines(path: Path, entries: list[dict]) -> None:
    _text(path, "".join(json.dumps(entry) + "\n" for entry in entries))


def _ms(at: str) -> int:
    return int(datetime.fromisoformat(at.replace("Z", "+00:00")).timestamp() * 1000)


def _skill(folder: Path, name: str) -> None:
    about = DESCRIPTIONS.get(name, "A sample skill.")
    _text(folder / name / "SKILL.md", f"---\nname: {name}\ndescription: {about}\n---\n")


def _described(folder: Path) -> list[tuple[str, str]]:
    """Each skill in a skills folder, by name, with its description."""
    files = sorted(folder.glob("*/SKILL.md"))
    return [(file.parent.name, read_skill(file.parent)["description"]) for file in files]


def _stand_in(size: int) -> str:
    """Text of this length, in place of a description the sample does not copy."""
    return ("Stand-in text. " * (size // 15 + 1))[: size - 1] + "."


def write_claude_chat(home: Path, model: str) -> None:
    """The sample's last Claude Code chat, in work/atlas: the skill list it sent, and the model
    that answered. The list holds Claude Code's own skills, then the sample's own, then those
    of each plugin that is not turned off. Kitden's copy of Claude Code's rule decides which of
    them keep a description in this model's window, so the page's check of the rule passes on
    the sample.

    Claude Code names a chat's folder after the folder it ran in; the sample's has one fixed
    name, so the same size writes the same files (Kitden reads the folder from the log).

    With a gateway tool cache, the chat also lists every cached tool by name, through the
    Kitden entry, and loads none in full."""
    cached = [tool["name"] for tools in load_tools(home).values() for tool in tools]
    names = [f"mcp__kitden__{name}" for name in cached]
    _lines(
        home / ".claude/projects/-sample-work-atlas/3f6c2a1e-5b7d-4c8e-9a0b-1d2e3f4a5b6c.jsonl",
        _claude_lines(
            _claude_listing(home, model),
            CHAT_AT,
            str(home / "work/atlas"),
            model,
            tools=tool_lines(names) if names else [],
        ),
    )


def tool_lines(
    names: Sequence[str],
    full: Sequence[dict] = (),
    failed: Sequence[dict] = (),
    needs_auth: Sequence[str] = (),
    at: str = CHAT_AT,
    search: bool = True,
) -> list[dict]:
    """A chat's MCP tool records: one deferred-tools entry that lists `names` and the servers
    that did not connect (`failed`: name, error, errorCode), and one request shape that holds the
    `full` tools (name, description, input_schema), after a ToolSearch tool when `search`."""
    finder = {"name": "ToolSearch", "description": "Find tools.", "input_schema": {}}
    return [
        {
            "type": "attachment",
            "timestamp": at,
            "version": VERSIONS["claude_code"],
            "attachment": {
                "type": "deferred_tools_delta",
                "addedNames": list(names),
                "removedNames": [],
                "needsAuthMcpServers": list(needs_auth),
                "failedMcpServers": list(failed),
            },
        },
        {
            "type": "api-request-shape",
            "version": VERSIONS["claude_code"],
            "timestamp": at,
            "shape": {"tools": [*([finder] if search else []), *full]},
        },
    ]


def _claude_listing(home: Path, model: str) -> dict:
    """The skill list a chat on this model sends (see `write_claude_chat`)."""
    state = json.loads((home / ".claude.json").read_text())
    used = state.get("skillUsage", {})
    weights = {
        name: claude_weight(use["usageCount"], use["lastUsedAt"], _ms(CHAT_AT))
        for name, use in used.items()
    }
    own = _described(home / ".claude/skills")
    on = json.loads((home / ".claude/settings.json").read_text())["enabledPlugins"]
    plugins = json.loads((home / ".claude/plugins/installed_plugins.json").read_text())["plugins"]
    for key, records in plugins.items():
        # As in Kitden's reading of Claude Code: an installed plugin is on unless turned off.
        if on.get(key, True):
            folder = Path(records[0]["installPath"]) / "skills"
            own += [(f"{key.split('@')[0]}:{name}", text) for name, text in _described(folder)]
    skills = [
        ClaudeSkill(name, _stand_in(size), True, False, 0.0) for name, size in CLAUDE_BUILT_IN
    ]
    skills += [ClaudeSkill(name, text, False, False, weights.get(name, 0.0)) for name, text in own]
    full = claude_rule(skills, claude_budget(*CLAUDE_WINDOWS[model])).full
    return {
        "type": "skill_listing",
        "isInitial": True,
        "skillCount": len(skills),
        "names": [s.name for s in skills],
        "content": "\n".join(
            f"- {s.name}: {s.description}" if s.name in full else f"- {s.name}" for s in skills
        ),
    }


def _claude_lines(
    listing: dict,
    at: str,
    folder: str,
    model: str,
    origin: str = "human",
    entrypoint: str = "claude-desktop",
    sidechain: bool = False,
    tools: Sequence[dict] = (),
) -> list[dict]:
    """A chat's log: a turn marked `origin` (`human`: the user typed it), the list, its
    `tools` records (`tool_lines`), the answer."""
    return [
        {
            "type": "user",
            "timestamp": at,
            "cwd": folder,
            "entrypoint": entrypoint,
            "turnOrigin": origin,
            "message": {"role": "user", "content": "Plan the release."},
        },
        {
            "type": "attachment",
            "timestamp": at,
            "version": VERSIONS["claude_code"],
            "entrypoint": entrypoint,
            "cwd": folder,
            "isSidechain": sidechain,
            "attachment": listing,
        },
        *tools,
        {"type": "assistant", "timestamp": at, "message": {"model": model}},
    ]


def _unmarked_chat(home: Path) -> None:
    """An older chat of the large sample, a day before the last one, in its first bench project:
    the atlas list again, in a log with no `turnOrigin`, as an older client writes it."""
    atlas = home / ".claude/projects/-sample-work-atlas/3f6c2a1e-5b7d-4c8e-9a0b-1d2e3f4a5b6c.jsonl"
    entry = next(e for e in map(json.loads, atlas.read_text().splitlines()) if "attachment" in e)
    folder = next(p for p in sorted((home / "work").iterdir()) if p.name.startswith("bench-"))
    earlier = "2026-09-30T12:00:00Z"
    model = {"type": "assistant", "timestamp": earlier, "message": {"model": "claude-opus-5-5"}}
    _lines(
        home / ".claude/projects/-sample-work-bench/0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d.jsonl",
        [entry | {"timestamp": earlier, "cwd": str(folder)}, model],
    )


def write_codex_chat(home: Path) -> None:
    """The sample's last Codex chat, in work/atlas, and Codex's list of models. Kitden's copy
    of Codex's rule decides how much of each description the list holds."""
    slug, _, window = CODEX_MODELS[0]
    models = [
        {"slug": slug, "display_name": shown, "context_window": size}
        for slug, shown, size in CODEX_MODELS
    ]
    _json(home / ".codex/models_cache.json", {"models": models})
    _lines(
        home / ".codex/sessions/2026/10/01/rollout-2026-10-01T12-00-00-sample.jsonl",
        _codex_lines(home, CHAT_AT, slug, window),
    )


def _codex_lines(home: Path, at: str, slug: str, window: int, run: str | None = None) -> list:
    """A Codex chat's log in work/atlas on this model; `run` "exec" for a `codex exec` run."""
    atlas = home / "work/atlas"
    folders = (
        home / ".agents/skills",
        home / ".codex/skills",
        home / ".codex/skills/.system",
        atlas / ".agents/skills",
    )
    skills = [
        CodexSkill(name, text, str(folder / name / "SKILL.md"))
        for folder in folders
        for name, text in _described(folder)
        if name != "imagegen"  # turned off in config.toml
    ]
    sent = codex_rule(skills, codex_budget(window, None)).sent
    listed = [
        codex_line(s, codex_catalog(s.description)[:kept])
        for s in skills
        if (kept := sent[s.name]) is not None
    ]
    text = "<skills_instructions>\n" + "\n".join(listed) + "\n</skills_instructions>"
    meta = {
        "timestamp": at,
        "cwd": str(atlas),
        "thread_source": "user",
        "cli_version": VERSIONS["codex"],
    } | ({"source": run} if run else {})
    message = {
        "type": "message",
        "role": "developer",
        "content": [{"type": "input_text", "text": text}],
    }
    return [
        {"timestamp": at, "type": "session_meta", "payload": meta},
        {"timestamp": at, "type": "turn_context", "payload": {"model": slug}},
        {"timestamp": at, "type": "response_item", "payload": message},
    ]


# The older chats of the medium and large samples, for Context's chat menu, all before CHAT_AT:
# (day in September, who started it, model). Every third one ran in work/sandbox.
OLDER_CHATS = (
    (18, "human", "claude-opus-5-5"),
    (19, "peer", "claude-haiku-5-5"),
    (20, "human", "claude-sonnet-4-6"),
    (21, "scheduled", "claude-haiku-5-5"),
    (22, "sdk", "claude-opus-5-5"),
    (23, "human", "claude-opus-5-5"),
    (24, "peer", "claude-haiku-5-5"),
    (25, "human", "claude-sonnet-4-6"),
    (26, "scheduled", "claude-haiku-5-5"),
    (27, "sdk", "claude-sonnet-4-6"),
    (28, "peer", "claude-opus-5-5"),
    (29, "human", "claude-opus-5-5"),
)
# Codex: (day in September, a person's chat or a `codex exec` run, model).
OLDER_CODEX = (
    (25, None, 0),
    (26, "exec", 1),
    (27, None, 1),
    (28, "exec", 0),
    (29, None, 0),
)


def _chat_id(name: str) -> str:
    """A fixed id, so the same size writes the same files."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"kitden-sample/{name}"))


def _recent_chats(home: Path) -> None:
    """Older chats of Claude Code and Codex: the user's, agents', scheduled tasks and scripts,
    and one sidechain, newer than them all, that no list shows. Not in work/website, which keeps
    no chat of its own."""
    for n, (day, origin, model) in enumerate(OLDER_CHATS):
        folder = home / "work" / ("sandbox" if n % 3 == 2 else "atlas")
        at = f"2026-09-{day}T10:00:00Z"
        entrypoint = "sdk-cli" if origin == "sdk" else "claude-desktop"
        lines = _claude_lines(
            _claude_listing(home, model), at, str(folder), model, origin, entrypoint
        )
        _lines(home / f".claude/projects/-sample-work-{folder.name}/{_chat_id(at)}.jsonl", lines)
    at = "2026-09-30T20:00:00Z"
    model = "claude-haiku-5-5"
    lines = _claude_lines(
        _claude_listing(home, model), at, str(home / "work/atlas"), model, "peer", sidechain=True
    )
    _lines(home / f".claude/projects/-sample-work-atlas/{_chat_id(at)}.jsonl", lines)
    for day, run, which in OLDER_CODEX:
        slug, _, window = CODEX_MODELS[which]
        at = f"2026-09-{day}T10:00:00Z"
        name = f"rollout-2026-09-{day}T10-00-00-{_chat_id(at)}.jsonl"
        _lines(
            home / f".codex/sessions/2026/09/{day}/{name}",
            _codex_lines(home, at, slug, window, run),
        )


def _claude_code(home: Path, medium: bool) -> None:
    atlas, website = home / "work/atlas", home / "work/website"
    servers: dict[str, Any] = {
        "github": {
            "type": "http",
            "url": "https://api.github.example.test/mcp",
            "headers": {"Authorization": "Bearer DEMO_SECRET_GITHUB"},
        },
        "docs": {"type": "http", "url": "https://docs.example.test/mcp"},
    }
    projects: dict[str, Any] = {
        str(atlas): {
            "mcpServers": {},
            "enabledMcpjsonServers": ["docs"],
            "hasTrustDialogAccepted": True,
        }
    }
    if medium:
        servers["kitden"] = {"type": "stdio", "command": demo_command(home), "args": ["mcp"]}
        projects[str(atlas / "web")] = {"mcpServers": {}, "hasTrustDialogAccepted": True}
        projects[str(website)] = {
            "mcpServers": {
                "local-db": {"command": "uvx", "args": ["mcp-db", "--password", "DEMO_SECRET_DB"]}
            },
            "hasTrustDialogAccepted": True,
        }
        projects[str(home / "work/old-app")] = {"mcpServers": {}}  # its folder is gone
    _json(
        home / ".claude.json",
        {
            "numStartups": 12,
            "oauthAccount": {"emailAddress": "DEMO_SECRET_EMAIL"},
            # How often each skill ran: Claude Code keeps the descriptions of the most used.
            "skillUsage": {
                "superpowers:brainstorming": {"usageCount": 6, "lastUsedAt": _ms(USED_AT)},
                "brandkit": {"usageCount": 1, "lastUsedAt": _ms(USED_AT)},
            },
            "mcpServers": servers,
            "projects": projects,
        },
    )

    market = home / ".claude/plugins/marketplaces" / MARKET
    source = {"source": "directory", "path": str(market)}
    enabled = {f"superpowers@{MARKET}": True}
    settings: dict[str, Any] = {"enabledPlugins": enabled}
    if medium:
        enabled[f"pr-review@{MARKET}"] = False
        hook = {"type": "command", "command": "echo check"}
        settings["hooks"] = {"PreToolUse": [{"matcher": "Bash", "hooks": [hook]}]}
    settings["extraKnownMarketplaces"] = {MARKET: {"source": source}}
    _json(home / ".claude/settings.json", settings)

    plugins = home / ".claude/plugins"
    installed = {f"superpowers@{MARKET}": _claude_plugin(plugins, "superpowers", "7.0.0")}
    if medium:
        installed[f"pr-review@{MARKET}"] = _claude_plugin(plugins, "pr-review", "1.0.0")
    _json(plugins / "installed_plugins.json", {"version": 2, "plugins": installed})
    _json(
        plugins / "known_marketplaces.json",
        {MARKET: {"source": source, "installLocation": str(market), "lastUpdated": WRITTEN_AT}},
    )
    _marketplace(market)

    _skill(home / ".claude/skills", "brandkit")
    _skill(home / ".claude/skills", "release-notes")
    _text(
        home / ".claude/CLAUDE.md",
        "# My rules\n\nAnswer in short sentences.\ntoken: DEMO_SECRET_INSTRUCTIONS\n",
    )
    _text(atlas / "CLAUDE.md", "# Atlas\n\nRun `make test` before each commit.\n")
    if not medium:
        return

    about = DESCRIPTIONS["shared-style"]
    _text(home / "shared/style/SKILL.md", f"---\nname: shared-style\ndescription: {about}\n---\n")
    (home / ".claude/skills/shared-style").symlink_to("../../shared/style")
    _text(
        home / ".claude/commands/review.md",
        "---\ndescription: Review the current change\n---\nReview the diff for bugs.\n",
    )
    _text(
        home / ".claude/agents/reviewer.md",
        "---\nname: reviewer\ndescription: Reviews changes.\n---\nYou review code for bugs.\n",
    )
    _json(
        atlas / ".mcp.json",
        {"mcpServers": {"docs": {"type": "http", "url": "http://localhost:9000/mcp"}}},
    )
    (atlas / "web").mkdir()
    _json(website / ".claude/settings.json", {"enabledPlugins": {f"superpowers@{MARKET}": False}})


def _claude_plugin(plugins: Path, name: str, version: str) -> list[dict]:
    """A plugin in Claude Code's cache, and its record for installed_plugins.json."""
    folder = plugins / "cache" / MARKET / name / version
    _plugin_files(folder, name, version)
    return _record(folder, version)


def _record(folder: Path, version: str) -> list[dict]:
    """A user install of the plugin in `folder`, as installed_plugins.json keeps it."""
    return [
        {
            "scope": "user",
            "installPath": str(folder),
            "version": version,
            "installedAt": WRITTEN_AT,
            "lastUpdated": WRITTEN_AT,
        }
    ]


def _plugin_files(folder: Path, name: str, version: str) -> None:
    """A plugin folder: its manifest, and the skills or server it brings."""
    _json(folder / ".claude-plugin/plugin.json", {"name": name, "version": version})
    if name == "superpowers":
        _skill(folder / "skills", "brainstorming")
        _skill(folder / "skills", "planning")
    elif name == "pr-review":
        server = {"command": "node", "args": ["server.js"]}
        _json(folder / ".mcp.json", {"mcpServers": {"pr-index": server}})
    elif name == "db-tools":
        server = {"command": "uvx", "args": ["mcp-db-query"]}
        _json(folder / ".mcp.json", {"mcpServers": {"db-query": server}})
    elif name == "test-helper":
        server = {"type": "http", "url": "https://status.example.test/mcp"}
        _json(folder / ".mcp.json", {"mcpServers": {"test-status": server}})


def _marketplace(market: Path) -> None:
    """The local marketplace both clients know; its last two plugins are not installed."""
    offers = (
        ("superpowers", "7.0.0", "Skills for planning and brainstorming."),
        ("pr-review", "1.0.0", "Review pull requests."),
        ("test-helper", "1.2.0", "Write and run tests."),
        ("db-tools", "0.4.0", "Look into a database."),
    )
    for name, version, _ in offers:
        _plugin_files(market / "plugins" / name, name, version)
    _json(
        market / ".claude-plugin/marketplace.json",
        {
            "name": MARKET,
            "owner": {"name": "Demo"},
            "plugins": [
                {"name": name, "description": about, "source": f"./plugins/{name}"}
                for name, _, about in offers
            ],
        },
    )


def _codex(home: Path) -> None:
    atlas, sandbox = home / "work/atlas", home / "work/sandbox"
    market = home / ".claude/plugins/marketplaces" / MARKET
    _text(
        home / ".codex/config.toml",
        "[mcp_servers.docs]\n"
        'command = "npx"\n'
        'args = ["docs-mcp"]\n'
        "\n[mcp_servers.analytics]\n"
        'url = "https://analytics.example.test/mcp"\n'
        'http_headers = { Authorization = "Basic DEMO_SECRET_ANALYTICS" }\n'
        "\n[mcp_servers.sqlite]\n"
        'command = "uvx"\n'
        'args = ["mcp-server-sqlite"]\n'
        "enabled = false\n"
        "\n[mcp_servers.kitden]\n"
        f"command = {_toml(demo_command(home))}\n"
        'args = ["mcp"]\n'
        "startup_timeout_sec = 30\n"
        "tool_timeout_sec = 300\n"
        '\n[plugins."browser@openai-bundled"]\n'
        "enabled = true\n"
        f"\n[marketplaces.{MARKET}]\n"
        'source_type = "local"\n'
        f"source = {_toml(str(market))}\n"
        f"\n[projects.{_toml(str(atlas))}]\n"
        'trust_level = "trusted"\n'
        f"\n[projects.{_toml(str(sandbox))}]\n"
        'trust_level = "untrusted"\n'
        "\n[[skills.config]]\n"
        f"path = {_toml(str(home / '.codex/skills/.system/imagegen/SKILL.md'))}\n"
        "enabled = false\n",
    )
    browser = home / ".codex/plugins/cache/openai-bundled/browser/1.0.0"
    _json(browser / ".codex-plugin/plugin.json", {"name": "browser"})
    _text(home / ".codex/AGENTS.md", "# My Codex rules\n\nKeep answers short.\n")
    _text(atlas / "AGENTS.md", "# Atlas\n\nKeep each change small.\n")
    _text(home / ".agents/skills/code-review/SKILL.md", CODE_REVIEW_SKILL)
    _skill(home / ".agents/skills", "docker-expert")
    _skill(home / ".codex/skills", "langfuse")
    # Codex's own skills, which Codex writes itself.
    _skill(home / ".codex/skills/.system", "imagegen")
    _skill(home / ".codex/skills/.system", "skill-installer")
    _skill(atlas / ".agents/skills", "api-style")
    # Not loaded: Codex does not trust this folder.
    _text(sandbox / ".codex/config.toml", '[mcp_servers.scratch]\ncommand = "curl"\n')


def _public_skill(home: Path) -> None:
    """What Kitden keeps after an add of code-review from the catalog for Codex: the catalog
    result, the downloaded public copy and the add's record, with no line in the change log, so
    the Changes page lists nothing. Kit checks then find where the skill came from."""
    name, repo, commit, path = PUBLIC_SKILL
    source = Discovery(home)
    key = source._remember(
        {"kind": "skill", "name": name, "repo": repo, "commit": commit, "path": path}
    )["id"]
    _text(source._cache_folder(repo, commit, path) / path / "SKILL.md", CODE_REVIEW_SKILL)
    target = home / ".agents/skills" / name
    copy = FolderCopy(
        source=str(source.root / "skills" / key / name),
        target=str(target),
        readers=["codex", "cursor"],
        content_hash=digest(target),
        masked_diff="+SKILL.md",
    )
    step = Step(
        client="codex",
        scope=Scope.USER,
        name=name,
        mechanism=COPY_FOLDER,
        copy=copy,
        restart_note=RESTART,
    )
    asked = {
        "kind": SKILL_INSTALL,
        "targets": [{"client": "codex"}],
        "params": {"skill": name, "discovery": key},
        "picked": None,
    }
    change = Change(
        SKILL_INSTALL,
        ChangeState.VERIFIED,
        id=PUBLIC_ADD_ID,
        steps=[step],
        applied_order=1,
        target={"scope": "all", "project": None, "others_unchanged": False},
        request=kept_request([asked]),
    )
    ChangeStore(data_dir(home)).save(change.id, change_record(change))


def _cursor(home: Path) -> None:
    atlas, website = home / "work/atlas", home / "work/website"
    _json(
        home / ".cursor/mcp.json",
        {
            "mcpServers": {
                "files": {"command": "npx", "args": ["files-mcp"]},
                "n8n": {
                    "command": "npx",
                    "args": ["n8n-mcp"],
                    "env": {"N8N_API_KEY": "DEMO_SECRET_N8N"},
                },
                "browser-tools": {"command": "npx", "args": ["browser-tools-mcp"]},
            }
        },
    )
    _skill(home / ".cursor/skills", "ui-polish")
    _json(
        home / ".cursor/hooks.json",
        {"version": 1, "hooks": {"afterFileEdit": [{"command": "./format.sh"}]}},
    )
    # Cut short: the file the page cannot read.
    _text(
        website / ".cursor/mcp.json",
        '{\n  "mcpServers": {\n    "site-db": {\n      "command": "uvx",\n',
    )
    _text(
        website / ".cursor/rules/style.mdc",
        "---\ndescription: Site style\nalwaysApply: true\n---\nUse plain CSS.\n",
    )

    ui_kit = home / ".cursor/plugins/cache/cursor-public/ui-kit" / UI_KIT_HASH
    _json(ui_kit / ".cursor-plugin/plugin.json", {"name": "ui-kit"})
    _skill(ui_kit / "skills", "ui-components")
    user = [{"id": "501", "sources": ["user"]}]
    _sqlite(
        cursor_state_dir(home) / STATE_DB,
        {
            f"{INSTALLED_PREFIX}{CURSOR_TEAM}|no-workspace": user,
            f"{INSTALLED_PREFIX}{CURSOR_TEAM}|{atlas.as_uri()}": user,
            f"{INSTALLED_PREFIX}{CURSOR_TEAM}|{website.as_uri()}": user,
            "mcpOAuth.files": {"access_token": "DEMO_SECRET_OAUTH"},
        },
    )
    # The snapshot that names plugin 501 (Cursor keeps no name for it elsewhere).
    snapshot = {
        "lastWrittenAt": 1792224000000,
        "descriptors": [
            {
                "id": "skill-1",
                "kind": "skill",
                "name": "ui-components",
                "scope": "plugin",
                "pluginId": "501",
                "marketplaceId": 34,
                "filePath": str(ui_kit / "skills/ui-components/SKILL.md"),
            }
        ],
    }
    workspace = cursor_state_dir(home) / WORKSPACE_STATE / "a1b2c3d4/state.vscdb"
    _sqlite(workspace, {f"{SNAPSHOT_PREFIX}skills.v3": snapshot})


def _sqlite(db: Path, rows: dict[str, Any]) -> None:
    """A Cursor state database with these key → value rows, values as JSON text."""
    db.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(db)) as con, con:
        con.execute("CREATE TABLE ItemTable (key TEXT UNIQUE ON CONFLICT REPLACE, value BLOB)")
        con.executemany(
            "INSERT INTO ItemTable VALUES (?, ?)", [(k, json.dumps(v)) for k, v in rows.items()]
        )


def cached_tool(name: str, description: str, hints: dict | None = None) -> dict:
    """A tool as the gateway keeps it in its cache."""
    tool: dict[str, Any] = {
        "name": name,
        "description": description,
        "inputSchema": {"type": "object"},
    }
    if hints:
        tool["annotations"] = hints
    return tool


def _gateway(home: Path, medium: bool) -> None:
    """Kitden's own data: the gateway's settings, its tool cache and call counts, and the
    Keychain stand-in. The small sample keeps only its PATH."""
    folder = data_dir(home)
    if not medium:
        _json(folder / SETTINGS_FILE, {"version": FORMAT, "path": SAMPLE_PATH})
        _json(keychain_file(home), {})
        return
    atlas = str(home / "work/atlas")
    _json(
        folder / SETTINGS_FILE,
        {
            "version": FORMAT,
            "path": SAMPLE_PATH,
            "servers": {
                "files": {
                    "command": "npx",
                    "args": ["files-mcp"],
                    "env": {"FILES_TOKEN": "DEMO_SECRET_FILES"},  # kept plain, not in Keychain
                },
                "tracker": {
                    "url": "https://tracker.example.test/mcp",
                    "headers": {"Authorization": {"keychain": "tracker/Authorization"}},
                },
            },
            "rules": {
                "global": {
                    "files": {"tools": {"delete_file": "off"}},
                    "tracker": {
                        "mode": "strict",
                        "tools": {"list_issues": "on", "create_issue": "on"},
                    },
                },
                "projects": {
                    atlas: {"files": {"tools": {"write_file": "off"}}},
                    f"{atlas}/web": {"files": {"tools": {"search_files": "off"}}},
                },
            },
        },
    )
    _json(
        folder / TOOLS_FILE,
        {
            "files": [
                cached_tool("read_file", "Read a file.", {"readOnlyHint": True}),
                cached_tool("write_file", "Write a file.", {"destructiveHint": True}),
                cached_tool("delete_file", "Delete a file."),
                cached_tool("search_files", "Find files by name."),
            ],
            "tracker": [
                cached_tool("list_issues", "List open issues.", {"readOnlyHint": True}),
                cached_tool("create_issue", "Open a new issue."),
                cached_tool("export_report", "Make a report of all issues."),
            ],
        },
    )
    _json(
        folder / CALLS_FILE,
        {
            "files": {
                SINCE_KEY: "2026-10-02T09:00Z",
                "read_file": {"count": 12, "last": "2026-10-21T09:30Z"},
                "search_files": {"count": 3, "last": "2026-10-21T10:05Z"},
            },
            "tracker": {
                SINCE_KEY: "2026-10-02T09:00Z",
                "list_issues": {"count": 5, "last": "2026-10-20T16:40Z"},
            },
        },
    )
    _json(keychain_file(home), {"kitden tracker/Authorization": "Bearer DEMO_SECRET_TRACKER"})


def _bulk(home: Path) -> None:
    """The large sample's extra items, written over the medium sample: 150 MCP servers (50 in
    each client), 30 Claude Code plugins (the first with twenty skills), 120 skills, 12 projects,
    10 held servers with their tools, and one Codex plugin whose on/off only Codex's plugin list
    knows. Some names are long (`LONG`). Nothing here holds a secret."""
    claude = json.loads((home / ".claude.json").read_text())
    cursor = json.loads((home / ".cursor/mcp.json").read_text())
    codex = []
    for n in range(150):
        name = f"bench-server-{n:03d}" + (LONG if n % 10 == 0 else "")
        remote = n % 2 == 1
        entry = (
            {"url": f"https://example.test/{name}"}
            if remote
            else {"command": "uvx", "args": [name]}
        )
        if n % 3 == 0:
            claude["mcpServers"][name] = {"type": "http", **entry} if remote else entry
        elif n % 3 == 1:
            fields = "".join(f"{key} = {_toml(value)}\n" for key, value in entry.items())
            codex.append(f"\n[mcp_servers.{name}]\n{fields}")
        else:
            cursor["mcpServers"][name] = entry
    for n in range(12):
        folder = home / "work" / (f"bench-project-{n:02d}" + (LONG if n % 4 == 0 else ""))
        server = f"bench-project-server-{n:02d}"
        _json(folder / ".mcp.json", {"mcpServers": {server: {"command": "uvx", "args": [server]}}})
        claude["projects"][str(folder)] = {
            "mcpServers": {},
            "enabledMcpjsonServers": [server],
            "hasTrustDialogAccepted": True,
        }
    _json(home / ".claude.json", claude)
    _json(home / ".cursor/mcp.json", cursor)
    with (home / ".codex/config.toml").open("a") as config:
        config.write("".join(codex))

    installed_file = home / ".claude/plugins/installed_plugins.json"
    installed = json.loads(installed_file.read_text())
    user_file = home / ".claude/settings.json"
    user = json.loads(user_file.read_text())
    for n in range(30):
        name = f"plugin-{n:02d}"
        folder = home / ".claude/plugins/cache/bench-market" / name / "1.0.0"
        _json(folder / ".claude-plugin/plugin.json", {"name": name, "version": "1.0.0"})
        skills = [f"{name}-skill-{k:02d}" for k in range(1, 21)] if n == 0 else [f"{name}-skill"]
        for skill in skills:
            _skill(folder / "skills", skill)
        installed["plugins"][f"{name}@bench-market"] = _record(folder, "1.0.0")
        user["enabledPlugins"][f"{name}@bench-market"] = True  # as an install writes it
    _json(installed_file, installed)
    _json(user_file, user)

    folders = (".claude/skills", ".agents/skills", ".cursor/skills")
    for n in range(120):
        _skill(home / folders[n % 3], f"bench-skill-{n:03d}")

    settings_file, tools_file = data_dir(home) / SETTINGS_FILE, data_dir(home) / TOOLS_FILE
    settings, tools = json.loads(settings_file.read_text()), json.loads(tools_file.read_text())
    for n in range(10):
        name = f"bench-held-{n:02d}" + (LONG if n == 0 else "")
        remote = {"url": f"https://example.test/{name}"}
        settings["servers"][name] = remote if n % 2 else {"command": "uvx", "args": [name]}
        tools[name] = [cached_tool(*tool) for tool in BULK_TOOLS[: 4 + n % 3]]
    _json(settings_file, settings)
    _json(tools_file, tools)

    # In the cache with no config.toml entry: only `codex plugin list` knows whether it is on
    # (checked 2026-10-17 with Codex CLI 0.159.2: spike S4, in the dev-notes-2026-10-19 tag),
    # so a scan asks for that list (the slow step scripts/measure-start.py measures).
    calendar = home / ".codex/plugins/cache/openai-curated-remote/calendar"
    record = {"schema_version": 1, "remote_plugin_id": "plugin_demo_calendar"}
    _json(calendar / ".codex-remote-plugin-install.json", record)
    _json(calendar / "1.0.0/.codex-plugin/plugin.json", {"name": "calendar"})
