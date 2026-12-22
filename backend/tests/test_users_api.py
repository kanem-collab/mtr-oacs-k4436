"""Managing accounts through the API, and the limits on what an administrator can do."""

import uuid

import pytest
from httpx2 import AsyncClient

from tests.alarm_data import add_alarms, cleanup, record
from tests.api_users import PASSWORD, add_user, sign_in, sign_in_as

pytestmark = pytest.mark.db

USERS = "/api/v1/users"
TEMPORARY = "temporary passphrase"


def new_user(**values: object) -> dict[str, object]:
    name = f"new-{uuid.uuid4().hex[:10]}"
    base = {"username": name, "display_name": "New User", "password": TEMPORARY}
    return base | values


async def attempt(client: AsyncClient, username: str, password: str) -> int:
    client.cookies.clear()
    body = {"username": username, "password": password}
    return (await client.post("/api/v1/auth/login", json=body)).status_code


async def test_create_edit_and_delete(db_client: AsyncClient, database_url: str) -> None:
    await sign_in_as(db_client, database_url, ["admin"])
    body = new_user(roles=["operator", "viewer"], email="")
    created = await db_client.post(USERS, json=body)
    assert created.status_code == 201, created.text
    user = created.json()
    assert user["must_change_password"] is True
    assert [r["code"] for r in user["roles"]] == ["operator", "viewer"]
    assert "password" not in created.text.replace("must_change_password", "")
    path = f"{USERS}/{user['id']}"

    email = f"{body['username']}@example.com"
    edited = await db_client.patch(path, json={"display_name": " Renamed ", "email": email})
    assert (edited.json()["display_name"], edited.json()["email"]) == ("Renamed", email)
    # Fields left out are kept; an empty email removes it.
    kept = await db_client.patch(path, json={"display_name": "Again"})
    assert kept.json()["email"] == email
    assert (await db_client.patch(path, json={"email": ""})).json()["email"] is None

    roles = await db_client.put(f"{path}/roles", json={"roles": ["viewer"]})
    assert [r["code"] for r in roles.json()["roles"]] == ["viewer"]

    assert (await db_client.delete(path)).status_code == 204
    assert (await db_client.get(path)).status_code == 404
    again = await db_client.post(USERS, json=body)
    assert again.status_code == 409  # usernames are never reused


async def test_list(db_client: AsyncClient, database_url: str) -> None:
    await sign_in_as(db_client, database_url, ["admin"])
    prefix = f"l{uuid.uuid4().hex[:6]}"
    names = sorted([(await add_user(database_url, "viewer", prefix=prefix))[1] for _ in range(3)])

    page = (await db_client.get(USERS, params={"search": prefix.upper(), "limit": 2})).json()
    assert page["total"] == 3
    assert [u["username"] for u in page["items"]] == names[:2]
    rest = await db_client.get(USERS, params={"search": prefix, "limit": 2, "offset": 2})
    assert [u["username"] for u in rest.json()["items"]] == names[2:]
    for params in ({"role": "admin"}, {"active": "false"}, {"search": f"{prefix}%"}):
        found = await db_client.get(USERS, params={"search": prefix} | params)
        assert found.json()["total"] == 0


async def test_disable_and_reset(db_client: AsyncClient, database_url: str) -> None:
    user_id, username = await add_user(database_url, "viewer")
    _, admin = await add_user(database_url, "admin")
    path = f"{USERS}/{user_id}"

    await sign_in(db_client, admin)
    assert (await db_client.patch(path, json={"is_active": False})).json()["is_active"] is False
    assert await attempt(db_client, username, PASSWORD) == 403

    await sign_in(db_client, admin)
    await db_client.patch(path, json={"is_active": True})
    assert (await db_client.put(f"{path}/password", json={"password": "short"})).status_code == 400
    for _ in range(5):
        await attempt(db_client, username, "wrong password!")
    assert await attempt(db_client, username, PASSWORD) == 423

    # A reset lifts the lockout, and the old password stops working.
    await sign_in(db_client, admin)
    reset = await db_client.put(f"{path}/password", json={"password": TEMPORARY})
    assert reset.status_code == 204
    assert await attempt(db_client, username, PASSWORD) == 401
    assert await attempt(db_client, username, TEMPORARY) == 200


async def test_lines(db_client: AsyncClient, database_url: str) -> None:
    await add_alarms(database_url, [record(1)])
    try:
        await sign_in_as(db_client, database_url, ["admin"])
        user = (await db_client.post(USERS, json=new_user(lines=["tml"]))).json()
        assert user["lines"] == ["tml"]
        path = f"{USERS}/{user['id']}/lines"
        assert (await db_client.put(path, json={"lines": ["tcl"]})).json()["lines"] == ["tcl"]
        assert (await db_client.put(path, json={"lines": ["xyz"]})).status_code == 404
    finally:
        await cleanup(database_url)


async def test_an_admin_cannot_touch_a_superadmin(
    db_client: AsyncClient, database_url: str
) -> None:
    """Any of these would let an administrator take over a superadmin's account or powers."""
    boss, _ = await add_user(database_url, "superadmin")
    other, _ = await add_user(database_url, "viewer")
    await sign_in_as(db_client, database_url, ["admin"])
    path = f"{USERS}/{boss}"
    for response in (
        await db_client.put(f"{path}/password", json={"password": TEMPORARY}),
        await db_client.patch(path, json={"email": "mine@example.com"}),
        await db_client.patch(path, json={"is_active": False}),
        await db_client.put(f"{path}/roles", json={"roles": []}),
        await db_client.delete(path),
        await db_client.put(f"{USERS}/{other}/roles", json={"roles": ["superadmin"]}),
        await db_client.post(USERS, json=new_user(roles=["superadmin"])),
    ):
        assert response.status_code == 403, response.text


async def test_not_your_own_account(db_client: AsyncClient, database_url: str) -> None:
    me = await sign_in_as(db_client, database_url, ["superadmin"])
    path = f"{USERS}/{me}"
    for response in (
        await db_client.patch(path, json={"is_active": False}),
        await db_client.put(f"{path}/roles", json={"roles": ["viewer"]}),
        await db_client.put(f"{path}/password", json={"password": TEMPORARY}),
        await db_client.delete(path),
    ):
        assert response.status_code == 409, response.text


async def test_unknown_role_and_user(db_client: AsyncClient, database_url: str) -> None:
    await sign_in_as(db_client, database_url, ["admin"])
    assert (await db_client.post(USERS, json=new_user(roles=["wizard"]))).status_code == 404
    assert (await db_client.get(f"{USERS}/{uuid.uuid4()}")).status_code == 404


async def test_needs_users_manage(db_client: AsyncClient, database_url: str) -> None:
    await sign_in_as(db_client, database_url, ["ml_engineer"])
    assert (await db_client.get(USERS)).status_code == 403
