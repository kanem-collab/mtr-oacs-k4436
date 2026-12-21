"""The alarm response models, built from model instances (no database)."""

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

from oacs.models.alarms import Alarm, MediaFile
from oacs.schemas.alarms.alarm import AlarmDetail, AlarmSummary

NOW = datetime(2026, 12, 14, 15, 41, tzinfo=UTC)


def file(kind: str, camera: str, **values: object) -> MediaFile:
    return MediaFile(
        id=uuid.uuid4(),
        kind=kind,
        camera=camera,
        spectrum=values.get("spectrum", "visible"),
        variant=values.get("variant", "original"),
        storage_key=f"x/{uuid.uuid4()}",
        content_type="image/jpeg" if kind == "image" else "video/mp4",
        size_bytes=10,
    )


def alarm(media: list[MediaFile]) -> Alarm:
    return Alarm(
        id=uuid.uuid4(),
        source="demo",
        source_alarm_id="147528",
        line_code="tml",
        train_no="T27",
        occurred_at=NOW,
        operating_day=date(2026, 12, 14),
        speed=Decimal("72.5"),
        distance_from_last_station=None,
        verification_status="unverified",
        media_complete=False,
        media=media,
        created_at=NOW,
        updated_at=NOW,
    )


def test_summary_uses_the_left_image_as_thumbnail() -> None:
    left, right = file("image", "left"), file("image", "right")
    summary = AlarmSummary.build(alarm([right, file("video", "left"), left]))
    assert summary.thumbnail_url == f"/api/v1/media/{left.id}/content"


def test_thumbnail_falls_back_to_the_right_image() -> None:
    right = file("image", "right")
    assert AlarmSummary.build(alarm([right])).thumbnail_url == f"/api/v1/media/{right.id}/content"


def test_no_image_no_thumbnail() -> None:
    assert AlarmSummary.build(alarm([file("video", "left")])).thumbnail_url is None


def test_numbers_are_json_numbers() -> None:
    body = AlarmSummary.build(alarm([])).model_dump(mode="json")
    assert body["speed"] == 72.5
    assert body["distance_from_last_station"] is None


def test_detail_lists_files_with_urls_and_hides_the_raw_record() -> None:
    video = file("video", "left")
    body = AlarmDetail.build(alarm([video])).model_dump(mode="json")
    assert body["media"][0]["url"] == f"/api/v1/media/{video.id}/content"
    assert "raw_record" not in body
    assert "storage_key" not in body["media"][0]


def test_summary_leaves_out_detail_fields() -> None:
    body = AlarmSummary.build(alarm([])).model_dump()
    assert "media" not in body and "fault_item" not in body
