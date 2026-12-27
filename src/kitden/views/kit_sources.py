"""Local evidence for a Kit: which selected items may be shared as public references, and what
the chosen project and client hold for a Kit's skills. Read only: no network, no writes.

A folder's name, path, description or git remote never proves where it came from. A skill is a
public reference only when Kitden's own records prove it: a catalog result kept by discovery.py
(repo, commit, path), a still-applied install of that result into this very folder, the folder's
files unchanged since, and the downloaded copy at that commit still the same. Without that
record, the sender may pick a catalog result; its downloaded copy must have the same files.
Plugins and servers need a catalog result the sender picked, checked against the local entry.
The ids of catalog results stay here: candidates hold the selected local item's id only.
"""

import errno
import http.client
import json
import os
import stat
import zipfile
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from kitden.changes.actions import SKILL_INSTALL, folder_readers
from kitden.changes.batch import BATCH
from kitden.changes.copy_folder import FINDER_FILE, CopyRefusedError, digest
from kitden.clients.base import found_clients, is_home, is_own_skill, skill_name
from kitden.clients.codex import names_above
from kitden.clients.cursor import STATE_DB
from kitden.discovery import KIT_ID, Discovery, kit_key
from kitden.kit_files import (
    MAX_BYTES,
    MAX_FILES,
    PackageFile,
    PackageSkill,
    Row,
    clean_name,
    declared_name,
    export_package,
    identity,
    name_problem,
    package_file,
    path_ok,
    skill_problem,
    uses_outside,
)
from kitden.kit_files import MAY_HOLD_SECRET as FILES_SECRET
from kitden.kit_files import USES_OUTSIDE as FILES_OUTSIDE
from kitden.kits import (
    COMMIT,
    MAX_PATH_PARTS,
    Check,
    Kit,
    KitError,
    KitItem,
    KitPlugin,
    KitServer,
    KitSkill,
    LocalScope,
    LocalSkill,
    _name_ok,
    export_kit,
)
from kitden.marketplace_link import repo_of
from kitden.model import (
    CLIENT_WORDS,
    CLIENTS,
    Change,
    ChangeState,
    ClientStatus,
    Enabled,
    Item,
    ItemKind,
    ReadStatus,
    Scope,
)
from kitden.redact import likely_secret
from kitden.system import cursor_state_dir
from kitden.views.effective import column_of, effective_view
from kitden.views.library_map import problem_project

# Why a selected item is left out. Short, and never a name, path or address.
NO_REFERENCE = "Source unknown"
CHANGED = "Changed since it was added"
NOT_HERE = "Not in this project and client"
NOT_SHARED = "Only skills, plugins and servers can be shared"
PLUGIN_PART = "Part of a plugin. Share the plugin instead"
DIFFERENT = "Does not match this public copy"
UNCHECKED = "Its files could not be checked"
NOT_DOWNLOADED = "This public copy is not on this computer yet"
NOT_REACHED = "Could not download this public copy"
NOT_THIS = "Not this catalog result"
SEARCH_AGAIN = "Search the catalog again"
CANNOT_WRITE = "This reference cannot be shared yet"
REPEATED = "Another item here has this name"
RENAMED = "Named differently from the public copy"
SHADOWED = "Another copy with this name loads instead"
UNKNOWN_PLACE = "Choose a project Kitden knows."
# Why a skill cannot be added to the chosen place (target_problem).
TARGET_UNKNOWN = "Kitden cannot tell where this skill would go"
TARGET_UNREAD = "Part of this place could not be read"
TARGET_TAKEN = "Something with this name is already in that folder"
NAME_TAKEN = "A skill with this name is already here"
READERS_UNKNOWN = "Kitden cannot tell who else reads that folder"
# The reasons a catalog result the sender picks (again) can answer.
PICKABLE = frozenset({NO_REFERENCE, NOT_DOWNLOADED, DIFFERENT, NOT_THIS, SEARCH_AGAIN})
# The label of a skill shared by the sender's own choice of a catalog result.
MATCHES = "Matches this public copy"
REGISTRY = "Official MCP Registry"  # discovery.registry_rows' source
# Why a skill does not travel as files. Fixed words: never a path, a file name or an error.
FILES_NOT_OWN = "Only your own skills travel as files"
FILES_LINKED = "Linked skills do not travel yet"
FILES_KIND = "Has a file that cannot travel"
FILES_LINK = "Has a link or a special file"
FILES_MORE = "Holds more than one skill or a plugin"
FILES_NAME = "Its SKILL.md name is unclear"
FILES_TOO_MANY = "Too many files for one Kit"
FILES_TOO_LARGE = "Too large for one Kit"
FILES_UNREAD = "Its files could not be read"
FILES_MOVED = "Changed since the last scan"
# The reasons after which a selected skill may still travel as files.
FILE_READY = frozenset(
    {
        NO_REFERENCE,
        CHANGED,
        DIFFERENT,
        RENAMED,
        UNCHECKED,
        NOT_DOWNLOADED,
        NOT_REACHED,
        NOT_THIS,
        SEARCH_AGAIN,
        CANNOT_WRITE,
    }
)


@dataclass(frozen=True)
class Candidate:
    """A selected local item (`item`: its inventory id) and the public reference it may share."""

    item: str
    ref: KitItem
    label: str | None = None


@dataclass(frozen=True)
class Exclusion:
    item: str
    reason: str


@dataclass(frozen=True)
class Packed:
    """A selected own skill (`item`: its inventory id) and the files it travels with."""

    item: str
    skill: PackageSkill


