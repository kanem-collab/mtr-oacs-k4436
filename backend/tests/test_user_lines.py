"""Assigning users to lines: the service, the command, and what /auth/me returns."""

import asyncio
import uuid
from collections.abc import AsyncIterator

import pytest
from httpx2 import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from oacs import cli
from oacs.core.errors import NotFoundError
from oacs.services.alarms.ingest import ensure_line
from oacs.services.auth.lines import set_user_lines, user_lines
from oacs.services.auth.roles import grant_role
from oacs.services.auth.users import create_user
from tests.alarm_data import add_alarms, cleanup, record

pytestmark = pytest.mark.db

PASSWORD = "correct horse battery"


async def _add_lines(session: AsyncSession) -> None:
    await ensure_line(session, code="tml", name="Tuen Ma Line", opms_line_id="tml2")
    await ensure_line(session, code="tcl", name="Tung Chung Line", opms_line_id="tcl2")


async def test_set_replaces_the_list(db_session: AsyncSession) -> None:
    await _add_lines(db_session)
    user = await create_user(db_session, username="jdoe", display_name="J", password=PASSWORD)
    assert await user_lines(db_session, user.id) == []

    assert await set_user_lines(db_session, user, ["tml", "tcl", "tml"]) == ["tcl", "tml"]
    assert await user_lines(db_session, user.id) == ["tcl", "tml"]
    await set_user_lines(db_session, user, ["tcl"])
    assert await user_lines(db_session, user.id) == ["tcl"]
    await set_user_lines(db_session, user, [])
    assert await user_lines(db_session, user.id) == []


async def test_unknown_line_changes_nothing(db_session: AsyncSession) -> None:
    await _add_lines(db_session)
    user = await create_user(db_session, username="jdoe", display_name="J", password=PASSWORD)
    await set_user_lines(db_session, user, ["tml"])
    with pytest.raises(NotFoundError, match=r"No line xyz\. Lines: tcl, tml"):
        await set_user_lines(db_session, user, ["tcl", "xyz"])
    assert await user_lines(db_session, user.id) == ["tml"]


async def test_deleting_a_line_drops_its_assignments(db_session: AsyncSession) -> None:
    await _add_lines(db_session)
    user = await create_user(db_session, username="jdoe", display_name="J", password=PASSWORD)
    await set_user_lines(db_session, user, ["tml", "tcl"])
    await db_session.execute(text("DELETE FROM lines WHERE code = 'tml'"))
    assert await user_lines(db_session, user.id) == ["tcl"]


@pytest.fixture
async def operator(database_url: str) -> AsyncIterator[str]:
    """A committed operator, with one alarm on each line."""
    await add_alarms(database_url, [record(1), record(2, line_code="tcl", train_no="T16")])
    username = f"line-{uuid.uuid4().hex[:8]}"
    engine = create_async_engine(database_url)
    async with AsyncSession(engine) as session, session.begin():
        user = await create_user(session, username=username, display_name="L", password=PASSWORD)
        await grant_role(session, user, "operator")
    await engine.dispose()
    yield username
    await cleanup(database_url)


async def test_command_and_me(
    db_client: AsyncClient, operator: str, capsys: pytest.CaptureFixture[str]
) -> None:
    async def run(*lines: str) -> int:
        argv = ["set-lines", "--username", operator, "--lines", *lines]
        return await asyncio.to_thread(cli.main, argv)

    assert await run("tcl") == 0
    assert f"{operator} covers: tcl" in capsys.readouterr().out
    login = await db_client.post(
        "/api/v1/auth/login", json={"username": operator, "password": PASSWORD}
    )
    assert login.json()["lines"] == ["tcl"]

    # A default, not a limit: the API still returns the other line's alarms.
    alarms = (await db_client.get("/api/v1/alarms")).json()["items"]
    assert {a["line_code"] for a in alarms} == {"tcl", "tml"}

    assert await run("nope") == 1
    assert "No line nope" in capsys.readouterr().err
    assert await run() == 0
    assert "covers no particular line" in capsys.readouterr().out
    assert (await db_client.get("/api/v1/auth/me")).json()["lines"] == []
