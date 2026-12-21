"""Browser sign-in through the MCP authorization flow, with the `mcp` SDK's OAuth client.

Facts this relies on (MCP authorization spec 2026-07-28 and `mcp` 2.3.0, checked 2026-11-02):
- `OAuthClientProvider` is an `httpx2.Auth`. On a 401 it finds the server's protected resource
  metadata and its authorization server, registers the client (dynamic registration), sends the
  person to the authorize page with PKCE S256 and `resource`, checks `state` and `iss`, and swaps
  the code for tokens. Kitden gives it a redirect handler (open the browser) and a callback
  handler (wait for Kitden's own `/sign-in/done`).
- Kitden has no public HTTPS address for a Client ID Metadata Document, so it registers
  dynamically; a server without that (`CannotSignIn`) needs the person's own app (`Client`).
- Local clients register with `application_type: "native"`, the SDK's default.

The SDK's error text may hold a token response, so it is never passed on: every reason is one of
`kitden.sign_in`'s sentences.
"""

import asyncio
import contextlib
import json
import logging
import sys
from dataclasses import dataclass, field
from urllib.parse import parse_qs, urlsplit

import anyio.to_thread
import httpx2
from mcp.client.auth import (
    AuthorizationCodeResult,
    OAuthClientProvider,
    OAuthFlowError,
    OAuthRegistrationError,
)
from mcp.shared.auth import (
    OAuthClientInformationFull,
    OAuthClientMetadata,
    OAuthMetadata,
    OAuthToken,
)
from mcp.shared.auth_utils import calculate_token_expiry
from pydantic import AnyUrl, ValidationError

from kitden import sign_in
from kitden.local_gateway import keychain
from kitden.sign_in import SignIn, SignIns

SECONDS = 10  # for each request of the flow; the person in the browser has sign_in.TIMEOUT

# The HTTP library logs each request with its full address, and the MCP client logs a failed
# sign-in with its exception, which may hold a token response; an address may hold a token too.
# Kitden says its own plain words instead, on the page and in the gateway.
for _logger in ("httpx2", "mcp.client"):
    logging.getLogger(_logger).setLevel(logging.CRITICAL)


class CannotSignIn(Exception):
    """The server offers sign-in, but Kitden cannot register as its client."""


class _Denied(Exception):
    """The browser came back without a code."""


class _NoBrowser(Exception):
    """The browser could not be opened."""


class MemoryStorage:
    """The SDK's token storage, in memory: a sign-in waits here until Apply."""

    def __init__(self) -> None:
        self.tokens: OAuthToken | None = None
        self.client: OAuthClientInformationFull | None = None

    async def get_tokens(self) -> OAuthToken | None:
        return self.tokens

    async def set_tokens(self, tokens: OAuthToken) -> None:
        self.tokens = tokens

    async def get_client_info(self) -> OAuthClientInformationFull | None:
        return self.client

    async def set_client_info(self, client_info: OAuthClientInformationFull) -> None:
        self.client = client_info


@dataclass(frozen=True)
class Client:
    """The person's own OAuth app, for a server Kitden cannot register with. Passed to `start`
    only, never kept on the `SignIn` record."""

    id: str
    secret: str | None = field(repr=False)


def secret_of(
    tokens: OAuthToken, client: OAuthClientInformationFull | None, metadata: dict | None = None
) -> str:
    """The Keychain item's JSON: the tokens, when they end, the client registration that a
    refresh needs, and the server's URLs (`server_urls`) when known."""
    data = {
        "tokens": tokens.model_dump(mode="json", exclude_none=True),
        "expires_at": calculate_token_expiry(tokens.expires_in),
        "client": client.model_dump(mode="json", exclude_none=True) if client else None,
    }
    if metadata is not None:
        data["metadata"] = metadata
    return json.dumps(data)


def server_urls(meta: OAuthMetadata | None) -> dict | None:
    """The authorization server's issuer, authorize and token URLs: what a refresh in a new
    gateway process needs. Not the whole document, which may pass the Keychain's line limit."""
    if meta is None:
        return None
    return {
        "issuer": str(meta.issuer),
        "authorization_endpoint": str(meta.authorization_endpoint),
        "token_endpoint": str(meta.token_endpoint),
    }


def _auth_method(client: Client, meta: OAuthMetadata | None) -> str:
    """How the token request sends the secret: Basic when the server lists it or lists nothing
    (RFC 8414's default), else in the body; nothing without a secret."""
    if not client.secret:
        return "none"
    listed = meta.token_endpoint_auth_methods_supported if meta else None
    if not listed or "client_secret_basic" in listed:
        return "client_secret_basic"
    return "client_secret_post"


def client_metadata(redirect_uri: str) -> OAuthClientMetadata:
    return OAuthClientMetadata(
        client_name="Kitden",
        redirect_uris=[AnyUrl(redirect_uri)],
        grant_types=["authorization_code", "refresh_token"],
        response_types=["code"],
        token_endpoint_auth_method="none",  # noqa: S106 - a public client: no secret
    )


