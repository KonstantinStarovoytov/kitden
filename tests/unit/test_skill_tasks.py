"""Which tasks a skill is for, by the words of its name and description (views/tasks.py)."""

import re
from pathlib import Path

import pytest

from kitden.views.tasks import TASK_WORDS, skill_tasks

WORDS_JS = Path(__file__).parents[2] / "src/kitden/web/static/js/words.js"


@pytest.mark.parametrize(
    ("name", "description", "tasks"),
    [
        ("frontend-design", "", ["ui-design"]),
        ("a11y-check", "", ["ui-design", "testing"]),
        ("ui-review", "", ["ui-design", "code-review"]),
        ("design-tokens", "", ["ui-design"]),
        ("pr-review", "", ["code-review"]),
        ("test-plan", "", ["testing"]),
        ("webapp-testing", "", ["testing"]),
        ("write-docs", "", ["docs"]),
        ("changelog", "Drafts notes and runs release automation.", ["docs", "automation"]),
        ("skill-creator", "", []),
    ],
)
def test_the_example_skills_get_their_tasks(name, description, tasks):
    assert skill_tasks(name, description) == tasks


def test_matching_folds_case_and_splits_on_separators():
    assert skill_tasks("Write_DOCS") == ["docs"]
    assert skill_tasks("run.Playwright") == ["testing"]
    assert skill_tasks("pull_request-review") == ["code-review"]
    assert skill_tasks("notes", "Keeps the README short.") == ["docs"]


def test_whole_words_and_phrases_only():
    for name in ("code", "review", "app", "contest", "latest", "design", "uikit", "docsify"):
        assert skill_tasks(name) == [], name
    # A phrase needs its words side by side: "code" and "review" apart are not a code review.
    assert skill_tasks("code-style", "Review the layout.") == []
    assert skill_tasks("pr-helper", "Opens a review.") == []


def test_all_matches_are_kept_and_name_and_description_count_alone():
    assert skill_tasks("ci-docs", "Accessibility audit of the UI.") == [
        "ui-design",
        "testing",
        "docs",
        "automation",
    ]
    # A phrase does not run from the end of the name into the description.
    assert skill_tasks("release", "automation") == ["automation"]
    assert skill_tasks("pr", "review the code") == []


def test_the_page_names_the_same_tasks_in_the_same_order():
    # words.js TASKS holds the labels; the server sends only these ids.
    text = WORDS_JS.read_text()
    block = re.search(r"export const TASKS = \[(.*?)\];", text, re.S)
    assert block, "words.js has no TASKS"
    assert re.findall(r'\["([a-z-]+)", "[^"]+"\]', block.group(1)) == list(TASK_WORDS)
