"""Command line entry point: kitden, open, serve, demo, scan, show, mcp."""

import argparse
import contextlib
import dataclasses
import json
import os
import secrets
import shutil
import signal
import socket
import sys
import tempfile
import textwrap
import time
import webbrowser
from collections import Counter
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import TYPE_CHECKING

from kitden import __version__, page, system
from kitden.clients.choice import clients_on
from kitden.clients.version_cache import refresh_versions
from kitden.local_gateway.project import belongs_to, chat_project
from kitden.model import Client, ClientStatus, ItemKind
from kitden.views.inventory import Inventory, build_inventory, inventory_dict

if TYPE_CHECKING:
    from kitden.views.project_rows import ProjectRow

HOST = page.HOST
DEFAULT_PORT = 47800
# The demo's own ports, so its browser storage (theme, hidden columns) never mixes with the page's.
DEMO_PORT = 47900
EXIT_NO_PORT = 2
EXIT_USAGE = 2  # argparse's own code for a wrong command line
EXIT_UNREADABLE = 3
EXIT_NOT_STARTED = 4
EXIT_UNSUPPORTED = 5


def pick_port(start: int, tries: int = 20) -> int | None:
    """The first free loopback port from `start`, or None. A port left in TIME_WAIT by a page
    that just stopped counts as free, as it does for uvicorn's own bind."""
    for port in range(start, start + tries):
        with socket.socket() as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind((HOST, port))
            except OSError:
                continue
            return port
    return None


def run_server(
    app,
    host: str,
    port: int,
    on_started: Callable[[], None] | None = None,
    stop_when: Callable[[], bool] | None = None,
) -> None:
    """Serve until stopped. `on_started` runs once the port listens; `stop_when` is checked
    on every server tick (about ten times a second) and stops the server when it says so."""
    import uvicorn

    class Server(uvicorn.Server):
        async def startup(self, sockets=None) -> None:
            await super().startup(sockets=sockets)
            if self.started and on_started:
                on_started()

        async def on_tick(self, counter: int) -> bool:
            if await super().on_tick(counter):
                return True
            return bool(stop_when and stop_when())

        def handle_exit(self, sig, frame) -> None:
            # `uv run` and `uvx` pass a second Ctrl+C about 200 ms after the terminal's
            # (_delete): the stop is under way, so it does not force one with a traceback.
            if self.should_exit and sig == signal.SIGINT:
                return
            super().handle_exit(sig, frame)

        async def shutdown(self, sockets=None) -> None:
            # End the open pages' event streams first, so the stop needs no forced cancel.
            events = getattr(getattr(app, "state", None), "events", None)
            if events is not None:
                events.close()
            await super().shutdown(sockets=sockets)

    # Open pages keep an event stream; do not wait for them when stopping.
    config = uvicorn.Config(
        app, host=host, port=port, log_level="warning", timeout_graceful_shutdown=2
    )
    # uvicorn shuts down on Ctrl+C or SIGTERM, then sends the signal again to the handler that was
    # there before. Make that a clean exit, so the caller's cleanup runs and the exit code is 0.
    with _signals({signal.SIGTERM: _exit_cleanly}), contextlib.suppress(KeyboardInterrupt):
        Server(config).run()


def _exit_cleanly(signum, frame) -> None:
    raise SystemExit(0)


@contextlib.contextmanager
def _signals(handlers: dict) -> Iterator[None]:
    """Use these signal handlers for a while, then the old ones again. Only the main thread may
    set handlers; elsewhere nothing changes."""
    previous = {}
    try:
        for signum, handler in handlers.items():
            previous[signum] = signal.signal(signum, handler)
    except ValueError:
        pass
    try:
        yield
    finally:
        for signum, handler in previous.items():
            signal.signal(signum, handler)


def _home(args: argparse.Namespace) -> Path | None:
    return Path(args.home).expanduser() if args.home else None


