import type { EquipmentDetectionBox, EquipmentDetectionSegment } from "../../api";

export type ApiSide = "left" | "right";

export function sortBoxesForPairing(boxes: EquipmentDetectionBox[]) {
  return [...boxes].sort(
    (a, b) =>
      a.xywh_norm[0] - b.xywh_norm[0] ||
      a.xywh_norm[1] - b.xywh_norm[1] ||
      b.confidence - a.confidence,
  );
}

function interpolateBox(
  from: EquipmentDetectionBox,
  to: EquipmentDetectionBox,
  ratio: number,
  timestampMs: number,
): EquipmentDetectionBox {
  const lerp = (a: number, b: number) => a + (b - a) * ratio;
  return {
    ...from,
    frame_index: Math.round(lerp(from.frame_index, to.frame_index)),
    timestamp_ms: Math.round(timestampMs),
    confidence: lerp(from.confidence, to.confidence),
    xyxy_px: from.xyxy_px.map((v, i) => lerp(v, to.xyxy_px[i])) as EquipmentDetectionBox["xyxy_px"],
    xywh_norm: from.xywh_norm.map((v, i) =>
      Math.max(0, Math.min(1, lerp(v, to.xywh_norm[i]))),
    ) as EquipmentDetectionBox["xywh_norm"],
    track_id: from.track_id ?? to.track_id ?? null,
  };
}

/** Hold-last-box between keyed equipment frames; letterbox coords stay normalized to the video frame. */
export function smoothedEquipmentBoxes(
  side: ApiSide,
  sideMs: number,
  boxes: EquipmentDetectionBox[],
  segments: EquipmentDetectionSegment[],
): EquipmentDetectionBox[] {
  if (!boxes.length) return [];
  const className = boxes[0]?.class_name;
  if (!className) return [];
  const timestamps = [...new Set(boxes.map((b) => b.timestamp_ms))].sort((a, b) => a - b);
  const boxesAt = (ts: number) => sortBoxesForPairing(boxes.filter((b) => b.timestamp_ms === ts));

  const activeSegment = segments.find(
    (seg) =>
      seg.side === side &&
      seg.class_name === className &&
      sideMs >= seg.start_ms &&
      sideMs <= seg.end_ms,
  );
  if (!activeSegment) return [];

  const segmentTimestamps = timestamps.filter(
    (ts) => ts >= activeSegment.start_ms && ts <= activeSegment.end_ms,
  );
  if (!segmentTimestamps.length) return [];

  const prevTs = [...segmentTimestamps].reverse().find((ts) => ts <= sideMs);
  const nextTs = segmentTimestamps.find((ts) => ts >= sideMs);
  if (prevTs === undefined) return boxesAt(segmentTimestamps[0]);
  if (nextTs === undefined) return boxesAt(segmentTimestamps[segmentTimestamps.length - 1]);
  if (prevTs === nextTs) return boxesAt(prevTs);

  const prevBoxes = boxesAt(prevTs);
  const nextBoxes = boxesAt(nextTs);
  const pairCount = Math.min(prevBoxes.length, nextBoxes.length);
  if (pairCount <= 0) return prevBoxes.length ? prevBoxes : nextBoxes;
  const ratio = (sideMs - prevTs) / Math.max(1, nextTs - prevTs);
  return Array.from({ length: pairCount }, (_, i) =>
    interpolateBox(prevBoxes[i], nextBoxes[i], ratio, sideMs),
  );
}