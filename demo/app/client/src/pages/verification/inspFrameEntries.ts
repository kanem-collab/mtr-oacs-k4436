import type { EventView } from "../../api";
import { mediaUrl } from "../../api";
import { sparkDetectionFor } from "../../constants";
import { apiSide, cls, type ApiSide, type Det, type UiSide } from "./mapEventToDetections";

export type InspFrameEntry = {
  f: number;
  /** Timeline ms (UI, gantt, rails). */
  ts: number;
  src: string;
  /** Raw video ms from detection export — use for precise seek. */
  videoMs: number;
};

/** Pick annotated frame closest to timeline position (for inspector ↔ video sync). */
export function nearestInspFrameIndex(entries: InspFrameEntry[], timelineMs: number): number {
  if (!entries.length) return 0;
  let best = 0;
  let bestDist = Number.POSITIVE_INFINITY;
  for (let i = 0; i < entries.length; i++) {
    const dist = Math.abs(entries[i].ts - timelineMs);
    if (dist < bestDist) {
      bestDist = dist;
      best = i;
    }
  }
  return best;
}

const FRAME_MS = 1000 / 25;

function timelineMsFromVideo(
  side: UiSide,
  videoMs: number,
  mediaOffsets: Record<ApiSide, number>,
): number {
  const offset = mediaOffsets[apiSide(side)] ?? 0;
  return Math.max(0, videoMs - offset);
}

function equipmentClassName(classId: string): string | null {
  if (classId === "si") return "section insulator";
  if (classId === "overlap") return "overlap";
  if (classId === "neutral") return "neutral section";
  return null;
}

function equipmentFrameMatchesDet(
  event: EventView,
  api: ApiSide,
  det: Det,
  frameIndex: number,
  timestampMs: number,
): boolean {
  const want = equipmentClassName(det.classId);
  if (!want) return true;
  if (want === "neutral section") {
    const fr = event.equipment_detection.sides[api]?.annotated_frames?.find(
      (f) => f.frame_index === frameIndex && Math.abs(f.timestamp_ms - timestampMs) < 80,
    );
    if (fr && (fr.neutral_box_count ?? 0) > 0) return true;
    const neutral = event.equipment_detection.sides[api]?.neutral_boxes ?? [];
    return neutral.some(
      (b) =>
        b.frame_index === frameIndex &&
        Math.abs(b.timestamp_ms - timestampMs) < 80 &&
        b.class_name.toLowerCase().includes("neutral"),
    );
  }
  const boxes = event.equipment_detection.sides[api]?.boxes ?? [];
  return boxes.some(
    (b) =>
      b.frame_index === frameIndex &&
      Math.abs(b.timestamp_ms - timestampMs) < 80 &&
      b.class_name.toLowerCase() === want,
  );
}

function pickEquipmentFrames(
  det: Det,
  event: EventView,
  mediaOffsets: Record<ApiSide, number>,
): InspFrameEntry[] {
  const api = apiSide(det.side);
  const equipFrames = event.equipment_detection.sides[api]?.annotated_frames ?? [];
  if (!equipFrames.length) return [];

  const toEntry = (frameIndex: number, timestampMs: number, imagePath: string): InspFrameEntry => ({
    f: frameIndex,
    ts: timelineMsFromVideo(det.side, timestampMs, mediaOffsets),
    src: mediaUrl(imagePath),
    videoMs: timestampMs,
  });

  const inDet = equipFrames.filter((fr) => {
    const t = timelineMsFromVideo(det.side, fr.timestamp_ms, mediaOffsets);
    if (t < det.start - 80 || t > det.end + 80) return false;
    return equipmentFrameMatchesDet(event, api, det, fr.frame_index, fr.timestamp_ms);
  });

  let candidates = inDet;
  if (!candidates.length) {
    candidates = equipFrames.filter((fr) => {
      const t = timelineMsFromVideo(det.side, fr.timestamp_ms, mediaOffsets);
      return (
        t >= det.start - 250 &&
        t <= det.end + 250 &&
        equipmentFrameMatchesDet(event, api, det, fr.frame_index, fr.timestamp_ms)
      );
    });
  }
  if (!candidates.length) {
    candidates = equipFrames.filter((fr) =>
      equipmentFrameMatchesDet(event, api, det, fr.frame_index, fr.timestamp_ms),
    );
  }
  if (!candidates.length) {
    const anchor = det.peakTs ?? (det.start + det.end) / 2;
    const nearest = [...equipFrames]
      .map((fr) => ({
        fr,
        t: timelineMsFromVideo(det.side, fr.timestamp_ms, mediaOffsets),
      }))
      .sort((a, b) => Math.abs(a.t - anchor) - Math.abs(b.t - anchor))[0];
    if (nearest) candidates = [nearest.fr];
  }

  return candidates
    .sort((a, b) => a.timestamp_ms - b.timestamp_ms)
    .map((fr) => toEntry(fr.frame_index, fr.timestamp_ms, fr.image_path));
}

