#!/usr/bin/env python3
"""Evaluate a fine-tuned ViViT checkpoint on the held-out test split."""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

import torch

REPO_ROOT = Path(__file__).resolve().parents[1]
VIVIT_DIR = REPO_ROOT / "data" / "curated" / "vivit"
sys.path.insert(0, str(Path(__file__).resolve().parent))

from vivit_labels import DEFAULT_NUM_FRAMES, DEMO_CLASSES, ID2LABEL, LABEL2ID  # noqa: E402
from vivit_video import read_video_frames  # noqa: E402


def log(msg: str) -> None:
    print(msg, flush=True)


def load_settings(manifest_path: Path, model_dir: Path) -> dict:
    trim_start, trim_end, num_frames = 1.0, 1.0, DEFAULT_NUM_FRAMES
    auto_crop_side = False
    if manifest_path.exists():
        m = json.loads(manifest_path.read_text(encoding="utf-8"))
        trim_start = m.get("trim_start_s", trim_start)
        trim_end = m.get("trim_end_s", trim_end)
        num_frames = m.get("num_frames", num_frames)
    meta_path = model_dir / "training_meta.json"
    if meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        trim_start = meta.get("trim_start_s", trim_start)
        trim_end = meta.get("trim_end_s", trim_end)
        num_frames = meta.get("num_frames", num_frames)
        auto_crop_side = meta.get("auto_crop_side", False)
    else:
        auto_crop_side = False
    return {
        "trim_start": trim_start,
        "trim_end": trim_end,
        "num_frames": num_frames,
        "auto_crop_side": auto_crop_side,
    }