@dataclass(frozen=True)
class Shareable:
    candidates: tuple[Candidate, ...]
    excluded: tuple[Exclusion, ...]
    packed: tuple[Packed, ...] = ()
    text: str | None = None  # the file these make; None when there is none


# The Kit compared, for an add made from it (Discovery.kit_record): its skill rows, the client
# and the project, which with the copy's files give the record's id.
KitPlace = tuple[Sequence[KitSkill], str, str]


@dataclass(frozen=True)
class _Origin:
    """A skill folder's proven public source, and its files' hash when it was copied. `name`
    is the catalog result's name."""

    repo: str
    commit: str
    path: str
    content_hash: str
    name: object = None


def place_problem(inventory, project: str, client: str) -> str | None:
    """Why this project and client cannot be used; None when they can. A project must be one
    Kitden knows and that exists; a client must be found and not turned off."""
    if client not in CLIENTS:
        return "Choose Claude Code, Codex or Cursor."
    status = next((c.status for c in inventory.clients if c.id == client), None)
    words = CLIENT_WORDS[client]
    if status is ClientStatus.OFF:
        return f"{words} is turned off in Kitden."
    if status is ClientStatus.UNREADABLE:
        return f"{words}'s files could not be read."
    if status is not ClientStatus.FOUND:
        return f"{words} is not on this computer."
    known = next((p for p in inventory.projects if p.path == project), None)
    if known is None:
        return UNKNOWN_PLACE
    if not known.exists:
        return "This project is no longer on this computer."
    return None


def _place_items(inventory, project: str, client: str) -> tuple[list[Item], list[Item]]:
    """What the client loads in this project, turned off or not: its own entries and the ones
    it takes from outside any project. Second, the copies another copy with the same name hides
    (effective.py ranks them: in Claude Code a user skill wins over a project one)."""
    view = effective_view(inventory, client, project)
    return view.items + view.off, [loser for _, loser, _ in view.shadowed]


def _folder(item: Item) -> Path | None:
    return Path(item.source.path).parent if item.source.path else None


def _real(path: Path | str) -> str:
    return os.path.realpath(path)


def _hash(folder: Path) -> str | None:
    try:
        return digest(folder)
    except (CopyRefusedError, OSError):
        return None


def _shareable(ref: KitItem) -> bool:
    """The reference passes the Kit file's own rules."""
    try:
        export_kit([ref])
    except KitError:
        return False
    return True


def _pinned(row: dict) -> tuple[str, str, str] | None:
    """A catalog skill result's repo, commit and folder, when it names all three."""
    repo, commit, path = row.get("repo"), row.get("commit"), row.get("path")
    if row.get("kind") != "skill" or not isinstance(path, str):
        return None
    if not isinstance(repo, str) or repo_of(repo) != repo:
        return None
    if not isinstance(commit, str) or not COMMIT.fullmatch(commit):
        return None
    return repo, commit, path


def _row(discovery: Discovery, key: object) -> dict | None:
    """A kept catalog result, or None. A damaged result file counts as none."""
    if not isinstance(key, str):
        return None
    try:
        row = discovery.get(key)
    except (ValueError, TypeError, AttributeError, KeyError):
        return None
    return row if isinstance(row, dict) else None


def _cached(discovery: Discovery, repo: str, commit: str, path: str) -> Path | None:
    """The downloaded copy at this commit, only when it really sits inside Kitden's cache
    folder: a link that leads elsewhere counts as not downloaded."""
    folder = discovery.cached(repo, commit, path)
    if folder is None:
        return None
    cache = Path(_real(discovery.root / "cache"))
    return folder if Path(_real(folder)).is_relative_to(cache) else None


def _asked(change: Change, index: int) -> object:
    """The catalog result id the request behind step `index` named, or None when the record
    cannot tie the step to one `skill.install` request for certain.

    One add keeps one request. Apply all (changes/batch.py) keeps one request per tray row and
    the rows in the same order, each row with the indices of its steps (web/app.py
    batch_preview): the step must belong to exactly one row, and that row's request must be a
    skill add."""
    request = change.request if isinstance(change.request, list) else []
    if change.action == SKILL_INSTALL and change.rows is None and len(request) == 1:
        body = request[0]
    elif change.action in (SKILL_INSTALL, BATCH) and isinstance(change.rows, list):
        rows = change.rows
        if len(rows) != len(request) or not all(isinstance(r, dict) for r in rows):
            return None
        owners = [n for n, row in enumerate(rows) if index in _steps(row)]
        if len(owners) != 1:
            return None
        body = request[owners[0]]
        if not isinstance(body, dict) or rows[owners[0]].get("kind") != body.get("action"):
            return None
    else:
        return None
    params = body.get("params") if isinstance(body, dict) else None
    if body.get("action") != SKILL_INSTALL or not isinstance(params, dict):
        return None
    return params.get("discovery")


def _steps(row: dict) -> list:
    """The step indices a stored tray row lists; none when they are not a list."""
    steps = row.get("steps")
    return steps if isinstance(steps, list) else []


def _kit_origin(change: Change, index: int, kit: KitPlace | None) -> _Origin | None:
    """The public source of a recorded copy added from a Kit record, which is kept in memory
    only: the copy's folder and its request name the record's id, and only one of the compared
    Kit's skill rows, with the copied files, this client and this project, gives that id."""
    copy = change.steps[index].copy
    key = Path(copy.source).parent.name if copy else None
    if kit is None or copy is None or not isinstance(copy.content_hash, str):
        return None
    if _asked(change, index) != key:
        return None
    rows, client, project = kit
    for row in rows:
        if kit_key(row, copy.content_hash, client, project) == key:
            return _Origin(row.repo, row.commit, row.path, copy.content_hash, row.name)
    return None


