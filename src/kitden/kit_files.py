"""A Kit with files: one JSON document that holds a version 1 Kit (or none) and the text files of
the person's own skills. The format is described in docs/kit-format.md.

All pure (no disk, no network, no clock). The file comes from other people, so every refusal is
a fixed sentence that names a field or a number and never repeats a value from the file. A file
without a `format` field is read by `kits.parse_kit`, exactly as before.
"""

import contextlib
import hashlib
import json
import os
import re
import unicodedata
from collections.abc import Sequence
from dataclasses import astuple, dataclass
from pathlib import PurePosixPath
from typing import Any, Literal

from kitden import kits
from kitden.clients.base import name_in_text
from kitden.kits import Kit, KitError, KitItem, KitRow, KitServer, KitSkill, LocalScope
from kitden.redact import likely_secret
from kitden.views.skills import KEY_LINE, PATH_UP, front_matter_text
from kitden.views.words import KIT_REASON, KIT_STATUS

FORMAT = "kitden-kit-with-files"
VERSION = 1
MAX_BYTES = 2 * 1024 * 1024
MAX_FILES = 100
MAX_NAME = 60
EXTENSIONS = frozenset({".md", ".markdown", ".txt", ".json", ".yaml", ".yml", ".csv"})
TOP = ("format", "version", "kit", "skills")
FILE_FIELDS = ("path", "size", "sha256", "text")
# Text-direction controls and marks (they can make a name read as another) and the byte order
# mark.
HIDDEN = frozenset([*range(0x202A, 0x202F), *range(0x2066, 0x206A), 0x200E, 0x200F, 0x061C, 0xFEFF])
# Control, line break, lone surrogate, private use and unassigned characters.
NOT_IN_NAME = ("Cc", "Zl", "Zp", "Cs", "Co", "Cn")
# Why a row may not leave this computer.
MAY_HOLD_SECRET = "May hold a secret"  # noqa: S105 - words, not a password
USES_OUTSIDE = "Uses files outside its folder"


@dataclass(frozen=True)
class PackageFile:
    path: str
    text: str
    size: int  # UTF-8 bytes of `text`
    sha256: str  # lower-case hex of those bytes


@dataclass(frozen=True)
class PackageSkill:
    name: str
    files: tuple[PackageFile, ...]


@dataclass(frozen=True)
class KitDocument:
    """What a Kit file holds: a version 1 Kit, skills with their files, or both."""

    kit: Kit | None
    skills: tuple[PackageSkill, ...] = ()
    name: str = ""

    def rows(self) -> int:
        return (len(self.kit.items) if self.kit else 0) + len(self.skills)

    @property
    def package(self) -> bool:
        return bool(self.skills)


Row = KitItem | PackageSkill


def rows_of(doc: KitDocument) -> tuple[Row, ...]:
    """Every row in the file's order: references, then skills with files. Row n is index n - 1."""
    return (*(doc.kit.items if doc.kit else ()), *doc.skills)


def identity(row: Row) -> tuple[str, ...]:
    """What makes two rows the same item: a skill is one, as a reference or as files."""
    return ("skill", row.name.lower()) if isinstance(row, PackageSkill) else kits._identity(row)


def row_name(row: Row) -> str:
    return row.registry if isinstance(row, KitServer) else row.name


# --- Small rules ----------------------------------------------------------------------------


def clean_name(text: str) -> str:
    return unicodedata.normalize("NFC", text.strip())


def _letter_or_digit(c: str) -> bool:
    category = unicodedata.category(c)
    return category[0] == "L" or category == "Nd"


def name_problem(text: str) -> str | None:
    """Why a Kit's name cannot be used: "control", "length" or "secret"; None when it can."""
    if any(unicodedata.category(c) in NOT_IN_NAME or ord(c) in HIDDEN for c in text):
        return "control"
    name = clean_name(text)
    if not 1 <= len(name) <= MAX_NAME or not any(_letter_or_digit(c) for c in name):
        return "length"
    return "secret" if likely_secret(name) else None


def package_file(path: str, text: str) -> PackageFile:
    raw = text.encode("utf-8", "surrogatepass")  # a lone surrogate is refused later, not here
    return PackageFile(path, text, len(raw), hashlib.sha256(raw).hexdigest())


