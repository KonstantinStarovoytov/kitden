"""A Kit: a small file, kitden-kit.json, that lists public references to share.

Three separate parts, all pure (no disk, no network, no clock):

- `parse_kit` reads the original file text and returns a checked `Kit`, or raises `KitError`
  with a message that names a field or a row number and never repeats a value from the file.
- `export_kit` writes the exact file text for references the caller already trusts.
- `compare_kit` turns a `Kit` and plain facts about the chosen local place into rows.
"""

import contextlib
import json
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, ClassVar, Literal

from kitden.names import NAME
from kitden.views.words import KIT_REASON, KIT_STATUS

VERSION = 1
MAX_BYTES = 64 * 1024
MAX_ITEMS = 50
MAX_PATH = 512
MAX_PATH_PARTS = 12
COMMIT = re.compile(r"[0-9a-f]{40}")
# One part of a dotted registry publisher, such as "io" or "some-user".
LABEL = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?")


class KitError(ValueError):
    """The file, or the export, breaks a rule. The message is safe to show."""


@dataclass(frozen=True)
class KitSkill:
    kind: ClassVar[str] = "skill"
    name: str
    repo: str
    commit: str
    path: str


@dataclass(frozen=True)
class KitPlugin:
    kind: ClassVar[str] = "plugin"
    name: str
    repo: str


@dataclass(frozen=True)
class KitServer:
    kind: ClassVar[str] = "mcp"
    registry: str


KitItem = KitSkill | KitPlugin | KitServer
# The fields of each kind, in the order the file writes them.
FIELDS: dict[str, tuple[str, ...]] = {
    "skill": ("kind", "name", "repo", "commit", "path"),
    "plugin": ("kind", "name", "repo"),
    "mcp": ("kind", "registry"),
}


@dataclass(frozen=True)
class Kit:
    """A checked version 1 Kit."""

    items: tuple[KitItem, ...]


# --- Strict parse ---------------------------------------------------------------------------


class _Pairs(list):
    """A JSON object as its key and value pairs, kept until its keys are checked."""

    repeat: bool = False


def _pairs(pairs: list[tuple[str, Any]]) -> _Pairs:
    obj = _Pairs(pairs)
    obj.repeat = len({key for key, _ in pairs}) != len(pairs)
    return obj


def _no_constant(_: str) -> Any:
    raise ValueError("NaN and Infinity are not JSON")


def _has_repeat(value: Any) -> bool:
    """True if any object in `value`, at any depth, repeats a key. No recursion."""
    stack = [value]
    while stack:
        item = stack.pop()
        if isinstance(item, _Pairs):
            if item.repeat:
                return True
            stack.extend(v for _, v in item)
        elif isinstance(item, list):
            stack.extend(item)
    return False


def _check_repeats(top: Any) -> None:
    """Refuse a repeated key anywhere, before any other check, naming the row when there is one."""
    if isinstance(top, _Pairs) and top.repeat:
        raise KitError("The top level repeats a field.")
    if isinstance(top, _Pairs):
        for key, value in top:
            if key == "items" and isinstance(value, list) and not isinstance(value, _Pairs):
                for n, row in enumerate(value, 1):
                    if _has_repeat(row):
                        raise KitError(f"Row {n} repeats a field.")
    if _has_repeat(top):
        raise KitError("The file repeats a field.")


def _decode(original: bytes | str) -> str:
    """The text of the file, after its size in bytes and its UTF-8 are checked."""
    if isinstance(original, str):
        if len(original) > MAX_BYTES:
            raise KitError("The file is larger than 64 KiB.")
        raw = None
        with contextlib.suppress(UnicodeEncodeError):
            raw = original.encode("utf-8")
    else:
        raw = original
    if raw is not None and len(raw) > MAX_BYTES:
        raise KitError("The file is larger than 64 KiB.")
    text = None
    if raw is not None:
        with contextlib.suppress(UnicodeDecodeError):
            text = raw.decode("utf-8")
    # Raised here, outside the error: a decode error holds the whole input.
    if text is None:
        raise KitError("The file is not valid UTF-8.")
    return text


def _name_ok(value: str) -> bool:
    # Narrower than NAME: no trailing dot, so a name is also a safe folder name.
    return bool(NAME.fullmatch(value)) and not value.endswith(".")


def _repo_ok(value: str) -> bool:
    parts = value.split("/")
    return len(parts) == 2 and all(_name_ok(part) for part in parts)


def _registry_ok(value: str) -> bool:
    parts = value.split("/")
    if len(parts) != 2 or not _name_ok(parts[1]):
        return False
    labels = parts[0].split(".")
    return len(labels) >= 2 and _name_ok(parts[0]) and all(LABEL.fullmatch(x) for x in labels)


