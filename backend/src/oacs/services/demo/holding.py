"""The holding area: atypical events wait here until a group has enough similar samples to
release into the next retrain batch (holding.ts). Kept in data/curated/retraining/holding.json.
"""

import os
from typing import Any

from oacs.services.demo import js
from oacs.services.demo.js import get, truthy
from oacs.services.demo.paths import DemoPaths
from oacs.services.demo.store import write_text_atomic

HOLDING_MIN_ALLOWED = 8
HOLDING_MAX_ALLOWED = 10
# Low spark-tier confidence stands in for "atypical" until similarity grouping exists.
ATYPICAL_CONF_BELOW = 0.5


def clamp_threshold(n: Any) -> float:
    return js.js_min(
        HOLDING_MAX_ALLOWED, js.js_max(HOLDING_MIN_ALLOWED, js.js_round(js.to_number(n)))
    )


def group_of(view: Any) -> Any:
    s = get(get(view, "spark_detection"), "summary")
    return js.coalesce(get(s, "peak_tier"), "Spark" if truthy(get(s, "detected")) else "No spark")


class Holding:
    def __init__(self, paths: DemoPaths) -> None:
        self.path = os.path.join(paths.retraining_dir, "holding.json")
        self.paths = paths

    def _read(self) -> dict[str, Any]:
        try:
            with open(self.path, encoding="utf-8", errors="replace") as f:
                d = js.parse(f.read())
            if js.nullish(d):
                raise TypeError("no holding file")
            return {
                "threshold": clamp_threshold(js.coalesce(get(d, "threshold"), HOLDING_MIN_ALLOWED)),
                "items": js.coalesce(get(d, "items"), []),
            }
        except (OSError, ValueError, TypeError):
            return {"threshold": HOLDING_MIN_ALLOWED, "items": []}

    def _write(self, f: dict[str, Any]) -> None:
        write_text_atomic(self.path, js.stringify(f, 2) + "\n")

    def state(self) -> dict[str, Any]:
        """``{threshold, min, max, total, groups}``: groups largest first."""
        f = self._read()
        by_group: dict[Any, list[Any]] = {}
        for it in f["items"]:
            by_group.setdefault(_hashable(get(it, "group")), []).append(it)
        groups = [
            {
                "group": get(items[0], "group"),
                "items": items,
                "count": len(items),
                "ready": len(items) >= js.to_number(f["threshold"]),
            }
            for items in by_group.values()
        ]
        groups.sort(key=lambda g: -g["count"])
        return {
            "threshold": f["threshold"],
            "min": HOLDING_MIN_ALLOWED,
            "max": HOLDING_MAX_ALLOWED,
            "total": len(f["items"]),
            "groups": groups,
        }

    def set_threshold(self, n: float) -> dict[str, Any]:
        f = self._read()
        f["threshold"] = clamp_threshold(n)
        self._write(f)
        return self.state()

    def add(self, views: list[dict[str, Any]], event_ids: list[str], by: str, reason: str) -> int:
        f = self._read()
        have = {get(i, "event_id") for i in f["items"] if _is_hashable(get(i, "event_id"))}
        by_id = {get(v, "event_id"): v for v in views}
        added = 0
        for event_id in event_ids:
            v = by_id.get(event_id)
            if v is None or event_id in have:
                continue
            summary = get(get(v, "spark_detection"), "summary")
            f["items"].append(
                {
                    "event_id": event_id,
                    "group": group_of(v),
                    "reason": reason,
                    "confidence": js.coalesce(get(summary, "peak_tier_conf"), None),
                    "added_at": js.iso_now(),
                    "added_by": by,
                }
            )
            have.add(event_id)
            added += 1
        self._write(f)
        return added

    def scan_atypical(self, views: list[dict[str, Any]], by: str) -> int:
        """Hold every analysed, still-unverified event whose spark-tier confidence is low."""
        ids = []
        for v in views:
            c = get(get(get(v, "spark_detection"), "summary"), "peak_tier_conf")
            if (
                get(v, "verification_status") == "unverified"
                and isinstance(c, int | float)
                and not isinstance(c, bool)
                and c < ATYPICAL_CONF_BELOW
            ):
                ids.append(v["event_id"])
        return self.add(views, ids, by, "low_confidence")

    def remove(self, event_id: str) -> bool:
        f = self._read()
        remaining = [i for i in f["items"] if get(i, "event_id") != event_id]
        if len(remaining) == len(f["items"]):
            return False
        self._write({**f, "items": remaining})
        return True

    def release(self, views: list[dict[str, Any]], group: str, by: str) -> int | None:
        """Move a ready group into the next retrain batch: how many, or None if not ready."""
        f = self._read()
        items = [i for i in f["items"] if get(i, "group") == group]
        if js.less_than(len(items), f["threshold"]):
            return None
        by_id = {get(v, "event_id"): v for v in views}
        released_at = js.iso_now()
        rows = []
        for it in items:
            v = by_id.get(get(it, "event_id")) if _is_hashable(get(it, "event_id")) else None
            if v is None:
                continue
            rows.append(
                js.stringify(
                    {
                        "event_id": v["event_id"],
                        "reviewer": by,
                        "flagged_at": released_at,
                        "model_label": get(get(v, "model_prediction"), "label"),
                        "spark_label": get(it, "group"),
                        "reason": "atypical_batch_release",
                        "batch": "next",
                        "left_jpg": get(v, "left_jpg"),
                        "right_jpg": get(v, "right_jpg"),
                        "left_mp4": get(v, "left_mp4"),
                        "right_mp4": get(v, "right_mp4"),
                    }
                )
            )
        batch = self.paths.retrain_batch_jsonl
        os.makedirs(os.path.dirname(batch), exist_ok=True)
        if rows:
            with open(batch, "a", encoding="utf-8", newline="") as out:
                out.write("\n".join(rows) + "\n")
        self._write({**f, "items": [i for i in f["items"] if get(i, "group") != group]})
        return len(items)


def _is_hashable(value: Any) -> bool:
    try:
        hash(value)
    except TypeError:
        return False
    return True


def _hashable(value: Any) -> Any:
    return value if _is_hashable(value) else repr(value)
