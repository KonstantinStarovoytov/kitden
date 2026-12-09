"""Browser sign-in through the page (Part 3b): the preview offers it, the page runs it, Apply
keeps the tokens in the Keychain only. Against the local fake OAuth server, never a real one."""

import json
import time
from contextlib import contextmanager
from urllib.parse import urlsplit

import pytest
from starlette.testclient import TestClient

from kitden.changes.actions import SIGN_IN_LATER
from kitden.gateways import data_dir
from kitden.local_gateway.keychain import references_in
from kitden.local_gateway.settings import load_settings
from kitden.web.app import create_app
from tests.unit.fake_oauth import FakeOAuth, browser
from tests.unit.test_local_gateway_move import (
    KITDEN,
    ORIGIN,
    POST,
    FakeClaude,
    add_claude,
    batch_move,
    build_inventory,
    gateway_file,
    keychain_items,
)
from tests.unit.test_local_gateway_move import home as home

# Where a person's own app sends them back; the page's port is 47800.
OWN_REDIRECT = "http://localhost:47800/sign-in/done"

# macOS words and `security` command lines; Linux has its own tests.
pytestmark = pytest.mark.usefixtures("as_mac")


class Opened(list):
    """The stand-in for opening the browser: it keeps each address."""

    def __call__(self, url):
        self.append(url)


@contextmanager
def page_for(home, opened):
    app = create_app(
        lambda: build_inventory(home),
        token="tok",
        port=47800,
        home=home,
        run=FakeClaude(home),
        setup_command=lambda: KITDEN,
        open_browser=opened,
    )
    with TestClient(app, base_url=ORIGIN, follow_redirects=False) as page:
        page.get("/?token=tok")
        yield page


@pytest.fixture
def fake():
    server = FakeOAuth()
    yield server
    server.stop()


def come_back(page, opened):
    """The browser signs in and comes back to Kitden's page."""
    location = urlsplit(browser(opened[-1]))
    return page.get(f"{location.path}?{location.query}")


def sign_in(page, opened, id):
    started = page.post("/api/sign-in/start", json={"id": id}, headers=POST)
    assert started.status_code == 200, started.text
    back = come_back(page, opened)
    assert back.status_code == 200 and "Back in Kitden." in back.text
    waited = page.post("/api/sign-in/wait", json={"id": id}, headers=POST)
    assert waited.json() == {"state": "done"}


def test_preview_offers_sign_in(home, fake):
    add_claude(home, "signer", {"type": "http", "url": fake.url})
    with page_for(home, Opened()) as page:
        answer = batch_move(page, home, "signer")
    assert answer.status_code == 422
    needs = answer.json()["needs"]
    assert needs["kind"] == "sign-in" and needs["sign_in"]
    assert needs["reason"] == "signer needs sign-in."
    # For the app fields that show if the start says it cannot register.
    assert needs["redirect"] == OWN_REDIRECT
    assert fake.url not in answer.text


def test_sign_in_joins_the_preview_and_applies(home, fake, fake_keychain):
    add_claude(home, "signer", {"type": "http", "url": fake.url})
    opened = Opened()
    with page_for(home, opened) as page:
        id = batch_move(page, home, "signer").json()["needs"]["sign_in"]
        sign_in(page, opened, id)
        answer = batch_move(page, home, "signer", {"sign_in": id})
        assert answer.status_code == 200, answer.text
        [token] = fake.issued
        assert token not in answer.text
        change_id = answer.json()["id"]
        applied = page.post(f"/api/changes/{change_id}/apply", headers=POST)
        assert applied.json()["state"] == "verified", applied.json()
        held = load_settings(home)["servers"]["signer"]
        assert held == {"url": fake.url, "sign_in": {"keychain": "signer/sign-in"}}
        stored = json.loads(keychain_items(fake_keychain)["kitden signer/sign-in"])
        assert stored["tokens"]["access_token"] == token
        assert token not in gateway_file(home).read_text()
        folder = data_dir(home) / "changes" / change_id
        assert all(token not in p.read_text() for p in folder.rglob("*.json"))
        log = data_dir(home) / "changes.log"
        assert not log.exists() or token not in log.read_text()
        undone = page.post(f"/api/changes/{change_id}/undo", headers=POST)
        assert undone.status_code == 200, undone.text
        assert keychain_items(fake_keychain) == {}


