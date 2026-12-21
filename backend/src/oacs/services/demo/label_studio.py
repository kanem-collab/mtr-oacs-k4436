"""Label Studio, where reviewers correct detections (labelStudio.ts).

Projects, tasks and saved annotations are read from Label Studio's local SQLite database, read
only, with the same queries the Node server ran in a Python child process. Tasks are created by
``ai/scripts/labelstudio_import_task.py`` in Label Studio's own Python, which is what decides
whether Label Studio counts as set up here.
"""

import asyncio
import json
import os
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from typing import Any

from oacs.services.demo import js
from oacs.services.demo.js import get, truthy
from oacs.services.demo.paths import DemoPaths

# A child process's output is cut off past this, as Node's spawnSync maxBuffer did.
_MAX_OUTPUT = 10 * 1024 * 1024


def python_available(paths: DemoPaths) -> bool:
    return os.path.exists(paths.label_studio_python) and os.path.exists(
        paths.label_studio_import_script
    )


def import_configured(paths: DemoPaths) -> bool:
    return python_available(paths)


def label_studio_url(paths: DemoPaths) -> str:
    url = paths.label_studio_url
    return url[:-1] if url.endswith("/") else url


def _connect_read_only(db: str) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{db}?mode=ro", uri=True)


def _projects_from_db(paths: DemoPaths) -> list[dict[str, Any]]:
    db = paths.label_studio_db
    if not os.path.exists(db) or not os.path.exists(paths.label_studio_python):
        return []
    try:
        with closing(_connect_read_only(db)) as con:
            rows = con.execute("SELECT id, title FROM project ORDER BY title COLLATE NOCASE")
            return [{"id": int(i), "title": t} for i, t in rows.fetchall()]
    except (sqlite3.Error, ValueError, TypeError):
        return []


def _pick_default_project_id(paths: DemoPaths, projects: list[dict[str, Any]]) -> Any:
    wanted = paths.label_studio_default_project_title.lower()
    match = next(
        (p for p in projects if isinstance(p["title"], str) and p["title"].lower() == wanted),
        None,
    )
    default_id = match["id"] if match else None
    if default_id is None and paths.label_studio_project_id:
        legacy = js.to_number(paths.label_studio_project_id)
        if any(p["id"] == legacy for p in projects):
            default_id = legacy
    if default_id is None and projects:
        default_id = projects[0]["id"]
    return default_id


def _list_projects(paths: DemoPaths) -> dict[str, Any]:
    projects = _projects_from_db(paths)
    available = python_available(paths)
    error = None
    if not projects:
        error = "no projects in Label Studio DB" if available else "Label Studio venv missing"
    return {
        "configured": available,
        "import_ready": available,
        "label_studio_url": label_studio_url(paths),
        "default_project_title": paths.label_studio_default_project_title,
        "default_project_id": _pick_default_project_id(paths, projects),
        "projects": projects,
        "error": error,
    }


async def list_projects(paths: DemoPaths) -> dict[str, Any]:
    """The projects tasks can be sent to, and the default one."""
    return await asyncio.to_thread(_list_projects, paths)


# ---------------------------------------------------------------- tasks and annotations


@dataclass(frozen=True)
class WindowTaskKey:
    event_id: str
    side: str
    detection_id: str
    start_ms: Any
    end_ms: Any


def _find_window_task(paths: DemoPaths, key: WindowTaskKey, project_id: Any) -> Any:
    db = paths.label_studio_db
    if not os.path.exists(db):
        return None
    try:
        with closing(_connect_read_only(db)) as con:
            for task_id, data in con.execute(
                "SELECT id, data FROM task WHERE project_id = ? ORDER BY id DESC",
                (int(project_id),),
            ):
                try:
                    d = json.loads(data)
                except Exception:  # noqa: S112 - a task that is not JSON is skipped
                    continue
                if (
                    d.get("event_id") == key.event_id
                    and d.get("camera_side") == key.side
                    and d.get("detection_id") == key.detection_id
                    and d.get("clip_start_ms") == key.start_ms
                    and d.get("clip_end_ms") == key.end_ms
                ):
                    return {"taskId": task_id, "projectId": int(project_id)}
    except (sqlite3.Error, AttributeError, TypeError, ValueError):
        return None
    return None


async def find_window_task(paths: DemoPaths, key: WindowTaskKey, project_id: Any) -> Any:
    """The task already imported for this camera window, if any: {taskId, projectId}."""
    return await asyncio.to_thread(_find_window_task, paths, key, project_id)


