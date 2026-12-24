"""Codex's last skill list, the newest one sent, and its window from the model cache."""

import json
import os
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import TypeGuard

from kitden.context.claude_log import (
    YOU,
    SentList,
    Unreadable,
    _changed_last,
    _time,
    chat_id_ok,
    newest,
)
from kitden.local_gateway.project import belongs_to

CLIENT = "codex"

# `- name: description (file: path)`; a name-only line is `- name: (file: path)`. The name is
# everything up to the first ": " (it may contain spaces), so a plugin skill keeps its prefix
# (`plugin:skill`). The roots lines of the same block (`- `alias` = `/path``) have no `(file:`.
# checked 2026-11-09 (real Codex list, cli 0.163.0-alpha.11)
ENTRY = re.compile(r"^- (?P<name>.+?): (?P<desc>.*?) ?\(file: (?P<path>[^)]*)\)$")
# A skill that is not a file on this computer names its kind in place of `file`; Kitden reads
# its line but has no file for it. checked 2026-12-07 (codex-rs/ext/skills/src/render.rs
# SkillLineFormat::Locator, at ba6b138)
PACKAGE = re.compile(
    r"^- (?P<name>.+?): (?P<desc>.*?) ?(?P<locator>\((?:executor package|cloud package|"
    r"custom resource): [^)]*\))$"
)
# A roots line names the folder an alias stands for; a skill's `file:` path may start with that
# alias (`r2/<skill>/SKILL.md`). checked 2026-11-09 (real Codex list, cli 0.163.0-alpha.11)
ROOT = re.compile(r"^- `(?P<alias>[^`]+)` = `(?P<folder>[^`]+)`$")
# With `compress_skill_paths` on, a skill whose file is `<root>/<name>/SKILL.md` is listed as
# `- name [root]: description`, or `- name [root]` with no description. A plugin skill's folder
# is the part of its name after `plugin:`. A line Codex cannot shorten keeps `(file: path)`.
# checked 2026-12-07 (codex-rs/ext/skills/src/render.rs render_with_description,
# host_aliases.rs compact_root, at ba6b138; openai/codex#65791)
SHORT = re.compile(r"^- (?P<name>[^`\[\]]+?) \[(?P<root>[A-Za-z]\w*)\](?:: (?P<desc>.*))?$")
# The last line of a list that left skills out: `- 3 additional skills omitted from this bounded
# skills list.` checked 2026-12-07 (codex-rs/ext/skills/src/render.rs omission_marker, at ba6b138)
OMITTED = re.compile(r"^- (?P<n>\d+) additional skills? omitted from this bounded skills list\.$")
# What marks a line as a skill's, in the shapes above: a `file:` path or a package locator in
# parentheses, or a root in brackets. A `- ` line with none (the block's other bullets) says
# nothing about skills; one with a mark that does not read is a skill line Kitden lost.
SKILL_MARK = re.compile(
    r"\((?:file|executor package|cloud package|custom resource): | \[[A-Za-z]\w*\](?::|$)"
)
# The start of a lost skill line, for its name: Kitden cannot read the rest of it. As in `ENTRY`,
# the name ends at the first ": " (a plugin's `plugin:skill` keeps its colon, a name may hold
# spaces), or before a root in brackets or a path in parentheses.
LOST_NAME = re.compile(r"^- (?P<name>[^`\s].*?)(?:: | \[| ?\()")
# The list's opening sentence says if it has descriptions: "Each entry includes a name,
# description, and a short path…" ("a name and description." with no path), or, from Codex 0.176.0
# with `omit_skill_descriptions` on, its default, "Each entry includes a name and a short path…"
# ("a name."). A line with no description looks the same in both. A list of short lines and a
# `## Host skills update` block have no such sentence.
# checked 2026-12-24 (codex-rs/ext/skills/src/catalog_prompt.rs SkillPrompt::intro, at openai/codex
# main c38deaa and tag rust-v0.176.0; real chats of Codex 0.179.0)
INCLUDES = re.compile(r"Each entry includes [^.]*\.")
OPEN, CLOSE = "<skills_instructions>", "</skills_instructions>"
# A person's chat: `user`, or `chatgpt_handoff` for a chat handed over from ChatGPT.
# `codex exec` runs are marked `user` too, but their `source` is `exec`: scripts, read as not
# the user's chat (SCRIPT).
# checked 2026-11-17 (real logs, Codex work desktop, cli 0.169.0-alpha.11.1)
CHAT = {"user", "chatgpt_handoff"}
SCRIPT = "script"
START = '"task_started"'


