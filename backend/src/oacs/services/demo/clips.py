"""Cutting one detection's window out of the source video for Label Studio (detectionClip.ts),
and the URL Label Studio fetches it from (retrain.ts)."""

import os
import re
from datetime import timedelta
from typing import Any

from oacs.core.signed_links import LinkSigner
from oacs.services.demo import js
from oacs.services.demo.label_studio import run_process
from oacs.services.demo.paths import DemoPaths

_UNSAFE = re.compile(r"[^a-zA-Z0-9._-]+")


def _safe_file_token(s: str) -> str:
    return _UNSAFE.sub("_", s)[:120]


async def extract_raw_detection_clip(
    paths: DemoPaths,
    *,
    event_id: str,
    detection_id: str,
    start_ms: float,
    end_ms: float,
    source_mp4_rel: Any,
) -> str | None:
    """A raw sub-clip (no AI overlay) under data/curated/verdict_clips; its repo-relative path."""
    if not js.truthy(source_mp4_rel) or end_ms <= start_ms:
        return None
    source_abs = paths.resolve(js.to_string(source_mp4_rel))
    if not _non_empty_file(paths, source_abs):
        return None
    out_rel = _clip_rel(event_id, detection_id)
    out_abs = paths.resolve(out_rel)
    _make_parent(out_abs)

    start_sec = js.js_max(0, start_ms / 1000)
    duration_sec = js.js_max(0.04, (end_ms - start_ms) / 1000)
    status, _, _ = await run_process(
        "ffmpeg",
        [
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-ss",
            js.number_to_string(start_sec),
            "-i",
            source_abs,
            "-t",
            js.number_to_string(duration_sec),
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "23",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            out_abs,
        ],
    )
    if status != 0 or not _non_empty_file(paths, out_abs):
        return None
    return out_rel


def _non_empty_file(paths: DemoPaths, abs_path: str) -> bool:
    return (
        paths.inside_repo(abs_path) and os.path.exists(abs_path) and os.stat(abs_path).st_size > 0
    )


def _clip_rel(event_id: str, detection_id: str) -> str:
    rel = os.path.join(
        "data", "curated", "verdict_clips", event_id, f"{_safe_file_token(detection_id)}.mp4"
    )
    return os.path.normpath(rel).replace(os.sep, "/")


def _make_parent(path: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)


def _local_files_video_url(repo_rel: str) -> str:
    rel = repo_rel.replace("\\", "/")
    if rel.startswith("data/"):
        rel = rel[5:]
    rel = rel.lstrip("/")
    return "/data/local-files/?d=" + "/".join(js.encode_uri_component(p) for p in rel.split("/"))


def link_subject(rel: str) -> str:
    """What a link to this file on GET /api/v1/media is signed for."""
    return f"demo:{rel}"


def media_url(paths: DemoPaths, rel: str) -> str:
    """A signed link to a file on GET /api/v1/media, for Label Studio on another origin."""
    lifetime = timedelta(days=paths.label_studio_link_days)
    query = LinkSigner(paths.media_signing_key).query(link_subject(rel), lifetime)
    base = paths.label_studio_media_base
    base = base[:-1] if base.endswith("/") else base
    return f"{base}/api/v1/media?path={js.encode_uri_component(rel)}&{query}"


def video_url_for_label_studio(paths: DemoPaths, repo_rel: str) -> str:
    """Where Label Studio reads a clip: its local-files store under data/, else the media URL."""
    abs_path = paths.resolve(repo_rel)
    data_root = paths.data_dir
    if abs_path == data_root or abs_path.startswith(data_root + os.sep):
        return _local_files_video_url(repo_rel)
    if paths.label_studio_media_base and paths.media_signing_key:
        return media_url(paths, repo_rel)
    raise ValueError(
        "clip is outside data/; set OACS_LABEL_STUDIO_MEDIA_BASE and OACS_MEDIA_SIGNING_KEY"
    )
