"""Allowed values shared by more than one alarms model."""

# Where an alarm came from. "demo" rows are seeded for development and can be deleted together.
SOURCES = ("opms", "demo")

# Architecture §5.3. Only people move an alarm past "unverified"; the ML never does.
VERIFICATION_STATUSES = ("unverified", "in_review", "verified", "follow_up", "closed")

# One OPMS alarm has up to four files: {faultId}_{left|right}.{jpg|mp4} (NANNAR openAPI v1.5).
MEDIA_KINDS = ("image", "video")
CAMERAS = ("left", "right")
# The openAPI does not say which files are infrared: lines.left_spectrum and right_spectrum do.
SPECTRUMS = ("visible", "infrared")
# "browser" is a re-encoded copy for clips that browsers cannot play as delivered.
VARIANTS = ("original", "browser")

# Up and down track, as in MTR's tables.
TRACKS = ("UP", "DN")

SHA256_BYTES = 32
