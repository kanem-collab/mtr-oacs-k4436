import type { EventView } from "../../api";
import { apiSide, type UiSide as Side } from "./mapEventToDetections";

export interface DemoPlaybackMp4 {
  left?: string | null;
  right?: string | null;
}

/**
 * Verification playback order (boxes must match JSONL / gantt):
 * 1. Composite verification MP4 (spark + equipment burned from JSONL)
 * 2. Spark annotated MP4
 * 3. Equipment annotated MP4
 * 3. Demo SAMPLE overlay from catalog metadata
 * 4. Raw taxonomy clip
 */
export function playbackMp4ForSide(event: EventView, side: Side): string | null {
  const api = apiSide(side);
  const raw = api === "left" ? event.left_mp4 : event.right_mp4;
  const spark = event.spark_detection?.sides[api]?.annotated_video;
  const equip = event.equipment_detection.sides[api]?.annotated_video;
  const verification =
    spark?.includes("_verification.mp4") ? spark : equip?.includes("_verification.mp4") ? equip : null;
  if (verification) return verification;
  const detectionBake =
    spark && event.spark_detection.status === "analyzed"
      ? spark
      : equip && event.equipment_detection.status === "analyzed"
        ? equip
        : spark ?? equip;
  if (detectionBake) return detectionBake;

  const playback = (event.metadata?.playback_mp4 as DemoPlaybackMp4 | undefined)?.[api];
  if (playback) return playback;

  const asset = api === "left" ? event.assets.left_mp4 : event.assets.right_mp4;
  if (raw && asset.exists && !asset.is_zero_byte) return raw;
  return null;
}

export function demoPrimaryView(event: EventView): "left" | "right" | null {
  const v = event.metadata?.demo_primary_view;
  return v === "left" || v === "right" ? v : null;
}