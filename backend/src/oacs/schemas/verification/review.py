import uuid
from datetime import datetime
from typing import Annotated, Literal, Self

from pydantic import BaseModel, Field, StringConstraints, model_validator

from oacs.models.verification import Label
from oacs.models.verification._common import NOTE_MAX, TAG_MAX
from oacs.schemas.verification.class_list import ClassCode
from oacs.schemas.verification.suggestion import Camera, Count, SuggestionOut
from oacs.services.verification.reviews import BoxReview, NewLabel

Note = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=NOTE_MAX)]
Tag = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=TAG_MAX)]


class Segment(BaseModel):
    """One arc, in the clip's own time."""

    camera: Camera
    start_ms: Count
    end_ms: Count


class SegmentIn(Segment):
    @model_validator(mode="after")
    def _in_order(self) -> Self:
        if self.end_ms <= self.start_ms:
            raise ValueError("a segment must end after it starts")
        return self


class DetectionReviewIn(BaseModel):
    verdict: Literal["correct", "incorrect"]
    note: Note | None = None
    # Only for an incorrect box.
    reason: Literal["wrong_box", "wrong_class", "false_positive"] | None = None

    @model_validator(mode="after")
    def _reason_needs_incorrect(self) -> Self:
        if self.reason and self.verdict != "incorrect":
            raise ValueError("only an incorrect detection has a reason")
        return self

    def to_new(self, detection_id: uuid.UUID) -> BoxReview:
        return BoxReview(
            detection_id=detection_id, verdict=self.verdict, note=self.note, reason=self.reason
        )


class SavedDetectionReview(DetectionReviewIn):
    detection_id: uuid.UUID


class ReviewCreate(BaseModel):
    # The current label's ID when the page was loaded; null if there was none.
    previous_label_id: int | None
    verdict: Literal["true_alarm", "false_alarm", "uncertain"]
    classes: list[ClassCode] = Field(default=[], max_length=50)
    segments: list[SegmentIn] = Field(default=[], max_length=500)
    tags: list[Tag] = Field(default=[], max_length=50)
    note: Note | None = None
    # Set when the reviewer accepted a suggestion as it was.
    accepted_suggestion_id: uuid.UUID | None = None
    detections: list[SavedDetectionReview] = Field(default=[], max_length=5000)

    def to_new(self) -> NewLabel:
        return NewLabel(
            verdict=self.verdict,
            classes=tuple(self.classes),
            segments=tuple((s.camera, s.start_ms, s.end_ms) for s in self.segments),
            tags=tuple(self.tags),
            note=self.note,
            accepted_suggestion_id=self.accepted_suggestion_id,
            detections=tuple(d.to_new(d.detection_id) for d in self.detections),
        )


class StatusChange(BaseModel):
    status: Literal["unverified", "in_review", "follow_up", "closed"]
    # Needed to close a follow-up.
    note: Note | None = None


class StatusOut(BaseModel):
    verification_status: str


class LabelledClass(BaseModel):
    # As it was when the label was made, and the codes it has in the class list now.
    code: str
    name: str
    group: str
    colour: str
    current_codes: list[str]


class LabelOut(BaseModel):
    id: int
    source: str
    verdict: str
    note: str | None
    accepted_suggestion_id: uuid.UUID | None
    classes: list[LabelledClass]
    segments: list[Segment]
    tags: list[str]
    by: str
    at: datetime

    @classmethod
    def build(
        cls, label: Label, current: dict[uuid.UUID, list[str]], names: dict[uuid.UUID, str]
    ) -> "LabelOut":
        classes = sorted((c.alarm_class for c in label.classes), key=lambda c: c.position)
        return cls(
            id=label.id,
            source=label.source,
            verdict=label.verdict,
            note=label.note,
            accepted_suggestion_id=label.accepted_suggestion_id,
            classes=[
                LabelledClass(
                    code=c.code,
                    name=c.name,
                    group=c.class_group,
                    colour=c.colour,
                    current_codes=current[c.id],
                )
                for c in classes
            ],
            segments=[
                Segment(
                    camera=s.camera,
                    start_ms=s.start_ms,
                    end_ms=s.end_ms,
                )
                for s in label.segments
            ],
            tags=[t.tag for t in label.tags],
            by=names[label.created_by],
            at=label.created_at,
        )


class ReviewOut(BaseModel):
    alarm_id: uuid.UUID
    verification_status: str
    # Every label, newest first: the first is the current one.
    labels: list[LabelOut]
    # The newest run of each model.
    suggestions: list[SuggestionOut]
