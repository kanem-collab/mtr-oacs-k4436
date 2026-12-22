"""/systems: connected systems and their keys. Needs ``systems.manage``."""

import uuid

from fastapi import APIRouter, Response, status

from oacs.api.deps import CurrentAuth, DbSession, require_permission
from oacs.core.errors import ErrorResponse
from oacs.schemas.auth.system import (
    NewSystemKey,
    SystemCreate,
    SystemKeyCreate,
    SystemOut,
    SystemUpdate,
)
from oacs.services.auth import systems
from oacs.services.auth.permissions import Permission

router = APIRouter(
    prefix="/systems",
    dependencies=[require_permission(Permission.SYSTEMS_MANAGE)],
    responses={status_code: {"model": ErrorResponse} for status_code in (403, 404, 409)},
)


@router.get("")
async def list_systems(db: DbSession) -> list[SystemOut]:
    return [SystemOut.build(s) for s in await systems.list_systems(db)]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_system(body: SystemCreate, auth: CurrentAuth, db: DbSession) -> SystemOut:
    """Register a system. Create a key for it next."""
    return SystemOut.build(await systems.create_system(db, auth, **body.model_dump()))


@router.get("/{system_id}")
async def get_system(system_id: uuid.UUID, db: DbSession) -> SystemOut:
    return SystemOut.build(await systems.get_system(db, system_id))


@router.patch("/{system_id}")
async def update_system(
    system_id: uuid.UUID, body: SystemUpdate, auth: CurrentAuth, db: DbSession
) -> SystemOut:
    """Change a system. ``is_active: false`` stops all its keys at once."""
    return SystemOut.build(await systems.update_system(db, auth, system_id, **body.model_dump()))


@router.post("/{system_id}/keys", status_code=status.HTTP_201_CREATED)
async def create_key(
    system_id: uuid.UUID,
    body: SystemKeyCreate,
    auth: CurrentAuth,
    response: Response,
    db: DbSession,
) -> NewSystemKey:
    """Make a key. The response is the only time it is shown. Older keys keep working until
    they are revoked or expire."""
    record, key = await systems.create_key(db, auth, system_id, days=body.days)
    response.headers["Cache-Control"] = "no-store"
    return NewSystemKey.build(record, key)


@router.delete("/{system_id}/keys/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_key(
    system_id: uuid.UUID, key_id: uuid.UUID, auth: CurrentAuth, db: DbSession
) -> None:
    """Stop a key at once."""
    await systems.revoke_key(db, auth, system_id, key_id)
