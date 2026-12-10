import type { UiSide as Side } from "./mapEventToDetections";
import { MIN_SEGMENT_FRAME_MS } from "./videoFrame";

const FRAME_MS = MIN_SEGMENT_FRAME_MS;

/** Main transport: advance one decoded frame period per step (not detection keyframes). */
export function stepTimelineMs(currentMs: number, dir: -1 | 1, durationMs: number): number {
  const next = currentMs + dir * FRAME_MS;
  return Math.max(0, Math.min(durationMs, next));
}

export function stepVisibleSides(
  sides: Side[],
  sideTimes: Record<Side, number>,
  dir: -1 | 1,
  durationForSide: (side: Side) => number,
): Record<Side, number> {
  const out = { ...sideTimes };
  for (const side of sides) {
    out[side] = stepTimelineMs(sideTimes[side], dir, durationForSide(side));
  }
  return out;
}