#!/usr/bin/env python3
"""Batch LocateAnything-3B bounding-box pre-labels for OHL frames.

Walks:
    data/overlap/
    data/phase break/
    data/section insulator/

Writes JSONL rows to:
    data/curated/locateanything_prelabels/prelabels.jsonl

Uses NVIDIA's recommended worker API (phrase grounding, hybrid decode).
Model: https://huggingface.co/nvidia/LocateAnything-3B

Setup:
    bash scripts/setup_locateanything.sh
    source .venv-locateanything/bin/activate
    huggingface-cli download nvidia/LocateAnything-3B --local-dir models/LocateAnything-3B

Examples:
    python scripts/locateanything_prelabel.py --limit 5
    python scripts/locateanything_prelabel.py --skip-existing
    python scripts/locateanything_prelabel.py --one-per-clip
"""

from __future__ import annotations

import argparse
import gc
import json
import sys
import time
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

DATA_ROOT = REPO_ROOT / "data"
OUT_DIR = REPO_ROOT / "data" / "curated" / "locateanything_prelabels"
DEFAULT_JSONL = OUT_DIR / "prelabels.jsonl"
DEFAULT_MODEL = REPO_ROOT / "models" / "LocateAnything-3B"

CATEGORIES = ("overlap", "phase break", "section insulator")

# Referring phrases for ground_single() — folder label is the prior.
CLASS_PHRASES: dict[str, str] = {
    "overlap": "overlap junction or insulated wire transition on the overhead line",
    "phase break": "phase break or neutral section overhead line equipment",
    "section insulator": "section insulator on the overhead line",
}


@dataclass(frozen=True)
class ImageJob:
    image: Path
    category: str
    clip_stem: str
    frame_name: str


def log(msg: str) -> None:
    print(msg, flush=True)


