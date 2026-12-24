"""The skills catalog: skills inside the plugins on this computer, and the ones already in a
client's skills folder, so they can be copied to another client. Read only.

Where each client reads the user's skills (checked 2026-10-19: Claude Code 2.1.283, Codex CLI
0.163, Cursor 3.21): Claude Code ~/.claude/skills; Codex ~/.agents/skills and ~/.codex/skills;
Cursor ~/.cursor/skills and ~/.agents/skills, plus ~/.claude/skills and ~/.codex/skills when
Include Third-Party Plugins is on.

Inside a project the folders are the same, under the project folder (checked 2026-10-22):
Claude Code <project>/.claude/skills (code.claude.com/docs/en/skills); Codex
<project>/.agents/skills, up to the repository root (learn.chatgpt.com/docs/build-skills; the
docs do not say whether an untrusted project's skills load, so Kitden adds there only in a
trusted project); Cursor <project>/.cursor/skills and <project>/.agents/skills, plus
<project>/.claude/skills and <project>/.codex/skills "for compatibility" (cursor.com/docs/skills;
the docs name no switch for those, and Kitden keeps reading them only with Include Third-Party
Plugins on).
"""

import os
import re
from pathlib import Path

from kitden.changes.actions import folder_readers, place_refusal
from kitden.changes.copy_folder import CopyRefusedError, digest, list_files
from kitden.clients.base import ClientAdapter, found_columns, is_built_in
from kitden.model import CLIENT_WORDS, CLIENTS, Enabled, ItemKind, Scope
from kitden.views.catalog import catalog, category_name, held_count, listed_plugins, plugin_dir
from kitden.views.words import (
    CODEX_PROJECT,
    CURSOR_PROJECT,
    PROJECT_TRUST,
    SOURCE_BUILT_IN_CODEX,
)

NEEDS_PLUGIN = "This skill needs the rest of its plugin. Add the plugin instead."
# Why the Library's add panel cannot offer a plugin: no client found here can take it.
NO_CLIENT = "No client here can get {name}."
# Files the agent may run. Everything else is read as text or data.
SCRIPT_SUFFIXES = {
    ".sh",
    ".bash",
    ".zsh",
    ".fish",
    ".py",
    ".js",
    ".mjs",
    ".cjs",
    ".ts",
    ".rb",
    ".pl",
    ".ps1",
    ".command",
}
TEXT_LIMIT = 512 * 1024
# A path-like word that climbs out of its folder, such as ../../assets/logo.svg.
# A path that goes up a folder. It starts only where a path starts, so a long run of path
# characters is read once, not once per character (that took 8 s on a real Mac, 2026-10-20).
PATH_UP = re.compile(r"(?<![\w.${}~/-])[\w.${}~/-]*?\.\./[\w.${}~/-]*")
KEY_LINE = re.compile(r"^([A-Za-z][\w-]*):\s*(.*)$")
BLOCK_MARKS = {"|", ">", "|-", ">-", "|+", ">+"}
SHORT_LINE = re.compile(r"^\s+short-description:\s*(.*)$")
COMMENT = re.compile(r"\s#")  # a YAML comment starts at a `#` after a space
DOUBLE_QUOTED = re.compile(r'"((?:[^"\\]|\\.)*)"')
SINGLE_QUOTED = re.compile(r"'((?:[^']|'')*)'")
# What can end or escape inside a quoted value: a quote, and in double quotes a backslash.
QUOTE_ENDS = {'"': re.compile(r'[\\"]'), "'": re.compile("'")}
ESCAPE = re.compile(r"\\(x[0-9A-Fa-f]{2}|u[0-9A-Fa-f]{4}|U[0-9A-Fa-f]{8}|.)")
ESCAPES = {
    "0": "\0", "a": "\a", "b": "\b", "t": "\t", "n": "\n", "v": "\v", "f": "\f",
    "r": "\r", "e": "\x1b", " ": " ", '"': '"', "/": "/", "\\": "\\",
    "N": "\x85", "_": "\xa0", "L": "\u2028", "P": "\u2029",
}  # fmt: skip


