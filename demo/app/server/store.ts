import fs from "node:fs";
import fs_p from "node:fs/promises";
import {
  ACTIVITY_LOG_JSONL,
  ARC_SEGMENTS_JSONL,
  COMMENTS_JSONL,
  EQUIPMENT_DETECTIONS_JSONL,
  EVENTS_JSONL,
  HUMAN_LABELS_JSONL,
  LABELS_DIR,
  VLM_PREDICTIONS_JSONL,
} from "./config.js";
import { mergeVlmSideResults, NOT_ANALYZED } from "./model.js";
import type {
  ActivityEntry,
  ArcSegment,
  CatalogRecord,
  Comment,
  EquipmentDetectionResult,
  EventView,
  LabelState,
  ModelPrediction,
} from "./types.js";

export const NOT_ANALYZED_EQUIPMENT: EquipmentDetectionResult = {
  event_id: "",
  status: "not_analyzed",
  model_version: "yolo-section-insulator-v1",
  confidence_threshold: null,
  neutral_confidence_threshold: null,
  analyzed_at: null,
  error: null,
  sides: {},
  summary: {
    box_count: 0,
    neutral_box_count: 0,
    annotated_frame_count: 0,
    segment_count: 0,
    detected: false,
    max_confidence: 0,
    max_neutral_confidence: 0,
  },
};

function readJsonl<T>(file: string): T[] {
  if (!fs.existsSync(file)) return [];
  const text = fs.readFileSync(file, "utf-8");
  const out: T[] = [];
  for (const line of text.split("\n")) {
    const trimmed = line.trim();
    if (!trimmed) continue;
    try {
      out.push(JSON.parse(trimmed) as T);
    } catch {
      // skip malformed line
    }
  }
  return out;
}

class Store {
  catalog = new Map<string, CatalogRecord>();
  order: string[] = []; // event_ids in default (newest-first) order
  labels = new Map<string, LabelState>();
  segments = new Map<string, ArcSegment[]>();
  comments = new Map<string, Comment[]>();
  predictions = new Map<string, ModelPrediction>();
  equipment = new Map<string, EquipmentDetectionResult>();
  activity: ActivityEntry[] = [];

  load(): void {
    this.catalog.clear();
    this.order = [];
    const records = readJsonl<CatalogRecord>(EVENTS_JSONL);
    records.sort((a, b) => (a.sort_key < b.sort_key ? 1 : -1)); // newest first
    for (const rec of records) {
      this.catalog.set(rec.event_id, rec);
      this.order.push(rec.event_id);
    }
    this.loadLabels();
    this.loadPredictions();
    this.loadEquipmentDetections();
  }

  /** (Re)load VLM predictions written by ai/scripts/arc_vlm_batch.py. */
  loadPredictions(): void {
    this.predictions.clear();
    for (const row of readJsonl<ModelPrediction & { event_id: string }>(
      VLM_PREDICTIONS_JSONL,
    )) {
      const { event_id, ...rest } = row;
      this.predictions.set(event_id, rest as ModelPrediction);
    }
  }

  loadEquipmentDetections(): void {
    this.equipment.clear();
    for (const row of readJsonl<EquipmentDetectionResult>(EQUIPMENT_DETECTIONS_JSONL)) {
      if (row.event_id) this.equipment.set(row.event_id, row);
    }
  }

  loadLabels(): void {
    this.labels.clear();
    this.segments.clear();
    this.comments.clear();
    this.activity = [];

    for (const row of readJsonl<LabelState & { event_id: string }>(
      HUMAN_LABELS_JSONL,
    )) {
      this.labels.set(row.event_id, {
        human_label: row.human_label,
        reviewer: row.reviewer,
        reviewed_at: row.reviewed_at,
        verification_status: row.verification_status ?? "verified",
      });
    }

    for (const seg of readJsonl<ArcSegment>(ARC_SEGMENTS_JSONL)) {
      const list = this.segments.get(seg.event_id) ?? [];
      list.push(seg);
      this.segments.set(seg.event_id, list);
    }

    for (const c of readJsonl<Comment>(COMMENTS_JSONL)) {
      const list = this.comments.get(c.event_id) ?? [];
      list.push(c);
      this.comments.set(c.event_id, list);
    }

    this.activity = readJsonl<ActivityEntry>(ACTIVITY_LOG_JSONL);
  }

  getView(eventId: string): EventView | null {
    const rec = this.catalog.get(eventId);
    if (!rec) return null;
    return this.toView(rec);
  }

