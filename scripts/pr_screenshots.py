"""Lay out the screenshots dropped into a pull request's description (docs/development.md,
Pull request screenshots).

    uv run python scripts/pr_screenshots.py [NUMBER] [--upload FOLDER]

Without NUMBER it takes the current branch's pull request. With --upload it first attaches the
pictures in FOLDER to the description (`gh pr edit --attach`), so none need dropping by hand.
The pictures become a Before/After
table above the checklist and the template's screenshot box is ticked. Pictures come in sets of
four, in file-name order: before light, after light, before dark, after dark
(`01-before-light.png` ... `04-after-dark.png`). With more than one set, the words between the
number and `before` name the scene (`05-details-before-light.png`). A second run changes nothing.
Needs `gh`, signed in."""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

ASSET = r"https://github\.com/user-attachments/assets/"
PICTURE = re.compile(
    rf'<img\b[^>]*\bsrc="(?P<src>{ASSET}[^"]+)"[^>]*>'
    rf"|!\[(?P<alt>[^\]]*)\]\((?P<link>{ASSET}[^)\s]+)\)"
)
OLD_HEAD = re.compile(r"^\|(?: Scene \|)? Theme \| Before \| After \|\n\|(?: --- \|)+\n", re.M)
BOX = "Visible changes have before/after screenshots"
SET = 4
KINDS = {".png", ".jpg", ".jpeg", ".gif", ".webp"}


def pictures(body: str) -> list[tuple[str, str]]:
    """Each dropped picture as (name, address), in file-name order when every name is numbered."""
    found = []
    for match in PICTURE.finditer(body):
        alt = match["alt"]
        if alt is None:
            named = re.search(r'\balt="([^"]*)"', match[0])
            alt = named[1] if named else ""
        found.append((alt, match["src"] or match["link"]))
    if all(re.match(r"\d", name) for name, _ in found):
        found.sort(key=lambda picture: picture[0])
    return found


def scene(name: str, number: int) -> str:
    words = re.sub(r"^\d+[-_ ]*", "", name)
    words = re.sub(r"[-_ ]*(before|after)[-_ ]*(light|dark)$", "", words, flags=re.I)
    words = re.sub(r"[-_]+", " ", words).strip()
    return words[:1].upper() + words[1:] if words else str(number)


def table(found: list[tuple[str, str]]) -> str:
    sets = [found[i : i + SET] for i in range(0, len(found), SET)]
    many = len(sets) > 1
    head = ["Scene"] * many + ["Theme", "Before", "After"]
    rows = [head, ["---"] * len(head)]
    for number, group in enumerate(sets, 1):
        cells = [f'<img width="320" alt="{name}" src="{src}"/>' for name, src in group]
        for theme, pair in (("Light", cells[:2]), ("Dark", cells[2:])):
            rows.append([scene(group[0][0], number)] * many + [theme, *pair])
    return "".join(f"| {' | '.join(row)} |\n" for row in rows)


def layout(body: str) -> str:
    """The description with its pictures in one table and the screenshot box ticked."""
    found = pictures(body)
    if not found or len(found) % SET:
        raise ValueError(
            f"Found {len(found)} pictures; they come in sets of {SET}: "
            "before and after, in light and dark."
        )
    kept = []
    for line in OLD_HEAD.sub("", body.replace("\r\n", "\n")).split("\n"):
        if PICTURE.search(line):
            line = "" if line.startswith("|") else PICTURE.sub("", line).strip()
            if not line:
                continue
        kept.append(line)
    text = "\n".join(kept).replace(f"- [ ] {BOX}", f"- [x] {BOX}")
    before, mark, after = text.partition("## Checklist")
    out = (before.rstrip() + "\n\n" if before.strip() else "") + table(found)
    return out + ("\n" + mark + after.rstrip() + "\n" if mark else "")


def attach_args(folder: Path) -> list[str]:
    """`--attach` arguments for the pictures in `folder`, in file-name order, each with its
    name without the extension as alt text, which `layout` reads."""
    files = sorted(f for f in folder.iterdir() if f.suffix.lower() in KINDS)
    if not files or len(files) % SET:
        raise ValueError(
            f"Found {len(files)} pictures in {folder}; they come in sets of {SET}: "
            "before and after, in light and dark."
        )
    return [arg for f in files for arg in ("--attach", f"{f}#{f.stem}")]


class Done(NamedTuple):
    returncode: int
    stdout: str
    stderr: str


def run(*args: str, text: str | None = None) -> Done:
    done = subprocess.run(  # noqa: S603 - the person's own gh, fixed arguments
        ["gh", *args],  # noqa: S607
        input=text,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    return Done(done.returncode, done.stdout, done.stderr)


def gh(*args: str, text: str | None = None) -> str:
    done = run(*args, text=text)
    if done.returncode:
        sys.exit(done.stderr.strip() or f"gh {args[0]} {args[1]} failed")
    return done.stdout


def main() -> None:
    parser = argparse.ArgumentParser(description="Lay out a pull request's screenshots.")
    parser.add_argument("number", nargs="?", help="the pull request; the branch's when left out")
    parser.add_argument("--upload", type=Path, metavar="FOLDER", help="attach these pictures first")
    args = parser.parse_args()
    number = [args.number] if args.number else []
    pull = json.loads(gh("pr", "view", *number, "--json", "number,url,body"))
    if args.upload:
        if pictures(pull["body"]):
            sys.exit("The description has pictures already; run without --upload.")
        try:
            attach = attach_args(args.upload)
        except ValueError as problem:
            sys.exit(str(problem))
        done = run("pr", "edit", str(pull["number"]), *attach)
        if done.returncode:
            # gh keeps the pictures that did upload; put the description back so a rerun works.
            gh("pr", "edit", str(pull["number"]), "--body-file", "-", text=pull["body"])
            sys.exit(
                f"{done.stderr.strip()}\n"
                "Not every picture uploaded, so the description is back as it was. Run it again."
            )
        pull = json.loads(gh("pr", "view", str(pull["number"]), "--json", "number,url,body"))
    try:
        body = layout(pull["body"])
    except ValueError as problem:
        sys.exit(str(problem))
    if body == pull["body"].replace("\r\n", "\n"):
        print(f"Nothing to change: {pull['url']}")
        return
    gh("pr", "edit", str(pull["number"]), "--body-file", "-", text=body)
    print(f"Laid out {len(pictures(body))} pictures: {pull['url']}")


if __name__ == "__main__":
    main()