def _show(url: str, args: argparse.Namespace, opened: str | None = None) -> None:
    """Print the page's link and open the browser at `opened` (the link with a Kit link's
    fragment), else at the link. The Kit link itself is never printed."""
    print(f"Kitden: {url}", flush=True)
    if not args.no_browser:
        webbrowser.open(opened or url)
    elif opened:
        print("The Kit link is opened only in the browser.", file=sys.stderr)


def _open(args: argparse.Namespace) -> int:
    """Open the running page for this home folder, or start one in the background (FR-008)."""
    root = _home(args) or Path.home()
    running = page.read_record(root) if page.page_running(root) else None
    if running and running.get("version") != __version__:
        # Kitden updated in a terminal while its page ran: that page cannot serve any more.
        old = "of the old Kitden version"
    elif running and running.get("claude") != page.claude_key(root):
        old = "for another Claude Code folder"
    else:
        old = None
    if running and old and not page.stop_page(root, running):
        print(f"The page {old} did not stop.", file=sys.stderr)
        return EXIT_NOT_STARTED
    if not page.page_running(root):  # a page still starting holds the lock: none starts again
        page.remove_record(root)  # left by a page that ended without cleaning up
        page.start_background(root, args.home)
    record = page.wait_for_record(root)
    if record is None:
        print(f"The page did not start. See {page.log_path(root)}.", file=sys.stderr)
        return EXIT_NOT_STARTED
    kit = getattr(args, "kit", None)
    _show(page.start_link(record), args, page.start_link(record, kit) if kit else None)
    return 0


def _take_over() -> tuple[int, str, str] | None:
    """The old page's port, token and session after an update, taken out of the env so no
    program this page starts sees them; None when they are missing or odd."""
    parts = os.environ.pop(page.TAKE_OVER, "").split(":")
    if len(parts) != 3 or not all(parts) or not parts[0].isdigit():
        return None
    return int(parts[0]), parts[1], parts[2]


def _serve(args: argparse.Namespace) -> int:
    """Run the page here until stopped; only one page runs per home folder (FR-009, FR-013).
    With `--take-over` this is the new version's page after an update: it waits for the old
    page to stop, then serves on its port with its token and session."""
    from kitden.update.install import conda_package, detect, installs
    from kitden.web.app import create_app

    home = _home(args)
    root = home or Path.home()
    old = None
    if args.take_over:
        old = _take_over()
        if old is None:
            print("Nothing to take over.", file=sys.stderr)
            return EXIT_USAGE
    lock = page.PageLock(root)
    if not lock.acquire(wait=page.TAKE_OVER_SECONDS if old else 0):
        if old:
            print("The old page did not stop.", file=sys.stderr)
            return EXIT_NOT_STARTED
        # Another page runs. A background start just ends; a person gets that page opened.
        return 0 if args.background else _open(args)
    try:
        page.remove_record(root)  # left by a page that ended without cleaning up
        port, token, session = old or (None, None, None)
        made = _page(
            create_app,
            lambda **options: build_inventory(home, **options),
            root,
            DEFAULT_PORT,
            port=port,
            token=token,
            session=session,
            install=detect(),
            package=conda_package(),
            copies=installs,
            start_page=lambda launcher, value: page.start_background(
                root, args.home, launcher, value
            ),
        )
        if made is None:
            return EXIT_NO_PORT
        app, port, token, url = made
        if not args.background:  # a background page writes to page.log; keep the token out
            print(f"Kitden is running. Open: {url}", flush=True)
            print("Press Ctrl+C to stop.", flush=True)

        def started() -> None:
            page.write_record(root, port, token, background=args.background)
            if not args.no_browser:
                webbrowser.open(url)

        activity = app.state.activity
        clock = page.IdleClock(page.IDLE_SECONDS, time.monotonic())

        def stop_when() -> bool:
            """Any page stops once the new version's page takes over; a background page also
            after a while with no tab and nothing running."""
            if activity.handed_over():
                return True
            idle = clock.tick(activity.tabs(), activity.busy(), time.monotonic())
            return args.background and idle

        run_server(app, HOST, port, on_started=started, stop_when=stop_when)
        if activity.handed_over() and not args.background:
            print("Kitden was updated. The new version runs in the background.", flush=True)
        return 0
    finally:
        page.remove_record(root)
        lock.release()


