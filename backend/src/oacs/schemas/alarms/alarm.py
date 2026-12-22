"""Two views of an alarm [PS §4.3.2.7]: a summary for lists, and the detail for one alarm."""

import uuid
from datetime import date, datetime

from pydantic import BaseModel

from oacs.models.alarms import Alarm, MediaFile
from oacs.schemas.alarms.media import MediaLinks, MediaOut

# The image shown in lists: the left camera's, else the right's; visible light before infrared.
THUMBNAIL_ORDER = ("left", "right")


def thumbnail(media: list[MediaFile]) -> MediaFile | None:
    images = {m.camera: m for m in media if m.kind == "image" and m.variant == "original"}
    found = [images[c] for c in THUMBNAIL_ORDER if c in images]
    return next((m for m in found if m.spectrum == "visible"), found[0] if found else None)


class AlarmSummary(BaseModel):
    id: uuid.UUID
    source: str
    source_alarm_id: str
    line_code: str
    train_no: str
    occurred_at: datetime
    operating_day: date
    track: str | None
    fault_section: str | None
    station: str | None
    next_station: str | None
    # Numbers as JSON numbers. Units are not yet confirmed by NANNAR.
    distance_from_last_station: float | None
    chainage: float | None
    # The nearest equipment on the same track and how many metres away it is: not the cause.
    equipment_name: str | None
    equipment_kind: str | None
    equipment_distance: float | None
    speed: float | None
    fault_type: str | None
    fault_value: float | None
    fault_unit: str | None
    grade: str | None
    context_label: str | None
    verification_status: str
    media_complete: bool
    thumbnail_url: str | None

    @classmethod
    def build(cls, alarm: Alarm, links: MediaLinks) -> "AlarmSummary":
        return cls(**_summary_fields(alarm, links))


class AlarmDetail(AlarmSummary):
    fault_item: str | None
    opms_state: str | None
    media: list[MediaOut]
    created_at: datetime
    updated_at: datetime

    @classmethod
    def build(cls, alarm: Alarm, links: MediaLinks) -> "AlarmDetail":
        return cls(
            **_summary_fields(alarm, links),
            fault_item=alarm.fault_item,
            opms_state=alarm.opms_state,
            media=[MediaOut.build(m, links) for m in alarm.media],
            created_at=alarm.created_at,
            updated_at=alarm.updated_at,
        )


class AlarmPage(BaseModel):
    items: list[AlarmSummary]
    # Pass as ?cursor= to get the next page; null on the last page.
    next_cursor: str | None
    # Alarms matching the filters, on every page.
    total: int


def _summary_fields(alarm: Alarm, links: MediaLinks) -> dict[str, object]:
    thumb = thumbnail(alarm.media)
    return {
        "id": alarm.id,
        "source": alarm.source,
        "source_alarm_id": alarm.source_alarm_id,
        "line_code": alarm.line_code,
        "train_no": alarm.train_no,
        "occurred_at": alarm.occurred_at,
        "operating_day": alarm.operating_day,
        "track": alarm.track,
        "fault_section": alarm.fault_section,
        "station": alarm.station,
        "next_station": alarm.next_station,
        "distance_from_last_station": _number(alarm.distance_from_last_station),
        "chainage": _number(alarm.chainage),
        "equipment_name": alarm.equipment_name,
        "equipment_kind": alarm.equipment_kind,
        "equipment_distance": _number(alarm.equipment_distance),
        "speed": _number(alarm.speed),
        "fault_type": alarm.fault_type,
        "fault_value": _number(alarm.fault_value),
        "fault_unit": alarm.fault_unit,
        "grade": alarm.grade,
        "context_label": alarm.context_label,
        "verification_status": alarm.verification_status,
        "media_complete": alarm.media_complete,
        "thumbnail_url": links.url(thumb.id) if thumb else None,
    }


def _number(value: object) -> float | None:
    return None if value is None else float(value)  # type: ignore[arg-type]
