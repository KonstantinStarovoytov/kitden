"""The browser sign-in flow (Part 3b), run against a local fake OAuth server."""

import asyncio
import json

import pytest

from kitden import sign_in
from kitden.changes.actions import SIGN_IN_LATER
from kitden.sign_in import SignIns
from tests.unit.fake_oauth import FakeOAuth, back_query, browser

pytestmark = pytest.mark.anyio

REDIRECT = "http://127.0.0.1:47800/sign-in/done"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def fake():
    server = FakeOAuth()
    yield server
    server.stop()


def oauth():
    from kitden.local_gateway import oauth as module

    return module


class Browser:
    """Records the addresses Kitden opens; `back()` gives where the last one sends the person."""

    def __init__(self):
        self.opened = []

    def __call__(self, url):
        self.opened.append(url)

    def back(self):
        return back_query(browser(self.opened[-1]))


async def test_sign_in_finishes(fake):
    signins, opened = SignIns(), Browser()
    record = signins.get(signins.offer(fake.url, "neon"))
    await oauth().start(record, REDIRECT, opened)
    assert "code_challenge_method=S256" in opened.opened[0]
    assert "resource=" in opened.opened[0]
    query = await asyncio.to_thread(opened.back)
    assert oauth().finish(signins, query) is True
    assert await oauth().wait(record) == {"state": "done"}
    done = signins.get(record.id)
    assert done.state == "done" and done.url == fake.url
    assert done.access_token in fake.issued
    stored = json.loads(done.secret)
    assert stored["tokens"]["access_token"] == done.access_token
    assert stored["expires_at"] is not None
    assert stored["client"]["client_id"].startswith("client-")
    assert stored["metadata"]["token_endpoint"] == f"{fake.base}/token"


async def test_offer_gives_one_id_per_address(fake):
    signins = SignIns()
    assert signins.offer(fake.url, "neon") == signins.offer(fake.url, "neon")
    assert signins.offer(fake.url, "neon") != signins.offer(fake.base + "/other", "neon")
    assert signins.get(signins.offer(fake.url, "neon")).state == "new"


async def test_no_registration_cannot_sign_in():
    fake = FakeOAuth(no_registration=True)
    try:
        signins, opened = SignIns(), Browser()
        record = signins.get(signins.offer(fake.url, "neon"))
        with pytest.raises(oauth().CannotSignIn) as refused:
            await oauth().start(record, REDIRECT, opened)
        assert str(refused.value) == SIGN_IN_LATER.format(name="neon")
        assert opened.opened == []
    finally:
        fake.stop()


async def test_cancel_ends_the_wait(fake):
    signins, opened = SignIns(), Browser()
    record = signins.get(signins.offer(fake.url, "neon"))
    await oauth().start(record, REDIRECT, opened)
    oauth().cancel(record)
    assert await oauth().wait(record) == {"state": "cancelled", "detail": "Sign-in was cancelled."}


async def test_denied_or_unknown_callback():
    fake = FakeOAuth(deny=True)
    try:
        signins, opened = SignIns(), Browser()
        record = signins.get(signins.offer(fake.url, "neon"))
        await oauth().start(record, REDIRECT, opened)
        assert oauth().finish(signins, {"state": "nope", "code": "x"}) is False
        query = await asyncio.to_thread(opened.back)
        assert "error" in query
        assert oauth().finish(signins, query) is True
        answer = await oauth().wait(record)
        assert answer == {"state": "failed", "detail": "neon did not finish sign-in."}
    finally:
        fake.stop()


async def test_two_flows_get_their_own_callbacks(fake):
    other = FakeOAuth()
    try:
        signins = SignIns()
        first, second = Browser(), Browser()
        one = signins.get(signins.offer(fake.url, "one"))
        two = signins.get(signins.offer(other.url, "two"))
        await oauth().start(one, REDIRECT, first)
        await oauth().start(two, REDIRECT, second)
        assert oauth().finish(signins, await asyncio.to_thread(second.back))
        assert oauth().finish(signins, await asyncio.to_thread(first.back))
        assert await oauth().wait(one) == {"state": "done"}
        assert await oauth().wait(two) == {"state": "done"}
        assert (one.state, one.url) == ("done", fake.url)
        assert (two.state, two.url) == ("done", other.url)
        assert one.access_token in fake.issued
        assert two.access_token in other.issued
    finally:
        other.stop()


