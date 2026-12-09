#!/usr/bin/env python3
"""Build Label Studio tasks from four-pass VLM output."""

from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import quote

REPO_ROOT = Path(__file__).resolve().parents[2]
sys_path = REPO_ROOT / "ai" / "scripts"
import sys

sys.path.insert(0, str(REPO_ROOT / "ai" / "scripts"))
from labelstudio_media import (  # noqa: E402
    ensure_label_studio_clip,
    validate_for_label_studio,
    video_duration_sec,
)
from labelstudio_taxonomy_queue import load_queued_task_keys, task_key_for_video  # noqa: E402
from vlm_oacs_passes import OACS_PASS_ORDER, PASS_ID_TO_LABEL  # noqa: E402

DEFAULT_PASSES = REPO_ROOT / "data" / "curated" / "labels" / "vlm_oacs_passes.jsonl"
DEFAULT_CATALOG = REPO_ROOT / "data" / "curated" / "catalog" / "events.jsonl"
DEFAULT_OUT = REPO_ROOT / "data" / "labelstudio_taxonomy" / "taxonomy_tasks.json"
CLIP_DIR = REPO_ROOT / "data" / "curated" / "clips" / "taxonomy_label"
_VLM_T_RE = re.compile(r"\[t=([0-9.]+)s\]")


def resolve_media_path(rel: str | None) -> Path | None:
    if not rel:
        return None
    rel = rel.replace("\\", "/")
    p = REPO_ROOT / rel
    return p if p.is_file() else None


def local_files_url_for_ls(repo_rel: str) -> str:
    rel = repo_rel.replace("\\", "/")
    if rel.startswith("data/"):
        rel = rel[len("data/") :]
    rel = rel.lstrip("/")
    return f"/data/local-files/?d={quote(rel, safe='/')}"


def load_catalog() -> dict[str, dict]:
    out: dict[str, dict] = {}
    if not DEFAULT_CATALOG.is_file():
        return out
    for line in DEFAULT_CATALOG.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            out[str(row["event_id"])] = row
    return out


def peak_from_rec(rec: dict) -> float:
    peak = rec.get("peak_time_s")
    if peak is None and rec.get("when"):
        m = _VLM_T_RE.search(rec["when"])
        if m:
            peak = float(m.group(1))
    return float(peak if peak is not None else 1.0)


def parse_quotas(items: list[str]) -> dict[str, int]:
    out: dict[str, int] = {}
    for item in items:
        if "=" not in item:
            raise ValueError(f"bad --quota {item!r}, want pass_id=count")
        pid, raw = item.split("=", 1)
        pid = pid.strip()
        if pid not in PASS_ID_TO_LABEL:
            raise ValueError(f"unknown pass_id {pid!r}")
        out[pid] = int(raw.strip())
    return out


def task_key_for_quota(eid: str, pass_id: str, side: str) -> str:
    base = f"{eid}_{pass_id}"
    return base if side == "right" else f"{base}_{side}"


def resolve_video(rec: dict, catalog: dict[str, dict]) -> tuple[str, Path] | None:
    eid = str(rec["event_id"])
    side = rec.get("camera_side") or "right"
    cat = catalog.get(eid, {})
    mp4_rel = rec.get("source_mp4")
    mp4_path = resolve_media_path(mp4_rel)
    if not mp4_path and cat:
        mp4_rel = cat.get(f"{side}_mp4") or cat.get("right_mp4") or cat.get("left_mp4")
        mp4_path = resolve_media_path(mp4_rel)
    if not mp4_path or not mp4_rel:
        return None
    return mp4_rel.replace("\\", "/"), mp4_path


def best_row_per_pass(rows: list[dict]) -> list[dict]:
    """One VLM row per pass_id (highest confidence) on the same clip."""
    best: dict[str, dict] = {}
    for r in rows:
        pid = str(r.get("pass_id", ""))
        if not pid:
            continue
        prev = best.get(pid)
        if prev is None or (r.get("confidence") or 0) > (prev.get("confidence") or 0):
            best[pid] = r
    return list(best.values())


