"""Tables owned by the verification module.

- ``class_lists`` holds each version of the class list; one is active. ``alarm_classes`` holds
  a version's classes, and ``class_remaps`` which class replaces which in the next version.
- ``suggestions`` holds what a model said about an alarm, with its classes
  (``suggestion_classes``) and its boxes (``detections``).
- ``labels`` holds people's verdicts on an alarm, with their classes, arc segments and tags
  (``label_classes``, ``label_segments``, ``label_tags``). The newest one is the current one.
- ``model_evaluations`` holds each model version's held-out test results.
- ``detection_reviews`` holds people's correct / incorrect decisions on one box. The newest one
  is the current one.

The label tables and ``detection_reviews`` are append-only: triggers in the migration refuse to
change or delete a row. So an alarm that has been labelled cannot be deleted either.
"""

from oacs.models.verification.class_list import AlarmClass, ClassList, ClassRemap
from oacs.models.verification.evaluation import ModelEvaluation
from oacs.models.verification.label import Label, LabelClass, LabelSegment, LabelTag
from oacs.models.verification.suggestion import (
    Detection,
    DetectionReview,
    Suggestion,
    SuggestionClass,
)

__all__ = [
    "AlarmClass",
    "ClassList",
    "ClassRemap",
    "Detection",
    "DetectionReview",
    "Label",
    "LabelClass",
    "LabelSegment",
    "LabelTag",
    "ModelEvaluation",
    "Suggestion",
    "SuggestionClass",
]
