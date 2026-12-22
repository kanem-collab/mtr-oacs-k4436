"""Every route checks a permission, and each role allows exactly what it should."""

import uuid
from collections.abc import Iterator
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.dependencies.models import Dependant
from httpx2 import AsyncClient
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession, create_async_engine

from oacs.api.deps import PermissionCheck, get_caller
from oacs.api.router import protected
from oacs.core.errors import ConflictError, NotFoundError
from oacs.models.auth import PermissionRecord, RolePermission, User
from oacs.services.auth.permissions import Permission
from oacs.services.auth.roles import grant_role, load_access, revoke_role
from oacs.services.auth.sessions import AuthContext
from oacs.services.auth.users import create_user

PASSWORD = "correct horse battery"
# Any signed-in person (not a connected system) may see their own account,
# sign out and change their password.
NO_PERMISSION_NEEDED = {"/auth/me", "/auth/logout", "/auth/password"}


def _checks(dependant: Dependant) -> Iterator[PermissionCheck]:
    for dependency in dependant.dependencies:
        if isinstance(dependency.call, PermissionCheck):
            yield dependency.call
        yield from _checks(dependency)


def test_every_protected_route_checks_a_permission() -> None:
    # FastAPI nests included routers; this is each route with the guards it inherits.
    routes = [route for r in protected.routes for route in r.effective_route_contexts()]  # type: ignore[attr-defined]
    assert len(routes) > 40
    unchecked = {r.path for r in routes if not list(_checks(r.dependant))}
    assert unchecked == NO_PERMISSION_NEEDED


RESTRICTED = [
    ("DELETE", "/events/none", Permission.ALARMS_DELETE),
    ("PUT", "/events/none/label", Permission.ALARMS_REVIEW),
    ("GET", "/events", Permission.ALARMS_VIEW),
    ("POST", "/admin/retrain-now", Permission.ML_TRAIN),
    ("POST", "/admin/run-vlm", Permission.ML_RUN),
    ("POST", "/admin/rescan", Permission.DEMO_MAINTAIN),
    ("POST", "/admin/clear-alarm-queue", Permission.DEMO_MAINTAIN),
    ("POST", "/uploads/demo-media/import", Permission.DATA_IMPORT),
    ("GET", "/exports/labels", Permission.DATA_EXPORT),
    ("GET", "/stats", Permission.DASHBOARD_VIEW),
    ("GET", "/activity", Permission.ACTIVITY_VIEW),
]


@pytest.mark.parametrize(("method", "path", "needed"), RESTRICTED)
async def test_denied_without_the_permission(
    app: FastAPI, client: AsyncClient, method: str, path: str, needed: Permission
) -> None:
    context = AuthContext(
        user=MagicMock(must_change_password=False),
        session=MagicMock(),
        permissions=frozenset(Permission) - {needed},
    )
    app.dependency_overrides[get_caller] = lambda: context
    response = await client.request(method, f"/api/v1{path}")
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "permission_denied"


# ---------------------------------------------------------------- PostgreSQL


async def _user(session: AsyncSession, name: str = "jdoe") -> User:
    return await create_user(session, username=name, display_name="Jane", password=PASSWORD)


@pytest.mark.db
async def test_seeded_roles_match_the_code(db_session: AsyncSession) -> None:
    everything = {str(p) for p in Permission}
    assert set(await db_session.scalars(select(PermissionRecord.code))) == everything
    held: dict[str, set[str]] = {}
    for role, permission in await db_session.execute(
        select(RolePermission.role_code, RolePermission.permission_code)
    ):
        held.setdefault(role, set()).add(permission)
    # Appendix B of the architecture document.
    viewer = {"alarms.view", "dashboard.view"}
    operator = viewer | {"alarms.review"}
    maintenance = operator | {"activity.view", "data.export", "ml.view"}
    closes = {"alarms.close"}
    assert held == {
        "superadmin": everything,
        "admin": everything - {"demo.maintain"},
        "ml_engineer": maintenance | {"data.import", "ml.run", "ml.train"},
        "maintenance_engineer": maintenance | closes,
        "operator": operator,
        "viewer": viewer,
    }


