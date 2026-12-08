"""The checks-and-release workflow (feature 003: FR-001, contracts/release.md)."""

import os
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github/workflows/release.yml"


def test_checks_run_on_pushes_pull_requests_and_tags():
    text = WORKFLOW.read_text()
    assert "pull_request:" in text
    assert 'tags: ["v*"]' in text
    # Every check runs on macOS and on Ubuntu (Linux spec, part 4).
    assert "- os: macos-latest" in text and "- os: ubuntu-latest" in text
    assert "runs-on: ${{ matrix.os }}" in text
    for step in ("uv run ruff check .", "uv run pytest -q", "uv build"):
        assert step in text


def test_release_only_on_a_tag_after_a_green_build():
    text = WORKFLOW.read_text()
    release = text.split("  release:")[1]
    assert "needs: [build, publish]" in release
    assert "startsWith(github.ref, 'refs/tags/')" in release
    assert "contents: write" in release
    assert "gh release create" in release and "--verify-tag" in release
    assert "GH_TOKEN: ${{ github.token }}" in release


def _jobs() -> dict[str, str]:
    """Each job's name and text."""
    body = WORKFLOW.read_text().split("\njobs:\n")[1]
    parts = re.split(r"^  ([a-z-]+):\n", body, flags=re.MULTILINE)[1:]
    return dict(zip(parts[::2], parts[1::2], strict=True))


def test_one_secret_only_where_the_release_app_signs_in_and_least_privilege():
    """PyPI needs no stored token. The release app's key is used only to tag and, in
    kitden-sdlc's publish workflow, by the jobs of the `release` environment."""
    text = WORKFLOW.read_text()
    assert set(re.findall(r"secrets\.\w+", text)) == {"secrets.RELEASE_APP_PRIVATE_KEY"}
    jobs = _jobs()
    assert {name for name, job in jobs.items() if "secrets." in job} == {"autotag", "stores"}
    assert "environment: release" in jobs["autotag"]
    # Only the GitHub release job writes with the job's own token.
    writes = {name for name, job in jobs.items() if re.search(r"^ +contents: write", job, re.M)}
    assert writes == {"release"}
    # Only PyPI's publish job, the MCP Registry (in the stores job) and the job that signs the
    # built files mint an OIDC token.
    assert {name for name, job in jobs.items() if "id-token: write" in job} == {
        "publish",
        "stores",
        "attest",
    }


def test_kitden_sdlc_is_taken_at_one_commit():
    """The two checkouts and the called workflow name the same full commit, never a branch:
    a change in kitden-sdlc reaches a release only through a pull request here."""
    text = WORKFLOW.read_text()
    checkouts = re.findall(r"repository: KonstantinStarovoytov/kitden-sdlc\n +ref: (\S+)", text)
    called = re.findall(r"uses: KonstantinStarovoytov/kitden-sdlc/\S+@(\S+)", text)
    assert len(checkouts) == 2 and len(called) == 1
    (commit,) = set(checkouts + called)
    assert re.fullmatch(r"[0-9a-f]{40}", commit)


def test_the_built_files_get_a_signed_statement_in_a_job_of_their_own():
    """The attest job signs what the build job built. It runs on a tag only, holds no secret,
    is not the job PyPI trusts, and no other job waits for it."""
    jobs = _jobs()
    attest = jobs["attest"]
    assert "startsWith(github.ref, 'refs/tags/')" in attest and "needs: build" in attest
    assert "attestations: write" in attest and "environment:" not in attest
    assert "name: dist" in attest and "subject-path: dist/*" in attest
    action = re.search(r"actions/attest@(\S+)", attest)
    assert action and len(action[1]) == 40
    for name, job in jobs.items():
        needs = re.search(r"^    needs: (.+)$", job, re.M)
        assert name == "attest" or not needs or "attest" not in needs[1]


def test_the_tests_also_run_on_the_oldest_python():
    """The build job runs the newest Python (.python-version). requires-python names the
    oldest: the Ubuntu build job runs the tests on it too, last, in an environment of its own
    outside the checkout, so the steps before it (the start-up time too) are not changed."""
    oldest = re.search(r'requires-python = ">=([\d.]+)"', (ROOT / "pyproject.toml").read_text())
    newest = (ROOT / ".python-version").read_text().strip()
    assert oldest
    steps = _jobs()["build"].split("\n      - ")[1:]
    (step,) = [s for s in steps if s.startswith("name: The tests on the oldest Python")]
    assert steps.index(step) > max(
        i for i, s in enumerate(steps) if "measure-start.py" in s or "pip-audit" in s
    )
    assert "if: runner.os == 'Linux'" in step
    assert f'UV_PYTHON: "{oldest[1]}"' in step
    assert "UV_PROJECT_ENVIRONMENT: ${{ runner.temp }}/" in step
    assert "uv sync --locked" in step and "uv run pytest -q" in step
    assert 'test "$got" = "$UV_PYTHON"' in step
    # The Ubuntu job's name says both Pythons; it is a check main requires.
    assert f"name: Tests (Ubuntu, Python {newest} and {oldest[1]})" in _jobs()["build"]
    assert "oldest-python" not in _jobs()


