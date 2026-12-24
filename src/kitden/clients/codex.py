"""Codex (CLI and the ChatGPT desktop app share ~/.codex). Research R3, write-matrix.md.

Writes are format-preserving TOML edits of `config.toml` (not `codex mcp add`, which drops
comments). Spike S4: the running app keeps outside edits.
"""

import json
import os
import subprocess  # runs the codex command without a shell
import sys
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

from kitden.changes import toml_edit
from kitden.changes.atomic import RefusedWriteError, write_atomic
from kitden.changes.json_splice import ABSENT, PRESENT, UnrecognizedFormatError
from kitden.clients.base import (
    PLUGIN_REMOVE,
    REMOVE_DIRECT,
    SETUP_NAME,
    SKILL_REMOVE,
    ClientAdapter,
    Reader,
    Scan,
    check_toggle,
    exists,
    file_source,
    file_step,
    instruction_items,
    is_built_in,
    is_dir,
    is_direct_entry,
    is_file,
    is_own_skill,
    marketplace_source,
    mcp_item,
    mcp_items,
    plain_source,
    project,
    skill_items,
    skill_name,
    toggle_action,
    unread,
    visible_folders,
)
from kitden.clients.versions import version_command
from kitden.gateways import data_dir, private_data_dir
from kitden.local_gateway.settings import as_dict
from kitden.model import (
    Client,
    Enabled,
    FileEdit,
    Item,
    ItemKind,
    ReadStatus,
    Scope,
    Source,
    SourceKind,
    Step,
    UnknownReason,
)
from kitden.views.words import (
    CHANGE_UNREAD,
    CODEX_BUNDLED_OFF,
    CODEX_SKILLS_NOT_TABLES,
    UNTRUSTED,
)

CLIENT = "codex"
RESTART = "Restart Codex."
# checked 2026-11-15 (learn.chatgpt.com/docs/build-skills): `[skills] max_context_tokens`, the
# skill list's limit in tokens, at most 10,000; unset, 2% of the window.
LIMIT_KEY = ("skills", "max_context_tokens")
REMOTE_HINT = "On/off is stored in your ChatGPT account. Change it in Codex: Plugins."
# Built-in marketplaces live in folders Codex manages itself; other clients cannot add them.
BUILT_IN_FOLDERS = (".codex/.tmp", ".cache/codex-runtimes")
LIST_TIMEOUT_SECONDS = 15
# `codex plugin list --json` results, reused until config.toml changes (the app rewrites it on
# every plugin toggle, spike S4). The same answer is kept in a file in Kitden's data folder, so
# the next `kitden scan` does not wait for Codex again.
PLUGIN_LIST_FILE = "codex-plugins.json"
# A remote plugin's on/off is stored in the ChatGPT account (REMOTE_HINT), so a change made in
# Codex on another computer does not touch this config.toml. A stored answer is therefore used
# for an hour only: long enough for scans one after another, short enough to stay accurate.
PLUGIN_LIST_MAX_AGE_SECONDS = 3600
_LIST_CACHE: dict[tuple, tuple[float, dict]] = {}  # key -> (when it was asked, answer)
# Lists being asked for in the background, so a second quick scan does not ask again.
_FILLING: set[tuple] = set()
_FILL_LOCK = threading.Lock()
REMOTE_INSTALL_RECORD = ".codex-remote-plugin-install.json"
NAME_MAX = 80  # a plugin's display name longer than this is not used
# checked 2026-11-25 (openai/codex, codex-rs/ext/skills/src/loader/mod.rs and discovery.rs, the
# same in 0.159.2 to 0.172.0): the limits of Codex's walk of one skills folder.
MAX_SKILL_DEPTH = 6  # levels of folders below the skills folder
MAX_SKILL_FOLDERS = 2000  # the skills folder too
MAX_SKILL_ENTRIES = 20_000


def _recent(asked_at: float) -> bool:
    """False when an answer is older than an hour or from the future (the clock was set back)."""
    return 0 <= time.time() - asked_at <= PLUGIN_LIST_MAX_AGE_SECONDS


def _is_plugin_state(entry: Any) -> bool:
    return (
        isinstance(entry, dict)
        and isinstance(entry.get("pluginId"), str)
        and isinstance(entry.get("enabled"), bool)
    )


def _plugin_states_only(listing: Any) -> dict | None:
    """`{"installed": [{"pluginId", "enabled"}]}`: the part of `codex plugin list --json` that
    Kitden reads. None when the answer has no `installed` list."""
    installed = as_dict(listing).get("installed")
    if not isinstance(installed, list):
        return None
    return {
        "installed": [
            {"pluginId": p["pluginId"], "enabled": bool(p.get("enabled"))}
            for p in installed
            if isinstance(p, dict) and isinstance(p.get("pluginId"), str)
        ]
    }


