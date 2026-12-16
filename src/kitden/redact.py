"""The single place where secret values are removed (FR-006).

Everything shown on the page, printed by `scan`, written to the change log, or returned by the
MCP server passes through `redact` first.
"""

import bisect
import json
import re
from typing import Any
from urllib.parse import unquote_plus, urlsplit, urlunsplit

from kitden.local_gateway.keychain import is_arg_reference

SECRET = "[secret]"  # noqa: S105 - placeholder text, not a password

# Maps whose values are secrets (env values, header values) in Claude Code, Codex and Cursor.
# Codex `env_http_headers` holds variable names, not values, so it is not listed here.
_SECRET_MAPS = {"env", "headers", "http_headers"}

_REFERENCE = re.compile(r"\$\{(env:)?[A-Za-z_][A-Za-z0-9_]*(:-[^}]*)?\}")
_SECRET_WORD = r"(api[-_]?key|access[-_]?key|token|secret|password|passwd|auth|credential|sig)"  # noqa: S105 - pattern of secret names
_SECRET_FLAG = re.compile(rf"--?[A-Za-z0-9_-]*{_SECRET_WORD}[A-Za-z0-9_-]*", re.I)
_SECRET_FLAG_VALUE = re.compile(rf"(--?[A-Za-z0-9_-]*{_SECRET_WORD}[A-Za-z0-9_-]*)=.+", re.I)
_SECRET_PARAM = re.compile(rf".*{_SECRET_WORD}.*", re.I)
# `NAME=value` arguments, for example `docker run -e API_KEY=...`.
_SECRET_PAIR = re.compile(
    rf"(?P<name>[A-Za-z0-9_.-]*{_SECRET_WORD}[A-Za-z0-9_.-]*)=(?P<value>.+)", re.I
)
_HEADER_ARG = re.compile(
    r"([A-Za-z0-9-]*(authorization|token|key|cookie|secret)[A-Za-z0-9-]*)\s*:\s*\S.*", re.I
)
_TOKEN_SHAPES = (
    re.compile(
        r"(sk-|sk_|ghp_|gho_|ghu_|ghs_|github_pat_|xox[baprs]-|glpat-|AKIA)[A-Za-z0-9_\-]{16,}"
    ),
    re.compile(r"eyJ[\w-]+\.[\w-]+\.[\w-]+"),
    re.compile(r"AIza[0-9A-Za-z_-]{35}"),  # a Google API key
    re.compile(r"(?i)(bearer|basic|token)\s+(?!\$\{)[^\s\"']{8,}"),
)


_AUTH_SCHEME = re.compile(r"(?i)\s*((bearer|basic|token)\s+)?")


def _is_reference(value: Any) -> bool:
    """`${VAR}`, or a value built only from references, like `Bearer ${VAR}`."""
    if not isinstance(value, str) or not _REFERENCE.search(value):
        return False
    rest = _REFERENCE.sub("", value)
    return bool(_AUTH_SCHEME.fullmatch(rest.replace(":", " ")))


class _Redactor:
    def __init__(self) -> None:
        self.found = False

    def secret(self) -> str:
        self.found = True
        return SECRET

    def walk(self, value: Any, key: str | None = None) -> Any:
        if isinstance(value, dict):
            return {k: self._field(k, v) for k, v in value.items()}
        if isinstance(value, list):
            return self._args(value) if key == "args" else [self.walk(v) for v in value]
        if isinstance(value, str):
            return self._string(value)
        return value

    def _field(self, key: str, value: Any) -> Any:
        if key in _SECRET_MAPS and isinstance(value, dict):
            return {k: v if _is_reference(v) else self.secret() for k, v in value.items()}
        return self.walk(value, key)

    def _args(self, args: list[Any]) -> list[Any]:
        out: list[Any] = []
        hide_next = False
        for arg in args:
            if is_arg_reference(arg):  # kept in the Keychain: hidden, and not a secret here
                out.append(f"{arg.get('prefix', '')}{SECRET}")
            elif hide_next and not _is_reference(arg):
                out.append(self.secret())
            elif isinstance(arg, str) and (m := _SECRET_FLAG_VALUE.fullmatch(arg)):
                self.found = True
                out.append(f"{m.group(1)}={SECRET}")
            elif (
                isinstance(arg, str)
                and (m := _SECRET_PAIR.fullmatch(arg))
                and not _is_reference(m.group("value"))
            ):
                self.found = True
                out.append(f"{m.group('name')}={SECRET}")
            else:
                out.append(self.walk(arg))
            hide_next = isinstance(arg, str) and bool(_SECRET_FLAG.fullmatch(arg))
        return out

    def _string(self, value: str) -> str:
        if _is_reference(value):
            return value
        if any(shape.fullmatch(value) for shape in _TOKEN_SHAPES):
            return self.secret()
        if m := _HEADER_ARG.fullmatch(value):
            self.found = True
            return f"{m.group(1)}: {SECRET}"
        if value.startswith(("http://", "https://")):
            return self._url(value)
        hidden = redact_text(value)  # a token inside a longer string
        self.found = self.found or hidden != value
        return hidden

    def _url(self, url: str) -> str:
        parts = urlsplit(url)
        netloc = parts.netloc
        if "@" in netloc:
            self.found = True
            netloc = f"{SECRET}@{netloc.rsplit('@', 1)[1]}"
        query = []
        for pair in parts.query.split("&") if parts.query else []:
            name, sep, val = pair.partition("=")
            if sep and _SECRET_PARAM.fullmatch(unquote_plus(name)) and not _is_reference(val):
                pair = f"{name}={self.secret()}"
            query.append(pair)
        return urlunsplit((parts.scheme, netloc, parts.path, "&".join(query), parts.fragment))


