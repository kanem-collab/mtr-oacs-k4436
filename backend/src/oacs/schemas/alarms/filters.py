from datetime import datetime

from pydantic import BaseModel


class LineOption(BaseModel):
    code: str
    name: str
    trains: list[str]


class FilterOptions(BaseModel):
    """The values each alarm filter can take, for the queue's dropdowns."""

    lines: list[LineOption]
    tracks: list[str]
    fault_types: list[str]
    fault_sections: list[str]
    grades: list[str]
    context_labels: list[str]
    verification_statuses: list[str]
    # The span of alarm times, for the date picker; null when there are no alarms.
    earliest: datetime | None
    latest: datetime | None