@dataclass(frozen=True)
class CodexSent:
    list: SentList
    # One per line of the list, in its order: two lines may have one name.
    paths: tuple[str, ...]  # the skill's file, its root alias resolved
    # The `file:` path as the line shows it; for a short line (`SHORT`), its root in brackets;
    # for a `PACKAGE` line, its locator in parentheses (its `paths` entry is "": no file).
    shown: tuple[str, ...]
    roots: tuple[str, ...]  # the list's roots lines, as sent
    # The model's window as the chat's turns started with it, less Codex's headroom; None when
    # the log has none, or two.
    window: int | None = None
    omitted: int = 0  # how many skills the list says it left out (`OMITTED`)
    # Evidence for comparing two chats, which Context does not use. `lost`: the list has `- `
    # lines Kitden does not know, which it skipped. `outdated`: a later skills block has no
    # skill line (empty, or only an omitted count), so this list is no longer the chat's.
    # `model_moved`: turns after the list name another model than the one the list was sent
    # with (or than each other), so the list's model may be a later turn's. `unclean`: a line
    # of the list has a colon with no text (`_blank`), the list has no time of its own, or a
    # skills block's time is before the one's before it.
    lost: bool = field(default=False, compare=False)
    outdated: bool = field(default=False, compare=False)
    model_moved: bool = field(default=False, compare=False)
    unclean: bool = field(default=False, compare=False)
    # The names a lost line starts with, where they read: such a name is on two lines.
    lost_names: tuple[str, ...] = field(default=(), compare=False)
    # Whether Codex put descriptions in the list, by its opening sentence (`INCLUDES`): True,
    # False (names only, by its setting), or None when the list does not say.
    described: bool | None = field(default=None, compare=False)

    @property
    def at(self) -> str:
        return self.list.at

    @property
    def kind(self) -> str:
        return self.list.kind

    @property
    def chat(self) -> str:
        return self.list.chat

    def path_of(self, skill_md: str, name: str = "") -> str | None:
        """The `file:` path this list would give a SKILL.md it does not hold: the path as it is in
        a list with no roots, else the alias of its longest root, then the rest of the path. None
        under no root of the list: Codex then adds a root, and Kitden cannot tell the line. In a
        list with short lines, a skill whose file is `<root>/<name>/SKILL.md` gets `[root]`.

        # checked 2026-11-25 (codex-rs/ext/skills/src/aliases.rs shorten; real lists of Codex
        # 0.159.2 to 0.171.0, every path of 7 lists)
        """
        if not self.roots:
            return skill_md
        found = [
            (os.path.realpath(m["folder"]), m["alias"]) for m in map(ROOT.match, self.roots) if m
        ]
        under = [(folder, alias) for folder, alias in found if skill_md.startswith(f"{folder}/")]
        if not under:
            return None
        folder, alias = max(under, key=lambda root: len(root[0]))
        rest = skill_md[len(folder) :]
        if (
            any(line.startswith("[") for line in self.shown)
            and rest == f"/{_folder(name)}/SKILL.md"
        ):
            return f"[{alias}]"
        return alias + rest


@dataclass(frozen=True)
class _Listed:
    lines: list[tuple[str, str, str, str]]  # name, sent text, path resolved, path as shown
    roots: tuple[str, ...]
    omitted: int = 0
    block: bool = False  # a skills block was there, with lines or not
    lost: bool = False  # it has `- ` lines Kitden does not know
    blank: bool = False  # a skill line has a colon with no text (`_blank`)
    lost_names: tuple[str, ...] = ()  # the names those lines start with
    described: bool | None = None  # `CodexSent.described`


