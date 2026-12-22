from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from oacs.models.verification import AlarmClass, ClassList
from oacs.services.verification.classes import NewClass

ClassCode = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,63}$")]
System = Literal["ocs", "rigid", "both"]
Group = Literal["spark", "equipment", "false_alarm"]


class ClassOut(BaseModel):
    code: str
    name: str
    system: str
    group: str
    colour: str
    threshold: float

    @classmethod
    def build(cls, c: AlarmClass) -> "ClassOut":
        return cls(
            code=c.code,
            name=c.name,
            system=c.system,
            group=c.class_group,
            colour=c.colour,
            threshold=c.threshold,
        )


class ClassListOut(BaseModel):
    version: int
    note: str
    created_at: datetime
    classes: list[ClassOut]

    @classmethod
    def build(cls, found: ClassList) -> "ClassListOut":
        return cls(
            version=found.version,
            note=found.note,
            created_at=found.created_at,
            classes=[ClassOut.build(c) for c in found.classes],
        )


class ClassIn(BaseModel):
    code: ClassCode
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    system: System
    group: Group
    colour: Annotated[str, StringConstraints(pattern=r"^#[0-9A-F]{6}$", to_upper=True)]
    threshold: float = Field(ge=0, le=1)
    # Classes of the current version that become this one.
    replaces: list[ClassCode] = Field(default=[], max_length=100)

    def to_new(self) -> NewClass:
        return NewClass(
            code=self.code,
            name=self.name,
            system=self.system,
            class_group=self.group,
            colour=self.colour,
            threshold=self.threshold,
            replaces=tuple(self.replaces),
        )


class ClassListCreate(BaseModel):
    # The version these changes were made to.
    based_on: int
    classes: list[ClassIn] = Field(min_length=1, max_length=200)
    # Classes of that version with no successor.
    retired: list[ClassCode] = Field(default=[], max_length=200)
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ""
