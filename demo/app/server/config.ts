import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));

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
export const MEDIA_ISSUES_CSV = path.join(CATALOG_DIR, "media_issues.csv");

export const HUMAN_LABELS_JSONL = path.join(LABELS_DIR, "human_labels.jsonl");
export const ARC_SEGMENTS_JSONL = path.join(LABELS_DIR, "arc_segments.jsonl");
export const COMMENTS_JSONL = path.join(LABELS_DIR, "comments.jsonl");
export const ACTIVITY_LOG_JSONL = path.join(LABELS_DIR, "activity_log.jsonl");
export const VLM_PREDICTIONS_JSONL = path.join(LABELS_DIR, "vlm_predictions.jsonl");
export const VLM_MANIFEST_JSON = path.join(LABELS_DIR, "vlm_manifest.json");
export const EQUIPMENT_DETECTIONS_JSONL = path.join(LABELS_DIR, "equipment_detections.jsonl");
export const UPLOAD_BATCHES_JSONL = path.join(LABELS_DIR, "upload_batches.jsonl");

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

export const PORT = Number(process.env.PORT ?? 8787);

// Directories under which media files may be served (path traversal guard).
// Media lives under data/{Overlap,Neutral Section,Section Insulator,...} as well as raw/ and curated/.
export const SERVE_ROOTS = [DATA_DIR];

export const HUMAN_LABELS = [
  "True Arc",
  "No Arc",
  "Uncertain",
] as const;

export type HumanLabel = (typeof HUMAN_LABELS)[number];
