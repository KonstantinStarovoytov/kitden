"""docs/test-cases.md stays true to the tests: every browser test file is in it, every test file it
names exists, and every hand case it points to is written out."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOC = ROOT / "docs/test-cases.md"


def _text() -> str:
    return DOC.read_text() if DOC.is_file() else ""


def test_every_browser_test_file_is_named():
    text = _text()
    missing = [p.name for p in sorted((ROOT / "tests/browser").glob("test_*.py"))]
    missing = [name for name in missing if name not in text]
    assert not missing, missing


def test_every_named_test_file_exists():
    named = set(re.findall(r"`((?:tests/[\w/]+/)?test_\w+\.py)", _text()))
    assert named
    for name in named:
        path = ROOT / name if "/" in name else ROOT / "tests/browser" / name
        assert path.is_file(), name


def test_every_hand_case_is_pointed_to_and_written_out():
    text = _text()
    cases = re.findall(r"^### (H\d+)\b", text, re.M)
    assert cases == [f"H{n}" for n in range(1, len(cases) + 1)], cases
    others = re.sub(r"^### H\d+.*$", "", text, flags=re.M)
    pointed = set(re.findall(r"\bH\d+\b", others))
    development = (ROOT / "docs/development.md").read_text()
    assert set(re.findall(r"\bH\d+\b", development)) <= set(cases)
    assert pointed == set(cases), (pointed, cases)
