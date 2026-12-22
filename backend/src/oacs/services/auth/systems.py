"""Connected systems: registering them, their keys, and checking a key on a request
[PS §4.3.2.2.2].

A system sends ``Authorization: Bearer <key>``. It has its own permissions, never a role or a
session, and can never manage users, roles or other systems. To replace a key without an
interruption, create the new one, change the system over, then revoke the old one.
"""

import logging
import secrets
import uuid
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from oacs.core.errors import AppError, ConflictError, NotFoundError
from oacs.models.auth import ConnectedSystem, SystemKey, SystemPermission
from oacs.services.auth.errors import NotAuthenticatedError, PermissionDeniedError
from oacs.services.auth.permissions import Permission
from oacs.services.auth.role_admin import require_within
from oacs.services.auth.sessions import TOKEN_BYTES, AuthContext, hash_token

logger = logging.getLogger(__name__)

# Makes a leaked key recognisable, to people and to secret scanners.
KEY_START = "oacs_"
PREFIX_LENGTH = len(KEY_START) + 6
DEFAULT_KEY_DAYS = 365
MAX_KEY_DAYS = 730
NAME_MAX_LENGTH = 64
DESCRIPTION_MAX_LENGTH = 500
# last_used_at is written at most this often.
TOUCH_INTERVAL = timedelta(minutes=1)

# Everything else is for people.
SYSTEM_PERMISSIONS = frozenset(
    {
        Permission.ALARMS_VIEW,
        Permission.ALARMS_REVIEW,
        Permission.DASHBOARD_VIEW,
        Permission.DATA_EXPORT,
        Permission.DATA_IMPORT,
        Permission.ML_VIEW,
        Permission.ML_RUN,
        Permission.ML_TRAIN,
    }
)


class InvalidSystemError(AppError):
    code = "invalid_system"


@dataclass(frozen=True, slots=True)
class SystemContext:
    """The connected system making a request, and what it may do."""

    system: ConnectedSystem
    permissions: frozenset[str]

    def require(self, *permissions: Permission) -> None:
        if self.permissions.isdisjoint(permissions):
            logger.warning("Denied %s to system %s", " or ".join(permissions), self.system.id)
            raise PermissionDeniedError("This system is not allowed to do this")


@dataclass(frozen=True, slots=True)
class SystemDetails:
    system: ConnectedSystem
    permissions: frozenset[str]
    keys: list[SystemKey]  # newest first


async def authenticate_key(
    db: AsyncSession, key: str, *, now: datetime | None = None
) -> SystemContext:
    """The system this key belongs to. Raises NotAuthenticatedError unless the key is live."""
    now = now or datetime.now(UTC)
    row = (
        await db.execute(
            select(SystemKey, ConnectedSystem)
            .join(ConnectedSystem, ConnectedSystem.id == SystemKey.system_id)
            .where(SystemKey.key_hash == hash_token(key))
        )
    ).one_or_none()
    if row is None:
        logger.warning("Request with an unknown system key")
        raise NotAuthenticatedError("Unknown key", code="invalid_key")
    record, system = row
    if record.revoked_at is not None or now >= record.expires_at or not system.is_active:
        logger.warning("Request with ended key %s of system %s", record.prefix, system.id)
        raise NotAuthenticatedError("This key is no longer valid", code="invalid_key")
    if record.last_used_at is None or now - record.last_used_at >= TOUCH_INTERVAL:
        record.last_used_at = now
        await db.flush()
    return SystemContext(system, await _permissions(db, system.id))


async def list_systems(db: AsyncSession) -> list[SystemDetails]:
    systems = await db.scalars(select(ConnectedSystem).order_by(func.lower(ConnectedSystem.name)))
    return await _details(db, systems.all())


async def get_system(db: AsyncSession, system_id: uuid.UUID) -> SystemDetails:
    return (await _details(db, [await _find(db, system_id)]))[0]


async def create_system(
    db: AsyncSession,
    actor: AuthContext,
    *,
    name: str,
    description: str = "",
    permissions: Collection[str] = (),
) -> SystemDetails:
    """Register a system. It cannot call the API until it is given a key."""
    _check_permissions(actor, permissions)
    system = ConnectedSystem(
        name=await _check_name(db, name),
        description=_check_description(description),
        created_by=actor.user.id,
    )
    db.add(system)
    await db.flush()
    await _set_permissions(db, system.id, permissions)
    logger.info("System %s registered by user %s", system.id, actor.user.id)
    return await get_system(db, system.id)


async def update_system(
    db: AsyncSession,
    actor: AuthContext,
    system_id: uuid.UUID,
    *,
    name: str | None = None,
    description: str | None = None,
    is_active: bool | None = None,
    permissions: Collection[str] | None = None,
) -> SystemDetails:
    """Change what is given; None leaves it as it is. Applies to the system's next request."""
    system = await _editable(db, actor, system_id)
    if name is not None:
        system.name = await _check_name(db, name, except_id=system.id)
    if description is not None:
        system.description = _check_description(description)
    if is_active is not None:
        system.is_active = is_active
    await db.flush()
    if permissions is not None:
        _check_permissions(actor, permissions)
        await _set_permissions(db, system.id, permissions)
    logger.info("System %s changed by user %s", system.id, actor.user.id)
    return await get_system(db, system.id)