def _catalog_origin(
    discovery: Discovery, change: Change, index: int, kit: KitPlace | None = None
) -> _Origin | None:
    """The public source of one recorded skill copy (step `index`): the catalog result it was
    prepared from (discovery.skill keeps it in <discovery>/skills/<result id>/<name>), and the
    result its request named, which is that one or the skills.sh result it was picked from.
    Or the Kit row it was added from (`kit`: the Kit being compared, _kit_origin)."""
    copy = change.steps[index].copy
    if copy is None:
        return None
    source = Path(copy.source)
    if _real(source.parent.parent) != _real(discovery.root / "skills"):
        return None
    if KIT_ID.fullmatch(source.parent.name):
        return _kit_origin(change, index, kit)
    row = _row(discovery, source.parent.name)
    pinned = _pinned(row) if row else None
    if row is None or pinned is None or not isinstance(copy.content_hash, str):
        return None
    asked = _asked(change, index)
    if not isinstance(asked, str):
        return None
    if asked != source.parent.name:
        picked = _row(discovery, asked)
        if not picked or picked.get("kind") != "skill" or picked.get("path") is not None:
            return None
        if picked.get("repo") != pinned[0]:
            return None
    return _Origin(*pinned, copy.content_hash, row.get("name"))


def recorded_origins(
    discovery: Discovery, changes: Iterable[Change], folders: set[str], kit: KitPlace | None = None
) -> dict[str, _Origin | None]:
    """Real folder path -> its proven public source, for the given real folder paths only.

    Only applied changes count; an undone one put the folder back. The last applied change at
    a folder must be a catalog skill install; a removal after it, an Undo that was blocked, or
    two changes applied as one leave the folder with no source (None). The caller still checks
    the folder's files against the recorded hash: a hand edit or copy is not in the history."""
    events: dict[str, list[tuple[tuple, Change, int]]] = {}
    unsure: set[str] = set()
    for change in changes:
        if change.state not in (ChangeState.VERIFIED, ChangeState.UNDO_BLOCKED):
            continue
        for index, step in enumerate(change.steps):
            place = step.copy.target if step.copy else step.removal.path if step.removal else None
            if place is None or _real(place) not in folders:
                continue
            if change.state is ChangeState.UNDO_BLOCKED:
                unsure.add(_real(place))
            order = (change.applied_order, change.id)
            events.setdefault(_real(place), []).append((order, change, index))
    out: dict[str, _Origin | None] = {}
    for place, found in events.items():
        found.sort(key=lambda e: e[0])
        order, change, index = found[-1]
        tied = len(found) > 1 and found[-2][0][0] == order[0]
        if place in unsure or tied:
            out[place] = None
        else:
            out[place] = _catalog_origin(discovery, change, index, kit)
    return out


def _public_name(cached: Path, fallback: object) -> str | None:
    """The name a client gives the public copy: its SKILL.md `name:`, read as the scan reads it
    (clients/base.py skill_name), or with none the catalog result's name, which is the public
    folder's (the downloaded folder's own name is not)."""
    skill_md = cached / "SKILL.md"
    name = skill_name(skill_md)
    if name == skill_md.parent.name:
        name = fallback
    return name if isinstance(name, str) else None


def _named(
    item: Item,
    cached: Path,
    fallback: object,
    pinned: tuple[str, str, str],
    label: str | None = None,
) -> Candidate | Exclusion:
    """A candidate under the public name; a local copy under another name is left out, so a
    local folder name is never shared."""
    name = _public_name(cached, fallback)
    if name is None or name != item.name:
        return Exclusion(item.id, RENAMED)
    ref = KitSkill(name, *pinned)
    return Candidate(item.id, ref, label) if _shareable(ref) else Exclusion(item.id, CANNOT_WRITE)


def _intact(discovery: Discovery, origin: _Origin) -> bool:
    """The downloaded copy at the recorded commit still has the files that were copied."""
    cached = _cached(discovery, origin.repo, origin.commit, origin.path)
    return cached is not None and _hash(cached) == origin.content_hash


# Downloads one public skill folder at a commit into Kitden's cache: Discovery.checkout.
Fetch = Callable[[str, str, str], object]


def match_public_copy(
    discovery: Discovery, item: Item, catalog_id: str, fetch: Fetch | None = None
) -> Candidate | Exclusion:
    """The sender's own choice of a catalog skill result for a local skill. Its copy at the
    result's commit must be on this computer (a preview downloads it); the files must be the
    same as the local folder's. Only with `fetch`, which the sender agreed to, is a missing copy
    downloaded first."""
    row = _row(discovery, catalog_id)
    if row is None:
        return Exclusion(item.id, SEARCH_AGAIN)
    pinned = _pinned(row)
    if pinned is None:
        return Exclusion(item.id, NOT_THIS)
    cached = _cached(discovery, *pinned)
    if cached is None and fetch is not None:
        try:
            fetch(*pinned)
        # A broken answer (IncompleteRead, BadStatusLine) is an HTTPException, not an OSError.
        except (
            ValueError,
            OSError,
            KeyError,
            TypeError,
            zipfile.BadZipFile,
            http.client.HTTPException,
        ):
            return Exclusion(item.id, NOT_REACHED)
        cached = _cached(discovery, *pinned)
    if cached is None:
        return Exclusion(item.id, NOT_DOWNLOADED)
    folder = _folder(item)
    local = _hash(folder) if folder else None
    public = _hash(cached)
    if local is None or public is None:
        return Exclusion(item.id, UNCHECKED)
    if local != public:
        return Exclusion(item.id, DIFFERENT)
    return _named(item, cached, row.get("name"), pinned, MATCHES)


