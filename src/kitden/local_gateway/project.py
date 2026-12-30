"""Finding the folder of a client session and the known projects whose rules apply there.

The gateway decides once, at start. The first place that names a folder wins: local servers
start there. The folder is then matched to the projects Kitden knows, which gives the chain of
projects whose rules apply, deepest first. An empty chain means the global set.
"""

import os
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlparse


def main_checkout(path: Path) -> Path:
    """A git worktree maps to its main checkout; any other folder to itself.

    A worktree's `.git` is a file: `gitdir: <main>/.git/worktrees/<name>`. Read it; no git command.
    """
    try:
        text = (path / ".git").read_text()
    except (OSError, ValueError):
        return path
    if not text.startswith("gitdir:"):
        return path
    # A relative gitdir is relative to the worktree; joining an absolute one keeps it as it is.
    gitdir = Path(os.path.normpath(path / text.removeprefix("gitdir:").strip()))
    if gitdir.parent.name == "worktrees" and gitdir.parent.parent.name == ".git":
        return gitdir.parent.parent.parent
    return path


# Where Claude Code makes its own worktrees: `<project>/.claude/worktrees/<name>`
# (checked 2026-11-30, https://code.claude.com/docs/en/worktrees).
CLAUDE_WORKTREES = (".claude", "worktrees")


# Answers kept while Kitden runs, each with the `stat` of the file it came from, so a file is
# read again only when it changed: folder -> (its `.git`, its project); project -> (its
# `.git/worktrees`, its Place).
_projects: dict[str, tuple[tuple[int, int] | None, str]] = {}
_places: dict[str, tuple[tuple[int, int] | None, "Place"]] = {}


def _seen(path: Path) -> tuple[int, int] | None:
    try:
        found = path.stat()
    except OSError:
        return None
    return found.st_mtime_ns, found.st_size


def chat_project(folder: str) -> str:
    """The project a folder belongs to: a git worktree's main checkout, else the folder itself.
    The project picker folds a worktree by it, and Context counts a chat in it as the project's.
    A worktree whose folder is gone cannot be read: one in Claude Code's own place,
    `<project>/.claude/worktrees/<name>`, belongs to that project. A subfolder belongs to no one
    else. Kept per folder while its `.git` stays the same, so `.git` is read once."""
    seen = _seen(Path(folder) / ".git")
    kept = _projects.get(folder)
    if kept is not None and kept[0] == seen:
        return kept[1]
    path = Path(folder)
    main = main_checkout(path)
    if main != path or path.exists():
        answer = str(main)
    elif len(path.parts) > 3 and path.parts[-3:-1] == CLAUDE_WORKTREES:
        answer = str(path.parent.parent.parent)
    else:
        answer = folder
    _projects[folder] = (seen, answer)
    return answer


def belongs_to(folder: object, project: str) -> bool:
    """The folder is the project's own or one of its worktrees (`chat_project`)."""
    return isinstance(folder, str) and (folder == project or chat_project(folder) == project)


@dataclass(frozen=True)
class Place:
    """Where a project's chats can be: its folder and its worktrees, as git lists them in its
    `.git/worktrees`. A raw search of a log looks for these folders, and for the start of one in
    Claude Code's place; which folder belongs is `belongs_to`'s answer."""

    project: str
    worktrees: frozenset[str] = frozenset()

    def holds(self, folder: object) -> bool:
        return belongs_to(folder, self.project)

    def searched(self) -> tuple[tuple[str, bool], ...]:
        """Each folder to look for and whether it is whole (False: the start of a folder)."""
        whole = [(f, True) for f in (self.project, *sorted(self.worktrees))]
        return (*whole, (f"{self.project}/{'/'.join(CLAUDE_WORKTREES)}/", False))


def place_of(project: str) -> Place:
    """The project's Place; git's list is read again only when its folder changed."""
    listed = Path(project) / ".git" / "worktrees"
    seen = _seen(listed)
    kept = _places.get(project)
    if kept is not None and kept[0] == seen:
        return kept[1]
    trees = set()
    try:
        names = os.listdir(listed)
    except OSError:
        names = []
    for name in names:
        try:
            text = (listed / name / "gitdir").read_text().strip()
        except (OSError, ValueError):
            continue
        # A relative path is relative to git's folder of the worktree; joining an absolute one
        # keeps it as it is.
        trees.add(os.path.dirname(os.path.normpath(os.path.join(listed / name, text))))
    place = Place(project, frozenset(trees))
    _places[project] = (seen, place)
    return place


