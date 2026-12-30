"""The interface every client adapter implements, plus small shared reading helpers."""

import json
import os
import re
import stat
import tomllib
from abc import ABC, abstractmethod
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from kitden.clients import version_cache
from kitden.clients.entries import app_of, entry_key, entry_refusal, setup_key
from kitden.clients.versions import is_supported
from kitden.local_gateway.settings import as_dict
from kitden.model import (
    CLIENTS,
    COPY_FOLDER,
    REMOVE_FOLDER,
    Client,
    ClientStatus,
    Enabled,
    FileEdit,
    FolderCopy,
    FolderRemoval,
    Item,
    ItemKind,
    Project,
    ReadStatus,
    Scope,
    Source,
    SourceKind,
    Step,
    UnknownReason,
)
from kitden.redact import redact

# MCP entry fields shown on the page (after redaction). Everything else stays hidden.
_SUMMARY_FIELDS = ("type", "transport", "command", "args", "url")
MAX_FILE = 5_000_000  # bytes; a settings file is far smaller
# In a Codex skill's `agents/openai.yaml`, under `policy`.
ONLY_ASKED = re.compile(r"^[ \t]+allow_implicit_invocation[ \t]*:[ \t]*false\b", re.M | re.I)


@dataclass
class Scan:
    """Everything one adapter read in one pass. Reading never writes (FR-007)."""

    items: list[Item] = field(default_factory=list)
    projects: list[Project] = field(default_factory=list)
    problems: list[Source] = field(default_factory=list)
    # Codex: the SKILL.md paths (real paths) and skill names that a `[[skills.config]]` entry
    # names, in any config.toml read, whatever the entry sets (library_map `_plain`).
    skill_rules: set[str] = field(default_factory=set)


class Reader:
    """Reads files and records why a file could not be read, instead of failing."""

    def __init__(self, owner: str) -> None:
        self.owner = owner
        self.problems: list[Source] = []

    def problem(self, path: Path, reason: UnknownReason) -> None:
        """Note a place that could not be read, once: a place read twice in one scan (the
        home folder as a project) is one problem."""
        if any(p.path == str(path) and p.unknown_reason is reason for p in self.problems):
            return
        self.problems.append(
            Source(
                kind=SourceKind.FILE,
                path=str(path),
                owner_client=self.owner,
                read_status=ReadStatus.UNKNOWN,
                unknown_reason=reason,
            )
        )

    def _read(self, path: Path, parse: Callable[[str], Any]) -> Any:
        """The parsed file, or None. Only a regular file up to MAX_FILE bytes is read, so a
        FIFO or /dev/zero named like a settings file cannot stop the scan; a file that is not
        UTF-8, does not parse or nests too deep is a problem of its own, never of the client."""
        try:
            found = path.stat()
            if stat.S_ISDIR(found.st_mode):
                raise IsADirectoryError(path)
            if not stat.S_ISREG(found.st_mode) or found.st_size > MAX_FILE:
                raise ValueError("not a settings file")
            with path.open(encoding="utf-8") as file:
                text = file.read(MAX_FILE + 1)
            if len(text) > MAX_FILE:
                raise ValueError("too big")
            return parse(text)
        except FileNotFoundError:
            return None
        except (PermissionError, IsADirectoryError):
            self.problem(path, UnknownReason.NO_ACCESS)
        except (OSError, ValueError, RecursionError):  # JSON, TOML and UTF-8 errors are ValueErrors
            self.problem(path, UnknownReason.PARSE_ERROR)
        return None

    def json(self, path: Path) -> Any:
        return self._read(path, json.loads)

    def toml(self, path: Path) -> Any:
        return self._read(path, tomllib.loads)

    def failed(self, path: Path) -> bool:
        return any(p.path == str(path) for p in self.problems)


def file_source(
    path: Path, owner: str, key_path: str | None = None, kind: SourceKind = SourceKind.FILE
) -> Source:
    return Source(kind=kind, path=str(path), owner_client=owner, key_path=key_path)


def skill_name(skill_md: Path, read: Reader | None = None) -> str:
    """The `name:` from SKILL.md front matter, or the folder name. A SKILL.md that cannot be
    read is a problem of `read`: its skill may have another name."""
    try:
        text = skill_md.read_text(errors="replace")
    except OSError as error:
        unread(read, skill_md, error)
        return skill_md.parent.name
    name = name_in_text(text)
    return skill_md.parent.name if name is None else name


