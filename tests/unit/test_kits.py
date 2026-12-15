"""The Kit file: one strict parser, the export and the comparison rules (no disk, no network)."""

import builtins
import json
import logging
import socket
import time
from pathlib import Path

import pytest

from kitden import kits
from kitden.kits import (
    MAX_BYTES,
    MAX_ITEMS,
    Kit,
    KitError,
    KitPlugin,
    KitRow,
    KitServer,
    KitSkill,
    LocalScope,
    LocalSkill,
    compare_kit,
    export_kit,
    parse_kit,
)
from kitden.views import words
from kitden.views.words import KIT_REASON, KIT_STATUS

SAMPLE = Path(__file__).parents[1] / "fixtures" / "kits" / "review-kit.json"
COMMIT = "a" * 40
# Invented private markers: an error or a log line must never repeat them.
MARK = "zqx-private-marker-4417"


def skill(name="release-notes", repo="demo-owner/review-skills", commit=COMMIT, path="skills/x"):
    return {"kind": "skill", "name": name, "repo": repo, "commit": commit, "path": path}


def plugin(name="team-tools", repo="demo-owner/team-tools"):
    return {"kind": "plugin", "name": name, "repo": repo}


def server(registry="org.example/reviews"):
    return {"kind": "mcp", "registry": registry}


def doc(*items, version=1):
    return json.dumps({"version": version, "items": list(items)})


def rejected(raw, caplog, says: str) -> str:
    """Parse must fail with a message that has `says` and never the private marker."""
    caplog.set_level(logging.DEBUG)
    with pytest.raises(KitError) as caught:
        parse_kit(raw)
    message = str(caught.value)
    assert says in message, message
    # No earlier error rides along: a decode or JSON error holds the whole input.
    assert caught.value.__context__ is None and caught.value.__cause__ is None
    assert MARK not in message
    assert MARK not in caplog.text
    return message


# --- The sample and the plain shape ---------------------------------------------------------


def test_the_sample_parses_from_bytes_and_from_text():
    raw = SAMPLE.read_bytes()
    kit = parse_kit(raw)
    assert parse_kit(raw.decode()) == kit
    assert [type(item).__name__ for item in kit.items] == [
        "KitSkill",
        "KitSkill",
        "KitSkill",
        "KitSkill",
        "KitServer",
        "KitPlugin",
    ]
    assert kit.items[0] == KitSkill(
        "release-notes", "demo-owner/review-skills", COMMIT, "skills/release-notes"
    )
    assert kit.items[4] == KitServer("org.example/reviews")
    assert kit.items[5] == KitPlugin("team-tools", "demo-owner/team-tools")


def test_a_root_path_and_each_kind_parse():
    kit = parse_kit(doc(skill(path="."), plugin(), server()))
    assert [item.kind for item in kit.items] == ["skill", "plugin", "mcp"]
    assert kit.items[0].path == "."  # type: ignore[union-attr]


# --- Size and count bounds ------------------------------------------------------------------


def padded(size: int) -> bytes:
    raw = doc(skill()).encode()
    return raw + b" " * (size - len(raw))


def test_64_kib_is_the_largest_file(caplog):
    assert MAX_BYTES == 64 * 1024
    assert parse_kit(padded(MAX_BYTES)).items
    assert parse_kit(padded(MAX_BYTES).decode()).items
    rejected(padded(MAX_BYTES + 1), caplog, "64 KiB")
    rejected(padded(MAX_BYTES + 1).decode(), caplog, "64 KiB")


def test_size_counts_bytes_not_characters(caplog):
    # Each "é" is two bytes: under the limit in characters, over it in bytes.
    raw = json.dumps({"version": 1, "items": [server()]}, ensure_ascii=False) + "é" * 40_000
    assert len(raw) < MAX_BYTES < len(raw.encode())
    rejected(raw, caplog, "64 KiB")
    rejected(raw.encode(), caplog, "64 KiB")


def test_one_to_fifty_items(caplog):
    assert MAX_ITEMS == 50
    rows = [skill(name=f"s{i}", path=f"skills/s{i}") for i in range(50)]
    assert len(parse_kit(doc(*rows)).items) == 50
    rejected(doc(*rows, skill(name="s50")), caplog, "1 to 50")
    rejected(doc(), caplog, "1 to 50")


# --- UTF-8 and JSON -------------------------------------------------------------------------


