"""The Context screen: for each client, what its last chat sent and whether the skill list fit,
with every sentence written (spec 2026-11-09 "Do your skills fit?").

A number is either read from the last chat log (the fact), or an estimate. Estimates show only
while the client's rule, run on the last chat's skills and window, rebuilds that list exactly
(`checked`, spec "The check that guards every estimate"). One holds without it: whether every
description fits a limit, for Claude Code's skill list limit (`_claude_count`).
"""

import glob
import os
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from itertools import pairwise
from pathlib import Path
from typing import Literal, TypeGuard

from kitden.clients.base import (
    ONLY_ASKED,
    PLUGIN_DISABLE,
    PLUGIN_ENABLE,
    Reader,
    bundled_off_item,
    found_columns,
    from_plugin,
    is_built_in,
)
from kitden.clients.claude_account import FROM_APP, is_account_plugin
from kitden.clients.claude_code import LIMIT_KEY, SKILL_STATES, ClaudeCodeAdapter, local_files
from kitden.clients.claude_folder import ClaudeFolder, claude_folder
from kitden.clients.codex import CodexAdapter, skills_off
from kitden.clients.versions import highest_version
from kitden.context.chats import default_chat, picked_chat, recent_chats
from kitden.context.claude_log import (
    INTERACTIVE,
    YOU,
    SentList,
    Unreadable,
    earlier_descriptions,
    find_claude_chat,
)
from kitden.context.claude_tools import (
    ToolsSent,
    names_chars,
    read_tools,
    server_of,
    wire_name,
)
from kitden.context.codex_log import CodexSent, codex_window, codex_windows
from kitden.context.rules import (
    ClaudeFit,
    ClaudeSkill,
    CodexFit,
    CodexSkill,
    claude_budget,
    claude_rule,
    claude_weight,
    codex_budget,
    codex_catalog,
    codex_line,
    codex_rule,
    codex_table,
    codex_tokens,
    same_share,
    shares_above,
    shares_below,
)
from kitden.context.tables import (
    CLAUDE_ALWAYS_FULL,
    CLAUDE_BUILT_IN,
    CLAUDE_CANDIDATES,
    CLAUDE_DESCRIPTION_CAP,
    CLAUDE_OTHER_WINDOW,
    CLAUDE_RULED,
    CLAUDE_SHARE,
    CLAUDE_SHARES,
    CLAUDE_WINDOWS,
    CODEX_DESCRIPTION_CAP,
    CODEX_LIMIT_STEP,
    CODEX_MAX_LIMIT,
    CODEX_SHARE,
)
from kitden.local_gateway.project import belongs_to, chat_project
from kitden.local_gateway.settings import as_dict
from kitden.model import CLIENT_WORDS, Enabled, Item, ItemKind, Project, Scope
from kitden.system import claude_desktop_dir
from kitden.views import words
from kitden.views.after import home_path
from kitden.views.catalog import installed_inside
from kitden.views.effective import effective_view, in_project
from kitden.views.match import plugin_at, plugin_of
from kitden.views.skills import list_text, read_skill, short_description

MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
# The states `skill.rule` writes, per client (spec "Switches per client").
SWITCHES = {"claude_code": ["on", "name-only", "off"], "codex": ["on", "off"]}
ASKED = ("user-invocable-only", "only-asked")
# checked 2026-11-07 (Claude Code 2.1.311, two test chats at 8,000 and 12,000): this `env` value
# in Claude Code's settings sets the list's limit in characters. Like other settings, the most
# specific file wins: local, then project, then user (checked 2026-10-26, /en/settings).
BUDGET_KEY = "SLASH_COMMAND_TOOL_CHAR_BUDGET"
# checked 2026-11-23 (/en/settings-reference): top-level keys of any settings file; the share of
# the window the list may use (default 0.01) and the cap on one description (default 1536).
FRACTION_KEY = LIMIT_KEY
CAP_KEY = "skillListingMaxDescChars"
WHOLE = re.compile(r"[0-9]+")


@dataclass
class _Row:
    """One skill of the last list. `sent`: Claude Code's sent text (None = name only); Codex's
    sent description ("" = name only, None = left out). `full`: the description on disk, None
    when Kitden cannot find it."""

    name: str
    sent: str | None
    item: Item | None
    full: str | None
    # Codex: the `file:` path of its line. Claude Code: the SKILL.md `full` was read from.
    path: str = ""
    line: str = ""  # Codex: that path as the line shows it, where a root's alias stands in it
    key: str = ""  # what makes it one skill on its card (`_keyed`)
    shown: str = ""  # Claude Code: the name as the list shows it, where that is more than the name
    added: bool = False  # Claude Code: added during the chat, sent whole outside the limit
    built_in: bool = False  # Claude Code: built in, so no file
    always_full: bool = False  # Claude Code: built in, keeps its description whatever the limit
    newer: str = ""  # Codex: its file in its plugin's newer version, when the chat's one is gone
    # Codex: `newer` is the file of the skill of its name that Codex loads now, not a newer
    # version of its plugin.
    elsewhere: bool = False
    # Codex: the newer version's description is another text than the chat sent, so the size it
    # had in the chat is not known.
    changed: bool = False
    # Claude Code: the description an earlier chat's list sent, for a built-in skill (no file).
    # Only the count uses it: `full` is what is on disk.
    earlier: str | None = None
    # Claude Code: the description alone, what the page shows; `full` also holds when_to_use.
    plain: str | None = None

    @property
    def moved(self) -> bool:
        return bool(self.newer)

    @property
    def file(self) -> str:
        """Codex: the skill's file as it is now."""
        return self.newer or self.path

    @property
    def page_text(self) -> str | None:
        """The description the page shows for the skill."""
        return self.full if self.plain is None else self.plain

    @property
    def then(self) -> str | None:
        """The description as it was in the chat: `full`, or None when that is not known."""
        return None if self.changed else self.full


def context_view(
    inventory,
    home: Path,
    codex_home: Path,
    folder: str | None,
    draft: dict,
    anywhere: bool = False,
    claude: ClaudeFolder | None = None,
    chat: str = "",
) -> dict:
    """One card per found client. `folder` is the picked project (None: all projects); `draft`
    maps client -> skill key -> state, the tray's changes not applied yet, and `limits` to
    client -> the skill list's share of the window in the tray ("default": the key taken out).
    With `anywhere`, a client with no chat in `folder` shows its last chat in any folder; the
    card's fact names it. `claude` is where Claude Code keeps the user's files; by default the one
    the environment says. `chat` is the id of a chat picked from Context's chat menu: the
    Claude Code or Codex card shows it in place of the default chat when it can."""
    claude = claude or claude_folder(home)
    clients = []
    limits = as_dict(draft.get("limits"))
    for client in found_columns(inventory):
        changes = as_dict(draft.get(client))
        if client == "claude_code":
            asked = limits.get(client)
            clients.append(_claude(inventory, home, claude, folder, changes, anywhere, asked, chat))
        elif client == "codex":
            asked = limits.get(client)
            clients.append(_codex(inventory, codex_home, folder, changes, anywhere, asked, chat))
        else:
            clients.append(_cursor(inventory, folder))
    return {"clients": clients}


def elsewhere(card: dict, folder: str | None) -> dict:
    """The Context page's card, with its line for a picked project with no chat of its own: the
    chat shown is another folder's (`_tag` names it too), by the folder's name. Only the page says
    it; the scan and the MCP answers name the folder their own way."""
    chat = (card.get("fact") or {}).get("folder")
    if not folder or not chat or belongs_to(chat, folder):
        return card
    project = chat_project(chat)
    return card | {"elsewhere": words.NO_CHAT_HERE.format(folder=Path(project).name or project)}


def chat_menu(
    home: Path,
    codex_home: Path,
    claude: ClaudeFolder,
    client: Literal["claude_code", "codex"],
    folder: str | None,
) -> list[dict]:
    """The chat menu's rows for a client: its default chat, as Context reads it, then up to ten
    other recent chats, newest first. With the default from the picked folder, only that
    folder's chats; else every folder's, as for the default. A row holds no path."""
    root = claude.config if client == "claude_code" else codex_home
    found = default_chat(client, root, folder, True)
    default = found.list if isinstance(found, CodexSent) else found
    if not isinstance(default, SentList) or not default.skills:
        return []
    scope = folder if folder is not None and belongs_to(default.folder, folder) else None
    others = recent_chats(client, root, scope, default.chat)
    return [_menu_row(default, True)] + [_menu_row(r.sent, False) for r in others]


def _menu_row(sent: SentList, default: bool) -> dict:
    """ "Nov 29, 14:05 · Opus 5.5 · kitden", and the line under it. The time of day tells the
    chats of one day apart."""
    model = _model_name(sent.model) if sent.client == "claude_code" else sent.model
    folder = Path(chat_project(sent.folder)).name if sent.folder else None
    label = " · ".join(p for p in (_when(sent.typed or sent.at, clock=True)[0], model, folder) if p)
    kind = words.CHAT_KIND_SUB.get(sent.kind)
    if default:
        sub = words.CHAT_SUB_LAST_HERE.format(kind=kind) if kind else words.CHAT_SUB_YOURS
    else:
        sub = kind
    return {"id": sent.chat, "label": label, "sub": sub, "kind": sent.kind, "default": default}


# Shared parts


def _card(client: str, **parts) -> dict:
    card = {
        "client": client,
        "lamp": "none",
        "lede": f"{words.CONTEXT_LEDE} {words.CONTEXT_LIMITS[client]}",
        "message": None,
        "unit": "tokens" if client == "codex" else "characters",
        "fact": None,
        "checked": False,
        "windows": [],
        "sides": list(words.CONTEXT_SIDES[client]),
        # Codex: a list of names only that the limit did not empty (`_codex_bare`).
        "names_only": False,
        "skills": [],
        "after": None,
        # The estimate for the setup as it is now, when the last chat was sent under another one.
        "now": None,
        "how": [],
        "limit": None,
        "changed": [],
        # Claude Code and Codex: the skills by where they come from (`_grouped`).
        "groups": [],
        # Claude Code and Codex with a list: the chat shown, for the chat menu (`_pick`).
        "chat": None,
        # Claude Code with a list: what the chat shown sent for MCP tools (`_claude_tools`).
        "tools": None,
    }
    return card | parts


def _skills(inventory, client: str, folder: str | None) -> list[Item]:
    """The skills the client loads there, one per name."""
    found: dict[str, Item] = {}
    for item in effective_view(inventory, client, folder).items:
        if item.kind is ItemKind.SKILL:
            found.setdefault(_name(client, item), item)
    return list(found.values())


def _not_loaded(inventory, client: str, folder: str | None, loaded: dict[str, Item]) -> set[str]:
    """The skills Kitden knows of there that the client does not load now: turned off, or a part
    of a plugin that is off."""
    return {
        name
        for item in inventory.items
        if item.client == client
        and item.kind is ItemKind.SKILL
        and item.project in (None, folder)
        and (name := _name(client, item)) not in loaded
    }


def _keys(names: list[str]) -> list[str]:
    """A key for each skill of a card, in the card's order: what makes it one skill there. One
    card can hold two skills of one name (Claude Code's built-in dataviz and your own; two Codex
    skills in two folders). The key is the name; a later skill of that name gets `name#2`, then
    `name#3`. The draft names a skill by its key, and so do a result's `sent`, `over` and `kept`
    and an estimate's `gets` and `loses`; the page reads the key from the skill and makes none."""
    keys: list[str] = []
    used: set[str] = set()
    for name in names:
        key, n = name, 1
        while key in used:
            n += 1
            key = f"{name}#{n}"
        used.add(key)
        keys.append(key)
    return keys


def _keyed(rows: list[_Row]) -> dict[str, str]:
    """Give each row its key (`_keys`). Returns each key's name, for the sentences."""
    for row, key in zip(rows, _keys([r.name for r in rows]), strict=True):
        row.key = key
    return {r.key: r.name for r in rows}


def _name(client: str, item: Item) -> str:
    """The skill's name as Claude Code's list writes it: a plugin's skill has its prefix."""
    plugin = plugin_of(item) if client == "claude_code" else None
    return f"{plugin.split('@')[0]}:{item.name}" if plugin else item.name


def _state(item: Item | None) -> str:
    # A plugin that is off takes its skills with it.
    if item is not None and from_plugin(item) and item.enabled is Enabled.OFF:
        return "off"
    return (item.skill_state if item else None) or "on"


def _off_items(inventory, client: str, folder: str | None) -> list[Item]:
    """The skills that are off there: the effective view leaves them out."""
    found = []
    for item in inventory.items:
        here = item.client == client and item.project in (None, folder)
        if here and item.kind is ItemKind.SKILL:
            item = in_project(item, folder)
            if item.enabled is Enabled.OFF:
                found.append(item)
    return found


def _off_skills(inventory, client: str, folder: str | None) -> dict[str, Item]:
    """The skills that are off there (`_off_items`), one per name."""
    found: dict[str, Item] = {}
    for item in _off_items(inventory, client, folder):
        found.setdefault(_name(client, item), item)
    return found


def _texts(path: str | None) -> tuple[str | None, str | None]:
    """A SKILL.md's description, and the text Claude Code's list holds, which adds the skill's
    when_to_use (`list_text`); (None, None) when there is no such file."""
    if not path or not Path(path).is_file():
        return None, None
    info = read_skill(Path(path).parent)
    return info["description"], list_text(info)


def _description(path: str | None) -> str | None:
    """The description in a SKILL.md, or None when there is no such file."""
    return _texts(path)[0]


def _codex_description(path: str | None, sent: str | None = None) -> str | None:
    """The description Codex lists for a SKILL.md: its short one when it has one, as Codex's
    skills extension sends that instead; the description when the chat's text is the start of
    it and not of the short one (a Codex that sent the description). None with no such file.

    # checked 2026-12-07 (codex-rs/ext/skills/src/render.rs description, extension.rs, at
    # ba6b138): the extension's list uses `short_description`, else the description.
    """
    whole = _description(path)
    short = short_description(Path(path)) if whole is not None and path else None
    if whole is None or short is None:
        return whole
    if sent is not None and not codex_catalog(short).startswith(sent):
        return whole if codex_catalog(whole).startswith(sent) else short
    return short


def _claude_row(name: str, sent: str | None, item: Item | None, path: str | None, **kw) -> _Row:
    """A Claude Code row: `full` is the text its list holds, `plain` the description the page
    shows."""
    plain, full = _texts(path)
    return _Row(name, sent, item, full, path or "", plain=plain, **kw)


def _own_entries(
    sent: Sequence[tuple[str, str | None]], by_name: dict[str, Item]
) -> dict[str, int]:
    """A user skill named like a built-in one: the list sends both. Per such name, the place of the
    entry that is the user's: the one whose text is the user's file's, else the last one (the
    built-in skills come first in the lists Kitden has seen; not checked for every version).
    A name the list holds once is the built-in skill's (-1: no entry is the user's), unless its
    text is the user's file's: the user's skill came after the chat."""
    out = {}
    for name in {n for n, _ in sent if n in CLAUDE_BUILT_IN and n in by_name}:
        places = [at for at, (n, _) in enumerate(sent) if n == name]
        full = _texts(by_name[name].source.path)[1]
        same = [at for at in places if full and (text := sent[at][1]) and full.startswith(text)]
        out[name] = same[0] if same else places[-1] if len(places) > 1 else -1
    return out


def _app_path(home: Path, claude: ClaudeFolder, name: str) -> str | None:
    """The SKILL.md of a skill the Claude app gives Claude Code (`anthropic-skills:docx`), from
    the newest copy of its SKILL.md; None when there is none.

    # checked 2026-11-12 (real files, Claude app with Claude Code 2.1.309): the app keeps them in
    # local-agent-mode-sessions/skills-plugin/<org>/<id>/skills/<skill>/SKILL.md, one folder per
    # account, and Claude Code keeps a copy of some in ~/.claude/skills/synced/<org>_<id>/<skill>.
    """
    skill = glob.escape(name.rpartition(":")[2])
    app = claude_desktop_dir(home) / "local-agent-mode-sessions/skills-plugin"
    found = []
    for path in (
        *app.glob(f"*/*/skills/{skill}/SKILL.md"),
        *(claude.config / "skills/synced").glob(f"*/{skill}/SKILL.md"),
    ):
        try:
            found.append((path.stat().st_mtime, path))
        except OSError:  # gone since the folder was listed
            continue
    return str(max(found)[1]) if found else None


# A name Codex takes for a plugin's version folder.
CODEX_VERSION = re.compile(r"[A-Za-z0-9._+-]+")
PLAIN_VERSION = re.compile(r"\d+\.\d+\.\d+")


def _same_file(a: str, b: str) -> bool:
    return os.path.realpath(a) == os.path.realpath(b)


def _newer_copy(path: str) -> str | None:
    """The same file in the version folder Codex uses now for the plugin of `path`, when the
    chat's one is gone; None when there is no such file, or Kitden cannot tell which folder.

    # checked 2026-11-13 (real files, Codex 0.167.0): plugins are kept at
    # ~/.codex/plugins/cache/<market>/<plugin>/<version>/, and an update removes the old version.
    # checked 2026-12-03 (codex-rs core-plugins/src/store.rs, core-plugin-common/src/
    # installed.rs): the version folder is the plugin.json version, else `local`; any name of
    # letters, digits and `._+-` (not `.` or `..`). An install replaces the plugin's folder, so
    # one stays. Of several, Codex takes `local`, else the highest by semantic version, else by
    # text: Kitden picks only where plain numbers (1.2.3) make that clear.
    """
    parts = Path(path).parts
    at = next(
        (i + 4 for i in range(len(parts) - 1) if parts[i : i + 2] == ("plugins", "cache")), None
    )
    if at is None or at >= len(parts) - 1:
        return None
    try:
        names = [
            p.name
            for p in Path(*parts[:at]).iterdir()
            if p.is_dir() and CODEX_VERSION.fullmatch(p.name) and p.name not in (".", "..")
        ]
    except OSError:
        return None
    if "local" in names:
        names = ["local"]
    elif len(names) > 1 and all(PLAIN_VERSION.fullmatch(n) for n in names):
        names = [highest_version(names) or ""]
    if len(names) != 1:
        return None
    found = Path(*parts[:at], names[0], *parts[at + 1 :])
    return str(found) if found.is_file() else None


