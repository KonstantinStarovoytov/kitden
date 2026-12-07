"""Codex's own skills, turned off through the page, leave the real Codex's skill list. Codex
writes them into `<Codex home>/skills/.system` when it starts (docs/clients.md). It runs as
`codex debug prompt-input`, which prints what Codex would send and calls no model, in a sandbox
home; the real home folder is never touched. Run with: pytest -m contract
"""

import os
import re
import subprocess
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from kitden.changes.actions import SKILL_RULE
from kitden.views.inventory import build_inventory
from kitden.web.app import create_app
from tests.contract.conftest import need_command

pytestmark = pytest.mark.contract
ORIGIN = "http://127.0.0.1:47800"
POST = {"Origin": ORIGIN, "X-Tool-Request": "1"}


def codex(home: Path, *args: str) -> str:
    """The real Codex's output in the sandbox home."""
    done = subprocess.run(
        [need_command("codex", home), *args],
        env={**os.environ, "HOME": str(home), "CODEX_HOME": str(home / ".codex")},
        cwd=home,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert done.returncode == 0, f"codex {args}: {done.stdout}\n{done.stderr}"
    return done.stdout


def listed(home: Path) -> set[str]:
    """The skill names in the list Codex would send: lines `- name: ...` or `- name [r0]`."""
    text = codex(home, "debug", "prompt-input", "hi")
    assert "<skills_instructions>" in text, text[:2000]
    return set(re.findall(r"- ([\w-]+)(?::| \[)", text.split("<skills_instructions>", 1)[1]))


def test_an_own_skill_turned_off_leaves_the_list(tmp_path, monkeypatch):
    need_command("codex", tmp_path)
    for name in ("CLAUDE_CONFIG_DIR", "CODEX_HOME"):
        monkeypatch.delenv(name, raising=False)
    home = tmp_path / "home"
    (home / ".codex").mkdir(parents=True)
    if "prompt-input" not in codex(home, "debug", "--help"):
        pytest.skip("this Codex has no `debug prompt-input`")
    before = listed(home)  # Codex writes .system as it starts
    assert {"imagegen", "skill-creator"} <= before, before

    app = create_app(lambda: build_inventory(home), token="tok", port=47800, home=home)
    with TestClient(app, base_url=ORIGIN, follow_redirects=False) as page:
        page.get("/?token=tok")
        items = page.get("/api/items?client=codex&kind=skill&scope=user").json()
        item = next(i["id"] for i in items if i["name"] == "imagegen")
        body = {
            "action": SKILL_RULE,
            "targets": [{"client": "codex", "item": item}],
            "params": {"scope": "all", "state": "off"},
        }
        change = page.post("/api/changes/preview", json=body, headers=POST)
        assert change.status_code == 200, change.text
        applied = page.post(f"/api/changes/{change.json()['id']}/apply", headers=POST).json()
        assert applied["state"] == "verified", applied.get("error")

    after = listed(home)
    assert "imagegen" not in after, after
    assert "skill-creator" in after, after
