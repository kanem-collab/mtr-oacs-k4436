"""The auth tables' constraints, indexes and triggers, checked against real PostgreSQL.

These run only when OACS_TEST_DATABASE_URL names a database the tests may wipe, for example
``postgresql+asyncpg://oacs:oacs@localhost:5432/oacs_test``. Each test runs in a transaction
that is rolled back.
"""

import hashlib
from collections.abc import AsyncIterator, Iterator
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from tests.db import migrated_database_url

pytestmark = pytest.mark.db

HASH = "$argon2id$v=19$m=65536,t=3,p=4$c2FsdA$aGFzaA"


@pytest.fixture(scope="module")
def database_url() -> Iterator[str]:
    yield from migrated_database_url()


@pytest.fixture
async def conn(database_url: str) -> AsyncIterator[AsyncConnection]:
    engine = create_async_engine(database_url)
    async with engine.connect() as connection:
        transaction = await connection.begin()
        try:
            yield connection
        finally:
            await transaction.rollback()
    await engine.dispose()


async def insert_user(conn: AsyncConnection, **values: Any) -> Any:
    row = {
        "username": "jdoe",
        "display_name": "Jane Doe",
        "password_hash": HASH,
        "email": None,
    } | values
    columns = ", ".join(row)
    params = ", ".join(f":{c}" for c in row)
    result = await conn.execute(
        text(f"INSERT INTO users ({columns}) VALUES ({params}) RETURNING id"),  # noqa: S608
        row,
    )
    return result.scalar_one()


async def insert_session(conn: AsyncConnection, user_id: Any, **values: Any) -> Any:
    row = {
        "user_id": user_id,
        "token_hash": hashlib.sha256(b"token").digest(),
        "expires_at": text("now() + interval '60 minutes'"),
    } | values
    plain = {k: v for k, v in row.items() if not hasattr(v, "text")}
    columns = ", ".join(row)
    params = ", ".join(v.text if hasattr(v, "text") else f":{k}" for k, v in row.items())
    result = await conn.execute(
        text(f"INSERT INTO sessions ({columns}) VALUES ({params}) RETURNING id"),  # noqa: S608
        plain,
    )
    return result.scalar_one()


async def rejected(conn: AsyncConnection, statement: str, **params: Any) -> str:
    """Run a statement that must fail; return the database's error message."""
    with pytest.raises(DBAPIError) as caught:
        async with conn.begin_nested():
            await conn.execute(text(statement), params)
    return str(caught.value.orig)


async def violates(conn: AsyncConnection, name: str, coro: Any) -> None:
    with pytest.raises(DBAPIError) as caught:
        async with conn.begin_nested():
            await coro
    assert name in str(caught.value.orig)


# ---------------------------------------------------------------- users


async def test_user_defaults(conn: AsyncConnection) -> None:
    user_id = await insert_user(conn)
    row = (
        (await conn.execute(text("SELECT * FROM users WHERE id = :id"), {"id": user_id}))
        .mappings()
        .one()
    )
    assert row["is_active"] is True
    assert row["must_change_password"] is False
    assert row["failed_login_count"] == 0
    assert row["deleted_at"] is None
    assert row["created_at"] == row["updated_at"]


@pytest.mark.parametrize("username", ["ab", "has space", "x" * 65, "semi;colon", "émile"])
async def test_username_format(conn: AsyncConnection, username: str) -> None:
    await violates(conn, "ck_users_username_format", insert_user(conn, username=username))


async def test_username_unique_ignoring_case(conn: AsyncConnection) -> None:
    await insert_user(conn, username="jdoe")
    await violates(conn, "uq_users_username_lower", insert_user(conn, username="JDoe"))


async def test_username_never_reused_after_delete(conn: AsyncConnection) -> None:
    user_id = await insert_user(conn, username="jdoe")
    await conn.execute(
        text("UPDATE users SET is_active = false, deleted_at = now() WHERE id = :id"),
        {"id": user_id},
    )
    await violates(conn, "uq_users_username_lower", insert_user(conn, username="jdoe"))


