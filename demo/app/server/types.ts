export interface AssetInfo {
  path: string | null;
  size_bytes: number;
  is_zero_byte: boolean;
  exists: boolean;
}

export interface CatalogRecord {
  event_id: string;
  event_date: string | null;
  sort_key: string;
  source_group: string;
  context_label: string;
  line?: string | null;
  environment?: string | null;
  source_path: string;
  aliases: string[];
  left_jpg: string | null;
  right_jpg: string | null;
  left_mp4: string | null;
  right_mp4: string | null;
  assets: {
    left_jpg: AssetInfo;
    left_mp4: AssetInfo;
    right_jpg: AssetInfo;
    right_mp4: AssetInfo;
  };
  media_complete: boolean;
  metadata: {
    overlay_arc_duration_ms: number | null;
    [key: string]: unknown;
  };
}

export interface VlmSidePrediction {
  arc: boolean | null;
  confidence: number | null;
  when: string | null;
  evidence: string | null;
  signal?: {
    peak_time: number | null;
    peak_hot_pct: number;
    neighbor_hot_pct: number;
    isolation_ratio: number;
    strong_isolated_peak: boolean;
  };
  review?: "strong_positive" | "weak_positive" | "negative" | null;
}

export interface ModelPrediction {
  /** "Arc" | "No Arc" | "Not analyzed" */
  label: string;
  /** true = arc, false = no arc, null = not analyzed yet */
  arc: boolean | null;
  confidence: number;
  /** e.g. "[t=3.52s]" or null */
  when: string | null;
  evidence: string | null;
  model_version: string;
  analyzed_at: string | null;
  /** Per-camera results when both views were analyzed. */
  sides?: Partial<Record<"left" | "right", VlmSidePrediction>>;
}

export interface EquipmentDetectionBox {
  side: "left" | "right";
  frame_index: number;
  timestamp_ms: number;
  class_name: string;
  confidence: number;
  xyxy_px: [number, number, number, number];
  xywh_norm: [number, number, number, number];
  track_id?: string | null;
  source_box_index?: number;
}

export interface EquipmentDetectionSegment {
  side: "left" | "right";
  class_name: string;
  start_ms: number;
  end_ms: number;
  duration_ms: number;
  max_confidence: number;
  mean_confidence: number;
  frame_count: number;
  box_count: number;
}

export interface EquipmentAnnotatedFrame {
  side: "left" | "right";
  frame_index: number;
  timestamp_ms: number;
  image_path: string;
  box_count: number;
  neutral_box_count?: number;
}

export type SparkTierName = "Normal spark" | "Spark" | "Excessive spark";

export interface SparkDetectionBox {
  side: "left" | "right";
  frame_index: number;
  timestamp_ms: number;
  tier: SparkTierName | string;
  spark_conf: number;
  tier_conf: number;
  xyxy_px: [number, number, number, number];
  xywh_norm: [number, number, number, number];
}

export interface SparkFrameScore {
  frame_index: number;
  timestamp_ms: number;
  spark_conf: number;
}

export interface SparkDetectionSegment {
  side?: "left" | "right";
  start_ms: number;
  end_ms: number;
  duration_ms: number;
  frame_count: number;
  max_spark_conf: number;
}

export interface SparkPeakDetection {
  side: "left" | "right";
  frame_index: number;
  timestamp_ms: number;
  tier: SparkTierName | string;
  spark_conf: number;
  tier_conf: number;
  xyxy_px: [number, number, number, number];
}

export interface SparkAnnotatedFrame {
  side: "left" | "right";
  frame_index: number;
  timestamp_ms: number;
  image_path: string;
  box_count: number;
  is_peak?: boolean;
}

export interface SparkDetectionResult {
  event_id: string;
  status: "not_analyzed" | "analyzed" | "error";
  model_version: string;
  confidence_threshold?: number | null;
  analyzed_at: string | null;
  error: string | null;
  sides: {
    left?: {
      video: string | null;
      duration_ms: number | null;
      frame_count: number;
      frame_scores: SparkFrameScore[];
      boxes: SparkDetectionBox[];
      segments: SparkDetectionSegment[];
      peak: SparkPeakDetection | null;
      annotated_frames?: SparkAnnotatedFrame[];
    };
    right?: {
      video: string | null;
      duration_ms: number | null;
      frame_count: number;
      frame_scores: SparkFrameScore[];
      boxes: SparkDetectionBox[];
      segments: SparkDetectionSegment[];
      boxes: SparkDetectionBox[];
      segments: SparkDetectionSegment[];
      peak: SparkPeakDetection | null;
      annotated_frames?: SparkAnnotatedFrame[];
    };
  };
  summary: {
    box_count: number;
    segment_count: number;
    detected: boolean;
    max_spark_conf: number;
    peak_tier: SparkTierName | string | null;
    peak_tier_conf?: number | null;
    peak_timestamp_ms: number | null;
    peak_side?: "left" | "right" | null;
    annotated_frame_count?: number;
  };
}