def _escape(match: re.Match[str]) -> str:
    code = match.group(1)
    if len(code) > 1:  # \xNN, \uNNNN, \UNNNNNNNN
        number = int(code[1:], 16)
        if number > 0x10FFFF or 0xD800 <= number <= 0xDFFF:  # not text a page can send
            return match.group(0)
        return chr(number)
    return ESCAPES.get(code, match.group(0))  # an unknown escape stays as written


def _unquote(value: str) -> str:
    """A YAML quoted one-line value as its text; any other value as it is.

    Only a value that is one whole quoted string is unquoted. Double quotes use backslash
    escapes, single quotes only double the quote.
    """
    if match := DOUBLE_QUOTED.fullmatch(value):
        return ESCAPE.sub(_escape, match.group(1))
    if match := SINGLE_QUOTED.fullmatch(value):
        return match.group(1).replace("''", "'")
    return value


def front_matter(skill_md: Path, comments: bool = False) -> dict[str, str]:
    """The `key: value` lines between the `---` fences of SKILL.md, as plain text. With
    `comments`, a one-line value loses a comment after it (` # ...`), as YAML reads it; Context's
    estimates keep it (the chat comparison reads it so).

    A block value (`description: >` followed by indented lines) is joined into one line, and so
    is a quoted value that goes on over several lines.
    A quoted value is read as YAML reads it (`\\"` becomes `"`), so its length matches what a
    client sends.
    Lists and nested keys are skipped; only flat text is needed here.
    """
    try:
        text = skill_md.read_text()
    except (OSError, UnicodeDecodeError):
        return {}
    return front_matter_text(text, comments)


def front_matter_text(text: str, comments: bool = False) -> dict[str, str]:
    """`front_matter` of SKILL.md's text."""
    parts = text.split("---", 2)
    if len(parts) < 3 or parts[0].strip():
        return {}
    out: dict[str, str] = {}
    key = None
    block: list[str] | None = None
    quoted: list[str] = []  # a value as written so far, while its closing quote is on a later line
    escaped = False
    for line in parts[1].splitlines():
        match = KEY_LINE.match(line)
        if match:
            if key and block is not None:
                out[key] = " ".join(x for x in block if x)
            key, value = match.group(1), match.group(2).strip()
            block = [] if value in BLOCK_MARKS else None
            if block is None:
                out[key] = _unquote(_no_comment(value) if comments else value)
            quoted, escaped = [], False
            if value[:1] in ('"', "'") and out.get(key) == value:
                state, escaped = _goes_on(value[1:], value[0], False)
                quoted = [value] if state == "open" else []
        elif key and block is not None:
            block.append(line.strip())
        elif key and quoted:
            # As YAML folds it: a line end is a space, a blank line a line break.
            rest = line.strip()
            piece = f" {rest}" if rest and not quoted[-1].endswith("\n") else rest or "\n"
            quoted.append(piece)
            state, escaped = _goes_on(piece, quoted[0][0], escaped)
            if state == "closed":
                out[key], quoted = _unquote("".join(quoted)), []
            elif state == "broken":
                quoted = []
    if key and block is not None:
        out[key] = " ".join(x for x in block if x)
    return out


def _goes_on(piece: str, quote: str, escaped: bool) -> tuple[str, bool]:
    """How a quoted value written over several lines goes on after its next `piece`: "closed"
    (now one whole quoted string, as `_unquote` reads it), "broken" (it never will be) or
    "open", and whether the next piece starts after a lone backslash. Each piece is read once,
    so a long value is read in linear time."""
    at, end = 0, len(piece)
    if escaped:
        if piece[:1] == "\n":  # a backslash before a line break escapes nothing
            return "broken", False
        at = 1
    special = QUOTE_ENDS[quote]
    while found := special.search(piece, at):
        at = found.start()
        if at == end - 1 and piece[at] == quote:
            return "closed", False
        if piece[at] == quote and (quote == '"' or piece[at + 1] != quote):
            return "broken", False
        if at == end - 1:  # a backslash last: the next piece's first character is escaped
            return "open", True
        if piece[at + 1] == "\n":
            return "broken", False
        at += 2  # an escape, or two single quotes
    return "open", False


