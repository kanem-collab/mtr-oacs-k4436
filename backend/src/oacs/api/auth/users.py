"""/users: managing accounts. Needs ``users.manage``."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from oacs.api.deps import CurrentAuth, DbSession, require_permission
from oacs.core.errors import ErrorResponse
from oacs.schemas.auth.user import (
    PasswordReset,
    UserCreate,
    UserDetailsOut,
    UserLines,
    UserPage,
    UserRoles,
    UserUpdate,
)
from oacs.services.auth import user_admin
from oacs.services.auth.permissions import Permission

router = APIRouter(
    prefix="/users",
    dependencies=[require_permission(Permission.USERS_MANAGE)],
    responses={status_code: {"model": ErrorResponse} for status_code in (403, 404, 409)},
)


@router.get("")
async def users(
    db: DbSession,
    search: Annotated[str | None, Query(max_length=128)] = None,
    role: str | None = None,
    active: bool | None = None,
    limit: Annotated[int, Query(ge=1, le=user_admin.MAX_PAGE_SIZE)] = user_admin.DEFAULT_PAGE_SIZE,
    offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
) -> UserPage:
    """Accounts by username. ``search`` looks in the username, name and email."""
    items, total = await user_admin.list_users(
        db, search=search, role=role, active=active, limit=limit, offset=offset
    )
    return UserPage(items=[UserDetailsOut.build(u) for u in items], total=total)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_user(body: UserCreate, auth: CurrentAuth, db: DbSession) -> UserDetailsOut:
    """Create an account with a temporary password. You can only give roles within your own
    permissions."""
    return UserDetailsOut.build(await user_admin.add_user(db, auth, **body.model_dump()))


@router.get("/{user_id}")
async def user(user_id: uuid.UUID, db: DbSession) -> UserDetailsOut:
    return UserDetailsOut.build(await user_admin.get_user(db, user_id))


@router.patch("/{user_id}")
async def update_user(
    user_id: uuid.UUID, body: UserUpdate, auth: CurrentAuth, db: DbSession
) -> UserDetailsOut:
    """Change the name or email, or disable (``is_active: false``) and enable the account."""
    return UserDetailsOut.build(await user_admin.edit_user(db, auth, user_id, **body.model_dump()))


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(user_id: uuid.UUID, auth: CurrentAuth, db: DbSession) -> None:
    """Close the account for good. Its username is never used again."""
    await user_admin.delete_user(db, auth, user_id)


@router.put("/{user_id}/roles")
async def set_roles(
    user_id: uuid.UUID, body: UserRoles, auth: CurrentAuth, db: DbSession
) -> UserDetailsOut:
    """Replace the user's roles."""
    return UserDetailsOut.build(await user_admin.set_roles(db, auth, user_id, body.roles))


@router.put("/{user_id}/lines")
async def set_lines(
    user_id: uuid.UUID, body: UserLines, auth: CurrentAuth, db: DbSession
) -> UserDetailsOut:
    """Replace the lines the user covers."""
    return UserDetailsOut.build(await user_admin.set_lines(db, auth, user_id, body.lines))


@router.put("/{user_id}/password", status_code=status.HTTP_204_NO_CONTENT)
async def reset_password(
    user_id: uuid.UUID, body: PasswordReset, auth: CurrentAuth, db: DbSession
) -> None:
    """Set a temporary password and lift any lockout."""
    await user_admin.reset_password(db, auth, user_id, body.password)
