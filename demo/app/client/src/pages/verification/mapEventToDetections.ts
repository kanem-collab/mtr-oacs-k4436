import type {
  ArcSegment,
  EquipmentDetectionSegment,
  EventView,
  SparkDetectionBox,
  SparkDetectionSegment,
} from "../../api";
import { sparkDetectionFor } from "../../constants";
import {
  equipmentTimelineBounds,
  sparkTimelineBounds,
} from "./detectionGanttBounds";
export type ApiSide = "left" | "right";
export type UiSide = "L" | "R";
export type DetKind = "ai" | "human" | "staged";

export interface Cls {
  id: string;
  name: string;
  color: string;
  spark: boolean;
}

export const CLASSES: Cls[] = [
  { id: "normal", name: "Normal spark", color: "#FFC107", spark: true },
  { id: "spark", name: "Spark", color: "#FF9800", spark: true },
  { id: "excessive", name: "Excessive spark", color: "#F44336", spark: true },
  { id: "yellow", name: "Yellow flame", color: "#FFEB3B", spark: true },
  { id: "si", name: "Section insulator", color: "#9C27B0", spark: false },
  { id: "overlap", name: "Overlap", color: "#3F51B5", spark: false },
  { id: "neutral", name: "Neutral section / phase break", color: "#2196F3", spark: false },
  { id: "false", name: "False detection", color: "#5D4037", spark: false },
];

export const cls = (id: string) => CLASSES.find((c) => c.id === id)!;

export interface Det {
  id: string;
  kind: DetKind;
  classId: string;
  side: UiSide;
  start: number;
  end: number;
  baseConf?: number;
  tierConf?: number;
  peakTs?: number;
  frames?: number[];
  framePaths?: string[];
  verdict: null | "correct" | "incorrect";
  lsTaskId: number | null;
  pendingSync: boolean;
  vlm: null | "holds" | "notholds";
  annotated: boolean;
  segmentId?: string;
}

let uid = 1;
export const newDetId = () => `d${uid++}`;

/** Stable across media-timeline offset remaps (do not use incremental ids for mapped bars). */
export function stableDetId(parts: string[]) {
  return parts.join("-");
}

export const uiSide = (side: ApiSide | ArcSegment["view"]): UiSide =>
  side === "right" ? "R" : "L";

export const apiSide = (side: UiSide): ApiSide => (side === "R" ? "right" : "left");

export const tierToClassId = (tier: string): string => {
  const t = tier.trim().toLowerCase();
  if (t === "normal spark") return "normal";
  if (t === "excessive spark") return "excessive";
  if (t === "yellow flame") return "yellow";
  if (t === "spark") return "spark";
  return "spark";
};

export const equipmentToClassId = (className: string): string => {
  const n = className.trim().toLowerCase();
  if (n === "section insulator") return "si";
  if (n === "overlap") return "overlap";
  if (n === "neutral section") return "neutral";
  return "si";
};

export const humanClassId = (humanLabel: string | null): string => {
  if (humanLabel === "True Arc") return "excessive";
  if (humanLabel === "No Arc") return "false";
  return "spark";
};

function tierForSparkSegment(
  side: ApiSide,
  seg: SparkDetectionSegment,
  boxes: SparkDetectionBox[],
): string {
  const inRange = boxes.filter(
    (b) => b.side === side && b.timestamp_ms >= seg.start_ms && b.timestamp_ms <= seg.end_ms,
  );
  if (!inRange.length) return "Spark";
  const best = [...inRange].sort((a, b) => b.tier_conf - a.tier_conf || b.spark_conf - a.spark_conf)[0];
  return best.tier || "Spark";
}

function normalizeMs(ms: number, offset: number) {
  return Math.max(0, ms - offset);
}

function vlmForSparkSide(event: EventView, side: ApiSide): null | "holds" | "notholds" {
  const pred = event.model_prediction.sides?.[side];
  if (!pred || pred.arc === null) return null;
  return pred.arc ? "holds" : "notholds";
}

function applyStoredDetectionVerdict(d: Det, event: EventView): Det {
  if (d.kind !== "ai") return d;
  const rec = event.detection_verdicts?.[d.id];
  if (rec) {
    return {
      ...d,
      verdict: rec.verdict,
      lsTaskId: rec.ls_task_id ?? null,
      pendingSync: !rec.ls_task_id && !!event.retrain?.label_studio_error,
    };
  }
  return d;
}