def _no_comment(value: str) -> str:
    """A one-line YAML value without a comment after it (` # ...`), as YAML reads it."""
    for quoted in (DOUBLE_QUOTED, SINGLE_QUOTED):
        if (match := quoted.match(value)) and value[match.end() :].strip()[:1] in ("", "#"):
            return match.group(0)
    return COMMENT.split(value, maxsplit=1)[0].rstrip() if not value.startswith("#") else ""


def short_description(skill_md: Path) -> str | None:
    """`metadata.short-description` in SKILL.md, its spaces joined as Codex joins them, so a
    block value (`>` or `|`) over several lines is one line; None when there is none.

    # checked 2026-12-07 (codex-rs/skills/src/parser.rs SkillFrontmatterMetadata,
    # sanitize_single_line, at ba6b138)
    """
    try:
        parts = skill_md.read_text().split("---", 2)
    except (OSError, UnicodeDecodeError):
        return None
    if len(parts) < 3 or parts[0].strip():
        return None
    inside, block, indent = False, None, 0
    for line in parts[1].splitlines():
        if block is not None:
            if line.strip() and len(line) - len(line.lstrip()) <= indent:
                break
            block.append(line)
        elif match := KEY_LINE.match(line):
            inside = match.group(1) == "metadata" and not match.group(2).strip()
        elif inside and (match := SHORT_LINE.match(line)):
            value = _no_comment(match.group(1).strip())
            if value not in BLOCK_MARKS:
                return " ".join(_unquote(value).split()) or None
            block, indent = [], len(line) - len(line.lstrip())
    return " ".join(" ".join(block or []).split()) or None


def _text(path: Path) -> str | None:
    try:
        if path.stat().st_size > TEXT_LIMIT:
            return None
        data = path.read_bytes()
    except OSError:
        return None
    if b"\0" in data[:1024]:
        return None
    return data.decode("utf-8", "ignore")


def _is_script(path: Path) -> bool:
    if path.suffix.lower() in SCRIPT_SUFFIXES:
        return True
    if path.suffix or not os.access(path, os.X_OK):
        return False
    try:
        with path.open("rb") as handle:
            return handle.read(2) == b"#!"
    except OSError:
        return False


def _signature(folder: Path) -> tuple:
    out = []
    for path in sorted(folder.rglob("*")):
        try:
            st = path.lstat()
        except OSError:
            continue
        rel = path.relative_to(folder).as_posix()
        out.append((rel, st.st_mode, st.st_size, st.st_mtime_ns))
    return tuple(out)


def _read_skill(folder: Path) -> dict:
    meta = front_matter(folder / "SKILL.md")
    needs: list[str] = []
    try:
        names = list_files(folder)
    except (CopyRefusedError, OSError) as error:
        names = sorted(
            p.relative_to(folder).as_posix() for p in folder.rglob("*") if not p.is_dir()
        )
        needs.append(str(error))
    files = []
    outside: set[str] = set()
    plugin_root = False
    for rel in names:
        path = folder / rel
        files.append({"path": rel, "script": _is_script(path)})
        text = _text(path)
        if text is None:
            continue
        if "PLUGIN_ROOT" in text:
            plugin_root = True
        for token in PATH_UP.findall(text) if "../" in text else ():
            resolved = os.path.normpath(os.path.join(path.parent, token))
            if resolved != str(folder) and not resolved.startswith(str(folder) + os.sep):
                outside.add(token)
    if plugin_root:
        needs.append("mentions the plugin root")
    if outside:
        needs.append("points outside its folder: " + ", ".join(sorted(outside)[:3]))
    return {
        "name": meta.get("name") or folder.name,
        "description": meta.get("description", ""),
        "when_to_use": meta.get("when_to_use", ""),
        "files": files,
        "self_contained": not needs,
        "needs": needs,
    }