def _page(
    create_app: Callable,
    build: Callable,
    home: Path,
    start: int,
    port: int | None = None,
    token: str | None = None,
    session: str | None = None,
    **more,
):
    """The page app on the first free port from `start`, watching `home`'s setup folders, with
    its port, token and start link; None (and why) when no port is free. A page that takes over
    after an update gives the old page's `port` (that one or none), `token` and `session`."""
    first = port or start
    port = pick_port(first, tries=1) if port else pick_port(start)
    if port is None:
        print(f"No free port from {first}.", file=sys.stderr)
        return None
    token = token or secrets.token_urlsafe(32)
    app = create_app(
        build,
        token=token,
        port=port,
        session=session,
        # The home folder itself: flat, below. The demo does not read the environment.
        watch_folders=system.watched(home, {} if more.get("demo") else None),
        flat_folders=[home],
        home=home,
        first_scan_later=True,  # listen first; the page shows its skeleton while it scans
        quick_first=True,  # data in a second or two; slow answers come in the background
        **more,
    )
    return app, port, token, page.start_link({"port": port, "token": token})


def _demo(args: argparse.Namespace) -> int:
    """Run the page on a sample setup in a temporary folder; the folder is deleted when the page
    stops. No page lock, no page record, no data-folder copy: nothing of the real home is used."""
    from kitden import demo  # looked up here, so tests can stand in for the builder
    from kitden.web.app import create_app

    # A SIGTERM at any point, also while the sample is built, ends here cleanly: the folder goes.
    with _signals({signal.SIGTERM: _exit_cleanly}):
        # Resolved: on macOS the temp folder is under /var, a link to /private/var.
        folder = Path(tempfile.mkdtemp(prefix="kitden-demo-")).resolve()
        try:
            home = demo.build_demo_home(folder, args.size)
            made = _page(create_app, demo.demo_build(home), home, DEMO_PORT, demo=True)
            if made is None:
                return EXIT_NO_PORT
            app, port, _, url = made
            print(f"Kitden demo is running on a sample setup. Open: {url}", flush=True)
            print("Press Ctrl+C to stop. The sample folder is deleted then.", flush=True)

            def started() -> None:
                if not args.no_browser:
                    webbrowser.open(url)

            run_server(app, HOST, port, on_started=started)
            return 0
        finally:
            _delete(folder)


def _delete(folder: Path) -> None:
    """Delete the demo's folder; a second Ctrl+C or a SIGTERM meanwhile does not stop it.
    `uv run` and `uvx` pass the program a second Ctrl+C about 200 ms after the terminal's
    (uv 0.10.10, checked 2026-10-22). A folder that stays is named."""
    with _signals({signal.SIGINT: signal.SIG_IGN, signal.SIGTERM: signal.SIG_IGN}):
        shutil.rmtree(folder, ignore_errors=True)
    if folder.exists():
        print(f"The sample folder was not deleted: {folder}", file=sys.stderr)


