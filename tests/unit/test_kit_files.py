"""A Kit with files: the package format, read and written (no disk but one digest check)."""

import hashlib
import json
import logging
import time
from pathlib import Path

import pytest

from kitden import kit_files
from kitden.changes.copy_folder import digest
from kitden.kit_files import (
    FORMAT,
    MAX_BYTES,
    PackageSkill,
    clean_name,
    compare_files,
    declared_name,
    export_package,
    files_digest,
    name_problem,
    package_file,
    read_kit_document,
    runs_commands,
)
from kitden.kits import (
    KitError,
    KitPlugin,
    KitServer,
    KitSkill,
    LocalScope,
    LocalSkill,
    export_kit,
    parse_kit,
)
from kitden.views.words import KIT_REASON, KIT_STATUS
from tests.conftest import quick

SAMPLE = Path(__file__).parents[1] / "fixtures" / "kits" / "review-kit.json"
COMMIT = "a" * 40
# An invented private marker: an error or a log line must never repeat it.
MARK = "zqx-private-marker-4417"
NOTES = "---\nname: notes\n---\nÜber alles.\r\n"


def file_row(path, text="x\n", **over):
    raw = text.encode("utf-8", "surrogatepass")
    row = {"path": path, "size": len(raw), "sha256": hashlib.sha256(raw).hexdigest(), "text": text}
    row.update(over)
    return row


def skill_row(name="notes", *files):
    md = NOTES.replace("notes", name)
    return {"name": name, "files": list(files) or [file_row("SKILL.md", md)]}


def package(*skills, kit=None, **top):
    doc = {"format": FORMAT, "version": 1, "kit": kit, "skills": list(skills) or [skill_row()]}
    doc.update(top)
    return json.dumps(doc)


def kit_row(name, kind="skill"):
    if kind == "plugin":
        return {"kind": "plugin", "name": name, "repo": "demo-owner/team-tools"}
    return {"kind": "skill", "name": name, "repo": "demo-owner/x", "commit": COMMIT, "path": "."}


def kit_text(*rows):
    return json.dumps({"version": 1, "items": list(rows)})


def refused(raw, caplog) -> str:
    """read_kit_document must fail with a fixed message and no earlier error riding along."""
    caplog.set_level(logging.DEBUG)
    with pytest.raises(KitError) as caught:
        read_kit_document(raw)
    assert caught.value.__context__ is None and caught.value.__cause__ is None
    assert MARK not in str(caught.value) and MARK not in caplog.text
    return str(caught.value)


# --- Written, then read ---------------------------------------------------------------------


def test_export_then_read_gives_the_same_document():
    kit = export_kit([KitSkill("release-notes", "demo-owner/review-skills", COMMIT, "skills/x")])
    skill = PackageSkill("notes", (package_file("SKILL.md", NOTES),))
    text = export_package(kit, [skill], "Фронтенд")
    doc = read_kit_document(text)
    assert doc.kit == parse_kit(kit)
    assert doc.skills == (skill,)
    assert doc.name == "Фронтенд"
    assert doc.rows() == 2 and doc.package
    assert text.endswith("\n") and "Über" in text and "\\r\\n" in text
    assert export_package(kit, [skill], "Фронтенд").encode() == text.encode()
    assert read_kit_document(text.encode()) == doc


def test_rows_and_identities_follow_the_format():
    kit = export_kit(
        [
            KitSkill("Review", "demo-owner/x", COMMIT, "."),
            KitPlugin("notes", "Demo-Owner/Team-Tools"),
            KitServer("io.github.example/files"),
        ]
    )
    skills = [
        PackageSkill(n, (package_file("SKILL.md", NOTES.replace("notes", n)),))
        for n in ("notes", "a")
    ]
    doc = read_kit_document(export_package(kit, skills))
    rows = kit_files.rows_of(doc)
    assert rows == (*parse_kit(kit).items, *doc.skills) and len(rows) == doc.rows()
    assert [row.name for row in doc.skills] == ["a", "notes"]
    assert [kit_files.identity(row) for row in rows] == [
        ("skill", "review"),
        ("plugin", "demo-owner/team-tools", "notes"),
        ("mcp", "io.github.example/files"),
        ("skill", "a"),
        ("skill", "notes"),
    ]
    # A skill is the same one as a reference or as files, whatever its case.
    assert kit_files.identity(rows[0]) == kit_files.identity(PackageSkill("review", ()))
    # A Kit without files has its references alone.
    assert kit_files.rows_of(read_kit_document(kit)) == parse_kit(kit).items


