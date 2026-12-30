"""The folder that gives a project's skills to Claude Code sessions in its worktrees.

`<project>/.claude/kitden-shared` holds a link for each such skill and a `.gitignore` that hides
the folder from git. The project's local settings name the folder in
`permissions.additionalDirectories`. One rule: the `.gitignore` and that string are there exactly
while the folder holds a link. It is decided from the disk each time, never from a backup.
"""

import json
import os
from dataclasses import dataclass, replace
from pathlib import Path

from kitden.changes.atomic import write_atomic
from kitden.changes.copy_folder import FINDER_FILE
from kitden.changes.json_splice import (
    ABSENT,
    UnrecognizedFormatError,
    delete_value,
    get_value,
    set_value,
)
from kitden.model import SkillLink

KEY = ("permissions", "additionalDirectories")
IGNORE = b"*\n"


def link_of(skill_folder: str) -> SkillLink | None:
    """The link of a skill in a project's `.claude/skills`; None for any other path. Reads only
    the path, not the disk."""
    path = Path(skill_folder)
    if path.parts[-3:-1] != (".claude", "skills"):
        return None
    return SkillLink(str(path.parents[2]), path.name)


def reverse(link: SkillLink) -> SkillLink:
    """The step back: take what was made, or make what was taken."""
    return replace(link, take=not link.take, backup_path=None, masked_diff="")


def linked(link: SkillLink) -> bool:
    """Whether a link is at the link's path."""
    return os.path.islink(link.path)


def listed(project: str) -> bool:
    """Whether the local settings name the shared folder. False when they cannot be read."""
    link = SkillLink(project, "")
    try:
        return link.folder in _directories(_read(link.settings))
    except (OSError, ValueError):
        return False


def refusal(link: SkillLink) -> str | None:
    """Why Kitden cannot make, or take, this link now. None when it can."""
    if os.path.realpath(link.project) != link.project:
        return f"{link.project} is not the project's real path"
    skills = Path(link.project, ".claude/skills")
    for folder in (skills.parent, skills, *_folders(link)):
        if folder.is_symlink():
            return f"{folder} is a link"
    settings = Path(link.settings)
    if settings.is_symlink():
        return f"{settings} is a link"
    try:
        if settings.is_file() and settings.stat().st_nlink > 1:
            return f"{settings} has a hard link"
        _directories(_read(link.settings))
    except OSError:
        return f"{settings} cannot be read"
    except ValueError as error:
        return f"{settings} cannot be edited: {error}"
    if link.take:
        return None
    try:
        if os.path.lexists(link.folder) and not _is_our_ignore(_ignore(link)):
            return f"{link.folder} was not made by Kitden"
    except OSError:
        return f"{_ignore(link)} cannot be read"
    for folder in _folders(link):
        if os.path.lexists(folder) and not os.path.isdir(folder):
            return f"{folder} is not a folder"
    if os.path.lexists(link.path) and not _is_ours(link):
        return f"{link.path} was not made by Kitden"
    return None


def move(link: SkillLink) -> None:
    """Make or take the link, then hold the one rule. A second call changes nothing.
    Settings that cannot be edited raise before anything changes."""
    _directories(_read(link.settings))
    if link.take:
        if _is_ours(link):
            os.unlink(link.path)
    else:
        os.makedirs(os.path.dirname(link.path), exist_ok=True)
        _put_ignore(link)  # before the link, so git never lists it
        if not linked(link):
            os.symlink(_target(link), link.path)
    if _links(link):
        _put_ignore(link)
        _write_settings(link, wanted=True)
    else:
        _write_settings(link, wanted=False)
        _remove_folder(link)


def wrong(link: SkillLink) -> str | None:
    """Why the disk is not as `move` leaves it. None when it is."""
    if link.take and _is_ours(link):
        return f"{link.path} is still there"
    if not link.take and not _is_ours(link):
        return f"{link.path} is not there"
    if _links(link):
        if not os.path.lexists(_ignore(link)):
            return f"{_ignore(link)} is not there"
        if not listed(link.project):
            return f"{link.settings} does not name {link.folder}"
        return None
    if listed(link.project):
        return f"{link.settings} still names {link.folder}"
    if os.path.lexists(link.folder) and not _holds_other_files(link):
        return f"{link.folder} is still there"
    return None


@dataclass
class _Disk:
    """What one project's shared folder and settings hold, for a preview."""

    links: set[str]
    ignore: bool
    listed: bool


def previews(links: list[SkillLink]) -> list[str]:
    """The diff of each link, in the order given. Makes run first, then takes, on a pretend copy
    of the disk, so only the step that really moves the string or the `.gitignore` names it."""
    disks: dict[str, _Disk] = {}
    diffs = [""] * len(links)
    for index, link in sorted(enumerate(links), key=lambda item: item[1].take):
        disk = disks.get(link.project)
        if disk is None:
            ignore = os.path.lexists(_ignore(link))
            disk = _Disk(_links(link), ignore, listed(link.project))
        after = _after(disk, link)
        diffs[index] = _diff(link, disk, after)
        disks[link.project] = after
    return diffs