def discover_jobs(data_root: Path, one_per_clip: bool) -> list[ImageJob]:
    jobs: list[ImageJob] = []
    for category in CATEGORIES:
        cat_dir = data_root / category
        if not cat_dir.is_dir():
            continue
        for clip_dir in sorted(cat_dir.iterdir()):
            if not clip_dir.is_dir():
                continue
            frames = sorted(
                p
                for p in clip_dir.glob("*.jpg")
                if not p.name.endswith("_bbox.jpg") and not p.name.endswith("_gemini_bbox.jpg")
            )
            if not frames:
                continue
            if one_per_clip:
                frames = [frames[len(frames) // 2]]
            for jpg in frames:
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


def resize_for_inference(img, max_long_edge: int):
    w, h = img.size
    if max(w, h) <= max_long_edge:
        return img, 1.0, 1.0
    scale = max_long_edge / max(w, h)
    new_w, new_h = int(w * scale), int(h * scale)
    from PIL import Image

    return img.resize((new_w, new_h), Image.Resampling.BILINEAR), w / new_w, h / new_h


def label_one(
    worker,
    job: ImageJob,
    generation_mode: str,
    max_new_tokens: int,
    temperature: float,
    max_long_edge: int,
) -> dict:
    from PIL import Image

    t0 = time.perf_counter()
    try:
        img = Image.open(job.image).convert("RGB")
        width, height = img.size
        img_infer, sx, sy = resize_for_inference(img, max_long_edge)
        phrase = CLASS_PHRASES[job.category]
        result = worker.ground_single(
            img_infer,
            phrase,
            generation_mode=generation_mode,
            max_new_tokens=max_new_tokens,
            temperature=temperature,
            verbose=False,
        )
        answer = result.get("answer", "")
        infer_w, infer_h = img_infer.size
        parsed = worker.parse_boxes(answer, infer_w, infer_h)
        boxes = []
        for b in parsed:
            px1, py1, px2, py2 = b["pixels_xyxy"]
            boxes.append(
                {
                    "label": job.category,
                    "phrase": phrase,
                    "box_norm_xyxy": b["box_norm_xyxy"],
                    "pixels_xyxy": [
                        int(px1 * sx),
                        int(py1 * sy),
                        int(px2 * sx),
                        int(py2 * sy),
                    ],
                    "infer_size": [infer_w, infer_h],
                }
            )

        return {
            "status": "ok" if boxes else "empty",
            "image": str(job.image),
            "category": job.category,
            "clip_stem": job.clip_stem,
            "frame": job.frame_name,
            "width": width,
            "height": height,
            "phrase": phrase,
            "boxes": boxes,
            "raw_answer": answer,
            "elapsed_s": round(time.perf_counter() - t0, 3),
            "model": "nvidia/LocateAnything-3B",
            "generation_mode": generation_mode,
        }
    except Exception as exc:  # noqa: BLE001 — per-image error row
        return {
            "status": "error",
            "image": str(job.image),
            "category": job.category,
            "clip_stem": job.clip_stem,
            "frame": job.frame_name,
            "boxes": [],
            "message": str(exc),
            "elapsed_s": round(time.perf_counter() - t0, 3),
            "model": "nvidia/LocateAnything-3B",
        }


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data-root", type=Path, default=DATA_ROOT)
    p.add_argument("--out-jsonl", type=Path, default=DEFAULT_JSONL)
    p.add_argument(
        "--model-dir",
        type=Path,
        default=DEFAULT_MODEL,
        help="Local model dir or HuggingFace model id if missing.",
    )
    p.add_argument(
        "--generation-mode",
        choices=["hybrid", "fast", "slow"],
        default=None,
        help="hybrid = MTP+AR fallback. Default: fast on <12GB VRAM, else hybrid.",
    )
    p.add_argument("--max-new-tokens", type=int, default=None)
    p.add_argument("--max-long-edge", type=int, default=None, help="Resize long edge before inference (VRAM).")
    p.add_argument("--temperature", type=float, default=0.3)
    p.add_argument("--limit", type=int, default=0, help="Process only first N images (0=all).")
    p.add_argument("--skip-existing", action="store_true")
    p.add_argument("--one-per-clip", action="store_true", help="Only middle frame per clip.")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--load-in-4bit", action="store_true", help="Force 4-bit quant (auto on <12GB VRAM).")
    p.add_argument("--no-4bit", action="store_true", help="Disable auto 4-bit quant.")
    p.add_argument("--empty-cache-every", type=int, default=100, help="torch.cuda.empty_cache interval.")
    args = p.parse_args()

    jobs = discover_jobs(args.data_root.resolve(), args.one_per_clip)
    if args.limit > 0:
        jobs = jobs[: args.limit]

    if not jobs:
        log("no images found")
        return 1

    if args.dry_run:
        for job in jobs[:20]:
            log(f"  {job.category}/{job.clip_stem}/{job.frame_name}.jpg")
        if len(jobs) > 20:
            log(f"  ... and {len(jobs) - 20} more")
        return 0

    import torch

    if not torch.cuda.is_available():
        log("error: CUDA GPU required (Ampere+ recommended, BF16)")
        return 1

    vram_gb = torch.cuda.get_device_properties(0).total_memory / (1024**3)
    low_vram = vram_gb < 12.0
    if args.generation_mode is None:
        args.generation_mode = "fast" if low_vram else "hybrid"
    if args.max_long_edge is None:
        args.max_long_edge = 768 if low_vram else 1280
    if args.max_new_tokens is None:
        args.max_new_tokens = 256 if low_vram else 512

    if args.model_dir.is_dir():
        if not (args.model_dir / "config.json").is_file():
            log(f"error: model not found at {args.model_dir}")
            log("  huggingface-cli download nvidia/LocateAnything-3B --local-dir models/LocateAnything-3B")
            return 1
        model_path = str(args.model_dir.resolve())
    else:
        model_path = str(args.model_dir)

    args.out_jsonl.parent.mkdir(parents=True, exist_ok=True)
    done = load_done_keys(args.out_jsonl) if args.skip_existing else set()
    pending = [j for j in jobs if str(j.image) not in done]
    if args.skip_existing:
        log(f"skip-existing: {len(jobs) - len(pending)} already in {args.out_jsonl}")
    if not pending:
        log("nothing to do")
        return 0

    log(f"model:    {model_path}")
    log(f"mode:     {args.generation_mode}")
    log(f"pending:  {len(pending)} images")
    log(f"gpu:      {torch.cuda.get_device_name(0)} ({vram_gb:.1f} GB)")
    if low_vram:
        log(f"low-vram: 4bit=auto, max_long_edge={args.max_long_edge}, mode={args.generation_mode}")

    from locateanything_worker import LocateAnythingWorker

    log("loading model (one-time)...")
    t_load = time.time()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
    load_4bit = True if args.load_in_4bit else (False if args.no_4bit else None)
    worker = LocateAnythingWorker(
        model_path, device="cuda", dtype=torch.bfloat16, load_in_4bit=load_4bit
    )
    log(f"ready in {time.time() - t_load:.1f}s")

    t0 = time.time()
    ok = empty = err = 0

    with args.out_jsonl.open("a", encoding="utf-8") as out_f:
        for i, job in enumerate(pending, start=1):
            row = label_one(
                worker,
                job,
                args.generation_mode,
                args.max_new_tokens,
                args.temperature,
                args.max_long_edge,
            )
            out_f.write(json.dumps(row, ensure_ascii=False) + "\n")
            out_f.flush()

            status = row["status"]
            if status == "ok":
                ok += 1
            elif status == "empty":
                empty += 1
            else:
                err += 1
                log(f"  error {job.clip_stem}/{job.frame_name}: {row.get('message', '')[:120]}")

            if i == 1 or i % 10 == 0 or i == len(pending):
                elapsed = time.time() - t0
                log(
                    f"progress {i}/{len(pending)} ({100 * i / len(pending):.1f}%) "
                    f"ok={ok} empty={empty} err={err} {i / max(elapsed, 0.001):.2f} img/s"
                )

            if args.empty_cache_every > 0 and i % args.empty_cache_every == 0:
                gc.collect()
                torch.cuda.empty_cache()

    elapsed = time.time() - t0
    log(f"done in {elapsed:.1f}s — ok={ok} empty={empty} err={err}")
    log(f"output: {args.out_jsonl}")
    return 1 if err and ok == 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
