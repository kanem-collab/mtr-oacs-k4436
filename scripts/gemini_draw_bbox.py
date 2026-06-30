#!/usr/bin/env python3
"""Draw Gemini pre-label boxes on an image for visual QA."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw


def scale_box(box_2d: list[int], width: int, height: int) -> tuple[int, int, int, int]:
    y_min, x_min, y_max, x_max = box_2d
    return (
        int(x_min / 1000 * width),
        int(y_min / 1000 * height),
        int(x_max / 1000 * width),
        int(y_max / 1000 * height),
    )


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("image", type=Path)
    p.add_argument(
        "--boxes-json",
        type=str,
        default="",
        help='JSON array, e.g. \'[{"box_2d":[341,411,756,597],"label":"SI"}]\'',
    )
    p.add_argument("--from-jsonl", type=Path, default=None, help="Load boxes from prelabels.jsonl row.")
    p.add_argument("-o", "--output", type=Path, default=None)
    args = p.parse_args()

    img = Image.open(args.image).convert("RGB")
    w, h = img.size
    boxes: list[dict] = []

    if args.from_jsonl:
        target = str(args.image.resolve())
        best: list[dict] = []
        with args.from_jsonl.open(encoding="utf-8") as f:
            for line in f:
                row = json.loads(line)
                if row.get("image") != target:
                    continue
                if row.get("status") == "ok" and row.get("boxes"):
                    best = row["boxes"]
                elif row.get("boxes") and not best:
                    best = row["boxes"]
        boxes = best
    elif args.boxes_json:
        boxes = json.loads(args.boxes_json)
    else:
        raise SystemExit("provide --boxes-json or --from-jsonl")

    draw = ImageDraw.Draw(img)
    for b in boxes:
        box = b.get("box_2d") or b.get("box_norm_xyxy")
        if "pixels_xyxy" in b:
            x1, y1, x2, y2 = b["pixels_xyxy"]
        elif box and len(box) == 4:
            if "box_2d" in b or max(box) <= 1000:
                # Gemini [y_min,x_min,y_max,x_max] or LA xyxy 0-1000
                if "box_2d" in b:
                    x1, y1, x2, y2 = scale_box(box, w, h)
                else:
                    x1 = int(box[0] / 1000 * w)
                    y1 = int(box[1] / 1000 * h)
                    x2 = int(box[2] / 1000 * w)
                    y2 = int(box[3] / 1000 * h)
            else:
                x1, y1, x2, y2 = box
        else:
            continue
        draw.rectangle([x1, y1, x2, y2], outline=(0, 255, 0), width=3)
        draw.text((x1, max(0, y1 - 14)), b.get("label", ""), fill=(0, 255, 0))

    out = args.output or args.image.with_name(args.image.stem + "_gemini_bbox.jpg")
    img.save(out, quality=95)
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