function pickSparkFrames(
  det: Det,
  event: EventView,
  mediaOffsets: Record<ApiSide, number>,
): InspFrameEntry[] {
  const sparkResult = sparkDetectionFor(event);
  const api = apiSide(det.side);
  const sparkFrames = sparkResult?.sides[api]?.annotated_frames ?? [];

  const toEntry = (frameIndex: number, timestampMs: number, imagePath: string): InspFrameEntry => ({
    f: frameIndex,
    ts: timelineMsFromVideo(det.side, timestampMs, mediaOffsets),
    src: mediaUrl(imagePath),
    videoMs: timestampMs,
  });

  const inDet = sparkFrames.filter((fr) => {
    const t = timelineMsFromVideo(det.side, fr.timestamp_ms, mediaOffsets);
    return t >= det.start - 80 && t <= det.end + 80;
  });
  if (inDet.length) {
    return inDet.map((fr) => toEntry(fr.frame_index, fr.timestamp_ms, fr.image_path));
  }

  if (det.framePaths?.length && det.frames?.length) {
    return det.frames.map((f, i) => {
      const timelineTs = det.peakTs ?? f * FRAME_MS;
      const offset = mediaOffsets[api] ?? 0;
      return {
        f,
        ts: timelineTs,
        src: mediaUrl(det.framePaths![Math.min(i, det.framePaths!.length - 1)]),
        videoMs: timelineTs + offset,
      };
    });
  }

  if (sparkFrames.length) {
    const anchor = det.peakTs ?? det.start;
    const near = [...sparkFrames]
      .map((fr) => ({
        fr,
        t: timelineMsFromVideo(det.side, fr.timestamp_ms, mediaOffsets),
      }))
      .filter(({ t }) => t >= det.start - 250 && t <= det.end + 250)
      .sort((a, b) => Math.abs(a.t - anchor) - Math.abs(b.t - anchor));
    if (near.length) {
      return near.map(({ fr }) => toEntry(fr.frame_index, fr.timestamp_ms, fr.image_path));
    }
    const nearest = [...sparkFrames]
      .map((fr) => ({
        fr,
        t: timelineMsFromVideo(det.side, fr.timestamp_ms, mediaOffsets),
      }))
      .sort((a, b) => Math.abs(a.t - anchor) - Math.abs(b.t - anchor))[0];
    if (nearest) {
      return [toEntry(nearest.fr.frame_index, nearest.fr.timestamp_ms, nearest.fr.image_path)];
    }
  }

  const boxes = sparkResult?.sides[api]?.boxes ?? [];
  const inRange = boxes
    .filter((b) => {
      const t = timelineMsFromVideo(det.side, b.timestamp_ms, mediaOffsets);
      return t >= det.start - 80 && t <= det.end + 80;
    })
    .sort((a, b) => a.timestamp_ms - b.timestamp_ms || a.frame_index - b.frame_index);
  if (inRange.length) {
    return inRange.map((b) => ({
      f: b.frame_index,
      ts: timelineMsFromVideo(det.side, b.timestamp_ms, mediaOffsets),
      src: "",
      videoMs: b.timestamp_ms,
    }));
  }

  return [];
}

/** Annotated / cached frames for one AI detection (spark or equipment). */
export function buildInspFrameEntries(
  det: Det,
  event: EventView,
  mediaOffsets: Record<ApiSide, number>,
): InspFrameEntry[] {
  if (det.kind !== "ai") return [];

  const entries = cls(det.classId).spark
    ? pickSparkFrames(det, event, mediaOffsets)
    : pickEquipmentFrames(det, event, mediaOffsets);

  if (entries.length) return entries;

  const ts = det.peakTs ?? det.start;
  const offset = mediaOffsets[apiSide(det.side)] ?? 0;
  return [{ f: det.frames?.[0] ?? 0, ts, src: "", videoMs: ts + offset }];
}