def list_text(info: dict) -> str:
    """The text Claude Code's skill list holds for a skill: `description - when_to_use`, the
    description alone when there is no when_to_use.

    # checked 2026-11-25 (install, version 2.1.311, program file): the two are joined with
    # ` - `, and the cap counts them together; the docs say the same of the cap. With no
    # description the client uses the start of the skill's text, which Kitden does not read:
    # the when_to_use alone is counted then.
    """
    description, when = info["description"], info["when_to_use"]
    return f"{description} - {when}" if description and when else description or when


# Reading every file of hundreds of skills takes a moment; a folder is read again only when a
# file in it changed.
_CACHE: dict[str, tuple[tuple, dict]] = {}


def read_skill(folder: Path) -> dict:
    """Name, description, files (scripts marked) and whether the skill stands on its own."""
    folder = Path(os.path.realpath(folder))
    signature = _signature(folder)
    cached = _CACHE.get(str(folder))
    if cached and cached[0] == signature:
        return cached[1]
    info = _read_skill(folder)
    _CACHE[str(folder)] = (signature, info)
    return info


_DIGESTS: dict[str, tuple[tuple, str | None]] = {}


def skill_digest(folder: Path) -> str | None:
    """One hash of the skill's files (copy_folder.digest), so a copy is the same skill; read
    again only when a file in it changed. None when a link inside stops the read, or the folder
    cannot be read."""
    folder = Path(os.path.realpath(folder))
    signature = _signature(folder)
    cached = _DIGESTS.get(str(folder))
    if cached and cached[0] == signature:
        return cached[1]
    try:
        value = digest(folder)
    except (CopyRefusedError, OSError):
        value = None
    _DIGESTS[str(folder)] = (signature, value)
    return value


def _row(
    row_id: str,
    info: dict,
    folder: Path,
    source: str,
    plugin_id: str | None,
    marketplace: str | None,
    category: str | None,
    installed: dict[str, str],
    found: set[str],
    project: str | None = None,
) -> dict:
    can = info["self_contained"]
    return {
        "id": row_id,
        "kind": "skill",
        "name": info["name"],
        "description": info["description"],
        "from": source,
        "plugin": plugin_id,
        "marketplace": marketplace,
        "category": category,
        "path": str(folder),
        "project": project,
        "files": info["files"],
        "self_contained": can,
        "needs": info["needs"],
        "installed": installed,
        "routes": {c: "ready" for c in CLIENTS if c in found and c not in installed and can},
    }


def plugin_skill_folders(
    adapters: dict[str, ClientAdapter],
) -> list[tuple[str, str, Path, str | None]]:
    """(plugin id, marketplace, skill folder, category) of each skill in the plugins of the
    marketplaces on this computer, then in the plugins Cursor keeps in its own cache (it has
    no marketplace file to read)."""
    found: list[tuple[str, str, Path, str | None]] = []

    def add(plugin_id: str, marketplace: str, folder: Path, category: str | None) -> None:
        for skill_dir in sorted(p.parent for p in folder.glob("skills/*/SKILL.md")):
            found.append((plugin_id, marketplace, skill_dir, category))

    for _, marketplace, root, entry in listed_plugins(adapters):
        folder = plugin_dir(root, entry.get("source"))
        if folder is not None:
            category = category_name(entry.get("category"))
            add(f"{entry['name']}@{marketplace}", marketplace, folder, category)
    cursor = adapters.get("cursor")
    for plugin_id, folder in (cursor.plugin_folders() if cursor else {}).items():
        add(plugin_id, plugin_id.split("@", 1)[1], folder, None)
    return found