def _print_summary(
    inventory: Inventory,
    cards: dict[str, dict],
    findings: list[dict],
    here: str | None,
    home: Path,
) -> None:
    from kitden.views import words
    from kitden.views.effective import column_of
    from kitden.views.overview import READ_PROBLEMS

    # A folded worktree's copies of the repo's files are not counted: the main checkout has them.
    counts = _have_counts(_listed(inventory, _rows(inventory, home)))
    misfits = False
    fixes: list[str] = []
    some = False  # a suggested limit still leaves some skills short
    full = False  # even the most Kitden offers is filled by the names alone
    blocks = []
    for client in inventory.clients:
        if column_of(client.id) != client.id:
            continue  # the Desktop Code tab: a line under Claude Code
        name = client.display_name
        if client.status in (ClientStatus.NOT_FOUND, ClientStatus.OFF):
            blocks.append([f"{name}: {words.SCAN_STATUS[str(client.status)]}"])
            continue
        if client.status is ClientStatus.UNREADABLE:
            said = f"{name}: {words.SCAN_STATUS[str(client.status)]}"
            blocks.append([f"{said} ({client.version})" if client.version else said])
            continue
        known = words.SCAN_FOUND if client.version else words.SCAN_FOUND_NO_VERSION
        lines = [known.format(name=name, version=client.version)]
        card = cards.get(client.id)
        fit = _skill_list(card)
        if fit:
            say, names, folder = fit
            if say and say != words.NOTHING_TO_FIT:  # no skills: nothing to judge
                lines += _wrap(say, "  ", "  ")
                if names:
                    misfits = True
                    # The fix Context names under the verdict: its suggested limit.
                    limit = (card.get("limit") or {}) if card else {}
                    offer = limit.get("offer")
                    if offer:
                        fixes.append(
                            words.SCAN_FIX_ONE.format(label=offer["label"], client=_whole(name))
                        )
                        some = some or bool(offer.get("leaves") or offer.get("top"))
                    full = full or bool(limit.get("names_fill"))
                    lines += _wrap(_first_few(names, FEW_NAMES, ", "), "    ", "    ")
                if folder and not (here and belongs_to(folder, here)):
                    # As the page's label: a worktree is its project's, named by it.
                    project = _short(chat_project(folder), home)
                    lines.append(f"    {words.SCAN_CHAT_FOLDER.format(folder=project)}")
                # Whose chat it was, when it was not the user's.
                kind = ((card or {}).get("fact") or {}).get("chat_kind")
                if kind in words.CHAT_KIND_LINE:
                    lines.append(f"    {words.CHAT_KIND_LINE[kind]}")
        have = [
            f"{n}{TIED}{one if n == 1 else many}"
            for kind, (one, many) in words.SCAN_KINDS.items()
            if (n := counts[(client.id, kind)])
        ]
        lines += _wrap(words.SCAN_HAVE.format(have=", ".join(have) or words.SCAN_NONE), "  ", "  ")
        # Why the chat's number and the computer's can differ.
        if card and card["windows"] and counts[(client.id, "skill")]:
            lines += _wrap(words.SCAN_COUNT_NOTE.format(client=name), "  ", "  ")
        for tab in inventory.clients:
            if tab.id != client.id and column_of(tab.id) == client.id:
                servers = counts[(tab.id, "mcp_server")]
                lines.append(f"  {words.SCAN_DESKTOP.format(version=_version(tab), n=servers)}")
        blocks.append(lines)
    for i, lines in enumerate(blocks):
        print("\n" * (i > 0) + "\n".join(lines))
    if blocks:
        print()
    for problem in inventory.problems:
        reason = problem.unknown_reason
        why = READ_PROBLEMS.get(reason) if reason else None
        said = why[0].lower() + why[1:] if why else reason  # a reason without words: its id
        print(f"Could not read {problem.path or problem.owner_client}: {said}")
    warned = any(f["severity"] == "warning" for f in findings)
    kitden = _whole(kitden_line())
    if fixes:
        said = words.SCAN_FIX_MORE if some else words.SCAN_FIX_LIMIT
        line = said.format(fixes=" and ".join(fixes), kitden=kitden)
    elif misfits:
        line = (words.SCAN_FIX_OFF if full else words.SCAN_FIX_SKILLS).format(kitden=kitden)
    else:
        unread = words.SCAN_FIX_UNREAD[len(inventory.problems) > 1]
        line = words.SCAN_FIX if warned else unread if inventory.problems else words.SCAN_OPEN
        line = line.format(kitden=kitden)
    fix = "\n".join(_wrap(line, "", ""))
    # Skills to fix: their fix comes first, and the notes are the other ones, so "nothing to fix"
    # never reads as the answer to them (round 5, row 5).
    skills = bool(fixes or misfits)
    if skills:
        print(fix)
    for said in _findings_lines(findings, {i.id: i for i in inventory.items}, other=skills):
        print(said)
    print(words.SCAN_READ_ONLY)
    if not skills:
        print(fix)


