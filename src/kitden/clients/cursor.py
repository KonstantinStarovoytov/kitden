"""Cursor (IDE and the `agent` CLI). Research R3, R5; spikes S1, S5; write-matrix.md.

Cursor keeps plugin installs and some switches in internal SQLite databases. We read them in
read-only mode and only through an allowlist of non-secret keys, and never write them. The only
writes are minimal JSON edits of `mcp.json`.
"""

import json
import os
import sqlite3
import stat
from contextlib import closing
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

from kitden.changes.json_splice import ABSENT
from kitden.clients.base import (
    REMOVE_DIRECT,
    SETUP_NAME,
    SKILL_REMOVE,
    ClientAdapter,
    Reader,
    Scan,
    expand,
    file_source,
    file_step,
    holds_skill,
    hook_items,
    instruction_items,
    is_dir,
    is_direct_entry,
    is_file,
    is_home,
    is_own_skill,
    listed,
    mcp_items,
    project,
    skill_name,
    unread,
    visible_folders,
    waits_to_be_asked,
)
from kitden.local_gateway.settings import as_dict
from kitden.model import (
    Enabled,
    Item,
    ItemKind,
    ReadStatus,
    Scope,
    Source,
    SourceKind,
    Step,
    UnknownReason,
)
from kitden.system import cursor_state_dir

CLIENT = "cursor"
RESTART = "Restart Cursor."
# checked 2026-10-22 (cursor.com/docs/plugins): installed plugins are managed in Customize, and
# an install is for the user or a project. The menu words come from spike S1 (Cursor 3.21).
CURSOR_HINT = (
    "Cursor keeps its plugins in its own database. Remove it in Cursor: Customize → Plugins. "
    "The plugin's menu there has Add for Myself / Add to Project."
)
IMPORT_HINT = (
    "Cursor loads this Claude Code plugin. Turn it off in Claude Code, or turn off "
    "Include Third-Party Plugins in Cursor Settings."
)
# In kitden.system's Cursor state folder. On Linux Cursor, a VS Code build, is assumed to keep
# it where VS Code does, ~/.config/Cursor/User (checked 2026-11-03 against VS Code's own
# layout); to confirm on a real install before release.
STATE_DB = "globalStorage/state.vscdb"
WORKSPACE_STATE = "workspaceStorage"
SNAPSHOT_PREFIX = "workbench.customize.primitiveSourceSnapshot."
REACTIVE_KEY = (
    "src.vs.platform.reactivestorage.browser.reactiveStorageServiceImpl"
    ".persistentStorage.applicationUser"
)
LOCAL_HINT = "Cursor loads it from its local plugins folder."
INSTALLED_PREFIX = "cursor.plugins.installedIds."
SWITCHES = ("thirdPartyExtensibilityEnabled", "importPluginsFromClaudeOnBoot")
# The scopes of a Claude Code install for one project, in installed_plugins.json.
OWN_INSTALLS = ("project", "local")
MAX_SKILL_DEPTH = 4
# Entries a look below a folder past MAX_SKILL_DEPTH visits for a SKILL.md before it stops.
MAX_LOOK = 200


def _skills_in(
    folder: Path,
    read: Reader | None = None,
    depth: int = MAX_SKILL_DEPTH,
    root: Path | None = None,
) -> list[tuple[str, Path, Path | None]]:
    """Skills in `folder`, sub-folders too, up to `depth` levels down.

    checked 2026-11-14 (https://cursor.com/docs/context/skills, "Nested skill directories"):
    Cursor reads skills in `.cursor/skills`, `.agents/skills`, `.claude/skills` and
    `.codex/skills`, sub-folders too. The docs name no switch for the last two; Cursor 3.29.9's
    own code reads them only with third-party on (checked 2026-11-15). A folder with a
    `SKILL.md` is a skill (not searched further); one without is a category. Hidden folders and
    symlinked category folders are skipped; a symlinked skill folder still counts, with its link.

    checked 2026-12-13 (https://docs.grok.com/build/agents-window/skills, "Nested skill
    directories"): Cursor walks the skills folder with no depth named, so a category Kitden does
    not enter for its own limit, with a SKILL.md below it (_skill_below), is a problem of `read`
    for `root`, the skills folder: not read in full. So is a folder or SKILL.md that cannot be
    read.
    """
    root = root or folder
    found: list[tuple[str, Path, Path | None]] = []
    for entry in listed(folder, read):
        if entry.name.startswith("."):
            continue
        try:
            if not stat.S_ISDIR(entry.stat().st_mode):
                continue
            is_link = entry.is_symlink()
        except FileNotFoundError:
            continue
        except OSError as error:
            unread(read, entry, error)
            continue
        if holds_skill(entry, read):
            skill_md = entry / "SKILL.md"
            link = entry if is_link or skill_md.is_symlink() else None
            found.append((skill_name(skill_md, read), Path(os.path.realpath(skill_md)), link))
        elif is_link or (read is not None and read.failed(entry)):
            continue
        elif depth > 1:
            found += _skills_in(entry, read, depth - 1, root)
        elif read is not None and not read.failed(root) and _skill_below(entry):
            read.problem(root, UnknownReason.NOT_READ_IN_FULL)
    return found