def worktree_skills(project: str) -> list[set[str]]:
    """The names in `.claude/skills` of each worktree of the project that has that folder. One
    whose folder is gone, or that has none of its own, is left out: Claude Code reads the main
    folder's skills there. Empty when one of them cannot be read: then nothing is known."""
    found = []
    for tree in place_of(project).worktrees:
        try:
            found.append(set(os.listdir(Path(tree, ".claude/skills"))))
        except (FileNotFoundError, NotADirectoryError):
            continue
        except OSError:
            return []
    return found


def _real(path: str | Path) -> Path:
    return Path(os.path.realpath(path))


def _worktree_main(folder: Path, stops: tuple[Path, ...]) -> Path:
    """The main checkout when `folder` is in a git worktree, otherwise `folder` itself.

    Walks up to the first folder that holds a `.git`, never into the home folder or `/`.
    """
    for parent in (folder, *folder.parents):
        if parent in stops:
            break
        if (parent / ".git").exists():
            main = main_checkout(parent)
            return folder if main == parent else main
    return folder


def _file_uri_path(uri: str) -> str | None:
    parsed = urlparse(uri)
    return unquote(parsed.path) if parsed.scheme == "file" else None


def _candidates(
    env: Mapping[str, str], roots: list[str], cwd: Path, stops: tuple[Path, ...]
) -> Iterator[str | None]:
    # Facts below were checked on 2026-10-21.
    # Claude Code passes CLAUDE_PROJECT_DIR to stdio servers (in a Desktop worktree session it is
    # the main checkout).
    yield env.get("CLAUDE_PROJECT_DIR")
    # Claude Code answers MCP roots with file:// URIs; Cursor IDE with the window's folders.
    yield _file_uri_path(roots[0]) if roots else None
    # Cursor IDE sets WORKSPACE_FOLDER_PATHS (undocumented), comma-joined.
    yield (env.get("WORKSPACE_FOLDER_PATHS") or "").split(",")[0].strip()
    # Codex sends no roots and clears the env: it starts the server in the session folder (a
    # project, a worktree or a per-chat folder). Cursor starts user-level servers in the home
    # folder, so the home folder says nothing.
    yield None if _real(cwd) in stops else str(cwd)


def session_folder(env: Mapping[str, str], roots: list[str], cwd: Path, home: Path) -> str | None:
    """The first folder the session names, as it names it, or None when none does.

    No worktree mapping and no matching: a local server starts in this folder.
    """
    stops = (_real(home), Path("/"))
    return next((c for c in _candidates(env, roots, cwd, stops) if c), None)


def project_chain(folder: str | None, home: Path, known: list[str]) -> list[str]:
    """The known projects (paths from `known`) whose rules apply in `folder`, deepest first.

    First the known projects that are the folder or contain it, then, when the folder is in a
    git worktree, the ones that are its main checkout or contain it; each one once. Paths are
    compared by their real path; the answer has the `known` strings as given. The home folder
    and `/` match only themselves: they must not claim the folders under them (a Codex chat
    folder is one). The gateway and the page both use this, so they agree.
    """
    if folder is None:
        return []
    return _chain(_real(folder), (_real(home), Path("/")), {k: _real(k) for k in known})


def project_chains(home: Path, known: list[str]) -> dict[str, list[str]]:
    """Each known project's `project_chain`, reading each real path once: a page answer that
    needs every chain then costs one read per project, not one per pair of projects."""
    real = {k: _real(k) for k in known}
    stops = (_real(home), Path("/"))
    return {k: _chain(real[k], stops, real) for k in known}


def _chain(start: Path, stops: tuple[Path, ...], real: dict[str, Path]) -> list[str]:
    """`project_chain` for the real folder `start`; `real` maps each known path to its real
    path."""

    def holding(place: Path) -> list[str]:
        ups = set(place.parents)  # read once: each `in place.parents` makes every parent again
        found = [k for k, r in real.items() if r == place or (r not in stops and r in ups)]
        return sorted(found, key=lambda k: len(real[k].parts), reverse=True)

    chain = holding(start)
    main = _real(_worktree_main(start, stops))
    if main != start:
        chain += [k for k in holding(main) if k not in chain]
    return chain