def skill_catalog(inventory, adapters: dict[str, ClientAdapter]) -> list[dict]:
    """Every skill on this computer, once, with what each client does with it.

    `installed[client]` says how the client already loads a skill of that name ("Installed" in
    its own folder, "Via Claude Code" from another client's folder, "Via plugin" from any of its
    plugins); `routes[client]` is "ready" when the client can take a copy. A skill that is not
    self-contained has no routes, and neither has one of Codex's own skills: it is a row of its
    own, even when another client has a skill of that name.
    """
    found = set(found_columns(inventory))
    loads: dict[str, dict[str, str]] = {}
    plugins: dict[str, set[str]] = {}
    plugins_on: dict[str, set[str]] = {}  # the same, only where the plugin is not turned off
    # Skill name -> the clients that load it from a plugin. The scan has these for Claude Code;
    # for Codex and Cursor the plugin folders read below say.
    from_plugins: dict[str, set[str]] = {}
    # Codex's own skills: a row each, that goes to no other client.
    built_in: dict[str, Path] = {}
    for item in inventory.items:
        if item.client not in CLIENTS:
            continue
        if is_built_in(item) and item.source.path:
            built_in.setdefault(item.name, Path(item.source.path).parent)
        elif item.kind is ItemKind.SKILL and item.scope is Scope.USER:
            owner = item.source.owner_client
            own = owner in (item.client, "shared")
            word = "Installed" if own else f"Via {CLIENT_WORDS.get(owner, owner)}"
            words = loads.setdefault(item.name, {})
            if own or item.client not in words:
                words[item.client] = word
        elif item.kind is ItemKind.SKILL and item.scope is Scope.PLUGIN:
            if item.enabled is not Enabled.OFF:
                from_plugins.setdefault(item.name, set()).add(item.client)
        elif item.kind is ItemKind.PLUGIN and "@" in item.name:
            plugins.setdefault(item.name, set()).add(item.client)
            if item.enabled is not Enabled.OFF:
                plugins_on.setdefault(item.name, set()).add(item.client)

    rows: dict[str, dict] = {}
    for plugin_id, marketplace, skill_dir, category in plugin_skill_folders(adapters):
        row_id = f"{skill_dir.name}@{plugin_id}"
        if row_id in rows:
            continue
        info = read_skill(skill_dir)
        installed = dict(loads.get(info["name"], {}))
        rows[row_id] = _row(
            row_id, info, skill_dir, plugin_id, plugin_id, marketplace, category, installed, found
        )

    # A skill in a client's own folder that no plugin here holds: it can go to another client.
    plugin_names = {r["name"] for r in rows.values()}
    standalone_dirs: dict[str, Path] = {}
    for item in inventory.items:
        standalone = (
            item.kind is ItemKind.SKILL
            and item.scope is Scope.USER
            and item.client in CLIENTS
            and item.name not in plugin_names
            and item.source.path is not None
            and not is_built_in(item)
        )
        if standalone:
            assert item.source.path is not None
            standalone_dirs.setdefault(item.name, Path(item.source.path).parent)
    for name, skill_dir in standalone_dirs.items():
        info = read_skill(skill_dir)
        installed = dict(loads.get(name, {}))
        owners = [CLIENT_WORDS[c] for c in CLIENTS if installed.get(c) == "Installed"]
        source = " and ".join(owners) if owners else "Your skills"
        row_id = f"{name}@skills"
        rows[row_id] = _row(row_id, info, skill_dir, source, None, None, None, installed, found)

    # A client that loads a skill from one plugin has it: a copy from another place would be a
    # second one, so it takes none. Its own folders still name the way it loads it.
    for row in rows.values():
        for client in plugins_on.get(row["plugin"], ()):
            from_plugins.setdefault(row["name"], set()).add(client)
    for row in rows.values():
        for client in from_plugins.get(row["name"], ()):
            row["installed"].setdefault(client, "Via plugin")
        row["routes"] = {c: r for c, r in row["routes"].items() if c not in row["installed"]}
    for name, skill_dir in built_in.items():
        row_id = f"{name}@codex-built-in"
        info = read_skill(skill_dir)
        row = _row(row_id, info, skill_dir, SOURCE_BUILT_IN_CODEX, None, None, None, {}, found)
        rows[row_id] = {**row, "installed": {"codex": "Installed"}, "routes": {}}
    return sorted(rows.values(), key=lambda r: (r["name"].lower(), r["from"].lower()))


