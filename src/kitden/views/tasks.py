"""Which tasks a skill is for, from the words of its name and description: the Library's Task
menu. The page has the tasks' labels (web/static/js/words.js TASKS); the server sends ids only.
"""

import re

# Each task's words and phrases, in the menu's order. A phrase matches only as whole words side
# by side, so a broad word alone (code, review, app, design) never makes a match. A single word
# counts in the name only: a description says words like "test" or "ui" in passing.
TASK_WORDS: dict[str, tuple[str, ...]] = {
    "ui-design": ("ui", "frontend", "design tokens", "a11y", "accessibility"),
    "code-review": ("code review", "pr review", "ui review", "pull request review"),
    "testing": ("test", "tests", "testing", "playwright", "a11y", "accessibility audit"),
    "docs": ("docs", "documentation", "readme", "changelog"),
    "automation": ("automation", "workflow", "ci", "release automation"),
}
_PHRASES = {task: [tuple(p.split()) for p in phrases] for task, phrases in TASK_WORDS.items()}


def _words(text: str) -> list[str]:
    """The text's words, case-folded; hyphens, underscores, dots and spaces split them."""
    return re.findall(r"[^\W_]+", text.casefold())


def _sentences(text: str) -> list[list[str]]:
    """Each sentence's words: a phrase does not run past the end of a sentence."""
    return [_words(sentence) for sentence in re.split(r"[.!?](?:\s|$)", text)]


def _holds(words: list[str], phrase: tuple[str, ...]) -> bool:
    size = len(phrase)
    return any(tuple(words[at : at + size]) == phrase for at in range(len(words) - size + 1))


def skill_tasks(name: str, description: str = "") -> list[str]:
    """Every task whose word or phrase is in the skill's name, or whose phrase of two or more
    words is in one sentence of its description, in the menu's order. A phrase does not run
    from the name into the description."""
    named, described = _words(name), _sentences(description)
    return [
        task
        for task, phrases in _PHRASES.items()
        if any(
            _holds(named, phrase)
            or (len(phrase) > 1 and any(_holds(words, phrase) for words in described))
            for phrase in phrases
        )
    ]
