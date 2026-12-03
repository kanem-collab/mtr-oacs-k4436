#!/usr/bin/env python3
"""Build flat event catalog from raw OPMS media tree."""

from __future__ import annotations

import csv
import json
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
RAW_ROOT = REPO_ROOT / "data" / "raw" / "OneDrive_1_25-6-2026"
CATALOG_DIR = REPO_ROOT / "data" / "curated" / "catalog"

SIDE_EXT_RE = re.compile(r"^(\d+)_(left|right)\.(jpg|mp4)$", re.IGNORECASE)
DATE_PATH_RE = re.compile(r"/(20\d{2})/(\d{2})/(\d{2})/")

# Known equipment-context vocabulary (OPMS overhead-line contexts).
KNOWN_CONTEXTS = ["Overlap", "Neutral Section", "Section Insulator"]
# Track environment qualifiers that may appear deeper in the path.
KNOWN_ENVIRONMENTS = ["Open Section", "Tunnel Section"]


@dataclass
class Asset:
    side: str
    ext: str
    path: Path
    size_bytes: int
    is_zero_byte: bool


@dataclass
class EventSource:
    source_group: str
    context_label: str
    source_path: str
    event_date: str | None
    line: str | None = None
    environment: str | None = None
    assets: dict[tuple[str, str], Asset] = field(default_factory=dict)


def parse_event_date(rel_path: str) -> str | None:
    match = DATE_PATH_RE.search("/" + rel_path.replace("\\", "/") + "/")
    if not match:
        return None
    y, m, d = match.groups()
    return f"{y}-{m}-{d}"


def parse_source_parts(rel_parent: str) -> tuple[str, str, str | None, str | None]:
    """Extract (source_group, context_label, line, environment) from the path.

    The raw export mixes two layouts:
      - "Video Samples 2nd 2026/<Context>/<YYYY>/<MM>/<DD>"
      - "Video Samples/<Line>/<Context>/<Environment>/<MM>/<DD>"
    so we resolve the context by matching a known vocabulary anywhere in the
    path rather than assuming a fixed depth.
    """
    parts = list(Path(rel_parent).parts)
    if not parts:
        return "unknown", "unknown", None, None

    source_group = parts[0]

    context_label = next((p for p in parts if p in KNOWN_CONTEXTS), None)
    environment = next((p for p in parts if p in KNOWN_ENVIRONMENTS), None)

    # A "line" is a non-context/non-date segment between group and context
    # (e.g. "TML"). Only present in the first layout.
    line = None
    if context_label and len(parts) > 1 and parts[1] not in KNOWN_CONTEXTS:
        line = parts[1]

    if context_label is None:
        # Fall back to the segment after the group, ignoring date-only parts.
        context_label = parts[1] if len(parts) > 1 else "unknown"

    return source_group, context_label, line, environment


def scan_raw_tree(raw_root: Path) -> dict[str, list[EventSource]]:
    grouped: dict[str, dict[str, EventSource]] = defaultdict(dict)

    if not raw_root.exists():
        raise FileNotFoundError(f"Raw data root not found: {raw_root}")

    for file_path in raw_root.rglob("*"):
        if not file_path.is_file():
            continue
        match = SIDE_EXT_RE.match(file_path.name)
        if not match:
            continue

        event_id, side, ext = match.group(1), match.group(2).lower(), match.group(3).lower()
        rel_parent = str(file_path.parent.relative_to(raw_root))
        source_group, context_label, line, environment = parse_source_parts(rel_parent)
        source_key = rel_parent

        if source_key not in grouped[event_id]:
            grouped[event_id][source_key] = EventSource(
                source_group=source_group,
                context_label=context_label,
                source_path=rel_parent,
                event_date=parse_event_date(rel_parent),
                line=line,
                environment=environment,
            )

        try:
            size = file_path.stat().st_size
        except OSError:
            size = 0

        grouped[event_id][source_key].assets[(side, ext)] = Asset(
            side=side,
            ext=ext,
            path=file_path,
            size_bytes=size,
            is_zero_byte=size == 0,
        )

    return {event_id: list(sources.values()) for event_id, sources in grouped.items()}


def choose_canonical(sources: list[EventSource]) -> EventSource:
    def score(source: EventSource) -> tuple:
        required = {("left", "jpg"), ("left", "mp4"), ("right", "jpg"), ("right", "mp4")}
        complete = required.issubset(source.assets.keys())
        non_zero = sum(1 for a in source.assets.values() if not a.is_zero_byte)
        return (
            1 if complete else 0,
            non_zero,
            source.event_date or "",
            source.source_path,
        )

    return sorted(sources, key=score, reverse=True)[0]


def asset_field(source: EventSource, side: str, ext: str) -> dict:
    asset = source.assets.get((side, ext))
    if not asset:
        return {
            "path": None,
            "size_bytes": 0,
            "is_zero_byte": True,
            "exists": False,
        }
    rel = asset.path.relative_to(REPO_ROOT)
    return {
        "path": str(rel).replace("\\", "/"),
        "size_bytes": asset.size_bytes,
        "is_zero_byte": asset.is_zero_byte,
        "exists": True,
    }