def test_unknown_sign_in_id_waits_again(home, fake):
    add_claude(home, "signer", {"type": "http", "url": fake.url})
    with page_for(home, Opened()) as page:
        answer = batch_move(page, home, "signer", {"sign_in": "gone"})
    assert answer.status_code == 422
    body = answer.json()
    assert body["needs"]["kind"] == "sign-in"
    assert body["detail"] == "Sign in again: that sign-in is no longer here."


def test_refused_sign_in(home, fake):
    add_claude(home, "signer", {"type": "http", "url": fake.url})
    opened = Opened()
    with page_for(home, opened) as page:
        id = batch_move(page, home, "signer").json()["needs"]["sign_in"]
        sign_in(page, opened, id)
        fake.issued.clear()
        answer = batch_move(page, home, "signer", {"sign_in": id})
    assert answer.status_code == 422
    assert answer.json()["detail"] == "signer did not accept this sign-in."


def test_a_server_kitden_cannot_register_with_asks_for_a_token_at_once(home):
    """It offers sign-in, but takes no client Kitden can register (as Zoom, checked
    2026-11-02): the preview says so up front and asks for a token, with no Sign in."""
    fake = FakeOAuth(no_registration=True)
    try:
        add_claude(home, "signer", {"type": "http", "url": fake.url})
        with page_for(home, Opened()) as page:
            answer = batch_move(page, home, "signer")
        assert answer.status_code == 422
        needs = answer.json()["needs"]
        assert needs["kind"] == "token"
        assert needs["reason"] == SIGN_IN_LATER.format(name="signer")
        assert needs["own_app"] is True and needs["sign_in"]
        assert needs["redirect"] == OWN_REDIRECT
        assert needs["fields"][0]["name"] == "Authorization"
    finally:
        fake.stop()


# Long, so a random id in an answer cannot hold it by chance (a short one did).
OWN_SECRET = "SENTINEL_SECRET_OWN_APP"


def test_own_app_sign_in_joins_the_preview_and_applies(home, fake_keychain):
    """The person signs in with their own app: the row joins the preview, Apply keeps the
    client and the server's URLs in the Keychain item, and the page never gets the secret."""
    fake = FakeOAuth(no_registration=True, client_secret=OWN_SECRET)
    try:
        add_claude(home, "signer", {"type": "http", "url": fake.url})
        opened = Opened()
        with page_for(home, opened) as page:
            first = batch_move(page, home, "signer")
            id = first.json()["needs"]["sign_in"]
            given = {"id": id, "client_id": " app-1 ", "client_secret": f" {OWN_SECRET} "}
            started = page.post("/api/sign-in/start", json=given, headers=POST)
            assert started.status_code == 200, started.text
            location = urlsplit(browser(opened[-1]))
            assert f"{location.scheme}://{location.netloc}{location.path}" == OWN_REDIRECT
            back = page.get(
                f"{location.path}?{location.query}", headers={"Host": "localhost:47800"}
            )
            assert back.status_code == 200 and "Back in Kitden." in back.text
            waited = page.post("/api/sign-in/wait", json={"id": id}, headers=POST)
            assert waited.json() == {"state": "done"}
            joined = batch_move(page, home, "signer", {"sign_in": id})
            assert joined.status_code == 200, joined.text
            applied = page.post(f"/api/changes/{joined.json()['id']}/apply", headers=POST)
            assert applied.json()["state"] == "verified", applied.json()
        answers = [first, started, back, waited, joined, applied]
        assert all(OWN_SECRET not in answer.text for answer in answers)
        stored = json.loads(keychain_items(fake_keychain)["kitden signer/sign-in"])
        assert stored["client"]["client_id"] == "app-1"
        assert stored["client"]["client_secret"] == OWN_SECRET
        assert stored["metadata"]["token_endpoint"] == f"{fake.base}/token"
        assert fake.authorize_queries[-1]["client_id"] == "app-1"
    finally:
        fake.stop()


