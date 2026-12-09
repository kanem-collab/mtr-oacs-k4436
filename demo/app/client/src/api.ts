export interface AssetInfo {
  path: string | null;
  size_bytes: number;
  is_zero_byte: boolean;
  exists: boolean;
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
  label: string;
  arc: boolean | null;
  confidence: number;
  when: string | null;
  evidence: string | null;
  model_version: string;
  analyzed_at: string | null;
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
      duration_ms: number | null;
      frame_count: number;
      boxes: EquipmentDetectionBox[];
      neutral_boxes?: EquipmentDetectionBox[];
      annotated_frames?: EquipmentAnnotatedFrame[];
      segments: EquipmentDetectionSegment[];
    };
    right?: {
      video: string | null;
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

export interface EquipmentDetectionStatus {
  running: boolean;
  total: number;
  processed: number;
  lastEvent: string | null;
  startedAt: string | null;
  finishedAt: string | null;
  error: string | null;
  modelState: "cold" | "loading" | "ready" | "error";
  modelError: string | null;
  pending: number;
}

export interface UploadStagedFile {
  file_id: string;
  original_name: string;
  stored_path: string;
  media_type: "video" | "image";
  size_bytes: number;
  inferred_side: "left" | "right" | "unknown";
  proposed_event_id: string;
  confidence: number;
  duration_ms: number | null;
  width: number | null;
  height: number | null;
  status: "staged" | "imported";
}

export interface UploadGroup {
  event_id: string;
  left_video?: UploadStagedFile;
  right_video?: UploadStagedFile;
  left_image?: UploadStagedFile;
  right_image?: UploadStagedFile;
  unmatched: UploadStagedFile[];
  warnings: string[];
}

export interface UploadBatch {
  batch_id: string;
  created_at: string;
  files: UploadStagedFile[];
  groups: UploadGroup[];
}

export interface UploadImportRequest {
  batch_id: string;
  groups: Array<{
    event_id: string;
    context_label?: string;
    left_video_id?: string;
    right_video_id?: string;
    left_image_id?: string;
    right_image_id?: string;
  }>;
}

export interface VlmStatus {
  running: boolean;
  total: number;
  processed: number;
  lastEvent: string | null;
  startedAt: string | null;
  finishedAt: string | null;
  error: string | null;
  modelState: "cold" | "loading" | "ready" | "error";
  modelError: string | null;
  pending: number;
}

export interface EventView {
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
  metadata: { overlay_arc_duration_ms: number | null; [k: string]: unknown };
  model_prediction: ModelPrediction;
  equipment_detection: EquipmentDetectionResult;
  human_label: string | null;
  arc_segments: ArcSegment[];
  comments: Comment[];
  derived: { has_temporal_label: boolean; arc_duration_ms: number | null };
  verification_status: "unverified" | "verified";
  reviewer: string | null;
  reviewed_at: string | null;
  detection_verdict?: "correct" | "incorrect" | null;
  retrain?: {
    status: "queued" | "sent";
    queued_at: string;
    task_id?: number | null;
    label_studio_project_id?: number | null;
    label_studio_project_title?: string | null;
    label_studio_error?: string | null;
  } | null;
}

export interface LabelStudioProjectOption {
  id: number;
  title: string;
}

export interface LabelStudioProjectsResponse {
  configured: boolean;
  import_ready: boolean;
  label_studio_url: string;
  default_project_title: string;
  default_project_id: number | null;
  projects: LabelStudioProjectOption[];
  error: string | null;
}

export interface EventsResponse {
  total: number;
  page: number;
  pageSize: number;
  items: EventView[];
}

export interface Pair {
  name: string;
  value: number;
}

export interface Stats {
  total_events: number;
  complete_events: number;
  incomplete_events: number;
  verified_events: number;
  unverified_events: number;
  true_arc_events: number;
  events_with_segments: number;
  arc_footage_ms: number;
  arc_footage_seconds: number;
  raw_alarms: number;
  ai_spark_analyzed_events: number;
  ai_filtered_candidates: number;
  equipment_analyzed_events: number;
  equipment_detected_events: number;
  equipment_detection_segments: number;
  by_context: Pair[];
  verified_by_context: Pair[];
  human_label_counts: Pair[];
  fp_categories: Pair[];
  label_by_context: Record<string, Record<string, number>>;
  trend: { month: string; count: number }[];
}

export interface ModelPerformance {
  confusion: { tp: number; fp: number; fn: number; tn: number };
  evaluated: number;
  excluded_uncertain: number;
  precision: number | null;
  recall: number | null;
  f1: number | null;
  target_f1: number;
  label_counts: Pair[];
  arc_classes: string[];
  readiness: {
    labelled_total: number;
    positives_total: number;
    target_min_labels: number;
    target_min_positives: number;
    ready: boolean;
    progress_labels: number;
    progress_positives: number;
  };
  disagreements: Array<{
    event_id: string;
    context_label: string;
    model_label: string;
    confidence: number;
    human_label: string;
  }>;
  has_ground_truth: boolean;
}

const BASE = "/api";
const TOKEN_KEY = "oacs.token";

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string | null) {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

function withAuth(url: string) {
  const token = getToken();
  if (!token) return url;
  return `${url}${url.includes("?") ? "&" : "?"}token=${encodeURIComponent(token)}`;
}

async function jsonFetch<T>(url: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  if (!headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const res = await fetch(url, { ...init, headers });
  if (res.status === 401 && !url.endsWith("/login")) {
    setToken(null);
    window.dispatchEvent(new Event("oacs-unauthorized"));
  }
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(`${res.status} ${res.statusText} ${text}`);
  }
  return res.json() as Promise<T>;
}

export interface EventQuery {
  search?: string;
  context?: string[];
  status?: string;
  completeness?: string;
  ohl?: string;
  prediction?: string[];
  human_label?: string[];
  hasArc?: boolean;
  dateFrom?: string;
  dateTo?: string;
  page?: number;
  pageSize?: number;
  sortField?: string;
  sortOrder?: string;
}

export function fetchEvents(q: EventQuery): Promise<EventsResponse> {
  const params = new URLSearchParams();
  if (q.search) params.set("search", q.search);
  if (q.context?.length) params.set("context", q.context.join(","));
  if (q.status) params.set("status", q.status);
  if (q.completeness) params.set("completeness", q.completeness);
  if (q.ohl) params.set("ohl", q.ohl);
  if (q.prediction?.length) params.set("prediction", q.prediction.join(","));
  if (q.human_label?.length) params.set("human_label", q.human_label.join(","));
  if (q.hasArc) params.set("hasArc", "true");
  if (q.dateFrom) params.set("dateFrom", q.dateFrom);
  if (q.dateTo) params.set("dateTo", q.dateTo);
  params.set("page", String(q.page ?? 1));
  params.set("pageSize", String(q.pageSize ?? 20));
  if (q.sortField) params.set("sortField", q.sortField);
  if (q.sortOrder) params.set("sortOrder", q.sortOrder);
  return jsonFetch<EventsResponse>(`${BASE}/events?${params.toString()}`);
}

export const fetchEvent = (id: string) =>
  jsonFetch<EventView>(`${BASE}/events/${id}`);

export const fetchStats = () => jsonFetch<Stats>(`${BASE}/stats`);

export const fetchModelPerformance = () =>
  jsonFetch<ModelPerformance>(`${BASE}/model-performance`);

export function login(username: string, password: string) {
  return jsonFetch<{ token: string; username: string }>(`${BASE}/login`, {
    method: "POST",
    body: JSON.stringify({ username, password }),
  });
}

export const fetchLabelStudioProjects = () =>
  jsonFetch<LabelStudioProjectsResponse>(`${BASE}/label-studio/projects`);

export const submitVerdict = (
  id: string,
  verdict: "correct" | "incorrect",
  reviewer: string,
  labelStudioProjectId?: number | null,
) =>
  jsonFetch<EventView>(`${BASE}/events/${id}/verdict`, {
    method: "POST",
    body: JSON.stringify({
      verdict,
      reviewer,
      ...(labelStudioProjectId != null ? { label_studio_project_id: labelStudioProjectId } : {}),
    }),
  });

export function incorrectVerdictSuccessMessage(updated: EventView): string {
  const project = updated.retrain?.label_studio_project_title;
  if (updated.retrain?.status === "sent") {
    return project
      ? `Marked incorrect — task added to ${project}.`
      : "Marked incorrect — task added to Label Studio.";
  }
  const err = updated.retrain?.label_studio_error?.trim();
  if (err) {
    return `Marked incorrect — retraining queue updated. Label Studio import failed: ${err}`;
  }
  return "Marked incorrect — retraining queue updated.";
}

export const saveLabel = (id: string, human_label: string | null, reviewer: string) =>
  jsonFetch<EventView>(`${BASE}/events/${id}/label`, {
    method: "PUT",
    body: JSON.stringify({ human_label, reviewer }),
  });

export const saveSegments = (id: string, segments: ArcSegment[], reviewer: string) =>
  jsonFetch<EventView>(`${BASE}/events/${id}/segments`, {
    method: "PUT",
    body: JSON.stringify({ segments, reviewer }),
  });

export const addComment = (id: string, text: string, author: string) =>
  jsonFetch<EventView>(`${BASE}/events/${id}/comments`, {
    method: "POST",
    body: JSON.stringify({ text, author }),
  });

export const deleteEvent = (id: string) =>
  jsonFetch<{ ok: boolean; event_id: string }>(`${BASE}/events/${id}`, {
    method: "DELETE",
  });

export const fetchIssues = () =>
  jsonFetch<{ rows: Record<string, string>[] }>(`${BASE}/issues`);

export const fetchActivity = () =>
  jsonFetch<{ entries: { ts: string; actor: string; action: string; event_id?: string; detail?: string }[] }>(
    `${BASE}/activity`,
  );

export const rescan = () =>
  jsonFetch<{ ok: boolean; output: string; events: number }>(`${BASE}/admin/rescan`, {
    method: "POST",
  });

export const runVlm = (reanalyze = false) =>
  jsonFetch<{ ok: boolean; started: boolean; total: number; message?: string }>(
    `${BASE}/admin/run-vlm`,
    { method: "POST", body: JSON.stringify({ reanalyze }) },
  );

export const fetchVlmStatus = () =>
  jsonFetch<VlmStatus>(`${BASE}/admin/vlm-status`);

/** Analyze a single event with the resident AI spark detection worker; returns the updated event. */
export const runEventVlm = (id: string) =>
  jsonFetch<EventView>(`${BASE}/events/${id}/run-vlm`, { method: "POST" });

export const runEventEquipmentDetection = (id: string, confidenceThreshold?: number) =>
  jsonFetch<EventView>(`${BASE}/events/${id}/run-equipment-detection`, {
    method: "POST",
    body: JSON.stringify({ confidenceThreshold }),
  });

export const runEquipmentDetection = (reanalyze = false, confidenceThreshold?: number) =>
  jsonFetch<{ ok: boolean; started: boolean; total: number; message?: string }>(
    `${BASE}/admin/run-equipment-detection`,
    { method: "POST", body: JSON.stringify({ reanalyze, confidenceThreshold }) },
  );

export const fetchEquipmentDetectionStatus = () =>
  jsonFetch<EquipmentDetectionStatus>(`${BASE}/admin/equipment-detection-status`);

export async function uploadDemoMedia(files: File[]): Promise<UploadBatch> {
  const form = new FormData();
  for (const file of files) form.append("media", file);
  const res = await fetch(`${BASE}/uploads/demo-media`, {
    method: "POST",
    body: form,
  });
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(`${res.status} ${res.statusText} ${text}`);
  }
  return res.json() as Promise<UploadBatch>;
}