def build_records(grouped: dict[str, list[EventSource]]) -> tuple[list[dict], list[dict]]:
    records: list[dict] = []
    issues: list[dict] = []

    for event_id, sources in sorted(grouped.items(), key=lambda kv: kv[0]):
        canonical = choose_canonical(sources)
        aliases = [s.source_path for s in sources if s.source_path != canonical.source_path]

        left_jpg = asset_field(canonical, "left", "jpg")
        left_mp4 = asset_field(canonical, "left", "mp4")
        right_jpg = asset_field(canonical, "right", "jpg")
        right_mp4 = asset_field(canonical, "right", "mp4")

        required = [left_jpg, left_mp4, right_jpg, right_mp4]
        media_complete = all(item["exists"] and not item["is_zero_byte"] for item in required)
        # Undated events sort last under the default newest-first ordering.
        sort_key = f"{canonical.event_date or '0000-00-00'}_{event_id}"

        record = {
            "event_id": event_id,
            "event_date": canonical.event_date,
            "sort_key": sort_key,
            "source_group": canonical.source_group,
            "context_label": canonical.context_label,
            "line": canonical.line,
            "environment": canonical.environment,
            "source_path": canonical.source_path,
            "aliases": aliases,
            "left_jpg": left_jpg["path"],
            "right_jpg": right_jpg["path"],
            "left_mp4": left_mp4["path"],
            "right_mp4": right_mp4["path"],
            "assets": {
                "left_jpg": left_jpg,
                "left_mp4": left_mp4,
                "right_jpg": right_jpg,
                "right_mp4": right_mp4,
            },
            "media_complete": media_complete,
            "metadata": {
                "overlay_arc_duration_ms": None,
            },
        }
        records.append(record)

        for side_ext, asset in canonical.assets.items():
            side, ext = side_ext
            if asset.is_zero_byte:
                issues.append(
                    {
                        "event_id": event_id,
                        "issue_type": "zero_byte",
                        "side": side,
                        "ext": ext,
                        "path": str(asset.path.relative_to(REPO_ROOT)).replace("\\", "/"),
                    }
                )

        for side, ext in [("left", "jpg"), ("left", "mp4"), ("right", "jpg"), ("right", "mp4")]:
            if (side, ext) not in canonical.assets:
                issues.append(
                    {
                        "event_id": event_id,
                        "issue_type": "missing_file",
                        "side": side,
                        "ext": ext,
                        "path": None,
                    }
                )

        if not media_complete:
            issues.append(
                {
                    "event_id": event_id,
                    "issue_type": "incomplete_event",
                    "side": None,
                    "ext": None,
                    "path": canonical.source_path,
                }
            )

    records.sort(key=lambda r: r["sort_key"], reverse=True)
    return records, issues


def write_outputs(records: list[dict], issues: list[dict]) -> None:
    CATALOG_DIR.mkdir(parents=True, exist_ok=True)

    jsonl_path = CATALOG_DIR / "events.jsonl"
    with jsonl_path.open("w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    csv_path = CATALOG_DIR / "events.csv"
    fieldnames = [
        "event_id",
        "event_date",
        "sort_key",
        "source_group",
        "context_label",
        "source_path",
        "media_complete",
        "left_jpg",
        "right_jpg",
        "left_mp4",
        "right_mp4",
        "alias_count",
    ]
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for record in records:
            writer.writerow(
                {
                    "event_id": record["event_id"],
                    "event_date": record["event_date"],
                    "sort_key": record["sort_key"],
                    "source_group": record["source_group"],
                    "context_label": record["context_label"],
                    "source_path": record["source_path"],
                    "media_complete": record["media_complete"],
                    "left_jpg": record["left_jpg"],
                    "right_jpg": record["right_jpg"],
                    "left_mp4": record["left_mp4"],
                    "right_mp4": record["right_mp4"],
                    "alias_count": len(record["aliases"]),
                }
            )

    issues_path = CATALOG_DIR / "media_issues.csv"
    with issues_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f, fieldnames=["event_id", "issue_type", "side", "ext", "path"]
        )
        writer.writeheader()
        writer.writerows(issues)


def main() -> None:
    grouped = scan_raw_tree(RAW_ROOT)
    records, issues = build_records(grouped)
    write_outputs(records, issues)

    complete = sum(1 for r in records if r["media_complete"])
    print(f"events={len(records)} complete={complete} issues={len(issues)}")
    print(f"wrote {CATALOG_DIR / 'events.jsonl'}")
    print(f"wrote {CATALOG_DIR / 'events.csv'}")
    print(f"wrote {CATALOG_DIR / 'media_issues.csv'}")


if __name__ == "__main__":
    main()
