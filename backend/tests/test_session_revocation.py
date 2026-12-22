"""What ends a user's sessions, and how an open WebSocket finds out."""

import uuid
from datetime import timedelta

import pytest
from httpx2 import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from oacs.services.auth.roles import grant_role
from oacs.services.auth.sessions import create_session, recheck_session, revoke_session
from oacs.services.auth.users import create_user
from oacs.settings import Settings
from tests.api_users import PASSWORD, add_user, sign_in

pytestmark = pytest.mark.db

ME = "/api/v1/auth/me"
NEW = "a brand new passphrase"


async def me_with(client: AsyncClient, cookies: dict[str, str]) -> int:
    client.cookies.clear()
    client.cookies.update(cookies)
    return (await client.get(ME)).status_code


@pytest.mark.parametrize("action", ["disable", "delete", "reset"])
async def test_admin_action_signs_the_user_out(
    db_client: AsyncClient, database_url: str, action: str
) -> None:
    user_id, username = await add_user(database_url, "viewer")
    _, admin = await add_user(database_url, "admin")
    await sign_in(db_client, username)
    theirs = dict(db_client.cookies)
    assert await me_with(db_client, theirs) == 200

    await sign_in(db_client, admin)
    path = f"/api/v1/users/{user_id}"
    if action == "disable":
        response = await db_client.patch(path, json={"is_active": False})
        # Enabling the account again must not bring the old session back.
        await db_client.patch(path, json={"is_active": True})
    elif action == "delete":
        response = await db_client.delete(path)
    else:
        response = await db_client.put(f"{path}/password", json={"password": NEW})
    assert response.is_success, response.text
    assert await me_with(db_client, theirs) == 401


async def test_changing_your_password_keeps_only_this_session(
    db_client: AsyncClient, database_url: str
) -> None:
    _, username = await add_user(database_url, "viewer")
    await sign_in(db_client, username)
    elsewhere = dict(db_client.cookies)
    await sign_in(db_client, username)
    here = dict(db_client.cookies)
    changed = await db_client.put(
        "/api/v1/auth/password", json={"current_password": PASSWORD, "new_password": NEW}
    )
    assert changed.status_code == 200
    assert await me_with(db_client, here) == 200
    assert await me_with(db_client, elsewhere) == 401


async def test_recheck(db_session: AsyncSession) -> None:
    settings = Settings(environment="test")
    user = await create_user(
        db_session, username=f"r-{uuid.uuid4().hex[:8]}", display_name="R", password=PASSWORD
    )
    session, _ = await create_session(db_session, user, settings)
    seen = session.last_seen_at

    context = await recheck_session(db_session, session.id, settings)
    assert context is not None
    assert not context.permissions
    await grant_role(db_session, user, "viewer")
    context = await recheck_session(db_session, session.id, settings)
    assert context is not None
    assert "alarms.view" in context.permissions

    # It is not activity: an idle session still ends.
    assert session.last_seen_at == seen
    idle = seen + settings.session_idle_timeout + timedelta(seconds=1)
    assert await recheck_session(db_session, session.id, settings, now=idle) is None

    await revoke_session(db_session, session, "logout")
    assert await recheck_session(db_session, session.id, settings) is None
