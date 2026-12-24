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

export interface SparkDetectionBox {
  side: "left" | "right";
  frame_index: number;
  timestamp_ms: number;
  tier: string;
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
  side: "left" | "right";
  start_ms: number;
  end_ms: number;
  duration_ms: number;
  frame_count: number;
  max_spark_conf: number;
}

export interface SparkAnnotatedFrame {
  side: "left" | "right";
  frame_index: number;
  timestamp_ms: number;
  image_path: string;
  box_count: number;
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
      annotated_frames?: SparkAnnotatedFrame[];
      peak?: SparkDetectionBox | null;
    };
    right?: {
      video: string | null;
      duration_ms: number | null;
      frame_count: number;
      frame_scores: SparkFrameScore[];
      boxes: SparkDetectionBox[];
      segments: SparkDetectionSegment[];
      annotated_frames?: SparkAnnotatedFrame[];
      peak?: SparkDetectionBox | null;
    };
  };
  summary: {
    detected: boolean;
    peak_tier: string | null;
    max_spark_conf: number;
    peak_tier_conf?: number | null;
    peak_timestamp_ms: number | null;
    peak_side?: "left" | "right" | null;
    segment_count: number;
    box_count: number;
    annotated_frame_count?: number;
    suggested_fp_label?: string | null;
  };
}

export interface BatchAiDetectionOptions {
  spark?: boolean;
  equipment?: boolean;
  vlm?: boolean;
  reanalyze?: boolean;
  /** Cap catalog scan (newest playable events first). Omit = entire catalog. */
  limit?: number;
}

export interface BatchAiJobStatus {
  running: boolean;
  batch_id: string | null;
  total: number;
  processed: number;
  current_event_id: string | null;
  started_at: string | null;
  finished_at: string | null;
  error: string | null;
  options?: BatchAiDetectionOptions;
}

export interface AlarmQueueStagingRow {
  event_id: string;
  ai_label: string;
  spark_peak_tier: string | null;
  spark_peak_conf: number | null;
  ohl_class: string | null;
  vlm_label: string | null;
  spark_status: "pending" | "done" | "error" | "skipped";
  equipment_status: "pending" | "done" | "error" | "skipped";
  vlm_status: "pending" | "done" | "error" | "skipped";
  selected_for_import: boolean;
  error?: string | null;
}

export interface AlarmQueueStagingBatch {
  batch_id: string;
  status: "running" | "complete" | "imported" | "error";
  started_at: string;
  finished_at: string | null;
  error: string | null;
  options: BatchAiDetectionOptions & { source?: "catalog" };
  total?: number;
  processed?: number;
  current_event_id?: string | null;
  rows: AlarmQueueStagingRow[];
}

export interface RetrainSchedule {
  enabled: boolean;
  interval_days: number;
  min_verified_labels: number;
  run_when_ready: boolean;
  last_scheduled_check_at: string | null;
  next_run_at: string | null;
}

export interface RetrainJobStatus {
  running: boolean;
  started_at: string | null;
  finished_at: string | null;
  pid: number | null;
  exit_code: number | null;
  log_tail: string;
  smoke: boolean;
  triggered_by: "manual" | "schedule" | "threshold" | string;
  error: string | null;
}

export interface RetrainStatus {
  schedule: RetrainSchedule;
  job: RetrainJobStatus;
  readiness: ModelPerformance["readiness"];
  queued_incorrect_count: number;
  classes: { name: string; count: number; well_covered: boolean }[];
  well_covered_min: number;
}

export interface HoldingItem {
  event_id: string;
  group: string;
  reason: "low_confidence" | "manual";
  confidence: number | null;
  added_at: string;
  added_by: string;
}

