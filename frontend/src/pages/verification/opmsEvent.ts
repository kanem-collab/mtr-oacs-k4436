import type { AlarmDetail, AssetInfo, EventView } from "../../api";
import { NOT_ANALYZED_SPARK } from "../../constants";

/** An alarm ID from the database; demo events have short IDs of their own. */
export const isAlarmId = (id: string) => /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(id);

/**
 * An alarm from the database in the shape the verification page works with, without AI results,
 * labels or notes: those are still kept in the demo store, by demo event.
 */
export function eventFromAlarm(alarm: AlarmDetail): EventView {
  const file = (kind: string, camera: string) => {
    const files = alarm.media.filter((m) => m.kind === kind && m.camera === camera);
    // The browser copy, where there is one, plays in every browser.
    return files.find((m) => m.variant === "browser") ?? files[0];
  };
  const asset = (kind: string, camera: string): AssetInfo => {
    const found = file(kind, camera);
    return {
      path: found?.url ?? null,
      size_bytes: found?.size_bytes ?? 0,
      is_zero_byte: false,
      exists: Boolean(found),
    };
  };
  const assets = {
    left_jpg: asset("image", "left"),
    left_mp4: asset("video", "left"),
    right_jpg: asset("image", "right"),
    right_mp4: asset("video", "right"),
  };
  return {
    event_id: alarm.source_alarm_id,
    event_date: alarm.occurred_at,
    sort_key: "",
    source_group: alarm.source,
    context_label: alarm.context_label ?? "—",
    line: alarm.line_code,
    source_path: "",
    aliases: [],
    left_jpg: assets.left_jpg.path,
    left_mp4: assets.left_mp4.path,
    right_jpg: assets.right_jpg.path,
    right_mp4: assets.right_mp4.path,
    assets,
    media_complete: alarm.media_complete,
    metadata: { overlay_arc_duration_ms: null },
    model_prediction: {
      label: "",
      arc: null,
      confidence: 0,
      when: null,
      evidence: null,
      model_version: "",
      analyzed_at: null,
    },
    equipment_detection: {
      event_id: alarm.source_alarm_id,
      status: "not_analyzed",
      model_version: "",
      analyzed_at: null,
      error: null,
      sides: {},
    } as unknown as EventView["equipment_detection"],
    spark_detection: { ...NOT_ANALYZED_SPARK, event_id: alarm.source_alarm_id },
    human_label: null,
    arc_segments: [],
    comments: [],
    derived: { has_temporal_label: false, arc_duration_ms: null },
    verification_status: "unverified",
    reviewer: null,
    reviewed_at: null,
  };
}
