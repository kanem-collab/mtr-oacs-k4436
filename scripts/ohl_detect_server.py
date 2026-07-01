#!/usr/bin/env python3
"""Persistent YOLO section-insulator detection worker for OACS demo clips.

Protocol:
    stdin : {"id": 1, "event_id": "demo_001", "videos": {"left": "/abs/left.mp4"}, "conf": 0.35}
    stdout: {"event": "ready"}
            {"id": 1, "event_id": "demo_001", "status": "analyzed", ...}
            {"id": 1, "event_id": "demo_001", "error": "..."}
"""

from __future__ import annotations

import argparse
import json
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import torch
from ultralytics import YOLO

MODEL_VERSION = "yolo-section-insulator-v1"


def emit(obj: dict) -> None:
    sys.stdout.write(json.dumps(obj) + "\n")
    sys.stdout.flush()


def clamp01(value: float) -> float:
    return max(0.0, min(1.0, value))


def request_conf(req: dict, default: float) -> float:
    try:
        return max(0.01, min(0.99, float(req.get("conf", default))))
    except (TypeError, ValueError):
        return max(0.01, min(0.99, default))


def frame_stride(fps: float, target_fps: float | None) -> int:
    if not target_fps or target_fps <= 0 or fps <= 0:
        return 1
    return max(1, int(round(fps / target_fps)))


def box_record(side: str, frame_index: int, timestamp_ms: int, width: int, height: int, box) -> dict:
    x1, y1, x2, y2 = [float(v) for v in box.xyxy[0].tolist()]
    conf = float(box.conf[0])
    cx = ((x1 + x2) / 2.0) / max(1, width)
    cy = ((y1 + y2) / 2.0) / max(1, height)
    bw = (x2 - x1) / max(1, width)
    bh = (y2 - y1) / max(1, height)
    return {
        "side": side,
        "frame_index": int(frame_index),
        "timestamp_ms": int(timestamp_ms),
        "class_name": "section insulator",
        "confidence": conf,
        "xyxy_px": [round(x1, 2), round(y1, 2), round(x2, 2), round(y2, 2)],
        "xywh_norm": [clamp01(cx), clamp01(cy), clamp01(bw), clamp01(bh)],
        "track_id": None,
    }


def smooth_segments(boxes: list[dict], side: str, gap_fill_ms: int, min_frames: int, min_duration_ms: int) -> list[dict]:
    if not boxes:
        return []

    timestamps = sorted({int(b["timestamp_ms"]) for b in boxes})
    groups: list[list[int]] = []
    current: list[int] = [timestamps[0]]
    for ts in timestamps[1:]:
        if ts - current[-1] <= gap_fill_ms:
            current.append(ts)
        else:
            groups.append(current)
            current = [ts]
    groups.append(current)

    segments: list[dict] = []
    for group in groups:
        group_boxes = [b for b in boxes if int(b["timestamp_ms"]) in set(group)]
        if len(group) < min_frames:
            continue
        start_ms = max(0, group[0] - 80)
        end_ms = group[-1] + 120
        duration_ms = max(0, end_ms - start_ms)
        if duration_ms < min_duration_ms:
            continue
        confs = [float(b["confidence"]) for b in group_boxes]
        segments.append(
            {
                "side": side,
                "class_name": "section insulator",
                "start_ms": int(start_ms),
                "end_ms": int(end_ms),
                "duration_ms": int(duration_ms),
                "max_confidence": max(confs) if confs else 0.0,
                "mean_confidence": float(sum(confs) / len(confs)) if confs else 0.0,
                "frame_count": len(group),
                "box_count": len(group_boxes),
            }
        )
    return segments


def analyze_video(model: YOLO, side: str, video: Path, conf: float, target_fps: float | None, device: str) -> dict:
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise RuntimeError(f"Could not open video: {video}")

    fps = float(cap.get(cv2.CAP_PROP_FPS) or 0)
    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    duration_ms = int(round(frame_count / fps * 1000)) if fps > 0 and frame_count > 0 else None
    stride = frame_stride(fps, target_fps)
    boxes: list[dict] = []

    idx = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if idx % stride != 0:
            idx += 1
            continue
        height, width = frame.shape[:2]
        timestamp_ms = int(round(idx / fps * 1000)) if fps > 0 else int(cap.get(cv2.CAP_PROP_POS_MSEC) or 0)
        result = model.predict(frame, conf=conf, device=device, verbose=False)[0]
        if result.boxes is not None:
            for box in result.boxes:
                boxes.append(box_record(side, idx, timestamp_ms, width, height, box))
        idx += 1

    cap.release()
    segments = smooth_segments(boxes, side, gap_fill_ms=250, min_frames=2, min_duration_ms=120)
    return {
        "video": str(video),
        "duration_ms": duration_ms,
        "frame_count": frame_count,
        "boxes": boxes,
        "segments": segments,
    }


def make_result(event_id: str, sides: dict[str, Any], conf: float) -> dict:
    all_boxes = [b for side in sides.values() for b in side.get("boxes", [])]
    all_segments = [s for side in sides.values() for s in side.get("segments", [])]
    max_conf = max((float(b["confidence"]) for b in all_boxes), default=0.0)
    return {
        "event_id": event_id,
        "status": "analyzed",
        "model_version": MODEL_VERSION,
        "confidence_threshold": conf,
        "analyzed_at": datetime.now(timezone.utc).isoformat(),
        "error": None,
        "sides": sides,
        "summary": {
            "box_count": len(all_boxes),
            "segment_count": len(all_segments),
            "detected": bool(all_segments),
            "max_confidence": max_conf,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--conf", type=float, default=0.35)
    parser.add_argument("--target-fps", type=float, default=12.0)
    parser.add_argument("--device", default="0")
    args = parser.parse_args()

    if not args.weights.is_file():
        emit({"event": "error", "error": f"weights not found: {args.weights}"})
        return 1

    device = args.device
    if device != "cpu" and not torch.cuda.is_available():
        device = "cpu"

    try:
        model = YOLO(str(args.weights))
    except Exception as exc:  # noqa: BLE001
        emit({"event": "error", "error": str(exc)})
        traceback.print_exc()
        return 1

    print(f"[ohl_detect_server] model ready: {args.weights}", file=sys.stderr, flush=True)
    emit({"event": "ready"})

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        if req.get("event") == "shutdown":
            break
        req_id = req.get("id")
        event_id = str(req.get("event_id", ""))
        videos = req.get("videos") or {}
        try:
            conf = request_conf(req, args.conf)
            sides: dict[str, Any] = {}
            for side in ("left", "right"):
                video = videos.get(side)
                if not video:
                    continue
                vp = Path(video)
                if not vp.exists():
                    raise FileNotFoundError(str(vp))
                sides[side] = analyze_video(model, side, vp, conf, args.target_fps, device)
            result = make_result(event_id, sides, conf)
            result["id"] = req_id
            emit(result)
        except Exception as exc:  # noqa: BLE001
            emit({"id": req_id, "event_id": event_id, "error": str(exc)})
            traceback.print_exc()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
