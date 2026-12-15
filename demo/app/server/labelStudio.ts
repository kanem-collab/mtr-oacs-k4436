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
  predictions?: unknown[],
): Promise<ImportedTask> {
  const python =
    process.env.LABEL_STUDIO_PYTHON ??
    path.join(REPO_ROOT, ".venv-labelstudio", "bin", "python");
  const script = path.join(REPO_ROOT, "ai", "scripts", "labelstudio_import_task.py");
  if (!fs.existsSync(python) || !fs.existsSync(script)) {
    return { taskId: null, error: "Label Studio venv or import script missing" };
  }

  const args = [
    script,
    "--project-id",
    String(projectId),
    "--data-json",
    JSON.stringify(data),
  ];
  if (predictions?.length) {
    args.push("--predictions-json", JSON.stringify(predictions));
  }
  const result = spawnSync(python, args, {
    encoding: "utf8",
    maxBuffer: 10 * 1024 * 1024,
  });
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

export function deleteLabelStudioTask(taskId: number): { deleted: boolean; error: string | null } {
  const python =
    process.env.LABEL_STUDIO_PYTHON ??
    path.join(REPO_ROOT, ".venv-labelstudio", "bin", "python");
  const script = path.join(REPO_ROOT, "ai", "scripts", "labelstudio_delete_task.py");
  if (!fs.existsSync(python) || !fs.existsSync(script)) {
    return { deleted: false, error: "Label Studio venv or delete script missing" };
  }
  const result = spawnSync(python, [script, "--task-id", String(taskId)], {
    encoding: "utf8",
    maxBuffer: 2 * 1024 * 1024,
  });
  const out = (result.stdout || result.stderr || "").trim();
  if (result.status !== 0) {
    return { deleted: false, error: out.slice(0, 500) || `delete exited ${result.status}` };
  }
  try {
    const body = JSON.parse(out.split("\n").pop() ?? out) as {
      deleted?: boolean;
      error?: string | null;
    };
    if (body.error) return { deleted: false, error: body.error };
    return { deleted: !!body.deleted, error: null };
  } catch {
    return { deleted: false, error: out.slice(0, 500) };
  }
}