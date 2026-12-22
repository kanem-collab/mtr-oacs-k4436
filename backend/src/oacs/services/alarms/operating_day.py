"""Which day of train service a time belongs to [PS §4.5.9.1].

A line's operating day ends at its data cut-off (``lines.data_cutoff``), not at midnight.
"""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

HONG_KONG = ZoneInfo("Asia/Hong_Kong")
# The earliest the PS allows, and used until the Engineer gives each line's [Input 2].
DEFAULT_CUTOFF = time(1, 0)


def operating_day(occurred_at: datetime, cutoff: time = DEFAULT_CUTOFF) -> date:
    local = occurred_at.astimezone(HONG_KONG)
    day = local.date()
    return day - timedelta(days=1) if local.time() < cutoff else day


def day_ends_at(day: date, cutoff: time = DEFAULT_CUTOFF) -> datetime:
    """When this operating day is over, and can be collected."""
    return datetime.combine(day + timedelta(days=1), cutoff, HONG_KONG)
