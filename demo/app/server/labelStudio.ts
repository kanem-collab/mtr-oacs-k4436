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

export interface CorrectionKeyframe {
  frame: number;
  time_ms: number;
  enabled: boolean;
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

/** Completed Label Studio tasks for this event (for verification overlay). */
export function readCorrectionsForEvent(eventId: string): Correction[] {
  const dbPath = path.join(REPO_ROOT, "data", "labelstudio", "label_studio.sqlite3");
  if (!fs.existsSync(dbPath)) return [];
  const python =
    process.env.LABEL_STUDIO_PYTHON ??
    path.join(REPO_ROOT, ".venv-labelstudio", "bin", "python");
  if (!fs.existsSync(python)) return [];

  const code = `
import json, sqlite3, sys
db, eid = sys.argv[1], sys.argv[2]
con = sqlite3.connect(db)
out = []
for row in con.execute("""
  SELECT t.id, t.project_id, t.data,
         tc.result, tc.updated_at, u.email
  FROM task t
  JOIN task_completion tc ON tc.task_id = t.id AND tc.was_cancelled = 0
  LEFT JOIN htx_user u ON u.id = tc.completed_by_id
  ORDER BY tc.updated_at DESC
"""):
    try:
        data = json.loads(row[2] or "{}")
    except json.JSONDecodeError:
        continue
    if str(data.get("event_id") or "") != eid:
        continue
    result = json.loads(row[3] or "[]")
    choices = []
    regions = []
    for item in result:
        itype = item.get("type") or ""
        val = item.get("value") or {}
        if itype in ("choices", "taxonomy"):
            choices.extend(val.get("choices") or val.get("taxonomy") or [])
        if itype != "videorectangle":
            continue
        labels = val.get("labels") or []
        kfs = []
        for kf in val.get("sequence") or []:
            t = kf.get("time")
            time_ms = int(float(t) * 1000) if t is not None else int(float(kf.get("frame") or 0) * (1000 / 25))
            kfs.append({
                "frame": int(kf.get("frame") or 0),
                "time_ms": time_ms,
                "enabled": bool(kf.get("enabled", True)),
                "x": float(kf.get("x") or 0) / 100.0,
                "y": float(kf.get("y") or 0) / 100.0,
                "w": float(kf.get("width") or 0) / 100.0,
                "h": float(kf.get("height") or 0) / 100.0,
            })
        regions.append({
            "labels": labels,
            "keyframes": kfs,
            "duration_ms": int(val.get("framesCount") or 0) * 40 if val.get("framesCount") else None,
        })
    side = data.get("camera_side")
    if side not in ("left", "right"):
        side = None
    det = str(data.get("detection_id") or data.get("task_key") or row[0])
    out.append({
        "task_id": row[0],
        "project_id": row[1],
        "detection_id": det,
        "side": side,
        "clip_start_ms": data.get("clip_start_ms"),
        "clip_end_ms": data.get("clip_end_ms"),
        "annotator": row[5],
        "updated_at": row[4],
        "choices": choices,
        "regions": regions,
    })
print(json.dumps(out))
`;
  const result = spawnSync(python, ["-c", code, dbPath, eventId], {
    encoding: "utf8",
    maxBuffer: 10 * 1024 * 1024,
  });
  if (result.status !== 0 || !result.stdout.trim()) return [];
  try {
    return JSON.parse(result.stdout) as Correction[];
  } catch {
    return [];
  }
}