def name_in_text(text: str) -> str | None:
    """The `name:` that `skill_name` reads from SKILL.md's text, or None."""
    head = text.split("---", 2)
    if len(head) == 3 and (m := re.search(r"^name:\s*(.+?)\s*$", head[1], re.M)):
        return m.group(1).strip("'\"")
    return None


def unread(read: Reader | None, path: Path, error: OSError) -> None:
    """Note in `read` a place where a skill may sit that could not be read."""
    if read is not None:
        denied = isinstance(error, PermissionError)
        read.problem(path, UnknownReason.NO_ACCESS if denied else UnknownReason.NOT_READ_IN_FULL)


def listed(folder: Path, read: Reader | None = None) -> list[Path]:
    """The entries of a skills folder, sorted; none when it is missing or not a folder. One
    that cannot be listed is a problem of `read`."""
    try:
        return sorted(folder.iterdir())
    except (FileNotFoundError, NotADirectoryError):
        return []
    except OSError as error:
        unread(read, folder, error)
        return []


def is_file(path: Path) -> bool:
    """`path` is a file Kitden can reach. Python 3.13 raises for one inside a closed folder,
    where 3.14 answers no."""
    try:
        return path.is_file()
    except OSError:
        return False


def is_dir(path: Path) -> bool:
    """`path` is a folder Kitden can reach: see `is_file`."""
    try:
        return path.is_dir()
    except OSError:
        return False


def exists(path: Path) -> bool:
    """`path` is there and Kitden can reach it: see `is_file`."""
    try:
        return path.exists()
    except OSError:
        return False


def holds_skill(entry: Path, read: Reader | None = None) -> bool:
    """`entry` is a folder, or a link to one, with a SKILL.md file in it. A folder that cannot
    be opened is a problem of `read`."""
    try:
        found = (entry / "SKILL.md").stat()
    except (FileNotFoundError, NotADirectoryError):
        return False
    except OSError as error:
        unread(read, entry, error)
        return False
    return stat.S_ISREG(found.st_mode)


def skills_in(folder: Path, read: Reader | None = None) -> list[tuple[str, Path, Path | None]]:
    """(name, real SKILL.md path, link path if the skill folder or its SKILL.md is a symlink).
    A place a skill may sit that cannot be read is a problem of `read`; a folder with no
    SKILL.md and a hidden folder are not."""
    found = []
    for entry in listed(folder, read):
        if entry.name.startswith(".") or not holds_skill(entry, read):
            continue
        skill_md = entry / "SKILL.md"
        link = entry if entry.is_symlink() or skill_md.is_symlink() else None
        found.append((skill_name(skill_md, read), Path(os.path.realpath(skill_md)), link))
    return found


def waits_to_be_asked(client: str, skill_md: Path) -> str | None:
    """ "only-asked" when Claude Code or Cursor reads `disable-model-invocation: true` in SKILL.md,
    or Codex reads `allow_implicit_invocation: false` in `agents/openai.yaml` beside it."""
    from kitden.views.skills import front_matter  # views.skills imports this module

    # checked 2026-11-25 (learn.chatgpt.com/docs/build-skills: `allow_implicit_invocation`; that
    # the skill is then not on the list: codex-rs/ext/skills/src/provider/host.rs)
    if client == "codex":
        try:
            text = (skill_md.parent / "agents/openai.yaml").read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return None
        return "only-asked" if ONLY_ASKED.search(text) else None
    # checked 2026-11-06 (code.claude.com/docs/en/skills: "Description not in context, full skill
    # loads when invoked")
    # checked 2026-11-09 (cursor.com/docs/context/skills: "only included when explicitly invoked
    # via /skill-name")
    if client not in ("claude_code", "cursor"):
        return None
    asked = front_matter(skill_md).get("disable-model-invocation", "")
    return "only-asked" if asked.lower() == "true" else None


