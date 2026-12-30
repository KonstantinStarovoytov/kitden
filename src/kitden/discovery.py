"""Read online catalogs only on request. Install through the normal change engine.

Checked 2026-10-29: skills.sh's CLI uses /api/search (vercel-labs/skills/src/find.ts).
MCP Registry: modelcontextprotocol/registry/docs/reference/api/official-registry-api.md.
GitHub: docs.github.com/en/rest/git/trees. No downloaded code is executed here.
"""

import contextlib
import contextvars
import copy
import hashlib
import io
import json
import os
import re
import shutil
import stat
import tempfile
import threading
import time
import zipfile
import zlib
from dataclasses import dataclass
from http.client import HTTPException
from pathlib import Path, PurePosixPath
from urllib.error import HTTPError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from kitden.changes.actions import SIGN_IN_LATER, NeedsAccess, access_needed
from kitden.changes.copy_folder import CopyRefusedError, copy_folder, digest, remove_folder
from kitden.gateways import data_dir
from kitden.kit_files import PackageSkill, declared_name, files_digest, uses_outside
from kitden.kits import KitSkill
from kitden.marketplace_link import MARKET_NAME, repo_of
from kitden.names import NAME
from kitden.redact import redact
from kitden.views.skills import _read_skill, front_matter

MAX_BYTES = 20_000_000
HOSTS = {
    "api.github.com",
    "raw.githubusercontent.com",
    "codeload.github.com",
    "skills.sh",
    "www.skills.sh",
    "registry.modelcontextprotocol.io",
}
# GitHub's own hosts: a Kit fetch starts on them and every redirect must stay on them.
GITHUB = {"api.github.com", "raw.githubusercontent.com", "codeload.github.com"}
_GITHUB_ONLY = contextvars.ContextVar("github_only", default=False)
# Results sent at a time; the window asks for the next page.
PAGE = 60
PUBLIC_REPO = "Use a public GitHub repository: owner/repo."
DEFAULTS = [
    {"id": "skills.sh", "name": "skills.sh", "kind": "skills"},
    {"id": "mcp-registry", "name": "Official MCP Registry", "kind": "mcp"},
    {"id": "anthropics/claude-plugins-official", "name": "Claude plugins", "kind": "github"},
]


# Why a Kit skill was not checked. Fixed words: never a name, path or text from the Kit or GitHub.
KIT_OFFLINE = "Online sources are unavailable here."
KIT_UNAVAILABLE = "GitHub has no public copy of this skill at this commit."
KIT_INCOMPLETE = "Could not read this skill in full."
KIT_NO_SKILL = "This folder has no SKILL.md at this commit."
KIT_NAME = "The skill's name is not the one in the Kit."
KIT_OUTSIDE = "This skill uses files outside its folder."
KIT_GIT = "This skill contains a .git entry."
KIT_MORE = "This folder holds more than one skill or a plugin."
KIT_CHANGED = "Kitden's saved copy of this skill changed."
KIT_LINKS = "This skill contains symbolic links."
KIT_TOO_LARGE = "This skill is too large."
KIT_TOO_MANY = "This skill has too many files."
KIT_SLOW = "Reading this skill took too long."
KIT_UNSAFE = "This skill has an unsafe path."
# A skill.install whose Kit record this run does not hold, or no longer for the same copy,
# client and project (after a restart, or a changed copy): the page checks the source again.
KIT_AGAIN = "Check this skill's source again."
# A Kit record's id: never a catalog result's (those are 24 hex digits alone).
KIT_ID = re.compile(r"kit-[0-9a-f]{24}")
# The fetch's own refusals that a Kit row shows, in Kit words. Any other text is KIT_INCOMPLETE.
_KIT_WORDS = {
    "This skill contains symbolic links.": KIT_LINKS,
    "This repository contains symbolic links. Use its marketplace instead.": KIT_LINKS,
    "This source is too large. Choose a smaller repository.": KIT_TOO_LARGE,
    "This repository is too large to install.": KIT_TOO_LARGE,
    "This skill is too large to install.": KIT_TOO_LARGE,
    "This skill has too many files to install.": KIT_TOO_MANY,
    "Reading this skill took too long. Try a smaller source.": KIT_SLOW,
    "The source contains an unsafe path.": KIT_UNSAFE,
    KIT_OUTSIDE: KIT_OUTSIDE,
    KIT_CHANGED: KIT_CHANGED,
}
# Every way reading or unpacking an answer can fail: the row gets KIT_INCOMPLETE.
_BROKEN = (
    OSError,
    HTTPException,
    KeyError,
    TypeError,
    AttributeError,
    zipfile.BadZipFile,
    zlib.error,
    EOFError,
    NotImplementedError,
    RuntimeError,
)


@dataclass(frozen=True)
class KitRecord:
    """A Kit skill checked at its commit for one client and project, or (`files`) a skill a Kit
    file carries, checked from its text, with no repo, commit or path. Only
    Discovery.resolve_kit_skill and Discovery.package_record make one that a later step can
    find."""

    id: str
    repo: str
    commit: str
    path: str
    name: str
    digest: str  # copy_folder.digest of the checked folder
    client: str
    project: str
    folder: Path  # the checked public copy in the discovery cache
    files: bool = False


def kit_key(skill: KitSkill, made: str, client: str, project: str) -> str:
    """The id of a Kit record: only this reference, these files (`made`, their digest), this
    client and this project give it. Kit installs are told apart by it after a restart."""
    reference = [skill.repo, skill.commit, skill.path, skill.name]
    row = {"kit": reference, "digest": made, "client": client, "project": project}
    return "kit-" + row_key(row)


def package_key(name: str, made: str, client: str, project: str) -> str:
    """The id of a record for a skill a Kit file carries: its name, its files (`made`, their
    digest), this client and this project."""
    return "kit-" + row_key({"files": name, "digest": made, "client": client, "project": project})


def checked_url(url: str) -> str:
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.hostname not in HOSTS or parts.username or parts.port:
        raise ValueError("This catalog address is not supported.")
    return url


