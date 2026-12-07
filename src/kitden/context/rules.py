"""Which skill descriptions a client sends, for a given limit (spec "Where the facts come from")."""

from dataclasses import dataclass
from math import ceil

from kitden.context.tables import (
    CLAUDE_DESCRIPTION_CAP,
    CLAUDE_SHARE,
    CLAUDE_SHARES,
    CODEX_DESCRIPTION_CAP,
    CODEX_INTRO,
    CODEX_INTRO_COMPACT,
    CODEX_INTRO_ROOTS,
    CODEX_MAX_LIMIT,
    CODEX_SHARE,
)


@dataclass(frozen=True)
class ClaudeSkill:
    name: str
    description: str | None  # None = size not known
    always_full: bool
    name_only: bool
    weight: float
    shown: str = ""  # the name as the list shows it, where that is more than the name
    key: str = ""  # what tells it from another skill of its name in one list

    @property
    def id(self) -> str:
        """What a fit names the skill by: its key, else its name."""
        return self.key or self.name

    @property
    def label(self) -> str:
        """What stands before the description. Set to Name only, the skill shows only its name."""
        return self.name if self.name_only else self.shown or self.name


@dataclass(frozen=True)
class ClaudeFit:
    full: frozenset[str]  # the skills that keep their description, each by its `id`
    name_only: frozenset[str]
    used: int  # characters sent
    size: int  # characters with every description


def claude_budget(window: int, per_token: int, share: float = CLAUDE_SHARE) -> int:
    return int(window * per_token * share)


def same_share(a: float, b: float) -> bool:
    """Two shares are the same share, whatever the float noise (0.1 * 0.11 and 0.011)."""
    return abs(a - b) < 1e-9


def listed_share(value: object) -> float | None:
    """The share on Kitden's list that `value` is (a number, not true or false), else None."""
    if not isinstance(value, int | float) or isinstance(value, bool):
        return None
    return next((share for share in CLAUDE_SHARES if same_share(value, share)), None)


def shares_above(share: float) -> list[float]:
    """The shares on the list above `share`, smallest first. `share` need not be on the list."""
    return [listed for listed in CLAUDE_SHARES if listed > share and not same_share(listed, share)]


def shares_below(share: float) -> list[float]:
    """The shares on the list above the default and below `share`, smallest first: the places
    between the default and today's share. `share` need not be on the list."""
    return [
        listed
        for listed in CLAUDE_SHARES
        if CLAUDE_SHARE < listed < share
        and not same_share(listed, CLAUDE_SHARE)
        and not same_share(listed, share)
    ]


def claude_weight(count: float, last_used_ms: float, at_ms: int) -> float:
    # A use after the chat (or a time in other units) counts as fresh: no huge power.
    days = max(0.0, (at_ms - last_used_ms) / 86_400_000)
    return count * max(0.5 ** (days / 7), 0.1)


def _description_size(skill: ClaudeSkill, cap: int) -> int:
    if skill.description is None:
        raise ValueError(f"the description of {skill.name} is not known")
    return min(len(skill.description), cap)


def claude_rule(
    skills: list[ClaudeSkill], budget: int, cap: int = CLAUDE_DESCRIPTION_CAP
) -> ClaudeFit:
    # checked 2026-11-07 (Claude Code 2.1.311, two test chats): everything when it fits; else
    # the skills that always keep their description and Name only keep their entry, every other
    # skill shows its name, and descriptions go to the most used.
    def entry(s: ClaudeSkill) -> int:
        return len(s.label) + (2 if s.name_only else 4 + _description_size(s, cap))

    separators = max(0, len(skills) - 1)
    size = sum(entry(s) for s in skills) + separators
    if size <= budget:
        full = {s.id for s in skills if not s.name_only}
        return ClaudeFit(
            frozenset(full), frozenset(s.id for s in skills if s.name_only), size, size
        )

    def fixed(s: ClaudeSkill) -> bool:
        return s.always_full or s.name_only

    used = sum(entry(s) if fixed(s) else len(s.label) + 2 for s in skills) + separators
    full = {s.id for s in skills if s.always_full and not s.name_only}
    # sorted is stable: the order of the skills breaks ties
    for s in sorted((s for s in skills if not fixed(s)), key=lambda s: -s.weight):
        extra = _description_size(s, cap) + 2
        if used + extra <= budget:
            used += extra
            full.add(s.id)
    return ClaudeFit(frozenset(full), frozenset(s.id for s in skills) - full, used, size)


@dataclass(frozen=True)
class CodexSkill:
    name: str
    description: str
    path: str
    key: str = ""  # what tells it from another skill of its name in one list

    @property
    def id(self) -> str:
        """What a fit names the skill by: its key, else its name."""
        return self.key or self.name