def _plain(text: str) -> bool:
    """No NUL and no lone surrogate: text that is written to disk as it reads."""
    if "\0" in text:
        return False
    with contextlib.suppress(UnicodeEncodeError):
        text.encode()
        return True
    return False


def _lines(text: str) -> str:
    """Line ends as a file read from disk has them (`read_text` turns \\r\\n and \\r into \\n)."""
    return text.replace("\r\n", "\n").replace("\r", "\n")


def path_ok(path: str) -> bool:
    """A relative POSIX path of safe parts that ends in an allowed file type."""
    if not isinstance(path, str) or not path or len(path) > kits.MAX_PATH:
        return False
    parts = path.split("/")
    return (
        len(parts) <= kits.MAX_PATH_PARTS
        and all(kits._part_ok(part) for part in parts)
        and PurePosixPath(parts[-1]).suffix.lower() in EXTENSIONS
    )


def tree_problem(paths: Sequence[str]) -> str | None:
    """ "repeat": two paths, or two folders, that differ only in case (or not at all). "parent":
    a file that is also used as a folder. "skill-md": a top-level skill.md that is not SKILL.md."""
    if len(set(paths)) != len(paths):
        return "repeat"
    spelled: dict[str, str] = {}
    folders: set[str] = set()
    for path in paths:
        parts = path.split("/")
        for end in range(1, len(parts) + 1):
            prefix = "/".join(parts[:end])
            if spelled.setdefault(prefix.casefold(), prefix) != prefix:
                return "repeat"
            if end < len(parts):
                folders.add(prefix.casefold())
    if any(path.casefold() in folders for path in paths):
        return "parent"
    if any(p.split("/")[0].casefold() == "skill.md" and p != "SKILL.md" for p in paths):
        return "skill-md"
    return None


_DELIMITER = re.compile(r"^---$", re.M)


def header(text: str) -> str | None:
    """SKILL.md's front matter: the text between a first line that is exactly `---` and the next
    such line, line ends as on disk; None when there is none. A `---` inside a line, as in a
    quoted value, ends nothing."""
    text = _lines(text)
    if not text.startswith("---\n"):
        return None
    end = _DELIMITER.search(text, 4)
    return None if end is None else text[3 : end.start()]


def declared_name(skill_md_text: str) -> tuple[Literal["none", "one", "unclear"], str | None]:
    """The `name:` in SKILL.md's front matter (`header`). "unclear" when there are two, when it
    is blank, or when Kitden's two readers of it (`clients.base.skill_name` and `views.skills
    .front_matter`, with and without comments) would read it differently: they end the front
    matter at any `---`, so a header they would cut elsewhere is unclear too."""
    text = _lines(skill_md_text)
    head = header(text)
    cut = text.split("---", 2)
    if head is not None and (len(cut) != 3 or cut[0] or cut[1] != head):
        return "unclear", None
    if head is not None:
        keys = [m.group(1) for line in head.splitlines() if (m := KEY_LINE.match(line))]
        if max(keys.count("name"), len(re.findall(r"^name:", head, re.M))) > 1:
            return "unclear", None
    read = {
        name_in_text(text),
        front_matter_text(text).get("name"),
        front_matter_text(text, comments=True).get("name"),
    }
    if len(read) != 1:
        return "unclear", None
    (name,) = read
    if name is None:
        return "none", None
    # A name the other readers find where no header is, or a blank one.
    return ("one", name) if head is not None and name.strip() else ("unclear", None)


def skill_problem(skill: PackageSkill) -> str | None:
    """Why a skill cannot travel as files, as a key; None when it can."""
    paths = [f.path for f in skill.files]
    if not all(path_ok(path) for path in paths):
        return "path"
    if tree := tree_problem(paths):
        return tree
    if not all(isinstance(f.text, str) and _plain(f.text) for f in skill.files):
        return "text"
    for path in paths:
        parts = path.casefold().split("/")
        if ".claude-plugin" in parts or "skill.md" in parts[1:]:
            return "more"
    if "SKILL.md" not in paths:
        return "no-skill"
    (md,) = (f.text for f in skill.files if f.path == "SKILL.md")
    found, name = declared_name(md)
    if found == "unclear" or (found == "one" and name != skill.name):
        return "name"
    return None


