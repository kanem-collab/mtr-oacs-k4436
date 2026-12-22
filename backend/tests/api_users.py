"""Committed users and signed-in clients, for tests that go through the API."""

import uuid
from collections.abc import Sequence

from httpx2 import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from oacs.services.auth.roles import grant_role
from oacs.services.auth.users import create_user

PASSWORD = "correct horse battery"


async def add_user(database_url: str, *roles: str, prefix: str = "u") -> tuple[str, str]:
    """A uniquely named user holding these roles. Returns (id, username)."""
    username = f"{prefix}-{uuid.uuid4().hex[:10]}"
    engine = create_async_engine(database_url)
    try:
        async with AsyncSession(engine) as session, session.begin():
            user = await create_user(
                session, username=username, display_name="Test User", password=PASSWORD
            )
            for role in roles:
                await grant_role(session, user, role)
            return str(user.id), username
    finally:
        await engine.dispose()


async def sign_in(client: AsyncClient, username: str, password: str = PASSWORD) -> None:
    """Sign the client in, replacing whoever it was signed in as."""
    client.cookies.clear()
    response = await client.post(
        "/api/v1/auth/login", json={"username": username, "password": password}
    )
    assert response.status_code == 200, response.text


async def sign_in_as(client: AsyncClient, database_url: str, roles: Sequence[str]) -> str:
    """Create a user with these roles and sign the client in as them. Returns the user's ID."""
    user_id, username = await add_user(database_url, *roles)
    await sign_in(client, username)
    return user_id
