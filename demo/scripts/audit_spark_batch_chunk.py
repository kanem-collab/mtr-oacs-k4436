#!/usr/bin/env python3
"""Audit one chunk of spark batch rows; write JSONL lines to stdout or --out."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
BATCH = "batch-1796877686888"
STAGING = REPO / "data/curated/catalog/alarm_queue_staging" / BATCH
LABELS = REPO / "data/curated/labels/human_labels.jsonl"


def load_jsonl(path: Path) -> dict[str, dict]:
    out: dict[str, dict] = {}
    if not path.exists():
        return out
    for line in path.read_text().splitlines():
        if line.strip():
            r = json.loads(line)
            out[str(r["event_id"])] = r
    return out


def tier_conf(summ: dict) -> float | None:
    v = summ.get("peak_tier_conf")
    return float(v) if v is not None else None


def audit_event(
    eid: str,
    row: dict,
    spark: dict | None,
    equip: dict | None,
    human: dict | None,
) -> dict:
    flags: list[str] = []
    notes: list[str] = []

    if row.get("spark_status") == "error" or spark is None:
        flags.append("pipeline_error")
        if row.get("spark_error"):
            notes.append(str(row["spark_error"])[:200])
        return {
            "event_id": eid,
            "quality": "bad",
            "flags": flags,
            "notes": notes,
            "human_label": (human or {}).get("human_label"),
            "equipment_status": row.get("equipment_status"),
        }

    summ = spark.get("summary") or {}
    detected = bool(summ.get("detected"))
    human_label = (human or {}).get("human_label")
    tc = tier_conf(summ)
    max_spark = summ.get("max_spark_conf")
    if max_spark is not None:
        max_spark = float(max_spark)

    if spark.get("status") != "analyzed":
        flags.append("not_analyzed")
    if spark.get("error"):
        flags.append("spark_error_field")
        notes.append(str(spark["error"])[:200])

    if human_label == "No Arc" and detected:
        flags.append("false_positive_vs_human")
    if human_label == "True Arc" and not detected:
        flags.append("false_negative_vs_human")

    if detected:
        if summ.get("segment_count", 0) == 0:
            flags.append("detected_but_no_segments")
        if tc is not None and tc < 0.55:
            flags.append("low_tier_confidence")
        if max_spark is not None and max_spark < 0.45:
            flags.append("low_spark_confidence")

    point_only = True
    seg_count = 0
    for side in (spark.get("sides") or {}).values():
        if not side:
            continue
        for seg in side.get("segments") or []:
            seg_count += 1
            dur = seg.get("duration_ms")
            if dur is None:
                dur = (seg.get("end_ms") or 0) - (seg.get("start_ms") or 0)
            if dur and dur > 40:
                point_only = False
    if detected and seg_count == 0:
        flags.append("no_segments")
    if detected and seg_count > 0 and point_only:
        flags.append("single_frame_segment_only")

    if row.get("equipment_status") == "error":
        flags.append("equipment_pipeline_error")

    # Playback / media
    playable = False
    for side in (spark.get("sides") or {}).values():
        if side and side.get("video") and side.get("frame_count", 0) > 0:
            playable = True
    if not playable:
        flags.append("no_playable_side")

    serious = {
        "pipeline_error",
        "not_analyzed",
        "spark_error_field",
        "false_positive_vs_human",
        "false_negative_vs_human",
        "detected_but_no_segments",
        "no_segments",
        "no_playable_side",
        "equipment_pipeline_error",
    }
    bad_detection = serious & set(flags)
    if bad_detection:
        quality = "bad"
    elif flags:
        quality = "review"  # soft flags only
    else:
        quality = "good"

    return {
        "event_id": eid,
        "quality": quality,
        "flags": flags,
        "notes": notes,
        "human_label": human_label,
        "detected": detected,
        "peak_tier": summ.get("peak_tier"),
        "peak_tier_conf": tc,
        "max_spark_conf": max_spark,
        "segment_count": summ.get("segment_count"),
        "equipment_status": row.get("equipment_status"),
    }


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--chunk", type=int, required=True, help="0..3")
    p.add_argument("--chunks", type=int, default=4)
    p.add_argument("--out", type=Path)
    args = p.parse_args()

    manifest = json.loads(
        (STAGING.parent / f"{BATCH}.json").read_text(encoding="utf-8")
    )
    rows = sorted(manifest["rows"], key=lambda r: str(r["event_id"]))
    n = len(rows)
    size = (n + args.chunks - 1) // args.chunks
    lo = args.chunk * size
    hi = min(n, lo + size)
    slice_rows = rows[lo:hi]

    sparks = load_jsonl(STAGING / "spark.jsonl")
    equips = load_jsonl(STAGING / "equipment.jsonl")
    humans = load_jsonl(LABELS)

    results = [
        audit_event(
            str(r["event_id"]),
            r,
            sparks.get(str(r["event_id"])),
            equips.get(str(r["event_id"])),
            humans.get(str(r["event_id"])),
        )
        for r in slice_rows
    ]

    lines = [json.dumps(r, ensure_ascii=False) for r in results]
    text = "\n".join(lines) + ("\n" if lines else "")
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    else:
        print(text, end="")

    good = sum(1 for r in results if r["quality"] == "good")
    review = sum(1 for r in results if r["quality"] == "review")
    bad = sum(1 for r in results if r["quality"] == "bad")
    print(
        f"# chunk {args.chunk}: events {lo}-{hi - 1} ({len(slice_rows)}) good={good} review={review} bad={bad}",
        file=__import__("sys").stderr,
    )


if __name__ == "__main__":
    main()