#!/usr/bin/env python3
"""Run OHL inference on a video folder and export CSV rows plus proof screenshots."""

from __future__ import annotations

import argparse
import csv
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INPUT = REPO_ROOT / "data" / "test_data"
DEFAULT_OUT = REPO_ROOT / "data" / "curated" / "exports" / "test_data_ohl_results"
DEFAULT_PYTHON = REPO_ROOT / ".venv-yolo" / "bin" / "python"
DEFAULT_WORKER = REPO_ROOT / "scripts" / "ohl_detect_server.py"
DEFAULT_SECTION_WEIGHTS = REPO_ROOT / "models" / "yolo-section-insulator" / "best.pt"
DEFAULT_NEUTRAL_WEIGHTS = REPO_ROOT / "models" / "yolo-neutral-section-crop" / "best.pt"
VIDEO_EXTS = {".mp4", ".mov", ".avi", ".mkv"}


def log(message: str) -> None:
    print(message, flush=True)


def hhmmss(ms: int) -> str:
    total_ms = max(0, int(ms))
    hours, rem = divmod(total_ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    seconds, millis = divmod(rem, 1_000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}.{millis:03d}"


def event_id_for(video: Path) -> str:
    stem = video.stem
    for suffix in ("_left", "_right", "L", "R"):
        if stem.endswith(suffix):
            return stem[: -len(suffix)] or stem
    return stem


def side_for(video: Path) -> str:
    stem = video.stem.lower()
    if stem.endswith("_right") or stem.endswith("r"):
        return "right"
    return "left"


def predicted_class(class_name: str) -> str:
    if class_name == "section insulator":
        return "SI"
    if class_name == "neutral section":
        return "Phase Break"
    return class_name


def iter_videos(root: Path) -> list[Path]:
    return sorted(p for p in root.rglob("*") if p.is_file() and p.suffix.lower() in VIDEO_EXTS)


def start_worker(args: argparse.Namespace) -> subprocess.Popen[str]:
    cmd = [
        str(args.python),
        str(args.worker),
        "--weights",
        str(args.section_weights),
        "--neutral-weights",
        str(args.neutral_weights),
        "--conf",
        str(args.conf),
        "--neutral-conf",
        str(args.neutral_conf),
        "--target-fps",
        str(args.target_fps),
        "--device",
        args.device,
        "--annotated-root",
        str(args.screenshots_dir),
    ]
    proc = subprocess.Popen(
        cmd,
        cwd=REPO_ROOT,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=sys.stderr,
        text=True,
        bufsize=1,
    )
    assert proc.stdout is not None
    for line in proc.stdout:
        msg = json.loads(line)
        if msg.get("event") == "ready":
            return proc
        if msg.get("event") == "error":
            raise RuntimeError(msg.get("error", "worker failed to start"))
    raise RuntimeError("worker exited before ready")


def worker_request(proc: subprocess.Popen[str], req: dict[str, Any]) -> dict[str, Any]:
    assert proc.stdin is not None
    assert proc.stdout is not None
    proc.stdin.write(json.dumps(req) + "\n")
    proc.stdin.flush()
    for line in proc.stdout:
        msg = json.loads(line)
        if msg.get("id") == req["id"]:
            if msg.get("error"):
                raise RuntimeError(str(msg["error"]))
            return msg
    raise RuntimeError("worker exited before response")


def segment_for(box: dict[str, Any], segments: list[dict[str, Any]]) -> dict[str, Any] | None:
    ts = int(box["timestamp_ms"])
    class_name = box["class_name"]
    candidates = [
        seg
        for seg in segments
        if seg.get("class_name") == class_name
        and int(seg.get("start_ms", 0)) <= ts <= int(seg.get("end_ms", 0))
    ]
    if not candidates:
        return None
    return min(candidates, key=lambda seg: int(seg["end_ms"]) - int(seg["start_ms"]))


def frame_lookup(frames: list[dict[str, Any]]) -> dict[tuple[int, int], str]:
    lookup: dict[tuple[int, int], str] = {}
    for frame in frames:
        key = (int(frame["frame_index"]), int(frame["timestamp_ms"]))
        lookup[key] = str(frame.get("image_path", ""))
    return lookup


def rows_for_video(video: Path, result: dict[str, Any]) -> list[dict[str, str]]:
    side = side_for(video)
    side_result = result.get("sides", {}).get(side) or {}
    segments = side_result.get("segments") or []
    screenshots = frame_lookup(side_result.get("annotated_frames") or [])
    boxes = [
        *(side_result.get("boxes") or []),
        *(side_result.get("neutral_boxes") or []),
    ]
    rows: list[dict[str, str]] = []
    for box in sorted(boxes, key=lambda b: (int(b["timestamp_ms"]), b["class_name"], float(b["confidence"]))):
        seg = segment_for(box, segments)
        start_ms = int(seg["start_ms"]) if seg else int(box["timestamp_ms"])
        end_ms = int(seg["end_ms"]) if seg else int(box["timestamp_ms"])
        duration_s = max(0.0, (end_ms - start_ms) / 1000.0)
        frame_index = int(box["frame_index"])
        timestamp_ms = int(box["timestamp_ms"])
        coords = ",".join(f"{float(v):.2f}" for v in box["xyxy_px"])
        rows.append(
            {
                "Video File Name": video.name,
                "Inference Start Time": hhmmss(start_ms),
                "Inference End Time": hhmmss(end_ms),
                "Inference Duration (s)": f"{duration_s:.3f}",
                "Timestamp (frame/time)": f"{hhmmss(timestamp_ms)} / frame {frame_index}",
                "Predicted Class": predicted_class(str(box["class_name"])),
                "Confidence Score": f"{float(box['confidence']):.4f}",
                "Bounding Box / Coordinates": f"[{coords}]",
                "Screenshot File": screenshots.get((frame_index, timestamp_ms), ""),
            }
        )
    return rows


def write_csv(rows: list[dict[str, str]], out_csv: Path) -> None:
    headers = [
        "Video File Name",
        "Inference Start Time",
        "Inference End Time",
        "Inference Duration (s)",
        "Timestamp (frame/time)",
        "Predicted Class",
        "Confidence Score",
        "Bounding Box / Coordinates",
        "Screenshot File",
    ]
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    with out_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=headers)
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--python", type=Path, default=DEFAULT_PYTHON)
    parser.add_argument("--worker", type=Path, default=DEFAULT_WORKER)
    parser.add_argument("--section-weights", type=Path, default=DEFAULT_SECTION_WEIGHTS)
    parser.add_argument("--neutral-weights", type=Path, default=DEFAULT_NEUTRAL_WEIGHTS)
    parser.add_argument("--conf", type=float, default=0.35)
    parser.add_argument("--neutral-conf", type=float, default=0.35)
    parser.add_argument("--target-fps", type=float, default=12.0)
    parser.add_argument("--device", default="0")
    parser.add_argument("--keep-existing", action="store_true")
    args = parser.parse_args()

    args.input = args.input.resolve()
    args.out = args.out.resolve()
    args.screenshots_dir = args.out / "screenshots"
    out_csv = args.out / "test_data_ohl_results.csv"
    out_jsonl = args.out / "test_data_ohl_results.jsonl"
    out_zip = args.out.with_suffix(".zip")

    if not args.input.is_dir():
        log(f"error: input directory not found: {args.input}")
        return 1
    videos = iter_videos(args.input)
    if not videos:
        log(f"error: no videos found under {args.input}")
        return 1

    if args.out.exists() and not args.keep_existing:
        shutil.rmtree(args.out)
    args.screenshots_dir.mkdir(parents=True, exist_ok=True)

    rows: list[dict[str, str]] = []
    proc = start_worker(args)
    try:
        with out_jsonl.open("w", encoding="utf-8") as jf:
            for i, video in enumerate(videos, start=1):
                event_id = event_id_for(video)
                side = side_for(video)
                log(f"[{i}/{len(videos)}] {video.name}")
                result = worker_request(
                    proc,
                    {
                        "id": i,
                        "event_id": f"test_data_{event_id}_{side}",
                        "videos": {side: str(video)},
                        "conf": args.conf,
                        "neutral_conf": args.neutral_conf,
                        "annotated_root": str(args.screenshots_dir),
                    },
                )
                jf.write(json.dumps(result) + "\n")
                rows.extend(rows_for_video(video, result))
    finally:
        if proc.stdin is not None:
            proc.stdin.write(json.dumps({"event": "shutdown"}) + "\n")
            proc.stdin.flush()
        proc.wait(timeout=10)

    write_csv(rows, out_csv)
    shutil.make_archive(str(args.out), "zip", root_dir=args.out)
    log(f"\nCSV: {out_csv}")
    log(f"Screenshots: {args.screenshots_dir}")
    log(f"Raw JSONL: {out_jsonl}")
    log(f"Bundle: {out_zip}")
    log(f"Rows: {len(rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
