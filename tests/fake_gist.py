"""A GitHub of gists for tests: a small script stands in for `gh`, and `get` for the unsigned read
of a gist's file. Everything is kept in one JSON file in `folder`, so the test, the server and the
script see the same gists. No network, no real `gh`.

The script is this same file, run with the standard library alone. It answers exactly the
commands Kitden runs, as `gh`'s own `--jq` would. Any other command, or a crash, ends with code 70
and fails the test (conftest's `fake_github_guard`).

Checked by hand 2026-12-25 (gh 2.103.3): `history` is newest first, also in a change's own answer;
the same content with another description is a new revision; `truncated` is there, false; `size`
counts bytes; asked for its facts, a deleted gist ends with code 1 and "HTTP 404" in standard
error; a delete with `--silent` prints nothing.
Checked by hand 2026-12-26 (gh 2.103.3), for the list: with `-i` the status line ends in LF, each
header and the empty line in CR LF, then come the number of gists and the rows, each ending in LF;
there is one `X-Oauth-Scopes` header; a page past the end gives 0 and ends with code 0.
The filter's guard (only an array of gists passes) came later and is not played here: this GitHub
always gives such an array. not checked: the guard in `gh`'s own jq.
Not as here: GitHub still served a deleted gist's text at its pinned address 200 seconds later, so
no test may take from this fake that a deleted Kit cannot be read.
not checked: a change or delete by another account, or of a gist that is gone, is a 404; the same
content with the same description is a new revision; what the list answers to a token without the
gist scope.
"""

import contextlib
import fcntl
import hashlib
import json
import os
import re
import shlex
import sys
import time
import traceback
from pathlib import Path
from typing import ClassVar

FILE = "kitden-kit.json"
GIST = "https://gist.github.com"
HOLD_SECONDS = 20
PER_PAGE = 100
NOT_FOUND = (1, '{"message": "Not Found", "status": "404"}', "gh: Not Found (HTTP 404)\n")