def select_quota_records(
    records: list[dict],
    quotas: dict[str, int],
    *,
    min_confidence: int,
) -> list[dict]:
    """Top-N per pass by confidence; best row per (event_id, camera_side) within each pass."""
    selected: list[dict] = []
    for pass_id in OACS_PASS_ORDER:
        limit = quotas.get(pass_id)
        if not limit:
            continue
        best: dict[tuple[str, str], dict] = {}
        for rec in records:
            if rec.get("pass_id") != pass_id:
                continue
            if rec.get("detected") is not True:
                continue
            conf = rec.get("confidence")
            if not isinstance(conf, int) or conf < min_confidence:
                continue
            eid = str(rec["event_id"])
            side = rec.get("camera_side") or "right"
            key = (eid, side)
            prev = best.get(key)
            if prev is None or (prev.get("confidence") or 0) < conf:
                best[key] = rec
        ranked = sorted(best.values(), key=lambda r: r.get("confidence") or 0, reverse=True)
        picked = ranked[:limit]
        selected.extend(picked)
        print(f"quota {pass_id}: picked {len(picked)} / {len(ranked)} candidates (limit {limit})")
    return selected


@dataclass
class VideoGroup:
    event_id: str
    camera_side: str
    mp4_rel: str
    mp4_path: Path
    passes: list[dict] = field(default_factory=list)


def resolve_video_for_task(
    mp4_path: Path,
    mp4_rel: str,
    eid: str,
    side: str,
    peak: float,
    *,
    margin: float,
    force_reencode: bool,
    reuse_clips: bool,
    clip_suffix: str = "",
) -> tuple[str, float, float, bool]:
    """Return (video_repo_rel, peak_in_clip, clip_len, clipped)."""
    clip_out = CLIP_DIR / f"{eid}_{side}{clip_suffix}.mp4"
    if reuse_clips:
        if clip_out.is_file() and not validate_for_label_studio(clip_out):
            clip_len = video_duration_sec(clip_out) or margin * 2
            start_guess = max(0.0, peak - margin)
            return clip_out.relative_to(REPO_ROOT).as_posix(), peak - start_guess, clip_len, True
        return mp4_rel, peak, 12.0, False

    clip_len = video_duration_sec(mp4_path) or 12.0
    video_repo = mp4_rel
    peak_in_clip = peak
    cut = ensure_label_studio_clip(
        mp4_path,
        clip_out,
        peak_sec=peak,
        margin_sec=margin,
        force=force_reencode,
    )
    if cut:
        peak_in_clip, clip_len = cut
        video_repo = clip_out.relative_to(REPO_ROOT).as_posix()
        return video_repo, peak_in_clip, clip_len, True
    return video_repo, peak_in_clip, clip_len, False