def _path_ok(value: str) -> bool:
    if value == ".":
        return True
    if len(value) > MAX_PATH:
        return False
    parts = value.split("/")
    return len(parts) <= MAX_PATH_PARTS and all(_part_ok(part) for part in parts)


def _part_ok(part: str) -> bool:
    # One leading dot is allowed (.claude/skills/x), but never the part .git.
    return len(part) <= 100 and part.lower() != ".git" and _name_ok(part.removeprefix("."))


CHECKS = {
    "name": _name_ok,
    "repo": _repo_ok,
    "commit": lambda value: bool(COMMIT.fullmatch(value)),
    "path": _path_ok,
    "registry": _registry_ok,
}


def _text(row: dict[str, Any], key: str, n: int) -> str:
    value = row[key]
    if not isinstance(value, str):
        raise KitError(f"Row {n}: {key} must be text.")
    if not value.strip():
        raise KitError(f"Row {n}: {key} is blank.")
    if not CHECKS[key](value):
        if key == "commit":
            raise KitError(f"Row {n}: commit must be a full 40-character lowercase commit id.")
        raise KitError(f"Row {n}: {key} is not valid.")
    return value


def _item(value: Any, n: int) -> KitItem:
    if not isinstance(value, _Pairs):
        raise KitError(f"Row {n} must be an object.")
    row = dict(value)
    kind = row.get("kind")
    if not isinstance(kind, str) or kind not in FIELDS:
        raise KitError(f"Row {n}: kind must be skill, plugin or mcp.")
    if set(row) != set(FIELDS[kind]):
        raise KitError(f"Row {n} must have exactly the fields {_listed(FIELDS[kind])}.")
    values = [_text(row, key, n) for key in FIELDS[kind][1:]]
    if kind == "skill":
        return KitSkill(*values)
    if kind == "plugin":
        return KitPlugin(*values)
    return KitServer(*values)


def _listed(keys: tuple[str, ...]) -> str:
    return ", ".join(keys[:-1]) + " and " + keys[-1]


def _identity(item: KitItem) -> tuple[str, ...]:
    """What makes two rows the same reference. Case does not count."""
    if isinstance(item, KitSkill):
        return ("skill", item.name.lower())
    if isinstance(item, KitPlugin):
        return ("plugin", item.repo.lower(), item.name.lower())
    return ("mcp", item.registry.lower())


def _check_unique(items: Sequence[KitItem]) -> None:
    seen: dict[tuple[str, ...], int] = {}
    for n, item in enumerate(items, 1):
        first = seen.setdefault(_identity(item), n)
        if first != n:
            raise KitError(f"Row {n} repeats the {_kind_word(item)} in row {first}.")


def _kind_word(item: KitItem) -> str:
    return {"skill": "skill", "plugin": "plugin", "mcp": "server"}[item.kind]


_NOT_READ = object()


def parse_kit(original: bytes | str) -> Kit:
    """Check the original file text, as bytes or as text, and return the Kit it lists."""
    text = _decode(original)
    top: Any = _NOT_READ
    with contextlib.suppress(ValueError, RecursionError):
        top = json.loads(text, object_pairs_hook=_pairs, parse_constant=_no_constant)
    # Raised here, outside the error: a JSON error holds the whole input.
    if top is _NOT_READ:
        raise KitError("The file is not valid JSON.")
    _check_repeats(top)
    if not isinstance(top, _Pairs):
        raise KitError("The file must be one JSON object.")
    doc = dict(top)
    if set(doc) != {"version", "items"}:
        raise KitError("The top level must have exactly version and items.")
    version = doc["version"]
    if type(version) is not int or version != VERSION:
        raise KitError("version must be the number 1.")
    rows = doc["items"]
    if not isinstance(rows, list) or isinstance(rows, _Pairs) or not 1 <= len(rows) <= MAX_ITEMS:
        raise KitError(f"items must be a list of 1 to {MAX_ITEMS} entries.")
    items = tuple(_item(row, n) for n, row in enumerate(rows, 1))
    _check_unique(items)
    return Kit(items)


# --- Export ---------------------------------------------------------------------------------


def _row(item: KitItem) -> dict[str, str]:
    """Only the allowed fields, read one by one from the candidate."""
    if isinstance(item, KitSkill):
        return {
            "kind": "skill",
            "name": item.name,
            "repo": item.repo,
            "commit": item.commit,
            "path": item.path,
        }
    if isinstance(item, KitPlugin):
        return {"kind": "plugin", "name": item.name, "repo": item.repo}
    return {"kind": "mcp", "registry": item.registry}


def _typed(item: object) -> bool:
    """A skill, plugin or server reference whose every field is text."""
    if not isinstance(item, (KitSkill, KitPlugin, KitServer)):
        return False
    return all(isinstance(getattr(item, key), str) for key in FIELDS[item.kind][1:])


def _order(row: dict[str, str]) -> tuple:
    rank = list(FIELDS).index(row["kind"])
    return (rank, *(row[key].lower() for key in FIELDS[row["kind"]]), *row.values())


