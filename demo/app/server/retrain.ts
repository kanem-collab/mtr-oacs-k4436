import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import {
  LABEL_STUDIO_MEDIA_BASE,
  OACS_MEDIA_TOKEN,
  REPO_ROOT,
  RETRAIN_BATCH_JSONL,
} from "./config.js";
import { importLabelTask, labelStudioConfigured } from "./labelStudio.js";
import type { EventView } from "./types.js";

export interface RetrainRecord {
  status: "queued" | "sent";
  queued_at: string;
  task_id?: number | null;
  label_studio_error?: string | null;
}

/** Record an incorrect detection for the next training batch, and open a Label Studio task when connected. */
export async function flagIncorrectForRetrain(
  event: EventView,
  reviewer: string,
): Promise<RetrainRecord> {
  const queued_at = new Date().toISOString();
  const row = {
    event_id: event.event_id,
    reviewer,
    flagged_at: queued_at,
    model_label: event.model_prediction.label,
    model_version: event.model_prediction.model_version,
    reason: "reviewer_marked_incorrect",
    batch: "next",
    left_jpg: event.left_jpg,
    right_jpg: event.right_jpg,
    left_mp4: event.left_mp4,
    right_mp4: event.right_mp4,
  };
  fs.mkdirSync(path.dirname(RETRAIN_BATCH_JSONL), { recursive: true });
  fs.appendFileSync(RETRAIN_BATCH_JSONL, JSON.stringify(row) + "\n");

  if (!labelStudioConfigured() || !LABEL_STUDIO_MEDIA_BASE || !OACS_MEDIA_TOKEN) {
    return { status: "queued", queued_at, task_id: null, label_studio_error: null };
  }

  const clip = clipForLabeling(event);
  if (!clip) {
    return { status: "queued", queued_at, task_id: null, label_studio_error: "no clip to send" };
  }

  try {
    const pred = event.model_prediction;
    const confidence = Math.round((pred.confidence ?? 0) * 100);
    const when = pred.when ?? "—";
    const hint = pred.evidence
      ? `• ${pred.label} · conf=${confidence} · peak ${when} · ${pred.evidence}`
      : `• ${pred.label} · conf=${confidence} · reviewer marked this detection incorrect in OACS`;
    const imported = await importLabelTask({
      event_id: event.event_id,
      task_key: event.event_id,
      camera_side: clip.side,
      video: mediaUrl(clip.rel),
      fps: 25,
      label_target: `Reviewer marked this detection incorrect. Model said ${pred.label}. Pick one class.`,
      vlm_pass: pred.label,
      vlm_hint: hint,
      arc_window: `${clip.side} camera · peak ${when} · label the best human class.`,
      suggested_class: pred.arc === false ? "False detection" : pred.label,
      vlm_detections: pred.label,
    });
    if (imported.error) {
      return { status: "queued", queued_at, task_id: null, label_studio_error: imported.error };
    }
    return { status: "sent", queued_at, task_id: imported.taskId, label_studio_error: null };
  } catch (err) {
    return {
      status: "queued",
      queued_at,
      task_id: null,
      label_studio_error: err instanceof Error ? err.message : String(err),
    };
  }
}

function mediaUrl(rel: string): string {
  const base = LABEL_STUDIO_MEDIA_BASE.replace(/\/$/, "");
  return `${base}/api/media?path=${encodeURIComponent(rel)}&token=${encodeURIComponent(OACS_MEDIA_TOKEN)}`;
}

function fileExists(rel: string | null): rel is string {
  if (!rel) return false;
  const abs = path.resolve(REPO_ROOT, rel);
  return abs.startsWith(REPO_ROOT + path.sep) && fs.existsSync(abs) && fs.statSync(abs).size > 0;
}

function stillToClip(relJpg: string): string | null {
  const absJpg = path.resolve(REPO_ROOT, relJpg);
  const absMp4 = absJpg.replace(/\.jpe?g$/i, ".clip.mp4");
  if (!fs.existsSync(absMp4)) {
    const result = spawnSync(
      "ffmpeg",
      [
        "-y",
        "-loop",
        "1",
        "-i",
        absJpg,
        "-t",
        "6",
        "-r",
        "25",
        "-vf",
        "scale=640:360",
        "-pix_fmt",
        "yuv420p",
        absMp4,
      ],
      { stdio: "ignore" },
    );
    if (result.status !== 0 || !fs.existsSync(absMp4)) return null;
  }
  return path.relative(REPO_ROOT, absMp4).split(path.sep).join("/");
}

function clipForLabeling(event: EventView): { rel: string; side: "left" | "right" } | null {
  if (fileExists(event.left_mp4)) return { rel: event.left_mp4, side: "left" };
  if (fileExists(event.right_mp4)) return { rel: event.right_mp4, side: "right" };
  if (fileExists(event.left_jpg)) {
    const rel = stillToClip(event.left_jpg);
    if (rel) return { rel, side: "left" };
  }
  if (fileExists(event.right_jpg)) {
    const rel = stillToClip(event.right_jpg);
    if (rel) return { rel, side: "right" };
  }
  return null;
}