async def start(
    record: SignIn, redirect_uri: str, open_browser, client: Client | None = None
) -> None:
    """Start the flow; return once the browser shows the sign-in page. Raises CannotSignIn, or
    ValueError with the reason when it fails before the browser. A second start while one runs
    joins it, so one press opens one browser tab, and its `client` is dropped. With a client
    the caller passes the localhost redirect that the person's app has."""
    if record.starting is not None and not record.starting.done():
        return await asyncio.shield(record.starting)
    record.starting = asyncio.ensure_future(_start(record, redirect_uri, open_browser, client))
    return await asyncio.shield(record.starting)


async def _start(record: SignIn, redirect_uri: str, open_browser, client: Client | None) -> None:
    if record.task is not None and not record.task.done():
        cancel(record)
        await asyncio.wait({record.task})
    record.state, record.reason, record.cancelled = "new", None, False
    record.flow_state = None
    record.code = asyncio.get_running_loop().create_future()
    opened = asyncio.Event()
    record.task = asyncio.create_task(_run(record, redirect_uri, open_browser, opened, client))
    shown = asyncio.create_task(opened.wait())
    await asyncio.wait({record.task, shown}, return_when=asyncio.FIRST_COMPLETED)
    shown.cancel()
    if opened.is_set():
        return
    problem = record.task.result()
    if isinstance(problem, CannotSignIn):
        raise problem
    raise ValueError(record.reason or sign_in.NOT_FINISHED.format(name=record.name))


async def _run(
    record: SignIn, redirect_uri: str, open_browser, opened: asyncio.Event, client: Client | None
):
    """The flow itself, as a task. Returns CannotSignIn when registration fails, else None.
    With a client the SDK finds it stored, so it registers nothing."""
    from kitden.changes.actions import initialize_body  # the page has it loaded; the gateway not

    storage = MemoryStorage()
    if client is not None:
        storage.client = OAuthClientInformationFull(
            client_id=client.id,
            client_secret=client.secret,
            redirect_uris=[AnyUrl(redirect_uri)],
            grant_types=["authorization_code", "refresh_token"],
            response_types=["code"],
            token_endpoint_auth_method="none",  # noqa: S106 - set once the metadata is known
        )

    async def redirect(url: str) -> None:
        if client is not None and storage.client is not None:
            # The SDK has the server's metadata by now; the code exchange comes after this.
            meta = provider.context.oauth_metadata
            storage.client.issuer = str(meta.issuer) if meta else None
            storage.client.token_endpoint_auth_method = _auth_method(client, meta)
        record.flow_state = parse_qs(urlsplit(url).query).get("state", [""])[0]
        if await asyncio.to_thread(open_browser, url) is False:
            raise _NoBrowser()
        record.state = "waiting"
        opened.set()

    async def callback() -> AuthorizationCodeResult:
        return await record.code

    provider = OAuthClientProvider(
        server_url=record.url,
        client_metadata=client_metadata(redirect_uri),
        storage=storage,
        redirect_handler=redirect,
        callback_handler=callback,
    )
    fail = sign_in.NOT_FINISHED.format(name=record.name)
    try:
        async with asyncio.timeout(sign_in.TIMEOUT):
            async with httpx2.AsyncClient(
                auth=provider, headers={"User-Agent": "kitden"}, timeout=SECONDS, trust_env=False
            ) as http:
                answer = await http.post(
                    record.url,
                    json=initialize_body(),
                    headers={"Accept": "application/json, text/event-stream"},
                )
        if answer.status_code == 200 and storage.tokens is not None:
            record.access_token = storage.tokens.access_token
            urls = server_urls(provider.context.oauth_metadata)
            record.secret = secret_of(storage.tokens, storage.client, urls)
            record.state = "done"
            return None
    except TimeoutError:
        fail = sign_in.TIMED_OUT if opened.is_set() else fail
    except asyncio.CancelledError:
        fail = sign_in.CANCELLED if record.cancelled else fail
    except _NoBrowser:
        fail = sign_in.NO_BROWSER
    except (OAuthRegistrationError, OAuthFlowError):
        # Before the browser: Kitden cannot register, or the server's metadata is not what the
        # spec asks. A token then, not a dead end. After it, or with the person's own app: the
        # sign-in did not finish.
        from kitden.changes.actions import SIGN_IN_LATER

        if not opened.is_set() and client is None:
            record.state, record.reason = "failed", SIGN_IN_LATER.format(name=record.name)
            return CannotSignIn(record.reason)
    except Exception:  # noqa: BLE001, S110 - its text may hold a token; the reason says it
        pass
    record.state, record.reason = "failed", fail
    return None


def finish(signins: SignIns, query: dict) -> bool:
    """The browser is back at Kitden's `/sign-in/done`: hand the code to the flow that waits for
    it, by its `state`. False when no flow waits for that state."""
    record = signins.by_state(str(query.get("state") or ""))
    if record is None or record.state != "waiting" or record.code is None or record.code.done():
        return False
    if query.get("code"):
        result = AuthorizationCodeResult(
            code=str(query["code"]), state=str(query["state"]), iss=query.get("iss")
        )
        record.code.set_result(result)
    else:
        record.code.set_exception(_Denied())
    return True


