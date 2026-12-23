import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal, Self

from pydantic import BaseModel, Field, model_validator

from oacs.models.training import TrainingPick, TrainingTask
from oacs.schemas.alarms.media import MediaLinks
from oacs.schemas.verification.review import Segment
from oacs.services.training.label_studio import LabelStudio
from oacs.services.training.picks import TARGETS, Candidate, CoverageRow

CameraName = Literal["left", "right"]


class Targets(BaseModel):
    training: int
    test: int


class CoverageRowOut(BaseModel):
    # A class code, or "false_alarm" for verified false alarms with no class.
    group: str
    name: str
    colour: str | None
    verified: int
    training: int
    test: int
    hold: int
    skip: int
    # Sent for training, with boxes submitted for every camera.
    boxed: int

    @classmethod
    def build(cls, row: CoverageRow) -> "CoverageRowOut":
        return cls(
            group=row.group,
            name=row.name,
            colour=row.colour,
            verified=row.verified,
            boxed=row.boxed,
            **row.counts,
        )


class CoverageOut(BaseModel):
    targets: Targets = Targets(**TARGETS)
    rows: list[CoverageRowOut]
    # Where people open Label Studio to draw the boxes.
    label_studio_url: str


class TaskOut(BaseModel):
    camera: str
    task_id: int
    # Opens the task in Label Studio.
    url: str
    # Null until someone submits; 0 is a frame submitted with no box.
    boxes: int | None
    box_classes: list[str]
    annotated_by: str | None
    annotated_at: datetime | None

    @classmethod
    def build(cls, task: TrainingTask, label_studio: LabelStudio) -> "TaskOut":
        regions = [r for r in task.result or [] if r.get("type") == "videorectangle"]
        names = {n for r in regions for n in (r.get("value") or {}).get("labels") or []}
        return cls(
            camera=task.camera,
            task_id=task.task_id,
            url=label_studio.task_url(task.project_id, task.task_id),
            boxes=None if task.result is None else len(regions),
            box_classes=sorted(names),
            annotated_by=task.annotated_by,
            annotated_at=task.annotated_at,
        )


class PickOut(BaseModel):
    purpose: str
    decided_by: str
    decided_at: datetime
    tasks: list[TaskOut]


class CandidateOut(BaseModel):
    alarm_id: uuid.UUID
    source_alarm_id: str
    occurred_at: datetime
    fault_section: str | None
    track: str | None
    speed: Decimal | None
    verdict: str
    classes: list[str]
    segments: list[Segment]
    # A short-lived link to each camera's image; null when it has none.
    images: dict[str, str | None]
    # The cameras with a video, which can be sent.
    videos: list[str]
    pick: PickOut | None

    @classmethod
    def build(
        cls,
        found: Candidate,
        links: MediaLinks,
        label_studio: LabelStudio,
        names: dict[uuid.UUID, str],
    ) -> "CandidateOut":
        alarm, label, pick = found.alarm, found.verified.label, found.pick
        image = {m.camera: m for m in alarm.media if m.kind == "image"}
        return cls(
            alarm_id=alarm.id,
            source_alarm_id=alarm.source_alarm_id,
            occurred_at=alarm.occurred_at,
            fault_section=alarm.fault_section,
            track=alarm.track,
            speed=alarm.speed,
            verdict=label.verdict,
            classes=[
                c.name
                for c in sorted((x.alarm_class for x in label.classes), key=lambda c: c.position)
            ],
            segments=[
                Segment(camera=s.camera, start_ms=s.start_ms, end_ms=s.end_ms)
                for s in label.segments
            ],
            images={c: links.url(image[c].id) if c in image else None for c in ("left", "right")},
            videos=sorted({m.camera for m in alarm.media if m.kind == "video"}),
            pick=_pick(pick, label_studio, names) if pick else None,
        )


def _pick(pick: TrainingPick, label_studio: LabelStudio, names: dict[uuid.UUID, str]) -> PickOut:
    return PickOut(
        purpose=pick.purpose,
        decided_by=names.get(pick.decided_by, ""),
        decided_at=pick.decided_at,
        tasks=[TaskOut.build(t, label_studio) for t in pick.tasks],
    )


class DecisionIn(BaseModel):
    alarm_ids: list[uuid.UUID] = Field(min_length=1, max_length=200)
    # "clear" undoes a hold or skip.
    purpose: Literal["training", "test", "hold", "skip", "clear"]
    # Which cameras' videos to send. Only for training, which needs at least one.
    cameras: list[CameraName] = Field(default=[], max_length=2)

    @model_validator(mode="after")
    def _cameras(self) -> Self:
        if self.purpose == "training" and not self.cameras:
            raise ValueError("choose the cameras to send")
        if self.purpose != "training" and self.cameras:
            raise ValueError("cameras are only for training")
        return self


class Failure(BaseModel):
    alarm_id: uuid.UUID
    message: str


class DecisionsOut(BaseModel):
    done: list[uuid.UUID]
    failed: list[Failure]


class RefreshOut(BaseModel):
    changed: int


class RunPreview(BaseModel):
    alarms: int
    clips: int
    boxes: int


class RunIn(BaseModel):
    # Class codes, and "false_alarm" for false alarms with no class.
    groups: list[str] = Field(min_length=1, max_length=100)


class RunOut(BaseModel):
    id: uuid.UUID
    number: int
    groups: list[str]
    class_list_version: int
    # "waiting": nothing trains on the boxes yet; the ML team takes the snapshot.
    status: str
    alarms: int
    clips: int
    boxes: int
    started_by: str
    started_at: datetime


class HeldAlarm(BaseModel):
    alarm_id: uuid.UUID
    source_alarm_id: str
    occurred_at: datetime
    image: str | None  # a short-lived link to the left camera's image, else the right's
    videos: list[str]


class StagingGroup(BaseModel):
    group: str
    name: str
    colour: str | None
    count: int
    ready: bool
    alarms: list[HeldAlarm]


class StagingOut(BaseModel):
    threshold: int
    min: int
    max: int
    groups: list[StagingGroup]


class ThresholdIn(BaseModel):
    threshold: int


class ReleaseIn(BaseModel):
    cameras: list[CameraName] = Field(min_length=1, max_length=2)
