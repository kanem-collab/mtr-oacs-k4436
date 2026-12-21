import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import cors from "cors";
import express from "express";
import multer from "multer";
import {
  DEMO_ALARM_QUEUE_EVENT_IDS,
  DEMO_UPLOADS_DIR,
  IMPORTER_SCRIPT,
  LABEL_STUDIO_URL,
  MEDIA_ISSUES_CSV,
  PORT,
  REPO_ROOT,
  SERVE_ROOTS,
  OACS_EQUIPMENT_CONF_MIN,
  OACS_SPARK_CONF_MIN,
} from "./config.js";
import { listLabelStudioProjects, readCorrectionsForEvent } from "./labelStudio.js";
import { openWindowInLabelStudio } from "./labelWindow.js";
import {
  batchAiJob,
  getLatestStagingBatch,
  importStagingToAlarmQueue,
  readStagingBatch,
  startBatchAiDetection,
  updateStagingSelection,
} from "./batchAi.js";
import {
  addToHolding,
  getHolding,
  releaseGroup,
  removeFromHolding,
  scanAtypical,
  setHoldingThreshold,
} from "./holding.js";
import { handleDetectionVerdict, type DetectionVerdictTarget } from "./retrain.js";
import {
  getRetrainStatus,
  maybeRunScheduledRetrain,
  readRetrainSchedule,
  startRetrainJob,
  writeRetrainSchedule,
} from "./retrain.js";
import { buildModelPerformance, buildStats } from "./analytics.js";
import { getHeldOutMetrics, getLiveMetrics } from "./modelPerformanceTiers.js";
import { equipment } from "./equipment.js";
import { spark } from "./spark.js";
import { generateExport, persistExport, type ExportName } from "./exports.js";
import { store } from "./store.js";
import { opmsAlarms } from "./opmsAlarms.js";
import { buildStationTrend } from "./stationTrend.js";
import { reportFilename, stationReportCsv, stationReportHtml, stationReportPdf } from "./stationReport.js";
import {
  buildCatalogRecords,
  getUploadBatch,
  stageUploads,
  type UploadImportGroup,
} from "./uploads.js";
import { vlm } from "./vlm.js";
import type { ArcSegment, EquipmentDetectionResult, EventView, SparkDetectionResult } from "./types.js";

process.on("unhandledRejection", (reason) => {
  console.error("[oacs] unhandled rejection:", reason);
});
process.on("uncaughtException", (err) => {
  console.error("[oacs] uncaught exception (server stays up):", err);
});

store.load();
void store.configureDemoV21AlarmQueue().then((r) => {
  console.log(
    `[oacs] loaded ${store.catalog.size} events; demo alarm queue: ${r.queue_size}`,
  );
});

const app = express();
app.use(cors());
app.use(express.json({ limit: "2mb" }));

void maybeRunScheduledRetrain(store.allViews());
setInterval(() => {
  void maybeRunScheduledRetrain(store.allViews());
}, 60 * 60 * 1000);

const DEFAULT_REVIEWER = "demo-user";
const uploadTmpDir = path.join(DEMO_UPLOADS_DIR, "_tmp");
fs.mkdirSync(uploadTmpDir, { recursive: true });
const upload = multer({
  storage: multer.diskStorage({
    destination: (_req, _file, cb) => cb(null, uploadTmpDir),
    filename: (_req, file, cb) => {
      const safe = file.originalname.replace(/[^\w.\- ]+/g, "_").replace(/\s+/g, "_");
      cb(null, `${Date.now()}_${Math.random().toString(16).slice(2)}_${safe}`);
    },
  }),
  limits: {
    fileSize: 2 * 1024 * 1024 * 1024,
    files: 80,
  },
});

// ---------------- filtering ----------------

function splitCsv(value: unknown): string[] {
  if (typeof value !== "string" || !value) return [];
  return value.split(",").map((s) => s.trim()).filter(Boolean);
}

function sparkFilterBucket(v: EventView): string {
  const s = v.spark_detection;
  if (s.status === "not_analyzed") return "Not analyzed";
  if (s.status === "error") return "Error";
  if (!s.summary.detected) return "No spark";
  return s.summary.peak_tier ?? "Spark";
}

function applyFilters(views: EventView[], q: express.Request["query"]): EventView[] {
  const catalogMode = q.catalog as string | undefined;
  const search = (q.search as string)?.toLowerCase().trim();
  const contexts = splitCsv(q.context);
  const status = q.status as string | undefined;
  const completeness = q.completeness as string | undefined;
  const ohl = q.ohl as string | undefined;
  const spark = q.spark as string | undefined;
  const predictions = splitCsv(q.prediction);
  const humanLabels = splitCsv(q.human_label);
  const hasArc = q.hasArc === "true";
  const dateFrom = q.dateFrom as string | undefined;
  const dateTo = q.dateTo as string | undefined;

  return views.filter((v) => {
    // Alarm queue is opt-in: only rows with in_alarm_queue === true (Admin import or demo reset).
    if (catalogMode !== "all" && v.metadata.in_alarm_queue !== true) return false;
    if (search && !v.event_id.toLowerCase().includes(search)) return false;
    if (contexts.length && !contexts.includes(v.context_label)) return false;
    if (status === "verified" && v.verification_status !== "verified") return false;
    if (status === "unverified" && v.verification_status !== "unverified") return false;
    if (completeness === "complete" && !v.media_complete) return false;
    if (completeness === "incomplete" && v.media_complete) return false;
    if (ohl === "not_analyzed" && v.equipment_detection.status !== "not_analyzed") return false;
    if (ohl === "error" && v.equipment_detection.status !== "error") return false;
    if (
      ohl === "detected" &&
      (v.equipment_detection.status !== "analyzed" || !v.equipment_detection.summary.detected)
    ) {
      return false;
    }
    if (
      ohl === "none" &&
      (v.equipment_detection.status !== "analyzed" || v.equipment_detection.summary.detected)
    ) {
      return false;
    }
    if (spark === "not_analyzed" && v.spark_detection.status !== "not_analyzed") return false;
    if (spark === "error" && v.spark_detection.status !== "error") return false;
    if (
      spark === "detected" &&
      (v.spark_detection.status !== "analyzed" || !v.spark_detection.summary.detected)
    ) {
      return false;
    }
    if (
      spark === "none" &&
      (v.spark_detection.status !== "analyzed" || v.spark_detection.summary.detected)
    ) {
      return false;
    }
    if (predictions.length && !predictions.includes(sparkFilterBucket(v))) return false;
    if (humanLabels.length && (!v.human_label || !humanLabels.includes(v.human_label))) {
      return false;
    }
    if (hasArc && v.arc_segments.length === 0) return false;
    if (dateFrom && (!v.event_date || v.event_date < dateFrom)) return false;
    if (dateTo && (!v.event_date || v.event_date > dateTo)) return false;
    return true;
  });
}

