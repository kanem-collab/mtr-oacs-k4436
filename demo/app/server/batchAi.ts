import fs from "node:fs";
import fs_p from "node:fs/promises";
import path from "node:path";
import { ALARM_QUEUE_STAGING_DIR, REPO_ROOT } from "./config.js";
import { equipment } from "./equipment.js";
import { spark } from "./spark.js";
import { store } from "./store.js";

type StoreApi = typeof store;
import type {
  AlarmQueueStagingBatch,
  AlarmQueueStagingRow,
  EquipmentDetectionResult,
  EventView,
  ModelPrediction,
  SparkDetectionResult,
} from "./types.js";
import { vlm } from "./vlm.js";

export interface BatchAiOptions {
  runSpark?: boolean;
  runEquipment?: boolean;
  runVlm?: boolean;
  reanalyze?: boolean;
  source?: "catalog";
  /** Process at most this many playable catalog events (catalog order). */
  limit?: number;
}

export interface BatchAiJobState {
  running: boolean;
  batch_id: string | null;
  total: number;
  processed: number;
  current_event_id: string | null;
  started_at: string | null;
  finished_at: string | null;
  error: string | null;
  options: BatchAiOptions | null;
}

export const batchAiJob: BatchAiJobState = {
  running: false,
  batch_id: null,
  total: 0,
  processed: 0,
  current_event_id: null,
  started_at: null,
  finished_at: null,
  error: null,
  options: null,
};

function batchManifestPath(batchId: string): string {
  return path.join(ALARM_QUEUE_STAGING_DIR, `${batchId}.json`);
}

function batchStagingDir(batchId: string): string {
  return path.join(ALARM_QUEUE_STAGING_DIR, batchId);
}

function analyzableVideos(view: EventView): Partial<Record<"left" | "right", string>> {
  const videos: Partial<Record<"left" | "right", string>> = {};
  if (view.assets.left_mp4.exists && !view.assets.left_mp4.is_zero_byte && view.left_mp4) {
    videos.left = path.resolve(REPO_ROOT, view.left_mp4);
  }
  if (view.assets.right_mp4.exists && !view.assets.right_mp4.is_zero_byte && view.right_mp4) {
    videos.right = path.resolve(REPO_ROOT, view.right_mp4);
  }
  return videos;
}

function repoRel(absOrRel: string): string {
  const abs = path.isAbsolute(absOrRel) ? absOrRel : path.resolve(REPO_ROOT, absOrRel);
  return path.relative(REPO_ROOT, abs).split(path.sep).join("/");
}

function relativizeSparkResult(
  view: EventView,
  result: SparkDetectionResult,
): SparkDetectionResult {
  const sides: SparkDetectionResult["sides"] = {};
  for (const side of ["left", "right"] as const) {
    const block = result.sides[side];
    if (!block) continue;
    sides[side] = {
      ...block,
      video: side === "left" ? view.left_mp4 : view.right_mp4,
      annotated_video: block.annotated_video ? repoRel(block.annotated_video) : block.annotated_video,
      annotated_frames: block.annotated_frames?.map((f) => ({
        ...f,
        image_path: repoRel(f.image_path),
      })),
    };
  }
  return { ...result, sides };
}

function topOhlClass(view: EventView): string | null {
  let best: { conf: number; name: string } | null = null;
  for (const side of ["left", "right"] as const) {
    for (const seg of view.equipment_detection.sides[side]?.segments ?? []) {
      if (!best || seg.max_confidence > best.conf) {
        best = { conf: seg.max_confidence, name: seg.class_name };
      }
    }
  }
  return best?.name ?? null;
}

/** Queue display label — spark tier plus optional top OHL segment class. */
export function formatQueueAiLabel(view: EventView): string {
  const spark = view.spark_detection;
  if (spark.status === "not_analyzed") return "Not analyzed";
  if (spark.status === "error") return "Spark error";
  if (!spark.summary.detected) return "No spark detected";
  const tier = spark.summary.peak_tier ?? "Spark";
  const ohl = topOhlClass(view);
  return ohl ? `${tier} · ${ohl}` : tier;
}

export function defaultStagingSelection(row: AlarmQueueStagingRow): boolean {
  if (row.ai_label === "Not analyzed" || row.ai_label === "No spark detected") {
    return false;
  }
  return row.ai_label !== "Spark error";
}

