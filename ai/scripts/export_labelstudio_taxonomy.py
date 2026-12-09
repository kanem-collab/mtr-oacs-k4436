#!/usr/bin/env python3
"""Optional: one clip-level label per event (ViViT bootstrap). Primary path is YOLO frame export."""

from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB = REPO_ROOT / "data" / "labelstudio" / "label_studio.sqlite3"
DEFAULT_OUT = REPO_ROOT / "data" / "curated" / "taxonomy" / "labels.jsonl"


def pick_class(result: list[dict]) -> str | None:
    for r in result:
        if r.get("type") == "choices":
            choices = (r.get("value") or {}).get("choices") or []
            if choices:
                return choices[0]
        if r.get("type") != "videorectangle":
            continue
        val = r.get("value") or {}
        labels = val.get("labels") or []
        if labels:
            return labels[0]
    return None


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db", type=Path, default=DEFAULT_DB)
    p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = p.parse_args()
    con = sqlite3.connect(args.db)
    row = con.execute(
        "SELECT id FROM project WHERE title LIKE '%positive classes%' ORDER BY id DESC LIMIT 1"
    ).fetchone()
    if not row:
        print("error: taxonomy project not in DB")
        return 1
    pid = row[0]
    rows = con.execute(
        """
        SELECT t.data, c.result FROM task t
        JOIN task_completion c ON c.task_id = t.id
        WHERE t.project_id = ? AND c.was_cancelled = 0
        """,
        (pid,),
    ).fetchall()
    con.close()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with args.out.open("w", encoding="utf-8") as f:
        for data_raw, res_raw in rows:
            data = json.loads(data_raw)
            label = pick_class(json.loads(res_raw))
            if not label:
                continue
            f.write(json.dumps({"event_id": data.get("event_id"), "label": label}, ensure_ascii=False) + "\n")
            n += 1
    print(f"exported {n} clip labels -> {args.out}")
    return 0 if n else 1


if __name__ == "__main__":
    raise SystemExit(main())