def main() -> int:
    from transformers import VivitForVideoClassification, VivitImageProcessor

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--model-dir",
        type=Path,
        default=REPO_ROOT / "models" / "vivit-ohl-v1-4",
    )
    p.add_argument("--test-jsonl", type=Path, default=VIVIT_DIR / "test.jsonl")
    p.add_argument("--manifest", type=Path, default=VIVIT_DIR / "manifest.json")
    p.add_argument("--trim-start", type=float, default=None)
    p.add_argument("--trim-end", type=float, default=None)
    p.add_argument("--num-frames", type=int, default=None)
    p.add_argument("--progress-every", type=int, default=25)
    p.add_argument("--output", type=Path, default=None, help="Optional JSON report path.")
    p.add_argument("--auto-crop-side", action="store_true")
    p.add_argument("--no-auto-crop-side", action="store_true")
    p.add_argument("--side-model-dir", type=Path, default=REPO_ROOT / "models" / "vivit-side-v1")
    args = p.parse_args()

    if not args.test_jsonl.exists():
        log(f"error: {args.test_jsonl} not found — run build_vivit_manifest.py first")
        return 2
    if not args.model_dir.exists():
        log(f"error: model not found: {args.model_dir}")
        return 2

    settings = load_settings(args.manifest, args.model_dir)
    trim_start = args.trim_start if args.trim_start is not None else settings["trim_start"]
    trim_end = args.trim_end if args.trim_end is not None else settings["trim_end"]
    num_frames = args.num_frames if args.num_frames is not None else settings["num_frames"]
    if args.no_auto_crop_side:
        auto_crop_side = False
    elif args.auto_crop_side:
        auto_crop_side = True
    else:
        auto_crop_side = settings["auto_crop_side"]

    rows = [
        json.loads(line)
        for line in args.test_jsonl.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    log(f"[vivit-eval] model={args.model_dir}")
    log(f"[vivit-eval] test clips={len(rows)} trim={trim_start}s..{trim_end}s frames={num_frames} auto_crop={auto_crop_side}")

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    processor = VivitImageProcessor.from_pretrained(args.model_dir)
    model = VivitForVideoClassification.from_pretrained(args.model_dir).to(device)
    model.eval()

    side_model, side_device = None, None
    if auto_crop_side:
        from vivit_side import load_side_model

        side_model, _meta, side_device = load_side_model(args.side_model_dir)

    y_true: list[int] = []
    y_pred: list[int] = []
    errors: list[dict] = []
    t0 = time.time()

    for i, row in enumerate(rows, start=1):
        video_path = REPO_ROOT / row["video"]
        true_id = row["label_id"]
        try:
            if auto_crop_side:
                from vivit_side import frames_with_auto_crop

                frames, _side, _src = frames_with_auto_crop(
                    video_path,
                    num_frames=num_frames,
                    trim_start_s=trim_start,
                    trim_end_s=trim_end,
                    side_model=side_model,
                    side_device=side_device,
                )
            else:
                frames = read_video_frames(
                    video_path,
                    num_frames=num_frames,
                    trim_start_s=trim_start,
                    trim_end_s=trim_end,
                )
            inputs = processor(list(frames), return_tensors="pt")
            pixel_values = inputs["pixel_values"].to(device)
            with torch.no_grad():
                logits = model(pixel_values=pixel_values, interpolate_pos_encoding=True).logits
                pred_id = int(logits.argmax(dim=-1).item())
        except Exception as exc:  # noqa: BLE001
            log(f"[vivit-eval]   skip {row['event_id']}: {exc}")
            continue

        y_true.append(true_id)
        y_pred.append(pred_id)
        if pred_id != true_id:
            errors.append(
                {
                    "event_id": row["event_id"],
                    "true": ID2LABEL[true_id],
                    "pred": ID2LABEL[pred_id],
                    "video": row["video"],
                }
            )

        if args.progress_every > 0 and (i % args.progress_every == 0 or i == len(rows)):
            acc = sum(t == p for t, p in zip(y_true, y_pred)) / max(len(y_true), 1)
            log(f"[vivit-eval] {i}/{len(rows)} running_acc={acc:.3f}")

    n = len(y_true)
    correct = sum(t == p for t, p in zip(y_true, y_pred))
    accuracy = correct / n if n else 0.0

    # Confusion matrix + per-class metrics
    n_cls = len(DEMO_CLASSES)
    cm = [[0] * n_cls for _ in range(n_cls)]
    for t, p in zip(y_true, y_pred):
        cm[t][p] += 1

    per_class: dict[str, dict] = {}
    f1s: list[float] = []
    for c, name in enumerate(DEMO_CLASSES):
        tp = cm[c][c]
        fp = sum(cm[r][c] for r in range(n_cls) if r != c)
        fn = sum(cm[c][p] for p in range(n_cls) if p != c)
        prec = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
        f1s.append(f1)
        per_class[name] = {
            "support": sum(cm[c]),
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "f1": round(f1, 4),
        }

    macro_f1 = sum(f1s) / len(f1s) if f1s else 0.0
    elapsed = time.time() - t0

    log("")
    log(f"[vivit-eval] TEST accuracy={accuracy:.4f} ({correct}/{n}) macro_f1={macro_f1:.4f} time={elapsed:.1f}s")
    log("")
    log("Per-class:")
    for name in DEMO_CLASSES:
        m = per_class[name]
        log(f"  {name:20s}  P={m['precision']:.3f}  R={m['recall']:.3f}  F1={m['f1']:.3f}  n={m['support']}")

    log("")
    log("Confusion matrix (rows=true, cols=pred):")
    header = " " * 18 + "".join(f"{c[:12]:>14s}" for c in DEMO_CLASSES)
    log(header)
    for i, name in enumerate(DEMO_CLASSES):
        row_str = f"{name[:16]:16s}" + "".join(f"{cm[i][j]:14d}" for j in range(n_cls))
        log(row_str)

    if errors:
        log("")
        log(f"Misclassified ({len(errors)}):")
        for e in errors[:20]:
            log(f"  {e['event_id']}: true={e['true']} pred={e['pred']}")
        if len(errors) > 20:
            log(f"  ... and {len(errors) - 20} more")

    report = {
        "model_dir": str(args.model_dir),
        "test_jsonl": str(args.test_jsonl),
        "n_evaluated": n,
        "accuracy": round(accuracy, 4),
        "macro_f1": round(macro_f1, 4),
        "per_class": per_class,
        "confusion_matrix": {DEMO_CLASSES[i]: {DEMO_CLASSES[j]: cm[i][j] for j in range(n_cls)} for i in range(n_cls)},
        "errors": errors,
        "elapsed_s": round(elapsed, 1),
    }

    out_path = args.output or (args.model_dir / "test_eval.json")
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    log(f"\n[vivit-eval] wrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