def test_a_refused_own_app_sign_in_says_so(home):
    fake = FakeOAuth(no_registration=True)
    try:
        add_claude(home, "signer", {"type": "http", "url": fake.url})
        opened = Opened()
        with page_for(home, opened) as page:
            id = batch_move(page, home, "signer").json()["needs"]["sign_in"]
            given = {"id": id, "client_id": "app-1"}
            assert page.post("/api/sign-in/start", json=given, headers=POST).status_code == 200
            location = urlsplit(browser(opened[-1]))
            page.get(f"{location.path}?{location.query}", headers={"Host": "localhost:47800"})
            waited = page.post("/api/sign-in/wait", json={"id": id}, headers=POST)
            assert waited.json() == {"state": "done"}
            fake.issued.clear()
            answer = batch_move(page, home, "signer", {"sign_in": id})
        assert answer.status_code == 422
        needs = answer.json()["needs"]
        assert needs["reason"] == "signer did not accept this sign-in."
        assert needs["refused"] is True and needs["own_app"] is True
    finally:
        fake.stop()


def test_start_without_client_id_on_such_a_server_is_cannot(home):
    fake = FakeOAuth(no_registration=True)
    try:
        add_claude(home, "signer", {"type": "http", "url": fake.url})
        with page_for(home, Opened()) as page:
            id = batch_move(page, home, "signer").json()["needs"]["sign_in"]
            given = {"id": id, "client_id": "  ", "client_secret": "s3"}
            started = page.post("/api/sign-in/start", json=given, headers=POST)
        assert started.status_code == 422
        assert started.json() == {"detail": SIGN_IN_LATER.format(name="signer"), "cannot": True}
    finally:
        fake.stop()


def test_access_needed_tells_sign_in_from_sign_in_kitden_cannot_do(fake):
    from kitden.changes.actions import access_needed

    assert SIGN_IN_LATER.format(name="zoom") == (
        "zoom signs in only with an app registered with it. It may take an API key too."
    )
    assert access_needed(fake.url, {}) == "sign-in"
    other = FakeOAuth(no_registration=True)
    try:
        assert access_needed(other.url, {}) == "sign-in-later"
    finally:
        other.stop()


def test_cancel_and_unknown_ids(home, fake):
    add_claude(home, "signer", {"type": "http", "url": fake.url})
    opened = Opened()
    with page_for(home, opened) as page:
        id = batch_move(page, home, "signer").json()["needs"]["sign_in"]
        page.post("/api/sign-in/start", json={"id": id}, headers=POST)
        assert page.post("/api/sign-in/cancel", json={"id": id}, headers=POST).status_code == 200
        waited = page.post("/api/sign-in/wait", json={"id": id}, headers=POST)
        assert waited.json() == {"state": "cancelled", "detail": "Sign-in was cancelled."}
        for verb in ("start", "wait", "cancel"):
            gone = page.post(f"/api/sign-in/{verb}", json={"id": "nope"}, headers=POST)
            assert gone.status_code == 404


def test_callback_page_needs_no_cookie(home):
    with page_for(home, Opened()) as page:
        app = page.app
    with TestClient(app, base_url=ORIGIN, follow_redirects=False) as stranger:
        back = stranger.get("/sign-in/done?state=unknown&code=x")
        assert back.status_code == 200
        assert (
            "Sign-in did not finish. You can close this tab and try again in Kitden." in back.text
        )
        assert back.headers["cache-control"] == "no-store"
        started = stranger.post("/api/sign-in/start", json={"id": "x"}, headers=POST)
        assert started.status_code == 401


