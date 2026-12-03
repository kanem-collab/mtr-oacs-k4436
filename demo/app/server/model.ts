import type { ModelPrediction, VlmSidePrediction } from "./types.js";

export const MODEL_VERSION = "minicpm-v-4.6-arc-v2";

/**
 * Prediction shown before the VLM has analyzed an event. Real predictions are
 * produced by ai/scripts/arc_vlm_batch.py (MiniCPM-V) and loaded from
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

function sideLabel(arc: boolean | null | undefined): string {
  if (arc === true) return "Arc";
  if (arc === false) return "No Arc";
  return "Not analyzed";
}

function isActionableArc(side: VlmSidePrediction | undefined): boolean {
  if (side?.arc !== true) return false;
  // The VLM can hallucinate a "single flash" on steady glare. Treat weak
  // positives as non-actionable unless the calibration signal found an isolated peak.
  return side.review === "strong_positive" || side.signal?.strong_isolated_peak === true;
}

/** Combine independent left/right clip results into one stored event prediction. */
export function mergeVlmSideResults(
  sides: Partial<Record<"left" | "right", VlmSidePrediction>>,
  analyzedAt: string,
): ModelPrediction {
  const left = sides.left;
  const right = sides.right;
  if (!left && !right) return NOT_ANALYZED;

  const sidesList = [left, right];
  const hasCalibrationMetadata = sidesList.some((side) => !!side?.review || !!side?.signal);
  const actionableSides = sidesList.filter(
    (side): side is VlmSidePrediction => !!side && isActionableArc(side),
  );
  const anyArc = hasCalibrationMetadata
    ? actionableSides.length > 0
    : left?.arc === true || right?.arc === true;
  const bothNo =
    left?.arc === false && right?.arc === false;
  const oneNo =
    (left?.arc === false && !right) || (right?.arc === false && !left);
  const onlyWeakArc =
    hasCalibrationMetadata && !anyArc && (left?.arc === true || right?.arc === true);

  let arc: boolean | null = null;
  if (anyArc) arc = true;
  else if (onlyWeakArc || bothNo || oneNo) arc = false;

  const confSource = arc === true && hasCalibrationMetadata ? actionableSides : sidesList;
  const confs = confSource
    .filter((s): s is VlmSidePrediction => !!s && typeof s.confidence === "number")
    .map((s) => s.confidence as number);
  let confidence = 0;
  if (confs.length) {
    confidence = arc === true ? Math.max(...confs) : Math.min(...confs);
  }

  const displaySides: Partial<Record<"left" | "right", VlmSidePrediction>> = {};
  for (const side of ["left", "right"] as const) {
    const value = sides[side];
    if (!value) continue;
    const original: VlmSidePrediction = value;
    displaySides[side] =
      hasCalibrationMetadata && original.arc === true && !isActionableArc(original)
        ? { ...original, arc: false }
        : original;
  }

  return {
    label: sideLabel(arc),
    arc,
    confidence,
    // Per-side when/evidence live under `sides`; event-level fields are derived only.
    when: null,
    evidence: null,
    model_version: MODEL_VERSION,
    analyzed_at: analyzedAt,
    sides: hasCalibrationMetadata ? displaySides : sides,
  };
}

/** Binary arc-detection bucket for confusion-matrix math. */
export function modelIsArcPositive(pred: ModelPrediction): boolean {
  return pred.arc === true;
}

export function humanIsArcPositive(label: string): boolean | null {
  if (label === "True Arc") return true;
  if (label === "Uncertain") return null; // excluded from precision/recall
  return false; // "No Arc"
}
