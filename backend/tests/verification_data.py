"""Helpers for the verification tests."""

from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from tests.alarm_data import cleanup

PROTECTED = ("detection_reviews", "label_tags", "label_segments", "label_classes", "labels")


async def cleanup_reviews(database_url: str) -> None:
    """Remove every label and alarm. Only a test may: the triggers have to be switched off."""
    engine = create_async_engine(database_url)
    try:
        async with engine.begin() as conn:
            for table in PROTECTED:
                await conn.execute(text(f"ALTER TABLE {table} DISABLE TRIGGER USER"))
                await conn.execute(text(f"DELETE FROM {table}"))  # noqa: S608
                await conn.execute(text(f"ALTER TABLE {table} ENABLE TRIGGER USER"))
            # Back to the migration's class list.
            await conn.execute(text("DELETE FROM suggestions"))
            await conn.execute(text("DELETE FROM class_remaps"))
            await conn.execute(
                text(
                    "DELETE FROM alarm_classes WHERE class_list_id IN "
                    "(SELECT id FROM class_lists WHERE version > 1)"
                )
            )
            await conn.execute(text("DELETE FROM class_lists WHERE version > 1"))
            await conn.execute(text("UPDATE class_lists SET is_active = true"))
    finally:
        await engine.dispose()
    await cleanup(database_url)


async def fetch(database_url: str, query: str, **params: Any) -> list[dict[str, Any]]:
    engine = create_async_engine(database_url)
    try:
        async with engine.connect() as conn:
            return [dict(r) for r in (await conn.execute(text(query), params)).mappings()]
    finally:
        await engine.dispose()


def detection(**values: Any) -> dict[str, Any]:
    return {
        "class_code": "spark",
        "camera": "left",
        "confidence": 0.9,
        "frame_start": 10,
        "frame_end": 10,
        "start_ms": 400,
        "end_ms": 400,
        "box": {"x": 0.5, "y": 0.5, "width": 0.1, "height": 0.2},
    } | values


def suggestion(**values: Any) -> dict[str, Any]:
    return {
        "model_name": "yolo-spark",
        "model_version": "2.1",
        "model_type": "frame",
        "classes": [
            {"code": "spark", "confidence": 0.4},
            {"code": "section_insulator", "confidence": 0.8},
        ],
        "detections": [detection(), detection(camera="right", confidence=0.3)],
    } | values