def _folder(name: str) -> str:
    """The folder a short line's file is in: the name, without its `plugin:` part."""
    plugin, colon, leaf = name.partition(":")
    return leaf if colon and plugin and ":" not in leaf else name


def _line(text: str, roots: dict[str, str]) -> tuple[str, str, str, str] | None:
    """One skill line as name, sent text, path resolved, path as shown; None for another line."""
    if m := ENTRY.match(text):
        return m["name"], m["desc"], _resolve(m["path"], roots), m["path"]
    if m := PACKAGE.match(text):
        return m["name"], m["desc"], "", m["locator"]
    if m := SHORT.match(text):
        path = f"{m['root']}/{_folder(m['name'])}/SKILL.md"
        return m["name"], m["desc"] or "", _resolve(path, roots), f"[{m['root']}]"
    return None


def _blank(text: str) -> bool:
    """A skill line with only spaces after its colon: a name-only line has nothing there
    (`- name: (file: path)`, `- name [root]`)."""
    if m := ENTRY.match(text) or PACKAGE.match(text):
        return m["desc"] != "" and not m["desc"].strip()
    m = SHORT.match(text)
    return m is not None and m["desc"] is not None and not m["desc"].strip()


def _described(lines: list[str]) -> bool | None:
    """Whether the list's opening sentence names descriptions; None when it has no such sentence,
    or two blocks disagree. A skill's own line may hold the same words, so it does not count."""
    text = "\n".join(ln for ln in lines if not ln.startswith("- "))
    said = {"description" in sentence for sentence in INCLUDES.findall(text)}
    return said.pop() if len(said) == 1 else None


def _blocks(content: object) -> list[str] | None:
    """The text inside each skills block of a message, in order; None when a block does not
    close. Text outside a block is not the list."""
    found = []
    for part in content if isinstance(content, list) else []:
        text = part.get("text") if isinstance(part, dict) else None
        at = text.find(OPEN) if isinstance(text, str) else -1
        while isinstance(text, str) and at != -1:
            end = text.find(CLOSE, at)
            if end == -1:
                return None
            found.append(text[at + len(OPEN) : end])
            at = text.find(OPEN, end)
    return found


def _entries(entry: dict) -> _Listed | None:
    """Each line of the list in a developer message, and its roots lines; no lines if it has no
    list. Only lines inside a closed skills block count, every block's; two blocks that both
    name a skill give it two lines. None when the list has `- ` lines and Kitden knows none of
    them, or a block does not close: a new shape."""
    payload = entry.get("payload")
    if not isinstance(payload, dict) or payload.get("role") != "developer":
        return _Listed([], ())
    blocks = _blocks(payload.get("content"))
    if blocks is None:
        return None
    if not blocks:
        return _Listed([], ())
    lines = [ln for block in blocks for ln in block.splitlines()]
    rows = tuple(ln for ln in lines if ROOT.match(ln))
    roots = {m["alias"]: m["folder"] for m in map(ROOT.match, rows) if m}
    found = [line for line in (_line(ln, roots) for ln in lines) if line]
    counts = [int(m["n"]) for m in map(OMITTED.match, lines) if m]
    other = any(
        ln.startswith("- ") and not ROOT.match(ln) and not OMITTED.match(ln) for ln in lines
    )
    if not found and other:
        return None
    lost = [
        ln
        for ln in lines
        if ln.startswith("- ")
        and not ROOT.match(ln)
        and SKILL_MARK.search(ln)
        and _line(ln, roots) is None
    ]
    names = tuple(m["name"] for m in map(LOST_NAME.match, lost) if m)
    blank = any(_blank(ln) for ln in lines)
    omitted = counts[-1] if counts else 0
    return _Listed(found, rows, omitted, True, bool(lost), blank, names, _described(lines))