def build_task_from_pass_rec(
    rec: dict,
    *,
    catalog: dict[str, dict],
    margin: float,
    force_reencode: bool,
    clip_suffix: str,
) -> tuple[dict, bool] | None:
    """Single-class task from one VLM pass row (quota mode)."""
    resolved = resolve_video(rec, catalog)
    if not resolved:
        return None
    mp4_rel, mp4_path = resolved
    eid = str(rec["event_id"])
    pass_id = rec["pass_id"]
    side = rec.get("camera_side") or "right"
    label = rec.get("label") or PASS_ID_TO_LABEL.get(pass_id, "")
    conf = rec.get("confidence")
    peak = peak_from_rec(rec)
    video_repo, peak_in_clip, clip_len, clipped = resolve_video_for_task(
        mp4_path,
        mp4_rel,
        eid,
        side,
        peak,
        margin=margin,
        force_reencode=force_reencode,
        reuse_clips=False,
        clip_suffix=clip_suffix,
    )

    task_key = task_key_for_quota(eid, pass_id, side)
    vlm_hint = f"• {pass_id}: {label} · conf={conf} · peak≈{peak:.2f}s · {rec.get('evidence') or '—'}"
    arc_window = (
        f"Label **{label}** · {side} · ~{clip_len:.1f}s · scrub near {peak_in_clip:.2f}s · draw box on target."
    )
    data = {
        "event_id": eid,
        "task_key": task_key,
        "camera_side": side,
        "video": local_files_url_for_ls(video_repo),
        "fps": 25,
        "label_target": label,
        "vlm_pass": pass_id,
        "vlm_hint": vlm_hint,
        "arc_window": arc_window,
        "suggested_class": label,
    }
    cat = catalog.get(eid, {})
    task = {
        "data": data,
        "meta": {
            "event_id": eid,
            "camera_side": side,
            "vlm_pass": pass_id,
            "label_target": label,
            "context_label": cat.get("context_label"),
            "event_date": cat.get("event_date"),
            "video_path": mp4_rel,
            "clip_path": video_repo,
            "vlm_confidence": conf,
            "vlm_evidence": rec.get("evidence"),
            "suggested_class": label,
        },
    }
    return task, clipped


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--passes-jsonl", type=Path, default=DEFAULT_PASSES)
    p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    p.add_argument("--margin", type=float, default=6.0)
    p.add_argument("--min-confidence", type=int, default=40)
    p.add_argument(
        "--quota",
        action="append",
        metavar="pass_id=count",
        help="Top-N detections by confidence per pass (e.g. spark=1000). Repeatable.",
    )
    p.add_argument(
        "--include-negative",
        action="store_true",
        help="Also enqueue VLM No detections (merged mode only).",
    )
    p.add_argument(
        "--skip-queued",
        action="store_true",
        help="Omit tasks already in Label Studio.",
    )
    p.add_argument(
        "--force-reencode",
        action="store_true",
        help="Re-cut all taxonomy clips.",
    )
    p.add_argument(
        "--reuse-clips",
        action="store_true",
        help="No ffmpeg: use existing taxonomy clip if LS-valid, else full source MP4.",
    )
    args = p.parse_args()

    if args.force_reencode and CLIP_DIR.is_dir():
        for f in CLIP_DIR.glob("*.mp4"):
            f.unlink()

    if not args.passes_jsonl.is_file():
        print(f"error: missing {args.passes_jsonl} — run arc_vlm_oacs_pass_batch.py")
        return 1

    quotas: dict[str, int] = {}
    if args.quota:
        quotas = parse_quotas(args.quota)

    catalog = load_catalog()
    queued_keys: set[str] = set()
    if args.skip_queued:
        queued_keys = load_queued_task_keys()
        print(f"skip-queued: {len(queued_keys)} task_key(s) already in Label Studio")

    all_records: list[dict] = []
    skipped = 0
    for line in args.passes_jsonl.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        if rec.get("pass_id") not in PASS_ID_TO_LABEL:
            skipped += 1
            continue
        all_records.append(rec)

    tasks: list[dict] = []
    skipped_queued = 0
    clipped = 0

    if quotas:
        picked = select_quota_records(all_records, quotas, min_confidence=args.min_confidence)
        by_pass_count: dict[str, int] = {}
        for rec in picked:
            built = build_task_from_pass_rec(
                rec,
                catalog=catalog,
                margin=args.margin,
                force_reencode=args.force_reencode,
                clip_suffix=f"_{rec['pass_id']}",
            )
            if not built:
                skipped += 1
                continue
            task, did_clip = built
            if did_clip:
                clipped += 1
            k = task["data"]["task_key"]
            if k in queued_keys:
                skipped_queued += 1
                continue
            tasks.append(task)
            pid = rec["pass_id"]
            by_pass_count[pid] = by_pass_count.get(pid, 0) + 1
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(tasks, ensure_ascii=False, indent=2), encoding="utf-8")
        print(
            f"wrote {len(tasks)} tasks -> {args.out} "
            f"(skipped {skipped}, already_queued {skipped_queued}, clips {clipped})"
        )
        print("by pass:", dict(sorted(by_pass_count.items())))
        return 0

    # Merged mode: one task per video if any pass is positive.
    groups: dict[tuple[str, str], VideoGroup] = {}
    for rec in all_records:
        detected = rec.get("detected") is True
        if not args.include_negative and not detected:
            skipped += 1
            continue
        conf = rec.get("confidence")
        if detected and isinstance(conf, int) and conf < args.min_confidence:
            skipped += 1
            continue
        eid = str(rec["event_id"])
        pass_id = rec["pass_id"]
        label = rec.get("label") or PASS_ID_TO_LABEL.get(pass_id, "")
        if not label:
            skipped += 1
            continue
        side = rec.get("camera_side") or "right"
        resolved = resolve_video(rec, catalog)
        if not resolved:
            skipped += 1
            continue
        mp4_rel, mp4_path = resolved
        key = (eid, side)
        g = groups.get(key)
        if not g:
            g = VideoGroup(event_id=eid, camera_side=side, mp4_rel=mp4_rel, mp4_path=mp4_path)
            groups[key] = g
        g.passes.append(rec)

    group_items = sorted(groups.items(), key=lambda x: (int(x[0][0]), x[0][1]))
    total_groups = len(group_items)
    for gi, ((eid, side), g) in enumerate(group_items, start=1):
        merged_passes = best_row_per_pass(g.passes)
        positive = [
            r
            for r in merged_passes
            if r.get("detected") is True
            and (not isinstance(r.get("confidence"), int) or r["confidence"] >= args.min_confidence)
        ]
        if not positive and not args.include_negative:
            continue
        task_key = task_key_for_video(eid, side)
        if task_key in queued_keys:
            skipped_queued += 1
            continue
        ref = max(
            positive or merged_passes,
            key=lambda r: (r.get("confidence") if isinstance(r.get("confidence"), int) else 0),
        )
        peak = peak_from_rec(ref)
        video_repo, peak_in_clip, clip_len, did_clip = resolve_video_for_task(
            g.mp4_path,
            g.mp4_rel,
            eid,
            side,
            peak,
            margin=args.margin,
            force_reencode=args.force_reencode,
            reuse_clips=args.reuse_clips,
        )
        if did_clip:
            clipped += 1
        labels_seen: list[str] = []
        pass_lines: list[str] = []
        pass_ids: list[str] = []
        meta_passes: list[dict] = []
        best_label = PASS_ID_TO_LABEL.get(ref["pass_id"], ref.get("label") or "")
        for r in sorted(positive or merged_passes, key=lambda x: x.get("pass_id", "")):
            pid = r["pass_id"]
            lab = r.get("label") or PASS_ID_TO_LABEL.get(pid, "")
            if lab and lab not in labels_seen:
                labels_seen.append(lab)
            c = r.get("confidence")
            pk = peak_from_rec(r)
            pass_ids.append(pid)
            pass_lines.append(
                f"• {lab} ({pid}) · conf={c} · peak≈{pk:.2f}s · {r.get('evidence') or '—'}"
            )
            meta_passes.append(
                {
                    "pass_id": pid,
                    "label": lab,
                    "confidence": c,
                    "peak_time_s": pk,
                    "evidence": r.get("evidence"),
                }
            )
        detections = ", ".join(labels_seen) if labels_seen else "none"
        label_target = f"VLM detections on this clip: {detections}"
        data = {
            "event_id": eid,
            "task_key": task_key,
            "camera_side": side,
            "video": local_files_url_for_ls(video_repo),
            "fps": 25,
            "label_target": label_target,
            "vlm_pass": ", ".join(pass_ids),
            "vlm_hint": "\n".join(pass_lines),
            "arc_window": (
                f"{side} camera · ~{clip_len:.1f}s · peak≈{peak_in_clip:.2f}s · "
                f"label once (human class); VLM flagged: {detections}."
            ),
            "suggested_class": best_label,
            "vlm_detections": detections,
        }
        cat = catalog.get(eid, {})
        tasks.append(
            {
                "data": data,
                "meta": {
                    "event_id": eid,
                    "camera_side": side,
                    "label_target": label_target,
                    "vlm_passes": meta_passes,
                    "context_label": cat.get("context_label"),
                    "event_date": cat.get("event_date"),
                    "video_path": g.mp4_rel,
                    "clip_path": video_repo,
                    "suggested_class": best_label,
                },
            }
        )
        if gi % 25 == 0 or gi == total_groups:
            print(
                f"PROGRESS groups {gi}/{total_groups} tasks_built={len(tasks)} clips={clipped}",
                flush=True,
            )

    try:
        from reorder_taxonomy_queue_by_color import (  # noqa: WPS433
            load_catalog as load_catalog_for_color,
            load_chroma_cache,
            reorder_task_dicts,
            save_chroma_cache,
        )

        cache = load_chroma_cache()
        cat_color = load_catalog_for_color()
        tasks = reorder_task_dicts(tasks, cat_color, cache)
        save_chroma_cache(cache)
    except Exception as exc:
        print(f"note: color sort skipped ({exc})", flush=True)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(tasks, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"wrote {len(tasks)} tasks -> {args.out} "
        f"(skipped_pass_rows {skipped}, already_queued {skipped_queued}, clips {clipped}, "
        f"from {len(groups)} video groups)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())