def _skill(
    client: str,
    name: str,
    item: Item | None,
    size: int,
    side: int | None,
    note: str | None,
    built_in: bool = False,
    description: str | None = None,
    seen: int | None = None,
    state: str | None = None,
    plugin_switch: dict | None = None,
    source: str | None = None,
    held: bool = False,
    key: str = "",
) -> dict:
    """`state` and `source`: of a skill with no item to say them. `held`: a project's own settings
    set it, so the user's file cannot change it there. `key`: see `_keys`; the name by default."""
    # Claude Code's skillOverrides does not touch a plugin's skills (spec "Switches per client").
    plugin = client == "claude_code" and item is not None and from_plugin(item)
    ruled = item is not None or (client == "claude_code" and built_in and name in CLAUDE_RULED)
    # The organization holds it: no rule of the user's changes it.
    org = item is not None and item.state_scope is Scope.MANAGED
    # Codex's own skills that `[skills.bundled]` turns off: no rule of Kitden's turns them on.
    fixed = item is not None and bundled_off_item(item)
    off_limits = plugin or held or org or fixed
    switch = SWITCHES.get(client, []) if ruled and not off_limits else []
    # Claude Code takes a rule for a project's own skill only in that project (changes/actions.py).
    project = item.project if client == "claude_code" and item and not plugin else None
    return {
        "name": name,
        "key": key or name,
        "shown": name.split(":")[-1],
        # The plugin part of "venture:review" (None for a skill with no plugin), as the client and
        # `kitden scan` write it.
        "plugin": name.rpartition(":")[0] or None,
        "item": item.id if item else None,
        "project": Project(project, True).id if project else None,
        # A Codex skill only one project has: its rule names this copy, in that project's folder.
        "copy_in": Path(item.project).name
        if client == "codex" and item is not None and item.project and not plugin
        else None,
        "source": source or _source(item, built_in),
        # Not a file on this computer: no Library item.
        "built_in": built_in,
        "size": size,
        "side": side,
        "state": state or _state(item),
        "switch": list(switch),
        # Claude Code: the plugin's own switch, for a skill that follows its plugin.
        "plugin_switch": plugin_switch,
        "note": note,
        "description": description,
        "seen": seen,
        # A project's own settings set its state: the page names that project by Off.
        "held": held,
    }


def _seen(full: str | None, sent: str | None, side: int | None, cap: int | None) -> int | None:
    """How many characters of the description the agent got: at most `cap`, the most the
    client keeps of one (None: no cap, as for a skill Claude Code added during the chat). A
    skill not sent whole (side 1) got the sent text's length: 0 for a name only or a skill left
    out. The length, not a match with the file: quotes may be written apart. None when it got
    all of it or Kitden has no file."""
    if full is None:
        return None
    got = len(sent or "") if side == 1 else len(full)
    got = got if cap is None else min(got, cap)
    return None if got >= len(full) else got


def _cap_then(cap: int, sent: str | None) -> int:
    """The cap for what the last chat sent: today's setting, or more when the log holds a longer
    description. The setting may have been lowered since, and the log is what the agent got."""
    return max(cap, len(sent or ""))


def _source(item: Item | None, built_in: bool) -> str | None:
    if item is None:
        return words.SOURCE_BUILT_IN if built_in else None
    if from_plugin(item):
        plugin = plugin_of(item)
        return _plugin_words(plugin) if plugin else None
    if is_built_in(item):
        return words.SOURCE_BUILT_IN_CODEX
    if item.project:
        return words.SOURCE_PROJECT.format(Path(item.project).name)
    return words.SOURCE_OWN


def _disk_card(client: str, items: list[Item], message: str, how: list[str]) -> dict:
    """No list to read: the skills on disk, no verdict."""
    skills = []
    for item in items:
        state = _state(item)
        note = words.NOTE_ONLY_ASKED if state in ASKED else None
        if from_plugin(item):
            note = words.NOTE_PLUGIN
        text, listed = _texts(item.source.path)
        size = len((listed if client == "claude_code" else text) or "")
        side = int(state == "name-only")
        skills.append(_skill(client, _name(client, item), item, size, side, note, description=text))
    sides = [words.SKILLS_FOUND, words.CONTEXT_SIDES[client][1]]
    return _card(client, message=message, sides=sides, skills=skills, how=how)


def _no_list(
    client: str, items: list[Item], found: Unreadable | None, lede: str | None = None
) -> dict:
    """The card when there is no list to read: a log Kitden cannot read, or no chat yet. `lede`:
    the card's lede when the settings set the limit."""
    name = CLIENT_WORDS[client]
    card = _no_list_card(client, items, found, name)
    return card | ({"lede": lede} if lede else {})


def _no_list_card(client: str, items: list[Item], found: Unreadable | None, name: str) -> dict:
    if isinstance(found, Unreadable):
        which = words.THIS_VERSION.format(client=name)
        if found.version:
            which = f"{name} {found.version}"
        message = words.CANNOT_READ_LOG.format(client=which)
        return _disk_card(client, items, message, [words.HOW_UNREADABLE])
    if items:
        return _disk_card(client, items, words.NO_CHAT.format(client=name), [words.HOW_NO_CHAT])
    return _disk_card(
        client, items, words.NOTHING_TO_FIT, [words.HOW_NO_SKILLS.format(client=name)]
    )


def _when(at: str, clock: bool = False) -> tuple[str, int]:
    """ "Nov 6" on this computer's clock ("Nov 6, 14:05" with `clock`), and the time in ms;
    ("", now) when it does not parse."""
    try:
        moment = datetime.fromisoformat(at.replace("Z", "+00:00")).astimezone()
    except ValueError:
        return "", int(datetime.now().timestamp() * 1000)
    date = f"{MONTHS[moment.month - 1]} {moment.day}"
    if clock:
        date += f", {moment:%H:%M}"
    return date, int(moment.timestamp() * 1000)


def _on_date(date: str) -> str:
    """ " on Nov 6", or "" when the log's time did not parse."""
    return words.ON_DATE.format(date=date) if date else ""


def _tag(
    date: str,
    chat_folder: str | None = None,
    folder: str | None = None,
    kind: str = YOU,
    picked: bool = False,
) -> str:
    """ "Last chat · Nov 6" ("Chat · Nov 6" for a chat picked from the menu), and " · in atlas"
    when the chat was in another folder than the one picked (with All projects, any folder),
    and " · started by an agent" when the chat is not the user's. A worktree is its project's:
    named by it, and nothing said with that project picked."""
    tag = _date_tag(date, picked)
    if chat_folder and not (folder and belongs_to(chat_folder, folder)):
        project = chat_project(chat_folder)
        tag += words.IN_FOLDER.format(folder=Path(project).name or project)
    return tag + words.CHAT_KIND_TAG.get(kind, "")


def _date_tag(date: str, picked: bool = False) -> str:
    if picked:
        return words.CHAT_TAG.format(date=date) if date else words.CHAT
    return words.LAST_CHAT_TAG.format(date=date) if date else words.LAST_CHAT


def _many(n: int, one: str, many: str) -> str:
    return one if n == 1 else many


def _size(window: int) -> str:
    """1M, 200K, 272K."""
    if window >= 1_000_000:
        return f"{window / 1_000_000:g}M"
    return f"{round(window / 1000)}K"


def _on(window: int | None) -> str:
    return words.ON_WINDOW.format(size=_size(window)) if window else words.WITH_LIMIT


def _names(names: list[str]) -> str:
    shown = [n.split(":")[-1] for n in names]
    return words.join_words(shown) if len(shown) < 3 else f"{len(shown)} skills"


# A verdict that ends so already says every skill gains: no list of who gains follows it.
_ALL_KEEP = tuple(
    keep.split("{on}")[1]
    for keep in (words.CLAUDE_WOULD_KEEP, words.CODEX_WOULD_KEEP, words.CODEX_BARE_WOULD_KEEP)
)


def _swap(
    kind: str, names: dict[str, str], gets: list[str], loses: list[str], verdict: str = ""
) -> str:
    """ "xlsx gets a description. skill-creator loses its description." Nothing on who gains
    after a `verdict` that every skill keeps its description. `gets` and `loses` hold keys;
    `names` gives each key's name; `kind`, whose words (`words.GAINS`)."""
    if not loses and verdict.endswith(_ALL_KEEP):
        gets = []
    said = []
    for keys, (one, many) in ((gets, words.GAINS[kind]), (loses, words.LOSES[kind])):
        if keys:
            said.append((one if len(keys) == 1 else many).format(_names([names[k] for k in keys])))
    return " ".join(said)


def _whole(value) -> TypeGuard[float]:
    return isinstance(value, int | float) and not isinstance(value, bool)


def _changes(draft: dict, states: dict[str, str], allowed: list[str]) -> dict[str, str]:
    """The draft's states that differ from today's, for skills of the last list, by their keys."""
    return {
        key: state
        for key, state in draft.items()
        if key in states and state in allowed and state != states[key]
    }


def _pick(
    client: Literal["claude_code", "codex"],
    root: Path,
    default: SentList | CodexSent,
    folder: str | None,
    chat: str,
) -> tuple[SentList | CodexSent, dict, str]:
    """The chat Context shows, the card's `chat` and the verdict's first words. A chat picked from
    the menu (`chat`, its id) is shown when it is another chat Kitden can read; else the default,
    with no word about it. With the default from the picked folder, the picked chat's list is the
    one it sent there; else the last it sent anywhere, as the menu lists it. `listed` is when the
    list shown was sent: the page tells a later list of the same chat by it."""
    own = default.list.folder if isinstance(default, CodexSent) else default.folder
    here = folder is not None and belongs_to(own, folder)
    found = picked_chat(client, root, chat, folder if here else None) if chat else None
    yours = default.kind == YOU
    if found is None or found.chat == default.chat:
        lead = words.LEAD_YOURS if yours else words.LEAD_LAST_HERE
        card = {"id": default.chat, "picked": False, "say": None, "back": None}
        return default, {**card, "listed": _listed(default)}, lead
    say, back = words.OTHER_CHAT["you" if yours else "other"]
    card = {"id": found.chat, "picked": True, "say": say, "back": back, "listed": _listed(found)}
    return found, card, words.LEAD_THIS


def _listed(found: SentList | CodexSent) -> str:
    """When the list shown was sent (its last part, for a list skills were added to)."""
    return found.list.at if isinstance(found, CodexSent) else found.at


def _this_chat(text: str | None, picked: bool) -> str | None:
    """A note in the words for a chat picked from the menu."""
    return words.THIS_CHAT.get(text, text) if picked and text is not None else text


def _link(said: str, keys: list[str]) -> dict:
    """Counting words of a verdict and the skills they count, by their keys: the page makes the
    words a link that opens those skills' groups."""
    return {"words": said, "skills": keys}


def _window_card(
    title: str, models: str, tag: str, budget: int | None, result: dict, share: str | None
) -> dict:
    """A window card. `share`: the share of the window its limit is ("1%"), shown beside the limit
    at the bar; None for a limit set in characters or tokens."""
    return {
        "title": title,
        "models": models,
        "tag": tag,
        "budget": budget,
        "share": share,
        "result": result,
    }


# Claude Code


def _claude_files(home: Path, claude: ClaudeFolder, folder: str | None) -> list[Path]:
    """Claude Code's settings files for a chat in `folder`, the winning one last."""
    files = [claude.settings]
    if folder:
        project = Path(folder)
        files += [project / ".claude/settings.json", *local_files(project, home)]
    return files


def _claude_lede(files: list[Path]) -> str:
    """The Claude Code card's lede: the limit its settings files set, the share they set, or the
    default share. One for a card with a chat and one without."""
    setting = _claude_setting(files)
    if setting is not None:
        limit = words.CONTEXT_LIMIT_SET["claude_code"].format(n=f"{setting:,}")
    elif (fraction := _claude_fraction(files)) is not None:
        limit = words.CLAUDE_SHARE_SET.format(share=_percent(fraction))
    else:
        limit = words.CONTEXT_LIMITS["claude_code"]
    return f"{words.CONTEXT_LEDE} {limit}"


def _claude_setting(files: list[Path]) -> int | None:
    """The limit set in Claude Code's settings files, when it is a whole number."""
    read = Reader("claude_code")
    for path in reversed(files):
        env = as_dict(as_dict(read.json(path)).get("env"))
        if BUDGET_KEY not in env:
            continue
        value = env[BUDGET_KEY]
        if isinstance(value, str) and WHOLE.fullmatch(value.strip()):
            value = int(value)
        return (
            value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else None
        )
    return None


def _built_in_rules(files: list[Path]) -> dict[str, tuple[str, bool]]:
    """The `skillOverrides` state of each built-in skill it is known to reach, key by key, the
    winning file last, and whether a project's file sets it (checked 2026-11-24, Claude Code
    2.1.330: the files merge key by key)."""
    read = Reader("claude_code")
    rules: dict[str, tuple[str, bool]] = {}
    for i, path in enumerate(files):
        found = as_dict(as_dict(read.json(path)).get("skillOverrides"))
        rules |= {
            n: (s, i > 0) for n, s in found.items() if n in CLAUDE_RULED and s in SKILL_STATES
        }
    return rules


def _tagged(row: _Row) -> _Row:
    """Whether the row is a skill built into Claude Code, by its name: such a skill has no file."""
    own = row.item is None
    full = own and row.name in CLAUDE_ALWAYS_FULL
    return replace(row, built_in=own and row.name in CLAUDE_BUILT_IN, always_full=full)


def _ruled(row: _Row) -> bool:
    """A built-in skill that a skill rule is known to reach."""
    return row.built_in and row.name in CLAUDE_RULED


@dataclass
class _Plugins:
    """Claude Code's plugins, and what each one holds."""

    items: list[Item]
    inside: dict[str, dict]

    def named(self, name: str) -> list[Item]:
        return [p for p in self.items if p.name.split("@")[0] == name]

    def of(self, row: _Row) -> Item | None:
        """The plugin a row follows, for all projects; None when it has none, Kitden cannot tell
        which, or a project has an entry of its own for it."""
        prefix = row.name.rpartition(":")[0]
        found = self.named(prefix) if prefix else []
        if row.item is not None:
            found = [p for p in found if p.name == plugin_of(row.item)]
        return found[0] if len(found) == 1 and found[0].scope is Scope.USER else None

    def switch(self, row: _Row, rows: list[_Row]) -> dict | None:
        """The plugin's own switch: the change it adds to the tray, what it says, and, to turn it
        off, what goes with it and about how much shorter the last list would be."""
        item = self.of(row)
        action = next(
            (a for a in (PLUGIN_DISABLE, PLUGIN_ENABLE) if item and a in item.actions), None
        )
        if item is None or action is None:
            return None
        name = item.name.split("@")[0]
        offer: dict[str, str | None] = {"item": item.id, "action": action}
        # What goes, or comes back, with the plugin, for its tray row too: the switch is the
        # plugin's, not one skill's.
        goes = _goes(name, self.inside.get(item.name, {}), action)
        offer["goes"] = goes
        if action == PLUGIN_ENABLE:
            return offer | {"label": words.PLUGIN_TURN_ON.format(name), "say": goes}
        say = []
        if goes:
            say.append(goes)
        # Each line of the list, with the break after it.
        lines = [r for r in rows if self.of(r) is item]
        size = sum(
            len(r.shown or r.name) + (2 if r.sent is None else 4 + len(r.sent)) + 1 for r in lines
        )
        if size:
            say.append(words.PLUGIN_FREES.format(n=f"{size:,}"))
        label = words.PLUGIN_TURN_OFF.format(name)
        return offer | {"label": label, "say": " ".join(say) or None}


def _row_state(row: _Row, rules: dict[str, tuple[str, bool]], plugins: _Plugins) -> str:
    if _ruled(row):
        return rules.get(row.name, ("on", False))[0]
    plugin = plugins.of(row) if row.item is None else None
    if plugin is not None and plugin.enabled is Enabled.OFF:
        return "off"  # a plugin's command goes with it
    return _state(row.item)


def _held(row: _Row, rules: dict[str, tuple[str, bool]]) -> bool:
    """A project's own settings set this skill, over the user's file."""
    if _ruled(row):
        return rules.get(row.name, ("on", False))[1]
    item = row.item
    return (
        item is not None
        and item.project is None
        and item.state_scope in (Scope.PROJECT, Scope.LOCAL)
    )


def _plugin_items(inventory, client: str, folder: str | None) -> list[Item]:
    """The plugins the client installed, for all projects or in `folder`; not an account's."""
    return [
        i
        for i in inventory.items
        if i.client == client
        and i.kind is ItemKind.PLUGIN
        and i.scope is not Scope.ACCOUNT
        and i.project in (None, folder)
    ]


def _claude_plugins(inventory, home: Path, claude: ClaudeFolder, folder: str | None) -> _Plugins:
    """Those Claude Code installed, for all projects or in `folder`; not an account's."""
    return _Plugins(
        _plugin_items(inventory, "claude_code", folder),
        installed_inside({"claude_code": ClaudeCodeAdapter(home, folder=claude)}),
    )


def _codex_plugin(plugins: list[Item], plugin_id: str | None) -> Item | None:
    """The Codex plugin whose switch Kitden offers here: the user's entry, unless the project's
    own settings set that plugin too (Codex has no switch for one project, and the user's would
    change all projects and leave this one as its settings say)."""
    found = [p for p in plugins if p.name == plugin_id]
    if any(p.scope is not Scope.USER for p in found):
        return None
    return found[0] if found else None


def _goes(name: str, held: dict, action: str) -> str | None:
    """What goes, or comes back, with a plugin's switch ("Turns off all of plug: 2 skills."), from
    what its folder holds; None when Kitden read nothing inside. The Library says the same."""
    parts = [
        f"{len(held[key])} {_many(len(held[key]), one, many)}"
        for key, one, many in words.PLUGIN_PARTS
        if held.get(key)
    ]
    whole = words.PLUGIN_GOES if action == PLUGIN_DISABLE else words.PLUGIN_COMES
    return whole.format(plugin=name, parts=words.join_words(parts)) if parts else None


def _codex_switch(item: Item | None, inside: dict | None = None) -> dict | None:
    """A Codex plugin's own switch, for all projects: the Library's row for it, with what goes
    with it (`inside`: what each installed plugin holds, by id)."""
    if item is None or item.scope is not Scope.USER:
        return None
    action = next((a for a in (PLUGIN_DISABLE, PLUGIN_ENABLE) if a in item.actions), None)
    if action is None:
        return None
    label = words.PLUGIN_TURN_OFF if action == PLUGIN_DISABLE else words.PLUGIN_TURN_ON
    name = item.name.split("@")[0]
    goes = _goes(name, (inside or {}).get(item.name, {}), action)
    return {
        "item": item.id,
        "action": action,
        "label": label.format(name),
        "say": None,
        "goes": goes,
    }


