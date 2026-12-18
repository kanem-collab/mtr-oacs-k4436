"""Tables owned by the alarms module, one model per file.

- ``lines`` holds the lines OACS covers. The migration creates it empty.
- ``alarms`` holds one row per OPMS alarm, keyed on (source, line_code, source_alarm_id) so a
  re-import updates the row instead of adding a copy. ``updated_at`` is maintained by a trigger.
- ``media_files`` records where each clip and image is stored. Its rows are deleted with their
  alarm.

Alarms are not protected from deletion yet, so the demo rows can be removed with
``DELETE FROM alarms WHERE source = 'demo'``. When labels arrive, they will block deleting an
alarm that has been labelled.

The trigger lives in the migration, not in the models: SQLAlchemy cannot declare it.
"""

from oacs.models.alarms.alarm import Alarm
from oacs.models.alarms.line import Line
from oacs.models.alarms.media_file import MediaFile

__all__ = ["Alarm", "Line", "MediaFile"]