export interface EquipmentDetectionResult {
  event_id: string;
  status: "not_analyzed" | "analyzed" | "error";
  model_version: string;
  confidence_threshold?: number | null;
  neutral_confidence_threshold?: number | null;
  analyzed_at: string | null;
  error: string | null;
  sides: {
    left?: {
      video: string | null;
      annotated_video?: string | null;
      duration_ms: number | null;
      frame_count: number;
      boxes: EquipmentDetectionBox[];
      neutral_boxes?: EquipmentDetectionBox[];
      annotated_frames?: EquipmentAnnotatedFrame[];
      segments: EquipmentDetectionSegment[];
    };
    right?: {
      video: string | null;
      annotated_video?: string | null;
      duration_ms: number | null;
      frame_count: number;
      boxes: EquipmentDetectionBox[];
      neutral_boxes?: EquipmentDetectionBox[];
      annotated_frames?: EquipmentAnnotatedFrame[];
      segments: EquipmentDetectionSegment[];
    };
  };
  summary: {
    box_count: number;
    neutral_box_count?: number;
    annotated_frame_count?: number;
    segment_count: number;
    detected: boolean;
    max_confidence: number;
    max_neutral_confidence?: number;
  };
}

export interface ArcSegment {
  event_id: string;
  segment_id: string;
  view: "left" | "right" | "both";
  start_ms: number;
  end_ms: number;
  duration_ms: number;
  reviewer: string | null;
  reviewed_at: string | null;
  note?: string;
}

export interface Comment {
  event_id: string;
  comment_id: string;
  author: string;
  text: string;
  created_at: string;
}

export interface DetectionVerdictEntry {
  detection_id: string;
  side: "left" | "right";
  start_ms: number;
  end_ms: number;
  verdict: "correct" | "incorrect";
  reviewed_at: string;
  ls_task_id?: number | null;
}

export interface LabelState {
  human_label: string | null;
  reviewer: string | null;
  reviewed_at: string | null;
  verification_status: "unverified" | "verified";
  detection_verdict?: "correct" | "incorrect" | null;
  detection_verdicts?: Record<string, DetectionVerdictEntry> | null;
  retrain?: {
    status: "queued" | "sent";
    queued_at: string;
    task_id?: number | null;
    label_studio_project_id?: number | null;
    label_studio_project_title?: string | null;
    label_studio_error?: string | null;
  } | null;
}

export type TrackDirection = "up" | "down";

export type AlarmGrade = "critical" | "serious" | "general" | "normal";

/** One alarm row from the OPMS export (datasets/Labels_*.csv). */
export interface OpmsAlarm {
  fault_id: string;
  /** "YYYY-MM-DD HH:mm:ss.SSS", local time as OPMS records it. */
  datetime: string;
  date: string;
  month: string;
  line: string | null;
  car_id: string | null;
  /** Faulty equipment (faultItem), e.g. PT1. */
  fault_item: string | null;
  /** Fault item (faultType) as OPMS names it, e.g. 燃弧时长 (arc duration). */
  fault_type: string | null;
  unit: string | null;
  /** Arc duration (FaultValue, ms). */
  arc_ms: number | null;
  grade: AlarmGrade | null;
  grade_raw: string | null;
  track_raw: string | null;
  track_direction: TrackDirection | null;
  /** Station the alarm happened after, as OPMS names it (null if unknown). */
  station: string | null;
  next_station: string | null;
  /** Section name when the fault section is not station-to-station (e.g. HTD_E1-E6). */
  section: string | null;
  chainage_km: number | null;
  distance_from_station_km: number | null;
  speed_kmh: number | null;
}

/** Where an alarm happened, shown in the queue and on the verification page. */
export interface AlarmLocation {
  /** "opms": matched to the OPMS export; "catalog": read from the catalog metadata. */
  source: "opms" | "catalog";
  fault_id: string | null;
  /** OPMS line code (erl, tml2, tcl2...) and its name. */
  line: string | null;
  line_name: string | null;
  /** Train number (carId). */
  train: string | null;
  fault_item: string | null;
  fault_type: string | null;
  fault_type_name: string | null;
  fault_value: number | null;
  unit: string | null;
  station: string | null;
  station_label: string | null;
  next_station: string | null;
  next_station_label: string | null;
  section: string | null;
  chainage_km: number | null;
  distance_from_station_km: number | null;
  track_direction: TrackDirection | null;
  track_raw: string | null;
  speed_kmh: number | null;
  grade: AlarmGrade | null;
  arc_ms: number | null;
}

export interface EventView extends CatalogRecord {
  location: AlarmLocation | null;
  model_prediction: ModelPrediction;
  spark_detection: SparkDetectionResult;
  equipment_detection: EquipmentDetectionResult;
  human_label: string | null;
  arc_segments: ArcSegment[];
  comments: Comment[];
  derived: {
    has_temporal_label: boolean;
    arc_duration_ms: number | null;
  };
  verification_status: "unverified" | "verified";
  reviewer: string | null;
  reviewed_at: string | null;
  detection_verdict?: "correct" | "incorrect" | null;
  detection_verdicts?: Record<string, DetectionVerdictEntry> | null;
  retrain?: LabelState["retrain"];
}

export interface ActivityEntry {
  ts: string;
  actor: string;
  action: string;
  event_id?: string;
  detail?: string;
}