def _resolve(path: str, roots: dict[str, str]) -> str:
    """An absolute path for `alias/rest` when the alias is a root; any other path as it is."""
    alias, slash, rest = path.partition("/")
    if path.startswith("/") or not slash or alias not in roots:
        return path
    return f"{roots[alias].rstrip('/')}/{rest}"


def _read_log(path: Path, folder: str | None, mine: bool = False) -> CodexSent | Unreadable | None:
    """The last list this log sent, or None when it sent none. A log whose list has a shape
    Kitden does not know is Unreadable, on any version of the client. Only the first
    `session_meta`, `turn_context` lines and lines with a list are parsed. A `codex exec` run
    is kind SCRIPT; with `mine`, it is None.

    # checked 2026-11-09 (real logs, Codex app, cli 0.163.0-alpha.11): session_meta payload
    # fields timestamp, cwd, thread_source (see CHAT), source, cli_version;
    # turn_context payload field model; the list is the `<skills_instructions>` text in a
    # response_item message with role `developer`; a line has a top-level timestamp.
    """
    meta: dict | None = None
    kind = YOU
    model = None
    # checked 2026-12-03 (codex-rs protocol.rs TurnStartedEvent, core session/turn_context.rs,
    # rollout/src/policy.rs): each turn's start is kept as an event_msg `task_started` with
    # `model_context_window`, the model's usable window (its window less a headroom, 95% for
    # most models).
    windows: set[int] = set()
    found: tuple[str, _Listed] | None = None  # list entry's date, its lines
    odd: str | None = None  # when the last list was sent, if its shape is one Kitden does not know
    outdated = False  # a later skills block has no skill line
    then: str | None = None  # the model when the list was sent
    later: set[str] = set()  # the models of the turns after it
    last = 0.0  # the time of the skills block before
    backwards = False  # a skills block's time is before the one's before it
    with path.open(encoding="utf-8", errors="replace") as lines:
        for line in lines:
            if meta is None:
                if '"session_meta"' not in line:
                    continue
                try:
                    entry = json.loads(line)
                except ValueError:
                    continue
                payload = entry.get("payload") if isinstance(entry, dict) else None
                if not isinstance(payload, dict) or entry.get("type") != "session_meta":
                    continue
                if payload.get("thread_source") not in CHAT:
                    return None
                kind = SCRIPT if payload.get("source") == "exec" else YOU
                if mine and kind != YOU:
                    return None
                if folder is not None and not belongs_to(payload.get("cwd"), folder):
                    return None
                meta = payload
            elif any(mark in line for mark in ("<skills_instructions>", '"turn_context"', START)):
                try:
                    entry = json.loads(line)
                except ValueError:  # a line still being written
                    continue
                if not isinstance(entry, dict):
                    continue
                payload = entry.get("payload")
                if entry.get("type") == "event_msg" and isinstance(payload, dict):
                    window = payload.get("model_context_window")
                    if payload.get("type") == "task_started" and _whole(window):
                        windows.add(window)
                elif entry.get("type") == "turn_context":
                    value = payload.get("model") if isinstance(payload, dict) else None
                    model = value if isinstance(value, str) else model
                    if isinstance(value, str) and found is not None:
                        later.add(value)
                elif entry.get("type") == "response_item":
                    listed = _entries(entry)
                    at = str(entry.get("timestamp", ""))
                    if listed is None or listed.block:
                        backwards = backwards or _time(at) < last
                        last = max(last, _time(at))
                    if listed is None:
                        found, odd = None, at
                    elif listed.lines:
                        found, odd, outdated = (at, listed), None, False
                        then, later = model, set()
                    elif listed.block and found is not None:
                        outdated = True
    if meta is None:
        return None
    version = meta.get("cli_version")
    version = version if isinstance(version, str) else ""
    if found is None:
        return None if odd is None else Unreadable(CLIENT, version, odd, kind=kind, chat=path.stem)
    at, listed = found
    sent = SentList(
        CLIENT,
        at,
        version,
        None,
        model,
        meta.get("cwd"),
        tuple((name, desc) for name, desc, _, _ in listed.lines),
        kind=kind,
        chat=path.stem,
    )
    paths = tuple(file for _, _, file, _ in listed.lines)
    shown = tuple(shown for _, _, _, shown in listed.lines)
    window = next(iter(windows)) if len(windows) == 1 else None
    moved = len(later | ({then} if then else set())) > 1
    unclean = backwards or not _time(at) or listed.blank
    return CodexSent(
        sent,
        paths,
        shown,
        listed.roots,
        window,
        listed.omitted,
        listed.lost,
        outdated,
        moved,
        unclean,
        listed.lost_names,
        listed.described,
    )


