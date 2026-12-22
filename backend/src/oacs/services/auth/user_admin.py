"""Managing other people's accounts [PS §4.2.1.3.1].

An administrator can only act on someone whose permissions they all hold themselves, and only
give or take roles within their own permissions. Without that, resetting a superadmin's
password would be a way to become one. Nobody disables, deletes or changes the roles of their
own account, so a slip cannot lock the last administrator out.
"""

import logging
import uuid
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from oacs.core.errors import ConflictError, NotFoundError
from oacs.models.auth import Role, User, UserLine, UserRole
from oacs.services.auth.events import record_event
from oacs.services.auth.lines import set_user_lines
from oacs.services.auth.passwords import check_password_policy, hash_password
from oacs.services.auth.role_admin import require_within, role_permissions
from oacs.services.auth.roles import grant_role, keep_a_superadmin, load_access, revoke_role
from oacs.services.auth.sessions import AuthContext, revoke_user_sessions
from oacs.services.auth.users import (
    check_email_free,
    create_user,
    normalise_display_name,
    normalise_email,
)

logger = logging.getLogger(__name__)

DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 200


@dataclass(frozen=True, slots=True)
class UserDetails:
    user: User
    roles: list[tuple[str, str]]  # (code, name), by name
    lines: list[str]


async def list_users(
    db: AsyncSession,
    *,
    search: str | None = None,
    role: str | None = None,
    active: bool | None = None,
    limit: int = DEFAULT_PAGE_SIZE,
    offset: int = 0,
) -> tuple[list[UserDetails], int]:
    """One page of accounts by username, and how many match. Deleted ones are left out."""
    query = select(User).where(User.deleted_at.is_(None))
    if search and search.strip():
        text = search.strip()
        query = query.where(
            or_(
                *(
                    column.icontains(text, autoescape=True)
                    for column in (User.username, User.display_name, User.email)
                )
            )
        )
    if role is not None:
        query = query.where(User.id.in_(select(UserRole.user_id).where(UserRole.role_code == role)))
    if active is not None:
        query = query.where(User.is_active.is_(active))
    total = await db.scalar(select(func.count()).select_from(query.subquery()))
    page = await db.scalars(
        query.order_by(func.lower(User.username)).limit(min(limit, MAX_PAGE_SIZE)).offset(offset)
    )
    return await _details(db, page.all()), total or 0


async def get_user(db: AsyncSession, user_id: uuid.UUID) -> UserDetails:
    return (await _details(db, [await _find(db, user_id)]))[0]


async def add_user(
    db: AsyncSession,
    actor: AuthContext,
    *,
    username: str,
    display_name: str,
    password: str,
    email: str | None = None,
    roles: Collection[str] = (),
    lines: Collection[str] = (),
) -> UserDetails:
    """Create an account. The password is temporary: its owner must choose their own."""
    require_within(actor, await role_permissions(db, roles))
    user = await create_user(
        db,
        username=username,
        display_name=display_name,
        password=password,
        email=email,
        must_change_password=True,
    )
    for code in sorted(set(roles)):
        await grant_role(db, user, code)
    if lines:
        await set_user_lines(db, user, lines)
    logger.info("User %s created by user %s", user.id, actor.user.id)
    return await get_user(db, user.id)


async def edit_user(
    db: AsyncSession,
    actor: AuthContext,
    user_id: uuid.UUID,
    *,
    display_name: str | None = None,
    email: str | None = None,
    is_active: bool | None = None,
) -> UserDetails:
    """Change what is given; None leaves it as it is, and an empty email removes it."""
    user = await _target(db, actor, user_id)
    if display_name is not None:
        user.display_name = normalise_display_name(display_name)
    if email is not None:
        wanted = normalise_email(email)
        if wanted is not None:
            await check_email_free(db, wanted, except_user=user.id)
        user.email = wanted
    if is_active is not None and is_active != user.is_active:
        _not_yourself(actor, user, "disable")
        if not is_active:
            await keep_a_superadmin(db, user)
        user.is_active = is_active
        if not is_active:
            await revoke_user_sessions(db, user.id, "user_disabled")
    await db.flush()
    logger.info("User %s changed by user %s", user.id, actor.user.id)
    return await get_user(db, user.id)


