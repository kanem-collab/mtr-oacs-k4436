import { spawn, spawnSync } from "node:child_process";
import fs from "node:fs";
import fs_p from "node:fs/promises";
import path from "node:path";
import { buildModelPerformance } from "./analytics.js";
import {
  LABEL_STUDIO_MEDIA_BASE,
  OACS_MEDIA_TOKEN,
  REPO_ROOT,
  RETRAIN_BATCH_JSONL,
  RETRAIN_LAST_JOB_JSON,
  RETRAIN_LAST_JOB_LOG,
  RETRAIN_SCHEDULE_JSON,
  RETRAIN_SPARK_SCRIPT,
  SPARK_DETECT_PYTHON,
} from "./config.js";
import { store } from "./store.js";
import type { EventView, RetrainJobStatus, RetrainSchedule } from "./types.js";
import {
  importLabelTask,
  labelStudioImportConfigured,
} from "./labelStudio.js";
import { extractRawDetectionClip, labelStudioVideoFields } from "./detectionClip.js";
import { buildIncorrectLabelStudioTask } from "./labelStudioIncorrectTask.js";
import {
  mtrDemoTargetsFromMinVerified,
  readMtrDemoLabelStudioStats,
} from "./mtrDemoLabelStudio.js";

export interface DetectionVerdictTarget {
  detection_id: string;
  side: "left" | "right";
  /** Source video timeline (ms), not UI playhead after offset. */
  start_ms: number;
  end_ms: number;
  verdict: "correct" | "incorrect";
}

/** Per-detection verdict: raw segment clip to Label Studio on incorrect (no AI hints). */
export async function handleDetectionVerdict(
  event: EventView,
  target: DetectionVerdictTarget,
  reviewer: string,
  labelStudioProjectId: number | null,
  labelStudioProjectTitle: string | null,
): Promise<RetrainRecord | null> {
  if (target.verdict === "correct") return null;

  const queued_at = new Date().toISOString();
  const sourceMp4 = rawMp4ForSide(event, target.side);
  const clipRel = sourceMp4
    ? extractRawDetectionClip({
        eventId: event.event_id,
        detectionId: target.detection_id,
        side: target.side,
        startMs: target.start_ms,
        endMs: target.end_ms,
        sourceMp4Rel: sourceMp4,
      })
    : null;

  const row = {
    event_id: event.event_id,
    detection_id: target.detection_id,
    side: target.side,
    segment_start_ms: target.start_ms,
    segment_end_ms: target.end_ms,
    reviewer,
    flagged_at: queued_at,
    reason: "reviewer_marked_incorrect_detection",
    batch: "next",
    clip_mp4: clipRel,
    left_mp4: event.left_mp4,
    right_mp4: event.right_mp4,
  };
  fs.mkdirSync(path.dirname(RETRAIN_BATCH_JSONL), { recursive: true });
  fs.appendFileSync(RETRAIN_BATCH_JSONL, JSON.stringify(row) + "\n");

  if (!clipRel) {
    return {
      status: "queued",
      queued_at,
      task_id: null,
      label_studio_project_id: labelStudioProjectId,
      label_studio_project_title: labelStudioProjectTitle,
      label_studio_error: "could not extract raw segment clip",
    };
  }

  if (!labelStudioProjectId) {
    return {
      status: "queued",
      queued_at,
      task_id: null,
      label_studio_project_id: null,
      label_studio_project_title: labelStudioProjectTitle,
      label_studio_error: "no Label Studio project selected",
    };
  }

  if (!labelStudioImportConfigured()) {
    return {
      status: "queued",
      queued_at,
      task_id: null,
      label_studio_project_id: labelStudioProjectId,
      label_studio_project_title: labelStudioProjectTitle,
      label_studio_error:
        "Label Studio import unavailable — run ai/scripts/setup_labelstudio_taxonomy.sh",
    };
  }

  const videoMeta = labelStudioVideoFields(clipRel);
  const lsTask = buildIncorrectLabelStudioTask(
    event,
    target,
    videoUrlForLabelStudio(clipRel),
    videoMeta.frames_count,
  );
  try {
    const imported = await importLabelTask(
      labelStudioProjectId,
      lsTask.data,
      lsTask.predictions,
    );
    if (imported.error) {
      return {
        status: "queued",
        queued_at,
        task_id: null,
        label_studio_project_id: labelStudioProjectId,
        label_studio_project_title: labelStudioProjectTitle,
        label_studio_error: imported.error,
      };
    }
    return {
      status: "sent",
      queued_at,
      task_id: imported.taskId,
      label_studio_project_id: labelStudioProjectId,
      label_studio_project_title: labelStudioProjectTitle,
      label_studio_error: null,
    };
  } catch (err) {
    return {
      status: "queued",
      queued_at,
      task_id: null,
      label_studio_project_id: labelStudioProjectId,
      label_studio_project_title: labelStudioProjectTitle,
      label_studio_error: err instanceof Error ? err.message : String(err),
    };
  }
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
    return mediaUrl(repoRel);
  }
  throw new Error("clip is outside data/; set LABEL_STUDIO_MEDIA_BASE and OACS_MEDIA_TOKEN");
}
export interface RetrainRecord {
  status: "queued" | "sent";
  queued_at: string;
  task_id?: number | null;
  label_studio_project_id?: number | null;
  label_studio_project_title?: string | null;
  label_studio_error?: string | null;
}

