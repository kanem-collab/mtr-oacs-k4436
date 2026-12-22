"""User accounts: create and look up.

Input is checked here, with messages a person can act on. The database's CHECK constraints
repeat the same rules as a second line of defence.
"""

import re
import uuid
from collections.abc import Collection
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from oacs.core.errors import AppError, ConflictError
from oacs.models.auth import User
from oacs.services.auth.passwords import check_password_policy, hash_password

USERNAME_PATTERN = re.compile(r"[A-Za-z0-9._-]{3,64}")
EMAIL_PATTERN = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
EMAIL_MAX_LENGTH = 254
DISPLAY_NAME_MAX_LENGTH = 128


class InvalidUserError(AppError):
    code = "invalid_user"


def normalise_username(username: str) -> str:
    username = username.strip()
    if not USERNAME_PATTERN.fullmatch(username):
        raise InvalidUserError(
            "Username must be 3 to 64 characters: letters, digits, dot, underscore or hyphen"
        )
    return username


def normalise_display_name(display_name: str) -> str:
    display_name = display_name.strip()
    if not 1 <= len(display_name) <= DISPLAY_NAME_MAX_LENGTH:
        raise InvalidUserError(f"Display name must be 1 to {DISPLAY_NAME_MAX_LENGTH} characters")
    return display_name


def normalise_email(email: str | None) -> str | None:
    if email is None or not email.strip():
        return None
    email = email.strip()
    if len(email) > EMAIL_MAX_LENGTH or not EMAIL_PATTERN.fullmatch(email):
        raise InvalidUserError("Email address is not valid")
    return email


async def get_by_username(session: AsyncSession, username: str) -> User | None:
    """The account with this username, ignoring case, including deleted ones."""
    result = await session.execute(
        select(User).where(func.lower(User.username) == username.strip().lower())
    )
    return result.scalar_one_or_none()


async def display_names(
    session: AsyncSession, user_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, str]:
    """These users' names, also of those who have been deleted."""
    query = select(User.id, User.display_name).where(User.id.in_(user_ids))
    return {user_id: name for user_id, name in await session.execute(query)}


async def check_email_free(
    session: AsyncSession, email: str, *, except_user: uuid.UUID | None = None
) -> None:
    holder = await session.scalar(
        select(User.id).where(func.lower(User.email) == email.lower(), User.deleted_at.is_(None))
    )
    if holder is not None and holder != except_user:
        raise ConflictError(f"Email {email!r} is already in use")


async def create_user(
    session: AsyncSession,
    *,
    username: str,
    display_name: str,
    password: str,
    email: str | None = None,
    must_change_password: bool = False,
) -> User:
    username = normalise_username(username)
    display_name = normalise_display_name(display_name)
    email = normalise_email(email)
    check_password_policy(password)

    # Usernames are never reused, so deleted accounts count too.
    if await get_by_username(session, username) is not None:
        raise ConflictError(f"Username {username!r} is already taken")
    if email is not None:
        await check_email_free(session, email)

    user = User(
        username=username,
        display_name=display_name,
        email=email,
        password_hash=await hash_password(password),
        password_changed_at=datetime.now(UTC),
        must_change_password=must_change_password,
    )
    session.add(user)
    await session.flush()
    return user
