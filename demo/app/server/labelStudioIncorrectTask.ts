import type { EventView, EquipmentDetectionBox, SparkDetectionBox } from "./types.js";
import { LABEL_STUDIO_FPS } from "./detectionClip.js";

export interface DetectionTarget {
  detection_id: string;
  side: "left" | "right";
  start_ms: number;
  end_ms: number;
}

export interface LsIncorrectTaskPayload {
  data: Record<string, string | number>;
  predictions: Record<string, unknown>[];
  aiClassDisplay: string;
}

function equipmentDisplayName(className: string): string {
  const n = className.trim().toLowerCase();
  if (n === "neutral section") return "Phase break (neutral section)";
  if (n === "section insulator") return "Section insulator";
  if (n === "overlap") return "Overlap";
  return className.trim();
}

function tierToAlarmName(tier: string): string {
  const t = tier.trim().toLowerCase();
  if (t === "normal spark") return "Normal spark";
  if (t === "excessive spark") return "Excessive spark";
  if (t === "yellow flame") return "Yellow flame";
  if (t === "spark") return "Spark";
  return tier.trim() || "Spark";
}

function pickSparkBox(
  boxes: SparkDetectionBox[],
  side: "left" | "right",
  startMs: number,
  endMs: number,
): SparkDetectionBox | null {
  const inRange = boxes.filter(
    (b) =>
      b.side === side &&
      b.timestamp_ms >= startMs - 1 &&
      b.timestamp_ms <= endMs + 1,
  );
  if (!inRange.length) return null;
  return [...inRange].sort(
    (a, b) => b.tier_conf - a.tier_conf || b.spark_conf - a.spark_conf,
  )[0];
}

function pickEquipmentBox(
  boxes: EquipmentDetectionBox[],
  side: "left" | "right",
  startMs: number,
  endMs: number,
  className: string,
): EquipmentDetectionBox | null {
  const want = className.trim().toLowerCase();
  const inRange = boxes.filter(
    (b) =>
      b.side === side &&
      b.timestamp_ms >= startMs - 1 &&
      b.timestamp_ms <= endMs + 1 &&
      b.class_name.trim().toLowerCase() === want,
  );
  if (!inRange.length) return null;
  return [...inRange].sort((a, b) => b.confidence - a.confidence)[0];
}

export function resolveIncorrectDetectionClass(
  event: EventView,
  target: DetectionTarget,
): { display: string } {
  const { side, start_ms, end_ms, detection_id } = target;
  const id = detection_id.toLowerCase();

  if (id.startsWith("ohl-") || id.includes("section") || id.includes("overlap") || id.includes("neutral")) {
    const equip = event.equipment_detection?.sides?.[side];
    const seg = equip?.segments?.find(
      (s) =>
        s.side === side &&
        Math.round(s.start_ms) === Math.round(start_ms) &&
        Math.round(s.end_ms) === Math.round(end_ms),
    );
    const name = equipmentDisplayName(seg?.class_name ?? "section insulator");
    return { display: name };
  }

  const spark = event.spark_detection;
  const boxes = spark?.sides?.[side]?.boxes ?? [];
  const box = pickSparkBox(boxes, side, start_ms, end_ms);
  const tier = box?.tier ?? spark?.summary?.peak_tier ?? "Spark";
  const display = tierToAlarmName(String(tier));
  return { display };
}

function normBoxToLsPercent(xywh: [number, number, number, number]) {
  const [x, y, w, h] = xywh;
  return {
    x: x * 100,
    y: y * 100,
    width: w * 100,
    height: h * 100,
  };
}

function buildVideoRectanglePrediction(opts: {
  label: string;
  frame: number;
  timeSec: number;
  framesCount: number;
  xywhNorm: [number, number, number, number];
}): Record<string, unknown> {
  const { x, y, width, height } = normBoxToLsPercent(opts.xywhNorm);
  const duration = opts.framesCount / LABEL_STUDIO_FPS;
  return {
    from_name: "box",
    to_name: "video",
    type: "videorectangle",
    origin: "prediction",
    value: {
      labels: [opts.label],
      framesCount: opts.framesCount,
      duration,
      sequence: [
        {
          frame: opts.frame,
          enabled: false,
          rotation: 0,
          x,
          y,
          width,
          height,
          time: opts.timeSec,
        },
      ],
    },
  };
}

export function buildIncorrectLabelStudioTask(
  event: EventView,
  target: DetectionTarget,
  videoUrl: string,
  framesCount: number,
): LsIncorrectTaskPayload {
  const { display } = resolveIncorrectDetectionClass(event, target);
  const title = `${event.event_id} - False detection: ${display}`;
  const fps = LABEL_STUDIO_FPS;

  const data: Record<string, string | number> = {
    title,
    video: videoUrl,
    fps,
    frames_count: framesCount,
    event_id: event.event_id,
    task_key: `${event.event_id}:${target.detection_id}`,
  };

  const predictions: Record<string, unknown>[] = [];
  const { side, start_ms, end_ms } = target;
  let xywh: [number, number, number, number] | null = null;
  let peakMs = start_ms + Math.max(0, (end_ms - start_ms) / 2);

  const sparkSide = event.spark_detection?.sides?.[side];
  const sparkBox = pickSparkBox(sparkSide?.boxes ?? [], side, start_ms, end_ms);
  if (sparkBox?.xywh_norm) {
    xywh = sparkBox.xywh_norm;
    peakMs = sparkBox.timestamp_ms;
  } else {
    const equipSide = event.equipment_detection?.sides?.[side];
    const seg = equipSide?.segments?.find(
      (s) => s.side === side && s.start_ms <= end_ms && s.end_ms >= start_ms,
    );
    if (seg) {
      const eBox = pickEquipmentBox(
        equipSide?.boxes ?? [],
        side,
        start_ms,
        end_ms,
        seg.class_name,
      );
      if (eBox?.xywh_norm) {
        xywh = eBox.xywh_norm;
        peakMs = eBox.timestamp_ms;
      }
    }
  }

  if (!xywh) {
    const peak = sparkSide?.peak;
    if (peak?.side === side && peak.xyxy_px) {
      const box = sparkSide?.boxes?.find(
        (b) => Math.abs(b.timestamp_ms - peak.timestamp_ms) < 50,
      );
      if (box?.xywh_norm) {
        xywh = box.xywh_norm;
        peakMs = box.timestamp_ms;
      }
    }
  }

  const relMs = Math.max(0, peakMs - start_ms);
  const frame = Math.max(
    1,
    Math.min(framesCount, Math.round((relMs / 1000) * fps) + 1),
  );
  const timeSec = Math.max(0, relMs / 1000);

  if (xywh) {
    // Single videorectangle only — separate `labels` predictions duplicate the class and crash the video UI.
    predictions.push(
      buildVideoRectanglePrediction({
        label: display,
        frame,
        timeSec,
        framesCount,
        xywhNorm: xywh,
      }),
    );
  }

  return { data, predictions, aiClassDisplay: display };
}