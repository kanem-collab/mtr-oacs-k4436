"""Tables owned by the training-data module.

- ``training_picks`` holds what an administrator decided about a verified alarm: train on it, keep
  it for testing, hold it until there are similar ones, or skip it. One per alarm, so an alarm is
  never in both the training and the test set.
- ``training_tasks`` holds the Label Studio task made for each camera of an alarm sent for
  training, and the boxes drawn in it once someone submits them.
- ``training_runs`` holds each retraining run: its classes, and in ``training_run_items`` a fixed
  copy of every boxed clip it learns from, so later edits in Label Studio do not change it.
"""

from oacs.models.training.pick import TrainingPick, TrainingTask
from oacs.models.training.run import TrainingRun, TrainingRunItem

__all__ = ["TrainingPick", "TrainingRun", "TrainingRunItem", "TrainingTask"]
