"""The read-only answers about a setup: the MCP server's tools and `kitden show` both give them.

Each answer is the same redacted model and the same project view as the page (FR-030, FR-031).
"""

import json
import os
from collections import Counter
from collections.abc import Collection
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from kitden.clients.base import from_plugin
from kitden.clients.claude_code import ACCOUNT_ROW
from kitden.command import kitden_line
from kitden.local_gateway.settings import load_settings
from kitden.local_gateway.views import gateway_items
from kitden.model import CLIENT_WORDS, ClientStatus, FindingType, Item, ItemKind, Project
from kitden.views import words
from kitden.views.context_view import context_view
from kitden.views.effective import found_clients, project_views
from kitden.views.explain import brief, explain
from kitden.views.findings import base_name, find_bypasses, find_findings, finding_dict
from kitden.views.inventory import Inventory, build_inventory
from kitden.views.overview import KIND_WORDS, notes, skill_list_cards, unreadable_cards
from kitden.views.project_rows import project_rows

NO_EDITS = (
    "Do not edit client settings files to work around this; tell the developer to make the "
    "change on the local page (run `{kitden} open`), which previews, backs up and can undo it."
)
NO_CHANGES = "Read-only: this tool cannot change settings. " + NO_EDITS


def no_edits() -> str:
    """NO_EDITS with a line that runs here: under uvx, which leaves no `kitden` command, the
    uvx line (command.kitden_line), as the scan says it."""
    return NO_EDITS.format(kitden=kitden_line())


def no_changes() -> str:
    return NO_CHANGES.format(kitden=kitden_line())


# A default answer (no client, no kind) is a summary that fits an agent's context: at most this
# many characters on the large sample (tests/unit/test_mcp_server.py holds it there).
SHORT = 4000
# A summary names this many things at most, then "+N more".
FEW = 10
MORE = (
    "This is a summary. For one client's items call show_setup with client, and with kind for "
    "one kind. For every finding call list_findings with client or kind. For one name call "
    "explain_item."
)


def read_setup(home: Path) -> Inventory:
    """A fresh read, built as the page builds it, so the answers agree with the page."""
    inventory = build_inventory(home)
    inventory.items += gateway_items(inventory, load_settings(home), home)
    return inventory


def _project_dict(project: Project | None) -> dict[str, Any] | None:
    if project is None:
        return None
    return {"path": project.path, "exists": project.exists, "known_by": list(project.known_by)}


def resolve_project(inventory: Inventory, path: str) -> Project | None:
    """The known project that is `path` or contains it; the deepest one wins. When one folder is
    known by two names (a link left under its old name), its own name wins, not the link's:
    the chats since the rename are logged under it."""
    real = os.path.realpath(os.path.expanduser(path))
    found = []
    for project in inventory.projects:
        own = os.path.realpath(project.path)
        if real == own or real.startswith(own.rstrip("/") + "/"):
            found.append((len(own), project.path == own, project))
    return max(found, key=lambda f: f[:2])[2] if found else None


def _where(inventory: Inventory, folder: str) -> tuple[Project | None, str | None]:
    project = resolve_project(inventory, folder)
    return project, project.path if project else None


def _check(inventory: Inventory, client: str | None, kind: str | None) -> None:
    """A client or a kind Kitden does not know is an error that names the ones it knows."""
    known = [c.id for c in inventory.clients]
    if client is not None and client not in known:
        raise ValueError(f"Unknown client: {client}. Use one of: {', '.join(known)}.")
    if client is not None and client not in found_clients(inventory):
        word = CLIENT_WORDS.get(client, client)
        if any(c.id == client and c.status is ClientStatus.OFF for c in inventory.clients):
            raise ValueError(f"{word} is turned off in Kitden.")
        raise ValueError(f"{word} was not found on this computer.")
    kinds = [str(k) for k in ItemKind]
    if kind is not None and kind not in kinds:
        raise ValueError(f"Unknown kind: {kind}. Use one of: {', '.join(kinds)}.")


def _first(said: list[str]) -> list[str]:
    rest = len(said) - FEW
    return [*said[:FEW], f"+{rest} more"] if rest > 0 else said


