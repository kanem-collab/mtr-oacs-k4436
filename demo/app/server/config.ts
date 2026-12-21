import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));

function loadEnvFile(file: string) {
  if (!fs.existsSync(file)) return;
  for (const line of fs.readFileSync(file, "utf8").split("\n")) {
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith("#")) continue;
    const eq = trimmed.indexOf("=");
    if (eq < 1) continue;
    const key = trimmed.slice(0, eq).trim();
    const value = trimmed.slice(eq + 1).trim().replace(/^['"]|['"]$/g, "");
    if (process.env[key] === undefined) process.env[key] = value;
  }
}

loadEnvFile(path.join(__dirname, "..", ".env"));

// demo/app/server -> demo/app -> demo -> repo root
export const REPO_ROOT = path.resolve(__dirname, "..", "..", "..");

export const DATA_DIR = path.join(REPO_ROOT, "data");
export const RAW_DIR = path.join(DATA_DIR, "raw");
export const CURATED_DIR = path.join(DATA_DIR, "curated");
export const CATALOG_DIR = path.join(CURATED_DIR, "catalog");
export const LABELS_DIR = path.join(CURATED_DIR, "labels");
export const EXPORTS_DIR = path.join(CURATED_DIR, "exports");
export const DEMO_UPLOADS_DIR = path.join(RAW_DIR, "demo_uploads");

export const EVENTS_JSONL = path.join(CATALOG_DIR, "events.jsonl");

export { DEMO_V21_EVENT_IDS as DEMO_ALARM_QUEUE_EVENT_IDS } from "./demoCatalog.js";
export const MEDIA_ISSUES_CSV = path.join(CATALOG_DIR, "media_issues.csv");

export const HUMAN_LABELS_JSONL = path.join(LABELS_DIR, "human_labels.jsonl");
export const ARC_SEGMENTS_JSONL = path.join(LABELS_DIR, "arc_segments.jsonl");
export const COMMENTS_JSONL = path.join(LABELS_DIR, "comments.jsonl");
export const ACTIVITY_LOG_JSONL = path.join(LABELS_DIR, "activity_log.jsonl");
export const VLM_PREDICTIONS_JSONL = path.join(LABELS_DIR, "vlm_predictions.jsonl");
export const VLM_MANIFEST_JSON = path.join(LABELS_DIR, "vlm_manifest.json");
export const EQUIPMENT_DETECTIONS_JSONL = path.join(LABELS_DIR, "equipment_detections.jsonl");

/** Min confidence passed to detect workers and used to hide sub-threshold segments in UI. */
export const OACS_SPARK_CONF_MIN = 0.45;
export const OACS_EQUIPMENT_CONF_MIN = 0.5;
export const SPARK_PREDICTIONS_JSONL = path.join(LABELS_DIR, "spark_predictions.jsonl");
export const SPARK_FRAMES_DIR = path.join(CURATED_DIR, "spark_frames");
export const ALARM_QUEUE_STAGING_DIR = path.join(CATALOG_DIR, "alarm_queue_staging");
export const UPLOAD_BATCHES_JSONL = path.join(LABELS_DIR, "upload_batches.jsonl");
export const RETRAINING_DIR = path.join(CURATED_DIR, "retraining");
export const RETRAIN_BATCH_JSONL = path.join(RETRAINING_DIR, "next-batch.jsonl");
export const RETRAIN_SCHEDULE_JSON = path.join(RETRAINING_DIR, "schedule.json");
export const RETRAIN_LAST_JOB_JSON = path.join(RETRAINING_DIR, "last-job.json");
export const RETRAIN_LAST_JOB_LOG = path.join(RETRAINING_DIR, "last-job.log");
export const RETRAIN_SPARK_SCRIPT = path.join(REPO_ROOT, "ai", "scripts", "retrain_spark_demo.py");

/** The OACS FastAPI backend, e.g. http://127.0.0.1:8000. Unset: sign in with the local account. */
export const OACS_BACKEND_URL = process.env.OACS_BACKEND_URL ?? "";
/** Must match the backend's OACS_SESSION_COOKIE_NAME. */
export const SESSION_COOKIE_NAME = process.env.OACS_SESSION_COOKIE_NAME ?? "oacs_session";
/** Local mode only; in backend mode the backend's settings apply. */
export const SESSION_IDLE_MINUTES = Number(process.env.OACS_SESSION_IDLE_TIMEOUT_MINUTES ?? 30);
export const SESSION_MAX_MINUTES = Number(process.env.OACS_SESSION_MAX_AGE_MINUTES ?? 60);
/** Local mode only: the single account. */
export const AUTH_USER = process.env.OACS_USER ?? "oacs";
export const AUTH_PASSWORD = process.env.OACS_PASSWORD ?? "oacs";
export const LABEL_STUDIO_URL =
  process.env.LABEL_STUDIO_URL ?? "http://127.0.0.1:8081";
export const LABEL_STUDIO_TOKEN = process.env.LABEL_STUDIO_API_TOKEN ?? "";
/** Legacy fallback when MTR_demo is missing from the project list. */
export const LABEL_STUDIO_PROJECT_ID = process.env.LABEL_STUDIO_PROJECT_ID ?? "";
export const LABEL_STUDIO_DEFAULT_PROJECT_TITLE =
  process.env.LABEL_STUDIO_DEFAULT_PROJECT_TITLE ?? "MTR_demo";
/** Local dev Label Studio login (created by ensure_labelstudio_user.py). */
export const LABEL_STUDIO_EMAIL = process.env.LABEL_STUDIO_EMAIL ?? "oacs@local";
export const LABEL_STUDIO_PASSWORD = process.env.LABEL_STUDIO_PASSWORD ?? "oacs-local";
export const LABEL_STUDIO_MEDIA_BASE = process.env.LABEL_STUDIO_MEDIA_BASE ?? "";
export const OACS_MEDIA_TOKEN = process.env.OACS_MEDIA_TOKEN ?? "";

export const IMPORTER_SCRIPT = path.join(REPO_ROOT, "ai", "scripts", "build_event_catalog.py");

// VLM arc detector (MiniCPM-V) wiring. The model runs in its own venv created by
// ai/scripts/setup_arc_vlm.sh; override with ARC_VLM_PYTHON if it lives elsewhere.
export const ARC_VLM_PYTHON =
  process.env.ARC_VLM_PYTHON ??
  path.join(REPO_ROOT, ".venv-arc-vlm", "bin", "python");
export const ARC_VLM_BATCH_SCRIPT = path.join(REPO_ROOT, "ai", "scripts", "arc_vlm_batch.py");
// Long-lived worker that loads the model once and serves analysis over stdio.
export const ARC_VLM_SERVER_SCRIPT = path.join(REPO_ROOT, "ai", "scripts", "arc_vlm_server.py");

// YOLO section-insulator detector wiring.
export const OHL_DETECT_PYTHON =
  process.env.OHL_DETECT_PYTHON ??
  path.join(REPO_ROOT, ".venv-yolo", "bin", "python");
export const OHL_DETECT_SERVER_SCRIPT = path.join(REPO_ROOT, "ai", "scripts", "ohl_detect_server.py");
export const OHL_SECTION_INSULATOR_WEIGHTS =
  process.env.OHL_SECTION_INSULATOR_WEIGHTS ??
  path.join(REPO_ROOT, "models", "yolo-section-insulator", "best.pt");
export const OHL_NEUTRAL_SECTION_WEIGHTS =
  process.env.OHL_NEUTRAL_SECTION_WEIGHTS ??
  path.join(REPO_ROOT, "models", "yolo-neutral-section-crop", "best.pt");

// Spark dual-head detector wiring (resident stdio worker).
export const SPARK_DETECT_PYTHON = process.env.SPARK_DETECT_PYTHON ?? OHL_DETECT_PYTHON;
export const SPARK_DETECT_SERVER_SCRIPT = path.join(
  REPO_ROOT,
  "ai",
  "scripts",
  "spark_detect_server.py",
);
export const SPARK_DUALHEAD_WEIGHTS =
  process.env.SPARK_DUALHEAD_WEIGHTS ??
  path.join(REPO_ROOT, "ai", "models", "spark-dualhead-yolo", "v2.1", "dualhead.pt");

export const PORT = Number(process.env.PORT ?? 8787);

// Directories under which media files may be served (path traversal guard).
// Media lives under data/{Overlap,Neutral Section,Section Insulator,...} as well as raw/ and curated/.
export const DEMO_OVERLAYS_DIR = path.join(REPO_ROOT, "ai", "models", "demos");
export const SERVE_ROOTS = [DATA_DIR, DEMO_OVERLAYS_DIR];

export const HUMAN_LABELS = [
  "True Arc",
  "No Arc",
  "Uncertain",
] as const;

export type HumanLabel = (typeof HUMAN_LABELS)[number];