def test_the_release_check_runs_on_every_pull_request_push_and_tag():
    """kitden-sdlc's release check compares the files with listing.toml before the build."""
    steps = _build_steps()
    clear, checkout, check = (
        next(i for i, s in enumerate(steps) if marker in s)
        for marker in (
            "rm -rf .kitden-sdlc",
            "repository: KonstantinStarovoytov/kitden-sdlc",
            "release_check.py",
        )
    )
    assert clear < checkout < check < next(i for i, s in enumerate(steps) if "uv build" in s)
    assert "persist-credentials: false" in steps[checkout]
    assert '--tag "$GITHUB_REF_NAME"' in steps[check]
    for i in (clear, checkout, check):
        assert "if: runner.os == 'macOS'\n" in steps[i]
    assert (ROOT / "listing.toml").is_file()


def test_pypi_publish_is_its_own_job_between_build_and_release():
    text = WORKFLOW.read_text()
    publish = text.split("  publish:")[1].split("  release:")[0]
    assert "needs: build" in publish
    assert "startsWith(github.ref, 'refs/tags/')" in publish
    assert "environment: pypi" in publish
    assert "id-token: write" in publish
    assert "uv publish" in publish and "--trusted-publishing always" in publish
    release = text.split("  release:")[1]
    assert "needs: [build, publish]" in release


def _build_steps() -> list[str]:
    build = WORKFLOW.read_text().split("  build:")[1].split("  publish:")[0]
    return build.split("\n      - ")[1:]


def test_the_release_text_is_the_notes_file():
    release = WORKFLOW.read_text().split("  release:")[1]
    assert '--notes-file "docs/releases/$GITHUB_REF_NAME.md"' in release
    assert "--generate-notes" not in release


def test_the_release_is_named_by_the_first_heading_of_its_notes():
    release = WORKFLOW.read_text().split("  release:")[1]
    assert """sed -n '1s/^# //p' "docs/releases/$GITHUB_REF_NAME.md\"""" in release
    # No heading, or an empty one: the old name.
    assert 'if [ -z "$title" ]; then title="Kitden ${GITHUB_REF_NAME#v}"; fi' in release
    assert '--title "$title"' in release
    assert "${{" not in release.split("run: |")[1].split("env:")[0]


