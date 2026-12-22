"""Connected systems: what a key opens, what it never opens, and replacing one."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from httpx2 import AsyncClient, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from tests.api_users import sign_in_as

pytestmark = pytest.mark.db

SYSTEMS = "/api/v1/systems"


async def register(client: AsyncClient, *permissions: str) -> tuple[str, str]:
    """As the signed-in user: a system with these permissions and a key. (path, key)"""
    body = {"name": f"System {uuid.uuid4().hex[:8]}", "permissions": permissions}
    created = await client.post(SYSTEMS, json=body)
    assert created.status_code == 201, created.text
    path = f"{SYSTEMS}/{created.json()['id']}"
    key = await client.post(f"{path}/keys", json={})
    assert key.status_code == 201, key.text
    return path, key.json()["key"]


async def call(client: AsyncClient, key: str, path: str, method: str = "GET") -> Response:
    """With only the key: no cookie."""
    cookies = dict(client.cookies)
    client.cookies.clear()
    try:
        return await client.request(
            method, f"/api/v1{path}", headers={"Authorization": f"Bearer {key}"}
        )
    finally:
        client.cookies.update(cookies)


async def test_a_key_opens_only_what_the_system_may_do(
    db_client: AsyncClient, database_url: str
) -> None:
    await sign_in_as(db_client, database_url, ["admin"])
    path, key = await register(db_client, "alarms.view")
    assert (await call(db_client, key, "/alarms")).status_code == 200
    denied = await call(db_client, key, "/stats")
    assert (denied.status_code, denied.json()["error"]["code"]) == (403, "permission_denied")
    # Routes about the signed-in person are not for systems.
    for person_only in ("/auth/me", "/users", "/roles", "/systems"):
        assert (await call(db_client, key, person_only)).status_code == 403, person_only
    assert (await call(db_client, key, "/auth/logout", "POST")).status_code == 403

    # The key is never shown again; its use is.
    listed = await db_client.get(path)
    assert key not in listed.text
    assert listed.json()["keys"][0]["last_used_at"] is not None
    assert key.startswith(listed.json()["keys"][0]["prefix"])


async def test_managing_systems_needs_the_permission_list(
    db_client: AsyncClient, database_url: str
) -> None:
    """Someone who manages systems and nothing else can still see what to choose from."""
    await sign_in_as(db_client, database_url, ["admin"])
    code = f"r_{uuid.uuid4().hex[:8]}"
    role = {"code": code, "name": code, "permissions": ["systems.manage"]}
    assert (await db_client.post("/api/v1/roles", json=role)).status_code == 201
    holder = await sign_in_as(db_client, database_url, [code])
    assert (await db_client.get("/api/v1/permissions")).status_code == 200
    assert (await db_client.get("/api/v1/roles")).status_code == 403

    # Other tests compare the roles with the migrations'.
    await sign_in_as(db_client, database_url, ["admin"])
    emptied = await db_client.put(f"/api/v1/users/{holder}/roles", json={"roles": []})
    assert emptied.status_code == 200
    assert (await db_client.delete(f"/api/v1/roles/{code}")).status_code == 204


async def test_replacing_a_key(db_client: AsyncClient, database_url: str) -> None:
    await sign_in_as(db_client, database_url, ["admin"])
    path, old = await register(db_client, "alarms.view")
    new = (await db_client.post(f"{path}/keys", json={"days": 30})).json()
    assert (await call(db_client, old, "/alarms")).status_code == 200
    assert (await call(db_client, new["key"], "/alarms")).status_code == 200

    old_id = next(
        k["id"] for k in (await db_client.get(path)).json()["keys"] if k["id"] != new["id"]
    )
    assert (await db_client.delete(f"{path}/keys/{old_id}")).status_code == 204
    refused = await call(db_client, old, "/alarms")
    assert (refused.status_code, refused.json()["error"]["code"]) == (401, "invalid_key")
    assert (await call(db_client, new["key"], "/alarms")).status_code == 200


async def test_disabled_changed_and_expired(db_client: AsyncClient, database_url: str) -> None:
    await sign_in_as(db_client, database_url, ["admin"])
    path, key = await register(db_client, "alarms.view")
    await db_client.patch(path, json={"is_active": False})
    assert (await call(db_client, key, "/alarms")).status_code == 401
    await db_client.patch(path, json={"is_active": True, "permissions": ["dashboard.view"]})
    assert (await call(db_client, key, "/alarms")).status_code == 403

    engine = create_async_engine(database_url)
    async with engine.begin() as conn:
        now = datetime.now(UTC)
        await conn.execute(
            text("UPDATE system_keys SET created_at = :c, expires_at = :e WHERE prefix = :p"),
            {"c": now - timedelta(days=2), "e": now - timedelta(days=1), "p": key[:11]},
        )
    await engine.dispose()
    assert (await call(db_client, key, "/alarms")).status_code == 401


@pytest.mark.parametrize("header", ["Bearer nonsense", "Bearer ", "bearer oacs_unknown"])
async def test_a_bad_key_is_not_rescued_by_a_session(
    db_client: AsyncClient, database_url: str, header: str
) -> None:
    await sign_in_as(db_client, database_url, ["admin"])
    response = await db_client.get("/api/v1/alarms", headers={"Authorization": header})
    assert response.status_code == 401


@pytest.mark.parametrize("permission", ["users.manage", "roles.manage", "systems.manage", "nope"])
async def test_systems_never_manage_access(
    db_client: AsyncClient, database_url: str, permission: str
) -> None:
    await sign_in_as(db_client, database_url, ["superadmin"])
    body = {"name": f"Bad {uuid.uuid4().hex[:8]}", "permissions": [permission]}
    response = await db_client.post(SYSTEMS, json=body)
    assert (response.status_code, response.json()["error"]["code"]) == (400, "invalid_system")


async def test_managing_needs_the_permission_and_a_free_name(
    db_client: AsyncClient, database_url: str
) -> None:
    await sign_in_as(db_client, database_url, ["ml_engineer"])
    assert (await db_client.get(SYSTEMS)).status_code == 403
    await sign_in_as(db_client, database_url, ["admin"])
    path, _ = await register(db_client)
    name = (await db_client.get(path)).json()["name"]
    assert (await db_client.post(SYSTEMS, json={"name": name.upper()})).status_code == 409
    assert (await db_client.get(f"{SYSTEMS}/{uuid.uuid4()}")).status_code == 404
