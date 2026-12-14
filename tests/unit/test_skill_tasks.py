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
    assert skill_tasks("notes", "Runs the Release_Automation.") == ["automation"]


def test_whole_words_and_phrases_only():
    for name in ("code", "review", "app", "contest", "latest", "design", "uikit", "docsify"):
        assert skill_tasks(name) == [], name
    # A phrase needs its words side by side: "code" and "review" apart are not a code review.
    assert skill_tasks("code-style", "Review the layout.") == []
    assert skill_tasks("pr-helper", "Opens a review.") == []


def test_all_matches_are_kept_and_name_and_description_count_alone():
    assert skill_tasks("ci-docs-ui", "Runs an accessibility audit.") == [
        "ui-design",
        "testing",
        "docs",
        "automation",
    ]
    # A phrase does not run from the end of the name into the description.
    assert skill_tasks("release", "automation runs") == []
    assert skill_tasks("pr", "review the code") == []


# A single word of the table counts in the name only: in a description it is often said in
# passing. Each of these once got a task it is not for from such a word.
@pytest.mark.parametrize(
    ("name", "description", "tasks"),
    [
        ("systematic-debugging", "Use on any test failure.", []),
        ("finishing-a-development-branch", "Use when all tests pass.", []),
        ("skill-creator", "Run evals to test a skill.", []),
        ("run", "Confirms a change works in the app, not just tests.", []),
        ("planning", "Splits work into small tasks, each with its own test.", []),
        ("webapp-testing", "Tests web apps and helps when debugging UI behavior.", ["testing"]),
        ("doc-coauthoring", "Guides people through a structured workflow.", []),
        ("client-fact", "Adds a fact to docs/clients.md.", []),
    ],
)
def test_a_single_word_in_the_description_gives_no_task(name, description, tasks):
    assert skill_tasks(name, description) == tasks


def test_a_phrase_in_the_description_gives_its_task():
    assert skill_tasks("token-sync", "Keeps the design tokens of every screen in step.") == [
        "ui-design"
    ]
    assert skill_tasks("merge-gate", "Asks for a code review before a merge.") == ["code-review"]


def test_a_phrase_stays_inside_one_sentence():
    assert skill_tasks("notes", "Writes code. Review it after.") == []
    assert skill_tasks("notes", "Writes code! Review it after.") == []
    assert skill_tasks("notes", "Writes code review notes.") == ["code-review"]


def test_the_page_names_the_same_tasks_in_the_same_order():
    # words.js TASKS holds the labels; the server sends only these ids.
    text = WORDS_JS.read_text()
    block = re.search(r"export const TASKS = \[(.*?)\];", text, re.S)
    assert block, "words.js has no TASKS"
    assert re.findall(r'\["([a-z-]+)", "[^"]+"\]', block.group(1)) == list(TASK_WORDS)
