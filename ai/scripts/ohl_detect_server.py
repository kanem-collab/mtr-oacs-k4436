#!/usr/bin/env python3
"""Persistent YOLO section-insulator + neutral-section detection worker for OACS demo clips.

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

MODEL_VERSION = "yolo-section-insulator-v1+neutral-section-crop-v1"
DEFAULT_CONF = 0.50
DEFAULT_NEUTRAL_CONF = 0.50
REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ANNOTATED_ROOT = REPO_ROOT / "data" / "curated" / "equipment_frames"
DEFAULT_ANNOTATED_VIDEO_ROOT = REPO_ROOT / "data" / "curated" / "detection_videos"

from bake_detection_video import (  # noqa: E402
    annotated_video_out_path,
    clear_annotated_video,
    rel_repo_path,
)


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


def safe_name(value: str) -> str:
    return "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in value)[:80]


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


def crop_bounds(width: int, height: int, xyxy_px: list[float]) -> tuple[int, int, int, int] | None:
    x1, y1, x2, y2 = [int(round(v)) for v in xyxy_px]
    x1 = max(0, min(width, x1))
    y1 = max(0, min(height, y1))
    x2 = max(0, min(width, x2))
    y2 = max(0, min(height, y2))
    if x2 <= x1 or y2 <= y1:
        return None
    return x1, y1, x2, y2


def neutral_box_record(
    side: str,
    frame_index: int,
    timestamp_ms: int,
    width: int,
    height: int,
    crop_x1: int,
    crop_y1: int,
    box,
    source_box_index: int,
) -> dict:
    x1, y1, x2, y2 = [float(v) for v in box.xyxy[0].tolist()]
    full_x1 = max(0.0, min(float(width), crop_x1 + x1))
    full_y1 = max(0.0, min(float(height), crop_y1 + y1))
    full_x2 = max(0.0, min(float(width), crop_x1 + x2))
    full_y2 = max(0.0, min(float(height), crop_y1 + y2))
    conf = float(box.conf[0])
    cx = ((full_x1 + full_x2) / 2.0) / max(1, width)
    cy = ((full_y1 + full_y2) / 2.0) / max(1, height)
    bw = (full_x2 - full_x1) / max(1, width)
    bh = (full_y2 - full_y1) / max(1, height)
    return {
        "side": side,
        "frame_index": int(frame_index),
        "timestamp_ms": int(timestamp_ms),
        "class_name": "neutral section",
        "confidence": conf,
        "xyxy_px": [round(full_x1, 2), round(full_y1, 2), round(full_x2, 2), round(full_y2, 2)],
        "xywh_norm": [clamp01(cx), clamp01(cy), clamp01(bw), clamp01(bh)],
        "track_id": None,
        "source_box_index": int(source_box_index),
    }


def detect_neutral_boxes(
    neutral_model: YOLO,
    frame,
    side: str,
    frame_index: int,
    timestamp_ms: int,
    width: int,
    height: int,
    section_boxes: list[dict],
    conf: float,
    device: str,
) -> list[dict]:
    neutral_boxes: list[dict] = []
    for source_box_index, section_box in enumerate(section_boxes):
        bounds = crop_bounds(width, height, section_box["xyxy_px"])
        if bounds is None:
            continue
        x1, y1, x2, y2 = bounds
        crop = frame[y1:y2, x1:x2]
        if crop.size == 0:
            continue
        result = neutral_model.predict(crop, conf=conf, device=device, verbose=False)[0]
        if result.boxes is None:
            continue
        for box in result.boxes:
            neutral_boxes.append(
                neutral_box_record(
                    side,
                    frame_index,
                    timestamp_ms,
                    width,
                    height,
                    x1,
                    y1,
                    box,
                    source_box_index,
                )
            )
    return neutral_boxes


def draw_label(frame, x1: int, y1: int, text: str, color: tuple[int, int, int]) -> None:
    font = cv2.FONT_HERSHEY_SIMPLEX
    scale = 0.45
    thickness = 1
    (tw, th), baseline = cv2.getTextSize(text, font, scale, thickness)
    label_y1 = max(0, y1 - th - baseline - 4)
    label_y2 = label_y1 + th + baseline + 4
    cv2.rectangle(frame, (x1, label_y1), (x1 + tw + 6, label_y2), color, -1)
    cv2.putText(frame, text, (x1 + 3, label_y2 - baseline - 2), font, scale, (255, 255, 255), thickness, cv2.LINE_AA)


def draw_boxes(frame, boxes: list[dict], color: tuple[int, int, int]) -> None:
    height, width = frame.shape[:2]
    for box in boxes:
        bounds = crop_bounds(width, height, box["xyxy_px"])
        if bounds is None:
            continue
        x1, y1, x2, y2 = bounds
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
        label = f"{box['class_name']} {float(box['confidence']) * 100:.0f}%"
        draw_label(frame, x1, y1, label, color)


def save_annotated_frame(
    frame,
    annotated_root: Path,
    event_id: str,
    side: str,
    frame_index: int,
    timestamp_ms: int,
    section_boxes: list[dict],
    neutral_boxes: list[dict],
) -> dict | None:
    if not section_boxes and not neutral_boxes:
        return None
    event_dir = annotated_root / safe_name(event_id)
    event_dir.mkdir(parents=True, exist_ok=True)
    out_name = f"{safe_name(event_id)}_{side}_f{frame_index:06d}_t{timestamp_ms:06d}.jpg"
    out_path = event_dir / out_name
    annotated = frame.copy()
    draw_boxes(annotated, section_boxes, (82, 196, 26))
    draw_boxes(annotated, neutral_boxes, (20, 173, 250))
    cv2.imwrite(str(out_path), annotated, [int(cv2.IMWRITE_JPEG_QUALITY), 92])
    try:
        image_path = out_path.resolve().relative_to(REPO_ROOT).as_posix()
    except ValueError:
        image_path = str(out_path.resolve())
    return {
        "side": side,
        "frame_index": int(frame_index),
        "timestamp_ms": int(timestamp_ms),
        "image_path": image_path,
        "box_count": len(section_boxes),
        "neutral_box_count": len(neutral_boxes),
    }


def clear_annotated_frames(annotated_root: Path, event_id: str) -> None:
    event_dir = annotated_root / safe_name(event_id)
    if not event_dir.is_dir():
        return
    for old in event_dir.glob("*.jpg"):
        old.unlink()


def smooth_segments(
    boxes: list[dict],
    side: str,
    class_name: str,
    gap_fill_ms: int,
    min_frames: int,
    min_duration_ms: int,
) -> list[dict]:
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
                "class_name": class_name,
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


def analyze_video(
    event_id: str,
    model: YOLO,
    neutral_model: YOLO,
    side: str,
    video: Path,
    conf: float,
    neutral_conf: float,
    target_fps: float | None,
    device: str,
    annotated_root: Path,
    annotated_video_root: Path,
) -> dict:
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise RuntimeError(f"Could not open video: {video}")

    fps = float(cap.get(cv2.CAP_PROP_FPS) or 0)
    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    duration_ms = int(round(frame_count / fps * 1000)) if fps > 0 and frame_count > 0 else None
    stride = frame_stride(fps, target_fps)
    boxes: list[dict] = []
    neutral_boxes: list[dict] = []
    annotated_frames: list[dict] = []

    out_mp4 = annotated_video_out_path(annotated_video_root, event_id, side, "equipment")
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    writer: cv2.VideoWriter | None = None
    last_section: list[dict] = []
    last_neutral: list[dict] = []

    idx = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        height, width = frame.shape[:2]
        timestamp_ms = int(round(idx / fps * 1000)) if fps > 0 else int(cap.get(cv2.CAP_PROP_POS_MSEC) or 0)
        if idx % stride == 0:
            result = model.predict(frame, conf=conf, device=device, verbose=False)[0]
            if result.boxes is not None:
                frame_boxes: list[dict] = []
                for box in result.boxes:
                    frame_boxes.append(box_record(side, idx, timestamp_ms, width, height, box))
                boxes.extend(frame_boxes)
                frame_neutral_boxes = detect_neutral_boxes(
                    neutral_model,
                    frame,
                    side,
                    idx,
                    timestamp_ms,
                    width,
                    height,
                    frame_boxes,
                    neutral_conf,
                    device,
                )
                neutral_boxes.extend(frame_neutral_boxes)
                last_section = frame_boxes
                last_neutral = frame_neutral_boxes
                annotated_frame = save_annotated_frame(
                    frame,
                    annotated_root,
                    event_id,
                    side,
                    idx,
                    timestamp_ms,
                    frame_boxes,
                    frame_neutral_boxes,
                )
                if annotated_frame is not None:
                    annotated_frames.append(annotated_frame)

        display = frame.copy()
        if last_section or last_neutral:
            draw_boxes(display, last_section, (82, 196, 26))
            draw_boxes(display, last_neutral, (20, 173, 250))
        if writer is None:
            fourcc = cv2.VideoWriter_fourcc(*"mp4v")
            writer = cv2.VideoWriter(str(out_mp4), fourcc, fps if fps > 0 else 25.0, (width, height))
        writer.write(display)
        idx += 1

    cap.release()
    if writer is not None:
        writer.release()
    segments = [
        *[
            s
            for s in smooth_segments(
                boxes,
                side,
                class_name="section insulator",
                gap_fill_ms=250,
                min_frames=2,
                min_duration_ms=120,
            )
            if float(s["max_confidence"]) >= conf
        ],
        *[
            s
            for s in smooth_segments(
                neutral_boxes,
                side,
                class_name="neutral section",
                gap_fill_ms=250,
                min_frames=2,
                min_duration_ms=120,
            )
            if float(s["max_confidence"]) >= neutral_conf
        ],
    ]
    annotated_video: str | None = None
    if out_mp4.exists() and out_mp4.stat().st_size > 0:
        annotated_video = rel_repo_path(REPO_ROOT, out_mp4)

    return {
        "video": str(video),
        "annotated_video": annotated_video,
        "duration_ms": duration_ms,
        "frame_count": frame_count,
        "boxes": boxes,
        "neutral_boxes": neutral_boxes,
        "annotated_frames": annotated_frames,
        "segments": segments,
    }


def make_result(event_id: str, sides: dict[str, Any], conf: float, neutral_conf: float) -> dict:
    all_boxes = [b for side in sides.values() for b in side.get("boxes", [])]
    all_neutral_boxes = [b for side in sides.values() for b in side.get("neutral_boxes", [])]
    all_annotated_frames = [f for side in sides.values() for f in side.get("annotated_frames", [])]
    all_segments = [s for side in sides.values() for s in side.get("segments", [])]
    max_conf = max((float(b["confidence"]) for b in all_boxes), default=0.0)
    max_neutral_conf = max((float(b["confidence"]) for b in all_neutral_boxes), default=0.0)
    return {
        "event_id": event_id,
        "status": "analyzed",
        "model_version": MODEL_VERSION,
        "confidence_threshold": conf,
        "neutral_confidence_threshold": neutral_conf,
        "analyzed_at": datetime.now(timezone.utc).isoformat(),
        "error": None,
        "sides": sides,
        "summary": {
            "box_count": len(all_boxes),
            "neutral_box_count": len(all_neutral_boxes),
            "annotated_frame_count": len(all_annotated_frames),
            "segment_count": len(all_segments),
            "detected": bool(all_segments),
            "max_confidence": max_conf,
            "max_neutral_confidence": max_neutral_conf,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--neutral-weights", type=Path, required=True)
    parser.add_argument("--conf", type=float, default=0.35)
    parser.add_argument("--neutral-conf", type=float, default=0.35)
    parser.add_argument("--target-fps", type=float, default=12.0)
    parser.add_argument("--device", default="0")
    parser.add_argument("--annotated-root", type=Path, default=DEFAULT_ANNOTATED_ROOT)
    parser.add_argument("--annotated-video-root", type=Path, default=DEFAULT_ANNOTATED_VIDEO_ROOT)
    args = parser.parse_args()

    if not args.weights.is_file():
        emit({"event": "error", "error": f"weights not found: {args.weights}"})
        return 1
    if not args.neutral_weights.is_file():
        emit({"event": "error", "error": f"neutral weights not found: {args.neutral_weights}"})
        return 1

    device = args.device
    if device != "cpu" and not torch.cuda.is_available():
        device = "cpu"

    try:
        model = YOLO(str(args.weights))
        neutral_model = YOLO(str(args.neutral_weights))
    except Exception as exc:  # noqa: BLE001
        emit({"event": "error", "error": str(exc)})
        traceback.print_exc()
        return 1

    print(
        f"[ohl_detect_server] models ready: section={args.weights} neutral={args.neutral_weights}",
        file=sys.stderr,
        flush=True,
    )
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
            neutral_conf = request_conf({"conf": req.get("neutral_conf")}, args.neutral_conf)
            annotated_root = Path(req.get("annotated_root") or args.annotated_root)
            if not annotated_root.is_absolute():
                annotated_root = REPO_ROOT / annotated_root
            annotated_video_root = Path(req.get("annotated_video_root") or args.annotated_video_root)
            if not annotated_video_root.is_absolute():
                annotated_video_root = REPO_ROOT / annotated_video_root
            clear_annotated_frames(annotated_root, event_id)
            sides: dict[str, Any] = {}
            for side in ("left", "right"):
                video = videos.get(side)
                if not video:
                    continue
                vp = Path(video)
                if not vp.exists():
                    raise FileNotFoundError(str(vp))
                clear_annotated_video(annotated_video_root, event_id, side, "equipment")
                sides[side] = analyze_video(
                    event_id,
                    model,
                    neutral_model,
                    side,
                    vp,
                    conf,
                    neutral_conf,
                    args.target_fps,
                    device,
                    annotated_root,
                    annotated_video_root,
                )
            result = make_result(event_id, sides, conf, neutral_conf)
            result["id"] = req_id
            emit(result)
        except Exception as exc:  # noqa: BLE001
            emit({"id": req_id, "event_id": event_id, "error": str(exc)})
            traceback.print_exc()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())