import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import {
  LABEL_STUDIO_DEFAULT_PROJECT_TITLE,
  LABEL_STUDIO_PROJECT_ID,
  LABEL_STUDIO_URL,
  REPO_ROOT,
} from "./config.js";

export function labelStudioPythonAvailable(): boolean {
  const python =
    process.env.LABEL_STUDIO_PYTHON ??
    path.join(REPO_ROOT, ".venv-labelstudio", "bin", "python");
  const script = path.join(REPO_ROOT, "ai", "scripts", "labelstudio_import_task.py");
  return fs.existsSync(python) && fs.existsSync(script);
}

export function labelStudioApiConfigured(): boolean {
  return labelStudioPythonAvailable();
}

export function labelStudioImportConfigured(): boolean {
  return labelStudioPythonAvailable();
}

/** @deprecated use labelStudioApiConfigured */
export function labelStudioConfigured(): boolean {
  return labelStudioApiConfigured();
}

export interface LabelStudioProjectOption {
  id: number;
  title: string;
}

export interface LabelStudioProjectsPayload {
  configured: boolean;
  import_ready: boolean;
  label_studio_url: string;
  default_project_title: string;
  default_project_id: number | null;
  projects: LabelStudioProjectOption[];
  error: string | null;
}

function pickDefaultProjectId(projects: LabelStudioProjectOption[]): number | null {
  const defaultMatch = projects.find(
    (p) => p.title.toLowerCase() === LABEL_STUDIO_DEFAULT_PROJECT_TITLE.toLowerCase(),
  );
  let defaultId = defaultMatch?.id ?? null;
  if (defaultId === null && LABEL_STUDIO_PROJECT_ID) {
    const legacy = Number(LABEL_STUDIO_PROJECT_ID);
    if (projects.some((p) => p.id === legacy)) defaultId = legacy;
  }
  if (defaultId === null && projects.length) defaultId = projects[0].id;
  return defaultId;
}

function listProjectsFromLocalDb(): LabelStudioProjectOption[] {
  const dbPath = path.join(REPO_ROOT, "data", "labelstudio", "label_studio.sqlite3");
  if (!fs.existsSync(dbPath)) return [];
  const python =
    process.env.LABEL_STUDIO_PYTHON ??
    path.join(REPO_ROOT, ".venv-labelstudio", "bin", "python");
  if (!fs.existsSync(python)) return [];

  const code = `
import json, sqlite3, sys
con = sqlite3.connect(sys.argv[1])
rows = con.execute("SELECT id, title FROM project ORDER BY title COLLATE NOCASE").fetchall()
print(json.dumps([{"id": int(i), "title": t} for i, t in rows]))
`;
  const result = spawnSync(python, ["-c", code, dbPath], { encoding: "utf8" });
  if (result.status !== 0 || !result.stdout.trim()) return [];
  try {
    return JSON.parse(result.stdout) as LabelStudioProjectOption[];
  } catch {
    return [];
  }
}

export async function listLabelStudioProjects(): Promise<LabelStudioProjectsPayload> {
  const labelStudioUrl = LABEL_STUDIO_URL.replace(/\/$/, "");
  const projects = listProjectsFromLocalDb();
  return {
    configured: labelStudioPythonAvailable(),
    import_ready: labelStudioPythonAvailable(),
    label_studio_url: labelStudioUrl,
    default_project_title: LABEL_STUDIO_DEFAULT_PROJECT_TITLE,
    default_project_id: pickDefaultProjectId(projects),
    projects,
    error: projects.length
      ? null
      : labelStudioPythonAvailable()
        ? "no projects in Label Studio DB"
        : "Label Studio venv missing",
  };
}

export interface ImportedTask {
  taskId: number | null;
  error: string | null;
}

/** Import via Django (Label Studio 1.23 REST API rejects session/legacy tokens). */
export async function importLabelTask(
  projectId: number,
  data: Record<string, string | number>,
): Promise<ImportedTask> {
  const python =
    process.env.LABEL_STUDIO_PYTHON ??
    path.join(REPO_ROOT, ".venv-labelstudio", "bin", "python");
  const script = path.join(REPO_ROOT, "ai", "scripts", "labelstudio_import_task.py");
  if (!fs.existsSync(python) || !fs.existsSync(script)) {
    return { taskId: null, error: "Label Studio venv or import script missing" };
  }

  const result = spawnSync(
    python,
    [script, "--project-id", String(projectId), "--data-json", JSON.stringify(data)],
    { encoding: "utf8", maxBuffer: 10 * 1024 * 1024 },
  );
  const out = (result.stdout || result.stderr || "").trim();
  if (result.status !== 0) {
    return { taskId: null, error: out.slice(0, 500) || `import exited ${result.status}` };
  }
  try {
    const body = JSON.parse(out.split("\n").pop() ?? out) as {
      task_id?: number;
      error?: string | null;
    };
    if (body.error) return { taskId: null, error: body.error };
    return { taskId: body.task_id ?? null, error: null };
  } catch {
    return { taskId: null, error: out.slice(0, 500) };
  }
}
// ---- Reading tasks and annotations from the local Label Studio database ---------------------