def export_kit(items: Iterable[KitItem]) -> str:
    """The exact kitden-kit.json text for these trusted references: skills, then plugins, then
    servers, each by name, so the same choice always gives the same bytes. The text must pass
    `parse_kit`, so a bad or repeated reference is refused."""
    chosen = list(items)
    if not all(_typed(item) for item in chosen):
        raise KitError("An item to share is not valid.")
    rows = sorted((_row(item) for item in chosen), key=_order)
    if not rows:
        raise KitError("Choose at least one item to share.")
    text = json.dumps({"version": VERSION, "items": rows}, indent=2, ensure_ascii=True) + "\n"
    parse_kit(text)
    return text


# --- Comparison -----------------------------------------------------------------------------

Check = Literal["same", "different", "unknown"]


@dataclass(frozen=True)
class LocalSkill:
    """One local skill with a Kit row's name, in the chosen place. `source` compares its proven
    public source with the row's repo, commit and path; `content` compares its files with the
    row's pinned snapshot."""

    readable: bool
    enabled: bool
    source: Check
    content: Check


@dataclass(frozen=True)
class LocalScope:
    """Plain facts about the chosen project and client. `skills` maps a skill name to every local
    copy with that name (case does not count). `complete` is False when part of the place could
    not be read. `unavailable` is a reason the place cannot be compared at all. `needs_sign_in`
    holds registry ids known to need sign-in. `unread_twins` holds lower-case names with one copy
    here and maybe another same-name folder Kitden could not read.

    For adding a skill later: `target` is the folder an added skill would go to, `readers` the
    clients found here that read that folder, and `readers_known` False when Kitden cannot tell
    whether another client reads it too. `taken` holds every skill name any reader has here, on
    or off, in lower case; None when part of a reader's place could not be read. `refusal` is
    why the client's add would refuse the target (an untrusted Codex project), in its words."""

    skills: Mapping[str, Sequence[LocalSkill]]
    complete: bool = True
    unavailable: str | None = None
    needs_sign_in: frozenset[str] = field(default_factory=frozenset)
    unread_twins: frozenset[str] = field(default_factory=frozenset)
    target: str | None = None
    readers: tuple[str, ...] = ()
    readers_known: bool = False
    taken: frozenset[str] | None = None
    refusal: str | None = None


@dataclass(frozen=True)
class KitRow:
    """One Kit row as the page shows it. `can_proceed` is True only for a missing skill: it may
    be added later, after its source is checked."""

    ordinal: int
    name: str
    kind: str
    key: str  # the KIT_STATUS key of `status`: the page tells the states apart by it
    status: str
    reason: str
    can_proceed: bool = False


def _skill_status(item: KitSkill, scope: LocalScope) -> tuple[str, str]:
    """(status key, reason key) for a skill row, in the order of the plan's table."""
    want = item.name.lower()
    copies = [c for name, found in scope.skills.items() if name.lower() == want for c in found]
    if not copies:
        return ("missing", "missing") if scope.complete else ("unsure", "incomplete")
    if len(copies) > 1:
        return "copies", "copies"
    if want in scope.unread_twins:
        return "unsure", "incomplete"
    (local,) = copies
    if not local.readable:
        return "unsure", "unread"
    if not local.enabled:
        return "off", "off"
    if local.source == "different":
        return "source", "source"
    if local.content == "different":
        # Local edits only when the copy is proven to come from this very public reference.
        return ("edits", "edits") if local.source == "same" else ("unsure", "differs")
    if local.content == "same":
        return ("here", "here") if local.source == "same" else ("same", "same")
    return "unsure", "unchecked"


def _compare_one(n: int, item: KitItem, scope: LocalScope) -> KitRow:
    name = item.registry if isinstance(item, KitServer) else item.name
    if scope.unavailable is not None:
        return KitRow(
            n, name, item.kind, "unavailable", KIT_STATUS["unavailable"], scope.unavailable
        )
    if isinstance(item, KitPlugin):
        return KitRow(n, name, item.kind, "review", KIT_STATUS["review"], KIT_REASON["review"])
    if isinstance(item, KitServer):
        sign_in = {x.lower() for x in scope.needs_sign_in}
        reason = KIT_REASON["sign-in" if item.registry.lower() in sign_in else "access"]
        return KitRow(n, name, item.kind, "access", KIT_STATUS["access"], reason)
    status, reason = _skill_status(item, scope)
    return KitRow(
        n, name, item.kind, status, KIT_STATUS[status], KIT_REASON[reason], status == "missing"
    )


def compare_kit(kit: Kit, scope: LocalScope) -> list[KitRow]:
    """One row per Kit item, in file order, with nothing left out."""
    return [_compare_one(n, item, scope) for n, item in enumerate(kit.items, 1)]