def test_an_empty_name_is_not_written():
    skill = PackageSkill("notes", (package_file("SKILL.md", NOTES),))
    top = json.loads(export_package(None, [skill]))
    assert "name" not in top
    assert top["kit"] is None
    assert list(top) == ["format", "version", "kit", "skills"]


def test_skills_and_files_are_written_in_a_fixed_order():
    a = PackageSkill("b-skill", (package_file("z.md", "z"), package_file("SKILL.md", "x")))
    b = PackageSkill("A-skill", (package_file("SKILL.md", "y"),))
    top = json.loads(export_package(None, [a, b]))
    assert [s["name"] for s in top["skills"]] == ["A-skill", "b-skill"]
    assert [f["path"] for f in top["skills"][1]["files"]] == ["SKILL.md", "z.md"]


def padded(size: int) -> bytes:
    body = kit_text(kit_row("x")).encode()
    return body[:-1] + b" " * (size - len(body)) + b"}"


@pytest.mark.parametrize(
    "raw",
    [
        SAMPLE.read_bytes(),
        SAMPLE.read_text(),
        padded(70 * 1024),
        '{"version": 1, "version": 1, "items": []}',
        '{"version": 2, "items": []}',
        kit_text(kit_row("x"))[:-1] + ', "name": "x"}',
        "[1]",
        "not json",
        b"\xff",
    ],
)
def test_a_plain_kit_reads_as_before(raw):
    try:
        want = parse_kit(raw)
    except KitError as error:
        with pytest.raises(KitError) as caught:
            read_kit_document(raw)
        assert str(caught.value) == str(error)
    else:
        doc = read_kit_document(raw)
        assert (doc.kit, doc.skills, doc.name, doc.package) == (want, (), "", False)
        assert doc.rows() == len(want.items)


def test_files_digest_is_the_folder_digest(tmp_path):
    files = [
        package_file("SKILL.md", NOTES),
        package_file("a-b.md", "one"),
        package_file("a/b.md", "two"),
        package_file("B.json", "{}"),
    ]
    for f in files:
        (tmp_path / f.path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / f.path).write_bytes(f.text.encode())
    assert files_digest(files) == digest(tmp_path)
    assert files_digest(list(reversed(files))) == digest(tmp_path)


# --- Hostile packages -----------------------------------------------------------------------

SKILL_MD = file_row("SKILL.md", NOTES)
TOP = "The top level must have format, version, kit and skills, and may have name."


def one(*files):
    return package(skill_row("notes", *files))


def with_md(*files):
    return one(SKILL_MD, *files)


def many(name: str, count: int) -> dict:
    md = file_row("SKILL.md", NOTES.replace("notes", name))
    return skill_row(name, md, *(file_row(f"f{i}.md") for i in range(count - 1)))


def deep_kit() -> str:
    deep = "[" * 100_000 + "]" * 100_000
    return package()[:-1].replace('"kit": null', f'"kit": {deep}') + "}"


def big_size() -> str:
    return with_md(file_row("a.md")).replace('"size": 2', '"size": ' + "9" * 5000)


def too_large() -> str:
    text = package()
    return text[:-1] + " " * (MAX_BYTES - len(text.encode()) + 1) + "}"