def last_codex_list(
    codex_home: Path, folder: str | None, mine: bool = False
) -> CodexSent | Unreadable | None:
    """The newest list sent in a chat or a `codex exec` run; with `mine`, in a person's chat
    only. With a folder, only that folder's logs. Compressed `.zst` logs are not opened.

    # checked 2026-11-09 (real Codex list, cli 0.163.0-alpha.11): logs are at
    # sessions/<year>/<month>/<day>/rollout-*.jsonl under the codex home.
    # checked 2026-11-12 (real logs, Codex Desktop, cli 0.167.0): the app rewrites an old chat's
    # file when it opens, with no new list, so that file is the newest one on disk.
    """
    logs = (codex_home / "sessions").rglob("rollout-*.jsonl")
    return newest(logs, lambda path: _read_log(path, folder, mine))


def codex_logs(codex_home: Path, chat: str) -> list[Path]:
    """Every log with this id, on any day; none for an id that is not one."""
    return list((codex_home / "sessions").glob(f"*/*/*/{chat}.jsonl")) if chat_id_ok(chat) else []


def find_codex_log(codex_home: Path, chat: str) -> Path | None:
    """The log with this id (its file name without `.jsonl`); the one changed last when two
    days have one. None for an id that is not one (`chat_id_ok`) or no such log."""
    return _changed_last(codex_logs(codex_home, chat))


def _whole(value: object) -> TypeGuard[int]:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _setting(codex_home: Path) -> int | None:
    """`model_context_window` in config.toml, when it is a whole number."""
    try:
        config = tomllib.loads((codex_home / "config.toml").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    value = config.get("model_context_window")
    return value if _whole(value) else None


def _models(codex_home: Path) -> list[dict]:
    """The model cache's entries that have a whole-number window, each with the window Codex
    uses: `model_context_window` from config.toml when set, but not above the model's
    `max_context_window`.

    # checked 2026-11-09 (real file): models_cache.json holds models[] with slug, display_name,
    # context_window. session_meta.context_window holds only an id.
    # checked 2026-11-12 (real file, Codex 0.167.0, and codex-rs models-manager
    # with_config_overrides): models also have max_context_window; the setting is cut to it.
    """
    try:
        data = json.loads((codex_home / "models_cache.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    models = data.get("models") if isinstance(data, dict) else None
    if not isinstance(models, list):
        return []
    setting = _setting(codex_home)
    found = []
    for m in models:
        if not isinstance(m, dict) or not _whole(m.get("context_window")):
            continue
        if setting is not None:
            most = m.get("max_context_window")
            m = m | {"context_window": min(setting, most) if _whole(most) else setting}
        found.append(m)
    return found


def codex_window(codex_home: Path, model: str | None) -> int | None:
    """The model's window from Codex's model cache."""
    for m in _models(codex_home):
        if model is not None and m.get("slug") == model:
            return m["context_window"]
    return None


def codex_windows(codex_home: Path) -> list[tuple[int, list[str]]]:
    """Each distinct window in the cache, smallest first, with the display names that use it."""
    names: dict[int, list[str]] = {}
    for m in _models(codex_home):
        shown = names.setdefault(m["context_window"], [])
        name = m.get("display_name")
        if isinstance(name, str) and name not in shown:
            shown.append(name)
    return sorted(names.items())