class CatalogRedirect(HTTPRedirectHandler):
    """Every hop is a checked address; during a Kit fetch, one on GitHub's own hosts only."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        checked_url(newurl)
        if _GITHUB_ONLY.get() and urlsplit(newurl).hostname not in GITHUB:
            raise ValueError("This catalog address is not supported.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download(url: str) -> bytes:
    request = Request(  # noqa: S310 - checked HTTPS hosts, redirects checked too
        checked_url(url), headers={"User-Agent": "Kitden", "Accept": "application/json"}
    )
    with build_opener(CatalogRedirect()).open(request, timeout=15) as response:
        content = response.read(MAX_BYTES + 1)
    if len(content) > MAX_BYTES:
        raise ValueError("This source is too large. Choose a smaller repository.")
    return content


def read_json(url: str) -> dict:
    value = json.loads(download(url))
    if not isinstance(value, dict):
        raise ValueError("The source returned an unreadable catalog.")
    return value


def popular_skills() -> list[dict]:
    """Read the public all-time leaderboard (checked 2026-10-29)."""
    page = download("https://skills.sh/").decode("utf-8")
    for script in re.findall(r"<script\b[^>]*>(.*?)</script\b[^>]*>", page, re.S | re.I):
        prefix = "self.__next_f.push("
        if not script.startswith(prefix):
            continue
        try:
            payload = json.loads(script[len(prefix) :].rstrip(";)").strip())
            text = payload[1]
            marker = '"initialSkills":'
            if not isinstance(text, str) or marker not in text:
                continue
            rows, _ = json.JSONDecoder().raw_decode(text.split(marker, 1)[1].lstrip())
            if isinstance(rows, list):
                return sorted(
                    [
                        r
                        for r in rows
                        if isinstance(r, dict) and isinstance(r.get("installs"), (int, float))
                    ],
                    key=lambda r: r["installs"],
                    reverse=True,
                )[:30]
        except (ValueError, IndexError, TypeError):
            continue
    raise ValueError("Could not read popular skills. Enter a search to continue.")


def safe_path(path: str) -> str:
    value = PurePosixPath(path)
    if value.is_absolute() or ".." in value.parts or "\\" in path:
        raise ValueError("The source contains an unsafe path.")
    return value.as_posix()


def words_match(query: str, value: str) -> bool:
    def normalize(text):
        return re.sub(r"[-_\s]+", " ", text.casefold()).strip()

    return all(word in normalize(value) for word in normalize(query).split())


def _spelled_alike(a: str, b: str) -> bool:
    """True when a few single-letter changes turn `a` into `b`: a wrong, missing or extra
    letter, or two neighbours swapped. A short word allows fewer, so "git" is never "it"."""
    longest = max(len(a), len(b))
    limit = 0 if longest < 5 else 1 if longest < 9 else 2
    if longest - min(len(a), len(b)) > limit:
        return False
    older = None
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            best = min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (ca != cb))
            if older is not None and j > 1 and ca == b[j - 2] and a[i - 2] == cb:
                best = min(best, older[j - 2] + 1)
            current.append(best)
        if min(current) > limit:
            return False
        older, previous = previous, current
    return previous[-1] <= limit


def typo_match(query: str, name: str) -> bool:
    """words_match for a name that also accepts a small typing mistake in one of its words:
    "auditr" and "actons auditor" both fit "agentic-actions-auditor"."""

    def normalize(text):
        return re.sub(r"[-_\s]+", " ", text.casefold()).strip()

    words = normalize(name).split()
    for word in normalize(query).split():
        # The start of a name word counts too, as a plain search matches part of a word.
        if not any(_spelled_alike(word, part) for w in words for part in (w, w[: len(word)])):
            return False
    return True


def skills_sh_found(query: str) -> list[dict]:
    """What skills.sh finds for the query, each skill once. skills.sh does not find
    "design-review" for "design review" (seen 2026-12-30), so words typed apart are asked
    joined by "-" too; `rank` then puts the names that fit first. When the second ask fails,
    the first answer stands."""

    def ask(text: str) -> list[dict]:
        found = read_json("https://skills.sh/api/search?" + urlencode({"q": text, "limit": 30}))
        return [r for r in found.get("skills", []) if isinstance(r, dict)]

    rows = ask(query)
    joined = "-".join(re.split(r"[\s_]+", query))
    if joined != query:
        try:
            more = ask(joined)
        except (OSError, HTTPException, ValueError):
            more = []
        seen = {(r.get("name"), r.get("source")) for r in rows}
        rows += [r for r in more if (r.get("name"), r.get("source")) not in seen]
    return rows


def rank(query: str, row: dict) -> tuple:
    """Sort key: the exact name, then names that start with the query, then names that have
    all the words of a query of two or more, in any order; plugins before skills, then the most
    installed. Otherwise the source's own order stays. A GitHub row that fits the query only
    through a small typing mistake comes after every exact row."""
    words = re.sub(r"[-_\s]+", " ", query.casefold()).strip()
    name = re.sub(r"[-_\s]+", " ", row["name"].casefold())
    if name == words:
        match = 0
    elif words and name.startswith(words):
        match = 1
    elif " " in words and words_match(query, name):
        match = 2
    elif "commit" in row and not words_match(query, f"{name} {row.get('description', '')}"):
        match = 4
    else:
        match = 3
    return (match, row["kind"] != "plugin", -(row.get("installs") or 0))


def short_name(name: str) -> str:
    """A registry server's name in the gateway: "com.neon/mcp" is "neon", "ac.tandem/docs-mcp"
    is "docs-mcp". A generic last part takes the publisher's own name instead."""
    publisher, _, last = name.rpartition("/")
    if last.lower() in ("mcp", "mcp-server", "server", "remote") and publisher:
        parts = [p for p in publisher.split(".") if p not in ("com", "io", "ai", "dev", "github")]
        return (parts[-1] if parts else publisher.split(".")[-1]).lower()
    return last


def row_key(row: dict) -> str:
    return hashlib.sha256(json.dumps(row, sort_keys=True).encode()).hexdigest()[:24]


# Exact versions only: npm reads "owner/repo" as a GitHub repository and "./dir" as a folder,
# and a tag or a range runs whatever is newest. Semantic versions for npm, and plain PEP 440
# release versions for PyPI.
_NPM_VERSION = re.compile(r"\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?")
_PYPI_VERSION = re.compile(r"\d+(?:\.\d+)*(?:(?:a|b|rc)\d+)?(?:\.post\d+)?(?:\.dev\d+)?")