def _round(x: float) -> int:
    return round(x)


def _read_corrections(paths: DemoPaths, event_id: str) -> list[dict[str, Any]]:
    db = paths.label_studio_db
    if not os.path.exists(db):
        return []
    try:
        with closing(_connect_read_only(db)) as con:
            emails = dict(con.execute("SELECT id, email FROM htx_user").fetchall())
            out = []
            tasks = con.execute("SELECT id, project_id, data FROM task ORDER BY id").fetchall()
            for task_id, project_id, data in tasks:
                try:
                    d = json.loads(data)
                except Exception:  # noqa: S112 - a task that is not JSON is skipped
                    continue
                if d.get("event_id") != event_id:
                    continue
                ann = con.execute(
                    "SELECT result, completed_by_id, updated_at FROM task_completion"
                    " WHERE task_id = ? AND (was_cancelled IS NULL OR was_cancelled = 0)"
                    " ORDER BY updated_at DESC LIMIT 1",
                    (task_id,),
                ).fetchone()
                if not ann:
                    continue
                result = json.loads(ann[0]) if isinstance(ann[0], str) else (ann[0] or [])
                choices: list[Any] = []
                regions: list[dict[str, Any]] = []
                for item in result:
                    value = item.get("value") or {}
                    if item.get("type") == "choices":
                        choices += value.get("choices") or []
                    elif item.get("type") == "videorectangle":
                        duration = value.get("duration")
                        regions.append(
                            {
                                "labels": value.get("labels") or [],
                                "duration_ms": _round(duration * 1000)
                                if isinstance(duration, int | float)
                                else None,
                                "keyframes": [
                                    {
                                        "frame": k.get("frame", 0),
                                        "time_ms": _round((k.get("time") or 0) * 1000),
                                        "enabled": bool(k.get("enabled", True)),
                                        "x": (k.get("x") or 0) / 100,
                                        "y": (k.get("y") or 0) / 100,
                                        "w": (k.get("width") or 0) / 100,
                                        "h": (k.get("height") or 0) / 100,
                                    }
                                    for k in value.get("sequence") or []
                                ],
                            }
                        )
                side = d.get("camera_side")
                out.append(
                    {
                        "task_id": task_id,
                        "project_id": project_id,
                        "detection_id": str(d.get("detection_id") or ""),
                        "side": side if side in ("left", "right") else None,
                        "clip_start_ms": d.get("clip_start_ms"),
                        "clip_end_ms": d.get("clip_end_ms"),
                        "annotator": emails.get(ann[1]),
                        "updated_at": str(ann[2]),
                        "choices": choices,
                        "regions": regions,
                    }
                )
            return out
    except (sqlite3.Error, AttributeError, TypeError, ValueError, KeyError):
        # The Node server ran this in a child process and answered [] when it failed.
        return []


async def read_corrections(paths: DemoPaths, event_id: str) -> list[dict[str, Any]]:
    """The latest saved (not skipped) annotation of every task made for this alarm."""
    return await asyncio.to_thread(_read_corrections, paths, event_id)


async def run_process(
    command: str, args: list[str], *, cwd: str | None = None
) -> tuple[int | None, str, str]:
    """Run a program to the end: (exit code or None if it could not start, stdout, stderr)."""
    try:
        proc = await asyncio.create_subprocess_exec(
            command,
            *args,
            cwd=cwd,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    except OSError as exc:
        return None, "", str(exc)
    out, err = await proc.communicate()
    return (
        proc.returncode,
        out[:_MAX_OUTPUT].decode("utf-8", "replace"),
        err[:_MAX_OUTPUT].decode("utf-8", "replace"),
    )


async def import_label_task(
    paths: DemoPaths, project_id: Any, data: dict[str, Any]
) -> tuple[Any, str | None]:
    """Create one task through Label Studio's Django models: (task ID, error)."""
    if not python_available(paths):
        return None, "Label Studio venv or import script missing"
    status, stdout, stderr = await run_process(
        paths.label_studio_python,
        [
            paths.label_studio_import_script,
            "--project-id",
            js.to_string(project_id),
            "--data-json",
            js.stringify(data),
        ],
    )
    out = js.trim(stdout or stderr or "")
    if status != 0:
        return None, out[:500] or f"import exited {js.to_string(status)}"
    try:
        body = js.parse(out.split("\n")[-1])
    except ValueError:
        return None, out[:500]
    if truthy(get(body, "error")):
        return None, get(body, "error")
    return js.coalesce(get(body, "task_id"), None), None
