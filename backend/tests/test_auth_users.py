"""Creating user accounts: the service and the ``oacs create-user`` command."""

import asyncio
import io
import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from oacs import cli
from oacs.core.errors import ConflictError
from oacs.models.auth import User
from oacs.services.auth.passwords import WeakPasswordError, verify_password
from oacs.services.auth.users import InvalidUserError, create_user, get_by_username

pytestmark = pytest.mark.db

PASSWORD = "correct horse battery"


async def test_create_user(db_session: AsyncSession) -> None:
    user = await create_user(
        db_session,
        username="  jdoe ",
        display_name=" Jane Doe ",
        email="jane@mtr.com.hk",
        password=PASSWORD,
    )
    assert user.username == "jdoe"
    assert user.display_name == "Jane Doe"
    assert user.is_active
    assert user.password_changed_at is not None
    assert await verify_password(user.password_hash, PASSWORD)
    assert await get_by_username(db_session, "JDOE") is user


async def test_username_taken_ignoring_case(db_session: AsyncSession) -> None:
    await create_user(db_session, username="jdoe", display_name="Jane", password=PASSWORD)
    with pytest.raises(ConflictError, match="already taken"):
        await create_user(db_session, username="JDoe", display_name="Jane", password=PASSWORD)


async def test_email_taken(db_session: AsyncSession) -> None:
    await create_user(
        db_session, username="jdoe", display_name="J", email="j@mtr.com.hk", password=PASSWORD
    )
    with pytest.raises(ConflictError, match="already in use"):
        await create_user(
            db_session, username="jdoe2", display_name="J", email="J@MTR.com.hk", password=PASSWORD
        )


@pytest.mark.parametrize(
    ("fields", "error"),
    [
        ({"username": "a b"}, InvalidUserError),
        ({"display_name": "  "}, InvalidUserError),
        ({"email": "not-an-email"}, InvalidUserError),
        ({"password": "short"}, WeakPasswordError),
    ],
)
async def test_invalid_input(
    db_session: AsyncSession, fields: dict[str, str], error: type[Exception]
) -> None:
    values = {"username": "jdoe", "display_name": "Jane", "password": PASSWORD} | fields
    with pytest.raises(error):
        await create_user(db_session, **values)


async def test_cli_creates_user(
    database_url: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    username = f"cli-{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr("sys.stdin", io.StringIO(PASSWORD + "\n"))

    # The command runs its own event loop, like it does from a terminal.
    exit_code = await _run_in_thread(
        ["create-user", "--username", username, "--display-name", "CLI", "--password-stdin"]
    )

    assert exit_code == 0
    assert f"Created user {username}" in capsys.readouterr().out
    engine = create_async_engine(database_url)
    async with engine.connect() as connection:
        found = await connection.scalar(select(User.id).where(User.username == username))
    await engine.dispose()
    assert found is not None

    # Grant and revoke by username, ignoring case.
    grant = ["--username", username.upper(), "--role", "admin"]
    assert await _run_in_thread(["grant-role", *grant]) == 0
    assert "now has the role admin" in capsys.readouterr().out
    assert await _run_in_thread(["revoke-role", *grant]) == 0
    assert await _run_in_thread(["revoke-role", *grant]) == 1
    assert "does not hold the role" in capsys.readouterr().err
    assert await _run_in_thread(["grant-role", "--username", "nobody", "--role", "admin"]) == 1


async def test_cli_reports_errors(
    database_url: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO("short\n"))
    exit_code = await _run_in_thread(
        ["create-user", "--username", "x-user", "--display-name", "X", "--password-stdin"]
    )
    assert exit_code == 1
    assert "at least 12 characters" in capsys.readouterr().err


def test_cli_password_mismatch(monkeypatch: pytest.MonkeyPatch) -> None:
    answers = iter([PASSWORD, PASSWORD + "!"])
    monkeypatch.setattr("getpass.getpass", lambda _prompt: next(answers))
    exit_code = cli.main(["create-user", "--username", "jdoe", "--display-name", "J"])
    assert exit_code == 1


async def _run_in_thread(argv: list[str]) -> int:
    return await asyncio.to_thread(cli.main, argv)
