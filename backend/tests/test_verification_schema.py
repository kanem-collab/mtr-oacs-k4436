"""The append-only triggers, checked against real PostgreSQL. Each test is rolled back."""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection

from tests.test_auth_schema import insert_user

pytestmark = pytest.mark.db


@pytest.fixture
async def labelled(conn: AsyncConnection) -> AsyncConnection:
    user = await insert_user(conn)
    statements = [
        "INSERT INTO lines (code, name, opms_line_id) VALUES ('vt', 'Test', 'vt1')",
        "INSERT INTO trains (line_code, opms_train_no) VALUES ('vt', 'T1')",
        "INSERT INTO alarms (source, source_alarm_id, line_code, train_no, occurred_at, "
        "operating_day) VALUES ('demo', 'vt-1', 'vt', 'T1', now(), current_date)",
        "INSERT INTO suggestions (alarm_id, source, model_name, model_version, model_type) "
        "SELECT id, 'internal', 'm', '1', 'frame' FROM alarms WHERE source_alarm_id = 'vt-1'",
        "INSERT INTO detections (suggestion_id, class_id, camera, confidence, frame_start, "
        "frame_end, start_ms, end_ms, box_x, box_y, box_width, box_height) SELECT s.id, c.id, "
        "'left', 0.5, 0, 0, 0, 0, 0.5, 0.5, 0.1, 0.1 FROM suggestions s, alarm_classes c "
        "WHERE c.code = 'spark' AND c.class_list_id = (SELECT id FROM class_lists WHERE is_active)",
        "INSERT INTO labels (alarm_id, source, verdict, created_by) "
        "SELECT id, 'review', 'true_alarm', :user FROM alarms WHERE source_alarm_id = 'vt-1'",
        "INSERT INTO label_classes SELECT l.id, c.id FROM labels l, alarm_classes c "
        "WHERE c.code = 'spark' AND c.class_list_id = (SELECT id FROM class_lists WHERE is_active)",
        "INSERT INTO label_segments (label_id, camera, start_ms, end_ms) "
        "SELECT id, 'left', 0, 10 FROM labels",
        "INSERT INTO label_tags SELECT id, 'night' FROM labels",
        "INSERT INTO detection_reviews (detection_id, verdict, created_by) "
        "SELECT id, 'correct', :user FROM detections",
        "INSERT INTO audit_records (user_id, action, entity_type, entity_id) "
        "VALUES (:user, 'alarm.labelled', 'alarm', '1')",
    ]
    for statement in statements:
        await conn.execute(text(statement), {"user": user} if ":user" in statement else {})
    return conn


async def refused(conn: AsyncConnection, statement: str) -> str:
    with pytest.raises(DBAPIError) as caught:
        async with conn.begin_nested():
            await conn.execute(text(statement))
    return str(caught.value.orig)


@pytest.mark.parametrize(
    ("table", "change"),
    [
        ("labels", "verdict = 'false_alarm'"),
        ("label_classes", "class_id = class_id"),
        ("label_segments", "end_ms = 20"),
        ("label_tags", "tag = 'day'"),
        ("detection_reviews", "verdict = 'incorrect'"),
        ("audit_records", "action = 'nothing'"),
    ],
)
async def test_append_only(labelled: AsyncConnection, table: str, change: str) -> None:
    assert "append-only" in await refused(labelled, f"UPDATE {table} SET {change}")  # noqa: S608
    message = await refused(labelled, f"DELETE FROM {table}")  # noqa: S608
    assert "append-only" in message or "kept for 180 days" in message
    assert "append-only" in await refused(labelled, f"TRUNCATE {table} CASCADE")


async def test_old_audit_records_can_be_purged(labelled: AsyncConnection) -> None:
    await labelled.execute(
        text(
            "INSERT INTO audit_records (user_id, action, entity_type, entity_id, occurred_at) "
            "SELECT id, 'old', 'alarm', '1', now() - interval '181 days' FROM users LIMIT 1"
        )
    )
    result = await labelled.execute(text("DELETE FROM audit_records WHERE action = 'old'"))
    assert result.rowcount == 1


async def test_a_labelled_alarm_cannot_be_deleted(labelled: AsyncConnection) -> None:
    message = await refused(labelled, "DELETE FROM alarms WHERE source_alarm_id = 'vt-1'")
    assert "violates" in message or "append-only" in message


async def test_only_one_active_class_list(conn: AsyncConnection) -> None:
    message = await refused(conn, "INSERT INTO class_lists (version, is_active) VALUES (99, true)")
    assert "uq_class_lists_active" in message