@pytest.mark.parametrize(
    "raw",
    [
        doc(skill(name=MARK)).encode().replace(b"demo", b"\xff"),
        doc(skill(path=MARK)).encode()[:-3] + b"\xc3",  # cut in the middle of a character
        doc(skill(name=MARK)).encode().replace(b"demo", b"\xed\xa0\x80"),  # an encoded surrogate
        doc(skill(name=MARK)).encode().replace(b"demo", b"\xc0\xaf"),  # an overlong "/"
    ],
)
def test_malformed_utf8_is_rejected(raw, caplog):
    rejected(raw, caplog, "UTF-8")


def test_text_that_cannot_be_utf8_is_rejected(caplog):
    rejected(doc(skill(name=MARK)) + "\ud800", caplog, "UTF-8")


def test_utf16_and_a_byte_order_mark_are_not_read(caplog):
    rejected(doc(skill(name=MARK)).encode("utf-16"), caplog, "not")
    rejected(b"\xef\xbb\xbf" + doc(skill()).encode(), caplog, "JSON")


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "   ",
        "{" + MARK,
        doc(skill()) + "[]",
        '{"version": NaN, "items": []}',
        '{"version": Infinity, "items": []}',
    ],
)
def test_text_that_is_not_json_is_rejected(raw, caplog):
    rejected(raw, caplog, "JSON")


def test_a_deep_nest_is_rejected(caplog):
    # Python 3.14 reads these nests and a later rule refuses them. Python 3.13 runs out of
    # depth while reading, which is "not valid JSON". Either way: one fixed message.
    def refused(raw, says):
        message = rejected(raw, caplog, "")
        assert message in (says, "The file is not valid JSON."), message

    deep = "[" * 30_000 + "]" * 30_000
    refused(deep, "The file must be one JSON object.")
    raw = '{"version": 1, "items": [{"kind": "skill", "name": ' + deep + "}]}"
    refused(raw, "Row 1 must have exactly the fields kind, name, repo, commit and path.")
    deep = '{"a": ' * 9_000 + "1" + "}" * 9_000
    raw = '{"version": 1, "items": [{"kind": "mcp", "registry": ' + deep + "}]}"
    refused(raw, "Row 1: registry must be text.")


def test_a_decoder_that_runs_out_of_depth_is_not_json(caplog, monkeypatch):
    # Python 3.14 reads the nests above without a RecursionError; an older one may not.
    def too_deep(*args, **kwargs):
        raise RecursionError(MARK)

    monkeypatch.setattr(kits.json, "loads", too_deep)
    rejected(doc(skill()), caplog, "The file is not valid JSON.")


# --- Duplicate keys at every level ----------------------------------------------------------


def test_a_repeated_top_level_field_is_rejected(caplog):
    raw = '{"version": 1, "items": [], "version": 1}'
    rejected(raw, caplog, "top level repeats a field")
    raw = '{"version": 1, "items": [' + json.dumps(skill(name=MARK)) + '], "items": []}'
    rejected(raw, caplog, "top level repeats a field")


def test_a_repeated_field_in_a_row_is_rejected(caplog):
    row = json.dumps(skill())[:-1] + ', "name": "' + MARK + '"}'
    raw = '{"version": 1, "items": [' + json.dumps(plugin()) + ", " + row + "]}"
    rejected(raw, caplog, "Row 2 repeats a field")


def test_a_repeated_unknown_field_is_caught_before_it_is_named(caplog):
    row = json.dumps(server())[:-1] + f', "{MARK}": 1, "{MARK}": 2}}'
    rejected('{"version": 1, "items": [' + row + "]}", caplog, "Row 1 repeats a field")


def test_a_repeated_key_deep_inside_a_row_is_rejected(caplog):
    inner = '{"a": {"b": [{"' + MARK + '": 1, "' + MARK + '": 2}]}}'
    row = '{"kind": "skill", "name": ' + inner + "}"
    rejected('{"version": 1, "items": [' + row + "]}", caplog, "Row 1 repeats a field")


def test_a_repeated_key_inside_another_top_level_value_is_rejected(caplog):
    raw = '{"version": {"x": 1, "x": 2}, "items": [' + json.dumps(server()) + "]}"
    rejected(raw, caplog, "repeats a field")
    raw = '[{"x": 1, "x": 2}]'
    rejected(raw, caplog, "repeats a field")