async def test_email_unique_while_active_but_reusable_after_delete(conn: AsyncConnection) -> None:
    first = await insert_user(conn, username="jdoe", email="j@mtr.com.hk")
    await violates(
        conn, "uq_users_email_lower", insert_user(conn, username="jdoe2", email="J@MTR.com.hk")
    )
    await conn.execute(
        text("UPDATE users SET is_active = false, deleted_at = now() WHERE id = :id"),
        {"id": first},
    )
    await insert_user(conn, username="jdoe2", email="j@mtr.com.hk")


@pytest.mark.parametrize("email", ["no-at-sign", "a@b", "a b@c.com", "x" * 250 + "@a.com"])
async def test_email_format(conn: AsyncConnection, email: str) -> None:
    await violates(conn, "ck_users_email_format", insert_user(conn, email=email))


@pytest.mark.parametrize("display_name", ["", " padded", "x" * 129])
async def test_display_name(conn: AsyncConnection, display_name: str) -> None:
    await violates(conn, "ck_users_display_name_len", insert_user(conn, display_name=display_name))


@pytest.mark.parametrize("password_hash", ["plaintext", "$2b$12$bcrypt", "$argon2i$v=19$x"])
async def test_password_hash_must_be_argon2id(conn: AsyncConnection, password_hash: str) -> None:
    await violates(
        conn, "ck_users_password_hash_argon2id", insert_user(conn, password_hash=password_hash)
    )


async def test_failed_login_count_not_negative(conn: AsyncConnection) -> None:
    await violates(
        conn, "ck_users_failed_login_count_nonneg", insert_user(conn, failed_login_count=-1)
    )


async def test_deleted_user_must_be_inactive(conn: AsyncConnection) -> None:
    user_id = await insert_user(conn)
    message = await rejected(conn, "UPDATE users SET deleted_at = now() WHERE id = :id", id=user_id)
    assert "ck_users_deleted_is_inactive" in message


async def test_users_cannot_be_deleted(conn: AsyncConnection) -> None:
    user_id = await insert_user(conn)
    message = await rejected(conn, "DELETE FROM users WHERE id = :id", id=user_id)
    assert "never deleted" in message


async def test_users_cannot_be_truncated(conn: AsyncConnection) -> None:
    await insert_user(conn)
    assert "never deleted" in await rejected(conn, "TRUNCATE users CASCADE")


async def test_updated_at_is_set_by_trigger(conn: AsyncConnection) -> None:
    past = "now() - interval '1 day'"
    user_id = await insert_user(conn)
    await conn.execute(
        text(f"UPDATE users SET created_at = {past}, updated_at = {past} WHERE id = :id"),  # noqa: S608
        {"id": user_id},
    )
    row = (
        await conn.execute(
            text("SELECT updated_at > created_at AS bumped FROM users WHERE id = :id"),
            {"id": user_id},
        )
    ).one()
    assert row.bumped  # the trigger overrode the explicit value with now()


# ---------------------------------------------------------------- sessions


async def test_session_defaults(conn: AsyncConnection) -> None:
    session_id = await insert_session(conn, await insert_user(conn))
    row = (
        (await conn.execute(text("SELECT * FROM sessions WHERE id = :id"), {"id": session_id}))
        .mappings()
        .one()
    )
    assert row["last_seen_at"] == row["created_at"]
    assert row["revoked_at"] is None


async def test_session_token_hash_unique(conn: AsyncConnection) -> None:
    user_id = await insert_user(conn)
    await insert_session(conn, user_id)
    await violates(conn, "uq_sessions_token_hash", insert_session(conn, user_id))


async def test_session_token_hash_is_sha256(conn: AsyncConnection) -> None:
    user_id = await insert_user(conn)
    await violates(
        conn, "ck_sessions_token_hash_len", insert_session(conn, user_id, token_hash=b"short")
    )


