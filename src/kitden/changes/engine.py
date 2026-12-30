"""The change engine: preview, stale check, back up, apply, verify, restore, undo (T042).

States follow data-model.md. Research R7 has the safe write pattern.

Two kinds of checks:
- "file": the whole file must be unchanged since preview (before apply) or since apply (before
  undo). Used for files that only people and our tool edit.
- "entry": only the edited entry is compared. Used for `~/.claude.json`, which Claude Code
  rewrites during normal use. Undo then restores just that entry, unless the whole file is still
  as we left it, in which case the backup bytes are restored exactly.
"""

import contextlib
import difflib
import hashlib
import json
import os
import tomllib
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

import tomlkit

from kitden.changes import json_splice, toml_edit
from kitden.changes.atomic import RefusedWriteError, write_atomic
from kitden.changes.backup import ChangeStore, holds_secret
from kitden.changes.client_cli import CommandResult
from kitden.changes.copy_folder import (
    CopyRefusedError,
    copy_folder,
    digest,
    list_files,
    remove_folder,
)
from kitden.changes.json_splice import ABSENT, PRESENT, UnrecognizedFormatError, same_value
from kitden.changes.shared_folder import (
    link_of,
    linked,
    move,
    ours,
    previews,
    refusal,
    reverse,
    wrong,
)
from kitden.gateways import data_dir
from kitden.local_gateway import keychain
from kitden.local_gateway.keychain import KeychainError
from kitden.model import (
    Change,
    ChangeState,
    ClientStatus,
    FileEdit,
    FolderCopy,
    FolderRemoval,
    KeychainItem,
    Scope,
    SkillLink,
    Step,
)
from kitden.redact import masked_command, redact
from kitden.sign_in import KEY as SIGN_IN_KEY
from kitden.system import secret_store_name

if TYPE_CHECKING:
    from kitden.views.inventory import Inventory

EDITORS = {"json": json_splice, "toml": toml_edit}
CLIENT_CLI = "client_cli"
# A step that copies a skill folder has mechanism model.COPY_FOLDER; one that removes a skill
# folder has model.REMOVE_FOLDER; one that makes or takes a skill's link has model.LINK_SKILL.

Runner = Callable[[list[str], str | None], CommandResult]
# The home folder and the folders a change may write in (see `writable_roots`).
Roots = Callable[[], tuple[Path, list[Path]]]


class ChangeRefusedError(ValueError):
    """The change cannot be previewed (unknown format, hard link, nothing to change)."""


class NothingToChangeError(ChangeRefusedError):
    """The entry is already as the change would leave it; `client` is whose file it is."""

    def __init__(self, path: str, client: str) -> None:
        super().__init__(f"nothing to change in {path}")
        self.client = client


class _ApplyError(Exception):
    pass


class _ClientRefusedError(_ApplyError):
    def __init__(self, client: str, message: str) -> None:
        super().__init__(message)
        self.client = client


# How the error of a failed Apply ends when every file was put back as it was.
PUT_BACK = "The original settings were restored."

OUTSIDE = "Kitden writes only in your home folder and your known projects."

# What a refusal of a secret too long for the Keychain says to do, by action; any other action
# is for a server the gateway holds, which needs a shorter token. A browser sign-in, whatever
# the action, needs a token in a header instead (`keychain.IN_A_HEADER`).
TOO_LONG_THEN = {
    "gateway.move": keychain.KEEP_IN_CLIENT,
    "gateway.keychain": keychain.STAYS_IN_GATEWAY,
}


def _real(path: str | Path) -> Path:
    return Path(os.path.realpath(path))


def writable_roots(home: Path, inventory: "Inventory") -> list[Path]:
    """The folders a change may write in, as real paths, each once and in this order: the home
    folder, Kitden's data folder, every known project of the inventory (there or not) and the
    settings folders of each found client (Codex's CODEX_HOME can sit elsewhere).

    Known projects come from the clients' own files and can sit on another disk; an empty or
    relative path there is left out (`realpath("")` is the folder Kitden runs in). A client
    folder linked out of the home folder stays writable (its real path is a root); a single
    settings file linked out does not. `/` and the folders that hold the home folder count only
    for a command's own folder (see `_allowed`).
    """
    known = [p.path for p in inventory.projects]
    for client in inventory.clients:
        if client.status is ClientStatus.FOUND:
            known += client.config_roots
    places = [home, data_dir(home), *(p for p in known if os.path.isabs(p))]
    return list(dict.fromkeys(_real(p) for p in places))


def _identity(path: Path) -> tuple[int, int] | None:
    try:
        found = os.stat(path)
    except OSError:
        return None
    return found.st_dev, found.st_ino


def _stops(home: Path, roots: list[Path]) -> set[Path]:
    """The roots that are `/` or hold the home folder, found by file identity, not by text:
    APFS ignores letter case (`/users`), `/System/Volumes/Data/Users` is `/Users`, and
    `/System/Volumes/Data` is not `/` but holds `Users/<name>` (checked 2026-10-23, macOS 26)."""
    real_home = _real(home)
    above = {_identity(p) for p in (Path("/"), *real_home.parents)} - {None}
    me, below = _identity(real_home), real_home.relative_to("/")

    def stop(root: Path) -> bool:
        return _identity(root) in above or (me is not None and _identity(root / below) == me)

    return {r for r in roots if stop(r)}


def _allowed(path: Path, roots: list[Path], stops: set[Path], folder: bool) -> bool:
    """`path` is a root or inside one.

    A root that is `/` or holds the home folder (one of `stops`) counts only as the very folder
    a command runs in, as `project_chain` matches such folders only to themselves: Claude Code
    records a project for any folder it started in, and that must not make every path writable.
    """
    for root in roots:
        if root in stops:
            if folder and path == root:
                return True
        elif path == root or root in path.parents:
            return True
    return False


def writable(path: str | Path, home: Path, roots: list[Path]) -> bool:
    """A change may write `path`: the test `_check_places` makes for each file, so a page that
    asks first never offers what the engine refuses. `roots` are `writable_roots`."""
    return _allowed(_real(path), roots, _stops(home, roots), folder=False)


def _places(step: Step) -> list[str]:
    """The files and folders a step writes. A Keychain item is not a path; the folder a
    command runs in is checked on its own."""
    places = [
        step.edit.path if step.edit is not None else None,
        step.copy.target if step.copy is not None else None,
        step.removal.path if step.removal is not None else None,
    ]
    if step.link is not None:
        places += [step.link.path, step.link.settings]
    return [p for p in places if p]