def _after(disk: _Disk, link: SkillLink) -> _Disk:
    """The pretend disk once `move` has run."""
    if not link.take:
        names = disk.links | {link.name}
    elif linked(link) and not _is_ours(link):
        names = disk.links  # a person's link stays
    else:
        names = disk.links - {link.name}
    ignore = bool(names) or (disk.ignore and _holds_other_files(link))
    return _Disk(names, ignore, listed=bool(names))


def _diff(link: SkillLink, before: _Disk, after: _Disk) -> str:
    base = os.path.dirname(link.settings)
    lines = []
    if before.links != after.links:
        path = os.path.relpath(link.path, base)
        lines.append(f"{'-' if link.take else '+'}{path} -> {_target(link)}")
    if before.ignore != after.ignore:
        path = os.path.relpath(_ignore(link), base)
        lines.append(f"{'+' if after.ignore else '-'}{path}")
    if before.listed != after.listed:
        lines.append(" > ".join((os.path.basename(link.settings), *KEY)))
        string = json.dumps(link.folder, ensure_ascii=False)
        lines.append(f"{'+' if after.listed else '-'}{string}")
    return "\n".join(lines)


def _target(link: SkillLink) -> str:
    return f"../../../skills/{link.name}"


def _is_ours(link: SkillLink) -> bool:
    """Whether the link at the path is the one Kitden makes."""
    return linked(link) and os.readlink(link.path) == _target(link)


def _ignore(link: SkillLink) -> Path:
    return Path(link.folder, ".gitignore")


def _is_our_ignore(path: Path) -> bool:
    return path.is_file() and not path.is_symlink() and path.read_bytes() == IGNORE


def _put_ignore(link: SkillLink) -> None:
    if not os.path.lexists(_ignore(link)):
        write_atomic(_ignore(link), IGNORE)


def _folders(link: SkillLink) -> tuple[Path, Path, Path]:
    """The three folders Kitden makes, the outer one first."""
    root = Path(link.folder)
    return root, root / ".claude", root / ".claude/skills"


def _inside(folder: Path) -> list[Path]:
    return list(folder.iterdir()) if folder.is_dir() else []


def _links(link: SkillLink) -> set[str]:
    """The names of every link in the shared folder, also of one whose skill is gone."""
    return {path.name for path in _inside(_folders(link)[2]) if path.is_symlink()}


def _is_finder_file(path: Path) -> bool:
    return path.name == FINDER_FILE and path.is_file() and not path.is_symlink()


def _holds_other_files(link: SkillLink) -> bool:
    """Whether the shared folder holds something Kitden did not put there, besides links to
    skills and Finder's files."""
    folders = _folders(link)
    for folder in folders:
        for path in _inside(folder):
            if path.is_symlink():
                known = folder == folders[2]
            elif path.is_dir():
                known = path in folders
            else:
                known = _is_finder_file(path) or (path == _ignore(link) and _is_our_ignore(path))
            if not known:
                return True
    return False


def _remove_folder(link: SkillLink) -> None:
    """Remove the shared folder, unless it holds a person's file: then all of it stays."""
    if _holds_other_files(link):
        return
    folders = [folder for folder in _folders(link) if folder.is_dir()]
    for folder in folders:
        for path in _inside(folder):
            if not path.is_dir():  # Finder's files and the .gitignore
                path.unlink()
    for folder in reversed(folders):
        folder.rmdir()


def _read(path: str) -> str:
    """The file's text, with its line ends as they are; empty when there is no file."""
    try:
        return Path(path).read_bytes().decode()
    except FileNotFoundError:
        return ""


def _directories(text: str) -> list:
    """The list under KEY. Raises UnrecognizedFormatError when Kitden cannot edit it."""
    permissions = get_value(text, KEY[:1])
    if permissions is ABSENT:
        return []
    if not isinstance(permissions, dict):
        raise UnrecognizedFormatError(f"{KEY[0]} is not an object")
    found = permissions.get(KEY[1], [])
    if not isinstance(found, list):
        raise UnrecognizedFormatError(f"{'.'.join(KEY)} is not a list")
    return found


def _write_settings(link: SkillLink, wanted: bool) -> None:
    """Put the folder's string in the local settings or take it out. Writes only a change."""
    text = _read(link.settings)
    old = _directories(text)
    if (link.folder in old) == wanted:
        return
    left = [item for item in old if item != link.folder]
    if wanted:
        text = set_value(text, KEY, [*old, link.folder])
    elif left:
        text = set_value(text, KEY, left)
    else:
        # What is left empty goes too: it means the same as none.
        text = delete_value(text, KEY)
        if get_value(text, KEY[:1]) == {}:
            text = delete_value(text, KEY[:1])
        if get_value(text, ()) == {}:
            os.unlink(link.settings)
            return
    write_atomic(link.settings, text.encode())