def _newest(plugin: Path) -> Path:
    """A cached plugin's files: the plugin folder itself, or its newest version folder."""
    versions = visible_folders(plugin)
    if is_dir(plugin / ".codex-plugin") or not versions:
        return plugin
    return max(versions, key=lambda v: v.stat().st_mtime)


def _display_name(folder: Path) -> str | None:
    """`interface.displayName` in a cached plugin's `.codex-plugin/plugin.json`, its name in
    Codex, with its spaces folded. None when the file is missing or broken, or the name is not
    a short text. A marketplace wrote it, so it is only ever shown as text."""
    try:
        data = json.loads((_newest(folder) / ".codex-plugin/plugin.json").read_text())
    except (OSError, ValueError, RecursionError):
        return None
    face = data.get("interface") if isinstance(data, dict) else None
    value = face.get("displayName") if isinstance(face, dict) else None
    if not isinstance(value, str):
        return None
    name = " ".join(value.split())
    return name if 0 < len(name) <= NAME_MAX else None


def _on(value: Any) -> Enabled:
    return Enabled.OFF if value is False else Enabled.ON


def _skills_in(folder: Path, read: Reader | None = None) -> list[tuple[str, Path, Path | None]]:
    """Skills in `folder`, sub-folders too, as Codex's own walk finds them: (name, real SKILL.md
    path, the skill's folder as found when a link leads to it).

    checked 2026-11-25 (openai/codex, codex-rs/ext/skills/src/loader/discovery.rs and host.rs,
    codex-rs/exec-server/src/local_file_system.rs, 0.159.2 to 0.172.0): a folder with a SKILL.md
    is searched further, hidden folders are not, a linked folder is, each real folder once, and a
    SKILL.md that is itself a link is skipped. Kitden leaves out a SKILL.md right in the skills
    folder, which Codex reads: its folder is all the others' too. A folder that a link leads to is
    searched after the real ones, so a skill found both ways is its real folder. Codex's own
    `.system` folder is hidden too; `_user_skills` reads it on its own.

    A folder or SKILL.md that cannot be read is a problem of `read`, and so is a walk stopped by
    the folder or entry limit (one for the skills folder): Kitden may not follow Codex's order
    exactly. The depth limit is Codex's own, so a folder past it is no problem.
    """
    found: list[tuple[str, Path, Path | None]] = []
    real = deque([(folder, 0, False)])  # folder, levels down, whether a link leads to it
    links: deque[tuple[Path, int, bool]] = deque()
    seen: set[str] = set()
    entries = 0
    while (real or links) and len(seen) < MAX_SKILL_FOLDERS:
        place, depth, linked = (real or links).popleft()
        path = os.path.realpath(place)
        if path in seen:
            continue
        seen.add(path)
        try:
            with os.scandir(place) as listed:
                inside = sorted(listed, key=lambda e: e.name)
        except (FileNotFoundError, NotADirectoryError):
            continue
        except OSError as error:
            unread(read, place, error)
            continue
        for entry in inside:
            entries += 1
            if entries > MAX_SKILL_ENTRIES:
                _stopped(read, folder)
                return found
            try:
                is_folder, is_link = entry.is_dir(), entry.is_symlink()
            except OSError as error:
                unread(read, place / entry.name, error)
                continue
            if is_folder:
                if depth < MAX_SKILL_DEPTH and not entry.name.startswith("."):
                    queue = links if is_link else real
                    queue.append((place / entry.name, depth + 1, linked or is_link))
            elif entry.name == "SKILL.md" and depth and not is_link and entry.is_file():
                skill_md = Path(path) / entry.name
                name = skill_name(skill_md)
                if name == skill_md.parent.name:
                    # Perhaps not read: read it again where the walk found it, so a problem
                    # names that place and not where a link leads.
                    skill_name(place / entry.name, read)
                found.append((name, skill_md, place if linked else None))
    left = [p for p, _, _ in (*real, *links) if os.path.realpath(p) not in seen]
    if left:
        _stopped(read, folder)
    return found


def _stopped(read: Reader | None, folder: Path) -> None:
    """A limit stopped the walk of this skills folder."""
    if read is not None:
        read.problem(folder, UnknownReason.NOT_READ_IN_FULL)


def names_above(project: str, home: Path) -> frozenset[str] | None:
    """The skill names, lower-cased, in `.agents/skills` of each folder above `project` up to
    its repository root, which Codex reads for the project too (docs/clients.md, Codex skills
    row, learn.chatgpt.com/docs/build-skills). The root is the nearest folder from the project
    up that holds `.git`; a project that holds it, or no root before the home folder or `/`,
    reads nothing above. None when a folder there could not be read in full."""
    folder = Path(os.path.realpath(project))
    stop = os.path.realpath(home)
    above: list[Path] = []
    while True:
        try:
            os.lstat(folder / ".git")
            break
        except (FileNotFoundError, NotADirectoryError):
            pass
        except OSError:
            return None
        folder = folder.parent
        if folder == folder.parent or Path(stop).is_relative_to(folder):
            return frozenset()
        above.append(folder)
    read = Reader(CLIENT)
    names = {name.lower() for f in above for name, _, _ in _skills_in(f / ".agents/skills", read)}
    return None if read.problems else frozenset(names)