def _skill(
    discovery, origins, item: Item, chosen: str | None, fetch: Fetch | None
) -> Candidate | Exclusion:
    if item.scope is Scope.PLUGIN:
        return Exclusion(item.id, PLUGIN_PART)
    folder = _folder(item)
    origin = origins.get(_real(folder)) if folder else None
    if folder is not None and origin is not None:
        if _hash(folder) != origin.content_hash:
            return Exclusion(item.id, CHANGED)
        cached = _cached(discovery, origin.repo, origin.commit, origin.path)
        if cached is None or not _intact(discovery, origin):
            return Exclusion(item.id, UNCHECKED)
        return _named(item, cached, origin.name, (origin.repo, origin.commit, origin.path))
    if chosen is not None:
        return match_public_copy(discovery, item, chosen, fetch)
    return Exclusion(item.id, NO_REFERENCE)


def _plugin(adapters, discovery: Discovery, item: Item, chosen: str) -> Candidate | Exclusion:
    """A plugin from a GitHub catalog result: installed under the marketplace name and source
    Kitden's own plugin install gives it (web/app.py, discovery.plugin)."""
    row = _row(discovery, chosen)
    if row is None:
        return Exclusion(item.id, SEARCH_AGAIN)
    name, repo = row.get("name"), row.get("repo")
    if row.get("kind") != "plugin" or not isinstance(name, str) or not isinstance(repo, str):
        return Exclusion(item.id, NOT_THIS)
    if row.get("standalone"):
        market = f"kitden-{row.get('id')}"
        source = str(discovery.root / "cache" / market)
    else:
        market, source = row.get("marketplace"), repo
    adapter = adapters.get(item.client)
    known = adapter.marketplace_sources() if adapter is not None else {}
    if item.name != f"{name}@{market}" or known.get(market) != source or repo_of(repo) != repo:
        return Exclusion(item.id, NOT_THIS)
    ref = KitPlugin(name, repo)
    return Candidate(item.id, ref) if _shareable(ref) else Exclusion(item.id, CANNOT_WRITE)


def _entry(item: Item) -> dict:
    """The command, arguments and address of an MCP item, as its scan shows them."""
    fields = dict(item.summary)
    out: dict = {k: fields[k] for k in ("command", "url") if fields.get(k)}
    try:
        args = json.loads(fields["args"]) if "args" in fields else []
    except ValueError:
        args = None
    if args:
        out["args"] = args
    return out


def _server(discovery: Discovery, item: Item, chosen: str) -> Candidate | Exclusion:
    """A server from the Official MCP Registry: the local entry runs exactly the entry the
    registry result gives."""
    row = _row(discovery, chosen)
    if row is None:
        return Exclusion(item.id, SEARCH_AGAIN)
    entry, name = row.get("entry"), row.get("name")
    if row.get("kind") != "mcp" or row.get("source") != REGISTRY or not isinstance(name, str):
        return Exclusion(item.id, NOT_THIS)
    if not isinstance(entry, dict):
        return Exclusion(item.id, NOT_THIS)
    wanted = {k: v for k, v in entry.items() if k in ("command", "url", "args") and v}
    if not wanted or _entry(item) != wanted:
        return Exclusion(item.id, NOT_THIS)
    ref = KitServer(name)
    return Candidate(item.id, ref) if _shareable(ref) else Exclusion(item.id, CANNOT_WRITE)


_DIR = os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY


def _roots(adapters: Mapping, item: Item) -> list[str]:
    """Where the scan looked for this skill: the project folder, or the client's user-wide
    skills folder, its home folder and Codex's own folder (CODEX_HOME may be elsewhere)."""
    if item.scope is Scope.PROJECT:
        return [item.project] if item.project else []
    adapter = adapters.get(item.client)
    if adapter is None:
        return []
    own = getattr(adapter, "codex_home", None)
    return [str(p) for p in (adapter.user_skills(), adapter.home, own) if p is not None]


def _open_skill(roots: Sequence[str], folder: Path) -> int | None:
    """The skill folder the scan found (its real path), opened beneath the real path of one of
    its `roots` one part at a time, never through a link; None when it is not beneath one, or a
    part changed since (a link now). A link above the root, there at the scan, is followed."""
    for root in sorted({_real(r) for r in roots}, key=len, reverse=True):
        base = root.rstrip(os.sep) + os.sep
        if str(folder).startswith(base):
            break
    else:
        return None
    try:
        fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    except OSError:
        return None
    try:
        for part in str(folder)[len(base) :].split(os.sep):
            inner = os.open(part, _DIR, dir_fd=fd)
            os.close(fd)
            fd = inner
    except OSError:
        os.close(fd)
        return None
    return fd


def _open_in(top: int, path: str, flags: int = os.O_RDONLY | os.O_NONBLOCK) -> int:
    """Open `path` beneath the held folder `top` one part at a time, never through a link: a
    folder swapped for a link after the walk is refused, not followed."""
    *folders, name = path.split("/")
    fd = top
    try:
        for part in folders:
            inner = os.open(part, _DIR, dir_fd=fd)
            if fd != top:
                os.close(fd)
            fd = inner
        return os.open(name, flags | os.O_NOFOLLOW, dir_fd=fd)
    finally:
        if fd != top:
            os.close(fd)