function queueSortValue(view: EventView, sortField: string): unknown {
  if (sortField === "spark_peak_conf") {
    return view.spark_detection.summary.max_spark_conf;
  }
  if (sortField === "spark_tier") {
    return view.spark_detection.summary.peak_tier ?? "";
  }
  if (sortField === "event_date" || sortField === "sort_key") {
    const uploadRank = view.source_group === "demo_upload" ? "1" : "0";
    return `${uploadRank}_${(view as any)[sortField] ?? ""}`;
  }
  return (view as any)[sortField];
}

// ---------------- routes ----------------

app.get("/api/health", (_req, res) => {
  res.json({ ok: true, events: store.catalog.size });
});

app.get("/api/events", (req, res) => {
  let views = applyFilters(store.allViews(), req.query);

  const sortField = (req.query.sortField as string) || "sort_key";
  const sortOrder = (req.query.sortOrder as string) === "ascend" ? 1 : -1;
  views.sort((a, b) => {
    const av = queueSortValue(a, sortField);
    const bv = queueSortValue(b, sortField);
    if (av === bv) return 0;
    if (av === null || av === undefined) return 1;
    if (bv === null || bv === undefined) return -1;
    return av < bv ? -sortOrder : sortOrder;
  });

  const page = Math.max(1, Number(req.query.page ?? 1));
  const pageSize = Math.min(200, Math.max(1, Number(req.query.pageSize ?? 20)));
  const total = views.length;
  const start = (page - 1) * pageSize;
  const items = views.slice(start, start + pageSize);
  res.json({ total, page, pageSize, items });
});

app.get("/api/events/:id", (req, res) => {
  const view = store.getView(req.params.id);
  if (!view) return res.status(404).json({ error: "not found" });
  res.json(view);
});

app.delete("/api/events/:id", async (req, res) => {
  const deleted = await store.deleteEvent(req.params.id, DEFAULT_REVIEWER);
  if (!deleted) return res.status(404).json({ error: "not found" });
  res.json({ ok: true, event_id: req.params.id });
});

/** Send one camera window of an alarm to Label Studio, or reuse the task already made for it. */
app.post("/api/events/:id/label-studio-window", async (req, res) => {
  const event = store.getView(req.params.id);
  if (!event) return res.status(404).json({ error: "not found" });
  const side = req.body?.side;
  const startMs = Number(req.body?.start_ms);
  const endMs = Number(req.body?.end_ms);
  if ((side !== "left" && side !== "right") || !Number.isFinite(startMs) || !Number.isFinite(endMs)) {
    return res.status(400).json({ error: "side (left or right), start_ms and end_ms are required" });
  }
  const projectRaw = req.body?.label_studio_project_id;
  const result = await openWindowInLabelStudio(event, {
    side,
    startMs,
    endMs,
    detectionId: typeof req.body?.detection_id === "string" ? req.body.detection_id : null,
    projectId: projectRaw === undefined || projectRaw === null || projectRaw === "" ? null : Number(projectRaw),
  });
  res.json(result);
});

/** What reviewers saved in Label Studio for this alarm, so the Verification page can show the corrected version. */
app.get("/api/events/:id/corrections", (req, res) => {
  if (!store.getView(req.params.id)) return res.status(404).json({ error: "not found" });
  res.json({
    label_studio_url: LABEL_STUDIO_URL.replace(/\/$/, ""),
    corrections: readCorrectionsForEvent(req.params.id),
  });
});

app.get("/api/label-studio/projects", async (_req, res) => {
  res.json(await listLabelStudioProjects());
});

app.post("/api/events/:id/verdict", async (req, res) => {
  const verdict = req.body?.verdict;
  if (verdict !== "correct" && verdict !== "incorrect") {
    return res.status(400).json({ error: "verdict must be correct or incorrect" });
  }
  const detectionRaw = req.body?.detection;
  if (
    !detectionRaw ||
    typeof detectionRaw.detection_id !== "string" ||
    (detectionRaw.side !== "left" && detectionRaw.side !== "right") ||
    !Number.isFinite(Number(detectionRaw.start_ms)) ||
    !Number.isFinite(Number(detectionRaw.end_ms))
  ) {
    return res.status(400).json({
      error: "detection required: { detection_id, side, start_ms, end_ms } in source video time",
    });
  }
  const totalAi = Number(req.body?.total_ai_detections);
  const reviewer = String(req.body?.reviewer || DEFAULT_REVIEWER);
  const existing = store.getView(req.params.id);
  if (!existing) return res.status(404).json({ error: "not found" });

  const catalog = await listLabelStudioProjects();
  let labelStudioProjectId: number | null = null;
  let labelStudioProjectTitle: string | null = null;
  const rawId = req.body?.label_studio_project_id;
  if (rawId !== undefined && rawId !== null && rawId !== "") {
    const id = Number(rawId);
    const match = catalog.projects.find((p) => p.id === id);
    if (match) {
      labelStudioProjectId = match.id;
      labelStudioProjectTitle = match.title;
    }
  }
  if (labelStudioProjectId === null && catalog.default_project_id !== null) {
    labelStudioProjectId = catalog.default_project_id;
    labelStudioProjectTitle =
      catalog.projects.find((p) => p.id === catalog.default_project_id)?.title ??
      catalog.default_project_title;
  }

  const target: DetectionVerdictTarget = {
    detection_id: detectionRaw.detection_id,
    side: detectionRaw.side,
    start_ms: Number(detectionRaw.start_ms),
    end_ms: Number(detectionRaw.end_ms),
    verdict,
  };

  const retrain = await handleDetectionVerdict(
    existing,
    target,
    reviewer,
    labelStudioProjectId,
    labelStudioProjectTitle,
  );
  const view = await store.recordVerdict(
    req.params.id,
    target,
    reviewer,
    retrain,
    Number.isFinite(totalAi) && totalAi > 0 ? totalAi : undefined,
  );
  if (!view) return res.status(404).json({ error: "not found" });
  res.json(view);
});