function emptyRow(eventId: string): AlarmQueueStagingRow {
  return {
    event_id: eventId,
    ai_label: "Not analyzed",
    spark_peak_tier: null,
    spark_peak_conf: null,
    ohl_class: null,
    vlm_label: null,
    spark_status: "pending",
    equipment_status: "pending",
    vlm_status: "pending",
    selected_for_import: false,
    error: null,
  };
}

async function writeManifest(batch: AlarmQueueStagingBatch): Promise<void> {
  await fs_p.mkdir(ALARM_QUEUE_STAGING_DIR, { recursive: true });
  await fs_p.writeFile(batchManifestPath(batch.batch_id), JSON.stringify(batch, null, 2) + "\n");
}

async function appendStagingJsonl(
  batchId: string,
  name: "spark" | "equipment" | "vlm",
  line: object,
): Promise<void> {
  const dir = batchStagingDir(batchId);
  await fs_p.mkdir(dir, { recursive: true });
  await fs_p.appendFile(path.join(dir, `${name}.jsonl`), JSON.stringify(line) + "\n");
}

export async function readStagingBatch(batchId: string): Promise<AlarmQueueStagingBatch | null> {
  const file = batchManifestPath(batchId);
  if (!fs.existsSync(file)) return null;
  return JSON.parse(await fs_p.readFile(file, "utf-8")) as AlarmQueueStagingBatch;
}

export async function getLatestStagingBatch(): Promise<AlarmQueueStagingBatch | null> {
  if (!fs.existsSync(ALARM_QUEUE_STAGING_DIR)) return null;
  const files = (await fs_p.readdir(ALARM_QUEUE_STAGING_DIR)).filter((f) => f.endsWith(".json"));
  if (!files.length) return null;
  let best: AlarmQueueStagingBatch | null = null;
  for (const file of files) {
    const batch = JSON.parse(
      await fs_p.readFile(path.join(ALARM_QUEUE_STAGING_DIR, file), "utf-8"),
    ) as AlarmQueueStagingBatch;
    if (!best || batch.started_at > best.started_at) best = batch;
  }
  return best;
}

export async function updateStagingSelection(
  batchId: string,
  eventId: string,
  selected: boolean,
): Promise<AlarmQueueStagingBatch | null> {
  const batch = await readStagingBatch(batchId);
  if (!batch) return null;
  const row = batch.rows.find((r) => r.event_id === eventId);
  if (row) row.selected_for_import = selected;
  await writeManifest(batch);
  return batch;
}

async function loadStagedPredictions(batchId: string): Promise<{
  spark: Map<string, SparkDetectionResult>;
  equipment: Map<string, EquipmentDetectionResult>;
  vlm: Map<string, ModelPrediction>;
}> {
  const dir = batchStagingDir(batchId);
  const spark = new Map<string, SparkDetectionResult>();
  const equipmentMap = new Map<string, EquipmentDetectionResult>();
  const vlmMap = new Map<string, ModelPrediction>();

  async function readMap<T extends { event_id?: string }>(
    file: string,
    map: Map<string, T>,
  ): Promise<void> {
    if (!fs.existsSync(file)) return;
    const text = await fs_p.readFile(file, "utf-8");
    for (const line of text.split("\n")) {
      if (!line.trim()) continue;
      try {
        const row = JSON.parse(line) as T;
        if (row.event_id) map.set(row.event_id, row);
      } catch {
        /* skip */
      }
    }
  }

  await readMap(path.join(dir, "spark.jsonl"), spark);
  await readMap(path.join(dir, "equipment.jsonl"), equipmentMap);
  await readMap(
    path.join(dir, "vlm.jsonl"),
    vlmMap as Map<string, ModelPrediction & { event_id?: string }>,
  );
  return { spark, equipment: equipmentMap, vlm: vlmMap };
}