def _read_file(top: int, path: str, limit: int) -> bytes:
    """Up to `limit` bytes of one regular file beneath the held folder `top`, never through a
    link."""
    fd = _open_in(top, path)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise CopyRefusedError("not a regular file")
        chunks, size = [], 0
        while size < limit and (chunk := os.read(fd, min(limit - size, 1 << 20))):
            chunks.append(chunk)
            size += len(chunk)
        return b"".join(chunks)
    finally:
        os.close(fd)


def _listed(top: int, budget_files: int) -> list[str] | str:
    """The relative paths of the files beneath the held skill folder `top`, or why it cannot
    travel. Each folder is opened beneath `top`, never through a link."""
    paths: list[str] = []
    stack = [""]
    while stack:
        rel = stack.pop()
        fd = _open_in(top, rel, _DIR) if rel else top
        try:
            with os.scandir(fd) as entries:
                found = sorted((e.name, e.stat(follow_symlinks=False).st_mode) for e in entries)
        finally:
            if fd != top:
                os.close(fd)
        for name, mode in found:
            if stat.S_ISLNK(mode) or not (stat.S_ISDIR(mode) or stat.S_ISREG(mode)):
                return FILES_LINK
            path = f"{rel}/{name}" if rel else name
            if path.count("/") >= MAX_PATH_PARTS:
                return FILES_KIND
            if stat.S_ISDIR(mode):
                stack.append(path)
                continue
            if name == FINDER_FILE:
                continue
            paths.append(path)
            if len(paths) > budget_files:
                return FILES_TOO_MANY
    return sorted(paths)


def read_own_skill(top: int, budget_files: int, budget_bytes: int) -> tuple[PackageFile, ...] | str:
    """The files beneath the held skill folder `top` as UTF-8 text, or one fixed reason why
    they cannot travel. At most `budget_files` files and `budget_bytes` bytes in all are read;
    nothing is hashed before the limits pass. Never raises for what it finds on disk."""
    try:
        paths = _listed(top, budget_files)
        if isinstance(paths, str):
            return paths
        if not all(path_ok(path) for path in paths):
            return FILES_KIND
        read: list[tuple[str, bytes]] = []
        left = budget_bytes
        for path in paths:
            data = _read_file(top, path, left + 1)
            if len(data) > left:
                return FILES_TOO_LARGE
            left -= len(data)
            read.append((path, data))
        return tuple(package_file(path, data.decode("utf-8")) for path, data in read)
    except CopyRefusedError:
        return FILES_LINK
    except UnicodeDecodeError:
        return FILES_KIND
    except OSError as error:
        return FILES_LINK if error.errno in (errno.ELOOP, errno.ENOTDIR) else FILES_UNREAD


SKILL_PROBLEMS = {"name": FILES_NAME, "more": FILES_MORE}


def _own_skill(
    item: Item, roots: Sequence[str], budget_files: int, budget_bytes: int
) -> PackageSkill | str:
    """An own skill's files under the name the scan lists, or why it cannot travel. The folder
    is held open from beneath its `roots` (_open_skill) while it is listed and read."""
    folder = Path(item.source.path or "").parent
    top = _open_skill(roots, folder)
    if top is None:
        return FILES_MOVED
    try:
        files = read_own_skill(top, budget_files, budget_bytes)
    finally:
        os.close(top)
    if isinstance(files, str):
        return files
    md = next((f.text for f in files if f.path == "SKILL.md"), None)
    if md is None:
        return FILES_KIND
    found, declared = declared_name(md)
    name = declared if found == "one" else folder.name
    if found == "unclear" or name != item.name or not _name_ok(item.name):
        return FILES_NAME
    skill = PackageSkill(item.name, files)
    if problem := skill_problem(skill):
        return SKILL_PROBLEMS.get(problem, FILES_KIND)
    if uses_outside(skill):
        return FILES_OUTSIDE
    if likely_secret(skill.name) or any(
        likely_secret(f.path) or likely_secret(f.text, f.path.lower().endswith(".json"))
        for f in files
    ):
        return FILES_SECRET
    return skill


def _not_own(item: Item, client: str) -> str | None:
    if is_own_skill(item, client):
        return None
    unlinked = replace(item, source=replace(item.source, link_path=None))
    linked = item.source.link_path is not None and is_own_skill(unlinked, client)
    return FILES_LINKED if linked else FILES_NOT_OWN


def _document(refs: Sequence[KitItem], skills: Sequence[PackageSkill], name: str) -> str | None:
    """The Kit file that holds these, or None when there are none or it breaks a limit."""
    try:
        kit = export_kit(refs) if refs else None
        return export_package(kit, skills, name) if skills else kit
    except KitError:
        return None


