#!/usr/bin/env python3
"""Re-encode spark annotated MP4s from stored boxes (no model re-run).

Draws spark boxes on every frame that has detections, and holds the nearest
in-segment box set for frames between segment start/end (gap-filled gantt).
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
from spark_detect_server import draw_spark_boxes  # noqa: E402

SPARK_JSONL = REPO_ROOT / "data" / "curated" / "labels" / "spark_predictions.jsonl"
EVENTS_JSONL = REPO_ROOT / "data" / "curated" / "catalog" / "events.jsonl"
VIDEO_ROOT = REPO_ROOT / "data" / "curated" / "detection_videos"


def load_jsonl_map(path: Path, key: str = "event_id") -> dict[str, dict]:
    out: dict[str, dict] = {}
    if not path.is_file():
        return out
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        out[str(row[key])] = row
    return out


def catalog_videos(event_id: str) -> dict[str, str]:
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


def boxes_for_timeline(side: dict, frame_index: int, timestamp_ms: int) -> list[dict]:
    boxes: list[dict] = side.get("boxes") or []
    direct = [b for b in boxes if int(b["frame_index"]) == frame_index]
    if direct:
        return direct
    for seg in side.get("segments") or []:
        start_ms = int(seg["start_ms"])
        end_ms = int(seg["end_ms"])
        if start_ms - 1 <= timestamp_ms <= end_ms + 1:
            in_seg = [b for b in boxes if start_ms - 1 <= int(b["timestamp_ms"]) <= end_ms + 1]
            if not in_seg:
                continue
            nearest_ts = min(
                {int(b["timestamp_ms"]) for b in in_seg},
                key=lambda t: abs(t - timestamp_ms),
            )
            return [b for b in in_seg if int(b["timestamp_ms"]) == nearest_ts]
    return []


def rebake_side(event_id: str, side: str, video_abs: Path, side_data: dict) -> str | None:
    if not video_abs.is_file():
        raise FileNotFoundError(video_abs)
    cap = cv2.VideoCapture(str(video_abs))
    if not cap.isOpened():
        raise RuntimeError(f"Could not open {video_abs}")

    fps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
    out_mp4 = annotated_video_out_path(VIDEO_ROOT, event_id, side, "spark")
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    writer: cv2.VideoWriter | None = None
    drawn_frames = 0
    idx = 0

    while True:
        ok, frame = cap.read()
        if not ok:
            break
        timestamp_ms = int(round(idx / fps * 1000)) if fps > 0 else int(cap.get(cv2.CAP_PROP_POS_MSEC) or 0)
        to_draw = boxes_for_timeline(side_data, idx, timestamp_ms)
        display = frame.copy()
        if to_draw:
            draw_spark_boxes(display, to_draw)
            drawn_frames += 1
        if writer is None:
            fourcc = cv2.VideoWriter_fourcc(*"mp4v")
            h, w = display.shape[:2]
            writer = cv2.VideoWriter(str(out_mp4), fourcc, fps, (w, h))
        writer.write(display)
        idx += 1

    cap.release()
    if writer is not None:
        writer.release()

    if not out_mp4.is_file() or out_mp4.stat().st_size == 0:
        return None
    if drawn_frames == 0 and not (side_data.get("boxes") or []):
        return None
    print(f"  {side}: {drawn_frames}/{idx} frames with boxes -> {out_mp4.relative_to(REPO_ROOT)}")
    return rel_repo_path(REPO_ROOT, out_mp4)


def rebake_event(event_id: str, spark_row: dict) -> dict:
    videos = catalog_videos(event_id)
    sides_out = spark_row.get("sides") or {}
    for side in ("left", "right"):
        side_data = sides_out.get(side)
        if not side_data or not side_data.get("boxes"):
            continue
        video_abs = videos.get(side)
        if not video_abs:
            continue
        av = rebake_side(event_id, side, Path(video_abs), side_data)
        if av:
            side_data["annotated_video"] = av
    return spark_row


def write_spark_row(event_id: str, row: dict) -> None:
    lines: list[str] = []
    found = False
    for line in SPARK_JSONL.read_text(encoding="utf-8").splitlines():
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
    SPARK_JSONL.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("event_ids", nargs="*", help="Event IDs (default: stdin or all with boxes)")
    p.add_argument("--from-file", type=Path, help="JSON list of event_ids")
    args = p.parse_args()

    ids: list[str] = list(args.event_ids)
    if args.from_file:
        ids.extend(json.loads(args.from_file.read_text(encoding="utf-8")))

    spark_map = load_jsonl_map(SPARK_JSONL)
    if not ids:
        ids = sorted(eid for eid, row in spark_map.items() if row.get("summary", {}).get("detected"))

    for eid in ids:
        row = spark_map.get(eid)
        if not row:
            print(f"skip {eid}: no spark row")
            continue
        print(f"rebake {eid}")
        row = rebake_event(eid, row)
        write_spark_row(eid, row)
        spark_map[eid] = row

    print("done", len(ids))


if __name__ == "__main__":
    main()