def kitden_line() -> str:
    """How to run Kitden again from this terminal (command.kitden_line)."""
    from kitden.command import kitden_line as line

    return line()


def _rows(inventory: Inventory, home: Path) -> "list[ProjectRow]":
    """The short project list, as the page and the MCP server list it."""
    from kitden.local_gateway.settings import load_settings
    from kitden.views.project_rows import own_rule_paths, project_rows

    return project_rows(inventory, own_rule_paths(load_settings(home)))


def _listed(inventory: Inventory, rows: "list[ProjectRow]") -> Inventory:
    """The inventory with only the items of the user and of the short list's rows."""
    from kitden.views.project_rows import listed_items

    return dataclasses.replace(inventory, items=listed_items(inventory, rows))


def _have_counts(inventory: Inventory) -> Counter:
    """What each client has, by kind, as the scan's "On this computer" line counts it. A plugin or
    a skill counts once by name, as the Library lists it: a project's own entry for it, or another
    copy, is the same one (copies get a warning of their own). A plugin's skills count with their
    plugin. Any other item counts once, also when reached twice (a project listed by its path and
    by a symlink to it). The row that stands for the Claude account is not a plugin: "plugins"
    are the ones installed, as the Library and the Overview count them."""
    from kitden.views.answers import counted

    seen = {
        (i.client, str(i.kind), i.name if i.kind in (ItemKind.PLUGIN, ItemKind.SKILL) else i.id)
        for i in inventory.items
        if counted(i)
    }
    return Counter((client, kind) for client, kind, _ in seen)


def _version(client: Client) -> str:
    return client.version or "unknown version"


def _skill_list(card: dict | None) -> tuple[str, list[str], str | None] | None:
    """Whether the client's skill list fit, as its Context card says it: the last chat's
    result, the skills that did not fit and the chat's folder, or else why Kitden cannot tell."""
    if card is None:
        return None
    if card["windows"]:
        result = card["windows"][0]["result"]
        folder = (card["fact"] or {}).get("folder")
        return result["say"], (result["misfit"] or {}).get("names", []), folder
    return card["message"], [], None


def _short(folder: str, home: Path) -> str:
    """~/work/app for a folder in the home folder; any other folder as it is."""
    try:
        return str(Path("~") / Path(folder).relative_to(home))
    except ValueError:
        return folder


# The skill names and the warnings the scan writes before "+N more".
FEW_NAMES = 5
FEW_WARNINGS = 3


def _first_few(said: list[str], few: int, joiner: str) -> str:
    from kitden.views import words

    shown = joiner.join(said[:few])
    rest = len(said) - few
    return f"{shown} {_whole(words.SCAN_MORE.format(n=rest))}" if rest > 0 else shown


def _findings_lines(findings: list[dict], by_id: dict, other: bool = False) -> list[str]:
    """The first warnings in words, then how many notes (as the page counts them), and where to
    read them: one sentence, in lines of at most 80 columns. No lines when there are no findings.
    `other`: the lines above named a fix, so these are the other notes."""
    from kitden.views import words
    from kitden.views.answers import notes_of, warning_words

    warnings = [warning_words(f, by_id) for f in findings if f["severity"] == "warning"]
    # The notes as the Overview counts them: items with the same words fold into one row.
    notes = notes_of(findings)
    command = _whole(words.SCAN_FINDINGS.format(kitden=kitden_line()))
    page = _whole(words.SCAN_PAGE.format(kitden=kitden_line()))
    parts = []
    if warnings:
        said = _first_few(warnings, FEW_WARNINGS, "; ")
        parts.append(words.SCAN_WARNINGS.format(said=said))
    if notes:
        word = "note" if notes == 1 else "notes"
        word = words.SCAN_OTHER.format(notes=word) if other else word
        parts.append(words.SCAN_NOTES.format(n=notes, notes=word, command=page))
    elif warnings:
        parts.append(words.SCAN_SEE.format(command=command))
    return _wrap(" ".join(parts), "", "  ")


