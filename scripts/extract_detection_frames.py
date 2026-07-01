#!/usr/bin/env python3
"""Extract JPG frames from OPMS clips for detection / bbox annotation.

Walks raw video folders, maps subdir names to demo classes, and writes:

    data/overlap/<video_stem>/000050.jpg
    data/phase break/<video_stem>/000052.jpg
    data/section insulator/<video_stem>/000054.jpg

Frame numbers are the source video's 0-based indices. By default extracts
16 evenly spaced frames between 2s and 4s (inclusive end frame).

Output layout (Label Studio / CVAT friendly):

    data/curated/frames/overlap/<video_stem>/000050.jpg
    data/curated/frames/phase break/<video_stem>/000053.jpg
    data/curated/frames/section insulator/<video_stem>/000056.jpg

Run build_labelstudio_import.py after extraction to emit tasks.json.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

# Prefer ffmpeg backend over GStreamer (GStreamer spam + crashes on some WSL setups).
os.environ.setdefault("OPENCV_VIDEOIO_PRIORITY_LIST", "FFMPEG")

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


def probe_fps(path: Path, *, use_ffmpeg: bool = True) -> float:
    if use_ffmpeg and ffmpeg_available():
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
            pass
    return probe_fps_opencv(path)


def frame_indices(
    fps: float,
    start_s: float,
    end_s: float,
    *,
    stride: int = 2,
    num_frames: int | None = None,
) -> list[int]:
    start_frame = int(round(start_s * fps))
    end_frame = int(round(end_s * fps)) - 1
    if end_frame < start_frame:
        return []
    if num_frames is not None and num_frames > 0:
        return np.linspace(start_frame, end_frame, num_frames, dtype=int).tolist()
    return list(range(start_frame, end_frame + 1, stride))


def ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None


def probe_fps_opencv(path: Path) -> float:
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        return 25.0
    fps = cap.get(cv2.CAP_PROP_FPS)
    cap.release()
    return fps if fps and fps > 0 else 25.0


def discover_jobs(raw_root: Path, out_root: Path) -> list[VideoJob]:
    jobs: list[VideoJob] = []
    scan_roots = [raw_root / name for name in LABEL_FOLDER_NAMES]
    mp4_paths: list[Path] = []
    for root in scan_roots:
        if root.is_dir():
            mp4_paths.extend(root.rglob("*.mp4"))
    for mp4 in sorted(mp4_paths):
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


def extract_one_ffmpeg_frames(src: Path, out_dir: Path, wanted: list[int]) -> int:
    select = "+".join(f"eq(n\\,{n})" for n in wanted)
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
        return written
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def extract_one_opencv(src: Path, out_dir: Path, wanted: list[int]) -> int:
    cap = cv2.VideoCapture(str(src), cv2.CAP_FFMPEG)
    if not cap.isOpened():
        cap = cv2.VideoCapture(str(src))
    if not cap.isOpened():
        raise OSError(f"opencv cannot open {src}")

    wanted_set = set(wanted)
    max_frame = max(wanted)
    written = 0
    frame_idx = 0

    while frame_idx <= max_frame:
        ok, frame = cap.read()
        if not ok:
            break
        if frame_idx in wanted_set:
            dst = out_dir / f"{frame_idx:06d}.jpg"
            if cv2.imwrite(str(dst), frame, [int(cv2.IMWRITE_JPEG_QUALITY), 95]):
                written += 1
        frame_idx += 1

    cap.release()
    return written


def extract_one(
    job: VideoJob,
    start_s: float,
    end_s: float,
    stride: int,
    num_frames: int | None,
    skip_existing: bool,
    prefer_ffmpeg: bool,
) -> dict:
    src = Path(job.src)
    out_dir = Path(job.out_dir)
    try:
        fps = probe_fps(src, use_ffmpeg=prefer_ffmpeg)
        wanted = frame_indices(fps, start_s, end_s, stride=stride, num_frames=num_frames)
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

        written = 0
        backend = "opencv"
        if prefer_ffmpeg:
            try:
                if num_frames is not None:
                    written = extract_one_ffmpeg_frames(src, out_dir, wanted)
                else:
                    start_frame = wanted[0]
                    end_frame = wanted[-1]
                    select = (
                        f"between(n\\,{start_frame}\\,{end_frame})"
                        f"*not(mod(n-{start_frame}\\,{stride}))"
                    )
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
                        for i, frame_num in enumerate(wanted):
                            src_jpg = tmp_dir / f"{i + 1:06d}.jpg"
                            dst_jpg = out_dir / f"{frame_num:06d}.jpg"
                            if not src_jpg.exists():
                                continue
                            if dst_jpg.exists():
                                dst_jpg.unlink()
                            src_jpg.rename(dst_jpg)
                            written += 1
                    finally:
                        shutil.rmtree(tmp_dir, ignore_errors=True)
                if written > 0:
                    backend = "ffmpeg"
            except subprocess.CalledProcessError:
                written = 0

        if written == 0:
            written = extract_one_opencv(src, out_dir, wanted)
            backend = "opencv"

        if written == 0:
            return {
                "status": "error",
                "src": job.src,
                "label": job.label,
                "stem": job.stem,
                "frames": 0,
                "message": "no frames written",
            }

        return {
            "status": "ok",
            "src": job.src,
            "label": job.label,
            "stem": job.stem,
            "frames": written,
            "frame_indices": wanted,
            "message": f"fps={fps:.3f} backend={backend}",
        }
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
    job, start_s, end_s, stride, num_frames, skip_existing, prefer_ffmpeg = args
    return extract_one(job, start_s, end_s, stride, num_frames, skip_existing, prefer_ffmpeg)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--raw-dir",
        type=Path,
        default=REPO_ROOT / "data",
        help="Root directory containing Overlap/, Neutral Section/, Section Insulator/ trees.",
    )
    p.add_argument(
        "--out-dir",
        type=Path,
        default=REPO_ROOT / "data" / "curated" / "frames",
        help="Output root (creates overlap/, phase break/, section insulator/).",
    )
    p.add_argument("--start-s", type=float, default=2.0, help="Window start time in seconds.")
    p.add_argument("--end-s", type=float, default=4.0, help="Window end time in seconds.")
    p.add_argument(
        "--num-frames",
        type=int,
        default=16,
        help="Extract this many evenly spaced frames in the window (0 = use --stride instead).",
    )
    p.add_argument(
        "--stride",
        type=int,
        default=2,
        help="When --num-frames 0: extract every Nth frame within the window.",
    )
    p.add_argument(
        "--workers",
        type=int,
        default=4,
        help="Parallel worker threads (keep low on WSL to avoid OOM / read-only FS crashes).",
    )
    p.add_argument("--skip-existing", action="store_true", help="Skip clips with all target frames present.")
    p.add_argument("--limit", type=int, default=0, help="Process only the first N videos (0 = all).")
    p.add_argument(
        "--category",
        type=str,
        default="",
        help="Only extract this output category (overlap, phase break, section insulator).",
    )
    p.add_argument(
        "--backend",
        choices=("auto", "ffmpeg", "opencv"),
        default="auto",
        help="Decode backend: auto prefers ffmpeg when installed, opencv for cross-machine parity.",
    )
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
    if args.category:
        jobs = [j for j in jobs if j.label == args.category]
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
    num_frames = args.num_frames if args.num_frames > 0 else None
    if num_frames:
        log(f"window:   {args.start_s}s .. {args.end_s}s, num_frames={num_frames}")
    else:
        log(f"window:   {args.start_s}s .. {args.end_s}s, stride={args.stride}")
    if args.backend == "ffmpeg":
        prefer_ffmpeg = ffmpeg_available()
        if not prefer_ffmpeg:
            log("error: --backend ffmpeg but ffmpeg/ffprobe not found")
            return 1
    elif args.backend == "opencv":
        prefer_ffmpeg = False
    else:
        prefer_ffmpeg = ffmpeg_available()
    if prefer_ffmpeg:
        log("backend:  ffmpeg")
    else:
        log("backend:  opencv")
        if not prefer_ffmpeg and args.backend == "auto":
            log("ffmpeg not found — using OpenCV for decode")
    log(f"videos:   {len(jobs)} ({', '.join(f'{k}={v}' for k, v in sorted(by_label.items()))})")
    log(f"workers:  {args.workers}")

    t0 = time.time()
    ok = skip = err = 0
    frames_written = 0
    results: list[dict] = []
    total = len(jobs)

    work = [
        (job, args.start_s, args.end_s, args.stride, num_frames, args.skip_existing, prefer_ffmpeg)
        for job in jobs
    ]

    manifest_fh = None
    if args.manifest:
        args.manifest.parent.mkdir(parents=True, exist_ok=True)
        manifest_fh = args.manifest.open("a", encoding="utf-8")

    try:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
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

                if manifest_fh is not None and status in ("ok", "error"):
                    manifest_fh.write(json.dumps(result, ensure_ascii=False) + "\n")
                    manifest_fh.flush()

                if i == 1 or i % 25 == 0 or i == total:
                    elapsed = time.time() - t0
                    rate = i / elapsed if elapsed > 0 else 0.0
                    log(
                        f"progress {i}/{total} ({100 * i / total:.1f}%) "
                        f"ok={ok} skip={skip} err={err} frames={frames_written} "
                        f"{rate:.1f} clips/s"
                    )
    finally:
        if manifest_fh is not None:
            manifest_fh.close()

    elapsed = time.time() - t0
    log(
        f"done in {elapsed:.1f}s — ok={ok} skip={skip} err={err} "
        f"frames={frames_written} ({frames_written / max(elapsed, 0.001):.0f} frames/s)"
    )

    if args.manifest:
        log(f"manifest: {args.manifest} (appended incrementally)")

    return 1 if err and ok == 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