def page_problems(inventory: Inventory, home: Path, folder: str) -> list[dict[str, Any]]:
    """The page's first cards, as findings: each client whose last chat did not fit its skill
    list, with those skills, and each file Kitden could not read. In the words of
    `skill_list_cards` (the client and its suggested limit), not the Overview page's own cards."""
    contexts = context_answer(inventory, home, folder, anywhere=True)["clients"]
    misfits = {
        c["client"]: (c["windows"][0]["result"]["misfit"] or {}).get("names", [])
        for c in contexts
        if c["windows"]
    }
    # Whose chat each verdict is about, so an agent can tell.
    kinds = {c["client"]: (c.get("fact") or {}).get("chat_kind") for c in contexts}
    found = []
    for card in skill_list_cards(contexts):
        names = misfits.get(card["clients"][0], [])
        finding = _card_finding("skill_list", card, names, ["skill"])
        found.append(finding | {"chat_kind": kinds.get(card["clients"][0])})
    for card in unreadable_cards(inventory):
        path = (card["action"] or {}).get("copy")
        found.append(_card_finding("unreadable", card, [], []) | {"path": path})
    return found


def _card_finding(kind: str, card: dict, names: list[str], kinds: list[str]) -> dict[str, Any]:
    clients = card["clients"]
    return {
        "id": card["id"],
        "type": kind,
        "severity": "warning" if card["group"] == "attention" else "info",
        "items": [],
        "names": names,
        "kinds": kinds,
        "client": clients[0] if len(clients) == 1 else None,
        "clients": clients,
        "explanation": f"{card['name']}: {card['line']}",
    }


def warning_words(finding: dict, by_id: dict) -> str:
    """A warning in words, without the paths its explanation lists ("Codex loads skill 'pdf'
    twice"): the scan and the summaries say it so."""
    item = by_id.get(finding["items"][0]) if finding["items"] else None
    if finding["type"] != FindingType.DUPLICATE_IN_CLIENT or item is None:
        return finding["explanation"].rstrip(".")
    return words.SCAN_LOADS.format(
        client=CLIENT_WORDS.get(finding["client"], finding["client"]),
        kind=KIND_WORDS.get(str(item.kind), str(item.kind)),
        name=base_name(item),
        times=words.times(len(finding["items"])),
    )


def notes_of(findings: list[dict]) -> int:
    """How many notes, as the page counts them (overview.notes)."""
    return notes(
        [
            SimpleNamespace(
                severity=f["severity"], type=f["type"], names=f["names"], kinds=f.get("kinds", [])
            )
            for f in findings
        ]
    )


def counted(item: Item) -> bool:
    """Whether an item counts by itself in a count of a client's plugins and skills, as the
    Library and the scan count them: a plugin's skills count with their plugin, and the row that
    stands for the Claude account is not a plugin."""
    if item.kind is ItemKind.SKILL:
        return not from_plugin(item)
    return not (item.kind is ItemKind.PLUGIN and item.name == ACCOUNT_ROW)


def _summary(inventory: Inventory, found: list[dict]) -> dict[str, Any]:
    """What needs attention in sentences, with the skills a list left out, and how many notes."""
    by_id = {i.id: i for i in inventory.items}
    attention = []
    for f in found:
        if f["severity"] != "warning":
            continue
        said = warning_words(f, by_id)
        if f["type"] == "skill_list" and f["names"]:
            said += ". The skills: " + ", ".join(_first(f["names"]))
        attention.append(said)
    return {"attention": _first(attention), "notes": notes_of(found), "more": MORE}


def all_findings(
    inventory: Inventory, folder: str, home: Path | None = None
) -> list[dict[str, Any]]:
    """Every finding for the project around `folder`. With `home`, the page's first cards come
    first (`page_problems`)."""
    _, path = _where(inventory, folder)
    found = find_findings(inventory, path) + find_bypasses(inventory, path)
    first = page_problems(inventory, home, folder) if home else []
    return first + [finding_dict(f) for f in found]


def _in_view(item: dict[str, Any]) -> dict[str, Any]:
    """An item in its client's view, without what the view says already: its client, and its
    owner when that is the same client."""
    same = item.get("owner_client") == item["client"]
    return {k: v for k, v in item.items() if k != "client" and not (same and k == "owner_client")}


EMPTY = (None, [], {}, "")