export const importDemoMedia = (payload: UploadImportRequest) =>
  jsonFetch<{ ok: boolean; imported: number; event_ids: string[] }>(
    `${BASE}/uploads/demo-media/import`,
    { method: "POST", body: JSON.stringify(payload) },
  );

/**
 * Next still-unverified (complete-media) event for fast review.
 *
 * Re-queries the server live, so any event another reviewer just verified is
 * already excluded. When a current event is given, advance forward in the queue
 * order (sort_key descending) to the next one past it; otherwise wrap to the
 * newest unverified. This keeps multiple reviewers progressing without landing
 * on events that are no longer unverified.
 */
export async function fetchNextUnverified(current?: {
  event_id: string;
  sort_key: string;
}): Promise<string | null> {
  const res = await fetchEvents({
    status: "unverified",
    completeness: "complete",
    pageSize: 200,
    sortField: "sort_key",
    sortOrder: "descend",
  });
  if (current) {
    const currentIndex = res.items.findIndex((i) => i.event_id === current.event_id);
    if (currentIndex >= 0) {
      const next = res.items.slice(currentIndex + 1).find((i) => i.event_id !== current.event_id);
      if (next) return next.event_id;
    }
  }
  return res.items.find((i) => i.event_id !== current?.event_id)?.event_id ?? null;
}

export const mediaUrl = (path: string | null) =>
  path ? withAuth(`${BASE}/media?path=${encodeURIComponent(path)}`) : "";

export const exportUrl = (name: string, filter?: string) =>
  withAuth(`${BASE}/exports/${name}${filter ? `?filter=${filter}` : ""}`);
