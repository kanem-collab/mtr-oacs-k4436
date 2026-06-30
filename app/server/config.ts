import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));

// app/server -> app -> repo root
export const REPO_ROOT = path.resolve(__dirname, "..", "..");

export const DATA_DIR = path.join(REPO_ROOT, "data");
export const RAW_DIR = path.join(DATA_DIR, "raw");
export const CURATED_DIR = path.join(DATA_DIR, "curated");
export const CATALOG_DIR = path.join(CURATED_DIR, "catalog");
export const LABELS_DIR = path.join(CURATED_DIR, "labels");
export const EXPORTS_DIR = path.join(CURATED_DIR, "exports");

export const EVENTS_JSONL = path.join(CATALOG_DIR, "events.jsonl");
export const MEDIA_ISSUES_CSV = path.join(CATALOG_DIR, "media_issues.csv");

export const HUMAN_LABELS_JSONL = path.join(LABELS_DIR, "human_labels.jsonl");
export const ARC_SEGMENTS_JSONL = path.join(LABELS_DIR, "arc_segments.jsonl");
export const COMMENTS_JSONL = path.join(LABELS_DIR, "comments.jsonl");
export const ACTIVITY_LOG_JSONL = path.join(LABELS_DIR, "activity_log.jsonl");
export const VLM_PREDICTIONS_JSONL = path.join(LABELS_DIR, "vlm_predictions.jsonl");
export const VLM_MANIFEST_JSON = path.join(LABELS_DIR, "vlm_manifest.json");

export const IMPORTER_SCRIPT = path.join(REPO_ROOT, "scripts", "build_event_catalog.py");

// VLM arc detector (MiniCPM-V) wiring. The model runs in its own venv created by
// scripts/setup_arc_vlm.sh; override with ARC_VLM_PYTHON if it lives elsewhere.
export const ARC_VLM_PYTHON =
  process.env.ARC_VLM_PYTHON ??
  path.join(REPO_ROOT, ".venv-arc-vlm", "bin", "python");
export const ARC_VLM_BATCH_SCRIPT = path.join(REPO_ROOT, "scripts", "arc_vlm_batch.py");
// Long-lived worker that loads the model once and serves analysis over stdio.
export const ARC_VLM_SERVER_SCRIPT = path.join(REPO_ROOT, "scripts", "arc_vlm_server.py");

export const PORT = Number(process.env.PORT ?? 8787);

// Directories under which media files may be served (path traversal guard).
export const SERVE_ROOTS = [RAW_DIR, CURATED_DIR];

export const HUMAN_LABELS = [
  "True Arc",
  "No Arc",
  "Uncertain",
] as const;

export type HumanLabel = (typeof HUMAN_LABELS)[number];
