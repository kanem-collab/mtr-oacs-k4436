#!/usr/bin/env python3
"""Refresh MTR_demo tasks: frames_count from ffprobe; drop full-event MP4 tasks."""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "ai" / "scripts"))
from labelstudio_django_setup import setup_django  # noqa: E402
from labelstudio_media import LABEL_STUDIO_FPS, ffprobe_video  # noqa: E402

PROJECT_TITLE = "MTR_demo"


def repo_rel_from_ls_url(url: str) -> Path | None:
    if "/data/local-files/?d=" not in url:
        return None
    from urllib.parse import unquote

    rel = unquote(url.split("/data/local-files/?d=", 1)[-1].split("&", 1)[0])
    return REPO_ROOT / "data" / rel.lstrip("/")


def main() -> int:
    setup_django((REPO_ROOT / "data" / "labelstudio").resolve())
    from projects.models import Project
    from tasks.models import Task

    project = Project.objects.get(title=PROJECT_TITLE)
    removed = 0
    updated = 0
    for task in Task.objects.filter(project=project):
        data = dict(task.data or {})
        video_url = str(data.get("video") or "")
        mp4 = repo_rel_from_ls_url(video_url)
        if mp4 is None or not mp4.is_file():
            print(f"skip task {task.id}: bad video {video_url[:80]!r}")
            continue
        if "verdict_clips" not in mp4.as_posix():
            print(f"delete task {task.id}: full-length video (not a segment clip)")
            task.delete()
            removed += 1
            continue
        probe = ffprobe_video(mp4)
        if not probe:
            print(f"skip task {task.id}: ffprobe failed {mp4}")
            continue
        frames = probe.nb_frames
        if frames <= 0:
            frames = max(1, int(round(probe.duration_sec * LABEL_STUDIO_FPS)))
        data["fps"] = int(LABEL_STUDIO_FPS)
        data["frames_count"] = int(frames)
        data["label_target"] = (
            "Short segment clip only — use alarm class row if spark/OHL was wrong; "
            "false-alarm row if there is no real arc."
        )
        task.data = data
        task.save(update_fields=["data"])
        updated += 1
        print(f"updated task {task.id}: {frames} frames, {probe.duration_sec:.3f}s")
    print(json.dumps({"removed": removed, "updated": updated}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())