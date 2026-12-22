"""Single sign-on, against a small OpenID Connect provider running in the test."""

import base64
import hashlib
import json
import threading
import time
import uuid
from collections.abc import AsyncIterator, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from httpx2 import ASGITransport, AsyncClient, Response
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from oacs.main import create_app
from oacs.settings import Settings
from tests.api_users import add_user

SSO = "/api/v1/auth/sso"
CALLBACK = "http://test/api/v1/auth/sso/callback"


class Provider:
    """Accepts one code, "good", and checks the request as a real provider would."""

    def __init__(self) -> None:
        self.challenge = ""
        self.claims: dict[str, Any] = {}
        provider = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                self.reply(
                    200,
                    {
                        "issuer": provider.url,
                        "authorization_endpoint": f"{provider.url}/authorize",
                        "token_endpoint": f"{provider.url}/token",
                    },
                )

            def do_POST(self) -> None:
                body = self.rfile.read(int(self.headers["Content-Length"])).decode()
                form = {k: v[0] for k, v in parse_qs(body).items()}
                digest = hashlib.sha256(form["code_verifier"].encode()).digest()
                expected = "Basic " + base64.b64encode(b"oacs-web:s3cret").decode()
                ok = (
                    form["code"] == "good"
                    and form["redirect_uri"] == CALLBACK
                    and base64.urlsafe_b64encode(digest).rstrip(b"=").decode() == provider.challenge
                    and self.headers["Authorization"] == expected
                )
                payload = base64.urlsafe_b64encode(json.dumps(provider.claims).encode())
                token = f"e30.{payload.rstrip(b'=').decode()}.sig"
                self.reply(*((200, {"id_token": token}) if ok else (400, {"error": "bad"})))

            def reply(self, status: int, body: dict[str, Any]) -> None:
                self.send_response(status)
                self.end_headers()
                self.wfile.write(json.dumps(body).encode())

            def log_message(self, *_: object) -> None:
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def visit(self, location: str, address: str, **claims: Any) -> str:
        """Sign in at the provider. Returns the state to send back."""
        query = {k: v[0] for k, v in parse_qs(urlsplit(location).query).items()}
        assert query["code_challenge_method"] == "S256"
        assert query["redirect_uri"] == CALLBACK
        self.challenge = query["code_challenge"]
        self.claims = {
            "iss": self.url,
            "aud": "oacs-web",
            "exp": int(time.time()) + 300,
            "nonce": query["nonce"],
            "email": address,
        } | claims
        return query["state"]


@pytest.fixture
def provider() -> Iterator[Provider]:
    provider = Provider()
    thread = threading.Thread(target=provider.server.serve_forever, daemon=True)
    thread.start()
    yield provider
    provider.server.shutdown()
    provider.server.server_close()


@pytest.fixture
async def sso_client(provider: Provider, database_url: str) -> AsyncIterator[AsyncClient]:
    app = create_app(
        Settings(
            environment="test",
            log_json=False,
            realtime_enabled=False,
            database_url=database_url,
            sso_issuer=provider.url,
            sso_client_id="oacs-web",
            sso_client_secret="s3cret",
            sso_redirect_url=CALLBACK,
            _env_file=None,
        )
    )
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test"
        ) as client,
    ):
        yield client


async def account(database_url: str, **values: object) -> str:
    """A viewer with an email address. Returns the address."""
    user_id, username = await add_user(database_url, "viewer")
    email = f"{username}@example.com"
    engine = create_async_engine(database_url)
    async with engine.begin() as conn:
        for column, value in ({"email": email} | values).items():
            await conn.execute(
                text(f"UPDATE users SET {column} = :v WHERE id = :id"),  # noqa: S608
                {"v": value, "id": uuid.UUID(user_id)},
            )
    await engine.dispose()
    return email


async def come_back(client: AsyncClient, state: str, code: str = "good") -> Response:
    return await client.get(f"{SSO}/callback", params={"code": code, "state": state})