def skill_items(
    client: str,
    folder: Path,
    scope: Scope,
    owner: str,
    kind: SourceKind = SourceKind.FOLDER,
    project: str | None = None,
    enabled: Enabled = Enabled.ON,
    find: Callable[[Path, Reader | None], list[tuple[str, Path, Path | None]]] = skills_in,
    read: Reader | None = None,
) -> list[Item]:
    """One skill item for each skill that `find` sees in the folder. What it could not read
    is a problem of `read`."""
    items = []
    for name, real, link in find(folder, read):
        source = Source(
            kind=kind, path=str(real), owner_client=owner, link_path=str(link) if link else None
        )
        items.append(
            Item(
                client=client,
                kind=ItemKind.SKILL,
                name=name,
                source=source,
                scope=scope,
                project=project,
                enabled=enabled,
                skill_state=waits_to_be_asked(client, real),
            )
        )
    return items


def expand(folder: Path, category: str, glob: str = "*.md") -> list[tuple[Path, str, str]]:
    """(path, category, name) for each file matching `glob` in `folder` and its sub-folders.

    The name is the path inside `folder` without the extension, sub-folders joined by ":"
    (`frontend/component.md` -> `frontend:component`). Hidden files and folders are skipped.
    Symlinked sub-folders are not followed, so a link loop cannot hang the scan.
    """
    if not is_dir(folder):
        return []
    found = []
    for path in sorted(folder.rglob(glob)):
        parts = path.relative_to(folder).with_suffix("").parts
        if is_file(path) and not any(p.startswith(".") for p in parts):
            found.append((path, category, ":".join(parts)))
    return found


def is_home(folder: Path, home: Path) -> bool:
    """True when a project folder is the home folder. Project readers then skip the files that
    are already read for the user (for example `~/.claude/CLAUDE.md`)."""
    return os.path.realpath(folder) == os.path.realpath(home)


def instruction_items(
    client: str,
    files: Sequence[tuple[Path, str] | tuple[Path, str, str]],
    scope: Scope,
    owner: str,
    project: str | None = None,
) -> list[Item]:
    """One item for each file that exists. A file is (path, category) or, from `expand`,
    (path, category, name); without a name the item is named by the file name."""
    items = []
    for path, category, *name in files:
        if not is_file(path):
            continue
        items.append(
            Item(
                client=client,
                kind=ItemKind.INSTRUCTIONS,
                name=name[0] if name else path.name,
                source=file_source(path, owner),
                scope=scope,
                project=project,
                summary=(("category", category),),
            )
        )
    return items


def mcp_item(
    client: str,
    name: str,
    entry: Any,
    source: Source,
    scope: Scope,
    project: str | None = None,
    enabled: Enabled = Enabled.ON,
) -> Item:
    """An MCP server item whose summary is already redacted (FR-006), why the Kitden gateway
    could not run it, as far as the entry itself says, the Mac app it runs from, and the key a
    move compares it by."""
    entry = entry if isinstance(entry, dict) else {}
    redacted, secret = redact(entry)
    summary = tuple(
        (key, json.dumps(redacted[key]) if not isinstance(redacted[key], str) else redacted[key])
        for key in _SUMMARY_FIELDS
        if key in redacted
    )
    return Item(
        client=client,
        kind=ItemKind.MCP_SERVER,
        name=name,
        source=source,
        scope=scope,
        project=project,
        enabled=enabled,
        secret_present=secret,
        summary=summary,
        stays_direct=entry_refusal(name, entry),
        app=app_of(entry),
        entry_key=entry_key(entry),
        setup_key=setup_key(entry),
    )


def mcp_items(
    client: str,
    entries: Any,
    path: Path,
    scope: Scope,
    project: str | None = None,
    enabled: Enabled = Enabled.ON,
    table: str = "mcpServers",
    kind: SourceKind = SourceKind.FILE,
) -> list[Item]:
    """One MCP server item for each entry of a file's server table, named `table` in the key
    each item keeps."""
    return [
        mcp_item(
            client,
            name,
            entry,
            file_source(path, client, f"{table}.{name}", kind=kind),
            scope,
            project=project,
            enabled=enabled,
        )
        for name, entry in as_dict(entries).items()
    ]


# checked 2026-11-25 (code.claude.com/docs/en/hooks, "Hook handler fields"): a handler with `if`
# runs only on these events; on any other event it never runs.
IF_EVENTS = (
    "PreToolUse",
    "PostToolUse",
    "PostToolUseFailure",
    "PermissionRequest",
    "PermissionDenied",
    "PreSkillShellCommand",
)


