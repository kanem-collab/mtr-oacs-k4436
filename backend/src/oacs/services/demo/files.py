"""Small CSV files the demo pages show: model metrics (modelPerformanceTiers.ts) and the media
issues list (GET /issues)."""

import os
import re
from typing import Any

from oacs.services.demo import js
from oacs.services.demo.js import UNDEFINED, get
from oacs.services.demo.paths import DemoPaths

# ---------------------------------------------------------------- model performance


def _read_text(path: str) -> str:
    # The Node server read files as UTF-8 and kept a byte order mark; so does this.
    # newline="": keep \r\n as it is; the Node server split on "\n" alone.
    with open(path, encoding="utf-8", errors="replace", newline="") as f:
        return f.read()


def _read_csv(paths: DemoPaths, name: str) -> list[dict[str, Any]]:
    """A small CSV without quoting; the last column may contain commas."""
    text = _read_text(os.path.join(paths.model_performance_dir, name))
    lines = [line for line in re.split(r"\r?\n", text) if js.trim(line)]
    head = [js.trim(h) for h in lines[0].split(",")]
    rows = []
    for line in lines[1:]:
        cells = line.split(",")
        row: dict[str, Any] = {}
        for i, h in enumerate(head):
            if i == len(head) - 1:
                value = ",".join(cells[i:])
            else:
                value = cells[i] if i < len(cells) else ""
            row[h] = js.trim(value)
        rows.append(row)
    return rows


def _read_meta(paths: DemoPaths, name: str) -> dict[str, Any]:
    meta: dict[str, Any] = {}
    for r in _read_csv(paths, name):
        meta[js.property_key(get(r, "key"))] = get(r, "value")
    return meta


def _num(value: Any) -> float:
    return js.to_number(value)


def _read_right_wrong(paths: DemoPaths, name: str) -> list[dict[str, Any]]:
    return [
        {"group": get(r, "group"), "right": _num(get(r, "right")), "wrong": _num(get(r, "wrong"))}
        for r in _read_csv(paths, name)
    ]


def held_out_metrics(paths: DemoPaths) -> dict[str, Any]:
    m = _read_meta(paths, "dummy_held_out_meta.csv")
    return {
        "is_sample": m.get("is_sample", UNDEFINED) != "false",
        "preliminary": m.get("preliminary", UNDEFINED) == "true",
        "model": m.get("model", UNDEFINED),
        "dataset_note": m.get("dataset_note", UNDEFINED),
        "overall": {
            "spark_f1": _num(m.get("spark_f1", UNDEFINED)),
            "spark_map50": _num(m.get("spark_map50", UNDEFINED)),
            "ohl_f1": _num(m.get("ohl_f1", UNDEFINED)),
            "ohl_map50": _num(m.get("ohl_map50", UNDEFINED)),
        },
        "per_class": [
            {
                "group": get(r, "group"),
                "name": get(r, "name"),
                "precision": _num(get(r, "precision")),
                "recall": _num(get(r, "recall")),
                "f1": _num(get(r, "f1")),
                "train_images": _num(get(r, "train_images")),
            }
            for r in _read_csv(paths, "dummy_held_out_per_class.csv")
        ],
        "right_wrong": _read_right_wrong(paths, "dummy_held_out_right_wrong.csv"),
        "target_images_per_class": _num(m.get("target_images_per_class", UNDEFINED)),
    }


def live_metrics(paths: DemoPaths) -> dict[str, Any]:
    m = _read_meta(paths, "dummy_live_meta.csv")
    right_wrong = _read_right_wrong(paths, "dummy_live_right_wrong.csv")
    reviewed: float = 0
    for r in right_wrong:
        reviewed = reviewed + r["right"] + r["wrong"]
    return {
        "is_sample": m.get("is_sample", UNDEFINED) != "false",
        "reviewed_detections": reviewed,
        "right_wrong": right_wrong,
        "incorrect_reasons": [
            {"reason": get(r, "reason"), "count": _num(get(r, "count"))}
            for r in _read_csv(paths, "dummy_live_incorrect_reasons.csv")
        ],
    }


# ---------------------------------------------------------------- media issues


def media_issues(paths: DemoPaths) -> dict[str, Any]:
    """The media issues CSV as rows keyed by its header, each with a ``key`` (its index)."""
    path = paths.media_issues_csv
    if not os.path.exists(path):
        return {"csv": "", "rows": []}
    header, *lines = js.trim(_read_text(path)).split("\n")
    cols = header.split(",")
    rows = []
    for i, line in enumerate(line for line in lines if line):
        cells = line.split(",")
        row: dict[str, Any] = {"key": str(i)}
        for idx, c in enumerate(cols):
            row[c] = cells[idx] if idx < len(cells) else ""
        rows.append(row)
    return {"rows": rows}
