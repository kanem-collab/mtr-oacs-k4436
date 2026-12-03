#!/usr/bin/env python3
"""Pick candidate example clips per taxonomy class from catalog + VLM (not human-verified)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CATALOG = REPO / "data/curated/catalog/events.jsonl"
VLM = REPO / "data/curated/labels/vlm_predictions.jsonl"

CONTEXT_FOR_EQUIPMENT = {
    "Section Insulator": "Section insulator",
    "Overlap": "Overlap",
    "Neutral Section": "Phase break (neutral section)",
}


def load_events() -> dict[str, dict]:
    out: dict[str, dict] = {}
    for line in CATALOG.read_text().splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        out[r["event_id"]] = r
    return out


def load_vlm() -> list[dict]:
    rows = []
    for line in VLM.read_text().splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def best_arc_by_context(vlm: list[dict], events: dict[str, dict]) -> dict[str, tuple[str, float, str]]:
    best: dict[str, tuple[str, float, str]] = {}
    for r in sorted(vlm, key=lambda x: -(x.get("confidence") or 0)):
        if not r.get("arc"):
            continue
        ev = events.get(r["event_id"])
        if not ev:
            continue
        ctx = ev.get("context_label") or ""
        if ctx not in best:
            best[ctx] = (r["event_id"], float(r.get("confidence") or 0), ev.get("left_jpg") or "")
    return best


def best_no_arc(vlm: list[dict], events: dict[str, dict], n: int = 12) -> list[tuple[str, float, str, str]]:
    picks: list[tuple[str, float, str, str]] = []
    for r in sorted(vlm, key=lambda x: -(x.get("confidence") or 0)):
        if r.get("arc"):
            continue
        ev = events.get(r["event_id"])
        if not ev:
            continue
        picks.append(
            (
                r["event_id"],
                float(r.get("confidence") or 0),
                ev.get("context_label") or "",
                ev.get("left_jpg") or "",
            )
        )
        if len(picks) >= n:
            break
    return picks


def main() -> int:
    if not CATALOG.is_file() or not VLM.is_file():
        print("Missing catalog or vlm_predictions; run demo data import first.", file=sys.stderr)
        return 1

    events = load_events()
    vlm = load_vlm()
    by_ctx = best_arc_by_context(vlm, events)
    negs = best_no_arc(vlm, events)

    arc_pos = sum(1 for r in vlm if r.get("arc"))
    print(f"# Auto-picked examples ({len(events)} catalog events, {arc_pos}/{len(vlm)} VLM arc+)\n")
    print("| Class | event_id | conf | frame | status |")
    print("|-------|----------|------|-------|--------|")

    # Sparks 1–4: same pool until human sizes per App. D
    spark_id, spark_conf, spark_path = by_ctx.get("Overlap", ("—", 0, ""))
    for name in ("Normal spark", "Spark", "Excessive spark", "Yellow flame"):
        print(
            f"| {name} | {spark_id} | {spark_conf:.2f} | `{spark_path}` | "
            "candidate — assign spark tier manually (App. D) |"
        )

    for ctx, class_name in CONTEXT_FOR_EQUIPMENT.items():
        eid, conf, path = by_ctx.get(ctx, ("—", 0, ""))
        print(
            f"| {class_name} | {eid} | {conf:.2f} | `{path}` | "
            "candidate — VLM arc + folder context; human verify equipment in frame |"
        )

    for name in ("Arc — short duration", "Arc — long duration"):
        print(f"| {name} | — | — | — | pending — need 燃弧时长 on clip (catalog field empty) |")

    eid, conf, path = by_ctx.get("Overlap", ("—", 0, ""))
    print(
        f"| Arc — other | {eid} | {conf:.2f} | `{path}` | "
        "candidate only if human rejects classes 1–9 on this clip |"
    )

    fp_names = [
        "Tunnel paint / label",
        "Ceiling grid",
        "Black",
        "Lighting",
        "Star",
        "Cloud",
        "Sky",
        "Building",
        "Glare / reflection",
        "Other false positive",
    ]
    for i, fp_name in enumerate(fp_names):
        if i < len(negs):
            eid, conf, ctx, path = negs[i]
            print(
                f"| FP: {fp_name} | {eid} | {conf:.2f} | `{path}` | "
                f"candidate no-arc (VLM); assign App. H cause manually (ctx={ctx}) |"
            )
        else:
            print(f"| FP: {fp_name} | — | — | — | pending human false-alarm example |")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())