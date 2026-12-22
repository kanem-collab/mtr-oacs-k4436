"""Creating, changing and deleting roles [PS §4.2.1.3.2].

Nobody can hand out more than they have: a role can only be created, changed or deleted by
someone who holds every permission in it, before and after. Otherwise an administrator could
give their own role a permission reserved for superadmins.
"""

import logging
import re
from collections.abc import Collection
from dataclasses import dataclass

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from oacs.core.errors import AppError, ConflictError, NotFoundError
from oacs.models.auth import PermissionRecord, Role, RolePermission, UserRole
from oacs.services.auth.errors import PermissionDeniedError
from oacs.services.auth.sessions import AuthContext

logger = logging.getLogger(__name__)

# The roles the migrations create. They can be changed or copied, but not deleted
# [architecture §9.1].
DEFAULT_ROLES = frozenset(
    {"superadmin", "admin", "ml_engineer", "maintenance_engineer", "operator", "viewer"}
)
CODE_PATTERN = re.compile(r"[a-z][a-z0-9_]{1,31}")
NAME_MAX_LENGTH = 64
DESCRIPTION_MAX_LENGTH = 500


class InvalidRoleError(AppError):
    code = "invalid_role"


@dataclass(frozen=True, slots=True)
class RoleDetails:
    role: Role
    permissions: frozenset[str]
    user_count: int

    @property
    def is_default(self) -> bool:
        return self.role.code in DEFAULT_ROLES


def require_within(actor: AuthContext, permissions: Collection[str]) -> None:
    """Refuse unless the actor holds all of these permissions themselves."""
    if not actor.permissions.issuperset(permissions):
        raise PermissionDeniedError("This includes permissions you do not have yourself")


async def list_permissions(db: AsyncSession) -> list[PermissionRecord]:
    return list(await db.scalars(select(PermissionRecord).order_by(PermissionRecord.code)))


async def list_roles(db: AsyncSession) -> list[RoleDetails]:
    permissions: dict[str, set[str]] = {}
    for role_code, permission in await db.execute(
        select(RolePermission.role_code, RolePermission.permission_code)
    ):
        permissions.setdefault(role_code, set()).add(permission)
    counts = {
        code: count
        for code, count in await db.execute(
            select(UserRole.role_code, func.count()).group_by(UserRole.role_code)
        )
    }
    return [
        RoleDetails(role, frozenset(permissions.get(role.code, ())), counts.get(role.code, 0))
        for role in await db.scalars(select(Role).order_by(Role.name))
    ]


async def role_permissions(db: AsyncSession, codes: Collection[str]) -> frozenset[str]:
    """Every permission these roles add up to."""
    query = select(RolePermission.permission_code).where(RolePermission.role_code.in_(codes))
    return frozenset(await db.scalars(query))


async def get_role(db: AsyncSession, code: str, *, lock: bool = False) -> RoleDetails:
    query = select(Role).where(Role.code == code).execution_options(populate_existing=True)
    role = await db.scalar(query.with_for_update() if lock else query)
    if role is None:
        raise NotFoundError(f"No role {code!r}")
    users = await db.scalar(
        select(func.count()).select_from(UserRole).where(UserRole.role_code == code)
    )
    return RoleDetails(role, await role_permissions(db, [code]), users or 0)


async def create_role(
    db: AsyncSession,
    actor: AuthContext,
    *,
    code: str,
    name: str,
    description: str = "",
    permissions: Collection[str] = (),
) -> RoleDetails:
    if not CODE_PATTERN.fullmatch(code):
        raise InvalidRoleError(
            "Role code must be 2 to 32 lower-case letters, digits or underscores, "
            "starting with a letter"
        )
    name = await _check_name(db, name)
    _check_description(description)
    await _check_permissions(db, permissions)
    require_within(actor, permissions)
    if await db.get(Role, code) is not None:
        raise ConflictError(f"Role {code!r} already exists")
    db.add(Role(code=code, name=name, description=description.strip()))
    await db.flush()
    await _set_permissions(db, code, permissions)
    logger.info("Role %s created by user %s", code, actor.user.id)
    return await get_role(db, code)


async def update_role(
    db: AsyncSession,
    actor: AuthContext,
    code: str,
    *,
    name: str | None = None,
    description: str | None = None,
    permissions: Collection[str] | None = None,
) -> RoleDetails:
    """Change what is given; None leaves it as it is. Applies to its users' next request."""
    current = await _editable(db, actor, code)
    if name is not None:
        current.role.name = await _check_name(db, name, except_code=code)
    if description is not None:
        _check_description(description)
        current.role.description = description.strip()
    await db.flush()
    if permissions is not None:
        await _check_permissions(db, permissions)
        require_within(actor, permissions)
        await _set_permissions(db, code, permissions)
    logger.info("Role %s changed by user %s", code, actor.user.id)
    return await get_role(db, code)


async def delete_role(db: AsyncSession, actor: AuthContext, code: str) -> None:
    current = await _editable(db, actor, code)
    if current.is_default:
        raise ConflictError("Default roles cannot be deleted")
    if current.user_count:
        raise ConflictError(f"{current.user_count} user(s) still hold this role")
    await db.execute(delete(Role).where(Role.code == code))
    logger.info("Role %s deleted by user %s", code, actor.user.id)


async def _editable(db: AsyncSession, actor: AuthContext, code: str) -> RoleDetails:
    current = await get_role(db, code, lock=True)
    if current.role.is_protected:
        raise ConflictError(f"The role {code!r} cannot be changed")
    require_within(actor, current.permissions)
    return current


async def _check_name(db: AsyncSession, name: str, *, except_code: str | None = None) -> str:
    name = name.strip()
    if not 1 <= len(name) <= NAME_MAX_LENGTH:
        raise InvalidRoleError(f"Role name must be 1 to {NAME_MAX_LENGTH} characters")
    holder = await db.scalar(select(Role.code).where(func.lower(Role.name) == name.lower()))
    if holder is not None and holder != except_code:
        raise ConflictError(f"A role named {name!r} already exists")
    return name


def _check_description(description: str) -> None:
    if len(description.strip()) > DESCRIPTION_MAX_LENGTH:
        raise InvalidRoleError(f"Description must be at most {DESCRIPTION_MAX_LENGTH} characters")


async def _check_permissions(db: AsyncSession, permissions: Collection[str]) -> None:
    unknown = set(permissions) - {p.code for p in await list_permissions(db)}
    if unknown:
        raise InvalidRoleError(f"Unknown permission: {', '.join(sorted(unknown))}")


async def _set_permissions(db: AsyncSession, code: str, permissions: Collection[str]) -> None:
    held = await role_permissions(db, [code])
    wanted = set(permissions)
    await db.execute(
        delete(RolePermission).where(
            RolePermission.role_code == code, RolePermission.permission_code.in_(held - wanted)
        )
    )
    db.add_all(RolePermission(role_code=code, permission_code=p) for p in sorted(wanted - held))
    await db.flush()
