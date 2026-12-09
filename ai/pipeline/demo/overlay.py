"""Step 5 — draw detector boxes on a clip (MP4 + optional frame dumps)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2

from ai.oacs_taxonomy import CLASS_ID_TO_LABEL
from ai.pipeline.paths import (
    DEMOS_DIR,
    LEGACY_SECTION_INSULATOR_WEIGHTS,
    REPO_ROOT,
    SPARK_TIERS_WEIGHTS,
    TAXONOMY_YOLO_WEIGHTS,
)

MODELS_ROOT = TAXONOMY_YOLO_WEIGHTS
LEGACY_SECTION_INSULATOR = LEGACY_SECTION_INSULATOR_WEIGHTS
SPARK_MULTICLASS = SPARK_TIERS_WEIGHTS / "best.pt"

# BGR for OpenCV
COLORS: dict[str, tuple[int, int, int]] = {
    "normal_spark": (255, 200, 0),
    "spark": (0, 165, 255),
    "excessive_spark": (0, 0, 255),
    "section_insulator": (0, 255, 0),
    "overlap": (255, 0, 255),
    "phase_break_neutral_section": (255, 255, 0),
}

DEFAULT_CLASSES = [
    "normal_spark",
    "spark",
    "excessive_spark",
    "section_insulator",
    "overlap",
    "phase_break_neutral_section",
]


def log(msg: str) -> None:
    print(msg, flush=True)


def resolve_video(event_id: str) -> Path | None:
    eid = event_id.strip()
    candidates = [
        REPO_ROOT / "data" / "curated" / "clips" / "taxonomy_label" / f"{eid}_right.mp4",
        REPO_ROOT / "data" / "curated" / "clips" / "taxonomy_label" / f"{eid}_left.mp4",
    ]
    if eid.isdigit():
        candidates.extend(
            [
                REPO_ROOT / "data" / "Neutral Section" / "2025" / "09" / "22" / f"{eid}_left.mp4",
                REPO_ROOT / "data" / "Neutral Section" / "2025" / "09" / "22" / f"{eid}_right.mp4",
            ]
        )
    for pattern in candidates:
        if pattern.is_file():
            return pattern
    return None


def load_models(
    class_ids: list[str],
    device: str,
    weights_map: dict[str, Path] | None = None,
) -> list[tuple[str, object]]:
    from ultralytics import YOLO

    loaded: list[tuple[str, object]] = []
    for cid in class_ids:
        weights = (weights_map or {}).get(cid) or (MODELS_ROOT / cid / "best.pt")
        if not weights.is_file():
            log(f"skip {cid}: missing {weights}")
            continue
        loaded.append((cid, YOLO(str(weights))))
    return loaded


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--video", type=Path, help="Input MP4")
    p.add_argument("--event-id", type=str, help="e.g. 488094 → curated/clips/taxonomy_label/<id>_right.mp4")
    p.add_argument("--out", type=Path, default=None)
    p.add_argument("--conf", type=float, default=0.25)
    p.add_argument("--device", type=str, default="0")
    p.add_argument("--max-frames", type=int, default=0, help="0 = all frames")
    p.add_argument("--classes", nargs="*", default=DEFAULT_CLASSES)
    p.add_argument(
        "--frames-dir",
        type=Path,
        default=None,
        help="Save annotated JPG per frame with detections (default: ai/models/demos/<stem>_detection_frames/)",
    )
    p.add_argument("--no-extract-frames", action="store_true")
    p.add_argument("--no-video", action="store_true", help="Skip writing overlay MP4")
    p.add_argument(
        "--legacy-section-insulator",
        action="store_true",
        help="Use models/yolo-section-insulator/best.pt only (original 0.926 mAP50 run)",
    )
    p.add_argument(
        "--spark-multiclass",
        action="store_true",
        help="Single YOLO with 3 spark tiers (ai/models/spark-tiers-yolo/best.pt)",
    )
    args = p.parse_args(argv)

    video = args.video
    if args.event_id and not video:
        video = resolve_video(args.event_id.strip())
    if not video or not Path(video).is_file():
        log("error: pass --video or --event-id with existing MP4")
        return 1

    video = Path(video)
    demo_dir = DEMOS_DIR
    legacy = args.legacy_section_insulator
    spark_mc = args.spark_multiclass
    class_ids = args.classes
    weights_map: dict[str, Path] | None = None
    if spark_mc:
        if not SPARK_MULTICLASS.is_file():
            log(f"error: missing {SPARK_MULTICLASS} — train spark multiclass first")
            return 1
        class_ids = ["spark_multiclass"]
        weights_map = {"spark_multiclass": SPARK_MULTICLASS}
        tag = "spark_multiclass"
    elif legacy:
        class_ids = ["section_insulator"]
        weights_map = {"section_insulator": LEGACY_SECTION_INSULATOR}
        if not LEGACY_SECTION_INSULATOR.is_file():
            log(f"error: missing {LEGACY_SECTION_INSULATOR}")
            return 1

    if not spark_mc:
        tag = "legacy_section_insulator" if legacy else "taxonomy_yolo"
    out = args.out or (demo_dir / f"{video.stem}_{tag}_overlay.mp4")
    out.parent.mkdir(parents=True, exist_ok=True)
    extract_frames = not args.no_extract_frames
    frames_dir = args.frames_dir or (demo_dir / f"{video.stem}_{tag}_frames")
    manifest_f = None
    if extract_frames:
        frames_dir.mkdir(parents=True, exist_ok=True)
        manifest_f = (frames_dir / "manifest.jsonl").open("w", encoding="utf-8")

    models = load_models(class_ids, args.device, weights_map)
    if not models:
        log("error: no weights under ai/models/taxonomy-yolo/")
        return 1

    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        log(f"error: cannot open {video}")
        return 1

    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    writer = None
    if not args.no_video:
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        writer = cv2.VideoWriter(str(out), fourcc, fps, (w, h))

    frame_i = 0
    total_boxes = 0
    frames_saved = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        frame_i += 1
        if args.max_frames and frame_i > args.max_frames:
            break

        frame_boxes: list[dict] = []
        id_to_name = {
            0: "Normal spark",
            1: "Spark",
            2: "Excessive spark",
        }
        id_to_color = {
            0: COLORS["normal_spark"],
            1: COLORS["spark"],
            2: COLORS["excessive_spark"],
        }
        for cid, model in models:
            results = model.predict(
                frame,
                conf=args.conf,
                device=args.device,
                verbose=False,
                imgsz=640,
            )
            if not results or results[0].boxes is None:
                continue
            for box in results[0].boxes:
                x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
                conf = float(box.conf[0])
                if cid == "spark_multiclass":
                    cls_i = int(box.cls[0])
                    label = id_to_name.get(cls_i, f"class_{cls_i}")
                    color = id_to_color.get(cls_i, (200, 200, 200))
                else:
                    label = CLASS_ID_TO_LABEL.get(cid, cid)
                    color = COLORS.get(cid, (200, 200, 200))
                frame_boxes.append(
                    {
                        "class_id": cid,
                        "label": label,
                        "conf": round(conf, 4),
                        "xyxy": [x1, y1, x2, y2],
                    }
                )
                cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
                tag = f"{label} {conf:.2f}"
                (tw, _), _ = cv2.getTextSize(tag, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)
                cv2.rectangle(
                    frame,
                    (x1, max(0, y1 - 24)),
                    (x1 + tw + 4, max(16, y1 - 4)),
                    (0, 0, 0),
                    -1,
                )
                cv2.putText(
                    frame,
                    tag,
                    (x1 + 2, max(16, y1 - 8)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    color,
                    2,
                    cv2.LINE_AA,
                )
                total_boxes += 1

        cv2.putText(
            frame,
            f"frame {frame_i}",
            (8, h - 12),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (255, 255, 255),
            1,
            cv2.LINE_AA,
        )
        if writer is not None:
            writer.write(frame)
        if frame_boxes:
            log(
                f"frame {frame_i}: "
                + " | ".join(f"{d['label']} conf={d['conf']:.3f}" for d in frame_boxes)
            )
        if frame_boxes and manifest_f is not None:
            stem = f"f{frame_i:05d}"
            jpg = frames_dir / f"{stem}.jpg"
            cv2.imwrite(str(jpg), frame)
            frames_saved += 1
            manifest_f.write(
                json.dumps(
                    {
                        "frame": frame_i,
                        "image": jpg.relative_to(REPO_ROOT).as_posix(),
                        "time_s": (frame_i - 1) / fps,
                        "detections": frame_boxes,
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )

    cap.release()
    if writer is not None:
        writer.release()
    if manifest_f is not None:
        manifest_f.close()
    if not args.no_video:
        log(f"wrote {out} ({frame_i} frames, {total_boxes} box draws, conf>={args.conf})")
    if frames_saved:
        log(f"extracted {frames_saved} frames -> {frames_dir} (manifest.jsonl)")
    return 0

