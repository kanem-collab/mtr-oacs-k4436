"""Step 3 — merge or reshape exports before training."""

from __future__ import annotations

import random
import re
from pathlib import Path

STEM_EVENT_RE = re.compile(r"^(?P<event>.+)_f\d{5}$")


def rewrite_label_lines(lbl: Path, class_idx: int) -> list[str]:
    """All non-empty YOLO lines from a source file with class index rewritten."""
    out: list[str] = []
    for raw in lbl.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) < 5:
            continue
        parts[0] = str(class_idx)
        out.append(" ".join(parts))
    return out


def merge_label_lines(line_lists: list[list[str]]) -> list[str]:
    """Merge box lines for one frame; dedupe identical lines.

    The same image stem often appears in multiple per-class export folders when one
    frame has several objects (e.g. section insulator + neutral section on one frame).
    """
    seen: set[str] = set()
    merged: list[str] = []
    for lines in line_lists:
        for line in lines:
            if line not in seen:
                seen.add(line)
                merged.append(line)
    return merged


def event_id_from_stem(stem: str) -> str:
    m = STEM_EVENT_RE.match(stem)
    return m.group("event") if m else stem


def assign_splits_by_event(
    stems: list[str],
    val_fraction: float,
    seed: int,
) -> dict[str, str]:
    """Return stem -> 'train' or 'val'; all frames of an event share one split."""
    by_event: dict[str, list[str]] = {}
    for stem in stems:
        eid = event_id_from_stem(stem)
        by_event.setdefault(eid, []).append(stem)

    unique_events = sorted(by_event.keys())
    rng = random.Random(seed)
    rng.shuffle(unique_events)

    n_events = len(unique_events)
    n_val_events = 0
    if val_fraction > 0 and n_events >= 2:
        n_val_events = max(1, round(val_fraction * n_events))

    val_events = set(unique_events[:n_val_events])
    out: dict[str, str] = {}
    for eid, event_stems in by_event.items():
        split = "val" if eid in val_events else "train"
        for stem in event_stems:
            out[stem] = split
    return out