# A space that no line may end at: `_wrap` breaks only at plain spaces, then prints this one as
# a plain space.
TIED = "\u00a0"


def _whole(text: str) -> str:
    """`text` as one piece that `_wrap` keeps on one line: "+5 more", or a command to copy."""
    return text.replace(" ", TIED)


def _wrap(text: str, first: str, rest: str) -> list[str]:
    """`text` in lines of at most 80 columns. Names keep their hyphens, and a piece made with
    `_whole` is never split."""
    lines = textwrap.wrap(
        text,
        80,
        initial_indent=first,
        subsequent_indent=rest,
        break_long_words=False,
        break_on_hyphens=False,
    )
    return [line.replace(TIED, " ") for line in lines]


def _scan(args: argparse.Namespace) -> int:
    home = _home(args)
    # A one-off scan waits for the versions, of the clients that are on.
    refresh_versions(home or Path.home(), clients_on(home or Path.home()))
    if args.json:
        from kitden.views.project_rows import row_dict

        inventory = build_inventory(home)
        rows = _rows(inventory, home or Path.home())
        # The short project list, and only the items of the user and of its rows.
        data = inventory_dict(_listed(inventory, rows))
        data["projects"] = [row_dict(row) for row in rows]
        json.dump(data, sys.stdout, indent=2)
        print()
    else:
        from kitden.views import answers

        # Read as `kitden show` and the page read it: with the servers Kitden holds.
        inventory = answers.read_setup(home or Path.home())
        # The Context page's cards for the current folder, as `kitden show context` gives them.
        # With no chat here, a client's last chat in another folder, named: a scan is often run
        # from a new terminal in the home folder, where nobody chats.
        context = answers.context_answer(
            inventory, home or Path.home(), str(Path.cwd()), anywhere=True
        )
        # The findings for the current folder; the skill list and the files Kitden could not
        # read have lines of their own above.
        findings = answers.all_findings(inventory, str(Path.cwd()))
        cards = {card["client"]: card for card in context["clients"]}
        here = context["project"]["path"] if context["project"] else None
        _print_summary(inventory, cards, findings, here, home or Path.home())
    return EXIT_UNREADABLE if inventory.problems else 0


SHOW = ("setup", "findings", "item", "projects", "context")


def _show_answer(args: argparse.Namespace) -> int:
    """Print one read-only answer as JSON: what the MCP server's tools give, for a skill or a
    script that has no MCP server. The first run waits up to 15 s for `codex plugin list` and
    says so on stderr; Kitden keeps the answer, so a repeat run does not wait."""
    from kitden.views import answers

    home = _home(args) or Path.home()
    folder = args.project or str(Path.cwd())
    if args.what == "item" and not args.name:
        print("Give the name: kitden show item NAME", file=sys.stderr)
        return EXIT_USAGE
    inventory = answers.read_setup(home)
    try:
        if args.what == "setup":
            answer = answers.setup_answer(inventory, folder, args.client, args.kind, home)
        elif args.what == "findings":
            answer = answers.findings_answer(inventory, folder, args.client, args.kind, home)
        elif args.what == "item":
            answer = answers.item_answer(inventory, folder, args.name, args.kind)
        elif args.what == "projects":
            from kitden.local_gateway.settings import load_settings
            from kitden.views.project_rows import own_rule_paths

            answer = answers.projects_answer(inventory, own_rule_paths(load_settings(home)))
        else:
            # No --project: as the scan does, a client's last chat in another folder, named in
            # the card's fact. With --project the answer stays with that folder.
            answer = answers.context_answer(
                inventory, home, folder, anywhere=not args.project, client=args.client
            )
    except ValueError as error:
        print(error, file=sys.stderr)
        return EXIT_USAGE
    print(answers.compact_json(answers.small(answer, home)))
    return 0


def run() -> None:
    """The `kitden` command. Once Kitden is done, a late Ctrl+C (uv passes a second one, see
    _delete) does nothing: Python would print a traceback while it exits."""
    code = main()
    with contextlib.suppress(ValueError):
        signal.signal(signal.SIGINT, signal.SIG_IGN)
    sys.exit(code)


