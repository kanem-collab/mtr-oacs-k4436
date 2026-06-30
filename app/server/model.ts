import type { ModelPrediction } from "./types.js";

export const MODEL_VERSION = "minicpm-v-4.6-arc-v1";

/**
 * Prediction shown before the VLM has analyzed an event. Real predictions are
 * produced by scripts/arc_vlm_batch.py (MiniCPM-V) and loaded from
 * data/curated/labels/vlm_predictions.jsonl — see store.ts.
 */
export const NOT_ANALYZED: ModelPrediction = {
  label: "Not analyzed",
  arc: null,
  confidence: 0,
  when: null,
  evidence: null,
  model_version: MODEL_VERSION,
  analyzed_at: null,
};

/** Binary arc-detection bucket for confusion-matrix math. */
export function modelIsArcPositive(pred: ModelPrediction): boolean {
  return pred.arc === true;
}

export function humanIsArcPositive(label: string): boolean | null {
  if (label === "True Arc") return true;
  if (label === "Uncertain") return null; // excluded from precision/recall
  return false; // "No Arc"
}