@contextlib.contextmanager
def opened(folder: Path):
    """The state, held by one process or thread at a time, and written back at the end."""
    with (folder / "lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = json.loads((folder / "state.json").read_text())
        yield state
        new = folder / "state.new"
        new.write_text(json.dumps(state))
        os.replace(new, folder / "state.json")


def _next(state: dict, length: int) -> str:
    """A new id or revision of `length` hex letters."""
    state["count"] += 1
    return hashlib.sha256(str(state["count"]).encode()).hexdigest()[:length]


def _touch(state: dict, gist: dict, text: str | None) -> None:
    """The gist changed now; `text` is its new revision's, None for the same revision."""
    state["count"] += 1
    minutes, seconds = divmod(state["count"], 60)
    gist["updated"] = f"2026-12-25T10:{minutes:02}:{seconds:02}Z"
    if text is not None:
        revision = _next(state, 40)
        gist["versions"].insert(0, revision)
        gist["texts"][revision] = text
        gist["size"] = len(text.encode())


def _edit(state: dict, gist: dict, text: str | None, facts: dict) -> None:
    unknown = set(facts) - set(gist)
    if unknown:
        raise KeyError(f"no such fact: {unknown}")
    _touch(state, gist, text)
    gist.update(facts)


def _facts(gist: dict) -> str:
    """What the filter FACTS gives."""
    shown = {key: value for key, value in gist.items() if key != "texts"}
    return json.dumps({**shown, "versions": gist["versions"][:2]}) + "\n"


def _add(state: dict, text: str, description: str) -> dict:
    """A new secret gist of the account, with one Kit file."""
    me, made = state["account"], _next(state, 32)
    gist = state["gists"][made] = {
        "id": made,
        "owner": me["id"],
        "login": me["login"],
        "public": False,
        "description": description,
        "updated": "",
        "cut": False,
        "files": 1,
        "kit": True,
        "size": 0,
        "versions": [],
        "texts": {},
    }
    _touch(state, gist, text)
    return gist


def _list(state: dict, page: int) -> str:
    """What `gh api -i` prints for a page of the account's gists, with the filter LIST."""
    mine = [gist for gist in state["gists"].values() if gist["owner"] == state["account"]["id"]]
    mine.sort(key=lambda gist: gist["updated"], reverse=True)
    shown = mine[(page - 1) * PER_PAGE : page * PER_PAGE]
    keys = ("id", "owner", "login", "public", "description", "updated", "files")
    rows = [
        json.dumps({key: gist[key] for key in keys} | {"description": gist["description"][:73]})
        for gist in shown
        if gist["kit"]
    ]
    scopes = "" if state["scopes"] is None else f"X-Oauth-Scopes: {state['scopes']}\r\n"
    head = f"HTTP/2.0 200 OK\nX-Made-Up: zq-gh-header\r\n{scopes}\r\n"
    return head + "".join(f"{line}\n" for line in (len(shown), *rows))


# --- The script ---------------------------------------------------------------------------------


def _read(state: dict, args: list[str]) -> tuple[str, str]:
    """The command's name and the gist it is about (for a list, its page); "unknown" when Kitden
    does not run it."""
    who, facts = ["--jq", state["who"]], ["--jq", state["facts"]]
    if args == ["api", "user", *who]:
        return "who", ""
    if args[:3] == ["gist", "create", "--desc"] and args[4:] == ["--filename", FILE, "-"]:
        return "create", ""
    page = re.fullmatch(r"gists\?per_page=100&page=([1-9][0-9]*)", args[2]) if args[2:] else None
    if page and args == ["api", "-i", args[2], "--jq", state["list"]]:
        return "list", page.group(1)
    for name, before, after in (
        ("facts", ["api"], facts),
        ("patch", ["api", "--method", "PATCH"], ["--input", "-", *facts]),
        ("delete", ["api", "--method", "DELETE"], ["--silent"]),
    ):
        n = len(before)
        asked = re.fullmatch(r"gists/([0-9a-f]+)", args[n]) if len(args) > n else None
        if asked and args == [*before, args[n], *after]:
            return name, asked.group(1)
    return "unknown", ""


def _act(state: dict, name: str, gist: str, args: list[str], data: bytes) -> tuple[int, str, str]:
    """Do the command: its exit code, output and error output."""
    me, gists = state["account"], state["gists"]
    if name == "unknown":
        raise ValueError(f"not a command of Kitden: {args}")
    if name == "who":
        return 0, json.dumps([me["id"], me["login"]]) + "\n", ""
    if name == "create":
        made = _add(state, data.decode(), args[3])
        return 0, f"{GIST}/{me['login']}/{made['id']}\n", ""
    if name == "list":
        return 0, _list(state, int(gist)), ""
    found = gists.get(gist)
    if found is None or (name != "facts" and found["owner"] != me["id"]):
        return NOT_FOUND
    if name == "delete":
        del gists[gist]
        return 0, "", ""
    if name == "patch":
        body = json.loads(data)
        text = body["files"][FILE]["content"]
        facts = {"description": body["description"], "size": len(text.encode())}
        _edit(state, found, None if state["no_new_revision"] else text, facts)
        state["no_new_revision"] = False
    return 0, _facts(found), ""


def _wait(folder: Path) -> None:
    ends = time.monotonic() + HOLD_SECONDS
    while not (folder / "go").exists() and time.monotonic() < ends:
        time.sleep(0.02)


def main(folder: Path, args: list[str]) -> int:
    data = b"" if args[-1:] != ["-"] and "--input" not in args else sys.stdin.buffer.read()
    with opened(folder) as state:
        name, gist = _read(state, args)
        state["runs"].append([name, args, data.decode("latin-1")])
        told = {key: state[key].pop(name, None) for key in ("fail", "before", "hold")}
    fail = told["fail"]
    acts_first = fail is not None and fail["after"]
    if told["hold"] and not acts_first:
        _wait(folder)
    code, out, err = 0, "", ""
    with opened(folder) as state:
        if told["before"]:
            _edit(state, state["gists"][gist], *told["before"])
        if fail is None or acts_first:
            code, out, err = _act(state, name, gist, args, data)
    if told["hold"] and acts_first:
        _wait(folder)
    if fail is not None:
        code, err = fail["code"], fail["err"]
        out = out if fail["out"] is None else fail["out"]
    sys.stdout.write(out)
    sys.stderr.write(err)
    return code


# --- The test's side ----------------------------------------------------------------------------


class FakeGitHub:
    """`find` and `get` go where Kitden takes `find=` and `get_link=`. The account is 1001,
    "someone", until `switch`."""

    folders: ClassVar[list[Path]] = []  # of this test

    def __init__(self, folder: Path) -> None:
        from kitden import kit_link

        folder.mkdir(parents=True, exist_ok=True)
        self.folder = folder
        self.folders.append(folder)
        self._status = kit_link.Status
        state = {
            "who": kit_link.who_command()[-1],
            "facts": kit_link.FACTS,
            "list": kit_link.LIST,
            "scopes": "gist, read:org, repo",
            "account": {"id": 1001, "login": "someone"},
            "gists": {},
            "runs": [],
            "fail": {},
            "before": {},
            "hold": {},
            "no_new_revision": False,
            "raw_fails": [0, 0],
            "raw_reads": [],
            "count": 0,
        }
        (folder / "state.json").write_text(json.dumps(state))
        script = folder / "gh"
        command = shlex.join([sys.executable, "-I", "-S", __file__, str(folder)])
        script.write_text(f'#!/bin/sh\nexec {command} "$@"\n')
        script.chmod(0o755)

    def find(self, name: str, home: Path) -> str | None:
        return str(self.folder / "gh") if name == "gh" else None

    def get(self, address: str) -> bytes:
        """The file at a raw address: at its revision, or the newest."""
        with opened(self.folder) as state:
            state["raw_reads"].append(address)
            after, times = state["raw_fails"]
            failing = after == 0 and times > 0
            state["raw_fails"] = [max(0, after - 1), times - failing]
        if failing:
            raise OSError("the raw read failed, as told")
        login, gist, _, *revision, _ = address.split("/")[3:]
        found = state["gists"].get(gist)
        if found is not None and found["login"] == login:
            text = found["texts"].get(revision[0] if revision else found["versions"][0])
            if text is not None:
                return text.encode()
        raise self._status(404)

    @property
    def _state(self) -> dict:
        with opened(self.folder) as state:
            return state

    @property
    def gists(self) -> dict:
        """A copy, by id: the fields of `kit_link.Facts`, `versions` whole, and `texts` by
        revision."""
        return self._state["gists"]

    @property
    def runs(self) -> list[tuple[list[str], bytes]]:
        """Each run's arguments and what it read from standard input."""
        return [(args, data.encode("latin-1")) for _, args, data in self._state["runs"]]

    @property
    def names(self) -> list[str]:
        """Each run's command: who, facts, list, create, patch, delete or unknown."""
        return [name for name, _, _ in self._state["runs"]]

    @property
    def raw_reads(self) -> list[str]:
        """Each address the unsigned read was asked for, also when it failed."""
        return self._state["raw_reads"]

    @classmethod
    def crashes(cls) -> list[str]:
        """What the script said when it crashed, in any fake of this test. Said once."""
        files = [folder / "crashed" for folder in cls.folders]
        cls.folders.clear()
        return [file.read_text() for file in files if file.exists()]

    def switch(self, id: int, login: str) -> None:
        with opened(self.folder) as state:
            state["account"] = {"id": id, "login": login}

    def add(self, *, text: str = "", **facts) -> str:
        """A gist of the account made elsewhere: its id."""
        with opened(self.folder) as state:
            gist = _add(state, text, "")
            _edit(state, gist, None, facts)
            return gist["id"]

    def scopes(self, value: str | None) -> None:
        """The value of the list's `X-Oauth-Scopes` header; None for no such header."""
        with opened(self.folder) as state:
            state["scopes"] = value

    def edit(self, gist: str, *, text: str | None = None, **facts) -> None:
        """A change made on another computer. A text is always a new revision."""
        with opened(self.folder) as state:
            _edit(state, state["gists"][gist], text, facts)

    def rewrite(self, gist: str, revision: str, text: str) -> None:
        """Another text at a revision, which GitHub never does: for a page that names a revision
        whose text is not a Kit it could hold."""
        with opened(self.folder) as state:
            state["gists"][gist]["texts"][revision] = text

    def forget_runs(self) -> None:
        with opened(self.folder) as state:
            state["runs"] = []

    def fail(
        self, name: str, *, code: int = 1, err: str = "", out: str | None = None, after=False
    ) -> None:
        """The next run of `name` ends so, and does nothing; with `after` it acts first. With no
        `out` it prints what it would have, which is nothing when it did not act."""
        with opened(self.folder) as state:
            state["fail"][name] = {"code": code, "err": err, "out": out, "after": after}

    def before(self, name: str, *, text: str | None = None, **facts) -> None:
        """`edit` of the same gist, just before the next run of `name`: facts, patch or delete,
        the commands that name a gist."""
        if name not in ("facts", "patch", "delete"):
            raise ValueError(f"{name} names no gist to change")
        with opened(self.folder) as state:
            state["before"][name] = [text, facts]

    def no_new_revision(self) -> None:
        """The next change by Kitden answers with its new facts, and the newest revision stays the
        held one, with its old text. GitHub was not seen to do so."""
        with opened(self.folder) as state:
            state["no_new_revision"] = True

    def hold(self, name: str) -> None:
        """The next run of `name` waits for `let_go` before it acts, or after when `fail` has
        `after`."""
        (self.folder / "go").unlink(missing_ok=True)
        with opened(self.folder) as state:
            state["hold"][name] = True

    def let_go(self) -> None:
        (self.folder / "go").touch()

    def raw_fails(self, times: int, after: int = 0) -> None:
        """The next `times` unsigned reads fail, once `after` more have gone well."""
        with opened(self.folder) as state:
            state["raw_fails"] = [after, times]


if __name__ == "__main__":
    try:
        sys.exit(main(Path(sys.argv[1]), sys.argv[2:]))
    except Exception:  # noqa: BLE001 - kept for the test, which fails with it
        (Path(sys.argv[1]) / "crashed").write_text(traceback.format_exc())
        sys.exit(70)