def small(answer: dict[str, Any], home: Path) -> dict[str, Any]:
    """An answer as short as it can be: below the top level no empty field, and a path in the
    home folder as `~/…`. The MCP tools and `kitden show` both send it as compact JSON."""
    # The home as given and as its real path (/var and /private/var on macOS), longest first.
    prefixes = sorted({str(home).rstrip("/") + "/", os.path.realpath(home) + "/"}, key=len)[::-1]

    def cut(value: Any) -> Any:
        if isinstance(value, str):
            for prefix in prefixes:
                value = value.replace(prefix, "~/")
            return value
        if isinstance(value, list):
            return [cut(v) for v in value]
        if isinstance(value, dict):
            return {k: cut(v) for k, v in value.items() if not any(v == e for e in EMPTY)}
        return value

    return {k: cut(v) for k, v in answer.items()}


def compact_json(answer: dict[str, Any]) -> str:
    return json.dumps(answer, separators=(",", ":"), ensure_ascii=False)


def setup_answer(
    inventory: Inventory,
    folder: str,
    client: str | None = None,
    kind: str | None = None,
    home: Path | None = None,
) -> dict[str, Any]:
    """What each client loads for the project around `folder`. With no client and no kind, a
    summary: how many items of each kind each client loads, and what needs attention."""
    _check(inventory, client, kind)
    project, path = _where(inventory, folder)
    views = [v for v in project_views(inventory, path) if client is None or v.client == client]
    if client is None and kind is None:
        found = all_findings(inventory, folder, home or Path.home())
        loads = [
            {"client": v.client, "loads": dict(Counter(str(i.kind) for i in v.items if counted(i)))}
            for v in views
        ]
        summary = _summary(inventory, found)
        return {
            "project": _project_dict(project),
            "clients": loads,
            **summary,
            "note": no_changes(),
        }
    return {
        "project": _project_dict(project),
        "views": [
            {
                "client": view.client,
                "items": [
                    _in_view(brief(i)) for i in view.items if kind is None or str(i.kind) == kind
                ],
                "overridden": [
                    {"name": w.name, "winner": w.id, "loser": lo.id, "mode": mode}
                    for w, lo, mode in view.shadowed
                    if kind is None or str(w.kind) == kind
                ],
            }
            for view in views
        ],
        "note": no_changes(),
    }


def findings_answer(
    inventory: Inventory,
    folder: str,
    client: str | None = None,
    kind: str | None = None,
    home: Path | None = None,
) -> dict[str, Any]:
    """The problems for the project around `folder`: a summary, or with a client or a kind
    every finding about it. A skill list that did not fit, and a file Kitden could not read,
    come first, as on the page."""
    _check(inventory, client, kind)
    project, _ = _where(inventory, folder)
    found = all_findings(inventory, folder, home or Path.home())
    if client is None and kind is None:
        return {"project": _project_dict(project), **_summary(inventory, found)}
    found = [
        f
        for f in found
        if (client is None or client in f["clients"]) and (kind is None or kind in f["kinds"])
    ]
    return {"project": _project_dict(project), "findings": found}


def item_answer(
    inventory: Inventory, folder: str, name: str, kind: str | None = None
) -> dict[str, Any]:
    _check(inventory, None, kind)
    project, path = _where(inventory, folder)
    definitions = explain(inventory, name, kind, path)
    answer = {"project": _project_dict(project), "name": name, "definitions": definitions}
    # Nothing found may mean a file Kitden could not read holds it: say which, in the Overview's
    # words, as the summary does.
    not_read = [f"{c['name']}: {c['line']}" for c in unreadable_cards(inventory)]
    if not definitions and not_read:
        answer["not_read"] = not_read
    return answer


def projects_answer(inventory: Inventory, ruled: Collection[str] = ()) -> dict[str, Any]:
    """The short project list (project_rows). `ruled`: the projects with gateway rules of their
    own."""
    return {"projects": [_project_dict(r.project) for r in project_rows(inventory, ruled)]}


def context_answer(
    inventory: Inventory,
    home: Path,
    folder: str,
    anywhere: bool = False,
    client: str | None = None,
) -> dict[str, Any]:
    """The Context page's cards: whether each client's skill list fit, in written sentences.
    With `anywhere`, a client with no chat in this project shows its last chat elsewhere.
    With `client`, only that client's card."""
    _check(inventory, client, None)
    project, path = _where(inventory, folder)
    codex_home = Path(os.environ.get("CODEX_HOME") or home / ".codex")
    clients = context_view(inventory, home, codex_home, path, {}, anywhere)["clients"]
    if client is not None:
        clients = [card for card in clients if card["client"] == client]
    return {"project": _project_dict(project), "clients": clients}