@pytest.mark.db
async def test_roles_add_up(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    await grant_role(db_session, user, "viewer")
    await grant_role(db_session, user, "ml_engineer")
    access = await load_access(db_session, user.id)
    assert access.roles == {"ml_engineer": "Data / ML Engineer", "viewer": "Viewer"}
    assert {"alarms.view", "ml.train"} <= access.permissions


@pytest.mark.db
async def test_grant_and_revoke(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    assert (await load_access(db_session, user.id)).permissions == frozenset()

    await grant_role(db_session, user, "admin")
    await grant_role(db_session, user, "admin")  # again is harmless
    access = await load_access(db_session, user.id)
    assert access.roles == {"admin": "Administrator"}
    assert "ml.train" in access.permissions

    await revoke_role(db_session, user, "admin")
    assert (await load_access(db_session, user.id)).roles == {}
    with pytest.raises(NotFoundError, match="does not hold"):
        await revoke_role(db_session, user, "admin")
    with pytest.raises(NotFoundError, match="Roles: admin, "):
        await grant_role(db_session, user, "wizard")


@pytest.mark.db
async def test_last_active_superadmin_keeps_the_role(db_session: AsyncSession) -> None:
    # Tests that go through the API commit superadmins of their own.
    await db_session.execute(text("DELETE FROM user_roles WHERE role_code = 'superadmin'"))
    first, second = await _user(db_session, "first"), await _user(db_session, "second")
    await grant_role(db_session, first, "superadmin")
    await grant_role(db_session, second, "superadmin")
    second.is_active = False
    await db_session.flush()
    with pytest.raises(ConflictError, match="last active superadmin"):
        await revoke_role(db_session, first, "superadmin")
    second.is_active = True
    await db_session.flush()
    await revoke_role(db_session, first, "superadmin")


@pytest.mark.db
@pytest.mark.parametrize(
    "statement",
    [
        "DELETE FROM roles WHERE code = 'superadmin'",
        "UPDATE roles SET is_protected = false WHERE code = 'superadmin'",
        "DELETE FROM role_permissions WHERE role_code = 'superadmin'",
        "UPDATE role_permissions SET role_code = 'admin' WHERE permission_code = 'demo.maintain'",
    ],
)
async def test_superadmin_is_protected(conn: AsyncConnection, statement: str) -> None:
    with pytest.raises(DBAPIError, match="is protected"):
        async with conn.begin_nested():
            await conn.execute(text(statement))


@pytest.mark.db
async def test_other_roles_can_change(conn: AsyncConnection) -> None:
    await conn.execute(text("UPDATE roles SET name = 'Admin' WHERE code = 'admin'"))
    await conn.execute(text("INSERT INTO roles (code, name) VALUES ('auditor', 'Auditor')"))
    await conn.execute(text("INSERT INTO role_permissions VALUES ('auditor', 'alarms.view')"))
    await conn.execute(text("DELETE FROM roles WHERE code = 'auditor'"))


@pytest.mark.db
async def test_role_changes_apply_to_the_next_request(
    database_url: str, db_client: AsyncClient
) -> None:
    """End to end: no role, then admin, then superadmin, in one signed-in session."""
    username = f"role-{uuid.uuid4().hex[:8]}"
    engine = create_async_engine(database_url)
    try:
        async with AsyncSession(engine, expire_on_commit=False) as session:
            user = await _user(session, username)
            await session.commit()
            login = await db_client.post(
                "/api/v1/auth/login", json={"username": username, "password": PASSWORD}
            )
            assert login.json()["roles"] == []
            assert login.json()["permissions"] == []
            assert (await db_client.get("/api/v1/alarms")).status_code == 403

            await grant_role(session, user, "admin")
            await session.commit()
            assert (await db_client.get("/api/v1/alarms")).status_code == 200
            assert (await db_client.post("/api/v1/admin/reload-ai-jsonl")).status_code == 403
            me = (await db_client.get("/api/v1/auth/me")).json()
            assert me["roles"] == [{"code": "admin", "name": "Administrator"}]
            assert "demo.maintain" not in me["permissions"]

            await grant_role(session, user, "superadmin")
            await session.commit()
            me = (await db_client.get("/api/v1/auth/me")).json()
            assert "demo.maintain" in me["permissions"]
    finally:
        await engine.dispose()