def share_candidates(
    inventory,
    adapters: Mapping,
    discovery: Discovery,
    changes: Iterable[Change],
    project: str,
    client: str,
    selected: Sequence[str],
    chosen: Mapping[str, str] | None = None,
    fetch: Fetch | None = None,
    files: bool = False,
    name: str = "",
    kept: Sequence[Row] = (),
    as_files: Collection[str] = (),
) -> Shareable:
    """The public references the selected items (inventory ids) may be shared as, and why each
    other one is left out. `chosen` maps an item id to a catalog result id the sender picked.
    `fetch` downloads a picked skill's public copy that is not on this computer yet; pass it
    only when the sender agreed. With `files`, an own skill with no public reference is packed
    as files, for a Kit named `name`. A skill in `as_files` is packed as files with or without
    `files`, and its public reference is not looked for. Raises ValueError when the project or
    client cannot be used, or the name is not valid. Only the selected items of this project and
    client are read.

    `kept` holds rows of an earlier Kit file. They go in first, as they are, and a local skill
    with the name of one is never read. When they alone do not fit, no item is looked at: there
    is no text and no reason. Then each selected item goes in, in the order given, when the
    whole file with it still fits and nothing in it is the same item."""
    problem = place_problem(inventory, project, client)
    if problem is not None:
        raise ValueError(problem)
    if name and name_problem(name):
        raise ValueError("The Kit's name is not valid.")
    name = clean_name(name)
    refs: list[KitItem] = [row for row in kept if not isinstance(row, PackageSkill)]
    skills = [row for row in kept if isinstance(row, PackageSkill)]
    text = _document(refs, skills, name)
    if kept and text is None:
        return Shareable((), ())
    seen = {identity(row) for row in kept}

    def repeated(item: Item) -> bool:
        return item.kind is ItemKind.SKILL and ("skill", item.name.lower()) in seen

    chosen = chosen or {}
    loads, hidden = _place_items(inventory, project, client)
    here = {i.id: i for i in loads}
    hidden_ids = {i.id for i in hidden} - set(here)
    wanted = [here[i] for i in dict.fromkeys(selected) if i in here]
    folders = {
        _real(f)
        for i in wanted
        if i.kind is ItemKind.SKILL and not repeated(i) and (f := _folder(i)) is not None
    }
    origins = recorded_origins(discovery, changes, folders)
    candidates: list[Candidate] = []
    excluded: list[Exclusion] = []
    packed: list[Packed] = []
    for key in dict.fromkeys(selected):
        item = here.get(key)
        pick = chosen.get(key)
        if key in hidden_ids:
            result: Candidate | Exclusion = Exclusion(key, SHADOWED)
        elif item is None:
            result = Exclusion(key, NOT_HERE)
        elif repeated(item):  # before anything of it is read
            result = Exclusion(key, REPEATED)
        elif item.kind is ItemKind.SKILL:
            result = (
                Exclusion(key, NO_REFERENCE)
                if key in as_files
                else _skill(discovery, origins, item, pick, fetch)
            )
        elif item.kind is ItemKind.PLUGIN:
            result = (
                _plugin(adapters, discovery, item, pick) if pick else Exclusion(key, NO_REFERENCE)
            )
        elif item.kind is ItemKind.MCP_SERVER:
            result = _server(discovery, item, pick) if pick else Exclusion(key, NO_REFERENCE)
        else:
            result = Exclusion(key, NOT_SHARED)
        made: KitItem | PackageSkill | str
        if isinstance(result, Candidate):
            made = result.ref
        elif (
            (files or key in as_files)
            and item
            and item.kind is ItemKind.SKILL
            and result.reason in FILE_READY
        ):
            # Whole or not at all, and read only as far as there is room.
            room_files = MAX_FILES - sum(len(skill.files) for skill in skills)
            room_bytes = MAX_BYTES - len((text or "").encode())
            made = _not_own(item, client) or _own_skill(
                item, _roots(adapters or {}, item), room_files, room_bytes
            )
        else:
            made = result.reason
        if isinstance(made, str):
            excluded.append(Exclusion(key, made))
            continue
        if identity(made) in seen:  # a plugin or a server: its name here may be another one
            excluded.append(Exclusion(key, REPEATED))
            continue
        with_it = (
            (refs, [*skills, made]) if isinstance(made, PackageSkill) else ([*refs, made], skills)
        )
        larger = _document(*with_it, name)
        if larger is None:
            excluded.append(Exclusion(key, FILES_TOO_LARGE))
            continue
        (refs, skills), text = with_it, larger
        seen.add(identity(made))
        if isinstance(result, Candidate):
            candidates.append(result)
        elif isinstance(made, PackageSkill):
            packed.append(Packed(key, made))
    return Shareable(tuple(candidates), tuple(excluded), tuple(packed), text)


def _complete(inventory, client: str, items: list[Item], project: str, homes: list[Path]) -> bool:
    """Whether every file this client reads here was read: no unread file of the client or of
    a client whose folders it reads, and nothing kept from an earlier read. An unread file
    counts when it is inside no known project (the user's own), or inside `project` or a
    project folder above it, as the Library scopes them (library_map.problem_project)."""
    owners = {client} | {i.source.owner_client for i in items}
    if inventory.partial or any(i.stale_at for i in items):
        return False
    for problem in inventory.problems:
        if problem.owner_client not in owners:
            continue
        owner = problem_project(inventory, problem.path, homes) if problem.path else None
        if owner is None or Path(project).is_relative_to(owner):
            return False
    return True


def _local_skill(discovery, origins, item: Item, ref: KitSkill) -> LocalSkill:
    folder = _folder(item)
    files = _hash(folder) if folder and item.source.read_status is ReadStatus.OK else None
    enabled = item.enabled is not Enabled.OFF and item.skill_state != "off"
    if folder is None or files is None:
        return LocalSkill(readable=False, enabled=enabled, source="unknown", content="unknown")
    if item.enabled is Enabled.UNKNOWN:
        return LocalSkill(readable=True, enabled=True, source="unknown", content="unknown")
    cached = _cached(discovery, ref.repo, ref.commit, ref.path)
    public = _hash(cached) if cached is not None else None
    content: Check = "unknown" if public is None else "same" if public == files else "different"
    origin = origins.get(_real(folder))
    source: Check = "unknown"
    # Kitden's own record of this copy, still the last change at this folder: the files may be
    # edited since, which `content` tells.
    if origin is not None and _intact(discovery, origin):
        mine = (origin.repo.lower(), origin.commit, origin.path)
        source = "same" if mine == (ref.repo.lower(), ref.commit, ref.path) else "different"
    return LocalSkill(readable=True, enabled=enabled, source=source, content=content)


