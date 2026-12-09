#!/usr/bin/env python3
"""Build a prioritized subset of catalog events for taxonomy labeling (VLM-assisted triage)."""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "ai"))
from taxonomy_vivit_labels import CONTEXT_TO_EQUIPMENT_HINT  # noqa: E402

CATALOG = REPO_ROOT / "data" / "curated" / "catalog" / "events.jsonl"
VLM_PREDS = REPO_ROOT / "data" / "curated" / "labels" / "vlm_predictions.jsonl"
DEFAULT_OUT = REPO_ROOT / "data" / "curated" / "labels" / "taxonomy_triage.jsonl"


def load_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def vlm_side_hint(pred: dict | None) -> tuple[bool | None, float, str]:
    if not pred:
        return None, 0.0, ""
    arc = pred.get("arc")
    conf = float(pred.get("confidence") or 0.0)
    parts = []
    for side in ("left", "right"):
        s = (pred.get("sides") or {}).get(side) or {}
        if s.get("when"):
            parts.append(f"{side} {s['when']}")
    when = "; ".join(parts) if parts else (pred.get("when") or "")
    ev = (pred.get("evidence") or "")[:200]
    hint = f"arc={arc} conf={conf:.2f}"
    if when:
        hint += f" when={when}"
    if ev:
        hint += f" | {ev}"
    return arc, conf, hint


def priority_score(arc: bool | None, conf: float) -> float:
    if arc is None:
        return 50.0
    if arc and conf < 0.75:
        return 90.0
    if arc is False and conf < 0.8:
        return 70.0
    if arc:
        return 40.0
    return 20.0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--catalog", type=Path, default=CATALOG)
    p.add_argument("--vlm", type=Path, default=VLM_PREDS)
    p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    p.add_argument("--max-tasks", type=int, default=400)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--include-no-arc-fp", type=float, default=0.35)
    args = p.parse_args()

    preds = {r["event_id"]: r for r in load_jsonl(args.vlm)}
    rows: list[dict] = []
    for line in args.catalog.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        eid = rec["event_id"]
        pred = preds.get(eid)
        arc, conf, vlm_hint = vlm_side_hint(pred)
        ctx = rec.get("context_label") or ""
        rows.append(
            {
                "event_id": eid,
                "context_label": ctx,
                "folder_equipment_hint": CONTEXT_TO_EQUIPMENT_HINT.get(ctx, ""),
                "vlm_arc": arc,
                "vlm_confidence": conf,
                "vlm_hint": vlm_hint,
                "priority": priority_score(arc, conf),
                "left_mp4": rec.get("left_mp4"),
                "right_mp4": rec.get("right_mp4"),
                "left_jpg": rec.get("left_jpg"),
                "right_jpg": rec.get("right_jpg"),
                "event_date": rec.get("event_date"),
                "media_complete": rec.get("media_complete"),
            }
        )

    rng = random.Random(args.seed)
    arc_pool = [r for r in rows if r.get("vlm_arc") is True]
    no_arc_pool = [r for r in rows if r.get("vlm_arc") is False]
    unknown_pool = [r for r in rows if r.get("vlm_arc") is None]
    for pool in (arc_pool, no_arc_pool, unknown_pool):
        pool.sort(key=lambda r: (-r["priority"], r["event_id"]))

    if args.max_tasks <= 0 or args.max_tasks >= len(rows):
        selected = sorted(rows, key=lambda r: (-r["priority"], r["event_id"]))
    else:
        n_fp = max(1, int(args.max_tasks * args.include_no_arc_fp))
        n_arc = args.max_tasks - n_fp
        selected = list(arc_pool[:n_arc])
        rem = args.max_tasks - len(selected)
        fp_take = min(rem, len(no_arc_pool))
        selected.extend(no_arc_pool[:fp_take])
        rem = args.max_tasks - len(selected)
        if rem > 0:
            mixed = unknown_pool + arc_pool[n_arc:] + no_arc_pool[fp_take:]
            mixed.sort(key=lambda r: (-r["priority"], r["event_id"]))
            selected.extend(mixed[: rem])
        selected = selected[: args.max_tasks]

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as f:
        for row in selected:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    print(f"wrote {len(selected)} / {len(rows)} -> {args.out}")
    print(f"vlm matched: {sum(1 for r in rows if r['event_id'] in preds)} / {len(rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())