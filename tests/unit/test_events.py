import asyncio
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
        return [queue.get_nowait() for _ in range(queue.qsize())]

    assert asyncio.run(scenario()) == ["rescan_started", "rescan_finished"]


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