async def delete_user(db: AsyncSession, actor: AuthContext, user_id: uuid.UUID) -> None:
    """Close an account for good. The row stays, for the audit trail; its username is not
    reused."""
    user = await _target(db, actor, user_id)
    _not_yourself(actor, user, "delete")
    await keep_a_superadmin(db, user)
    user.is_active = False
    user.deleted_at = datetime.now(UTC)
    await db.flush()
    await revoke_user_sessions(db, user.id, "user_disabled")
    logger.info("User %s deleted by user %s", user.id, actor.user.id)


async def set_roles(
    db: AsyncSession, actor: AuthContext, user_id: uuid.UUID, codes: Collection[str]
) -> UserDetails:
    """Replace the user's roles."""
    user = await _target(db, actor, user_id)
    _not_yourself(actor, user, "change the roles of")
    held = set((await load_access(db, user.id)).roles)
    wanted = set(codes)
    require_within(actor, await role_permissions(db, held ^ wanted))
    for code in sorted(wanted - held):
        await grant_role(db, user, code)
    for code in sorted(held - wanted):
        await revoke_role(db, user, code)
    logger.info("Roles of user %s set to %s by user %s", user.id, sorted(wanted), actor.user.id)
    return await get_user(db, user.id)


async def set_lines(
    db: AsyncSession, actor: AuthContext, user_id: uuid.UUID, codes: Collection[str]
) -> UserDetails:
    """Replace the lines the user covers."""
    user = await _target(db, actor, user_id)
    await set_user_lines(db, user, codes)
    return await get_user(db, user.id)


async def reset_password(
    db: AsyncSession, actor: AuthContext, user_id: uuid.UUID, password: str
) -> None:
    """Set a temporary password, which its owner must change, lift any lockout, and sign them
    out everywhere."""
    user = await _target(db, actor, user_id)
    _not_yourself(actor, user, "reset the password of")
    check_password_policy(password)
    user.password_hash = await hash_password(password)
    user.password_changed_at = datetime.now(UTC)
    user.must_change_password = True
    user.failed_login_count = 0
    user.locked_until = None
    await db.flush()
    await revoke_user_sessions(db, user.id, "password_changed")
    await record_event(db, "password_changed", user_id=user.id)
    logger.info("Password of user %s reset by user %s", user.id, actor.user.id)


async def _find(db: AsyncSession, user_id: uuid.UUID, *, lock: bool = False) -> User:
    query = (
        select(User)
        .where(User.id == user_id, User.deleted_at.is_(None))
        .execution_options(populate_existing=True)
    )
    user = await db.scalar(query.with_for_update() if lock else query)
    if user is None:
        raise NotFoundError("No such user")
    return user


async def _target(db: AsyncSession, actor: AuthContext, user_id: uuid.UUID) -> User:
    """The user to act on, locked, if the actor may act on them."""
    user = await _find(db, user_id, lock=True)
    require_within(actor, (await load_access(db, user.id)).permissions)
    return user


def _not_yourself(actor: AuthContext, user: User, action: str) -> None:
    if user.id == actor.user.id:
        raise ConflictError(f"You cannot {action} your own account here")


async def _details(db: AsyncSession, users: Sequence[User]) -> list[UserDetails]:
    ids = [user.id for user in users]
    roles: dict[uuid.UUID, list[tuple[str, str]]] = {}
    for user_id, code, name in await db.execute(
        select(UserRole.user_id, Role.code, Role.name)
        .join(Role, Role.code == UserRole.role_code)
        .where(UserRole.user_id.in_(ids))
        .order_by(Role.name)
    ):
        roles.setdefault(user_id, []).append((code, name))
    lines: dict[uuid.UUID, list[str]] = {}
    for user_id, code in await db.execute(
        select(UserLine.user_id, UserLine.line_code)
        .where(UserLine.user_id.in_(ids))
        .order_by(UserLine.line_code)
    ):
        lines.setdefault(user_id, []).append(code)
    return [UserDetails(u, roles.get(u.id, []), lines.get(u.id, [])) for u in users]