def main(argv: list[str] | None = None) -> int:
    from kitden.clients.claude_folder import make_absolute
    from kitden.demo import SIZES

    make_absolute()
    parser = argparse.ArgumentParser(prog="kitden")
    parser.add_argument("--version", action="store_true", help="print the version and exit")
    parser.add_argument("--no-browser", action="store_true", help="do not open the browser")
    # --home reads clients under another home folder. It is for tests, so help leaves it out.
    parser.add_argument("--home", help=argparse.SUPPRESS)
    commands = parser.add_subparsers(dest="command")
    # SUPPRESS keeps an option given before the command (`kitden --home X open`).
    keep = argparse.SUPPRESS
    opener = commands.add_parser("open", help="open the page; start it in the background if needed")
    opener.add_argument("link", nargs="?", help="a Kit link to compare")
    serve = commands.add_parser("serve", help="run the page here until Ctrl+C")
    serve.add_argument("--background", action="store_true", help=argparse.SUPPRESS)
    # The new version's page after an update; the old page's values come in KITDEN_TAKE_OVER.
    serve.add_argument("--take-over", action="store_true", help=argparse.SUPPRESS)
    demo = commands.add_parser("demo", help="run the page on a sample setup until Ctrl+C")
    demo.add_argument("--size", choices=SIZES, default="medium", help="how big the sample is")
    scan = commands.add_parser("scan", help="print what each client loads, then exit")
    scan.add_argument("--json", action="store_true", help="print JSON instead of a summary")
    show = commands.add_parser("show", help="print one read-only answer as JSON, then exit")
    show.add_argument("what", choices=SHOW, help="which answer")
    show.add_argument("name", nargs="?", help="for item: the name to explain")
    show.add_argument(
        "--project",
        help=(
            "a folder; the current folder by default "
            "(for context: with no chat there, the last chat in any folder)"
        ),
    )
    show.add_argument("--client", help="for setup, findings and context: only this client")
    show.add_argument("--kind", help="for setup, findings and item: mcp_server, skill, plugin, ...")
    mcp = commands.add_parser("mcp", help="run the Kitden MCP server and gateway over stdio")
    mcp.add_argument(
        "--read-only", action="store_true", help="offer only Kitden's own tools, which only read"
    )
    for sub in (opener, serve, demo):
        sub.add_argument(
            "--no-browser", action="store_true", default=keep, help="only print the link"
        )
    for sub in (opener, serve, scan, show, mcp):
        sub.add_argument("--home", default=keep, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    args.background = getattr(args, "background", False)
    args.take_over = getattr(args, "take_over", False)

    if args.version:
        print(f"kitden {__version__}")
        return 0
    if not system.supported():
        print("Kitden runs on macOS and Linux.", file=sys.stderr)
        return EXIT_UNSUPPORTED
    if args.command == "demo":
        return _demo(args)
    # A Kit link is checked before any page starts; only its checked parts go on.
    args.kit = None
    if getattr(args, "link", None) is not None:
        from kitden.kit_link import LINK_NOT_GIST, gist_link

        args.kit = gist_link(args.link)
        if args.kit is None:
            print(LINK_NOT_GIST, file=sys.stderr)
            return EXIT_USAGE
    from kitden.gateways import ensure_data_folder, forget_gateways

    note = ensure_data_folder(_home(args) or Path.home())
    forget_gateways(_home(args) or Path.home())
    # The MCP server talks over stdio; keep its output clean.
    if note and args.command != "mcp":
        print(note, file=sys.stderr)
    if args.command == "scan":
        return _scan(args)
    if args.command == "show":
        return _show_answer(args)
    if args.command == "mcp":
        from kitden import mcp_server

        mcp_server.run(_home(args), args.read_only)
        return 0
    if args.command == "serve":
        return _serve(args)
    return _open(args)


if __name__ == "__main__":
    sys.exit(main())