# The same key, once spelled plainly and once with a JSON escape (\u0076 is "v").
ESCAPED = {"version": "\\u0076ersion", "registry": "\\u0072egistry", "x": "\\u0078"}


def test_an_escaped_repeat_at_the_top_level_is_rejected(caplog):
    raw = '{"version": 1, "' + ESCAPED["version"] + '": 1, "items": [' + json.dumps(server()) + "]}"
    rejected(raw, caplog, "The top level repeats a field.")


def test_an_escaped_repeat_in_a_row_is_rejected(caplog):
    row = (
        '{"kind": "mcp", "registry": "org.example/a", "'
        + ESCAPED["registry"]
        + '": "'
        + MARK
        + '"}'
    )
    rejected('{"version": 1, "items": [' + row + "]}", caplog, "Row 1 repeats a field.")


def test_an_escaped_repeat_in_a_nested_object_is_rejected(caplog):
    nested = '{"x": 1, "' + ESCAPED["x"] + '": "' + MARK + '"}'
    row = '{"kind": "skill", "name": {"a": [' + nested + "]}}"
    rejected('{"version": 1, "items": [' + row + "]}", caplog, "Row 1 repeats a field.")
    raw = '{"version": ' + nested + ', "items": [' + json.dumps(server()) + "]}"
    rejected(raw, caplog, "The file repeats a field.")


def test_a_repeated_key_is_found_before_any_other_problem(caplog):
    # Row 1 has a bad kind, row 2 a repeated key: the repeat is reported.
    raw = '{"version": 1, "items": [{"kind": 7}, {"kind": "mcp", "kind": "mcp"}]}'
    rejected(raw, caplog, "Row 2 repeats a field")


# --- Top level ------------------------------------------------------------------------------


@pytest.mark.parametrize("extra", ["account", "url", "owner", "revision", "token", MARK])
def test_an_added_top_level_field_is_rejected(extra, caplog):
    raw = json.dumps({"version": 1, "items": [server()], extra: MARK})
    rejected(raw, caplog, "exactly version and items")


@pytest.mark.parametrize(
    ("raw", "says"),
    [
        ('{"items": []}', "The top level must have exactly version and items."),
        ('{"version": 1}', "The top level must have exactly version and items."),
        ("[]", "The file must be one JSON object."),
        ('"x"', "The file must be one JSON object."),
        ("1", "The file must be one JSON object."),
        ("null", "The file must be one JSON object."),
    ],
)
def test_the_top_level_must_be_version_and_items(raw, says, caplog):
    rejected(raw, caplog, says)


@pytest.mark.parametrize("version", [True, False, 1.0, "1", 0, 2, -1, None, [1], {"v": 1}])
def test_only_the_integer_1_is_a_version(version, caplog):
    message = rejected(doc(server(), version=version), caplog, "version")
    assert "version" in message


@pytest.mark.parametrize("items", [{}, "x", 1, None, True])
def test_items_must_be_a_list(items, caplog):
    rejected(json.dumps({"version": 1, "items": items}), caplog, "1 to 50")


# --- Rows -----------------------------------------------------------------------------------


@pytest.mark.parametrize("row", [MARK, 1, None, [], [skill()]])
def test_a_row_must_be_an_object(row, caplog):
    rejected(doc(server(), row), caplog, "Row 2 must be an object")


@pytest.mark.parametrize("kind", ["Skill", "server", "hook", "", " skill", MARK, 1, None, ["mcp"]])
def test_a_row_kind_must_be_skill_plugin_or_mcp(kind, caplog):
    rejected(doc({"kind": kind, "registry": "org.example/x"}), caplog, "Row 1: kind")


@pytest.mark.parametrize(
    "row",
    [
        {**skill(), "description": MARK},
        {**skill(), "branch": "main"},
        {**skill(), "tag": "v1"},
        {**plugin(), "version": "1.0.0"},
        {**plugin(), "commit": COMMIT},
        {**server(), "url": "https://example.invalid/" + MARK},
        {**server(), "args": [MARK]},
        {**server(), "env": {"TOKEN": MARK}},
        {**server(), "headers": {"Authorization": MARK}},
        {**server(), MARK: 1},
        {k: v for k, v in skill().items() if k != "commit"},
        {k: v for k, v in plugin().items() if k != "repo"},
        {"kind": "mcp"},
        {"kind": "skill", "registry": "org.example/x"},
    ],
)
def test_a_row_has_exactly_its_kinds_fields(row, caplog):
    rejected(doc(row), caplog, "Row 1 must have exactly")