def server_entry(server: dict) -> tuple[dict | None, str | None]:
    """Use a complete transport as declared; never guess missing arguments or credentials."""
    for remote in server.get("remotes", []):
        if remote.get("type") != "streamable-http":
            continue
        url = remote.get("url", "")
        parts = urlsplit(url)
        if parts.scheme != "https" or not parts.hostname or parts.username or "{" in url:
            continue
        if any(h.get("isRequired") for h in remote.get("headers", [])):
            continue
        return {"url": url}, None
    for package in server.get("packages", []):
        if package.get("transport", {}).get("type") != "stdio":
            continue
        if (
            any(v.get("isRequired") for v in package.get("environmentVariables", []))
            or package.get("runtimeArguments")
            or package.get("packageArguments")
        ):
            continue
        name, version = package.get("identifier", ""), package.get("version", "")
        if not isinstance(name, str) or not isinstance(version, str):
            continue  # a hand-written server.json may give null or a number
        if (
            package.get("registryType") == "npm"
            and _NPM_VERSION.fullmatch(version)
            and re.fullmatch(r"(?:@[a-z0-9][a-z0-9._-]*/)?[a-z0-9][a-z0-9._-]*", name)
        ):
            return {"command": "npx", "args": ["-y", f"{name}@{version}"]}, None
        # A Python package runs with uvx (registry checked 2026-11-03). Kitden from Homebrew has
        # no uv, so it says so rather than add a server that cannot start.
        if (
            package.get("registryType") == "pypi"
            and _PYPI_VERSION.fullmatch(version)
            and re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?", name)
        ):
            if not shutil.which("uvx"):
                return None, "This Python server runs with uv. Install uv, then search again."
            return {"command": "uvx", "args": [f"{name}=={version}"]}, None
    return None, refusal_words(server)


def refusal_words(server: dict) -> str:
    """Why a server cannot be added, when the only ways it offers are ones Kitden cannot use."""
    kinds = {p.get("registryType") for p in server.get("packages", [])}
    remotes = {r.get("type") for r in server.get("remotes", [])}
    if kinds == {"oci"} and not remotes:
        return "Only a Docker image. Kitden cannot run Docker servers yet."
    if kinds == {"mcpb"} and not remotes:
        return "Only an .mcpb bundle. Install it in your client, then move it into the gateway."
    if remotes == {"sse"} and not kinds:
        return "Only an SSE address. The gateway does not support SSE yet."
    return "This server needs sign-in, configuration or a transport Kitden cannot add yet."


def server_setup(server: dict) -> tuple[dict | None, str | None, list[dict]]:
    """Required headers and environment values, per registry schema checked 2026-10-31."""
    simple, refusal = server_entry(server)
    if simple:
        return simple, None, []
    for group, field, key in (
        ("remotes", "headers", "headers"),
        ("packages", "env", "environmentVariables"),
    ):
        for record in server.get(group, []):
            definitions = record.get(key, [])
            needed = [d for d in definitions if d.get("isRequired")]
            if not needed:
                continue
            if any(
                not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_-]*", str(d.get("name", ""))) for d in needed
            ):
                continue
            clean = copy.deepcopy(record)
            clean[key] = []
            entry, error = server_entry({group: [clean]})
            if entry is None:
                continue
            fields = []
            for definition in needed:
                template = definition.get("value", "")
                # A single token slot may carry a Bearer prefix; other templates need manual setup.
                if template and not re.fullmatch(
                    r"(?:Bearer )?\{[A-Za-z_][A-Za-z0-9_]*\}", template
                ):
                    error = "This server needs a configuration Kitden cannot build yet."
                    break
                made = {
                    "field": field,
                    "name": definition["name"],
                    "label": str(definition.get("description") or definition["name"])[:200],
                    # Registry entries often declare Authorization with no template
                    # (7 of 7 seen 2026-10-31); those take a Bearer token too.
                    "prefix": "Bearer "
                    if template.startswith("Bearer ")
                    or (not template and definition["name"].lower() == "authorization")
                    else "",
                }
                # A local server cannot be asked before it runs: Apply's verify checks it.
                if field == "env":
                    made["later"] = True
                fields.append(made)
            if error:
                continue
            return entry, None, fields
    return None, refusal, []


def registry_rows(query: str) -> list[dict]:
    """The Official MCP Registry's active servers for a search, as catalog rows with their
    entry and the values they require. Raises OSError or ValueError when it cannot be read."""
    variants = list(dict.fromkeys([re.sub(r"[\s_]+", "-", query), query]))
    records = {}
    for term in variants:
        data = read_json(
            "https://registry.modelcontextprotocol.io/v0.1/servers?"
            + urlencode({"search": term, "version": "latest", "limit": 100})
        )
        for record in data.get("servers", []):
            records[record["server"]["name"]] = record
    rows = []
    for record in records.values():
        if (
            record.get("_meta", {})
            .get("io.modelcontextprotocol.registry/official", {})
            .get("status")
            != "active"
        ):
            continue
        server = record["server"]
        entry, refusal, setup = server_setup(server)
        rows.append(
            {
                "name": server["name"],
                "kind": "mcp",
                "version": server.get("version"),
                "source": "Official MCP Registry",
                "description": str(server.get("description", ""))[:600],
                "entry": entry,
                "refusal": refusal,
                "setup": setup,
                "repository": server.get("repository", {}).get("url"),
            }
        )
    return rows


def registry_lookup(name: str) -> list[dict]:
    """The Rescan button's question to the registry about one held server (registry_rows). Its
    own name, so tests keep it offline without touching catalog search."""
    return registry_rows(name)


def configured_entry(row: dict, params: dict) -> dict:
    """Accept only declared values; secrets remain in preview memory until Apply."""
    entry = copy.deepcopy(row.get("entry"))
    if not entry:
        raise ValueError("This server needs a setup Kitden cannot add yet.")
    fields = row.get("setup", [])
    for field in ("headers", "env"):
        supplied = params.get(field, {})
        if not isinstance(supplied, dict):
            raise ValueError("Enter the required access details.")
        allowed = {f["name"] for f in fields if f["field"] == field}
        if field == "headers" and "url" in entry:
            allowed.add("Authorization")
        if set(supplied) - allowed:
            raise ValueError("Only the server's declared access fields can be set.")
        for key, value in supplied.items():
            if (
                not isinstance(value, str)
                or not value.strip()
                or value == "[secret]"
                or "\r" in value
                or "\n" in value
                or len(value) > 8192
            ):
                raise ValueError("Enter a valid access value again.")
            entry.setdefault(field, {})[key] = value.strip()
    missing = [f for f in fields if not entry.get(f["field"], {}).get(f["name"])]
    if missing:
        raise NeedsAccess(short_name(str(row.get("name", ""))), "token", fields)
    return entry


