#!/usr/bin/env python3
"""Reorder Label Studio taxonomy tasks: full-color / open scenes before tunnel grayscale.

Uses catalog JPG chroma + environment (Open Section vs Tunnel Section). Updates task
inner_id so the labeling queue surfaces color clips first. Does not delete tasks or annotations.

Also rewrites taxonomy_tasks.json in the same order for future --replace imports.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "ai" / "scripts"))

from labelstudio_django_setup import setup_django  # noqa: E402

DEFAULT_DB_DIR = REPO_ROOT / "data" / "labelstudio"
DEFAULT_TASKS = REPO_ROOT / "data" / "labelstudio_taxonomy" / "taxonomy_tasks.json"
CATALOG = REPO_ROOT / "data" / "curated/catalog/events.jsonl"
CHROMA_CACHE = REPO_ROOT / "data" / "curated/labels/taxonomy_jpg_chroma.json"

# Open-section JPGs avg ~18; tunnel ~3 (see script header / one-off stats).
COLOR_CHROMA_MIN = 9.0
MAYBE_COLOR_CHROMA_MIN = 6.0

VISUAL_SCENE_BY_TIER: dict[int, str] = {0: "Color", 1: "Mixed", 2: "Tunnel"}


def load_catalog() -> dict[str, dict]:
    out: dict[str, dict] = {}
    if not CATALOG.is_file():
        return out
    for line in CATALOG.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            out[str(row["event_id"])] = row
    return out


def jpg_chroma_for_row(row: dict, camera_side: str) -> float:
    side = camera_side if camera_side in ("left", "right") else "right"
    rel = row.get(f"{side}_jpg") or row.get("right_jpg") or row.get("left_jpg")
    if not rel:
        return -1.0
    path = REPO_ROOT / rel.replace("\\", "/")
    if not path.is_file():
        return -1.0
    try:
        from PIL import Image
    except ImportError:
        raise SystemExit("error: Pillow required — pip install Pillow")
    im = Image.open(path).convert("RGB")
    im.thumbnail((320, 180))
    px = list(im.getdata())
    step = max(1, len(px) // 5000)
    samples = px[::step]
    return sum(max(r, g, b) - min(r, g, b) for r, g, b in samples) / max(1, len(samples))


def load_chroma_cache() -> dict[str, float]:
    if CHROMA_CACHE.is_file():
        return json.loads(CHROMA_CACHE.read_text(encoding="utf-8"))
    return {}


def save_chroma_cache(cache: dict[str, float]) -> None:
    CHROMA_CACHE.parent.mkdir(parents=True, exist_ok=True)
    CHROMA_CACHE.write_text(json.dumps(cache, indent=2), encoding="utf-8")


def color_rank(event_id: str, camera_side: str, catalog: dict[str, dict], cache: dict[str, float]) -> tuple:
    row = catalog.get(event_id, {})
    env = (row.get("environment") or "").strip()
    key = f"{event_id}:{camera_side}"
    if key not in cache:
        cache[key] = jpg_chroma_for_row(row, camera_side)
    chroma = cache[key]

    if env == "Open Section" or chroma >= COLOR_CHROMA_MIN:
        tier = 0
    elif env == "Tunnel Section" or chroma < MAYBE_COLOR_CHROMA_MIN:
        tier = 2
    else:
        tier = 1
    return (tier, -chroma, event_id)


def visual_tier(event_id: str, camera_side: str, catalog: dict[str, dict], cache: dict[str, float]) -> int:
    return color_rank(event_id, camera_side, catalog, cache)[0]


def stamp_visual_scene_fields(
    data: dict,
    meta: dict | None,
    catalog: dict[str, dict],
    cache: dict[str, float],
) -> None:
    """Set visual_scene (Color | Mixed | Tunnel) for LS Data Manager filters."""
    event_id = str(data.get("event_id", ""))
    camera_side = data.get("camera_side") or "right"
    key = f"{event_id}:{camera_side}"
    if key not in cache:
        cache[key] = jpg_chroma_for_row(catalog.get(event_id, {}), camera_side)
    chroma = cache[key]
    tier = visual_tier(event_id, camera_side, catalog, cache)
    scene = VISUAL_SCENE_BY_TIER[tier]
    data["visual_scene"] = scene
    data["visual_scene_tier"] = tier
    if chroma >= 0:
        data["visual_chroma"] = round(chroma, 1)
    if meta is not None:
        meta["visual_scene"] = scene
        meta["visual_scene_tier"] = tier
        if chroma >= 0:
            meta["visual_chroma"] = round(chroma, 1)


def reorder_task_dicts(tasks: list[dict], catalog: dict, cache: dict[str, float]) -> list[dict]:
    def key_fn(item: dict) -> tuple:
        d = item.get("data") or {}
        return color_rank(str(d.get("event_id", "")), d.get("camera_side") or "right", catalog, cache)

    ordered = sorted(tasks, key=key_fn)
    for item in ordered:
        stamp_visual_scene_fields(item.setdefault("data", {}), item.get("meta"), catalog, cache)
    return ordered


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data-dir", type=Path, default=DEFAULT_DB_DIR)
    p.add_argument("--project", default="Positive classes (10)")
    p.add_argument("--tasks-json", type=Path, default=DEFAULT_TASKS)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--skip-json", action="store_true", help="Only reorder LS DB, not taxonomy_tasks.json")
    p.add_argument(
        "--stamp-only",
        action="store_true",
        help="Only set visual_scene on tasks; do not change inner_id order",
    )
    args = p.parse_args()

    catalog = load_catalog()
    cache = load_chroma_cache()

    if args.tasks_json.is_file() and not args.skip_json:
        tasks = json.loads(args.tasks_json.read_text(encoding="utf-8"))
        ordered = reorder_task_dicts(tasks, catalog, cache)
        if not args.dry_run:
            args.tasks_json.write_text(json.dumps(ordered, ensure_ascii=False, indent=2), encoding="utf-8")
        t0 = sum(1 for t in ordered if color_rank(str(t["data"]["event_id"]), t["data"].get("camera_side", "right"), catalog, cache)[0] == 0)
        print(f"taxonomy_tasks.json: {len(ordered)} tasks, {t0} prioritized as color/open (tier 0)")

    setup_django(args.data_dir.resolve())
    from projects.models import Project
    from tasks.models import Task

    project = Project.objects.filter(title=args.project).first()
    if not project:
        print(f"error: project {args.project!r} not found")
        return 1

    ls_tasks = list(Task.objects.filter(project=project).only("id", "data", "meta", "inner_id", "is_labeled"))
    ranked: list[tuple[tuple, Task]] = []
    for t in ls_tasks:
        d = dict(t.data or {})
        meta = dict(t.meta or {}) if t.meta else {}
        stamp_visual_scene_fields(d, meta, catalog, cache)
        t.data = d
        t.meta = meta
        rk = color_rank(str(d.get("event_id", t.id)), d.get("camera_side") or "right", catalog, cache)
        ranked.append((rk, t))
    if not args.stamp_only:
        ranked.sort(key=lambda x: x[0])

    tier_counts = {0: 0, 1: 0, 2: 0}
    for rk, _ in ranked:
        tier_counts[rk[0]] += 1
    print(
        f"project {project.id}: {len(ranked)} tasks — "
        f"Color={tier_counts[0]}, Mixed={tier_counts[1]}, Tunnel={tier_counts[2]}"
    )

    if args.dry_run:
        print("dry-run: no DB/json writes")
        save_chroma_cache(cache)
        return 0

    update_fields = ["data", "meta"]
    if not args.stamp_only:
        for new_inner, (rk, t) in enumerate(ranked, start=1):
            t.inner_id = new_inner
        update_fields.append("inner_id")
    Task.objects.bulk_update([t for _, t in ranked], update_fields, batch_size=200)

    save_chroma_cache(cache)
    if args.stamp_only:
        print("stamped visual_scene on all tasks (inner_id unchanged)")
    else:
        print(f"stamped visual_scene + inner_id 1..{len(ranked)} (labels preserved)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())