def test_the_title_line_reads_a_heading_and_falls_back(tmp_path):
    """The step's own shell lines, run on a notes file."""
    release = WORKFLOW.read_text().split("  release:")[1]
    lines = release.split("run: |\n")[1].split("          gh release create")[0]
    script = "\n".join(line.strip() for line in lines.splitlines() if not line.startswith("#"))
    for first, want in (
        (
            "# Kitden 0.11.0 — choose which clients\n\nText\n",
            "Kitden 0.11.0 — choose which clients",
        ),
        ("Plain first line\n", "Kitden 0.11.0"),
        ("#\n", "Kitden 0.11.0"),
        ("# \n", "Kitden 0.11.0"),
        ("", "Kitden 0.11.0"),
    ):
        (tmp_path / "docs/releases").mkdir(parents=True, exist_ok=True)
        (tmp_path / "docs/releases/v0.11.0.md").write_text(first)
        out = subprocess.run(
            ["bash", "-c", script + '\nprintf %s "$title"'],
            cwd=tmp_path,
            env={"GITHUB_REF_NAME": "v0.11.0", "PATH": os.environ["PATH"]},
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        assert out == want


def test_a_tag_without_notes_stops_before_pypi():
    """The build job checks the notes file; publish needs build, so nothing reaches PyPI first."""
    steps = [s for s in _build_steps() if 'docs/releases/$GITHUB_REF_NAME.md"' in s]
    assert len(steps) == 1
    assert "if: runner.os == 'macOS' && startsWith(github.ref, 'refs/tags/')" in steps[0]
    assert 'test -s "docs/releases/$GITHUB_REF_NAME.md"' in steps[0]
    assert "exit 1" in steps[0]
    publish = WORKFLOW.read_text().split("  publish:")[1].split("  release:")[0]
    assert "needs: build" in publish


def test_the_build_runs_every_check_the_project_has():
    """The page's tests, a coverage floor, the start-time budget and a dependency audit run on
    every push, as the Python tests do; the tools are pinned."""
    steps = _build_steps()
    text = "\n".join(steps)
    assert "actions/setup-node@" in text and 'node-version: "25"' in text
    assert "node --test tests/frontend/*.test.mjs" in text
    # A page test that prints an error and still passes fails the step, as a failed test does.
    pages = next(s for s in steps if "node --test" in s)
    assert "set -o pipefail" in pages and "exit 1" in pages
    assert "grep -q -E '^[A-Za-z]*Error'" in pages
    assert "uv run pytest -q --cov=kitden --cov-fail-under=" in text
    assert "uv run python scripts/measure-start.py" in text
    assert "pip-audit==" in text
    # Pinned to a commit, as the other actions are.
    node = next(s for s in steps if "actions/setup-node@" in s)
    assert len(node.split("@")[1].split()[0]) == 40


def test_only_the_macos_job_builds_and_uploads_the_package():
    """publish and release take one dist artifact, so the Ubuntu job builds nothing."""
    steps = _build_steps()
    for marker in ("uv build", "scripts/check-dist.sh dist", "actions/upload-artifact@"):
        (step,) = [s for s in steps if marker in s]
        assert "if: runner.os == 'macOS'" in step


def test_ubuntu_runs_one_real_keyring_round_trip():
    (step,) = [s for s in _build_steps() if "test_real_keyring.py" in s]
    assert "if: runner.os == 'Linux'" in step
    assert "KITDEN_REAL_KEYRING=1" in step and "gnome-keyring-daemon --unlock" in step


def test_autotag_clears_the_kitden_sdlc_folder_and_may_write_workflows():
    """As the build job does, the folder is removed before kitden-sdlc is checked out. The
    release app's token may write workflows: GitHub refuses an app's new tag whose commits
    change .github/workflows otherwise."""
    steps = _jobs()["autotag"].split("\n      - ")[1:]
    clear, checkout, sign_in = (
        next(i for i, s in enumerate(steps) if marker in s)
        for marker in (
            "rm -rf .kitden-sdlc",
            "repository: KonstantinStarovoytov/kitden-sdlc",
            "actions/create-github-app-token@",
        )
    )
    assert clear < checkout < sign_in
    assert "permission-contents: write" in steps[sign_in]
    assert "permission-workflows: write" in steps[sign_in]


SCENES = ROOT / ".github/workflows/scenes.yml"


def test_scenes_record_on_pull_requests_that_touch_the_page_or_the_recorder():
    """The README pictures are made again on every such pull request; nothing is committed."""
    text = SCENES.read_text()
    assert "\non:\n  pull_request:\n    paths:\n" in text
    paths = text.split("    paths:\n")[1].split("\n\n")[0].splitlines()
    assert [p.strip().removeprefix("- ").strip('"') for p in paths] == [
        "src/kitden/**",
        "scripts/record_readme.py",
        "scripts/record_scenes.py",
        "scripts/readme_demo.py",
        "tests/conftest.py",
        "tests/offline.py",
    ]
    assert "\npermissions: {}\n" in text
    job = text.split("\njobs:\n")[1]
    assert job.startswith("  scenes:\n")
    assert "contents: read" in job and "contents: write" not in text
    assert "timeout-minutes: 15" in job
    assert "persist-credentials: false" in job
    assert "python scripts/record_readme.py\n" in job and "--only" not in job
    assert "if: always()" in job and "name: scenes" in job and "docs/images/readme/" in job
    install = job.index("name: Install the recorder's tools")
    assert "run: brew install ffmpeg webp\n" in job[install:]
    assert install < job.index("name: Which recorder tools the runner has")
    assert install < job.index("python scripts/record_readme.py")


def test_scenes_use_no_secrets_and_pin_every_action_by_sha():
    text = SCENES.read_text()
    assert "secrets." not in text
    uses = re.findall(r"^\s+(?:- )?uses: (\S+)", text, flags=re.MULTILINE)
    assert uses
    for use in uses:
        assert re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", use), use


def test_a_pull_request_may_not_change_the_measurement_and_kitden_together():
    build = _jobs()["build"]
    name = "      - name: The measurement changes alone\n"
    step = build.split(name)[1].split("\n      - ")[0]
    assert "if: github.event_name == 'pull_request' && runner.os == 'Linux'" in step
    assert 'git fetch --no-tags --quiet --depth=2 origin "$GITHUB_SHA"' in step
    assert "git diff --no-renames --name-only HEAD^1 HEAD" in step
    measurement = (
        "scripts/measure-use.py|.github/workflows/use.yml|tests/fixtures/fake_mcp/echo_server.py"
    )
    assert f"grep -qxF -e {measurement.replace('|', ' -e ')}" in step
    assert "grep -q '^src/kitden/'" in step
    assert "exit 1" in step