def _on_disk(adapters, found: set[str], project: str, folder_name: str) -> dict[str, str]:
    """The found clients that already read a skill folder of this name in `project`, as the
    skill list says it. A copy for one of them would meet that folder (skill_copy_step refuses)
    or load twice. Codex reads none in a project it does not trust."""
    words: dict[str, str] = {}
    for owner in CLIENTS:
        adapter = adapters.get(owner)
        if owner not in found or adapter is None or not adapter.skills_folder:
            continue
        target = Path(project) / adapter.skills_folder / folder_name
        if not (target.exists() or target.is_symlink()):
            continue
        for reader in folder_readers(owner, adapters, found, project):
            if reader == "codex" and not adapters["codex"].trusts(project):
                continue
            # Codex's folder, .agents/skills, is Cursor's own too.
            own = reader == owner or owner == "codex"
            words.setdefault(reader, "Installed" if own else f"Via {CLIENT_WORDS[owner]}")
    return words


def with_project_copies(
    skills: list[dict], adapters: dict[str, ClientAdapter], found: set[str], project: str
) -> list[dict]:
    """The catalog rows, where `installed` also names the clients that already read a folder of
    the skill's name in `project`, whether the scan lists it or not."""
    out = []
    for skill in skills:
        here = _on_disk(adapters, found, project, Path(skill["path"]).name)
        out.append({**skill, "installed": {**here, **skill["installed"]}})
    return out


def project_refusals(
    adapters: dict[str, ClientAdapter], project: str | None, found: list[str]
) -> dict[str, dict[str, str]]:
    """Per kind, the found clients that can take no plugin, or no skill, into `project` alone,
    and why. It never depends on the item. Both are empty for all projects."""
    out: dict[str, dict[str, str]] = {"plugin": {}, "skill": {}}
    if project is None:
        return out
    for client in found:
        if client not in adapters:
            continue
        plugin = {"codex": CODEX_PROJECT, "cursor": CURSOR_PROJECT}.get(client)
        if client == "claude_code":
            plugin = place_refusal(adapters, set(found), client, ItemKind.PLUGIN, project)
        skill = place_refusal(adapters, set(found), client, ItemKind.SKILL, project)
        if skill is None and client == "codex" and not adapters[client].trusts(project):
            skill = PROJECT_TRUST.format(name=Path(project).name)
        if plugin:
            out["plugin"][client] = plugin
        if skill:
            out["skill"][client] = skill
    return out


def project_skills(inventory, adapters: dict[str, ClientAdapter], project: str) -> list[dict]:
    """The skills clients load from `project` itself, one row per name, like skill_catalog's.

    The id is "project/<name>": a folder name has no "/", so it never meets a catalog id. The
    source is the first such folder; a copy goes into the same project. A client that already
    reads a folder of that name there has it, whether the scan lists it or not.
    """
    found = set(found_columns(inventory))
    folders: dict[str, Path] = {}
    installed: dict[str, dict[str, str]] = {}
    for item in inventory.items:
        here = (
            item.kind is ItemKind.SKILL
            and item.scope is Scope.PROJECT
            and item.project == project
            and item.client in CLIENTS
            and item.source.path is not None
        )
        if here:
            assert item.source.path is not None
            folders.setdefault(item.name, Path(item.source.path).parent)
            owner = item.source.owner_client
            own = owner in (item.client, "shared")
            word = "Installed" if own else f"Via {CLIENT_WORDS.get(owner, owner)}"
            installed.setdefault(item.name, {})[item.client] = word
    source = Path(project).name
    rows = []
    for name, folder in folders.items():
        words = installed[name]
        for client, word in _on_disk(adapters, found, project, folder.name).items():
            words.setdefault(client, word)
        info = read_skill(folder)
        rows.append(
            _row(f"project/{name}", info, folder, source, None, None, None, words, found, project)
        )
    return sorted(rows, key=lambda r: r["name"].lower())


