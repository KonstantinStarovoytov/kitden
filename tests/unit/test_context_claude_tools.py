"""The MCP tools a Claude Code chat sent, read from a chat log written into a sandbox folder."""

import json
import os
from pathlib import Path

import pytest

from kitden.context.claude_tools import (
    Failed,
    FullTool,
    names_chars,
    read_tools,
    server_of,
    wire_name,
)
from tests.unit.test_context_claude_log import list_entry


def write(tmp_path: Path, entries, raw_tail="") -> Path:
    """A chat log with one JSON object per line, then `raw_tail` as it is; a new file each call."""
    path = tmp_path / f"chat{len(list(tmp_path.glob('*.jsonl')))}.jsonl"
    path.write_text("".join(json.dumps(e) + "\n" for e in entries) + raw_tail)
    return path


def delta(added=(), removed=(), **servers):
    return {
        "type": "attachment",
        "timestamp": "2026-12-05T10:00:00Z",
        "version": "2.1.335",
        "attachment": {
            "type": "deferred_tools_delta",
            "addedNames": list(added),
            "removedNames": list(removed),
            **servers,
        },
    }


def shape(*tools):
    return {
        "type": "api-request-shape",
        "sessionId": "s",
        "shapeHash": "h",
        "version": "2.1.335",
        "timestamp": "2026-12-05T10:00:01Z",
        "shape": {"system": ["never read"], "tools": list(tools)},
    }


SEARCH = {"name": "ToolSearch", "description": "Find tools.", "input_schema": {}}
OPEN = {
    "name": "mcp__browser__open",
    "description": "Open a page.",
    "input_schema": {"type": "object"},
}
FIND = {
    "name": "mcp__sentry__find",
    "description": "Find.",
    "input_schema": {},
    "defer_loading": True,
}


def test_names_are_a_set_folded_over_the_chat(tmp_path):
    log = write(
        tmp_path,
        [
            delta(["mcp__github__list_issues", "mcp__github__get_issue", "WebSearch"]),
            delta(["mcp__sentry__find"], removed=["mcp__github__get_issue"]),
            delta(["mcp__github__list_issues", "mcp__sentry__find"]),  # said again after a summary
        ],
    )
    sent = read_tools(log)
    assert sent.names == ("mcp__github__list_issues", "mcp__sentry__find")
    assert names_chars(sent.names) == 43
    assert sent.full is None and sent.search is None and sent.failed == ()


def test_the_last_request_gives_the_tools_in_full(tmp_path):
    log = write(tmp_path, [shape(SEARCH, OPEN), shape(SEARCH, OPEN, FIND)])
    sent = read_tools(log)
    assert sent.full == (
        FullTool("mcp__browser__open", 91, False),
        FullTool("mcp__sentry__find", 68, True),
    )
    assert sent.search is True and sent.names is None


def test_a_tool_with_no_description_still_has_a_size(tmp_path):
    log = write(tmp_path, [shape({"name": "mcp__browser__open"})])
    assert read_tools(log).full == (FullTool("mcp__browser__open", 68, False),)
    assert read_tools(log).search is False


def test_no_search_tool_and_an_mcp_tool_means_search_was_off(tmp_path):
    assert read_tools(write(tmp_path, [shape(OPEN)])).search is False


def test_search_is_unknown_without_mcp_tools_or_without_a_shape(tmp_path):
    assert read_tools(write(tmp_path, [shape({"name": "Bash"})])).search is None
    assert read_tools(write(tmp_path, [delta(["mcp__a__b"])])).search is None
    assert read_tools(write(tmp_path, [shape(SEARCH, OPEN)])).search is True


def test_servers_that_did_not_connect_are_the_last_lists_seen(tmp_path):
    bad = {"name": "postgres", "error": "x", "errorCode": "ECONNREFUSED"}
    log = write(
        tmp_path,
        [
            delta(
                pendingMcpServers=["slow"], needsAuthMcpServers=["linear"], failedMcpServers=[bad]
            ),
            delta(["mcp__a__b"]),  # no server lists: the earlier ones stand
        ],
    )
    assert read_tools(log).failed == (Failed("linear", "sign_in"), Failed("postgres", "no_answer"))
    again = write(
        tmp_path,
        [delta(failedMcpServers=[bad]), delta(failedMcpServers=[], needsAuthMcpServers=[])],
    )
    assert read_tools(again).failed == ()


def test_error_codes_have_plain_reasons(tmp_path):
    codes = ["AUTH_HEADER_REJECTED", "CONNECTION_CLOSED", "SOMETHING_NEW", None]
    failed = [{"name": f"s{i}", "error": "x", "errorCode": c} for i, c in enumerate(codes)]
    assert [
        f.why for f in read_tools(write(tmp_path, [delta(failedMcpServers=failed)])).failed
    ] == [
        "key",
        "closed",
        "other",
        "other",
    ]


def test_a_log_with_neither_record_has_no_tools(tmp_path):
    assert read_tools(write(tmp_path, [list_entry(["a"], "- a: x")])) is None


def test_broken_records_are_skipped(tmp_path):
    log = write(
        tmp_path,
        [
            delta(["mcp__a__b"]),
            {"type": "api-request-shape", "shape": {"tools": "not a list"}},
            shape(SEARCH, {"description": "no name"}, 7, OPEN),
            {
                "type": "attachment",
                "attachment": {"type": "deferred_tools_delta", "addedNames": "x"},
            },
        ],
        raw_tail='{"type":"api-request-shape","shape":{"tools":[{"name":"mcp__cut',
    )
    sent = read_tools(log)
    assert sent.names == ("mcp__a__b",)
    assert sent.full == (FullTool("mcp__browser__open", 91, False),)


def test_the_second_read_comes_from_the_memo(tmp_path, monkeypatch):
    log = write(tmp_path, [delta(["mcp__a__b"])])
    first = read_tools(log)
    monkeypatch.setattr(Path, "open", lambda *a, **k: pytest.fail("read again"))
    assert read_tools(log) is first


def test_a_log_changed_on_disk_is_read_again(tmp_path):
    log = write(tmp_path, [delta(["mcp__a__b"])])
    assert read_tools(log).names == ("mcp__a__b",)
    log.write_text(json.dumps(delta(["mcp__a__b", "mcp__c__d"])) + "\n")
    os.utime(log, ns=(1, 1))
    assert read_tools(log).names == ("mcp__a__b", "mcp__c__d")


def test_search_turned_on_after_a_read_is_read_again(tmp_path):
    log = write(tmp_path, [shape(OPEN)])
    assert read_tools(log).search is False
    log.write_text(json.dumps(shape(SEARCH, OPEN)) + "\n")
    os.utime(log, ns=(1, 1))
    assert read_tools(log).search is True


def test_lines_that_only_mention_a_shape_do_not_hide_the_record(tmp_path):
    # The marker unescaped in the line's bytes, in a line that is not a shape record.
    mention = '{"type":"user","api-request-shape":1}\n'
    log = write(tmp_path, [shape(SEARCH, OPEN)], raw_tail=mention * 2)
    assert read_tools(log).full == (FullTool("mcp__browser__open", 91, False),)


def test_server_of_prefers_the_longest_known_name():
    assert server_of("mcp__a__b__run", {"a", "a__b"}) == "a__b"
    assert server_of("mcp__browser__open", set()) == "browser"
    assert wire_name("Claude Code iOS Simulator") == "Claude_Code_iOS_Simulator"
