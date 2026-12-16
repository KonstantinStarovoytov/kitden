import copy
import json
import time

import pytest

from kitden.redact import SECRET, likely_secret, redact, redact_line, redact_text
from tests.conftest import quick

GITHUB_LIKE = "ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8"


@pytest.mark.parametrize(
    ("entry", "want", "found"),
    [
        (  # env values are secrets; pure references stay
            {"env": {"API_KEY": "SENTINEL_SECRET_A", "HOME_DIR": "${HOME}"}},
            {"env": {"API_KEY": SECRET, "HOME_DIR": "${HOME}"}},
            True,
        ),
        (  # header values are secrets in every client's spelling
            {
                "headers": {"Authorization": "Bearer SENTINEL_SECRET_B"},
                "http_headers": {"X-Key": "${env:KEY}"},
            },
            {"headers": {"Authorization": SECRET}, "http_headers": {"X-Key": "${env:KEY}"}},
            True,
        ),
        (  # Codex stores variable NAMES here, not values
            {
                "env_http_headers": {"Authorization": "GITHUB_TOKEN"},
                "bearer_token_env_var": "GITHUB_TOKEN",
                "env_vars": ["A", "B"],
            },
            {
                "env_http_headers": {"Authorization": "GITHUB_TOKEN"},
                "bearer_token_env_var": "GITHUB_TOKEN",
                "env_vars": ["A", "B"],
            },
            False,
        ),
        (  # secret query parameters and user info in URLs
            {"url": "https://api.example.com/mcp?api_key=SENTINEL_SECRET_C&region=eu"},
            {"url": "https://api.example.com/mcp?api_key=[secret]&region=eu"},
            True,
        ),
        (
            {"url": "https://user:SENTINEL_SECRET_D@host.example/mcp"},
            {"url": "https://[secret]@host.example/mcp"},
            True,
        ),
        (  # flag followed by a value, and flag=value
            {
                "args": [
                    "--api-key",
                    "SENTINEL_SECRET_E",
                    "--port",
                    "8080",
                    "--token=SENTINEL_SECRET_F",
                ]
            },
            {"args": ["--api-key", SECRET, "--port", "8080", "--token=[secret]"]},
            True,
        ),
        (  # well-known token shapes anywhere
            {"note": GITHUB_LIKE, "nested": [{"value": "sk-" + "x" * 40}]},
            {"note": SECRET, "nested": [{"value": SECRET}]},
            True,
        ),
        (  # URL without secrets keeps its exact spelling
            {"url": "https://x.example/mcp?q=a+b&region=eu%2Fwest"},
            {"url": "https://x.example/mcp?q=a+b&region=eu%2Fwest"},
            False,
        ),
        (  # nothing secret: unchanged
            {"command": "uvx", "args": ["mcp-server-time", "--local-timezone=Europe/Berlin"]},
            {"command": "uvx", "args": ["mcp-server-time", "--local-timezone=Europe/Berlin"]},
            False,
        ),
    ],
)
def test_redact(entry, want, found):
    assert redact(entry) == (want, found)


def test_redact_does_not_change_its_input():
    entry = {"env": {"API_KEY": "SENTINEL_SECRET_A"}}
    before = copy.deepcopy(entry)
    redact(entry)
    assert entry == before


def test_no_sentinel_survives_a_realistic_entry():
    entry = {
        "command": "npx",
        "args": ["-y", "@example/server", "--password", "SENTINEL_SECRET_G"],
        "env": {"DB_URL": "postgres://app:SENTINEL_SECRET_H@db/app"},
        "headers": {"Cookie": "session=SENTINEL_SECRET_I"},
        "url": "https://x.example/mcp?token=SENTINEL_SECRET_J",
    }
    redacted, found = redact(entry)
    assert found is True
    assert "SENTINEL_SECRET" not in json.dumps(redacted)


@pytest.mark.parametrize(
    "value",
    ["Bearer ${GW_KEY}", "Bearer ${env:GW_KEY}", "Basic ${AUTH}", "${A}:${B}"],
)
def test_header_values_made_of_references_stay(value):
    assert redact({"headers": {"Authorization": value}}) == (
        {"headers": {"Authorization": value}},
        False,
    )


def test_header_value_with_a_reference_and_a_secret_is_hidden():
    assert redact({"headers": {"Authorization": "${A} SENTINEL_SECRET_X"}})[0] == {
        "headers": {"Authorization": SECRET}
    }


def test_redact_text_hides_tokens_inside_free_text():
    text = f"error: bad token {GITHUB_LIKE} for Bearer abcdefgh12345 at url"
    assert redact_text(text) == f"error: bad {SECRET} for {SECRET} at url"


def test_redact_text_keeps_references_and_json_punctuation():
    text = '{"headers": {"Authorization": "Bearer ${GW_KEY}"}}'
    assert redact_text(text) == text
    assert (
        redact_text('{"Authorization": "Bearer abcdefgh12345"}')
        == f'{{"Authorization": "{SECRET}"}}'
    )