def skills_off(config: dict) -> set[str]:
    """The SKILL.md paths that config.toml's `[[skills.config]]` turns off. When several entries
    name one path, the last one wins (checked 2026-11-26, Codex's config reference)."""
    rules = as_dict(config.get("skills")).get("config")
    last: dict[str, bool] = {}
    for rule in rules if isinstance(rules, list) else []:
        if (
            isinstance(rule, dict)
            and isinstance(rule.get("enabled"), bool)
            and isinstance(rule.get("path"), str)
        ):
            last[os.path.realpath(rule["path"])] = rule["enabled"]
    return {path for path, enabled in last.items() if not enabled}


def bundled_off(config: dict) -> bool:
    """`[skills.bundled] enabled = false`: all of Codex's own skills are off. Only the boolean
    counts (checked 2026-12-07, docs/clients.md)."""
    bundled = as_dict(as_dict(config.get("skills")).get("bundled"))
    return bundled.get("enabled") is False


def skills_named(config: dict) -> set[str]:
    """What any `[[skills.config]]` entry names, whatever it sets: the real path it gives, or a
    skill's name (an entry with a `name` matches every skill of that name)."""
    rules = as_dict(config.get("skills")).get("config")
    named = set()
    for rule in rules if isinstance(rules, list) else []:
        rule = as_dict(rule)
        if isinstance(rule.get("path"), str):
            named.add(os.path.realpath(rule["path"]))
        if isinstance(rule.get("name"), str):
            named.add(rule["name"])
    return named


def _agents_md(folder: Path) -> list[tuple[Path, str]]:
    """The instruction files Codex looks for in one folder.

    checked 2026-10-22 (learn.chatgpt.com/docs/agent-configuration/agents-md): in CODEX_HOME
    (default ~/.codex) Codex reads AGENTS.override.md if it exists, else AGENTS.md; in a project
    it walks from the project root down to the working folder and reads the same two names in
    each folder (plus names set in `project_doc_fallback_filenames`, not read here). Kitden
    lists both files when both exist. checked 2026-11-25 (openai/codex PR 39837,
    `is_untrusted()` in codex-rs/config/src/config_toml.rs): Codex skips a project's files only
    when its `trust_level` is exactly "untrusted"; a project with no `trust_level` is read.
    Kitden lists a project's files except in an untrusted project (the caller decides).
    """
    return [(folder / "AGENTS.override.md", "instructions"), (folder / "AGENTS.md", "instructions")]


