import type { EventView, VerdictDetectionPayload } from "../api";
import { sparkDetectionFor } from "../constants";
import { equipmentSegmentsForEvent, stableDetId } from "./verification/mapEventToDetections";

/**
 * Every AI detection on an event, in the shape the verdict API expects.
 * Ids match the ones the Verification page builds, so a mark made in the queue
 * shows up there and vice versa. Times are source-video ms (no timeline offset).
 */
export function aiDetectionPayloads(event: EventView): VerdictDetectionPayload[] {
  const out: VerdictDetectionPayload[] = [];
  const spark = sparkDetectionFor(event);
  for (const side of ["left", "right"] as const) {
    for (const seg of spark.sides[side]?.segments ?? []) {
      out.push({
        detection_id: stableDetId(["spark", side, String(seg.start_ms), String(seg.end_ms)]),
        side,
        start_ms: Math.round(seg.start_ms),
        end_ms: Math.max(Math.round(seg.end_ms), Math.round(seg.start_ms) + 40),
      });
    }
  }
  for (const seg of equipmentSegmentsForEvent(event)) {
    out.push({
      detection_id: stableDetId([
        "ohl",
        seg.side,
        seg.class_name,
        String(seg.start_ms),
        String(seg.end_ms),
      ]),
      side: seg.side,
      start_ms: Math.round(seg.start_ms),
      end_ms: Math.max(Math.round(seg.end_ms), Math.round(seg.start_ms) + 40),
    });
  }
  return out;
}

export type QueueMark = "none" | "pending" | "partial" | "correct" | "incorrect" | "mixed";

export interface QueueMarkSummary {
  mark: QueueMark;
  total: number;
  correct: number;
  incorrect: number;
}

/** Overall review state of an event, from the stored per-detection verdicts. */
export function queueMarkFor(event: EventView): QueueMarkSummary {
  const dets = aiDetectionPayloads(event);
  const verdicts = event.detection_verdicts ?? {};
  let correct = 0;
  let incorrect = 0;
  for (const d of dets) {
    const v = verdicts[d.detection_id]?.verdict;
    if (v === "correct") correct += 1;
    else if (v === "incorrect") incorrect += 1;
  }
  const total = dets.length;
  const reviewed = correct + incorrect;
  let mark: QueueMark;
  if (total === 0) mark = "none";
  else if (reviewed === 0) mark = "pending";
  else if (reviewed < total) mark = "partial";
  else if (incorrect === 0) mark = "correct";
  else if (correct === 0) mark = "incorrect";
  else mark = "mixed";
  return { mark, total, correct, incorrect };
}