# Every hostile package and its fixed reason (also sent to the routes, test_api_kits).
HOSTILE = [
    (with_md(file_row("..")), "Skill 1, file 2: path is not valid."),
    (with_md(file_row("/abs.md")), "Skill 1, file 2: path is not valid."),
    (with_md(file_row("a\\b.md")), "Skill 1, file 2: path is not valid."),
    (with_md(file_row(".git/x.md")), "Skill 1, file 2: path is not valid."),
    (with_md(file_row("a//b.md")), "Skill 1, file 2: path is not valid."),
    (with_md(file_row("run.sh")), "Skill 1, file 2: path is not valid."),
    (with_md(file_row(7)), "Skill 1, file 2: path is not valid."),
    (with_md(file_row("A.md"), file_row("a.md")), "Skill 1 repeats a file path."),
    (with_md(file_row("Docs/a.md"), file_row("docs/b.md")), "Skill 1 repeats a file path."),
    (with_md(file_row("a.md"), file_row("a.md")), "Skill 1 repeats a file path."),
    (with_md(file_row("a.md"), file_row("a.md/b.md")), "Skill 1 uses a file as a folder."),
    (with_md(file_row("a.md/b.md"), file_row("a.md")), "Skill 1 uses a file as a folder."),
    (one(file_row("skill.md", NOTES)), "Skill 1 must have one SKILL.md, at its top."),
    (one(file_row("a.md")), "Skill 1 must have one SKILL.md, at its top."),
    (with_md(file_row("x/SKILL.md")), "Skill 1 holds more than one skill or a plugin."),
    (
        with_md(file_row(".claude-plugin/plugin.json", "{}")),
        "Skill 1 holds more than one skill or a plugin.",
    ),
    (with_md(file_row("a.md", size=1.0)), "Skill 1, file 2: size is not valid."),
    (with_md(file_row("a.md", size=True)), "Skill 1, file 2: size is not valid."),
    (with_md(file_row("a.md", size=-1)), "Skill 1, file 2: size is not valid."),
    (with_md(file_row("a.md", size=3)), "Skill 1, file 2: size does not match the text."),
    (
        with_md(file_row("a.md", sha256="0" * 64)),
        "Skill 1, file 2: sha256 does not match the text.",
    ),
    (with_md(file_row("a.md", "\u0000")), "Skill 1, file 2: text is not plain text."),
    (with_md(file_row("a.md", "\ud800")), "Skill 1, file 2: text is not plain text."),
    (with_md(file_row("a.md") | {"text": 7}), "Skill 1, file 2: text is not plain text."),
    (
        one(file_row("SKILL.md", "---\nname: other\n---\n")),
        "Skill 1: SKILL.md names another skill.",
    ),
    (
        one(file_row("SKILL.md", "---\nname: notes\nname: notes\n---\n")),
        "Skill 1: SKILL.md names another skill.",
    ),
    (too_large(), "The file is larger than 2 MiB."),
    (
        with_md(*(file_row(f"f{i}.md") for i in range(100))),
        "Skill 1: files must be a list of 1 to 100 entries.",
    ),
    (package(many("a", 51), many("b", 50)), "The file holds more than 100 files."),
    (
        package(
            *(skill_row(f"s{i}") for i in range(21)),
            kit=json.loads(kit_text(*(kit_row(f"k{i}") for i in range(30)))),
        ),
        "The file holds more than 50 items.",
    ),
    (package(format="x"), "This file is not a Kit."),
    (package(format=1), "This file is not a Kit."),
    (package(version=2), "version must be the number 1."),
    (package(version=1.0), "version must be the number 1."),
    (package(name=None), "name is not valid."),
    (package(name=""), "name is not valid."),
    (package(name="a‮b"), "name is not valid."),
    (package(extra=1), TOP),
    (json.dumps({"format": FORMAT, "version": 1, "skills": []}), TOP),
    (package()[:-1] + ', "name": "a", "name": "b"}', "The file repeats a field."),
    (package()[:-1] + ', "name": "a", "\\u006eame": "b"}', "The file repeats a field."),
    (
        package().replace('"name": "notes"', '"name": "notes", "name": "x"'),
        "Skill 1 repeats a field.",
    ),
    (
        package(kit=json.loads(kit_text(kit_row("Notes")))),
        "Skill 1 repeats a name in this file.",
    ),
    (package(skill_row("notes"), skill_row("Notes")), "Skill 2 repeats a name in this file."),
    (package(kit=[]), "kit must be a Kit or null."),
    (package(kit={"version": 2, "items": []}), "kit: version must be the number 1."),
    (
        package(kit={"version": 1, "items": [{"kind": "x"}]}),
        "kit: Row 1: kind must be skill, plugin or mcp.",
    ),
    (
        json.dumps({"format": FORMAT, "version": 1, "kit": None, "skills": []}),
        "skills must be a list of 1 to 50 entries.",
    ),
    (package(skills={}), "skills must be a list of 1 to 50 entries."),
    (package(skills=[[]]), "Skill 1 must have exactly the fields name and files."),
    (
        package(skills=[{"name": "notes"}]),
        "Skill 1 must have exactly the fields name and files.",
    ),
    (package(skill_row("../x")), "Skill 1: name is not valid."),
    (
        package(skill_row("notes") | {"files": []}),
        "Skill 1: files must be a list of 1 to 100 entries.",
    ),
    (
        with_md({"path": "a.md"}),
        "Skill 1, file 2 must have exactly the fields path, size, sha256 and text.",
    ),
    (big_size(), "The file is not valid JSON."),
]