@dataclass(frozen=True)
class CodexFit:
    # Characters of description sent, per skill by its `id`; None = left out of the list.
    sent: dict[str, int | None]
    used: int  # tokens sent
    size: int  # tokens with every description (cut at the cap)
    cap: int | None  # the one length long descriptions are cut to; None = names only


def codex_tokens(text: str) -> int:
    return ceil(len((text + "\n").encode()) / 4)


def codex_line(skill: CodexSkill, description: str) -> str:
    """The skill's line in Codex's list. A path that is a root in brackets (`[r0]`) is a short
    line; one in parentheses is a locator of another kind (`(cloud package: id)`).

    # checked 2026-12-07 (codex-rs/ext/skills/src/render.rs render_with_description, at ba6b138)
    """
    if skill.path.startswith("["):
        short = f"- {skill.name} {skill.path}"
        return f"{short}: {description}" if description else short
    locator = skill.path if skill.path.startswith("(") else f"(file: {skill.path})"
    if description == "":
        return f"- {skill.name}: {locator}"
    return f"- {skill.name}: {description} {locator}"


def codex_budget(window: int, limit: int | None) -> int:
    if limit is not None:
        return min(limit, CODEX_MAX_LIMIT)
    return int(window * CODEX_SHARE)


def codex_catalog(description: str) -> str:
    """The description as Codex lists it: at most 1,024 characters, ending in `...` if cut."""
    if len(description) <= CODEX_DESCRIPTION_CAP:
        return description
    return description[: CODEX_DESCRIPTION_CAP - 3] + "..."


def codex_table(roots: tuple[str, ...], compact: bool = False) -> int:
    """Tokens a roots table costs: the list's text with it, less the plain list's; never below 0.
    `compact`: the list has a short line, so it opens with other words (`CODEX_INTRO_COMPACT`).

    # checked 2026-11-12 (codex-rs/ext/skills/src/render.rs aliased_metadata_overhead_cost,
    # catalog_prompt.rs render_available_skills_body)
    """
    if not roots:
        return 0

    def body(intro: str, rows: tuple[str, ...]) -> str:
        table = ("### Skill roots", *rows) if rows else ()
        return "\n" + "\n".join(("## Skills", intro, *table, "### Available skills")) + "\n"

    plain = ceil(len(body(CODEX_INTRO, ()).encode()) / 4)
    intro = CODEX_INTRO_COMPACT if compact else CODEX_INTRO_ROOTS
    return max(0, ceil(len(body(intro, roots).encode()) / 4) - plain)


def codex_rule(skills: list[CodexSkill], budget: int, roots: tuple[str, ...] = ()) -> CodexFit:
    """Codex's own rule, read from codex-rs/ext/skills/src/render.rs (checked 2026-11-12, and
    against a real list of Codex 0.167.0: all 60 lengths the same). A roots table, when the list
    has one, is paid first. If every line fits whole, all are sent whole. If the names fit, the
    room left is shared one character at a time, skill by skill in list order, while the tokens
    a character adds still fit. If even the names do not fit, names are kept in order while they
    fit and the rest are left out. A skill's `path` is the path as the list shows it."""
    table = codex_table(roots, any(s.path.startswith("[") for s in skills))
    limit = budget - table
    texts = {s.id: codex_catalog(s.description) for s in skills}

    def cost(s: CodexSkill, chars: int) -> int:
        return codex_tokens(codex_line(s, texts[s.id][:chars]))

    size = table + sum(cost(s, len(texts[s.id])) for s in skills)
    least = [cost(s, 0) for s in skills]
    sent: dict[str, int | None] = {}
    if size - table <= limit:
        sent = {s.id: len(texts[s.id]) for s in skills}
    elif sum(least) <= limit:
        chars = [0] * len(skills)
        spent = least[:]  # tokens of each line as it stands
        room = limit - sum(least)
        changed = True
        while changed:
            changed = False
            for i, s in enumerate(skills):
                if chars[i] >= len(texts[s.id]):
                    continue
                more = cost(s, chars[i] + 1) - spent[i]
                if more <= room:
                    chars[i] += 1
                    spent[i] += more
                    room -= more
                    changed = True
        sent = {s.id: n for s, n in zip(skills, chars, strict=True)}
    else:
        used = 0
        for s, line in zip(skills, least, strict=True):
            fits = used + line <= limit  # a later, shorter name may still fit
            used += line if fits else 0
            sent[s.id] = 0 if fits else None
        return CodexFit(sent, table + used, size, None)
    used = table + sum(cost(s, n) for s in skills if (n := sent[s.id]) is not None)
    cut = [n for s in skills if (n := sent[s.id]) is not None and n < len(texts[s.id])]
    return CodexFit(sent, used, size, max(cut) if cut else CODEX_DESCRIPTION_CAP)
