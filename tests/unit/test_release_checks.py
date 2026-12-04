"""The 24 checks against the real clients in docs/development.md, and the shape kitden-sdlc's
release prep reads in docs/development.md, "Check before a release"
(scripts/release_apply.py, `hand_checks`)."""

import re
from pathlib import Path

ROOT = Path(__file__).parents[2]
DEVELOPMENT = (ROOT / "docs/development.md").read_text()
SECTION = DEVELOPMENT.split("\n## Check before a release\n")[1].split("\n## ")[0]
CASES = (ROOT / "docs/test-cases.md").read_text()
CHECKS = DEVELOPMENT.split("\n## Checks against the real clients\n")[1].split("\n## ")[0]
ROWS = re.findall(r"^\| (\d+) \| .+? \| (test|signed-in client|by hand) \| (.+?) \|$", CHECKS, re.M)
AREAS = ("the Kitden gateway", "puts back items", "secrets")  # words release prep knows


def test_the_table_has_each_of_the_24_checks_once():
    assert [int(number) for number, _, _ in ROWS] == list(range(1, 25))


def test_each_check_for_a_signed_in_client_names_its_hand_case():
    waiting = [proof for _, fate, proof in ROWS if fate == "signed-in client"]
    assert waiting
    for proof in waiting:
        assert re.match(r"By hand: H\d+", proof), proof


def test_every_test_the_table_names_exists():
    named = re.findall(r"`(tests/[\w/]+\.py)::(\w+)`", CHECKS)
    assert len(named) >= 19
    for path, name in named:
        assert f"def {name}(" in (ROOT / path).read_text(), (path, name)


def test_the_section_keeps_the_shape_release_prep_reads():
    groups = SECTION.split("Before a release that")[1:]
    assert len(groups) >= len(AREAS)
    for area in AREAS:
        assert any(area in group.split(".")[0] for group in groups), area
    for group in groups:
        assert re.search(r"\bH\d+\b", group), group[:80]


def test_not_run_yet_is_gone():
    assert "Not run yet" not in DEVELOPMENT
    assert "Not run yet" not in CASES