class CodexAdapter(ClientAdapter):
    id = CLIENT
    display_name = "Codex"
    config_root = ".codex"
    # Codex also reads ~/.codex/skills; the shared folder is the one Cursor reads too.
    skills_folder = ".agents/skills"
    skill_note = RESTART

    def __init__(
        self,
        home: Path,
        read_version=None,
        codex_home: Path | None = None,
        list_plugins: Callable[[], dict] | None = None,
        quick: bool = False,
        on_slow_answer: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(home, read_version)
        # A quick scan does not wait for `codex plugin list` (15 s on a real Mac, 2026-10-20):
        # it asks in the background, and plugins without a config.toml entry show "Unknown"
        # until `on_slow_answer` says the answer is in and a new scan reads it.
        self.quick = quick
        self.on_slow_answer = on_slow_answer
        env_home = os.environ.get("CODEX_HOME")
        self.codex_home = codex_home or (Path(env_home) if env_home else home / ".codex")
        self._list_plugins = list_plugins or self._run_plugin_list

    def detect(self) -> Client:
        """The base answer; the settings folder is CODEX_HOME, which can sit elsewhere."""
        return replace(super().detect(), config_roots=(str(self.codex_home),))

    def _list_key(self) -> tuple:
        config = self.codex_home / "config.toml"
        stat = config.stat() if exists(config) else None
        return (str(self.codex_home), stat.st_mtime_ns if stat else 0, stat.st_size if stat else 0)

    def _run_plugin_list(self) -> dict:
        """`codex plugin list --json`, the only local view of remote plugins' on/off."""
        command = version_command(CLIENT)
        if command is None:
            return {}
        key = self._list_key()
        remembered = _LIST_CACHE.get(key)
        if remembered is not None and _recent(remembered[0]):
            return remembered[1]
        if (kept := self._read_kept(key)) is not None:
            _LIST_CACHE[key] = kept
            return kept[1]
        if self.quick:
            self.skipped = True
            self._ask_later(command, key)
            return {}
        print(
            f"Asking Codex which plugins are on (up to {LIST_TIMEOUT_SECONDS} s)…",
            file=sys.stderr,
            flush=True,
        )
        return self._ask(command, key)

    def _read_kept(self, key: tuple) -> tuple[float, dict] | None:
        """The stored answer and when it was asked, if it was made for this config.toml and is
        recent; None otherwise."""
        try:
            data = json.loads((data_dir(self.home) / PLUGIN_LIST_FILE).read_text())
        except (OSError, ValueError):
            return None
        if not isinstance(data, dict) or data.get("key") != list(key):
            return None
        asked_at = data.get("asked_at")
        if not isinstance(asked_at, int | float) or isinstance(asked_at, bool):
            return None
        if not _recent(asked_at):
            return None  # too old, or written in the future: ask Codex again
        plugins = data.get("installed")
        if not isinstance(plugins, list) or not all(_is_plugin_state(p) for p in plugins):
            return None
        return asked_at, {"installed": plugins}

    def _keep(self, key: tuple, asked_at: float, listing: dict) -> None:
        """Store an answer. Only the plugin ids and whether each is on: that is all Kitden reads,
        and Codex's own output may hold more."""
        data = {"key": list(key), "asked_at": asked_at, "installed": listing["installed"]}
        try:
            folder = private_data_dir(self.home)
            written = write_atomic(folder / PLUGIN_LIST_FILE, json.dumps(data, indent=2).encode())
            written.chmod(0o600)
        except (OSError, RefusedWriteError):
            pass  # a repeat run asks Codex again; the scan itself is fine

    def _ask(self, command: list[str], key: tuple) -> dict:
        env = {**os.environ, "HOME": str(self.home), "CODEX_HOME": str(self.codex_home)}
        done = subprocess.run(  # noqa: S603 - fixed client command, no shell
            [command[0], "plugin", "list", "--json"],
            env=env,
            capture_output=True,
            text=True,
            timeout=LIST_TIMEOUT_SECONDS,
            check=False,
        )
        listing = _plugin_states_only(json.loads(done.stdout)) if done.returncode == 0 else None
        asked_at = time.time()
        _LIST_CACHE[key] = (asked_at, listing or {})
        if listing is not None:  # a failed or timed out call (it raises above) is never stored
            self._keep(key, asked_at, listing)
        return _LIST_CACHE[key][1]

    def _ask_later(self, command: list[str], key: tuple) -> None:
        """Ask for the list in a thread, once per config.toml; then call `on_slow_answer`."""
        with _FILL_LOCK:
            if key in _FILLING:
                return
            _FILLING.add(key)

        def ask() -> None:
            try:
                self._ask(command, key)
            except (OSError, ValueError, subprocess.SubprocessError):
                _LIST_CACHE[key] = (
                    time.time(),
                    {},
                )  # no answer: the plugins stay "Unknown", no retry loop
            finally:
                with _FILL_LOCK:
                    _FILLING.discard(key)
            if self.on_slow_answer:
                self.on_slow_answer()

        threading.Thread(target=ask, name="codex-plugin-list", daemon=True).start()

    def _plugin_states(self) -> dict[str, bool]:
        if self._read_version() is None:
            return {}
        try:
            listing = self._list_plugins()
        except (OSError, ValueError, subprocess.SubprocessError):
            return {}
        installed = as_dict(listing).get("installed")
        plugins = installed if isinstance(installed, list) else []
        return {
            p["pluginId"]: bool(p.get("enabled"))
            for p in plugins
            if isinstance(p, dict) and isinstance(p.get("pluginId"), str)
        }

    def item_actions(self, item: Item) -> tuple[str, ...]:
        if is_direct_entry(item, CLIENT, {Scope.USER, Scope.PROJECT}):
            # Its own `enabled` key turns it on or off, as a plugin's does; not in a project
            # Codex does not read (`change_hint` says so).
            return (REMOVE_DIRECT, *(() if item.change_hint else toggle_action(item)))
        if (
            item.kind is ItemKind.PLUGIN
            and item.client == CLIENT
            and item.source.kind is SourceKind.FILE
            and item.source.read_status is ReadStatus.OK
        ):
            # A project's table only turns the plugin on or off there; removing uninstalls it
            # for every project, so it is offered on the user's row.
            if item.scope is Scope.PROJECT:
                return toggle_action(item)
            return (*toggle_action(item), PLUGIN_REMOVE)
        if is_own_skill(item, CLIENT):
            return (SKILL_REMOVE,)
        return ()

    # checked 2026-11-26 (learn.chatgpt.com/docs/extend/mcp): `enabled = false` in
    # `[mcp_servers.<name>]` turns a server off without deleting it.
    def plugin_step(self, item: Item, enable: bool) -> Step:
        """A plugin's or a direct MCP server's `enabled` key, in the file that holds it."""
        check_toggle(self, item, enable)
        table = "mcp_servers" if item.kind is ItemKind.MCP_SERVER else "plugins"
        edit = FileEdit(
            path=str(item.source.path),
            fmt="toml",
            key=(table, item.name, "enabled"),
            after=enable,
        )
        return Step(
            client=CLIENT,
            scope=item.scope,
            name=item.name,
            edit=edit,
            restart_note=RESTART,
            shared_file=item.scope is Scope.PROJECT,
        )

    # checked 2026-10-26 (learn.chatgpt.com/docs/build-skills, "Enable or disable local Codex
    # skills"): a `[[skills.config]]` entry in ~/.codex/config.toml whose `path` is the skill's
    # SKILL.md, with `enabled = false`, turns the skill off without deleting it; restart Codex
    # after the change. The docs name no project file for it.
    # checked 2026-11-26 (learn.chatgpt.com/docs/config-file/config-reference):
    # `skills.config.<index>.enabled` enables or disables the skill; the last matching entry
    # wins.
    def skill_rule_step(self, item: Item, on: bool = False) -> Step:
        """Turn one skill off for all projects: its `[[skills.config]]` table gets
        `enabled = false`, or a new table is added after the others; `on` sets it back to true
        (with no table there, the skill is on already). The step edits that one table
        (toml_edit.pick), so a change to another skill is another entry."""
        config = self.codex_home / "config.toml"
        try:
            text = config.read_text() if is_file(config) else ""
        except (OSError, UnicodeDecodeError):
            raise ValueError(CHANGE_UNREAD.format(config.name)) from None
        found = toml_edit.get_value(text, ("skills", "config"))
        rules = [] if found is ABSENT else found
        if not isinstance(rules, list) or not all(isinstance(r, dict) for r in rules):
            raise ValueError(CODEX_SKILLS_NOT_TABLES)
        path = str(item.source.path)
        # A table may spell the path another way (a link); the scan compares real paths.
        mine = [r for r in rules if os.path.realpath(str(r.get("path", ""))) == path]
        if on and not mine:
            raise ValueError(f"{item.name} is on already.")
        after = {**mine[-1], "enabled": on} if mine else {"path": path, "enabled": False}
        key = ("skills", "config", toml_edit.pick(str(after["path"])))
        try:
            # An inline list (`config = [ {...} ]`) reads as tables but cannot take the edit:
            # say so now, not at Apply.
            toml_edit.set_value(text, key, after)
        except UnrecognizedFormatError:
            raise ValueError(CODEX_SKILLS_NOT_TABLES) from None
        edit = FileEdit(path=str(config), fmt="toml", key=key, after=after)
        return Step(
            client=CLIENT, scope=Scope.USER, name=item.name, edit=edit, restart_note=RESTART
        )

    # Whether a project's `.codex/config.toml` or a profile can set the key too is not known to
    # Kitden (docs/clients.md, 2026-11-23): it writes the user file only, as it reads.
    def skill_limit_step(self, value: Any) -> Step:
        """`[skills] max_context_tokens` set to `value` in the user's config.toml; ABSENT takes it
        out, so the default (2% of the window) applies again. `[[skills.config]]` tables stay."""
        config = self.codex_home / "config.toml"
        try:
            text = config.read_text() if is_file(config) else ""
            if value is not ABSENT:
                toml_edit.set_value(text, LIMIT_KEY, value)
        except (OSError, UnicodeDecodeError):
            raise ValueError(CHANGE_UNREAD.format(config.name)) from None
        except UnrecognizedFormatError:
            raise ValueError(CODEX_SKILLS_NOT_TABLES) from None
        edit = FileEdit(path=str(config), fmt="toml", key=LIMIT_KEY, after=value)
        return Step(
            client=CLIENT, scope=Scope.USER, name=LIMIT_KEY[1], edit=edit, restart_note=RESTART
        )

    def marketplace_sources(self) -> dict[str, str | None]:
        config = as_dict(Reader(CLIENT).toml(self.codex_home / "config.toml"))
        sources: dict[str, str | None] = {}
        for name, entry in as_dict(config.get("marketplaces")).items():
            source = as_dict(entry).get("source")
            built_in = name.startswith("openai-") or (
                isinstance(source, str) and any(f in source for f in BUILT_IN_FOLDERS)
            )
            sources[name] = None if built_in or not isinstance(source, str) else source
        return sources

    def marketplace_add_step(self, name: str, source: str) -> Step:
        plain_source(source, "Codex")  # the source goes into the arguments
        # Checked 2026-10-19 (0.163): these commands touch only their own tables in config.toml;
        # comments and order stay, and `remove` gives back the exact bytes.
        edit = FileEdit(
            path=str(self.codex_home / "config.toml"),
            fmt="toml",
            key=("marketplaces", name),
            after=PRESENT,
            check="entry",
        )
        return Step(
            client=CLIENT,
            scope=Scope.USER,
            name=name,
            edit=edit,
            mechanism="client_cli",
            command=["codex", "plugin", "marketplace", "add", source, "--json"],
            undo_command=["codex", "plugin", "marketplace", "remove", name],
        )

    # checked 2026-10-22 (learn.chatgpt.com/docs/plugins): Codex installs a plugin for its
    # whole environment; the docs show no per-project install.
    def plugin_install_step(self, plugin_id: str, project: str | None = None) -> Step:
        if project is not None:
            raise ValueError(
                "Codex has no project place for a plugin here; add it for all projects."
            )
        edit = FileEdit(
            path=str(self.codex_home / "config.toml"),
            fmt="toml",
            key=("plugins", plugin_id, "enabled"),
            after=True,
            check="entry",
        )
        return Step(
            client=CLIENT,
            scope=Scope.USER,
            name=plugin_id,
            edit=edit,
            mechanism="client_cli",
            command=["codex", "plugin", "add", plugin_id, "--json"],
            undo_command=["codex", "plugin", "remove", plugin_id],
            restart_note=RESTART,
        )

    # checked 2026-10-22: no codex command on this Mac, and the plugins docs
    # (learn.chatgpt.com/docs/plugins) show only the /plugins browser. `codex plugin remove <id>`
    # is in `codex plugin --help` of 0.163 (research of 2026-10-19); that it deletes the
    # `[plugins."<id>"]` table is assumed, and a different result fails the check and is undone.
    def plugin_remove_step(self, item: Item) -> Step:
        if PLUGIN_REMOVE not in self.item_actions(item):
            raise ValueError(f"{item.name} cannot be removed here")
        edit = FileEdit(
            path=str(item.source.path),
            fmt="toml",
            key=("plugins", item.name),
            after=ABSENT,
            check="entry",
        )
        return Step(
            client=CLIENT,
            scope=item.scope,
            name=item.name,
            edit=edit,
            mechanism="client_cli",
            command=["codex", "plugin", "remove", item.name],
            undo_command=["codex", "plugin", "add", item.name, "--json"],
            restart_note=RESTART,
        )

    def trusts(self, project: str) -> bool:
        """config.toml marks the project as trusted."""
        config = as_dict(Reader(CLIENT).toml(self.codex_home / "config.toml"))
        settings = as_dict(as_dict(config.get("projects")).get(project))
        return settings.get("trust_level") == "trusted"

    def skill_refusal(self, project: str | None = None) -> str | None:
        if project is not None and not self.trusts(project):
            name = Path(project).name
            return f"Codex does not trust {name} yet, so it would not load the skill there."
        return None

    def skill_copy_step(self, folder: Path, readers: list[str], project: str | None = None) -> Step:
        if refusal := self.skill_refusal(project):
            raise ValueError(refusal)
        return super().skill_copy_step(folder, readers, project)

    def marketplace_roots(self) -> dict[str, Path]:
        """Marketplaces from config.toml, plus the curated one Codex keeps in `.tmp`. A local
        one is its folder; a git one is the copy Codex clones into `.tmp/marketplaces/<name>`
        (seen with Codex 0.163.0, 2026-10-20)."""
        config = as_dict(Reader(CLIENT).toml(self.codex_home / "config.toml"))
        roots = {}
        for name, entry in as_dict(config.get("marketplaces")).items():
            source = as_dict(entry).get("source")
            kind = as_dict(entry).get("source_type")
            if kind == "local" and isinstance(source, str) and Path(source).is_dir():
                roots[name] = Path(source)
            elif kind == "git" and is_dir(self.codex_home / ".tmp/marketplaces" / name):
                roots[name] = self.codex_home / ".tmp/marketplaces" / name
        curated = self.codex_home / ".tmp/plugins"
        listed = as_dict(Reader(CLIENT).json(curated / ".agents/plugins/marketplace.json"))
        if isinstance(listed.get("name"), str):
            roots.setdefault(listed["name"], curated)
        return roots

    def setup_server_step(self, command: str, args: list[str]) -> Step:
        return self._add_entry(SETUP_NAME, {"command": command, "args": args})

    def _add_entry(self, name: str, value: dict[str, Any]) -> Step:
        path = self.codex_home / "config.toml"
        return file_step(CLIENT, path, "toml", ("mcp_servers", name), value, Scope.USER, RESTART)

    def remove_step(self, item: Item) -> Step:
        if REMOVE_DIRECT not in self.item_actions(item):
            raise ValueError(f"{item.name} cannot be removed here")
        key = ("mcp_servers", item.name)
        return file_step(CLIENT, item.source.path, "toml", key, ABSENT, item.scope, RESTART)

    def scan(self) -> Scan:
        read = Reader(CLIENT)
        scan = Scan()
        config_path = self.codex_home / "config.toml"
        config = as_dict(read.toml(config_path))

        for name, entry in as_dict(config.get("mcp_servers")).items():
            scan.items.append(
                mcp_item(
                    CLIENT,
                    name,
                    entry,
                    file_source(config_path, CLIENT, f"mcp_servers.{name}"),
                    Scope.USER,
                    enabled=_on(as_dict(entry).get("enabled")),
                )
            )

        configured = as_dict(config.get("plugins"))
        for plugin_id, entry in configured.items():
            enabled = _on(as_dict(entry).get("enabled"))
            scan.items.append(
                Item(
                    client=CLIENT,
                    kind=ItemKind.PLUGIN,
                    name=plugin_id,
                    source=file_source(config_path, CLIENT, f"plugins.{plugin_id}"),
                    scope=Scope.USER,
                    enabled=enabled,
                )
            )
            scan.items += self._plugin_servers(read, self._plugin_folder(plugin_id), enabled)
        cached = self._cached_plugins(set(configured))
        scan.items += cached
        installed = set(configured) | {i.name for i in cached}

        for name, entry in as_dict(config.get("marketplaces")).items():
            where = marketplace_source(as_dict(entry))
            scan.items.append(
                Item(
                    client=CLIENT,
                    kind=ItemKind.MARKETPLACE,
                    name=name,
                    source=file_source(config_path, CLIENT, f"marketplaces.{name}"),
                    scope=Scope.USER,
                    summary=(("source", where),) if where else (),
                )
            )

        disabled_skills = skills_off(config)
        scan.skill_rules = skills_named(config)
        all_own_off = bundled_off(config)
        for item in self._user_skills(read):
            if all_own_off and is_built_in(item):
                # No switch: `[skills.bundled]` wins over a `[[skills.config]]` entry.
                item = replace(item, enabled=Enabled.OFF, change_hint=CODEX_BUNDLED_OFF)
            else:
                off = item.source.path in disabled_skills
                item = replace(item, enabled=Enabled.OFF if off else Enabled.ON)
            scan.items.append(item)

        scan.items += instruction_items(CLIENT, _agents_md(self.codex_home), Scope.USER, CLIENT)

        for path, settings in as_dict(config.get("projects")).items():
            scan.projects.append(project(path, CLIENT))
            trusted = as_dict(settings).get("trust_level") == "trusted"
            scan.items += self._project(
                read, Path(path), trusted, disabled_skills, installed, scan.skill_rules
            )
            # The user's file lives in codex_home, so a home-folder project's files are its own.
            if as_dict(settings).get("trust_level") != "untrusted":
                files = _agents_md(Path(path))
                scan.items += instruction_items(CLIENT, files, Scope.PROJECT, CLIENT, project=path)

        scan.problems = read.problems
        return scan

    def user_places(self, kind: ItemKind) -> list[Path]:
        own = [self.codex_home / "skills"] if kind is ItemKind.SKILL else []
        return super().user_places(kind) + own

    def _user_skills(self, read: Reader) -> list[Item]:
        """The skills of both user folders and Codex's own `skills/.system`. Codex loads a
        SKILL.md once, however many links lead to it (checked 2026-11-25,
        codex-rs/ext/skills/src/loader/host_merge.rs): a skill in one folder that the other links
        to is its real folder, and a skill of Codex's own stays Codex's own."""
        by_path: dict[str | None, Item] = {}
        folders = (
            (self.home / ".agents/skills", SourceKind.FOLDER),
            (self.codex_home / "skills", SourceKind.FOLDER),
            (self.codex_home / "skills/.system", SourceKind.BUILT_IN),
        )
        for folder, kind in folders:
            for item in skill_items(
                CLIENT, folder, Scope.USER, CLIENT, kind=kind, find=_skills_in, read=read
            ):
                kept = by_path.get(item.source.path)
                linked = kept is not None and kept.source.link_path and not item.source.link_path
                if kept is None or linked or is_built_in(item):
                    by_path[item.source.path] = item
        return list(by_path.values())

    def _project(
        self,
        read: Reader,
        root: Path,
        trusted: bool,
        off: set[str],
        installed: set[str],
        named: set[str],
    ) -> list[Item]:
        """The project's own items. `named` gets what its `[[skills.config]]` entries name: whether
        Codex reads them there is not checked (docs/clients.md), so Kitden only notes them."""
        items = []
        layer_path = root / ".codex/config.toml"
        layer = as_dict(read.toml(layer_path))
        named |= skills_named(layer)
        for name, entry in as_dict(layer.get("mcp_servers")).items():
            state = _on(as_dict(entry).get("enabled")) if trusted else Enabled.OFF
            item = mcp_item(
                CLIENT,
                name,
                entry,
                file_source(layer_path, CLIENT, f"mcp_servers.{name}"),
                Scope.PROJECT,
                project=str(root),
                enabled=state,
            )
            # Off because Codex does not read the file: its `enabled` key would change nothing.
            hint = None if trusted else UNTRUSTED.format(root.name)
            items.append(replace(item, change_hint=hint) if hint else item)
        # checked 2026-11-15 (developers.openai.com/plugins/build/plugins, and Codex 0.167.0 in a
        # sandbox home with `codex plugin list --json`): `[plugins."<id>"] enabled` in a trusted
        # project's `.codex/config.toml` turns an installed plugin on or off in that project
        # only. A table without `enabled` leaves the user's choice; an untrusted file does
        # nothing. A table for a plugin the user has not installed (no user table and no cache
        # folder) loaded nothing, so it gets no row: on/off there would change nothing.
        if trusted:
            for plugin_id, entry in as_dict(layer.get("plugins")).items():
                value = as_dict(entry).get("enabled")
                if isinstance(value, bool) and plugin_id in installed:
                    items.append(
                        Item(
                            client=CLIENT,
                            kind=ItemKind.PLUGIN,
                            name=plugin_id,
                            source=file_source(layer_path, CLIENT, f"plugins.{plugin_id}"),
                            scope=Scope.PROJECT,
                            project=str(root),
                            enabled=_on(value),
                            state_scope=Scope.PROJECT,
                        )
                    )
        # checked 2026-10-22 (learn.chatgpt.com/docs/build-skills): Codex reads `.agents/skills`
        # from the folder it starts in up to the repository root. The docs do not say whether an
        # untrusted project's skills load; Kitden counts them only in a trusted project, as it
        # does the project's config.toml.
        # A `[[skills.config]]` entry names a skill by its path, so it turns off a project's copy
        # too (`skill_rule_step`).
        if trusted:
            for item in skill_items(
                CLIENT,
                root / ".agents/skills",
                Scope.PROJECT,
                CLIENT,
                project=str(root),
                find=_skills_in,
                read=read,
            ):
                items.append(
                    replace(item, enabled=Enabled.OFF) if item.source.path in off else item
                )
        return items

    def _plugin_folder(self, plugin_id: str) -> Path:
        name, _, marketplace = plugin_id.partition("@")
        return self.codex_home / "plugins/cache" / marketplace / name

    def plugin_folders(self) -> dict[str, Path]:
        """Plugin id -> its folder in Codex's plugin cache.

        The cache is `plugins/cache/<marketplace>/<plugin>/`, and the files may sit one version
        folder down (the newest one is used). Hidden folders are skipped.
        """
        out: dict[str, Path] = {}
        for marketplace in visible_folders(self.codex_home / "plugins/cache"):
            for plugin in visible_folders(marketplace):
                out[f"{plugin.name}@{marketplace.name}"] = _newest(plugin)
        return out

    def _plugin_servers(self, read: Reader, folder: Path, enabled: Enabled) -> list[Item]:
        """MCP servers a plugin bundles: `mcp.json` (the portable format) or `.mcp.json`, in the
        plugin folder or in one of its version folders (feature 003, research R8)."""
        items: list[Item] = []
        if not is_dir(folder):
            return items
        for place in [folder, *sorted(p for p in folder.iterdir() if is_dir(p))]:
            names = ("mcp.json", ".mcp.json")
            mcp_path = next((place / n for n in names if is_file(place / n)), None)
            if mcp_path is None:
                continue
            servers = as_dict(read.json(mcp_path)).get("mcpServers")
            items += mcp_items(
                CLIENT, servers, mcp_path, Scope.PLUGIN, enabled=enabled, kind=SourceKind.PLUGIN
            )
        return items

    def _cached_plugins(self, configured: set[str]) -> list[Item]:
        """Plugins in the local cache without a config entry: their state is not local.

        A remote plugin (with an install record) keeps its on/off in the ChatGPT account
        (spike S4).
        """
        cache = self.codex_home / "plugins/cache"
        folders = [
            (f"{plugin.name}@{marketplace.name}", plugin)
            for marketplace in (sorted(cache.iterdir()) if is_dir(cache) else [])
            for plugin in (sorted(marketplace.iterdir()) if is_dir(marketplace) else [])
            if is_dir(plugin) and not plugin.name.startswith(".")
        ]
        folders = [(plugin_id, path) for plugin_id, path in folders if plugin_id not in configured]
        states = self._plugin_states() if folders else {}
        items = []
        for plugin_id, plugin in folders:
            remote = is_file(plugin / REMOTE_INSTALL_RECORD)
            name = _display_name(plugin)
            known = plugin_id in states
            source = Source(
                kind=SourceKind.PLUGIN,
                path=str(plugin),
                owner_client=CLIENT,
                read_status=ReadStatus.OK if known else ReadStatus.UNKNOWN,
                unknown_reason=None
                if known
                else (UnknownReason.STORED_IN_ACCOUNT if remote else UnknownReason.NOT_DOCUMENTED),
            )
            items.append(
                Item(
                    client=CLIENT,
                    kind=ItemKind.PLUGIN,
                    name=plugin_id,
                    source=source,
                    scope=Scope.USER,
                    enabled=_on(states[plugin_id]) if known else Enabled.UNKNOWN,
                    summary=(("display_name", name),) if name else (),
                    change_hint=REMOTE_HINT if remote else None,
                )
            )
        return items