@pytest.mark.parametrize("field", ["name", "repo", "commit", "path"])
@pytest.mark.parametrize("value", [1, 1.5, True, None, [MARK], {"x": MARK}])
def test_nested_data_instead_of_text_is_rejected(field, value, caplog):
    rejected(doc(server(), {**skill(), field: value}), caplog, f"Row 2: {field} must be text")


@pytest.mark.parametrize("value", ["", " ", "\t", "\n  "])
@pytest.mark.parametrize(
    "row,field",
    [
        (skill(), "name"),
        (skill(), "repo"),
        (skill(), "commit"),
        (skill(), "path"),
        (plugin(), "name"),
        (plugin(), "repo"),
        (server(), "registry"),
    ],
)
def test_blank_text_is_rejected(row, field, value, caplog):
    rejected(doc({**row, field: value}), caplog, f"Row 1: {field} is blank")


# --- Names, repos, commits, registry ids and paths ------------------------------------------


@pytest.mark.parametrize(
    "name",
    [
        f"{MARK}!",
        f" {MARK}",
        f"{MARK} ",
        f"-{MARK}",
        f".{MARK}",
        f"_{MARK}",
        f"{MARK}.",  # narrower reading: no trailing dot
        f"{MARK}/x",
        f"{MARK}\n",
        f"{MARK}\u00e9",
        f"{MARK}\u0000",
        f"{MARK}%2e",
        "x" * 101 + MARK,
    ],
)
def test_bad_names_are_rejected(name, caplog):
    rejected(doc(skill(name=name)), caplog, "Row 1: name is not valid")
    rejected(doc(plugin(name=name)), caplog, "Row 1: name is not valid")


def test_names_up_to_100_characters_pass():
    assert parse_kit(doc(skill(name="a" * 100), plugin(name="B.b_b-9" + "c" * 93))).items


@pytest.mark.parametrize(
    "repo",
    [
        MARK,
        f"{MARK}/",
        f"/{MARK}",
        f"a/b/{MARK}",
        f"a//{MARK}",
        f"a/{MARK}.",
        f"a/.{MARK}",
        f"a/..{MARK}",
        f"a\\{MARK}",
        f"https://github.com/a/{MARK}",
        f"github.com/a/{MARK}",
        f"a/{MARK}.git?x",
        f"a/{MARK}#main",
        f"a/{MARK}@main",
        f"a/{MARK}%2F",
    ],
)
def test_a_repo_is_exactly_owner_and_repository(repo, caplog):
    rejected(doc(skill(repo=repo)), caplog, "Row 1: repo is not valid")
    rejected(doc(plugin(repo=repo)), caplog, "Row 1: repo is not valid")


@pytest.mark.parametrize(
    "commit",
    [
        "A" * 40,  # uppercase
        "a" * 39,
        "a" * 41,
        "g" * 40,
        "main",
        "v1.0.0",
        "a" * 7,
        " " + "a" * 39,
        "a" * 39 + "\n",
        "a" * 40 + "\n",
        MARK,
    ],
)
def test_a_commit_is_40_lowercase_hex_characters(commit, caplog):
    rejected(doc(skill(commit=commit)), caplog, "Row 1: commit")


@pytest.mark.parametrize(
    "registry",
    [
        MARK,  # no slash
        f"example/{MARK}",  # publisher has no dot
        f"org..example/{MARK}",
        f"org.example./{MARK}",
        f".org.example/{MARK}",
        # Narrower reading: each dot label starts and ends with a letter or digit.
        f"org.-example/{MARK}",
        f"org.example-/{MARK}",
        f"org.ex_ample/{MARK}",
        f"org.example/{MARK}/x",
        f"org.example//{MARK}",
        f"org.example/{MARK}.",
        f"https://org.example/{MARK}",
        f"org.example/{MARK}@1.0",
        f"org.example:8080/{MARK}",
    ],
)
def test_a_registry_id_is_a_dotted_publisher_and_a_name(registry, caplog):
    rejected(doc(server(registry)), caplog, "Row 1: registry is not valid")