class Discovery:
    def __init__(self, home: Path):
        self.root = data_dir(home) / "discovery"
        self.results: dict[str, dict] = {}
        self.trees: dict[str, tuple[str, list[str]]] = {}
        self.files: dict[str, dict] = {}
        # Kit records live in memory only: they hold the recipient's project and selection.
        self._kits: dict[str, KitRecord] = {}
        self._kits_lock = threading.Lock()  # resolve may run in several threads at once
        # Sources (repo, commit, folder) whose cached copy a Kit check compared with the pinned
        # tree in this run, with the copy's digest then.
        self._verified: dict[tuple[str, str, str], str] = {}

    def sources(self) -> list[dict]:
        try:
            custom = json.loads((self.root / "sources.json").read_text())
        except (OSError, ValueError):
            custom = []
        legacy = isinstance(custom, list)
        values = custom if legacy else custom.get("repositories", [])
        repos = [
            r
            for r in values
            if isinstance(r, str) and repo_of(r) == r and not (legacy and r == "obra/superpowers")
        ]
        return DEFAULTS + [
            {"id": r, "name": r, "kind": "github"}
            for r in repos
            if r not in {s["id"] for s in DEFAULTS}
        ]

    def add_source(self, value: str) -> list[dict]:
        repo = repo_of(value)
        if repo is None:
            raise ValueError(PUBLIC_REPO)
        repos = [s["id"] for s in self.sources() if s["kind"] == "github"]
        if repo not in repos:
            repos.append(repo)
        if len(repos) > 25:
            raise ValueError("Keep at most 25 GitHub sources.")
        return self._save_sources(repos)

    def change_source(self, operation: str, value: str, previous: str) -> list[dict]:
        if operation == "add":
            return self.add_source(value)
        defaults = {s["id"] for s in DEFAULTS}
        repos = [s["id"] for s in self.sources() if s["id"] not in defaults]
        if previous not in repos:
            raise ValueError("Choose a custom GitHub source.")
        if operation == "edit":
            repo = repo_of(value)
            if repo is None:
                raise ValueError(PUBLIC_REPO)
            repos[repos.index(previous)] = repo
        elif operation == "remove":
            repos.remove(previous)
        else:
            raise ValueError("Choose add, edit or remove.")
        return self._save_sources(list(dict.fromkeys(repos)))

    def _save_sources(self, repos: list[str]) -> list[dict]:
        self.root.mkdir(parents=True, exist_ok=True)
        (self.root / "sources.json").write_text(json.dumps({"repositories": repos}))
        return self.sources()

    def tree(self, repo: str) -> tuple[str, list[str]]:
        if repo_of(repo) != repo:
            raise ValueError("This result has no supported GitHub source.")
        if repo not in self.trees:
            commit = read_json(f"https://api.github.com/repos/{repo}/commits/HEAD")["sha"]
            if not re.fullmatch(r"[a-f0-9]{40}", commit):
                raise ValueError("GitHub returned no commit.")
            nodes = tree_nodes(repo, commit, "This repository is too large to browse completely.")
            paths = [
                safe_path(n["path"])
                for n in nodes
                if n.get("type") == "blob" and n.get("mode") != "120000"
            ]
            self.trees[repo] = commit, paths
        return self.trees[repo]

    def github(self, repo: str, query: str, kind: str) -> list[dict]:
        commit, paths = self.tree(repo)
        rows = []
        if kind in ("all", "skill"):
            for path in paths:
                if PurePosixPath(path).name != "SKILL.md":
                    continue
                name = PurePosixPath(path).parent.name or repo.split("/")[-1]
                if words_match(query, name) or typo_match(query, name):
                    rows.append(
                        {
                            "name": name,
                            "kind": "skill",
                            "repo": repo,
                            "commit": commit,
                            "path": str(PurePosixPath(path).parent),
                            "source": repo,
                            "description": "Skill from this GitHub source.",
                        }
                    )
        if kind == "mcp":
            for path in paths:
                if PurePosixPath(path).name not in ("server.json", ".mcp.json"):
                    continue
                url = raw_url(repo, commit, path)
                # A file at a commit never changes: read it once, not again for each page.
                data = self.files[url] = self.files.get(url) or read_json(url)
                if "name" in data and ("packages" in data or "remotes" in data):
                    entry, refusal, setup = server_setup(data)
                    rows.append(
                        {
                            "name": data["name"],
                            "kind": "mcp",
                            "entry": entry,
                            "refusal": refusal,
                            "setup": setup,
                            "source": repo,
                            "commit": commit,
                            "description": str(data.get("description", ""))[:600],
                        }
                    )
                else:
                    for name, entry in data.get("mcpServers", {}).items():
                        if not isinstance(entry, dict):
                            continue
                        rows.append(
                            {
                                "name": name,
                                "kind": "mcp",
                                "entry": entry,
                                "source": repo,
                                "commit": commit,
                                "description": "MCP server from this GitHub source.",
                            }
                        )
            rows = [
                r for r in rows if words_match(query, r["name"]) or typo_match(query, r["name"])
            ]
        if kind in ("all", "plugin"):
            manifest_path = next(
                (
                    p
                    for p in (".claude-plugin/marketplace.json", ".agents/plugins/marketplace.json")
                    if p in paths
                ),
                None,
            )
            if manifest_path:
                manifest = read_json(raw_url(repo, commit, manifest_path))
                for entry in manifest.get("plugins", []):
                    name = entry.get("name", "")
                    if isinstance(name, str) and (
                        words_match(query, f"{name} {entry.get('description', '')}")
                        or typo_match(query, name)
                    ):
                        rows.append(
                            {
                                "name": name,
                                "kind": "plugin",
                                "repo": repo,
                                "commit": commit,
                                "marketplace": manifest.get("name"),
                                "formats": [
                                    "claude" if manifest_path.startswith(".claude") else "codex"
                                ],
                                "source": repo,
                                "description": str(entry.get("description", ""))[:600],
                            }
                        )
            elif ".claude-plugin/plugin.json" in paths:
                manifest = read_json(raw_url(repo, commit, ".claude-plugin/plugin.json"))
                name = manifest.get("name", repo.split("/")[-1])
                if words_match(query, str(name)) or typo_match(query, str(name)):
                    rows.append(
                        {
                            "name": name,
                            "kind": "plugin",
                            "repo": repo,
                            "commit": commit,
                            "standalone": True,
                            "source": repo,
                            "description": str(manifest.get("description", ""))[:600],
                        }
                    )
        return rows

    def search(
        self, source: str, query: str, kind: str, offset: int = 0, order: str = "default"
    ) -> dict:
        """One page of ordered results and how many there are in all."""
        query = query.strip()[:100]
        failed: list[str] = []
        if source == "all-github":
            # The page adds this choice later (#101); sources() stays as it is. A source that
            # cannot be read does not fail the search: its name is returned in "failed".
            github_sources = [s for s in self.sources() if s["kind"] == "github"]
            rows: list[dict] = []
            errors: list[Exception] = []
            for known in github_sources:
                try:
                    rows.extend(self.github(known["id"], query, kind))
                except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
                    failed.append(known["name"])
                    errors.append(error)
            if github_sources and len(failed) == len(github_sources):
                raise errors[0]
        else:
            known = next((s for s in self.sources() if s["id"] == source), None)
            if known is None:
                raise ValueError("Choose a known source.")
            if query and known["kind"] != "github" and len(query) < 3:
                raise ValueError("Enter at least three characters to search online.")
            rows = self._one_source_rows(known["id"], query, kind)
        if order == "name":
            rows.sort(key=lambda row: row["name"].casefold())
        else:
            rows.sort(key=lambda row: rank(query, row))
        page = rows[offset : offset + PAGE]
        answer = {
            "results": [self.public(self._remember(row)) for row in page],
            "total": len(rows),
        }
        if source == "all-github":
            answer["failed"] = failed
        return answer

    def _one_source_rows(self, source: str, query: str, kind: str) -> list[dict]:
        if source == "skills.sh":
            data = {"skills": skills_sh_found(query) if query else popular_skills()}
            rows = (
                [
                    {
                        "name": r["name"],
                        "kind": "skill",
                        "repo": r.get("source"),
                        "source": "skills.sh",
                        "installs": r.get("installs")
                        if isinstance(r.get("installs"), (int, float))
                        else None,
                        "description": f"{r.get('source', '')} · {r.get('installs', 0)} installs",
                    }
                    for r in data.get("skills", [])
                    if repo_of(str(r.get("source", ""))) and isinstance(r.get("name"), str)
                ]
                if kind in ("all", "skill")
                else []
            )
            return rows
        if source == "mcp-registry":
            return registry_rows(query)
        return self.github(source, query, kind)

    def _remember(self, row: dict) -> dict:
        """Keep a result by its id, also on disk, so an add can find it again after a restart."""
        row["id"] = row_key(row)
        self.results[row["id"]] = row
        folder = self.root / "results"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{row['id']}.json").write_text(json.dumps(row))
        return row

    def public(self, row: dict) -> dict:
        out = {k: v for k, v in row.items() if k not in ("entry", "formats")}
        if row["kind"] == "mcp":
            out["short"] = short_name(row["name"])
            # The map shows a dropped server in its group; the entry itself stays private.
            out["remote"] = bool((row.get("entry") or {}).get("url"))
        return out

    def get(self, key: str) -> dict:
        if key not in self.results:
            if not re.fullmatch(r"[a-f0-9]{24}", key):
                raise ValueError("Search this source again before adding the item.")
            try:
                row = json.loads((self.root / "results" / f"{key}.json").read_text())
                checked = {k: v for k, v in row.items() if k != "id"}
                if row_key(checked) != key:
                    raise ValueError("The source changed. Search again.")
                self.results[key] = row
            except OSError:
                raise ValueError("Search this source again before adding the item.") from None
        return self.results[key]

    def skill_choices(self, row: dict) -> list[dict]:
        """Pin folder choices for the normal preview flow."""
        commit, paths = self.tree(row["repo"])
        paths = [p for p in paths if PurePosixPath(p).name == "SKILL.md"]
        matches = [p for p in paths if PurePosixPath(p).parent.name == row["name"]]
        choices = []
        for path in sorted(matches or paths):
            candidate = {k: v for k, v in row.items() if k not in ("id", "installs", "description")}
            candidate.update(
                path=str(PurePosixPath(path).parent),
                commit=commit,
                name=PurePosixPath(path).parent.name or row["repo"].split("/")[-1],
                description="Skill from this GitHub source.",
            )
            choices.append(self.public(self._remember(candidate)))
        return choices

    def _one_folder(self, row: dict) -> tuple[dict | None, list[dict]]:
        """A skill found by name only: its one folder, picked by itself when there is only one
        or only one has that name, and the choices."""
        choices = self.skill_choices(row)
        exact = [c for c in choices if c["name"] == row["name"]]
        if len(choices) == 1 or len(exact) == 1:
            return self.get((exact or choices)[0]["id"]), choices
        return None, choices

    def details(self, key: str) -> dict:
        row = self.get(key)
        if row["kind"] == "skill" and row.get("path") is None:
            chosen, choices = self._one_folder(row)
            if chosen is not None:
                row = chosen
            elif choices:
                return {**self.public(row), "choices": choices}
            else:
                raise ValueError("This repository no longer contains any skills.")
        out = self.public(row)
        if row["kind"] == "skill":
            # Read only the description here. Preview validates the complete folder.
            metadata = self.root / "metadata" / row["id"]
            skill_md = metadata / "SKILL.md"
            if not skill_md.is_file():
                path = (PurePosixPath(row["path"]) / "SKILL.md").as_posix()
                content = download(raw_url(row["repo"], row["commit"], path))
                metadata.mkdir(parents=True, exist_ok=True)
                skill_md.write_bytes(content)
            meta = front_matter(skill_md)
            out["name"] = meta.get("name") or row["name"]
            out["description"] = meta.get("description", "")
            out["content"] = skill_md.read_text()[:20000]
        elif row["kind"] == "mcp":
            out["content"] = json.dumps(redact(row.get("entry") or {})[0], indent=2)
            if out["remote"] and not row.get("setup"):
                try:
                    out["access_kind"] = access_needed(row["entry"]["url"], {})
                    out["access_required"] = out["access_kind"] != "open"
                    if out["access_kind"] == "sign-in-later":  # a token, said so up front
                        out["access_note"] = SIGN_IN_LATER.format(name=out["short"])
                except OSError:
                    out["access_note"] = "Could not reach this server. Preview will check again."
        else:
            out["content"] = "Installs through the client's plugin command from " + row["repo"]
        return out

    def _cache_folder(self, repo: str, commit: str, subfolder: str) -> Path:
        return (
            self.root
            / "cache"
            / hashlib.sha256(f"{repo}/{commit}/{subfolder}".encode()).hexdigest()
        )

    def cached(self, repo: str, commit: str, path: str) -> Path | None:
        """The skill folder at this commit when a preview already downloaded it, else None.
        Never downloads."""
        try:
            inside = safe_path(path)
        except ValueError:
            return None
        folder = self._cache_folder(repo, commit, "" if path == "." else path)
        return folder / inside if folder.is_dir() else None

    def checkout(self, repo: str, commit: str, subfolder: str = "", *, exact: bool = False) -> Path:
        """The repository at `commit`, or only `subfolder` of it, in the cache. A cached copy is
        used as it is.

        With `exact` (a Kit check), the first check of a source in this run asks for the pinned
        tree, refuses a link, a submodule or two names that differ only by case in it, and
        compares the copy with it: the same files, each with the tree's size and git blob sha1.
        A cached copy that differs is not used: the source is fetched again into a clean place.
        A fetched copy is compared the same way, a folder file by file and a root archive as a
        whole, or nothing is cached. Every redirect stays on GitHub's own hosts. A source
        checked in this run is not asked for again; a copy that changed since is refused."""
        # A root skill is one archive read, not one request for every repository file.
        if subfolder == ".":
            subfolder = ""
        folder = self._cache_folder(repo, commit, subfolder)
        if not exact:
            return folder if folder.is_dir() else self._fetch(repo, commit, subfolder, folder)
        source = (repo, commit, subfolder)
        if source in self._verified and folder.is_dir():
            if _digest(folder) != self._verified[source]:
                raise ValueError(KIT_CHANGED)
            return folder
        token = _GITHUB_ONLY.set(True)
        try:
            nodes = _kit_nodes(
                tree_nodes(repo, commit, "This repository is too large to install."), subfolder
            )
            _kit_limits(nodes, subfolder)  # before a cached copy is read, too
            if not (folder.is_dir() and _same_files(folder, nodes)):
                self._fetch(repo, commit, subfolder, folder, nodes)
        finally:
            _GITHUB_ONLY.reset(token)
        made = _digest(folder)
        if made is not None:  # a digest that could not be made is never taken as checked
            self._verified[source] = made
        return folder

    def _fetch(
        self, repo: str, commit: str, subfolder: str, folder: Path, nodes: list[dict] | None = None
    ) -> Path:
        """Fetch into a new folder, then put it at `folder` in place of what is there. With
        `nodes` (a Kit check: the tree's files in `subfolder`) each file must be that blob."""
        content = (
            None if subfolder else download(f"https://codeload.github.com/{repo}/zip/{commit}")
        )
        folder.parent.mkdir(parents=True, exist_ok=True)
        staging = Path(tempfile.mkdtemp(dir=folder.parent))
        try:
            if subfolder:
                if nodes is None:
                    tree = tree_nodes(
                        repo, commit, "This repository is too large to read completely."
                    )
                    files = [
                        n
                        for n in tree
                        if n.get("type") == "blob"
                        and PurePosixPath(safe_path(n["path"])).is_relative_to(
                            PurePosixPath(subfolder)
                        )
                    ]
                else:
                    files = nodes
                total = 0
                deadline = time.monotonic() + 45
                if len(files) > 200:
                    raise ValueError("This skill has too many files to install.")
                for item in files:
                    if time.monotonic() > deadline:
                        raise ValueError("Reading this skill took too long. Try a smaller source.")
                    if item.get("mode") == "120000":
                        raise ValueError("This skill contains symbolic links.")
                    path = safe_path(item["path"])
                    value = download(raw_url(repo, commit, path))
                    if nodes is not None and not _same_blob(item, value):
                        raise ValueError(KIT_INCOMPLETE)
                    total += len(value)
                    if total > MAX_BYTES:
                        raise ValueError("This skill is too large to install.")
                    target = staging / path
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(value)
            else:
                assert content is not None  # downloaded above when there is no subfolder
                _unzip(content, staging)
            if nodes is not None and not _same_files(staging, nodes):
                raise ValueError(KIT_INCOMPLETE)
            if folder.is_dir():  # a cached copy that was not the pinned one: never repaired
                aside = Path(tempfile.mkdtemp(dir=folder.parent))
                folder.rename(aside / "old")
                shutil.rmtree(aside)
            staging.rename(folder)
        finally:
            if staging.exists():
                shutil.rmtree(staging)
        return folder

    def skill(self, row: dict, found: set[str]) -> dict:
        if row.get("path") is None:
            one = self._one_folder(row)[0]
            if one is None:
                raise ValueError("Open this skill and choose a folder before previewing.")
            row = one
        commit, path = row["commit"], row["path"]
        folder = self.checkout(row["repo"], commit, path) / safe_path(path)
        if not (folder / "SKILL.md").is_file():
            raise ValueError("The selected skill no longer has a SKILL.md file.")
        info = _read_skill(folder)
        name = info["name"] if NAME.fullmatch(info["name"]) else row["name"]
        if not NAME.fullmatch(name):
            raise ValueError("This skill has no usable folder name.")
        prepared = self.root / "skills" / row["id"] / name
        if not prepared.exists():
            prepared.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(folder, prepared)
        return {
            **info,
            "path": str(prepared),
            "installed": {},
            "routes": dict.fromkeys(found, "ready"),
            "id": row["id"],
            "commit": commit,
        }

    def resolve_kit_skill(
        self, skill: KitSkill, client: str, project: str, *, online: bool
    ) -> KitRecord | str:
        """Check one Kit skill at exactly its commit and folder, for one client and project: the
        record, or a fixed reason. Reads through `checkout` (the commit is in every address,
        never a branch); a cached copy is checked the same way. Pass online=False in the demo
        and under stand-ins: nothing is fetched then."""
        if not online:
            return KIT_OFFLINE
        try:
            copy = self.checkout(skill.repo, skill.commit, skill.path, exact=True)
        except HTTPError as error:
            return KIT_UNAVAILABLE if error.code in (404, 422) else KIT_INCOMPLETE
        except ValueError as error:
            # Only known fixed words pass; a decode error's text could hold fetched bytes.
            return _KIT_WORDS.get(str(error), KIT_INCOMPLETE)
        except _BROKEN:
            return KIT_INCOMPLETE
        folder = copy / safe_path(skill.path)
        problem, made = _kit_problem(folder, skill.name)
        if problem is not None:
            return problem
        key = kit_key(skill, made, client, project)
        record = KitRecord(
            key, skill.repo, skill.commit, skill.path, skill.name, made, client, project, folder
        )
        with self._kits_lock:
            # The cache is never fetched again: a copy whose bytes changed since a check in
            # this run is refused.
            if any(r.digest != made for r in self._kits.values() if r.folder == folder):
                return KIT_CHANGED
            self._kits[record.id] = record
        return record

    def kit_record(self, key: str, client: str, project: str) -> KitRecord | None:
        """The Kit record `key` when resolve_kit_skill made it for this client and project and
        its copy is still the one checked, else None (a catalog result, an unknown id, another
        scope, or a copy that changed since)."""
        with self._kits_lock:
            record = self._kits.get(key)
        if record is None or (record.client, record.project) != (client, project):
            return None
        if record.files:
            if self._linked(record.id, record.name):
                return None
            problem = _files_problem(record.folder, record.name, record.digest)
            return record if problem is None else None
        problem, made = _kit_problem(record.folder, record.name)
        return record if problem is None and made == record.digest else None

    def kit_copy(self, record: KitRecord) -> Path:
        """The folder a Kit skill is added from: its checked copy under the Kit's name, in
        <discovery>/skills/<record id>/<name>. One with other files is made again from the
        checked copy. A skill a Kit file carries is added from its one checked copy, which is
        never made again: one that changed is refused."""
        if record.files:
            linked = self._linked(record.id, record.name)
            if linked or _files_problem(record.folder, record.name, record.digest) is not None:
                raise CopyRefusedError("This copy changed since it was checked.")
            return record.folder
        prepared = self.root / "skills" / record.id / record.name
        try:
            same = digest(prepared) == record.digest
        except (CopyRefusedError, OSError):
            same = False
        if not same:
            remove_folder(prepared)
            copy_folder(record.folder, prepared)
        return prepared

    def package_record(self, skill: PackageSkill, client: str, project: str) -> KitRecord | str:
        """Check one skill a Kit file carries, for one client and project: the record, or a
        fixed reason. `skill` comes from a document that passed kit_files.read_kit_document.
        Its files are written once, into a private folder beside the place, with fixed modes,
        checked there and moved into <discovery>/skills/<record id>/<name> in one rename. A
        copy already there is used only when it is the same; anything else there is never
        removed or repaired. Never online."""
        if uses_outside(skill):  # every text, before anything is written
            return KIT_OUTSIDE
        made = files_digest(skill.files)
        key = package_key(skill.name, made, client, project)
        with self._kits_lock:
            try:
                problem = self._publish(skill, key, made)
            except OSError:
                return KIT_INCOMPLETE
            if problem is not None:
                return problem
            record = KitRecord(
                key, "", "", "", skill.name, made, client, project, self._package(key, skill), True
            )
            self._kits[key] = record
        return record

    def _package(self, key: str, skill: PackageSkill) -> Path:
        return self.root / "skills" / key / skill.name

    def _linked(self, key: str, name: str) -> bool:
        """True when a part from Kitden's data folder down to a checked copy (discovery, skills,
        the record id, the skill folder) is a link, or cannot be looked at. A part not made yet
        ends the check. Publish, lookup and reuse all ask this."""
        walk = self.root.parent
        for part in (self.root.name, "skills", key, name):
            walk = walk / part
            try:
                mode = os.lstat(walk).st_mode
            except FileNotFoundError:
                return False
            except OSError:
                return True
            if stat.S_ISLNK(mode):
                return True
        return False

    def _publish(self, skill: PackageSkill, key: str, made: str) -> str | None:
        """Put the checked copy in place (package_record), or say why not. No linked folder
        from Kitden's data folder down to the place is followed (_linked)."""
        skills = self.root / "skills"
        target = self._package(key, skill)
        if self._linked(key, skill.name):
            return KIT_INCOMPLETE
        if os.path.lexists(target):
            return _files_problem(target, skill.name, made) and KIT_CHANGED
        new = not os.path.lexists(skills / key)
        (skills / key).mkdir(parents=True, exist_ok=True)
        if self._linked(key, skill.name):
            return KIT_INCOMPLETE
        problem: str | None = KIT_INCOMPLETE
        staging = Path(tempfile.mkdtemp(dir=skills))
        try:
            folder = staging / skill.name
            _write_files(folder, skill)
            problem = _files_problem(folder, skill.name, made)
            if problem is None:
                os.rename(folder, target)
            return problem
        finally:
            shutil.rmtree(staging, ignore_errors=True)
            if problem is not None and new:
                with contextlib.suppress(OSError):
                    (skills / key).rmdir()  # made by this call, and empty

    def plugin(self, row: dict) -> dict:
        repo = row["repo"]
        if not NAME.fullmatch(row["name"]):
            raise ValueError("This plugin has no usable name.")
        name = row.get("marketplace")
        source = repo
        formats = row.get("formats", ["claude"])
        if row.get("standalone"):
            root = self.checkout(repo, row["commit"])
            name = "kitden-" + row["id"]
            wrapper = root.parent / name
            plugin = wrapper / "plugin"
            if not plugin.exists():
                shutil.copytree(root, plugin)
            manifest = wrapper / ".claude-plugin/marketplace.json"
            manifest.parent.mkdir(parents=True, exist_ok=True)
            manifest.write_text(
                json.dumps(
                    {
                        "name": name,
                        "owner": {"name": "Kitden source"},
                        "plugins": [{"name": row["name"], "source": "./plugin"}],
                    }
                )
            )
            source = str(wrapper)
        if not isinstance(name, str) or not MARKET_NAME.fullmatch(name):
            raise ValueError("This plugin source has no usable marketplace name.")
        return {
            "name": name,
            "source": source,
            "formats": formats,
            "plugin": f"{row['name']}@{name}",
        }