async def create_key(
    db: AsyncSession, actor: AuthContext, system_id: uuid.UUID, *, days: int = DEFAULT_KEY_DAYS
) -> tuple[SystemKey, str]:
    """A new key, next to any the system already has. Returns it with the key itself, which
    is not stored and cannot be shown again."""
    system = await _editable(db, actor, system_id)
    key = KEY_START + secrets.token_urlsafe(TOKEN_BYTES)
    now = datetime.now(UTC)
    record = SystemKey(
        system_id=system.id,
        key_hash=hash_token(key),
        prefix=key[:PREFIX_LENGTH],
        created_at=now,
        expires_at=now + timedelta(days=days),
    )
    db.add(record)
    await db.flush()
    logger.info("Key %s of system %s made by user %s", record.prefix, system.id, actor.user.id)
    return record, key


async def revoke_key(
    db: AsyncSession, actor: AuthContext, system_id: uuid.UUID, key_id: uuid.UUID
) -> None:
    # No check of the system's permissions: anyone who manages systems can stop a leaked key.
    system = await _find(db, system_id)
    record = await db.scalar(
        select(SystemKey).where(SystemKey.id == key_id, SystemKey.system_id == system.id)
    )
    if record is None:
        raise NotFoundError("No such key")
    if record.revoked_at is None:
        record.revoked_at = datetime.now(UTC)
        await db.flush()
    logger.info("Key %s of system %s revoked by user %s", record.prefix, system.id, actor.user.id)


async def _find(db: AsyncSession, system_id: uuid.UUID) -> ConnectedSystem:
    system = await db.get(ConnectedSystem, system_id)
    if system is None:
        raise NotFoundError("No such connected system")
    return system


async def _editable(db: AsyncSession, actor: AuthContext, system_id: uuid.UUID) -> ConnectedSystem:
    """As for users: nobody can act through a system that can do more than they can."""
    system = await _find(db, system_id)
    require_within(actor, await _permissions(db, system.id))
    return system


async def _permissions(db: AsyncSession, system_id: uuid.UUID) -> frozenset[str]:
    query = select(SystemPermission.permission_code).where(SystemPermission.system_id == system_id)
    return frozenset(await db.scalars(query))


async def _details(db: AsyncSession, systems: Sequence[ConnectedSystem]) -> list[SystemDetails]:
    ids = [system.id for system in systems]
    permissions: dict[uuid.UUID, set[str]] = {}
    for held in await db.scalars(
        select(SystemPermission).where(SystemPermission.system_id.in_(ids))
    ):
        permissions.setdefault(held.system_id, set()).add(held.permission_code)
    keys: dict[uuid.UUID, list[SystemKey]] = {}
    for key in await db.scalars(
        select(SystemKey)
        .where(SystemKey.system_id.in_(ids))
        .order_by(SystemKey.created_at.desc(), SystemKey.id)
    ):
        keys.setdefault(key.system_id, []).append(key)
    return [
        SystemDetails(s, frozenset(permissions.get(s.id, ())), keys.get(s.id, [])) for s in systems
    ]


async def _check_name(db: AsyncSession, name: str, *, except_id: uuid.UUID | None = None) -> str:
    name = name.strip()
    if not 1 <= len(name) <= NAME_MAX_LENGTH:
        raise InvalidSystemError(f"Name must be 1 to {NAME_MAX_LENGTH} characters")
    holder = await db.scalar(
        select(ConnectedSystem.id).where(func.lower(ConnectedSystem.name) == name.lower())
    )
    if holder is not None and holder != except_id:
        raise ConflictError(f"A system named {name!r} already exists")
    return name


def _check_description(description: str) -> str:
    description = description.strip()
    if len(description) > DESCRIPTION_MAX_LENGTH:
        raise InvalidSystemError(f"Description must be at most {DESCRIPTION_MAX_LENGTH} characters")
    return description


def _check_permissions(actor: AuthContext, permissions: Collection[str]) -> None:
    refused = set(permissions) - {str(p) for p in SYSTEM_PERMISSIONS}
    if refused:
        raise InvalidSystemError(f"A system cannot have: {', '.join(sorted(refused))}")
    require_within(actor, permissions)


async def _set_permissions(
    db: AsyncSession, system_id: uuid.UUID, permissions: Collection[str]
) -> None:
    await db.execute(delete(SystemPermission).where(SystemPermission.system_id == system_id))
    db.add_all(
        SystemPermission(system_id=system_id, permission_code=p) for p in sorted(set(permissions))
    )
    await db.flush()