export async function importStagingToAlarmQueue(
  store: StoreApi,
  batchId: string,
  mode: "merge" | "replace",
): Promise<{ imported_count: number; queue_size: number }> {
  const batch = await readStagingBatch(batchId);
  if (!batch) throw new Error("staging batch not found");
  const eventIds = batch.rows.filter((r) => r.selected_for_import).map((r) => r.event_id);
  const staged = await loadStagedPredictions(batchId);
  const result = await store.importAlarmQueueStaging(batchId, eventIds, mode, staged);
  batch.status = "imported";
  batch.finished_at = batch.finished_at ?? new Date().toISOString();
  await writeManifest(batch);
  await store.log({
    actor: "admin",
    action: "import_alarm_queue_staging",
    detail: `${result.imported_count} event(s) from ${batchId} (${mode})`,
  });
  return result;
}

async function runSparkForEvent(
  view: EventView,
  batchId: string,
  reanalyze: boolean,
): Promise<{ row: Partial<AlarmQueueStagingRow>; result?: SparkDetectionResult }> {
  if (!reanalyze && view.spark_detection.status === "analyzed") {
    return {
      row: {
        spark_status: "skipped",
        spark_peak_tier: view.spark_detection.summary.peak_tier,
        spark_peak_conf: view.spark_detection.summary.max_spark_conf,
      },
      result: view.spark_detection,
    };
  }
  if (!spark.isAvailable()) {
    return { row: { spark_status: "error", error: "Spark worker unavailable" } };
  }
  const videos = analyzableVideos(view);
  if (!videos.left && !videos.right) {
    return { row: { spark_status: "skipped", error: "no playable media" } };
  }
  const raw = await spark.analyze(view.event_id, videos);
  const result = relativizeSparkResult(view, { ...raw, event_id: view.event_id });
  await appendStagingJsonl(batchId, "spark", result);
  return {
    row: {
      spark_status: "done",
      spark_peak_tier: result.summary.peak_tier,
      spark_peak_conf: result.summary.max_spark_conf,
    },
    result,
  };
}

async function runEquipmentForEvent(
  view: EventView,
  batchId: string,
  reanalyze: boolean,
): Promise<{ row: Partial<AlarmQueueStagingRow>; result?: EquipmentDetectionResult }> {
  if (!reanalyze && view.equipment_detection.status === "analyzed") {
    return {
      row: { equipment_status: "skipped", ohl_class: topOhlClass(view) },
      result: view.equipment_detection,
    };
  }
  if (!equipment.isAvailable()) {
    return { row: { equipment_status: "error", error: "OHL worker unavailable" } };
  }
  const videos = analyzableVideos(view);
  if (!videos.left && !videos.right) {
    return { row: { equipment_status: "skipped" } };
  }
  const raw = await equipment.analyze(view.event_id, videos);
  const result: EquipmentDetectionResult = {
    ...raw,
    event_id: view.event_id,
    sides: {
      left: raw.sides.left ? { ...raw.sides.left, video: view.left_mp4 } : undefined,
      right: raw.sides.right ? { ...raw.sides.right, video: view.right_mp4 } : undefined,
    },
  };
  await appendStagingJsonl(batchId, "equipment", result);
  const tempView = { ...view, equipment_detection: result };
  return {
    row: { equipment_status: "done", ohl_class: topOhlClass(tempView) },
    result,
  };
}

async function runVlmForEvent(
  view: EventView,
  batchId: string,
  reanalyze: boolean,
): Promise<{ row: Partial<AlarmQueueStagingRow>; result?: ModelPrediction }> {
  if (!reanalyze && view.model_prediction.arc !== null) {
    return {
      row: { vlm_status: "skipped", vlm_label: view.model_prediction.label },
    };
  }
  if (!vlm.isAvailable()) {
    return { row: { vlm_status: "error", error: "VLM worker unavailable" } };
  }
  const videos = analyzableVideos(view);
  if (!videos.left && !videos.right) {
    return { row: { vlm_status: "skipped" } };
  }
  const pred = await vlm.analyzeEvent(view.event_id, videos);
  const { event_id: _e, ...rest } = pred;
  const result = rest as ModelPrediction;
  await appendStagingJsonl(batchId, "vlm", { event_id: view.event_id, ...result });
  return { row: { vlm_status: "done", vlm_label: result.label }, result };
}

/**
 * Batch AI detection: score every catalog clip, write staged predictions under
 * alarm_queue_staging/<batch_id>/, and update the manifest after each event.
 * Live spark_predictions.jsonl is untouched until import.
 */