# A path inside a named home folder: /Users/<name>/, /home/<name>/ or C:\Users\<name>\. It starts
# the text or follows a character that is no letter, digit, ".", "_", "-" or "/" (or "file://").
# A placeholder name (<you>, {user}, $USER, *) is not a name.
_HOME_PATH = re.compile(
    r"""(?:(?<![\w.\-/])|(?<=file://))/(?:Users|home)/[^/\s"'<>{}$*]+/"""
    r"""|(?<![\w.\-/])[A-Za-z]:[\\/]Users[\\/][^/\\\s"'<>{}$*]+[\\/]"""
)


def uses_outside(skill: PackageSkill) -> bool:
    """A text, of any size, names a file outside the skill's folder, the plugin root or a path in
    a named home folder. Pure: the sender and the receiver read the same texts the same way."""
    root = "/skill"
    for f in skill.files:
        if "PLUGIN_ROOT" in f.text or _HOME_PATH.search(f.text):
            return True
        base = os.path.join(root, os.path.dirname(f.path))
        for token in PATH_UP.findall(f.text) if "../" in f.text else ():
            resolved = os.path.normpath(os.path.join(base, token))
            if resolved != root and not resolved.startswith(root + "/"):
                return True
    return False


def row_problem(row: Row) -> str | None:
    """Why a row may not leave this computer; None when it may. The secret check is a guess, on
    each field of a reference, and on a skill's name and each file's path and text (a `.json`
    file key by key)."""
    if not isinstance(row, PackageSkill):
        return MAY_HOLD_SECRET if any(likely_secret(value) for value in astuple(row)) else None
    if likely_secret(row.name) or any(
        likely_secret(f.path) or likely_secret(f.text, f.path.lower().endswith(".json"))
        for f in row.files
    ):
        return MAY_HOLD_SECRET
    return USES_OUTSIDE if uses_outside(row) else None


def files_digest(files: Sequence[PackageFile]) -> str:
    """`copy_folder.digest` of a folder that holds these files."""
    sha = hashlib.sha256()
    for f in sorted(files, key=lambda f: PurePosixPath(f.path)):
        sha.update(f.path.encode())
        sha.update(b"\0")
        sha.update(f.text.encode())
        sha.update(b"\0")
    return sha.hexdigest()


# checked 2026-12-15 (code.claude.com/docs/en/skills): Claude Code runs a skill's `hooks:` and
# its `!`command`` lines (also a ```! block) when the skill loads.
_HOOKS = re.compile(r"^[\"']?hooks[\"']?\s*:", re.M)
_COMMAND = re.compile(r"(?:^|\s)!`|^\s*```!", re.M)


def runs_commands(skill: PackageSkill) -> bool:
    """True when Claude Code may run a command from this skill once it is used: a guess from
    the text (a `hooks:` field in the header, a `!` command line)."""
    for f in skill.files:
        text = _lines(f.text)
        head = header(text) if f.path == "SKILL.md" else None
        if head is not None and _HOOKS.search(head):
            return True
        if PurePosixPath(f.path).suffix.lower() in (".md", ".markdown") and _COMMAND.search(text):
            return True
    return False


# --- Read -----------------------------------------------------------------------------------

_NOT_READ = object()


def _decode(original: bytes | str) -> str:
    """As `kits._decode`, with this format's size."""
    raw = None
    if isinstance(original, str):
        if len(original) > MAX_BYTES:
            raise KitError("The file is larger than 2 MiB.")
        with contextlib.suppress(UnicodeEncodeError):
            raw = original.encode("utf-8")
    else:
        raw = original
    if raw is not None and len(raw) > MAX_BYTES:
        raise KitError("The file is larger than 2 MiB.")
    text = None
    if raw is not None:
        with contextlib.suppress(UnicodeDecodeError):
            text = raw.decode("utf-8")
    # Raised here, outside the error: a decode error holds the whole input.
    if text is None:
        raise KitError("The file is not valid UTF-8.")
    return text


def _is_list(value: Any) -> bool:
    return isinstance(value, list) and not isinstance(value, kits._Pairs)


def _keys(value: Any) -> set[str] | None:
    return {key for key, _ in value} if isinstance(value, kits._Pairs) else None


def _depth(value: Any) -> int:
    deepest, stack = 0, [(value, 1)]
    while stack:
        item, depth = stack.pop()
        if isinstance(item, list):
            deepest = max(deepest, depth)
            stack.extend((v[1] if isinstance(item, kits._Pairs) else v, depth + 1) for v in item)
    return deepest


