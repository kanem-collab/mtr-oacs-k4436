#!/usr/bin/env python3
"""Run ViViT clip classification on one OPMS mp4."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import torch

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from vivit_labels import DEFAULT_NUM_FRAMES, ID2LABEL  # noqa: E402
from vivit_video import read_video_frames  # noqa: E402


def main() -> int:
    from transformers import VivitForVideoClassification, VivitImageProcessor

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("video", type=Path, help="Path to .mp4 clip")
    p.add_argument(
        "--model-dir",
        type=Path,
        default=REPO_ROOT / "models" / "vivit-ohl-v1",
        help="Fine-tuned model directory",
    )
    p.add_argument("--num-frames", type=int, default=DEFAULT_NUM_FRAMES)
    p.add_argument("--trim-start", type=float, default=1.0)
    p.add_argument("--trim-end", type=float, default=1.0)
    p.add_argument("--auto-crop-side", action="store_true")
    p.add_argument("--side-model-dir", type=Path, default=REPO_ROOT / "models" / "vivit-side-v1")
    p.add_argument("--json", action="store_true", help="Emit JSON only")
    args = p.parse_args()

    if not args.video.exists():
        print(f"error: not found: {args.video}", file=sys.stderr)
        return 2
    if not args.model_dir.exists():
        print(f"error: model not found: {args.model_dir} (run train_vivit.py first)", file=sys.stderr)
        return 2

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    processor = VivitImageProcessor.from_pretrained(args.model_dir)
    model = VivitForVideoClassification.from_pretrained(args.model_dir).to(device)
    model.eval()

    side_model, side_device = None, None
    if args.auto_crop_side:
        from vivit_side import load_side_model

        side_model, _meta, side_device = load_side_model(args.side_model_dir)

    t0 = time.perf_counter()
    if args.auto_crop_side:
        from vivit_side import frames_with_auto_crop

        frames, crop_side, crop_source = frames_with_auto_crop(
            args.video.resolve(),
            num_frames=args.num_frames,
            trim_start_s=args.trim_start,
            trim_end_s=args.trim_end,
            side_model=side_model,
            side_device=side_device,
        )
    else:
        frames = read_video_frames(
            args.video.resolve(),
            num_frames=args.num_frames,
            trim_start_s=args.trim_start,
            trim_end_s=args.trim_end,
        )
        crop_side, crop_source = None, None
    inputs = processor(list(frames), return_tensors="pt")
    pixel_values = inputs["pixel_values"].to(device)

    with torch.no_grad():
        outputs = model(pixel_values=pixel_values, interpolate_pos_encoding=True)
        probs = torch.softmax(outputs.logits, dim=-1)[0]
        pred_id = int(probs.argmax().item())

    elapsed = time.perf_counter() - t0
    label = ID2LABEL[pred_id]
    confidence = float(probs[pred_id].item())
    result = {
        "video": str(args.video),
        "predicted_class": label,
        "confidence": round(confidence, 4),
        "inference_s": round(elapsed, 3),
        "trim_start_s": args.trim_start,
        "trim_end_s": args.trim_end,
        "auto_crop_side": args.auto_crop_side,
        "crop_side": crop_side,
        "crop_source": crop_source,
        "probabilities": {
            ID2LABEL[i]: round(float(probs[i].item()), 4) for i in range(len(probs))
        },
    }

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
