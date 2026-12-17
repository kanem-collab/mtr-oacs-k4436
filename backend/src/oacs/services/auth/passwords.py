"""Password hashing with Argon2id, and the password policy.

Hashing is deliberately slow (tens of milliseconds), so the async helpers run it in a worker
thread instead of blocking the event loop.
"""

import asyncio

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from oacs.core.errors import AppError

# argon2-cffi's defaults follow RFC 9106's second recommended profile (Argon2id, 64 MiB,
# 3 iterations). Changing them here upgrades old hashes at their owner's next sign-in.
_hasher = PasswordHasher()

PASSWORD_MIN_LENGTH = 12
# Long enough for passphrases; short enough that hashing a submitted value stays cheap.
PASSWORD_MAX_LENGTH = 128

# Verified against when the username is unknown, so the response takes as long as for a
# real account and does not reveal which usernames exist.
_DUMMY_HASH = _hasher.hash("not-a-real-password")


class WeakPasswordError(AppError):
    code = "weak_password"


def check_password_policy(password: str) -> None:
    """Raise WeakPasswordError if ``password`` breaks the policy."""
    if len(password) < PASSWORD_MIN_LENGTH:
        raise WeakPasswordError(f"Password must be at least {PASSWORD_MIN_LENGTH} characters")
    if len(password) > PASSWORD_MAX_LENGTH:
        raise WeakPasswordError(f"Password must be at most {PASSWORD_MAX_LENGTH} characters")
    if password.strip() != password:
        raise WeakPasswordError("Password must not start or end with a space")


def hash_password_sync(password: str) -> str:
    return _hasher.hash(password)


def verify_password_sync(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


async def hash_password(password: str) -> str:
    return await asyncio.to_thread(hash_password_sync, password)


async def verify_password(password_hash: str | None, password: str) -> bool:
    """Check ``password``. With no hash (unknown user), spend the same time and fail."""
    if password_hash is None:
        await asyncio.to_thread(verify_password_sync, _DUMMY_HASH, password)
        return False
    return await asyncio.to_thread(verify_password_sync, password_hash, password)