def _packed_skill(item: Item, made: str) -> LocalSkill:
    """A local copy of a skill a Kit file carries: its files against the file's (`made`).
    Where it came from is not known."""
    folder = _folder(item)
    files = _hash(folder) if folder and item.source.read_status is ReadStatus.OK else None
    enabled = item.enabled is not Enabled.OFF and item.skill_state != "off"
    if folder is None or files is None:
        return LocalSkill(readable=False, enabled=enabled, source="unknown", content="unknown")
    if item.enabled is Enabled.UNKNOWN:
        return LocalSkill(readable=True, enabled=True, source="unknown", content="unknown")
    content: Check = "same" if files == made else "different"
    return LocalSkill(readable=True, enabled=enabled, source="unknown", content=content)


def _same(path: Path, folder: Path) -> bool:
    """Whether `path` is `folder` itself (same file, whatever the case of its name)."""
    try:
        return os.path.samefile(path, folder)
    except OSError:
        return False


def _unread(root: Path, name: str, known: set[str]) -> bool:
    """True when a skill called `name` may sit in `root` but is not in the inventory: a folder
    with that name holds a SKILL.md no skill of the inventory has (`known`: their real folders),
    so the scan ran before it, or the path cannot be looked up, or `root` itself cannot be
    listed and entered (a same-name skill may sit in a folder of another name). The scan itself
    names a folder it could not open (a problem of the client); this catches what changed after
    it. No listing, no hashing."""
    if os.path.isdir(root) and not os.access(root, os.R_OK | os.X_OK):
        return True
    try:
        os.lstat(root / name / "SKILL.md")
    except (FileNotFoundError, NotADirectoryError):
        return False
    except OSError:
        return True
    return _real(root / name) not in known


def _skill_roots(adapters, client: str, project: str, items: list[Item]) -> list[Path]:
    """The skills folders this client reads here and outside any project: where its skills were
    found, and where an add would go."""
    roots: set[Path] = set()
    for item in items:
        if item.kind is ItemKind.SKILL and item.scope is not Scope.PLUGIN and item.source.path:
            found = item.source.link_path or str(Path(item.source.path).parent)
            roots.add(Path(found).parent)
    adapter = (adapters or {}).get(client)
    if adapter is not None and adapter.skills_folder:
        roots |= {adapter.user_skills(), adapter.skills_place(project)}
    return sorted(roots)


def local_scope(
    inventory,
    discovery: Discovery,
    changes: Iterable[Change],
    project: str,
    client: str,
    kit: Kit,
    adapters: Mapping | None = None,
    packed: Mapping[str, str] | None = None,
) -> LocalScope:
    """What the chosen project and client hold for the Kit's skills, for kits.compare_kit. Only
    skills with a Kit row's name are read. A project or client that cannot be used makes the
    whole scope unavailable, and nothing is read.

    A skills folder, skill folder or SKILL.md the scan could not read is a problem of the client,
    which makes the scope incomplete (_complete), so the row is not Missing. A problem of the
    client counts when its file is in this project, a project folder above it or no project.
    For each Kit skill with no copy here, its name is also looked up in the client's skills
    folders (`adapters`), for a copy added after the scan. For a Kit
    skill with one copy, its name is looked up the same way, past the copy's own folder: an
    unread folder puts the name in `unread_twins`, and the row is Cannot verify.

    With `adapters`, the scope also says where an added skill would go and who reads that
    folder (target_problem).

    `packed` maps the names of the skills a Kit file carries to their files' digest: they are
    looked for as the Kit's skills are, and a copy is compared with those files."""
    problem = place_problem(inventory, project, client)
    if problem is not None:
        return LocalScope(skills={}, complete=False, unavailable=problem)
    rows = {i.name.lower(): i for i in kit.items if isinstance(i, KitSkill)}
    files = {name.lower(): (name, made) for name, made in (packed or {}).items()}
    wanted = {
        **{key: ref.name for key, ref in rows.items()},
        **{k: n for k, (n, _) in files.items()},
    }
    loads, hidden = _place_items(inventory, project, client)
    # A hidden same-name copy still counts: it is a second copy here (Multiple copies).
    items = loads + hidden
    named: dict[str, Item] = {}  # one copy per real folder: a shared folder is one copy
    for item in items:
        folder = _folder(item)
        if item.kind is ItemKind.SKILL and item.name.lower() in wanted:
            named.setdefault(_real(folder) if folder else item.id, item)
    kit_rows = tuple(rows.values())
    origins = recorded_origins(discovery, changes, set(named), (kit_rows, client, project))
    skills: dict[str, list[LocalSkill]] = {}
    for item in named.values():
        key = item.name.lower()
        if key in files:
            name, made = files[key]
            skills.setdefault(name, []).append(_packed_skill(item, made))
            continue
        ref = rows[key]
        skills.setdefault(ref.name, []).append(_local_skill(discovery, origins, item, ref))
    homes = list({a.home for a in (adapters or {}).values()})
    complete = _complete(inventory, client, items, project, homes)
    have = {name.lower() for name in skills}
    absent = [name for key, name in wanted.items() if key not in have]
    roots = _skill_roots(adapters, client, project, items)
    known = {_real(f) for i in items if i.kind is ItemKind.SKILL and (f := _folder(i)) is not None}
    if complete and absent:
        complete = not any(_unread(root, name, known) for name in absent for root in roots)
    alone: dict[str, list[Item]] = {}
    for item in named.values():
        alone.setdefault(item.name.lower(), []).append(item)
    twins = set()
    for key, found in alone.items():
        if len(found) != 1:
            continue
        name, own = wanted[key], _folder(found[0])
        # The copy itself, under any root that links to it, is read.
        others = [r for r in roots if own is None or not _same(r / name, own)]
        if any(_unread(root, name, known) for root in others):
            twins.add(key)
    unread_twins = frozenset(twins)
    adapter = (adapters or {}).get(client)
    if adapter is None or not adapter.skills_folder:
        return LocalScope(skills=skills, complete=complete, unread_twins=unread_twins)
    readers, known_readers = _readers(inventory, adapters or {}, project, client)
    refusal = adapter.skill_refusal(project)
    target = kit_target(adapter, project)
    return LocalScope(
        skills=skills,
        complete=complete,
        unread_twins=unread_twins,
        target=None if target is None else str(target),
        readers=readers,
        readers_known=known_readers,
        taken=_taken(inventory, project, readers, homes, adapters or {}),
        refusal=refusal,
    )