def skill_readers(inventory, item) -> list[str]:
    """The clients that read the folder of a skill item, in CLIENTS order. A folder in
    ~/.agents/skills is read by Codex and Cursor, for example."""
    real = os.path.realpath(item.source.path)
    readers = {
        i.client
        for i in inventory.items
        if i.kind is ItemKind.SKILL
        and i.source.path is not None
        and os.path.realpath(i.source.path) == real
    }
    return [c for c in CLIENTS if c in readers]


def _kept_copies(inventory, name: str, gone: str, project: str | None) -> set[str]:
    """The clients that load a skill of this name from outside the folder `gone`: from another
    folder, a plugin that is on, or a folder of the same project."""
    return {i.client for i in _kept_items(inventory, name, gone, project)}


def skills_by_path(skills: list[dict]) -> dict[str, dict]:
    """Resolve each source once for all the copies in a review."""
    return {os.path.realpath(skill["path"]): skill for skill in skills if skill.get("path")}


def skill_loads(inventory, steps, by_path: dict[str, dict]) -> dict[str, dict[str, int]]:
    """Client -> skill -> how many copies it will load once these steps copy the skills: those it
    loads now, from its user folders, its plugins and a project a copy goes into, and the copies
    made. `by_path` holds the skill list's rows for the copies: a client they
    say loads one from a plugin has one copy already, as the scan has no items for the skills
    inside Cursor's plugins. The "+" preview and Add missing count with this."""
    names = {step.name for step in steps}
    projects = {
        os.path.realpath(step.copy.project) for step in steps if step.copy and step.copy.project
    }
    loads: dict[str, dict[str, int]] = {}
    held: dict[tuple[str, str], set[str]] = {}  # (client, skill) -> the folders it loads it from
    for item in inventory.items:
        here = item.scope is Scope.PROJECT and item.project is not None
        loads_now = (
            item.kind is ItemKind.SKILL
            and item.name in names
            and (
                item.scope in (Scope.USER, Scope.PLUGIN)
                or (here and item.project and os.path.realpath(item.project) in projects)
            )
        )
        if loads_now:
            paths = held.setdefault((item.client, item.name), set())
            paths.add(os.path.realpath(str(item.source.path)))
            loads.setdefault(item.client, {})[item.name] = len(paths)
    for step in steps:
        skill = by_path.get(os.path.realpath(step.copy.source)) if step.copy else None
        for client, word in (skill["installed"] if skill else {}).items():
            if word == "Via plugin":
                loads.setdefault(client, {}).setdefault(step.name, 1)
    for step in steps:
        for client in step.copy.readers if step.copy else []:
            copies = loads.setdefault(client, {})
            copies[step.name] = copies.get(step.name, 0) + 1
    return loads


def copies_left(inventory, folder: str, name: str, client: str) -> int:
    """How many copies of the skill `name` the client still loads once `folder` is gone."""
    gone = os.path.realpath(folder)
    removed = next(
        (
            i
            for i in inventory.items
            if i.kind is ItemKind.SKILL
            and i.source.path is not None
            and os.path.dirname(os.path.realpath(i.source.path)) == gone
        ),
        None,
    )
    project = removed.project if removed and removed.scope is Scope.PROJECT else None
    kept = _kept_items(inventory, name, gone, project)
    return len({os.path.realpath(str(i.source.path)) for i in kept if i.client == client})


def _kept_items(inventory, name: str, gone: str, project: str | None) -> list:
    return [
        i
        for i in inventory.items
        if i.kind is ItemKind.SKILL
        and i.name == name
        and i.enabled is not Enabled.OFF
        and i.source.path is not None
        and not os.path.realpath(i.source.path).startswith(f"{gone}/")
        and (i.scope in (Scope.USER, Scope.PLUGIN) or (project and i.project == project))
    ]


