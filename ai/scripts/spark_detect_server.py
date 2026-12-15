#!/usr/bin/env python3
"""Persistent spark dual-head detection worker for OACS demo clips.

Flow:
    1. Load ``SparkDualHead`` weights once at process start.
    2. For each JSON request on stdin, score every video frame (no stride).
    3. Bridge frame scores into time segments (threshold + gap fill, like OHL).
    4. Write annotated JPGs under ``data/curated/spark_frames/<event_id>/``.
    5. Return a ``SparkDetectionResult`` object on stdout (one JSON line per request).

Protocol (same shape as ``ohl_detect_server.py``)::

    stdin : {"id": 1, "event_id": "501673", "videos": {"left": "/abs/left.mp4"}, "conf": 0.45}
    stdout: {"event": "ready"}
            {"id": 1, "event_id": "501673", "status": "analyzed", ...}
            {"id": 1, "event_id": "501673", "error": "..."}

Batch scripts (``spark_predict_batch.py``, ``batch_ai_staging.py``) import
``analyze_event`` from this module so live and offline runs share one code path.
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

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from ai.pipeline.paths import SPARK_DUALHEAD_WEIGHTS  # noqa: E402
from ai.pipeline.train.spark_dualhead import (  # noqa: E402
    WEIGHTS_FILE,
    load_model,
    predict_frame,
)

MODEL_VERSION = "spark-dualhead-v2.1"
DEFAULT_CONF = 0.45
SEGMENT_GAP_FILL_MS = 250
DEFAULT_ANNOTATED_ROOT = REPO_ROOT / "data" / "curated" / "spark_frames"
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


def safe_name(value: str) -> str:
    return "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in value)[:80]


def segments_from_scores(
    frame_scores: list[dict],
    threshold: float,
    gap_fill_ms: int = SEGMENT_GAP_FILL_MS,
) -> list[dict]:
    """Turn per-frame spark confidence into contiguous time segments.

    Mirrors the gap-bridging idea in ``ohl_detect_server.smooth_segments``: strong
    frames (``spark_conf >= threshold``) form a run; if the next strong frame is
    within ``gap_fill_ms`` after a weak gap, the run stays open.
    """
    if not frame_scores:
        return []

    ordered = sorted(frame_scores, key=lambda r: int(r["timestamp_ms"]))
    strong = [r for r in ordered if float(r["spark_conf"]) >= threshold]
    if not strong:
        return []

    bridged: list[list[dict]] = [[strong[0]]]
    for row in strong[1:]:
        if int(row["timestamp_ms"]) - int(bridged[-1][-1]["timestamp_ms"]) <= gap_fill_ms:
            bridged[-1].append(row)
        else:
            bridged.append([row])

    segments: list[dict] = []
    for group in bridged:
        confs = [float(r["spark_conf"]) for r in group]
        start_ms = int(group[0]["timestamp_ms"])
        end_ms = int(group[-1]["timestamp_ms"])
        segments.append(
            {
                "start_ms": start_ms,
                "end_ms": end_ms,
                "duration_ms": max(0, end_ms - start_ms),
                "frame_count": len(group),
                "max_spark_conf": max(confs) if confs else 0.0,
            }
        )
    return segments


def box_record(
    side: str,
    frame_index: int,
    timestamp_ms: int,
    width: int,
    height: int,
    hit: dict,
) -> dict:
    x1, y1, x2, y2 = [float(v) for v in hit["box_xyxy"]]
    spark_conf = float(hit["spark_conf"])
    cx = ((x1 + x2) / 2.0) / max(1, width)
    cy = ((y1 + y2) / 2.0) / max(1, height)
    bw = (x2 - x1) / max(1, width)
    bh = (y2 - y1) / max(1, height)
    return {
        "side": side,
        "frame_index": int(frame_index),
        "timestamp_ms": int(timestamp_ms),
        "tier": str(hit["tier"]),
        "spark_conf": spark_conf,
        "tier_conf": float(hit["tier_conf"]),
        "box_xyxy": [round(x1, 2), round(y1, 2), round(x2, 2), round(y2, 2)],
        "xywh_norm": [clamp01(cx), clamp01(cy), clamp01(bw), clamp01(bh)],
    }


def pick_peak_box(all_boxes: list[dict]) -> dict | None:
    if not all_boxes:
        return None

    def sort_key(b: dict) -> tuple[float, float]:
        return (float(b["spark_conf"]), float(b["tier_conf"]))

    return max(all_boxes, key=sort_key)


def pick_side_peak(all_boxes: list[dict]) -> dict | None:
    return pick_peak_box(all_boxes)


def draw_spark_boxes(frame: np.ndarray, boxes: list[dict]) -> None:
    height, width = frame.shape[:2]
    font = cv2.FONT_HERSHEY_SIMPLEX
    for box in boxes:
        x1, y1, x2, y2 = [int(round(v)) for v in box["box_xyxy"]]
        x1 = max(0, min(width - 1, x1))
        y1 = max(0, min(height - 1, y1))
        x2 = max(0, min(width, x2))
        y2 = max(0, min(height, y2))
        if x2 <= x1 or y2 <= y1:
            continue
        cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 140, 255), 2)
        label = f"{box['tier']} {float(box['spark_conf']) * 100:.0f}%"
        (tw, th), baseline = cv2.getTextSize(label, font, 0.45, 1)
        ly1 = max(0, y1 - th - baseline - 4)
        ly2 = ly1 + th + baseline + 4
        cv2.rectangle(frame, (x1, ly1), (x1 + tw + 6, ly2), (0, 140, 255), -1)
        cv2.putText(
            frame,
            label,
            (x1 + 3, ly2 - baseline - 2),
            font,
            0.45,
            (255, 255, 255),
            1,
            cv2.LINE_AA,
        )


def save_annotated_frame(
    frame: np.ndarray,
    annotated_root: Path,
    event_id: str,
    side: str,
    frame_index: int,
    timestamp_ms: int,
    boxes: list[dict],
) -> dict:
    event_dir = annotated_root / safe_name(event_id)
    event_dir.mkdir(parents=True, exist_ok=True)
    out_name = f"{safe_name(event_id)}_{side}_f{frame_index:06d}_t{timestamp_ms:06d}.jpg"
    out_path = event_dir / out_name
    annotated = frame.copy()
    draw_spark_boxes(annotated, boxes)
    cv2.imwrite(str(out_path), annotated, [int(cv2.IMWRITE_JPEG_QUALITY), 92])
    try:
        image_path = out_path.resolve().relative_to(REPO_ROOT).as_posix()
    except ValueError:
        image_path = str(out_path.resolve())
    peak_box = pick_peak_box(boxes)
    return {
        "side": side,
        "frame_index": int(frame_index),
        "timestamp_ms": int(timestamp_ms),
        "image_path": image_path,
        "box_count": len(boxes),
        "peak_tier": peak_box["tier"] if peak_box else None,
        "peak_spark_conf": float(peak_box["spark_conf"]) if peak_box else None,
    }


def clear_annotated_frames(annotated_root: Path, event_id: str) -> None:
    event_dir = annotated_root / safe_name(event_id)
    if not event_dir.is_dir():
        return
    for old in event_dir.glob("*.jpg"):
        old.unlink()


def analyze_side(
    event_id: str,
    side: str,
    video_path: Path,
    model: Any,
    conf: float,
    annotated_root: Path,
    annotated_video_root: Path,
    bake_base_path: Path | None = None,
) -> dict:
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Could not open video: {video_path}")

    bake_cap: cv2.VideoCapture | None = None
    if bake_base_path is not None and bake_base_path.is_file():
        bake_cap = cv2.VideoCapture(str(bake_base_path))
        if not bake_cap.isOpened():
            bake_cap = None

    fps = float(cap.get(cv2.CAP_PROP_FPS) or 0)
    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    duration_ms = int(round(frame_count / fps * 1000)) if fps > 0 and frame_count > 0 else None

    frame_scores: list[dict] = []
    boxes: list[dict] = []
    annotated_frames: list[dict] = []
    frames_to_save: dict[int, tuple[np.ndarray, list[dict], int]] = {}

    out_mp4 = annotated_video_out_path(annotated_video_root, event_id, side, "spark")
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    writer: cv2.VideoWriter | None = None

    idx = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        height, width = frame.shape[:2]
        timestamp_ms = int(round(idx / fps * 1000)) if fps > 0 else int(cap.get(cv2.CAP_PROP_POS_MSEC) or 0)
        hits = predict_frame(model, frame, conf=conf)
        spark_conf = max((float(h["spark_conf"]) for h in hits), default=0.0)
        frame_scores.append(
            {
                "frame_index": int(idx),
                "timestamp_ms": int(timestamp_ms),
                "spark_conf": float(spark_conf),
            }
        )
        frame_boxes: list[dict] = []
        if hits:
            frame_boxes = [box_record(side, idx, timestamp_ms, width, height, h) for h in hits]
            boxes.extend(frame_boxes)
            frames_to_save[idx] = (frame, frame_boxes, timestamp_ms)

        bake_frame = frame
        if bake_cap is not None:
            ok_bake, baked = bake_cap.read()
            if ok_bake:
                bake_frame = baked

        display = bake_frame.copy()
        to_draw = frame_boxes
        if not to_draw and boxes:
            # Hold nearest in-segment boxes so burnt MP4 matches gantt (gap-filled segments).
            for seg in segments_from_scores(
                frame_scores, threshold=conf, gap_fill_ms=SEGMENT_GAP_FILL_MS
            ):
                if int(seg["start_ms"]) - 1 <= timestamp_ms <= int(seg["end_ms"]) + 1:
                    in_seg = [
                        b
                        for b in boxes
                        if int(seg["start_ms"]) - 1 <= int(b["timestamp_ms"]) <= int(seg["end_ms"]) + 1
                    ]
                    if in_seg:
                        nearest_ts = min(
                            {int(b["timestamp_ms"]) for b in in_seg},
                            key=lambda t: abs(t - timestamp_ms),
                        )
                        to_draw = [b for b in in_seg if int(b["timestamp_ms"]) == nearest_ts]
                        break
        if to_draw:
            draw_spark_boxes(display, to_draw)
        if writer is None:
            fourcc = cv2.VideoWriter_fourcc(*"mp4v")
            writer = cv2.VideoWriter(str(out_mp4), fourcc, fps if fps > 0 else 25.0, (width, height))
        writer.write(display)
        idx += 1

    cap.release()
    if bake_cap is not None:
        bake_cap.release()
    if writer is not None:
        writer.release()

    segments = [
        {**seg, "side": side}
        for seg in segments_from_scores(frame_scores, threshold=conf, gap_fill_ms=SEGMENT_GAP_FILL_MS)
    ]
    side_peak = pick_side_peak(boxes)

    for frame_index, (frame, frame_boxes, timestamp_ms) in frames_to_save.items():
        annotated_frames.append(
            save_annotated_frame(
                frame,
                annotated_root,
                event_id,
                side,
                frame_index,
                timestamp_ms,
                frame_boxes,
            )
        )

    annotated_video: str | None = None
    if out_mp4.exists() and out_mp4.stat().st_size > 0:
        annotated_video = rel_repo_path(REPO_ROOT, out_mp4)

    return {
        "video": str(video_path),
        "annotated_video": annotated_video,
        "duration_ms": duration_ms,
        "frame_count": frame_count,
        "frame_scores": frame_scores,
        "boxes": boxes,
        "segments": segments,
        "peak": side_peak,
        "annotated_frames": annotated_frames,
    }


def make_result(event_id: str, sides: dict[str, Any], conf: float) -> dict:
    all_boxes = [b for side in sides.values() for b in side.get("boxes", [])]
    all_segments = [s for side in sides.values() for s in side.get("segments", [])]
    all_annotated = [f for side in sides.values() for f in side.get("annotated_frames", [])]
    peak = pick_peak_box(all_boxes)
    max_spark = max((float(b["spark_conf"]) for b in all_boxes), default=0.0)

    detected = bool(all_segments)
    return {
        "event_id": event_id,
        "status": "analyzed",
        "model_version": MODEL_VERSION,
        "confidence_threshold": conf,
        "analyzed_at": datetime.now(timezone.utc).isoformat(),
        "error": None,
        "sides": sides,
        "summary": {
            "detected": detected,
            "peak_tier": peak["tier"] if peak else None,
            "peak_tier_conf": float(peak["tier_conf"]) if peak else None,
            "peak_timestamp_ms": int(peak["timestamp_ms"]) if peak else None,
            "peak_side": peak["side"] if peak else None,
            "segment_count": len(all_segments),
            "box_count": len(all_boxes),
            "annotated_frame_count": len(all_annotated),
            "max_spark_conf": max_spark,
        },
    }


def analyze_event(
    event_id: str,
    videos: dict[str, str],
    model: Any,
    conf: float = DEFAULT_CONF,
    annotated_root: Path | None = None,
    annotated_video_root: Path | None = None,
    bake_base_videos: dict[str, str] | None = None,
) -> dict:
    """Score left/right clips for one catalog event; return full detection JSON."""
    root = annotated_root or DEFAULT_ANNOTATED_ROOT
    if not root.is_absolute():
        root = REPO_ROOT / root
    video_root = annotated_video_root or DEFAULT_ANNOTATED_VIDEO_ROOT
    if not video_root.is_absolute():
        video_root = REPO_ROOT / video_root
    clear_annotated_frames(root, event_id)

    sides: dict[str, Any] = {}
    for side in ("left", "right"):
        video = videos.get(side)
        if not video:
            continue
        vp = Path(video)
        if not vp.is_file():
            raise FileNotFoundError(str(vp))
        clear_annotated_video(video_root, event_id, side, "spark")
        bake_base: Path | None = None
        if bake_base_videos:
            raw_base = bake_base_videos.get(side)
            if raw_base:
                candidate = Path(raw_base)
                if not candidate.is_absolute():
                    candidate = REPO_ROOT / candidate
                if candidate.is_file():
                    bake_base = candidate
        sides[side] = analyze_side(
            event_id,
            side,
            vp,
            model,
            conf,
            root,
            video_root,
            bake_base_path=bake_base,
        )
    return make_result(event_id, sides, conf)


def resolve_device(device_arg: str) -> tuple[str, torch.device]:
    device = device_arg
    if device != "cpu" and not torch.cuda.is_available():
        device = "cpu"
    dev = torch.device(f"cuda:{device}" if str(device).isdigit() else device)
    return device, dev


def default_weights_path(weights: Path | None) -> Path:
    if weights is not None:
        return weights
    return SPARK_DUALHEAD_WEIGHTS / WEIGHTS_FILE


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weights", type=Path, default=None, help=f"Default: {SPARK_DUALHEAD_WEIGHTS / WEIGHTS_FILE}")
    parser.add_argument("--conf", type=float, default=DEFAULT_CONF)
    parser.add_argument("--device", default="0")
    parser.add_argument("--annotated-root", type=Path, default=DEFAULT_ANNOTATED_ROOT)
    parser.add_argument("--annotated-video-root", type=Path, default=DEFAULT_ANNOTATED_VIDEO_ROOT)
    args = parser.parse_args()

    weights = default_weights_path(args.weights)
    if not weights.is_file():
        emit({"event": "error", "error": f"weights not found: {weights}"})
        return 1

    device_str, dev = resolve_device(args.device)
    try:
        model = load_model(weights, dev)
    except Exception as exc:  # noqa: BLE001
        emit({"event": "error", "error": str(exc)})
        traceback.print_exc()
        return 1

    print(f"[spark_detect_server] model ready: {weights}", file=sys.stderr, flush=True)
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
            annotated_root = Path(req.get("annotated_root") or args.annotated_root)
            annotated_video_root = Path(req.get("annotated_video_root") or args.annotated_video_root)
            bake_base_videos = req.get("bake_base_videos") or None
            result = analyze_event(
                event_id,
                videos,
                model,
                conf=conf,
                annotated_root=annotated_root,
                annotated_video_root=annotated_video_root,
                bake_base_videos=bake_base_videos,
            )
            result["id"] = req_id
            emit(result)
        except Exception as exc:  # noqa: BLE001
            emit({"id": req_id, "event_id": event_id, "error": str(exc)})
            traceback.print_exc()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())