def dead_hook(event: str, group: Any) -> bool:
    """A Claude Code matcher group that never runs: it has handlers, every one has `if`, and the
    event is not one where `if` works."""
    handlers = as_dict(group).get("hooks")
    if event in IF_EVENTS or not isinstance(handlers, list) or not handlers:
        return False
    return all(isinstance(h, dict) and "if" in h for h in handlers)


def hook_items(
    client: str,
    settings: dict,
    path: Path,
    scope: Scope,
    owner: str | None = None,
    kind: SourceKind = SourceKind.FILE,
    project: str | None = None,
    claude_rules: bool = False,
) -> list[Item]:
    """One hook item for each matcher of each event in a Claude Code settings file. `owner` is
    the client whose file it is, when that is not `client`. With `claude_rules` a matcher whose
    groups all never run (`dead_hook`) is off; Cursor, which reads these files too, keeps its own
    rules."""
    items = []
    for event, groups in as_dict(settings.get("hooks")).items():
        groups = groups if isinstance(groups, list) else []
        # Groups of one matcher share an id, so they share a state: one that runs is enough.
        runs = [
            as_dict(g).get("matcher") or "*"
            for g in groups
            if not (claude_rules and dead_hook(event, g))
        ]
        for group in groups:
            matcher = as_dict(group).get("matcher") or "*"
            items.append(
                Item(
                    client=client,
                    kind=ItemKind.HOOK,
                    name=f"{event}: {matcher}",
                    source=file_source(path, owner or client, f"hooks.{event}", kind=kind),
                    scope=scope,
                    project=project,
                    enabled=Enabled.ON if matcher in runs else Enabled.OFF,
                )
            )
    return items


def visible_folders(parent: Path) -> list[Path]:
    """The folders in `parent` that are not hidden, sorted; none when it is missing."""
    found = parent.iterdir() if is_dir(parent) else []
    return sorted(p for p in found if is_dir(p) and not p.name.startswith("."))


def _stat(path: Path) -> os.stat_result | None:
    """None for a path that is not there; any other trouble is raised."""
    try:
        return path.stat()
    except (FileNotFoundError, NotADirectoryError):
        return None


def same_place(one: str | Path, other: str | Path) -> bool:
    """Both lead to one folder or file, also when spelled in another case. For two that are not
    there yet, their parents are compared. A place Kitden cannot look at counts as the same."""
    a, b = Path(os.path.realpath(one)), Path(os.path.realpath(other))
    try:
        while a != b:
            here, there = _stat(a), _stat(b)
            if here and there:
                return os.path.samestat(here, there)
            if here or there or a.name != b.name:
                return False
            a, b = a.parent, b.parent
    except OSError:
        pass
    return True


def need_folder(project: str | None) -> None:
    """Refuse a change in a project whose folder is missing."""
    if not Path(str(project)).is_dir():
        raise ValueError(f"the project folder {project} is missing")


def file_step(
    client: str,
    path: Any,
    fmt: str,
    key: tuple[str, ...],
    after: Any,
    scope: Scope,
    restart_note: str,
) -> Step:
    """One plain edit of the entry at `key` in a client file, named by the key's last part. A
    project's own file is shared."""
    return Step(
        client=client,
        scope=scope,
        name=key[-1],
        edit=FileEdit(path=str(path), fmt=fmt, key=key, after=after),
        restart_note=restart_note,
        shared_file=scope is Scope.PROJECT,
    )


# A git address written as `git@github.com:owner/repo.git`.
_SCP = re.compile(r"[\w.-]+@([\w.-]+):(.+)")


def marketplace_source(entry: Any) -> str | None:
    """Where a marketplace comes from, spelled one way so two clients' entries compare: a git
    address or GitHub repo as host/path ("github.com/owner/repo"), a folder as its real path.
    None when the entry names no source.

    Claude Code keeps {"source": "github", "repo": ...}, {"source": "git", "url": ...} or
    {"source": "directory", "path": ...} in known_marketplaces.json (2.1.283 fixture); Codex
    keeps `source_type` "git" or "local" and `source` in config.toml (seen with 0.163.0,
    2026-10-20). An `owner/repo` source is a GitHub repo, as Kitden passes Claude Code's repo to
    `codex plugin marketplace add`."""
    if not isinstance(entry, dict):
        return None
    if "source_type" in entry:
        kind, value = entry.get("source_type"), entry.get("source")
    else:
        kind = entry.get("source")
        value = entry.get("repo") or entry.get("url") or entry.get("path")
    if not isinstance(value, str) or not value.strip():
        return None
    value = value.strip()
    if kind in ("local", "directory") or value.startswith(("/", "~", ".")):
        return os.path.realpath(os.path.expanduser(value))
    if "://" in value:
        parts = urlsplit(value)
        host, path = parts.hostname or "", parts.path
    elif found := _SCP.fullmatch(value):
        host, path = found.groups()
    else:
        host, path = "github.com", value
    return f"{host.lower()}/{path.strip('/').removesuffix('.git')}"


