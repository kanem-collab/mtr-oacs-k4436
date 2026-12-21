"""The alarm tables' constraints, indexes and triggers, checked against real PostgreSQL.

These run only when OACS_TEST_DATABASE_URL names a database the tests may wipe, for example
``postgresql+asyncpg://oacs:oacs@localhost:5432/oacs_test``. Each test runs in a transaction
that is rolled back.
"""

from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("lines")]

LINES = [
    {"code": "tml", "name": "Tuen Ma Line", "opms_line_id": "tml2"},
    {"code": "tcl", "name": "Tung Chung Line", "opms_line_id": "tcl2"},
]
TRAINS = [
    {"line_code": "tml", "opms_train_no": "T27"},
    {"line_code": "tcl", "opms_train_no": "T16"},
]


async def insert(conn: AsyncConnection, table: str, row: dict[str, Any]) -> Any:
    columns = ", ".join(row)
    params = ", ".join(f":{c}" for c in row)
    result = await conn.execute(
        text(f"INSERT INTO {table} ({columns}) VALUES ({params}) RETURNING *"),  # noqa: S608
        row,
    )
    return result.mappings().one()


async def insert_alarm(conn: AsyncConnection, **values: Any) -> Any:
    row = {
        "source": "demo",
        "source_alarm_id": "147528",
        "line_code": "tml",
        "train_no": "T27",
        "occurred_at": text("now()"),
        "operating_day": text("current_date"),
    } | values
    plain = {k: v for k, v in row.items() if not hasattr(v, "text")}
    columns = ", ".join(row)
    params = ", ".join(v.text if hasattr(v, "text") else f":{k}" for k, v in row.items())
    result = await conn.execute(
        text(f"INSERT INTO alarms ({columns}) VALUES ({params}) RETURNING *"),  # noqa: S608
        plain,
    )
    return result.mappings().one()


async def insert_media(conn: AsyncConnection, alarm_id: Any, **values: Any) -> Any:
    row = {
        "alarm_id": alarm_id,
        "kind": "video",
        "camera": "left",
        "storage_key": "Overlap/2026/01/05/147528_left.mp4",
        "content_type": "video/mp4",
        "size_bytes": 3_078_734,
    } | values
    return await insert(conn, "media_files", row)


@pytest.fixture
async def lines(conn: AsyncConnection) -> None:
    """TML and TCL with one train each. The migration itself inserts no rows."""
    for table in ("lines", "trains"):
        count = (await conn.execute(text(f"SELECT count(*) FROM {table}"))).scalar_one()  # noqa: S608
        assert count == 0
    for row in LINES:
        await insert(conn, "lines", row)
    for row in TRAINS:
        await insert(conn, "trains", row)


async def violates(conn: AsyncConnection, name: str, coro: Any) -> None:
    with pytest.raises(DBAPIError) as caught:
        async with conn.begin_nested():
            await coro
    assert name in str(caught.value.orig)


# ---------------------------------------------------------------- lines


@pytest.mark.parametrize("code", ["TML", "1ml", "t", "has space", "x" * 17])
async def test_line_code_format(conn: AsyncConnection, code: str) -> None:
    row = {"code": code, "name": "Line", "opms_line_id": "x1"}
    await violates(conn, "ck_lines_code_format", insert(conn, "lines", row))


async def test_opms_line_id_unique(conn: AsyncConnection) -> None:
    row = {"code": "abc", "name": "Line", "opms_line_id": "tml2"}
    await violates(conn, "uq_lines_opms_line_id", insert(conn, "lines", row))


async def test_line_with_trains_cannot_be_deleted(conn: AsyncConnection) -> None:
    await violates(
        conn,
        "fk_trains_line_code_lines",
        conn.execute(text("DELETE FROM lines WHERE code = 'tml'")),
    )


async def test_line_code_rename_cascades_to_trains_and_alarms(conn: AsyncConnection) -> None:
    alarm = await insert_alarm(conn)
    await conn.execute(text("UPDATE lines SET code = 'tuenma' WHERE code = 'tml'"))
    train = (
        await conn.execute(text("SELECT line_code FROM trains WHERE opms_train_no = 'T27'"))
    ).scalar_one()
    renamed = (
        await conn.execute(text("SELECT line_code FROM alarms WHERE id = :id"), {"id": alarm["id"]})
    ).scalar_one()
    assert (train, renamed) == ("tuenma", "tuenma")


# ---------------------------------------------------------------- trains


