"""Helpers for taxonomy Label Studio task identity (one task per video)."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB = REPO_ROOT / "data" / "labelstudio" / "label_studio.sqlite3"


def task_key_for_video(event_id: str, camera_side: str = "right") -> str:
    eid = str(event_id)
    side = camera_side or "right"
    return eid if side == "right" else f"{eid}_{side}"


def task_key_from_row(data: dict, meta: dict | None = None) -> str | None:
    meta = meta or {}
    k = data.get("task_key")
    if k:
        return str(k)
    eid = data.get("event_id") or meta.get("event_id")
    side = data.get("camera_side") or meta.get("camera_side") or "right"
    pid = data.get("vlm_pass") or meta.get("vlm_pass")
    if eid and pid and "," not in str(pid):
        base = f"{eid}_{pid}"
        return base if side == "right" else f"{base}_{side}"
    if eid:
        return task_key_for_video(str(eid), str(side))
    return None


def load_queued_task_keys(
    db_path: Path = DEFAULT_DB,
    *,
    project_id: int = 4,
    project_title: str | None = "Positive classes (10)",
) -> set[str]:
    if not db_path.is_file():
        return set()
    con = sqlite3.connect(db_path)
    try:
        pid = project_id
        if project_title:
            row = con.execute(
                "SELECT id FROM project WHERE title = ?",
                (project_title,),
            ).fetchone()
            if row:
                pid = row[0]
        keys: set[str] = set()
        for data_raw, meta_raw in con.execute(
            "SELECT data, meta FROM task WHERE project_id = ?",
            (pid,),
        ):
            data = json.loads(data_raw) if data_raw else {}
            meta = json.loads(meta_raw) if meta_raw else {}
            k = task_key_from_row(data, meta)
            if k:
                keys.add(k)
        return keys
    finally:
        con.close()