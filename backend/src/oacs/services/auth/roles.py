"""Who holds which role, and what that lets them do."""

import uuid
from dataclasses import dataclass

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from oacs.core.errors import ConflictError, NotFoundError
from oacs.models.auth import Role, RolePermission, User, UserRole

SUPERADMIN = "superadmin"
ADMIN = "admin"


@dataclass(frozen=True, slots=True)
class Access:
    """A user's roles (code to name) and the permissions they add up to."""

    roles: dict[str, str]
    permissions: frozenset[str]


async def load_access(db: AsyncSession, user_id: uuid.UUID) -> Access:
    rows = await db.execute(
        select(Role.code, Role.name, RolePermission.permission_code)
        .join(UserRole, UserRole.role_code == Role.code)
        .outerjoin(RolePermission, RolePermission.role_code == Role.code)
        .where(UserRole.user_id == user_id)
        .order_by(Role.name)
    )
    roles: dict[str, str] = {}
    permissions: set[str] = set()
    for code, name, permission in rows:
        roles[code] = name
        if permission is not None:
            permissions.add(permission)
    return Access(roles=roles, permissions=frozenset(permissions))


async def _lock_role(db: AsyncSession, role_code: str) -> Role:
    """The role, locked so that changes to who holds it happen one at a time."""
    role = await db.scalar(select(Role).where(Role.code == role_code).with_for_update())
    if role is None:
        known = ", ".join(await db.scalars(select(Role.code).order_by(Role.code)))
        raise NotFoundError(f"No role {role_code!r}. Roles: {known}")
    return role


async def keep_a_superadmin(db: AsyncSession, user: User) -> None:
    """Refuse if ``user`` is the last active superadmin. Call before they lose the role or
    their account. Locks the role, so two of them cannot go at the same moment."""
    await _lock_role(db, SUPERADMIN)
    holders = select(UserRole.user_id).where(UserRole.role_code == SUPERADMIN)
    if user.id not in set(await db.scalars(holders)):
        return
    others = await db.scalar(
        select(func.count())
        .select_from(User)
        .where(User.id.in_(holders), User.id != user.id, User.is_active)
    )
    if not others:
        raise ConflictError("This is the last active superadmin")


async def grant_role(db: AsyncSession, user: User, role_code: str) -> None:
    """Give the user a role. Does nothing if they already hold it."""
    await _lock_role(db, role_code)
    await db.execute(
        insert(UserRole).values(user_id=user.id, role_code=role_code).on_conflict_do_nothing()
    )


async def revoke_role(db: AsyncSession, user: User, role_code: str) -> None:
    """Take a role away. The last active superadmin keeps theirs, so nobody is locked out."""
    await _lock_role(db, role_code)
    if role_code == SUPERADMIN:
        await keep_a_superadmin(db, user)
    removed = await db.execute(
        delete(UserRole)
        .where(UserRole.user_id == user.id, UserRole.role_code == role_code)
        .returning(UserRole.role_code)
    )
    if removed.first() is None:
        raise NotFoundError(f"{user.username} does not hold the role {role_code!r}")
