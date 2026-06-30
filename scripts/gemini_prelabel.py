#!/usr/bin/env python3
"""Batch Gemini bounding-box pre-labels for extracted OHL frames.

Walks:
    data/overlap/
    data/phase break/
    data/section insulator/

Writes one JSONL row per image to:
    data/curated/gemini_prelabels/prelabels.jsonl

Each row includes Gemini box_2d in [y_min, x_min, y_max, x_max] (0-1000),
pixel coords, and usage metadata for cost tracking.

Requires:
    pip install google-genai pydantic pillow
    export GEMINI_API_KEY=...

Example:
    python scripts/gemini_prelabel.py --limit 10
    python scripts/gemini_prelabel.py --image data/overlap/485647_left/000070.jpg --model gemini-3.5-flash
    python scripts/gemini_prelabel.py --estimate-only
    python scripts/gemini_prelabel.py --workers 8 --skip-existing
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_ROOT = REPO_ROOT / "data"
OUT_DIR = REPO_ROOT / "data" / "curated" / "gemini_prelabels"
DEFAULT_JSONL = OUT_DIR / "prelabels.jsonl"

CATEGORIES = ("overlap", "phase break", "section insulator")

# Paid-tier list prices (USD per 1M tokens), Gemini 2.5 Flash — verify on ai.google.dev/pricing
PRICE_INPUT_PER_1M = 0.30
PRICE_OUTPUT_PER_1M = 2.50

# Rough image token estimates by media_resolution (tokens per image, excluding prompt).
IMAGE_TOKENS_ESTIMATE = {
    "low": 256,
    "medium": 560,
    "high": 1120,
}

CLASS_PROMPTS: dict[str, str] = {
    "overlap": (
        "This pantograph camera image is labeled Overlap. "
        "Return exactly one tight bounding box around the overlap junction / wire transition "
        "on the overhead line (the Y-fork or insulated overlap hardware). "
        "Ignore the pantograph, arc flash, tunnel walls, and OSD text."
    ),
    "phase break": (
        "This pantograph camera image is labeled Phase Break (neutral section). "
        "Return exactly one tight bounding box around the phase break / neutral section "
        "overhead line equipment. Ignore the pantograph, arc flash, and OSD text."
    ),
    "section insulator": (
        "This pantograph camera image is labeled Section Insulator. "
        "Return exactly one tight bounding box around the section insulator on the overhead line. "
        "Ignore the pantograph, arc flash, and OSD text."
    ),
}

SYSTEM_INSTRUCTION = """
Return bounding boxes as a JSON array with labels.
Never return masks. Return at most one box for the requested equipment.
If the equipment is not visible, return an empty array [].
Coordinates must be box_2d: [y_min, x_min, y_max, x_max] integers from 0 to 1000.
"""


@dataclass(frozen=True)
class ImageJob:
    image: Path
    category: str
    clip_stem: str
    frame_name: str


def log(msg: str) -> None:
    print(msg, flush=True)


def scale_box(box_2d: list[int], width: int, height: int) -> list[int]:
    y_min, x_min, y_max, x_max = box_2d
    return [
        int(x_min / 1000 * width),
        int(y_min / 1000 * height),
        int(x_max / 1000 * width),
        int(y_max / 1000 * height),
    ]


def job_from_image(path: Path) -> ImageJob:
    path = path.resolve()
    for category in CATEGORIES:
        cat_dir = (DATA_ROOT / category).resolve()
        try:
            path.relative_to(cat_dir)
        except ValueError:
            continue
        return ImageJob(
            image=path,
            category=category,
            clip_stem=path.parent.name,
            frame_name=path.stem,
        )
    raise SystemExit(
        f"error: --image must live under data/overlap, data/phase break, or data/section insulator: {path}"
    )


def discover_jobs(data_root: Path) -> list[ImageJob]:
    jobs: list[ImageJob] = []
    for category in CATEGORIES:
        cat_dir = data_root / category
        if not cat_dir.is_dir():
            continue
        for clip_dir in sorted(cat_dir.iterdir()):
            if not clip_dir.is_dir():
                continue
            for jpg in sorted(clip_dir.glob("*.jpg")):
                if jpg.name.endswith("_gemini_bbox.jpg"):
                    continue
                jobs.append(
                    ImageJob(
                        image=jpg.resolve(),
                        category=category,
                        clip_stem=clip_dir.name,
                        frame_name=jpg.stem,
                    )
                )
    return jobs


def load_done_keys(jsonl_path: Path) -> set[str]:
    done: set[str] = set()
    if not jsonl_path.is_file():
        return done
    with jsonl_path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            key = row.get("image")
            if key:
                done.add(key)
    return done


def estimate_cost(
    n_images: int,
    media_resolution: str,
    prompt_tokens: int = 120,
    output_tokens: int = 80,
) -> dict:
    img_tok = IMAGE_TOKENS_ESTIMATE.get(media_resolution, IMAGE_TOKENS_ESTIMATE["medium"])
    input_tokens = n_images * (img_tok + prompt_tokens)
    out_tokens = n_images * output_tokens
    input_usd = input_tokens / 1_000_000 * PRICE_INPUT_PER_1M
    output_usd = out_tokens / 1_000_000 * PRICE_OUTPUT_PER_1M
    return {
        "n_images": n_images,
        "media_resolution": media_resolution,
        "input_tokens_est": input_tokens,
        "output_tokens_est": out_tokens,
        "input_usd_est": round(input_usd, 2),
        "output_usd_est": round(output_usd, 2),
        "total_usd_est": round(input_usd + output_usd, 2),
    }


def _get_client():
    from google import genai

    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        raise RuntimeError("Set GEMINI_API_KEY or GOOGLE_API_KEY")
    return genai.Client(api_key=api_key)


def _get_bbox_schema():
    from pydantic import BaseModel, Field

    class BoundingBox(BaseModel):
        box_2d: list[int] = Field(description="[y_min, x_min, y_max, x_max] normalized 0-1000")
        label: str

    return list[BoundingBox]


def label_one(
    job: ImageJob,
    model: str,
    media_resolution: str,
    max_retries: int,
) -> dict:
    from google.genai import types
    from PIL import Image

    t0 = time.perf_counter()
    img = Image.open(job.image)
    width, height = img.size
    prompt = CLASS_PROMPTS[job.category]

    client = _get_client()
    bbox_schema = _get_bbox_schema()

    config_kwargs = dict(
        system_instruction=SYSTEM_INSTRUCTION,
        temperature=0.2,
        response_mime_type="application/json",
        response_schema=bbox_schema,
    )
    media_enum = getattr(types, "MediaResolution", None)
    if media_enum is not None and hasattr(media_enum, media_resolution.upper()):
        config_kwargs["media_resolution"] = getattr(media_enum, media_resolution.upper())
    config = types.GenerateContentConfig(**config_kwargs)

    last_err = ""
    for attempt in range(max_retries + 1):
        try:
            response = client.models.generate_content(
                model=model,
                contents=[img, prompt],
                config=config,
            )
            boxes = []
            if response.parsed is not None:
                boxes = [
                    {"box_2d": b.box_2d, "label": b.label}
                    for b in response.parsed
                ]
            elif response.text:
                try:
                    boxes = json.loads(response.text)
                except json.JSONDecodeError:
                    boxes = []

            usage = getattr(response, "usage_metadata", None)
            in_tok = int(getattr(usage, "prompt_token_count", 0) or 0)
            out_tok = int(getattr(usage, "candidates_token_count", 0) or 0)

            pixel_boxes = []
            for b in boxes:
                box = b.get("box_2d") or b.get("box2d")
                if not box or len(box) != 4:
                    continue
                x1, y1, x2, y2 = scale_box([int(v) for v in box], width, height)
                pixel_boxes.append(
                    {
                        "box_2d": [int(v) for v in box],
                        "label": b.get("label", ""),
                        "pixels_xyxy": [x1, y1, x2, y2],
                    }
                )

            return {
                "status": "ok",
                "image": str(job.image),
                "category": job.category,
                "clip_stem": job.clip_stem,
                "frame": job.frame_name,
                "width": width,
                "height": height,
                "boxes": pixel_boxes,
                "elapsed_s": round(time.perf_counter() - t0, 3),
                "model": model,
                "usage": {
                    "input_tokens": in_tok,
                    "output_tokens": out_tok,
                    "input_usd": round(in_tok / 1_000_000 * PRICE_INPUT_PER_1M, 6),
                    "output_usd": round(out_tok / 1_000_000 * PRICE_OUTPUT_PER_1M, 6),
                },
            }
        except Exception as exc:  # noqa: BLE001 — retry loop
            last_err = str(exc)
            msg = last_err.lower()
            transient = (
                "429" in msg
                or "503" in msg
                or "unavailable" in msg
                or "rate" in msg
                or "quota" in msg
                or "overloaded" in msg
            )
            if transient and attempt < max_retries:
                time.sleep(min(2 ** attempt, 30))
                continue
            break

    return {
        "status": "error",
        "image": str(job.image),
        "category": job.category,
        "clip_stem": job.clip_stem,
        "frame": job.frame_name,
        "boxes": [],
        "message": last_err,
        "elapsed_s": round(time.perf_counter() - t0, 3),
        "model": model,
        "usage": {"input_tokens": 0, "output_tokens": 0, "input_usd": 0.0, "output_usd": 0.0},
    }


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data-root", type=Path, default=DATA_ROOT)
    p.add_argument("--out-jsonl", type=Path, default=DEFAULT_JSONL)
    p.add_argument("--model", default="gemini-2.5-flash", help="Gemini model id.")
    p.add_argument(
        "--media-resolution",
        choices=["low", "medium", "high"],
        default="medium",
        help="Image token budget; medium is a good bbox default.",
    )
    p.add_argument("--workers", type=int, default=8, help="Concurrent API requests.")
    p.add_argument("--limit", type=int, default=0, help="Process only first N images (0=all).")
    p.add_argument(
        "--image",
        type=Path,
        default=None,
        help="Single image path (skips directory walk; category inferred from parent folder).",
    )
    p.add_argument("--skip-existing", action="store_true", help="Skip images already in JSONL.")
    p.add_argument("--max-retries", type=int, default=4)
    p.add_argument("--estimate-only", action="store_true", help="Print cost estimate and exit.")
    p.add_argument("--dry-run", action="store_true", help="List jobs only.")
    args = p.parse_args()

    if args.image:
        jobs = [job_from_image(args.image)]
    else:
        jobs = discover_jobs(args.data_root.resolve())
        if args.limit > 0:
            jobs = jobs[: args.limit]

    if args.estimate_only:
        full_count = len(discover_jobs(args.data_root.resolve()))
        for res in ("low", "medium", "high"):
            est = estimate_cost(full_count, res)
            log(
                f"{res:6s}: ~${est['total_usd_est']:>7.2f} "
                f"({est['input_tokens_est']:,} in + {est['output_tokens_est']:,} out tokens)"
            )
        if args.limit > 0:
            est = estimate_cost(len(jobs), args.media_resolution)
            log(f"this run ({len(jobs)} images, {args.media_resolution}): ~${est['total_usd_est']:.2f}")
        return 0

    if not jobs:
        log("no images found")
        return 1

    if args.dry_run:
        for job in jobs[:20]:
            log(f"  {job.category}/{job.clip_stem}/{job.frame_name}.jpg")
        if len(jobs) > 20:
            log(f"  ... and {len(jobs) - 20} more")
        return 0

    if not os.environ.get("GEMINI_API_KEY") and not os.environ.get("GOOGLE_API_KEY"):
        log("error: set GEMINI_API_KEY (https://aistudio.google.com/apikey)")
        return 1

    args.out_jsonl.parent.mkdir(parents=True, exist_ok=True)
    done = load_done_keys(args.out_jsonl) if args.skip_existing else set()
    pending = [j for j in jobs if str(j.image) not in done]
    if args.skip_existing:
        log(f"skip-existing: {len(jobs) - len(pending)} already in {args.out_jsonl}")

    if not pending:
        log("nothing to do")
        return 0

    est = estimate_cost(len(pending), args.media_resolution)
    log(f"pending:  {len(pending)} images")
    log(f"model:    {args.model} (media_resolution={args.media_resolution})")
    log(f"estimate: ~${est['total_usd_est']:.2f} for this run")
    log(f"workers:  {args.workers}")

    write_lock = threading.Lock()
    t0 = time.time()
    ok = err = 0
    in_tok = out_tok = 0
    usd = 0.0

    with args.out_jsonl.open("a", encoding="utf-8") as out_f, ThreadPoolExecutor(
        max_workers=args.workers
    ) as pool:
        futures = {
            pool.submit(
                label_one,
                job,
                args.model,
                args.media_resolution,
                args.max_retries,
            ): job
            for job in pending
        }
        for i, fut in enumerate(as_completed(futures), start=1):
            result = fut.result()
            with write_lock:
                out_f.write(json.dumps(result, ensure_ascii=False) + "\n")
                out_f.flush()

            if result["status"] == "ok":
                ok += 1
            else:
                err += 1
                log(f"  error {result['clip_stem']}/{result['frame']}: {result.get('message', '')[:120]}")

            u = result.get("usage") or {}
            in_tok += int(u.get("input_tokens", 0))
            out_tok += int(u.get("output_tokens", 0))
            usd += float(u.get("input_usd", 0)) + float(u.get("output_usd", 0))

            if i == 1 or i % 25 == 0 or i == len(pending):
                elapsed = time.time() - t0
                log(
                    f"progress {i}/{len(pending)} ({100 * i / len(pending):.1f}%) "
                    f"ok={ok} err={err} spend≈${usd:.2f} {i / max(elapsed, 0.001):.1f} img/s"
                )

    elapsed = time.time() - t0
    log(
        f"done in {elapsed:.1f}s — ok={ok} err={err} "
        f"tokens in={in_tok:,} out={out_tok:,} spend≈${usd:.2f}"
    )
    log(f"output: {args.out_jsonl}")
    return 1 if err and ok == 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