def test_good_registry_ids_pass():
    kit = parse_kit(doc(server("io.github.some-user/my.server_1"), server("a.b.c/d")))
    assert [s.registry for s in kit.items] == ["io.github.some-user/my.server_1", "a.b.c/d"]  # type: ignore[union-attr]


@pytest.mark.parametrize(
    "path",
    [
        f"/{MARK}",
        f"{MARK}/",
        f"skills//{MARK}",
        f"skills/./{MARK}",
        f"skills/../{MARK}",
        f"../{MARK}",
        f"./{MARK}",
        f"skills/{MARK}.",  # trailing dot
        ".git",
        ".git/x",
        "a/.git/b",
        "a/.GiT",
        "../x",
        "a/../b",
        "a/.",
        "a//b",
        "..x",
        ".a.",
        "%2e%2e/a",
        "." + "d" * 100,  # 101 characters in a part
        f"skills\\{MARK}",
        f"skills/{MARK}%2e%2e",
        f"skills/{MARK}\u0007",
        f"skills/{MARK}\u00e9",
        f"C:/{MARK}",
        f"file://{MARK}",
        f"https://github.com/{MARK}",
        f"skills/{MARK}?x=1",
        f"skills/{MARK}#x",
        f"~/{MARK}",
        "..",
        "./",
        "/".join(["a"] * 12 + [MARK]),  # 13 parts
        "/".join([MARK + "b" * 70] * 6),  # 563 characters
    ],
)
def test_bad_paths_are_rejected(path, caplog):
    rejected(doc(skill(path=path)), caplog, "Row 1: path is not valid")


def test_path_bounds(caplog):
    twelve = "/".join(["a"] * 12)
    assert parse_kit(doc(skill(path=twelve))).items
    long = "/".join(["b" * 100] * 5 + ["c" * 7])
    assert len(long) == 512
    assert parse_kit(doc(skill(path=long))).items
    rejected(doc(skill(path=long + "c")), caplog, "Row 1: path is not valid")


@pytest.mark.parametrize(
    "path",
    [
        ".claude/skills/x",
        ".agents/skills/x",
        ".github/skills/x",
        "a/.b/c",
        ".gitignore/x",
        ".github",
        "." + "d" * 99,
        "/".join([".a"] * 12),
        ".",
    ],
)
def test_a_path_with_dot_parts_keeps_its_spelling_through_export(path):
    kit = parse_kit(doc(skill(path=path)))
    assert kit.items[0].path == path  # type: ignore[union-attr]
    again = parse_kit(export_kit(list(kit.items)))
    assert again.items[0].path == path  # type: ignore[union-attr]


def test_a_dot_path_at_512_characters_passes(caplog):
    path = "/".join(["." + "h" * 99] * 4 + ["i" * 100] + ["j" * 7])
    assert len(path) == 512
    assert parse_kit(doc(skill(path=path))).items
    rejected(doc(skill(path=path + "k")), caplog, "Row 1: path is not valid")


def test_a_bad_path_in_a_second_row_refuses_the_whole_kit(caplog):
    rejected(doc(skill(), skill(name="b", path="a/.git/b")), caplog, "Row 2: path is not valid")


@pytest.mark.parametrize(
    "row",
    [
        skill(name=".x"),
        {"kind": "plugin", "name": ".x", "repo": "demo-owner/p"},
        {"kind": "plugin", "name": "x", "repo": ".o/p"},
        {"kind": "plugin", "name": "x", "repo": "o/.p"},
        skill(repo=".o/p"),
    ],
)
def test_a_name_or_repo_part_with_a_leading_dot_is_still_refused(row):
    with pytest.raises(KitError):
        parse_kit(doc(row))


# --- Duplicate identities -------------------------------------------------------------------


def test_skill_names_repeat_case_insensitively(caplog):
    rows = [skill(name=f"{MARK}-a"), skill(name=f"{MARK}-A", repo="other/repo", path="y")]
    rejected(doc(server(), *rows), caplog, "Row 3 repeats the skill in row 2")


def test_plugin_names_repeat_within_one_repo(caplog):
    one = plugin(name=MARK, repo="demo/tools")
    assert parse_kit(doc(one, plugin(name=MARK, repo="demo/other"))).items
    rejected(doc(one, plugin(name=MARK.upper(), repo="Demo/Tools")), caplog, "Row 2 repeats")


