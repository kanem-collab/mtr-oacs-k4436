"""Demo media uploads (uploads.ts): stage files under data/raw/demo_uploads/<batch>, propose
how they pair into events, then add the chosen events to the catalog.

Staged batches are kept in memory, as the Node server kept them: an import needs the batch
staged by the same running server.
"""

import os
import re
import secrets
import shutil
import uuid
from dataclasses import dataclass
from typing import Any, BinaryIO

from oacs.services.demo import js
from oacs.services.demo.js import get, truthy
from oacs.services.demo.paths import DemoPaths

# multer's limits in the Node server.
MAX_FILE_BYTES = 2 * 1024 * 1024 * 1024
MAX_FILES = 80

_A = re.ASCII
_UNSAFE_NAME = re.compile(r"[^\w.\- ]+", _A)
_SPACES = re.compile(r"\s+")
_LEFT = (re.compile(r"\b(left|lhs|lh|cam left|camera left)\b", _A), re.compile(r"\b(l)\b", _A))
_RIGHT = (re.compile(r"\b(right|rhs|rh|cam right|camera right)\b", _A), re.compile(r"\b(r)\b", _A))
_SIDE_WORD = re.compile(
    r"(^|[_\-\s.])(left|right|lhs|rhs|lh|rh|camleft|camright|cam_left|cam_right|camera_left"
    r"|camera_right|l|r)(?=$|[_\-\s.])",
    re.IGNORECASE | _A,
)
_SEPARATORS = re.compile(r"[_\-.]+")
_TRAILING = re.compile(r"[_\-\s.]+$", _A)
_LEADING = re.compile(r"^[_\-\s.]+", _A)
_NOT_ID = re.compile(r"[^\w.-]+", _A)
_VIDEO_EXT = (".mp4", ".mov", ".m4v")
_IMAGE_EXT = (".jpg", ".jpeg", ".png")


@dataclass
class IncomingFile:
    """One uploaded file: its name and type as the client sent them, and its bytes."""

    filename: str
    content_type: str
    size: int
    file: BinaryIO


def _parse_name(filename: str) -> tuple[str, str]:
    """Node's path.parse(filename): (name, ext)."""
    base = filename.replace("\\", "/").rsplit("/", 1)[-1]
    stem, ext = os.path.splitext(base)
    return stem, ext


def sanitize(name: str) -> str:
    return _SPACES.sub("_", _UNSAFE_NAME.sub("_", name))[:180]


def media_type(f: IncomingFile) -> str | None:
    ext = _parse_name(f.filename)[1].lower()
    if f.content_type.startswith("video/") or ext in _VIDEO_EXT:
        return "video"
    if f.content_type.startswith("image/") or ext in _IMAGE_EXT:
        return "image"
    return None


def infer_side(stem: str) -> tuple[str, float]:
    lower = f" {_SEPARATORS.sub(' ', stem.lower())} "
    if any(p.search(lower) for p in _LEFT):
        return "left", 0.9
    if any(p.search(lower) for p in _RIGHT):
        return "right", 0.9
    return "unknown", 0.2


def event_id_from_name(filename: str) -> str:
    stem = _parse_name(filename)[0]
    cleaned = _SIDE_WORD.sub(r"\1", stem)
    cleaned = _TRAILING.sub("", cleaned)
    cleaned = _LEADING.sub("", cleaned)
    cleaned = _NOT_ID.sub("_", cleaned)
    return cleaned or _NOT_ID.sub("_", stem) or f"event_{js.now_ms()}"


# localeCompare in Node (ICU, en-US) for the characters event IDs can hold: punctuation
# (_ before - before .) before digits before letters; letters ignore case first, then lowercase
# comes first. Anything else sorts after, by code point.
_PUNCTUATION = {"_": 0, "-": 1, ".": 2}


def _collation_key(text: str) -> tuple[tuple[int, ...], tuple[int, ...]]:
    primary: list[int] = []
    tertiary: list[int] = []
    for ch in text:
        if ch in _PUNCTUATION:
            primary.append(_PUNCTUATION[ch])
        elif "0" <= ch <= "9":
            primary.append(10 + ord(ch) - ord("0"))
        elif ch.isascii() and ch.isalpha():
            primary.append(100 + ord(ch.lower()) - ord("a"))
        else:
            primary.append(1000 + ord(ch))
        tertiary.append(1 if ch.isascii() and ch.isupper() else 0)
    return tuple(primary), tuple(tertiary)


