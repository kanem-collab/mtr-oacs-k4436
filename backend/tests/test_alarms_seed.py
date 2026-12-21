"""The demo seed: catalog mapping, made-up values, skips, repeat runs, reset and dummy mode."""

import json
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from oacs.models.alarms import Alarm, MediaFile, Train
from oacs.services.alarms.seed import (
    CatalogError,
    delete_demo_alarms,
    operating_day,
    seed_dummy,
    seed_from_catalog,
)

pytestmark = pytest.mark.db


def asset(path: str | None, size: int = 1000) -> dict[str, Any]:
    if path is None:
        return {"path": None, "size_bytes": 0, "is_zero_byte": True, "exists": False}
    return {"path": path, "size_bytes": size, "is_zero_byte": size == 0, "exists": True}


def entry(event_id: str, event_date: str | None = "2026-01-05", **assets: Any) -> dict[str, Any]:
    folder = f"data/Overlap/2026/01/05/{event_id}"
    files = {
        "left_jpg": asset(f"{folder}_left.jpg"),
        "left_mp4": asset(f"{folder}_left.mp4"),
        "right_jpg": asset(f"{folder}_right.jpg"),
        "right_mp4": asset(f"{folder}_right.mp4"),
    } | assets
    return {
        "event_id": event_id,
        "event_date": event_date,
        "context_label": "Overlap",
        "line": "2026",  # the catalog's line field is wrong and must be ignored
        "assets": files,
    }


@pytest.fixture
def catalog(tmp_path: Path) -> Path:
    path = tmp_path / "events.jsonl"
    rows = [
        entry("1001"),
        entry("1002", right_mp4=asset(None), left_jpg=asset("data/x/1002_left.jpg", size=0)),
        entry("1003", event_date=None),
    ]
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    return path


async def alarms(db: AsyncSession) -> list[Alarm]:
    query = select(Alarm).options(selectinload(Alarm.media)).order_by(Alarm.source_alarm_id)
    return list((await db.execute(query)).scalars())


async def test_seed_from_catalog(db_session: AsyncSession, catalog: Path) -> None:
    result = await seed_from_catalog(db_session, catalog)
    assert (result.created, result.updated) == (2, 0)
    assert result.skipped == {"no date": 1}
    assert result.media_files == 6

    first, second = await alarms(db_session)
    assert first.source == "demo"
    assert first.line_code in {"tml", "tcl"}
    assert first.context_label == first.fault_item == "Overlap"
    assert first.raw_record["event_id"] == "1001"
    assert first.media_complete
    assert {m.storage_key for m in first.media} == {
        f"Overlap/2026/01/05/1001_{side}.{ext}"
        for side in ("left", "right")
        for ext in ("jpg", "mp4")
    }
    # Missing and zero-byte files get no row.
    assert {(m.kind, m.camera) for m in second.media} == {("image", "right"), ("video", "left")}
    assert not second.media_complete


async def test_lines_and_trains_are_created(db_session: AsyncSession, catalog: Path) -> None:
    await seed_from_catalog(db_session, catalog)
    trains = (await db_session.execute(select(Train.line_code, Train.opms_train_no))).all()
    assert sorted(trains) == [("tcl", "T16"), ("tml", "T27")]


async def test_seeding_twice_changes_nothing(db_session: AsyncSession, catalog: Path) -> None:
    await seed_from_catalog(db_session, catalog)
    before = [
        (a.line_code, a.occurred_at, a.speed, a.fault_section) for a in await alarms(db_session)
    ]
    again = await seed_from_catalog(db_session, catalog)
    assert (again.created, again.updated) == (0, 2)
    db_session.expunge_all()
    after = [
        (a.line_code, a.occurred_at, a.speed, a.fault_section) for a in await alarms(db_session)
    ]
    assert after == before


async def test_values_stay_on_the_event_date_in_hong_kong(
    db_session: AsyncSession, catalog: Path
) -> None:
    await seed_from_catalog(db_session, catalog)
    for alarm in await alarms(db_session):
        assert alarm.operating_day in {date(2026, 1, 4), date(2026, 1, 5)}
        assert alarm.track in {"UP", "DN"}
        assert alarm.speed is not None and 0 <= alarm.speed < 130


def test_operating_day_cutoff() -> None:
    # 00:30 Hong Kong time belongs to the day before; 01:30 to the same day.
    assert operating_day(datetime(2026, 1, 4, 16, 30, tzinfo=UTC)) == date(2026, 1, 4)
    assert operating_day(datetime(2026, 1, 4, 17, 30, tzinfo=UTC)) == date(2026, 1, 5)


async def test_reset_deletes_demo_alarms_and_their_files(
    db_session: AsyncSession, catalog: Path
) -> None:
    await seed_from_catalog(db_session, catalog)
    assert await delete_demo_alarms(db_session) == 2
    files = (await db_session.execute(select(func.count()).select_from(MediaFile))).scalar_one()
    assert files == 0


async def test_dummy(db_session: AsyncSession) -> None:
    result = await seed_dummy(db_session, 25)
    assert result.created == 25
    rows = await alarms(db_session)
    assert all(not a.media and not a.media_complete for a in rows)
    assert len({a.line_code for a in rows}) == 2
    again = await seed_dummy(db_session, 25)
    assert again.updated == 25


async def test_missing_catalog(db_session: AsyncSession, tmp_path: Path) -> None:
    with pytest.raises(CatalogError):
        await seed_from_catalog(db_session, tmp_path / "nope.jsonl")


async def test_bad_json_names_the_line(db_session: AsyncSession, tmp_path: Path) -> None:
    path = tmp_path / "events.jsonl"
    path.write_text(json.dumps(entry("1")) + "\n{not json\n")
    with pytest.raises(CatalogError, match=":2:"):
        await seed_from_catalog(db_session, path)
