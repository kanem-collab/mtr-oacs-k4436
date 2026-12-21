#!/usr/bin/env python3
"""Run OHL + spark detection on the five model_yolo_v2.1 queue clips; persist to labels JSONL."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import torch
from ultralytics import YOLO

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "ai" / "scripts"))

from ohl_detect_server import (  # noqa: E402
    DEFAULT_ANNOTATED_ROOT,
    DEFAULT_ANNOTATED_VIDEO_ROOT,
    analyze_video,
    clear_annotated_frames,
    clear_annotated_video,
    make_result as make_equipment_result,
)
from spark_detect_server import (  # noqa: E402
    DEFAULT_CONF as SPARK_DEFAULT_CONF,
    analyze_event as analyze_spark_event,
    default_weights_path,
    load_model,
    resolve_device,
)

EQUIP_CONF = 0.50
EQUIP_NEUTRAL_CONF = 0.50

SECTION_WEIGHTS = REPO_ROOT / "models" / "yolo-section-insulator" / "best.pt"
NEUTRAL_WEIGHTS = REPO_ROOT / "models" / "yolo-neutral-section-crop" / "best.pt"
SPARK_JSONL = REPO_ROOT / "data" / "curated" / "labels" / "spark_predictions.jsonl"
EQUIP_JSONL = REPO_ROOT / "data" / "curated" / "labels" / "equipment_detections.jsonl"
CLIP_DIR = REPO_ROOT / "data" / "curated" / "clips" / "taxonomy_label"

# Matches demo/app/server/demoCatalog.ts DEMO_V21_SAMPLES
QUEUE_EVENTS: list[str] = ["487333", "488094", "483376", "486857", "485688"]


def taxonomy_videos(event_id: str) -> dict[str, str]:
    videos: dict[str, str] = {}
    for side in ("left", "right"):
        path = CLIP_DIR / f"{event_id}_{side}.mp4"
        if path.is_file() and path.stat().st_size > 0:
            videos[side] = str(path)
    return videos


def analyze_equipment(event_id: str, videos: dict[str, str], model, neutral_model, device: str) -> dict:
    annotated_root = DEFAULT_ANNOTATED_ROOT
    annotated_video_root = DEFAULT_ANNOTATED_VIDEO_ROOT
    clear_annotated_frames(annotated_root, event_id)
    sides: dict = {}
    for side in ("left", "right"):
        video = videos.get(side)
        if not video:
            continue
        clear_annotated_video(annotated_video_root, event_id, side, "equipment")
        sides[side] = analyze_video(
            event_id,
            model,
            neutral_model,
            side,
            Path(video),
            conf=0.35,
            neutral_conf=0.35,
            target_fps=12.0,
            device=device,
            annotated_root=annotated_root,
            annotated_video_root=annotated_video_root,
        )
    return make_equipment_result(event_id, sides, 0.35, 0.35)


def upsert_jsonl(path: Path, event_id: str, record: dict) -> None:
    rows: list[dict] = []
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if str(row.get("event_id")) == event_id:
                continue
            rows.append(row)
    rows.append(record)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")


def main() -> int:
    if not SECTION_WEIGHTS.is_file() or not NEUTRAL_WEIGHTS.is_file():
        print("missing YOLO weights under models/", file=sys.stderr)
        return 1

    device = "0" if torch.cuda.is_available() else "cpu"
    model = YOLO(str(SECTION_WEIGHTS))
    neutral_model = YOLO(str(NEUTRAL_WEIGHTS))
    _, dev = resolve_device(device)
    spark_model = load_model(default_weights_path(None), dev)

    rc = 0
    for i, event_id in enumerate(QUEUE_EVENTS, 1):
        videos = taxonomy_videos(event_id)
        if not videos:
            print(f"[{i}/5] {event_id} skip — no taxonomy MP4", flush=True)
            rc = 1
            continue
        print(f"[{i}/5] {event_id} equipment ({list(videos)})…", flush=True)
        eq = analyze_equipment(event_id, videos, model, neutral_model, device)
        eq["event_id"] = event_id
        upsert_jsonl(EQUIP_JSONL, event_id, eq)

        bake_base: dict[str, str] = {}
        for side in ("left", "right"):
            rel = (eq.get("sides") or {}).get(side, {}).get("annotated_video")
            if rel:
                bake_base[side] = str(REPO_ROOT / rel)

        print(f"[{i}/5] {event_id} spark…", flush=True)
        sp = analyze_spark_event(
            event_id,
            videos,
            spark_model,
            bake_base_videos=bake_base or None,
        )
        sp["event_id"] = event_id
        upsert_jsonl(SPARK_JSONL, event_id, sp)
        print(f"[{i}/5] {event_id} done", flush=True)

    print("wrote", EQUIP_JSONL, SPARK_JSONL)
    print("restart OACS or: cd backend && uv run oacs demo sync-queue")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())