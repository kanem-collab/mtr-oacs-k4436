"""Step 5 — draw detector boxes on a clip (MP4 + optional frame dumps)."""

from __future__ import annotations

import argparse
import json
import re
import shutil
from pathlib import Path

import cv2

from ai.oacs_taxonomy import CLASS_ID_TO_LABEL
from ai.pipeline.demo.bundles import (
    YOLO_V1,
    YOLO_V1_PIPELINE,
    YOLO_V2_1,
    YOLO_V2_1_PIPELINE,
    demo_model_dir_name,
    resolve_demo_bundle_id,
)
from ai.pipeline.paths import (
    DEMOS_DIR,
    LEGACY_SECTION_INSULATOR_WEIGHTS,
    OHL_STRUCTURE_WEIGHTS,
    REPO_ROOT,
    SPARK_DUALHEAD_WEIGHTS,
    SPARK_TIERS_WEIGHTS,
    TAXONOMY_YOLO_WEIGHTS,
)

MODELS_ROOT = TAXONOMY_YOLO_WEIGHTS
LEGACY_SECTION_INSULATOR = LEGACY_SECTION_INSULATOR_WEIGHTS
SPARK_MULTICLASS = SPARK_TIERS_WEIGHTS / "best.pt"
SPARK_DUALHEAD_CKPT = SPARK_DUALHEAD_WEIGHTS / "dualhead.pt"
OHL_STRUCTURE = OHL_STRUCTURE_WEIGHTS / "best.pt"

# BGR for OpenCV
COLORS: dict[str, tuple[int, int, int]] = {
    "normal_spark": (255, 200, 0),
    "spark": (0, 165, 255),
    "excessive_spark": (0, 0, 255),
    "section_insulator": (0, 255, 0),
    "overlap": (255, 0, 255),
    "phase_break_neutral_section": (255, 255, 0),
}

SPARK_MC_ID_TO_NAME = {
    0: "Normal spark",
    1: "Spark",
    2: "Excessive spark",
}
SPARK_MC_ID_TO_COLOR = {
    0: COLORS["normal_spark"],
    1: COLORS["spark"],
    2: COLORS["excessive_spark"],
}
# Dual-head tier strings (stage 2) → same BGR colors as multiclass spark tiers.
TIER_NAME_TO_COLOR_KEY = {
    "Normal spark": "normal_spark",
    "Spark": "spark",
    "Excessive spark": "excessive_spark",
}
OHL_ID_TO_NAME = {
    0: "Section insulator",
    1: "Phase break (neutral section)",
}
DEFAULT_SPARK_CONF = 0.45
DEFAULT_DETECTOR_CONF = 0.5