@pytest.mark.parametrize(("raw", "says"), HOSTILE)
def test_a_hostile_package_is_refused_with_a_fixed_reason(raw, says, caplog):
    assert refused(raw, caplog) == says


def test_a_deep_nest_is_refused(caplog):
    # Python 3.14 reads this nest and a later rule refuses it; 3.13 runs out of depth reading.
    assert refused(deep_kit(), caplog) in (
        "kit must be a Kit or null.",
        "The file is not valid JSON.",
    )


def test_a_deep_nest_inside_the_kit_gets_the_kits_words(caplog):
    deep = '{"a": ' * 9_000 + "1" + "}" * 9_000
    inner = '{"version": 1, "items": [{"kind": "mcp", "registry": ' + deep + "}]}"
    raw = package()[:-1].replace('"kit": null', f'"kit": {inner}') + "}"
    assert refused(raw, caplog) in (
        "kit: Row 1: registry must be text.",
        "The file is not valid JSON.",
    )


def test_a_file_skill_may_share_a_plugin_rows_name():
    doc = read_kit_document(
        package(skill_row("lint"), kit=json.loads(kit_text(kit_row("lint", "plugin"))))
    )
    assert doc.kit is not None and doc.kit.items == (KitPlugin("lint", "demo-owner/team-tools"),)
    assert [s.name for s in doc.skills] == ["lint"]


@pytest.mark.parametrize(
    "raw",
    [
        package(skill_row(f"{MARK}/x")),
        package(name=f"a\n{MARK}"),
        with_md(file_row(f"{MARK}.sh")),
        with_md(file_row(f"{MARK}.md", size=1)),
        with_md(file_row(f"{MARK}.md", f"{MARK}\u0000")),
        one(file_row("SKILL.md", f"---\nname: {MARK}\n---\n")),
        package(kit={"version": 1, "items": [{"kind": MARK}]}),
        package(format=MARK),
        package(**{MARK: 1}),
    ],
)
def test_no_value_from_the_package_comes_back(raw, caplog):
    refused(raw, caplog)


def test_export_refuses_what_the_reader_refuses(caplog):
    caplog.set_level(logging.DEBUG)
    bad = PackageSkill("notes", (package_file("SKILL.md", f"---\nname: {MARK}\n---\n"),))
    for args in ((None, [bad]), (None, []), (f"{{{MARK}", [bad])):
        with pytest.raises(KitError) as caught:
            export_package(*args)
        assert MARK not in str(caught.value)
    with pytest.raises(KitError):
        export_package(None, [PackageSkill("notes", (package_file("SKILL.md", NOTES),))], "a\nb")
    assert MARK not in caplog.text


# --- The small rules ------------------------------------------------------------------------


def test_name_problem():
    assert name_problem("Code review") is None
    assert name_problem("Фронтенд") is None
    assert name_problem("a" * 60) is None
    assert name_problem("a" * 61) == "length"
    assert name_problem(" ") == "length"
    assert name_problem("") == "length"
    assert name_problem("a\nb") == "control"
    assert name_problem("a⁦b") == "control"
    assert name_problem("a b") == "control"
    assert name_problem("ghp_" + "a" * 36) == "secret"
    assert clean_name(" é ") == "é"
    assert clean_name("é") == "é"