def test_secret_env_pairs_in_args_are_hidden():
    entry = {
        "args": [
            "run",
            "-e",
            "N8N_API_KEY=SENTINEL_SECRET_ARG",
            "-e",
            "LOG_LEVEL=error",
            "-e",
            "N8N_API_URL=http://host:5678",
            "-e",
            "TOKEN=${TOKEN}",
        ]
    }
    redacted, found = redact(entry)
    assert redacted["args"] == [
        "run",
        "-e",
        f"N8N_API_KEY={SECRET}",
        "-e",
        "LOG_LEVEL=error",
        "-e",
        "N8N_API_URL=http://host:5678",
        "-e",
        "TOKEN=${TOKEN}",
    ]
    assert found


def test_keychain_references_in_args_show_as_hidden_and_are_no_secret():
    # gateway.json keeps a moved argument's secret part as a Keychain reference.
    entry = {
        "args": [
            "--token",
            {"keychain": "files/args.1"},
            {"keychain": "files/args.2", "prefix": "--api-key="},
            "plain",
        ]
    }
    redacted, found = redact(entry)
    assert redacted["args"] == ["--token", SECRET, f"--api-key={SECRET}", "plain"]
    assert not found


def test_tokens_inside_longer_strings_are_hidden():
    jwt = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjMifQ.c2lnbmF0dXJlLXZhbHVl"
    redacted, found = redact({"args": [f"CONFIG={jwt}"], "command": f"run --x {GITHUB_LIKE}"})
    assert redacted == {"args": [f"CONFIG={SECRET}"], "command": f"run --x {SECRET}"}
    assert found


@pytest.mark.parametrize(
    ("line", "want"),
    [
        ("PASSWORD=hunter2hunter2", f"PASSWORD={SECRET}"),
        ("export API_KEY=abc123", f"export API_KEY={SECRET}"),
        ("password: correct horse", f"password: {SECRET}"),
        ("- token: SENTINEL_SECRET_X", f"- token: {SECRET}"),
        ("db at postgres://admin:s3cret@localhost/app", f"db at postgres://{SECRET}@localhost/app"),
        (f"use {GITHUB_LIKE} here", f"use {SECRET} here"),
        ("API_KEY=${API_KEY}", "API_KEY=${API_KEY}"),
        ('  "apiKey": "abc123secretvalue",', f'  "apiKey": {SECRET}'),
        ('{"token":"abc123secretvalue"}', f'{{"token":{SECRET}'),
        ("'password': 'hunter2hunter2'", f"'password': {SECRET}"),
        ("DB_PASS=hunter2hunter2", f"DB_PASS={SECRET}"),
        ("MYSQL_PWD=hunter2hunter2", f"MYSQL_PWD={SECRET}"),
        ("PRIVATE_KEY=abc123", f"PRIVATE_KEY={SECRET}"),
        ("cookie: session=abc123", f"cookie: {SECRET}"),
        ("key AIza" + "B" * 35 + " here", f"key {SECRET} here"),
        ("Bring your passport.", "Bring your passport."),
        ("Run `make test` before each commit.", "Run `make test` before each commit."),
        ("See https://example.com/docs for more.", "See https://example.com/docs for more."),
    ],
)
def test_redact_line_hides_secrets_in_free_text(line, want):
    assert redact_line(line) == want


@pytest.mark.parametrize(
    ("text", "secret"),
    [
        ("ghp_" + "a" * 36, True),
        ("sk-ant-" + "a" * 40, True),
        ("https://bob:hunter2@example.com", True),
        ("-xhttp://bob:pw@proxy", True),
        ("1https://bob:pw@example.com", True),
        (".https://bob:pw@example.com", True),
        ("-----BEGIN OPENSSH PRIVATE KEY-----", True),
        ("password: hunter2hunter2", True),
        ("Authorization: Bearer abcdefgh12345678", True),
        ('{"apiKey": "abc123secretvalue"}', True),
        ("task-accessibility-checklist", False),
        ("Use basic understanding of tokens.", False),
        ("ssh://git@github.com/a/b", False),
        ("api_key=${API_KEY}", False),
        ("token: <your token>", False),
        ("password: your-password-here", False),
        ("secret: {{ secrets.KEY }}", False),
        ("TOKEN=ChangeMe-later-on", False),
        ("SECRET_KEY = 'ab12cd34ef56'", True),
        ("aws_secret_access_key = wJalrXUtnFEMI7K7MDENG", True),
        ('private_key: "a1b2c3d4e5f6"', True),
        ('"apiKey": "k9k9k9k9k9"', True),
        ("password: required", False),
        ("token=automatic", False),
        ("apiKey: process.env.API_KEY", False),
        ("max_tokens: 4096", False),
    ],
)
def test_likely_secret(text, secret):
    assert likely_secret(text) is secret