app.put("/api/events/:id/label", async (req, res) => {
  const { human_label, reviewer } = req.body ?? {};
  const view = await store.setLabel(
    req.params.id,
    human_label ?? null,
    reviewer || DEFAULT_REVIEWER,
  );
  if (!view) return res.status(404).json({ error: "not found" });
  res.json(view);
});

app.put("/api/events/:id/segments", async (req, res) => {
  const { segments, reviewer } = req.body ?? {};
  if (!Array.isArray(segments)) {
    return res.status(400).json({ error: "segments must be an array" });
  }
  const view = await store.setSegments(
    req.params.id,
    segments as ArcSegment[],
    reviewer || DEFAULT_REVIEWER,
  );
  if (!view) return res.status(404).json({ error: "not found" });
  res.json(view);
});

app.post("/api/events/:id/comments", async (req, res) => {
  const { text, author } = req.body ?? {};
  if (!text || !String(text).trim()) {
    return res.status(400).json({ error: "text required" });
  }
  const view = await store.addComment(
    req.params.id,
    author || DEFAULT_REVIEWER,
    String(text).trim(),
  );
  if (!view) return res.status(404).json({ error: "not found" });
  res.json(view);
});

app.get("/api/stats", (_req, res) => {
  res.json(buildStats(store.allViews()));
});

app.get("/api/model-performance/held-out", (_req, res) => {
  res.json(getHeldOutMetrics());
});

app.get("/api/model-performance/live", (_req, res) => {
  res.json(getLiveMetrics());
});

// OACS-198: monthly station alarm trend, from the OPMS alarm export.
app.get("/api/station-trend", (req, res) => {
  const month = typeof req.query.month === "string" ? req.query.month : null;
  const line = typeof req.query.line === "string" ? req.query.line : null;
  res.json(buildStationTrend(opmsAlarms(), { month, line }));
});

app.get("/api/reports/monthly-station", async (req, res) => {
  const month = typeof req.query.month === "string" ? req.query.month : null;
  const line = typeof req.query.line === "string" ? req.query.line : null;
  const format =
    req.query.format === "pdf" ? "pdf" : req.query.format === "html" ? "html" : "csv";
  const trend = buildStationTrend(opmsAlarms(), { month, line });
  await store.log({
    actor: DEFAULT_REVIEWER,
    action: "export",
    detail: reportFilename(trend, format),
  });
  if (format === "pdf") {
    try {
      const pdf = await stationReportPdf(stationReportHtml(trend));
      res.setHeader("Content-Type", "application/pdf");
      res.setHeader("Content-Disposition", `attachment; filename="${reportFilename(trend, "pdf")}"`);
      return res.send(pdf);
    } catch (err) {
      console.error("[oacs] PDF export failed:", err);
      return res.status(500).json({ error: "Could not export the PDF report" });
    }
  }
  if (format === "html") {
    res.setHeader("Content-Type", "text/html; charset=utf-8");
    return res.send(stationReportHtml(trend));
  }
  res.setHeader("Content-Type", "text/csv; charset=utf-8");
  res.setHeader("Content-Disposition", `attachment; filename="${reportFilename(trend, "csv")}"`);
  res.send(stationReportCsv(trend));
});

app.get("/api/model-performance", (_req, res) => {
  res.json(buildModelPerformance(store.allViews()));
});

app.get("/api/issues", (_req, res) => {
  if (!fs.existsSync(MEDIA_ISSUES_CSV)) return res.json({ csv: "", rows: [] });
  const csv = fs.readFileSync(MEDIA_ISSUES_CSV, "utf-8");
  const [header, ...lines] = csv.trim().split("\n");
  const cols = header.split(",");
  const rows = lines.filter(Boolean).map((line, i) => {
    const cells = line.split(",");
    const obj: Record<string, string> = { key: String(i) };
    cols.forEach((c, idx) => (obj[c] = cells[idx] ?? ""));
    return obj;
  });
  res.json({ rows });
});

app.get("/api/activity", (_req, res) => {
  res.json({ entries: [...store.activity].reverse().slice(0, 500) });
});

// ---------------- demo media uploads ----------------

