"""The page on the demo sample, in a real browser. Playwright is not a project dependency:
these tests run with `uv run --with playwright==1.64.1 python -m pytest -m browser -q`.
KITDEN_BROWSER and KITDEN_BROWSER_CHANNEL pick the browser (tests/browser/engines.py)."""

import asyncio
import contextlib
import json
import os
import re
import shutil
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

import uvicorn  # noqa: E402

import kitden.web.app as web  # noqa: E402
from kitden import cli  # noqa: E402
from kitden.demo import (  # noqa: E402
    DemoRunner,
    build_demo_home,
    demo_adapters,
    demo_build,
    demo_command,
)
from kitden.update.install import Install  # noqa: E402
from kitden.update.run import Outcome  # noqa: E402
from kitden.web.app import create_app  # noqa: E402
from tests.browser.engines import engine_choice  # noqa: E402
from tests.conftest import guarded_lookups  # noqa: E402
from tests.offline import STAND_INS  # noqa: E402

START = 47950  # the first port tried; the page takes the first free one from here

# A shared runner can be slow: every expect() waits up to 15 seconds, not Playwright's 5.
sync_api.expect.set_options(timeout=15_000)

# The sample's Claude Code plugin that is on for every project.
PLUGIN = "superpowers@demo-market"


@dataclass
class Demo:
    home: Path
    url: str


@pytest.fixture(scope="session")
def browser(tmp_path_factory):
    """One browser for all the tests, the one engine_choice picks; a name it does not know
    stops the run. It starts before any test moves HOME to the sandbox, so Playwright finds
    the browser it installed; the browser itself gets a sandbox HOME and no XDG_* folders,
    so it writes nothing of this computer's."""
    browser_home = tmp_path_factory.mktemp("browser-home")
    env = {key: value for key, value in os.environ.items() if not key.startswith("XDG_")}
    try:
        engine, channel = engine_choice(os.environ)
    except ValueError as error:
        pytest.exit(str(error), returncode=pytest.ExitCode.USAGE_ERROR)
    with sync_api.sync_playwright() as playwright:
        launched = getattr(playwright, engine).launch(
            env={**env, "HOME": str(browser_home)}, channel=channel
        )
        yield launched
        launched.close()


# KITDEN_TRACE_DIR: each failed test leaves there a Playwright trace of every tab it opened (the
# nightly run keeps them). Open one with `uv run --with playwright==1.64.1 playwright show-trace`.
TRACE_DIR = os.environ.get("KITDEN_TRACE_DIR", "")
TRACES = pytest.StashKey[list[Path]]()
FAILED = pytest.StashKey[bool]()


@pytest.fixture(autouse=True)
def traced(request, monkeypatch, tmp_path):
    """With KITDEN_TRACE_DIR, every browser context of the test records a trace, saved under
    tmp_path when it closes; pytest_runtest_makereport keeps the traces of a failed test."""
    if not TRACE_DIR:
        yield
        return
    traces = request.node.stash.setdefault(TRACES, [])
    open_ones = []
    real_new = sync_api.Browser.new_context

    def save(context) -> None:
        open_ones.remove(context)
        path = tmp_path / f"trace-{len(traces) + 1}.zip"
        with contextlib.suppress(sync_api.Error):
            context.tracing.stop(path=path)
            traces.append(path)

    def new_context(self, *args, **kwargs):
        context = real_new(self, *args, **kwargs)
        context.tracing.start(screenshots=True, snapshots=True)
        open_ones.append(context)
        real_close = context.close

        def close(*close_args, **close_kwargs):
            if context in open_ones:
                save(context)
            return real_close(*close_args, **close_kwargs)

        context.close = close
        return context

    monkeypatch.setattr(sync_api.Browser, "new_context", new_context)
    yield
    while open_ones:  # a test that failed before it closed its own tab
        save(open_ones[0])


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item, call):
    """After the last phase of a test, its traces go to KITDEN_TRACE_DIR if any phase failed
    (the page's errors fail it at teardown)."""
    report = yield
    if report.failed:
        item.stash[FAILED] = True
    if report.when == "teardown" and item.stash.get(FAILED, False):
        name = re.sub(r"[^\w.-]+", "_", item.nodeid)
        for number, path in enumerate(item.stash.get(TRACES, []), 1):
            Path(TRACE_DIR).mkdir(parents=True, exist_ok=True)
            shutil.copy(path, Path(TRACE_DIR) / f"{name}-{number}.zip")
    return report