def step_path(step: Step) -> str | None:
    """Where a step writes: the file, the copied or the removed folder, the link."""
    if step.edit is not None:
        return step.edit.path
    if step.removal is not None:
        return step.removal.path
    if step.link is not None:
        return step.link.path
    return step.copy.target if step.copy is not None else None


def step_readers(step: Step) -> list[str] | None:
    """The clients that read a copied or removed folder, or that a plugin step reaches; None for
    other steps."""
    if step.copy is not None:
        return step.copy.readers
    return step.removal.readers if step.removal is not None else step.reaches


def _sha(data: bytes | None) -> str | None:
    return hashlib.sha256(data).hexdigest() if data is not None else None


def _read(path: str) -> bytes | None:
    try:
        return Path(path).read_bytes()
    except FileNotFoundError:
        return None


def _value(edit: FileEdit, data: bytes | None) -> Any:
    return EDITORS[edit.fmt].get_value((data or b"").decode(), edit.key)


def _render(edit: FileEdit, value: Any) -> list[str]:
    if value is ABSENT:
        return []
    if value is PRESENT:
        return [f'"{edit.key[-1]}": added by the client']
    shown = redact(value)[0]
    if edit.fmt == "toml":
        return tomlkit.dumps(toml_edit.nested(edit.key, shown)).strip().splitlines()
    return json.dumps({edit.key[-1]: shown}, indent=2, ensure_ascii=False).splitlines()


def masked_diff(edit: FileEdit) -> str:
    """The entry before and after, with secrets hidden. Never the raw values."""
    lines = difflib.unified_diff(
        _render(edit, edit.before), _render(edit, edit.after), "before", "after", lineterm="", n=99
    )
    return f"{' > '.join(edit.key)}\n" + "\n".join(lines)


def _matches(step: Step, value: Any, expected: Any) -> bool:
    if expected is PRESENT:
        return value is not ABSENT
    # A client command may add fields of its own; our fields must all be there.
    if step.mechanism == CLIENT_CLI and isinstance(value, dict) and isinstance(expected, dict):
        return all(value.get(k) == v for k, v in expected.items())
    return same_value(value, expected)


def _edited(edit: FileEdit, text: str, value: Any) -> str:
    """The text with the entry set to `value`, or taken out when it is ABSENT."""
    editor = EDITORS[edit.fmt]
    if value is ABSENT:
        return editor.delete_value(text, edit.key)
    return editor.set_value(text, edit.key, value)


def _with_version(edit: FileEdit, text: str) -> str:
    """The text with the file's format version (FileEdit.version) added when it has none.
    A version already there, newer ones too, is left as it is."""
    if edit.version is None or json_splice.get_value(text, ("version",)) is not ABSENT:
        return text
    return json_splice.set_value(text, ("version",), edit.version)


def _undo_entries(steps: list[Step], data: bytes | None) -> bytes | None:
    """Put back each entry of one file, last step first. None if any entry is no longer ours."""
    try:
        text = (data or b"").decode()
    except UnicodeDecodeError:
        return None
    for step in reversed(steps):
        edit = step.edit
        assert edit is not None
        if edit.check != "entry":
            return None
        try:
            ours = _matches(step, EDITORS[edit.fmt].get_value(text, edit.key), edit.after)
        except UnrecognizedFormatError:
            return None
        if not ours:
            return None
        text = _edited(edit, text, edit.before)
    return text.encode()


def _back_already(steps: list[Step], data: bytes | None) -> bool:
    """Every entry these steps changed in one file reads as it did before the change."""
    try:
        return all(same_value(_value(s.file_edit, data), s.file_edit.before) for s in steps)
    except (UnrecognizedFormatError, UnicodeDecodeError):
        return False


def _same_content(fmt: str, a: bytes | None, b: bytes | None) -> bool:
    """Whether two versions of a settings file hold the same settings, in any order."""
    parse = {"toml": tomllib.loads, "json": json.loads}.get(fmt)
    try:
        return (
            parse is not None
            and a is not None
            and b is not None
            and parse(a.decode()) == parse(b.decode())
        )
    except (ValueError, UnicodeDecodeError):
        return False


def _overlap(a: tuple, b: tuple) -> bool:
    """Whether two keys name one entry, or one holds the other."""
    return a[: len(b)] == b[: len(a)]


def _same_folder(path: str, content_hash: str | None) -> bool:
    """The folder still hashes as it did; False when it cannot be read (or is a link)."""
    try:
        return digest(path) == content_hash
    except (CopyRefusedError, OSError):
        return False


def _by_command(step: Step) -> bool:
    return step.mechanism == CLIENT_CLI and bool(step.undo_command)


def _command_paths(steps: list[Step]) -> set[str]:
    """Files whose every step is taken back by an inverse command, not by restoring bytes.

    On a file with both kinds of step, the inverse commands run first (an install leaves more
    than the file behind), then the file gets its planned bytes.
    """
    paths: dict[str, bool] = {}
    for step in steps:
        if step.edit is not None:
            paths[step.edit.path] = paths.get(step.edit.path, True) and _by_command(step)
    return {path for path, ok in paths.items() if ok}


def _shown(command: list[str]) -> str:
    return " ".join(masked_command(command))


def _encode(value: Any) -> dict:
    if value is PRESENT:
        return {"present": True}
    return {"absent": True} if value is ABSENT else {"value": value}


def _decode(record: dict) -> Any:
    if record.get("present"):
        return PRESENT
    return ABSENT if record.get("absent") else record.get("value")


def _edit_record(edit: FileEdit | None) -> dict | None:
    if edit is None:
        return None
    return {
        "path": edit.path,
        "fmt": edit.fmt,
        "key": list(edit.key),
        "check": edit.check,
        "before": _encode(edit.before),
        "after": _encode(edit.after),
        "before_hash": edit.before_hash,
        "after_hash": edit.after_hash,
        "backup_path": edit.backup_path,
        "masked_diff": edit.masked_diff,
        "version": edit.version,
    }


def _fields(part: FolderCopy | FolderRemoval | SkillLink | None) -> dict | None:
    """A folder copy, folder removal or skill link as a record; read back with `X(**r)`."""
    return None if part is None else dict(part.__dict__)


def _keychain_record(items: list[KeychainItem]) -> list[dict]:
    """What a record keeps of the Keychain items: never the value."""
    return [{"server": i.server, "key": i.key, "existed": i.existed} for i in items]


# The format of a change record (change.json). A record with no `version`, from an earlier
# Kitden, reads the same. A new format that older records cannot be read as raises it.
RECORD_FORMAT = 1


