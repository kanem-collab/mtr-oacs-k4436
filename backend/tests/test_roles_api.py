"""Managing roles through the API: what is allowed, and that nobody can exceed themselves."""

import uuid

import pytest
from httpx2 import AsyncClient

from tests.api_users import add_user, sign_in_as

pytestmark = pytest.mark.db

ROLES = "/api/v1/roles"


def new_role(**values: object) -> dict[str, object]:
    code = f"r_{uuid.uuid4().hex[:8]}"
    return {"code": code, "name": f"Role {code}", "permissions": ["alarms.view"]} | values


async def test_create_change_and_delete(db_client: AsyncClient, database_url: str) -> None:
    await sign_in_as(db_client, database_url, ["admin"])
    body = new_role(description=" Looks ")
    created = await db_client.post(ROLES, json=body)
    assert created.status_code == 201, created.text
    path = f"{ROLES}/{body['code']}"
    assert created.json() == body | {
        "description": "Looks",
        "user_count": 0,
        "is_default": False,
        "is_protected": False,
    }

    changed = await db_client.patch(path, json={"permissions": ["dashboard.view", "ml.view"]})
    assert changed.json()["permissions"] == ["dashboard.view", "ml.view"]
    assert changed.json()["name"] == body["name"]
    assert (await db_client.get(path)).json() == changed.json()

    assert (await db_client.delete(path)).status_code == 204
    assert (await db_client.get(path)).status_code == 404


async def test_lists(db_client: AsyncClient, database_url: str) -> None:
    await sign_in_as(db_client, database_url, ["admin"])
    roles = {r["code"]: r for r in (await db_client.get(ROLES)).json()}
    assert roles["superadmin"]["is_protected"]
    assert roles["viewer"]["is_default"]
    assert roles["viewer"]["permissions"] == ["alarms.view", "dashboard.view"]
    assert roles["admin"]["user_count"] >= 1
    codes = [p["code"] for p in (await db_client.get("/api/v1/permissions")).json()]
    assert "alarms.view" in codes


@pytest.mark.parametrize(
    ("body", "status", "code"),
    [
        ({"code": "Bad Code"}, 400, "invalid_role"),
        ({"name": "  "}, 400, "invalid_role"),
        ({"permissions": ["alarms.fly"]}, 400, "invalid_role"),
        ({"code": "viewer"}, 409, "conflict"),
        ({"name": "VIEWER"}, 409, "conflict"),
        # Reserved for superadmins: an admin cannot give it to anyone.
        ({"permissions": ["demo.maintain"]}, 403, "permission_denied"),
    ],
)
async def test_refused_when_creating(
    db_client: AsyncClient, database_url: str, body: dict[str, object], status: int, code: str
) -> None:
    await sign_in_as(db_client, database_url, ["admin"])
    response = await db_client.post(ROLES, json=new_role(**body))
    assert (response.status_code, response.json()["error"]["code"]) == (status, code)


async def test_admin_cannot_extend_their_own_role(
    db_client: AsyncClient, database_url: str
) -> None:
    await sign_in_as(db_client, database_url, ["admin"])
    mine = (await db_client.get(f"{ROLES}/admin")).json()["permissions"]
    response = await db_client.patch(
        f"{ROLES}/admin", json={"permissions": [*mine, "demo.maintain"]}
    )
    assert response.status_code == 403
    assert (await db_client.get(f"{ROLES}/admin")).json()["permissions"] == mine


async def test_what_cannot_be_deleted_or_changed(db_client: AsyncClient, database_url: str) -> None:
    await sign_in_as(db_client, database_url, ["superadmin"])
    assert (await db_client.delete(f"{ROLES}/viewer")).status_code == 409
    assert (await db_client.delete(f"{ROLES}/superadmin")).status_code == 409
    renamed = await db_client.patch(f"{ROLES}/superadmin", json={"name": "Root"})
    assert renamed.status_code == 409

    body = new_role()
    await db_client.post(ROLES, json=body)
    await add_user(database_url, str(body["code"]))
    held = await db_client.delete(f"{ROLES}/{body['code']}")
    assert held.status_code == 409
    assert "still hold" in held.json()["error"]["message"]


async def test_others_cannot_manage_roles(db_client: AsyncClient, database_url: str) -> None:
    await sign_in_as(db_client, database_url, ["ml_engineer"])
    assert (await db_client.get(ROLES)).status_code == 403
    assert (await db_client.post(ROLES, json=new_role())).status_code == 403
