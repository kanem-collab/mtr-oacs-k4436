#!/usr/bin/env python3
"""Burn gantt-aligned overlays: equipment (SI/neutral) + spark from JSONL onto raw MP4.

No model re-run. For each frame timestamp, draw all boxes whose gantt segments
cover that time (nearest keyed frame within segment), matching verification UI.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "ai" / "scripts"))

from bake_detection_video import annotated_video_out_path, rel_repo_path  # noqa: E402
from ohl_detect_server import draw_boxes as draw_equipment_boxes  # noqa: E402
from spark_detect_server import draw_spark_boxes  # noqa: E402

SPARK_JSONL = REPO_ROOT / "data" / "curated" / "labels" / "spark_predictions.jsonl"
EQUIP_JSONL = REPO_ROOT / "data" / "curated" / "labels" / "equipment_detections.jsonl"
EVENTS_JSONL = REPO_ROOT / "data" / "curated" / "catalog" / "events.jsonl"
VIDEO_ROOT = REPO_ROOT / "data" / "curated" / "detection_videos"
TAG = "verification"


def load_jsonl_map(path: Path) -> dict[str, dict]:
    out: dict[str, dict] = {}
    if not path.is_file():
        return out
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            out[str(row["event_id"])] = row
    return out


def write_jsonl_row(path: Path, event_id: str, row: dict) -> None:
    lines: list[str] = []
    found = False
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    for line in text.splitlines():
        if not line.strip():
            continue
        old = json.loads(line)
        if str(old["event_id"]) == event_id:
            lines.append(json.dumps(row, ensure_ascii=False))
            found = True
        else:
            lines.append(line)
    if not found:
        lines.append(json.dumps(row, ensure_ascii=False))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def catalog_videos(event_id: str) -> dict[str, str]:
    if not EVENTS_JSONL.is_file():
        return {}
    for line in EVENTS_JSONL.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if str(row["event_id"]) != event_id:
            continue
        out: dict[str, str] = {}
        if row.get("left_mp4"):
            out["left"] = str(REPO_ROOT / row["left_mp4"])
        if row.get("right_mp4"):
            out["right"] = str(REPO_ROOT / row["right_mp4"])
        return out
    return {}


def boxes_in_segment(
    boxes: list[dict],
    start_ms: int,
    end_ms: int,
    timestamp_ms: int,
) -> list[dict]:
    in_seg = [b for b in boxes if start_ms - 1 <= int(b["timestamp_ms"]) <= end_ms + 1]
    if not in_seg:
        return []
    nearest_ts = min({int(b["timestamp_ms"]) for b in in_seg}, key=lambda t: abs(t - timestamp_ms))
    return [b for b in in_seg if int(b["timestamp_ms"]) == nearest_ts]


def spark_boxes_at(spark_side: dict | None, frame_index: int, timestamp_ms: int) -> list[dict]:
    if not spark_side:
        return []
    boxes: list[dict] = spark_side.get("boxes") or []
    direct = [b for b in boxes if int(b["frame_index"]) == frame_index]
    if direct:
        return direct
    for seg in spark_side.get("segments") or []:
        if int(seg["start_ms"]) - 1 <= timestamp_ms <= int(seg["end_ms"]) + 1:
            got = boxes_in_segment(boxes, int(seg["start_ms"]), int(seg["end_ms"]), timestamp_ms)
            if got:
                return got
    return []


def equipment_boxes_at(
    eq_side: dict | None,
    timestamp_ms: int,
) -> tuple[list[dict], list[dict]]:
    if not eq_side:
        return [], []
    section: list[dict] = []
    neutral: list[dict] = []
    for seg in eq_side.get("segments") or []:
        start_ms = int(seg["start_ms"])
        end_ms = int(seg["end_ms"])
        if not (start_ms - 1 <= timestamp_ms <= end_ms + 1):
            continue
        name = str(seg.get("class_name", "")).strip().lower()
        if name == "neutral section":
            neutral.extend(
                boxes_in_segment(
                    eq_side.get("neutral_boxes") or [],
                    start_ms,
                    end_ms,
                    timestamp_ms,
                )
            )
        else:
            section.extend(
                boxes_in_segment(eq_side.get("boxes") or [], start_ms, end_ms, timestamp_ms)
            )
    return section, neutral


def side_has_gantt_data(spark_side: dict | None, eq_side: dict | None) -> bool:
    if spark_side and (spark_side.get("segments") or spark_side.get("boxes")):
        return True
    if eq_side and (eq_side.get("segments") or eq_side.get("boxes") or eq_side.get("neutral_boxes")):
        return True
    return False


def rebake_side(
    event_id: str,
    side: str,
    video_abs: Path,
    spark_side: dict | None,
    eq_side: dict | None,
) -> str | None:
    if not video_abs.is_file():
        return None
    cap = cv2.VideoCapture(str(video_abs))
    if not cap.isOpened():
        return None

    fps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
    out_mp4 = annotated_video_out_path(VIDEO_ROOT, event_id, side, TAG)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    writer: cv2.VideoWriter | None = None
    drawn = 0
    idx = 0

    while True:
        ok, frame = cap.read()
        if not ok:
            break
        ts = int(round(idx / fps * 1000)) if fps > 0 else int(cap.get(cv2.CAP_PROP_POS_MSEC) or 0)
        section, neutral = equipment_boxes_at(eq_side, ts)
        sparks = spark_boxes_at(spark_side, idx, ts)
        display = frame.copy()
        if section or neutral or sparks:
            if section:
                draw_equipment_boxes(display, section, (82, 196, 26))
            if neutral:
                draw_equipment_boxes(display, neutral, (20, 173, 250))
            if sparks:
                draw_spark_boxes(display, sparks)
            drawn += 1
        if writer is None:
            fourcc = cv2.VideoWriter_fourcc(*"mp4v")
            h, w = display.shape[:2]
            writer = cv2.VideoWriter(str(out_mp4), fourcc, fps, (w, h))
        writer.write(display)
        idx += 1

    cap.release()
    if writer:
        writer.release()
    if not out_mp4.is_file() or out_mp4.stat().st_size == 0:
        return None
    print(
        f"  {event_id} {side}: overlay on {drawn}/{idx} frames -> {out_mp4.relative_to(REPO_ROOT)}",
        flush=True,
    )
    rel = rel_repo_path(REPO_ROOT, out_mp4)
    return rel


def rebake_event(
    event_id: str,
    spark_row: dict | None,
    equip_row: dict | None,
) -> tuple[dict | None, dict | None]:
    videos = catalog_videos(event_id)
    if not videos:
        print(f"skip {event_id}: not in catalog")
        return spark_row, equip_row

    for side in ("left", "right"):
        video_abs = videos.get(side)
        if not video_abs:
            continue
        spark_side = (spark_row or {}).get("sides", {}).get(side) if spark_row else None
        eq_side = (equip_row or {}).get("sides", {}).get(side) if equip_row else None
        if not side_has_gantt_data(spark_side, eq_side):
            continue
        rel = rebake_side(event_id, side, Path(video_abs), spark_side, eq_side)
        if not rel:
            continue
        if spark_side is not None and spark_row is not None:
            spark_row.setdefault("sides", {})[side] = {**spark_side, "annotated_video": rel}
        if eq_side is not None and equip_row is not None:
            equip_row.setdefault("sides", {})[side] = {**eq_side, "annotated_video": rel}

    return spark_row, equip_row


def all_detection_event_ids(spark_map: dict, equip_map: dict) -> list[str]:
    return sorted(set(spark_map) | set(equip_map))


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("event_ids", nargs="*")
    p.add_argument("--all", action="store_true", help="Every event in spark and/or equipment JSONL")
    args = p.parse_args()

    spark_map = load_jsonl_map(SPARK_JSONL)
    equip_map = load_jsonl_map(EQUIP_JSONL)
    ids = list(args.event_ids)
    if args.all:
        ids = all_detection_event_ids(spark_map, equip_map)
    if not ids:
        print("No event IDs")
        return

    for eid in ids:
        spark_row = spark_map.get(eid)
        equip_row = equip_map.get(eid)
        if not spark_row and not equip_row:
            continue
        print(f"rebake {eid}")
        spark_row, equip_row = rebake_event(eid, spark_row, equip_row)
        if spark_row:
            write_jsonl_row(SPARK_JSONL, eid, spark_row)
            spark_map[eid] = spark_row
        if equip_row:
            write_jsonl_row(EQUIP_JSONL, eid, equip_row)
            equip_map[eid] = equip_row

    print("done", len(ids))


if __name__ == "__main__":
    main()