def project(path: str, known_by: str) -> Project:
    return Project(path=path, exists=Path(path).is_dir(), known_by=(known_by,))


class ClientAdapter(ABC):
    """Reads one client's setup from files under `home`.

    `home` is the user's home folder in real use and a sandbox folder in tests.
    `read_version` returns the installed version, or None when it is not known yet. By default
    it reads the disk cache (version_cache), so a scan never runs a client command.
    """

    id: str
    display_name: str
    config_root: str
    skills_folder: str = ""  # where the client reads the user's own skills, under home
    skill_note: str = ""  # what to do after a skill is added
    skipped: bool = False  # a quick scan left out an answer that is still on its way

    def __init__(self, home: Path, read_version: Callable[[], str | None] | None = None) -> None:
        self.home = home
        self._read_version = read_version or (lambda: version_cache.cached_version(home, self.id))

    def detect(self) -> Client:
        version = self._read_version()
        root = self.user_root()
        found = version is not None or exists(root)
        return Client(
            id=self.id,
            display_name=self.display_name,
            status=ClientStatus.FOUND if found else ClientStatus.NOT_FOUND,
            version=version,
            version_supported=is_supported(self.id, version),
            config_roots=(str(root),),
        )

    def user_root(self) -> Path:
        """The client's own settings folder."""
        return self.home / self.config_root

    def user_skills(self) -> Path:
        """Where the client reads the user's own skills."""
        return self.home / self.skills_folder

    def extra_clients(self) -> list[Client]:
        """Other client surfaces this adapter also reads (for example the Desktop Code tab)."""
        return []

    @abstractmethod
    def scan(self) -> Scan:
        """Read MCP servers, skills, plugins, hooks, marketplaces and known projects."""

    # Changes (write-matrix.md). Clients without writes keep these defaults.

    def item_actions(self, item: Item) -> tuple[str, ...]:
        """Actions the page may offer for this item."""
        return ()

    def remove_step(self, item: Item) -> Step:
        """The edit that removes one direct MCP entry."""
        raise ValueError(f"{item.name} cannot be removed here")

    # Switches only some clients have. The others keep these defaults.

    def trusts(self, project: str) -> bool:
        """Whether the client trusts this project folder (Codex asks first)."""
        return True

    def reads_other_clients(self) -> bool:
        """Whether skills in other clients' folders reach this client too (Cursor)."""
        return False

    def reaches_cursor(self, kind: ItemKind) -> bool:
        """Whether the user's own skills or plugins of this client are where Cursor, which also
        reads other clients' folders, looks for them."""
        return True

    def imports_claude_plugins(self) -> bool:
        """Whether this client loads the plugins Claude Code has (Cursor)."""
        return False

    def plugin_rule_steps(self, plugin_id: str, project: str, off: bool) -> list[Step]:
        """The edits that turn one plugin off or on in a project."""
        raise ValueError(f"{self.id} has no plugin switch for a project")

    def skill_rule_steps(self, name: str, project: str | None, state: str) -> list[Step]:
        """The edits that turn one skill off or on, in all projects or in one."""
        raise ValueError(f"{self.id} has no skill switch of this kind")

    def skill_rule_step(self, item: Item, on: bool = False) -> Step:
        """The edit that turns one skill off or on, in all projects."""
        raise ValueError(f"{self.id} has no skill switch of this kind")

    def skill_limit_step(self, value: Any) -> Step:
        """The edit that sets the skill list's share of the window for all projects."""
        raise ValueError(f"{self.id} has no skill list limit Kitden changes")

    def add_server_step(self, name: str, entry: dict) -> Step:
        """The edit that adds one MCP entry, already in this client's format (user scope)."""
        return self._add_entry(name, entry)

    def _add_entry(self, name: str, value: dict[str, Any]) -> Step:
        """The edit that adds one user-scope MCP entry."""
        raise ValueError(f"{self.id} cannot take an MCP entry")

    def plugin_step(self, item: Item, enable: bool) -> Step:
        """The edit that turns one plugin on or off."""
        raise ValueError(f"{item.name} cannot be turned {'on' if enable else 'off'} here")

    def setup_server_step(self, command: str, args: list[str]) -> Step:
        """The edit that adds the read-only setup server (user scope, FR-032)."""
        raise ValueError(f"the setup server cannot be added to {self.id}")

    def setup_entry_step(self, key: str, value: Any) -> Step:
        """The edit that sets one key of the client's own `kitden` entry, such as a timeout or
        its switch. The step that would add the entry names its file and key; its command is
        not used."""
        place = self.setup_server_step("", [])
        assert place.edit is not None
        return Step(
            client=place.client,
            scope=Scope.USER,
            name=SETUP_NAME,
            edit=FileEdit(
                path=place.edit.path,
                fmt=place.edit.fmt,
                key=(*place.edit.key, key),
                after=value,
                check=place.edit.check,
            ),
            restart_note=place.restart_note,
        )

    def marketplace_sources(self) -> dict[str, str | None]:
        """Marketplace name -> a source other clients can add (None: built into this client)."""
        return {}

    def marketplace_roots(self) -> dict[str, Path]:
        """Marketplace name -> the folder on this computer that holds its marketplace file."""
        return {}

    def plugin_folders(self) -> dict[str, Path]:
        """Plugin id -> the folder of that installed plugin on this computer."""
        return {}

    def marketplace_add_step(self, name: str, source: str) -> Step:
        """Add a marketplace with the client's own command."""
        raise ValueError(f"{self.id} cannot add a marketplace from here")

    def plugin_install_step(self, plugin_id: str, project: str | None = None) -> Step:
        """Install a plugin with the client's own command: for the user, or into `project`."""
        raise ValueError(f"{self.id} cannot install a plugin from here")

    def plugin_remove_step(self, item: Item) -> Step:
        """Remove one installed plugin with the client's own command."""
        raise ValueError(f"{item.name} cannot be removed here")

    def skill_refusal(self, project: str | None = None) -> str | None:
        """Why this client would not take an added skill in `project`; None when it would."""
        return None

    def skills_place(self, project: str | None = None) -> Path:
        """The folder an added skill goes to: the user's own skills folder, or the same folder
        inside `project`."""
        return self.user_skills() if project is None else Path(project) / self.skills_folder

    def add_place(self, kind: ItemKind, project: str) -> Path:
        """The folder an added skill, or the file an added plugin, goes to in `project`."""
        return self.skills_place(project)

    def user_places(self, kind: ItemKind) -> list[Path]:
        """Every place where this client reads skills, or plugins, for the user."""
        return [self.user_skills()] if kind is ItemKind.SKILL else []

    def skill_copy_step(self, folder: Path, readers: list[str], project: str | None = None) -> Step:
        """Copy a skill folder into this client's skills folder, or into the same folder
        inside `project` (a file the project shares).

        `readers` are the clients that read that folder; the review names them.
        """
        if not self.skills_folder:
            raise ValueError(f"{self.id} has no skills folder")
        if project is not None:
            need_folder(project)
        target = self.skills_place(project) / folder.name
        if exists(target) or target.is_symlink():
            raise ValueError(f"{self.display_name} already has a skill named {folder.name}")
        copy = FolderCopy(
            source=str(folder), target=str(target), readers=list(readers), project=project
        )
        return Step(
            client=self.id,
            scope=Scope.PROJECT if project is not None else Scope.USER,
            name=folder.name,
            mechanism=COPY_FOLDER,
            copy=copy,
            restart_note=self.skill_note or None,
            shared_file=project is not None,
        )

    def skill_link_step(self, project: str, name: str, *, take: bool = False) -> Step | None:
        """The step that makes, or takes, the link that gives this project's skill to its
        worktrees; None when Kitden cannot do it, or there is no link to take."""
        return None

    def skill_remove_step(
        self, item: Item, readers: list[str], keeps: list[str] | None = None
    ) -> Step:
        """Remove one skill folder of this client; Undo copies it back from the backup.

        `readers` are the clients that read that folder; `keeps` those of them that load
        another copy still. The review names them.
        """
        if SKILL_REMOVE not in self.item_actions(item) or item.source.path is None:
            raise ValueError(f"{item.name} cannot be removed here")
        removal = FolderRemoval(
            path=str(Path(item.source.path).parent),
            readers=list(readers),
            keeps=list(keeps or []),
        )
        return Step(
            client=self.id,
            scope=item.scope,
            name=item.name,
            mechanism=REMOVE_FOLDER,
            removal=removal,
            restart_note=self.skill_note or None,
            shared_file=item.scope is Scope.PROJECT,
        )


