"""The local page and its API. See contracts/local-api.md."""

import asyncio
import contextlib
import html
import importlib
import json
import os
import re
import secrets
import sys
import time
import webbrowser
from collections.abc import AsyncIterator, Awaitable, Callable, Iterable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, TypeGuard

from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.requests import Request
from starlette.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from kitden import __version__
from kitden import discovery as catalogs
from kitden.changes.actions import (
    CLIENT_DISCONNECT,
    GATEWAY_ACCESS,
    GATEWAY_ADD,
    GATEWAY_KEYCHAIN,
    GATEWAY_MOVE,
    GATEWAY_MOVE_OUT,
    GATEWAY_PUT_BACK,
    GATEWAY_REMOVE,
    GATEWAY_RULE,
    GATEWAY_RULES,
    GATEWAY_SIGN_IN,
    GATEWAY_STRICT,
    KITDEN_GATEWAY,
    MARKETPLACE_ADD,
    MCP_ADD,
    PLUGIN_INSTALL,
    PLUGIN_SKILLS,
    PROJECT_ALIGN,
    SETUP_SERVER_ENABLE,
    SETUP_SERVER_UPDATE,
    SKILL_INSTALL,
    SKILL_LIMIT,
    SKILL_LINK,
    SKILL_RULE,
    SKILL_UNLINK,
    NeedsAccess,
    access_steps,
    add_refusals,
    add_server_steps,
    disconnect_steps,
    folder_readers,
    gateway_add_steps,
    install_steps,
    keychain_steps,
    local_move_steps,
    marketplace_steps,
    places_problem,
    plugin_skill_steps,
    plugin_skills_left_out,
    plugin_steps,
    put_back_steps,
    remove_plugin_steps,
    remove_steps,
    setup_server_steps,
    sign_in_steps,
    skill_limit_steps,
    skill_remove_steps,
    skill_rule_steps,
    skill_steps,
    tools_to_read,
    update_steps,
    worktree_steps,
)
from kitden.changes.align import align_steps
from kitden.changes.backup import ChangeStore, hidden
from kitden.changes.batch import (
    BATCH,
    Part,
    combine,
    first_clash,
    kept_request,
    part_of,
    requests_in,
    retitle,
    step_rows,
)
from kitden.changes.client_cli import CommandRunner, find_command
from kitden.changes.copy_folder import CopyRefusedError
from kitden.changes.engine import (
    ChangeRefusedError,
    Engine,
    NothingToChangeError,
    Runner,
    step_path,
    step_readers,
    writable_roots,
)
from kitden.clients import version_cache
from kitden.clients.base import (
    PLUGIN_DISABLE,
    PLUGIN_ENABLE,
    PLUGIN_REMOVE,
    REMOVE_DIRECT,
    SETUP_SERVER,
    SKILL_REMOVE,
    found_columns,
)
from kitden.clients.choice import clients_on, off_clients, set_client
from kitden.clients.claude_code import user_folder
from kitden.command import installed_command
from kitden.context.claude_log import chat_id_ok
from kitden.discovery import (
    KIT_AGAIN,
    KIT_ID,
    KIT_INCOMPLETE,
    KIT_NAME,
    KIT_OFFLINE,
    Discovery,
    KitRecord,
    configured_entry,
    short_name,
)
from kitden.gateways import data_dir
from kitden.kit_files import MAX_BYTES as PACKAGE_MAX_BYTES
from kitden.kit_files import (
    KitDocument,
    PackageSkill,
    Row,
    compare_files,
    files_digest,
    identity,
    name_problem,
    read_kit_document,
    row_name,
    row_problem,
    rows_of,
    runs_commands,
)
from kitden.kit_link import (
    DELETE_UNSURE,
    GH_NO_ANSWER,
    GH_UNSURE,
    GIST_ID,
    LINK_FAILED,
    REVISION,
    UPDATE_UNSURE,
    Held,
    Refused,
    Saved,
    delete_kit,
    fetch_package,
    my_kits,
    name_in,
    open_kit,
    share_kit,
    update_kit,
)
from kitden.kit_link import LinkError as KitLinkError
from kitden.kits import MAX_ITEMS as KIT_MAX_ITEMS
from kitden.kits import Kit, KitError, KitSkill, compare_kit
from kitden.local_gateway.project import belongs_to, chat_project, project_chain, project_chains
from kitden.local_gateway.settings import CLIENT as KITDEN
from kitden.local_gateway.settings import (
    catalog_note,
    load_about,
    load_calls,
    load_catalog_notes,
    load_refused,
    load_settings,
    load_since,
    load_tools,
    mark_refused,
    missing_value,
    moved_in,
    remove_server_steps,
    same_entry,
    save_catalog_note,
    save_tools,
    settings_unreadable,
)
from kitden.local_gateway.views import (
    access_rows,
    gateway_items,
    held_servers,
    held_setups,
    load_proxy,
    own_rules,
    refresh_tools,
    rule_steps,
    rules_steps,
    strict_steps,
    tools_view,
)
from kitden.marketplace_link import LinkError, read_marketplace
from kitden.model import (
    CLIENT_WORDS,
    CLIENTS,
    Change,
    ChangeState,
    Step,
)
from kitden.redact import masked_command, redact_text
from kitden.sign_in import SIGNED_OUT, SignIn, SignIns
from kitden.system import process_starts, secret_store_name
from kitden.update.check import EVERY, cached_latest, newer
from kitden.update.check import fetch as fetch_latest
from kitden.update.install import MANUAL_COMMAND, Found, Install
from kitden.update.run import Outcome, write_marker
from kitden.update.run import upgrade as run_upgrade
from kitden.views.after import after_words
from kitden.views.catalog import catalog, installed_inside, market_servers, plugin_folders
from kitden.views.changes_view import came_back, change_entries, chat_check_of, chat_reach
from kitden.views.chat_check import check_chat
from kitden.views.chat_compare import Unavailable, compare_chats, reads_chats
from kitden.views.commands import commands_for
from kitden.views.context_view import chat_menu, context_view, elsewhere
from kitden.views.effective import project_views
from kitden.views.explain import explain, with_page_fields
from kitden.views.findings import find_findings, finding_dict
from kitden.views.gateway_view import gateway_view
from kitden.views.inventory import (
    Inventory,
    LastGood,
    default_adapters,
    inventory_dict,
    item_dict,
    keep_last_good,
)
from kitden.views.kit_sources import (
    FILES_TOO_LARGE,
    NO_REFERENCE,
    NOT_DOWNLOADED,
    PICKABLE,
    UNKNOWN_PLACE,
    local_scope,
    place_problem,
    share_candidates,
    target_problem,
)
from kitden.views.library import KINDS, LIST_SHOWS, SHOWS, library, library_list
from kitden.views.library_map import cursor_imports, library_map
from kitden.views.load_map import load_map, map_dict
from kitden.views.match import library_card, skill_places
from kitden.views.overview import overview
from kitden.views.project_rows import ProjectRow, own_rule_paths, project_rows, row_dict
from kitden.views.restarts_view import pending_restarts
from kitden.views.review import app_notes, change_target, link_notes, mark_reach, undo_note
from kitden.views.setup_server import (
    enable_steps,
    is_moved_entry,
    is_old_entry,
    setup_server_state,
    with_entry,
)
from kitden.views.skills import (
    front_matter_text,
    library_offers,
    project_skills,
    read_skill,
    skill_catalog,
    skill_keepers,
    skill_readers,
    with_project_copies,
)
from kitden.views.words import (
    CHANGE_UNREAD,
    CHATS_ONLY,
    CHECK_NOT_IN_PLACE,
    CHECK_NOT_OFFERED,
    CHECK_NOT_THIS_PROJECT,
    CHECK_OTHER_CLIENT,
    CHECK_OTHER_PROJECT,
    COMPARE_REFUSED,
    INSTALL_FIRST,
    KEPT_UNREAD,
    NO_ADD_UNREAD,
    ONLY_IN_PROJECT,
    PAIR_NOT_READ,
    join_words,
)
from kitden.watch import Watcher
from kitden.web.security import SecurityMiddleware

STATIC = Path(__file__).parent / "static"
HEARTBEAT_SECONDS = 15
UNREADABLE = "Kitden could not read the gateway settings."


Event = str | tuple[str, dict]
# Put in every queue when the page stops, so open event streams end and the stop does not wait.
_END = None


class Broadcaster:
    """Sends short event names (never item contents) to every open event stream. An event may
    carry a little data, such as how many steps of a change are done."""

    def __init__(self) -> None:
        self._queues: set[asyncio.Queue[Event | None]] = set()

    def subscribe(self) -> asyncio.Queue[Event | None]:
        queue: asyncio.Queue[Event | None] = asyncio.Queue()
        self._queues.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[Event | None]) -> None:
        self._queues.discard(queue)

    @property
    def count(self) -> int:
        """Open event streams, one per open tab."""
        return len(self._queues)

    def publish(self, event: str, data: dict | None = None) -> None:
        for queue in self._queues:
            queue.put_nowait((event, data) if data is not None else event)

    def close(self) -> None:
        """End every open event stream: the page is stopping."""
        for queue in self._queues:
            queue.put_nowait(_END)


async def event_lines(
    queue: asyncio.Queue[Event | None],
    is_disconnected: Callable[[], Awaitable[bool]],
    heartbeat: float = HEARTBEAT_SECONDS,
) -> AsyncIterator[str]:
    """Server-sent event lines until the browser goes away or the page stops."""
    yield ": connected\n\n"
    while not await is_disconnected():
        try:
            event = await asyncio.wait_for(queue.get(), heartbeat)
            if event is _END:
                return
            name, data = event if isinstance(event, tuple) else (event, {})
            yield f"event: {name}\ndata: {json.dumps(data)}\n\n"
        except TimeoutError:
            yield ": heartbeat\n\n"


def _step_diff(step) -> str:
    part = step.edit or step.copy or step.removal or step.link
    return part.masked_diff if part else ""


def change_dict(change: Change) -> dict:
    """What the page may see of a change: masked diffs and notes, never the values."""
    return {
        "id": change.id,
        "action": change.action,
        "state": str(change.state),
        "error": change.error,
        "refused_by": change.refused_by,
        # The tray row whose step did not go through, when Apply failed at one.
        "failed_row": step_rows(change.rows or []).get(change.failed_step)
        if change.failed_step is not None
        else None,
        "restart_needed": change.restart_needed,
        "shared_file_warning": change.shared_file_warning,
        "target": change.target,
        "rows": change.rows,
        "steps": [
            {
                "client": s.client,
                "scope": str(s.scope),
                "name": s.name,
                "mechanism": s.mechanism,
                "path": step_path(s),
                "diff": _step_diff(s),
                "reaches": step_readers(s),
                "keeps": s.removal.keeps if s.removal else None,
                "command": redact_text(" ".join(masked_command(s.command))) if s.command else None,
                "restart_note": s.restart_note,
                "shared_file": s.shared_file,
                "check_note": s.check_note,
            }
            for s in change.steps
        ],
    }


# HTTP status for each state a change can end in after apply or undo.
STATUS = {
    ChangeState.VERIFIED: 200,
    ChangeState.UNDONE: 200,
    ChangeState.CANCELLED: 200,
    ChangeState.STALE: 409,
    ChangeState.UNDO_BLOCKED: 409,
    ChangeState.RESTORED: 500,
}


def _error(text: str, status: int) -> JSONResponse:
    return JSONResponse({"detail": text}, status_code=status)


# A Kit request's body: the Kit file's text (a Kit with files is the larger) written as a JSON
# string, where each character of a valid file takes at most two bytes, plus the project and
# client; or up to 50 item ids.
KIT_BODY = 2 * PACKAGE_MAX_BYTES + 4096
KIT_IDS_BODY = 16 * 1024
# An export: the ids, and the text of an earlier Kit whose rows it keeps.
KIT_EXPORT_BODY = KIT_BODY + KIT_IDS_BODY
LINK_BODY = 4096  # a Kit link request, a list's page, or a shared Kit's id
ITEM_ID = re.compile(r"[0-9a-f]{16}")  # model._hash
CATALOG_ID = re.compile(r"[0-9a-f]{24}")  # discovery.row_key
KIT_ROWS = f"Choose 1 to {KIT_MAX_ITEMS} different rows."
NOT_A_SKILL = "Choose a skill."  # a Kit's plugin or server row: only skills are added
SKILL_TEXT = 20000  # the part of a SKILL.md a review shows, as the catalog's details do
# A Kit add's Apply when the clients that read its folder are not the ones the preview showed.
KIT_READERS = "Who reads that folder changed."
# A Kit add's Apply when the folder it would go to now is not the one the preview showed.
KIT_PLACE = "The folder this skill goes to changed."


async def bounded_body(request: Request, limit: int) -> bytes | None:
    """The request's body, or None when it is longer than `limit` bytes. A longer body is
    never held: a stated length over the limit is refused before reading, and reading stops as
    soon as it goes over."""
    stated = request.headers.get("content-length")
    # Only ASCII digits: str.isdigit also takes "²", which int() refuses.
    if stated is not None and (not (stated.isascii() and stated.isdigit()) or int(stated) > limit):
        return None
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > limit:
            return None
    return bytes(body)


def _once(pairs: list[tuple[str, Any]]) -> dict:
    if len({key for key, _ in pairs}) != len(pairs):
        raise ValueError("a repeated key")
    return dict(pairs)


def rows_answer(doc: KitDocument) -> list[dict]:
    """Each row of a Kit's text as the page keeps it: a reference's fields or a skill's files, and
    why it may not leave when it may not."""
    rows = []
    for n, row in enumerate(rows_of(doc), 1):
        shown: dict = {"row": n, "kind": "skill", "name": row_name(row)}
        if isinstance(row, PackageSkill):
            shown["files"] = [{"path": f.path, "size": f.size, "text": f.text} for f in row.files]
        else:
            shown.update(kind=row.kind, fields=asdict(row))
        if problem := row_problem(row):
            shown["blocked"] = problem
        rows.append(shown)
    return rows


def saved_answer(saved: Saved, text: str) -> dict:
    """A shared Kit as the page holds it, with the rows of its text."""
    return {**asdict(saved), "rows": rows_answer(read_kit_document(text))}


REFUSED_STATUS = {"blocked": 422, "limit": 502, "no_answer": 502, "unsure": 502, "race": 502}


def refused_answer(refused: Refused) -> JSONResponse:
    """Why something with a shared Kit did not happen: the words, the state the page goes by, and
    what else the refusal names."""
    more = {key: getattr(refused, key) for key in ("help", "now", "row", "reason", "link")}
    answer = {"detail": refused.words, "state": refused.state}
    answer |= {key: value for key, value in more.items() if value is not None}
    return JSONResponse(answer, status_code=REFUSED_STATUS.get(refused.state, 409))


def _is(value: object, pattern: re.Pattern[str]) -> TypeGuard[str]:
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def _is_account(value: object) -> TypeGuard[int]:
    return type(value) is int and value > 0  # a boolean is an int too


def _held(given: dict) -> Held | None:
    """The shared Kit a request names, or None when a field is missing or odd."""
    account, gist, revision = given.get("account"), given.get("id"), given.get("revision")
    description = given.get("description")
    if (
        not _is_account(account)
        or not _is(gist, GIST_ID)
        or not _is(revision, REVISION)
        or not isinstance(description, str)
        or name_in(description) is None
    ):
        return None
    return Held(account, gist, revision, description)


def strict_object(body: bytes, fields: set[str]) -> dict | None:
    """The body as one JSON object with no repeated key and no field but these; else None."""
    value = None
    with contextlib.suppress(ValueError, RecursionError):
        value = json.loads(body.decode("utf-8"), object_pairs_hook=_once)
    if not isinstance(value, dict) or not set(value) <= fields:
        return None
    return value


@dataclass
class Built:
    """What one request's builder made: the steps, and what the review's words read besides."""

    steps: list[Step]
    items: list = field(default_factory=list)  # the definitions the change changes
    left_out: list | None = None
    copied: list | None = None
    align: Any = None