# The page's copy of the rule (kit-share.js nameProblem) reads the same table.
NAME_RULE = json.loads((SAMPLE.parent / "name-rule.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize(("name", "problem"), NAME_RULE)
def test_name_rule_table(name, problem):
    assert name_problem(name) == problem


def test_declared_name():
    assert declared_name("Just text.\n") == ("none", None)
    assert declared_name("---\ndescription: x\n---\n") == ("none", None)
    assert declared_name("---\nname: x\n---\nBody.\n") == ("one", "x")
    assert declared_name('---\nname: "x"\n---\n') == ("one", "x")
    assert declared_name("---\nname: x\nname: x\n---\n") == ("unclear", None)
    assert declared_name("---\nname:\n---\n") == ("unclear", None)
    assert declared_name("---\nname: ''\n---\n") == ("unclear", None)
    # Kitden's two readers would read these differently.
    assert declared_name("---\nname: x # note\n---\n") == ("unclear", None)
    assert declared_name("Intro\n---\nname: x\n---\n") == ("unclear", None)
    assert declared_name("---\nname: 'x\n---\n") == ("unclear", None)


def test_runs_commands():
    def skill(text, path="SKILL.md"):
        files = [package_file(path, text)]
        if path != "SKILL.md":
            files.insert(0, package_file("SKILL.md", "---\nname: x\n---\n"))
        return PackageSkill("x", tuple(files))

    assert runs_commands(skill("---\nname: x\nhooks:\n  a: b\n---\n"))
    assert runs_commands(skill("Diff: !`git diff`", "a.md"))
    assert runs_commands(skill("!`git diff`", "a.markdown"))
    assert runs_commands(skill("```!\nls\n```\n", "a.md"))
    assert not runs_commands(skill("KEY=!`x`", "a.md"))
    assert not runs_commands(skill("Diff: !`git diff`", "a.txt"))
    assert not runs_commands(skill("---\nname: x\n---\nPlain text.\nhooks: none\n"))
    assert not runs_commands(skill("---\nname: x\n  hooks: 1\n---\n"))


def test_path_rules():
    assert kit_files.path_ok("SKILL.md") and kit_files.path_ok("docs/a b.md") is False
    assert kit_files.path_ok("docs/a-b.MD") and kit_files.path_ok(".github/x.yml")
    assert not kit_files.path_ok("a" * 100 + "/" + "b" * 101 + ".md")
    assert kit_files.path_ok("/".join(["a"] * 12) + ".md")
    assert not kit_files.path_ok("/".join(["a"] * 13) + ".md")
    assert not kit_files.path_ok("/".join(["a" * 90] * 6) + ".md")  # longer than 512
    assert kit_files.tree_problem(["SKILL.md", "a.md"]) is None
    assert kit_files.tree_problem(["SKILL.md", "skill.md/a.md"]) == "repeat"
    assert kit_files.tree_problem(["Skill.md"]) == "skill-md"


def test_compare_files_states():
    scope = LocalScope(
        skills={
            "a": [LocalSkill(readable=True, enabled=True, source="unknown", content="different")],
            "B": [LocalSkill(readable=True, enabled=True, source="unknown", content="same")],
        }
    )
    skills = [PackageSkill(n, (package_file("SKILL.md", "x"),)) for n in ("a", "b", "c")]
    rows = compare_files(skills, scope, 3)
    assert [r.key for r in rows] == ["yours", "same", "missing"]
    assert [r.ordinal for r in rows] == [3, 4, 5]
    assert [r.can_proceed for r in rows] == [False, False, True]
    assert [r.status for r in rows] == [
        KIT_STATUS["yours"],
        KIT_STATUS["same"],
        KIT_STATUS["missing"],
    ]
    assert [r.reason for r in rows] == [
        KIT_REASON["yours"],
        KIT_REASON["files-same"],
        KIT_REASON["missing"],
    ]
    gone = compare_files(skills, LocalScope(skills={}, unavailable="X"), 1)
    assert [(r.key, r.reason, r.can_proceed) for r in gone] == [("unavailable", "X", False)] * 3


def test_the_format_page_example_reads():
    page = (Path(__file__).parents[2] / "docs" / "kit-format.md").read_text()
    example = page.split("```json\n", 1)[1].split("```", 1)[0]
    doc = read_kit_document(example)
    assert [s.name for s in doc.skills] == ["notes"] and doc.name == "Notes"
    assert len(page.splitlines()) < 90


# --- Fix round 1 ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text", ["intro---\rname: other\r---\rBody\n", "x\n---\rname: other\r---\n"]
)
def test_a_name_after_lone_carriage_returns_is_read_as_on_disk(text, caplog):
    assert declared_name(text) != ("none", None)
    assert (
        refused(one(file_row("SKILL.md", text)), caplog) == "Skill 1: SKILL.md names another skill."
    )


def test_hooks_after_lone_carriage_returns_run_commands():
    text = "---\rdescription: d\rhooks:\r  a: b\r---\r"
    assert runs_commands(PackageSkill("x", (package_file("SKILL.md", text),)))


@pytest.mark.parametrize(
    ("name", "problem"),
    [
        ("\ud800", "control"),  # a lone surrogate cannot be written back
        ("﻿Notes", "control"),  # JavaScript trim drops it; Python strip does not
        ("￿", "control"),  # unassigned
        ("a", "control"),  # private use
        ("​", "length"),  # nothing visible
        ("-- --", "length"),
    ],
)
def test_names_that_cannot_travel(name, problem, caplog):
    assert name_problem(name) == problem
    assert refused(package(name=name), caplog) == "name is not valid."


# --- A skill's header --------------------------------------------------------------------------

QUOTED_DASHES = '---\ndescription: "Before --- after"\n'


@pytest.mark.parametrize(
    "md",
    [
        # Kitden's skill list stops at the inner `---` and reads no name: refused, as unclear.
        QUOTED_DASHES + "name: notes\n---\nBody.\n",
        QUOTED_DASHES + "name: original\n---\nBody.\n",
        QUOTED_DASHES + "name: notes\nname: other\n---\n",
        '---\ndescription: "a\n  b"\nname: notes\nname: other\n---\n',
        "----\nname: notes\n---\n",
        "---\nname: notes\n--- \n",
    ],
)
def test_a_header_read_two_ways_is_unclear(md, caplog):
    assert declared_name(md) == ("unclear", None)
    raw = package(skill_row("notes", file_row("SKILL.md", md)))
    assert refused(raw, caplog) == "Skill 1: SKILL.md names another skill."


def test_only_a_full_line_ends_the_header():
    assert declared_name('---\nname: notes\ndescription: "a\n  b"\n---\n') == ("one", "notes")
    assert declared_name("Text.\n\n---\n\nMore.\n---\n") == ("none", None)
    md = QUOTED_DASHES + "hooks: {}\n---\nBody.\n"
    assert runs_commands(PackageSkill("notes", (package_file("SKILL.md", md),)))


def test_a_long_wrapped_description_is_read_quickly():
    lines = 300_000
    md = '---\nname: notes\ndescription: "' + "\n".join(["word"] * lines) + '"\n---\nBody\n'
    raw = package(skill_row("notes", file_row("SKILL.md", md)))
    assert 1.5 * 1024 * 1024 < len(raw) <= MAX_BYTES
    start = time.perf_counter()
    doc = read_kit_document(raw)
    assert time.perf_counter() - start < quick(3)
    assert [s.name for s in doc.skills] == ["notes"]


@pytest.mark.parametrize(
    ("name", "problem"),
    [
        ("a‎b", "control"),  # left-to-right mark
        ("a‏b", "control"),  # right-to-left mark
        ("a؜b", "control"),  # Arabic letter mark
        ("²", "length"),  # a digit, not a decimal one
        ("Ⅻ", "length"),  # a number, not a letter or decimal digit
        ("٣", None),  # a decimal digit
        ("², b", None),
    ],
)
def test_direction_marks_and_names_without_a_letter_or_digit(name, problem, caplog):
    assert name_problem(name) == problem
    if problem:
        assert refused(package(name=name), caplog) == "name is not valid."


def skill_with(text: str) -> PackageSkill:
    return PackageSkill(
        "notes",
        (package_file("SKILL.md", NOTES), package_file("docs/more.md", text)),
    )


@pytest.mark.parametrize(
    "text",
    [
        "/Users/alice/private.md",
        "Read /Users/alice/private.md now",
        "(/Users/alice/x)",
        "`/home/bob/.config/x`",
        "file:///Users/alice/x",
        "see\n/home/bob/notes.md\n",
        '"/Users/alice/x"',
        "C:\\Users\\alice\\x",
        "d:/Users/alice/x",
        "Z:\\Users/alice\\x",
    ],
)
def test_a_path_in_a_named_home_folder_is_outside(text):
    assert kit_files.uses_outside(skill_with(text)) is True


@pytest.mark.parametrize(
    "text",
    [
        "https://example.com/Users/alice/x",
        "/api/home/alice/x",
        "./home/alice/x",
        "mnt/Users/alice/x",
        "~/notes.md",
        "$HOME/notes.md",
        "${HOME}/notes.md",
        "/Users/<you>/x",
        "/home/{user}/x",
        "/home/$USER/x",
        "/Users/*/x",
        "/Users/",
        "/home/",
        "/Users/alice",
        "/usr/bin/env",
        "/etc/hosts",
        "/tmp/x",
        "C:\\Users\\<you>\\x",
        "C:\\Windows\\x",
    ],
)
def test_other_paths_are_not_outside(text):
    assert kit_files.uses_outside(skill_with(text)) is False


def test_a_huge_text_of_user_folders_is_read_quickly():
    skill = skill_with("/Users/" * (2 * 1024 * 1024 // 7))
    start = time.perf_counter()
    assert kit_files.uses_outside(skill) is False
    assert time.perf_counter() - start < quick(2)
