#!/usr/bin/env python3
"""Few-shot Gemini bbox on one image using reference examples, then draw result."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from google import genai
from google.genai import types
from PIL import Image, ImageDraw
from pydantic import BaseModel, Field

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_EXAMPLES = REPO_ROOT / "data" / "examples"
DEFAULT_MODEL = "gemini-3.5-flash"

SYSTEM_INSTRUCTION = """
Return bounding boxes as a JSON array with labels.
Never return masks. Return at most one box for the section insulator.
If the equipment is not visible, return an empty array [].
Coordinates must be box_2d: [y_min, x_min, y_max, x_max] integers from 0 to 1000.
"""


class BoundingBox(BaseModel):
    box_2d: list[int] = Field(description="[y_min, x_min, y_max, x_max] normalized 0-1000")
    label: str


def scale_box(box_2d: list[int], width: int, height: int) -> tuple[int, int, int, int]:
    y_min, x_min, y_max, x_max = box_2d
    return (
        int(x_min / 1000 * width),
        int(y_min / 1000 * height),
        int(x_max / 1000 * width),
        int(y_max / 1000 * height),
    )


def build_contents(examples: list[Path], target: Image.Image) -> list:
    contents: list = [
        "These reference crops show section insulators in pantograph overhead-line camera footage. "
        "They are parallel insulator rods/runners or wire junction hardware on the contact wire.",
    ]
    for ex in examples:
        contents.append(Image.open(ex))
    contents.extend(
        [
            target.copy(),
            "In THIS last image (full pantograph camera frame), return exactly one tight bounding box "
            "around the section insulator on the overhead line. Ignore pantograph, arc flash, "
            "tunnel walls, and OSD text.",
        ]
    )
    return contents


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("image", type=Path, help="Target frame to label.")
    p.add_argument(
        "--examples-dir",
        type=Path,
        default=DEFAULT_EXAMPLES,
        help="Directory of reference PNG/JPG crops.",
    )
    p.add_argument("--model", default=DEFAULT_MODEL)
    p.add_argument("-o", "--output", type=Path, default=None)
    args = p.parse_args()

    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        print("error: set GEMINI_API_KEY or GOOGLE_API_KEY", file=sys.stderr)
        return 1

    examples = sorted(
        list(args.examples_dir.glob("*.png"))
        + list(args.examples_dir.glob("*.jpg"))
        + list(args.examples_dir.glob("*.jpeg"))
    )
    if not examples:
        print(f"error: no example images in {args.examples_dir}", file=sys.stderr)
        return 1

    target_path = args.image.resolve()
    target = Image.open(target_path).convert("RGB")
    w, h = target.size

    client = genai.Client(api_key=api_key)
    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_INSTRUCTION,
        temperature=0.2,
        response_mime_type="application/json",
        response_schema=list[BoundingBox],
    )

    models = [args.model]
    for fallback in ("gemini-2.5-flash", "gemini-2.0-flash"):
        if fallback not in models:
            models.append(fallback)

    boxes: list[dict] = []
    used_model = args.model
    last_err = ""
    for model in models:
        try:
            response = client.models.generate_content(
                model=model,
                contents=build_contents(examples, target),
                config=config,
            )
            if response.parsed is not None:
                boxes = [{"box_2d": b.box_2d, "label": b.label} for b in response.parsed]
            elif response.text:
                boxes = json.loads(response.text)
            used_model = model
            break
        except Exception as exc:  # noqa: BLE001
            last_err = str(exc)
            continue

    if not boxes and last_err:
        print(f"error: {last_err}", file=sys.stderr)
        return 1

    print(json.dumps({"model": used_model, "examples": len(examples), "boxes": boxes}, indent=2))

    draw = ImageDraw.Draw(target)
    for b in boxes:
        box = b.get("box_2d")
        if not box or len(box) != 4:
            continue
        x1, y1, x2, y2 = scale_box([int(v) for v in box], w, h)
        draw.rectangle([x1, y1, x2, y2], outline=(0, 255, 0), width=4)
        draw.text((x1, max(0, y1 - 16)), b.get("label", "section insulator"), fill=(0, 255, 0))

    out = args.output or target_path.with_name(target_path.stem + "_gemini_bbox.jpg")
    out.parent.mkdir(parents=True, exist_ok=True)
    target.save(out, quality=95)
    print(f"saved: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