@pytest.mark.db
async def test_sign_in(sso_client: AsyncClient, provider: Provider, database_url: str) -> None:
    # A temporary password is not their concern here: they did not use one.
    email = await account(database_url, must_change_password=True)
    assert (await sso_client.get(SSO)).json()["enabled"] is True
    start = await sso_client.get(f"{SSO}/login")
    assert start.status_code == 303
    assert "httponly" in start.headers["set-cookie"].lower()
    state = provider.visit(start.headers["location"], email.upper())

    done = await come_back(sso_client, state)
    assert (done.status_code, done.headers["location"]) == (303, "/")
    me = await sso_client.get("/api/v1/auth/me")
    assert me.json()["user"]["email"] == email
    assert me.json()["user"]["must_change_password"] is False
    assert (await sso_client.get("/api/v1/alarms")).status_code == 200

    # The same answer cannot be used again.
    sso_client.cookies.delete("oacs_session")
    assert (await come_back(sso_client, state)).headers["location"] == "/?sso_error=failed"
    assert (await sso_client.get("/api/v1/auth/me")).status_code == 401


@pytest.mark.db
@pytest.mark.parametrize(
    ("claims", "code"),
    [
        ({"iss": "https://evil.example"}, "failed"),
        ({"aud": "another-app"}, "failed"),
        ({"aud": ["oacs-web", "x"], "azp": "x"}, "failed"),
        ({"exp": 1_000_000}, "failed"),
        ({"nonce": "another"}, "failed"),
        ({"email_verified": False}, "failed"),
        ({"email": None}, "failed"),
        ({"email": "nobody@example.com"}, "no_account"),
    ],
)
async def test_refused_tokens(
    sso_client: AsyncClient,
    provider: Provider,
    database_url: str,
    claims: dict[str, Any],
    code: str,
) -> None:
    email = await account(database_url)
    start = await sso_client.get(f"{SSO}/login")
    state = provider.visit(start.headers["location"], email, **claims)
    done = await come_back(sso_client, state)
    assert done.headers["location"] == f"/?sso_error={code}"
    assert "oacs_session" not in sso_client.cookies


@pytest.mark.db
async def test_other_failures(
    sso_client: AsyncClient, provider: Provider, database_url: str
) -> None:
    disabled = await account(database_url, is_active=False)
    start = await sso_client.get(f"{SSO}/login")
    state = provider.visit(start.headers["location"], disabled)
    assert (await come_back(sso_client, state)).headers["location"].endswith("=disabled")

    # A link from someone else's sign-in: this browser did not start it.
    email = await account(database_url)
    start = await sso_client.get(f"{SSO}/login")
    provider.visit(start.headers["location"], email)
    assert (await come_back(sso_client, "forged")).headers["location"].endswith("=failed")

    start = await sso_client.get(f"{SSO}/login")
    state = provider.visit(start.headers["location"], email)
    bad = await come_back(sso_client, state, code="bad")
    assert bad.headers["location"].endswith("=unavailable")

    cancelled = await sso_client.get(f"{SSO}/callback", params={"error": "access_denied"})
    assert cancelled.headers["location"].endswith("=cancelled")
    assert "oacs_session" not in sso_client.cookies


async def test_off_by_default(client: AsyncClient) -> None:
    assert (await client.get(SSO)).json()["enabled"] is False
    assert (await client.get(f"{SSO}/login")).status_code == 404
    assert (await client.get(f"{SSO}/callback?code=x&state=y")).status_code == 404


def test_settings_are_checked() -> None:
    with pytest.raises(ValidationError, match="OACS_SSO_CLIENT_ID"):
        Settings(sso_issuer="https://login.example", _env_file=None)
    with pytest.raises(ValidationError, match="HTTPS"):
        Settings(
            environment="production",
            database_password="a-real-one",
            sso_issuer="http://login.example",
            sso_client_id="x",
            sso_redirect_url="https://oacs.example/api/v1/auth/sso/callback",
            _env_file=None,
        )
