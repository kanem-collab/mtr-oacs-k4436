import { LABEL_STUDIO_URL } from "./config.js";
import { extractRawDetectionClip } from "./detectionClip.js";
import {
  findWindowTask,
  importLabelTask,
  labelStudioImportConfigured,
  listLabelStudioProjects,
} from "./labelStudio.js";
import { videoUrlForLabelStudio } from "./retrain.js";
import type { EventView } from "./types.js";

export interface LabelWindowRequest {
  side: "left" | "right";
  /** Window bounds in source video time (ms). */
  startMs: number;
  endMs: number;
  /** The detection the window is for; one is made up from the window when absent. */
  detectionId: string | null;
  /** Label Studio project; the default project when null. */
  projectId: number | null;
}

export interface LabelWindowResult {
  task_id: number | null;
  project_id: number | null;
  label_studio_url: string;
  reused: boolean;
  error: string | null;
}

/**
 * Send one camera window of an alarm to Label Studio as a task, or return the task already
 * made for the same window, so repeated clicks do not create duplicates.
 */
export async function openWindowInLabelStudio(
  event: EventView,
  req: LabelWindowRequest,
): Promise<LabelWindowResult> {
  const labelStudioUrl = LABEL_STUDIO_URL.replace(/\/$/, "");
  const startMs = Math.max(0, Math.round(req.startMs));
  const endMs = Math.round(req.endMs);
  const fail = (error: string, projectId: number | null = null): LabelWindowResult => ({
    task_id: null,
    project_id: projectId,
    label_studio_url: labelStudioUrl,
    reused: false,
    error,
  });

  if (endMs <= startMs) return fail("end_ms must be after start_ms");
  if (req.projectId !== null && !Number.isInteger(req.projectId)) {
    return fail("label_studio_project_id must be a whole number");
  }
  if (!labelStudioImportConfigured()) {
    return fail("Label Studio import unavailable — run ai/scripts/setup_labelstudio_taxonomy.sh");
  }

  const projectId = req.projectId ?? (await listLabelStudioProjects()).default_project_id;
  if (projectId === null) return fail("no Label Studio project to send to");

  const detectionId = req.detectionId?.trim() || `${req.side}-${startMs}-${endMs}`;
  const key = { eventId: event.event_id, side: req.side, detectionId, startMs, endMs };

  const existing = findWindowTask(key, projectId);
  if (existing) {
    return {
      task_id: existing.taskId,
      project_id: existing.projectId,
      label_studio_url: labelStudioUrl,
      reused: true,
      error: null,
    };
  }

  const source = req.side === "left" ? event.left_mp4 : event.right_mp4;
  if (!source) return fail(`no ${req.side} camera video for this alarm`, projectId);
  const clip = extractRawDetectionClip({
    eventId: event.event_id,
    detectionId,
    side: req.side,
    startMs,
    endMs,
    sourceMp4Rel: source,
  });
  if (!clip) return fail("could not cut the clip for this window", projectId);

  let video: string;
  try {
    video = videoUrlForLabelStudio(clip);
  } catch (err) {
    return fail(err instanceof Error ? err.message : String(err), projectId);
  }

  const imported = await importLabelTask(projectId, {
    event_id: event.event_id,
    task_key: `${event.event_id}:${req.side}:${detectionId}`,
    camera_side: req.side,
    detection_id: detectionId,
    clip_start_ms: startMs,
    clip_end_ms: endMs,
    video,
    fps: 25,
    arc_window: `${req.side} camera · ${(startMs / 1000).toFixed(2)}s–${(endMs / 1000).toFixed(2)}s`,
  });
  if (imported.error) return fail(imported.error, projectId);
  return {
    task_id: imported.taskId,
    project_id: projectId,
    label_studio_url: labelStudioUrl,
    reused: false,
    error: null,
  };
}
