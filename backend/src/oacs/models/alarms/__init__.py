"""Tables owned by the alarms module, one model per file.

- ``lines`` holds the lines OACS covers, and ``trains`` the trains fitted with OPMS on each
  line (one or more). The migration creates both empty.
- ``station_chainages`` holds where each station is along a line's track, from MTR's table.
- ``equipment`` holds the overhead line equipment along a line's track, from the same table.
- ``alarms`` holds one row per OPMS alarm, keyed on (source, line_code, source_alarm_id) so a
  re-import updates the row instead of adding a copy. Its (line_code, train_no) must name a
  train on that line. ``updated_at`` is maintained by a trigger.
- ``media_files`` records where each clip and image is stored. Its rows are deleted with their
  alarm.

Alarms are not protected from deletion yet, so the demo rows can be removed with
``DELETE FROM alarms WHERE source = 'demo'``. When labels arrive, they will block deleting an
alarm that has been labelled.

The trigger lives in the migration, not in the models: SQLAlchemy cannot declare it.
"""

from oacs.models.alarms.alarm import Alarm
from oacs.models.alarms.equipment import Equipment
from oacs.models.alarms.line import Line
from oacs.models.alarms.media_file import MediaFile
from oacs.models.alarms.station_chainage import StationChainage
from oacs.models.alarms.train import Train

__all__ = ["Alarm", "Equipment", "Line", "MediaFile", "StationChainage", "Train"]
