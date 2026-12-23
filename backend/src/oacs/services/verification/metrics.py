"""How often reviewers agreed with the model's boxes, for the Model Performance page."""

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession

from oacs.models.verification.class_list import AlarmClass
from oacs.models.verification.suggestion import Detection, DetectionReview

# A class list group, and the name the page has for it.
GROUPS = {"spark": "spark", "false_alarm": "no_spark", "equipment": "equipment"}


async def live_metrics(session: AsyncSession) -> dict[str, Any]:
    """Right and wrong boxes by class group. Only the newest review of each box counts."""
    newest = (
        select(DetectionReview.detection_id, DetectionReview.verdict, DetectionReview.reason)
        .ext(distinct_on(DetectionReview.detection_id))
        .order_by(DetectionReview.detection_id, DetectionReview.id.desc())
        .subquery()
    )
    query = (
        select(AlarmClass.class_group, newest.c.verdict, func.count())
        .select_from(newest)
        .join(Detection, Detection.id == newest.c.detection_id)
        .join(AlarmClass, AlarmClass.id == Detection.class_id)
        .group_by(AlarmClass.class_group, newest.c.verdict)
    )
    rows = {group: {"group": group, "right": 0, "wrong": 0} for group in GROUPS.values()}
    for class_group, verdict, count in await session.execute(query):
        rows[GROUPS[class_group]]["right" if verdict == "correct" else "wrong"] += count
    right_wrong = list(rows.values())
    reasons = (
        select(newest.c.reason, func.count())
        .where(newest.c.reason.is_not(None))
        .group_by(newest.c.reason)
        .order_by(func.count().desc(), newest.c.reason)
    )
    return {
        "is_sample": False,
        "reviewed_detections": sum(r["right"] + r["wrong"] for r in right_wrong),
        "right_wrong": right_wrong,
        # A reviewer may leave the reason out, so these can add up to less than the wrong boxes.
        "incorrect_reasons": [
            {"reason": reason, "count": count} for reason, count in await session.execute(reasons)
        ],
    }