REMOVE_DIRECT = "mcp.remove_direct"
PLUGIN_ENABLE = "plugin.enable"
SETUP_SERVER = "setup_server.register"
SETUP_NAME = "kitden"
PLUGIN_DISABLE = "plugin.disable"
PLUGIN_REMOVE = "plugin.remove"
SKILL_REMOVE = "skill.remove"


def is_own_skill(item: Item, client: str) -> bool:
    """A real skill folder in one of the client's own skills folders, global or a project's."""
    return (
        item.kind is ItemKind.SKILL
        and item.client == client
        and item.scope in (Scope.USER, Scope.PROJECT)
        and item.source.kind is SourceKind.FOLDER
        and item.source.owner_client == client
        and item.source.link_path is None
        and item.source.path is not None
    )


def is_built_in(item: Item) -> bool:
    """One of Codex's own skills, from `<Codex home>/skills/.system`: On/Off only, nothing else."""
    return item.kind is ItemKind.SKILL and item.source.kind is SourceKind.BUILT_IN


def bundled_off_item(item: Item) -> bool:
    """One of Codex's own skills turned off by `[skills.bundled]`: it has no switch."""
    from kitden.views.words import CODEX_BUNDLED_OFF  # as front_matter above: views after base

    return is_built_in(item) and item.change_hint == CODEX_BUNDLED_OFF