def test_demo_refuses_sign_in(tmp_path):
    from kitden.demo import demo_build
    from kitden.demo.sample import build_demo_home

    home = build_demo_home(tmp_path, "medium")
    app = create_app(demo_build(home), token="tok", port=47800, home=home, demo=True)
    with TestClient(app, base_url=ORIGIN, follow_redirects=False) as page:
        page.get("/?token=tok")
        answer = page.post("/api/sign-in/start", json={"id": "x"}, headers=POST)
    assert answer.status_code == 422


def test_demo_gives_no_own_app_sign_in(tmp_path, name_lookups, monkeypatch):
    import kitden.demo
    from kitden.demo.sample import build_demo_home

    monkeypatch.setattr(kitden.demo, "no_sign_in", lambda url, headers: "sign-in-later")
    name_lookups["status.example.test"] = None
    home = build_demo_home(tmp_path, "medium")
    app = create_app(kitden.demo.demo_build(home), token="tok", port=47800, home=home, demo=True)
    request = {
        "id": "r1",
        "kind": "gateway.add",
        "title": "Add it",
        "targets": [],
        "params": {"server": "test-helper@demo-market/test-status"},
    }
    with TestClient(app, base_url=ORIGIN, follow_redirects=False) as page:
        page.get("/?token=tok")
        answer = page.post("/api/batch/preview", json={"requests": [request]}, headers=POST)
    assert answer.status_code == 422, answer.text
    needs = answer.json()["needs"]
    assert needs["kind"] == "token"
    assert "own_app" not in needs and "sign_in" not in needs and "redirect" not in needs


def test_references_in_counts_sign_in():
    entry = {"url": "https://x", "sign_in": {"keychain": "x/sign-in"}, "headers": {"A": "b"}}
    assert references_in(entry) == [{"keychain": "x/sign-in"}]


def test_removing_a_held_sign_in_server_keeps_its_item_for_undo(home, fake, fake_keychain):
    """As with any secret of a removed server: the item stays, so Undo brings the server back."""
    add_claude(home, "signer", {"type": "http", "url": fake.url})
    opened = Opened()
    with page_for(home, opened) as page:
        id = batch_move(page, home, "signer").json()["needs"]["sign_in"]
        sign_in(page, opened, id)
        change_id = batch_move(page, home, "signer", {"sign_in": id}).json()["id"]
        page.post(f"/api/changes/{change_id}/apply", headers=POST)
        body = {"action": "gateway.remove", "targets": [], "params": {"server": "signer"}}
        removed = page.post("/api/changes/preview", json=body, headers=POST)
        assert removed.status_code == 200, removed.text
        assert "Its secrets stay in your Keychain under kitden." in removed.text
        applied = page.post(f"/api/changes/{removed.json()['id']}/apply", headers=POST)
        assert applied.json()["state"] == "verified", applied.json()
        assert "kitden signer/sign-in" in keychain_items(fake_keychain)


# A held server whose sign-in ended ----------------------------------------------------------


def held_signer(page, home, opened):
    """Move the fake into the gateway with a sign-in, as the owner would."""
    id = batch_move(page, home, "signer").json()["needs"]["sign_in"]
    sign_in(page, opened, id)
    change_id = batch_move(page, home, "signer", {"sign_in": id}).json()["id"]
    applied = page.post(f"/api/changes/{change_id}/apply", headers=POST)
    assert applied.json()["state"] == "verified", applied.json()


def test_signed_out_server_shows_needs(home, fake, monkeypatch):
    add_claude(home, "signer", {"type": "http", "url": fake.url})
    opened = Opened()

    async def signed_out(home, names=None):
        return {"signer": "signer needs sign-in again."}

    monkeypatch.setattr("kitden.web.app.refresh_tools", signed_out)
    with page_for(home, opened) as page:
        held_signer(page, home, opened)
        page.post("/api/gateway/tools/refresh", headers=POST)
        view = page.get("/api/gateway-view").json()
    [kitden] = [g for g in view["gateways"] if g["kind"] == "kitden"]
    [server] = [s for s in kitden["servers"] if s["name"] == "signer"]
    assert server["needs"] == "sign-in"