def _write_files(folder: Path, skill: PackageSkill) -> None:
    """Write a skill's files into a new folder: files 0o644 and folders 0o755, whatever the
    package or the umask says. A file that is there already is never written over."""
    folder.mkdir()
    for f in skill.files:
        path = folder / f.path
        path.parent.mkdir(parents=True, exist_ok=True)
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(path, flags, 0o644)
        with os.fdopen(fd, "wb") as out:
            out.write(f.text.encode())
            os.fchmod(out.fileno(), 0o644)
    for path in [folder, *folder.rglob("*")]:
        if path.is_dir() and not path.is_symlink():
            path.chmod(0o755)


def _fixed_modes(folder: Path) -> bool:
    """Every folder 0o755 and every file 0o644, nothing else (no link, no special file)."""
    for path in [folder, *folder.rglob("*")]:
        mode = os.lstat(path).st_mode
        if stat.S_ISDIR(mode):
            want = 0o755
        elif stat.S_ISREG(mode):
            want = 0o644
        else:
            return False
        if stat.S_IMODE(mode) != want:
            return False
    return True


def _files_problem(folder: Path, name: str, made: str) -> str | None:
    """Why the copy of a skill a Kit file carries cannot be used: first the fixed modes (no
    link, no special file), before SKILL.md is read; then the Kit checks and the same files
    (`made`)."""
    try:
        fixed = _fixed_modes(folder)
    except OSError:
        return KIT_INCOMPLETE
    if not fixed:
        return KIT_CHANGED
    problem, found = _kit_problem(folder, name, named=False)
    if problem is not None:
        return problem
    return None if found == made else KIT_CHANGED