class _RowRefused(Exception):
    """A tray request cannot join the change: the words, the row they come from (None when
    the engine refuses the whole change), and what access it needs, if that is why."""

    def __init__(self, reason: str, row: str | None, needs: dict | None = None) -> None:
        super().__init__(reason)
        self.reason = reason
        self.row = row
        self.needs = needs  # NeedsAccess.answer() when the row waits for access

    def needed(self) -> dict:
        """`{"needs": …}` for an answer when the row waits for access, else nothing."""
        return {"needs": self.needs} if self.needs else {}


# What the first scan reads, step by step, so the page can say what it still waits for.
SLOW_STEP = "Codex plugins"
VERSION_STEP = "client versions"
WARM_STEP = "marketplaces"


class Progress:
    """The first scan's steps and which are done; each change goes to the open pages."""

    def __init__(self, events: Broadcaster) -> None:
        self.events = events
        self.steps: list[dict] = []
        self.ready = False

    def start(self, first: list[str], later: list[str]) -> None:
        """`first` end when the page has its data; `later` run after it, in the background."""
        self.steps = [{"name": n, "done": False, "later": False} for n in first]
        self.steps += [{"name": n, "done": False, "later": True} for n in later]
        self._publish()

    def done(self, *names: str) -> None:
        self._mark(names, True)

    def reopen(self, *names: str) -> None:
        """Steps that wait again, such as Codex plugins once Codex's version is known."""
        self._mark(names, False)

    def _mark(self, names: tuple[str, ...], done: bool) -> None:
        changed = [s for s in self.steps if s["name"] in names and s["done"] != done]
        for step in changed:
            step["done"] = done
        if changed:
            self._publish()

    def mark_ready(self, *names: str) -> None:
        """The page has its data; `names` are steps that ended with it."""
        self.ready = True
        for step in self.steps:
            if step["name"] in names:
                step["done"] = True
        self._publish()

    def finish(self) -> None:
        """Nothing is left to wait for, also after a failure."""
        self.mark_ready(*(step["name"] for step in self.steps))

    def view(self) -> dict:
        return {"ready": self.ready, "steps": [dict(step) for step in self.steps]}

    def _publish(self) -> None:
        self.events.publish("scan_progress", self.view())


class State:
    """The current inventory, rebuilt on demand.

    With `scan_now=False` the page starts empty and the first scan runs once the server is up,
    so `kitden open` does not wait for it; API calls wait for `ready` instead. With
    `quick_first` every scan is quick: a slow answer (Codex's plugin list) comes in the
    background and brings one more scan. After the first scan, `warm` reads the marketplaces,
    so the Library opens at once, and `versions` reads the clients' versions that are not known
    yet; a new version brings one more scan. Each later Rescan reads them again in the background.
    """

    def __init__(
        self,
        build: Callable[..., Inventory],
        events: Broadcaster,
        scan_now: bool = True,
        quick_first: bool = False,
        warm: Callable[[Inventory], None] | None = None,
        versions: Callable[[], dict[str, str | None]] | None = None,
        clients_on: Callable[[], Iterable[str]] = lambda: CLIENTS,
    ) -> None:
        self.build = build
        self.clients_on = clients_on
        self.events = events
        self.quick_first = quick_first
        self.warm = warm
        self.versions = versions
        self.progress = Progress(events)
        self.loop: asyncio.AbstractEventLoop | None = None
        self.follow_ups: set[asyncio.Task] = set()
        self.reading_versions = False
        self.rescanning = False  # from rescan_started until rescan_finished
        # When the last rescan failed (monotonic: which failure it was); None once one ends well.
        self.failed_at: float | None = None
        self.ready = asyncio.Event()
        self.called: float | None = None  # when a tab last asked the API (monotonic)
        self.inventory = build() if scan_now else Inventory()
        self.data = inventory_dict(self.inventory)
        self.lock = asyncio.Lock()
        if scan_now:
            self.ready.set()
            self.progress.ready = True

    def _options(self, **more) -> dict:
        if not self.quick_first:
            return {}
        return {"quick": True, "on_slow_answer": self._slow_answer_in, **more}

    def _slow_answer_in(self) -> None:
        """Called from the thread that asked; scans again on the page's own loop."""
        if self.loop is None:
            return
        with contextlib.suppress(RuntimeError):  # the page has stopped
            self.loop.call_soon_threadsafe(self._scan_again)

    def _scan_again(self) -> None:
        task = asyncio.ensure_future(self.rescan())
        self.follow_ups.add(task)
        task.add_done_callback(self.follow_ups.discard)

    async def first_scan(self) -> None:
        self.loop = asyncio.get_running_loop()
        try:
            if self.quick_first:
                await self._quick_first_scan()
            else:
                await self.rescan()
                self.ready.set()
                await self._read_versions()
        except Exception as error:  # noqa: BLE001 - the page must answer even if the scan fails
            print(f"The first scan failed: {error}", file=sys.stderr, flush=True)
            self.progress.finish()
        finally:
            self.ready.set()
            if not self.progress.ready:
                self.progress.finish()

    async def _quick_first_scan(self) -> None:
        on = list(self.clients_on())  # a client that is off has no step
        later = [SLOW_STEP] if "codex" in on else []
        later += ([VERSION_STEP] if self.versions else []) + ([WARM_STEP] if self.warm else [])
        self.progress.start([CLIENT_WORDS[c] for c in on], later)
        loop = asyncio.get_running_loop()

        def step(client: str) -> None:
            if client in CLIENT_WORDS:
                loop.call_soon_threadsafe(self.progress.done, CLIENT_WORDS[client])

        async with self.lock:
            options = self._options(on_step=step)
            self.inventory = await asyncio.to_thread(self.build, **options)
            self.data = inventory_dict(self.inventory)
        self.ready.set()
        # Every client step ends here, also for a client the build did not report.
        done = [CLIENT_WORDS[c] for c in on] + ([] if self.inventory.partial else [SLOW_STEP])
        self.progress.mark_ready(*done)
        await asyncio.gather(self._read_versions(), self._warm())

    def read_versions_later(self) -> asyncio.Task | None:
        """Read the versions again in the background, so an updated client gets its new one.
        Cheap when no binary changed; None while a read is running."""
        if self.versions is None or self.reading_versions:
            return None
        return asyncio.ensure_future(self._read_versions())

    async def _read_versions(self) -> None:
        """Read the versions not known yet; scan again when one is new. One read at a time."""
        if self.versions is None or self.reading_versions:
            return
        self.reading_versions = True
        try:
            found = await asyncio.to_thread(self.versions)
            held = {client.id: client.version for client in self.inventory.clients}
            if any(version and version != held.get(client) for client, version in found.items()):
                await self.rescan()
                # Codex asks for its plugin list only once its version is known.
                if self.inventory.partial:
                    self.progress.reopen(SLOW_STEP)
        except Exception as error:  # noqa: BLE001 - the page keeps working without versions
            kind = type(error).__name__
            print(f"Reading the client versions failed ({kind}).", file=sys.stderr, flush=True)
        finally:
            self.reading_versions = False
            self.progress.done(VERSION_STEP)
            self.events.publish("versions")

    async def _warm(self) -> None:
        if self.warm is None:
            return
        try:
            await asyncio.to_thread(self.warm, self.inventory)
        except Exception as error:  # noqa: BLE001 - only a head start; the Library reads again
            print(f"Reading the marketplaces failed: {error}", file=sys.stderr, flush=True)
        finally:
            self.progress.done(WARM_STEP)

    def recently_called(self) -> bool:
        """A tab asked the API within TAB_SEEN_S: it is open, maybe hidden."""
        return self.called is not None and time.monotonic() - self.called < TAB_SEEN_S

    def subscribe(self) -> asyncio.Queue[Event | None]:
        """A new event stream. One that opens while a rescan runs is told so first; the first
        scan is not said, because no event tells its end. So is one that opens after a rescan that
        failed."""
        queue = self.events.subscribe()
        if self.failed_at is not None:
            queue.put_nowait(("scan_failed", {"at": self.failed_at}))
        if self.rescanning:
            queue.put_nowait("rescan_started")
        return queue

    async def rescan(self) -> dict:
        async with self.lock:
            self.rescanning = True
            self.events.publish("rescan_started")
            try:
                self.inventory = await asyncio.to_thread(self.build, **self._options())
                self.data = inventory_dict(self.inventory)
                self.failed_at = None
            except Exception:
                self.failed_at = time.monotonic()
                self.events.publish("scan_failed", {"at": self.failed_at})
                raise
            finally:  # a scan that fails ends too: the page waits for its end
                self.rescanning = False
                self.events.publish("rescan_finished")
        if not self.inventory.partial:
            self.progress.done(SLOW_STEP)
        return self.data


# The actions that add something: a refusal into a file Kitden could not read says "add". The
# page's ADDS (review.js) names their scope in the review; it leaves out PROJECT_ALIGN,
# SETUP_SERVER, SETUP_SERVER_UPDATE and GATEWAY_MOVE_OUT, which say their place another way.
ADD_ACTIONS = frozenset(
    {
        MCP_ADD,
        SKILL_INSTALL,
        PLUGIN_INSTALL,
        PLUGIN_SKILLS,
        MARKETPLACE_ADD,
        PROJECT_ALIGN,
        SETUP_SERVER,
        SETUP_SERVER_UPDATE,
        GATEWAY_PUT_BACK,
        GATEWAY_MOVE_OUT,
        GATEWAY_ADD,
    }
)


def unread_refusal(action: str, path: str) -> str:
    """Why a change into a settings file Kitden could not read is refused, in words that follow
    the action."""
    words = NO_ADD_UNREAD if action in ADD_ACTIONS else CHANGE_UNREAD
    return words.format(Path(path).name)


def kept_refusal(item) -> str:
    """Why a definition kept from the last good read cannot be changed: Kitden must read its
    file again first."""
    path = item.source.path
    where = Path(path).name if path else CLIENT_WORDS.get(item.client, "its settings")
    return KEPT_UNREAD.format(where)


def _given_headers(params: dict) -> dict | None:
    """The access headers typed for a move (`params.headers`), as strings, or None."""
    given = params.get("headers")
    if given is None:
        return None
    if not isinstance(given, dict) or not all(
        isinstance(k, str) and isinstance(v, str) and v.strip() and "\n" not in v and "\r" not in v
        for k, v in given.items()
    ):
        raise ValueError("Enter a valid access value again.")
    return {k: v.strip() for k, v in given.items()} or None


def refusal_words(error: ValueError) -> str:
    """What the review says when a change cannot be prepared, in the owner's words."""
    if isinstance(error, NothingToChangeError):
        if error.client == KITDEN:
            return "The Kitden gateway has this already. Nothing to change."
        client = CLIENT_WORDS.get(error.client, error.client)
        return f"{client} has this already. Nothing to change."
    return str(error)


# The page the browser shows back from a server's sign-in page.
# It says only that the browser is back: the code is swapped for tokens after this.
SIGNED_IN_PAGE = "Back in Kitden. You can close this tab."
NOT_SIGNED_IN_PAGE = "Sign-in did not finish. You can close this tab and try again in Kitden."

# The API calls that answer before the first scan is done.
# /api/update: after an update the browser asks the new page for its version while it scans.
NO_WAIT = ("/api/events", "/api/progress", "/api/about", "/api/update")
NOTES_URL = "https://github.com/KonstantinStarovoytov/kitden/releases/tag/v{}"


@dataclass
class UpdateRun:
    """Where updating Kitden from the page is, for GET /api/update."""

    state: str = "idle"  # idle, running, done, same or failed
    step: int | None = None  # the index in kitden.update.run.STEPS
    tail: list[str] = field(default_factory=list)  # the installer's last lines
    latest: str | None = None  # None until the check has answered
    asked: float | None = None  # when the last check started (monotonic)
    handed_over: bool = False  # the new version's page was started: this one stops


# A hidden tab closes its event stream, so the browser keeps a connection free (it allows six per
# address), and checks in every minute instead (app.js). It counts as open this long.
TAB_SEEN_S = 150.0


class WaitForFirstScan:
    """API calls wait for the first scan; the page itself and its event stream do not."""

    def __init__(self, app: Callable, state: State) -> None:
        self.app = app
        self.state = state

    async def __call__(self, scope, receive, send) -> None:
        path = scope.get("path", "")
        waits = path.startswith("/api/") and path not in NO_WAIT
        if scope["type"] == "http" and path.startswith("/api/") and path != "/api/events":
            self.state.called = time.monotonic()  # a tab is open, also one with no event stream
        if scope["type"] == "http" and waits:
            await self.state.ready.wait()
        await self.app(scope, receive, send)