def test_sign_in_again_updates_the_item(home, fake, fake_keychain):
    add_claude(home, "signer", {"type": "http", "url": fake.url})
    opened = Opened()
    with page_for(home, opened) as page:
        held_signer(page, home, opened)
        before = gateway_file(home).read_text()
        [old] = fake.issued
        offered = page.post("/api/sign-in/offer", json={"server": "signer"}, headers=POST)
        assert offered.status_code == 200, offered.text
        id = offered.json()["id"]
        sign_in(page, opened, id)
        body = {
            "action": "gateway.sign_in",
            "targets": [],
            "params": {"server": "signer", "sign_in": id},
        }
        answer = page.post("/api/changes/preview", json=body, headers=POST)
        assert answer.status_code == 200, answer.text
        applied = page.post(f"/api/changes/{answer.json()['id']}/apply", headers=POST)
        assert applied.json()["state"] == "verified", applied.json()
        stored = json.loads(keychain_items(fake_keychain)["kitden signer/sign-in"])
        assert stored["tokens"]["access_token"] not in (old,)
        assert stored["tokens"]["access_token"] in fake.issued
        assert gateway_file(home).read_text() == before
        undone = page.post(f"/api/changes/{answer.json()['id']}/undo", headers=POST)
        assert undone.status_code == 200, undone.text
        # The old tokens no longer worked: the new ones stay.
        assert "kitden signer/sign-in" in keychain_items(fake_keychain)


def test_offer_answers_the_redirect(home, fake):
    add_claude(home, "signer", {"type": "http", "url": fake.url})
    opened = Opened()
    with page_for(home, opened) as page:
        held_signer(page, home, opened)
        offered = page.post("/api/sign-in/offer", json={"server": "signer"}, headers=POST)
    assert offered.status_code == 200, offered.text
    assert offered.json() == {"id": offered.json()["id"], "redirect": OWN_REDIRECT}


def test_offer_needs_a_held_sign_in_server(home):
    with page_for(home, Opened()) as page:
        answer = page.post("/api/sign-in/offer", json={"server": "nope"}, headers=POST)
    assert answer.status_code == 404


def test_signing_in_again_clears_needs(home, fake, monkeypatch):
    add_claude(home, "signer", {"type": "http", "url": fake.url})
    opened = Opened()
    ended = {"now": True}  # what the server's next tool read says

    async def tools(home, names=None):
        return {"signer": "signer needs sign-in again." if ended["now"] else None}

    def needs(page):
        for _ in range(50):
            view = page.get("/api/gateway-view").json()
            [kitden] = [g for g in view["gateways"] if g["kind"] == "kitden"]
            [server] = [s for s in kitden["servers"] if s["name"] == "signer"]
            if ("needs" in server) == ended["now"]:
                break
            time.sleep(0.02)
        return "needs" in server

    monkeypatch.setattr("kitden.web.app.refresh_tools", tools)
    with page_for(home, opened) as page:
        held_signer(page, home, opened)
        page.post("/api/gateway/tools/refresh", headers=POST)
        assert needs(page)
        id = page.post("/api/sign-in/offer", json={"server": "signer"}, headers=POST).json()["id"]
        sign_in(page, opened, id)
        body = {
            "action": "gateway.sign_in",
            "targets": [],
            "params": {"server": "signer", "sign_in": id},
        }
        change_id = page.post("/api/changes/preview", json=body, headers=POST).json()["id"]
        ended["now"] = False
        page.post(f"/api/changes/{change_id}/apply", headers=POST)
        # Apply asks the server for its tools again, so the card stops saying Needs sign-in.
        assert not needs(page)


