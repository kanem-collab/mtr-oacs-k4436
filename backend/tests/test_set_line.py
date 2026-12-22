"""Setting up lines and trains."""

from datetime import time

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from oacs.core.errors import AppError, ConflictError
from oacs.services.alarms.lines import set_line

pytestmark = pytest.mark.db


async def test_add_then_change(db_session: AsyncSession) -> None:
    line, trains = await set_line(
        db_session, "erl", name="East Rail Line", opms_line_id="erl", trains=["t5"]
    )
    assert (line.opms_line_id, line.data_cutoff, trains) == ("erl", time(1, 0), ["T5"])
    line, trains = await set_line(db_session, "erl", trains=["T6", "T5"], data_cutoff=time(2, 0))
    assert (line.name, line.data_cutoff) == ("East Rail Line", time(2, 0))
    assert trains == ["T5", "T6"]


async def test_refused(db_session: AsyncSession) -> None:
    with pytest.raises(AppError, match="needs a name"):
        await set_line(db_session, "erl", trains=["T5"])
    await set_line(db_session, "erl", name="East Rail Line", opms_line_id="erl")
    with pytest.raises(ConflictError, match="'erl' already has"):
        await set_line(db_session, "ktl", name="Kwun Tong Line", opms_line_id="erl")
    with pytest.raises(AppError, match="cut-off"):
        await set_line(db_session, "erl", data_cutoff=time(0, 30))