def cancel(record: SignIn) -> None:
    """Stop a running flow; its wait answers "cancelled"."""
    if record.task is not None and not record.task.done():
        record.cancelled = True
        record.task.cancel()


async def wait(record: SignIn) -> dict:
    """When the flow ends: {"state": "done"}, or "failed" / "cancelled" with the reason."""
    if record.state == "done":
        return {"state": "done"}
    if record.task is not None:
        await asyncio.wait({record.task})
    if record.state == "done":
        return {"state": "done"}
    state = "cancelled" if record.cancelled else "failed"
    return {
        "state": state,
        "detail": record.reason or sign_in.NOT_FINISHED.format(name=record.name),
    }


# The gateway: a sign-in kept in the Keychain ------------------------------------------------

# Never sent: a stored sign-in has its client already, and the gateway never opens a browser.
NO_REDIRECT = "http://127.0.0.1/sign-in/done"


class SignedOut(Exception):
    """The stored sign-in no longer works: the server wants the person to sign in again."""


class KeychainStorage:
    """The SDK's token storage for the gateway: the one Keychain item `<server>/sign-in`. A
    refresh writes the new tokens back; `raw` is the item as it was read."""

    def __init__(self, name: str, ref: dict, run: keychain.Runner | None = None) -> None:
        self.name, self.ref, self.run = name, ref, run or keychain.run_security
        self.raw: str | None = None
        self.expires_at: float | None = None
        self.tokens: OAuthToken | None = None
        self.client: OAuthClientInformationFull | None = None
        self.metadata: dict | None = None  # the server's URLs; an older item has none

    async def read(self) -> str | None:
        return await anyio.to_thread.run_sync(keychain.read, self.ref, self.run)

    async def get_tokens(self) -> OAuthToken | None:
        self.raw = await self.read()
        data = json.loads(self.raw) if self.raw else {}
        self.expires_at = data.get("expires_at")
        self.tokens = OAuthToken.model_validate(data["tokens"]) if data.get("tokens") else None
        client = data.get("client")
        self.client = OAuthClientInformationFull.model_validate(client) if client else None
        self.metadata = data.get("metadata")
        return self.tokens

    async def get_client_info(self) -> OAuthClientInformationFull | None:
        return self.client

    async def set_tokens(self, tokens: OAuthToken) -> None:
        self.tokens = tokens
        secret = secret_of(tokens, self.client, self.metadata)
        try:
            server, _, key = self.ref["keychain"].rpartition("/")
            await anyio.to_thread.run_sync(keychain.store, server, key, secret, self.run)
            self.raw = secret
        except keychain.TooLong:
            # `store` writes nothing it refuses, so the sign-in stored before stays.
            print(
                f"Kitden could not save the new sign-in of {self.name}: it is too long for the "
                f"Keychain. {keychain.IN_A_HEADER.format(server=self.name)}",
                file=sys.stderr,
            )
        except keychain.KeychainError as error:
            print(f"Kitden could not save the new sign-in of {self.name}. {error}", file=sys.stderr)

    async def set_client_info(self, client_info: OAuthClientInformationFull) -> None:
        self.client = client_info


class StoredSignIn(OAuthClientProvider):
    """The SDK's OAuth client on a stored sign-in. It refreshes before the token ends; when
    only a new sign-in would help, it sets `signed_out` and raises SignedOut."""

    def __init__(self, name: str, url: str, ref: dict, run: keychain.Runner | None = None):
        self.storage = KeychainStorage(name, ref, run)
        self.signed_out = False

        async def redirect(_: str) -> None:
            self.signed_out = True
            raise SignedOut()

        async def callback() -> AuthorizationCodeResult:
            raise SignedOut()

        super().__init__(
            server_url=url,
            client_metadata=client_metadata(NO_REDIRECT),
            storage=self.storage,
            redirect_handler=redirect,
            callback_handler=callback,
        )

    async def _initialize(self) -> None:
        # The SDK loads the stored tokens but not when they end (mcp 2.3.0, checked
        # 2026-11-02), so it would send an ended token and start a new sign-in on the 401
        # instead of refreshing first. test_expiry_restored_on_load pins this.
        await super()._initialize()
        self.context.token_expiry_time = self.storage.expires_at
        # Without the server's metadata the SDK refreshes at `<server origin>/token`; the stored
        # URLs send it to the real token endpoint. A broken entry is ignored, like a missing one.
        if self.storage.metadata:
            with contextlib.suppress(ValidationError):
                self.context.oauth_metadata = OAuthMetadata.model_validate(self.storage.metadata)
        # mcp 2.4 refreshes only a token bound to an issuer (checked 2026-12-20). An item saved
        # before Kitden kept the server's URLs has neither: bind it to `<server origin>/token`,
        # where a refresh always went. A server that names another issuer then gets a new sign-in.
        tokens, client = self.context.current_tokens, self.context.client_info
        if tokens and tokens.bound_issuer is None and self.context.oauth_metadata is None:
            tokens.bound_issuer = self._get_token_endpoint()
            tokens.bound_client_id = client.client_id if client else None