def redact(value: Any) -> tuple[Any, bool]:
    """Return a redacted copy of `value` and whether any secret was removed."""
    redactor = _Redactor()
    result = redactor.walk(value)
    return result, redactor.found


def redact_text(text: str) -> str:
    """Hide token-shaped parts of free text, such as a client command's output."""
    for shape in _TOKEN_SHAPES:
        text = shape.sub(SECRET, text)
    return text


# In free text: `NAME=value`, `name: value` or `"name": value` whose name says secret (free
# text also has these words), and a URL's user:password.
_LINE_WORD = rf"({_SECRET_WORD[1:-1]}|pass\b|pwd|private[-_]?key|cookie)"
_LINE_PAIR = re.compile(
    rf"(?<![A-Za-z0-9_.-])(?P<name>[A-Za-z0-9_.-]*{_LINE_WORD}[A-Za-z0-9_.-]*)"
    r"(?P<sep>[\"']?\s*[:=]\s*)(?P<value>.*)",
    re.I,
)
_URL_USER = re.compile(r"(?i)\b([a-z][a-z0-9+.-]*://)[^\s/@]+@")


def redact_line(line: str) -> str:
    """Hide secrets in one line of free text, such as an instruction file: token shapes, a
    URL's user and password, and the rest of the line after a secret-looking name and `=` or
    `:`. A few harmless words may be hidden too."""
    line = _URL_USER.sub(lambda m: f"{m.group(1)}{SECRET}@", line)
    line = redact_text(line)
    m = _LINE_PAIR.search(line)
    value = m.group("value").strip() if m else ""
    if m and value and not _is_reference(value) and value != SECRET:
        line = f"{line[: m.start('value')]}{SECRET}"
    return line