async def test_line_can_have_several_trains(conn: AsyncConnection) -> None:
    await insert(conn, "trains", {"line_code": "tml", "opms_train_no": "T31"})
    await insert_alarm(conn, train_no="T31", source_alarm_id="147902")
    count = (
        await conn.execute(text("SELECT count(*) FROM trains WHERE line_code = 'tml'"))
    ).scalar_one()
    assert count == 2


async def test_train_unique_per_line(conn: AsyncConnection) -> None:
    await violates(
        conn, "pk_trains", insert(conn, "trains", {"line_code": "tml", "opms_train_no": "T27"})
    )


async def test_same_train_number_allowed_on_another_line(conn: AsyncConnection) -> None:
    await insert(conn, "trains", {"line_code": "tcl", "opms_train_no": "T27"})


async def test_train_on_unknown_line_rejected(conn: AsyncConnection) -> None:
    await violates(
        conn,
        "fk_trains_line_code_lines",
        insert(conn, "trains", {"line_code": "erl", "opms_train_no": "T5"}),
    )


@pytest.mark.parametrize("train_no", ["", "T 27", "T27;", "x" * 33])
async def test_train_number_format(conn: AsyncConnection, train_no: str) -> None:
    await violates(
        conn,
        "ck_trains_opms_train_no_format",
        insert(conn, "trains", {"line_code": "tml", "opms_train_no": train_no}),
    )


async def test_train_in_use_cannot_be_deleted(conn: AsyncConnection) -> None:
    await insert_alarm(conn)
    await violates(
        conn,
        "fk_alarms_line_code_train_no_trains",
        conn.execute(text("DELETE FROM trains WHERE opms_train_no = 'T27'")),
    )


# ---------------------------------------------------------------- alarms


async def test_alarm_defaults(conn: AsyncConnection) -> None:
    alarm = await insert_alarm(conn)
    assert alarm["verification_status"] == "unverified"
    assert alarm["media_complete"] is False
    assert alarm["raw_record"] == {}
    assert alarm["created_at"] == alarm["updated_at"]


async def test_alarm_updated_at_set_by_trigger(conn: AsyncConnection) -> None:
    alarm = await insert_alarm(conn)
    # now() is fixed for the whole transaction, so move created_at back to see a change.
    await conn.execute(
        text(
            "UPDATE alarms SET created_at = created_at - interval '1 hour', "
            "updated_at = updated_at - interval '1 hour' WHERE id = :id"
        ),
        {"id": alarm["id"]},
    )
    await conn.execute(text("UPDATE alarms SET speed = 80 WHERE id = :id"), {"id": alarm["id"]})
    row = (
        (await conn.execute(text("SELECT * FROM alarms WHERE id = :id"), {"id": alarm["id"]}))
        .mappings()
        .one()
    )
    assert row["updated_at"] > row["created_at"]


async def test_same_alarm_cannot_be_imported_twice(conn: AsyncConnection) -> None:
    await insert_alarm(conn)
    await violates(conn, "uq_alarms_source_line_code_source_alarm_id", insert_alarm(conn))


async def test_same_fault_id_allowed_on_another_line_or_source(conn: AsyncConnection) -> None:
    await insert_alarm(conn)
    await insert_alarm(conn, line_code="tcl", train_no="T16")
    await insert_alarm(conn, source="opms")


async def test_unknown_line_rejected(conn: AsyncConnection) -> None:
    await violates(conn, "fk_alarms_line_code_train_no_trains", insert_alarm(conn, line_code="erl"))


async def test_unknown_train_rejected(conn: AsyncConnection) -> None:
    await violates(conn, "fk_alarms_line_code_train_no_trains", insert_alarm(conn, train_no="T99"))


async def test_train_must_run_on_the_alarms_line(conn: AsyncConnection) -> None:
    # T16 is a TCL train, so a TML alarm cannot name it.
    await violates(conn, "fk_alarms_line_code_train_no_trains", insert_alarm(conn, train_no="T16"))


@pytest.mark.parametrize(
    ("values", "constraint"),
    [
        ({"source": "csv"}, "ck_alarms_source"),
        ({"source_alarm_id": ""}, "ck_alarms_source_alarm_id_len"),
        ({"source_alarm_id": "x" * 65}, "ck_alarms_source_alarm_id_len"),
        ({"verification_status": "done"}, "ck_alarms_verification_status"),
        ({"distance_from_last_station": -1}, "ck_alarms_distance_nonneg"),
        ({"speed": -0.5}, "ck_alarms_speed_nonneg"),
    ],
)
async def test_alarm_checks(conn: AsyncConnection, values: dict[str, Any], constraint: str) -> None:
    await violates(conn, constraint, insert_alarm(conn, **values))