const LABEL_STUDIO_DB = path.join(REPO_ROOT, "data", "labelstudio", "label_studio.sqlite3");

/** Reading SQLite needs only the standard library, so any Python will do. */
function sqlitePython(): string {
  const venv =
    process.env.LABEL_STUDIO_PYTHON ?? path.join(REPO_ROOT, ".venv-labelstudio", "bin", "python");
  return fs.existsSync(venv) ? venv : "python3";
}

/** Run a read-only Python snippet against the Label Studio DB; null when there is no DB or it fails. */
function queryLabelStudioDb<T>(code: string, args: string[]): T | null {
  if (!fs.existsSync(LABEL_STUDIO_DB)) return null;
  const result = spawnSync(sqlitePython(), ["-c", code, LABEL_STUDIO_DB, ...args], {
    encoding: "utf8",
    maxBuffer: 10 * 1024 * 1024,
  });
  if (result.status !== 0 || !result.stdout.trim()) return null;
  try {
    return JSON.parse(result.stdout) as T;
  } catch {
    return null;
  }
}

export interface WindowTaskKey {
  eventId: string;
  side: "left" | "right";
  detectionId: string;
  startMs: number;
  endMs: number;
}

/** The task already imported for this camera window, if any: { taskId, projectId }. */
export function findWindowTask(
  key: WindowTaskKey,
  projectId: number,
): { taskId: number; projectId: number } | null {
  const code = `
import json, sqlite3, sys
db, project_id, key = sys.argv[1], int(sys.argv[2]), json.loads(sys.argv[3])
con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
found = None
for task_id, data in con.execute(
    "SELECT id, data FROM task WHERE project_id = ? ORDER BY id DESC", (project_id,)
):
    try:
        d = json.loads(data)
    except Exception:
        continue
    if (
        d.get("event_id") == key["eventId"]
        and d.get("camera_side") == key["side"]
        and d.get("detection_id") == key["detectionId"]
        and d.get("clip_start_ms") == key["startMs"]
        and d.get("clip_end_ms") == key["endMs"]
    ):
        found = {"taskId": task_id, "projectId": project_id}
        break
print(json.dumps(found))
`;
  return queryLabelStudioDb(code, [String(projectId), JSON.stringify(key)]);
}

export interface CorrectionKeyframe {
  frame: number;
  time_ms: number;
  enabled: boolean;
  /** 0-1 fraction of the frame. */
  x: number;
  y: number;
  w: number;
  h: number;
}

export interface CorrectionRegion {
  labels: string[];
  keyframes: CorrectionKeyframe[];
  duration_ms: number | null;
}

/** What a reviewer saved in Label Studio for one detection; keyframe times are relative to the clip start. */
export interface Correction {
  task_id: number;
  project_id: number | null;
  detection_id: string;
  side: "left" | "right" | null;
  clip_start_ms: number | null;
  clip_end_ms: number | null;
  annotator: string | null;
  updated_at: string;
  choices: string[];
  regions: CorrectionRegion[];
}

/**
 * The latest saved (not skipped) annotation of every Label Studio task made for this alarm.
 * Empty when Label Studio has no database here.
 */
export function readCorrectionsForEvent(eventId: string): Correction[] {
  const code = `
import json, sqlite3, sys
db, event_id = sys.argv[1], sys.argv[2]
con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
emails = dict(con.execute("SELECT id, email FROM htx_user"))
out = []
for task_id, project_id, data in con.execute("SELECT id, project_id, data FROM task ORDER BY id"):
    try:
        d = json.loads(data)
    except Exception:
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
    choices, regions = [], []
    for item in result:
        value = item.get("value") or {}
        if item.get("type") == "choices":
            choices += value.get("choices") or []
        elif item.get("type") == "videorectangle":
            duration = value.get("duration")
            regions.append({
                "labels": value.get("labels") or [],
                "duration_ms": round(duration * 1000) if isinstance(duration, (int, float)) else None,
                "keyframes": [
                    {
                        "frame": k.get("frame", 0),
                        "time_ms": round((k.get("time") or 0) * 1000),
                        "enabled": bool(k.get("enabled", True)),
                        "x": (k.get("x") or 0) / 100,
                        "y": (k.get("y") or 0) / 100,
                        "w": (k.get("width") or 0) / 100,
                        "h": (k.get("height") or 0) / 100,
                    }
                    for k in value.get("sequence") or []
                ],
            })
    side = d.get("camera_side")
    out.append({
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
    })
print(json.dumps(out))
`;
  return queryLabelStudioDb<Correction[]>(code, [eventId]) ?? [];
}
