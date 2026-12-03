#!/usr/bin/env python3
"""Batch Gemini 3.5 Flash pre-labels for section insulator frames.

Uses:
  - Context cache for the 6 reference crops in data/examples/
  - Gemini Batch API (50% discount)
  - Label Studio import JSON with rectangle pre-annotations
  - Periodic debug bbox JPGs for QA

Outputs under data/curated/gemini_prelabels/section_insulator/:
  upload_manifest.jsonl   image path -> files/ URI (resume-safe)
  cache_name.txt          cachedContents/... id
  batch_requests.jsonl    submitted batch input
  batch_job.json          batch job metadata
  batch_results.jsonl     raw batch output (when file-based)
  prelabels.jsonl         parsed boxes per image
  labelstudio_tasks.json  import with predictions
  debug/                  periodic bbox overlays

Example:
  python scripts/gemini_batch_section_insulator.py
  python scripts/gemini_batch_section_insulator.py --limit 50
  python scripts/gemini_batch_section_insulator.py --poll-only
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from threading import Lock

from google import genai
from google.genai import types
from PIL import Image, ImageDraw

REPO_ROOT = Path(__file__).resolve().parents[2]
FRAMES_ROOT = REPO_ROOT / "data" / "curated" / "frames"
SI_DIR = FRAMES_ROOT / "section insulator"
EXAMPLES_DIR = REPO_ROOT / "data" / "examples"
OUT_DIR = REPO_ROOT / "data" / "curated" / "gemini_prelabels" / "section_insulator"
DEBUG_DIR = OUT_DIR / "debug"

MODEL = "gemini-3.5-flash"
CACHE_DISPLAY = "mtr-section-insulator-examples-v1"
CACHE_TTL = "86400s"  # 24h — enough for batch turnaround

SYSTEM_INSTRUCTION = """
Return bounding boxes as a JSON array with labels.
Never return masks. Return at most one box for the section insulator.
If the equipment is not visible, return an empty array [].
Coordinates must be box_2d: [y_min, x_min, y_max, x_max] integers from 0 to 1000.
"""

TARGET_PROMPT = (
    "In THIS image (full pantograph camera frame), return exactly one tight bounding box "
    "around the section insulator on the overhead line. Ignore pantograph, arc flash, "
    "tunnel walls, and OSD text."
)

BBOX_SCHEMA = {
    "type": "array",
    "items": {
        "type": "object",
        "properties": {
            "box_2d": {"type": "array", "items": {"type": "integer"}},
            "label": {"type": "string"},
        },
        "required": ["box_2d", "label"],
    },
}


@dataclass(frozen=True)
class FrameJob:
    key: str
    path: Path
    rel: str


def log(msg: str) -> None:
    print(msg, flush=True)


def load_dotenv() -> None:
    env_path = REPO_ROOT / ".env"
    if not env_path.is_file():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def get_client() -> genai.Client:
    load_dotenv()
    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        raise SystemExit("error: set GEMINI_API_KEY in .env or environment")
    return genai.Client(api_key=api_key)


def discover_frames(limit: int = 0) -> list[FrameJob]:
    jobs: list[FrameJob] = []
    for clip_dir in sorted(SI_DIR.iterdir()):
        if not clip_dir.is_dir():
            continue
        for jpg in sorted(clip_dir.glob("*.jpg")):
            if jpg.name.endswith("_gemini_bbox.jpg"):
                continue
            rel = jpg.relative_to(FRAMES_ROOT).as_posix()
            key = f"{clip_dir.name}/{jpg.stem}"
            jobs.append(FrameJob(key=key, path=jpg.resolve(), rel=rel))
    if limit > 0:
        jobs = jobs[:limit]
    return jobs


def load_upload_manifest(path: Path) -> dict[str, str]:
    done: dict[str, str] = {}
    if not path.is_file():
        return done
    with path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if row.get("uri") and row.get("key"):
                done[row["key"]] = row["uri"]
    return done


def upload_file(client: genai.Client, job: FrameJob) -> dict:
    mime = "image/jpeg" if job.path.suffix.lower() in {".jpg", ".jpeg"} else "image/png"
    uploaded = client.files.upload(
        file=str(job.path),
        config=types.UploadFileConfig(mime_type=mime),
    )
    return {"key": job.key, "path": str(job.path), "rel": job.rel, "uri": uploaded.uri}


def upload_examples(client: genai.Client) -> list:
    examples = sorted(
        list(EXAMPLES_DIR.glob("*.png"))
        + list(EXAMPLES_DIR.glob("*.jpg"))
        + list(EXAMPLES_DIR.glob("*.jpeg"))
    )
    if not examples:
        raise SystemExit(f"error: no example images in {EXAMPLES_DIR}")
    uploaded = []
    for p in examples:
        mime = "image/png" if p.suffix.lower() == ".png" else "image/jpeg"
        log(f"  uploading example {p.name}")
        uploaded.append(
            client.files.upload(file=str(p), config=types.UploadFileConfig(mime_type=mime))
        )
    return uploaded


def get_or_create_cache(client: genai.Client, force: bool = False) -> str:
    cache_path = OUT_DIR / "cache_name.txt"
    if cache_path.is_file() and not force:
        name = cache_path.read_text(encoding="utf-8").strip()
        if name:
            try:
                client.caches.get(name=name)
                log(f"reusing cache: {name}")
                return name
            except Exception:
                log("stale cache id — recreating")

    log("creating context cache with 6 example images...")
    uploaded_examples = upload_examples(client)
    cache = client.caches.create(
        model=MODEL,
        config=types.CreateCachedContentConfig(
            display_name=CACHE_DISPLAY,
            system_instruction=SYSTEM_INSTRUCTION,
            contents=[
                "These reference crops show section insulators in pantograph overhead-line "
                "camera footage. They are parallel insulator rods/runners or wire junction "
                "hardware on the contact wire.",
                *uploaded_examples,
            ],
            ttl=CACHE_TTL,
        ),
    )
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(cache.name + "\n", encoding="utf-8")
    log(f"cache created: {cache.name}")
    return cache.name


def upload_targets(
    client: genai.Client,
    jobs: list[FrameJob],
    workers: int,
) -> dict[str, str]:
    manifest_path = OUT_DIR / "upload_manifest.jsonl"
    done = load_upload_manifest(manifest_path)
    pending = [j for j in jobs if j.key not in done]
    log(f"uploads: {len(done)} done, {len(pending)} pending")

    if not pending:
        return done

    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    write_lock = Lock()
    t0 = time.time()

    with manifest_path.open("a", encoding="utf-8") as mf, ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(upload_file, client, job): job for job in pending}
        for i, fut in enumerate(as_completed(futures), start=1):
            row = fut.result()
            with write_lock:
                mf.write(json.dumps(row, ensure_ascii=False) + "\n")
                mf.flush()
                done[row["key"]] = row["uri"]
            if i == 1 or i % 100 == 0 or i == len(pending):
                rate = i / max(time.time() - t0, 0.001)
                log(f"  upload progress {i}/{len(pending)} ({rate:.1f}/s)")

    log(f"uploads complete: {len(done)} total")
    return done


def build_batch_jsonl(jobs: list[FrameJob], uris: dict[str, str], cache_name: str, out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        for job in jobs:
            uri = uris.get(job.key)
            if not uri:
                continue
            row = {
                "key": job.key,
                "request": {
                    "contents": [
                        {
                            "role": "user",
                            "parts": [
                                {
                                    "file_data": {
                                        "mime_type": "image/jpeg",
                                        "file_uri": uri,
                                    }
                                },
                                {"text": TARGET_PROMPT},
                            ],
                        }
                    ],
                    "cached_content": cache_name,
                    "generation_config": {
                        "temperature": 0.2,
                        "response_mime_type": "application/json",
                        "response_schema": BBOX_SCHEMA,
                    },
                },
            }
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    log(f"wrote batch JSONL: {out_path} ({len(jobs)} requests)")


def submit_batch(client: genai.Client, jsonl_path: Path, display_name: str) -> types.BatchJob:
    job_meta_path = OUT_DIR / "batch_job.json"
    if job_meta_path.is_file():
        meta = json.loads(job_meta_path.read_text(encoding="utf-8"))
        name = meta.get("name")
        if name:
            job = client.batches.get(name=name)
            state = str(job.state)
            if "SUCCEEDED" in state or "RUNNING" in state or "PENDING" in state:
                log(f"reusing existing batch job: {name} ({state})")
                return job

    log("uploading batch JSONL to File API...")
    uploaded = client.files.upload(
        file=str(jsonl_path),
        config=types.UploadFileConfig(
            display_name=display_name,
            mime_type="application/json",
        ),
    )
    log(f"submitting batch job ({MODEL})...")
    job = client.batches.create(
        model=MODEL,
        src=uploaded.name,
        config={"display_name": display_name},
    )
    job_meta_path.write_text(
        json.dumps(
            {
                "name": job.name,
                "display_name": display_name,
                "model": MODEL,
                "cache": (OUT_DIR / "cache_name.txt").read_text(encoding="utf-8").strip(),
                "submitted_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "request_count": sum(1 for _ in jsonl_path.open()),
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    log(f"batch job created: {job.name}")
    return job


def poll_batch(client: genai.Client, job: types.BatchJob, poll_s: float) -> types.BatchJob:
    log(f"polling batch {job.name} ...")
    while True:
        job = client.batches.get(name=job.name)
        state = str(job.state)
        stats = getattr(job, "completion_stats", None)
        log(f"  state={state} stats={stats}")
        if "SUCCEEDED" in state:
            return job
        if "FAILED" in state or "CANCELLED" in state:
            raise RuntimeError(f"batch failed: state={state} error={job.error}")
        time.sleep(poll_s)


def parse_boxes(text: str) -> list[dict]:
    if not text:
        return []
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return []
    if isinstance(data, dict):
        data = data.get("boxes") or data.get("items") or [data]
    if not isinstance(data, list):
        return []
    out = []
    for b in data:
        box = b.get("box_2d") or b.get("box2d")
        if box and len(box) == 4:
            out.append({"box_2d": [int(v) for v in box], "label": b.get("label", "section insulator")})
    return out


def box_to_ls_value(box_2d: list[int]) -> dict:
    y_min, x_min, y_max, x_max = box_2d
    return {
        "x": x_min / 10.0,
        "y": y_min / 10.0,
        "width": (x_max - x_min) / 10.0,
        "height": (y_max - y_min) / 10.0,
        "rotation": 0,
        "rectanglelabels": ["section insulator"],
    }


def scale_box_pixels(box_2d: list[int], w: int, h: int) -> tuple[int, int, int, int]:
    y_min, x_min, y_max, x_max = box_2d
    return (
        int(x_min / 1000 * w),
        int(y_min / 1000 * h),
        int(x_max / 1000 * w),
        int(y_max / 1000 * h),
    )


def draw_debug(path: Path, boxes: list[dict], out_path: Path) -> None:
    img = Image.open(path).convert("RGB")
    draw = ImageDraw.Draw(img)
    w, h = img.size
    for b in boxes:
        box = b.get("box_2d")
        if not box:
            continue
        x1, y1, x2, y2 = scale_box_pixels(box, w, h)
        draw.rectangle([x1, y1, x2, y2], outline=(0, 255, 0), width=4)
        draw.text((x1, max(0, y1 - 16)), b.get("label", "section insulator"), fill=(0, 255, 0))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, quality=92)


def iter_batch_results(client: genai.Client, job: types.BatchJob):
    dest = job.dest
    if dest is None:
        return

    if dest.inlined_responses:
        for item in dest.inlined_responses:
            key = (item.metadata or {}).get("key", "")
            resp = item.response
            text = ""
            if resp and resp.candidates:
                parts = resp.candidates[0].content.parts or []
                text = "".join(getattr(p, "text", "") or "" for p in parts)
            err = getattr(item, "error", None)
            yield key, text, err
        return

    if dest.file_name:
        raw = client.files.download(file=dest.file_name)
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8")
        results_path = OUT_DIR / "batch_results.jsonl"
        results_path.write_text(raw, encoding="utf-8")
        log(f"downloaded batch results -> {results_path}")
        for line in raw.splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            key = row.get("key") or (row.get("metadata") or {}).get("key", "")
            if "response" in row:
                resp = row["response"]
                text = ""
                try:
                    cands = resp.get("candidates") or []
                    if cands:
                        parts = cands[0].get("content", {}).get("parts") or []
                        text = "".join(p.get("text", "") for p in parts)
                except (TypeError, KeyError, IndexError):
                    text = ""
                yield key, text, row.get("error")
            elif "error" in row:
                yield key, "", row["error"]


def process_results(
    client: genai.Client,
    job: types.BatchJob,
    jobs_by_key: dict[str, FrameJob],
    debug_every: int,
) -> None:
    prelabels_path = OUT_DIR / "prelabels.jsonl"
    ls_tasks: list[dict] = []
    ok = empty = err = 0
    debug_saved = 0
    t0 = time.time()

    with prelabels_path.open("w", encoding="utf-8") as pf:
        for i, (key, text, error) in enumerate(iter_batch_results(client, job), start=1):
            job_row = jobs_by_key.get(key)
            boxes = [] if error else parse_boxes(text)
            status = "ok" if boxes else ("error" if error else "empty")
            if status == "ok":
                ok += 1
            elif status == "error":
                err += 1
            else:
                empty += 1

            row = {
                "status": status,
                "key": key,
                "image": str(job_row.path) if job_row else "",
                "rel": job_row.rel if job_row else "",
                "boxes": boxes,
                "raw_text": text,
                "error": str(error) if error else "",
                "model": MODEL,
            }
            pf.write(json.dumps(row, ensure_ascii=False) + "\n")

            if job_row:
                ls_task: dict = {
                    "data": {"image": f"/data/local-files/?d={job_row.rel}"},
                    "meta": {
                        "category": "section insulator",
                        "clip_id": job_row.path.parent.name,
                        "frame": job_row.path.stem,
                        "image_path": str(job_row.path.relative_to(REPO_ROOT)),
                    },
                }
                if boxes:
                    with Image.open(job_row.path) as im:
                        w, h = im.size
                    ls_task["predictions"] = [
                        {
                            "model_version": f"{MODEL}-fewshot-cached",
                            "score": 0.5,
                            "result": [
                                {
                                    "id": f"pred_{key.replace('/', '_')}",
                                    "type": "rectanglelabels",
                                    "from_name": "label",
                                    "to_name": "image",
                                    "original_width": w,
                                    "original_height": h,
                                    "value": box_to_ls_value(boxes[0]["box_2d"]),
                                }
                            ],
                        }
                    ]
                ls_tasks.append(ls_task)

            if job_row and boxes and (i % debug_every == 0 or debug_saved < 12 and i <= 12):
                dbg_out = DEBUG_DIR / f"{key.replace('/', '_')}_bbox.jpg"
                draw_debug(job_row.path, boxes, dbg_out)
                debug_saved += 1
                log(f"  debug saved: {dbg_out.name}")

            if i == 1 or i % 500 == 0:
                elapsed = time.time() - t0
                log(f"  process {i} ok={ok} empty={empty} err={err} ({i / max(elapsed, 0.001):.0f}/s)")

    ls_path = OUT_DIR / "labelstudio_tasks.json"
    ls_path.write_text(json.dumps(ls_tasks, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    log(f"prelabels: {prelabels_path} ({ok} ok, {empty} empty, {err} err)")
    log(f"label studio: {ls_path} ({len(ls_tasks)} tasks, {ok} with predictions)")
    log(f"debug images: {DEBUG_DIR} ({debug_saved} saved)")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--limit", type=int, default=0, help="Process only first N frames (0=all).")
    p.add_argument("--upload-workers", type=int, default=8, help="Parallel File API uploads.")
    p.add_argument("--poll-s", type=float, default=30.0, help="Batch poll interval seconds.")
    p.add_argument("--debug-every", type=int, default=200, help="Save debug bbox every N results.")
    p.add_argument("--recreate-cache", action="store_true")
    p.add_argument("--poll-only", action="store_true", help="Skip upload/submit; poll existing job.")
    p.add_argument("--process-only", action="store_true", help="Process results from succeeded job.")
    args = p.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    client = get_client()
    jobs = discover_frames(args.limit)
    if not jobs:
        log("no section insulator frames found")
        return 1
    jobs_by_key = {j.key: j for j in jobs}
    log(f"frames: {len(jobs)}")

    if args.process_only or args.poll_only:
        meta_path = OUT_DIR / "batch_job.json"
        if not meta_path.is_file():
            log("error: no batch_job.json — run full pipeline first")
            return 1
        job = client.batches.get(name=json.loads(meta_path.read_text())["name"])
    else:
        cache_name = get_or_create_cache(client, force=args.recreate_cache)
        uris = upload_targets(client, jobs, args.upload_workers)
        jsonl_path = OUT_DIR / "batch_requests.jsonl"
        build_batch_jsonl(jobs, uris, cache_name, jsonl_path)
        job = submit_batch(client, jsonl_path, display_name="mtr-section-insulator-fewshot")

    if not args.process_only:
        job = poll_batch(client, job, args.poll_s)

    process_results(client, job, jobs_by_key, args.debug_every)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