def test_a_registry_entry_repeats(caplog):
    rejected(doc(server(f"org.example/{MARK}"), server(f"org.example/{MARK}")), caplog, "repeats")
    rejected(doc(server(f"org.example/{MARK}"), server(f"Org.Example/{MARK}")), caplog, "repeats")


def test_a_skill_and_a_plugin_may_share_a_name():
    assert len(parse_kit(doc(skill(name="tools"), plugin(name="tools"))).items) == 2


def test_errors_name_only_known_fields_and_rows(caplog):
    # A long list of broken files: no message ever carries the marker or more than one line.
    for raw, says in (
        (doc(skill(name=MARK + "!")), "Row 1: name is not valid."),
        (doc({"kind": MARK}), "Row 1: kind must be skill, plugin or mcp."),
        (
            json.dumps({"version": 1, "items": [server()], MARK: MARK}),
            "The top level must have exactly version and items.",
        ),
        (doc({**server(), MARK: MARK}), "Row 1 must have exactly the fields kind and registry."),
    ):
        message = rejected(raw, caplog, says)
        assert "\n" not in message and len(message) < 120


# --- Export ---------------------------------------------------------------------------------


EXPECTED_EXPORT = """{
  "version": 1,
  "items": [
    {
      "kind": "skill",
      "name": "code-review",
      "repo": "demo-owner/review-skills",
      "commit": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
      "path": "skills/code-review"
    },
    {
      "kind": "skill",
      "name": "Format",
      "repo": "demo-owner/review-skills",
      "commit": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
      "path": "."
    },
    {
      "kind": "plugin",
      "name": "team-tools",
      "repo": "demo-owner/team-tools"
    },
    {
      "kind": "mcp",
      "registry": "org.example/reviews"
    }
  ]
}
"""


def chosen():
    return [
        KitServer("org.example/reviews"),
        KitSkill("Format", "demo-owner/review-skills", COMMIT, "."),
        KitPlugin("team-tools", "demo-owner/team-tools"),
        KitSkill("code-review", "demo-owner/review-skills", COMMIT, "skills/code-review"),
    ]


def test_export_bytes_are_exact_and_stable():
    text = export_kit(chosen())
    assert text == EXPECTED_EXPORT
    assert export_kit(list(reversed(chosen()))).encode() == EXPECTED_EXPORT.encode()
    assert export_kit(tuple(chosen())) == text


def test_export_has_only_allowlisted_keys():
    data = json.loads(export_kit(chosen()))
    assert list(data) == ["version", "items"]
    assert [list(row) for row in data["items"]] == [
        ["kind", "name", "repo", "commit", "path"],
        ["kind", "name", "repo", "commit", "path"],
        ["kind", "name", "repo"],
        ["kind", "registry"],
    ]


def test_export_reads_the_same_back():
    assert parse_kit(export_kit(chosen())) == Kit(tuple(sorted_chosen()))


def sorted_chosen():
    items = chosen()
    return [items[3], items[1], items[2], items[0]]


def test_export_of_nothing_is_rejected():
    with pytest.raises(KitError, match="at least one"):
        export_kit([])


@pytest.mark.parametrize(
    "item",
    [
        "skill",
        {"kind": "skill", "name": "x"},
        None,
        KitSkill(None, "a/b", COMMIT, "."),  # type: ignore[arg-type]
        KitSkill(["x"], "a/b", COMMIT, "."),  # type: ignore[arg-type]
        KitPlugin("x", 7),  # type: ignore[arg-type]
        KitServer(None),  # type: ignore[arg-type]
    ],
)
def test_export_refuses_a_candidate_of_the_wrong_type(item):
    with pytest.raises(KitError, match=r"An item to share is not valid\."):
        export_kit([KitServer("org.example/ok"), item])


def test_export_keeps_nothing_else_from_a_candidate():
    class Richer(KitSkill):
        pass

    item = Richer("x", "a/b", COMMIT, ".")
    object.__setattr__(item, "secret", MARK)
    assert MARK not in export_kit([item])


