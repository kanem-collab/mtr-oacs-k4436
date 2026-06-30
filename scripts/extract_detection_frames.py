#!/usr/bin/env python3
"""Extract JPG frames from OPMS clips for detection / bbox annotation.

Walks raw video folders, maps subdir names to demo classes, and writes:

    data/overlap/<video_stem>/000050.jpg
    data/phase break/<video_stem>/000052.jpg
    data/section insulator/<video_stem>/000054.jpg

Frame numbers are the source video's 0-based indices. By default extracts
every other frame between 2s and 4s (exclusive end).
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

# Parent folder name in raw tree -> output category directory.
LABEL_FOLDER_TO_OUTPUT: dict[str, str] = {
    "Overlap": "overlap",
    "Neutral Section": "phase break",
    "Section Insulator": "section insulator",
}

LABEL_FOLDER_NAMES = frozenset(LABEL_FOLDER_TO_OUTPUT)


@dataclass(frozen=True)
class VideoJob:
    src: str
    out_dir: str
    label: str
    stem: str


def log(msg: str) -> None:
    print(msg, flush=True)


def probe_fps(path: Path) -> float:
    try:
        out = subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=r_frame_rate",
                "-of",
                "csv=p=0",
                str(path),
            ],
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        if "/" in out:
            num, den = out.split("/", 1)
            return float(num) / float(den)
        return float(out)
    except (subprocess.CalledProcessError, ValueError, ZeroDivisionError, OSError):
        return 25.0


def frame_indices(
    fps: float,
    start_s: float,
    end_s: float,
    stride: int,
) -> list[int]:
    start_frame = int(round(start_s * fps))
    end_frame = int(round(end_s * fps))
    if end_frame <= start_frame:
        return []
    return list(range(start_frame, end_frame, stride))


def discover_jobs(raw_root: Path, out_root: Path) -> list[VideoJob]:
    jobs: list[VideoJob] = []
    for mp4 in sorted(raw_root.rglob("*.mp4")):
        label_folder: str | None = None
        for part in mp4.parts:
            if part in LABEL_FOLDER_NAMES:
                label_folder = part
                break
        if label_folder is None:
            continue
        category = LABEL_FOLDER_TO_OUTPUT[label_folder]
        stem = mp4.stem
        out_dir = out_root / category / stem
        jobs.append(
            VideoJob(
                src=str(mp4.resolve()),
                out_dir=str(out_dir.resolve()),
                label=category,
                stem=stem,
            )
        )
    return jobs


def extract_one(job: VideoJob, start_s: float, end_s: float, stride: int, skip_existing: bool) -> dict:
    src = Path(job.src)
    out_dir = Path(job.out_dir)
    try:
        fps = probe_fps(src)
        wanted = frame_indices(fps, start_s, end_s, stride)
        if not wanted:
            return {
                "status": "skip",
                "src": job.src,
                "label": job.label,
                "stem": job.stem,
                "frames": 0,
                "message": "empty frame window",
            }

        out_dir.mkdir(parents=True, exist_ok=True)
        if skip_existing and all((out_dir / f"{n:06d}.jpg").exists() for n in wanted):
            return {
                "status": "skip",
                "src": job.src,
                "label": job.label,
                "stem": job.stem,
                "frames": len(wanted),
                "message": "already extracted",
            }

        start_frame = wanted[0]
        end_frame = wanted[-1]
        select = f"between(n\\,{start_frame}\\,{end_frame})*not(mod(n-{start_frame}\\,{stride}))"

        tmp_dir = out_dir / ".tmp_extract"
        if tmp_dir.exists():
            shutil.rmtree(tmp_dir)
        tmp_dir.mkdir(parents=True, exist_ok=True)

        try:
            subprocess.run(
                [
                    "ffmpeg",
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-y",
                    "-i",
                    str(src),
                    "-vf",
                    f"select='{select}'",
                    "-vsync",
                    "0",
                    "-q:v",
                    "2",
                    str(tmp_dir / "%06d.jpg"),
                ],
                check=True,
            )

            written = 0
            for i, frame_num in enumerate(wanted):
                src_jpg = tmp_dir / f"{i + 1:06d}.jpg"
                dst_jpg = out_dir / f"{frame_num:06d}.jpg"
                if not src_jpg.exists():
                    continue
                if dst_jpg.exists():
                    dst_jpg.unlink()
                src_jpg.rename(dst_jpg)
                written += 1

            if written == 0:
                return {
                    "status": "error",
                    "src": job.src,
                    "label": job.label,
                    "stem": job.stem,
                    "frames": 0,
                    "message": "ffmpeg produced no frames",
                }

            return {
                "status": "ok",
                "src": job.src,
                "label": job.label,
                "stem": job.stem,
                "frames": written,
                "message": f"fps={fps:.3f}",
            }
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)
    except subprocess.CalledProcessError as exc:
        return {
            "status": "error",
            "src": job.src,
            "label": job.label,
            "stem": job.stem,
            "frames": 0,
            "message": f"ffmpeg failed: {exc}",
        }
    except OSError as exc:
        return {
            "status": "error",
            "src": job.src,
            "label": job.label,
            "stem": job.stem,
            "frames": 0,
            "message": str(exc),
        }


def _worker(args: tuple) -> dict:
    job, start_s, end_s, stride, skip_existing = args
    return extract_one(job, start_s, end_s, stride, skip_existing)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--raw-dir",
        type=Path,
        default=REPO_ROOT / "data" / "raw" / "OneDrive_1_25-6-2026",
        help="Root directory containing labelled video subfolders.",
    )
    p.add_argument(
        "--out-dir",
        type=Path,
        default=REPO_ROOT / "data",
        help="Output root (creates overlap/, phase break/, section insulator/).",
    )
    p.add_argument("--start-s", type=float, default=2.0, help="Window start time in seconds.")
    p.add_argument("--end-s", type=float, default=4.0, help="Window end time in seconds (exclusive).")
    p.add_argument("--stride", type=int, default=2, help="Extract every Nth frame within the window.")
    p.add_argument(
        "--workers",
        type=int,
        default=max(1, (os.cpu_count() or 4) - 1),
        help="Parallel worker processes.",
    )
    p.add_argument("--skip-existing", action="store_true", help="Skip clips with all target frames present.")
    p.add_argument("--limit", type=int, default=0, help="Process only the first N videos (0 = all).")
    p.add_argument(
        "--manifest",
        type=Path,
        default=None,
        help="Optional JSONL path for per-clip extraction results.",
    )
    args = p.parse_args()

    raw_root = args.raw_dir.resolve()
    out_root = args.out_dir.resolve()
    if not raw_root.is_dir():
        log(f"error: raw dir not found: {raw_root}")
        return 1

    jobs = discover_jobs(raw_root, out_root)
    if args.limit > 0:
        jobs = jobs[: args.limit]

    if not jobs:
        log("no labelled mp4 files found")
        return 1

    by_label: dict[str, int] = {}
    for job in jobs:
        by_label[job.label] = by_label.get(job.label, 0) + 1

    log(f"raw root: {raw_root}")
    log(f"output:   {out_root}")
    log(f"window:   {args.start_s}s .. {args.end_s}s, stride={args.stride}")
    log(f"videos:   {len(jobs)} ({', '.join(f'{k}={v}' for k, v in sorted(by_label.items()))})")
    log(f"workers:  {args.workers}")

    t0 = time.time()
    ok = skip = err = 0
    frames_written = 0
    results: list[dict] = []
    total = len(jobs)

    work = [(job, args.start_s, args.end_s, args.stride, args.skip_existing) for job in jobs]

    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(_worker, item) for item in work]
        for i, fut in enumerate(as_completed(futures), start=1):
            result = fut.result()
            results.append(result)
            status = result["status"]
            if status == "ok":
                ok += 1
                frames_written += int(result["frames"])
            elif status == "skip":
                skip += 1
            else:
                err += 1
                log(f"  error [{result['stem']}]: {result['message']}")

            if i == 1 or i % 25 == 0 or i == total:
                elapsed = time.time() - t0
                rate = i / elapsed if elapsed > 0 else 0.0
                log(
                    f"progress {i}/{total} ({100 * i / total:.1f}%) "
                    f"ok={ok} skip={skip} err={err} frames={frames_written} "
                    f"{rate:.1f} clips/s"
                )

    elapsed = time.time() - t0
    log(
        f"done in {elapsed:.1f}s — ok={ok} skip={skip} err={err} "
        f"frames={frames_written} ({frames_written / max(elapsed, 0.001):.0f} frames/s)"
    )

    if args.manifest:
        args.manifest.parent.mkdir(parents=True, exist_ok=True)
        with args.manifest.open("w", encoding="utf-8") as f:
            for row in sorted(results, key=lambda r: (r["label"], r["stem"])):
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        log(f"manifest: {args.manifest}")

    return 1 if err and ok == 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