app.post("/api/uploads/demo-media", upload.array("media"), async (req, res) => {
  const files = (req.files ?? []) as Express.Multer.File[];
  if (!files.length) return res.status(400).json({ error: "No media files uploaded" });
  try {
    const batch = await stageUploads(files);
    await store.log({
      actor: DEFAULT_REVIEWER,
      action: "stage_upload",
      detail: `${batch.files.length} file(s) in ${batch.batch_id}`,
    });
    res.json(batch);
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

app.post("/api/uploads/demo-media/import", async (req, res) => {
  const { batch_id, groups } = req.body ?? {};
  if (!batch_id || !Array.isArray(groups)) {
    return res.status(400).json({ error: "batch_id and groups[] are required" });
  }
  const batch = getUploadBatch(batch_id);
  if (!batch) return res.status(404).json({ error: "upload batch not found" });
  const records = buildCatalogRecords(batch, groups as UploadImportGroup[]);
  if (!records.length) return res.status(400).json({ error: "No importable groups" });
  const duplicates = records.filter((r) => store.catalog.has(r.event_id)).map((r) => r.event_id);
  if (duplicates.length) {
    return res.status(409).json({ error: `Duplicate event id(s): ${duplicates.join(", ")}` });
  }
  await store.addCatalogRecords(records);
  await store.log({
    actor: DEFAULT_REVIEWER,
    action: "import_upload",
    detail: `${records.length} event(s) from ${batch_id}`,
  });
  res.json({ ok: true, imported: records.length, event_ids: records.map((r) => r.event_id) });
});

// ---------------- VLM analysis (persistent in-memory worker) ----------------

interface VlmJob {
  running: boolean;
  total: number;
  processed: number;
  lastEvent: string | null;
  startedAt: string | null;
  finishedAt: string | null;
  error: string | null;
}

const vlmJob: VlmJob = {
  running: false,
  total: 0,
  processed: 0,
  lastEvent: null,
  startedAt: null,
  finishedAt: null,
  error: null,
};

/** Pick the playable clip to feed the model (prefer right, fall back to left). */
function analyzableClip(view: EventView | null): string | null {
  if (!view) return null;
  const right = view.assets.right_mp4;
  if (right.exists && !right.is_zero_byte && view.right_mp4) return view.right_mp4;
  const left = view.assets.left_mp4;
  if (left.exists && !left.is_zero_byte && view.left_mp4) return view.left_mp4;
  return null;
}

function analyzableVideos(view: EventView | null): Partial<Record<"left" | "right", string>> {
  const videos: Partial<Record<"left" | "right", string>> = {};
  if (!view) return videos;
  if (view.assets.left_mp4.exists && !view.assets.left_mp4.is_zero_byte && view.left_mp4) {
    videos.left = path.resolve(REPO_ROOT, view.left_mp4);
  }
  if (view.assets.right_mp4.exists && !view.assets.right_mp4.is_zero_byte && view.right_mp4) {
    videos.right = path.resolve(REPO_ROOT, view.right_mp4);
  }
  return videos;
}

function confidenceThresholdFromBody(body: unknown): number | undefined {
  const raw = (body as { confidenceThreshold?: unknown; conf?: unknown } | null)?.confidenceThreshold ??
    (body as { conf?: unknown } | null)?.conf;
  if (raw === undefined || raw === null || raw === "") return undefined;
  const value = Number(raw);
  if (!Number.isFinite(value)) return undefined;
  return Math.max(0.01, Math.min(0.99, value));
}

// Analyze a single event through the resident worker and persist the result.
async function analyzeOne(view: EventView): Promise<EventView | null> {
  const videos = analyzableVideos(view);
  if (!videos.left && !videos.right) throw new Error("No playable media to analyze");
  const pred = await vlm.analyzeEvent(view.event_id, videos);
  const { event_id: _e, ...modelPrediction } = pred;
  return store.upsertPrediction(view.event_id, modelPrediction);
}

function repoRelMedia(absOrRel: string): string {
  const abs = path.isAbsolute(absOrRel) ? absOrRel : path.resolve(REPO_ROOT, absOrRel);
  return path.relative(REPO_ROOT, abs).split(path.sep).join("/");
}

function equipmentBakeBaseVideos(view: EventView): Partial<Record<"left" | "right", string>> {
  const out: Partial<Record<"left" | "right", string>> = {};
  for (const side of ["left", "right"] as const) {
    const rel = view.equipment_detection.sides[side]?.annotated_video;
    if (rel) out[side] = path.resolve(REPO_ROOT, rel);
  }
  return out;
}

function relativizeSparkSide(
  view: EventView,
  side: "left" | "right",
  block: NonNullable<SparkDetectionResult["sides"]["left"]>,
) {
  return {
    ...block,
    video: side === "left" ? view.left_mp4 : view.right_mp4,
    annotated_video: block.annotated_video ? repoRelMedia(block.annotated_video) : block.annotated_video,
    annotated_frames: block.annotated_frames?.map((f) => ({
      ...f,
      image_path: repoRelMedia(f.image_path),
    })),
  };
}

async function analyzeSparkOne(view: EventView): Promise<EventView | null> {
  const videos = analyzableVideos(view);
  if (!videos.left && !videos.right) throw new Error("No playable media to analyze");
  const raw = await spark.analyze(view.event_id, videos, {
    confidenceThreshold: OACS_SPARK_CONF_MIN,
    bakeBaseVideos: equipmentBakeBaseVideos(view),
  });
  const relResult: SparkDetectionResult = {
    ...raw,
    event_id: view.event_id,
    sides: {
      left: raw.sides.left ? relativizeSparkSide(view, "left", raw.sides.left) : undefined,
      right: raw.sides.right ? relativizeSparkSide(view, "right", raw.sides.right) : undefined,
    },
  };
  return store.upsertSparkDetection(view.event_id, relResult);
}

async function analyzeEquipmentOne(
  view: EventView,
  options: { confidenceThreshold?: number } = {},
): Promise<EventView | null> {
  const videos = analyzableVideos(view);
  if (!videos.left && !videos.right) throw new Error("No playable media to analyze");
  const result = await equipment.analyze(view.event_id, videos, {
    confidenceThreshold: options.confidenceThreshold ?? OACS_EQUIPMENT_CONF_MIN,
  });
  const relResult: EquipmentDetectionResult = {
    ...result,
    sides: {
      left: result.sides.left
        ? {
            ...result.sides.left,
            video: view.left_mp4,
            annotated_video: result.sides.left.annotated_video
              ? repoRelMedia(result.sides.left.annotated_video)
              : result.sides.left.annotated_video,
          }
        : undefined,
      right: result.sides.right
        ? {
            ...result.sides.right,
            video: view.right_mp4,
            annotated_video: result.sides.right.annotated_video
              ? repoRelMedia(result.sides.right.annotated_video)
              : result.sides.right.annotated_video,
          }
        : undefined,
    },
  };
  return store.upsertEquipmentDetection(view.event_id, relResult);
}

// Run the VLM on a single event (from the verification page).
app.post("/api/events/:id/run-vlm", async (req, res) => {
  const view = store.getView(req.params.id);
  if (!view) return res.status(404).json({ error: "not found" });
  if (!vlm.isAvailable()) {
    return res.status(500).json({
      error: "VLM worker unavailable. Run ai/scripts/setup_arc_vlm.sh first.",
    });
  }
  try {
    const updated = await analyzeOne(view);
    await store.log({
      actor: DEFAULT_REVIEWER,
      action: "run_vlm_event",
      event_id: view.event_id,
      detail: updated?.model_prediction.label ?? "",
    });
    res.json(updated);
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

// Run the VLM across all unverified events (background, reuses the worker).
app.post("/api/admin/run-vlm", (req, res) => {
  if (vlmJob.running) {
    return res.status(409).json({ ok: false, error: "VLM analysis already running" });
  }
  if (!vlm.isAvailable()) {
    return res.status(500).json({
      ok: false,
      error: "VLM worker unavailable. Run ai/scripts/setup_arc_vlm.sh first.",
    });
  }

  // Only unverified events with a playable clip; reanalyze=true also re-runs
  // events that already have a prediction.
  const reanalyze = req.body?.reanalyze === true;
  const targets: EventView[] = [];
  for (const view of store.allViews()) {
    if (view.verification_status !== "unverified") continue;
    if (!reanalyze && view.model_prediction.arc !== null) continue;
    if (!analyzableVideos(view).left && !analyzableVideos(view).right) continue;
    targets.push(view);
  }

  if (targets.length === 0) {
    return res.json({ ok: true, started: false, total: 0, message: "Nothing to analyze" });
  }

  vlmJob.running = true;
  vlmJob.total = targets.length;
  vlmJob.processed = 0;
  vlmJob.lastEvent = null;
  vlmJob.startedAt = new Date().toISOString();
  vlmJob.finishedAt = null;
  vlmJob.error = null;

  // Respond immediately; process in the background through the resident worker.
  res.json({ ok: true, started: true, total: targets.length });

  void (async () => {
    let lastError: string | null = null;
    for (let i = 0; i < targets.length; i++) {
      const view = targets[i];
      try {
        await analyzeOne(view);
      } catch (e) {
        lastError = `${view.event_id}: ${(e as Error).message}`;
      }
      vlmJob.processed = i + 1;
      vlmJob.lastEvent = view.event_id;
    }
    vlmJob.running = false;
    vlmJob.finishedAt = new Date().toISOString();
    vlmJob.error = lastError;
    await store.log({
      actor: DEFAULT_REVIEWER,
      action: "run_vlm",
      detail: `analyzed ${vlmJob.processed}/${vlmJob.total} events`,
    });
  })();
});

app.get("/api/admin/vlm-status", (_req, res) => {
  res.json({ ...vlmJob, ...vlm.status() });
});

// ---------------- OHL equipment detection (resident YOLO worker) ----------------

interface EquipmentJob {
  running: boolean;
  total: number;
  processed: number;
  lastEvent: string | null;
  startedAt: string | null;
  finishedAt: string | null;
  error: string | null;
}

const equipmentJob: EquipmentJob = {
  running: false,
  total: 0,
  processed: 0,
  lastEvent: null,
  startedAt: null,
  finishedAt: null,
  error: null,
};

app.post("/api/events/:id/run-equipment-detection", async (req, res) => {
  const view = store.getView(req.params.id);
  if (!view) return res.status(404).json({ error: "not found" });
  if (!equipment.isAvailable()) {
    return res.status(500).json({
      error: "OHL detector unavailable. Run ai/scripts/setup_yolo.sh and make sure section/neutral YOLO weights exist.",
    });
  }
  try {
    const confidenceThreshold = confidenceThresholdFromBody(req.body);
    const updated = await analyzeEquipmentOne(view, { confidenceThreshold });
    await store.log({
      actor: DEFAULT_REVIEWER,
      action: "run_equipment_detection_event",
      event_id: view.event_id,
      detail:
        `${updated?.equipment_detection.summary.segment_count ?? 0} segment(s)` +
        (confidenceThreshold !== undefined
          ? ` @ conf ${Math.round(confidenceThreshold * 100)}%`
          : ""),
    });
    res.json(updated);
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

app.post("/api/admin/run-equipment-detection", (req, res) => {
  if (equipmentJob.running) {
    return res.status(409).json({ ok: false, error: "Equipment detection already running" });
  }
  if (!equipment.isAvailable()) {
    return res.status(500).json({
      ok: false,
      error: "OHL detector unavailable. Run ai/scripts/setup_yolo.sh and make sure section/neutral YOLO weights exist.",
    });
  }

  const reanalyze = req.body?.reanalyze === true;
  const confidenceThreshold = confidenceThresholdFromBody(req.body);
  const targets: EventView[] = [];
  for (const view of store.allViews()) {
    if (!reanalyze && view.equipment_detection.status === "analyzed") continue;
    const videos = analyzableVideos(view);
    if (!videos.left && !videos.right) continue;
    targets.push(view);
  }

  if (targets.length === 0) {
    return res.json({ ok: true, started: false, total: 0, message: "Nothing to analyze" });
  }

  equipmentJob.running = true;
  equipmentJob.total = targets.length;
  equipmentJob.processed = 0;
  equipmentJob.lastEvent = null;
  equipmentJob.startedAt = new Date().toISOString();
  equipmentJob.finishedAt = null;
  equipmentJob.error = null;

  res.json({ ok: true, started: true, total: targets.length });

  void (async () => {
    let lastError: string | null = null;
    for (let i = 0; i < targets.length; i++) {
      const view = targets[i];
      try {
        await analyzeEquipmentOne(view, { confidenceThreshold });
      } catch (e) {
        lastError = `${view.event_id}: ${(e as Error).message}`;
      }
      equipmentJob.processed = i + 1;
      equipmentJob.lastEvent = view.event_id;
    }
    equipmentJob.running = false;
    equipmentJob.finishedAt = new Date().toISOString();
    equipmentJob.error = lastError;
    await store.log({
      actor: DEFAULT_REVIEWER,
      action: "run_equipment_detection",
      detail: `analyzed ${equipmentJob.processed}/${equipmentJob.total} events`,
    });
  })();
});

app.get("/api/admin/equipment-detection-status", (_req, res) => {
  res.json({ ...equipmentJob, ...equipment.status() });
});

// ---------------- Spark dual-head detection (resident worker) ----------------

interface SparkJob {
  running: boolean;
  total: number;
  processed: number;
  lastEvent: string | null;
  startedAt: string | null;
  finishedAt: string | null;
  error: string | null;
}

const sparkJob: SparkJob = {
  running: false,
  total: 0,
  processed: 0,
  lastEvent: null,
  startedAt: null,
  finishedAt: null,
  error: null,
};

app.post("/api/events/:id/run-spark-detection", async (req, res) => {
  const view = store.getView(req.params.id);
  if (!view) return res.status(404).json({ error: "not found" });
  if (!spark.isAvailable()) {
    return res.status(500).json({
      error:
        "Spark detector unavailable. Add ai/scripts/spark_detect_server.py and dual-head weights.",
    });
  }
  try {
    const updated = await analyzeSparkOne(view);
    await store.log({
      actor: DEFAULT_REVIEWER,
      action: "run_spark_detection_event",
      event_id: view.event_id,
      detail: updated?.spark_detection.summary.peak_tier ?? "",
    });
    res.json(updated);
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

app.post("/api/admin/run-spark-detection", (req, res) => {
  if (sparkJob.running) {
    return res.status(409).json({ ok: false, error: "Spark detection already running" });
  }
  if (!spark.isAvailable()) {
    return res.status(500).json({
      ok: false,
      error:
        "Spark detector unavailable. Add ai/scripts/spark_detect_server.py and dual-head weights.",
    });
  }

  const reanalyze = req.body?.reanalyze === true;
  const targets: EventView[] = [];
  for (const view of store.allViews()) {
    if (view.verification_status !== "unverified") continue;
    if (!reanalyze && view.spark_detection.status === "analyzed") continue;
    const videos = analyzableVideos(view);
    if (!videos.left && !videos.right) continue;
    targets.push(view);
  }

  if (targets.length === 0) {
    return res.json({ ok: true, started: false, total: 0, message: "Nothing to analyze" });
  }

  sparkJob.running = true;
  sparkJob.total = targets.length;
  sparkJob.processed = 0;
  sparkJob.lastEvent = null;
  sparkJob.startedAt = new Date().toISOString();
  sparkJob.finishedAt = null;
  sparkJob.error = null;

  res.json({ ok: true, started: true, total: targets.length });

  void (async () => {
    let lastError: string | null = null;
    for (let i = 0; i < targets.length; i++) {
      const view = targets[i];
      try {
        await analyzeSparkOne(view);
      } catch (e) {
        lastError = `${view.event_id}: ${(e as Error).message}`;
      }
      sparkJob.processed = i + 1;
      sparkJob.lastEvent = view.event_id;
    }
    sparkJob.running = false;
    sparkJob.finishedAt = new Date().toISOString();
    sparkJob.error = lastError;
    await store.log({
      actor: DEFAULT_REVIEWER,
      action: "run_spark_detection",
      detail: `analyzed ${sparkJob.processed}/${sparkJob.total} events`,
    });
  })();
});

app.get("/api/admin/spark-detection-status", (_req, res) => {
  res.json({ ...sparkJob, ...spark.status() });
});

// ---------------- Batch AI detection (staged → import alarm queue) ----------------

app.post("/api/admin/demo-alarm-queue", async (_req, res) => {
  try {
    const result = await store.configureDemoV21AlarmQueue();
    await store.log({
      actor: DEFAULT_REVIEWER,
      action: "demo_alarm_queue",
      detail: `${result.queue_size} events: ${DEMO_ALARM_QUEUE_EVENT_IDS.join(", ")}`,
    });
    res.json({ ok: true, ...result, event_ids: DEMO_ALARM_QUEUE_EVENT_IDS });
  } catch (e) {
    res.status(500).json({ ok: false, error: (e as Error).message });
  }
});

app.post("/api/admin/clear-alarm-queue", async (_req, res) => {
  try {
    const result = await store.clearAlarmQueue();
    await store.log({
      actor: DEFAULT_REVIEWER,
      action: "clear_alarm_queue",
      detail: `${result.cleared} catalog row(s)`,
    });
    res.json({ ok: true, ...result });
  } catch (e) {
    res.status(500).json({ ok: false, error: (e as Error).message });
  }
});

app.post("/api/admin/batch-ai-detection", (req, res) => {
  if (batchAiJob.running) {
    return res.status(409).json({ ok: false, error: "Batch AI detection already running" });
  }
  try {
    const limitRaw = req.body?.limit;
    const limit =
      typeof limitRaw === "number" && limitRaw > 0
        ? Math.floor(limitRaw)
        : typeof limitRaw === "string" && /^\d+$/.test(limitRaw)
          ? parseInt(limitRaw, 10)
          : undefined;
    const started = startBatchAiDetection(store, {
      runSpark: req.body?.spark !== false,
      runEquipment: req.body?.equipment !== false,
      runVlm: req.body?.vlm === true,
      reanalyze: req.body?.reanalyze === true,
      limit,
    });
    res.json({ ok: true, started: true, ...started });
  } catch (e) {
    res.status(409).json({ ok: false, error: (e as Error).message });
  }
});

app.get("/api/admin/batch-ai-detection-status", async (_req, res) => {
  const latest = await getLatestStagingBatch();
  res.json({ ...batchAiJob, latest_batch_id: latest?.batch_id ?? batchAiJob.batch_id });
});

app.get("/api/admin/alarm-queue-staging/:batchId", async (req, res) => {
  const batch = await readStagingBatch(req.params.batchId);
  if (!batch) return res.status(404).json({ error: "batch not found" });
  res.json(batch);
});

app.post("/api/admin/reload-ai-jsonl", (_req, res) => {
  store.loadSparkDetections();
  store.loadEquipmentDetections();
  res.json({ ok: true });
});

app.patch("/api/admin/alarm-queue-staging/:batchId", async (req, res) => {
  const selections = req.body?.selections;
  if (!Array.isArray(selections)) {
    return res.status(400).json({ error: "selections[] required" });
  }
  let batch = await readStagingBatch(req.params.batchId);
  if (!batch) return res.status(404).json({ error: "batch not found" });
  for (const sel of selections) {
    if (sel?.event_id == null) continue;
    batch =
      (await updateStagingSelection(
        req.params.batchId,
        String(sel.event_id),
        !!sel.selected,
      )) ?? batch;
  }
  res.json(batch);
});

app.post("/api/admin/alarm-queue-staging/:batchId/import", async (req, res) => {
  const mode = req.body?.mode === "replace" ? "replace" : "merge";
  try {
    const result = await importStagingToAlarmQueue(store, req.params.batchId, mode);
    res.json({ ok: true, ...result });
  } catch (e) {
    res.status(400).json({ error: (e as Error).message });
  }
});

// ---------------- Spark retrain schedule / manual job ----------------

app.get("/api/admin/retrain-status", (_req, res) => {
  res.json(getRetrainStatus(store.allViews()));
});

app.put("/api/admin/retrain-schedule", async (req, res) => {
  const body = req.body ?? {};
  const current = readRetrainSchedule();
  const merged: RetrainSchedule = {
    ...current,
    ...body,
    interval_days: body.interval_days ?? current.interval_days,
    min_verified_labels: body.min_verified_labels ?? current.min_verified_labels,
  };
  if (merged.interval_days < 1 || merged.min_verified_labels < 1) {
    return res.status(400).json({ error: "interval_days and min_verified_labels must be >= 1" });
  }
  await writeRetrainSchedule(merged);
  res.json(getRetrainStatus(store.allViews()));
});

app.post("/api/admin/retrain-now", async (req, res) => {
  try {
    const job = await startRetrainJob({
      smoke: req.body?.smoke === true,
      classes: Array.isArray(req.body?.classes) ? req.body.classes.map(String) : undefined,
      triggeredBy: "manual",
    });
    res.json({ ok: true, job });
  } catch (e) {
    res.status(409).json({ ok: false, error: (e as Error).message });
  }
});

// ---------------- atypical holding area ----------------

app.get("/api/admin/holding", (_req, res) => res.json(getHolding()));

app.put("/api/admin/holding/threshold", async (req, res) => {
  const n = Number(req.body?.threshold);
  if (!Number.isFinite(n)) return res.status(400).json({ error: "threshold must be a number" });
  res.json(await setHoldingThreshold(n));
});

app.post("/api/admin/holding/scan", async (_req, res) => {
  const added = await scanAtypical(store.allViews(), DEFAULT_REVIEWER);
  await store.log({ actor: DEFAULT_REVIEWER, action: "holding_scan", detail: `${added} atypical held` });
  res.json({ added, ...getHolding() });
});

app.post("/api/admin/holding", async (req, res) => {
  const ids: string[] = Array.isArray(req.body?.event_ids) ? req.body.event_ids.map(String) : [];
  const added = await addToHolding(store.allViews(), ids, DEFAULT_REVIEWER, "manual");
  if (added) await store.log({ actor: DEFAULT_REVIEWER, action: "holding_add", detail: `${added} held` });
  res.json({ added, ...getHolding() });
});

app.delete("/api/admin/holding/:eventId", async (req, res) => {
  const ok = await removeFromHolding(req.params.eventId);
  if (ok) await store.log({ actor: DEFAULT_REVIEWER, action: "holding_discard", event_id: req.params.eventId });
  res.json({ ok, ...getHolding() });
});

app.post("/api/admin/holding/release", async (req, res) => {
  const group = String(req.body?.group ?? "");
  const n = await releaseGroup(store.allViews(), group, DEFAULT_REVIEWER);
  if (n === null) return res.status(409).json({ error: "Group does not have enough similar samples yet" });
  await store.log({ actor: DEFAULT_REVIEWER, action: "holding_release", detail: `${group}: ${n} to next retrain batch` });
  res.json({ released: n, ...getHolding() });
});

app.post("/api/admin/rescan", (_req, res) => {
  const py = spawn("python3", [IMPORTER_SCRIPT], { cwd: REPO_ROOT });
  let out = "";
  let err = "";
  py.stdout.on("data", (d) => (out += d.toString()));
  py.stderr.on("data", (d) => (err += d.toString()));
  py.on("close", async (code) => {
    if (code === 0) {
      store.load();
      await store.log({ actor: DEFAULT_REVIEWER, action: "rescan", detail: out.trim() });
      res.json({ ok: true, output: out.trim(), events: store.catalog.size });
    } else {
      res.status(500).json({ ok: false, output: out.trim(), error: err.trim() });
    }
  });
  py.on("error", (e) =>
    res.status(500).json({ ok: false, error: String(e) }),
  );
});

app.get("/api/exports/:name", async (req, res) => {
  const name = req.params.name as ExportName;
  const valid: ExportName[] = [
    "arc_segments.jsonl",
    "true_arc_clips.csv",
    "training_manifest.jsonl",
    "human_labels.csv",
    "equipment_detections.jsonl",
    "equipment_detection_segments.csv",
    "spark_predictions.jsonl",
  ];
  if (!valid.includes(name)) return res.status(404).json({ error: "unknown export" });
  const filter = req.query.filter as
    | "true_arc"
    | "any_segment"
    | "labelled_no_arc"
    | undefined;
  const result = generateExport(name, store.allViews(), filter);
  await persistExport(result);
  await store.log({ actor: DEFAULT_REVIEWER, action: "export", detail: name });
  res.setHeader("Content-Type", result.contentType);
  res.setHeader(
    "Content-Disposition",
    `attachment; filename="${result.filename}"`,
  );
  res.send(result.body);
});

app.get("/api/events/:id/equipment-detections/export", async (req, res) => {
  const view = store.getView(req.params.id);
  if (!view) return res.status(404).json({ error: "not found" });
  const body = JSON.stringify(view.equipment_detection, null, 2) + "\n";
  await store.log({
    actor: DEFAULT_REVIEWER,
    action: "export_equipment_detection",
    event_id: view.event_id,
  });
  res.setHeader("Content-Type", "application/json");
  res.setHeader(
    "Content-Disposition",
    `attachment; filename="${view.event_id}_equipment_detections.json"`,
  );
  res.send(body);
});

// ---------------- media streaming (range requests) ----------------

const MIME: Record<string, string> = {
  ".mp4": "video/mp4",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".png": "image/png",
};

function resolveSafe(relPath: string): string | null {
  const abs = path.resolve(REPO_ROOT, relPath);
  const ok = SERVE_ROOTS.some((root) => abs === root || abs.startsWith(root + path.sep));
  if (!ok) return null;
  return abs;
}

const browserSidecarJobs = new Map<string, Promise<string | null>>();

function browserSidecarPath(abs: string): string | null {
  if (path.extname(abs).toLowerCase() !== ".mp4") return null;
  const parsed = path.parse(abs);
  if (parsed.name.endsWith(".browser")) return null;
  return path.join(parsed.dir, `${parsed.name}.browser${parsed.ext}`);
}

function isUsableFile(abs: string): boolean {
  return fs.existsSync(abs) && fs.statSync(abs).isFile() && fs.statSync(abs).size > 0;
}

function runMediaTool(command: string, args: string[]): Promise<{ code: number | null; stderr: string }> {
  return new Promise((resolve) => {
    const child = spawn(command, args, { cwd: REPO_ROOT });
    let stderr = "";
    child.stderr?.on("data", (chunk) => {
      stderr = (stderr + chunk.toString()).slice(-4000);
    });
    child.on("error", (err) => {
      resolve({ code: -1, stderr: String(err) });
    });
    child.on("close", (code) => {
      resolve({ code, stderr });
    });
  });
}

async function validateBrowserSidecar(abs: string): Promise<boolean> {
  if (!isUsableFile(abs)) return false;
  const probe = await runMediaTool("ffprobe", [
    "-v",
    "error",
    "-select_streams",
    "v:0",
    "-show_entries",
    "stream=duration",
    "-of",
    "json",
    abs,
  ]);
  return probe.code === 0;
}

async function createBrowserSidecar(source: string, sidecar: string): Promise<string | null> {
  const tmp = `${sidecar}.${process.pid}.${Date.now()}.tmp.mp4`;
  await fs.promises.rm(tmp, { force: true }).catch(() => {});
  const transcode = await runMediaTool("ffmpeg", [
    "-y",
    "-v",
    "error",
    "-fflags",
    "+genpts",
    "-err_detect",
    "ignore_err",
    "-i",
    source,
    "-an",
    "-c:v",
    "libx264",
    "-preset",
    "veryfast",
    "-crf",
    "18",
    "-pix_fmt",
    "yuv420p",
    "-movflags",
    "+faststart",
    "-vsync",
    "cfr",
    tmp,
  ]);

  if (!(await validateBrowserSidecar(tmp))) {
    await fs.promises.rm(tmp, { force: true }).catch(() => {});
    console.warn(
      `[media] failed to normalize ${path.relative(REPO_ROOT, source)}: ${transcode.stderr.trim()}`,
    );
    return null;
  }

  await fs.promises.rename(tmp, sidecar);
  if (transcode.code !== 0) {
    console.warn(
      `[media] normalized ${path.relative(REPO_ROOT, source)} despite ffmpeg warnings: ${transcode.stderr.trim()}`,
    );
  }
  return sidecar;
}

async function browserSafeMediaPath(abs: string): Promise<string> {
  const sidecar = browserSidecarPath(abs);
  if (!sidecar) return abs;
  if (isUsableFile(sidecar)) return sidecar;

  const existingJob = browserSidecarJobs.get(abs);
  if (existingJob) return (await existingJob) ?? abs;

  const job = createBrowserSidecar(abs, sidecar).finally(() => {
    browserSidecarJobs.delete(abs);
  });
  browserSidecarJobs.set(abs, job);
  return (await job) ?? abs;
}

app.get("/api/media", async (req, res) => {
  const rel = req.query.path as string;
  if (!rel) return res.status(400).send("path required");
  const originalAbs = resolveSafe(rel);
  if (!originalAbs || !fs.existsSync(originalAbs) || !fs.statSync(originalAbs).isFile()) {
    return res.status(404).send("not found");
  }
  if (fs.statSync(originalAbs).size === 0) return res.status(409).send("zero-byte file");

  let abs = originalAbs;
  try {
    abs = await browserSafeMediaPath(originalAbs);
  } catch (err) {
    console.warn(
      `[media] normalization error for ${path.relative(REPO_ROOT, originalAbs)}: ${(err as Error).message}`,
    );
  }
  const stat = fs.statSync(abs);
  if (stat.size === 0) return res.status(409).send("zero-byte file");

  const ext = path.extname(abs).toLowerCase();
  const contentType = MIME[ext] ?? "application/octet-stream";
  const range = req.headers.range;

  if (range) {
    const match = /bytes=(\d*)-(\d*)/.exec(range);
    let start = match && match[1] ? parseInt(match[1], 10) : 0;
    let end = match && match[2] ? parseInt(match[2], 10) : stat.size - 1;
    if (isNaN(start)) start = 0;
    if (isNaN(end) || end >= stat.size) end = stat.size - 1;
    if (start > end || start >= stat.size) {
      res.status(416).setHeader("Content-Range", `bytes */${stat.size}`);
      return res.end();
    }
    res.status(206);
    res.setHeader("Content-Range", `bytes ${start}-${end}/${stat.size}`);
    res.setHeader("Accept-Ranges", "bytes");
    res.setHeader("Content-Length", end - start + 1);
    res.setHeader("Content-Type", contentType);
    res.setHeader("Cache-Control", "no-store");
    fs.createReadStream(abs, { start, end }).pipe(res);
  } else {
    res.setHeader("Content-Length", stat.size);
    res.setHeader("Content-Type", contentType);
    res.setHeader("Accept-Ranges", "bytes");
    res.setHeader("Cache-Control", "no-store");
    fs.createReadStream(abs).pipe(res);
  }
});

// ---------------- static client (production build) ----------------

const clientDist = path.join(REPO_ROOT, "demo", "app", "client", "dist");
if (fs.existsSync(clientDist)) {
  app.use(express.static(clientDist));
  app.get(/^(?!\/api).*/, (_req, res) => {
    res.sendFile(path.join(clientDist, "index.html"));
  });
}

app.listen(PORT, () => {
  console.log(`[oacs] API listening on http://localhost:${PORT}`);
});