@pytest.mark.parametrize(
    "items",
    [
        [KitSkill(MARK + "!", "a/b", COMMIT, ".")],
        [KitSkill("x", "a/b", "main", ".")],
        [KitPlugin("x", f"https://github.com/a/{MARK}")],
        [KitServer(MARK)],
        [KitSkill("x", "a/b", COMMIT, "."), KitSkill("X", "c/d", COMMIT, MARK)],
        [KitServer(f"org.example/{MARK}")] * 2,
        [KitServer(f"org.example/s{i}") for i in range(51)],
    ],
)
def test_export_follows_the_same_rules_as_a_file(items, caplog):
    caplog.set_level(logging.DEBUG)
    with pytest.raises(KitError) as caught:
        export_kit(items)
    assert MARK not in str(caught.value) and MARK not in caplog.text


# --- Comparison -----------------------------------------------------------------------------


def test_status_words_are_the_planned_words():
    assert sorted(KIT_STATUS.values()) == sorted(
        [
            "Already here",
            "Same files",
            "Different source",
            "Local edits",
            "Multiple copies",
            "Cannot verify",
            "Off",
            "Missing",
            "Review separately",
            "Check access",
            "Unavailable",
            "Yours differs",
        ]
    )


def copy(source="same", content="same", enabled=True, readable=True):
    return LocalSkill(readable=readable, enabled=enabled, source=source, content=content)


def statuses(rows: list[KitRow]):
    return [(r.ordinal, r.name, r.kind, r.status, r.can_proceed) for r in rows]


def test_the_sample_compared_with_a_small_table_of_observations():
    kit = parse_kit(SAMPLE.read_bytes())
    scope = LocalScope(
        skills={
            "release-notes": [copy()],
            "Test-Plan": [copy(source="unknown")],
            "code-review": [copy(), copy(source="different")],
        }
    )
    rows = compare_kit(kit, scope)
    assert statuses(rows) == [
        (1, "release-notes", "skill", "Already here", False),
        (2, "test-plan", "skill", "Same files", False),
        (3, "code-review", "skill", "Multiple copies", False),
        (4, "format", "skill", "Missing", True),
        (5, "org.example/reviews", "mcp", "Check access", False),
        (6, "team-tools", "plugin", "Review separately", False),
    ]
    assert all(r.reason for r in rows)


@pytest.mark.parametrize(
    "local,status",
    [
        (copy(), "Already here"),
        (copy(source="unknown"), "Same files"),
        (copy(source="different"), "Different source"),
        (copy(source="different", content="different"), "Different source"),
        (copy(content="different"), "Local edits"),
        # Other files and no proven source: they may come from anywhere.
        (copy(source="unknown", content="different"), "Cannot verify"),
        (copy(content="unknown"), "Cannot verify"),
        (copy(source="unknown", content="unknown"), "Cannot verify"),
        (copy(readable=False), "Cannot verify"),
        (copy(readable=False, enabled=False), "Cannot verify"),
        (copy(enabled=False), "Off"),
        (copy(enabled=False, content="different"), "Off"),
    ],
)
def test_one_local_copy(local, status):
    kit = parse_kit(doc(skill(name="tool")))
    (row,) = compare_kit(kit, LocalScope(skills={"tool": [local]}))
    assert (row.status, row.can_proceed) == (status, False)


def test_each_row_has_the_key_of_its_words():
    kit = parse_kit(SAMPLE.read_bytes())
    scopes = [
        LocalScope(skills={"release-notes": [copy()], "test-plan": [copy(content="different")]}),
        LocalScope(skills={"code-review": [copy(enabled=False)]}, complete=False),
        LocalScope(skills={}, unavailable="Codex is not on this computer."),
    ]
    keys = set()
    for scope in scopes:
        for row in compare_kit(kit, scope):
            assert row.key in KIT_STATUS and KIT_STATUS[row.key] == row.status
            keys.add(row.key)
    assert keys == {"here", "edits", "missing", "off", "unsure", "review", "access", "unavailable"}


def test_one_copy_with_a_possibly_unread_twin_cannot_be_verified():
    kit = parse_kit(doc(skill(name="Tool")))
    scope = LocalScope(skills={"tool": [copy()]}, unread_twins=frozenset({"tool"}))
    (row,) = compare_kit(kit, scope)
    assert (row.key, row.reason, row.can_proceed) == ("unsure", KIT_REASON["incomplete"], False)
    (row,) = compare_kit(kit, LocalScope(skills={"tool": [copy()]}))
    assert (row.key, row.can_proceed) == ("here", False)


def test_a_twin_of_another_name_changes_nothing():
    kit = parse_kit(doc(skill(name="tool")))
    scope = LocalScope(skills={"tool": [copy()]}, unread_twins=frozenset({"other"}))
    (row,) = compare_kit(kit, scope)
    assert row.key == "here"