/** Record an incorrect detection for the next training batch, and open a Label Studio task when connected. */
export async function flagIncorrectForRetrain(
  event: EventView,
  reviewer: string,
  labelStudioProjectId: number | null,
  labelStudioProjectTitle: string | null,
): Promise<RetrainRecord> {
  const queued_at = new Date().toISOString();
  const spark = event.spark_detection;
  const sparkTier =
    spark.summary.peak_tier ??
    (spark.summary.detected ? "Spark" : spark.status === "not_analyzed" ? null : "No spark");
  const row = {
    event_id: event.event_id,
    reviewer,
    flagged_at: queued_at,
    model_label: event.model_prediction.label,
    model_version: event.model_prediction.model_version,
    spark_label: sparkTier,
    spark_model_version: spark.model_version,
    label_studio_project_id: labelStudioProjectId,
    label_studio_project_title: labelStudioProjectTitle,
    reason: "reviewer_marked_incorrect",
    batch: "next",
    left_jpg: event.left_jpg,
    right_jpg: event.right_jpg,
    left_mp4: event.left_mp4,
    right_mp4: event.right_mp4,
  };
  fs.mkdirSync(path.dirname(RETRAIN_BATCH_JSONL), { recursive: true });
  fs.appendFileSync(RETRAIN_BATCH_JSONL, JSON.stringify(row) + "\n");

  if (!labelStudioProjectId) {
    return {
      status: "queued",
      queued_at,
      task_id: null,
      label_studio_project_id: null,
      label_studio_project_title: labelStudioProjectTitle,
      label_studio_error: "no Label Studio project selected",
    };
  }

  if (!labelStudioImportConfigured()) {
    return {
      status: "queued",
      queued_at,
      task_id: null,
      label_studio_project_id: labelStudioProjectId,
      label_studio_project_title: labelStudioProjectTitle,
      label_studio_error:
        "Label Studio import unavailable — run ai/scripts/setup_labelstudio_taxonomy.sh",
    };
  }

  const clip = clipForLabeling(event);
  if (!clip) {
    return {
      status: "queued",
      queued_at,
      task_id: null,
      label_studio_project_id: labelStudioProjectId,
      label_studio_project_title: labelStudioProjectTitle,
      label_studio_error: "no clip to send",
    };
  }

  try {
    const pred = event.model_prediction;
    const sparkDet = event.spark_detection;
    const peakBox =
      sparkDet.sides.left?.peak ?? sparkDet.sides.right?.peak ?? null;
    const sparkConf = Math.round((sparkDet.summary.max_spark_conf ?? 0) * 100);
    const tierConf = Math.round((peakBox?.tier_conf ?? 0) * 100);
    const peakMs = sparkDet.summary.peak_timestamp_ms;
    const peakWhen =
      peakMs != null ? `[t=${(peakMs / 1000).toFixed(2)}s]` : "—";
    const sparkSummary =
      sparkDet.status === "not_analyzed"
        ? "Spark not analyzed"
        : `${sparkDet.summary.peak_tier ?? "No spark"} · spark ${sparkConf}% · tier ${tierConf}% · ${sparkDet.model_version}`;
  const vlmNote =
    pred.arc !== null
      ? `VLM validation: ${pred.label} (${Math.round((pred.confidence ?? 0) * 100)}%) — ${pred.evidence ?? pred.when ?? "no detail"}`
      : "VLM validation not run.";
  const modelSummary = `Spark detection under review — ${sparkSummary}`;
  const hint = `${vlmNote} Reviewer marked this detection incorrect in OACS WebMMI.`;
    const videoMeta = labelStudioVideoFields(clip.rel);
    const imported = await importLabelTask(labelStudioProjectId, {
      event_id: event.event_id,
      task_key: event.event_id,
      camera_side: clip.side,
      video: videoUrlForLabelStudio(clip.rel),
      fps: videoMeta.fps,
      frames_count: videoMeta.frames_count,
      label_target: `Detection incorrect — spark tier ${sparkDet.summary.peak_tier ?? "unknown"}. Pick correction type (required), optional class + box.`,
      model_summary: modelSummary,
      model_hint: hint,
      arc_window: `${clip.side} camera · spark peak ${peakWhen}`,
    });
    if (imported.error) {
      return {
        status: "queued",
        queued_at,
        task_id: null,
        label_studio_project_id: labelStudioProjectId,
        label_studio_project_title: labelStudioProjectTitle,
        label_studio_error: imported.error,
      };
    }
    return {
      status: "sent",
      queued_at,
      task_id: imported.taskId,
      label_studio_project_id: labelStudioProjectId,
      label_studio_project_title: labelStudioProjectTitle,
      label_studio_error: null,
    };
  } catch (err) {
    return {
      status: "queued",
      queued_at,
      task_id: null,
      label_studio_project_id: labelStudioProjectId,
      label_studio_project_title: labelStudioProjectTitle,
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

const DEFAULT_SCHEDULE: RetrainSchedule = {
  enabled: false,
  interval_days: 30,
  min_verified_labels: 200,
  run_when_ready: false,
  last_scheduled_check_at: null,
  next_run_at: null,
};

const DEFAULT_JOB: RetrainJobStatus = {
  running: false,
  started_at: null,
  finished_at: null,
  pid: null,
  exit_code: null,
  log_tail: null,
  smoke: false,
  triggered_by: null,
  error: null,
};

let activeRetrainChild: ReturnType<typeof spawn> | null = null;

function schedulePath(): string {
  return RETRAIN_SCHEDULE_JSON;
}

export function readRetrainSchedule(): RetrainSchedule {
  if (!fs.existsSync(schedulePath())) return { ...DEFAULT_SCHEDULE };
  try {
    return { ...DEFAULT_SCHEDULE, ...JSON.parse(fs.readFileSync(schedulePath(), "utf-8")) };
  } catch {
    return { ...DEFAULT_SCHEDULE };
  }
}

export async function writeRetrainSchedule(schedule: RetrainSchedule): Promise<RetrainSchedule> {
  const normalized: RetrainSchedule = {
    ...schedule,
    interval_days: Math.max(1, Math.round(schedule.interval_days)),
    min_verified_labels: Math.max(1, Math.round(schedule.min_verified_labels)),
    last_scheduled_check_at: new Date().toISOString(),
  };
  if (normalized.enabled && !normalized.next_run_at) {
    normalized.next_run_at = new Date(
      Date.now() + normalized.interval_days * 86400_000,
    ).toISOString();
  }
  await fs_p.mkdir(path.dirname(schedulePath()), { recursive: true });
  await fs_p.writeFile(schedulePath(), JSON.stringify(normalized, null, 2) + "\n");
  return normalized;
}

export function readRetrainJob(): RetrainJobStatus {
  if (!fs.existsSync(RETRAIN_LAST_JOB_JSON)) return { ...DEFAULT_JOB };
  try {
    const disk = JSON.parse(fs.readFileSync(RETRAIN_LAST_JOB_JSON, "utf-8")) as RetrainJobStatus;
    const running = !!activeRetrainChild && disk.running;
    return { ...DEFAULT_JOB, ...disk, running };
  } catch {
    return { ...DEFAULT_JOB };
  }
}

export async function writeRetrainJob(job: RetrainJobStatus): Promise<void> {
  await fs_p.mkdir(path.dirname(RETRAIN_LAST_JOB_JSON), { recursive: true });
  await fs_p.writeFile(RETRAIN_LAST_JOB_JSON, JSON.stringify(job, null, 2) + "\n");
}

function countIncorrectFlags(): number {
  if (!fs.existsSync(RETRAIN_BATCH_JSONL)) return 0;
  return fs
    .readFileSync(RETRAIN_BATCH_JSONL, "utf-8")
    .split("\n")
    .filter((l) => l.trim()).length;
}

/** Drop one flagged segment row when a reviewer removes it from Label Studio. */
export function removeRetrainBatchRowForDetection(eventId: string, detectionId: string): void {
  if (!fs.existsSync(RETRAIN_BATCH_JSONL)) return;
  const kept: string[] = [];
  for (const line of fs.readFileSync(RETRAIN_BATCH_JSONL, "utf-8").split("\n")) {
    const t = line.trim();
    if (!t) continue;
    try {
      const row = JSON.parse(t) as { event_id?: string; detection_id?: string };
      if (row.event_id === eventId && row.detection_id === detectionId) continue;
    } catch {
      /* keep malformed lines */
    }
    kept.push(t);
  }
  fs.writeFileSync(RETRAIN_BATCH_JSONL, kept.length ? `${kept.join("\n")}\n` : "");
}

export function getRetrainStatus(views: EventView[]) {
  const performance = buildModelPerformance(views);
  const schedule = readRetrainSchedule();
  const raw = readMtrDemoLabelStudioStats();
  const { target_spark, target_fp } = mtrDemoTargetsFromMinVerified(schedule.min_verified_labels);
  const minVerified = schedule.min_verified_labels;
  const labelledTotal = raw.spark_labeled + raw.fp_labeled;
  const mtr_demo = {
    ...raw,
    target_spark,
    target_fp,
    progress_spark: target_spark > 0 ? Math.min(1, raw.spark_labeled / target_spark) : 0,
    progress_fp: target_fp > 0 ? Math.min(1, raw.fp_labeled / target_fp) : 0,
    ready:
      raw.spark_labeled >= target_spark &&
      raw.fp_labeled >= target_fp &&
      labelledTotal >= minVerified,
  };
  const readiness = {
    labelled_total: labelledTotal,
    positives_total: raw.spark_labeled,
    target_min_labels: minVerified,
    target_min_positives: target_spark,
    ready: mtr_demo.ready,
    progress_labels: Math.min(1, labelledTotal / Math.max(1, minVerified)),
    progress_positives: mtr_demo.progress_spark,
  };
  return {
    schedule,
    job: readRetrainJob(),
    readiness,
    mtr_demo,
    vlm_validation: {
      evaluated: performance.evaluated,
      precision: performance.precision,
      recall: performance.recall,
      f1: performance.f1,
    },
    queued_incorrect_count: countIncorrectFlags(),
    min_verified_labels: schedule.min_verified_labels,
  };
}

async function appendJobLog(text: string): Promise<void> {
  await fs_p.mkdir(path.dirname(RETRAIN_LAST_JOB_LOG), { recursive: true });
  await fs_p.appendFile(RETRAIN_LAST_JOB_LOG, text);
}

export async function startRetrainJob(options: {
  smoke?: boolean;
  triggeredBy: RetrainJobStatus["triggered_by"];
}): Promise<RetrainJobStatus> {
  const current = readRetrainJob();
  if (current.running || activeRetrainChild) {
    throw new Error("Retrain job already running");
  }
  if (!fs.existsSync(RETRAIN_SPARK_SCRIPT)) {
    throw new Error(
      `Retrain script missing at ${RETRAIN_SPARK_SCRIPT} (Python worker not yet added)`,
    );
  }

  const smoke = options.smoke === true;
  const started_at = new Date().toISOString();
  const job: RetrainJobStatus = {
    running: true,
    started_at,
    finished_at: null,
    pid: null,
    exit_code: null,
    log_tail: null,
    smoke,
    triggered_by: options.triggeredBy ?? "manual",
    error: null,
  };
  await writeRetrainJob(job);

  const args = [RETRAIN_SPARK_SCRIPT];
  if (smoke) args.push("--smoke");

  const child = spawn(SPARK_DETECT_PYTHON, args, {
    cwd: REPO_ROOT,
    detached: false,
    env: { ...process.env },
  });
  activeRetrainChild = child;
  job.pid = child.pid ?? null;
  await writeRetrainJob(job);
  let logTail = "";
  child.stdout?.on("data", (d) => {
    const text = d.toString();
    logTail = (logTail + text).slice(-4000);
    void appendJobLog(text);
  });
  child.stderr?.on("data", (d) => {
    const text = d.toString();
    logTail = (logTail + text).slice(-4000);
    void appendJobLog(text);
  });
  child.on("exit", async (code) => {
    activeRetrainChild = null;
    const finished = {
      ...job,
      running: false,
      finished_at: new Date().toISOString(),
      exit_code: code,
      log_tail: logTail.trim() || null,
      error: code === 0 ? null : `Retrain exited with code ${code}`,
    };
    await writeRetrainJob(finished);
    await store.log({
      actor: "admin",
      action: "retrain_spark",
      detail: code === 0 ? "success" : finished.error ?? "failed",
    });
  });
  return job;
}

export async function maybeRunScheduledRetrain(views: EventView[]): Promise<void> {
  const schedule = readRetrainSchedule();
  const job = readRetrainJob();
  if (job.running) return;
  const now = Date.now();
  const raw = readMtrDemoLabelStudioStats();
  const { target_spark, target_fp } = mtrDemoTargetsFromMinVerified(schedule.min_verified_labels);
  const labelledTotal = raw.spark_labeled + raw.fp_labeled;
  const mtrReady =
    raw.spark_labeled >= target_spark &&
    raw.fp_labeled >= target_fp &&
    labelledTotal >= schedule.min_verified_labels;
  let shouldRun = false;
  let triggeredBy: "schedule" | "threshold" = "schedule";
  if (schedule.enabled && schedule.next_run_at) {
    const next = Date.parse(schedule.next_run_at);
    if (!Number.isNaN(next) && now >= next) shouldRun = true;
  }
  if (schedule.run_when_ready && mtrReady) {
    shouldRun = true;
    triggeredBy = "threshold";
  }
  if (!shouldRun) return;
  try {
    await startRetrainJob({ smoke: false, triggeredBy });
    const updated = {
      ...schedule,
      last_scheduled_check_at: new Date().toISOString(),
      next_run_at: new Date(now + schedule.interval_days * 86400_000).toISOString(),
    };
    await writeRetrainSchedule(updated);
  } catch (err) {
    console.warn("[retrain] scheduled run skipped:", (err as Error).message);
  }
}