OHL_ID_TO_COLOR = {
    0: COLORS["section_insulator"],
    1: COLORS["phase_break_neutral_section"],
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


def min_conf_for_model(model_id: str, spark_conf: float, detector_conf: float) -> float:
    if model_id == "spark_multiclass":
        return spark_conf
    return detector_conf


_SAMPLE_DIR_RE = re.compile(r"^SAMPLE_(\d+)_")


def model_demo_root(demo_dir: Path, bundle_id: str) -> Path:
    return demo_dir / demo_model_dir_name(bundle_id)


def allocate_sample_dir(model_root: Path, video_stem: str, sample_index: int | None) -> Path:
    """ai/models/demos/model_<bundle_id>/SAMPLE_<n>_<video_stem>/"""
    model_root.mkdir(parents=True, exist_ok=True)
    if sample_index is not None:
        return model_root / f"SAMPLE_{sample_index}_{video_stem}"
    max_n = 0
    for child in model_root.iterdir():
        if not child.is_dir():
            continue
        m = _SAMPLE_DIR_RE.match(child.name)
        if m:
            max_n = max(max_n, int(m.group(1)))
    n = max_n + 1
    while (model_root / f"SAMPLE_{n}_{video_stem}").exists():
        n += 1
    return model_root / f"SAMPLE_{n}_{video_stem}"


def write_sample_meta(
    sample_dir: Path,
    *,
    bundle_id: str,
    source_video: Path,
    spark_conf: float,
    detector_conf: float,
    active_heads: list[str],
    weights_map: dict[str, Path] | None,
) -> None:
    rel_video = (
        source_video.relative_to(REPO_ROOT).as_posix()
        if source_video.is_relative_to(REPO_ROOT)
        else str(source_video)
    )
    meta: dict = {
        "demo_bundle": demo_model_dir_name(bundle_id),
        "bundle_id": bundle_id,
        "source_video": rel_video,
        "spark_conf": spark_conf,
        "detector_conf": detector_conf,
        "active_heads": active_heads,
    }
    if bundle_id == YOLO_V1:
        meta["pipeline"] = YOLO_V1_PIPELINE
    if bundle_id == YOLO_V2_1:
        meta["pipeline"] = YOLO_V2_1_PIPELINE
    if weights_map:
        meta["weights"] = {
            k: v.relative_to(REPO_ROOT).as_posix() if v.is_relative_to(REPO_ROOT) else str(v)
            for k, v in weights_map.items()
        }
    (sample_dir / "meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--video", type=Path, help="Input MP4")
    p.add_argument("--event-id", type=str, help="e.g. 488094 → curated/clips/taxonomy_label/<id>_right.mp4")
    p.add_argument("--out", type=Path, default=None)
    p.add_argument(
        "--conf",
        type=float,
        default=DEFAULT_DETECTOR_CONF,
        help="Minimum confidence for OHL, legacy SI, and per-class taxonomy heads (default 0.5)",
    )
    p.add_argument(
        "--spark-conf",
        type=float,
        default=DEFAULT_SPARK_CONF,
        help="Minimum confidence for spark tiers / spark_multiclass (default 0.45)",
    )
    p.add_argument("--device", type=str, default="0")
    p.add_argument("--max-frames", type=int, default=0, help="0 = all frames")
    p.add_argument("--classes", nargs="*", default=DEFAULT_CLASSES)
    p.add_argument(
        "--frames-dir",
        type=Path,
        default=None,
        help="Override frame dump dir (default: .../SAMPLE_n_<stem>/frames/)",
    )
    p.add_argument(
        "--sample-index",
        type=int,
        default=None,
        help="SAMPLE_<n>_<video_stem> under model_<bundle>/ (default: next free index)",
    )
    p.add_argument("--no-extract-frames", action="store_true")
    p.add_argument("--no-video", action="store_true", help="Skip writing overlay MP4")
    p.add_argument(
        "--force",
        action="store_true",
        help="Rewrite an existing SAMPLE_<n> directory (default: refuse if non-empty)",
    )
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
    p.add_argument(
        "--spark-dualhead",
        action="store_true",
        help=(
            "Dual-head spark model (stage 1 spark detect + stage 2 tier, "
            "ai/models/spark-dualhead-yolo/dualhead.pt)"
        ),
    )
    p.add_argument(
        "--ohl-structure",
        action="store_true",
        help=(
            "2-class OHL equipment model (Section insulator + neutral section, "
            "ai/models/ohl-structure-yolo/best.pt)"
        ),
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
    spark_dh = args.spark_dualhead
    ohl = args.ohl_structure

    if spark_mc and spark_dh:
        log("error: --spark-multiclass and --spark-dualhead are mutually exclusive")
        return 1

    if legacy and (spark_mc or spark_dh or ohl):
        log(
            "error: --legacy-section-insulator cannot be combined with "
            "--spark-multiclass, --spark-dualhead, or --ohl-structure"
        )
        return 1

    class_ids: list[str]
    weights_map: dict[str, Path] | None = None
    spark_dualhead_model = None

    if spark_dh or spark_mc or ohl:
        weights_map = {}
        class_ids = []
        if spark_dh:
            if not SPARK_DUALHEAD_CKPT.is_file():
                log(f"error: missing {SPARK_DUALHEAD_CKPT} — train spark-dualhead first")
                return 1
            weights_map["spark_dualhead"] = SPARK_DUALHEAD_CKPT
            import torch

            from ai.pipeline.train.spark_dualhead import load_model

            dev = torch.device(f"cuda:{args.device}" if args.device.isdigit() else args.device)
            log(f"loading spark dual-head from {SPARK_DUALHEAD_CKPT}")
            spark_dualhead_model = load_model(SPARK_DUALHEAD_CKPT, dev)
        if spark_mc:
            if not SPARK_MULTICLASS.is_file():
                log(f"error: missing {SPARK_MULTICLASS} — train spark multiclass first")
                return 1
            class_ids.append("spark_multiclass")
            weights_map["spark_multiclass"] = SPARK_MULTICLASS
        if ohl:
            if not OHL_STRUCTURE.is_file():
                log(f"error: missing {OHL_STRUCTURE} — train ohl structure first")
                return 1
            class_ids.append("ohl_structure")
            weights_map["ohl_structure"] = OHL_STRUCTURE
    elif legacy:
        class_ids = ["section_insulator"]
        weights_map = {"section_insulator": LEGACY_SECTION_INSULATOR}
        if not LEGACY_SECTION_INSULATOR.is_file():
            log(f"error: missing {LEGACY_SECTION_INSULATOR}")
            return 1
    else:
        class_ids = list(args.classes)

    bundle_id = resolve_demo_bundle_id(
        spark_multiclass=spark_mc,
        spark_dualhead=spark_dh,
        ohl_structure=ohl,
        legacy_section_insulator=legacy,
    )
    sample_dir = allocate_sample_dir(
        model_demo_root(demo_dir, bundle_id),
        video.stem,
        args.sample_index,
    )
    if args.sample_index is not None and sample_dir.exists() and any(sample_dir.iterdir()):
        if not args.force:
            log(f"error: sample dir already exists and is non-empty: {sample_dir}")
            return 1
        shutil.rmtree(sample_dir)
    sample_dir.mkdir(parents=True, exist_ok=True)
    write_sample_meta(
        sample_dir,
        bundle_id=bundle_id,
        source_video=video,
        spark_conf=args.spark_conf,
        detector_conf=args.conf,
        active_heads=(
            (["spark_dualhead"] if spark_dh else [])
            + class_ids
        ),
        weights_map=weights_map,
    )

    out = args.out or (sample_dir / f"{video.stem}_overlay.mp4")
    out.parent.mkdir(parents=True, exist_ok=True)
    extract_frames = not args.no_extract_frames
    frames_dir = args.frames_dir or (sample_dir / "frames")
    manifest_f = None
    if extract_frames:
        if frames_dir.exists():
            shutil.rmtree(frames_dir)
        frames_dir.mkdir(parents=True, exist_ok=True)
        manifest_f = (frames_dir / "manifest.jsonl").open("w", encoding="utf-8")

    models = load_models(class_ids, args.device, weights_map)
    if not models and spark_dualhead_model is None:
        log("error: no weights under ai/models/taxonomy-yolo/")
        return 1

    predict_frame_fn = None
    if spark_dualhead_model is not None:
        from ai.pipeline.train.spark_dualhead import predict_frame as predict_frame_fn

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

        if predict_frame_fn is not None:
            dh_hits = predict_frame_fn(spark_dualhead_model, frame, conf=args.spark_conf)
            for hit in dh_hits:
                x1, y1, x2, y2 = map(int, hit["box_xyxy"])
                tier_label = hit["tier"]
                spark_conf = hit["spark_conf"]
                tier_conf = hit["tier_conf"]
                color_key = TIER_NAME_TO_COLOR_KEY.get(tier_label, "spark")
                color = COLORS.get(color_key, (200, 200, 200))
                caption = f"Base spark - {spark_conf:.2f}, {tier_label} {tier_conf:.2f}"
                frame_boxes.append(
                    {
                        "class_id": "spark_dualhead",
                        "label": tier_label,
                        "spark_conf": round(spark_conf, 4),
                        "tier_conf": round(tier_conf, 4),
                        "conf": round(spark_conf, 4),
                        "xyxy": [x1, y1, x2, y2],
                    }
                )
                cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
                (tw, _), _ = cv2.getTextSize(caption, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 2)
                cv2.rectangle(
                    frame,
                    (x1, max(0, y1 - 24)),
                    (x1 + tw + 4, max(16, y1 - 4)),
                    (0, 0, 0),
                    -1,
                )
                cv2.putText(
                    frame,
                    caption,
                    (x1 + 2, max(16, y1 - 8)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.55,
                    color,
                    2,
                    cv2.LINE_AA,
                )
                total_boxes += 1

        for cid, model in models:
            min_conf = min_conf_for_model(cid, args.spark_conf, args.conf)
            results = model.predict(
                frame,
                conf=min_conf,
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
                    label = SPARK_MC_ID_TO_NAME.get(cls_i, f"class_{cls_i}")
                    color = SPARK_MC_ID_TO_COLOR.get(cls_i, (200, 200, 200))
                elif cid == "ohl_structure":
                    cls_i = int(box.cls[0])
                    label = OHL_ID_TO_NAME.get(cls_i, f"class_{cls_i}")
                    color = OHL_ID_TO_COLOR.get(cls_i, (200, 200, 200))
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
                box_caption = f"{label} {conf:.2f}"
                (tw, _), _ = cv2.getTextSize(box_caption, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)
                cv2.rectangle(
                    frame,
                    (x1, max(0, y1 - 24)),
                    (x1 + tw + 4, max(16, y1 - 4)),
                    (0, 0, 0),
                    -1,
                )
                cv2.putText(
                    frame,
                    box_caption,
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
            parts: list[str] = []
            for d in frame_boxes:
                if d["class_id"] == "spark_dualhead":
                    parts.append(
                        f"Base spark - {d['spark_conf']:.2f}, {d['label']} {d['tier_conf']:.2f}"
                    )
                else:
                    parts.append(f"{d['label']} conf={d['conf']:.3f}")
            log(f"frame {frame_i}: " + " | ".join(parts))
        if frame_boxes and manifest_f is not None:
            stem = f"f{frame_i:05d}"
            jpg = frames_dir / f"{stem}.jpg"
            cv2.imwrite(str(jpg), frame)
            frames_saved += 1
            img_ref = (
                jpg.relative_to(REPO_ROOT).as_posix()
                if jpg.is_relative_to(REPO_ROOT)
                else str(jpg)
            )
            manifest_f.write(
                json.dumps(
                    {
                        "frame": frame_i,
                        "image": img_ref,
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
        conf_note = f"spark>={args.spark_conf}, other>={args.conf}"
        log(f"wrote {out} ({frame_i} frames, {total_boxes} box draws, {conf_note})")
    if frames_saved:
        log(f"extracted {frames_saved} frames -> {frames_dir} (manifest.jsonl)")
    log(f"sample: {sample_dir.relative_to(REPO_ROOT)}")
    return 0