def _skill_below(folder: Path) -> bool:
    """Whether a skill may sit below `folder`, past Kitden's depth: below it, outside hidden
    folders as Cursor reads them, an entry named SKILL.md (any case), a link (never followed) or
    a folder that cannot be listed, or more than MAX_LOOK entries. Reads no file."""
    stack, seen = [folder], 0
    while stack:
        try:
            with os.scandir(stack.pop()) as entries:
                for entry in entries:
                    seen += 1
                    if seen > MAX_LOOK:
                        return True
                    if entry.name.startswith("."):
                        continue
                    if entry.is_symlink() or entry.name.lower() == "skill.md":
                        return True
                    if entry.is_dir(follow_symlinks=False):
                        stack.append(Path(entry.path))
        except OSError:
            return True
    return False


def _switches(flags: dict) -> tuple[bool, bool]:
    """Include Third-Party Plugins, and with it the import of Claude Code plugins (both on by
    default)."""
    third_party = flags.get("thirdPartyExtensibilityEnabled", True) is not False
    imports = flags.get("importPluginsFromClaudeOnBoot", True) is not False
    return third_party, third_party and imports


def _workspaces(key: str) -> list[str | None]:
    """'cursor.plugins.installedIds.<team>|<workspace>' -> project paths (None = no project)."""
    workspace = key.split("|", 1)[1] if "|" in key else "no-workspace"
    if workspace == "no-workspace":
        return [None]
    return [unquote(urlsplit(uri).path) for uri in workspace.split(",")]


