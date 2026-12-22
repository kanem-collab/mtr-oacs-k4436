import type { EventView, SparkDetectionResult } from "./api";

export const HUMAN_LABELS = ["True Arc", "No Arc", "Uncertain"];

/** Spark dual-head tier head (ai/pipeline/train/spark_dualhead.py). */
export const SPARK_TIER_LABELS = ["Normal spark", "Spark", "Excessive spark"] as const;

/** Queue / filter labels for spark-primary AI (not VLM Arc/No Arc). */
export const MODEL_LABELS = [
  ...SPARK_TIER_LABELS,
  "No spark detection",
  "False alarm (unclassified)",
  "Not analyzed",
];

/** Non-alerts pool: analyzed clips with no spark alert (stub FP until ViViT FP classifier ships). */
export const NON_ALERT_AI_LABELS = ["No spark detection", "False alarm (unclassified)"] as const;

export const NOT_ANALYZED_SPARK: SparkDetectionResult = {
  event_id: "",
  status: "not_analyzed",
  model_version: "",
  confidence_threshold: null,
  analyzed_at: null,
  error: null,
  sides: {},
  summary: {
    detected: false,
    peak_tier: null,
    max_spark_conf: 0,
    peak_tier_conf: null,
    peak_timestamp_ms: null,
    peak_side: null,
    segment_count: 0,
    box_count: 0,
    suggested_fp_label: null,
  },
};

export function sparkDetectionFor(view: EventView): SparkDetectionResult {
  return view.spark_detection ?? { ...NOT_ANALYZED_SPARK, event_id: view.event_id };
}

function topOhlClassName(view: EventView): string | null {
  const segs = [view.equipment_detection.sides.left, view.equipment_detection.sides.right].flatMap(
    (side) => side?.segments ?? [],
  );
  if (!segs.length) return null;
  const best = [...segs].sort((a, b) => b.max_confidence - a.max_confidence)[0];
  return best?.class_name ?? null;
}

/** Primary queue AI display string (spark tier · OHL class). */
export function formatQueueAiLabel(view: EventView): string {
  const spark = sparkDetectionFor(view);
  if (spark.status === "not_analyzed") return "Not analyzed";
  if (spark.status === "error") return "Spark error";

  if (spark.summary.detected && spark.summary.peak_tier) {
    const ohl = topOhlClassName(view);
    return ohl ? `${spark.summary.peak_tier} · ${ohl}` : spark.summary.peak_tier;
  }

  return (
    spark.summary.suggested_fp_label?.trim() ||
    "False alarm (unclassified)"
  );
}

/** Short label used for server `prediction` filter buckets. */
export function queueAiFilterLabel(view: EventView): string {
  const spark = sparkDetectionFor(view);
  if (spark.status === "not_analyzed") return "Not analyzed";
  if (spark.summary.detected && spark.summary.peak_tier) return spark.summary.peak_tier;
  if (spark.status === "analyzed" && !spark.summary.detected) {
    return spark.summary.suggested_fp_label?.trim() || "False alarm (unclassified)";
  }
  return "Not analyzed";
}

export function sparkTierColor(tier: string | null | undefined): string {
  switch (tier) {
    case "Excessive spark":
      return "red";
    case "Spark":
      return "orange";
    case "Normal spark":
      return "gold";
    case "No spark detection":
    case "False alarm (unclassified)":
      return "default";
    default:
      return "default";
  }
}

export const CONTEXTS = ["Overlap", "Neutral Section", "Section Insulator"];

/** Demo / OPMS track-section vocabulary (see Demo Test Plan). */
export const SECTION_INFO: Record<
  string,
  { demoName: string; opmsFolder: string; description: string }
> = {
  "Section Insulator": {
    demoName: "Section Insulator (SI)",
    opmsFolder: "Section Insulator",
    description:
      "Clip from a section insulator (SI) — an overhead-line device that electrically separates adjacent sections.",
  },
  Overlap: {
    demoName: "Overlap",
    opmsFolder: "Overlap",
    description:
      "Clip from an overlap — the transition where the pantograph moves between adjacent feeding sections.",
  },
  "Neutral Section": {
    demoName: "Phase Break",
    opmsFolder: "Neutral Section",
    description:
      "Clip from a neutral section / phase break — an unpowered gap between electrified sections.",
  },
};

export function contextSectionTitle(label: string): string {
  return SECTION_INFO[label]?.demoName ?? label;
}

export function contextSectionDescription(label: string): string | null {
  return SECTION_INFO[label]?.description ?? null;
}

export function contextOpmsFolder(label: string): string {
  return SECTION_INFO[label]?.opmsFolder ?? label;
}

export function humanLabelColor(label: string | null): string {
  switch (label) {
    case "True Arc":
      return "red";
    case "No Arc":
    case "False Positive": // legacy label
      return "blue";
    case "Uncertain":
      return "gold";
    default:
      return "default";
  }
}

export function modelLabelColor(label: string): string {
  if (label === "Arc") return "red";
  if (label === "No Arc") return "green";
  return "default"; // Not analyzed
}

/** Map a model prediction to a simple Yes/No/— display. */
export function modelArcText(arc: boolean | null): string {
  if (arc === true) return "Yes";
  if (arc === false) return "No";
  return "—";
}

export function contextColor(ctx: string): string {
  switch (ctx) {
    case "Overlap":
      return "purple";
    case "Neutral Section":
      return "cyan";
    case "Section Insulator":
      return "magenta";
    default:
      return "default";
  }
}

export function fmtMs(ms: number | null | undefined): string {
  if (ms === null || ms === undefined) return "—";
  return `${(ms / 1000).toFixed(2)}s`;
}

/** How each verification status of an alarm is shown. */
export const ALARM_STATUS: Record<string, { text: string; color: string }> = {
  unverified: { text: "Unverified", color: "#722ed1" },
  in_review: { text: "In review", color: "#1677ff" },
  verified: { text: "Verified", color: "#52c41a" },
  follow_up: { text: "Follow-up", color: "#fa8c16" },
  closed: { text: "Closed", color: "#8c8c8c" },
};