def test_likely_secret_is_quick_on_one_long_line():
    mib = 1024 * 1024
    lines = [
        "a" * (2 * mib),
        "password" * (2 * mib // 8),
        "x" * mib + ":" + "y" * mib,
        "a:b" * (2 * mib // 3),
    ]
    start = time.perf_counter()
    assert not any(likely_secret(line) for line in lines)
    assert time.perf_counter() - start < quick(3)
    assert likely_secret("a" * mib + " https://bob:hunter2@example.com")


SAMPLE = '{"version": 1, "apiKey": "sample1234"}'
PRETTY = '{\n  "apiKey": "sample1234",\n  "version": 1\n}\n'


@pytest.mark.parametrize(
    ("text", "as_json", "secret"),
    [
        # Each field is judged with its own value, in either order.
        (SAMPLE, True, True),
        ('{"apiKey": "sample1234", "version": 1}', True, True),
        ('{"version":1,"apiKey":"sample1234"}', True, True),
        (PRETTY, True, True),
        (SAMPLE, False, True),
        (PRETTY, False, True),
        # A harmless field never takes a later field's value.
        ('{"token": "none", "version": "v2abc12345"}', True, False),
        ('{"token":"none","version":"v2abc12345"}', False, False),
        ('{\n  "token": "none",\n  "build": "v2abc12345"\n}', True, False),
        # Nested, in an array of objects, and a field given twice.
        ('{"a": {"b": {"client_secret": "abc12345xyz"}}}', True, True),
        ('{"list": [{"name": "x"}, {"password": "abc12345xyz"}]}', True, True),
        ('{"token": "abc12345xyz", "token": "none"}', True, True),
        ('{"apiKey": ["sample1234"]}', True, True),
        ('{"auth": {"token": "${TOKEN}"}}', True, False),
        # JSON that does not parse is read as text.
        ('{"version": 1, "apiKey": "sample1234",', True, True),
        # YAML with a comment after the value, and env lines.
        ("api_key: abc123def456  # set: later", False, True),
        ("name: notes  # token: see the docs", False, False),
        # A `key:` after a space is no next field: the value runs on (errs toward a secret).
        ("token: none  # version: v2abc12345", False, True),
        ("export API_TOKEN=abc123def456 LOG_LEVEL=info", False, True),
        ("LOG=v2abc12345 API_TOKEN=none", False, False),
        ("token: https://example.com/a/b", False, False),
    ],
)
def test_likely_secret_judges_each_field_by_its_own_value(text, as_json, secret):
    assert likely_secret(text, as_json=as_json) is secret


def test_likely_secret_is_quick_on_compact_json():
    mib, fields = 1024 * 1024, 50_000
    value = "v" * 29
    text = "{" + ",".join(f'"k{n:05}":"{value}"' for n in range(fields)) + "}"
    text = text[:-2] + "v" * (2 * mib - len(text)) + '"}'  # the last value fills 2 MiB
    assert len(text) == 2 * mib
    start = time.perf_counter()
    assert not likely_secret(text, as_json=True)
    assert not likely_secret(text)
    assert time.perf_counter() - start < quick(3)


@pytest.mark.parametrize(
    ("text", "as_json"),
    [
        # The reviewer's inputs: padding stays in the value.
        ("api_key: sample1234", False),
        ("api_key: sample1234==", False),
        ('api_key: "sample1234=="', False),
        ("Authorization: Basic sample1234==", False),
        ('{"api_key":"sample1234=="}', True),
        # One and two padding characters, quoted and unquoted, YAML, env and Markdown.
        *(
            (line.format(pad=pad), False)
            for pad in ("=", "==")
            for line in (
                "api_key: sample1234{pad}",
                "api_key: 'sample1234{pad}'",
                'api_key: "sample1234{pad}"',
                "API_KEY=sample1234{pad}",
                'API_KEY="sample1234{pad}"',
                "- **Token:** sample1234{pad} for the test server",
                "Authorization: Basic sample1234{pad}",
            )
        ),
        # Base64 with + and / inside, and a padded value before a genuine next field.
        ("api_key: ab+cd/ef12+gh==", False),
        ("API_KEY=sample1234== LOG_LEVEL=info", False),
        # A genuine next field on the same line: each field keeps its own value.
        ('{"a": 1, "apiKey": "sample1234"', True),
        ("user=bob password=hunter2hunter2 host=x", False),
        # What a next-field rule must not cut at: a URL, a query string, a quoted value.
        ("token: https://example.com/cb?code=abc12345&state=x", False),
        ("api_key: https://user.example:8443/k/abc12345", False),
        ('password: "my pass: abc12345x"', False),
        ("password: 'two words: abc12345x'", False),
        ("password: one = abc12345x", False),
        ("secret: abc: def12345", False),
    ],
)
def test_padding_and_values_that_look_like_fields_stay_in_the_value(text, as_json):
    assert likely_secret(text, as_json=as_json) is True


@pytest.mark.parametrize(
    "text",
    [
        "user=bob password=none host=v2abc12345",
        '{"token": "none", "build": "v2abc12345"',
        "token: none, build=v2abc12345",
    ],
)
def test_a_genuine_next_field_still_ends_a_value(text):
    assert likely_secret(text) is False
