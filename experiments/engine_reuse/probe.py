"""Exercise release binaries against fixtures only, in a temporary macOS sandbox."""

import hashlib
import json
import platform
import subprocess
import sys
import tarfile
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from .reports import cost_summary, skill_summary

# Official release archive digests, checked 2026-12-19. See README for the sources.
ARCHIVES = {
    "skillshare_0.38.7_darwin_arm64.tar.gz": (
        "191de7692da4d399306a74d2f1fc39f10b2f2b17f62524bc2a8444cc73a9417f"
    ),
    "CodexBarCLI-v0.87.0-macos-arm64.tar.gz": (
        "caebb298fd9fb7f1f6b9cece5ded88d64858af15c55448e7ddb09356048a4c21"
    ),
}
PROFILE = """(version 1)
(allow default)
(deny network*)
(deny file-read* (subpath "/Users") (subpath "/Volumes"))
(deny file-write*)
(allow file-write* (subpath (param "SCRATCH")) (literal "/dev/null"))
(deny mach-lookup (global-name "com.apple.securityd") (global-name "com.apple.securityd.xpc"))
"""


def unpack(archives: Path, root: Path) -> None:
    for name, digest in ARCHIVES.items():
        with (archives / name).open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                raise ValueError(f"Unexpected digest for {name}")
            stream.seek(0)
            with tarfile.open(fileobj=stream) as archive:
                for part in archive:
                    if part.name in {"skillshare", "CodexBarCLI"} or part.name.startswith(
                        "CodexBar_CodexBarCore.bundle/"
                    ):
                        archive.extract(part, root, filter="data")


def project_fixture(project: Path) -> None:
    source = project / ".skillshare"
    local = project / ".agents/skills"
    for folder, names in [
        (source / "skills", ["lint", "review", "notes"]),
        (local, ["review", "private"]),
    ]:
        for name in names:
            skill = folder / name
            skill.mkdir(parents=True)
            description = "Private edit" if folder == local else "Shared example"
            (skill / "SKILL.md").write_text(
                f"---\nname: {name}\ndescription: {description}\n---\nTest only.\n"
            )
    (local / "lint").symlink_to("../../.skillshare/skills/lint")
    (source / "config.yaml").write_text(
        "targets:\n  - name: agents\n    skills:\n      path: .agents/skills\n"
    )


def usage_fixture(home: Path) -> None:
    """Synthetic input for the CodexBar test parser, no messages or credentials."""
    now = datetime.now(UTC)
    directory = home / ".codex/sessions" / now.strftime("%Y/%m/%d")
    directory.mkdir(parents=True, exist_ok=True)
    records = [
        ("turn_context", {"model": "gpt-5.4"}),
        (
            "event_msg",
            {
                "type": "token_count",
                "info": {
                    "model": "gpt-5.4",
                    "last_token_usage": {
                        "input_tokens": 12000,
                        "cached_input_tokens": 0,
                        "output_tokens": 0,
                    },
                },
            },
        ),
    ]
    with (directory / "fixture.jsonl").open("w") as stream:
        for kind, payload in records:
            print(
                json.dumps(
                    {
                        "timestamp": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "type": kind,
                        "payload": payload,
                    }
                ),
                file=stream,
            )


def files(folder: Path) -> dict:
    return {
        str(p.relative_to(folder)): p.readlink() if p.is_symlink() else p.read_bytes()
        for p in folder.rglob("*")
        if p.is_symlink() or p.is_file()
    }


def run(archives: Path, root: Path) -> dict:
    unpack(archives, root)
    project, scratch = root / "project", root / "scratch"
    home = scratch / "home"
    home.mkdir(parents=True)
    project_fixture(project)
    before = files(project)
    env = {
        "HOME": str(home),
        "CFFIXED_USER_HOME": str(home),
        "TMPDIR": str(scratch),
        "CODEX_HOME": str(home / ".codex"),
        "PATH": "/usr/bin:/bin",
        "XDG_DATA_HOME": str(home / ".local/share"),
        "XDG_CACHE_HOME": str(home / ".cache"),
        "XDG_CONFIG_HOME": str(home / ".config"),
    }

    def call(binary: str, *args: str):
        result = subprocess.run(  # noqa: S603
            [
                "/usr/bin/sandbox-exec",
                "-D",
                f"SCRATCH={scratch}",
                "-p",
                PROFILE,
                str(root / binary),
                *args,
            ],
            env=env,
            cwd=project,
            capture_output=True,
            timeout=30,
            check=True,
        )
        return json.loads(result.stdout)

    status = call("skillshare", "status", "-p", "--json")
    diff = call("skillshare", "diff", "-p", "--json")
    skills = skill_summary(status, diff)
    if skills["differences"] != {"review": "review", "private": "keep local", "notes": "missing"}:
        raise ValueError("Unexpected skill comparison")
    args = ("cost", "--provider", "codex", "--format", "json", "--summary-only", "--days", "7")
    empty = cost_summary(call("CodexBarCLI", *args))
    usage_fixture(home)
    probes = []
    for _ in range(4):
        summary = cost_summary(call("CodexBarCLI", *args, "--refresh"))
        probes.append(summary)
        if summary["coverage"] == "complete" and summary["tokens"] == 12000:
            break
    if files(project) != before:
        raise ValueError("The test project changed")
    if (
        empty["tokens"] not in (0, None)
        or probes[-1]["tokens"] != 12000
        or probes[-1]["coverage"] != "complete"
    ):
        raise ValueError("Unexpected token total")
    return {"skills": skills, "empty": empty, "scans": probes, "project_unchanged": True}


if __name__ == "__main__":
    if platform.system() != "Darwin" or platform.machine() != "arm64":
        sys.exit("This trial requires macOS on Apple silicon.")
    if len(sys.argv) != 2:
        sys.exit("Pass a directory with both pinned release archives.")
    with tempfile.TemporaryDirectory(dir="/private/tmp") as tmp:
        print(json.dumps(run(Path(sys.argv[1]), Path(tmp)), indent=2))
