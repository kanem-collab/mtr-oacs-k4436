"""The alarm response models, built from model instances (no database)."""

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from oacs.core.signed_links import LinkSigner
from oacs.models.alarms import Alarm, MediaFile
from oacs.schemas.alarms.alarm import AlarmDetail, AlarmSummary
from oacs.schemas.alarms.media import MediaLinks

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


# A day, so that links made moments apart are the same.
LINKS = MediaLinks(LinkSigner("key"), timedelta(days=1))


def test_summary_uses_the_left_image_as_thumbnail() -> None:
    left, right = file("image", "left"), file("image", "right")
    summary = AlarmSummary.build(alarm([right, file("video", "left"), left]), LINKS)
    assert summary.thumbnail_url == LINKS.url(left.id)
    assert summary.thumbnail_url.startswith(f"/api/v1/media/{left.id}/content?expires=")


def test_thumbnail_falls_back_to_the_right_image() -> None:
    right = file("image", "right")
    assert AlarmSummary.build(alarm([right]), LINKS).thumbnail_url == LINKS.url(right.id)


def test_no_image_no_thumbnail() -> None:
    assert AlarmSummary.build(alarm([file("video", "left")]), LINKS).thumbnail_url is None


def test_numbers_are_json_numbers() -> None:
    body = AlarmSummary.build(alarm([]), LINKS).model_dump(mode="json")
    assert body["speed"] == 72.5
    assert body["distance_from_last_station"] is None


def test_detail_lists_files_with_urls_and_hides_the_raw_record() -> None:
    video = file("video", "left")
    body = AlarmDetail.build(alarm([video]), LINKS).model_dump(mode="json")
    assert body["media"][0]["url"] == LINKS.url(video.id)
    assert "raw_record" not in body
    assert "storage_key" not in body["media"][0]


def test_summary_leaves_out_detail_fields() -> None:
    body = AlarmSummary.build(alarm([]), LINKS).model_dump()
    assert "media" not in body and "fault_item" not in body