async def test_session_must_belong_to_a_user(conn: AsyncConnection) -> None:
    await violates(
        conn,
        "fk_sessions_user_id_users",
        insert_session(conn, "00000000-0000-0000-0000-000000000000"),
    )


async def test_session_expires_after_creation(conn: AsyncConnection) -> None:
    user_id = await insert_user(conn)
    await violates(
        conn,
        "ck_sessions_expires_after_created",
        insert_session(conn, user_id, expires_at=text("now()")),
    )


@pytest.mark.parametrize(
    "assignment",
    ["revoked_at = now()", "revoked_reason = 'logout'"],
)
async def test_session_revocation_needs_time_and_reason(
    conn: AsyncConnection, assignment: str
) -> None:
    session_id = await insert_session(conn, await insert_user(conn))
    message = await rejected(
        conn,
        f"UPDATE sessions SET {assignment} WHERE id = :id",  # noqa: S608
        id=session_id,
    )
    assert "ck_sessions_revoked_pair" in message


async def test_session_revoked_reason_vocabulary(conn: AsyncConnection) -> None:
    session_id = await insert_session(conn, await insert_user(conn))
    message = await rejected(
        conn,
        "UPDATE sessions SET revoked_at = now(), revoked_reason = 'bored' WHERE id = :id",
        id=session_id,
    )
    assert "ck_sessions_revoked_reason" in message


async def test_user_with_sessions_cannot_be_deleted(conn: AsyncConnection) -> None:
    user_id = await insert_user(conn)
    await insert_session(conn, user_id)
    # The trigger fires before the foreign key would; either way the row stays.
    message = await rejected(conn, "DELETE FROM users WHERE id = :id", id=user_id)
    assert "never deleted" in message


# ---------------------------------------------------------------- auth_events


async def insert_event(conn: AsyncConnection, occurred_at: str = "now()", **values: Any) -> Any:
    row = {"event_type": "login_failed", "username_attempted": "ghost"} | values
    columns = ", ".join(row)
    params = ", ".join(f":{c}" for c in row)
    result = await conn.execute(
        text(
            f"INSERT INTO auth_events (occurred_at, {columns}) "  # noqa: S608
            f"VALUES ({occurred_at}, {params}) RETURNING id"
        ),
        row,
    )
    return result.scalar_one()


async def test_auth_event_needs_a_subject(conn: AsyncConnection) -> None:
    await violates(conn, "ck_auth_events_has_subject", insert_event(conn, username_attempted=None))


async def test_auth_event_type_vocabulary(conn: AsyncConnection) -> None:
    await violates(conn, "ck_auth_events_event_type", insert_event(conn, event_type="hacked"))


async def test_auth_event_reason_vocabulary(conn: AsyncConnection) -> None:
    await violates(conn, "ck_auth_events_reason", insert_event(conn, reason="because"))


async def test_auth_events_cannot_be_updated(conn: AsyncConnection) -> None:
    event_id = await insert_event(conn)
    message = await rejected(
        conn, "UPDATE auth_events SET reason = 'bad_password' WHERE id = :id", id=event_id
    )
    assert "append-only" in message


async def test_recent_auth_events_cannot_be_deleted(conn: AsyncConnection) -> None:
    event_id = await insert_event(conn, occurred_at="now() - interval '179 days'")
    message = await rejected(conn, "DELETE FROM auth_events WHERE id = :id", id=event_id)
    assert "kept for 180 days" in message


async def test_auth_events_past_retention_can_be_purged(conn: AsyncConnection) -> None:
    event_id = await insert_event(conn, occurred_at="now() - interval '181 days'")
    result = await conn.execute(text("DELETE FROM auth_events WHERE id = :id"), {"id": event_id})
    assert result.rowcount == 1


async def test_auth_events_cannot_be_truncated(conn: AsyncConnection) -> None:
    await insert_event(conn)
    assert "never deleted" in await rejected(conn, "TRUNCATE auth_events")