async def test_times_out(fake, monkeypatch):
    monkeypatch.setattr(sign_in, "TIMEOUT", 0.2)
    signins, opened = SignIns(), Browser()
    record = signins.get(signins.offer(fake.url, "neon"))
    await oauth().start(record, REDIRECT, opened)
    answer = await oauth().wait(record)
    assert answer == {"state": "failed", "detail": "Sign-in did not finish in 5 minutes."}


async def test_no_secret_in_reasons():
    fake = FakeOAuth(token_error_body='{"error":"x","token":"SENTINEL_SECRET"}')
    try:
        signins, opened = SignIns(), Browser()
        record = signins.get(signins.offer(fake.url, "neon"))
        await oauth().start(record, REDIRECT, opened)
        oauth().finish(signins, await asyncio.to_thread(opened.back))
        answer = await oauth().wait(record)
        assert answer["state"] == "failed"
        assert "SENTINEL" not in json.dumps(answer)
        assert "SENTINEL" not in repr(record)
    finally:
        fake.stop()


async def test_the_sdks_error_text_never_reaches_the_log(capfd):
    """The SDK logs a failed flow with its exception, which may hold a token response."""
    import logging

    fake = FakeOAuth(token_error_body='{"error":"x","token":"SENTINEL_SECRET_LOG"}')
    root = logging.getLogger()
    handler = logging.StreamHandler()  # to stderr, as a terminal would show it
    root.addHandler(handler)
    try:
        signins, opened = SignIns(), Browser()
        record = signins.get(signins.offer(fake.url, "neon"))
        await oauth().start(record, REDIRECT, opened)
        oauth().finish(signins, await asyncio.to_thread(opened.back))
        await oauth().wait(record)
    finally:
        root.removeHandler(handler)
        fake.stop()
    out, err = capfd.readouterr()
    assert "SENTINEL" not in out + err
    assert "OAuth flow error" not in out + err


async def test_two_starts_at_once_open_one_browser(fake):
    signins, opened = SignIns(), Browser()
    record = signins.get(signins.offer(fake.url, "neon"))
    await asyncio.gather(
        oauth().start(record, REDIRECT, opened), oauth().start(record, REDIRECT, opened)
    )
    assert len(opened.opened) == 1
    oauth().finish(signins, await asyncio.to_thread(opened.back))
    assert await oauth().wait(record) == {"state": "done"}


async def test_offer_gives_a_new_id_once_a_sign_in_is_done(fake):
    signins, opened = SignIns(), Browser()
    first = signins.offer(fake.url, "neon")
    record = signins.get(first)
    await oauth().start(record, REDIRECT, opened)
    oauth().finish(signins, await asyncio.to_thread(opened.back))
    await oauth().wait(record)
    assert signins.offer(fake.url, "neon") != first
    assert signins.kept(fake.url) is record


async def test_a_browser_that_does_not_open_fails_at_once(fake):
    signins = SignIns()
    record = signins.get(signins.offer(fake.url, "neon"))
    with pytest.raises(ValueError) as refused:
        await oauth().start(record, REDIRECT, lambda url: False)
    assert str(refused.value) == "Kitden could not open the browser."


async def test_cancel_before_the_browser_opens_ends_the_start(fake, monkeypatch):
    signins = SignIns()
    record = signins.get(signins.offer(fake.url, "neon"))
    held = asyncio.Event()

    def slow_browser(url):
        return True

    async def slow(*args, **kwargs):
        await held.wait()

    monkeypatch.setattr(oauth().httpx2.AsyncClient, "post", slow)
    starting = asyncio.create_task(oauth().start(record, REDIRECT, slow_browser))
    await asyncio.sleep(0.05)
    oauth().cancel(record)
    with pytest.raises(ValueError) as refused:
        await starting
    assert str(refused.value) == "Sign-in was cancelled."
    assert await oauth().wait(record) == {"state": "cancelled", "detail": "Sign-in was cancelled."}


async def test_a_sign_in_that_fails_before_the_browser_gives_the_token_field():
    """Its metadata is not what the MCP spec asks (here the issuer names another server): a
    token, not a dead end."""
    fake = FakeOAuth()
    fake.wrong_issuer = True
    try:
        signins, opened = SignIns(), Browser()
        record = signins.get(signins.offer(fake.url, "neon"))
        with pytest.raises(oauth().CannotSignIn):
            await oauth().start(record, REDIRECT, opened)
        assert opened.opened == []
    finally:
        fake.stop()


