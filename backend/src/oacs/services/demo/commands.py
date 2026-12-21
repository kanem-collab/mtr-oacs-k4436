"""``oacs demo ...`` commands: the operator scripts that used to import the Node demo server's
store (demo/app/scripts/*.ts), run on the backend's store with the same file effects and output.

    oacs demo sync-queue            reset the alarm queue to the five demo samples, list them
    oacs demo clear-queue           take every event out of the alarm queue
    oacs demo validate-detections   check the demo samples' detections and playback videos
"""

import os
from typing import Any

from oacs.services.demo import js
from oacs.services.demo.js import UNDEFINED, get, truthy
from oacs.services.demo.paths import DemoPaths
from oacs.services.demo.samples import DEMO_V21_SAMPLES
from oacs.services.demo.store import DemoStore

_BREAK_LENGTH = 80

# What a command printed, in order: (to standard error?, line).
Output = list[tuple[bool, str]]


def inspect(value: Any, level: int = 0) -> str:
    """Node's ``util.inspect`` (what ``console.log(obj)`` prints) for plain JSON-like values:
    one line when it fits in 80 columns, else one property per line."""
    if isinstance(value, str):
        quote = '"' if "'" in value and '"' not in value else "'"
        return quote + value.replace("\\", "\\\\").replace("\n", "\\n") + quote
    if value is None:
        return "null"
    if value is UNDEFINED:
        return "undefined"
    if isinstance(value, bool | int | float):
        return js.to_string(value)
    if isinstance(value, list):
        if not value:
            return "[]"
        parts = [inspect(v, level + 2) for v in value]
        return _join(parts, "[", "]", level)
    if isinstance(value, dict):
        if not value:
            return "{}"
        parts = [f"{_key(k)}: {inspect(v, level + 2)}" for k, v in value.items()]
        return _join(parts, "{", "}", level)
    return str(value)


def _key(key: Any) -> str:
    text = js.to_string(key)
    return text if text.isidentifier() else inspect(text)


def _join(parts: list[str], open_: str, close: str, level: int) -> str:
    start = len(parts) + level + len(open_) + 10
    total = sum(len(p) for p in parts) + len(parts) + start
    if total <= _BREAK_LENGTH and not any("\n" in p for p in parts):
        return f"{open_} {', '.join(parts)} {close}"
    pad = " " * (level + 2)
    return f"{open_}\n" + ",\n".join(pad + p for p in parts) + f"\n{' ' * level}{close}"


def log_line(*values: Any) -> str:
    """``console.log(a, b, ...)``: strings as they are, everything else inspected."""
    return " ".join(v if isinstance(v, str) else inspect(v) for v in values)


async def sync_queue(store: DemoStore) -> tuple[Output, int]:
    """scripts/sync-demo-queue.ts: reload the files, configure the demo queue, list it."""
    store.reload()
    result = await store.configure_demo_v21_alarm_queue()
    lines: Output = [(False, inspect(result))]
    for v in store.all_views():
        metadata = get(v, "metadata")
        if get(metadata, "in_alarm_queue") is not True:
            continue
        line = log_line(
            get(v, "event_id"),
            get(metadata, "demo_sample"),
            "spark:",
            get(get(v, "spark_detection"), "status"),
            "ohl:",
            get(get(v, "equipment_detection"), "status"),
        )
        lines.append((False, line))
    return lines, 0


async def clear_queue(store: DemoStore) -> tuple[Output, int]:
    """scripts/clear-alarm-queue.ts."""
    store.reload()
    return [(False, inspect(await store.clear_alarm_queue()))], 0


# ---------------------------------------------------------------- validate-detections
# The parts of the web client's mapEventToDetections and playbackMp4ForSide this check uses.


def _side_block(result: Any, side: str) -> Any:
    return get(get(result, "sides"), side)


def _segments(result: Any, side: str) -> list[Any]:
    segs = get(_side_block(result, side), "segments")
    return segs if isinstance(segs, list) else []


def _neutral_box_segment_count(boxes: list[Any]) -> int:
    """buildSegmentsFromNeutralBoxes: runs of box times at most 250 ms apart, two or more."""
    times = sorted({b["timestamp_ms"] for b in boxes if isinstance(b, dict)})
    if not times:
        return 0
    groups: list[list[float]] = [[times[0]]]
    for ts in times[1:]:
        if ts - groups[-1][-1] <= 250:
            groups[-1].append(ts)
        else:
            groups.append([ts])
    count = 0
    for group in groups:
        if len(group) < 2:
            continue
        start = max(0, group[0] - 80)
        if group[-1] + 120 - start >= 120:
            count += 1
    return count


