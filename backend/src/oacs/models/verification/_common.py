"""Allowed values shared by the verification models."""

# Overhead-line system a class belongs to. MTR has not confirmed its term for the rigid one.
SYSTEMS = ("ocs", "rigid", "both")
CLASS_GROUPS = ("spark", "equipment", "false_alarm")

SUGGESTION_SOURCES = ("internal", "external")
# A single-frame detector or a video model; both store a frame range.
MODEL_TYPES = ("frame", "video")

VERDICTS = ("true_alarm", "false_alarm", "uncertain")
# "review" is the alarm review page.
LABEL_SOURCES = ("review", "label_studio", "bulk")
DETECTION_VERDICTS = ("correct", "incorrect")

NOTE_MAX = 2000
TAG_MAX = 40