  toView(rec: CatalogRecord): EventView {
    const label = this.labels.get(rec.event_id);
    const segs = this.segments.get(rec.event_id) ?? [];
    const arcDuration = segs.length
      ? segs.reduce((sum, s) => sum + Math.max(0, s.duration_ms), 0)
      : null;
    const prediction = this.predictions.get(rec.event_id);
    return {
      ...rec,
      model_prediction: prediction?.sides
        ? mergeVlmSideResults(prediction.sides, prediction.analyzed_at ?? new Date().toISOString())
        : prediction ?? NOT_ANALYZED,
      equipment_detection: this.equipment.get(rec.event_id) ?? {
        ...NOT_ANALYZED_EQUIPMENT,
        event_id: rec.event_id,
      },
      human_label: label?.human_label ?? null,
      arc_segments: segs,
      comments: this.comments.get(rec.event_id) ?? [],
      derived: {
        has_temporal_label: segs.length > 0,
        arc_duration_ms: arcDuration,
      },
      verification_status: label?.verification_status ?? "unverified",
      reviewer: label?.reviewer ?? null,
      reviewed_at: label?.reviewed_at ?? null,
      detection_verdict: label?.detection_verdict ?? null,
      retrain: label?.retrain ?? null,
    };
  }

  allViews(): EventView[] {
    return this.order.map((id) => this.toView(this.catalog.get(id)!));
  }

  // ---- mutations ----

  async recordVerdict(
    eventId: string,
    verdict: "correct" | "incorrect",
    reviewer: string,
    retrain: LabelState["retrain"],
  ): Promise<EventView | null> {
    if (!this.catalog.has(eventId)) return null;
    const prev = this.labels.get(eventId);
    const state: LabelState = {
      human_label: verdict === "correct" ? "Detection correct" : "Detection incorrect",
      reviewer,
      reviewed_at: new Date().toISOString(),
      verification_status: "verified",
      detection_verdict: verdict,
      retrain: verdict === "incorrect" ? retrain : null,
    };
    if (prev?.human_label && prev.human_label !== "Detection correct" && prev.human_label !== "Detection incorrect") {
      state.human_label = prev.human_label;
    }
    this.labels.set(eventId, state);
    await this.persistLabels();
    await this.log({
      actor: reviewer,
      action: verdict === "incorrect" ? "flag_incorrect" : "mark_correct",
      event_id: eventId,
      detail: verdict,
    });
    return this.getView(eventId);
  }

  async setLabel(
    eventId: string,
    humanLabel: string | null,
    reviewer: string,
  ): Promise<EventView | null> {
    if (!this.catalog.has(eventId)) return null;
    const state: LabelState = {
      human_label: humanLabel,
      reviewer,
      reviewed_at: new Date().toISOString(),
      verification_status: humanLabel ? "verified" : "unverified",
    };
    this.labels.set(eventId, state);
    await this.persistLabels();
    await this.log({
      actor: reviewer,
      action: "set_label",
      event_id: eventId,
      detail: humanLabel ?? "(cleared)",
    });
    return this.getView(eventId);
  }

  async setSegments(
    eventId: string,
    segments: ArcSegment[],
    reviewer: string,
  ): Promise<EventView | null> {
    if (!this.catalog.has(eventId)) return null;
    const now = new Date().toISOString();
    const normalized = segments.map((s, i) => ({
      event_id: eventId,
      segment_id: s.segment_id || `seg-${i + 1}`,
      view: s.view ?? "both",
      start_ms: Math.round(s.start_ms),
      end_ms: Math.round(s.end_ms),
      duration_ms: Math.max(0, Math.round(s.end_ms - s.start_ms)),
      reviewer: s.reviewer ?? reviewer,
      reviewed_at: s.reviewed_at ?? now,
      note: s.note,
    }));
    this.segments.set(eventId, normalized);
    await this.persistSegments();
    await this.log({
      actor: reviewer,
      action: "set_segments",
      event_id: eventId,
      detail: `${normalized.length} segment(s)`,
    });
    return this.getView(eventId);
  }

  /** Store a VLM prediction (in memory + persisted JSONL). */
  async upsertPrediction(
    eventId: string,
    pred: ModelPrediction,
  ): Promise<EventView | null> {
    if (!this.catalog.has(eventId)) return null;
    this.predictions.set(eventId, pred);
    await this.persistPredictions();
    return this.getView(eventId);
  }

  async upsertEquipmentDetection(
    eventId: string,
    result: EquipmentDetectionResult,
  ): Promise<EventView | null> {
    if (!this.catalog.has(eventId)) return null;
    this.equipment.set(eventId, { ...result, event_id: eventId });
    await this.persistEquipmentDetections();
    return this.getView(eventId);
  }