async def test_raw_record_must_be_an_object(conn: AsyncConnection) -> None:
    await violates(
        conn,
        "ck_alarms_raw_record_object",
        insert_alarm(conn, raw_record=text("'[1, 2]'::jsonb")),
    )


async def test_alarm_indexes_exist(conn: AsyncConnection) -> None:
    names = (
        await conn.execute(text("SELECT indexname FROM pg_indexes WHERE tablename = 'alarms'"))
    ).scalars()
    assert {
        "ix_alarms_occurred_at_id",
        "ix_alarms_line_code_operating_day",
        "ix_alarms_unverified_occurred_at",
    } <= set(names)


# ---------------------------------------------------------------- media_files


async def test_media_defaults(conn: AsyncConnection) -> None:
    alarm = await insert_alarm(conn)
    media = await insert_media(conn, alarm["id"])
    assert media["spectrum"] == "visible"
    assert media["variant"] == "original"


async def test_media_deleted_with_alarm(conn: AsyncConnection) -> None:
    alarm = await insert_alarm(conn)
    await insert_media(conn, alarm["id"])
    await conn.execute(text("DELETE FROM alarms WHERE id = :id"), {"id": alarm["id"]})
    count = (await conn.execute(text("SELECT count(*) FROM media_files"))).scalar_one()
    assert count == 0


async def test_one_file_per_slot(conn: AsyncConnection) -> None:
    alarm = await insert_alarm(conn)
    await insert_media(conn, alarm["id"])
    await violates(
        conn,
        "uq_media_files_alarm_id_kind_camera_spectrum_variant",
        insert_media(conn, alarm["id"], storage_key="other/147528_left.mp4"),
    )


async def test_browser_copy_is_a_separate_slot(conn: AsyncConnection) -> None:
    alarm = await insert_alarm(conn)
    await insert_media(conn, alarm["id"])
    await insert_media(
        conn, alarm["id"], variant="browser", storage_key="Overlap/147528_left.browser.mp4"
    )


async def test_storage_key_unique(conn: AsyncConnection) -> None:
    first = await insert_alarm(conn)
    second = await insert_alarm(conn, source_alarm_id="147768")
    await insert_media(conn, first["id"])
    await violates(conn, "uq_media_files_storage_key", insert_media(conn, second["id"]))


@pytest.mark.parametrize(
    "storage_key",
    ["", "/etc/passwd", "../secret.mp4", "a/../../b.mp4", "a/..", "x" * 1025],
)
async def test_storage_key_cannot_escape_root(conn: AsyncConnection, storage_key: str) -> None:
    alarm = await insert_alarm(conn)
    await violates(
        conn,
        "ck_media_files_storage_key_safe",
        insert_media(conn, alarm["id"], storage_key=storage_key),
    )


async def test_storage_key_may_contain_dots_in_names(conn: AsyncConnection) -> None:
    alarm = await insert_alarm(conn)
    await insert_media(conn, alarm["id"], storage_key="Neutral Section/a..b/147528_left.mp4")


@pytest.mark.parametrize(
    ("values", "constraint"),
    [
        ({"kind": "audio"}, "ck_media_files_kind"),
        ({"camera": "front"}, "ck_media_files_camera"),
        ({"spectrum": "uv"}, "ck_media_files_spectrum"),
        ({"variant": "thumb"}, "ck_media_files_variant"),
        ({"content_type": "text/html"}, "ck_media_files_content_type"),
        ({"size_bytes": 0}, "ck_media_files_size_bytes_pos"),
        ({"sha256": b"short"}, "ck_media_files_sha256_len"),
        ({"duration_ms": -1}, "ck_media_files_duration_nonneg"),
        ({"width": 0}, "ck_media_files_width_pos"),
        ({"height": -1}, "ck_media_files_height_pos"),
        (
            {"kind": "image", "content_type": "image/jpeg", "duration_ms": 5000},
            "ck_media_files_duration_video_only",
        ),
    ],
)
async def test_media_checks(conn: AsyncConnection, values: dict[str, Any], constraint: str) -> None:
    alarm = await insert_alarm(conn)
    await violates(conn, constraint, insert_media(conn, alarm["id"], **values))