def group_files(files: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[str, dict[str, Any]] = {}
    for f in files:
        group = groups.setdefault(
            f["proposed_event_id"],
            {"event_id": f["proposed_event_id"], "unmatched": [], "warnings": []},
        )
        if f["inferred_side"] == "unknown":
            group["unmatched"].append(f)
            continue
        key = f"{f['inferred_side']}_{f['media_type']}"
        if key in group:
            group["unmatched"].append(f)
            group["warnings"].append(f"Multiple {f['inferred_side']} {f['media_type']} files")
        else:
            group[key] = f
    for group in groups.values():
        if "left_video" not in group and "right_video" not in group:
            group["warnings"].append("No video assigned")
        if group["unmatched"]:
            group["warnings"].append(f"{len(group['unmatched'])} unmatched file(s) need review")
    return sorted(groups.values(), key=lambda g: _collation_key(g["event_id"]))


def _iso_for_id() -> str:
    return re.sub(r"[:.]", "-", js.iso_now())


class Uploads:
    def __init__(self, paths: DemoPaths) -> None:
        self.paths = paths
        self.batches: dict[str, dict[str, Any]] = {}

    def _rel(self, abs_path: str) -> str:
        return os.path.relpath(abs_path, self.paths.repo_root).replace(os.sep, "/")

    def stage(self, files: list[IncomingFile]) -> dict[str, Any]:
        """Save the media files (others are dropped) and propose event groups."""
        batch_id = f"upload_{_iso_for_id()}_{secrets.token_hex(3)}"
        folder = os.path.join(self.paths.demo_uploads_dir, batch_id)
        os.makedirs(folder, exist_ok=True)
        staged: list[dict[str, Any]] = []
        for f in files:
            kind = media_type(f)
            if kind is None:
                continue
            file_id = str(uuid.uuid4())
            dest = os.path.join(folder, f"{file_id}_{sanitize(f.filename)}")
            with open(dest, "wb") as out:
                f.file.seek(0)
                shutil.copyfileobj(f.file, out, 1024 * 1024)
            stem = _parse_name(f.filename)[0]
            side, confidence = infer_side(stem)
            staged.append(
                {
                    "file_id": file_id,
                    "original_name": f.filename,
                    "stored_path": self._rel(dest),
                    "media_type": kind,
                    "size_bytes": f.size,
                    "inferred_side": side,
                    "proposed_event_id": event_id_from_name(f.filename),
                    "confidence": confidence,
                    "duration_ms": None,
                    "width": None,
                    "height": None,
                    "status": "staged",
                }
            )
        batch = {
            "batch_id": batch_id,
            "created_at": js.iso_now(),
            "files": staged,
            "groups": group_files(staged),
        }
        self.batches[batch_id] = batch
        with open(os.path.join(folder, "staging_manifest.json"), "w", encoding="utf-8") as out:
            out.write(js.stringify(batch, 2) + "\n")
        return batch

    def get(self, batch_id: Any) -> dict[str, Any] | None:
        return self.batches.get(batch_id) if isinstance(batch_id, str) else None

    def _asset_info(self, rel: Any) -> dict[str, Any]:
        if not truthy(rel):
            return {"path": None, "size_bytes": 0, "is_zero_byte": False, "exists": False}
        abs_path = self.paths.resolve(js.to_string(rel))
        if not os.path.isfile(abs_path):
            return {"path": rel, "size_bytes": 0, "is_zero_byte": False, "exists": False}
        size = os.stat(abs_path).st_size
        return {"path": rel, "size_bytes": size, "is_zero_byte": size == 0, "exists": True}

    def catalog_records(
        self, batch: dict[str, Any], import_groups: list[Any]
    ) -> list[dict[str, Any]]:
        """Catalog rows for the groups the reviewer confirmed (TypeError for an event_id that
        is not text, as in the Node server)."""
        files_by_id = {f["file_id"]: f for f in batch["files"]}
        now = js.iso_now()
        records = []
        for g in import_groups:
            raw_id = get(g, "event_id")
            if js.nullish(raw_id):
                continue
            if not isinstance(raw_id, str):
                raise TypeError("g.event_id?.trim is not a function")
            if not js.trim(raw_id):
                continue
            event_id = _NOT_ID.sub("_", js.trim(raw_id))

            def file_for(field: str, g: Any = g) -> dict[str, Any] | None:
                file_id = get(g, field)
                return files_by_id.get(file_id) if truthy(file_id) else None

            left_video, right_video = file_for("left_video_id"), file_for("right_video_id")
            left_image, right_image = file_for("left_image_id"), file_for("right_image_id")
            left_mp4 = left_video["stored_path"] if left_video else None
            right_mp4 = right_video["stored_path"] if right_video else None
            left_jpg = left_image["stored_path"] if left_image else None
            right_jpg = right_image["stored_path"] if right_image else None
            assets = {
                "left_jpg": self._asset_info(left_jpg),
                "left_mp4": self._asset_info(left_mp4),
                "right_jpg": self._asset_info(right_jpg),
                "right_mp4": self._asset_info(right_mp4),
            }
            aliases = [
                f["original_name"]
                for f in (left_video, right_video, left_image, right_image)
                if f is not None and truthy(f["original_name"])
            ]
            records.append(
                {
                    "event_id": event_id,
                    "event_date": now[:10],
                    "sort_key": f"{now}_{event_id}",
                    "source_group": "demo_upload",
                    "context_label": js.or_(get(g, "context_label"), "Section Insulator"),
                    "source_path": self._rel(
                        os.path.join(self.paths.demo_uploads_dir, batch["batch_id"])
                    ),
                    "aliases": aliases,
                    "left_jpg": left_jpg,
                    "right_jpg": right_jpg,
                    "left_mp4": left_mp4,
                    "right_mp4": right_mp4,
                    "assets": assets,
                    "media_complete": bool(
                        assets["left_mp4"]["exists"]
                        and not assets["left_mp4"]["is_zero_byte"]
                        and assets["right_mp4"]["exists"]
                        and not assets["right_mp4"]["is_zero_byte"]
                    ),
                    "metadata": {
                        "overlay_arc_duration_ms": None,
                        "upload_batch_id": batch["batch_id"],
                    },
                }
            )
        return records