def _group(
    client: str, skill: dict, item: Item | None, plugins: list[Item], plugin_id: str | None = None
) -> dict:
    """The group a skill of the page is in, by where it comes from, with the Library's words: its
    plugin (named after it, with its marketplace), your skills, a project's, a plugin of the
    Claude account, the skills built into Claude Code, or those Kitden cannot place. `plugin_id`:
    the plugin a listed skill with no item follows. `lookup` names the Library item whose
    Details the group's name opens; `why` says why a group has no switch of its own."""
    prefix = skill["plugin"] or ""
    if plugin_id is None and item is not None and from_plugin(item):
        plugin_id = plugin_of(item)
    if plugin_id:
        name, _, market = plugin_id.partition("@")
        account = plugin_id.endswith(FROM_APP)
        known = next((p for p in plugins if p.name == plugin_id), None)
        why = None
        if not skill["plugin_switch"]:
            why = known.change_hint if known is not None and known.change_hint else None
            here = next(
                (p for p in plugins if p.name == plugin_id and p.scope is not Scope.USER), None
            )
            mine = words.why_project(here.project) if here and here.project else None
            why = why or mine
        return {
            "key": f"plugin:{plugin_id}",
            "kind": "account" if account else "plugin",
            "name": name,
            "from": words.GROUP_WORDS["account"] if account else market or None,
            "lookup": plugin_id if known is not None else None,
            "why": why,
        }
    if skill["built_in"] or (item is not None and is_built_in(item)):
        kind, name, why = "built_in", words.GROUP_WORDS["built_in"], None
        if client == "codex":
            name = words.SOURCE_BUILT_IN_CODEX
        return {"key": kind, "kind": kind, "name": name, "from": None, "lookup": None, "why": why}
    if item is None and prefix == "anthropic-skills":
        name, why = words.GROUP_WORDS["app"], words.NOTE_APP
        return {"key": "app", "kind": "app", "name": name, "from": None, "lookup": None, "why": why}
    if item is None and prefix:
        # Claude Code's words name its own plugins and the Claude app's.
        why = words.NOTE_OTHER_PLUGIN.format(prefix) if client == "claude_code" else None
        key, kind = f"other:{prefix}", "other"
        return {"key": key, "kind": kind, "name": prefix, "from": None, "lookup": None, "why": why}
    if item is None:
        name, why = words.GROUP_WORDS["unknown"], words.NOTE_NO_ITEM
        key = "unknown"
        return {"key": key, "kind": key, "name": name, "from": None, "lookup": None, "why": why}
    if item.project:
        folder = Path(item.project).name
        name = words.SOURCE_PROJECT.format(folder)
        key = f"project:{item.project}"
        return {
            "key": key,
            "kind": "project",
            "name": name,
            "from": None,
            "lookup": None,
            "why": None,
        }
    name = words.GROUP_WORDS["own"]
    return {"key": "own", "kind": "own", "name": name, "from": None, "lookup": None, "why": None}


def _grouped(
    client: str,
    skills: list[dict],
    items: list[Item | None],
    plugins: list[Item],
    plugin_ids: list[str | None] | None = None,
    inside: dict | None = None,
) -> list[dict]:
    """Each skill's group (`skill["group"]`), and the groups in the order they first come: their
    key, kind, name, marketplace (`from`), Library item, switch (the plugin's own, as a member's
    Details offer it) and why there is none, and their skills by name."""
    groups: dict[str, dict] = {}
    ids = plugin_ids or [None] * len(skills)
    for skill, item, known_id in zip(skills, items, ids, strict=True):
        # The plugin a skill with no item follows: by its file (Codex says where), else by its
        # prefix when only one plugin has that name (two marketplaces may both have one).
        plugin_id = known_id
        if plugin_id is None and item is None and skill["plugin"]:
            named = [p.name for p in plugins if p.name.split("@")[0] == skill["plugin"]]
            plugin_id = named[0] if len(set(named)) == 1 else None
        found = _group(client, skill, item, plugins, plugin_id)
        if client == "codex" and found["kind"] == "plugin" and not skill["plugin_switch"]:
            # Codex: a skill of a plugin Kitden knows, with no item of its own (or one that is off),
            # takes the plugin's switch too, so its group and the estimate have it.
            known = _codex_plugin(plugins, found["key"].removeprefix("plugin:"))
            skill["plugin_switch"] = _codex_switch(known, inside)
            if skill["plugin_switch"] and skill["note"] == words.NOTE_PLUGIN:
                skill["note"] = words.NOTE_PLUGIN_SWITCH
        group = groups.setdefault(found["key"], found | {"switch": None, "skills": []})
        group.setdefault("why", None)
        group["skills"].append(skill["name"])
        if skill["plugin_switch"] and group["switch"] is None:
            group["switch"] = skill["plugin_switch"]
            group["why"] = None
        skill["group"] = found["key"]
    return list(groups.values())


def _before(estimate: dict, windows: list[dict]) -> str | None:
    """The estimate for the setup as it is, said beside the one after Apply when it differs from
    the last chat's own count (Kitden could not rebuild the chat): the change is then read
    estimate against estimate (02-N13). None when the counts agree."""
    fact = windows[0]["result"] if windows else None
    if fact is None or (estimate.get("misfit") or {}).get("n") == (fact.get("misfit") or {}).get(
        "n"
    ):
        return None
    return estimate["say"]


def _plugin_words(plugin_id: str) -> str:
    """ "Plugin garden", or "Plugin garden from your Claude account"."""
    name = plugin_id.split("@")[0]
    if plugin_id.endswith(FROM_APP):
        return words.SOURCE_ACCOUNT_PLUGIN.format(name)
    return words.SOURCE_PLUGIN.format(name)


def _plugin_note(note: str | None, offer: dict | None, plugin: Item | None = None) -> str | None:
    """The note of a plugin's part: its plugin's switch is here, or in the Library; a plugin of
    the Claude account with no switch says where it is turned on or off."""
    if note != words.NOTE_PLUGIN:
        return note
    if offer:
        return words.NOTE_PLUGIN_SWITCH
    if plugin is not None and is_account_plugin(plugin) and plugin.change_hint:
        return plugin.change_hint
    return note


def _outside(row: _Row, plugins: _Plugins) -> tuple[str | None, str | None]:
    """The source and the note of a listed skill with a prefix and no item: a part of a plugin
    Kitden knows, a skill of the Claude app, or of a plugin Kitden does not know."""
    prefix = row.name.rpartition(":")[0]
    if row.item is not None or not prefix:
        return None, None
    named = plugins.named(prefix)
    if named:
        return _plugin_words(named[0].name), words.NOTE_PLUGIN
    # checked 2026-11-24 (code.claude.com/docs/en/skills): the name is reserved for skills synced
    # from claude.ai, which the Claude app may give to Claude Code as a plugin.
    if prefix == "anthropic-skills":
        return words.SOURCE_APP, words.NOTE_APP
    return prefix, words.NOTE_OTHER_PLUGIN.format(prefix)


def _claude_key(files: list[Path], key: str):
    """The value of a top-level key in the winning settings file that has it."""
    read = Reader("claude_code")
    for path in reversed(files):
        settings = as_dict(read.json(path))
        if key in settings:
            return settings[key]
    return None


def _claude_fraction(files: list[Path]) -> float | None:
    """skillListingBudgetFraction: a number above 0 and at most 1; anything else is not set."""
    value = _claude_key(files, FRACTION_KEY)
    return value if _whole(value) and 0 < value <= 1 else None


def _claude_cap(files: list[Path]) -> int:
    """skillListingMaxDescChars: a positive whole number; anything else is the default."""
    value = _claude_key(files, CAP_KEY)
    if isinstance(value, int) and not isinstance(value, bool) and value > 0:
        return value
    return CLAUDE_DESCRIPTION_CAP


def _percent(fraction: float | None) -> str:
    """0.02 as "2%", 0.015 as "1.5%"."""
    return words.percent(fraction or CLAUDE_SHARE)


def _limit_file(files: list[Path]) -> Path | None:
    """The winning settings file that has skillListingBudgetFraction, whatever its value."""
    read = Reader("claude_code")
    return next((p for p in reversed(files) if FRACTION_KEY in as_dict(read.json(p))), None)


def _about(n: float) -> str:
    """A count to two figures: 14,237 as "14,000", 4,745 as "4,700"; at least 1."""
    whole = max(1, round(n))
    return f"{round(whole, 2 - len(str(whole))):,}" if whole >= 100 else str(whole)


def _asked_share(value) -> float | None:
    """The share a tray row asks for: a number above 0 and at most 1, or the default."""
    if value == "default":
        return CLAUDE_SHARE
    return value if _whole(value) and 0 < value <= 1 else None


def _limit_steps(
    points: list[tuple],
    now_used: int | None,
    n: int,
    unit: str,
    short_words: str,
    unknown_words: str | None = None,
) -> list[dict]:
    """Where the limit line can be dragged to and what each place gives, in words the page shows
    as they are (spec limit-line-control). `points`: (value, limit, short, used, head, now) per
    place, `value` as a tray row sends it, `limit` in the card's unit, `short` how many skills the
    limit would still cut and `used` what the list would send (both None with no estimate), and
    `head` the share or the limit in words; a seventh part, when there is one, is how many a count
    expects it to cut where `short` is not known. `n`: the skills on the list. `unknown_words`:
    what a place says whose `short` is not known."""
    out = []
    for value, limit, short, used, head, now, *more in points:
        about = more[0] if more else None
        parts = [head]
        if short is not None:
            fit = words.LIMIT_STEP_ALL.format(n=n)
            parts.append(fit if short == 0 else short_words.format(short=short, n=n))
        elif about:
            parts.append(words.LIMIT_STEP_ABOUT.format(short=about, n=n))
        elif unknown_words is not None:
            parts.append(unknown_words)
        if used is not None and now_used is not None and used != now_used:
            extra = used - now_used
            more = words.LIMIT_STEP_MORE if extra > 0 else words.LIMIT_STEP_LESS
            parts.append(more.format(n=_about(abs(extra)), unit=unit))
        step = {"value": value, "limit": limit, "short": short, "say": " · ".join(parts)}
        out.append(step | {"now": True} if now else step)
    return out


@dataclass(frozen=True)
class _Fits:
    """What a limit gives the next chats: by the rule, when it rebuilds the last chat's list, else
    by a count of what all descriptions need (`counted`)."""

    skills: list[ClaudeSkill]
    used: int  # characters the list uses at the limit now
    # The fit at a limit of this many characters. A count gives one only where everything fits:
    # it cannot say which descriptions a lower limit keeps.
    at: Callable[[int], ClaudeFit | None]
    not_needed: str | None  # why there is nothing to raise (None: everything fits already)
    lines: list[str]  # Details' quiet lines on what was counted
    counted: bool  # by a count, not by the rule
    # By a count, when the chat was sent under today's limit and the next chat adds no skill: how
    # many of its skills showed only a name, and are not Name only or Off now. The place of today
    # says it where the count cannot.
    short_now: int | None = None
    # By a count: about how many skills a limit leaves with only a name, where not all fit, and
    # what the list then uses.
    about: Callable[[int], tuple[int, int]] | None = None


def _left(fits: _Fits, fit: ClaudeFit | None, limit: int, here: bool = False) -> tuple:
    """How many skills a limit leaves with only a name: exactly (`short`), else about how many by
    a count (`about`); both None when neither is known. `here`: the limit now."""
    wanted = {s.id for s in fits.skills if not s.name_only}
    short = len(wanted - fit.full) if fit is not None else None
    if here and fit is None:
        short = fits.short_now
    about = fits.about(limit)[0] if short is None and fits.about else None
    return short, about


def _short(fits: _Fits, fit: ClaudeFit | None, limit: int, here: bool = False) -> int | None:
    """`_left` in one number: exact, else about."""
    short, about = _left(fits, fit, limit, here)
    return short if short is not None else about


def _about_used(fits: _Fits, pair: tuple[int, int], share: float) -> int:
    """By a count: about what the list uses at this share, where not all fit."""
    assert fits.about is not None
    return fits.about(claude_budget(*pair, share))[1]


def _count(point: tuple) -> int | None:
    """A place's count of skills with only a name: exact, else about."""
    return point[2] if point[2] is not None else point[6]


def _built_in_cause(skills: list[ClaudeSkill], budget: int) -> str | None:
    """Said under the verdict when no share fits everything and Claude Code's built-in skills,
    which always keep their description, take most of today's limit."""
    used = sum(
        len(s.label) + 4 + min(len(s.description or ""), CLAUDE_DESCRIPTION_CAP)
        for s in skills
        if s.always_full and not s.name_only
    )
    if used * 2 <= budget:
        return None
    return words.LIMIT_BUILT_IN_CAUSE.format(used=f"{min(used, budget):,}", limit=f"{budget:,}")


def _claude_steps(
    pair: tuple[int, int],
    share: float,
    fits: _Fits,
    back: bool,
    ups: list[tuple[float, ClaudeFit | None]],
) -> list[dict]:
    """The limit line's places for Claude Code: 1% when Back is offered and the shares on the list
    between it and the share now, the share now, and the shares above it Kitden offers (`ups`, as
    the suggestion ran them)."""

    def point(value, at: float, fit: ClaudeFit | None, head: str, here: bool = False) -> tuple:
        used = fit.used if fit is not None else None
        limit = claude_budget(*pair, at)
        short, about = _left(fits, fit, limit, here)
        return (value, limit, short, used, head, here, about)

    points = []
    if back:
        fit = fits.at(claude_budget(*pair, CLAUDE_SHARE))
        head = words.LIMIT_STEP_DEFAULT.format(share=_percent(None))
        points.append(point("default", CLAUDE_SHARE, fit, head))
        for at in shares_below(share):
            points.append(point(at, at, fits.at(claude_budget(*pair, at)), words.percent(at)))
    now = fits.at(claude_budget(*pair, share))
    head = words.LIMIT_STEP_NOW.format(share=_percent(share))
    points.append(point(share, share, now, head, True))
    points += [point(at, at, fit, words.percent(at)) for at, fit in ups]
    # Claude Code's rule can leave more skills with only a name at a larger share (longer
    # descriptions in, short ones out): such a place is skipped, so the line never cuts more.
    kept: list[tuple] = []
    for p in points:
        n, below = _count(p), _count(kept[-1]) if kept else None
        if p[5] or n is None or below is None or n <= below:
            kept.append(p)
    points = kept
    short, unknown = words.LIMIT_STEP_SHORT, words.LIMIT_STEP_NOT_ALL
    # The place of today costs nothing more, also where the count of it is not what the chat used.
    used = now.used if now is not None else fits.used
    # Of all the skills the next chats list, as the verdict and the window cards count.
    return _limit_steps(points, used, len(fits.skills), "characters", short, unknown)


def _claude_limit(
    home: Path,
    files: list[Path],
    setting: int | None,
    fraction: float | None,
    share: float,
    pair: tuple[int, int] | None,
    fits: _Fits | None,
    keep: bool = False,
) -> dict:
    """Details' "Skill list limit" (spec skill-list-limit): the limit now, the first share on
    Kitden's list (`CLAUDE_SHARES`) above it at which every description the limit cut fits, by
    the same rule as the verdict or else by a count (see `_Fits`), and what that costs; Back to
    the default when the user file has a higher share. `why`: why there is no suggestion. Skills
    set to Name only or Off stay as they are. `keep`: the line keeps its places with nothing to
    suggest (changes wait in the preview, so it must not go while the person works with it)."""
    holder = _limit_file(files)
    user = files[0]
    above = fraction is not None and fraction > CLAUDE_SHARE
    back = None
    if setting is None and holder == user and above:
        back = {"fraction": "default", "label": words.LIMIT_BACK.format(share=_percent(None))}
    limit = {"now": None, "offer": None, "back": back, "note": None, "why": None}
    limit |= {"param": "fraction", "steps": [], "cause": None}
    if setting is not None:
        return limit | {"back": None, "why": words.LIMIT_NOT_FIXED}
    if holder is not None and holder != user:
        place = home_path(str(holder), home)
        return limit | {"back": None, "why": words.LIMIT_NOT_PROJECT.format(file=place)}
    if pair is None or fits is None:
        return limit | {"why": words.LIMIT_NOT_ESTIMATED}
    budget = claude_budget(*pair, share)
    limit["now"] = words.LIMIT_NOW_DEFAULT if holder is None else words.CLAUDE_SETTING
    if fits.lines:
        limit["counted"] = fits.lines
    skills, now = fits.skills, fits.at(budget)
    wanted = {s.id for s in skills if not s.name_only}
    shows = back is not None or keep
    if now is not None and wanted <= now.full:
        all_fit: list[tuple[float, ClaudeFit | None]] = []
        if keep:
            all_fit = [(at, now) for at in shares_above(share)]
        steps = _claude_steps(pair, share, fits, back is not None, all_fit) if shows else []
        return limit | {"why": fits.not_needed, "steps": steps}
    # Every share on the list above today's, as the line can be dragged there. Once all fit, a
    # higher share sends the same list: the rule runs no more. Today's share may be off the list.
    ups: list[tuple[float, ClaudeFit | None]] = []
    found = None
    for at in shares_above(share):
        fit = found[1] if found else fits.at(claude_budget(*pair, at))
        ups.append((at, fit))
        if found is None and fit is not None and wanted <= fit.full:
            found = (at, fit)
    n = len(skills)
    if found is None:
        # Nothing on the list fits everything: the largest share the line keeps, when it leaves
        # fewer skills with only a name than today's limit (round 3, R01).
        steps = _claude_steps(pair, share, fits, back is not None, ups)
        top = next((at for at, _ in reversed(ups) if any(s["value"] == at for s in steps)), None)
        fit_top = dict(ups).get(top) if top is not None else None
        # How many each leaves with only a name: by the rule, else about how many by a count,
        # which cannot say which (round 4, B1).
        left_now = _short(fits, now, budget, True)
        left = _short(fits, fit_top, claude_budget(*pair, top)) if top is not None else None
        best = None
        if top is not None and left is not None and left_now is not None:
            best = (top, fit_top, left) if left < left_now else None
        if best is None:
            more = ups if keep else []
            steps = _claude_steps(pair, share, fits, back is not None, more) if shows else []
            # The real reason, as the guide gives it: the most Kitden offers is set already; or
            # it gives no more skills a description than today's limit, and where even then no
            # skill keeps one, the names alone fill the list (round 4, 02 N3, N5).
            shorten = {s.id for s in skills if not s.name_only and not s.always_full}
            fill = top is not None and left is not None and shorten and left >= len(shorten)
            if top is None:
                most = words.percent(CLAUDE_SHARES[-1])
                why = words.LIMIT_AT_MOST.format(most=most, share=words.percent(share))
            elif fill:
                why = words.LIMIT_NAMES_FILL.format(share=words.percent(top))
            elif left is None or left_now is None:
                why = words.LIMIT_NOT_ESTIMATED
            else:
                why = words.LIMIT_NOT_MORE.format(top=words.percent(top), now=_percent(share))
            said = {"why": why, "steps": steps, "cause": _built_in_cause(skills, budget)}
            return limit | said | ({"names_fill": True} if fill else {})
        offered, fit_top, leaves = best
        limit["steps"] = steps
        shown = words.percent(offered)
        about = fit_top is None
        some = words.LIMIT_FITS_ABOUT if about else words.LIMIT_FITS_SOME
        say = some.format(share=shown, short=leaves, n=n)
        # By a count, the list at a limit it does not fit fills it to within one description.
        used = fit_top.used if fit_top is not None else _about_used(fits, pair, offered)
        limit["cause"] = _built_in_cause(skills, budget)
    else:
        offered, fit = found
        limit["steps"] = _claude_steps(pair, share, fits, back is not None, ups)
        shown = words.percent(offered)
        say = (words.LIMIT_FITS_ALL if n > 1 else words.LIMIT_FITS_ONE).format(share=shown, n=n)
        leaves, about = 0, False
        used = fit.used
    extra = used - fits.used
    cost = words.LIMIT_COST.format(chars=_about(extra), tokens=_about(extra / pair[1]))
    note = words.LIMIT_NOTE
    if any(s.name_only for s in skills):
        note = f"{words.LIMIT_KEEPS_CHOSEN} {note}"
    offer = {"fraction": offered, "label": words.LIMIT_SET.format(share=shown), "say": say}
    if leaves:
        offer["leaves"] = leaves
    if about:
        offer["about"] = True
    return limit | {"offer": offer | {"cost": cost}, "note": note}


