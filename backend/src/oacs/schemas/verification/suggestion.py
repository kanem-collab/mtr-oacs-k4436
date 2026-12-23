import uuid
from datetime import datetime
from typing import Annotated, Literal, Self

from pydantic import BaseModel, Field, StringConstraints, model_validator

from oacs.models.verification import AlarmClass, Detection, DetectionReview, Suggestion
from oacs.schemas.verification.class_list import ClassCode, ClassOut
from oacs.services.verification.suggestions import NewDetection

Camera = Literal["left", "right"]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Fraction = Annotated[float, Field(ge=0, le=1)]
Size = Annotated[float, Field(gt=0, le=1)]
# Fits the database's integer.
Count = Annotated[int, Field(ge=0, le=2**31 - 1)]


class ClassScore(BaseModel):
    code: ClassCode
    confidence: Fraction


class Box(BaseModel):
    """The box's centre and size, as fractions of the frame."""

    x: Fraction
    y: Fraction
    width: Size
    height: Size


class DetectionIn(BaseModel):
    class_code: ClassCode
    camera: Camera
    confidence: Fraction
    # Inclusive; the same frame twice for a single-frame model.
    frame_start: Count
    frame_end: Count
    # The same range in the clip's own time.
    start_ms: Count
    end_ms: Count
    box: Box

    @model_validator(mode="after")
    def _in_order(self) -> Self:
        if self.frame_end < self.frame_start or self.end_ms < self.start_ms:
            raise ValueError("a detection cannot end before it starts")
        return self

    def to_new(self) -> NewDetection:
        return NewDetection(
            class_code=self.class_code,
            camera=self.camera,
            confidence=self.confidence,
            frame_start=self.frame_start,
            frame_end=self.frame_end,
            start_ms=self.start_ms,
            end_ms=self.end_ms,
            box=(self.box.x, self.box.y, self.box.width, self.box.height),
        )


class SuggestionCreate(BaseModel):
    # "external" for another stakeholder's model.
    source: Literal["internal", "external"] = "internal"
    model_name: Name
    model_version: Name
    model_type: Literal["frame", "video"]
    classes: list[ClassScore] = Field(default=[], max_length=200)
    detections: list[DetectionIn] = Field(default=[], max_length=5000)


class SuggestionCreated(BaseModel):
    id: uuid.UUID


class ScoredClass(ClassOut):
    confidence: float
    # Whether the confidence reaches the class's own threshold.
    counts: bool

    @classmethod
    def score(cls, c: AlarmClass, confidence: float) -> "ScoredClass":
        return cls(
            **ClassOut.build(c).model_dump(),
            confidence=confidence,
            counts=confidence >= c.threshold,
        )


class DetectionReviewOut(BaseModel):
    verdict: str
    note: str | None
    reason: str | None
    by: str
    at: datetime


class DetectionOut(BaseModel):
    id: uuid.UUID
    class_: ScoredClass = Field(serialization_alias="class")
    camera: str
    frame_start: int
    frame_end: int
    start_ms: int
    end_ms: int
    box: Box
    # The newest review; null while nobody has reviewed it.
    review: DetectionReviewOut | None

    @classmethod
    def build(
        cls, d: Detection, review: DetectionReview | None, names: dict[uuid.UUID, str]
    ) -> "DetectionOut":
        return cls(
            id=d.id,
            class_=ScoredClass.score(d.alarm_class, d.confidence),
            camera=d.camera,
            frame_start=d.frame_start,
            frame_end=d.frame_end,
            start_ms=d.start_ms,
            end_ms=d.end_ms,
            box=Box(x=d.box_x, y=d.box_y, width=d.box_width, height=d.box_height),
            review=review
            and DetectionReviewOut(
                verdict=review.verdict,
                note=review.note,
                reason=review.reason,
                by=names[review.created_by],
                at=review.created_at,
            ),
        )


class SuggestionOut(BaseModel):
    id: uuid.UUID
    source: str
    model_name: str
    model_version: str
    model_type: str
    created_at: datetime
    # Most confident first.
    classes: list[ScoredClass]
    detections: list[DetectionOut]

    @classmethod
    def build(
        cls,
        s: Suggestion,
        reviews: dict[uuid.UUID, DetectionReview],
        names: dict[uuid.UUID, str],
    ) -> "SuggestionOut":
        return cls(
            id=s.id,
            source=s.source,
            model_name=s.model_name,
            model_version=s.model_version,
            model_type=s.model_type,
            created_at=s.created_at,
            classes=[ScoredClass.score(c.alarm_class, c.confidence) for c in s.classes],
            detections=[DetectionOut.build(d, reviews.get(d.id), names) for d in s.detections],
        )