  async addCatalogRecords(records: CatalogRecord[]): Promise<void> {
    for (const rec of records) {
      this.catalog.set(rec.event_id, rec);
    }
    this.order = Array.from(this.catalog.values())
      .sort((a, b) => (a.sort_key < b.sort_key ? 1 : -1))
      .map((r) => r.event_id);
    await this.persistCatalog();
  }

  async deleteEvent(eventId: string, actor: string): Promise<boolean> {
    if (!this.catalog.has(eventId)) return false;
    this.catalog.delete(eventId);
    this.order = this.order.filter((id) => id !== eventId);
    this.labels.delete(eventId);
    this.segments.delete(eventId);
    this.comments.delete(eventId);
    this.predictions.delete(eventId);
    this.equipment.delete(eventId);

    await Promise.all([
      this.persistCatalog(),
      this.persistLabels(),
      this.persistSegments(),
      this.persistComments(),
      this.persistPredictions(),
      this.persistEquipmentDetections(),
    ]);
    await this.log({
      actor,
      action: "delete_event",
      event_id: eventId,
    });
    return true;
  }

  async addComment(
    eventId: string,
    author: string,
    text: string,
  ): Promise<EventView | null> {
    if (!this.catalog.has(eventId)) return null;
    const list = this.comments.get(eventId) ?? [];
    list.push({
      event_id: eventId,
      comment_id: `c-${Date.now()}`,
      author,
      text,
      created_at: new Date().toISOString(),
    });
    this.comments.set(eventId, list);
    await this.persistComments();
    await this.log({
      actor: author,
      action: "comment",
      event_id: eventId,
    });
    return this.getView(eventId);
  }

  async log(entry: Omit<ActivityEntry, "ts">): Promise<void> {
    const full: ActivityEntry = { ts: new Date().toISOString(), ...entry };
    this.activity.push(full);
    await fs_p.mkdir(LABELS_DIR, { recursive: true });
    await fs_p.appendFile(ACTIVITY_LOG_JSONL, JSON.stringify(full) + "\n");
  }

  private async persistLabels(): Promise<void> {
    await fs_p.mkdir(LABELS_DIR, { recursive: true });
    const lines: string[] = [];
    for (const [event_id, state] of this.labels) {
      if (!state.human_label) continue;
      lines.push(JSON.stringify({ event_id, ...state }));
    }
    await fs_p.writeFile(
      HUMAN_LABELS_JSONL,
      lines.join("\n") + (lines.length ? "\n" : ""),
    );
  }

  private async persistSegments(): Promise<void> {
    await fs_p.mkdir(LABELS_DIR, { recursive: true });
    const lines: string[] = [];
    for (const segs of this.segments.values()) {
      for (const s of segs) lines.push(JSON.stringify(s));
    }
    await fs_p.writeFile(
      ARC_SEGMENTS_JSONL,
      lines.join("\n") + (lines.length ? "\n" : ""),
    );
  }

  private async persistPredictions(): Promise<void> {
    await fs_p.mkdir(LABELS_DIR, { recursive: true });
    const lines: string[] = [];
    for (const [event_id, pred] of this.predictions) {
      lines.push(JSON.stringify({ event_id, ...pred }));
    }
    await fs_p.writeFile(
      VLM_PREDICTIONS_JSONL,
      lines.join("\n") + (lines.length ? "\n" : ""),
    );
  }

  private async persistEquipmentDetections(): Promise<void> {
    await fs_p.mkdir(LABELS_DIR, { recursive: true });
    const lines: string[] = [];
    for (const result of this.equipment.values()) {
      lines.push(JSON.stringify(result));
    }
    await fs_p.writeFile(
      EQUIPMENT_DETECTIONS_JSONL,
      lines.join("\n") + (lines.length ? "\n" : ""),
    );
  }

  private async persistCatalog(): Promise<void> {
    await fs_p.mkdir(pathDir(EVENTS_JSONL), { recursive: true });
    const records = Array.from(this.catalog.values()).sort((a, b) =>
      a.sort_key < b.sort_key ? 1 : -1,
    );
    await fs_p.writeFile(
      EVENTS_JSONL,
      records.map((r) => JSON.stringify(r)).join("\n") + (records.length ? "\n" : ""),
    );
  }

  private async persistComments(): Promise<void> {
    await fs_p.mkdir(LABELS_DIR, { recursive: true });
    const lines: string[] = [];
    for (const list of this.comments.values()) {
      for (const c of list) lines.push(JSON.stringify(c));
    }
    await fs_p.writeFile(
      COMMENTS_JSONL,
      lines.join("\n") + (lines.length ? "\n" : ""),
    );
  }
}

function pathDir(file: string): string {
  return file.replace(/[/\\][^/\\]+$/, "");
}

export const store = new Store();
