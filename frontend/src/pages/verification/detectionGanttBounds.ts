import type { EquipmentDetectionBox, EquipmentDetectionSegment, EventView, SparkDetectionBox } from "../../api";
import type { ApiSide } from "./mapEventToDetections";
import { MIN_SEGMENT_FRAME_MS } from "./videoFrame";

/** Gantt paint: zero-duration segment still gets a sliver (CSS also has min-width). */
export function ganttBarEndTimeline(start: number, end: number): number {
  if (end > start) return end;
  return start + MIN_SEGMENT_FRAME_MS;
}

export function normalizeTimelineMs(videoMs: number, offset: number): number {
  return Math.max(0, videoMs - offset);
}

function clampToPlayable(start: number, end: number, playableEnd: number | null): { start: number; end: number } {
  if (playableEnd == null || playableEnd <= 0) return { start, end: ganttBarEndTimeline(start, end) };
  const s = Math.max(0, Math.min(start, playableEnd));
  const e = Math.max(s, Math.min(end, playableEnd));
  return { start: s, end: ganttBarEndTimeline(s, e) };
}

export function playableEndTimelineMs(
  event: EventView,
  side: ApiSide,
  offset: number,
): number | null {
  const sparkDur = event.spark_detection?.sides[side]?.duration_ms;
  const equipDur = event.equipment_detection?.sides[side]?.duration_ms;
  const dur = sparkDur ?? equipDur;
  if (dur == null || dur <= 0) return null;
  return normalizeTimelineMs(dur, offset);
}

function boxesInSegmentRange(
  boxes: EquipmentDetectionBox[],
  className: string,
  seg: EquipmentDetectionSegment,
): EquipmentDetectionBox[] {
  const want = className.trim().toLowerCase();
  return boxes.filter(
    (b) =>
      b.class_name.trim().toLowerCase() === want &&
      b.timestamp_ms >= seg.start_ms - 1 &&
      b.timestamp_ms <= seg.end_ms + 1,
  );
}

export function equipmentTimelineBounds(
  event: EventView,
  seg: EquipmentDetectionSegment & { side: ApiSide },
  offset: number,
): { start: number; end: number; peakTs: number } {
  const sideDet = event.equipment_detection.sides[seg.side];
  const playableEnd = playableEndTimelineMs(event, seg.side, offset);
  let source: EquipmentDetectionBox[] = [];
  if (seg.class_name.trim().toLowerCase() === "neutral section") {
    source =
      sideDet?.neutral_boxes?.filter(
        (b) => b.timestamp_ms >= seg.start_ms - 1 && b.timestamp_ms <= seg.end_ms + 1,
      ) ?? [];
  } else {
    source = boxesInSegmentRange(sideDet?.boxes ?? [], seg.class_name, seg);
  }
  if (!source.length) {
    const start = normalizeTimelineMs(seg.start_ms, offset);
    const end = normalizeTimelineMs(seg.end_ms, offset);
    const c = clampToPlayable(start, end, playableEnd);
    return { ...c, peakTs: c.start };
  }
  const ts = source.map((b) => b.timestamp_ms);
  const start = normalizeTimelineMs(Math.min(...ts), offset);
  const end = normalizeTimelineMs(Math.max(...ts), offset);
  const c = clampToPlayable(start, end, playableEnd);
  const best = [...source].sort((a, b) => b.confidence - a.confidence)[0];
  return { ...c, peakTs: normalizeTimelineMs(best.timestamp_ms, offset) };
}

export function sparkTimelineBounds(
  event: EventView,
  side: ApiSide,
  seg: { start_ms: number; end_ms: number },
  inSeg: SparkDetectionBox[],
  offset: number,
): { start: number; end: number; peakTs: number } {
  const playableEnd = playableEndTimelineMs(event, side, offset);
  let startMs = seg.start_ms;
  let endMs = seg.end_ms;
  if (inSeg.length) {
    const ts = inSeg.map((b) => b.timestamp_ms);
    startMs = Math.min(...ts);
    endMs = Math.max(...ts);
  }
  const start = normalizeTimelineMs(startMs, offset);
  const end = normalizeTimelineMs(endMs, offset);
  const c = clampToPlayable(start, end, playableEnd);
  const peak = inSeg.length
    ? normalizeTimelineMs(
        [...inSeg].sort((a, b) => b.spark_conf - a.spark_conf)[0].timestamp_ms,
        offset,
      )
    : c.start;
  return { start: c.start, end: c.end, peakTs: peak };
}

/**
 * Timeline ms to seek when selecting an AI bar — first annotated/detection frame, not padded segment edge.
 */
export function seekMsForDetection(
  d: { start: number; end: number; peakTs?: number },
  inspFrames?: { ts: number }[],
): number {
  if (inspFrames?.length) return inspFrames[0].ts;
  if (d.peakTs != null && d.peakTs >= d.start - 1 && d.peakTs <= d.end + 1) return d.peakTs;
  return d.start;
}