def create_app(
    build: Callable[..., Inventory],
    token: str,
    port: int,
    watch_folders: Iterable[Path] = (),
    flat_folders: Iterable[Path] = (),
    debounce_ms: int = 800,
    home: Path | None = None,
    run: Runner | None = None,
    setup_command: Callable[[], str | None] | None = None,
    first_scan_later: bool = False,
    quick_first: bool = False,
    version_refresh: Callable[[], dict[str, str | None]] | None = None,
    demo: bool = False,
    open_browser: Callable[[str], Any] = webbrowser.open,
    session: str | None = None,
    install: Install | None = None,
    package: str | None = None,
    fetch: Callable[[str], bytes] = fetch_latest,
    upgrade: Callable[[Install, Callable[[int], None], str], Awaitable[Outcome]] = run_upgrade,
    start_page: Callable[[Path, str], Any] | None = None,
    processes: Callable[[], list[tuple[datetime, str]]] = process_starts,
    copies: Callable[[], list[Found]] = list,
    find: Callable[[str, Path], str | None] = find_command,
    get_link: Callable[[str], bytes] | None = None,
) -> Starlette:
    """The page. Changes are available only when `home` is given (the folder being shown).
    `version_refresh` reads the clients' versions after the first scan; by default the ones
    the disk cache does not know yet (tests pass a fake, so no client command runs).

    With `demo`, `home` is the sample's, and stand-ins keep everything inside it: no client
    command, Keychain, MCP server, version read or network. What would go online is refused.
    `open_browser` shows a server's sign-in page; tests pass a stand-in.

    Kitden updates itself from the page only with `install` (how it was installed) and
    `start_page`, which starts the new version's page with its launcher and the
    "port:token:session" it takes over. `session` is the old page's, after such an update.
    `fetch` asks for the latest version; `upgrade` runs the installer. `processes` lists the
    running processes with their start times, for the restart strips. `find` looks up the
    person's `gh` for Share link, Update and Load from GitHub; tests pass one that finds a fake.
    `get_link` reads the one address of a Kit link (kit_link.read_raw when None); tests pass a
    table.
    """
    session = session or secrets.token_urlsafe(32)
    events = Broadcaster()
    watcher_ref: list[Watcher] = []
    make_adapters = default_adapters
    stand_ins = keychain_run = sign_in = None
    if demo:
        if home is None:
            raise ValueError("Demo mode needs the sample's home folder.")
        from kitden import demo as stand_ins  # loaded only for a demo

        make_adapters = stand_ins.demo_adapters
        run = run or stand_ins.DemoRunner(home)
        setup_command = setup_command or (lambda: stand_ins.demo_command(home))
        keychain_run = stand_ins.DemoKeychain(stand_ins.keychain_file(home))
        sign_in = stand_ins.no_sign_in

    def build_marked(**options) -> Inventory:
        inventory = build(**options)
        # A source that fails keeps its last good items while the page runs.
        now = datetime.now(UTC).isoformat(timespec="seconds")
        keep_last_good(inventory, last_good, now)
        if home is not None:
            inventory.items += gateway_items(inventory, load_settings(home), home)
        return inventory

    adapters = {a.id: a for a in make_adapters(home)} if home is not None else {}

    def warm(inventory: Inventory) -> None:
        """Read the marketplaces' plugins and skills once, so the first Library read is quick."""
        catalog(inventory, adapters)
        skill_catalog(inventory, adapters)

    def read_versions() -> dict[str, str | None]:
        stale = version_cache.stale_clients(home_dir(), clients_on(home_dir()))
        return version_cache.refresh_versions(home_dir(), stale) if stale else {}

    if version_refresh is None and home is not None and not demo:
        version_refresh = read_versions
    last_good = LastGood()  # State builds at once, so it is made first
    state = State(
        build_marked,
        events,
        scan_now=not first_scan_later,
        quick_first=quick_first,
        warm=warm if home is not None else None,
        versions=version_refresh,
        clients_on=lambda: clients_on(home) if home is not None else CLIENTS,
    )
    discovery = Discovery(home) if home is not None else None
    engine = None
    if home is not None:

        def on_write(path: str, sha: str | None) -> None:
            if sha and watcher_ref:
                watcher_ref[0].expect(Path(path), sha)

        engine = Engine(
            ChangeStore(data_dir(home)),
            run or CommandRunner(home),
            on_write,
            roots=lambda: (home, writable_roots(home, state.inventory)),
            keychain_run=keychain_run,
        )

    # The routes that change things exist for a page with a folder; these two say so to the types.
    def home_dir() -> Path:
        assert home is not None
        return home

    def change_engine() -> Engine:
        assert engine is not None
        return engine

    write_lock = asyncio.Lock()

    # Updating Kitden (spec 2026-11-11). Only the page server asks for the latest version, at
    # most once a day; the demo never does. A conda-forge package (`package`: conda or pixi) is
    # not updated from the page: it asks conda-forge and names its tool's command. Otherwise,
    # without an install, uv's.
    by_hand = package
    update = UpdateRun()
    update_tasks: set[asyncio.Task] = set()
    can_update = install is not None and start_page is not None and home is not None and not demo

    def check_later() -> None:
        """Ask for the latest version in a worker thread, so the page never waits for it."""
        if home is None or demo:
            return
        now = time.monotonic()
        if update.asked is not None and now - update.asked < EVERY.total_seconds():
            return
        update.asked = now
        method = install.method if install else by_hand or "uv"

        async def ask() -> None:
            when = datetime.now(UTC)
            update.latest = await asyncio.to_thread(cached_latest, home_dir(), method, when, fetch)

        task = asyncio.ensure_future(ask())
        update_tasks.add(task)
        task.add_done_callback(update_tasks.discard)

    def update_view() -> dict:
        notes = NOTES_URL.format(update.latest) if newer(__version__, update.latest) else None
        # Every copy uv or Homebrew installed; each updates only itself.
        found = [] if demo else [{"method": c.method, "remove": c.remove} for c in copies()]
        return {
            "version": __version__,
            "latest": update.latest,
            "can_update": can_update,
            "command": MANUAL_COMMAND[install.method if install else by_hand],
            "notes_url": notes,
            "state": update.state,
            "step": update.step,
            "tail": update.tail,
            "method": install.method if install else None,
            "installs": found,
        }

    async def run_update() -> None:
        """Run the installer; when it changed the version, start the new page and stop this one.
        It holds `write_lock`, so no change runs meanwhile; after a hand-over the lock stays
        taken, so no change starts on a page that is stopping."""
        assert install is not None and start_page is not None

        def on_step(step: int) -> None:
            update.step = step

        try:
            outcome = await upgrade(install, on_step, __version__)
            update.tail = outcome.tail
            if outcome.state != "updated" or outcome.version is None:
                update.state = outcome.state
                return
            try:
                write_marker(home_dir(), outcome.version, install.launcher)
                update.step = 2  # "Restarting Kitden…"
                start_page(install.launcher, f"{port}:{token}:{session}")
            except OSError as error:
                update.state, update.tail = "failed", [*outcome.tail, str(error)]
                return
            update.state, update.handed_over = "done", True
        except Exception as error:  # noqa: BLE001 - shown on the page; the old version runs on
            update.state, update.tail = "failed", [str(error)]
        finally:
            if not update.handed_over:
                write_lock.release()

    async def update_kitden(request: Request) -> JSONResponse:
        """GET: the version, the latest one, and how an update goes. POST: start the update."""
        if request.method == "GET":
            check_later()
            return JSONResponse(update_view())
        if not can_update:
            return _error("Kitden cannot update itself here.", 409)
        if write_lock.locked():  # a change or an update runs, or this page handed over
            return _error("Kitden is busy. Try again when it is done.", 409)
        await write_lock.acquire()
        # The installer starts now; uv prints nothing until it has downloaded (ruling R12).
        update.state, update.step, update.tail = "running", 0, []
        task = asyncio.ensure_future(run_update())
        update_tasks.add(task)
        task.add_done_callback(update_tasks.discard)
        return JSONResponse(update_view(), status_code=202)

    # Browser sign-ins (Part 3b): the tokens wait here, in memory, until Apply.
    signins = SignIns()
    redirect_uri = f"http://127.0.0.1:{port}/sign-in/done"
    # Where the person's own app sends them back: apps take localhost, not 127.0.0.1.
    own_redirect = f"http://localhost:{port}/sign-in/done"

    def _given_sign_in(params: dict) -> SignIn | None:
        """The sign-in a row names (`params.sign_in`), or None. An id Kitden no longer has is
        a sign-in that cannot be used: the check says to sign in again."""
        given = params.get("sign_in")
        if given is None:
            return None
        return signins.get(str(given)) or SignIn(id=str(given), url="", name="", state="failed")

    async def _oauth():
        """The sign-in flow's module. It loads the MCP SDK, so it is imported in a thread."""
        return await asyncio.to_thread(importlib.import_module, "kitden.local_gateway.oauth")

    async def _sign_in_record(request: Request) -> SignIn | JSONResponse:
        if stand_ins:
            return _error(stand_ins.NOT_IN_DEMO, 422)
        record = signins.get(str((await _body(request)).get("id", "")))
        return record if record is not None else _error("Unknown sign-in.", 404)

    async def sign_in_start(request: Request) -> JSONResponse:
        """Open the server's sign-in page in the browser; answers once it shows. With a
        `client_id` (and maybe a `client_secret`) it signs in with the person's own app."""
        record = await _sign_in_record(request)
        if isinstance(record, JSONResponse):
            return record
        body = await _body(request)
        client_id = str(body.get("client_id") or "").strip()
        oauth = await _oauth()
        try:
            if client_id:
                secret = str(body.get("client_secret") or "").strip()
                client = oauth.Client(client_id, secret or None)
                await oauth.start(record, own_redirect, open_browser, client=client)
            else:
                await oauth.start(record, redirect_uri, open_browser)
        except oauth.CannotSignIn as error:
            return JSONResponse({"detail": str(error), "cannot": True}, status_code=422)
        except ValueError as error:
            return _error(str(error), 422)
        return JSONResponse({})

    async def sign_in_wait(request: Request) -> JSONResponse:
        """When the sign-in ends: done, failed or cancelled, with the reason."""
        record = await _sign_in_record(request)
        if isinstance(record, JSONResponse):
            return record
        return JSONResponse(await (await _oauth()).wait(record))

    async def sign_in_cancel(request: Request) -> JSONResponse:
        record = await _sign_in_record(request)
        if isinstance(record, JSONResponse):
            return record
        (await _oauth()).cancel(record)
        return JSONResponse({})

    async def sign_in_offer(request: Request) -> JSONResponse:
        """A sign-in id for a held remote server: to sign in again, or for the first time."""
        if stand_ins:
            return _error(stand_ins.NOT_IN_DEMO, 422)
        name = str((await _body(request)).get("server", ""))
        held = load_settings(home)["servers"].get(name) if home is not None else None
        if not isinstance(held, dict) or not held.get("url"):
            return _error("Unknown server.", 404)
        return JSONResponse({"id": signins.offer(str(held["url"]), name), "redirect": own_redirect})

    async def gateway_access_kind(request: Request) -> JSONResponse:
        """What a held remote server takes, asked with no value: "open" (it answers without
        one), "token", "sign-in" (in the browser) or "sign-in-later"; "unknown" when it does not
        answer, or in a demo. Add access… offers Sign in only for "sign-in"."""
        from kitden.changes import actions  # its access_needed, which tests stand in for

        name = str((await _body(request)).get("server", ""))
        held = load_settings(home)["servers"].get(name) if home is not None else None
        if not isinstance(held, dict) or not held.get("url"):
            return _error("Unknown server.", 404)
        if stand_ins:
            return JSONResponse({"kind": "unknown"})
        try:
            kind = await asyncio.to_thread(actions.access_needed, str(held["url"]), {})
        except OSError:
            kind = "unknown"
        return JSONResponse({"kind": kind})

    async def sign_in_done(request: Request) -> HTMLResponse:
        """Where the browser comes back after sign-in. It needs no cookie (the redirect comes
        from another site); only a flow that waits for its `state` takes the code."""
        query = dict(request.query_params)
        took = bool(query.get("state")) and (await _oauth()).finish(signins, query)
        words = SIGNED_IN_PAGE if took and query.get("code") else NOT_SIGNED_IN_PAGE
        page = f"<!doctype html><title>Kitden</title><p>{html.escape(words)}</p>"
        return HTMLResponse(page)  # the middleware adds no-store

    # The Kitden gateway's tool lists: a refresh runs in the background, one at a time. A server
    # that did not answer keeps its old list; the sentence that says why waits for Details.
    tool_problems: dict[str, str] = {}
    refresh_lock = asyncio.Lock()
    refreshing: set[asyncio.Task] = set()
    # The pass that waits for the running one: {"names": the servers it asks, or None for all}.
    waiting: dict[str, list[str] | None] = {}

    async def _refresh() -> None:
        try:
            # Picked as the pass runs, so tests can patch refresh_tools.
            ask = stand_ins.canned_refresh if stand_ins else refresh_tools
            async with refresh_lock:
                found = await ask(home_dir(), waiting.pop("names"))
            for name, problem in found.items():
                if problem:
                    tool_problems[name] = problem
                else:
                    tool_problems.pop(name, None)
        except Exception as error:  # noqa: BLE001 - a background refresh must not stop the page
            kind = type(error).__name__
            print(f"Refreshing the gateway tools failed ({kind}).", file=sys.stderr, flush=True)
        finally:
            events.publish("gateway_tools")

    def refresh_later(names: list[str] | None = None) -> None:
        """Ask the held servers (or only `names`) for their tools, in the background. A pass
        that already waits takes these servers too, so none queues twice."""
        if home is None:
            return
        if "names" in waiting:
            wanted = waiting["names"]
            if wanted is None or names is None:
                waiting["names"] = None
            else:
                waiting["names"] = list(dict.fromkeys([*wanted, *names]))
            return
        waiting["names"] = names
        task = asyncio.ensure_future(_refresh())
        refreshing.add(task)
        task.add_done_callback(refreshing.discard)

    def read_versions_later() -> None:
        """After a rescan: a client updated while the page runs gets its new version."""
        task = state.read_versions_later()
        if task is not None:
            refreshing.add(task)
            task.add_done_callback(refreshing.discard)

    async def on_files_changed() -> None:
        # Never starts a server: only the Rescan button refreshes the tool lists.
        events.publish("files_changed")
        await state.rescan()
        read_versions_later()

    @contextlib.asynccontextmanager
    async def lifespan(app: Starlette) -> AsyncIterator[None]:
        watcher = Watcher(watch_folders, on_files_changed, debounce_ms, flat_folders)
        watcher_ref.append(watcher)
        task = asyncio.create_task(watcher.run())
        scan = None if state.ready.is_set() else asyncio.create_task(state.first_scan())
        try:
            yield
        finally:
            watcher.stop()
            for running in (task, scan, *refreshing, *update_tasks):
                if running is not None:
                    running.cancel()
                    with contextlib.suppress(asyncio.CancelledError):
                        await running

    async def index(request: Request) -> FileResponse:
        return FileResponse(STATIC / "index.html")

    async def progress(request: Request) -> JSONResponse:
        """What the first scan still reads; answers before that scan is done."""
        return JSONResponse(state.progress.view())

    async def about(request: Request) -> JSONResponse:
        """Kitden's version, and whether this is the demo; answers before the first scan."""
        return JSONResponse({"version": __version__, "demo": demo, "secrets": secret_store_name()})

    async def clients(request: Request) -> JSONResponse:
        return JSONResponse(state.data["clients"])

    async def client_choice(request: Request) -> JSONResponse:
        """Turn a client on or off in Kitden: save it, follow it in the adapters, read again."""
        if home is None:
            return _error("Open Kitden on a setup first.", 400)
        body = await _body(request)
        client, on = body.get("client"), body.get("on")
        if not isinstance(client, str) or not isinstance(on, bool):
            return _error("Say which client, and whether it is on.", 400)
        try:
            set_client(home, client, on)
        except ValueError as error:
            return _error(str(error), 400)
        made = {a.id: a for a in make_adapters(home)}
        for gone in set(adapters) - set(made):  # one at a time: a running read keeps its dict
            del adapters[gone]
        adapters.update({k: v for k, v in made.items() if k not in adapters})
        await state.rescan()
        read_versions_later()
        return JSONResponse(state.data["clients"])

    async def setup_server(request: Request) -> JSONResponse:
        return JSONResponse(setup_server_state(state.inventory))

    async def items(request: Request) -> JSONResponse:
        filters = {
            k: v
            for k, v in request.query_params.items()
            if k in {"client", "kind", "scope", "project"}
        }
        found = [
            i for i in state.data["items"] if all(str(i.get(k)) == v for k, v in filters.items())
        ]
        return JSONResponse(found)

    async def projects(request: Request) -> JSONResponse:
        """The short project list, each row with how many gateway rules of its own differ from
        the shared setup, for the project menu."""
        settings = load_settings(home) if home is not None else {}
        chains = _chains()  # with no home, none: every count is 0
        return JSONResponse(
            [
                {**row_dict(r), "own_rules": own_rules(settings, chains.get(r.project.path, []))}
                for r in _rows(settings)
            ]
        )

    def _rows(settings) -> list[ProjectRow]:
        """The short project list. Only a gateway rule stored under an entry's own path keeps
        that entry a row of its own."""
        rules_under_own_path = own_rule_paths(settings) if home is not None else ()
        return project_rows(state.inventory, rules_under_own_path)

    async def problems(request: Request) -> JSONResponse:
        return JSONResponse(state.data["problems"])

    async def project_view(request: Request) -> JSONResponse:
        wanted = request.path_params["project_id"]
        found = _project_by_id(wanted)
        if found is None:
            return JSONResponse({"detail": "Unknown project."}, status_code=404)
        views = [
            {
                "client": view.client,
                "items": [item_dict(i) for i in view.items],
                "shadowed": [
                    {"winner": w.id, "loser": lo.id, "mode": m, "name": w.name}
                    for w, lo, m in view.shadowed
                ],
            }
            for view in project_views(state.inventory, found["path"])
        ]
        return JSONResponse({"project": found, "views": views})

    async def findings(request: Request) -> JSONResponse:
        project = request.query_params.get("project") or None
        # The Overview's notes. A server outside the gateway is not a note: the Overview's card
        # counts the servers that can move in, and the Gateway shows every one outside.
        found = find_findings(state.inventory, project)

        def named() -> list[dict]:
            """Each finding with the Library card of each of its items (null: it has none)."""
            places = skill_places(plugin_folders(adapters))
            held = installed_inside(adapters)
            return [
                {**finding_dict(f), "cards": [library_card(i, places, held) for i in f.about]}
                for f in found
            ]

        # In a thread: it reads the plugins' folders.
        return JSONResponse(await asyncio.to_thread(named))

    # Read models for the redesigned page ------------------------------------------------

    class _UnknownProject(Exception):
        pass

    def _project(request: Request) -> dict | None:
        """The project chosen with ?project=<id>; None means everywhere."""
        wanted = request.query_params.get("project") or ""
        if not wanted:
            return None
        found = _project_by_id(wanted)
        if found is None:
            raise _UnknownProject
        return found

    def _chain(path: str | None) -> list[str]:
        """The known projects whose gateway rules apply in the picked project, as the gateway
        finds them for a session there (see `project_chain`); empty for all projects."""
        if path is None or home is None:
            return []
        return project_chain(path, home, _known_paths())

    def _chains() -> dict[str, list[str]]:
        """Each known project's `_chain`, found in one pass."""
        if home is None:
            return {}
        return project_chains(home, _known_paths())

    def _read_model(make):
        async def endpoint(request: Request) -> JSONResponse:
            try:
                project = _project(request)
            except _UnknownProject:
                return _error("Unknown project.", 404)
            # The first Library read takes seconds (it reads every skill); in a thread, other
            # requests and the event stream go on meanwhile.
            path = project["path"] if project else None
            return await asyncio.to_thread(make, request, project, path)

        return endpoint

    def _map(request, project, path):
        rows = load_map(state.inventory, path)
        return JSONResponse({"project": project, **map_dict(state.inventory, rows)})

    def _list_query(params) -> dict:
        """What both Library lists read from the address: the search, the hidden columns and
        Needs attention."""
        return {
            "q": params.get("q", ""),
            "hidden": frozenset(c for c in params.get("hidden", "").split(",") if c),
            "attention": params.get("attention") == "1",
        }

    def _library(request, project, path):
        """One kind tab of the Library: rows, columns, counts and the lines above the table."""
        params = request.query_params
        kind = params.get("kind")
        show = params.get("show")
        answer = library(
            state.inventory,
            adapters,
            path,
            kind=kind if kind in KINDS else "mcp_server",
            show=show if show in SHOWS else "mine",
            category=params.get("category", ""),
            **_list_query(params),
        )
        return JSONResponse({"project": project, **answer})

    def _library_list(request, project, path):
        """The Library's rows: its groups, columns and the lines above them."""
        params = request.query_params
        show = params.get("show")
        answer = library_list(
            state.inventory,
            adapters,
            path,
            show=show if show in LIST_SHOWS else "mine",
            **_list_query(params),
        )
        # Whether "Add missing…" has anything to add: its review's own list (none with one client).
        pair = None
        if show == "diff" and params.get("pair") == "1":
            pair = {c["id"] for c in answer["columns"] if not c["hidden"]}
        try:
            _, listing = align_steps(state.inventory, adapters, path, _found_clients(), None, pair)
        except ValueError:  # No available pair or nothing missing.
            return JSONResponse({"project": project, **answer, "missing": False})
        if pair is not None:
            # What the pair can add, and what the project cannot take (`why` says it).
            options = {c["row"]: c for c in [*listing["held"], *listing["candidates"]]}
            for group in answer["groups"]:
                for item in group["items"]:
                    option = options.get(item["id"])
                    if option:
                        source = item["cells"].get(option["from"], {})
                        target = item["cells"].get(option["to"], {})
                        if (
                            source.get("state") == "on"
                            and target.get("state") == "none"
                            and not source.get("stale_at")
                            and not target.get("stale_at")
                        ):
                            if "why" in option:
                                item["mirror_held"] = option["why"]
                            else:
                                item["mirror"] = option
        return JSONResponse({"project": project, **answer, "missing": True})

    def _library_map(request, project, path):
        """The Library map: clients, plugins and skills by source, and what each plugin holds."""
        answer = library_map(state.inventory, adapters, path)
        return JSONResponse({"project": project, **answer})

    def _explain(request, project, path):
        name = request.query_params.get("name")
        if not name:
            return _error("Say which item to explain.", 422)
        kind = request.query_params.get("kind") or None
        category = request.query_params.get("category") or None
        tools = load_tools(home) if home is not None else None
        definitions = with_page_fields(
            explain(state.inventory, name, kind, path, category, tools), state.inventory
        )
        # A direct server says which clients cannot take it, so the page offers no Add there.
        items = {i.id: i for i in state.inventory.items}
        for definition in definitions:
            item = items.get(definition["id"])
            if item is not None and REMOVE_DIRECT in item.actions:
                definition["cannot_add"] = add_refusals(adapters, item)
        # What each change reaches, and whether Cursor loads Claude Code's plugins and folder.
        return JSONResponse({"definitions": definitions, "inherits": _inherits()})

    def _overview(request, project, path):
        held, problem = _kitden(path)
        settings = load_settings(home) if home is not None else {}
        # A server a change took out that something wrote back since.
        back = came_back(engine.store.entries(), engine, state.inventory) if engine else []
        # A chat log Kitden cannot read must not break the Overview: then no context cards.
        try:
            context = _context_clients(path)
        except Exception:  # noqa: BLE001 - an unreadable chat log must not break the Overview
            context = []
        answer = overview(
            state.inventory,
            path,
            held,
            adapters,
            problem=problem,
            came_back=back,
            context_cards=context,
            setups=held_setups(settings) if home is not None else None,
            rows=_rows(settings),
        )
        return JSONResponse(answer)

    def _kitden(path):
        """The servers the Kitden gateway holds, and why its settings could not be read."""
        if home is None:
            return None, None
        held = held_servers(load_settings(home), _chain(path), load_tools(home), _chains())
        # A server whose sign-in ended (the last tool read said so) needs the person, and so
        # does one that turned down a call through the gateway: it needs a token.
        refused = load_refused(home)
        # A server whose catalog entry requires a value its entry lacks needs it too, also when
        # it answers without it (a key only its tools use).
        entries, notes = load_settings(home)["servers"], load_catalog_notes(home)
        for server in held:
            entry = entries.get(server["name"]) or {}
            missing = missing_value(catalog_note(notes, server["name"], entry), entry)
            if tool_problems.get(server["name"]) == SIGNED_OUT.format(server=server["name"]):
                server["needs"] = "sign-in"
            elif missing:
                server["needs"] = "token"
                server["missing"] = missing
            elif server["name"] in refused:
                server["needs"] = "token"
        problem = UNREADABLE if settings_unreadable(home) else None
        return held, problem

    def _context(request, project, path):
        """Context: what each client's last chat sent, and whether its skill list fit. `draft`
        is the tray's changes not applied yet, as JSON: client -> skill key -> state, and
        `limits`: client -> the skill list's share of the window, a number or "default"."""
        try:
            draft = json.loads(request.query_params.get("draft") or "{}")
        except ValueError:
            draft = None
        good = isinstance(draft, dict) and all(
            _draft_limits(value)
            if client == "limits"
            else isinstance(value, dict) and all(isinstance(v, str) for v in value.values())
            for client, value in draft.items()
        )
        if not good:
            return _error("Kitden cannot read the draft.", 422)
        # A chat picked from the chat menu, by its id; an id Kitden cannot find shows the default.
        chat = request.query_params.get("chat", "")
        clients = [
            _with_chat_project(elsewhere(c, path), path)
            for c in _context_clients(path, draft, chat)
        ]
        return JSONResponse({"project": project, "clients": clients})

    def _with_chat_project(card: dict, path: str | None) -> dict:
        """The card with `chat_project`: the id of the one known project the shown chat's folder
        belongs to (`belongs_to`, as the compare route checks it), for Compare with… also in All
        projects. None for a chat in no known project or another folder's chat shown for a
        picked project. Claude Code records a worktree as a project of its own: the picked
        project wins, then the worktree's main checkout, then the folder itself."""
        folder = (card.get("fact") or {}).get("folder") if card.get("chat") else None
        if not folder or (path is not None and not belongs_to(folder, path)):
            return card
        known = [p for p in state.data["projects"] if belongs_to(folder, p["path"])]
        main = path or chat_project(folder)
        own = [p for p in known if p["path"] == main] or [p for p in known if p["path"] == folder]
        return card | {"chat_project": own[0]["id"]} if len(own) == 1 else card

    def _draft_limits(limits) -> bool:
        """Each limit is a number (not true or false) or "default"; the view checks the rest."""
        return isinstance(limits, dict) and all(
            v == "default" or (isinstance(v, int | float) and not isinstance(v, bool))
            for v in limits.values()
        )

    def _context_clients(path, draft=None, chat=""):
        """The Context page's client cards; none without a home folder. A client with no chat in
        the picked project shows its last chat in any folder, as the terminal does; the card's
        tag names that chat's project."""
        if home is None:
            return []
        codex_home = getattr(adapters.get("codex"), "codex_home", None) or home / ".codex"
        claude = user_folder(adapters, home)
        view = context_view(
            state.inventory,
            home,
            codex_home,
            path,
            draft or {},
            anywhere=True,
            claude=claude,
            chat=chat,
        )
        return view["clients"]

    def _chats(request, project, path):
        """The chat menu's rows for one client, read only when the menu opens."""
        client = request.query_params.get("client")
        if client not in ("claude_code", "codex"):
            return _error(CHATS_ONLY, 422)
        rows = []
        if home is not None:
            codex_home = getattr(adapters.get("codex"), "codex_home", None) or home / ".codex"
            rows = chat_menu(home, codex_home, user_folder(adapters, home), client, path)
        return JSONResponse({"project": project, "client": client, "chats": rows})

    def _compare(request, project, path):
        """Two chats of one client and known project, compared skill by skill (plan E2): read
        only on this request. Each field once, an id and never a path; compare_chats checks the
        pair again and says why it cannot compare them."""
        params = request.query_params
        given = [params.getlist(k) for k in ("client", "project", "left", "right")]
        if path is None or any(len(v) != 1 or not v[0] for v in given):
            return _error(COMPARE_REFUSED, 422)
        client, _, left, right = (v[0] for v in given)
        if client not in CLIENTS or not (chat_id_ok(left) and chat_id_ok(right)):
            return _error(COMPARE_REFUSED, 422)
        if home is None:
            return _error("Open Kitden on a setup first.", 400)
        codex_home = getattr(adapters.get("codex"), "codex_home", None) or home / ".codex"
        claude = user_folder(adapters, home)
        found = compare_chats(state.inventory, home, codex_home, claude, client, path, left, right)
        if isinstance(found, Unavailable):
            return _error(found.reason, 409)
        return JSONResponse(asdict(found))

    def _gateway_view(request, project, path):
        held, problem = _kitden(path)
        setups = held_setups(load_settings(home)) if home is not None else None
        view = gateway_view(state.inventory, path, kitden=held, problem=problem, setups=setups)
        # The picked project's own rules, for the scope bar; 0 for all projects, and None when
        # the gateway settings could not be read.
        rules = own_rules(load_settings(home), _chain(path)) if home is not None else 0
        if problem:
            rules = None
        return JSONResponse({**view, "own_rules": rules})

    async def gateway_tools(request: Request) -> JSONResponse:
        """A held server's tools with their states for the project, from the cache and rules."""
        try:
            project = _project(request)
        except _UnknownProject:
            return _error("Unknown project.", 404)
        server = request.query_params.get("server", "")
        settings = load_settings(home_dir())
        if server not in settings["servers"]:
            return _error("Unknown server.", 404)
        path = project["path"] if project else None
        # Every known project's chain, by its id: what "in some projects" would change there.
        ids = {p["path"]: p["id"] for p in state.data["projects"]}
        chains = {ids[k]: chain for k, chain in _chains().items() if k in ids}
        calls = load_calls(home_dir())
        since = load_since(home_dir())
        answer = tools_view(
            settings, load_tools(home_dir()), server, _chain(path), calls, chains, since
        )
        # Its secrets by name, only their start and end; it reads the Keychain, in a thread.
        held = settings["servers"][server]
        access = await asyncio.to_thread(access_rows, server, held, keychain_run)
        # What it does: the catalog's words while its entry is the catalog's, else its own.
        note = catalog_note(load_catalog_notes(home_dir()), server, held)
        about = (note or {}).get("description") or load_about(home_dir()).get(server)
        return JSONResponse(
            {**answer, "problem": tool_problems.get(server), "access": access, "about": about}
        )

    async def gateway_tools_refresh(request: Request) -> JSONResponse:
        """Starts asking each held server for its tools; `gateway_tools` says when it is done."""
        refresh_later()
        return JSONResponse({"refreshing": True}, status_code=202)

    # Gateways and changes (US3) ---------------------------------------------------------

    async def _body(request: Request) -> dict:
        try:
            body = await request.json()
        except ValueError:
            return {}
        return body if isinstance(body, dict) else {}

    def _item(item_id: str):
        return next((i for i in state.inventory.items if i.id == item_id), None)

    def _cursor_imports() -> bool:
        """Cursor and Claude Code are both here, and Cursor loads Claude Code's plugins."""
        return cursor_imports(adapters, list(_found_clients()))

    def _found_cursor():
        """The Cursor adapter when Cursor is on this computer, else None."""
        return adapters.get("cursor") if "cursor" in _found_clients() else None

    async def _read_tools(name: str, server: dict) -> list[dict] | None:
        """The server's tools, asked as the gateway asks; None when it does not answer."""
        if stand_ins:
            return list(stand_ins.CANNED_TOOLS)
        proxy = await load_proxy()  # the MCP SDK loads only here: the page starts without it
        async with proxy.Upstreams(home, {"servers": {name: server}}) as upstreams:
            try:
                return await upstreams.list_tools(name)
            except proxy.UpstreamError:
                return None

    def _project_param(params: dict) -> str | None:
        """The folder of the project an add goes into; None for all projects."""
        wanted = params.get("project")
        if not wanted:
            return None
        paths = _project_paths()
        if str(wanted) not in paths:
            raise ValueError("Unknown project.")
        return paths[str(wanted)]

    def _clients(targets: list) -> list[str]:
        """The clients a request targets; one that is off in Kitden is refused."""
        named = [str(t.get("client")) for t in targets if isinstance(t, dict)]
        off = off_clients(home) if home is not None else frozenset()
        if turned_off := next((c for c in named if c in off), None):
            raise ValueError(f"{CLIENT_WORDS[turned_off]} is turned off in Kitden.")
        return named

    def _items(targets: list) -> list:
        """The inventory items a request targets; None for one Kitden does not know."""
        return [_item(str(t.get("item"))) for t in targets if isinstance(t, dict)]

    def _known_servers(targets: list) -> list:
        items = _items(targets)
        if not items or any(i is None for i in items):
            raise ValueError("Choose a known server.")
        return items

    def _kitden_command(needed: bool = True) -> str | None:
        """The installed kitden command; refused when it is needed and not installed."""
        command = (setup_command or installed_command)()
        if command is None and needed:
            raise ValueError(INSTALL_FIRST)
        return command

    def remember_catalog(row: dict) -> bool:
        """Keep what a catalog row says of its server: its entry, description and the values it
        requires (catalog_note uses it only while the held entry is that one). True when that
        changed. A note that cannot be written is skipped: it only adds words."""
        entry = row.get("entry")
        if row.get("kind") != "mcp" or not isinstance(entry, dict) or home is None:
            return False
        same = {k: entry[k] for k in ("url", "command", "args") if k in entry}
        fields = [
            {k: f[k] for k in ("field", "name", "label", "prefix") if k in f}
            for f in row.get("setup") or []
        ]
        note = {"entry": same, "description": row.get("description") or "", "fields": fields}
        try:
            return save_catalog_note(home_dir(), short_name(str(row.get("name", ""))), note)
        except OSError:
            return False

    def _online_row(params: dict, kind: str, words: str) -> dict:
        """The online catalog row a request names, of this kind; never in the demo."""
        if stand_ins:
            raise ValueError(stand_ins.NOT_IN_DEMO)
        assert discovery is not None
        row = discovery.get(str(params["discovery"]))
        if row["kind"] != kind:
            raise ValueError(words)
        return row

    def _found_clients() -> set[str]:
        return {c["id"] for c in state.data["clients"] if c["status"] == "found"}

    def _project_by_id(wanted: str) -> dict | None:
        return next((p for p in state.data["projects"] if p["id"] == wanted), None)

    def _project_paths() -> dict[str, str]:
        """The known projects' folders, by id."""
        return {p["id"]: p["path"] for p in state.data["projects"]}

    def _known_paths() -> list[str]:
        return [p.path for p in state.inventory.projects]

    async def _steps_for(action: str, targets: list, params: dict) -> Built:
        """The steps one request makes, from that action's own builder. Raises ValueError with
        the review's words when the builder refuses. Writes nothing."""
        steps: list = []
        left_out = None
        copied = None  # the skill list's rows a skill copy takes, for the review's first line
        align = None  # Add missing: what each client lacks, for the review's checkboxes
        items: list = []  # the definitions a removal, switch, move or update changes
        # A definition kept from the last good read stays as it was until its file reads well.
        named = [t.get("item") for t in targets if isinstance(t, dict)] + [params.get("item")]
        found = [_item(str(i)) for i in named if i]
        kept = next((i for i in found if i is not None and i.stale_at), None)
        if kept is not None:
            raise ValueError(kept_refusal(kept))
        if action == PLUGIN_INSTALL:
            clients = _clients(targets)
            if params.get("discovery"):
                row = _online_row(params, "plugin", "Choose a plugin.")
                assert discovery is not None
                source = await asyncio.to_thread(discovery.plugin, row)
                for client in clients:
                    adapter = adapters.get(client)
                    if adapter is None or client not in ("claude_code", "codex"):
                        raise ValueError("Choose Claude Code or Codex for a plugin.")
                    existing = adapter.marketplace_sources().get(source["name"])
                    if existing is not None and existing != source["source"]:
                        raise ValueError("A marketplace with this name uses another source.")
                    if existing is None:
                        steps += marketplace_steps(adapters, source, [client])
                    steps.append(
                        adapter.plugin_install_step(source["plugin"], _project_param(params))
                    )
            else:
                offer = next(
                    (
                        o
                        for o in catalog(state.inventory, adapters)
                        if o["id"] == params.get("plugin")
                    ),
                    None,
                )
                if offer is None:
                    raise ValueError("This plugin is not in a marketplace on this computer.")
                steps = install_steps(adapters, offer, clients, _project_param(params))
        elif action == SKILL_INSTALL and KIT_ID.fullmatch(str(params.get("discovery") or "")):
            steps, skill = await asyncio.to_thread(_kit_steps, targets, params)
            copied = [skill]
        elif action == SKILL_INSTALL:
            wanted = str(params.get("skill", ""))
            project = _project_param(params)
            found = _found_clients()
            if params.get("discovery"):
                row = _online_row(params, "skill", "Choose a skill.")
                assert discovery is not None
                skill = await asyncio.to_thread(discovery.skill, row, found)
                skill["installed"] = {
                    i.client: "Installed"
                    for i in state.inventory.items
                    if str(i.kind) == "skill"
                    and i.name == skill["name"]
                    and (project is None and str(i.scope) == "user")
                }
            else:
                if wanted.startswith("project/") and project is None:
                    raise ValueError(ONLY_IN_PROJECT)
                listed = (
                    project_skills(state.inventory, adapters, project)
                    if project is not None and wanted.startswith("project/")
                    else skill_catalog(state.inventory, adapters)
                )
                skill = next((s for s in listed if s["id"] == wanted), None)
                if skill is None:
                    raise ValueError("This skill is not on this computer.")
            clients = _clients(targets)
            steps = skill_steps(adapters, skill, clients, found, project)
            copied = [skill]
        elif action == PLUGIN_SKILLS:
            if len(targets) != 1 or not isinstance(targets[0], dict):
                raise ValueError("Choose one client.")
            client = str(targets[0].get("client"))
            plugin_id = str(params.get("plugin"))
            project = _project_param(params)
            listed = skill_catalog(state.inventory, adapters)
            skills = [s for s in listed if s["plugin"] == plugin_id]
            if not skills:
                raise ValueError("This plugin has no skills on this computer.")
            found = _found_clients()
            if project is not None:
                skills = with_project_copies(skills, adapters, found, project)
            steps = plugin_skill_steps(adapters, plugin_id, skills, client, found, project)
            left_out = plugin_skills_left_out(plugin_id, skills, client)
            copied = skills
        elif action == MARKETPLACE_ADD:
            if stand_ins:
                raise ValueError(stand_ins.NOT_IN_DEMO)
            try:
                market = await asyncio.to_thread(read_marketplace, str(params.get("source", "")))
            except LinkError as error:
                raise ValueError(str(error)) from None
            clients = _clients(targets)
            steps = marketplace_steps(adapters, market, clients)
        elif action == SETUP_SERVER:
            command = _kitden_command()
            assert command is not None  # needed, so it was refused above when missing
            steps = setup_server_steps(adapters, _clients(targets), command)
        elif action == SETUP_SERVER_UPDATE:
            items = _items(targets)
            if not items or any(
                i is None or not (is_old_entry(i) or is_moved_entry(i)) for i in items
            ):
                raise ValueError("Choose an old Kitden entry.")
            added = with_entry(state.inventory)
            needs = any(i.client not in added or is_moved_entry(i) for i in items)
            command = _kitden_command() if needs else None
            steps = update_steps(adapters, items, added, command)
        elif action == SETUP_SERVER_ENABLE:
            clients = _clients(targets)
            entries = setup_server_state(state.inventory)
            entry = next((e for e in entries if [e["client"]] == clients), None)
            if entry is None or entry["state"] != "added" or entry["enabled"] is not False:
                raise ValueError("The kitden entry there is not turned off.")
            steps = enable_steps(adapters, clients[0])
        elif action == CLIENT_DISCONNECT:
            clients = _clients(targets)
            steps = disconnect_steps(adapters, state.inventory, clients)
        elif action == GATEWAY_MOVE and params.get("gateway") == KITDEN_GATEWAY:
            items = _known_servers(targets)
            known = _known_paths()
            added = with_entry(state.inventory)
            command = _kitden_command(needed=bool({i.client for i in items} - added))
            # A Codex entry that keeps only some tools on: Kitden needs the whole list.
            wanted = await asyncio.to_thread(tools_to_read, adapters, items, home_dir(), known)
            for name, server in wanted.items():
                tools = await _read_tools(name, server)
                if tools is None:
                    raise ValueError(
                        f"Kitden could not read the tools of {name}; it stays direct for now."
                    )
                save_tools(home_dir(), name, tools)
            # It may ask a remote server whether it signs in, so not on the event loop.
            steps = await asyncio.to_thread(
                local_move_steps,
                adapters,
                items,
                home_dir(),
                known,
                command,
                added_clients=added,
                sign_in=sign_in,
                keychain_run=keychain_run,
                headers=_given_headers(params),
                signed_in=_given_sign_in(params),
            )
        elif action == GATEWAY_ADD:
            # It may ask a remote server whether it signs in, so not on the event loop.
            discovered, fields = None, None
            if params.get("discovery"):
                needs_setup = "This server needs configuration before it can be added."
                row = _online_row(params, "mcp", needs_setup)
                if not row.get("entry"):
                    raise ValueError(needs_setup)
                fields = row.get("setup") or None
                remember_catalog(row)
                discovered = (short_name(row["name"]), configured_entry(row, params))
            steps = await asyncio.to_thread(
                gateway_add_steps,
                adapters,
                state.inventory,
                home_dir(),
                str(params.get("server", "")),
                discovered=discovered,
                sign_in=sign_in,
                keychain_run=keychain_run,
                fields=fields,
                # A catalog row's values come in through configured_entry; a marketplace
                # server's typed token comes here.
                headers=None if discovered else _given_headers(params),
                signed_in=_given_sign_in(params),
            )
        elif action == GATEWAY_RULE:
            steps = rule_steps(home_dir(), params, _project_paths())
        elif action == GATEWAY_RULES:
            steps = rules_steps(home_dir(), params, _project_paths())
        elif action == GATEWAY_STRICT:
            steps = strict_steps(home_dir(), params, load_tools(home_dir()))
        elif action == GATEWAY_REMOVE:
            steps = remove_server_steps(home_dir(), str(params.get("server", "")))
        elif action == GATEWAY_PUT_BACK:
            clients = _clients(targets)
            server = str(params.get("server", ""))
            steps = put_back_steps(adapters, home_dir(), server, clients, keychain_run)
        elif action == GATEWAY_MOVE_OUT:
            clients = _clients(targets)
            if len(clients) != 1:
                raise ValueError("Pick one client to move it into.")
            server = str(params.get("server", ""))
            # The client's entry first: when its file is wrong, no other step is built.
            steps = [
                *put_back_steps(adapters, home_dir(), server, clients, keychain_run),
                *remove_server_steps(home_dir(), server),
            ]
        elif action == GATEWAY_KEYCHAIN:
            steps = keychain_steps(home_dir(), str(params.get("server", "")))
        elif action == GATEWAY_ACCESS:
            value = params.get("value")
            if value is not None and not isinstance(value, str):
                raise ValueError("Enter a valid access value again.")
            # It may ask the server whether a new token works, so not on the event loop.
            steps = await asyncio.to_thread(
                access_steps,
                home_dir(),
                str(params.get("server", "")),
                str(params.get("field", "")),
                str(params.get("name", "")),
                value,
                sign_in=sign_in,
                keychain_run=keychain_run,
            )
        elif action == GATEWAY_SIGN_IN:
            # It asks the server whether the new token works, so not on the event loop.
            steps = await asyncio.to_thread(
                sign_in_steps,
                home_dir(),
                str(params.get("server", "")),
                _given_sign_in(params),
                sign_in=sign_in,
                keychain_run=keychain_run,
            )
        elif action == SKILL_RULE:
            steps = skill_rule_steps(adapters, state.inventory, home_dir(), targets, params)
        elif action == SKILL_LIMIT:
            steps = skill_limit_steps(adapters, targets, params)
        elif action == MCP_ADD:
            item = _item(str(params.get("item", "")))
            if item is None:
                raise ValueError("Choose a known server.")
            clients = _clients(targets)
            steps = add_server_steps(adapters, item, clients)
        elif action == PROJECT_ALIGN:
            folder = _project_param(params)  # None: All projects, plugins and skills only
            found = _found_clients()
            wanted = params.get("chosen")
            chosen = [str(k) for k in wanted] if isinstance(wanted, list) else None
            pair = set(_clients(targets)) if targets else None
            if pair is not None and (len(targets) != 2 or not chosen):
                raise ValueError("Choose two clients and at least one item.")
            steps, align = await asyncio.to_thread(
                align_steps, state.inventory, adapters, folder, found, chosen, pair
            )
            if not steps:
                return Built(steps=[], align=align)
            copied = skill_catalog(state.inventory, adapters)
        elif action == SKILL_REMOVE:
            items = _items(targets)
            if len(items) != 1 or items[0] is None:
                raise ValueError("Choose one known item.")
            readers = skill_readers(state.inventory, items[0])
            keeps = skill_keepers(state.inventory, items[0], readers)
            steps = skill_remove_steps(adapters, items[0], readers, keeps)
        elif action in (SKILL_LINK, SKILL_UNLINK):
            items = _items(targets)
            if len(items) != 1 or items[0] is None:
                raise ValueError("Choose one known item.")
            steps = worktree_steps(adapters, items[0], str(action))
        elif action in (REMOVE_DIRECT, PLUGIN_ENABLE, PLUGIN_DISABLE, PLUGIN_REMOVE):
            items = _items(targets)
            # A direct entry may go from several clients at once; a plugin is one item.
            one = len(items) == 1 or action == REMOVE_DIRECT
            if not items or any(i is None for i in items) or not one:
                raise ValueError("Choose one known item.")
            if action == REMOVE_DIRECT:
                steps = [s for item in items for s in remove_steps(adapters, item)]
            elif action == PLUGIN_REMOVE:
                steps = remove_plugin_steps(adapters, items[0])
            else:
                steps = plugin_steps(adapters, items[0], action == PLUGIN_ENABLE)
        else:
            raise ValueError("This action is not offered.")
        # No step into a file Kitden could not read, also for a place chosen after the add opened.
        broken = {p.path for p in state.inventory.problems if p.path}
        stuck = next((s.edit.path for s in steps if s.edit and s.edit.path in broken), None)
        if stuck:
            raise ValueError(unread_refusal(str(action), stuck))
        if problem := places_problem(adapters, _found_clients(), steps):
            raise ValueError(problem)
        return Built(steps, items, left_out, copied, align)

    def _kit_place_now(targets: list, params: dict):
        """A Kit add's record and place as they are now, or ValueError with why it cannot go
        ahead: one project, the record's own, never all projects; the record's client alone; the
        checked copy unchanged; the place free, as resolve checked it."""
        assert discovery is not None  # a record exists only with a home folder
        project = _project_param(params)
        if project is None:
            raise ValueError("Choose a project.")
        clients = list(dict.fromkeys(_clients(targets)))
        if len(clients) != 1:
            raise ValueError("Choose one client.")
        record = discovery.kit_record(str(params["discovery"]), clients[0], project)
        if record is None:
            raise ValueError(KIT_AGAIN)
        if record.files:  # a skill a Kit file carries: no public row stands in for it
            kit, packed = Kit(()), {record.name: record.digest}
        else:
            kit, packed = (
                Kit((KitSkill(record.name, record.repo, record.commit, record.path),)),
                None,
            )
        changes = list(change_engine().changes.values())
        scope = local_scope(
            state.inventory, discovery, changes, project, record.client, kit, adapters, packed
        )
        problem = scope.unavailable or target_problem(scope, record.name, record.name)
        if problem is not None:
            raise ValueError(problem)
        return record, project, scope

    def _kit_steps(targets: list, params: dict) -> tuple[list[Step], dict]:
        """A Kit skill's add, bound by its record (Discovery.kit_record), not by what the page
        sends (_kit_place_now). The engine refuses a copy whose files are not the checked ones,
        at preview and before Apply; _kit_apply_problem checks the place again before Apply."""
        assert discovery is not None
        record, project, _ = _kit_place_now(targets, params)
        try:
            folder = discovery.kit_copy(record)
        except (OSError, CopyRefusedError):  # never a path in the answer
            raise ValueError(KIT_AGAIN) from None
        skill = {
            **read_skill(folder),
            "name": record.name,
            "path": str(folder),
            "installed": {},
            "routes": {record.client: "ready"},
            "id": record.id,
            "commit": record.commit,
        }
        steps = skill_steps(adapters, skill, [record.client], _found_clients(), project)
        for step in steps:
            if step.copy is not None:
                step.copy.content_hash = record.digest  # the files resolve checked
        return steps, skill

    def _kit_adds(change: Change) -> list[dict]:
        """The Kit adds among a change's kept requests: the one test an Apply makes."""
        bodies = change.request if isinstance(change.request, list) else []
        return [
            b
            for b in bodies
            if isinstance(b, dict)
            and b.get("action") == SKILL_INSTALL
            and isinstance(b.get("params"), dict)
            and KIT_ID.fullmatch(str(b["params"].get("discovery") or ""))
        ]

    def _kit_apply_problem(change: Change, adds: list[dict]) -> str | None:
        """Why a Kit add's place is no longer the one its preview showed, else None: the record
        and the place are checked again (_kit_place_now), the folder it goes to now must be the
        one the previewed step writes to (by real path; the skill's own folder is not there
        yet, so its parent and its name), and the clients that read the folder must be the ones
        the preview named."""
        for body in adds:
            key = str(body["params"]["discovery"])
            given = body.get("targets")
            targets = given if isinstance(given, list) else []
            try:
                record, _, scope = _kit_place_now(targets, body["params"])
            except ValueError as error:
                return str(error)
            copies = [
                s.copy
                for s in change.steps
                if s.copy is not None and Path(s.copy.source).parent.name == key
            ]
            # The engine saved each target's real path at preview (_preview_copies). Its folder
            # as saved, that folder's real path now and the real path of today's place must be
            # one and the same string.
            place = os.path.realpath(str(scope.target))
            for c in copies:
                saved = str(Path(c.target).parent)
                if Path(c.target).name != record.name or not (
                    saved == os.path.realpath(saved) == place
                ):
                    return KIT_PLACE
            if not copies or any(sorted(c.readers) != sorted(scope.readers) for c in copies):
                return KIT_READERS
        return None

    def _picked(body: dict) -> str | None:
        """The folder of the project picked at the top of the page, if any."""
        return _project_paths().get(str(body.get("picked") or ""))

    def _review(change: Change, built: Built, picked: str | None) -> dict:
        """The review's words for a previewed change: what each client shows after it and what
        Undo cannot bring back. Also marks the clients a plugin step reaches and sets where the
        steps go (`change.target`)."""
        # Only an added or removed plugin reaches Cursor through Claude Code.
        plugins = (PLUGIN_INSTALL, PLUGIN_REMOVE, PROJECT_ALIGN)
        imports = change.action in plugins and _cursor_imports()
        switches = (PLUGIN_REMOVE, PLUGIN_ENABLE, PLUGIN_DISABLE)
        switched = built.items[0] if change.action in switches else None
        mark_reach(change, state.inventory, switched, imports)
        after = after_words(
            change,
            state.inventory,
            cursor_imports=imports,
            skills=built.copied,
            home=home,
            claude=user_folder(adapters, home) if home is not None else None,
        )
        # A server a Mac app runs may come back: a note, never a refusal.
        after += app_notes(change.action, built.items)
        after += link_notes(change)
        # The review's first sentence: where the steps go (also for the project picked at the
        # top, which may have its own definition of what changes), and what Undo cannot bring
        # back.
        change.target = change_target(change, _known_paths(), state.inventory, picked, built.items)
        words = {"after": after, "undo_note": undo_note(change)}
        if built.left_out is not None:
            words["left_out"] = built.left_out
        if built.align is not None:
            words["align"] = built.align
        return words

    def _with_changes(handler: Callable) -> Callable:
        """A route that changes or reads the setup's changes: none without a home folder (the
        engine is built only with one)."""

        async def endpoint(request: Request) -> JSONResponse:
            if engine is None:
                return _error("Changes are not available.", 404)
            return await handler(request)

        return endpoint

    async def preview(request: Request) -> JSONResponse:
        body = await _body(request)
        action = body.get("action") or ""
        targets = body.get("targets")
        if not isinstance(targets, list):
            targets = []
        params = body.get("params")
        if not isinstance(params, dict):
            params = {}
        try:
            await _fresh([action])
            built = await _steps_for(action, targets, params)
            if action == PROJECT_ALIGN and not built.steps:
                # Every add would make a duplicate, so none is chosen: the list only, with no
                # change to apply.
                listing = {"action": action, "steps": [], "after": [], "align": built.align}
                return JSONResponse(listing)
            change = await asyncio.to_thread(change_engine().preview, str(action), built.steps)
        except ValueError as error:  # includes ChangeRefusedError
            return _error(refusal_words(error), 422)
        # Kept for Redo…, as a tray row would send it (`picked`: the project it was asked in).
        picked = body.get("picked") if isinstance(body.get("picked"), str) else None
        asked = {"kind": str(action), "targets": targets, "params": params, "picked": picked}
        change.request = kept_request([asked])
        events.publish("change_state")
        words = _review(change, built, _picked(body))
        return JSONResponse({**change_dict(change), **words})

    async def _fresh(kinds: list) -> None:
        """A change that removes a skill's folder reads the disk again first: a folder moved out
        (as Finder's Move to Trash does) is not a change the watcher sees, so the last scan may
        still list it, and the preview would count a copy that is gone."""
        if SKILL_REMOVE in kinds:
            await state.rescan()

    def _needs(request: dict, made: Built) -> frozenset[str]:
        """The Kitden gateway servers a tray row needs held after Apply: the ones a move into
        it takes in (one it holds already gets no server step of its own)."""
        if request["kind"] != GATEWAY_MOVE or request["params"].get("gateway") != KITDEN_GATEWAY:
            return frozenset()
        return frozenset(item.name for item in made.items)

    async def _with_kept_sign_in(request: dict) -> Built:
        """A request's steps. A server that needs sign-in, when this page already signed in to
        its address (the row was taken out and came back), uses that sign-in; one that no
        longer works is dropped, so the row asks for a new one."""
        params = request["params"]
        try:
            return await _steps_for(request["kind"], request["targets"], params)
        except NeedsAccess as error:
            signs_in = error.kind == "sign-in" or error.own_app
            kept = signins.kept(error.url) if signs_in and error.url else None
            if kept is None or "sign_in" in params or stand_ins:
                raise
            try:
                return await _steps_for(
                    request["kind"], request["targets"], {**params, "sign_in": kept.id}
                )
            except NeedsAccess:
                kept.state = "failed"
                raise error from None

    async def _batch(
        requests: list[dict], keep: bool = True
    ) -> tuple[Change | None, list[Built], list[list[int]]]:
        """Build each request, refuse a clash, join the steps in tray order and preview them as
        one change; without `keep` the engine only checks them, and there is no change. Raises
        _RowRefused with the words and the row they come from."""
        assert engine is not None
        built = []
        added: set[str] = set()  # the server names the add rows before this one bring
        for request in requests:
            if request["kind"] == GATEWAY_ADD:
                # Two plugins may offer one name; the gateway holds one server per name.
                name = str(request["params"].get("server", "")).partition("/")[2]
                if name in added:
                    raise _RowRefused(f"{name} waits in preview already.", request["id"])
                added.add(name)
            try:
                made = await _with_kept_sign_in(request)
            except NeedsAccess as error:
                needs = error.answer()
                if stand_ins:  # the demo signs in to nothing
                    needs.pop("own_app", None)
                elif (error.kind == "sign-in" or error.own_app) and error.url:
                    needs["sign_in"] = signins.offer(error.url, error.server)
                    needs["redirect"] = own_redirect
                raise _RowRefused(str(error), request["id"], needs) from None
            except ValueError as error:
                raise _RowRefused(refusal_words(error), request["id"]) from None
            if not made.steps:
                raise _RowRefused("Nothing to change.", request["id"])
            built.append(made)
        parts = [
            Part(r["id"], r["title"], m.steps, _needs(r, m))
            for r, m in zip(requests, built, strict=True)
        ]
        clash = first_clash(parts)
        if clash is not None:
            raise _RowRefused(*clash)
        steps, maps = combine(parts)
        action = requests[0]["kind"] if len(requests) == 1 else BATCH
        try:
            if not keep:
                await asyncio.to_thread(engine.check, steps)
                return None, built, maps
            change = await asyncio.to_thread(engine.preview, action, steps)
        except ValueError as error:  # includes ChangeRefusedError
            raise _RowRefused(refusal_words(error), None) from None
        return change, built, maps

    async def batch_check(request: Request) -> JSONResponse:
        """Whether the last request can join the ones before it in the preview tray: the same
        checks as `batch_preview`, with nothing kept. A refusal is an answer, not an error:
        {"ok": False, "reason", "row"}, `row` being the request that cannot join."""
        requests: list[dict] = []
        try:
            requests = requests_in(await _body(request))
            await _batch(requests, keep=False)
        except ValueError as error:
            return _error(str(error), 422)
        except _RowRefused as refused:
            row = refused.row or requests[-1]["id"]
            answer = {"ok": False, "reason": refused.reason, "row": row}
            return JSONResponse({**answer, **refused.needed()})
        return JSONResponse({"ok": True})

    async def batch_preview(request: Request) -> JSONResponse:
        """The preview tray as one change (changes/batch.py): each request's own builder, the
        steps joined in tray order. Apply, Undo and Cancel are the change's own verbs. A
        refusal names the row it comes from (`row`), or none when the engine refuses."""
        body = await _body(request)
        try:
            requests = requests_in(body)
        except ValueError as error:
            return _error(str(error), 422)
        try:
            await _fresh([r["kind"] for r in requests])
            change, built, maps = await _batch(requests)
        except _RowRefused as refused:
            answer = {"detail": refused.reason, "row": refused.row, **refused.needed()}
            return JSONResponse(answer, status_code=422)
        assert change is not None
        picked = _picked(body)
        rows, answers = [], []
        for asked, made, row_steps in zip(requests, built, maps, strict=True):
            row = {k: asked[k] for k in ("id", "kind", "title", "detail")}
            row.update(project=None, steps=row_steps)
            part = part_of(change, row)
            # A row keeps the project it was asked in; the body's is for rows with none.
            words = _review(part, made, _picked(asked) if asked["picked"] else picked)
            assert part.target is not None  # _review set it
            if part.target["scope"] == "project":
                row["project"] = part.target["project"]
            rows.append(row)
            answers.append({**row, "target": part.target, **words})
        # The record keeps the rows and the request with secrets hidden, as the log does.
        change.rows = hidden(rows)
        change.request = kept_request(requests)
        items = [i for made in built for i in made.items]
        change.target = change_target(change, _known_paths(), state.inventory, picked, items)
        events.publish("change_state")
        notes = list(dict.fromkeys(a["undo_note"] for a in answers if a["undo_note"]))
        answer = {**change_dict(change), "rows": answers, "undo_note": " ".join(notes) or None}
        return JSONResponse(answer)

    async def change_action(request: Request) -> JSONResponse:
        change_id = request.path_params["change_id"]
        verb = request.path_params["verb"]
        if update.state == "running" or update.handed_over:  # the update holds write_lock
            return _error("Kitden is updating. Try again in a moment.", 409)
        if change_id not in change_engine().changes:
            return _error("Unknown change.", 404)
        method = {
            "apply": change_engine().apply,
            "cancel": change_engine().cancel,
            "undo": change_engine().undo,
        }.get(verb)
        if method is None:
            return _error("Unknown action.", 404)
        if verb in ("apply", "undo"):
            # A client that is off is not read and its commands are not run, so its changes
            # wait: an Undo, and a preview made before the client was turned off.
            off = off_clients(home_dir())
            held = [s.client for s in change_engine().changes[change_id].steps if s.client in off]
            if held:
                names = join_words([CLIENT_WORDS[c] for c in dict.fromkeys(held)])
                return _error(f"Turn {names} on to {verb} this.", 422)
        # The tray sends the titles it shows now; the rows keep them (changes/batch.py).
        titles = (await _body(request)).get("titles") if verb == "apply" else None
        loop = asyncio.get_running_loop()
        # A tray change names the row of each step (`row`); a row is done only once the whole
        # change is verified.
        rows = step_rows(change_engine().changes[change_id].rows or [])

        def progress(change_id: str, done: int, total: int, step: int | None) -> None:
            # The engine works in a thread; the open pages hear it on the event loop.
            data = {
                "id": change_id,
                "done": done,
                "total": total,
                "row": rows.get(step) if step is not None else None,
            }
            loop.call_soon_threadsafe(events.publish, "change_progress", data)

        async with write_lock:
            # A Kit add's place is checked again right before Apply, on a fresh read of the
            # setup and under the lock, so no other change lands between the check and the
            # copy: the draft stays, nothing is written.
            change = change_engine().changes[change_id]
            adds = _kit_adds(change) if verb == "apply" else []
            if adds and change.state is ChangeState.PREVIEWED:
                await state.rescan()
                problem = await asyncio.to_thread(_kit_apply_problem, change, adds)
                if problem is not None:
                    return _error(problem, 409)
            if verb == "apply" and change.state is ChangeState.PREVIEWED:
                # So is the place of every other add into a project.
                problem = await asyncio.to_thread(
                    places_problem, adapters, _found_clients(), change.steps, saved=True
                )
                if problem is not None:
                    return _error(problem, 409)
            if verb == "apply":
                retitle(change, titles)
            change_engine().on_progress = progress
            try:
                change = await asyncio.to_thread(method, change_id)
            except ChangeRefusedError as error:
                return _error(str(error), 422)
            except ValueError as error:
                return _error(str(error), 409)
            finally:
                change_engine().on_progress = lambda change_id, done, total, step: None
            if verb != "cancel":
                await state.rescan()
        if verb == "apply" and change.state is ChangeState.VERIFIED:
            # Servers just moved or added into the Kitden gateway, or signed in again: Details
            # shows their tools soon (and a sign-in that ended says so no more). In a tray
            # change, only those rows brought servers in.
            brings = (GATEWAY_MOVE, GATEWAY_ADD, GATEWAY_SIGN_IN)
            if change.rows:
                moves = [part_of(change, r) for r in change.rows if r["kind"] in brings]
            else:
                moves = [change] if change.action in brings else []
            moved = [name for move in moves for name in moved_in(move)]
            if moved:
                refresh_later(moved)
            # New access or a sign-in for a server that turned down a call: the next call says
            # if it works. A server the gateway no longer holds loses its note too.
            fresh = (GATEWAY_ACCESS, GATEWAY_SIGN_IN)
            changed = [change] if change.action in fresh else []
            if change.rows:
                changed = [part_of(change, r) for r in change.rows if r["kind"] in fresh]
            names = {step.name for part in changed for step in part.steps}
            held_now = load_settings(home_dir())["servers"]
            names |= {name for name in load_refused(home_dir()) if name not in held_now}
            for name in names:
                # A note that cannot be cleared stays until the server answers a call again.
                with contextlib.suppress(OSError):
                    await asyncio.to_thread(mark_refused, home_dir(), name, False)
        events.publish("change_state")
        return JSONResponse(change_dict(change), status_code=STATUS.get(change.state, 200))

    async def change_view(request: Request) -> JSONResponse:
        """One change as it stands now, so the page can check an Apply whose answer was lost.
        `stale`: a previewed change whose files changed since, which Apply would stop; an open
        review asks after each rescan. A file Kitden cannot read now counts as changed."""
        change_id = request.path_params["change_id"]
        if change_id in change_engine().changes:
            try:
                stale = await asyncio.to_thread(change_engine().stale_reason, change_id) is not None
            except OSError:
                stale = True
            return JSONResponse({**change_dict(change_engine().changes[change_id]), "stale": stale})
        logged = next(
            (e for e in change_engine().store.entries() if e.get("id") == change_id), None
        )
        if logged is None:
            return _error("Unknown change.", 404)
        return JSONResponse(logged)

    async def changes(request: Request) -> JSONResponse:
        """The Changes page: one entry per change, newest first (views/changes_view.py). A log
        line from before Kitden kept requests reads as before, with no Redo…."""
        if engine is None:
            return JSONResponse([])
        return JSONResponse(change_entries(engine.store.entries(), engine, state.inventory))

    async def change_chat(request: Request) -> JSONResponse:
        """Check a new chat (plan F): one later chat, picked by its id, for a verified change that
        changes a skill list. Read only: it never applies, undoes or writes anything. Each field
        once, ids only; nothing of the request goes into an answer or a log."""
        try:
            project = _project(request)
        except _UnknownProject:
            return _error("Unknown project.", 404)
        return await asyncio.to_thread(_change_chat, request, project)

    def _change_chat(request: Request, project: dict | None) -> JSONResponse:
        params = request.query_params
        given = [params.getlist(k) for k in ("client", "project", "chat")]
        if project is None or any(len(v) != 1 or not v[0] for v in given):
            return _error(COMPARE_REFUSED, 422)
        client, _, chat = (v[0] for v in given)
        if client not in CLIENTS or not chat_id_ok(chat):
            return _error(COMPARE_REFUSED, 422)
        changes = change_engine()
        change_id = request.path_params["change_id"]
        log = changes.store.entries()  # newest line first
        record = changes.changes.get(change_id)
        lines = [line for line in log if line.get("id") == change_id]
        if record is None and not lines:
            return _error("Unknown change.", 404)
        # Read now: an Undo since the page offered the check means the change is not in place.
        now = str(record.state) if record is not None else lines[0].get("state")
        if now != str(ChangeState.VERIFIED):
            return _error(CHECK_NOT_IN_PLACE, 409)
        offer = chat_check_of(change_id, log, changes, state.inventory)["chat_check"]
        if offer is None:
            return _error(CHECK_NOT_OFFERED, 409)
        if not reads_chats(client):  # Cursor: its chats are never read, whatever the change
            return _error(PAIR_NOT_READ, 409)
        if client not in offer["clients"]:
            return _error(CHECK_OTHER_CLIENT, 409)
        if offer["project"] is not None and offer["project"] != project["id"]:
            return _error(CHECK_OTHER_PROJECT, 409)
        if offer["not_in"] == project["id"]:
            return _error(CHECK_NOT_THIS_PROJECT, 409)
        assert home is not None  # the change engine is built only with a home folder
        assert record is not None  # an offer comes only from a record
        codex_home = getattr(adapters.get("codex"), "codex_home", None) or home / ".codex"
        found = check_chat(
            state.inventory,
            home,
            codex_home,
            user_folder(adapters, home),
            client,
            project["path"],
            chat,
            offer["since"],
            # Only the steps this client reads: another client's rows are not its chats'.
            chat_reach(record)[client],
        )
        if isinstance(found, Unavailable):
            return _error(found.reason, 409)
        return JSONResponse(asdict(found))

    async def restarts(request: Request) -> JSONResponse:
        """The clients that still run from before an Apply that asked for a restart (one `ps`
        a call). The sample page has no real change to restart for."""
        if engine is None or demo:
            return JSONResponse([])
        starts = await asyncio.to_thread(processes)
        on = clients_on(home_dir())  # a client that is off gets no strip
        strips = pending_restarts(engine.store.entries(), starts)
        return JSONResponse([s for s in strips if s["client"] in on])

    def _inherits() -> dict:
        """Whether Cursor loads Claude Code's plugins and the skills in its folder."""
        return {
            "plugin": _cursor_imports(),
            "skill": "cursor" in folder_readers("claude_code", adapters, set(_found_clients())),
        }

    async def market_server_list(request: Request) -> JSONResponse:
        """The MCP servers that marketplace plugins on this computer bring, for the Add panel,
        each with why the gateway cannot take it (if so). No address and no command."""
        held = set(load_settings(home)["servers"]) if home is not None else set()
        rows = await asyncio.to_thread(market_servers, state.inventory, adapters, held)
        return JSONResponse({"servers": rows})

    async def library_offer_list(request: Request) -> JSONResponse:
        """The plugins and skills the marketplaces on this computer offer, for the Library's add
        panel, each with the clients that can add it. No paths."""
        rows = await asyncio.to_thread(library_offers, state.inventory, adapters)
        return JSONResponse({"offers": rows})

    async def discovery_sources(request: Request) -> JSONResponse:
        if discovery is None:
            return _error("Open Kitden on a setup first.", 400)
        if request.method == "GET":
            return JSONResponse({"sources": discovery.sources(), "offline": bool(stand_ins)})
        try:
            body = await _body(request)
            sources = discovery.change_source(
                str(body.get("operation", "add")),
                str(body.get("source", "")),
                str(body.get("previous", "")),
            )
            return JSONResponse({"sources": sources})
        except (ValueError, TypeError) as error:
            return _error(str(error), 400)

    async def discovery_details(request: Request) -> JSONResponse:
        if discovery is None or stand_ins:
            return _error("Online sources are unavailable in the offline demo.", 400)
        try:
            body = await _body(request)
            row = await asyncio.to_thread(discovery.details, str(body.get("id", "")))
            return JSONResponse(row)
        except (ValueError, OSError, KeyError, TypeError) as error:
            return _error(
                str(error)
                if isinstance(error, ValueError)
                else "Could not read this item. Search again.",
                400,
            )

    async def discovery_search(request: Request) -> JSONResponse:
        if discovery is None or stand_ins:
            return _error("Online sources are unavailable in the offline demo.", 400)
        try:
            body = await _body(request)
            kind = str(body.get("kind", "all"))
            if kind not in ("all", "skill", "plugin", "mcp"):
                raise ValueError("Choose skills, plugins or MCP servers.")

            offset = body.get("offset", 0)
            if not isinstance(offset, int) or offset < 0:
                raise ValueError("Choose a page of results.")

            order = body.get("order", "default")
            if order not in ("default", "name"):
                raise ValueError("Choose default or name ordering.")

            found = await asyncio.to_thread(
                discovery.search,
                str(body.get("source", "")),
                str(body.get("query", "")),
                kind,
                offset,
                order=order,
            )

            rows = found["results"]
            held = load_settings(home_dir())["servers"]
            learned = False
            for row in rows:
                item_kind = "mcp_server" if row["kind"] == "mcp" else row["kind"]
                row["held"] = row["kind"] == "mcp" and short_name(row["name"]) in held
                full = discovery.results.get(row["id"]) or {}
                if row["held"] and same_entry(full.get("entry"), held[short_name(row["name"])]):
                    # The catalog may say more of it now (a description, a key it requires).
                    learned |= remember_catalog(full)
                row["installed"] = sorted(
                    {
                        i.client
                        for i in state.inventory.items
                        if str(i.kind) == item_kind and i.name == row["name"]
                    }
                )
            if learned:
                events.publish("gateway_tools")  # the map shows what it needs now
            # The clients an add can go to: the Desktop Code tab takes none of its own.
            clients = found_columns(state.inventory)
            answer = {"results": rows, "total": found["total"], "clients": clients}
            if "failed" in found:
                answer["failed"] = found["failed"]
            return JSONResponse(answer)
        except ValueError as error:
            return _error(str(error), 400)
        except (OSError, KeyError, TypeError):
            return _error(
                "Could not read this source. Try again; GitHub may have reached its limit.", 400
            )

    # Kits: a short list of public references to share, a comparison of one with this computer,
    # and a check of the public sources of the rows picked to add. Read only: no route changes a
    # client or keeps the file, its values or the result; an add is an ordinary skill.install
    # (_kit_steps). Export goes online only for a public copy the sender picked and agreed to
    # download; resolve only for the rows picked, on that request. Never in the demo.

    async def _kit_request(request: Request, limit: int, fields: set[str]):
        """The request's fields, or the answer that refuses it."""
        kind = request.headers.get("content-type", "").split(";")[0].strip().lower()
        if kind != "application/json":
            return _error("Send JSON.", 415)
        body = await bounded_body(request, limit)
        if body is None:
            return _error("The request is too large.", 413)
        given = strict_object(body, fields)
        if given is None:
            return _error("The request is not valid.", 400)
        return given

    def _scan_facts(inventory: Inventory) -> dict:
        """Why an answer made from `inventory` may be of an older setup: a rescan runs, or one
        ended since, or the last one failed. Each is said only when it is so."""
        facts = {}
        if state.rescanning or state.inventory is not inventory:
            facts["rescanning"] = True
        if state.failed_at is not None:
            facts["scan_failed"] = True
        return facts

    def _kit_place(given: dict, inventory: Inventory):
        """The chosen project's folder and client in `inventory`, or the answer that refuses
        them. One real project, never all projects; a client that is on and found, which is not
        read here."""
        project, client = given.get("project"), given.get("client")
        if not isinstance(project, str) or not project:
            return _error("Choose a project.", 400)
        if not isinstance(client, str) or client not in CLIENTS:
            return _error("Choose Claude Code, Codex or Cursor.", 400)
        known = next((p for p in inventory.projects if p.id == project), None)
        path = known.path if known else ""
        # The client first: a project known only to a client that is off is not listed.
        problem = place_problem(inventory, path, client)
        if known is None and problem in (None, UNKNOWN_PLACE):
            return _error("Unknown project.", 404)
        if problem is not None:
            return _error(problem, 409)
        return path, client

    def _ids(value: object, pattern: re.Pattern) -> TypeGuard[list[str]]:
        return isinstance(value, list) and all(
            isinstance(v, str) and pattern.fullmatch(v) for v in value
        )

    async def kit_export(request: Request) -> JSONResponse:
        fields = {"project", "client", "items", "chosen", "download", "with_files", "name"}
        given = await _kit_request(request, KIT_EXPORT_BODY, fields | {"base", "keep", "as_files"})
        if isinstance(given, JSONResponse):
            return given
        inventory = state.inventory
        items, chosen = given.get("items"), given.get("chosen", {})
        download = given.get("download", False)
        # `name` goes in the file only when the file holds files.
        with_files, name = given.get("with_files", False), given.get("name", "")
        as_files = given.get("as_files", [])  # the skills to send as files, whatever `with_files`
        # `keep`: the rows of `base`, an earlier Kit's text, that stay as they are there.
        base, keep = given.get("base"), given.get("keep", [])
        if ("base" in given or "keep" in given) and (
            not isinstance(base, str)
            or not isinstance(keep, list)
            or not keep
            or any(type(n) is not int or n < 1 for n in keep)  # a boolean is an int too
            or len(set(keep)) != len(keep)
        ):
            return _error("The request is not valid.", 400)
        if not _ids(items, ITEM_ID) or not 1 <= len(items) + len(keep) <= KIT_MAX_ITEMS:
            return _error(f"Choose 1 to {KIT_MAX_ITEMS} items to share.", 400)
        if (
            not isinstance(chosen, dict)
            or not _ids(list(chosen.values()), CATALOG_ID)
            or not set(chosen) <= set(items)
            or not isinstance(download, bool)
            or not isinstance(with_files, bool)
            or not _ids(as_files, ITEM_ID)
            or not set(as_files) <= set(items)
            or not isinstance(name, str)
            or (name != "" and name_problem(name) is not None)
        ):
            return _error("The request is not valid.", 400)
        place = _kit_place(given, inventory)
        if isinstance(place, JSONResponse):
            return place
        kept: list[tuple[Row, dict]] = []  # each kept row, and how the page keeps it
        if base is not None:
            try:
                doc = await asyncio.to_thread(read_kit_document, base)
            except KitError as error:
                return _error(str(error), 422)
            if max(keep) > doc.rows():
                return _error("The request is not valid.", 400)
            shown = await asyncio.to_thread(rows_answer, doc)
            kept = [
                (row, said)
                for row, said in zip(rows_of(doc), shown, strict=True)
                if said["row"] in keep
            ]
        assert discovery is not None  # the place is known only with a home folder
        fetch = discovery.checkout if download and not stand_ins else None
        try:
            found = await asyncio.to_thread(
                share_candidates,
                inventory,
                adapters,
                discovery,
                list(change_engine().changes.values()),
                *place,
                items,
                chosen,
                fetch,
                files=with_files,
                name=name,
                kept=[row for row, _ in kept],
                as_files=as_files,
            )
        except ValueError as error:  # the place went away meanwhile: a fixed text
            return _error(str(error), 409)
        # A download is offered once: after a yes, a copy still not found is not offered again.
        # `pick`: a catalog result the sender picks can answer the reason. Neither in the demo.
        # `unknown`: Kitden has no source for the item (the page adds words of its own to this one).
        excluded = [
            {
                "item": e.item,
                "reason": e.reason,
                "download": e.reason == NOT_DOWNLOADED and not stand_ins and fetch is None,
                "pick": e.reason in PICKABLE and not stand_ins,
                "unknown": e.reason == NO_REFERENCE,
            }
            for e in found.excluded
        ]
        scans = _scan_facts(inventory)
        if found.text is None:
            none = "None of these items can be shared."
            answer: dict = {
                "detail": FILES_TOO_LARGE if kept else none,  # kept rows alone past a limit
                "kept": [{**said, "at": None} for _, said in kept],
                "excluded": excluded,
                **scans,
            }
            return JSONResponse(answer, status_code=422)
        written = await asyncio.to_thread(read_kit_document, found.text)
        at = {identity(row): n for n, row in enumerate(rows_of(written), 1)}  # in the new text
        answer = {
            "kit": found.text,
            "shared": [
                {"item": c.item, "label": c.label, "at": at[identity(c.ref)]}
                for c in found.candidates
            ],
            "excluded": excluded,
            "kept": [{**said, "at": at[identity(row)]} for row, said in kept],
            "packed": [  # the exact texts that would leave this computer
                {
                    "item": p.item,
                    "files": [
                        {"path": f.path, "size": f.size, "text": f.text} for f in p.skill.files
                    ],
                    "at": at[identity(p.skill)],
                }
                for p in found.packed
            ],
            "package": written.package,
            **scans,
        }
        return JSONResponse(answer)

    # Share link, Update, Load from GitHub, Delete and the list of the Kits you shared, through the
    # person's own gh. A malformed request is refused before any gh run, and what may be sent, read
    # or written is checked in kit_link, also for a document made by hand. One at a time; the worker
    # goes on, and holds its lock, when the page goes away. Never in the demo.
    async def _with_gh(work: Callable[[], dict], unknown: Refused) -> JSONResponse:
        """What `work` answers, in a thread. `unknown` stands for an error nobody thought of."""
        if stand_ins or home is None:
            return _error(KIT_OFFLINE, 409)
        try:
            return JSONResponse(await asyncio.to_thread(work))
        except Refused as refused:
            return refused_answer(refused)
        except Exception:  # noqa: BLE001 - never the error's text
            return refused_answer(unknown)

    async def kit_link(request: Request) -> JSONResponse:
        given = await _kit_request(request, KIT_BODY, {"text", "name", "account"})
        if isinstance(given, JSONResponse):
            return given
        text, name, account = given.get("text"), given.get("name"), given.get("account")
        if (
            not isinstance(text, str)
            or not isinstance(name, str)
            or ("account" in given and not _is_account(account))
        ):
            return _error("The request is not valid.", 400)

        def work() -> dict:
            return saved_answer(share_kit(text, name, account, home_dir(), find, get_link), text)

        return await _with_gh(work, Refused("unsure", GH_UNSURE))

    async def kit_mine(request: Request) -> JSONResponse:
        given = await _kit_request(request, LINK_BODY, {"page", "account"})
        if isinstance(given, JSONResponse):
            return given
        page, account = given.get("page"), given.get("account")
        if (
            type(page) is not int  # a boolean is an int too
            or page < 1
            or ((page > 1 or "account" in given) and not _is_account(account))
        ):
            return _error("The request is not valid.", 400)

        def work() -> dict:
            return asdict(my_kits(page, account, home_dir(), find))

        return await _with_gh(work, Refused("no_answer", GH_NO_ANSWER))

    async def kit_open(request: Request) -> JSONResponse:
        given = await _kit_request(request, LINK_BODY, {"id", "account"})
        if isinstance(given, JSONResponse):
            return given
        gist, account = given.get("id"), given.get("account")
        if not _is(gist, GIST_ID) or ("account" in given and not _is_account(account)):
            return _error("The request is not valid.", 400)

        def work() -> dict:
            saved, text = open_kit(gist, account, home_dir(), find, get_link)
            return {**saved_answer(saved, text), "text": text}

        return await _with_gh(work, Refused("no_answer", GH_NO_ANSWER))

    async def kit_update(request: Request) -> JSONResponse:
        fields = {"account", "id", "revision", "description", "text", "name"}
        given = await _kit_request(request, KIT_BODY, fields)
        if isinstance(given, JSONResponse):
            return given
        held, text, name = _held(given), given.get("text"), given.get("name")
        if held is None or not isinstance(text, str) or not isinstance(name, str):
            return _error("The request is not valid.", 400)

        def work() -> dict:
            return saved_answer(update_kit(held, text, name, home_dir(), find, get_link), text)

        return await _with_gh(work, Refused("unsure", UPDATE_UNSURE))

    async def kit_delete(request: Request) -> JSONResponse:
        fields = {"account", "id", "revision", "description"}
        given = await _kit_request(request, KIT_BODY, fields)
        if isinstance(given, JSONResponse):
            return given
        held = _held(given)
        if held is None:
            return _error("The request is not valid.", 400)

        def work() -> dict:
            delete_kit(held, home_dir(), find, get_link)
            return {"deleted": True}

        return await _with_gh(work, Refused("unsure", DELETE_UNSURE))

    # Open a Kit link: the text of the one Kit file a gist link names, read from its fixed
    # address (kit_link) and handed back as a chosen file's text would be: the page compares it
    # as any other. The link is not logged or kept. Never in the demo.
    async def kit_fetch(request: Request) -> JSONResponse:
        given = await _kit_request(request, LINK_BODY, {"link"})
        if isinstance(given, JSONResponse):
            return given
        link = given.get("link")
        if not isinstance(link, str):
            return _error("The request is not valid.", 400)
        if stand_ins:
            return _error(KIT_OFFLINE, 409)
        try:
            text = await asyncio.to_thread(fetch_package, link, get_link)
        except KitLinkError as error:
            return _error(str(error), 422)
        except Exception:  # noqa: BLE001 - never the error's text
            return _error(LINK_FAILED, 422)
        return JSONResponse({"text": text})

    async def kit_compare(request: Request) -> JSONResponse:
        given = await _kit_request(request, KIT_BODY, {"project", "client", "text"})
        if isinstance(given, JSONResponse):
            return given
        inventory = state.inventory
        text = given.get("text")
        if not isinstance(text, str):
            return _error("Choose a Kit file.", 400)
        place = _kit_place(given, inventory)
        if isinstance(place, JSONResponse):
            return place
        try:
            # The original text, so repeats are found first; off the page's loop.
            doc = await asyncio.to_thread(read_kit_document, text)
        except KitError as error:
            return _error(str(error), 422)
        assert discovery is not None
        changes = list(change_engine().changes.values())
        kit = doc.kit or Kit(())
        scope = await asyncio.to_thread(
            local_scope, inventory, discovery, changes, *place, kit, adapters, _packed(doc)
        )
        rows = []
        for r in compare_kit(kit, scope):
            row = {
                "ordinal": r.ordinal,
                "name": r.name,
                "kind": r.kind,
                "key": r.key,
                "status": r.status,
                "reason": r.reason,
            }
            item = kit.items[r.ordinal - 1]
            if isinstance(item, KitSkill):
                # The reference the parser accepted: the page shows it before a source check.
                row.update(repo=item.repo, commit=item.commit, path=item.path)
            rows.append(row)
        for r, skill in zip(
            compare_files(doc.skills, scope, len(kit.items) + 1), doc.skills, strict=True
        ):
            files = [{"path": f.path, "size": f.size} for f in skill.files]
            rows.append(
                {
                    "ordinal": r.ordinal,
                    "name": r.name,
                    "kind": r.kind,
                    "key": r.key,
                    "status": r.status,
                    "reason": r.reason,
                    "has_files": True,
                    "files": files,
                }
            )
        answer: dict = {"rows": rows}
        if doc.name:
            answer["name"] = doc.name
        return JSONResponse({**answer, **_scan_facts(inventory)})

    def _packed(doc: KitDocument) -> dict[str, str] | None:
        """The names of the skills a Kit file carries and their files' digest; None for a
        plain Kit."""
        return {s.name: files_digest(s.files) for s in doc.skills} if doc.skills else None

    def _kit_rows(given: object) -> TypeGuard[list[int]]:
        """1 to 50 different row numbers, counted from 1; the Kit's length is checked later."""
        if not isinstance(given, list) or not 1 <= len(given) <= KIT_MAX_ITEMS:
            return False
        numbers = all(type(n) is int and n >= 1 for n in given)
        return numbers and len(set(given)) == len(given)

    def _place(record: KitRecord, scope) -> dict:
        """Where a checked skill would be added and who reads that folder, as a preview names
        them."""
        return {
            "id": record.id,
            "target": str(Path(scope.target) / record.name),
            "readers": list(scope.readers),
            "readers_known": scope.readers_known,
        }

    def _checked(record: KitRecord, scope) -> dict:
        """What the page shows of a checked source for review: where it comes from, as the
        catalog's details say it, its files, and the folder it would be added to and who reads
        that folder, as a preview names them."""
        info = read_skill(record.folder)
        text = (record.folder / "SKILL.md").read_bytes().decode("utf-8", "replace")
        return {
            "repo": record.repo,
            "commit": record.commit,
            "path": record.path,
            "description": info["description"],
            "content": text[:SKILL_TEXT],
            "content_cut": len(text) > SKILL_TEXT,
            "files": info["files"],
            **_place(record, scope),
        }

    def _checked_files(record: KitRecord, scope, skill: PackageSkill) -> dict:
        """A checked skill a Kit file carries, for review: as _checked, with no public source,
        and its description, files and texts from the checked files themselves, never read back
        from disk. A Kit file carries no script."""
        md = next(f.text for f in skill.files if f.path == "SKILL.md")
        on_disk = md.replace("\r\n", "\n").replace("\r", "\n")  # as read_text reads it
        answer = {
            "description": front_matter_text(on_disk).get("description", ""),
            "content": md[:SKILL_TEXT],
            "content_cut": len(md) > SKILL_TEXT,
            "files": [{"path": f.path, "script": False} for f in skill.files],
            **_place(record, scope),
            "has_files": True,
            "texts": [{"path": f.path, "size": f.size, "text": f.text} for f in skill.files],
        }
        if runs_commands(skill):
            answer["runs"] = True
        return answer

    def _resolve_file(
        skill: PackageSkill, row, scope, client: str, project: str
    ) -> tuple[dict, str | None]:
        """One skill a Kit file carries: its checked copy, or why not. Only a Missing skill
        with a free place is written, and never online."""
        assert discovery is not None
        if stand_ins:  # the demo writes no copy
            return {}, stand_ins.NOT_IN_DEMO
        reason = row.status if row.key != "missing" else None
        reason = reason or target_problem(scope, skill.name, skill.name)
        if reason is not None:
            return {}, reason
        made = discovery.package_record(skill, client, project)
        if isinstance(made, str):
            return {}, made
        try:
            return _checked_files(made, scope, skill), None
        except OSError:
            return {}, KIT_INCOMPLETE

    def _resolve_rows(
        inventory: Inventory, doc: KitDocument, asked: list[int], project: str, client: str
    ) -> list[dict]:
        """Each asked row, in the order asked: its checked source, or why not. Only a skill
        that is Missing here and has a free place is checked, one row after another, and a
        source two rows share is read once. The Kit's rows come first, then the skills the
        file carries: each asked number is told apart by that before anything is looked up."""
        assert discovery is not None
        kit = doc.kit or Kit(())
        changes = list(change_engine().changes.values())
        scope = local_scope(
            inventory, discovery, changes, project, client, kit, adapters, _packed(doc)
        )
        rows = compare_kit(kit, scope)
        file_rows = compare_files(doc.skills, scope, len(kit.items) + 1)
        failed: dict[tuple[str, str, str], str] = {}
        answers = []
        for n in asked:
            if n > len(kit.items):
                at = n - len(kit.items) - 1
                answer: dict = {"ordinal": n, "name": file_rows[at].name}
                found, reason = _resolve_file(doc.skills[at], file_rows[at], scope, client, project)
                answer.update(found)
                if reason is not None:
                    answer["reason"] = reason
                answers.append(answer)
                continue
            item, row = kit.items[n - 1], rows[n - 1]
            answer = {"ordinal": n, "name": row.name}
            if not isinstance(item, KitSkill):
                reason = NOT_A_SKILL
            elif row.key != "missing":
                reason = row.status
            else:
                reason = target_problem(scope, item.name, item.name)
            if reason is None and isinstance(item, KitSkill):
                source = (item.repo, item.commit, item.path)
                made = failed.get(source) or discovery.resolve_kit_skill(
                    item, client, project, online=not stand_ins
                )
                if isinstance(made, str):
                    reason = made
                    if made != KIT_NAME:  # the name is the row's own; the rest is the source's
                        failed[source] = made
                else:
                    try:
                        answer.update(_checked(made, scope))
                    except OSError:
                        reason = KIT_INCOMPLETE
            if reason is not None:
                answer["reason"] = reason
            answers.append(answer)
        return answers

    async def kit_resolve(request: Request) -> JSONResponse:
        """Check the public sources of the rows the person picked, at their commits. It goes
        online only on this request, only for those rows, and never in the demo. During a
        rescan or after a failed one it looks nothing up: the answer has no rows and says so."""
        given = await _kit_request(request, KIT_BODY, {"project", "client", "text", "rows"})
        if isinstance(given, JSONResponse):
            return given
        inventory = state.inventory
        scans = _scan_facts(inventory)
        text, asked = given.get("text"), given.get("rows")
        if not isinstance(text, str):
            return _error("Choose a Kit file.", 400)
        if not _kit_rows(asked):
            return _error(KIT_ROWS, 400)
        place = _kit_place(given, inventory)
        if isinstance(place, JSONResponse):
            return place
        try:
            doc = await asyncio.to_thread(read_kit_document, text)
        except KitError as error:
            return _error(str(error), 422)
        if max(asked) > doc.rows():
            return _error(KIT_ROWS, 400)
        scans |= _scan_facts(inventory)
        if scans:
            return JSONResponse({"rows": [], **scans})
        rows = await asyncio.to_thread(_resolve_rows, inventory, doc, asked, *place)
        return JSONResponse({"rows": rows, **_scan_facts(inventory)})

    async def commands(request: Request) -> JSONResponse:
        """Steps the developer runs themselves (FR-029, FR-035). Never run by the tool."""
        item = _item(request.query_params.get("item", ""))
        action = request.query_params.get("action")
        if item is None:
            return _error("Unknown item.", 404)
        if not action:
            listed = commands_for(item, adapters)
            return JSONResponse({"commands": [c.__dict__ for c in listed]})
        return _error("No command for this item and action.", 404)

    catalog_checks: set[asyncio.Task] = set()

    async def _check_catalogs() -> None:
        """Ask the Official MCP Registry about each held server, by its name, and keep what it
        says of the one with the same entry (same_entry). A server it does not list, or a
        registry that does not answer, keeps what Kitden knew."""
        learned = False
        for name, entry in load_settings(home_dir())["servers"].items():
            if not isinstance(entry, dict) or len(name) < 3:
                continue
            try:
                rows = await asyncio.to_thread(catalogs.registry_lookup, name)
            except (OSError, ValueError, KeyError, TypeError):
                continue
            row = next(
                (
                    r
                    for r in rows
                    if short_name(r["name"]) == name and same_entry(r["entry"], entry)
                ),
                None,
            )
            if row is not None:
                learned |= remember_catalog(row)
        if learned:
            events.publish("gateway_tools")  # the map shows what they need now

    def check_catalogs_later() -> None:
        """The registry check, in the background, one at a time; never in the demo."""
        if home is None or stand_ins or any(not task.done() for task in catalog_checks):
            return
        task = asyncio.ensure_future(_check_catalogs())
        catalog_checks.add(task)
        task.add_done_callback(catalog_checks.discard)

    async def rescan(request: Request) -> JSONResponse:
        """The Rescan button: read every client again, then its version and the gateway's tools,
        and what the Official MCP Registry says of the gateway's servers (only on this button)."""
        try:
            data = await state.rescan()
        except Exception as error:  # noqa: BLE001 - the page keeps the setup of before, and says so
            kind = type(error).__name__
            print(f"The scan failed ({kind}): {error}", file=sys.stderr, flush=True)
            # `failed_at` is the event's `at`: a tab that heard both says it once.
            failed = {"detail": "The scan failed.", "failed_at": state.failed_at}
            return JSONResponse(failed, status_code=500)
        refresh_later()
        read_versions_later()
        check_catalogs_later()
        return JSONResponse({"items": len(data["items"]), "problems": len(data["problems"])})

    async def stream(request: Request) -> StreamingResponse:
        queue = state.subscribe()

        async def lines() -> AsyncIterator[str]:
            try:
                async for line in event_lines(queue, request.is_disconnected):
                    yield line
            finally:
                events.unsubscribe(queue)

        return StreamingResponse(lines(), media_type="text/event-stream")

    app = Starlette(
        routes=[
            Route("/", index),
            Route("/api/clients", clients),
            Route("/api/clients/choice", client_choice, methods=["POST"]),
            Route("/api/setup-server", setup_server),
            Route("/api/items", items),
            Route("/api/projects", projects),
            Route("/api/problems", problems),
            Route("/api/projects/{project_id}/effective", project_view),
            Route("/api/findings", findings),
            Route("/api/rescan", rescan, methods=["POST"]),
            Route("/api/gateway/tools", _with_changes(gateway_tools)),
            Route(
                "/api/gateway/tools/refresh", _with_changes(gateway_tools_refresh), methods=["POST"]
            ),
            Route("/api/changes", changes),
            Route("/api/restarts", restarts),
            Route("/api/changes/preview", _with_changes(preview), methods=["POST"]),
            Route("/api/batch/preview", _with_changes(batch_preview), methods=["POST"]),
            Route("/api/batch/check", _with_changes(batch_check), methods=["POST"]),
            Route("/api/sign-in/offer", sign_in_offer, methods=["POST"]),
            Route("/api/gateway/access-kind", gateway_access_kind, methods=["POST"]),
            Route("/api/sign-in/start", sign_in_start, methods=["POST"]),
            Route("/api/sign-in/wait", sign_in_wait, methods=["POST"]),
            Route("/api/sign-in/cancel", sign_in_cancel, methods=["POST"]),
            Route("/sign-in/done", sign_in_done),
            Route("/api/changes/{change_id}", _with_changes(change_view)),
            Route("/api/changes/{change_id}/chat", _with_changes(change_chat)),
            Route(
                "/api/changes/{change_id}/{verb}", _with_changes(change_action), methods=["POST"]
            ),
            Route("/api/commands", commands),
            Route("/api/map", _read_model(_map)),
            Route("/api/library", _read_model(_library)),
            Route("/api/library-list", _read_model(_library_list)),
            Route("/api/library-map", _read_model(_library_map)),
            Route("/api/market-servers", market_server_list),
            Route("/api/library-offers", library_offer_list),
            Route("/api/discovery/sources", discovery_sources, methods=["GET", "POST"]),
            Route("/api/discovery/search", discovery_search, methods=["POST"]),
            Route("/api/discovery/details", discovery_details, methods=["POST"]),
            Route("/api/kits/export", kit_export, methods=["POST"]),
            Route("/api/kits/link", kit_link, methods=["POST"]),
            Route("/api/kits/mine", kit_mine, methods=["POST"]),
            Route("/api/kits/mine/open", kit_open, methods=["POST"]),
            Route("/api/kits/mine/update", kit_update, methods=["POST"]),
            Route("/api/kits/mine/delete", kit_delete, methods=["POST"]),
            Route("/api/kits/fetch", kit_fetch, methods=["POST"]),
            Route("/api/kits/compare", kit_compare, methods=["POST"]),
            Route("/api/kits/resolve", kit_resolve, methods=["POST"]),
            Route("/api/explain", _read_model(_explain)),
            Route("/api/overview", _read_model(_overview)),
            Route("/api/gateway-view", _read_model(_gateway_view)),
            Route("/api/context", _read_model(_context)),
            Route("/api/chats", _read_model(_chats)),
            Route("/api/context/compare", _read_model(_compare)),
            Route("/api/events", stream),
            Route("/api/progress", progress),
            Route("/api/about", about),
            Route("/api/update", update_kitden, methods=["GET", "POST"]),
            Mount("/static", StaticFiles(directory=STATIC), name="static"),
        ],
        middleware=[
            Middleware(SecurityMiddleware, token=token, port=port, session=session),
            Middleware(WaitForFirstScan, state=state),
        ],
        lifespan=lifespan,
    )
    app.state.inventory = state
    app.state.events = events
    # What a background page checks before it stops by itself (feature 002, research R6), and
    # whether any page stops because the new version's page takes over.
    app.state.activity = SimpleNamespace(
        tabs=lambda: max(events.count, int(state.recently_called())),
        busy=write_lock.locked,
        handed_over=lambda: update.handed_over,
    )
    return app