def _share_then(
    rows, states, weights, model: tuple[int, int], share: float, sent_full: frozenset[str], cap: int
) -> float | None:
    """The share the chat was sent under, when today's does not give its list: the default, or
    a share Kitden offers, whose limit rebuilds what the chat sent. None when none does."""
    for then in CLAUDE_SHARES:
        if same_share(then, share):
            continue
        if _claude_gives(rows, states, weights, claude_budget(*model, then), sent_full, cap):
            return then
    return None


def _list_ends_at(rows, states, budget: int, cap: int) -> bool:
    """The chat's list stops at this limit, whatever the order descriptions are dropped in: the
    room left is less than every description that was not sent. False when it dropped none whose
    size is known: then the list says nothing of the limit. A description's size is its file's;
    with no file, that of the text an earlier chat sent (`earlier`, a built-in skill).

    # checked 2026-11-24 (real log, Claude Code 2.1.330): the client let a list of 30,009
    # characters through 30,000. So up to 0.2% over is still at the limit.
    """
    listed = [r for r in rows if not r.added]
    used = sum(len(r.shown or r.name) + (2 if r.sent is None else 4 + len(r.sent)) for r in listed)
    used += max(0, len(listed) - 1)
    # An empty description has nothing to drop. One longer than the default cap (the cap is a
    # setting) counts at that: a huge one would have no room at several limits.
    dropped = [
        min(len(text), cap, CLAUDE_DESCRIPTION_CAP)
        for r in listed
        if r.sent is None
        and states[r.key] != "name-only"
        and (text := r.full if r.full is not None else r.earlier)
    ]
    return bool(dropped) and -(budget // 500) <= budget - used < min(dropped) + 2


def _share_counted(rows, states, model: tuple[int, int], share: float, cap: int) -> float | None:
    """As `_share_then`, for a chat no limit rebuilds: the share at whose limit its list ends."""
    for then in CLAUDE_SHARES:
        if same_share(then, share):
            continue
        if _list_ends_at(rows, states, claude_budget(*model, then), cap):
            return then
    return None


def _longer_now(row: _Row, cap: int) -> bool:
    """The skill's file has a longer description than the chat sent (changed since, or the cap
    was raised)."""
    return bool(row.full and row.sent is not None and min(len(row.full), cap) > len(row.sent))


def _claude_count(
    rows, states, budget: int, cap: int
) -> tuple[list[ClaudeSkill], ClaudeFit | None]:
    """The list's skills in these states, and the fit when every description fits in the limit.

    Whether everything fits does not depend on the order descriptions are dropped in, so this
    holds also when the rule does not rebuild the chat. The count and the comparison are the
    rule's own (`size <= budget` in claude_rule), with no margin: the client let 30,009 through
    30,000 (see `_list_ends_at`), but Kitden claims no fit its own count is over.
    A description counts as the chat sent it, or as its file is now when that is longer. A
    built-in skill's that the chat did not send counts as an earlier chat sent it (`earlier`).
    One that Kitden cannot find counts at the cap, the worst case; it stops just past the limit,
    as in `_claude_gives`."""
    skills, fit = _claude_count_run(rows, states, budget, cap)
    return skills, fit if fit.size <= budget else None


def _as_counted(row: _Row, cap: int) -> _Row:
    """The row with the description the count takes for it (see `_claude_count`)."""
    if _longer_now(row, cap):
        return replace(row, sent=row.full)
    if row.sent is None and row.full is None and row.earlier is not None:
        return replace(row, sent=row.earlier)
    return row


def _claude_count_run(rows, states, budget: int, cap: int) -> tuple[list[ClaudeSkill], ClaudeFit]:
    """The rule's run that `_claude_count` judges, also where not everything fits."""
    rows = [_as_counted(r, cap) for r in rows]
    run = _claude_run(rows, states, {}, budget, "x" * min(cap, budget + 1), cap=cap)
    assert run is not None  # every size is given
    return run


def _claude_counted(
    rows,
    extras,
    states,
    budget: int,
    used: int,
    sent: frozenset[str],
    changed: bool,
    cap: int,
    same_limit: bool,
    replayed: bool,
    weights: dict[str, float] | None = None,
) -> _Fits:
    """`_Fits` by count, at today's limit `budget`. `used`: what the chat's list used. `sent`: the
    skills it sent inside its limit, when no setting changed since: it shows that they fit.
    `extras`: the skills that were not in its list. `changed`: the limit was changed after it.
    `same_limit`: the chat was sent under today's limit, and no change in the preview waits.
    `replayed`: the rule rebuilds the chat; only a size it needs for the next ones is missing.
    `weights`: each skill's use, for about how many a limit leaves with only a name."""
    # A skill the chat sent, off or Name only now, leaves room: the chat's numbers say less then.
    same_limit = same_limit and not any(
        r.sent is not None and states[r.key] in ("off", "name-only") for r in rows
    )
    listed = {r.key for r in rows}
    chat = rows
    rows = [*rows, *extras]
    skills, run = _claude_count_run(rows, states, budget, cap)
    wanted = frozenset(s.id for s in skills if not s.name_only)
    # What the list uses at today's limit: the chat's own number when it was sent under it (the
    # limit does not count the skills added during the chat, so the list may have used more).
    # Else the count's estimate: which descriptions the limit keeps is not known, but what the
    # list uses is within one description of the limit.
    now_used = min(used, budget) if same_limit else run.used

    def at(limit: int) -> ClaudeFit | None:
        fit = _claude_count(rows, states, limit, cap)[1]
        if fit is None and wanted <= sent and limit >= budget:
            return ClaudeFit(wanted, frozenset(s.id for s in skills) - wanted, used, used)
        return fit

    bare = [
        r
        for r in rows
        if r.sent is None and r.full is None and states[r.key] not in ("off", "name-only")
    ]
    unknown = sum(r.earlier is None for r in bare)
    earlier = len(bare) - unknown
    lines = [] if replayed else [words.LIMIT_COUNTED]
    if unknown:
        line = _many(unknown, words.LIMIT_COUNTED_ONE, words.LIMIT_COUNTED_MANY)
        lines.append(line.format(n=unknown, cap=f"{cap:,}"))
    if earlier:
        line = _many(earlier, words.LIMIT_EARLIER_ONE, words.LIMIT_EARLIER_MANY)
        lines.append(line.format(n=earlier))
    lines += _added_lines(extras, states)
    all_sent = wanted & listed <= {r.key for r in rows if r.sent is not None}
    # Everything fits: nothing to say (no "no new limit" line).
    why = None if changed or all_sent else words.LIMIT_NOT_WHY
    # The chat's own list says how many show only a name at today's limit, while no skill joins.
    short_now = None
    if same_limit and not any(states[r.key] != "off" for r in extras):
        names = sum(r.sent is None and states[r.key] not in ("off", "name-only") for r in chat)
        short_now = names or None

    def about(limit: int) -> tuple[int, int]:
        bad, _, used = _claude_about(rows, states, weights or {}, limit, cap)
        return bad, used

    return _Fits(skills, now_used, at, why, lines, True, short_now, about)


def _claude_about(rows, states, weights, budget: int, cap: int) -> tuple[int, int, int]:
    """About how many of the skills listed show only a name at this limit, by a count: the rule,
    with each description as `_claude_count` takes it and each skill's use. Which ones is not
    known, as the rule does not rebuild the chat; how many is close. And how many are listed, and
    what the list uses."""
    rows = [_as_counted(r, cap) for r in rows]
    run = _claude_run(rows, states, weights, budget, "x" * min(cap, budget + 1), cap=cap)
    assert run is not None  # every size is given
    skills, fit = run
    return len(skills) - len(fit.full) - sum(s.name_only for s in skills), len(skills), fit.used


def _added_lines(extras, states) -> list[str]:
    """Details' line on the skills the next chat lists and the last chat did not."""
    n = sum(states[r.key] != "off" for r in extras)
    return [_many(n, words.LIMIT_ADDED_ONE, words.LIMIT_ADDED_MANY).format(n=n)] if n else []


def _claude_usage(claude: ClaudeFolder) -> dict[str, tuple[int, int]]:
    """Each skill's use count and last use (ms), as Claude Code keeps them.

    # checked 2026-11-09 (real ~/.claude.json): skillUsage maps a skill's name, as the log
    # writes it (plugin prefix too), to {usageCount, lastUsedAt (ms)}.
    """
    state = as_dict(Reader("claude_code").json(claude.state))
    usage = {}
    for name, entry in as_dict(state.get("skillUsage")).items():
        count, last = as_dict(entry).get("usageCount"), as_dict(entry).get("lastUsedAt")
        if _whole(count) and _whole(last):
            usage[name] = (count, last)
    return usage


def _claude_weights(claude: ClaudeFolder, at_ms: int) -> dict[str, float]:
    """Each skill's use, aged from the chat's time."""
    return {
        name: claude_weight(count, last, at_ms)
        for name, (count, last) in _claude_usage(claude).items()
    }


def _used(usage: dict[str, tuple[int, int]], name: str) -> str:
    """A skill's line in its Details: "6 times, last Oct 1", or that Claude Code has no record."""
    if name not in usage:
        return words.USED_NONE
    count, last = usage[name]
    try:
        n = int(count)
    except (ValueError, OverflowError):  # NaN or infinity in the file
        return words.USED_NONE
    try:
        day = datetime.fromtimestamp(last / 1000).astimezone()
    except (ValueError, OverflowError, OSError):  # a time Kitden cannot read: the count only
        return _many(n, words.USED_ONE_NO_DATE, words.USED_MANY_NO_DATE).format(n=f"{n:,}")
    date = f"{MONTHS[day.month - 1]} {day.day}"
    return _many(n, words.USED_ONE, words.USED_MANY).format(n=f"{n:,}", date=date)


def _claude_run(
    rows,
    states,
    weights,
    budget,
    unknown: str | None = None,
    *,
    as_sent: bool = False,
    cap: int = CLAUDE_DESCRIPTION_CAP,
) -> tuple[list[ClaudeSkill], ClaudeFit] | None:
    """The rule on the list's skills in these states; None when a size is not known.
    `unknown` stands in for a description Kitden cannot find. `as_sent`: as in the chat itself,
    where the skills added during it were sent whole, outside the limit."""
    skills = [
        ClaudeSkill(
            r.name,
            r.sent if r.sent is not None else r.full if r.full is not None else unknown,
            r.always_full,
            states[r.key] == "name-only",
            weights.get(r.name, 0.0),
            r.shown,
            r.key,
        )
        for r in rows
        if states[r.key] != "off" and not (as_sent and r.added)
    ]
    try:
        fit = claude_rule(skills, budget, cap)
    except ValueError:
        return None
    if as_sent:
        late = {r.key for r in rows if r.added and states[r.key] != "off"}
        fit = replace(fit, full=fit.full | late)
    return skills, fit


def _claude_gives(rows, states, weights, budget, sent_full: frozenset[str], cap: int) -> bool:
    """This limit rebuilds the sent list, whatever the size of a description Kitden cannot find.

    The rule gives the same list with every such description empty and with every one at the
    cap, so it gives it for any size between: a skill that fits at the cap fits when smaller,
    and one that does not fit when all are empty never fits. A description longer than the whole
    limit cannot fit either way, so the longer one stops just past the limit: the cap is a
    setting, and a huge number in it must not make a huge text."""
    for unknown in ("", "x" * min(cap, budget + 1)):
        run = _claude_run(rows, states, weights, budget, unknown, as_sent=True, cap=cap)
        if run is None or run[1].full != sent_full:
            return False
    return True


def _unchanged(files: list[Path], at_ms: int) -> bool:
    """No settings file changed after the chat, so the skills' states today were its states.
    A file removed since is not seen."""
    for path in files:
        try:
            if path.stat().st_mtime * 1000 > at_ms:
                return False
        except OSError:  # no such file
            continue
    return True


def _chosen(
    rows, states, weights, budget, checked: bool, settled: bool, cap: int
) -> tuple[set[str], bool]:
    """The skills that showed only a name because they were set to Name only, not because of
    the limit; and True when Kitden can tell only that they are set so now.

    Kitden cannot see past settings. It knows a skill was Name only at the chat when no settings
    file changed since (`settled`), or when the rule, with that skill on, would not rebuild the
    list: only its setting explains it. When the limit alone explains it, it stays a misfit.
    Without a check Kitden says only that it is set to Name only now."""
    named = {r.key for r in rows if r.sent is None and states[r.key] == "name-only"}
    if not named or settled:
        return named, False
    if not checked:
        return named, True
    sent_full = frozenset(r.key for r in rows if r.sent is not None)
    needed = set()
    for key in named:
        run = _claude_run(rows, states | {key: "on"}, weights, budget, as_sent=True, cap=cap)
        if run is not None and run[1].full != sent_full:
            needed.add(key)
    return needed, False


def _claude_fact(
    rows: list[_Row],
    when: str,
    chosen: set[str],
    now: bool,
    cap: int,
    lead: str = words.LEAD_YOURS,
) -> dict:
    """What the last chat sent: characters per skill sent, and those of descriptions not sent.
    Only the log counts. `chosen` showed only a name by their setting (see `_chosen`): they are
    told apart and are no misfit. The misfit names the other skills that showed only a name."""
    sent: dict[str, int] = {}
    over: dict[str, int] = {}
    names = 0
    for r in rows:
        if r.sent is not None:
            # The log's own length: the cap may have been another one when the chat was sent.
            sent[r.key] = len(r.shown or r.name) + 4 + len(r.sent)
            continue
        names += len(r.shown or r.name) + 2
        if r.full is not None and r.key not in chosen:
            over[r.key] = min(len(r.full), cap) + 2
    used = sum(sent.values()) + names + max(0, len(rows) - 1)
    n, picked = len(rows), len(chosen)
    bad = n - len(sent) - picked
    misfit = None
    links = []
    if bad:
        short = words.CLAUDE_SHORT_NAMES.format(bad=bad, n=n)
        skills, them = _many(n, "skill", "skills"), _many(bad, "it", "them")
        count = words.CLAUDE_NAMES_COUNT.format(bad=bad, n=n, skills=skills)
        say = words.CLAUDE_NAMES_ONLY.format(lead=lead, when=when, count=count, them=them)
        missed = [r for r in rows if r.sent is None and r.key not in chosen]
        misfit = {"kind": "name", "n": bad, "names": [r.name for r in missed]}
        links.append(_link(count, [r.key for r in missed]))
    else:
        short = words.CLAUDE_SHORT_ALL.format(n=n)
        say = _many(n, words.CLAUDE_ONE_SENT, words.CLAUDE_ALL_SENT).format(
            lead=lead, when=when, n=n
        )
    if picked:
        more = words.CLAUDE_MORE.format(n=picked) if bad else str(picked)
        count = words.CLAUDE_CHOSEN_COUNT.format(chosen=more)
        rest = (words.CLAUDE_SET_NOW if now else words.CLAUDE_CHOSEN).format(
            count=count, are=_many(picked, "is", "are")
        )
        links.append(_link(count, [r.key for r in rows if r.key in chosen]))
        if bad:
            say = f"{say} {rest}"
        else:
            but = _many(n, words.CLAUDE_ONE_SENT_BUT, words.CLAUDE_ALL_SENT_BUT)
            say = but.format(lead=lead, when=when, n=n, rest=rest)
    result = {"short": short, "say": say, "sent": sent, "over": over, "used": used, "links": links}
    return result | {"size": used + sum(over.values()), "room": None, "misfit": misfit}


def _claude_estimate(
    skills: list[ClaudeSkill], fit: ClaudeFit, on: str, frame: str, cap: int
) -> dict:
    sent = {}
    over = {}
    for s in skills:
        if s.id in fit.full:
            sent[s.id] = len(s.label) + 4 + min(len(s.description or ""), cap)
        elif not s.name_only:
            over[s.id] = min(len(s.description or ""), cap) + 2
    n = len(skills)
    chosen = sum(s.name_only for s in skills)
    bad = n - len(fit.full) - chosen
    links = []
    if bad:
        skills_word, them = _many(n, "skill", "skills"), _many(bad, "it", "them")
        count = words.CLAUDE_WOULD_DROP_COUNT.format(bad=bad, n=n, skills=skills_word)
        body = words.CLAUDE_WOULD_DROP.format(on=on, count=count, them=them)
        missed = [s.id for s in skills if s.id not in fit.full and not s.name_only]
        links.append(_link(count, missed))
    elif chosen:
        them = "1 skill shows" if chosen == 1 else f"{chosen} skills show"
        count = words.CLAUDE_WOULD_CHOSEN_COUNT.format(chosen=them)
        body = words.CLAUDE_WOULD_KEEP_CHOSEN.format(on=on, count=count)
        links.append(_link(count, [s.id for s in skills if s.name_only]))
    else:
        body = words.CLAUDE_WOULD_KEEP.format(on=on)
    short = words.CLAUDE_WOULD_SHORT.format(bad=bad, n=n) if bad else words.WOULD_FIT.format(n=n)
    say = frame.format(body)
    result = {"short": short, "say": say, "sent": sent, "over": over, "links": links}
    misfit = {"kind": "name", "n": bad} if bad else None
    return result | {"used": fit.used, "size": fit.size, "room": None, "misfit": misfit}


def _claude_note(
    row: _Row,
    state: str,
    side: int | None,
    size: int,
    explained: bool = True,
    can_free: bool = True,
    cap: int = CLAUDE_DESCRIPTION_CAP,
    fix: str | None = None,
) -> str | None:
    """`explained`: the limit rebuilds the list, so it is why a description is missing.
    `can_free`: some skill with a description has a switch. `fix`: what the suggested limit
    does for a skill with no room."""
    if state == "off":
        return words.NOTE_OFF
    if row.item is None and not _ruled(row):
        return words.NOTE_BUILT_IN if row.built_in else words.NOTE_NO_ITEM
    if state in ASKED:
        return words.NOTE_ONLY_ASKED
    if side is None:
        return words.NOTE_NOT_LISTED
    if row.item is not None and from_plugin(row.item):
        return words.NOTE_PLUGIN
    if state == "name-only":
        return words.NOTE_NAME_ONLY
    if side == 0:
        return words.NOTE_FREES.format(n=f"{min(size, cap) + 2:,}")
    if not explained:
        return words.NOTE_NOT_SENT
    if fix is not None:  # the fix Context names under the verdict
        return f"{words.NOTE_NO_ROOM} {fix}"
    return f"{words.NOTE_NO_ROOM} {words.NOTE_FREE_ROOM}" if can_free else words.NOTE_NO_ROOM


def _model_name(model: str | None) -> str | None:
    """ "Opus 5.5" for claude-opus-5-5; any other id as it is."""
    parts = (model or "").split("-")
    if len(parts) >= 3 and parts[0] == "claude":
        numbers = [p for p in parts[2:] if p.isdigit() and len(p) <= 2]
        return f"{parts[1].capitalize()} {'.'.join(numbers)}".strip()
    return model


def _claude_rows(
    inventory, home: Path, claude: ClaudeFolder, found: SentList
) -> tuple[list[_Row], dict[str, Item], dict[str, Item]]:
    """A row per skill of the chat's list, each with its file as it is now; and the skills
    loaded and off in the chat's folder, by name. Context and the chat comparison read them so."""
    client = "claude_code"
    # The chat's own folder: its project's skills were in its list.
    items = _skills(inventory, client, found.folder)
    loaded = {_name(client, i): i for i in items}
    turned_off = _off_skills(inventory, client, found.folder)
    by_name = turned_off | loaded
    mine = _own_entries(found.skills, by_name)
    rows = []
    for at, (name, text) in enumerate(found.skills):
        item = by_name.get(name) if mine.get(name, at) == at else None
        path = item.source.path if item else _app_path(home, claude, name)
        rows.append(
            _claude_row(
                name, text, item, path, shown=found.shown.get(name, ""), added=name in found.added
            )
        )
    return rows, loaded, turned_off


def _claude(
    inventory,
    home: Path,
    claude: ClaudeFolder,
    folder: str | None,
    draft: dict,
    anywhere: bool,
    asked=None,
    chat: str = "",
) -> dict:
    """`asked`: the skill list's share a tray row asks for (a number or "default"). `chat`: the
    id of a chat picked from the menu (`_pick`)."""
    client = "claude_code"
    found = default_chat("claude_code", claude.config, folder, anywhere)
    if found is None or isinstance(found, Unreadable):
        lede = _claude_lede(_claude_files(home, claude, folder))
        return _no_list(client, _skills(inventory, client, folder), found, lede)
    shown, chat_card, lead = _pick(client, claude.config, found, folder, chat)
    found = shown if isinstance(shown, SentList) else found
    on_pick = chat_card["picked"]
    if not found.skills:
        return _disk_card(client, [], words.NOTHING_TO_FIT, [])
    # The day the user last typed in the chat names it; the list's own time is what is compared.
    date, at_ms = _when(found.typed or found.at)[0], _when(found.at)[1]
    rows, loaded, turned_off = _claude_rows(inventory, home, claude, found)
    by_name = turned_off | loaded
    plugins = _claude_plugins(inventory, home, claude, found.folder)
    # The skills there that the last chat's list does not hold: the next chat lists them, unless
    # they are off or only asked for.
    listed = {r.name for r in rows}
    in_list = {r.item.id for r in rows if r.item is not None}
    # The Claude app gives the plugins of the Claude account only to its own chats: after a
    # terminal chat they are not the next chat's (the terminal gets them as `@synced` copies,
    # which Kitden does not read; claude_account.py).
    app_chat = found.surface == INTERACTIVE["claude-desktop"]
    extras = [
        _claude_row(name, None, item, item.source.path)
        for name, item in loaded.items()
        if (name not in listed or item.id not in in_list)
        and (app_chat or not (plugin_of(item) or "").endswith(FROM_APP))
    ]
    files = _claude_files(home, claude, found.folder)
    # A picked project with no chat of its own shows the last chat there is; its own settings
    # still say its limit (the lede), and where its own file sets the share, that file wins: no
    # new limit in the user's file is offered for it.
    picked = _claude_files(home, claude, folder) if folder and folder != found.folder else files
    limit_files = picked if _limit_file(picked) not in (None, picked[0]) else files
    rules = _built_in_rules(files)
    # `always_full` is checked against each chat: a wrong name here and the rule no longer
    # rebuilds the list.
    rows = [_tagged(r) for r in rows]
    # Off before the chat, so in no list: they wait on the page, and count once the tray turns one
    # on. Your own skills, the built-in ones a setting keeps out, and those of a plugin that is off
    # when Kitden has its switch: the switch brings them back together.
    waiting = [
        _claude_row(name, None, item, item.source.path)
        for name, item in turned_off.items()
        if name not in listed
        and name not in loaded
        and (not from_plugin(item) or plugins.of(_Row(name, None, item, None)) is not None)
    ]
    waiting += [
        _tagged(_Row(name, None, None, None))
        for name, (state, _) in rules.items()
        if state in ("off", *ASKED) and name not in listed and name not in by_name
    ]
    rows_now = [*rows, *extras, *waiting]
    # From here a skill goes by its key, not its name: two rows may have one name.
    names = _keyed(rows_now)
    # A skill of the chat's list that is gone since: not built in, not the app's, not a plugin's,
    # and no file now. The next chats do not list it, as if it were off; the page leaves it out.
    gone = {
        r.key
        for r in rows
        if r.item is None and r.full is None and not r.built_in and ":" not in r.name
    }
    # Today's states; and those of the chat as far as its list tells: what it lists was not off,
    # and what it sent with a description was not Name only.
    states = {r.key: _row_state(r, rules, plugins) for r in rows_now}
    then = states | {
        r.key: "on"
        for r in rows
        if states[r.key] == "off" or (states[r.key] == "name-only" and r.sent is not None)
    }
    not_loaded = _not_loaded(inventory, client, found.folder, loaded)
    theirs: set[str] = set()
    if folder and folder != found.folder:
        # A picked project with no chat of its own: the list and the check of it are the chat's,
        # and each skill's state is the picked project's, as the Library and Details give it
        # (round 5, N1): its user skills as its own settings leave them, its rules for the
        # built-in skills, and off what it does not load. Another project's own skills are not on
        # its page, as in its Library.
        raw = {i.id: i for i in inventory.items}
        for r in rows_now:
            if r.item is not None and r.item.id in raw:
                r.item = in_project(raw[r.item.id], folder)
        rules = _built_in_rules(picked)
        plugins = _claude_plugins(inventory, home, claude, folder)
        here = {_name(client, i): i for i in _skills(inventory, client, folder)}
        not_loaded = _not_loaded(inventory, client, folder, here)
        theirs = {
            r.key for r in rows_now if r.item is not None and r.item.project not in (None, folder)
        }
        states = {
            r.key: "off"
            if r.name in not_loaded or r.key in theirs
            else _row_state(r, rules, plugins)
            for r in rows_now
        }
    off = {r.key for r in rows_now if r.name in not_loaded or states[r.key] in ASKED} | gone
    # What the next chats list: today's skills, in today's states (`rows_now`); and what they list
    # once the preview's changes are applied.
    states_now = states | dict.fromkeys(off, "off")
    changes = _changes(draft, states, SWITCHES[client])
    states_next = states_now | changes
    weights = _claude_weights(claude, at_ms)

    setting = _claude_setting(files)
    fraction = _claude_fraction(files)
    # checked 2026-11-24 (Claude Code 2.1.311): with both set, the fixed budget is the limit; the
    # list was the same with and without the share.
    by_fraction = setting is None and fraction is not None
    share = fraction if by_fraction and fraction is not None else CLAUDE_SHARE
    cap = _claude_cap(files)
    model = CLAUDE_WINDOWS.get(found.model or "")
    window = model[0] if model else None
    budget = setting if setting is not None else (claude_budget(*model, share) if model else None)
    base = _claude_run(rows_now, states_now, weights, budget, cap=cap) if budget else None
    sent_full = frozenset(r.key for r in rows if r.sent is not None)
    # A gone skill that showed only a name has no size now. The rule gives the others the same
    # whether its description was dropped or it was Name only: its entry is the name either way.
    then_known = then | {r.key: "name-only" for r in rows if r.key in gone and r.sent is None}
    as_sent = (
        _claude_run(rows, then_known, weights, budget, as_sent=True, cap=cap) if budget else None
    )
    checked = as_sent is not None and as_sent[1].full == sent_full
    # Settings changed after the chat: the share may differ from the one the chat was sent
    # under. When another share rebuilds the chat's list, the chat's card shows that limit, and
    # the estimates use today's (`changed`).
    moved = not _unchanged(files, at_ms)
    then_share = None
    if setting is None and model and not checked and moved:
        then_share = _share_then(rows, then_known, weights, model, share, sent_full, cap)
        checked = then_share is not None and base is not None
    # The log does not say the window: take the only one whose limit rebuilds the list.
    worked_out = two_limits = False
    rate = 0
    # The window and characters per token the limit is worked out from; None with a fixed limit.
    pair = model if setting is None else None
    if setting is None and not checked:
        fits = [
            candidate
            for candidate in CLAUDE_CANDIDATES
            if _claude_gives(
                rows, then_known, weights, claude_budget(*candidate, share), sent_full, cap
            )
        ]
        if len({size for size, _ in fits}) == 1:
            worked_out = True
            window, rate = fits[0]
            two_limits = len(fits) > 1
            budget = None if two_limits else claude_budget(*fits[0], share)
            pair = None if two_limits else fits[0]
            # None when a size is not known: the window is sure, an estimate is not.
            base = _claude_run(rows_now, states_now, weights, budget, cap=cap) if budget else None
            checked = base is not None

    # A built-in skill has no file: when the rule cannot rebuild the chat, the place its list
    # stops at and the count take its description from an earlier chat's list. Not in `full`,
    # which is what is on disk: the rule stays exact and never reads it.
    # A change in the preview may turn on a skill whose size is not known: then the next chats are
    # counted too.
    ruled = base
    if changes and budget:
        ruled = _claude_run(rows_now, states_next, weights, budget, cap=cap)
    if setting is None and not (checked and base is not None and ruled is not None):
        bare = [r for r in (*rows, *waiting) if r.built_in and r.full is None and r.sent is None]
        found_earlier = earlier_descriptions(claude.config, {r.name for r in bare})
        for r in bare:
            r.earlier = found_earlier.get(r.name)

    # The limit the chat was sent under: today's, the share found above, or not known when the
    # settings changed since and nothing rebuilds the chat's list (then no limit line is drawn).
    then_budget = budget
    unsure = moved and not checked and then_share is None and pair is not None
    if unsure and budget is not None and not _list_ends_at(rows, then, budget, cap):
        # The rule cannot say; the place where the chat's list stops can (`_list_ends_at`). When
        # the settings have a share it does not stop at, and it stops at another share's limit,
        # that share was set since. (A window worked out from the list gives it at today's.)
        then_budget = None
        if by_fraction and not worked_out and model:
            then_share = _share_counted(rows, then, model, share, cap)
    if then_share is not None and model:
        then_budget = claude_budget(*model, then_share)
    when = _on_date(date)
    settled = bool(date) and not moved
    chosen, now = _chosen(rows, then, weights, then_budget, checked, settled, cap)
    fact = _claude_fact(rows, when, chosen, now, cap, lead)
    misfit = fact["misfit"] is not None
    if checked and not misfit and then_budget is not None:
        left = f"{then_budget - fact['used']:,}"
        fact["room"] = words.ROOM_LEFT.format(left=left, unit="characters")
    if setting is not None:
        title = words.LIMIT_TITLE.format(n=f"{setting:,}", unit="characters")
        models = words.CLAUDE_SETTING
    else:
        title = words.WINDOW_TITLE.format(size=_size(window)) if window else words.UNKNOWN_WINDOW
        source = words.WORKED_OUT if worked_out else None
        models = " · ".join(p for p in (_model_name(found.model), found.surface, source) if p)
    tag = _tag(date, found.folder, folder, found.kind, on_pick)
    then_shown = None if setting is not None else _percent(then_share or share)
    windows = [_window_card(title, models, tag, then_budget, fact, then_shown)]

    # What the next chats get at each limit, in these states: by the rule, or by a count when the
    # rule does not rebuild the chat (or cannot run) but its limit is known.
    def fits_in(states: dict[str, str], run: tuple | None, waits: bool) -> _Fits | None:
        if pair is None or budget is None:
            return None
        new = [*extras, *waiting]
        if checked and run is not None:
            return _Fits(
                run[0],
                run[1].used,
                lambda limit: claude_rule(run[0], limit, cap),
                None,
                _added_lines(new, states),
                False,
            )
        # What the chat sent inside its limit, when no setting changed since.
        late = {r.key for r in rows if r.added or _longer_now(r, cap)}
        known = frozenset() if moved else sent_full - late
        is_new = then_share is not None
        same = then_budget == budget and not waits
        return _claude_counted(
            rows, new, states, budget, fact["used"], known, is_new, cap, same, checked, weights
        )

    fits_now = fits_in(states_now, base, False)
    fits_next = fits_in(states_next, ruled, True) if changes else fits_now
    counted = fits_now is not None and fits_now.counted
    # A count holds for the next chats unless the chat itself goes against it: the list it sent has
    # room for everything by the count and was not sent whole, or the other way round.
    holds = then_budget is None
    if counted and then_budget is not None:
        first = [r for r in rows if not r.added]
        whole = all(r.sent is not None or then[r.key] == "name-only" for r in first)
        holds = whole == (_claude_count(first, then, then_budget, cap)[1] is not None)
    with_limit = words.WITH_LIMIT if setting is not None else _on(window)

    def count_says(states: dict[str, str], limit: int, frame: str) -> dict:
        """The estimate for a limit by a count: `result` is None where not everything fits."""
        skills, fit = _claude_count(rows_now, states, limit, cap)
        if fit is None:
            # Which descriptions fit is not known; about how many do is.
            bad, n, _ = _claude_about(rows_now, states, weights, limit, cap)
            some = _many(n, "skill", "skills")
            body = words.CLAUDE_WOULD_DROP_ABOUT.format(on=_on(window), bad=bad, n=n, skills=some)
            return {"say": frame.format(body), "result": None, "full": frozenset()}
        result = _claude_estimate(skills, fit, _on(window), frame, cap)
        return {"say": result["say"], "result": result, "full": fit.full}

    # The next chats list other skills than this list, or in other states: some came or went, or
    # were added during the chat (sent whole, outside the limit).
    listed_then = {r.key: then[r.key] == "name-only" for r in rows}
    listed_now = {key: s == "name-only" for key, s in states_now.items() if s != "off"}
    other_skills = listed_now != listed_then or any(r.added and r.key in listed_now for r in rows)
    # A skill the fact counts as cut by the limit is Name only now. Whether it was so in the chat
    # Kitden cannot tell (`_chosen`): it gives the estimate and does not say that a skill changed.
    cut_now_named = any(
        r.sent is None and listed_now.get(r.key) and r.key not in chosen for r in rows
    )
    # What Kitden expects from the setup as it is now, said under the chat's verdict; the picture
    # follows it.
    changed, expected = [], None
    say = None
    # By a count, the settings changed after the chat and Kitden cannot tell the limit that chat
    # had: the estimate at today's limit, as a rebuilt chat gets after a new limit (round 4, B4).
    unknown_then = counted and moved and then_budget is None and then_share is None
    if budget is not None and (
        then_share is not None or other_skills or cut_now_named or unknown_then
    ):
        if checked and base is not None:
            expected = _claude_estimate(base[0], base[1], with_limit, words.ESTIMATE, cap)
            if expected["misfit"] is None:
                left = f"{budget - base[1].used:,}"
                expected["room"] = words.ROOM_LEFT.format(left=left, unit="characters")
            say = expected["say"]
        elif counted and (then_share is not None or holds):
            count = count_says(states_now, budget, words.ESTIMATE)
            expected, say = count["result"], count["say"]
    limit_said = say is not None and (then_share is not None or unknown_then)
    if say is not None:
        shown = _percent(share)
        if then_share is not None and other_skills:
            changed = [words.LIMIT_AND_SKILLS_CHANGED.format(share=shown), say]
        elif then_share is not None:
            changed = [words.LIMIT_CHANGED.format(share=shown), say]
        elif unknown_then:
            changed = [words.SETTINGS_CHANGED.format(share=shown), say]
        else:
            changed = [words.SKILLS_CHANGED, say] if other_skills else [say]
    elif other_skills:
        # The skills changed and Kitden has no estimate for them: it says so, and why.
        cannot = words.NOW_NO_LIMIT if budget is None else words.NOW_NO_RULE
        changed = [words.SKILLS_CHANGED, cannot.format(client=CLIENT_WORDS[client])]
    if base is not None and checked and setting is None and window in CLAUDE_OTHER_WINDOW:
        other, per_token = CLAUDE_OTHER_WINDOW[window]
        shown = ""  # which models have that window is not in any file Kitden can read
        if worked_out:
            per_token = rate  # the rate this chat's own list gives
        limit = claude_budget(other, per_token, share)
        skills = base[0]
        fit = claude_rule(skills, limit, cap)
        result = _claude_estimate(skills, fit, _on(other), words.ESTIMATE, cap)
        title = words.WINDOW_TITLE.format(size=_size(other))
        windows.append(
            _window_card(title, shown, words.ESTIMATE_TAG, limit, result, _percent(share))
        )

    # The limit line counts what the preview's changes leave. While they wait it keeps the places
    # above today's share that the setup without them has, or that a new limit in the tray is on.
    keep = (_asked_share(asked) or 0) > share
    if changes and not keep:
        today = _claude_limit(home, limit_files, setting, fraction, share, pair, fits_now)
        keep = today["offer"] is not None
    limit_card = _claude_limit(home, limit_files, setting, fraction, share, pair, fits_next, keep)
    # A share in the tray counts only where Kitden would write it: the user file decides.
    new_share = _asked_share(asked) if limit_card["now"] is not None else None
    if new_share is not None and abs(new_share - share) < 1e-9:
        new_share = None
    after = None
    budget_after = budget
    if new_share is not None and pair is not None:
        budget_after = claude_budget(*pair, new_share)
    if (changes or new_share is not None) and budget_after is not None:
        run = _claude_run(rows_now, states_next, weights, budget_after, cap=cap)
        if checked and run is not None and base is not None:
            skills, fit = run
            full = base[1].full
            gets = [r.key for r in rows_now if r.key not in changes and r.key in fit.full - full]
            loses = [r.key for r in rows_now if r.key not in changes and r.key in full - fit.full]
            result = _claude_estimate(skills, fit, with_limit, words.AFTER_APPLY, cap)
            say = f"{result['say']} {_swap(client, names, gets, loses, result['say'])}".strip()
            after = {"say": say, "gets": gets, "loses": loses, "result": result}
            after["budget"] = budget_after
            before = _claude_estimate(base[0], base[1], with_limit, words.BEFORE_APPLY, cap)
            after["before"] = _before(before, windows)
        elif not checked and fits_next is not None and (new_share is not None or holds):
            # A count says what a limit gives; with a switch alone it has to hold for the chat.
            expect = count_says(states_next, budget_after, words.AFTER_APPLY)
            full = expect["full"]
            gets = [
                r.key for r in rows if r.key not in changes and r.sent is None and r.key in full
            ]
            say = f"{expect['say']} {_swap(client, names, gets, [], expect['say'])}".strip()
            after = {"say": say, "gets": gets, "loses": [], "result": expect["result"]}
            after["budget"] = budget_after

    explained = checked or two_limits
    # A skill's note goes by the side it has now: the estimate's, or else the chat's.
    sent_now = sent_full if expected is None else frozenset(expected["sent"])
    can_free = any(
        r.key in sent_now
        and states[r.key] == "on"
        and not _held(r, rules)
        and (_ruled(r) or (r.item is not None and not from_plugin(r.item)))
        for r in rows
    )
    project_rule = words.NOTE_PROJECT_RULE.format(Path(folder or found.folder or "").name)
    suggested = limit_card["offer"]
    fix = None
    if suggested is not None:
        room = words.NOTE_ROOM_MORE if suggested.get("leaves") else words.NOTE_ROOM_ALL
        fix = room.format(label=suggested["label"])
    skills = []
    on_page = [r for r in rows if r.key not in gone | theirs]
    for r in on_page:
        side = 0 if r.sent is not None else 1
        size = len(r.full) if r.full is not None else len(r.sent or "")
        side_now = 0 if r.key in sent_now else 1
        note = _claude_note(r, states[r.key], side_now, size, explained, can_free, cap, fix)
        note = _this_chat(note, on_pick)
        text, seen = (
            r.page_text if r.full is not None else r.sent,
            _seen(r.full, r.sent, side, None if r.added else _cap_then(cap, r.sent)),
        )
        if seen is not None and r.plain is not None:
            seen = min(seen, len(r.plain))  # the page shows the description, not when_to_use
        source, outside = _outside(r, plugins)
        held = _held(r, rules)
        if held:
            note = project_rule
        elif states[r.key] == "off":
            outside = None  # off says more than where it comes from
        offer = plugins.switch(r, rows)
        skills.append(
            _skill(
                client,
                r.name,
                r.item,
                size,
                side,
                _plugin_note(outside or note, offer, plugins.of(r)),
                r.built_in,
                text,
                seen,
                states[r.key],
                offer,
                source,
                held,
                r.key,
            )
        )
    for r in [r for r in (*extras, *waiting) if r.key not in theirs]:
        note = _this_chat(_claude_note(r, states[r.key], None, 0), on_pick)
        offer = plugins.switch(r, rows)
        held = _held(r, rules)
        skills.append(
            _skill(
                client,
                r.name,
                r.item,
                len(r.full or ""),
                None,
                project_rule if held else _plugin_note(note, offer, plugins.of(r)),
                r.built_in,
                description=r.page_text,
                state=states[r.key],
                plugin_switch=offer,
                held=held,
                key=r.key,
            )
        )

    members = [r.item for r in (*on_page, *extras, *waiting) if r.key not in theirs]
    groups = _grouped(client, skills, members, plugins.items)
    version = f" {found.version}" if found.version else ""
    surface = f" {found.surface}" if found.surface else ""
    if checked:
        check = words.HOW_CLAUDE_CHECKED
    elif two_limits:
        check = words.HOW_TWO_LIMITS
    else:
        check = words.HOW_NOT_MATCHED if base is not None else words.HOW_NOT_RUN
    how = [
        words.HOW_CLAUDE_LIST.format(version=version, when=when, surface=surface),
        *([words.HOW_CLAUDE_WINDOW.format(size=_size(window))] if worked_out and window else []),
        words.HOW_CLAUDE_RULE,
        f"{words.HOW_CLAUDE_CHECK} {check}",
        *limit_card.get("counted", []),
        *([words.HOW_CLAUDE_FRACTION.format(share=_percent(fraction))] if by_fraction else []),
        words.HOW_CLAUDE_SETTING if setting is not None else words.HOW_CLAUDE_SHELL,
        *([words.HOW_CLAUDE_CAP.format(n=f"{cap:,}")] if cap != CLAUDE_DESCRIPTION_CAP else []),
        words.HOW_CLAUDE_SURFACE,
        *([limit_card["why"]] if limit_card["why"] else []),
    ]
    # How often each skill was used, where the user decides what to turn off (05-P4).
    usage = _claude_usage(claude)
    in_chat = {r.key for r in rows}
    for skill in skills:
        skill["used"] = _used(usage, skill["name"])
        # Its pill says "not used" (round 4, B4); with no record at all, no skill is marked. Nor
        # is one the last chat did not list (it had no chance yet), nor a built-in skill: whether
        # Claude Code records their use is not checked (docs/clients.md).
        listed_then = skill["key"] in in_chat and not skill["built_in"]
        skill["unused"] = bool(usage) and listed_then and skill["used"] == words.USED_NONE
    # The limit is said once: at the bar when it shows today's limit, or in the line that says it
    # changed. The lede says it only where neither does, or for a picked project of its own limit.
    today = then_budget is not None and then_budget == budget
    lede = _claude_lede(picked)
    if lede == _claude_lede(files) and (today or limit_said):
        lede = words.CONTEXT_LEDE
    return _card(
        client,
        lede=lede,
        # Grey: Kitden cannot judge that chat (the limit may have dropped a skill set now).
        lamp="warn" if misfit else "none" if now else "ok",
        # An estimate that cannot be checked is explained under "How this is counted".
        message=_this_chat(words.TWO_LIMITS, on_pick) if two_limits and not checked else None,
        fact={
            "date": date,
            "surface": found.surface,
            "folder": found.folder,
            "version": found.version,
            "chat_kind": found.kind,  # whose chat it was: you, agent, scheduled, sdk
        },
        chat=chat_card,
        checked=checked,
        windows=windows,
        skills=skills,
        groups=groups,
        after=after,
        how=how,
        limit=limit_card,
        changed=changed,
        now=expected | {"budget": budget} if expected else None,
        tools=_claude_tools(_tools_sent(claude, found.chat), _mcp_servers(inventory, found.folder)),
    )


def _tools_sent(claude: ClaudeFolder, chat: str) -> ToolsSent | None:
    """What the chat with this id sent for MCP tools; None when its log is not found or read."""
    try:
        path = find_claude_chat(claude.config, chat)
        return read_tools(path) if path is not None else None
    except OSError:
        return None


def _mcp_servers(inventory, folder: str | None) -> set[str]:
    """The wire names of Claude Code's MCP servers there. A plugin's server is
    `plugin_<plugin>_<server>` in a tool's name."""
    found = set()
    for item in effective_view(inventory, "claude_code", folder).items:
        if item.kind is ItemKind.MCP_SERVER:
            plugin = plugin_of(item)
            found.add(
                wire_name(f"plugin_{plugin.split('@')[0]}_{item.name}" if plugin else item.name)
            )
    return found


def _claude_tools(sent: ToolsSent | None, known: set[str]) -> dict | None:
    """The card's `tools`: what the chat sent for MCP tools, in all and by server. `known`: the
    wire names of Claude Code's MCP servers for the chat's folder. Servers that did not connect
    come first, in `failed`'s order; the rest by characters, largest first, then by name."""
    if sent is None:
        return None
    servers: dict[str, dict] = {}

    def server(wire: str, name: str, known_here: bool) -> dict:
        row = {"name": name, "names": 0, "full": 0, "chars": 0, "known": known_here, "why": None}
        return servers.setdefault(wire, row)

    for failed in sent.failed:
        wire = wire_name(failed.name)
        server(wire, failed.name, failed.name in known or wire in known)["why"] = failed.why
    names = full = None
    if sent.names is not None:
        names = {"n": len(sent.names), "chars": names_chars(sent.names)}
        for name in sent.names:
            wire = server_of(name, known)
            row = server(wire, wire, wire in known)
            row["names"] += 1
            row["chars"] += names_chars([name])
    if sent.full is not None:
        loaded = sum(tool.loaded for tool in sent.full)
        chars = sum(tool.chars for tool in sent.full)
        n = len(sent.full)
        full = {"n": n, "chars": chars, "start": n - loaded, "loaded": loaded}
        for tool in sent.full:
            wire = server_of(tool.name, known)
            row = server(wire, wire, wire in known)
            row["full"] += 1
            row["chars"] += tool.chars
    failed_first = [servers[wire] for wire in dict.fromkeys(wire_name(f.name) for f in sent.failed)]
    rest = sorted(
        (row for row in servers.values() if row["why"] is None),
        key=lambda row: (-row["chars"], row["name"]),
    )
    return {
        "names": names,
        "full": full,
        "chars": sum(part["chars"] for part in (names, full) if part is not None),
        "search": {True: "on", False: "off", None: None}[sent.search],
        "servers": failed_first + rest,
        "failed": [{"name": f.name, "why": f.why} for f in sent.failed],
    }


# Codex


def _codex_limit(codex_home: Path) -> int | None:
    """`[skills] max_context_tokens` in config.toml, when it is a whole number.

    # checked 2026-11-06 (Codex docs, skills.max_context_tokens): when set, it is the limit.
    """
    config = as_dict(Reader("codex").toml(codex_home / "config.toml"))
    value = as_dict(config.get("skills")).get("max_context_tokens")
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else None


def _codex_cap(full: str | None) -> int | None:
    """The most of a description Codex sends: all of one up to 1,024 characters, else the first
    1,021 and `...` (rules.codex_catalog)."""
    if full is None or len(full) <= CODEX_DESCRIPTION_CAP:
        return None
    return CODEX_DESCRIPTION_CAP - 3


def _codex_kind(sent: int | None, full: int) -> str:
    """Codex sends at most the first 1,024 characters of a description: that much is full."""
    if sent is None:
        return "out"
    return "full" if sent >= min(full, CODEX_DESCRIPTION_CAP) else "cut"


def _codex_cuts(rows: list[_Row]) -> list[int]:
    """The lengths sent of the descriptions that were cut, among those whose full text is
    known."""
    sent = [(len(r.sent), len(r.then)) for r in rows if r.sent is not None and r.then is not None]
    return [kept for kept, full in sent if _codex_kind(kept, full) == "cut"]


# How far apart the cut descriptions of one Codex list can end, in characters (`codex_rule`):
# while a token is left, every description not yet whole gets its next character; once none is
# left, each takes at most 3 more that cost no token (a token is 4 bytes).
CODEX_CUT_SPREAD = 4


def _codex_proved(rows: list[_Row], used: int, budget: int | None, names_only: bool) -> set[str]:
    """The skills whose description as the chat had it is not known, that Codex's rule shows
    were sent whole: one sent at the 1,024 cap; one sent more than `CODEX_CUT_SPREAD` characters
    shorter than another one sent, as a cut one ends near the longest; and every one when the
    list used less than `budget`, the least the chat's limit can have been, as a cut uses up
    the room. A list of names only may use less: there the limit says nothing. So does a cut
    Kitden sees: the list was at its limit, so a limit it did not reach was not the chat's.
    (Kitden's count of the roots table may be a token off, hence the one token spare.)"""
    longest = max((len(r.sent or "") for r in rows), default=0)
    room = budget is not None and not names_only and not _codex_cuts(rows)
    room = room and used + 1 < (budget or 0)
    return {
        r.key
        for r in rows
        if r.sent is not None
        and r.then is None
        and (
            room or len(r.sent) >= CODEX_DESCRIPTION_CAP or len(r.sent) + CODEX_CUT_SPREAD < longest
        )
    }


def _codex_added(rows: list[_Row]) -> list[_Row]:
    """Mark the skills read from a newer version whose shorter text in the chat may be the
    whole old description, with the rest added by the update. Codex cuts every long description
    at about one length (334-338 on 2026-11-22), so it is a cut only at a length that a skill
    read from the chat's own file was cut at."""
    cuts = _codex_cuts([r for r in rows if not r.moved])
    out = []
    for r in rows:
        kept = len(r.sent or "")
        shorter = r.moved and kept and r.then is not None
        shorter = shorter and _codex_kind(kept, len(r.then or "")) == "cut"
        if shorter and not (cuts and min(cuts) <= kept <= max(cuts)):
            r = replace(r, changed=True)
        out.append(r)
    return out


def _codex_off(inventory, codex_home: Path, folder: str | None) -> Callable[[str], bool]:
    """Whether the skill at a path is off there now, by itself or with its plugin. By the path in
    config.toml, not by Kitden's item: an off skill, and one only a chat's list names, has none."""
    off = skills_off(as_dict(Reader("codex").toml(codex_home / "config.toml")))
    # Codex's own skills that `[skills.bundled]` turns off, which no path in config.toml names.
    off |= {
        os.path.realpath(i.source.path)
        for i in inventory.items
        if i.client == "codex" and bundled_off_item(i) and i.source.path
    }
    loaded = effective_view(inventory, "codex", folder).items
    plugins_off = {
        i.name
        for i in inventory.items
        if i.client == "codex" and i.kind is ItemKind.PLUGIN and i.project in (None, folder)
    } - {i.name for i in loaded if i.kind is ItemKind.PLUGIN}

    def is_off(path: str) -> bool:
        return os.path.realpath(path) in off or plugin_at(path) in plugins_off

    return is_off


def _codex_policy(path: str) -> Path:
    return Path(path).parent / "agents/openai.yaml"


def _codex_as_then(path: str, at_ms: int) -> bool:
    """Nothing that puts the skill on Codex's list or keeps it off was written after the chat."""
    return _unchanged([Path(path), _codex_policy(path)], at_ms)


def _codex_hidden(path: str) -> bool:
    """Codex does not list this skill: its `agents/openai.yaml` keeps it for when it is asked for.

    # checked 2026-11-25 (learn.chatgpt.com/docs/build-skills: `allow_implicit_invocation`; that
    # the skill is then not on the list: codex-rs/ext/skills/src/provider/host.rs)
    """
    try:
        text = _codex_policy(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False
    return ONLY_ASKED.search(text) is not None


def _codex_new(
    extras: list[Item], found: CodexSent, names_only: bool, at_ms: int
) -> tuple[list[_Row], list[str]]:
    """The skills there that the last chat's list does not hold and the next one will: their rows,
    each with the path it has on the list (`line`), and the names of those whose line Kitden
    cannot tell (a skill that is a link, or under a root that the list does not have). Codex skips
    a SKILL.md with no description. When the list had names only, skills may have been left out of
    it: then only one whose file, or policy file, was written after the chat counts."""
    rows, unknown = [], []
    for item in extras:
        path = item.source.path or ""
        text = _codex_description(path)
        if not text or _codex_hidden(path):
            continue
        if names_only and _codex_as_then(path, at_ms):
            continue
        line = None if item.source.link_path else found.path_of(path, item.name)
        if line is None:
            unknown.append(item.name)
        else:
            rows.append(_Row(item.name, None, item, text, path, line))
    return rows, unknown


def _codex_order(rows: list[_Row], new: list[_Row]) -> list[_Row]:
    """`new` among the list's rows, in Codex's order: its own skills, then the project's, then the
    user's, each by name. At the end when the list itself is in another order.

    # checked 2026-11-25 (codex-rs/ext/skills/src/render.rs order_entries, and real lists)
    """

    def place(r: _Row) -> tuple[int, str]:
        # Codex's own skill: by its item, or for a line with no item by its `.system` path.
        if is_built_in(r.item) if r.item is not None else "/.system/" in r.path:
            return 0, r.name
        return 1 if r.item is not None and r.item.project else 2, r.name

    in_order = all(place(a) <= place(b) for a, b in pairwise(rows))
    return sorted([*rows, *new], key=place) if in_order else [*rows, *new]


def _codex_same(rows: list[_Row], fit: CodexFit, names_only: bool) -> bool:
    """The rule leaves out, cuts and keeps the same skills as the log, at the same length: the
    log's cuts may differ by a few characters (366-370 on 2026-10-30), so the rule's length
    must fall among them."""
    for r in rows:
        if r.changed:  # the rule ran on the new text: nothing of the chat's to match
            continue
        logged = None if r.sent is None else len(r.sent)
        full = len(r.full or "")
        if _codex_kind(logged, full) != _codex_kind(fit.sent.get(r.key), full):
            return False
    if names_only:
        return True
    cuts = _codex_cuts(rows)
    return not cuts or (fit.cap is not None and min(cuts) <= fit.cap <= max(cuts))


def _codex_fact(
    rows: list[_Row],
    names_only: bool,
    when: str,
    table: int,
    lead: str = words.LEAD_YOURS,
    budget: int | None = None,
) -> dict:
    """What the last chat sent: tokens per line sent, and those of the parts not sent. `table`:
    tokens of the list's roots table. `budget`: the chat's limit, when it is known for sure.
    The misfit names the skills left out, or else those whose description was cut."""
    sent: dict[str, int] = {}
    over: dict[str, int] = {}
    for r in rows:
        skill = CodexSkill(r.name, r.full or "", r.line or r.path)
        if r.sent is not None:
            sent[r.key] = codex_tokens(codex_line(skill, r.sent))
        if r.then is not None:
            whole = codex_tokens(codex_line(skill, codex_catalog(r.then)))
            if whole > sent.get(r.key, 0):
                over[r.key] = whole - sent.get(r.key, 0)
    used = table + sum(sent.values())
    n = len(rows)
    out = sum(r.sent is None for r in rows)
    cuts = _codex_cuts(rows)
    # Full or cut only for skills whose full size is known, or that the rule shows went whole.
    proved = _codex_proved(rows, used, budget, names_only)
    not_told = [
        r.key for r in rows if r.sent is not None and r.then is None and r.key not in proved
    ]
    unknown = len(not_told)
    skills = _many(n, "skill", "skills")
    kept = {
        r.key: len(r.sent)
        for r in rows
        if r.sent is not None
        and r.then is not None
        and _codex_kind(len(r.sent), len(r.then)) == "cut"
    }
    links = []
    if out:
        short = words.CODEX_SHORT_OUT.format(out=out)
        them = _many(out, "it", "them")
        count = words.CODEX_LEFT_OUT_COUNT.format(out=out, n=n, skills=skills)
        say = words.CODEX_LEFT_OUT.format(lead=lead, when=when, count=count, them=them)
        links.append(_link(count, [r.key for r in rows if r.sent is None]))
    elif cuts and names_only:
        short = words.CODEX_SHORT_CUT.format(bad=len(cuts), n=n)
        say = words.CODEX_NAMES.format(lead=lead, when=when)
    elif cuts:
        low, high = min(cuts), max(cuts)
        cut = f"{low:,}" if low == high else f"{low:,}–{high:,}"
        bad = len(cuts)
        short = words.CODEX_SHORT_CUT.format(bad=bad, n=n)
        count = words.CODEX_CUT_COUNT.format(
            bad=bad,
            n=n,
            cut=cut,
            descriptions=_many(n, "description", "descriptions"),
            were=_many(bad, "was", "were"),
        )
        say = words.CODEX_CUT.format(
            lead=lead, when=when, count=count, their=_many(bad, "its", "their")
        )
        links.append(_link(count, [r.key for r in rows if r.key in kept]))
        if unknown:
            more = words.CODEX_UNKNOWN_MORE.format(n=unknown)
            say = f"{say} {_codex_unknown(more, unknown)}"
            links.append(_link(more, not_told))
    elif unknown < n and unknown:
        short = words.CODEX_SHORT_SENT.format(n=n)
        other = words.CODEX_UNKNOWN_OTHER[unknown > 1].format(n=unknown)
        whole = n - unknown
        say = words.CODEX_SOME_SENT.format(
            lead=lead,
            when=when,
            whole=whole,
            n=n,
            were=_many(whole, "was", "were"),
            unknown=_codex_unknown(other, unknown),
        )
        links.append(_link(other, not_told))
    elif unknown:
        short = words.CODEX_SHORT_SENT.format(n=n)
        count = f"{n} {skills}"
        say = words.CODEX_SENT_UNKNOWN.format(
            lead=lead,
            when=when,
            count=count,
            they=_many(n, "it was", "they were"),
            their=_many(n, "its", "their"),
            files=_many(n, "file is", "files are"),
        )
        links.append(_link(count, not_told))
    else:
        short = words.CODEX_SHORT_ALL.format(n=n)
        say = _many(n, words.CODEX_ONE_SENT, words.CODEX_ALL_SENT).format(lead=lead, when=when, n=n)
    misfit = None
    if out:
        misfit = {"kind": "out", "n": out, "names": [r.name for r in rows if r.sent is None]}
    elif cuts:
        misfit = {"kind": "cut", "n": len(cuts), "names": [r.name for r in rows if r.key in kept]}
    result = {"short": short, "say": say, "sent": sent, "over": over, "used": used, "kept": kept}
    result["links"] = links
    return result | {
        "size": used + sum(over.values()),
        "room": None,
        "misfit": misfit,
        "bad": out + len(cuts),
        "unknown": bool(unknown),
        "proved": proved,
    }


def _codex_bare(rows: list[_Row], found: CodexSent) -> bool:
    """The list has names only, and not because the limit removed every description: its opening
    sentence says that Codex sends none (its default from 0.176.0), or does not say."""
    return bool(rows) and found.described is not True and all(r.sent == "" for r in rows)


def _codex_bare_out(extras: list[Item], found: CodexSent, at_ms: int) -> list[_Row]:
    """The skills a list of names only left out: it says how many (`omitted`), and they are the
    user's skills there that it does not hold. None when Kitden finds more than that: it cannot
    tell which of them they were."""
    rows = []
    for item in extras if found.omitted else []:
        path = item.source.path or ""
        text = _codex_description(path)
        if item.scope is not Scope.USER or not text or _codex_hidden(path):
            continue
        if _codex_as_then(path, at_ms):
            line = None if item.source.link_path else found.path_of(path, item.name)
            rows.append(_Row(item.name, None, item, text, path, line or ""))
    return rows if len(rows) <= found.omitted else []


def _codex_bare_fact(rows: list[_Row], found: CodexSent, when: str, table: int, lead: str) -> dict:
    """What a last chat with names only sent, as `_codex_fact` gives it. Nothing in it was cut;
    how many skills were left out is the list's own number, and `rows` may hold fewer of them."""
    sent: dict[str, int] = {}
    over: dict[str, int] = {}
    for r in rows:
        line = codex_line(CodexSkill(r.name, "", r.line or r.path), "")
        (over if r.sent is None else sent)[r.key] = codex_tokens(line)
    out = found.omitted
    n = len(sent) + out
    links = []
    misfit = None
    if out:
        missing = [r for r in rows if r.sent is None]
        short = words.CODEX_BARE_SHORT_OUT.format(out=out)
        count = words.CODEX_LEFT_OUT_COUNT.format(out=out, n=n, skills=_many(n, "skill", "skills"))
        them = _many(out, "it", "them")
        say = words.CODEX_BARE_LEFT_OUT.format(lead=lead, when=when, count=count, them=them)
        links.append(_link(count, [r.key for r in missing]))
        misfit = {"kind": "out", "n": out, "names": [r.name for r in missing]}
    else:
        short = _many(n, words.CODEX_BARE_SHORT_ONE, words.CODEX_BARE_SHORT_ALL).format(n=n)
        why = words.CODEX_LISTED_WHY if found.described is False else ""
        say = _many(n, words.CODEX_LISTED_ONE, words.CODEX_LISTED_ALL)
        say = say.format(lead=lead, when=when, n=n, why=why)
    used = table + sum(sent.values())
    return {
        "short": short,
        "say": say,
        "sent": sent,
        "over": over,
        "used": used,
        "kept": {},
        "links": links,
        "size": used + sum(over.values()),
        "room": None,
        "misfit": misfit,
        "bad": out,
        # Why there are no descriptions is not known.
        "unknown": found.described is None,
        "proved": set(),
    }


def _codex_least(codex_home: Path, found: CodexSent, at_ms: int) -> int | None:
    """The least the chat's limit can have been: the limit in config.toml, else 2% of the window
    the chat's log records. That window is less Codex's headroom, and the limit is 2% of the
    whole window, so it is at least this. None when config.toml is not there or changed after
    the chat (it may have held another limit), or the log has no window. Kitden reads only the
    user's config.toml: a profile, a project's settings or `-c` it does not see.

    # checked 2026-12-03 (codex-rs ext/skills/src/extension.rs and world_state_catalogs.rs:
    # the limit takes `resolved_context_window`; protocol/src/openai_models.rs)
    """
    config = codex_home / "config.toml"
    if not config.is_file() or not _unchanged([config], at_ms):
        return None
    limit = _codex_limit(codex_home)
    return codex_budget(found.window or 0, limit) if limit or found.window else None


def _codex_unknown(count: str, n: int) -> str:
    """What Kitden cannot tell, for `n` skills that `count` names."""
    return words.CODEX_UNKNOWN.format(
        count=count, their=_many(n, "its", "their"), files=_many(n, "file is", "files are")
    )


def _codex_estimate(
    skills: list[CodexSkill], fit: CodexFit, on: str, frame: str, bare: bool = False
) -> dict:
    """`bare`: a list of names only (`_codex_bare`), its skills with no descriptions."""
    sent = {}
    over = {}
    for s in skills:
        kept = fit.sent.get(s.id)
        if kept is not None:
            sent[s.id] = codex_tokens(codex_line(s, codex_catalog(s.description)[:kept]))
        whole = codex_tokens(codex_line(s, codex_catalog(s.description)))
        if whole > sent.get(s.id, 0):
            over[s.id] = whole - sent.get(s.id, 0)
    n = len(skills)
    out = sum(fit.sent.get(s.id) is None for s in skills)
    bad = sum(_codex_kind(fit.sent.get(s.id), len(s.description)) != "full" for s in skills)
    # The rule removes every description only when the names alone do not fit, so then at least
    # one skill is left out: `fit.cap` is a number in the branches below.
    cap = fit.cap or 0
    links = []
    if out:
        count = words.CODEX_WOULD_LEAVE_OUT_COUNT.format(
            out=out, n=n, skills=_many(n, "skill", "skills")
        )
        said = words.CODEX_BARE_WOULD_LEAVE_OUT if bare else words.CODEX_WOULD_LEAVE_OUT
        body = said.format(on=on, count=count)
        links.append(_link(count, [s.id for s in skills if fit.sent.get(s.id) is None]))
    elif bad and cap == 0:
        body = words.CODEX_WOULD_NAMES.format(on=on)
    elif bad:
        # A cap of a few characters would round to 0.
        cap = cap if cap < 10 else round(cap / 10) * 10
        count = words.CODEX_WOULD_CUT_COUNT.format(
            bad=bad,
            n=n,
            descriptions=_many(n, "description", "descriptions"),
            cap=f"{cap:,}",
            characters=_many(cap, "character", "characters"),
        )
        body = words.CODEX_WOULD_CUT.format(on=on, count=count)
        cut = [s for s in skills if _codex_kind(fit.sent.get(s.id), len(s.description)) != "full"]
        links.append(_link(count, [s.id for s in cut]))
    else:
        body = (words.CODEX_BARE_WOULD_KEEP if bare else words.CODEX_WOULD_KEEP).format(on=on)
    would = words.CODEX_BARE_WOULD_SHORT if bare else words.CODEX_WOULD_SHORT
    short = would.format(bad=bad, n=n) if bad else words.WOULD_FIT.format(n=n)
    kept = {
        s.id: n
        for s in skills
        if (n := fit.sent.get(s.id)) is not None and _codex_kind(n, len(s.description)) == "cut"
    }
    result = {"short": short, "say": frame.format(body), "sent": sent, "over": over, "kept": kept}
    result["links"] = links
    misfit = {"kind": "out", "n": out} if out else {"kind": "cut", "n": bad} if bad else None
    return result | {"used": fit.used, "size": fit.size, "room": None, "misfit": misfit}


def _codex_full(fit: CodexFit, lengths: dict[str, int]) -> set[str]:
    """The skills a fit sends whole (up to Codex's cap on one description)."""
    return {n for n, kept in fit.sent.items() if _codex_kind(kept, lengths[n]) == "full"}


def _codex_limit_card(
    window: int | None,
    limit: int | None,
    budget: int | None,
    base: tuple[list[CodexSkill], CodexFit] | None,
    checked: bool,
    lengths: dict[str, int],
    rerun,
    keep: bool = False,
    bare: bool = False,
) -> dict:
    """Details' "Skill list limit" for Codex (spec limit-line-control, stage 2): the limit now in
    tokens, the smallest limit in steps of 500 above it up to 10,000 at which no description is
    cut and no skill is left out, by the rule that gives the verdict, its cost, and Back to the
    default when config.toml sets the key. `base` and `rerun(budget)` run the rule on today's
    skills, with the preview's changes. The places the limit line can be dragged to are in `steps`,
    as for Claude Code, and so is `keep`. `bare`: a list of names only, as in `_codex_estimate`."""
    back = {"tokens": "default", "label": words.CODEX_LIMIT_BACK} if limit is not None else None
    card = {"now": None, "offer": None, "back": back, "note": None, "why": None}
    card |= {"param": "tokens", "steps": []}
    default = codex_budget(window, None) if window else None
    skills, now = base if base is not None else ([], None)
    names = {s.id for s in skills}

    def point(value, at: int, fit: CodexFit | None, head: str, here: bool = False) -> tuple:
        short = len(names - _codex_full(fit, lengths)) if fit is not None else None
        return (value, at, short, fit.used if fit is not None else None, head, here)

    def steps(ups: list[tuple[int, CodexFit]]) -> list[dict]:
        if budget is None:
            return []
        points = []
        if back and default is not None:
            fit = rerun(default) if now is not None else None
            head = words.LIMIT_STEP_DEFAULT.format(share=words.TOKENS.format(n=f"{default:,}"))
            points.append(point("default", default, fit, head))
            # The steps of 500 between the default and today's limit; none when config.toml
            # sets less than the default.
            first = (default // CODEX_LIMIT_STEP + 1) * CODEX_LIMIT_STEP
            for n in range(first, budget, CODEX_LIMIT_STEP):
                fit = rerun(n) if now is not None else None
                points.append(point(n, n, fit, words.TOKENS.format(n=f"{n:,}")))
        head = words.LIMIT_STEP_NOW.format(share=words.TOKENS.format(n=f"{budget:,}"))
        points.append(point(limit if limit is not None else budget, budget, now, head, True))
        points += [point(n, n, fit, words.TOKENS.format(n=f"{n:,}")) for n, fit in ups]
        # Left to right, smallest first: config.toml may set less than the default.
        points.sort(key=lambda p: p[1])
        used = now.used if now is not None else None
        short = words.CODEX_BARE_LIMIT_STEP_SHORT if bare else words.CODEX_LIMIT_STEP_SHORT
        return _limit_steps(points, used, len(names), "tokens", short)

    if base is None or not checked or budget is None:
        return card | {"why": words.LIMIT_NOT_ESTIMATED, "steps": steps([]) if back else []}
    shown = words.TOKENS.format(n=f"{budget:,}")
    card["now"] = words.CODEX_SETTING if limit is not None else words.LIMIT_NOW_DEFAULT
    assert now is not None
    above = range(
        (budget // CODEX_LIMIT_STEP + 1) * CODEX_LIMIT_STEP, CODEX_MAX_LIMIT + 1, CODEX_LIMIT_STEP
    )
    shows = back is not None or keep
    if names <= _codex_full(now, lengths):
        same = [(n, now) for n in above] if keep else []
        return card | {"why": None, "steps": steps(same) if shows else []}
    ups: list[tuple[int, CodexFit]] = []
    found = None
    for n in above:
        fit = found[1] if found else rerun(n)
        ups.append((n, fit))
        if found is None and names <= _codex_full(fit, lengths):
            found = (n, fit)

    def left_out(fit: CodexFit) -> int:
        return sum(1 for n in fit.sent.values() if n is None)

    leaves = None
    if found is None:
        # No limit fits every description: the most Codex allows, when it leaves fewer skills
        # out than today's, with what it still leaves (as Claude Code's largest share, round 5).
        top = ups[-1] if ups else None
        if top is None or left_out(top[1]) >= left_out(now):
            why = words.CODEX_BARE_LIMIT_NOT_ENOUGH if bare else words.CODEX_LIMIT_NOT_ENOUGH
            why = why.format(n=f"{CODEX_MAX_LIMIT:,}")
            return card | {"why": why, "steps": steps(ups if keep else []) if shows else []}
        found = top
        out = left_out(top[1])
        leaves = (out, len(names - _codex_full(top[1], lengths)) - out)
    offered, fit = found
    shown = words.TOKENS.format(n=f"{offered:,}")
    offer = {"tokens": offered, "label": words.LIMIT_SET.format(share=shown)}
    fits = words.CODEX_BARE_LIMIT_FITS if bare else words.CODEX_LIMIT_FITS
    offer["say"] = fits.format(limit=shown)
    if leaves is not None:
        out, cut = leaves
        some = words.CODEX_LIMIT_SOME if out else words.CODEX_LIMIT_NONE_OUT
        some = words.CODEX_BARE_LIMIT_SOME if bare else some
        offer["say"] = some.format(limit=shown, out=out, cut=cut, n=len(names))
        # Not every description fits: the Overview's card says this same sentence (round 5, N2).
        offer["top"] = True
    offer["cost"] = words.CODEX_LIMIT_COST.format(tokens=_about(fit.used - now.used))
    return card | {"offer": offer, "note": words.CODEX_LIMIT_NOTE, "steps": steps(ups)}


def _asked_tokens(value, window: int | None) -> int | None:
    """The Codex limit a tray row asks for, as the budget it gives: "default" (2% of the window)
    or a whole number of tokens (capped as Codex caps it)."""
    if value == "default":
        return codex_budget(window, None) if window else None
    if isinstance(value, int) and not isinstance(value, bool) and value > 0:
        return codex_budget(window or 0, value)
    return None


def _codex_rows(
    inventory, found: CodexSent
) -> tuple[list[_Row], list[Item], dict[str, Item], bool]:
    """A row per line of the chat's list, each with its file as it is now; the skills Codex
    loads in the chat's folder, and those by name; and whether the list has names only. Context
    and the chat comparison read them so."""
    # Every skill Codex loads there: two of one name both load, each from its own file.
    # checked 2026-11-29 (learn.chatgpt.com/docs/build-skills, "Where Codex loads local skills")
    loaded = effective_view(inventory, "codex", found.list.folder).items
    items = [i for i in loaded if i.kind is ItemKind.SKILL]
    by_path = {os.path.realpath(i.source.path): i for i in items if i.source.path}
    # Codex's own skills go by their file only: your line of the same name is another skill.
    by_name: dict[str, Item] = {}
    for i in items:
        if not is_built_in(i):
            by_name.setdefault(i.name, i)
    # A line's skill is the one at its path. A line whose file is no skill Kitden loads (moved
    # since, or a plugin's older version) takes the loaded skill of its name, unless that one is
    # another line's.
    at_path = [by_path.get(os.path.realpath(path)) if path else None for path in found.paths]
    taken = {i.id for i in at_path if i is not None}
    rows = []
    lines = zip(found.list.skills, found.paths, found.shown, at_path, strict=True)
    for (name, text), path, line, item in lines:
        named = by_name.get(name)
        # A package line has no file here, so a local skill of its name is another skill. Nor is
        # your skill of its name one of Codex's own.
        own = "/.system/" in path
        if item is None and path and not own and named is not None and named.id not in taken:
            item = named
            taken.add(named.id)
        whole, newer = _codex_description(path, text), None
        if whole is None and path and (newer := _newer_copy(path)):
            whole = _codex_description(newer, text)
        # Moved since: the skill of its name that Codex loads now, read as a newer copy.
        moved_to = item.source.path if item is not None else None
        elsewhere = bool(whole is None and path and moved_to and not _same_file(moved_to, path))
        if elsewhere:
            newer, whole = moved_to, _codex_description(moved_to, text)
        # checked 2026-11-22 (real log, Codex 0.169.0): an update can change a description. The
        # chat's text is then not the start of the new one, and the new size says nothing of it.
        changed = bool(
            newer
            and whole is not None
            and text is not None
            and not codex_catalog(whole).startswith(text)
        )
        row = _Row(name, text, item, whole, path, line, newer=newer or "", changed=changed)
        rows.append(replace(row, elsewhere=elsewhere))
    rows = _codex_added(rows)
    # Codex leaves skills out only once it has removed every description: then the user's
    # skills on disk that are missing from the list were left out. Otherwise they were not there.
    # A file written after the chat says nothing about that chat. A package line has no file and
    # may have no description, so it says nothing of the limit.
    files = [r for r in rows if r.path]
    names_only = (bool(files) or not rows) and all(r.sent == "" for r in files)
    return rows, items, by_name, names_only


def _codex(
    inventory,
    codex_home: Path,
    folder: str | None,
    draft: dict,
    anywhere: bool,
    asked=None,
    chat: str = "",
) -> dict:
    """`asked`: the skill list's limit a tray row asks for (tokens, or "default"). `chat`: the
    id of a chat picked from the menu (`_pick`)."""
    client = "codex"
    found = default_chat("codex", codex_home, folder, anywhere)
    if found is None or isinstance(found, Unreadable):
        return _no_list(client, _skills(inventory, client, folder), found)
    shown, chat_card, lead = _pick(client, codex_home, found, folder, chat)
    found = shown if isinstance(shown, CodexSent) else found
    on_pick = chat_card["picked"]
    sent_list = found.list
    roots = found.roots
    if not sent_list.skills:
        return _disk_card(client, [], words.NOTHING_TO_FIT, [])
    date, at_ms = _when(sent_list.at)
    when = _on_date(date)
    rows, items, by_name, names_only = _codex_rows(inventory, found)
    matched = {r.item.id for r in rows if r.item}
    extras = [i for i in items if i.id not in matched]
    bare = _codex_bare(rows, found)
    if bare:
        left = _codex_bare_out(extras, found, at_ms)
        gone = {r.item.id for r in left if r.item}
        rows += left
        extras = [i for i in extras if i.id not in gone]
        # Nothing was left out: what the list does not hold was not there, as with descriptions.
        names_only = found.omitted > 0
    elif names_only:
        for item in [i for i in extras if i.scope is Scope.USER]:
            path = item.source.path or ""
            if not _codex_as_then(path, at_ms) or _codex_hidden(path):
                continue
            rows.append(_Row(item.name, None, item, _codex_description(path), path))
            extras.remove(item)
    # Your own skills that are off and not in the list: they stay on the page with their switch,
    # and count once the preview turns one on (as for Claude Code). A plugin's go with its plugin.
    listed_files = {os.path.realpath(r.file) for r in rows if r.file}
    turned_off = _off_items(inventory, client, sent_list.folder)
    off_now = [
        i
        for i in turned_off
        if i.source.path
        and not from_plugin(i)
        and os.path.realpath(i.source.path) not in listed_files
        and i.id not in matched
    ]
    extras += off_now
    # What the next chats list: the chat's skills in today's states, and those new since.
    new, not_counted = _codex_new(extras, found, names_only, at_ms)
    # From here a skill goes by its key, not its name: two of them may have one name. The skills
    # of the page are the list's and then the others (`extras`), which `new` is some of.
    extra_keys = dict(
        zip(
            (i.id for i in extras),
            _keys([*(r.name for r in rows), *(i.name for i in extras)])[len(rows) :],
            strict=True,
        )
    )
    names = _keyed(rows)
    for r in new:
        r.key = extra_keys[r.item.id] if r.item else r.name
        names[r.key] = r.name
    rows_now = _codex_order(rows, new)
    is_off = _codex_off(inventory, codex_home, sent_list.folder)
    # A skill is off by its own file: a `path` rule matches one SKILL.md, whatever another skill
    # of its name is (checked 2026-11-29, learn.chatgpt.com/docs/build-skills, "Enable or disable
    # local Codex skills"). A line whose file is off, but whose skill is loaded from another place
    # now (its item, found by name), is on.
    states = {
        r.key: "off"
        if is_off(r.file) and (r.item is None or r.name not in by_name)
        else _state(r.item)
        for r in rows_now
    }
    # A skill kept for when it is asked for is on, and not on the list.
    asked_for = {r.key for r in rows if _codex_hidden(r.file)}
    states_now = states | dict.fromkeys(asked_for, "off")
    then = {r.key: "on" for r in rows}  # the chat listed them

    limit = _codex_limit(codex_home)
    window = codex_window(codex_home, sent_list.model)
    budget = codex_budget(window or 0, limit) if window or limit else None
    # A list of names only needs no description. Where it left out skills Kitden cannot name, a
    # rule run on the others tells nothing of the next list: no estimate, and no new limit.
    known = bare or all(r.full is not None for r in rows)
    unnamed = bare and sum(r.sent is None for r in rows) != found.omitted

    def run(
        states: dict[str, str], budget: int, listed: list[_Row] = rows_now
    ) -> tuple[list[CodexSkill], CodexFit]:
        skills = [
            CodexSkill(r.name, "" if bare else r.full or "", r.line or r.path, r.key)
            for r in listed
            if states[r.key] != "off"
        ]
        return skills, codex_rule(skills, budget, roots)

    def rebuilds(budget: int) -> bool:
        return not unnamed and _codex_same(rows, run(then, budget, rows)[1], names_only or bare)

    base = run(states_now, budget) if budget and known else None
    checked = base is not None and budget is not None and rebuilds(budget)
    # config.toml changed after the chat: the limit may differ from the one the chat was sent
    # under. When the default or a limit Kitden offers rebuilds the chat's list, the chat's card
    # shows that limit and the estimates use today's (as for Claude Code).
    moved = not _unchanged([codex_home / "config.toml"], at_ms)
    then_budget = budget
    then_found = False
    if not checked and known and window and moved:
        offers = range(CODEX_LIMIT_STEP, CODEX_MAX_LIMIT + 1, CODEX_LIMIT_STEP)
        for other in dict.fromkeys([codex_budget(window, None), *offers]):
            if other != budget and rebuilds(other):
                then_budget, then_found = other, True
                break
        checked = then_found and base is not None
    if moved and not checked:
        then_budget = None
    # Not rebuilt: Kitden counts the next chats with the rule on today's skills, each description
    # as its file has it now (also one a plugin update changed: the next chat sends the new text),
    # else, when its file is gone, as the chat sent it. It says it is a count.
    counted = not checked and budget is not None and not unnamed
    rows_est = rows_now
    if counted:
        rows_est = [r if r.full is not None else replace(r, full=r.sent or "") for r in rows_now]

    def run_est(states: dict[str, str], budget: int) -> tuple[list[CodexSkill], CodexFit]:
        return run(states, budget, rows_est)

    est = base if checked else run_est(states_now, budget) if counted and budget else None

    table = codex_table(roots, any(line.startswith("[") for line in found.shown))
    if bare:
        fact = _codex_bare_fact(rows, found, when, table, lead)
    else:
        least = _codex_least(codex_home, found, at_ms)
        fact = _codex_fact(rows, names_only, when, table, lead, least)
    bad = fact.pop("bad")
    unknown = fact.pop("unknown")
    proved = fact.pop("proved")
    if checked and not bad and then_budget is not None:
        left = f"{then_budget - fact['used']:,}"
        fact["room"] = words.ROOM_LEFT.format(left=left, unit="tokens")
    lede = words.CONTEXT_LIMITS[client]
    if limit is not None and budget is not None:
        title, models = (
            words.LIMIT_TITLE.format(n=f"{budget:,}", unit="tokens"),
            words.CODEX_SETTING,
        )
        lede = words.CONTEXT_LIMIT_SET[client].format(n=f"{budget:,}")
        if limit > budget:
            models = words.CODEX_ABOVE_MOST.format(said=f"{limit:,}", most=f"{budget:,}")
            lede = words.CODEX_MOST.format(n=f"{budget:,}")
    else:
        title = words.WINDOW_TITLE.format(size=_size(window)) if window else words.UNKNOWN_WINDOW
        models = sent_list.model or ""
    if then_found:  # the chat was sent under another limit than today's
        title = words.WINDOW_TITLE.format(size=_size(window or 0))
        models = sent_list.model or ""
    tag = _tag(date, sent_list.folder, folder, found.kind, on_pick)
    default = window and codex_budget(window, None)
    # The share beside the limit, where the chat's limit was the default 2% of its window.
    then_shown = words.percent(CODEX_SHARE) if then_budget and then_budget == default else None
    if limit is not None and not then_found:
        then_shown = None
    windows = [_window_card(title, models, tag, then_budget, fact, then_shown)]
    lengths = {r.key: 0 if bare else len(r.full or "") for r in rows_est}
    # The limit line counts what the preview's changes leave (as for Claude Code).
    changes = _changes(draft, states, SWITCHES[client])
    # Codex does not list a skill kept for when it is asked for, even one a rule turns on.
    changes = {k: v for k, v in changes.items() if k not in asked_for or v == "off"}

    def limit_with(states: dict[str, str], keep: bool) -> dict:
        ran = run_est(states, budget) if budget and est is not None else None
        card = _codex_limit_card(
            window,
            limit,
            budget,
            ran,
            checked or counted,
            lengths,
            lambda b: run_est(states, b)[1],
            keep,
            bare,
        )
        said = words.CODEX_BARE_LIMIT_COUNTED if bare else words.CODEX_LIMIT_COUNTED
        return card | {"counted": [said]} if counted else card

    keep = (_asked_tokens(asked, window) or 0) > (budget or 0)
    if changes and not keep:
        keep = limit_with(states_now, False)["offer"] is not None
    limit_card = limit_with(states_now | changes, keep)
    if bare and bad and limit_card["offer"] is None:
        limit_card["names_fill"] = True  # only fewer skills make room (`kitden scan` says so)
    # What Kitden expects from the setup as it is now, as for Claude Code.
    changed, expect = [], None
    # A skill that is off now and was not on the list changes nothing.
    other_skills = any(states_now[r.key] != "off" for r in new) or any(
        states_now[r.key] == "off" for r in rows
    )
    if checked and base is not None and budget and (then_found or other_skills):
        on = words.WITH_LIMIT if limit is not None and not then_found else _on(window)
        expect = _codex_estimate(base[0], base[1], on, words.ESTIMATE, bare)
        if expect["misfit"] is None:
            left = f"{budget - base[1].used:,}"
            expect["room"] = words.ROOM_LEFT.format(left=left, unit="tokens")
    if counted and est is not None and budget:
        on = words.WITH_LIMIT if limit is not None else _on(window)
        expect = _codex_estimate(est[0], est[1], on, words.ESTIMATE, bare)
        if expect["misfit"] is None:
            left = f"{budget - est[1].used:,}"
            expect["room"] = words.ROOM_LEFT.format(left=left, unit="tokens")
        changed = [words.SKILLS_CHANGED] if new or other_skills else []
        changed += [words.CODEX_COUNTED, expect["say"]]
    limit_said = checked and bool(expect or not_counted) and then_found
    if checked and (expect or not_counted):
        shown = words.TOKENS.format(n=f"{budget:,}")
        if not then_found:
            changed = [words.SKILLS_CHANGED]
        elif other_skills or not_counted:
            changed = [words.LIMIT_AND_SKILLS_CHANGED.format(share=shown)]
        else:
            changed = [words.LIMIT_CHANGED.format(share=shown)]
        changed += [expect["say"]] if expect else []
    if not checked and not counted and (new or other_skills):
        # As for Claude Code: no estimate for the skills as they are now, said with why.
        cannot = words.NOW_NO_LIMIT if budget is None else words.NOW_NO_RULE
        changed = [words.SKILLS_CHANGED, cannot.format(client=CLIENT_WORDS[client])]
    uncounted = []
    if (checked or counted) and not_counted:
        line = _many(len(not_counted), words.CODEX_NOT_COUNTED_ONE, words.CODEX_NOT_COUNTED_MANY)
        uncounted = [line.format(names=_names(not_counted))]
        changed += uncounted
    # Another model's window, only where the page says no estimate of its own: one estimate, on
    # one window (round 5, N3). A limit set in config.toml is the same on every window, so then
    # there is none, as for Claude Code's own limit.
    if base is not None and checked and limit is None and expect is None:
        other = next(((w, ", ".join(n)) for w, n in codex_windows(codex_home) if w != window), None)
        if other:
            size, shown = other
            limit_there = codex_budget(size, None)
            skills = base[0]
            fit = codex_rule(skills, limit_there, roots)
            result = _codex_estimate(skills, fit, _on(size), words.ESTIMATE, bare)
            title = words.WINDOW_TITLE.format(size=_size(size))
            two = words.percent(CODEX_SHARE)
            windows.append(_window_card(title, shown, words.ESTIMATE_TAG, limit_there, result, two))

    after = None
    # A limit in the tray counts only where Kitden could estimate today's.
    new_budget = _asked_tokens(asked, window) if limit_card["now"] is not None else None
    if new_budget == budget:
        new_budget = None
    if est is not None and budget and (changes or new_budget is not None):
        budget_after = new_budget if new_budget is not None else budget
        skills, fit = run_est(states_now | changes, budget_after)
        was, now = _codex_full(est[1], lengths), _codex_full(fit, lengths)
        gets = [r.key for r in rows_now if r.key not in changes and r.key in now - was]
        loses = [r.key for r in rows_now if r.key not in changes and r.key in was - now]
        on = words.WITH_LIMIT if limit is not None or new_budget is not None else _on(window)
        result = _codex_estimate(skills, fit, on, words.AFTER_APPLY, bare)
        kind = "codex_bare" if bare else client
        say = f"{result['say']} {_swap(kind, names, gets, loses, result['say'])}".strip()
        after = {"say": say, "gets": gets, "loses": loses, "result": result}
        after["budget"] = budget_after
        before = _codex_estimate(est[0], est[1], on, words.BEFORE_APPLY, bare)
        after["before"] = _before(before, windows)

    plugins = _plugin_items(inventory, client, sent_list.folder)
    adapter = CodexAdapter(codex_home.parent, codex_home=codex_home, list_plugins=dict)
    inside = installed_inside({"codex": adapter})

    def switch_of(item: Item | None) -> dict | None:
        """The Codex plugin's own switch, for a skill of a plugin."""
        if item is None or not from_plugin(item):
            return None
        return _codex_switch(_codex_plugin(plugins, plugin_of(item)), inside)

    # A skill that is off is in no loaded item: its switch and its group go by the item that is
    # off, so it can be turned on again here.
    off_items = {os.path.realpath(i.source.path): i for i in turned_off if i.source.path}
    members = [
        r.item or off_items.get(os.path.realpath(r.file)) if r.file else r.item for r in rows
    ]
    skills = []
    for r, member in zip(rows, members, strict=True):
        logged = None if r.sent is None else len(r.sent)
        side = None if r.then is None else int(_codex_kind(logged, len(r.then)) != "full")
        side = 0 if r.key in proved else side
        if bare:
            side = int(r.sent is None)
        note = words.NOTE_NO_FILE if r.full is None and not bare else None
        if r.item is not None and r.full is not None and not bare:
            note = words.NOTE_CODEX_OFF
            if len(r.full) > CODEX_DESCRIPTION_CAP:
                note = f"{words.NOTE_CODEX_LONG} {note}"
        if r.item is not None and from_plugin(r.item):
            note = words.NOTE_PLUGIN_SWITCH if switch_of(r.item) else words.NOTE_PLUGIN
        # One of Codex's own skills that Kitden has no item for: its file is gone.
        system = member is None and "/.system/" in r.file
        if r.key in proved:
            note = words.NOTE_NO_FILE_WHOLE if r.full is None else words.NOTE_CHANGED_WHOLE
        elif r.changed:
            note = words.NOTE_MOVED_CHANGED if r.elsewhere else words.NOTE_CHANGED
        elif r.moved:  # first, whatever the other note: the size read may not be the chat's
            newer = words.NOTE_MOVED if r.elsewhere else words.NOTE_NEWER
            note = f"{newer} {note}" if note else newer
        if states[r.key] == "off":
            note = words.NOTE_OFF
        elif r.key in asked_for:
            note = words.NOTE_ONLY_ASKED
        size = len(r.full) if r.full is not None else len(r.sent or "")
        text, seen = (
            r.full if r.full is not None else r.sent,
            # Of a list of names only, the agent got no part of a description.
            _seen(r.full, r.sent, 1 if bare else side, _codex_cap(r.full)),
        )
        skills.append(
            _skill(
                client,
                r.name,
                member,
                size,
                side,
                note,
                system,
                description=text,
                seen=seen,
                state=states[r.key],
                plugin_switch=switch_of(r.item),
                source=words.SOURCE_BUILT_IN_CODEX if system else None,
                key=r.key,
            )
        )
    for item in extras:
        text = _codex_description(item.source.path)
        note = _this_chat(words.NOTE_NOT_LISTED, on_pick)
        if item in off_now:
            note = words.NOTE_OFF
        elif _codex_hidden(item.source.path or ""):
            note = words.NOTE_ONLY_ASKED
        offer = switch_of(item)
        skills.append(
            _skill(
                client,
                item.name,
                item,
                len(text or ""),
                None,
                note,
                description=text,
                state="off" if item in off_now else None,
                plugin_switch=offer,
                key=extra_keys[item.id],
            )
        )
    # A listed skill's plugin by its file, which names its marketplace.
    by_file = [plugin_at(r.file) if r.file else None for r in rows]
    groups = _grouped(
        client, skills, [*members, *extras], plugins, [*by_file, *[None] * len(extras)], inside
    )
    # A plugin that the last list did not hold: Codex does not list the skills of one that is off,
    # nor of one turned on since, so Kitden does not guess them. Its group stands with no skills,
    # with its switch (or why there is none), and says when its skills come.
    shown = {g["key"] for g in groups}
    for plugin_id in dict.fromkeys(p.name for p in plugins):
        entries = [p for p in plugins if p.name == plugin_id]
        # The entry that decides here: the project's own when it has one, else the user's.
        deciding = next((p for p in entries if p.scope is not Scope.USER), entries[0])
        if f"plugin:{plugin_id}" in shown:
            continue
        off = deciding.enabled is Enabled.OFF
        name, _, market = plugin_id.partition("@")
        offer = _codex_switch(_codex_plugin(plugins, plugin_id), inside)
        if offer is None and deciding.project:
            why = words.why_project(deciding.project)
        else:
            why = words.CODEX_OFF_PLUGIN if off else words.CODEX_ON_PLUGIN
        groups.append(
            {
                "key": f"plugin:{plugin_id}",
                "kind": "plugin",
                "name": name,
                "from": market or None,
                "lookup": plugin_id,
                "why": why,
                "switch": offer,
                "skills": [],
                "off": off,
            }
        )

    version = f" {sent_list.version}" if sent_list.version else ""
    if checked:
        same = bad and not bare
        check = words.HOW_CODEX_SAME.format(n=bad) if same else words.HOW_CODEX_DOES
    elif counted:
        check = words.HOW_CODEX_COUNTED
    else:
        check = words.HOW_NOT_MATCHED if base is not None else words.HOW_NOT_RUN
    how = [
        words.HOW_CODEX_LIST.format(version=version, when=when),
        words.HOW_CODEX_BARE_RULE if bare else words.HOW_CODEX_RULE,
        f"{words.HOW_CODEX_BARE_CHECK if bare else words.HOW_CODEX_CHECK} {check}",
        *([words.HOW_CODEX_SETTING] if limit is not None else []),
        # A list of names only counts no description, so it says nothing of their sizes.
        *([] if bare else [words.HOW_CODEX_SIZES.format(when=when)]),
        words.HOW_CODEX_TOKENS,
        *uncounted,
        *limit_card.get("counted", []),
        *([limit_card["why"]] if limit_card["why"] else []),
    ]
    return _card(
        client,
        # Said once, as for Claude Code: at the bar for today's limit, or in the changed line.
        lede=words.CONTEXT_LEDE
        if (then_budget is not None and not then_found) or limit_said
        else f"{words.CONTEXT_LEDE} {lede}",
        lamp="warn" if bad else "none" if unknown else "ok",
        # No window and no limit: the page says why there is no limit line, and what brings it.
        message=words.CODEX_NO_WINDOW if budget is None else None,
        **({"sides": list(words.CODEX_BARE_SIDES), "names_only": True} if bare else {}),
        fact={
            "date": date,
            "surface": None,
            "folder": sent_list.folder,
            "version": sent_list.version,
            "chat_kind": found.kind,  # you, or script for a `codex exec` run
        },
        chat=chat_card,
        checked=checked,
        windows=windows,
        skills=skills,
        groups=groups,
        after=after,
        how=how,
        limit=limit_card,
        changed=changed,
        now=expect | {"budget": budget} if expect else None,
    )


# Cursor


def _cursor(inventory, folder: str | None) -> dict:
    """No limit and no log to read (checked 2026-11-06): the skills, split by Only when you ask."""
    client = "cursor"
    items = _skills(inventory, client, folder)
    skills = []
    for item in items:
        asked = item.skill_state == "only-asked"
        text = _description(item.source.path)
        # Cursor has no switch for one skill: its Details say so, and what to do instead.
        note = words.NOTE_ONLY_ASKED if asked else words.CURSOR_NO_SWITCH_NOTE
        skills.append(
            _skill(client, item.name, item, len(text or ""), int(asked), note, description=text)
        )
    message = words.CURSOR_CANNOT_SEE if items else words.NOTHING_TO_FIT
    plugins = [
        i
        for i in effective_view(inventory, client, folder).items
        if i.kind is ItemKind.PLUGIN and i.enabled is not Enabled.OFF
    ]
    if plugins:
        n = len(plugins)
        message += " " + words.CURSOR_PLUGINS[n != 1].format(n=n)
    return _card(client, message=message, skills=skills, how=list(words.HOW_CURSOR))