export function mapEventToDetections(
  event: EventView,
  mediaOffsets: Record<ApiSide, number>,
): Det[] {
  uid = 1;
  const out: Det[] = [];
  const spark = sparkDetectionFor(event);
  const sparkVlmRun = (["left", "right"] as const).some(
    (s) => event.model_prediction.sides?.[s]?.arc !== null && event.model_prediction.sides?.[s]?.arc !== undefined,
  );

  for (const side of ["left", "right"] as const) {
    const offset = mediaOffsets[side] ?? 0;
    const boxes = spark.sides[side]?.boxes ?? [];
    for (const seg of spark.sides[side]?.segments ?? []) {
      const tier = tierForSparkSegment(side, seg, boxes);
      const classId = tierToClassId(tier);
      const inSeg = boxes.filter(
        (b) => b.timestamp_ms >= seg.start_ms - 1 && b.timestamp_ms <= seg.end_ms + 1,
      );
      const peak = [...inSeg].sort((a, b) => b.spark_conf - a.spark_conf)[0];
      const annotated = spark.sides[side]?.annotated_frames ?? [];
      const frameItems = annotated.filter(
        (f) => f.timestamp_ms >= seg.start_ms - 80 && f.timestamp_ms <= seg.end_ms + 80,
      );
      const frames =
        frameItems.length > 0
          ? frameItems.map((f) => f.frame_index)
          : inSeg.map((b) => b.frame_index);
      const framePaths =
        frameItems.length > 0 ? frameItems.map((f) => f.image_path) : undefined;

      const { start, end, peakTs } = sparkTimelineBounds(event, side, seg, inSeg, offset);

      let det: Det = {
        id: stableDetId(["spark", side, String(seg.start_ms), String(seg.end_ms)]),
        kind: "ai",
        classId,
        side: uiSide(side),
        start,
        end,
        baseConf: peak?.spark_conf ?? seg.max_spark_conf,
        tierConf: peak?.tier_conf,
        peakTs,
        frames: frames.length ? frames : undefined,
        framePaths,
        verdict: null,
        lsTaskId: null,
        pendingSync: false,
        vlm: sparkVlmRun && cls(classId).spark ? vlmForSparkSide(event, side) : null,
        annotated: false,
      };
      det = applyStoredDetectionVerdict(det, event);
      out.push(det);
    }
  }

  for (const seg of equipmentSegmentsForEvent(event)) {
    const offset = mediaOffsets[seg.side] ?? 0;
    const { start, end, peakTs } = equipmentTimelineBounds(event, seg, offset);
    const det: Det = applyStoredDetectionVerdict(
      {
        id: stableDetId([
          "ohl",
          seg.side,
          seg.class_name,
          String(seg.start_ms),
          String(seg.end_ms),
        ]),
        kind: "ai",
        classId: equipmentToClassId(seg.class_name),
        side: uiSide(seg.side),
        start,
        end,
        baseConf: seg.max_confidence,
        peakTs,
        verdict: null,
        lsTaskId: null,
        pendingSync: false,
        vlm: null,
        annotated: false,
      },
      event,
    );
    out.push(det);
  }

  for (const seg of event.arc_segments) {
    const views: ApiSide[] = seg.view === "both" ? ["left", "right"] : [seg.view as ApiSide];
    for (const side of views) {
      const offset = mediaOffsets[side] ?? 0;
      out.push({
        id: newDetId(),
        kind: "human",
        // A bar saved from the page keeps the class the reviewer picked in its note; older segments fall back to the alarm's label.
        classId: CLASSES.find((c) => c.name === seg.note)?.id ?? humanClassId(event.human_label),
        side: uiSide(side),
        start: normalizeMs(seg.start_ms, offset),
        end: normalizeMs(seg.end_ms, offset),
        verdict: null,
        lsTaskId: event.retrain?.task_id ?? null,
        pendingSync: false,
        vlm: null,
        annotated: false,
        segmentId: seg.segment_id,
      });
    }
  }

  return out;
}

export function equipmentSegmentsForEvent(event: EventView): (EquipmentDetectionSegment & { side: ApiSide })[] {
  return (["left", "right"] as const).flatMap((side) => {
    const sideDetection = event.equipment_detection.sides[side];
    const stored = sideDetection?.segments ?? [];
    const hasNeutral = stored.some((s) => s.class_name === "neutral section");
    const fromNeutral =
      hasNeutral || !sideDetection?.neutral_boxes?.length
        ? []
        : buildSegmentsFromNeutralBoxes(sideDetection.neutral_boxes, side);
    return [...stored, ...fromNeutral].map((seg) => ({ ...seg, side }));
  });
}

function buildSegmentsFromNeutralBoxes(
  boxes: import("../../api").EquipmentDetectionBox[],
  side: ApiSide,
): EquipmentDetectionSegment[] {
  if (!boxes.length) return [];
  const timestamps = [...new Set(boxes.map((b) => b.timestamp_ms))].sort((a, b) => a - b);
  const groups: number[][] = [];
  let current = [timestamps[0]];
  for (const ts of timestamps.slice(1)) {
    if (ts - current[current.length - 1] <= 250) current.push(ts);
    else {
      groups.push(current);
      current = [ts];
    }
  }
  groups.push(current);
  return groups.flatMap((group) => {
    if (group.length < 2) return [];
    const startMs = Math.max(0, group[0] - 80);
    const endMs = group[group.length - 1] + 120;
    const durationMs = endMs - startMs;
    if (durationMs < 120) return [];
    const confidences = boxes
      .filter((b) => group.includes(b.timestamp_ms))
      .map((b) => b.confidence);
    return [
      {
        side,
        class_name: boxes[0].class_name,
        start_ms: startMs,
        end_ms: endMs,
        duration_ms: durationMs,
        max_confidence: Math.max(...confidences),
        mean_confidence:
          confidences.reduce((a, b) => a + b, 0) / Math.max(1, confidences.length),
        frame_count: group.length,
        box_count: confidences.length,
      },
    ];
  });
}

export function detsToArcSegments(
  eventId: string,
  humanDets: Det[],
  reviewer: string | null,
): ArcSegment[] {
  const now = new Date().toISOString();
  const byKey = new Map<string, ArcSegment>();
  for (const d of humanDets) {
    const view = apiSide(d.side);
    const key = d.segmentId ?? `${view}-${Math.round(d.start)}-${Math.round(d.end)}`;
    if (byKey.has(key) && d.side === "R" && byKey.get(key)!.view === "left") {
      byKey.set(key, { ...byKey.get(key)!, view: "both" });
      continue;
    }
    byKey.set(key, {
      event_id: eventId,
      segment_id: d.segmentId ?? key.replace(/[^a-zA-Z0-9-]/g, "-").slice(0, 32),
      view,
      start_ms: Math.round(d.start),
      end_ms: Math.round(d.end),
      duration_ms: Math.round(d.end - d.start),
      reviewer,
      reviewed_at: now,
    });
  }
  return [...byKey.values()];
}