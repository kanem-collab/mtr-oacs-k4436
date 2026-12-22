import pytest

from oacs.services.auth.passwords import (
    PASSWORD_MAX_LENGTH,
    PASSWORD_MIN_LENGTH,
    WeakPasswordError,
    check_password_policy,
    hash_password,
    needs_rehash,
    verify_password,
)
from oacs.settings import Environment, Settings


async def test_hash_is_argon2id_and_verifies() -> None:
    password_hash = await hash_password("correct horse battery")
    assert password_hash.startswith("$argon2id$")  # what ck_users_password_hash_argon2id needs
    assert await verify_password(password_hash, "correct horse battery")
    assert not await verify_password(password_hash, "correct horse battery!")
    assert not needs_rehash(password_hash)


async def test_same_password_hashes_differently() -> None:
    assert await hash_password("correct horse battery") != await hash_password(
        "correct horse battery"
    )


async def test_unknown_user_never_verifies() -> None:
    assert not await verify_password(None, "not-a-real-password")


async def test_garbage_hash_does_not_raise() -> None:
    assert not await verify_password("not a hash", "whatever")


@pytest.mark.parametrize(
    "password",
    ["x" * (PASSWORD_MIN_LENGTH - 1), "x" * (PASSWORD_MAX_LENGTH + 1), " padded password", ""],
)
def test_policy_rejects(password: str) -> None:
    with pytest.raises(WeakPasswordError):
        check_password_policy(password)


def test_policy_accepts() -> None:
    check_password_policy("x" * PASSWORD_MIN_LENGTH)
    check_password_policy("a long pass phrase")


@pytest.mark.parametrize(
    ("environment", "override", "secure"),
    [
        (Environment.LOCAL, None, False),
        (Environment.TEST, None, False),
        (Environment.STAGING, None, True),
        (Environment.PRODUCTION, None, True),
        (Environment.PRODUCTION, False, False),
        (Environment.LOCAL, True, True),
    ],
)
def test_cookie_secure_default(
    environment: Environment, override: bool | None, secure: bool
) -> None:
    settings = Settings(
        environment=environment,
        database_password="a-real-one",
        media_signing_key="k" * 32,
        session_cookie_secure=override,
        _env_file=None,
    )
    assert settings.cookie_secure is secure


def test_session_durations() -> None:
    settings = Settings(_env_file=None)
    assert settings.session_idle_timeout.total_seconds() == 30 * 60
    assert settings.session_max_age.total_seconds() == 60 * 60