@contextlib.contextmanager
def serving(app, port: int):
    """The app served by uvicorn in a thread on 127.0.0.1:port, until the block ends; as
    start_page in scripts/record_readme.py. A test's own reads (page.request) keep their
    connection open and do not try again when the server closes it as a read goes out. uvicorn
    closes an idle one after 5 seconds: a test with about 5 seconds between two reads got
    ECONNRESET once (WebKit nightly, 2026-12-10). Here an idle connection stays for the test."""
    config = uvicorn.Config(
        app,
        host="127.0.0.1",
        port=port,
        log_level="warning",
        timeout_graceful_shutdown=2,
        timeout_keep_alive=300,
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    # A failed bind ends the thread: fail the test then, not when the job's time runs out.
    deadline = time.monotonic() + 10
    while not server.started:
        assert thread.is_alive(), f"the page's server stopped before it started (port {port})"
        assert time.monotonic() < deadline, (
            f"the page's server did not start in 10 seconds (port {port})"
        )
        time.sleep(0.05)
    try:
        yield server
    finally:
        server.should_exit = True
        thread.join(timeout=10)
    assert not thread.is_alive(), "the page's server did not stop in 10 seconds"


@pytest.fixture
def demo_size() -> str:
    """The size of the demo sample. A test module that needs another size overrides this
    fixture: `@pytest.fixture` `def demo_size(): return "small"`."""
    return "medium"


@pytest.fixture
def before_start():
    """What a test writes into the sample before the page starts: a function of the home
    folder. A test module that needs it overrides this fixture."""
    return lambda home: None


@pytest.fixture
def demo(tmp_path, demo_size, before_start):
    """The sample of `demo_size` under tmp_path, served as `kitden demo` serves it, until the
    test ends."""
    home = build_demo_home(tmp_path / "demo", demo_size)
    before_start(home)
    made = cli._page(create_app, demo_build(home), home, START, demo=True)
    assert made is not None, f"no free port from {START}"
    app, port, _, url = made
    with serving(app, port):
        yield Demo(home=home, url=url)


# The latest version the sample's update check hears of, and what the fake installer says.
LATEST = "99.0.0"


async def fake_upgrade(install, on_step, version):
    """The installer's steps, then "updated to LATEST"; nothing is installed."""
    for step in (0, 1):
        on_step(step)
        await asyncio.sleep(0.3)
    return Outcome("updated", LATEST, [])


NO_SERVER = "The sample starts no MCP server; use the demo fixture to move one into the gateway."


async def no_proxy():
    """`load_proxy` on the sample: reading a server's tools would start its own command (npx,
    uvx), which the network guard cannot see. The move is refused with this message."""
    raise ValueError(NO_SERVER)


class Switch:
    """An ASGI app that hands each request to `target`. The sample serves through it, so the
    update's fake start_page can put the new version's page on the same port with no moment
    when the port refuses: a refused read is a console error, and fails the test."""

    def __init__(self, target) -> None:
        self.target = target

    async def __call__(self, scope, receive, send) -> None:
        await self.target(scope, receive, send)


@pytest.fixture
def sample(tmp_path, monkeypatch, fake_keychain):
    """The medium sample, served as `kitden open` serves a real home, not in demo mode: search,
    sources, Details of a found item and the update work. Everything that would leave the
    sample is a stand-in (tests/offline.py, the demo's adapters and runner, the fake Keychain),
    and the network guard is on: a test that tries to connect outside this computer from this
    process fails. A move into the gateway is refused (no_proxy): use demo for that flow.

    The update's fake start_page does in this process what a real update does with a new
    process: it starts a second page on the same port, token and session, ends the first
    page's event stream and sends every later request to the second page. Only then does
    Kitden's version read LATEST."""
    guard = guarded_lookups(monkeypatch)
    next(guard)
    for module, name, value in STAND_INS:
        monkeypatch.setattr(module, name, value)
    monkeypatch.setattr(web, "default_adapters", demo_adapters)
    monkeypatch.setattr(web, "load_proxy", no_proxy)
    home = build_demo_home(tmp_path / "sample", "medium")
    handed_over: list[asyncio.Task] = []  # holds the hand-over task while it runs

    def start_page(launcher, value: str) -> None:
        port, token, session = value.split(":")
        # The new page as `kitden serve --take-over` makes it: _page with the old page's port,
        # token and session. Its port check would refuse the port the switch still serves.
        with monkeypatch.context() as patch:
            patch.setattr(cli, "pick_port", lambda start, tries=20: int(port))
            made = cli._page(
                create_app,
                demo_build(home),
                home,
                START,
                port=int(port),
                token=token,
                session=session,
                **options,
            )
        assert made is not None
        handed_over.append(asyncio.ensure_future(hand_over(made[0])))

    async def hand_over(new) -> None:
        # The loop cancels this task when the server stops; that ends the new page's lifespan.
        async with new.router.lifespan_context(new):
            old = switch.target
            old.state.events.close()
            switch.target = new
            monkeypatch.setattr(web, "__version__", LATEST)
            await asyncio.Event().wait()

    options = {
        "run": DemoRunner(home),
        "setup_command": lambda: demo_command(home),
        "version_refresh": dict,
        "processes": list,
        "open_browser": lambda url: None,
        "fetch": lambda url: json.dumps({"info": {"version": LATEST}}).encode(),
        "upgrade": fake_upgrade,
        "install": Install("uv", home / ".local/bin/kitden", ("uv", "tool", "upgrade", "kitden")),
        "start_page": start_page,
    }
    made = cli._page(create_app, demo_build(home), home, START, **options)
    assert made is not None, f"no free port from {START}"
    app, port, _, url = made
    switch = Switch(app)
    try:
        with serving(switch, port):
            yield Demo(home=home, url=url)
    finally:
        next(guard, None)  # fails the test when it tried to connect outside


def new_tab(context, url: str):
    """A tab of context at url, once the page's first scan is ready, and the list that collects
    its console errors and uncaught errors. Left out: WebKit's words for a read of the page's own
    server that a reload cut off ("… /127.0.0.1:47950/api/map due to access control checks."). A
    page may always read its own server, so there they say nothing else."""
    tab = context.new_page()
    errors: list[str] = []
    cut_off = re.compile(
        rf"/{re.escape(urlsplit(url).netloc)}/api/\S+ due to access control checks\.$"
    )

    def add(text: str) -> None:
        if not cut_off.search(text):
            errors.append(text)

    tab.on("console", lambda message: message.type == "error" and add(message.text))
    tab.on("pageerror", lambda error: add(str(error)))
    tab.goto(url)
    progress = url.split("?")[0] + "api/progress"
    deadline = time.monotonic() + 30
    while not tab.request.get(progress).json()["ready"]:
        assert time.monotonic() < deadline, "the first scan was not ready in 30 seconds"
        time.sleep(0.1)
    return tab, errors


@contextlib.contextmanager
def open_tab(browser, url: str):
    """A 1280 by 800 tab at url, once the page's first scan is ready. A console error or an
    uncaught error on the page fails the test: only a real browser shows a break of the page's
    Content-Security-Policy."""
    context = browser.new_context(viewport={"width": 1280, "height": 800})
    tab, errors = new_tab(context, url)
    yield tab
    context.close()
    if errors:
        pytest.fail("The page had errors:\n" + "\n".join(errors))


@pytest.fixture
def page(browser, demo):
    """A tab on the demo (open_tab)."""
    with open_tab(browser, demo.url) as tab:
        yield tab


@pytest.fixture
def sample_page(browser, sample):
    """A tab on the sample (open_tab)."""
    with open_tab(browser, sample.url) as tab:
        yield tab


# Helpers the tests share ------------------------------------------------------------------------


def SETTINGS(demo):
    return demo.home / ".claude/settings.json"


def origin(demo) -> str:
    parts = urlsplit(demo.url)
    return f"{parts.scheme}://{parts.netloc}"


def window_card(main, name: "str | re.Pattern[str]"):
    """A window card on Context, by its click target's name, as "200K window, Last chat · Oct 1".
    The card holds the words; `.ctx-win-hit` in it is the button, pressed when it is picked."""
    return main.locator(".ctx-win").filter(has=main.page.get_by_role("button", name=name))


def change_states(page, demo) -> list[str]:
    """The state of each change Kitden recorded, as /api/changes gives them."""
    return [change["state"] for change in page.request.get(f"{origin(demo)}/api/changes").json()]


def wait_until(check, seconds: float = 5) -> None:
    deadline = time.monotonic() + seconds
    while not check():
        if time.monotonic() > deadline:
            raise AssertionError("gave up waiting")
        time.sleep(0.05)


def details_of(page, plugin: str):
    """Library, the plugin's marketplace, the plugin's row: its Details panel."""
    name, market = plugin.split("@")
    page.get_by_role("link", name="Library", exact=True).click()
    page.get_by_role("button", name=f"Open {market}").click()
    page.get_by_role("button", name=re.compile(rf"^{re.escape(name)}, ")).click()
    return page.get_by_role("complementary", name="Details")


def turn_off(page, plugin: str) -> None:
    """The plugin's Details, "Turn off for all projects…": the plugin's own switch, which adds
    its change to the preview."""
    details_of(page, plugin).get_by_role("button", name="Turn off for all projects…").click()


def open_outside(page, server: str, client: str):
    """The Gateway as a list, the row of `server` outside the gateway in `client`: its Details.
    The list, not the map: the map pages long groups into stacks that slide as they open."""
    page.evaluate("location.hash = '#gateway?view=list'")
    row = page.get_by_role("row", name=re.compile(rf"^{re.escape(server)} {re.escape(client)} "))
    row.get_by_role("gridcell").first.click()
    return page.get_by_role("complementary", name="Details")