OWN_REDIRECT = "http://localhost:47800/sign-in/done"


async def own_app_sign_in(fake, client):
    """Sign in to `fake` with the given client, to the end; the record."""
    signins, opened = SignIns(), Browser()
    record = signins.get(signins.offer(fake.url, "neon"))
    await oauth().start(record, OWN_REDIRECT, opened, client=client)
    assert oauth().finish(signins, await asyncio.to_thread(opened.back)) is True
    assert await oauth().wait(record) == {"state": "done"}
    return record


def code_exchange(fake):
    """The form and Authorization header of the code's token request."""
    return next(
        (form, header)
        for form, header in fake.token_requests
        if form.get("grant_type") == "authorization_code"
    )


async def test_own_app_signs_in_without_registration():
    fake = FakeOAuth(
        no_registration=True,
        token_path="/oauth/token",
        client_secret="s3",
        auth_methods=["client_secret_post"],
    )
    try:
        record = await own_app_sign_in(fake, oauth().Client("app-1", "s3"))
        query = fake.authorize_queries[-1]
        assert query["client_id"] == "app-1"
        assert query["redirect_uri"] == OWN_REDIRECT
        form, header = code_exchange(fake)
        assert form["client_secret"] == "s3"
        assert not (header or "").startswith("Basic ")
        stored = json.loads(record.secret)
        assert stored["client"]["client_id"] == "app-1"
        assert stored["client"]["client_secret"] == "s3"
        assert stored["client"]["token_endpoint_auth_method"] == "client_secret_post"
        assert stored["client"]["issuer"] == f"{fake.base}/"
        assert stored["metadata"]["token_endpoint"] == f"{fake.base}/oauth/token"
    finally:
        fake.stop()


@pytest.mark.parametrize("methods", [["client_secret_basic", "client_secret_post"], None])
async def test_own_app_sends_the_secret_by_basic_when_listed_or_unlisted(methods):
    fake = FakeOAuth(no_registration=True, client_secret="s3", auth_methods=methods)
    try:
        await own_app_sign_in(fake, oauth().Client("app-1", "s3"))
        form, header = code_exchange(fake)
        assert header is not None and header.startswith("Basic ")
        assert "client_secret" not in form
    finally:
        fake.stop()


async def test_own_app_without_a_secret_sends_none():
    fake = FakeOAuth(no_registration=True)
    try:
        record = await own_app_sign_in(fake, oauth().Client("app-1", None))
        form, header = code_exchange(fake)
        assert "client_secret" not in form
        assert header is None
        assert json.loads(record.secret)["client"]["token_endpoint_auth_method"] == "none"
    finally:
        fake.stop()


async def test_own_app_failure_before_the_browser_is_not_cannot():
    """As test_a_sign_in_that_fails_before_the_browser_gives_the_token_field (with no metadata
    at all the SDK guesses `/authorize` and opens the browser)."""
    fake = FakeOAuth(no_registration=True)
    fake.wrong_issuer = True
    try:
        signins, opened = SignIns(), Browser()
        record = signins.get(signins.offer(fake.url, "neon"))
        with pytest.raises(ValueError) as refused:
            await oauth().start(record, OWN_REDIRECT, opened, client=oauth().Client("app-1", "s3"))
        assert not isinstance(refused.value, oauth().CannotSignIn)
        assert str(refused.value) == sign_in.NOT_FINISHED.format(name="neon")
        assert opened.opened == []
    finally:
        fake.stop()


async def test_the_client_is_not_kept_on_the_record():
    # A long secret: random ids on the record could hold a short one by chance.
    secret = "s3-SENTINEL-CLIENT-SECRET"
    fake = FakeOAuth(no_registration=True, client_secret=secret)
    try:
        record = await own_app_sign_in(fake, oauth().Client("app-1", secret))
        assert secret not in repr(record)
        for name, value in vars(record).items():
            if name != "secret":
                assert secret not in repr(value), name
    finally:
        fake.stop()


def test_the_client_secret_is_not_in_its_repr():
    assert "s3" not in repr(oauth().Client("app-1", "s3"))