def _as_json(value: Any, depth: int, cut: bool) -> Any:
    """Checked pairs as plain dicts and lists. With `cut`, a list or object at depth 4 or more
    (inside a Kit row's field) becomes []: the Kit reader refuses it the same way."""
    if not isinstance(value, list):
        return value
    if cut and depth >= 4:
        return []
    if isinstance(value, kits._Pairs):
        return {key: _as_json(v, depth + 1, cut) for key, v in value}
    return [_as_json(v, depth + 1, cut) for v in value]


def _embedded_kit(value: Any) -> Kit:
    text = json.dumps(_as_json(value, 1, _depth(value) > 32), indent=2, ensure_ascii=True) + "\n"
    said = None
    try:
        return kits.parse_kit(text)
    except KitError as error:
        said = str(error)
    raise KitError(f"kit: {said}")  # outside the except: no earlier error rides along


def _check_repeats(top: kits._Pairs) -> None:
    if top.repeat:
        raise KitError("The file repeats a field.")
    for key, value in top:
        if key == "skills" and _is_list(value):
            for n, skill in enumerate(value, 1):
                if kits._has_repeat(skill):
                    raise KitError(f"Skill {n} repeats a field.")
    if kits._has_repeat(top):
        raise KitError("The file repeats a field.")


def _file(value: Any, n: int, m: int) -> PackageFile:
    at = f"Skill {n}, file {m}"
    if _keys(value) != set(FILE_FIELDS):
        raise KitError(f"{at} must have exactly the fields path, size, sha256 and text.")
    row = dict(value)
    path, size, sha, text = (row[key] for key in FILE_FIELDS)
    if not path_ok(path):
        raise KitError(f"{at}: path is not valid.")
    if type(size) is not int or not 0 <= size <= MAX_BYTES:
        raise KitError(f"{at}: size is not valid.")
    if not isinstance(text, str) or not _plain(text):
        raise KitError(f"{at}: text is not plain text.")
    made = package_file(path, text)
    if made.size != size:
        raise KitError(f"{at}: size does not match the text.")
    if made.sha256 != sha:
        raise KitError(f"{at}: sha256 does not match the text.")
    return made


# The words of `skill_problem`'s keys. "path" and "text" are refused earlier, file by file.
SKILL_WORDS = {
    "repeat": "Skill {} repeats a file path.",
    "parent": "Skill {} uses a file as a folder.",
    "skill-md": "Skill {} must have one SKILL.md, at its top.",
    "no-skill": "Skill {} must have one SKILL.md, at its top.",
    "more": "Skill {} holds more than one skill or a plugin.",
    "name": "Skill {}: SKILL.md names another skill.",
}


def _skills(rows: list[Any], taken: set[str]) -> tuple[PackageSkill, ...]:
    skills = []
    count = 0
    for n, value in enumerate(rows, 1):
        if _keys(value) != {"name", "files"}:
            raise KitError(f"Skill {n} must have exactly the fields name and files.")
        row = dict(value)
        name, files = row["name"], row["files"]
        if not isinstance(name, str) or not kits._name_ok(name):
            raise KitError(f"Skill {n}: name is not valid.")
        if name.lower() in taken:
            raise KitError(f"Skill {n} repeats a name in this file.")
        taken.add(name.lower())
        if not _is_list(files) or not 1 <= len(files) <= MAX_FILES:
            raise KitError(f"Skill {n}: files must be a list of 1 to {MAX_FILES} entries.")
        count += len(files)
        if count > MAX_FILES:
            raise KitError(f"The file holds more than {MAX_FILES} files.")
        skill = PackageSkill(name, tuple(_file(f, n, m) for m, f in enumerate(files, 1)))
        if problem := skill_problem(skill):
            raise KitError(SKILL_WORDS[problem].format(n))
        skills.append(skill)
    return tuple(skills)