def _kit_problem(folder: Path, name: str, *, named: bool = True) -> tuple[str | None, str]:
    """Why a fetched or cached Kit skill folder cannot be used as `name`, else None, and the
    folder's digest. An entry named .git, at any depth and in any case, is git's own data, not
    part of a skill: refused, never dropped. So is a SKILL.md below the root (Codex loads it as
    a second skill) and a .claude-plugin entry (Claude Code loads the folder as a plugin,
    docs/clients.md), at any depth and in any case. With `named` False (a skill a Kit file
    carries) a SKILL.md with no name is used under the folder's name."""
    try:
        entries = list(folder.rglob("*"))
        if any(p.name.lower() == ".git" for p in entries):
            return KIT_GIT, ""
        if any(
            p.name.lower() == ".claude-plugin"
            or (p.name.lower() == "skill.md" and p.parent != folder)
            for p in entries
        ):
            return KIT_MORE, ""
        if not (folder / "SKILL.md").is_file():
            return KIT_NO_SKILL, ""
        if named and front_matter(folder / "SKILL.md").get("name") != name:
            return KIT_NAME, ""
        if not named:
            found, declared = declared_name((folder / "SKILL.md").read_bytes().decode())
            if found == "unclear" or (found == "one" and declared != name):
                return KIT_NAME, ""
        if not _read_skill(folder)["self_contained"]:
            return KIT_OUTSIDE, ""
        return None, digest(folder)
    except (CopyRefusedError, OSError, UnicodeDecodeError):
        return KIT_INCOMPLETE, ""