def _record(change: Change) -> dict:
    steps = []
    for step in change.steps:
        steps.append(
            {
                "client": step.client,
                "scope": str(step.scope),
                "name": step.name,
                "mechanism": step.mechanism,
                # Only masked: Undo needs the inverse command, never this one.
                "command": masked_command(step.command) if step.command else step.command,
                "undo_command": step.undo_command,
                "cwd": step.cwd,
                "restart_note": step.restart_note,
                "shared_file": step.shared_file,
                "edit": _edit_record(step.edit),
                "copy": _fields(step.copy),
                "removal": _fields(step.removal),
                "link": _fields(step.link),
                "keychain": _keychain_record(step.keychain),
                "reaches": step.reaches,
            }
        )
    return {
        "version": RECORD_FORMAT,
        "id": change.id,
        "action": change.action,
        "state": str(change.state),
        "error": change.error,
        "refused_by": change.refused_by,
        "holds_secret": change.holds_secret,
        "target": change.target,
        "rows": change.rows,
        "request": change.request,
        "applied_order": change.applied_order,
        "steps": steps,
    }


def _after(later: Change, change: Change) -> bool:
    """Whether `later` was applied after `change`; records from before the order was kept
    go by when they were previewed."""
    return (later.applied_order, later.id) > (change.applied_order, change.id)


def _from_record(record: dict) -> Change:
    steps = []
    for raw in record["steps"]:
        e = raw["edit"]
        edit = None
        if e is not None:
            edit = FileEdit(
                path=e["path"],
                fmt=e["fmt"],
                key=tuple(e["key"]),
                after=_decode(e["after"]),
                before=_decode(e["before"]),
                check=e["check"],
                before_hash=e["before_hash"],
                after_hash=e["after_hash"],
                backup_path=e["backup_path"],
                masked_diff=e["masked_diff"],
                version=e.get("version"),  # a record from before this field has none
            )
        c = raw.get("copy")
        copy = FolderCopy(**c) if c is not None else None
        r = raw.get("removal")
        removal = FolderRemoval(**r) if r is not None else None
        k = raw.get("link")
        link = SkillLink(**k) if k is not None else None
        steps.append(
            Step(
                client=raw["client"],
                scope=Scope(raw["scope"]),
                name=raw["name"],
                edit=edit,
                copy=copy,
                removal=removal,
                link=link,
                mechanism=raw["mechanism"],
                command=raw["command"],
                undo_command=raw.get("undo_command"),
                cwd=raw["cwd"],
                restart_note=raw["restart_note"],
                shared_file=raw["shared_file"],
                keychain=[KeychainItem(**k) for k in raw.get("keychain") or []],
                reaches=raw.get("reaches"),
            )
        )
    return Change(
        action=record["action"],
        state=ChangeState(record["state"]),
        id=record["id"],
        steps=steps,
        error=record["error"],
        refused_by=record.get("refused_by"),
        holds_secret=record.get("holds_secret", False),
        target=record.get("target"),
        rows=record.get("rows"),
        request=record.get("request"),
        applied_order=record.get("applied_order", 0),
    )


def _no_skill(link: SkillLink, brought: set[str]) -> str | None:
    """Why a link to make would point to nothing. None when its skill is there, or is one of
    the folders the same change or Undo has `brought`."""
    if link.take or link.skill in brought or os.path.isdir(link.skill):
        return None
    return f"{link.skill} is not there"