def found_clients(inventory) -> list[str]:
    """The clients found on this computer, the Desktop Code tab too, in scan order."""
    return [c.id for c in inventory.clients if c.status is ClientStatus.FOUND]


def listed_columns(inventory) -> list[str]:
    """The clients that have a column (CLIENTS) and are not off, found or not, in that order."""
    off = {c.id for c in inventory.clients if c.status is ClientStatus.OFF}
    return [c for c in CLIENTS if c not in off]


def found_columns(inventory) -> list[str]:
    """The found clients that have a column (CLIENTS), in that order."""
    found = found_clients(inventory)
    return [c for c in CLIENTS if c in found]


def from_plugin(item: Item) -> bool:
    """The item comes with a plugin, or from a plugin's folder."""
    return item.scope is Scope.PLUGIN or item.source.kind is SourceKind.PLUGIN


def toggle_action(item: Item) -> tuple[str, ...]:
    """The opposite of a plugin's known state; nothing when the state is unknown."""
    if item.enabled is Enabled.ON:
        return (PLUGIN_DISABLE,)
    if item.enabled is Enabled.OFF:
        return (PLUGIN_ENABLE,)
    return ()


def check_toggle(adapter: "ClientAdapter", item: Item, enable: bool) -> None:
    if (PLUGIN_ENABLE if enable else PLUGIN_DISABLE) not in adapter.item_actions(item):
        raise ValueError(f"{item.name} cannot be turned {'on' if enable else 'off'} here")


def is_direct_entry(item: Item, client: str, scopes: set[Scope]) -> bool:
    """An MCP server written in a client file we can read, in a scope we may edit."""
    return (
        item.kind is ItemKind.MCP_SERVER
        and item.client == client
        and item.source.kind is SourceKind.FILE
        and item.source.read_status is ReadStatus.OK
        and item.scope in scopes
        and item.source.path is not None
        and item.via_gateway is None
    )


def plain_source(source: str, client: str) -> str:
    """A marketplace source to pass as a command argument. Arguments are visible to `ps`, so a
    source that holds a password or token (a URL's user part, a token shape) is refused."""
    if redact(source)[1]:
        raise ValueError(f"Its source holds a password or token; add it in {client} by hand.")
    return source