export interface HoldingState {
  threshold: number;
  min: number;
  max: number;
  total: number;
  groups: { group: string; count: number; ready: boolean; items: HoldingItem[] }[];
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
  detection_verdicts?: Record<
    string,
    {
      detection_id: string;
      side: "left" | "right";
      start_ms: number;
      end_ms: number;
      verdict: "correct" | "incorrect";
      reviewed_at: string;
      ls_task_id?: number | null;
    }
  > | null;
  spark_detection?: SparkDetectionResult;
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

export type MetricGroup = "spark" | "no_spark" | "equipment";

export interface ClassMetric {
  group: MetricGroup;
  name: string;
  precision: number;
  recall: number;
  f1: number;
  train_images: number;
  /** Test clips of this class, when the result was sent with them. */
  right?: number | null;
  wrong?: number | null;
}

export interface RightWrong {
  group: MetricGroup;
  right: number;
  wrong: number;
}

/** One saved test of a model version; scores are fractions from 0 to 1. */
export interface ModelVersion {
  id: string;
  model_name: string;
  model_version: string;
  model_type: "frame" | "video";
  created_at: string;
}

export interface HeldOutResult extends ModelVersion {
  preliminary: boolean;
  dataset_note: string;
  spark_f1: number;
  spark_map50: number;
  ohl_f1: number;
  ohl_map50: number;
  per_class: ClassMetric[];
  right_wrong: RightWrong[];
  target_images_per_class: number;
}

export interface HeldOutMetrics {
  /** Newest first. */
  versions: ModelVersion[];
  /** The one asked for, or the newest; null while there are none. */
  result: HeldOutResult | null;
}

export interface LiveMetrics {
  is_sample: boolean;
  reviewed_detections: number;
  right_wrong: RightWrong[];
  /** Each class in use, then false alarms, which have no name. */
  by_class: Array<RightWrong & { name?: string }>;
  incorrect_reasons: Array<{ reason: string; count: number }>;
}

/**
 * The OACS FastAPI backend, which serves every API call.
 *
 * Development (`npm run dev`): the browser calls it directly at http://localhost:8000 (the
 * default). It must be on the same site as the page (both `localhost`, not one `127.0.0.1`), or
 * the browser will not send the SameSite=strict session cookie; and the page's origin must be
 * in the backend's OACS_CORS_ORIGINS.
 *
 * Docker (nginx serves the page and forwards /api/v1 to the backend): the image is built with
 * VITE_OACS_API_URL set to the empty string. `??` keeps "", so every URL is relative
 * (`/api/v1/...`) and page and API share one origin.
 */
export const BACKEND_ORIGIN = (import.meta.env.VITE_OACS_API_URL ?? "http://localhost:8000").replace(
  /\/$/,
  "",
);
/** Routes served by the OACS backend, which owns the session (every API call now). */
export const BACKEND = `${BACKEND_ORIGIN}/api/v1/`;
const AUTH = `${BACKEND}auth`;
/** The demo routes, moved from the demo server to the backend (same paths under /api/v1). */
const DEMO = `${BACKEND_ORIGIN}/api/v1`;

/** A failed API call. `code` is the backend's error code when it sent one. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string | null,
    message: string,
  ) {
    super(message);
  }
}

async function toApiError(res: Response): Promise<ApiError> {
  const text = await res.text().catch(() => "");
  try {
    const body = JSON.parse(text) as { error?: unknown };
    if (body.error && typeof body.error === "object") {
      const { code, message } = body.error as { code?: string; message?: string };
      return new ApiError(res.status, code ?? null, message ?? `${res.status} ${res.statusText}`);
    }
    if (typeof body.error === "string") return new ApiError(res.status, null, body.error);
  } catch {
    // not JSON
  }
  return new ApiError(res.status, null, `${res.status} ${res.statusText} ${text}`.trim());
}

/**
 * Every API call goes through here. The session cookie is httpOnly and sent by the browser;
 * the backend is another origin, so its calls need credentials "include".
 * From the backend, a 401 means the session has ended (the shell returns to the sign-in page),
 * and any other answer means it saw activity, which pushes back its idle time-out.
 */
async function apiFetch(url: string, init?: RequestInit): Promise<Response> {
  const isBackend = url.startsWith(BACKEND);
  const res = await fetch(url, { ...init, credentials: isBackend ? "include" : "same-origin" });
  if (isBackend && !url.startsWith(AUTH)) {
    window.dispatchEvent(new Event(res.status === 401 ? "oacs-unauthorized" : "oacs-activity"));
  }
  if (!res.ok) throw await toApiError(res);
  return res;
}

export async function jsonFetch<T>(url: string, init?: RequestInit): Promise<T> {
  return (await sendOnly(url, init)).json() as Promise<T>;
}

/** For calls whose answer has no body. */
export async function sendOnly(url: string, init?: RequestInit): Promise<Response> {
  const headers = new Headers(init?.headers);
  if (!headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  return apiFetch(url, { ...init, headers });
}

// ---- Auth (OACS backend session API) ------------------------------------------------------

export interface SignedInUser {
  id: string;
  username: string;
  display_name: string;
  email: string | null;
  must_change_password: boolean;
}

export interface SessionInfo {
  /** When the session ends if the user does nothing more (idle or maximum, whichever first). */
  ends_at: string;
  /** When it ends regardless of activity. */
  expires_at: string;
  idle_timeout_seconds: number;
}

export interface Me {
  user: SignedInUser;
  session: SessionInfo;
  roles: { code: string; name: string }[];
  /** What the user may do, e.g. "ml.train". See useCan in me.ts. */
  permissions: string[];
  /** Codes of the lines the user covers; empty when not assigned to any. */
  lines: string[];
}

export const login = (username: string, password: string) =>
  jsonFetch<Me>(`${AUTH}/login`, { method: "POST", body: JSON.stringify({ username, password }) });

/** Whether to offer single sign-on. Off, if the backend cannot say. */
export const fetchSso = () =>
  jsonFetch<{ enabled: boolean; name: string }>(`${AUTH}/sso`).catch(() => ({
    enabled: false,
    name: "",
  }));

/** Opened by the browser itself, which the backend sends on to the provider. */
export const SSO_LOGIN_URL = `${AUTH}/sso/login`;

export const changePassword = (current_password: string, new_password: string) =>
  jsonFetch<Me>(`${AUTH}/password`, {
    method: "PUT",
    body: JSON.stringify({ current_password, new_password }),
  });

/** The signed-in user, or null when there is no live session. Counts as activity. */
export async function fetchMe(): Promise<Me | null> {
  try {
    return await jsonFetch<Me>(`${AUTH}/me`);
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) return null;
    throw err;
  }
}

export async function logout(): Promise<void> {
  try {
    await apiFetch(`${AUTH}/logout`, { method: "POST" });
  } catch (err) {
    // Already signed out is the outcome we wanted.
    if (!(err instanceof ApiError && err.status === 401)) throw err;
  }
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
  return jsonFetch<EventsResponse>(`${DEMO}/events?${params.toString()}`);
}

export const fetchEvent = (id: string) =>
  jsonFetch<EventView>(`${DEMO}/events/${id}`);

export const fetchStats = () => jsonFetch<Stats>(`${DEMO}/stats`);

export const fetchHeldOutMetrics = (id?: string) =>
  jsonFetch<HeldOutMetrics>(`${BACKEND}model-performance/held-out${id ? `?id=${id}` : ""}`);
export const fetchLiveMetrics = () => jsonFetch<LiveMetrics>(`${DEMO}/model-performance/live`);
export const fetchModelPerformance = () =>
  jsonFetch<ModelPerformance>(`${DEMO}/model-performance`);

export interface CorrectionKeyframe {
  frame: number;
  time_ms: number;
  enabled: boolean;
  /** 0-1 fraction of the frame. */
  x: number;
  y: number;
  w: number;
  h: number;
}

export interface CorrectionRegion {
  labels: string[];
  keyframes: CorrectionKeyframe[];
  duration_ms: number | null;
}

/** What a reviewer saved in Label Studio for one detection; keyframe times are relative to the clip start. */
export interface Correction {
  task_id: number;
  project_id: number | null;
  detection_id: string;
  side: "left" | "right" | null;
  clip_start_ms: number | null;
  clip_end_ms: number | null;
  annotator: string | null;
  updated_at: string;
  choices: string[];
  regions: CorrectionRegion[];
}

export interface LabelWindowResult {
  task_id: number | null;
  project_id: number | null;
  label_studio_url: string;
  reused: boolean;
  error: string | null;
}

/** Send one camera window to Label Studio (or get the task already made for it). */
export const openLabelStudioWindow = (
  id: string,
  body: {
    side: "left" | "right";
    start_ms: number;
    end_ms: number;
    detection_id?: string | null;
    label_studio_project_id?: number | null;
  },
) =>
  jsonFetch<LabelWindowResult>(`${DEMO}/events/${id}/label-studio-window`, {
    method: "POST",
    body: JSON.stringify(body),
  });

export const fetchCorrections = (id: string) =>
  jsonFetch<{ label_studio_url: string; corrections: Correction[] }>(`${DEMO}/events/${id}/corrections`);

export const fetchLabelStudioProjects = () =>
  jsonFetch<LabelStudioProjectsResponse>(`${DEMO}/label-studio/projects`);

export interface VerdictDetectionPayload {
  detection_id: string;
  side: "left" | "right";
  /** Bounds in source video time (ms). */
  start_ms: number;
  end_ms: number;
}

export const submitVerdict = (
  id: string,
  verdict: "correct" | "incorrect",
  detection: VerdictDetectionPayload,
  opts?: { labelStudioProjectId?: number | null; totalAiDetections?: number },
) =>
  jsonFetch<EventView>(`${DEMO}/events/${id}/verdict`, {
    method: "POST",
    body: JSON.stringify({
      verdict,
      detection,
      total_ai_detections: opts?.totalAiDetections,
      ...(opts?.labelStudioProjectId != null
        ? { label_studio_project_id: opts.labelStudioProjectId }
        : {}),
    }),
  });

export function verdictSuccessMessage(updated: EventView): string {
  const project = updated.retrain?.label_studio_project_title;
  if (updated.retrain?.status === "sent") {
    return project
      ? `Segment saved — raw clip sent to ${project}.`
      : "Segment saved — raw clip sent to Label Studio.";
  }
  const err = updated.retrain?.label_studio_error?.trim();
  if (err) {
    return `Verdict saved. Label Studio import failed: ${err}`;
  }
  return "Verdict saved.";
}

export function incorrectVerdictSuccessMessage(updated: EventView): string {
  return verdictSuccessMessage(updated);
}

export const saveLabel = (id: string, human_label: string | null) =>
  jsonFetch<EventView>(`${DEMO}/events/${id}/label`, {
    method: "PUT",
    body: JSON.stringify({ human_label }),
  });

export const saveSegments = (id: string, segments: ArcSegment[]) =>
  jsonFetch<EventView>(`${DEMO}/events/${id}/segments`, {
    method: "PUT",
    body: JSON.stringify({ segments }),
  });

export const addComment = (id: string, text: string) =>
  jsonFetch<EventView>(`${DEMO}/events/${id}/comments`, {
    method: "POST",
    body: JSON.stringify({ text }),
  });

export const deleteEvent = (id: string) =>
  jsonFetch<{ ok: boolean; event_id: string }>(`${DEMO}/events/${id}`, {
    method: "DELETE",
  });

export const fetchIssues = () =>
  jsonFetch<{ rows: Record<string, string>[] }>(`${DEMO}/issues`);

export const fetchActivity = () =>
  jsonFetch<{ entries: { ts: string; actor: string; action: string; event_id?: string; detail?: string }[] }>(
    `${DEMO}/activity`,
  );

export const rescan = () =>
  jsonFetch<{ ok: boolean; output: string; events: number }>(`${DEMO}/admin/rescan`, {
    method: "POST",
  });

export const runVlm = (reanalyze = false) =>
  jsonFetch<{ ok: boolean; started: boolean; total: number; message?: string }>(
    `${DEMO}/admin/run-vlm`,
    { method: "POST", body: JSON.stringify({ reanalyze }) },
  );

export const fetchVlmStatus = () =>
  jsonFetch<VlmStatus>(`${DEMO}/admin/vlm-status`);

export const runEventVlm = (id: string) =>
  jsonFetch<EventView>(`${DEMO}/events/${id}/run-vlm`, { method: "POST" });

/** Spark dual-head detection on one event; returns the updated event. */
export const runEventSparkDetection = (id: string) =>
  jsonFetch<EventView>(`${DEMO}/events/${id}/run-spark-detection`, { method: "POST" });

export const runEventEquipmentDetection = (id: string, confidenceThreshold?: number) =>
  jsonFetch<EventView>(`${DEMO}/events/${id}/run-equipment-detection`, {
    method: "POST",
    body: JSON.stringify({ confidenceThreshold }),
  });

export const runEquipmentDetection = (reanalyze = false, confidenceThreshold?: number) =>
  jsonFetch<{ ok: boolean; started: boolean; total: number; message?: string }>(
    `${DEMO}/admin/run-equipment-detection`,
    { method: "POST", body: JSON.stringify({ reanalyze, confidenceThreshold }) },
  );

export const fetchEquipmentDetectionStatus = () =>
  jsonFetch<EquipmentDetectionStatus>(`${DEMO}/admin/equipment-detection-status`);

export async function uploadDemoMedia(files: File[]): Promise<UploadBatch> {
  const form = new FormData();
  for (const file of files) form.append("media", file);
  const res = await apiFetch(`${DEMO}/uploads/demo-media`, {
    method: "POST",
    body: form,
  });
  return res.json() as Promise<UploadBatch>;
}

export const startBatchAiDetection = (opts: BatchAiDetectionOptions = {}) =>
  jsonFetch<{ ok: boolean; started: boolean; batch_id: string; total: number }>(
    `${DEMO}/admin/batch-ai-detection`,
    { method: "POST", body: JSON.stringify(opts) },
  );

export const fetchBatchAiStatus = () =>
  jsonFetch<BatchAiJobStatus>(`${DEMO}/admin/batch-ai-detection-status`);

export const fetchAlarmQueueStaging = (batchId: string) =>
  jsonFetch<AlarmQueueStagingBatch>(`${DEMO}/admin/alarm-queue-staging/${batchId}`);

export const patchAlarmQueueStaging = (
  batchId: string,
  selections: Array<{ event_id: string; selected: boolean }>,
) =>
  jsonFetch<AlarmQueueStagingBatch>(`${DEMO}/admin/alarm-queue-staging/${batchId}`, {
    method: "PATCH",
    body: JSON.stringify({ selections }),
  });

export const importAlarmQueueStaging = (batchId: string, mode: "merge" | "replace") =>
  jsonFetch<{ ok: boolean; imported_count: number; queue_size: number }>(
    `${DEMO}/admin/alarm-queue-staging/${batchId}/import`,
    { method: "POST", body: JSON.stringify({ mode }) },
  );

export const fetchRetrainStatus = () =>
  jsonFetch<RetrainStatus>(`${DEMO}/admin/retrain-status`);

export const updateRetrainSchedule = (schedule: Partial<RetrainSchedule>) =>
  jsonFetch<RetrainStatus>(`${DEMO}/admin/retrain-schedule`, {
    method: "PUT",
    body: JSON.stringify(schedule),
  });

export const fetchHolding = () => jsonFetch<HoldingState>(`${DEMO}/admin/holding`);

export const scanHolding = () =>
  jsonFetch<HoldingState & { added: number }>(`${DEMO}/admin/holding/scan`, { method: "POST" });

export const setHoldingThreshold = (threshold: number) =>
  jsonFetch<HoldingState>(`${DEMO}/admin/holding/threshold`, {
    method: "PUT",
    body: JSON.stringify({ threshold }),
  });

export const releaseHoldingGroup = (group: string) =>
  jsonFetch<HoldingState & { released: number }>(`${DEMO}/admin/holding/release`, {
    method: "POST",
    body: JSON.stringify({ group }),
  });

export const discardHoldingItem = (eventId: string) =>
  jsonFetch<HoldingState>(`${DEMO}/admin/holding/${encodeURIComponent(eventId)}`, {
    method: "DELETE",
  });

export const runRetrainNow = (options?: { smoke?: boolean; classes?: string[] }) =>
  jsonFetch<{ ok: boolean; started: boolean }>(`${DEMO}/admin/retrain-now`, {
    method: "POST",
    body: JSON.stringify(options ?? {}),
  });

export const importDemoMedia = (payload: UploadImportRequest) =>
  jsonFetch<{ ok: boolean; imported: number; event_ids: string[] }>(
    `${DEMO}/uploads/demo-media/import`,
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
  // A file of an alarm in the database comes with its own signed link; demo files go by path.
  path?.startsWith("/api/v1/media/") ? `${BACKEND_ORIGIN}${path}` : path ? `${DEMO}/media?path=${encodeURIComponent(path)}` : "";

/** One event's OHL equipment detections as a download (an <a href>, so the session cookie goes with it). */
export const equipmentDetectionsExportUrl = (eventId: string) =>
  `${DEMO}/events/${encodeURIComponent(eventId)}/equipment-detections/export`;

export const exportUrl = (name: string, filter?: string) =>
  `${DEMO}/exports/${name}${filter ? `?filter=${filter}` : ""}`;

// ---- Alarms (OACS backend) -----------------------------------------------------------------

const ALARMS = `${BACKEND}alarms`;

/** An OPMS alarm as the backend lists it. Units of the numbers are not yet confirmed by NANNAR. */
export interface AlarmSummary {
  id: string;
  source: string;
  source_alarm_id: string;
  line_code: string;
  train_no: string;
  occurred_at: string;
  /** YYYY-MM-DD */
  operating_day: string;
  track: string | null;
  fault_section: string | null;
  station: string | null;
  next_station: string | null;
  distance_from_last_station: number | null;
  chainage: number | null;
  /** The nearest equipment on the same track and its distance in metres: not the cause. */
  equipment_name: string | null;
  equipment_kind: string | null;
  equipment_distance: number | null;
  speed: number | null;
  fault_type: string | null;
  fault_value: number | null;
  fault_unit: string | null;
  grade: string | null;
  context_label: string | null;
  verification_status: string;
  media_complete: boolean;
  thumbnail_url: string | null;
}

export interface AlarmMedia {
  id: string;
  kind: string;
  camera: string;
  spectrum: string;
  variant: string;
  content_type: string;
  size_bytes: number;
  duration_ms: number | null;
  width: number | null;
  height: number | null;
  /** Streams the file with the session cookie; usable directly as <img>/<video> src. */
  url: string;
}

export interface AlarmDetail extends AlarmSummary {
  fault_item: string | null;
  opms_state: string | null;
  media: AlarmMedia[];
  created_at: string;
  updated_at: string;
}

export interface AlarmPage {
  items: AlarmSummary[];
  /** Pass back as `cursor` for the next page; null on the last page. */
  next_cursor: string | null;
  /** Alarms matching the filters, on every page. */
  total: number;
}

export interface AlarmFilterOptions {
  lines: Array<{ code: string; name: string; trains: string[] }>;
  tracks: string[];
  fault_types: string[];
  fault_sections: string[];
  grades: string[];
  context_labels: string[];
  verification_statuses: string[];
  earliest: string | null;
  latest: string | null;
}

export interface AlarmQuery {
  /** Part of the alarm ID, station, next station, section or train number, any case. */
  search?: string;
  line?: string[];
  train?: string[];
  /** Operating days, inclusive, YYYY-MM-DD. */
  from?: string;
  to?: string;
  track?: string[];
  fault_type?: string[];
  fault_section?: string[];
  grade?: string[];
  context_label?: string[];
  status?: string[];
  media_complete?: boolean;
  limit?: number;
  cursor?: string;
}

export function fetchAlarms(q: AlarmQuery = {}): Promise<AlarmPage> {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(q)) {
    if (value === undefined || value === null || value === "") continue;
    // Repeat a list filter to match any of its values (?line=tml&line=tcl).
    if (Array.isArray(value)) value.forEach((v) => params.append(key, String(v)));
    else params.set(key, String(value));
  }
  const qs = params.toString();
  return jsonFetch<AlarmPage>(qs ? `${ALARMS}?${qs}` : ALARMS);
}

export const fetchAlarmFilters = () => jsonFetch<AlarmFilterOptions>(`${ALARMS}/filters`);

export const fetchAlarm = (id: string) =>
  jsonFetch<AlarmDetail>(`${ALARMS}/${encodeURIComponent(id)}`);

/** Adds a JPEG or MP4 the alarm lacks; the server tells from the file which it is. */
export async function uploadAlarmMedia(
  id: string,
  camera: "left" | "right",
  file: File,
): Promise<AlarmDetail> {
  const form = new FormData();
  form.append("camera", camera);
  form.append("file", file);
  const res = await apiFetch(`${ALARMS}/${encodeURIComponent(id)}/media`, { method: "POST", body: form });
  return res.json() as Promise<AlarmDetail>;
}

// ---- Reviewing an alarm: what people decided about it ---------------------------------------

export type AlarmVerdict = "true_alarm" | "false_alarm" | "uncertain";

export interface AlarmClass {
  code: string;
  name: string;
  /** spark, equipment or false_alarm. */
  group: string;
  colour: string;
}

/** One arc, in the clip's own time. */
export interface ArcTime {
  camera: "left" | "right";
  start_ms: number;
  end_ms: number;
}

export interface AlarmLabel {
  id: number;
  verdict: AlarmVerdict;
  note: string | null;
  /** As they were when the label was made; `current_codes` are theirs in the class list now. */
  classes: Array<AlarmClass & { current_codes: string[] }>;
  segments: ArcTime[];
  by: string;
  at: string;
}

export interface AlarmReview {
  alarm_id: string;
  verification_status: string;
  /** Newest first: the first is the current one. */
  labels: AlarmLabel[];
}

export interface NewAlarmReview {
  /** The current label when the page loaded; the server answers 409 if there is a newer one. */
  previous_label_id: number | null;
  verdict: AlarmVerdict;
  classes: string[];
  segments: ArcTime[];
  note: string | null;
}

export const fetchAlarmClasses = () =>
  jsonFetch<{ classes: AlarmClass[] }>(`${BACKEND}classes`).then((list) => list.classes);

export const fetchAlarmReview = (id: string) =>
  jsonFetch<AlarmReview>(`${ALARMS}/${encodeURIComponent(id)}/review`);

export const saveAlarmReview = (id: string, review: NewAlarmReview) =>
  jsonFetch<AlarmReview>(`${ALARMS}/${encodeURIComponent(id)}/review`, {
    method: "POST",
    body: JSON.stringify(review),
  });

// ---- Training data: which verified alarms the AI learns from ---------------------------------

const TRAINING = `${BACKEND}training`;

/** A class code, or "false_alarm" for verified false alarms with no class. */
export interface CoverageRow {
  group: string;
  name: string;
  colour: string | null;
  verified: number;
  training: number;
  test: number;
  hold: number;
  skip: number;
  /** Sent for training, with boxes submitted for every camera. */
  boxed: number;
}

export interface TrainingCoverage {
  targets: { training: number; test: number };
  rows: CoverageRow[];
  /** Where people open Label Studio to draw the boxes. */
  label_studio_url: string;
}

export interface TrainingTask {
  camera: "left" | "right";
  task_id: number;
  /** Opens the task in Label Studio. */
  url: string;
  /** Null until someone submits; 0 is a frame submitted with no box. */
  boxes: number | null;
  box_classes: string[];
  annotated_by: string | null;
  annotated_at: string | null;
}

export type TrainingPurpose = "training" | "test" | "hold" | "skip";

export interface TrainingCandidate {
  alarm_id: string;
  source_alarm_id: string;
  occurred_at: string;
  fault_section: string | null;
  track: string | null;
  speed: number | string | null;
  verdict: AlarmVerdict;
  classes: string[];
  segments: ArcTime[];
  images: { left: string | null; right: string | null };
  /** The cameras with a video, which can be sent. */
  videos: Array<"left" | "right">;
  pick: {
    purpose: TrainingPurpose;
    decided_by: string;
    decided_at: string;
    tasks: TrainingTask[];
  } | null;
}

export interface TrainingDecisions {
  done: string[];
  failed: Array<{ alarm_id: string; message: string }>;
}

export const fetchTrainingCoverage = () => jsonFetch<TrainingCoverage>(`${TRAINING}/coverage`);

export const fetchTrainingCandidates = (group: string) =>
  jsonFetch<TrainingCandidate[]>(`${TRAINING}/candidates?group=${encodeURIComponent(group)}`);

/** "clear" undoes a hold or skip. Cameras are only for training, which needs at least one. */
export const decideTraining = (
  alarmIds: string[],
  purpose: TrainingPurpose | "clear",
  cameras: Array<"left" | "right"> = [],
) =>
  jsonFetch<TrainingDecisions>(`${TRAINING}/decisions`, {
    method: "POST",
    body: JSON.stringify({ alarm_ids: alarmIds, purpose, cameras }),
  });

export const refreshTraining = () =>
  jsonFetch<{ changed: number }>(`${TRAINING}/refresh`, { method: "POST" });

// ---- Model Training: retraining runs --------------------------------------------------------

export interface RunPreview {
  alarms: number;
  clips: number;
  boxes: number;
}

export interface TrainingRun extends RunPreview {
  id: string;
  number: number;
  /** Class codes, and "false_alarm" for false alarms with no class. */
  groups: string[];
  class_list_version: number;
  /** "waiting": nothing trains on the boxes yet; the ML team takes the snapshot. */
  status: string;
  started_by: string;
  started_at: string;
}

const groupQuery = (groups: string[]) => groups.map((g) => `group=${encodeURIComponent(g)}`).join("&");

export const fetchRunPreview = (groups: string[]) =>
  jsonFetch<RunPreview>(`${TRAINING}/runs/preview?${groupQuery(groups)}`);

export const fetchTrainingRuns = () => jsonFetch<TrainingRun[]>(`${TRAINING}/runs`);

export const startTrainingRun = (groups: string[]) =>
  jsonFetch<TrainingRun>(`${TRAINING}/runs`, { method: "POST", body: JSON.stringify({ groups }) });

/** Saves the run's snapshot, the file the ML team trains from. */
export async function downloadRunSnapshot(run: TrainingRun): Promise<void> {
  const res = await apiFetch(`${TRAINING}/runs/${run.id}/snapshot`);
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = `oacs-run-${run.number}.json`;
  a.click();
  URL.revokeObjectURL(url);
}

// ---- Training Data: the staging area for held alarms -------------------------------------

export interface HeldAlarm {
  alarm_id: string;
  source_alarm_id: string;
  occurred_at: string;
  /** A short-lived link to the left camera's image, else the right's. */
  image: string | null;
  videos: Array<"left" | "right">;
}

export interface StagingGroup {
  /** A class code, or "false_alarm". */
  group: string;
  name: string;
  colour: string | null;
  count: number;
  ready: boolean;
  /** Newest first. */
  alarms: HeldAlarm[];
}

export interface Staging {
  /** How many similar held alarms a group needs to be released. */
  threshold: number;
  groups: StagingGroup[];
}

export const fetchStaging = () => jsonFetch<Staging>(`${TRAINING}/staging`);

export const releaseStagingGroup = (group: string, cameras: Array<"left" | "right">) =>
  jsonFetch<TrainingDecisions>(`${TRAINING}/staging/${encodeURIComponent(group)}/release`, {
    method: "POST",
    body: JSON.stringify({ cameras }),
  });