def _kit_nodes(nodes: list[dict], subfolder: str) -> list[dict]:
    """The files of the pinned tree in `subfolder` (all of it for ""), for a Kit check. A
    submodule or a link there, or two names that differ only by case, is refused, never
    dropped."""
    base = PurePosixPath(subfolder)
    inside = [n for n in nodes if PurePosixPath(safe_path(n["path"])).is_relative_to(base)]
    for node in inside:
        if node.get("type") == "commit" or node.get("mode") == "160000":
            raise ValueError(KIT_OUTSIDE)  # a submodule: another repository's files
        if node.get("mode") == "120000":
            raise ValueError("This skill contains symbolic links.")
        if node.get("type") not in ("blob", "tree"):
            raise ValueError(KIT_INCOMPLETE)
    names = [n["path"].casefold() for n in inside]
    if len(set(names)) != len(names):
        raise ValueError("The source contains an unsafe path.")
    return [n for n in inside if n["type"] == "blob"]


def _kit_limits(nodes: list[dict], subfolder: str) -> None:
    """The fetch's count and size limits, on the sizes the tree gives: a folder skill has at
    most 200 files, a root skill's repository at most 5000, and either at most MAX_BYTES."""
    sizes = [n.get("size") for n in nodes]
    total = sum(size for size in sizes if type(size) is int and size >= 0)
    if len([size for size in sizes if type(size) is int and size >= 0]) != len(sizes):
        raise ValueError(KIT_INCOMPLETE)
    if subfolder and len(nodes) > 200:
        raise ValueError("This skill has too many files to install.")
    if len(nodes) > 5000 or total > MAX_BYTES:
        raise ValueError(
            "This skill is too large to install."
            if subfolder
            else "This repository is too large to install."
        )