export function startBatchAiDetection(
  store: StoreApi,
  options: BatchAiOptions = {},
): { batch_id: string; total: number } {
  if (batchAiJob.running) {
    throw new Error("Batch AI detection already running");
  }

  const limit =
    typeof options.limit === "number" && options.limit > 0
      ? Math.floor(options.limit)
      : undefined;

  const opts: Required<Omit<BatchAiOptions, "limit">> & { limit?: number } = {
    runSpark: options.runSpark !== false,
    runEquipment: options.runEquipment !== false,
    runVlm: options.runVlm === true,
    reanalyze: options.reanalyze === true,
    source: "catalog",
    limit,
  };

  const targets: EventView[] = [];
  for (const id of store.order) {
    if (limit != null && targets.length >= limit) break;
    const view = store.getView(id);
    if (!view) continue;
    const videos = analyzableVideos(view);
    if (!videos.left && !videos.right) continue;
    targets.push(view);
  }

  const batch_id = `batch-${Date.now()}`;
  const batch: AlarmQueueStagingBatch = {
    batch_id,
    status: "running",
    started_at: new Date().toISOString(),
    finished_at: null,
    options: opts,
    total: targets.length,
    processed: 0,
    current_event_id: null,
    error: null,
    rows: targets.map((v) => emptyRow(v.event_id)),
  };

  batchAiJob.running = true;
  batchAiJob.batch_id = batch_id;
  batchAiJob.total = targets.length;
  batchAiJob.processed = 0;
  batchAiJob.current_event_id = null;
  batchAiJob.started_at = batch.started_at;
  batchAiJob.finished_at = null;
  batchAiJob.error = null;
  batchAiJob.options = opts;

  void writeManifest(batch);
  void (async () => {
    let lastError: string | null = null;
    for (let i = 0; i < targets.length; i++) {
      let view = targets[i];
      batch.current_event_id = view.event_id;
      batchAiJob.current_event_id = view.event_id;
      const row = batch.rows[i];

      try {
        if (opts.runSpark) {
          const sparkOut = await runSparkForEvent(view, batch_id, opts.reanalyze);
          Object.assign(row, sparkOut.row);
          if (sparkOut.result) {
            view = { ...view, spark_detection: sparkOut.result };
          }
        } else {
          row.spark_status = "skipped";
        }

        if (opts.runEquipment) {
          const eqOut = await runEquipmentForEvent(view, batch_id, opts.reanalyze);
          Object.assign(row, eqOut.row);
          if (eqOut.result) {
            view = { ...view, equipment_detection: eqOut.result };
          }
        } else {
          row.equipment_status = "skipped";
        }

        if (opts.runVlm) {
          const vlmOut = await runVlmForEvent(view, batch_id, opts.reanalyze);
          Object.assign(row, vlmOut.row);
        } else {
          row.vlm_status = "skipped";
        }

        row.ai_label = formatQueueAiLabel(view);
        if (!row.spark_peak_tier && view.spark_detection.summary.detected) {
          row.spark_peak_tier = view.spark_detection.summary.peak_tier;
          row.spark_peak_conf = view.spark_detection.summary.max_spark_conf;
        }
        row.selected_for_import = defaultStagingSelection(row);
      } catch (e) {
        lastError = `${view.event_id}: ${(e as Error).message}`;
        row.error = lastError;
        if (opts.runSpark && row.spark_status === "pending") row.spark_status = "error";
        if (opts.runEquipment && row.equipment_status === "pending") {
          row.equipment_status = "error";
        }
        if (opts.runVlm && row.vlm_status === "pending") row.vlm_status = "error";
      }

      batch.processed = i + 1;
      batchAiJob.processed = i + 1;
      await writeManifest(batch);
    }

    batch.status = lastError ? "error" : "complete";
    batch.finished_at = new Date().toISOString();
    batch.error = lastError;
    batch.current_event_id = null;
    batchAiJob.running = false;
    batchAiJob.finished_at = batch.finished_at;
    batchAiJob.error = lastError;
    batchAiJob.current_event_id = null;
    await writeManifest(batch);
    await store.log({
      actor: "admin",
      action: "batch_ai_detection",
      detail: `${batch.processed}/${batch.total} events in ${batch_id}`,
    });
  })();

  return { batch_id, total: targets.length };
}