def kit_target(adapter, project: str) -> Path | None:
    """The skills folder a Kit skill is added to in `project` (a known project that exists),
    or None when it could lead out of the project: the project's real folder is the home
    folder, the folder is (by real path) the client's user-wide skills folder, or a part of the
    path from the project's real folder down to it is a link. Folders that exist are compared
    by identity too (another spelling of the same folder); one that cannot be compared gives no
    target. Resolve, preview and Apply all use this."""
    place = adapter.skills_place(project)
    real = Path(_real(project))
    if is_home(real, adapter.home) or _real(place) == _real(adapter.user_skills()):
        return None
    for one, other in ((project, adapter.home), (place, adapter.user_skills())):
        if os.path.exists(one) and os.path.exists(other):
            try:
                if os.path.samefile(one, other):
                    return None
            except OSError:
                return None
    walk = real
    for part in Path(adapter.skills_folder).parts:
        walk = walk / part
        try:
            if stat.S_ISLNK(os.lstat(walk).st_mode):
                return None
        except FileNotFoundError:
            break  # not made yet: an add makes it
        except OSError:
            return None
    return place if _real(place) == str(real / adapter.skills_folder) else None


def _readers(
    inventory, adapters: Mapping, project: str, client: str
) -> tuple[tuple[str, ...], bool]:
    """The found clients that read the folder an added skill goes to, as the Library's add
    chooses it (changes/actions.py folder_readers), and whether that is known. Only Cursor reads
    another client's folder: `.agents/skills` always, Claude Code's `.claude/skills` with
    Include Third-Party on (docs/clients.md). Cursor off in Kitden or unread, or its switch
    unread, leaves it unknown."""
    found = set(found_clients(inventory))
    readers = tuple(folder_readers(client, dict(adapters), found, project))
    cursor = next((c.status for c in inventory.clients if c.id == "cursor"), None)
    if client == "cursor" or cursor in (None, ClientStatus.NOT_FOUND):
        return readers, True
    adapter = adapters.get("cursor")
    if cursor is not ClientStatus.FOUND or adapter is None:
        return readers, False
    if client != "claude_code":
        return readers, True
    switches = str(cursor_state_dir(adapter.home) / STATE_DB)
    return readers, not any(p.path == switches for p in inventory.problems)


def _taken(
    inventory, project: str, readers: Sequence[str], homes: list[Path], adapters: Mapping
) -> frozenset[str] | None:
    """Every skill name the readers have in this project, on or off: their own, inherited, the
    organization's and plugins', and for Codex those in the folders above up to the repository
    root (codex.names_above). None when part of a reader's place could not be read."""
    names: set[str] = set()
    for reader in readers:
        items = [
            i
            for i in inventory.items
            if column_of(i.client) == reader and i.project in (None, project)
        ]
        if not _complete(inventory, reader, items, project, homes):
            return None
        names |= {i.name.lower() for i in items if i.kind is ItemKind.SKILL}
        codex = adapters.get("codex") if reader == "codex" else None
        if codex is not None:
            above = names_above(project, codex.home)
            if above is None:
                return None
            names |= above
    return frozenset(names)


def target_problem(scope: LocalScope, name: str, folder: str) -> str | None:
    """Why a skill called `name` cannot be added to the scope's folder as `folder`, the folder
    name the copy will use, or None when it can: the client's add takes this place, the place
    and everyone who reads its folder were read in full, no reader has a skill called `name`,
    on or off, and nothing is at `folder` there (a link is not followed). Only reads."""
    if scope.unavailable is not None or scope.target is None:
        return TARGET_UNKNOWN
    if not (_one_folder(name) and _one_folder(folder)):
        return TARGET_UNKNOWN
    if scope.refusal is not None:
        return scope.refusal
    if not scope.complete or scope.taken is None:
        return TARGET_UNREAD
    if not scope.readers_known:
        return READERS_UNKNOWN
    if name.lower() in scope.taken:
        return NAME_TAKEN
    try:
        os.lstat(Path(scope.target) / folder)
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        return TARGET_UNREAD
    return TARGET_TAKEN


def _one_folder(name: str) -> bool:
    """`name` is one plain folder name: not empty, `.` or `..`, no slash and no NUL byte."""
    return name not in ("", ".", "..") and "\0" not in name and Path(name).name == name
