import uuid
from datetime import datetime
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from oacs.schemas.verification.suggestion import Count, Fraction, Name

Group = Literal["spark", "no_spark", "equipment"]


class ClassResult(BaseModel):
    group: Group
    name: Name
    precision: Fraction
    recall: Fraction
    f1: Fraction
    train_images: Count
    # Test clips of this class; both or neither.
    right: Count | None = None
    wrong: Count | None = None

    @model_validator(mode="after")
    def _right_with_wrong(self) -> Self:
        if (self.right is None) != (self.wrong is None):
            raise ValueError("right and wrong go together")
        return self


class RightWrong(BaseModel):
    group: Group
    right: Count
    wrong: Count


class EvaluationCreate(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    model_name: Name
    model_version: Name
    model_type: Literal["frame", "video"]
    dataset_note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] = ""
    preliminary: bool = False
    spark_f1: Fraction
    spark_map50: Fraction
    ohl_f1: Fraction
    ohl_map50: Fraction
    target_images_per_class: Annotated[int, Field(gt=0, le=2**31 - 1)]
    per_class: list[ClassResult] = Field(min_length=1, max_length=200)
    right_wrong: list[RightWrong] = Field(min_length=1, max_length=3)

    @model_validator(mode="after")
    def _each_once(self) -> Self:
        for what, found in (
            ("class", [c.name for c in self.per_class]),
            ("group", [r.group for r in self.right_wrong]),
        ):
            if len(set(found)) != len(found):
                raise ValueError(f"a {what} appears twice")
        return self


class EvaluationCreated(BaseModel):
    id: uuid.UUID


class EvaluationResult(EvaluationCreate):
    id: uuid.UUID
    created_at: datetime


class ModelVersion(BaseModel):
    model_config = ConfigDict(from_attributes=True, protected_namespaces=())

    id: uuid.UUID
    model_name: str
    model_version: str
    model_type: str
    created_at: datetime


class HeldOut(BaseModel):
    # Newest first.
    versions: list[ModelVersion]
    # The one asked for, or the newest; null while there are none.
    result: EvaluationResult | None
