"""Training and review exports (exports.ts): built from the event views, also saved under
data/curated/exports for downstream tools."""

import os
import re
from dataclasses import dataclass
from typing import Any

from oacs.services.demo import js
from oacs.services.demo.js import get, truthy
from oacs.services.demo.paths import DemoPaths
from oacs.services.demo.store import write_text_atomic

EXPORT_NAMES = (
    "arc_segments.jsonl",
    "true_arc_clips.csv",
    "training_manifest.jsonl",
    "human_labels.csv",
    "equipment_detections.jsonl",
    "equipment_detection_segments.csv",
    "spark_predictions.jsonl",
)

_NEEDS_QUOTES = re.compile(r'[",\n]')


@dataclass(frozen=True)
class ExportResult:
    filename: str
    content_type: str
    body: str


def _csv_cell(value: Any) -> str:
    s = "" if js.nullish(value) else js.to_string(value)
    if _NEEDS_QUOTES.search(s):
        return '"' + s.replace('"', '""') + '"'
    return s


def _to_csv(rows: list[dict[str, Any]], headers: list[str]) -> str:
    lines = [",".join(headers)]
    for row in rows:
        lines.append(",".join(_csv_cell(row.get(h, js.UNDEFINED)) for h in headers))
    return "\n".join(lines) + "\n"


def _jsonl(filename: str, lines: list[str]) -> ExportResult:
    return ExportResult(
        filename, "application/x-ndjson", "\n".join(lines) + ("\n" if lines else "")
    )


def _csv(filename: str, rows: list[dict[str, Any]], headers: list[str]) -> ExportResult:
    return ExportResult(filename, "text/csv", _to_csv(rows, headers))


def _arc_duration(v: dict[str, Any]) -> Any:
    return js.coalesce(get(get(v, "derived"), "arc_duration_ms"), "")


def generate_export(name: str, views: list[dict[str, Any]], filter_: Any) -> ExportResult:
    """One export by file name. ``filter_`` applies to true_arc_clips.csv only."""
    if name == "arc_segments.jsonl":
        return _jsonl(name, [js.stringify(s) for v in views for s in get(v, "arc_segments")])
    if name in ("equipment_detections.jsonl", "spark_predictions.jsonl"):
        field = "equipment_detection" if name.startswith("equipment") else "spark_detection"
        return _jsonl(
            name,
            [
                js.stringify(get(v, field))
                for v in views
                if get(get(v, field), "status") == "analyzed"
            ],
        )
    if name == "equipment_detection_segments.csv":
        return _csv(name, _equipment_segment_rows(views), _EQUIPMENT_SEGMENT_HEADERS)
    if name == "human_labels.csv":
        rows = [
            {
                "event_id": get(v, "event_id"),
                "event_date": get(v, "event_date"),
                "context_label": get(v, "context_label"),
                "human_label": get(v, "human_label"),
                "verification_status": get(v, "verification_status"),
                "reviewer": get(v, "reviewer"),
                "reviewed_at": get(v, "reviewed_at"),
                "arc_segment_count": len(get(v, "arc_segments")),
                "arc_duration_ms": _arc_duration(v),
                "model_label": get(get(v, "model_prediction"), "label"),
                "model_confidence": get(get(v, "model_prediction"), "confidence"),
            }
            for v in views
            if truthy(get(v, "human_label"))
        ]
        return _csv(name, rows, _HUMAN_LABEL_HEADERS)
    if name == "true_arc_clips.csv":
        rows = [
            {
                "event_id": get(v, "event_id"),
                "event_date": get(v, "event_date"),
                "context_label": get(v, "context_label"),
                "human_label": get(v, "human_label"),
                "arc_segment_count": len(get(v, "arc_segments")),
                "arc_duration_ms": _arc_duration(v),
                "left_mp4": get(v, "left_mp4"),
                "right_mp4": get(v, "right_mp4"),
            }
            for v in views
            if _true_arc_selected(v, filter_)
        ]
        return _csv(name, rows, _TRUE_ARC_HEADERS)
    if name == "training_manifest.jsonl":
        return _jsonl(
            name, [js.stringify(_manifest_line(v)) for v in views if truthy(get(v, "human_label"))]
        )
    raise ValueError(f"unknown export {name}")


_HUMAN_LABEL_HEADERS = [
    "event_id",
    "event_date",
    "context_label",
    "human_label",
    "verification_status",
    "reviewer",
    "reviewed_at",
    "arc_segment_count",
    "arc_duration_ms",
    "model_label",
    "model_confidence",
]
_TRUE_ARC_HEADERS = [
    "event_id",
    "event_date",
    "context_label",
    "human_label",
    "arc_segment_count",
    "arc_duration_ms",
    "left_mp4",
    "right_mp4",
]
_EQUIPMENT_SEGMENT_HEADERS = [
    "event_id",
    "event_date",
    "context_label",
    "side",
    "class_name",
    "start_ms",
    "end_ms",
    "duration_ms",
    "max_confidence",
    "mean_confidence",
    "frame_count",
    "box_count",
]


def _equipment_segment_rows(views: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for v in views:
        sides = get(get(v, "equipment_detection"), "sides")
        for side in ("left", "right"):
            segments = js.coalesce(get(get(sides, side), "segments"), [])
            for s in segments:
                rows.append(
                    {
                        "event_id": get(v, "event_id"),
                        "event_date": get(v, "event_date"),
                        "context_label": get(v, "context_label"),
                        "side": side,
                        **{k: get(s, k) for k in _EQUIPMENT_SEGMENT_HEADERS[4:]},
                    }
                )
    return rows


def _true_arc_selected(v: dict[str, Any], filter_: Any) -> bool:
    segments = get(v, "arc_segments")
    if filter_ == "any_segment":
        return len(segments) > 0
    if filter_ == "labelled_no_arc":
        return truthy(get(v, "human_label")) and len(segments) == 0
    return bool(get(v, "human_label") == "True Arc")


def _manifest_line(v: dict[str, Any]) -> dict[str, Any]:
    derived = get(v, "derived")
    return {
        "event_id": get(v, "event_id"),
        "context_label": get(v, "context_label"),
        "clip_label": get(v, "human_label"),
        "has_temporal_label": get(derived, "has_temporal_label"),
        "arc_duration_ms": get(derived, "arc_duration_ms"),
        "segments": [
            {"start_ms": get(s, "start_ms"), "end_ms": get(s, "end_ms"), "view": get(s, "view")}
            for s in get(v, "arc_segments")
        ],
        "media": {
            "left_mp4": get(v, "left_mp4"),
            "right_mp4": get(v, "right_mp4"),
            "left_jpg": get(v, "left_jpg"),
            "right_jpg": get(v, "right_jpg"),
        },
    }


def persist_export(paths: DemoPaths, result: ExportResult) -> str:
    dest = os.path.join(paths.exports_dir, result.filename)
    write_text_atomic(dest, result.body)
    return dest