def _equipment_segment_count(view: Any) -> int:
    """equipmentSegmentsForEvent: stored segments, plus ones built from neutral-section boxes
    when no neutral section segment is stored."""
    total = 0
    equipment = get(view, "equipment_detection")
    for side in ("left", "right"):
        block = _side_block(equipment, side)
        stored = _segments(equipment, side)
        has_neutral = any(get(s, "class_name") == "neutral section" for s in stored)
        neutral_boxes = get(block, "neutral_boxes")
        derived = 0
        if not has_neutral and isinstance(neutral_boxes, list) and neutral_boxes:
            derived = _neutral_box_segment_count(neutral_boxes)
        total += len(stored) + derived
    return total


def _non_empty(path: str) -> bool:
    return os.path.exists(path) and os.stat(path).st_size > 0


def playback_mp4_for_side(view: Any, api_side: str) -> Any:
    """playbackMp4ForSide: detection bake, then demo overlay, then the raw clip."""
    raw = get(view, f"{api_side}_mp4")
    spark_result = get(view, "spark_detection")
    equipment = get(view, "equipment_detection")
    spark = get(_side_block(spark_result, api_side), "annotated_video")
    equip = get(_side_block(equipment, api_side), "annotated_video")
    if truthy(spark) and get(spark_result, "status") == "analyzed":
        bake = spark
    elif truthy(equip) and get(equipment, "status") == "analyzed":
        bake = equip
    else:
        bake = js.coalesce(spark, equip)
    if truthy(bake):
        return bake
    playback = get(get(get(view, "metadata"), "playback_mp4"), api_side)
    if truthy(playback):
        return playback
    asset = get(get(view, "assets"), f"{api_side}_mp4")
    if truthy(raw) and truthy(get(asset, "exists")) and not truthy(get(asset, "is_zero_byte")):
        return raw
    return None


async def validate_detections(store: DemoStore) -> tuple[Output, int]:
    """scripts/validate-verification-detections.ts: configures the demo queue (as the script
    did), then checks each demo sample's detections and playback files."""
    paths: DemoPaths = store.paths
    store.reload()
    await store.configure_demo_v21_alarm_queue()
    out: Output = []
    failed = False
    for sample in DEMO_V21_SAMPLES:
        event_id = sample.event_id
        view = store.get_view(event_id)
        if view is None:
            out.append((True, f"FAIL {event_id}: no catalog view"))
            failed = True
            continue
        spark_result = get(view, "spark_detection")
        spark_segs = len(_segments(spark_result, "left")) + len(_segments(spark_result, "right"))
        equipment = get(view, "equipment_detection")
        equip_segs = len(_segments(equipment, "left")) + len(_segments(equipment, "right"))
        equip_ai = _equipment_segment_count(view)
        spark_ai = spark_segs  # every spark segment maps to a spark class
        out.append(
            (
                False,
                f"{event_id}: jsonl sparkSegs={spark_segs} equipSegs={equip_segs} → "
                f"ui ai={spark_ai + equip_ai} (spark={spark_ai} equip={equip_ai})",
            )
        )
        if equip_segs > 0 and equip_ai == 0:
            out.append((True, "  FAIL equipment segments in JSONL but zero equipment bars in UI"))
            failed = True
        primary_view = get(get(view, "metadata"), "demo_primary_view")
        primary = (
            {"left": "L", "right": "R"}.get(primary_view) if isinstance(primary_view, str) else None
        )
        for ui_side, api_side in (("L", "left"), ("R", "right")):
            rel = playback_mp4_for_side(view, api_side)
            if not truthy(rel):
                if ui_side == primary:
                    out.append((True, f"  FAIL primary side {ui_side} has no playback path"))
                    failed = True
                continue
            rel_text = js.to_string(rel)
            abs_path = paths.resolve(rel_text)
            kind = "detection bake" if "detection_videos" in rel_text else "other"
            if not _non_empty(abs_path):
                out.append((True, f"  FAIL {ui_side} playback missing or empty: {rel_text}"))
                failed = True
            else:
                out.append((False, f"  {ui_side} playback OK ({kind}) {rel_text}"))
    if failed:
        return out, 1
    out.append((False, "OK verification detection mapping for demo queue"))
    return out, 0
