"""The auth endpoints end to end: cookie, protection, time-outs, and what reaches the database.

These requests commit for real, so each test makes its own uniquely named user.
"""

import uuid
from collections.abc import AsyncIterator

import pytest
from httpx2 import AsyncClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from oacs.models.auth import AuthEvent, Session, User
from oacs.services.auth.users import create_user

pytestmark = pytest.mark.db

PASSWORD = "correct horse battery"


@pytest.fixture
async def committed(database_url: str) -> AsyncIterator[AsyncConnection]:
    """A connection that sees what the app committed (autocommit, outside any test txn)."""
    engine = create_async_engine(database_url, isolation_level="AUTOCOMMIT")
    async with engine.connect() as connection:
        yield connection
    await engine.dispose()


@pytest.fixture
async def username(database_url: str) -> str:
    from sqlalchemy.ext.asyncio import AsyncSession

    name = f"api-{uuid.uuid4().hex[:10]}"
    engine = create_async_engine(database_url)
    async with AsyncSession(engine) as session, session.begin():
        await create_user(session, username=name, display_name="API User", password=PASSWORD)
    await engine.dispose()
    return name


async def login(client: AsyncClient, username: str, password: str = PASSWORD) -> object:
    return await client.post(
        "/api/v1/auth/login", json={"username": username, "password": password}
    )


async def test_login_sets_a_safe_cookie(db_client: AsyncClient, username: str) -> None:
    response = await db_client.post(
        "/api/v1/auth/login", json={"username": username, "password": PASSWORD}
    )
    assert response.status_code == 200

    body = response.json()
    assert body["user"]["username"] == username
    assert body["session"]["idle_timeout_seconds"] == 30 * 60
    assert response.headers["cache-control"] == "no-store"

    cookie = response.headers["set-cookie"].lower()
    assert cookie.startswith("oacs_session=")
    for attribute in ("httponly", "samesite=strict", "path=/api", "max-age=3600"):
        assert attribute in cookie
    assert "secure" not in cookie  # plain HTTP in the test environment only
    assert "token" not in body  # the token is only in the cookie


async def test_me_needs_a_session(db_client: AsyncClient) -> None:
    response = await db_client.get("/api/v1/auth/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_authenticated"


async def test_me_after_login(db_client: AsyncClient, username: str) -> None:
    await login(db_client, username)
    response = await db_client.get("/api/v1/auth/me")
    assert response.status_code == 200
    assert response.json()["user"]["username"] == username


async def test_logout_ends_the_session(
    db_client: AsyncClient, username: str, committed: AsyncConnection
) -> None:
    await login(db_client, username)
    token = db_client.cookies["oacs_session"]

    response = await db_client.post("/api/v1/auth/logout")
    assert response.status_code == 204
    assert 'oacs_session=""' in response.headers["set-cookie"]

    # The old token is dead even if a copy of the cookie is replayed.
    db_client.cookies.set("oacs_session", token, path="/api")
    assert (await db_client.get("/api/v1/auth/me")).status_code == 401
    reason = await committed.scalar(
        select(Session.revoked_reason)
        .join(User, Session.user_id == User.id)
        .where(User.username == username)
    )
    assert reason == "logout"


async def test_logout_needs_a_session(db_client: AsyncClient) -> None:
    assert (await db_client.post("/api/v1/auth/logout")).status_code == 401


async def test_wrong_password_is_logged(
    db_client: AsyncClient, username: str, committed: AsyncConnection
) -> None:
    response = await login(db_client, username, "wrong password!")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_credentials"
    assert "set-cookie" not in response.headers

    # The 401 still committed the log entry and the failure count.
    reasons = (
        await committed.scalars(
            select(AuthEvent.reason)
            .join(User, AuthEvent.user_id == User.id)
            .where(User.username == username)
        )
    ).all()
    assert reasons == ["bad_password"]
    count = await committed.scalar(select(User.failed_login_count).where(User.username == username))
    assert count == 1


async def test_lockout_across_requests(db_client: AsyncClient, username: str) -> None:
    for _ in range(5):
        assert (await login(db_client, username, "wrong password!")).status_code == 401
    response = await login(db_client, username)
    assert response.status_code == 423
    assert response.json()["error"]["code"] == "account_locked"


async def test_idle_session_is_revoked_over_http(
    db_client: AsyncClient, username: str, committed: AsyncConnection
) -> None:
    await login(db_client, username)
    await committed.execute(
        text(
            "UPDATE sessions SET created_at = created_at - interval '31 minutes', "
            "last_seen_at = last_seen_at - interval '31 minutes', "
            "expires_at = expires_at - interval '31 minutes' "
            "WHERE user_id = (SELECT id FROM users WHERE username = :u)"
        ),
        {"u": username},
    )

    response = await db_client.get("/api/v1/auth/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "session_expired"

    # The revocation survived the 401 (AppError.commit through the dependency chain).
    reason = await committed.scalar(
        select(Session.revoked_reason)
        .join(User, Session.user_id == User.id)
        .where(User.username == username)
    )
    assert reason == "idle_timeout"


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"username": "x"},
        {"username": "x", "password": ""},
        {"username": "x", "password": "y", "extra": 1},
    ],
)
async def test_login_validates_input(db_client: AsyncClient, body: dict[str, object]) -> None:
    response = await db_client.post("/api/v1/auth/login", json=body)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