def test_sign_in_again_keeps_a_plain_secret_as_it_is(home, fake, fake_keychain):
    """A held server with a plain secret value (not moved to the Keychain yet) keeps it."""
    add_claude(home, "signer", {"type": "http", "url": fake.url})
    opened = Opened()
    with page_for(home, opened) as page:
        held_signer(page, home, opened)
        settings = json.loads(gateway_file(home).read_text())
        settings["servers"]["signer"]["headers"] = {"X-Api-Key": "SENTINEL_PLAIN_KEY"}
        gateway_file(home).write_text(json.dumps(settings))
        id = page.post("/api/sign-in/offer", json={"server": "signer"}, headers=POST).json()["id"]
        sign_in(page, opened, id)
        body = {
            "action": "gateway.sign_in",
            "targets": [],
            "params": {"server": "signer", "sign_in": id},
        }
        answer = page.post("/api/changes/preview", json=body, headers=POST)
        assert answer.status_code == 200, answer.text
        applied = page.post(f"/api/changes/{answer.json()['id']}/apply", headers=POST)
        assert applied.json()["state"] == "verified", applied.json()
        held = load_settings(home)["servers"]["signer"]
        assert held["headers"] == {"X-Api-Key": "SENTINEL_PLAIN_KEY"}
        assert held["sign_in"] == {"keychain": "signer/sign-in"}


def test_a_sign_in_is_kept_when_the_row_comes_back(home, fake):
    """Taken out of the tray and dragged in again, the server uses the sign-in it had."""
    add_claude(home, "signer", {"type": "http", "url": fake.url})
    opened = Opened()
    with page_for(home, opened) as page:
        id = batch_move(page, home, "signer").json()["needs"]["sign_in"]
        sign_in(page, opened, id)
        again = batch_move(page, home, "signer")  # no sign_in: the row is new
        assert again.status_code == 200, again.text
        assert len(opened) == 1


def test_a_kept_sign_in_that_ended_asks_again(home, fake):
    add_claude(home, "signer", {"type": "http", "url": fake.url})
    opened = Opened()
    with page_for(home, opened) as page:
        id = batch_move(page, home, "signer").json()["needs"]["sign_in"]
        sign_in(page, opened, id)
        fake.issued.clear()
        again = batch_move(page, home, "signer")
    assert again.status_code == 422
    needs = again.json()["needs"]
    assert needs["reason"] == "signer needs sign-in."
    assert needs["sign_in"] != id


def test_the_callback_page_does_not_claim_more_than_it_knows(home, fake):
    """The browser comes back before Kitden swaps the code for tokens: it says only that."""
    add_claude(home, "signer", {"type": "http", "url": fake.url})
    opened = Opened()
    with page_for(home, opened) as page:
        id = batch_move(page, home, "signer").json()["needs"]["sign_in"]
        page.post("/api/sign-in/start", json={"id": id}, headers=POST)
        back = come_back(page, opened)
    assert "Back in Kitden. You can close this tab." in back.text
    assert "Signed in" not in back.text


def test_access_kind_offers_sign_in_only_for_a_server_that_has_it(home, fake, monkeypatch):
    add_claude(home, "signer", {"type": "http", "url": fake.url})
    opened = Opened()
    with page_for(home, opened) as page:
        held_signer(page, home, opened)
        asked = page.post("/api/gateway/access-kind", json={"server": "signer"}, headers=POST)
        assert asked.json() == {"kind": "sign-in"}
        monkeypatch.setattr("kitden.changes.actions.access_needed", lambda url, headers: "open")
        asked = page.post("/api/gateway/access-kind", json={"server": "signer"}, headers=POST)
        assert asked.json() == {"kind": "open"}

        def no_answer(url, headers):
            raise OSError("no answer")

        monkeypatch.setattr("kitden.changes.actions.access_needed", no_answer)
        asked = page.post("/api/gateway/access-kind", json={"server": "signer"}, headers=POST)
        assert asked.json() == {"kind": "unknown"}
        nope = page.post("/api/gateway/access-kind", json={"server": "nope"}, headers=POST)
        assert nope.status_code == 404
