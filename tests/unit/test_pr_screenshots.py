"""The pull request screenshot script's pure part: the dropped pictures become a Before/After
table and the template's screenshot box is ticked."""

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("pr_screenshots", ROOT / "scripts/pr_screenshots.py")
pr_screenshots = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(pr_screenshots)
layout = pr_screenshots.layout

URL = "https://github.com/user-attachments/assets"
BOX = "Visible changes have before/after screenshots, checked in both themes."


def dropped(name: str, at: str) -> str:
    """A picture as GitHub writes it when a file is dropped into the description."""
    return f'<img width="404" height="998" alt="{name}" src="{URL}/{at}" />'


def cell(name: str, at: str) -> str:
    return f'<img width="320" alt="{name}" src="{URL}/{at}"/>'


NAMES = ["01-before-light", "02-after-light", "03-before-dark", "04-after-dark"]
BODY = (
    "## How I checked it\n\n- The five checks.\n\n## Checklist\n\n"
    f"- [x] The title says what changes.\n- [ ] {BOX}\n"
    + "\n".join(dropped(name, f"id{i}") for i, name in enumerate(NAMES))
)
TABLE = (
    "| Theme | Before | After |\n| --- | --- | --- |\n"
    f"| Light | {cell(NAMES[0], 'id0')} | {cell(NAMES[1], 'id1')} |\n"
    f"| Dark | {cell(NAMES[2], 'id2')} | {cell(NAMES[3], 'id3')} |\n"
)
LAID_OUT = (
    "## How I checked it\n\n- The five checks.\n\n"
    + TABLE
    + "\n## Checklist\n\n"
    + f"- [x] The title says what changes.\n- [x] {BOX}\n"
)


def test_dropped_pictures_become_a_table_above_the_checklist_and_the_box_is_ticked():
    assert layout(BODY) == LAID_OUT


def test_a_second_run_changes_nothing():
    assert layout(LAID_OUT) == LAID_OUT


def test_pictures_dropped_out_of_order_are_put_in_name_order():
    lines = BODY.split("\n")
    mixed = "\n".join([*lines[:-4], lines[-1], lines[-3], lines[-4], lines[-2]])
    assert layout(mixed) == LAID_OUT


def test_markdown_pictures_are_read_too():
    body = "Words.\n\n" + "\n".join(f"![{name}]({URL}/id{i})" for i, name in enumerate(NAMES))
    assert layout(body) == "Words.\n\n" + TABLE


def test_two_scenes_get_a_scene_column_named_from_the_files():
    names = [
        f"{n:02}-{scene}-{side}-{theme}"
        for n, (scene, theme, side) in enumerate(
            (scene, theme, side)
            for scene in ("remove-preview", "details")
            for theme in ("light", "dark")
            for side in ("before", "after")
        )
    ]
    body = "\n".join(dropped(name, f"id{i}") for i, name in enumerate(names))
    rows = layout(body).splitlines()
    assert rows[0] == "| Scene | Theme | Before | After |"
    assert [row.split(" | ")[0] for row in rows[2:]] == [
        "| Remove preview",
        "| Remove preview",
        "| Details",
        "| Details",
    ]
    assert [row.split(" | ")[1] for row in rows[2:]] == ["Light", "Dark", "Light", "Dark"]


@pytest.mark.parametrize("count", [0, 3, 5])
def test_a_count_that_is_not_fours_is_refused(count):
    body = "Words.\n" + "\n".join(dropped(f"{i:02}-x", f"id{i}") for i in range(count))
    with pytest.raises(ValueError, match="4"):
        layout(body)


def picture_files(folder: Path, names: list[str]) -> None:
    for name in names:
        (folder / name).write_bytes(b"\x89PNG")


def test_a_folder_becomes_attach_arguments_in_name_order_with_the_name_as_alt(tmp_path):
    picture_files(tmp_path, ["03-before-dark.png", "01-before-light.png", "04-after-dark.png"])
    picture_files(tmp_path, ["02-after-light.webp", "notes.txt"])
    args = pr_screenshots.attach_args(tmp_path)
    assert args == [
        arg
        for name in (
            "01-before-light.png",
            "02-after-light.webp",
            "03-before-dark.png",
            "04-after-dark.png",
        )
        for arg in ("--attach", f"{tmp_path / name}#{name.rsplit('.', 1)[0]}")
    ]


@pytest.mark.parametrize("count", [0, 3, 5])
def test_a_folder_that_is_not_fours_is_refused(tmp_path, count):
    picture_files(tmp_path, [f"{i:02}-x.png" for i in range(count)])
    with pytest.raises(ValueError, match="4"):
        pr_screenshots.attach_args(tmp_path)


def test_attached_pictures_lay_out_like_dropped_ones():
    # gh pr edit --attach appends each file as a Markdown picture with the alt text given.
    body = (
        BODY.split(f"- [ ] {BOX}")[0]
        + f"- [ ] {BOX}\n\n"
        + "\n".join(f"![{name}]({URL}/id{i})" for i, name in enumerate(NAMES))
    )
    assert layout(body) == LAID_OUT


def test_an_upload_that_stops_part_way_puts_the_description_back(tmp_path, monkeypatch):
    # gh pr edit --attach keeps the pictures that did upload even when it fails on a later one.
    picture_files(tmp_path, [f"{name}.png" for name in NAMES])
    calls = []

    def fake_run(*args, text=None):
        calls.append((args, text))
        if args[:2] == ("pr", "view"):
            return pr_screenshots.Done(0, '{"number": 7, "url": "u", "body": "Mine"}', "")
        if "--attach" in args:
            return pr_screenshots.Done(1, "", "upload failed")
        return pr_screenshots.Done(0, "", "")

    monkeypatch.setattr(pr_screenshots, "run", fake_run)
    monkeypatch.setattr("sys.argv", ["pr_screenshots.py", "7", "--upload", str(tmp_path)])
    with pytest.raises(SystemExit, match="upload failed"):
        pr_screenshots.main()
    assert calls[-1] == (("pr", "edit", "7", "--body-file", "-"), "Mine")
