import type { EventView } from "../../api";
import { sparkDetectionFor } from "../../constants";
import { apiSide, type ApiSide } from "./mapEventToDetections";

export type VideoFrameSample = {
  timelineMs: number;
  frameIndex: number;
  videoMs: number;
};

function toTimeline(videoMs: number, offset: number): number {
  return Math.max(0, videoMs - offset);
}

/** Distinct decoded/sampled frames for a camera from detection outputs (not a fixed FPS). */
export function listAvailableFramesOnSide(
  event: EventView,
  side: ApiSide,
  mediaOffsets: Record<ApiSide, number>,
  rangeStartTimeline?: number,
  rangeEndTimeline?: number,
): VideoFrameSample[] {
  const offset = mediaOffsets[side] ?? 0;
  const byTimeline = new Map<number, VideoFrameSample>();

  const add = (videoMs: number, frameIndex: number) => {
    const timelineMs = toTimeline(videoMs, offset);
    if (rangeStartTimeline !== undefined && timelineMs < rangeStartTimeline - 1) return;
    if (rangeEndTimeline !== undefined && timelineMs > rangeEndTimeline + 1) return;
    const existing = byTimeline.get(timelineMs);
    if (!existing || frameIndex < existing.frameIndex) {
      byTimeline.set(timelineMs, { timelineMs, frameIndex, videoMs });
    }
  };

  const equip = event.equipment_detection.sides[side];
  for (const b of equip?.boxes ?? []) add(b.timestamp_ms, b.frame_index);
  for (const b of equip?.neutral_boxes ?? []) add(b.timestamp_ms, b.frame_index);
  for (const f of equip?.annotated_frames ?? []) add(f.timestamp_ms, f.frame_index);

  const spark = sparkDetectionFor(event).sides[side];
  for (const b of spark?.boxes ?? []) add(b.timestamp_ms, b.frame_index);
  for (const f of spark?.annotated_frames ?? []) add(f.timestamp_ms, f.frame_index);

  return [...byTimeline.values()].sort(
    (a, b) => a.timelineMs - b.timelineMs || a.frameIndex - b.frameIndex,
  );
}

export function nearestAvailableFrameIndex(samples: VideoFrameSample[], timelineMs: number): number {
  if (!samples.length) return -1;
  let best = 0;
  let bestDist = Number.POSITIVE_INFINITY;
  for (let i = 0; i < samples.length; i++) {
    const dist = Math.abs(samples[i].timelineMs - timelineMs);
    if (dist < bestDist) {
      bestDist = dist;
      best = i;
    }
  }
  return best;
}

export function snapToNearestAvailableFrame(timelineMs: number, samples: VideoFrameSample[]): number {
  if (!samples.length) return timelineMs;
  return samples[nearestAvailableFrameIndex(samples, timelineMs)].timelineMs;
}

export function stepAvailableFrameTimeline(
  samples: VideoFrameSample[],
  currentTimelineMs: number,
  dir: -1 | 1,
): number | null {
  if (!samples.length) return null;
  const idx = nearestAvailableFrameIndex(samples, currentTimelineMs);
  const nextIdx = idx + dir;
  if (nextIdx < 0 || nextIdx >= samples.length) return null;
  return samples[nextIdx].timelineMs;
}

export function frameAtTimeline(
  samples: VideoFrameSample[],
  timelineMs: number,
): VideoFrameSample | null {
  if (!samples.length) return null;
  return samples[nearestAvailableFrameIndex(samples, timelineMs)];
}

/** Median gap between known frames (fallback scrub step when a side has no detection samples). */
export function medianFrameSpacingMs(samples: VideoFrameSample[]): number | null {
  if (samples.length < 2) return null;
  const deltas: number[] = [];
  for (let i = 1; i < samples.length; i++) {
    const d = samples[i].timelineMs - samples[i - 1].timelineMs;
    if (d > 0 && d < 2000) deltas.push(d);
  }
  if (!deltas.length) return null;
  deltas.sort((a, b) => a - b);
  return deltas[Math.floor(deltas.length / 2)];
}