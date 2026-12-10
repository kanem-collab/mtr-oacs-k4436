import fs from "node:fs";
import path from "node:path";
import { REPO_ROOT } from "./config.js";
import type { AssetInfo, CatalogRecord } from "./types.js";

/** Canonical December demo: five model_yolo_v2.1 SAMPLE_* rows in the alarm queue. */
export const DEMO_V21_MODEL = "model_yolo_v2.1";

const DEMO_ROOT = path.join("ai", "models", "demos", DEMO_V21_MODEL);
const CLIP = path.join("data", "curated", "clips", "taxonomy_label");

export interface DemoV21Sample {
  event_id: string;
  sample_name: string;
  /** Raw source MP4 (verdict clips, retrain). */
  source_left: string | null;
  source_right: string | null;
  /** Baked overlay MP4 for verification playback (one camera per sample). */
  overlay_left: string | null;
  overlay_right: string | null;
  primary_view: "left" | "right";
}

export const DEMO_V21_SAMPLES: DemoV21Sample[] = [
  {
    event_id: "487333",
    sample_name: "SAMPLE_1_487333_left",
    source_left: `${CLIP}/487333_left.mp4`,
    source_right: `${CLIP}/487333_right.mp4`,
    overlay_left: `${DEMO_ROOT}/SAMPLE_1_487333_left/487333_left_overlay.mp4`,
    overlay_right: null,
    primary_view: "left",
  },
  {
    event_id: "488094",
    sample_name: "SAMPLE_2_488094_right",
    source_left: `${CLIP}/488094_left.mp4`,
    source_right: `${CLIP}/488094_right.mp4`,
    overlay_left: null,
    overlay_right: `${DEMO_ROOT}/SAMPLE_2_488094_right/488094_right_overlay.mp4`,
    primary_view: "right",
  },
  {
    event_id: "483376",
    sample_name: "SAMPLE_3_483376_left",
    source_left: `${CLIP}/483376_left.mp4`,
    source_right: `${CLIP}/483376_right.mp4`,
    overlay_left: `${DEMO_ROOT}/SAMPLE_3_483376_left/483376_left_overlay.mp4`,
    overlay_right: null,
    primary_view: "left",
  },
  {
    event_id: "486857",
    sample_name: "SAMPLE_4_486857_right",
    source_left: `${CLIP}/486857_left.mp4`,
    source_right: `${CLIP}/486857_right.mp4`,
    overlay_left: null,
    overlay_right: `${DEMO_ROOT}/SAMPLE_4_486857_right/486857_right_overlay.mp4`,
    primary_view: "right",
  },
  {
    event_id: "485688",
    sample_name: "SAMPLE_5_485688_right",
    source_left: `${CLIP}/485688_left.mp4`,
    source_right: `${CLIP}/485688_right.mp4`,
    overlay_left: null,
    overlay_right: `${DEMO_ROOT}/SAMPLE_5_485688_right/485688_right_overlay.mp4`,
    primary_view: "right",
  },
];

export const DEMO_V21_EVENT_IDS = DEMO_V21_SAMPLES.map((s) => s.event_id);

export interface DemoPlaybackMp4 {
  left: string | null;
  right: string | null;
}

function assetInfo(rel: string | null): AssetInfo {
  if (!rel) {
    return { path: null, size_bytes: 0, is_zero_byte: false, exists: false };
  }
  const abs = path.resolve(REPO_ROOT, rel);
  if (!abs.startsWith(REPO_ROOT + path.sep) || !fs.existsSync(abs)) {
    return { path: rel, size_bytes: 0, is_zero_byte: false, exists: false };
  }
  const st = fs.statSync(abs);
  return {
    path: rel,
    size_bytes: st.size,
    is_zero_byte: st.size === 0,
    exists: st.isFile(),
  };
}

export function demoSampleForEvent(eventId: string): DemoV21Sample | undefined {
  return DEMO_V21_SAMPLES.find((s) => s.event_id === eventId);
}

/** Merge demo sample paths into a catalog row (sources + playback overlays in metadata). */
export function applyDemoV21Sample(rec: CatalogRecord): CatalogRecord {
  const spec = demoSampleForEvent(rec.event_id);
  if (!spec) return rec;

  const left_mp4 = spec.source_left;
  const right_mp4 = spec.source_right;
  const leftJpg = left_mp4?.replace(/\.mp4$/i, ".jpg") ?? null;
  const rightJpg = right_mp4?.replace(/\.mp4$/i, ".jpg") ?? null;

  const playback_mp4: DemoPlaybackMp4 = {
    left: spec.overlay_left,
    right: spec.overlay_right,
  };

  return {
    ...rec,
    left_mp4,
    right_mp4,
    left_jpg: leftJpg && fs.existsSync(path.resolve(REPO_ROOT, leftJpg)) ? leftJpg : rec.left_jpg,
    right_jpg: rightJpg && fs.existsSync(path.resolve(REPO_ROOT, rightJpg)) ? rightJpg : rec.right_jpg,
    assets: {
      left_mp4: assetInfo(left_mp4),
      right_mp4: assetInfo(right_mp4),
      left_jpg: assetInfo(leftJpg),
      right_jpg: assetInfo(rightJpg),
    },
    media_complete:
      assetInfo(left_mp4).exists &&
      !assetInfo(left_mp4).is_zero_byte &&
      assetInfo(right_mp4).exists &&
      !assetInfo(right_mp4).is_zero_byte,
    metadata: {
      ...rec.metadata,
      in_alarm_queue: true,
      alarm_queue_batch_id: "demo-v21-samples",
      demo_model: DEMO_V21_MODEL,
      demo_sample: spec.sample_name,
      demo_primary_view: spec.primary_view,
      playback_mp4,
    },
  };
}