def _same_files(folder: Path, nodes: list[dict]) -> bool:
    """True when `folder` holds exactly the files `nodes` name (paths from the repository's
    root), each that blob, and no link or special file. A file whose size is not the tree's is
    not read; a folder that cannot be listed is a difference."""
    want = {n["path"]: n for n in nodes}
    found: set[str] = set()

    def stop(error: OSError) -> None:
        raise error

    try:
        for top, dirs, files in os.walk(folder, onerror=stop):
            for name in dirs + files:
                path = Path(top) / name
                info = os.lstat(path)
                if stat.S_ISREG(info.st_mode):
                    rel = path.relative_to(folder).as_posix()
                    if rel not in want or info.st_size != want[rel].get("size"):
                        return False
                    found.add(rel)
                elif not stat.S_ISDIR(info.st_mode):
                    return False
        return found == set(want) and all(
            _same_blob(want[p], (folder / p).read_bytes()) for p in found
        )
    except OSError:
        return False


def _digest(folder: Path) -> str | None:
    try:
        return digest(folder)
    except (CopyRefusedError, OSError):
        return None


def _same_blob(node: dict, value: bytes) -> bool:
    """True when `value` is the blob the tree node names: its size and git sha1 match. A node
    without them does not match."""
    size, sha = node.get("size"), node.get("sha")
    if not isinstance(size, int) or size != len(value) or not isinstance(sha, str):
        return False
    header = b"blob %d\0" % len(value)
    return hashlib.sha1(header + value, usedforsecurity=False).hexdigest() == sha


def _unzip(content: bytes, target: Path) -> None:
    """A repository's GitHub archive, unpacked into `target` without its top folder. Refuses a
    large archive or one with symbolic links."""
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        files = archive.infolist()
        if len(files) > 5000 or sum(f.file_size for f in files) > MAX_BYTES:
            raise ValueError("This repository is too large to install.")
        for item in files:
            rel = PurePosixPath(safe_path(item.filename))
            if stat.S_ISLNK(item.external_attr >> 16):
                raise ValueError(
                    "This repository contains symbolic links. Use its marketplace instead."
                )
            if len(rel.parts) < 2 or item.is_dir():
                continue
            place = target.joinpath(*rel.parts[1:])
            place.parent.mkdir(parents=True, exist_ok=True)
            place.write_bytes(archive.read(item))


def raw_url(repo: str, commit: str, path: str) -> str:
    """A file of a repository at a commit."""
    return f"https://raw.githubusercontent.com/{repo}/{commit}/{quote(path)}"


def tree_nodes(repo: str, commit: str, too_large: str) -> list[dict]:
    """Every node of a repository's tree at a commit; refused with `too_large` when GitHub cuts
    the list short."""
    tree = read_json(f"https://api.github.com/repos/{repo}/git/trees/{commit}?recursive=1")
    if tree.get("truncated"):
        raise ValueError(too_large)
    return tree.get("tree", [])