class CursorAdapter(ClientAdapter):
    id = CLIENT
    display_name = "Cursor"
    config_root = ".cursor"
    skills_folder = ".cursor/skills"
    skill_note = RESTART

    def item_actions(self, item: Item) -> tuple[str, ...]:
        if is_direct_entry(item, CLIENT, {Scope.USER, Scope.PROJECT}):
            return (REMOVE_DIRECT,)
        return (SKILL_REMOVE,) if is_own_skill(item, CLIENT) else ()

    def reads_other_clients(self) -> bool:
        """Include Third-Party Plugins is on (the default): Cursor also reads ~/.claude/skills
        and ~/.codex/skills, sub-folders too, so a skill there reaches Cursor too."""
        _, flags = self._state(Reader(CLIENT))
        return _switches(flags)[0]

    def user_places(self, kind: ItemKind) -> list[Path]:
        if kind is not ItemKind.SKILL:
            return []
        others = (".claude/skills", ".codex/skills") if self.reads_other_clients() else ()
        return [self.home / p for p in (".cursor/skills", ".agents/skills", *others)]

    def imports_claude_plugins(self) -> bool:
        """Include Third-Party Plugins and the import of Claude Code plugins are both on (the
        defaults): Cursor loads the plugins Claude Code has, as the scan reads them."""
        _, flags = self._state(Reader(CLIENT))
        return _switches(flags)[1]

    def setup_server_step(self, command: str, args: list[str]) -> Step:
        return self._add_entry(SETUP_NAME, {"command": command, "args": args})

    def _add_entry(self, name: str, value: dict[str, Any]) -> Step:
        path = self.home / ".cursor/mcp.json"
        return file_step(CLIENT, path, "json", ("mcpServers", name), value, Scope.USER, RESTART)

    def remove_step(self, item: Item) -> Step:
        if REMOVE_DIRECT not in self.item_actions(item):
            raise ValueError(f"{item.name} cannot be removed here")
        key = ("mcpServers", item.name)
        return file_step(CLIENT, item.source.path, "json", key, ABSENT, item.scope, RESTART)

    def scan(self) -> Scan:
        read = Reader(CLIENT)
        scan = Scan()
        installed, flags = self._state(read)
        third_party, import_claude_plugins = _switches(flags)

        workspaces = sorted({p for key in installed for p in _workspaces(key) if p})
        scan.projects = [project(path, CLIENT) for path in workspaces]

        user_mcp = self.home / ".cursor/mcp.json"
        servers = as_dict(read.json(user_mcp)).get("mcpServers")
        scan.items += mcp_items(CLIENT, servers, user_mcp, Scope.USER)
        for path in workspaces:
            mcp_path = Path(path) / ".cursor/mcp.json"
            servers = as_dict(read.json(mcp_path)).get("mcpServers")
            scan.items += mcp_items(CLIENT, servers, mcp_path, Scope.PROJECT, project=path)

        scan.items += self._skills(read, self.home, Scope.USER, None, third_party)
        for path in workspaces:
            scan.items += self._skills(read, Path(path), Scope.PROJECT, path, third_party)

        scan.items += self._instructions(workspaces)
        scan.items += self._plugins(installed)
        scan.items += self._local_plugins(read)
        if import_claude_plugins:
            scan.items += self._claude_plugins(read, workspaces)

        marketplaces = self.home / ".cursor/plugins/marketplaces"
        for folder in sorted(marketplaces.iterdir()) if is_dir(marketplaces) else []:
            if is_dir(folder) and not folder.name.startswith("."):
                scan.items.append(
                    Item(
                        client=CLIENT,
                        kind=ItemKind.MARKETPLACE,
                        name=folder.name,
                        source=file_source(folder, CLIENT, kind=SourceKind.FOLDER),
                        scope=Scope.USER,
                    )
                )

        scan.items += self._hooks(read, third_party)
        scan.problems = read.problems
        return scan

    def _state(self, read: Reader) -> tuple[dict[str, list], dict]:
        """Installed-plugin rows by key, and the reactive-storage switches (S5). Switches kept
        in a shape Kitden does not know are a problem of the database, and read as the defaults;
        a database with no switches row is Cursor with its defaults."""
        db = cursor_state_dir(self.home) / STATE_DB
        if not is_file(db):
            return {}, {}
        query = "SELECT key, value FROM ItemTable WHERE key LIKE ? OR key = ?"
        try:
            with closing(sqlite3.connect(f"file:{db}?mode=ro", uri=True)) as con:
                rows = con.execute(query, (INSTALLED_PREFIX + "%", REACTIVE_KEY)).fetchall()
        except sqlite3.DatabaseError:
            read.problem(db, UnknownReason.UNRECOGNIZED_FORMAT)
            return {}, {}
        installed: dict[str, list] = {}
        flags: dict = {}
        for key, value in rows:
            try:
                data = json.loads(value)
            except (TypeError, ValueError):
                data = None
            if key == REACTIVE_KEY:
                flags = as_dict(data)
                known = all(isinstance(flags.get(name, True), bool) for name in SWITCHES)
                if not isinstance(data, dict) or not known:
                    read.problem(db, UnknownReason.UNRECOGNIZED_FORMAT)
            elif data is not None:
                installed[key] = data if isinstance(data, list) else []
        return installed, flags

    def _plugins(self, installed: dict[str, list]) -> list[Item]:
        """Installed plugins (spike S1).

        Cursor has no plugin on/off switch: a plugin is installed for the user or for a project,
        and installed means loaded. Each `installedIds.<team>|<workspace>` row lists the user's
        plugins (`sources: ["user"]`) and that project's own (`["project"]`). Project rows are
        updated only when Cursor opens the project, so user installs come from the
        `no-workspace` row when there is one. A multi-folder window shows the project installs
        of all its folders, so its rows only add plugins that none of its folders has already,
        and only to folders without a row of their own.
        """
        if not installed:
            return self._cached_plugins()
        places = {key: _workspaces(key) for key in installed}
        has_user_row = [None] in places.values()
        own_rows = {p[0] for p in places.values() if len(p) == 1 and p[0]}
        found: dict[tuple[str, str | None], str] = {}
        for key in sorted(installed, key=lambda k: len(places[k])):  # single folders first
            for entry in installed[key]:
                plugin_id = as_dict(entry).get("id")
                if not isinstance(plugin_id, str):
                    continue
                sources = as_dict(entry).get("sources")
                if isinstance(sources, list) and "project" in sources:
                    folders = [p for p in places[key] if p]
                    if len(folders) > 1:
                        if any((plugin_id, p) in found for p in folders):
                            continue
                        folders = [p for p in folders if p not in own_rows]
                    targets = folders
                elif places[key] == [None] or not has_user_row:
                    targets = [None]
                else:
                    continue  # an old copy of the user's installs
                for place in targets:
                    found.setdefault((plugin_id, place), key)

        names = self._plugin_names()
        db = str(cursor_state_dir(self.home) / STATE_DB)
        items = []
        for (plugin_id, place), key in found.items():
            if "@" in plugin_id:
                name = plugin_id
            else:
                name = names.get(plugin_id, f"plugin {plugin_id} (name not stored locally)")
            fresh = place is None and has_user_row
            source = Source(
                kind=SourceKind.STATE_DATABASE,
                path=db,
                owner_client=CLIENT,
                key_path=key,
                read_status=ReadStatus.UNKNOWN,
                unknown_reason=(
                    UnknownReason.NOT_DOCUMENTED if fresh else UnknownReason.MAY_BE_STALE
                ),
            )
            items.append(
                Item(
                    client=CLIENT,
                    kind=ItemKind.PLUGIN,
                    name=name,
                    source=source,
                    scope=Scope.PROJECT if place else Scope.USER,
                    project=place,
                    enabled=Enabled.ON,
                    change_hint=CURSOR_HINT,
                )
            )
        return items

    def _local_plugins(self, read: Reader) -> list[Item]:
        """Plugins in `~/.cursor/plugins/local`, named by their manifest.

        checked 2026-12-07 (docs.grok.com/build/agents-window/plugins, "Test plugins locally"):
        Cursor loads each folder there that has a `plugin.json` or `.cursor-plugin/plugin.json`,
        when local plugin imports are allowed (off by default only on Enterprise). A link loads
        only when its target is inside that folder."""
        local = self.home / ".cursor/plugins/local"
        inside = os.path.realpath(local) + os.sep
        items = []
        for folder in sorted(local.iterdir()) if is_dir(local) else []:
            manifests = [folder / "plugin.json", folder / ".cursor-plugin/plugin.json"]
            manifest = next((m for m in manifests if is_file(m)), None)
            if folder.name.startswith(".") or manifest is None:
                continue
            if folder.is_symlink() and not os.path.realpath(folder).startswith(inside):
                continue
            name = as_dict(read.json(manifest)).get("name")
            items.append(
                Item(
                    client=CLIENT,
                    kind=ItemKind.PLUGIN,
                    name=name if isinstance(name, str) and name else folder.name,
                    source=Source(kind=SourceKind.PLUGIN, path=str(folder), owner_client=CLIENT),
                    scope=Scope.USER,
                    enabled=Enabled.ON,
                    change_hint=LOCAL_HINT,
                )
            )
        return items

    def _plugin_names(self) -> dict[str, str]:
        """Plugin id -> 'name@marketplace', from Customize snapshots in workspace state (S1).

        Best effort: an unreadable snapshot only means some plugins are shown by number.
        """
        cache = self.home / ".cursor/plugins/cache"
        names: dict[str, str] = {}
        for db in sorted((cursor_state_dir(self.home) / WORKSPACE_STATE).glob("*/state.vscdb")):
            try:
                with closing(sqlite3.connect(f"file:{db}?mode=ro", uri=True)) as con:
                    query = "SELECT value FROM ItemTable WHERE key LIKE ?"
                    values = [v for (v,) in con.execute(query, (SNAPSHOT_PREFIX + "%",))]
            except sqlite3.DatabaseError:
                continue
            for value in values:
                try:
                    descriptors = as_dict(json.loads(value)).get("descriptors")
                except (TypeError, ValueError):
                    continue
                for descriptor in descriptors if isinstance(descriptors, list) else []:
                    plugin_id = as_dict(descriptor).get("pluginId")
                    path = as_dict(descriptor).get("filePath")
                    if plugin_id is None or not isinstance(path, str):
                        continue
                    try:
                        parts = Path(path).relative_to(cache).parts
                    except ValueError:
                        continue  # e.g. a Claude Code plugin that Cursor imports
                    if len(parts) >= 2:
                        names.setdefault(str(plugin_id), f"{parts[1]}@{parts[0]}")
        return names

    def _cached_plugins(self) -> list[Item]:
        """Without install records, list downloaded plugins; a download may be uninstalled."""
        cache = self.home / ".cursor/plugins/cache"
        items = []
        for marketplace in sorted(cache.iterdir()) if is_dir(cache) else []:
            for plugin in sorted(marketplace.iterdir()) if is_dir(marketplace) else []:
                if is_dir(plugin) and not plugin.name.startswith("."):
                    source = Source(
                        kind=SourceKind.PLUGIN,
                        path=str(plugin),
                        owner_client=CLIENT,
                        read_status=ReadStatus.UNKNOWN,
                        unknown_reason=UnknownReason.NOT_DOCUMENTED,
                    )
                    items.append(
                        Item(
                            client=CLIENT,
                            kind=ItemKind.PLUGIN,
                            name=f"{plugin.name}@{marketplace.name}",
                            source=source,
                            scope=Scope.USER,
                            enabled=Enabled.UNKNOWN,
                            change_hint=CURSOR_HINT,
                        )
                    )
        return items

    def plugin_folders(self) -> dict[str, Path]:
        """Plugin id -> the newest downloaded version of it in Cursor's plugin cache.

        The cache is `plugins/cache/<marketplace>/<plugin>/<version>/`, where a version is a
        commit-hash folder and a plugin may keep several (checked on a real Cursor install,
        2026-10-20). Hidden folders are skipped.
        """
        out: dict[str, Path] = {}
        for marketplace in visible_folders(self.home / ".cursor/plugins/cache"):
            for plugin in visible_folders(marketplace):
                versions = visible_folders(plugin)
                if versions:
                    newest = max(versions, key=lambda v: v.stat().st_mtime)
                    out[f"{plugin.name}@{marketplace.name}"] = newest
        return out

    def _skills(
        self, read: Reader, root: Path, scope: Scope, project_path: str | None, third_party: bool
    ) -> list[Item]:
        folders = [
            (root / ".cursor/skills", CLIENT, SourceKind.FOLDER),
            (root / ".agents/skills", "shared", SourceKind.FOLDER),
        ]
        if third_party:
            folders += [
                (root / ".claude/skills", "claude_code", SourceKind.OTHER_CLIENT_FOLDER),
                (root / ".codex/skills", "codex", SourceKind.OTHER_CLIENT_FOLDER),
            ]
        items = []
        for folder, owner, kind in folders:
            for name, real, link in _skills_in(folder, read):
                source = Source(
                    kind=kind,
                    path=str(real),
                    owner_client=owner,
                    link_path=str(link) if link else None,
                )
                items.append(
                    Item(
                        client=CLIENT,
                        kind=ItemKind.SKILL,
                        name=name,
                        source=source,
                        scope=scope,
                        project=project_path,
                        enabled=Enabled.ON,
                        skill_state=waits_to_be_asked(CLIENT, real),
                    )
                )
        return items

    def _instructions(self, workspaces: list[str]) -> list[Item]:
        """Rule files, AGENTS.md and CLAUDE.md.

        checked 2026-10-22 (cursor.com/docs/context/rules): project rules are `.mdc` files in
        `.cursor/rules`, sub-folders too; a plain `.md` file there is not a rule. Cursor reads
        AGENTS.md in the project root and in sub-folders (Kitden reads the root one).
        checked 2026-10-22 (cursor.com/help/customization/rules): `.cursorrules` in the project
        root is legacy and will be deprecated; user rule files live in `~/.cursor/rules` (the
        docs name no extension there; Kitden reads `.mdc` as in projects). User rules made in
        Customize → Rules sync with the Cursor account and are not files, so they are not read.
        checked 2026-11-25 (cursor.com/help/customization/rules, "How does CLAUDE.md work in
        Cursor?"): a CLAUDE.md in the project root is read like AGENTS.md. CLAUDE.local.md,
        `.claude/CLAUDE.md` and nested ones are not added.
        """
        items = instruction_items(
            CLIENT, expand(self.home / ".cursor/rules", "instructions", "*.mdc"), Scope.USER, CLIENT
        )
        for path in workspaces:
            root = Path(path)
            files = [
                (root / ".cursorrules", "instructions"),
                (root / "AGENTS.md", "instructions"),
                (root / "CLAUDE.md", "instructions"),
            ]
            if not is_home(root, self.home):  # the home folder's rules are the user's own
                files += expand(root / ".cursor/rules", "instructions", "*.mdc")
            items += instruction_items(CLIENT, files, Scope.PROJECT, CLIENT, project=path)
        return items

    # read 2026-12-24 from Cursor 3.32.10's own code (not run): a plugin loads in an open folder
    # from a project or local install whose `projectPath` is that folder (compared as text), when
    # the folder's `enabledPlugins` says exactly true; else from a user install, when the user
    # settings say exactly true and the folder does not say false. `.claude/settings.local.json`
    # wins over `.claude/settings.json`. An install with no `installPath` never loads.
    def _claude_plugins(self, read: Reader, workspaces: list[str]) -> list[Item]:
        """Claude Code plugins that Cursor imports (on by default): one item for a user install,
        one for each folder on disk with an install of its own, whether Cursor opened it or not,
        and one for each folder Cursor knows whose settings turn a user install off. A folder
        where the user install loads has no item of its own. Unknown: a user install when the
        user settings were not read, a folder's own install when either of its files was not.
        For a user install, a folder's unread file changes nothing: only a `false` that was read
        turns it off there."""

        def enabled(*files: Path) -> tuple[dict, bool]:
            merged: dict = {}
            for path in files:
                merged |= as_dict(as_dict(read.json(path)).get("enabledPlugins"))
            return merged, any(map(read.failed, files))

        def state(value: Any, failed: bool) -> Enabled:
            if failed:
                return Enabled.UNKNOWN
            return Enabled.ON if value is True else Enabled.OFF

        def plain(path: Any) -> str:
            return str(path).replace("\\", "/").rstrip("/")

        installed_path = self.home / ".claude/plugins/installed_plugins.json"
        installed = as_dict(as_dict(read.json(installed_path)).get("plugins"))
        user, user_failed = enabled(self.home / ".claude/settings.json")
        folders: dict[str, tuple[dict, bool]] = {}
        items = []
        for plugin_id, records in installed.items():
            records = [as_dict(r) for r in (records if isinstance(records, list) else [])]
            records = [r for r in records if r.get("installPath")]
            found: list[tuple[str | None, Enabled]] = []
            user_state = Enabled.OFF
            if any(r.get("scope") == "user" for r in records):
                user_state = state(user.get(plugin_id), user_failed)
                found.append((None, user_state))
            own = {
                plain(r["projectPath"])
                for r in records
                if r.get("scope") in OWN_INSTALLS
                and isinstance(r.get("projectPath"), str)
                and is_dir(Path(r["projectPath"]))
            }
            for path in [*workspaces, *sorted(own - {plain(w) for w in workspaces})]:
                if path not in folders:
                    place = Path(path) / ".claude"
                    folders[path] = enabled(place / "settings.json", place / "settings.local.json")
                values, failed = folders[path]
                value, here = values.get(plugin_id), plain(path) in own
                if here and (value is True or failed):
                    found.append((path, state(value, failed)))
                elif here if user_state is Enabled.OFF else value is False:
                    found.append((path, Enabled.OFF))
            items += [
                Item(
                    client=CLIENT,
                    kind=ItemKind.PLUGIN,
                    name=plugin_id,
                    source=file_source(
                        installed_path,
                        "claude_code",
                        # The folder tells apart the items of one id.
                        f"{plugin_id}.{path}" if path else plugin_id,
                        kind=SourceKind.OTHER_CLIENT_FOLDER,
                    ),
                    scope=Scope.PROJECT if path else Scope.USER,
                    project=path,
                    enabled=enabled_there,
                    change_hint=IMPORT_HINT,
                )
                for path, enabled_there in found
            ]
        return items

    def _hooks(self, read: Reader, third_party: bool) -> list[Item]:
        items = []
        hooks_path = self.home / ".cursor/hooks.json"
        for event in as_dict(as_dict(read.json(hooks_path)).get("hooks")):
            items.append(
                Item(
                    client=CLIENT,
                    kind=ItemKind.HOOK,
                    name=event,
                    source=file_source(hooks_path, CLIENT, f"hooks.{event}"),
                    scope=Scope.USER,
                )
            )
        if third_party:
            claude_path = self.home / ".claude/settings.json"
            items += hook_items(
                CLIENT,
                as_dict(read.json(claude_path)),
                claude_path,
                Scope.USER,
                owner="claude_code",
                kind=SourceKind.OTHER_CLIENT_FOLDER,
            )
        return items