def read_kit_document(original: bytes | str) -> KitDocument:
    """Check a Kit file, as bytes or text, and return what it holds. A file that is not a
    package (no top-level `format`) is read by `kits.parse_kit`, with its words."""
    text = _decode(original)
    top: Any = _NOT_READ
    with contextlib.suppress(ValueError, RecursionError):
        top = json.loads(text, object_pairs_hook=kits._pairs, parse_constant=kits._no_constant)
    # Raised here, outside the error: a JSON error holds the whole input.
    if top is _NOT_READ:
        raise KitError("The file is not valid JSON.")
    if "format" not in (_keys(top) or ()):
        return KitDocument(kits.parse_kit(original))  # not a package: read as before
    _check_repeats(top)
    doc = dict(top)
    if not isinstance(doc["format"], str) or doc["format"] != FORMAT:
        raise KitError("This file is not a Kit.")
    if set(doc) - {"name"} != set(TOP):
        raise KitError(
            "The top level must have format, version, kit and skills, and may have name."
        )
    name = doc.get("name", "")
    if "name" in doc and (not isinstance(name, str) or name_problem(name)):
        raise KitError("name is not valid.")
    if type(doc["version"]) is not int or doc["version"] != VERSION:
        raise KitError("version must be the number 1.")
    if doc["kit"] is not None and not isinstance(doc["kit"], kits._Pairs):
        raise KitError("kit must be a Kit or null.")
    kit = None if doc["kit"] is None else _embedded_kit(doc["kit"])
    rows = doc["skills"]
    if not _is_list(rows) or not 1 <= len(rows) <= kits.MAX_ITEMS:
        raise KitError(f"skills must be a list of 1 to {kits.MAX_ITEMS} entries.")
    if (len(kit.items) if kit else 0) + len(rows) > kits.MAX_ITEMS:
        raise KitError(f"The file holds more than {kits.MAX_ITEMS} items.")
    # A Kit skill row takes its name; a plugin or a server row does not.
    taken = {kits._identity(i)[1] for i in (kit.items if kit else ()) if isinstance(i, KitSkill)}
    return KitDocument(kit, _skills(rows, taken), clean_name(name))


# --- Write ----------------------------------------------------------------------------------


def _typed(skill: object) -> bool:
    return (
        isinstance(skill, PackageSkill)
        and isinstance(skill.name, str)
        and isinstance(skill.files, tuple)
        and all(
            isinstance(f, PackageFile)
            and all(isinstance(getattr(f, k), str) for k in ("path", "text", "sha256"))
            and type(f.size) is int
            for f in skill.files
        )
    )


def export_package(kit_text: str | None, skills: Sequence[PackageSkill], name: str = "") -> str:
    """The exact Kit-with-files text: `kit_text` is `kits.export_kit`'s text or None. Skills go
    by name and files by path, so the same choice always gives the same bytes. The text must
    pass `read_kit_document`, so a skill that cannot travel is refused."""
    kit = None
    if kit_text is not None:
        kits.parse_kit(kit_text)
        kit = json.loads(kit_text)
    if name and name_problem(name):
        raise KitError("name is not valid.")
    if not all(_typed(skill) for skill in skills):
        raise KitError("A skill to share is not valid.")
    doc: dict[str, Any] = {"format": FORMAT, "version": VERSION}
    if name:
        doc["name"] = clean_name(name)
    doc["kit"] = kit
    doc["skills"] = [
        {
            "name": skill.name,
            "files": [
                {"path": f.path, "size": f.size, "sha256": f.sha256, "text": f.text}
                for f in sorted(skill.files, key=lambda f: f.path)
            ],
        }
        for skill in sorted(skills, key=lambda s: (s.name.lower(), s.name))
    ]
    text = json.dumps(doc, indent=2, ensure_ascii=False) + "\n"
    read_kit_document(text)
    return text


# --- Comparison -----------------------------------------------------------------------------


def compare_files(skills: Sequence[PackageSkill], scope: LocalScope, first: int) -> list[KitRow]:
    """One row per file skill, numbered from `first`. A local copy with other files is the
    person's own and stays; only a missing skill may be added."""
    rows = []
    for n, skill in enumerate(skills, first):
        if scope.unavailable is not None:
            status = KIT_STATUS["unavailable"]
            rows.append(KitRow(n, skill.name, "skill", "unavailable", status, scope.unavailable))
            continue
        key, reason = kits._skill_status(KitSkill(skill.name, "", "", ""), scope)
        key, reason = {
            ("same", "same"): ("same", "files-same"),
            ("unsure", "differs"): ("yours", "yours"),
        }.get((key, reason), (key, reason))
        rows.append(
            KitRow(
                n, skill.name, "skill", key, KIT_STATUS[key], KIT_REASON[reason], key == "missing"
            )
        )
    return rows
