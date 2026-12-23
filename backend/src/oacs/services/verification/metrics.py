"""How often reviewers agreed with the model's boxes, for the Model Performance page."""

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession

from oacs.models.verification.class_list import AlarmClass, ClassList
from oacs.models.verification.suggestion import Detection, DetectionReview

# A class list group, and the name the page has for it.
GROUPS = {"spark": "spark", "false_alarm": "no_spark", "equipment": "equipment"}


async def live_metrics(session: AsyncSession) -> dict[str, Any]:
    """Right and wrong boxes by class group and by class. Only the newest review of each box
    counts."""
    newest = (
        select(DetectionReview.detection_id, DetectionReview.verdict, DetectionReview.reason)
        .ext(distinct_on(DetectionReview.detection_id))
        .order_by(DetectionReview.detection_id, DetectionReview.id.desc())
        .subquery()
    )
    query = (
        select(AlarmClass.class_group, AlarmClass.code, newest.c.verdict, func.count())
        .select_from(newest)
        .join(Detection, Detection.id == newest.c.detection_id)
        .join(AlarmClass, AlarmClass.id == Detection.class_id)
        .group_by(AlarmClass.class_group, AlarmClass.code, newest.c.verdict)
    )
    rows = {group: {"group": group, "right": 0, "wrong": 0} for group in GROUPS.values()}
    # The classes in use, in their order, each also with no reviews. A class keeps its code from
    # one class list to the next.
    in_use = (
        select(AlarmClass.code, AlarmClass.name, AlarmClass.class_group)
        .join(ClassList, ClassList.id == AlarmClass.class_list_id)
        .where(ClassList.is_active, AlarmClass.class_group != "false_alarm")
        .order_by(AlarmClass.position)
    )
    classes = {
        code: {"group": GROUPS[group], "name": name, "right": 0, "wrong": 0}
        for code, name, group in await session.execute(in_use)
    }
    for class_group, code, verdict, count in await session.execute(query):
        side = "right" if verdict == "correct" else "wrong"
        rows[GROUPS[class_group]][side] += count
        if code in classes:
            classes[code][side] += count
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
        # False alarms have no class to list, so they stay one row.
        "by_class": [*classes.values(), rows["no_spark"]],
        # A reviewer may leave the reason out, so these can add up to less than the wrong boxes.
        "incorrect_reasons": [
            {"reason": reason, "count": count} for reason, count in await session.execute(reasons)
        ],
    }
