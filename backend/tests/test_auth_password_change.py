"""Changing your own password, and what a temporary password allows."""

import pytest
from httpx2 import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from oacs.services.auth.users import get_by_username
from tests.api_users import PASSWORD, add_user, sign_in

pytestmark = pytest.mark.db

NEW = "a brand new passphrase"
PATH = "/api/v1/auth/password"


def change(current: str = PASSWORD, new: str = NEW) -> dict[str, str]:
    return {"current_password": current, "new_password": new}


async def make_temporary(database_url: str, username: str) -> None:
    engine = create_async_engine(database_url)
    async with AsyncSession(engine) as session, session.begin():
        user = await get_by_username(session, username)
        assert user is not None
        user.must_change_password = True
    await engine.dispose()


async def test_change(db_client: AsyncClient, database_url: str) -> None:
    _, username = await add_user(database_url, "viewer")
    await sign_in(db_client, username)
    response = await db_client.put(PATH, json=change())
    assert response.status_code == 200, response.text
    assert response.json()["user"]["username"] == username

    await sign_in(db_client, username, NEW)
    db_client.cookies.clear()
    old = {"username": username, "password": PASSWORD}
    assert (await db_client.post("/api/v1/auth/login", json=old)).status_code == 401


@pytest.mark.parametrize(
    ("body", "code"),
    [
        (change(current="not my password"), "wrong_password"),
        (change(new="short"), "weak_password"),
        (change(new=PASSWORD), "weak_password"),
    ],
)
async def test_refused(
    db_client: AsyncClient, database_url: str, body: dict[str, str], code: str
) -> None:
    _, username = await add_user(database_url, "viewer")
    await sign_in(db_client, username)
    response = await db_client.put(PATH, json=body)
    assert (response.status_code, response.json()["error"]["code"]) == (400, code)
    await sign_in(db_client, username)  # unchanged


async def test_guessing_locks_the_account(db_client: AsyncClient, database_url: str) -> None:
    _, username = await add_user(database_url, "viewer")
    await sign_in(db_client, username)
    for _ in range(5):
        wrong = await db_client.put(PATH, json=change(current="a wrong guess"))
        assert wrong.status_code == 400
    # Locked, even with the right password now.
    assert (await db_client.put(PATH, json=change())).status_code == 423


async def test_temporary_password_must_be_changed(
    db_client: AsyncClient, database_url: str
) -> None:
    _, username = await add_user(database_url, "superadmin")
    await make_temporary(database_url, username)
    await sign_in(db_client, username)
    for path in ("/alarms", "/users", "/roles", "/stats", "/media?path=data/x.jpg"):
        blocked = await db_client.get(f"/api/v1{path}")
        assert blocked.status_code == 403, path
        assert blocked.json()["error"]["code"] == "password_change_required"

    assert (await db_client.get("/api/v1/auth/me")).json()["user"]["must_change_password"]
    changed = await db_client.put(PATH, json=change())
    assert changed.json()["user"]["must_change_password"] is False
    assert (await db_client.get("/api/v1/alarms")).status_code == 200


async def test_needs_a_session(db_client: AsyncClient) -> None:
    assert (await db_client.put(PATH, json=change())).status_code == 401
