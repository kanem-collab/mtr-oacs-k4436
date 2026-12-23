import fs from "node:fs";
import path from "node:path";
import { spawnSync } from "node:child_process";
import {
  LABEL_STUDIO_MEDIA_BASE,
  LABEL_STUDIO_URL,
  OACS_MEDIA_TOKEN,
  REPO_ROOT,
} from "./config.js";
import { extractRawDetectionClip } from "./detectionClip.js";
import {
  importLabelTask,
  labelStudioImportConfigured,
  listLabelStudioProjects,
} from "./labelStudio.js";
import type { EventView } from "./types.js";

export interface OpenWindowOptions {
  side: "left" | "right";
  startMs: number;
  endMs: number;
  detectionId: string | null;
  projectId: number | null;
}

export interface LabelWindowResult {
  task_id: number | null;
  project_id: number | null;
  label_studio_url: string;
  reused: boolean;
  error: string | null;
}

function fileExists(rel: string | null): rel is string {
  if (!rel) return false;
  const abs = path.resolve(REPO_ROOT, rel);
  return abs.startsWith(REPO_ROOT + path.sep) && fs.existsSync(abs) && fs.statSync(abs).size > 0;
}

function rawMp4ForSide(event: EventView, side: "left" | "right"): string | null {
  const rel = side === "left" ? event.left_mp4 : event.right_mp4;
  return fileExists(rel) ? rel : null;
}

function localFilesVideoUrl(repoRel: string): string {
  let rel = repoRel.replace(/\\/g, "/");
  if (rel.startsWith("data/")) rel = rel.slice(5);
  rel = rel.replace(/^\/+/, "");
  const d = rel.split("/").map(encodeURIComponent).join("/");
  return `/data/local-files/?d=${d}`;
}

function videoUrlForLabelStudio(repoRel: string): string {
  const abs = path.resolve(REPO_ROOT, repoRel);
  const dataRoot = path.resolve(REPO_ROOT, "data");
  if (abs === dataRoot || abs.startsWith(dataRoot + path.sep)) {
    return localFilesVideoUrl(repoRel);
  }
  if (LABEL_STUDIO_MEDIA_BASE && OACS_MEDIA_TOKEN) {
    const base = LABEL_STUDIO_MEDIA_BASE.replace(/\/$/, "");
    return `${base}/api/media?path=${encodeURIComponent(repoRel)}&token=${encodeURIComponent(OACS_MEDIA_TOKEN)}`;
  }
  throw new Error("clip is outside data/; set LABEL_STUDIO_MEDIA_BASE and OACS_MEDIA_TOKEN");
}

function findTaskIdByKey(projectId: number, taskKey: string): number | null {
  const dbPath = path.join(REPO_ROOT, "data", "labelstudio", "label_studio.sqlite3");
  if (!fs.existsSync(dbPath)) return null;
  const python =
    process.env.LABEL_STUDIO_PYTHON ??
    path.join(REPO_ROOT, ".venv-labelstudio", "bin", "python");
  if (!fs.existsSync(python)) return null;

  const code = `
import json, sqlite3, sys
db, pid, key = sys.argv[1], int(sys.argv[2]), sys.argv[3]
con = sqlite3.connect(db)
for row in con.execute("SELECT id, data FROM task WHERE project_id=?", (pid,)):
    try:
        data = json.loads(row[1] or "{}")
    except json.JSONDecodeError:
        continue
    if str(data.get("task_key") or "") == key:
        print(row[0])
        break
`;
  const result = spawnSync(python, ["-c", code, dbPath, String(projectId), taskKey], {
    encoding: "utf8",
  });
  const out = (result.stdout || "").trim();
  if (!out) return null;
  const id = Number(out);
  return Number.isFinite(id) ? id : null;
}

/** Send one camera window to Label Studio, or reuse an existing task for the same detection/window. */
export async function openWindowInLabelStudio(
  event: EventView,
  opts: OpenWindowOptions,
): Promise<LabelWindowResult> {
  const labelStudioUrl = LABEL_STUDIO_URL.replace(/\/$/, "");
  let projectId = opts.projectId;
  if (projectId == null || !Number.isFinite(projectId)) {
    const listed = await listLabelStudioProjects();
    projectId = listed.default_project_id;
  }

  if (!projectId) {
    return {
      task_id: null,
      project_id: null,
      label_studio_url: labelStudioUrl,
      reused: false,
      error: "no Label Studio project selected",
    };
  }

  const detectionId =
    opts.detectionId ?? `window-${opts.side}-${Math.round(opts.startMs)}-${Math.round(opts.endMs)}`;
  const taskKey = `${event.event_id}:${detectionId}`;

  const existingId = findTaskIdByKey(projectId, taskKey);
  if (existingId) {
    return {
      task_id: existingId,
      project_id: projectId,
      label_studio_url: `${labelStudioUrl}/projects/${projectId}/data?task=${existingId}`,
      reused: true,
      error: null,
    };
  }

  if (!labelStudioImportConfigured()) {
    return {
      task_id: null,
      project_id: projectId,
      label_studio_url: labelStudioUrl,
      reused: false,
      error: "Label Studio import unavailable",
    };
  }

  const sourceMp4 = rawMp4ForSide(event, opts.side);
  const clipRel = sourceMp4
    ? extractRawDetectionClip({
        eventId: event.event_id,
        detectionId,
        side: opts.side,
        startMs: opts.startMs,
        endMs: opts.endMs,
        sourceMp4Rel: sourceMp4,
      })
    : null;

  if (!clipRel) {
    return {
      task_id: null,
      project_id: projectId,
      label_studio_url: labelStudioUrl,
      reused: false,
      error: "could not extract window clip",
    };
  }

  const windowLabel = `${opts.side} · ${(opts.startMs / 1000).toFixed(2)}s–${(opts.endMs / 1000).toFixed(2)}s`;
  try {
    const imported = await importLabelTask(projectId, {
      event_id: event.event_id,
      task_key: taskKey,
      detection_id: detectionId,
      camera_side: opts.side,
      clip_start_ms: Math.round(opts.startMs),
      clip_end_ms: Math.round(opts.endMs),
      video: videoUrlForLabelStudio(clipRel),
      fps: 25,
      label_target: "Review this window and annotate.",
      model_summary: "",
      model_hint: "",
      arc_window: windowLabel,
    });
    if (imported.error || !imported.taskId) {
      return {
        task_id: null,
        project_id: projectId,
        label_studio_url: labelStudioUrl,
        reused: false,
        error: imported.error ?? "import failed",
      };
    }
    return {
      task_id: imported.taskId,
      project_id: projectId,
      label_studio_url: `${labelStudioUrl}/projects/${projectId}/data?task=${imported.taskId}`,
      reused: false,
      error: null,
    };
  } catch (err) {
    return {
      task_id: null,
      project_id: projectId,
      label_studio_url: labelStudioUrl,
      reused: false,
      error: err instanceof Error ? err.message : String(err),
    };
  }
}