# For text that leaves this computer (a Kit's name, a shared skill's files): a token shape that
# starts a word, a URL's user:password, a private key block, or a secret field with a real value.
_SECRET_SHAPES = (
    *(re.compile(r"(?<![A-Za-z0-9_-])" + shape.pattern) for shape in _TOKEN_SHAPES[:3]),
    # A short scheme, so a long line is read in linear time, not once per letter.
    re.compile(r"[A-Za-z][A-Za-z0-9+.-]{0,31}://[^\s/@:]+:[^\s/@]+@"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
)
# A field: a name, then `:` or `=`. Only a secret-named one is judged, so a wide match is fine.
_FIELD = re.compile(r"(?<![A-Za-z0-9_-])(?P<name>[A-Za-z0-9_-]+)[\"']?[ \t]*[:=]")
# Where a genuine next field starts, so the value before it ends: a quoted key (`, "b": `), a key
# after a comma or bracket (`{a: 1, b: 2}`), or `NAME=value` after a space, `,` or `;`. Never
# padding (`abc==`), a URL, a query string (`?a=b&c=d`) or `key: ` after a plain space.
_NEXT = re.compile(
    r"""(?:^|(?<=[,{\[\s]))["'][A-Za-z0-9_-]+["'][ \t]*:"""
    r"""|(?<=[,{\[])[ \t]*[A-Za-z0-9_-]+[ \t]*:(?=[\s"']|$)"""
    r"""|(?:^|(?<=[\s,;]))[A-Za-z0-9_-]+=(?=[^\s="'])""",
    re.M,
)
_FIELD_WORD = re.compile(
    r"(?i)password|passwd|secret|token|api[_-]?key|access[_-]?key|private[_-]?key|authorization"
)
_REFERENCE_START = ("$", "<", "{", "process.env", "os.environ", "env.")
# A word of a value: never across a space, quote, `,`, `;`, `:` or `=`, so `abc12345==` is
# `abc12345`, and a field's value starts on a word's start.
_WORD = re.compile(r"[^\s\"'`,;:=]+")


def _secret_word(word: str) -> bool:
    """8 or more characters with a letter and a digit, and not a reference to a value."""
    return (
        len(word) >= 8
        and any(c.isalpha() for c in word)
        and any(c.isdigit() for c in word)
        and not word.startswith(_REFERENCE_START)
    )


def _secret_value(value: str) -> bool:
    return any(_secret_word(w) for w in _WORD.findall(value))


def _secret_fields(text: str) -> bool:
    """A secret-named field whose own value holds a secret word. A value runs to the line's end
    or to a genuine next field (_NEXT) after it; a quoted value first runs to its closing quote.
    When unsure, a value runs on: that errs toward a secret. Scans the text once for field
    boundaries and uses binary search for each candidate."""
    cuts: list[int] | None = None
    secret_words: list[int] = []  # where each secret word of the text starts
    line_end = -1
    quote_at: dict[str, int] = {}  # each quote's next place, found once per stretch of text
    for m in _FIELD.finditer(text):
        if not _FIELD_WORD.search(m.group("name")):
            continue
        if cuts is None:  # read once, only when a secret-named field is there
            cuts = [c.start() for c in _NEXT.finditer(text)]
            secret_words = [w.start() for w in _WORD.finditer(text) if _secret_word(w.group())]
        if line_end < m.end():
            line_end = text.find("\n", m.end())
            line_end = len(text) if line_end < 0 else line_end
        start = after = m.end()
        while after < line_end and text[after] in " \t":
            after += 1
        if after < line_end and text[after] in "\"'":
            quote = text[after]
            if quote_at.get(quote, -1) <= after:
                found = text.find(quote, after + 1)
                quote_at[quote] = len(text) if found < 0 else found
            after = quote_at[quote]
        n = bisect.bisect_right(cuts, after)
        end = min(cuts[n], line_end) if n < len(cuts) else line_end
        # A secret word that starts in the value (one may run past `end`: it counts).
        n = bisect.bisect_left(secret_words, start)
        if n < len(secret_words) and secret_words[n] < end:
            return True
    return False


class _Object(list):
    """A JSON object as its (key, value) pairs, a repeated key kept."""


def _secret_json(value: Any) -> bool:
    """Every key and value at any depth: a secret-named key with a secret word anywhere in its
    value, or a key or text value that is a secret as text."""
    stack: list[tuple[Any, bool]] = [(value, False)]
    while stack:
        node, named = stack.pop()
        if isinstance(node, str):
            if (named and _secret_value(node)) or _secret_text(node):
                return True
        elif isinstance(node, _Object):
            for key, inner in node:
                if _secret_text(key):
                    return True
                stack.append((inner, named or bool(_FIELD_WORD.search(key))))
        elif isinstance(node, list):
            stack.extend((inner, named) for inner in node)
    return False


def _secret_text(text: str) -> bool:
    return any(shape.search(text) for shape in _SECRET_SHAPES) or _secret_fields(text)


def likely_secret(text: str, as_json: bool = False) -> bool:
    """True when `text` likely holds a secret value. Some harmless text may count too. With
    `as_json` (a `.json` file), text that reads as JSON is judged key by key."""
    if any(shape.search(text) for shape in _SECRET_SHAPES):
        return True
    if as_json:
        try:
            value = json.loads(text, object_pairs_hook=_Object)
        except (ValueError, RecursionError):
            pass
        else:
            return _secret_json(value)
    return _secret_fields(text)


def masked_command(command: list[str]) -> list[str]:
    """A client command as the page, the change record and the log keep it: an argument that
    holds an entry as JSON (`claude mcp add-json <name> <json>`) is redacted. The command that
    runs still carries the real values."""
    out = []
    for arg in command:
        try:
            value = json.loads(arg)
        except ValueError:
            value = None
        out.append(json.dumps(redact(value)[0]) if isinstance(value, dict) else arg)
    return out