class Engine:
    def __init__(
        self,
        store: ChangeStore,
        run: Runner,
        on_write: Callable[[str, str | None], None] | None = None,
        *,
        roots: Roots | None = None,
        keychain_run: keychain.Runner | None = None,
    ) -> None:
        self.store = store
        self.run = run
        self.on_write = on_write or (lambda path, sha: None)
        # The home folder and the folders a change may write in; None checks nothing.
        self.roots = roots
        # Runs the Keychain's `security`; None is the real one (the demo has a stand-in).
        self.keychain_run = keychain_run
        # Called as each step of an Apply or Undo is done: (change id, steps done, all steps,
        # the index in the change's steps of the one just done; None for Undo's last count).
        # The page shows "Applying 2 of 5" from it, and the tray the row of that step; it runs
        # in the worker thread.
        self.on_progress: Callable[[str, int, int, int | None], None] = (
            lambda change_id, done, total, step: None
        )
        self.changes: dict[str, Change] = {}
        for record in store.load():
            try:
                change = _from_record(record)
            except (KeyError, ValueError):
                continue
            self.changes[change.id] = change
            if change.state is ChangeState.APPLYING:
                self._interrupted(change)

    # Preview -----------------------------------------------------------------------------

    def preview(self, action: str, steps: list[Step]) -> Change:
        """Read each target, fill in the before state and a masked diff. Writes nothing.

        Several steps may edit one file (research R2 of feature 002), but never the same entry
        or an entry inside another one. A target that cannot be read (no access, a folder in
        place of a file) refuses the change, so the page shows why instead of an error.
        """
        try:
            return self._preview(action, steps)
        except OSError as error:
            place = error.filename or "a file this change reads"
            raise ChangeRefusedError(f"Kitden could not read {place}.") from None

    def _preview(self, action: str, steps: list[Step]) -> Change:
        if not steps:
            raise ChangeRefusedError("Nothing to change.")
        for step in steps:
            if step.cwd:  # Apply must not follow a link changed after the review
                step.cwd = os.path.realpath(step.cwd)
        if self.roots is not None:
            self._check_places(steps, *self.roots())
        self._preview_copies([s for s in steps if s.copy is not None])
        self._preview_removals([s for s in steps if s.removal is not None])
        self._preview_links(steps)
        self._preview_keychain(action, steps)
        targets: list[tuple[str, tuple]] = []
        for step in steps:
            edit = step.edit
            if edit is None:
                continue
            edit.path = os.path.realpath(edit.path)
            key = tuple(edit.key)
            for path, other in targets:
                if path == edit.path and (other[: len(key)] == key or key[: len(other)] == other):
                    raise ChangeRefusedError(f"{edit.path} would be edited twice in one change")
            targets.append((edit.path, key))
            data = _read(edit.path)
            if data is not None and os.stat(edit.path).st_nlink > 1:
                raise ChangeRefusedError(f"{edit.path} has a hard link; it is not changed")
            try:
                edit.before = _value(edit, data)
            except (UnrecognizedFormatError, UnicodeDecodeError) as error:
                raise ChangeRefusedError(f"{edit.path}: {error}") from None
            # A new value of a secret changes only the Keychain; the reference stays.
            same = same_value(edit.before, edit.after) and not step.keychain
            if same or (edit.after is PRESENT and edit.before is not ABSENT):
                raise NothingToChangeError(edit.path, step.client)
            if edit.after is PRESENT and step.mechanism != CLIENT_CLI:
                raise ChangeRefusedError(
                    "only a client command can write an entry in its own shape"
                )
            edit.before_hash = _sha(data)
            edit.masked_diff = masked_diff(edit)
            # Apply also adds the file's format version where it has none: the preview says so.
            text = (data or b"").decode()
            if _with_version(edit, text) != text:
                edit.masked_diff += f'\nversion\n+"version": {edit.version}'
        change = Change(action=action, steps=steps)
        self.changes[change.id] = change
        return change

    def check(self, steps: list[Step]) -> None:
        """Preview the steps and forget them: raises as `preview` does. Writes nothing. The
        preview tray asks this before a change joins it."""
        change = self.preview("check", steps)
        del self.changes[change.id]

    def _check_places(self, steps: list[Step], home: Path, roots: list[Path]) -> None:
        """Refuse the change when a step writes, or runs a command, outside the roots."""
        stops = _stops(home, roots)
        for step in steps:
            written = [writable(p, home, roots) for p in _places(step)]
            ran = not step.cwd or _allowed(Path(step.cwd), roots, stops, folder=True)
            if not all(written) or not ran:
                raise ChangeRefusedError(OUTSIDE)

    def _security(self) -> keychain.Runner:
        """The stand-in when one was given, else the real `security`."""
        return self.keychain_run or keychain.run_security

    def _preview_keychain(self, action: str, steps: list[Step]) -> None:
        """Refuse a secret too long for the Keychain, with the next step that fits the action,
        and read whether each item is there already: Undo deletes only new ones."""
        then = TOO_LONG_THEN.get(action, keychain.SHORTER)
        try:
            for step in steps:
                for item in step.keychain:
                    if item.key == SIGN_IN_KEY:
                        instead = keychain.IN_A_HEADER.format(server=item.server)
                    else:
                        instead = then
                    keychain.check_size(item.server, item.key, item.value, instead)
                    item.existed = keychain.read(item.ref, run=self._security()) is not None
        except KeychainError as error:
            raise ChangeRefusedError(str(error)) from None

    def _preview_copies(self, steps: list[Step]) -> None:
        """Read each source folder; a target that already exists refuses the change."""
        seen: set[str] = set()
        for step in steps:
            copy = step.copy
            assert copy is not None
            copy.source = os.path.realpath(copy.source)
            if os.path.lexists(copy.target):
                raise ChangeRefusedError(f"{copy.target} already exists; nothing is copied")
            # Apply must not follow a link changed after the review.
            copy.target = os.path.realpath(copy.target)
            if copy.target in seen:
                raise ChangeRefusedError(f"{copy.target} would be written twice in one change")
            seen.add(copy.target)
            # Only a Kit skill's add names its files before the preview: the ones its source
            # check read. Apply checks the source against the same hash.
            checked = copy.content_hash
            try:
                files = list_files(copy.source)
                copy.content_hash = digest(copy.source)
            except (CopyRefusedError, OSError) as error:
                raise ChangeRefusedError(f"{step.name}: {error}") from None
            if checked is not None and copy.content_hash != checked:
                raise ChangeRefusedError(f"{copy.source} changed since its source was checked")
            if not files:
                raise ChangeRefusedError(f"{copy.source} holds no files")
            copy.masked_diff = "\n".join(f"+{f}" for f in files)

    def _preview_removals(self, steps: list[Step]) -> None:
        """Read each folder to remove. Only a real folder of regular files is removed."""
        seen: set[str] = set()
        for step in steps:
            removal = step.removal
            assert removal is not None
            if os.path.islink(removal.path):
                raise ChangeRefusedError(
                    f"{removal.path} is a link; Kitden removes only real folders"
                )
            removal.path = os.path.realpath(removal.path)
            if not os.path.isdir(removal.path):
                raise ChangeRefusedError(f"{removal.path} is not a folder")
            if removal.path in seen:
                raise ChangeRefusedError(f"{removal.path} would be removed twice in one change")
            seen.add(removal.path)
            try:
                files = list_files(removal.path)
                removal.content_hash = digest(removal.path)
            except (CopyRefusedError, OSError) as error:
                raise ChangeRefusedError(f"{step.name}: {error}") from None
            removal.masked_diff = "\n".join(f"-{f}" for f in files)

    def _preview_links(self, steps: list[Step]) -> None:
        """Read each link's skill, folder and settings. One that is already as wanted is fine:
        Apply still puts the settings and the `.gitignore` right."""
        links = [s.link for s in steps if s.link is not None]
        brought = {s.copy.target for s in steps if s.copy is not None}
        for link in links:
            if reason := refusal(link) or _no_skill(link, brought):
                raise ChangeRefusedError(f"{reason}; nothing is changed")
        for link, diff in zip(links, previews(links), strict=True):
            link.masked_diff = diff

    def cancel(self, change_id: str) -> Change:
        """Cancel a previewed change. The secrets typed for it go: Keychain values are cleared,
        and new entries keep only what `redact` lets through."""
        change = self.changes[change_id]
        change.move_to(ChangeState.CANCELLED)
        self._forget_typed(change)
        return change

    def _forget_typed(self, change: Change) -> None:
        """For a change that will never be applied: clear its Keychain values and keep only
        what `redact` lets through of its new entries."""
        self._forget_secrets(change)
        for step in change.steps:
            if step.edit is not None:
                shown, hid = redact(step.edit.after)
                step.edit.after = shown if hid else step.edit.after

    # Apply -------------------------------------------------------------------------------

    def _stale(self, step: Step, data: bytes | None) -> str | None:
        edit = step.edit
        assert edit is not None
        if edit.check == "file":
            ok = _sha(data) == edit.before_hash
        else:
            try:
                ok = same_value(_value(edit, data), edit.before)
            except (UnrecognizedFormatError, UnicodeDecodeError):
                ok = False
        return None if ok else f"{edit.path} changed since preview; review the change again"

    def _write(self, path: str, data: bytes | None) -> None:
        if data is None:
            Path(path).unlink(missing_ok=True)
        else:
            write_atomic(path, data)
        self.on_write(path, _sha(data))

    def _apply_step(self, step: Step, data: bytes | None) -> bytes | None:
        """Make the edit. Returns the exact bytes expected afterwards, when we know them."""
        edit = step.edit
        assert edit is not None
        if step.mechanism == CLIENT_CLI:
            result = self.run(step.command or [], step.cwd)
            if result.returncode != 0:
                shown = " ".join((step.command or [])[:3])
                raise _ClientRefusedError(step.client, f"`{shown}` failed: {result.output}")
            self.on_write(edit.path, _sha(_read(edit.path)))
            return None
        new = _edited(edit, _with_version(edit, (data or b"").decode()), edit.after)
        self._write(edit.path, new.encode())
        return new.encode()

    def _put_entry_back(self, step: Step) -> None:
        """After an inverse command, set the entry back as it was before the change.

        Installing a removed plugin again turns it on; one that was off is set off again, so
        Undo leaves the file as it was. Only the entry is written.
        """
        edit = step.edit
        assert edit is not None
        data = _read(edit.path)
        now = _value(edit, data)
        if edit.before is ABSENT or now is ABSENT or same_value(now, edit.before):
            return
        text = EDITORS[edit.fmt].set_value((data or b"").decode(), edit.key, edit.before)
        self._write(edit.path, text.encode())

    def _verify(self, step: Step, expected: Any, exact: bytes | None = None) -> None:
        data = _read(step.file_edit.path)
        if not _matches(step, _value(step.file_edit, data), expected):
            raise _ApplyError(f"{step.file_edit.path}: the entry did not read back as expected")
        if exact is not None and data != exact:
            raise _ApplyError(
                f"{step.file_edit.path}: other parts of the file changed during the write"
            )

    def apply(self, change_id: str) -> Change:
        change = self.changes[change_id]
        try:
            return self._apply(change)
        finally:
            self._forget_secrets(change)  # the values are needed only until Apply ends

    def stale_reason(self, change_id: str) -> str | None:
        """Why Apply would stop as stale now, or None. Reads the targets and changes nothing;
        only a previewed change is checked."""
        change = self.changes[change_id]
        if change.state is not ChangeState.PREVIEWED:
            return None
        current = {s.edit.path: _read(s.edit.path) for s in change.steps if s.edit is not None}
        return self._first_stale(change, current)

    def _first_stale(self, change: Change, current: dict[str, bytes | None]) -> str | None:
        """The first file, folder to copy or folder to remove that changed since the preview, or
        link that can no longer be made or taken. `current` holds each file's bytes as read now."""
        for step in change.steps:
            if step.edit is not None and (reason := self._stale(step, current[step.edit.path])):
                return reason
        for step in change.steps:
            if step.copy is not None and (reason := self._stale_copy(step)):
                return reason
        for step in change.steps:
            if step.removal is not None and (reason := self._stale_removal(step)):
                return reason
        brought = {s.copy.target for s in change.steps if s.copy is not None}
        for step in change.steps:
            link = step.link
            if link is not None and (reason := refusal(link) or _no_skill(link, brought)):
                return f"{reason}; review the change again"
        return None

    def _apply(self, change: Change) -> Change:
        if change.state is not ChangeState.PREVIEWED:
            change.move_to(ChangeState.APPLYING)  # raises: only a previewed change applies
        file_steps = [s for s in change.steps if s.edit is not None]
        copy_steps = [s for s in change.steps if s.copy is not None]
        removal_steps = [s for s in change.steps if s.removal is not None]
        link_steps = [s for s in change.steps if s.link is not None]
        link_steps.sort(key=lambda s: s.skill_link.take)  # all makes, then all takes
        current = {step.file_edit.path: _read(step.file_edit.path) for step in file_steps}
        reason = self._first_stale(change, current)
        if reason:
            change.move_to(ChangeState.STALE)
            change.error = reason
            self._forget_typed(change)
            self._log(change)
            return change

        self._back_up(change, current)
        self.store.prune()
        change.move_to(ChangeState.APPLYING)
        change.applied_order = 1 + max((c.applied_order for c in self.changes.values()), default=0)
        # Saved before the first change, so a crash leaves a record that says so at the next
        # start, next to the backups. Without it nothing is written.
        try:
            self.store.save(change.id, _record(change))
        except OSError:
            change.state = ChangeState.PREVIEWED
            raise ChangeRefusedError(
                "Kitden could not save the change's record, so nothing was changed."
            ) from None
        tick = self._counter(change)
        ran: list[Step] = []
        copied: list[Step] = []
        removed: list[Step] = []
        moved: list[SkillLink] = []
        stored: list[KeychainItem] = []
        at: Step | None = None  # the step being made or checked
        try:
            # The Keychain first: the settings file then names items that are there.
            for step in change.steps:
                at = step
                self._store_secrets(step, stored)
            for step in copy_steps:
                at = step
                self._apply_copy(step, copied)
                tick(step)
            for step in removal_steps:
                at = step
                self._apply_removal(change.id, step, removed)
                tick(step)
            # Steps on one file run in order, each on the result of the one before.
            working = dict(current)
            expected: dict[str, bytes | None] = {}
            written: set[str] = set()
            for step in file_steps:
                at = step
                path = step.file_edit.path
                fresh = _read(path)
                if fresh != working[path]:
                    # The client wrote the file during Apply (Claude Code rewrites its file
                    # often). Kitden goes on from those bytes only if the entry is still as
                    # previewed; a file Kitden has not written yet is restored to them.
                    if path not in written:
                        current[path] = fresh
                        self._back_up(change, current)
                    if reason := self._stale(step, fresh):
                        raise _ApplyError(reason)
                    working[path] = fresh
                written.add(path)
                ran.append(step)  # first: a command that fails halfway is taken back too
                result = self._apply_step(step, working[path])
                working[path] = result if result is not None else _read(path)
                expected[path] = result
                tick(step)
            for step in file_steps:
                at = step
                self._verify(step, step.file_edit.after, expected[step.file_edit.path])
            # Links last: an edit refuses a file that changed since its preview, and a link
            # may change the local settings.
            for step in link_steps:
                at = step
                path = step.skill_link.settings
                if path not in current:
                    current[path] = _read(path)
                    self._back_up(change, current)
            for step in link_steps:
                at = step
                link = step.skill_link
                if reason := refusal(link):
                    raise _ApplyError(f"{reason}.")
                if linked(link) == link.take:
                    moved.append(link)  # first: one that fails halfway is taken back too
                self._move(link)
                tick(step)
            for step in link_steps:
                at = step
                if reason := wrong(step.skill_link):
                    raise _ApplyError(f"{reason}.")
        except Exception as error:  # noqa: BLE001 - any error must be taken back
            lost = self._roll_back(current, ran, copied, removed, moved, stored)
            try:
                self._mark_secret(change, file_steps)
            except Exception:  # noqa: BLE001 - when unsure, the backups count as secret
                change.holds_secret = True
            change.move_to(ChangeState.RESTORED)
            change.failed_step = (
                next(i for i, s in enumerate(change.steps) if s is at) if at else None
            )
            said = str(error) or type(error).__name__
            if isinstance(error, OSError) and error.filename and error.strerror:
                # The file the step writes, not the temporary one beside it.
                where = at.edit.path if at is not None and at.edit is not None else error.filename
                said = f"Kitden could not change {where}: {error.strerror}."
            change.error = f"{said} {' '.join(lost) if lost else PUT_BACK}"
            client = getattr(error, "client", None)
            if client:
                change.refused_by = client
            self._finish(change)
            return change

        for step in file_steps:
            step.file_edit.after_hash = _sha(_read(step.file_edit.path))
        self._mark_secret(change, file_steps)
        change.move_to(ChangeState.VERIFIED)
        self._finish(change)
        return change

    def _back_up(self, change: Change, current: dict[str, bytes | None]) -> None:
        """Save each file's bytes as the change's backup. Undo restores an edited file from it;
        a link's settings are in it only once `current` holds them."""
        saved = self.store.backup(change.id, current)
        for step in change.steps:
            if step.edit is not None:
                copy = saved[step.edit.path]
                step.edit.backup_path = str(copy) if copy else None
            if step.link is not None:
                copy = saved.get(step.link.settings)
                step.link.backup_path = str(copy) if copy else None

    def _move(self, link: SkillLink) -> None:
        """Make or take a link; `refusal` was asked just before. Tells `on_write` when the
        settings file changed."""
        before = _read(link.settings)
        try:
            move(link)
        finally:
            after = _read(link.settings)
            if after != before:
                self.on_write(link.settings, _sha(after))

    def _roll_back(
        self,
        current: dict[str, bytes | None],
        ran: list[Step],
        copied: list[Step],
        removed: list[Step],
        moved: list[SkillLink],
        stored: list[KeychainItem],
    ) -> list[str]:
        """Take back what a failed Apply did. Returns a sentence for each thing that could not
        be put back; a failure of one action never stops the others."""
        lost: list[str] = []
        for link in reversed(moved):
            if link.take and linked(link):
                continue  # it was not taken: a person's own link stays
            try:
                back = reverse(link)
                if reason := refusal(back):
                    raise _ApplyError(reason)
                self._move(back)
            except Exception:  # noqa: BLE001
                lost.append(f"{link.path} is not as it was before.")
        # A step with an inverse command is taken back by that command (an install leaves
        # more than the file behind); then every other file gets its original bytes.
        by_command = _command_paths(ran)
        for step in reversed(ran):
            if _by_command(step):
                try:
                    lost += self._run_back(step, by_command)
                except Exception:  # noqa: BLE001
                    lost.append(f"{step.name} could not be set as it was in {step.file_edit.path}.")
        for path, data in current.items():
            if path in by_command:
                continue
            # A write that fails is named by the check at the end.
            with contextlib.suppress(Exception):
                if _read(path) != data:
                    self._write(path, data)
        # A removed folder comes back from its backup. What a removal that stopped halfway
        # left is part of that backup, so it goes first.
        for step in reversed(removed):
            if not self._put_folder_back(step.folder_removal):
                lost.append(
                    f"{step.name} could not be put back; its backup is in "
                    f"{step.folder_removal.backup_path}."
                )
        for step in reversed(copied):
            try:
                remove_folder(step.folder_copy.target)
            except Exception:  # noqa: BLE001
                lost.append(f"{step.folder_copy.target} could not be removed.")
        store = secret_store_name()
        for item in reversed(stored):
            try:
                if item.old is not None:
                    keychain.store(item.server, item.key, item.old, run=self._security())
                else:
                    keychain.delete(item.ref, run=self._security())
            except Exception:  # noqa: BLE001
                lost.append(f"{item.server}/{item.key} in your {store} was not put back.")
        # Say "restored" only for files that read back as they were.
        for path in current:
            if not self._as_before(path, current[path], ran, by_command):
                lost.append(f"{path} is not as it was before.")
        return lost

    def _run_back(self, step: Step, by_command: set[str]) -> list[str]:
        """Run a step's inverse command after a failed Apply; what could not be put back.
        An entry that is still as before needs no command: the step may have failed first."""
        edit = step.edit
        assert edit is not None
        with contextlib.suppress(Exception):
            if same_value(_value(edit, _read(edit.path)), edit.before):
                return []
        if self.run(step.undo, step.cwd).returncode != 0:
            return [f"`{_shown(step.undo)}` failed; {step.name} was not put back."]
        if edit.path in by_command:
            self._put_entry_back(step)
        return []

    @staticmethod
    def _as_before(path: str, data: bytes | None, ran: list[Step], by_command: set[str]) -> bool:
        """The file reads back as before the Apply: the same bytes, or for a file only inverse
        commands take back, each entry as before."""
        try:
            now = _read(path)
            if path not in by_command:
                return now == data
            return all(
                same_value(_value(s.file_edit, now), s.file_edit.before)
                for s in ran
                if s.file_edit.path == path
            )
        except Exception:  # noqa: BLE001
            return False

    def _mark_secret(self, change: Change, file_steps: list[Step]) -> None:
        """Once every backup exists: whether a backup, or an entry the record keeps (an old
        or a new value), holds a secret."""
        change.holds_secret = self.store.backup_holds_secret(change.id) or any(
            holds_secret(s.file_edit.before) or holds_secret(s.file_edit.after) for s in file_steps
        )

    def _store_secrets(self, step: Step, stored: list[KeychainItem]) -> None:
        """Write the step's secrets to the Keychain; `store` reads it back. The value there
        before is read first, so a failed Apply can put it back."""
        for item in step.keychain:
            item.old = keychain.read(item.ref, run=self._security())
            item.existed = item.old is not None
            stored.append(item)  # before the write: one that fails halfway is taken back
            keychain.store(item.server, item.key, item.value, run=self._security())

    @staticmethod
    def _forget_secrets(change: Change) -> None:
        """Clear the values held in memory."""
        for step in change.steps:
            for item in step.keychain:
                item.value = ""
                item.old = None

    def _stale_copy(self, step: Step) -> str | None:
        copy = step.copy
        assert copy is not None
        if os.path.lexists(copy.target):
            return f"{copy.target} appeared since preview; review the change again"
        same = _same_folder(copy.source, copy.content_hash)
        return None if same else f"{copy.source} changed since preview; review the change again"

    def _apply_copy(self, step: Step, copied: list[Step]) -> None:
        """Copy the folder, then read the copy back: it must hash like the source.

        The step joins `copied`, what a failed change takes back, only once the folder is the
        one Kitden made: a folder that appeared before the copy is refused and left alone.
        """
        copy = step.copy
        assert copy is not None
        copy_folder(copy.source, copy.target)
        copied.append(step)
        if digest(copy.target) != copy.content_hash:
            raise _ApplyError(f"{copy.target}: the copy did not read back like the source")

    def _stale_removal(self, step: Step) -> str | None:
        removal = step.removal
        assert removal is not None
        if not os.path.lexists(removal.path):
            return f"{removal.path} is gone since preview; review the change again"
        same = _same_folder(removal.path, removal.content_hash)
        return None if same else f"{removal.path} changed since preview; review the change again"

    def _apply_removal(self, change_id: str, step: Step, removed: list[Step]) -> None:
        """Copy the folder into the change's backup folder, then remove it.

        The step joins `removed`, what a failed change puts back, once the backup is made.
        """
        removal = step.removal
        assert removal is not None
        removal.backup_path = str(self.store.backup_folder(change_id, removal.path))
        if digest(removal.backup_path) != removal.content_hash:
            raise _ApplyError(f"{removal.path}: the backup did not read back like the folder")
        removed.append(step)
        remove_folder(removal.path)
        if os.path.lexists(removal.path):
            raise _ApplyError(f"{removal.path}: the folder is still there after removing it")

    def _put_folder_back(self, removal: FolderRemoval) -> bool:
        """Copy a removed folder back from its backup after a failed Apply. False when it
        could not be put back."""
        try:
            if os.path.islink(removal.path):
                return False  # not what the removal left
            if os.path.lexists(removal.path):
                if digest(removal.path) == removal.content_hash:
                    return True
                remove_folder(removal.path)
            assert removal.backup_path is not None
            copy_folder(removal.backup_path, removal.path)
            return digest(removal.path) == removal.content_hash
        except (CopyRefusedError, OSError):
            return False

    def _counter(self, change: Change) -> Callable[[Step], None]:
        """A function that counts one more step done and tells `on_progress` which one."""
        done = 0
        total = len(change.steps)
        # By identity: two steps may be equal as values.
        index = {id(step): i for i, step in enumerate(change.steps)}

        def tick(step: Step) -> None:
            nonlocal done
            done = min(done + 1, total)
            self.on_progress(change.id, done, total, index.get(id(step)))

        return tick

    # Undo --------------------------------------------------------------------------------

    def undo(self, change_id: str) -> Change:
        """Put back what the change wrote. A blocked Undo can be tried again: what is back
        already is skipped."""
        change = self.changes[change_id]
        if change.state not in (ChangeState.VERIFIED, ChangeState.UNDO_BLOCKED):
            change.move_to(ChangeState.UNDONE)  # raises: only an applied change can be undone
        by_command = _command_paths(change.steps)
        by_path: dict[str, list[Step]] = {}  # files that get planned bytes, after any command
        for step in change.steps:
            if step.edit is not None and step.edit.path not in by_command:
                by_path.setdefault(step.edit.path, []).append(step)
        plans: dict[str, bytes | None] = {}
        for path, steps in by_path.items():
            data = _read(path)
            if self._changed_again(change, steps, data):
                return self._blocked(
                    change,
                    f"{path} was changed again by a later change that is still applied; undo "
                    "that one first, so nothing was changed",
                )
            if _back_already(steps, data):
                continue  # a blocked Undo put it back before
            first = steps[0].file_edit
            if _sha(data) == first.after_hash:
                plans[path] = Path(first.backup_path).read_bytes() if first.backup_path else None
                continue
            restored = _undo_entries(steps, data)
            if restored is None:
                return self._blocked(
                    change,
                    f"{path} changed after the change was applied; undo would overwrite that, "
                    "so nothing was changed",
                )
            plans[path] = restored

        copies = [s for s in change.steps if s.copy is not None]
        for step in copies:
            copy = step.copy
            assert copy is not None
            if not os.path.lexists(copy.target):
                continue  # already gone; nothing to remove
            if not _same_folder(copy.target, copy.content_hash):
                return self._blocked(
                    change,
                    f"{copy.target} changed after the change was applied; undo would delete "
                    "that, so nothing was changed",
                )

        removals = [s for s in change.steps if s.removal is not None]
        removals = [
            s
            for s in removals
            if not _same_folder(s.folder_removal.path, s.folder_removal.content_hash)
        ]
        for step in removals:
            removal = step.removal
            assert removal is not None
            if os.path.lexists(removal.path):
                reason = f"{removal.path} is back; undo would overwrite it, so nothing was changed"
            elif not removal.backup_path or not os.path.isdir(removal.backup_path):
                reason = f"the backup of {removal.path} is gone, so nothing was changed"
            else:
                continue
            return self._blocked(change, reason)

        # The links go back from what the disk holds now, never from a backup. A skill copied
        # before Kitden made links may have one since: it goes with the copy.
        link_steps = [s for s in change.steps if s.link is not None]
        links = {s.skill_link.path: reverse(s.skill_link) for s in link_steps}
        for step in copies:
            link = link_of(step.folder_copy.target) if step.folder_copy.project else None
            if link is not None and linked(link):
                links.setdefault(link.path, reverse(link))
        # A person's own link where Kitden's would go back stays, and never stops the rest.
        links = {
            path: link
            for path, link in links.items()
            if link.take or not linked(link) or ours(link)
        }
        brought = {s.removal.path for s in change.steps if s.removal is not None}
        for link in links.values():
            try:
                reason = (refusal(link) or _no_skill(link, brought)) if wrong(link) else None
            except OSError:
                reason = f"{link.path} cannot be read"
            if reason:
                return self._blocked(change, f"{reason}, so nothing was changed")

        # The Keychain is checked first: if it cannot be reached, nothing else changes. The
        # items the change created are deleted last, once the files read back as before, so a
        # blocked Undo leaves no setting naming a deleted item. An item the change only updated
        # keeps its new value: the old one is recorded nowhere.
        items = [i for s in change.steps for i in s.keychain]
        created = [i for i in items if not i.existed]
        try:
            for item in created:
                keychain.read(item.ref, run=self._security())
        except keychain.Unreadable as error:
            return self._blocked(change, f"{str(error).removesuffix('.')}; nothing was changed.")
        except KeychainError:
            return self._blocked(
                change, f"Kitden could not reach the {secret_store_name()}; nothing was changed."
            )
        store = secret_store_name()
        kept = [
            f"{i.server}/{i.key} in your {store} keeps the new value." for i in items if i.existed
        ]

        tick = self._counter(change)
        for step in reversed(copies):
            remove_folder(step.folder_copy.target)
            tick(step)
        for step in reversed(removals):
            removal = step.folder_removal
            assert removal.backup_path is not None
            copy_folder(removal.backup_path, removal.path)
            tick(step)
        # Inverse commands, last step first. An entry already gone needs no command. A file
        # that also has direct edits gets its planned bytes afterwards.
        for step in reversed(change.steps):
            if step.edit is None or not _by_command(step):
                continue
            if same_value(_value(step.edit, _read(step.edit.path)), step.edit.before):
                continue  # gone already, or put back by a blocked Undo
            result = self.run(step.undo, step.cwd)
            if result.returncode != 0:
                return self._blocked(change, f"`{_shown(step.undo)}` failed: {result.output}")
            if step.edit.path in by_command:
                try:
                    self._put_entry_back(step)
                except (OSError, RefusedWriteError, UnicodeDecodeError, UnrecognizedFormatError):
                    return self._blocked(
                        change,
                        f"{step.name} is back, but {step.edit.path} could not be set as it was "
                        "before. Check it by hand.",
                    )
            self.on_write(step.edit.path, _sha(_read(step.edit.path)))
            tick(step)
        # A command puts an entry back where the client likes, often at the end. When the file
        # then holds exactly what its backup holds, the backup's own bytes go back, in its order.
        for path in by_command:
            first = next(s.file_edit for s in change.steps if s.edit and s.edit.path == path)
            now = _read(path)
            if first.backup_path and os.path.exists(first.backup_path):
                old = Path(first.backup_path).read_bytes()
                if now != old and _same_content(first.fmt, now, old):
                    self._write(path, old)
        for path, data in plans.items():
            self._write(path, data)
        # After the files: old bytes may lack the folder's string, or hold one no link needs. So
        # each link runs, also one already as wanted. All makes, then all takes.
        for link in sorted(links.values(), key=lambda link: link.take):
            try:
                if reason := refusal(link):
                    if wrong(link):
                        return self._blocked(change, f"{reason}. Try Undo again after that.")
                    continue
                self._move(link)
            except (OSError, RefusedWriteError, UnicodeDecodeError, UnrecognizedFormatError):
                return self._blocked(
                    change, f"{link.path} could not be set as it was before. Try Undo again."
                )
        for step in link_steps:
            tick(step)
        for step in change.steps:
            if step.edit and not same_value(
                _value(step.edit, _read(step.edit.path)), step.edit.before
            ):
                raise RuntimeError(f"{step.edit.path}: undo did not read back as expected")
            if step.copy and os.path.lexists(step.copy.target):
                raise RuntimeError(f"{step.copy.target}: undo did not remove the copy")
            if step.removal and digest(step.removal.path) != step.removal.content_hash:
                raise RuntimeError(f"{step.removal.path}: undo did not copy the folder back")
        for link in links.values():
            if reason := wrong(link):
                raise RuntimeError(f"{reason}: undo did not set the link as it was")
        for item in reversed(created):
            try:
                keychain.delete(item.ref, run=self._security())
            except KeychainError:
                kept.append(f"{item.server}/{item.key} stays in your {store}.")
        self.on_progress(change.id, len(change.steps), len(change.steps), None)
        change.move_to(ChangeState.UNDONE)
        change.error = " ".join(kept) or None  # a refusal from an earlier try is over
        self._finish(change)
        return change

    def _changed_again(self, change: Change, steps: list[Step], data: bytes | None) -> bool:
        """Whether a later change that is still applied changed these entries again: they no
        longer read as this change left them, and a change applied after this one edits one of
        them (or a part of one). Its Undo goes first; this one would undo or keep the wrong
        value. An older change never blocks it."""
        try:
            if all(same_value(_value(s.file_edit, data), s.file_edit.after) for s in steps):
                return False
        except (UnrecognizedFormatError, UnicodeDecodeError):
            return False  # the other checks refuse it
        keys = [(s.file_edit.path, s.file_edit.key) for s in steps]
        applied = (ChangeState.VERIFIED, ChangeState.UNDO_BLOCKED)
        return any(
            other.edit.path == path and _overlap(other.edit.key, key)
            for later in self.changes.values()
            if later is not change and later.state in applied and _after(later, change)
            for other in later.steps
            if other.edit is not None
            for path, key in keys
        )

    def _interrupted(self, change: Change) -> None:
        """A record still Applying: Kitden stopped in the middle of that Apply. Nothing is put
        back on its own; the change says so, with the files to compare with their backups."""
        places = [s.edit.path for s in change.steps if s.edit is not None]
        places += [s.copy.target for s in change.steps if s.copy is not None]
        places += [s.removal.path for s in change.steps if s.removal is not None]
        for step in change.steps:
            if step.link is not None:
                places += [step.link.path, step.link.settings]
        items = [f"{i.server}/{i.key}" for s in change.steps for i in s.keychain]
        if items:
            places.append(f"the {secret_store_name()} items {', '.join(items)}")
        listed = ", ".join(dict.fromkeys(places)) or "the setup"
        change.holds_secret = change.holds_secret or self.store.backup_holds_secret(change.id)
        change.move_to(ChangeState.RESTORED)
        change.error = (
            "Kitden stopped during Apply, so this change was not checked. "
            f"Compare {listed} with the backups by hand."
        )
        self._finish(change)

    def _blocked(self, change: Change, reason: str) -> Change:
        """Undo stops here, with the reason."""
        change.move_to(ChangeState.UNDO_BLOCKED)
        change.error = reason
        self._finish(change)
        return change

    # Records -----------------------------------------------------------------------------

    def _log(self, change: Change) -> None:
        self.store.log(
            {
                "id": change.id,
                "time": datetime.now(UTC).isoformat(timespec="seconds"),
                "action": change.action,
                "state": str(change.state),
                "error": change.error,
                "holds_secret": change.holds_secret,
                "target": change.target,
                "rows": change.rows,
                "request": change.request,
                "steps": [
                    {
                        "client": s.client,
                        "scope": str(s.scope),
                        "name": s.name,
                        "path": step_path(s),
                        "mechanism": s.mechanism,
                        "reaches": step_readers(s),
                        "keeps": s.removal.keeps if s.removal else None,
                        "restart_note": s.restart_note,
                        "before_hash": s.edit.before_hash if s.edit else None,
                        "after_hash": s.edit.after_hash if s.edit else None,
                        "keychain": _keychain_record(s.keychain),
                    }
                    for s in change.steps
                ],
            }
        )

    def _finish(self, change: Change) -> None:
        self.store.save(change.id, _record(change))
        self._log(change)