def skill_left_without(inventory, folders, name: str, clients) -> dict[str, list[str | None]]:
    """Client -> the places where it would have no copy of the skill `name` once the skill
    folders `folders` are gone (`left_without`): a copy inside one of them goes with it."""
    from kitden.views.effective import left_without  # effective.py reads match.py, which reads this

    return left_without(inventory, clients, *_skill_copies(folders, name))


def skill_still_in(inventory, folders, name: str, clients) -> dict[str, list[str | None]]:
    """Client -> the places where it still loads a copy of the skill `name` once the skill
    folders `folders` are gone (`still_in`, the other half of `skill_left_without`)."""
    from kitden.views.effective import still_in

    return still_in(inventory, clients, *_skill_copies(folders, name))


def _skill_copies(folders, name: str):
    """What is a copy of the skill `name`, and which copies go with the folders `folders`."""
    gone = [os.path.realpath(folder) for folder in folders]

    def is_copy(i) -> bool:
        return i.kind is ItemKind.SKILL and i.name == name and i.source.path is not None

    def goes(i) -> bool:
        path = os.path.realpath(str(i.source.path))
        return any(path.startswith(f"{folder}/") for folder in gone)

    return is_copy, goes


def skill_keepers(inventory, item, readers: list[str]) -> list[str]:
    """The readers that still load another copy of the skill once its folder is gone, in every
    place they load it now (`skill_left_without`). A skill inside that folder goes with it
    (Codex reads those too)."""
    gone = os.path.dirname(os.path.realpath(item.source.path))
    project = item.project if item.scope is Scope.PROJECT else None
    keeps = _kept_copies(inventory, item.name, gone, project) & set(readers)
    keeps -= set(skill_left_without(inventory, [gone], item.name, keeps))
    return [c for c in CLIENTS if c in keeps]


def inside_skills(folder: str, name: str | None = None) -> list[str]:
    """The other skills inside a skill's folder, read from disk: they go with it. A client may
    list none of them (Kitden's Cursor scan does not look inside a skill's folder)."""
    root = Path(folder)
    names = {
        front_matter(path).get("name") or path.parent.name
        for path in root.rglob("SKILL.md")
        if path.parent != root
    }
    return sorted(names - {name})


def _offer_row(offer: dict, routes: dict, installed: list[str], refusal: str | None) -> dict:
    row = {
        "id": offer["id"],
        "kind": offer["kind"],
        "name": offer["name"],
        "marketplace": offer["marketplace"],
        "routes": routes,
        "installed": installed,
        "refusal": refusal,
    }
    held = held_count(offer.get("inside")) if offer["kind"] == "plugin" else None
    if held:
        row["count"], row["unit"] = held
    return row


def library_offers(inventory, adapters: dict[str, ClientAdapter]) -> list[dict]:
    """The Library's add panel: each plugin and skill a marketplace on this computer offers, by
    marketplace and name. `routes` names the found clients that can add it, `installed` the ones
    that load it already, and `refusal` why no found client can take it. No paths."""
    found = set(found_columns(inventory))
    rows = []
    for offer in catalog(inventory, adapters):
        routes = {c: r for c, r in offer["routes"].items() if c in found}
        installed = [c for c in offer["installed"] if c in found]
        lacks = any(c not in installed for c in routes)
        refusal = None if lacks or installed else NO_CLIENT.format(name=offer["name"])
        rows.append(_offer_row(offer, routes, installed, refusal))
    for skill in skill_catalog(inventory, adapters):
        if not skill["marketplace"]:
            continue
        installed = [c for c in CLIENTS if c in skill["installed"] and c in found]
        lacks = any(c not in installed for c in found)
        refusal = NEEDS_PLUGIN if lacks and not skill["self_contained"] else None
        rows.append(_offer_row(skill, dict(skill["routes"]), installed, refusal))
    return sorted(rows, key=lambda r: (r["marketplace"].lower(), r["name"].lower(), r["kind"]))