def test_missing_needs_a_complete_readable_scope():
    kit = parse_kit(doc(skill(name="tool")))
    (row,) = compare_kit(kit, LocalScope(skills={"other": [copy()]}))
    assert (row.status, row.can_proceed) == ("Missing", True)
    (row,) = compare_kit(kit, LocalScope(skills={}, complete=False))
    assert (row.status, row.can_proceed) == ("Cannot verify", False)


def test_an_unavailable_scope_makes_every_row_unavailable():
    kit = parse_kit(SAMPLE.read_bytes())
    rows = compare_kit(kit, LocalScope(skills={}, unavailable="Codex is not on this computer."))
    assert {r.status for r in rows} == {"Unavailable"}
    assert {r.reason for r in rows} == {"Codex is not on this computer."}
    assert not any(r.can_proceed for r in rows)


def test_a_server_says_needs_sign_in_only_when_known():
    kit = parse_kit(doc(server("org.example/a"), server("org.example/b")))
    rows = compare_kit(kit, LocalScope(skills={}, needs_sign_in=frozenset({"ORG.example/a"})))
    assert [r.status for r in rows] == ["Check access", "Check access"]
    assert rows[0].reason == "Needs sign-in."
    assert "sign-in" not in rows[1].reason


def test_reasons_sit_beside_the_status_words_and_read_alike():
    assert kits.KIT_REASON is words.KIT_REASON
    for reason in words.KIT_REASON.values():
        assert reason[0].isupper() and reason.endswith("."), reason
        assert len(reason) <= 50, reason
    kit = parse_kit(doc(skill(name="tool")))
    (row,) = compare_kit(
        kit, LocalScope(skills={"tool": [copy(source="unknown", content="different")]})
    )
    assert row.reason == "Other files. Where they came from is not known."
    (row,) = compare_kit(kit, LocalScope(skills={"tool": [copy(content="different")]}))
    assert (row.status, row.reason) == ("Local edits", "Added from this public copy, then changed.")


def test_rows_keep_file_order_and_every_item():
    rows = [server(f"org.example/s{i}") for i in range(3)] + [skill(name="z"), skill(name="a")]
    out = compare_kit(parse_kit(doc(*rows)), LocalScope(skills={}))
    assert [r.ordinal for r in out] == [1, 2, 3, 4, 5]
    assert [r.name for r in out] == ["org.example/s0", "org.example/s1", "org.example/s2", "z", "a"]


def test_only_a_missing_skill_can_proceed():
    every = [
        copy(),
        copy(source="unknown"),
        copy(source="different"),
        copy(content="different"),
        copy(content="unknown"),
        copy(readable=False),
        copy(enabled=False),
    ]
    kit = parse_kit(SAMPLE.read_bytes())
    for local in every:
        for complete in (True, False):
            for skills in ({}, {n: [local] for n in ("release-notes", "test-plan", "format")}):
                scope = LocalScope(skills=skills, complete=complete)
                for row in compare_kit(kit, scope):
                    assert row.can_proceed == (row.status == "Missing")
                    assert row.can_proceed == (
                        row.kind == "skill" and complete and row.name.lower() not in skills
                    )


# --- No disk, no network, no clock ----------------------------------------------------------


def test_nothing_reads_the_disk_the_network_or_the_clock(monkeypatch):
    raw = SAMPLE.read_bytes()

    def refuse(*args, **kwargs):
        raise AssertionError("kits must not do I/O")

    monkeypatch.setattr(builtins, "open", refuse)
    monkeypatch.setattr(socket, "socket", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    for name in ("time", "monotonic", "perf_counter"):
        monkeypatch.setattr(time, name, refuse)
    kit = parse_kit(raw)
    export_kit(kit.items)
    compare_kit(kit, LocalScope(skills={}))


def test_kits_reads_the_name_rule_without_the_catalog_code():
    # The name rule lives in a small module; discovery (with its download code) is not loaded.
    import subprocess
    import sys

    code = (
        "import sys\nimport kitden.kits\n"
        "assert 'kitden.discovery' not in sys.modules, 'discovery loaded'\n"
        "import kitden.discovery as d, kitden.names as n\nassert d.NAME is n.NAME\n"
    )
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
