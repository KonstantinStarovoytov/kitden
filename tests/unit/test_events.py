import asyncio
import threading
import time

import pytest
from starlette.testclient import TestClient

from kitden.views.inventory import Inventory
from kitden.web.app import Broadcaster, State, create_app, event_lines
from tests.conftest import aged

ORIGIN = "http://127.0.0.1:47800"


def test_rescan_announces_start_and_finish():
    async def scenario():
        events = Broadcaster()
        state = State(lambda: Inventory(), events)
        queue = events.subscribe()
        await state.rescan()
        return [queue.get_nowait(), queue.get_nowait()]

    assert asyncio.run(scenario()) == ["rescan_started", "rescan_finished"]


def test_a_rescan_that_fails_announces_its_finish_too():
    def broken():
        raise RuntimeError("no scan")

    async def scenario():
        events = Broadcaster()
        state = State(broken, events, scan_now=False)
        queue = events.subscribe()
        with pytest.raises(RuntimeError, match="no scan"):
            await state.rescan()
        return _waiting(queue), state.failed_at

    heard, at = asyncio.run(scenario())
    assert at is not None
    assert heard == ["rescan_started", ("scan_failed", {"at": at}), "rescan_finished"]


def _held():
    """A build that waits until the test lets it go (10 seconds at most): it, what says that it
    began, and what lets it go."""
    began, go = threading.Event(), threading.Event()

    def build(**options):
        began.set()
        go.wait(10)
        return Inventory()

    return build, began, go


def _waiting(queue):
    return [queue.get_nowait() for _ in range(queue.qsize())]


def test_a_stream_opened_in_a_rescan_hears_its_start_first():
    build, began, go = _held()

    async def scenario():
        state = State(build, Broadcaster(), scan_now=False)
        before = _waiting(state.subscribe())
        scan = asyncio.ensure_future(state.rescan())
        assert await asyncio.to_thread(began.wait, 10)
        queue = state.subscribe()
        first = _waiting(queue)
        go.set()
        await scan
        return before, first, _waiting(queue), _waiting(state.subscribe())

    started, finished = ["rescan_started"], ["rescan_finished"]
    assert asyncio.run(scenario()) == ([], started, finished, [])


def test_a_stream_opened_after_a_failed_rescan_hears_that_it_failed():
    """Until a scan ends well; it hears no start."""
    broken = [True]

    def build(**options):
        if broken[0]:
            raise RuntimeError("no scan")
        return Inventory()

    async def scenario():
        state = State(build, Broadcaster(), scan_now=False)
        with pytest.raises(RuntimeError, match="no scan"):
            await state.rescan()
        failed, at = _waiting(state.subscribe()), state.failed_at
        broken[0] = False
        await state.rescan()
        return failed, at, _waiting(state.subscribe())

    failed, at, after = asyncio.run(scenario())
    assert failed == [("scan_failed", {"at": at})]
    assert after == []


def test_a_stream_opened_in_the_first_scan_hears_no_rescan():
    """The first scan says no end, so a start would leave the page waiting for good."""
    build, began, go = _held()

    async def scenario():
        state = State(build, Broadcaster(), scan_now=False, quick_first=True)
        scan = asyncio.ensure_future(state.first_scan())
        assert await asyncio.to_thread(began.wait, 10)
        queue = state.subscribe()
        first = _waiting(queue)
        go.set()
        await scan
        return first, [
            event for event in _waiting(queue) if event in ("rescan_started", "rescan_finished")
        ]

    assert asyncio.run(scenario()) == ([], [])


def _collect(queue, checks, heartbeat=15.0):
    answers = iter(checks)

    async def is_disconnected():
        return next(answers)

    async def run():
        return [line async for line in event_lines(queue, is_disconnected, heartbeat)]

    return asyncio.run(run())


def test_event_stream_sends_events_until_the_browser_leaves():
    queue = asyncio.Queue()
    queue.put_nowait("rescan_finished")
    lines = _collect(queue, [False, True])
    assert lines == [": connected\n\n", "event: rescan_finished\ndata: {}\n\n"]


def test_an_event_can_carry_a_little_data():
    events = Broadcaster()
    queue = events.subscribe()
    events.publish("change_progress", {"id": "c1", "done": 1, "total": 3})
    lines = _collect(queue, [False, True])
    assert lines[1] == 'event: change_progress\ndata: {"id": "c1", "done": 1, "total": 3}\n\n'


def test_closing_ends_every_event_stream():
    events = Broadcaster()
    queue = events.subscribe()
    events.close()
    lines = _collect(queue, [False, False, False])
    assert lines == [": connected\n\n"]


def test_event_stream_sends_heartbeats_when_idle():
    lines = _collect(asyncio.Queue(), [False, True], heartbeat=0.01)
    assert lines == [": connected\n\n", ": heartbeat\n\n"]


def test_a_changed_file_triggers_a_rescan(tmp_path):
    config = tmp_path / "config.toml"
    config.write_text("a = 1\n")
    aged(config)
    builds = []

    def build():
        builds.append(1)
        return Inventory()

    app = create_app(build, token="tok", port=47800, watch_folders=[tmp_path], debounce_ms=100)
    with TestClient(app, base_url=ORIGIN):
        time.sleep(0.5)
        config.write_text("a = 2\n")
        deadline = time.monotonic() + 8
        while len(builds) < 2 and time.monotonic() < deadline:
            time.sleep(0.1)
    assert len(builds) >= 2  # the first build at start, then one after the change


def test_a_tab_that_only_checks_in_still_counts_as_open(tmp_path):
    # A hidden tab closes its event stream, so the browser keeps a free connection, and checks
    # in now and then instead; the background page must not stop under it.
    app = create_app(lambda **o: Inventory(), token="tok", port=47800)
    with TestClient(app, base_url=ORIGIN, follow_redirects=False) as page:
        page.get("/?token=tok")
        assert app.state.activity.tabs() == 0
        page.get("/api/progress")
        assert app.state.activity.tabs() == 1
