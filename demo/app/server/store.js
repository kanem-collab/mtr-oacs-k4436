import fs from "node:fs";
import fs_p from "node:fs/promises";
import { ACTIVITY_LOG_JSONL, ARC_SEGMENTS_JSONL, COMMENTS_JSONL, EQUIPMENT_DETECTIONS_JSONL, EVENTS_JSONL, HUMAN_LABELS_JSONL, LABELS_DIR, SPARK_PREDICTIONS_JSONL, VLM_PREDICTIONS_JSONL, } from "./config.js";
import { applyDemoV21Sample, demoSampleForEvent } from "./demoCatalog.js";
import { mergeVlmSideResults, NOT_ANALYZED } from "./model.js";
export const NOT_ANALYZED_EQUIPMENT = {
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
export const NOT_ANALYZED_SPARK = {
    event_id: "",
    status: "not_analyzed",
    model_version: "spark-dualhead-v2.1",
    confidence_threshold: null,
    analyzed_at: null,
    error: null,
    sides: {},
    summary: {
        box_count: 0,
        segment_count: 0,
        detected: false,
        max_spark_conf: 0,
        peak_tier: null,
        peak_timestamp_ms: null,
        annotated_frame_count: 0,
    },
};
function readJsonl(file) {
    if (!fs.existsSync(file))
        return [];
    const text = fs.readFileSync(file, "utf-8");
    const out = [];
    for (const line of text.split("\n")) {
        const trimmed = line.trim();
        if (!trimmed)
            continue;
        try {
            out.push(JSON.parse(trimmed));
        }
        catch {
            // skip malformed line
        }
    }
    return out;
}
class Store {
    catalog = new Map();
    order = []; // event_ids in default (newest-first) order
    labels = new Map();
    segments = new Map();
    comments = new Map();
    predictions = new Map();
    spark = new Map();
    equipment = new Map();
    activity = [];
    load() {
        this.catalog.clear();
        this.order = [];
        const records = readJsonl(EVENTS_JSONL);
        records.sort((a, b) => (a.sort_key < b.sort_key ? 1 : -1)); // newest first
        for (const rec of records) {
            this.catalog.set(rec.event_id, rec);
            this.order.push(rec.event_id);
        }
        this.loadLabels();
        this.loadPredictions();
        this.loadEquipmentDetections();
        // spark_predictions.jsonl (batch or live runs) — same boot path as equipment/VLM JSONL.
        this.loadSparkDetections();
    }
    /** (Re)load VLM predictions written by ai/scripts/arc_vlm_batch.py. */
    loadPredictions() {
        this.predictions.clear();
        for (const row of readJsonl(VLM_PREDICTIONS_JSONL)) {
            const { event_id, ...rest } = row;
            this.predictions.set(event_id, rest);
        }
    }
    loadEquipmentDetections() {
        this.equipment.clear();
        for (const row of readJsonl(EQUIPMENT_DETECTIONS_JSONL)) {
            if (row.event_id)
                this.equipment.set(row.event_id, row);
        }
    }
    /** Load spark dual-head predictions from data/curated/labels/spark_predictions.jsonl on boot. */
    loadSparkDetections() {
        this.spark.clear();
        for (const row of readJsonl(SPARK_PREDICTIONS_JSONL)) {
            if (row.event_id)
                this.spark.set(row.event_id, row);
        }
    }
    loadLabels() {
        this.labels.clear();
        this.segments.clear();
        this.comments.clear();
        this.activity = [];
        for (const row of readJsonl(HUMAN_LABELS_JSONL)) {
            this.labels.set(row.event_id, {
                human_label: row.human_label,
                reviewer: row.reviewer,
                reviewed_at: row.reviewed_at,
                verification_status: row.verification_status ?? "unverified",
                detection_verdict: row.detection_verdict ?? null,
                detection_verdicts: row.detection_verdicts ?? null,
                retrain: row.retrain ?? null,
            });
        }
        for (const seg of readJsonl(ARC_SEGMENTS_JSONL)) {
            const list = this.segments.get(seg.event_id) ?? [];
            list.push(seg);
            this.segments.set(seg.event_id, list);
        }
        for (const c of readJsonl(COMMENTS_JSONL)) {
            const list = this.comments.get(c.event_id) ?? [];
            list.push(c);
            this.comments.set(c.event_id, list);
        }
        this.activity = readJsonl(ACTIVITY_LOG_JSONL);
    }
    getView(eventId) {
        const rec = this.catalog.get(eventId);
        if (!rec)
            return null;
        return this.toView(rec);
    }
    toView(rec) {
        const catalogRec = demoSampleForEvent(rec.event_id) ? applyDemoV21Sample(rec) : rec;
        const label = this.labels.get(rec.event_id);
        const segs = this.segments.get(rec.event_id) ?? [];
        const arcDuration = segs.length
            ? segs.reduce((sum, s) => sum + Math.max(0, s.duration_ms), 0)
            : null;
        const prediction = this.predictions.get(rec.event_id);
        return {
            ...catalogRec,
            model_prediction: prediction?.sides
                ? mergeVlmSideResults(prediction.sides, prediction.analyzed_at ?? new Date().toISOString())
                : prediction ?? NOT_ANALYZED,
            spark_detection: this.spark.get(rec.event_id) ?? {
                ...NOT_ANALYZED_SPARK,
                event_id: rec.event_id,
            },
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
            detection_verdicts: label?.detection_verdicts ?? null,
            retrain: label?.retrain ?? null,
        };
    }
    allViews() {
        return this.order.map((id) => this.toView(this.catalog.get(id)));
    }
    // ---- mutations ----
    async recordVerdict(eventId, target, reviewer, retrain) {
        if (!this.catalog.has(eventId))
            return null;
        const prev = this.labels.get(eventId);
        const verdict = typeof target === "string" ? target : target.verdict;
        const detection = typeof target === "object" && target !== null && target.detection_id
            ? target
            : null;
        const state = {
            human_label: verdict === "correct" ? "Detection correct" : "Detection incorrect",
            reviewer,
            reviewed_at: new Date().toISOString(),
            verification_status: "verified",
            detection_verdict: verdict,
            retrain: verdict === "incorrect" ? retrain : null,
        };
        if (detection) {
            const verdicts = { ...(prev?.detection_verdicts ?? {}) };
            verdicts[detection.detection_id] = {
                detection_id: detection.detection_id,
                side: detection.side,
                start_ms: detection.start_ms,
                end_ms: detection.end_ms,
                verdict,
                reviewed_at: state.reviewed_at,
                ls_task_id: retrain?.task_id ?? null,
            };
            state.detection_verdicts = verdicts;
        }
        if (prev?.human_label && prev.human_label !== "Detection correct" && prev.human_label !== "Detection incorrect") {
            state.human_label = prev.human_label;
        }
        this.labels.set(eventId, state);
        await this.persistLabels();
        const detail = detection
            ? `${detection.detection_id} ${detection.side} ${detection.start_ms}-${detection.end_ms} → ${verdict}`
            : verdict;
        await this.log({
            actor: reviewer,
            action: verdict === "incorrect" ? "flag_incorrect" : "mark_correct",
            event_id: eventId,
            detail,
        });
        return this.getView(eventId);
    }
    async clearDetectionVerdict(eventId, detectionId, reviewer) {
        if (!this.catalog.has(eventId))
            return null;
        const prev = this.labels.get(eventId);
        if (!prev?.detection_verdicts?.[detectionId])
            return this.getView(eventId);
        const verdicts = { ...prev.detection_verdicts };
        delete verdicts[detectionId];
        const state = {
            ...prev,
            detection_verdicts: Object.keys(verdicts).length ? verdicts : null,
        };
        const anyIncorrect = Object.values(verdicts).some((v) => v.verdict === "incorrect");
        if (!anyIncorrect) {
            state.retrain = null;
            if (state.human_label === "Detection correct" || state.human_label === "Detection incorrect") {
                state.human_label = prev.human_label && prev.human_label !== "Detection correct" && prev.human_label !== "Detection incorrect"
                    ? prev.human_label
                    : null;
                state.detection_verdict = null;
                if (!state.human_label)
                    state.verification_status = "unverified";
            }
        }
        this.labels.set(eventId, state);
        await this.persistLabels();
        await this.log({
            actor: reviewer,
            action: "remove_label_studio",
            event_id: eventId,
            detail: detectionId,
        });
        return this.getView(eventId);
    }
    async setLabel(eventId, humanLabel, reviewer) {
        if (!this.catalog.has(eventId))
            return null;
        const state = {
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
    async setSegments(eventId, segments, reviewer) {
        if (!this.catalog.has(eventId))
            return null;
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
    async upsertPrediction(eventId, pred) {
        if (!this.catalog.has(eventId))
            return null;
        this.predictions.set(eventId, pred);
        await this.persistPredictions();
        return this.getView(eventId);
    }
    async upsertSparkDetection(eventId, result) {
        if (!this.catalog.has(eventId))
            return null;
        this.spark.set(eventId, { ...result, event_id: eventId });
        await this.persistSparkDetections();
        return this.getView(eventId);
    }
    /** Refresh in-memory spark row from JSONL (e.g. after offline rebake). Does not touch catalog / queue. */
    reloadSparkDetectionFromJsonl(eventId) {
        if (!this.catalog.has(eventId))
            return null;
        for (const row of readJsonl(SPARK_PREDICTIONS_JSONL)) {
            if (row.event_id === eventId) {
                this.spark.set(eventId, { ...row, event_id: eventId });
                return this.getView(eventId);
            }
        }
        return null;
    }
    /** Reload spark + equipment rows from JSONL (after offline composite rebake). */
    reloadDetectionsFromJsonl(eventId) {
        if (!this.catalog.has(eventId))
            return null;
        for (const row of readJsonl(SPARK_PREDICTIONS_JSONL)) {
            if (row.event_id === eventId)
                this.spark.set(eventId, { ...row, event_id: eventId });
        }
        for (const row of readJsonl(EQUIPMENT_DETECTIONS_JSONL)) {
            if (row.event_id === eventId)
                this.equipment.set(eventId, { ...row, event_id: eventId });
        }
        return this.getView(eventId);
    }
    async upsertEquipmentDetection(eventId, result) {
        if (!this.catalog.has(eventId))
            return null;
        this.equipment.set(eventId, { ...result, event_id: eventId });
        await this.persistEquipmentDetections();
        return this.getView(eventId);
    }
    /** Merge staged predictions into live JSONL/maps and set alarm-queue flags on catalog rows. */
    async importAlarmQueueStaging(batchId, eventIds, mode, staged) {
        const selected = new Set(eventIds);
        for (const [eventId, result] of staged.spark) {
            if (!selected.has(eventId))
                continue;
            this.spark.set(eventId, result);
        }
        for (const [eventId, result] of staged.equipment) {
            if (!selected.has(eventId))
                continue;
            this.equipment.set(eventId, result);
        }
        for (const [eventId, pred] of staged.vlm) {
            if (!selected.has(eventId))
                continue;
            this.predictions.set(eventId, pred);
        }
        for (const rec of this.catalog.values()) {
            const inQueue = selected.has(rec.event_id);
            if (inQueue) {
                rec.metadata = {
                    ...rec.metadata,
                    in_alarm_queue: true,
                    alarm_queue_batch_id: batchId,
                };
            }
            else if (mode === "replace") {
                rec.metadata = {
                    ...rec.metadata,
                    in_alarm_queue: false,
                    alarm_queue_batch_id: undefined,
                };
            }
        }
        await Promise.all([
            this.persistCatalog(),
            this.persistSparkDetections(),
            this.persistEquipmentDetections(),
            this.persistPredictions(),
        ]);
        const queue_size = Array.from(this.catalog.values()).filter((r) => r.metadata.in_alarm_queue === true).length;
        return { imported_count: selected.size, queue_size };
    }
    /** Remove every catalog row from the default alarm queue view (persist flags). */
    async clearAlarmQueue() {
        for (const rec of this.catalog.values()) {
            rec.metadata = { ...rec.metadata, in_alarm_queue: false };
            if (rec.metadata) {
                delete rec.metadata.alarm_queue_batch_id;
            }
        }
        await this.persistCatalog();
        return { queue_size: 0, cleared: this.catalog.size };
    }
    async addCatalogRecords(records) {
        for (const rec of records) {
            this.catalog.set(rec.event_id, rec);
        }
        this.order = Array.from(this.catalog.values())
            .sort((a, b) => (a.sort_key < b.sort_key ? 1 : -1))
            .map((r) => r.event_id);
        await this.persistCatalog();
    }
    /** Demo queue: five v2.1 samples in the queue; all other catalog rows hidden (opt-in queue). */
    async configureDemoV21AlarmQueue() {
        const { applyDemoV21Sample, DEMO_V21_EVENT_IDS } = await import("./demoCatalog.js");
        const selected = new Set(DEMO_V21_EVENT_IDS);
        const missing = DEMO_V21_EVENT_IDS.filter((id) => !this.catalog.has(id));
        for (const rec of this.catalog.values()) {
            let next = { ...rec };
            if (selected.has(rec.event_id)) {
                next = applyDemoV21Sample(next);
            }
            else {
                next.metadata = { ...next.metadata, in_alarm_queue: false };
                if (next.metadata) {
                    delete next.metadata.alarm_queue_batch_id;
                    delete next.metadata.demo_model;
                    delete next.metadata.demo_sample;
                    delete next.metadata.demo_primary_view;
                    delete next.metadata.playback_mp4;
                }
            }
            this.catalog.set(rec.event_id, next);
        }
        await this.persistCatalog();
        return { queue_size: selected.size, missing_event_ids: missing };
    }
    async deleteEvent(eventId, actor) {
        if (!this.catalog.has(eventId))
            return false;
        this.catalog.delete(eventId);
        this.order = this.order.filter((id) => id !== eventId);
        this.labels.delete(eventId);
        this.segments.delete(eventId);
        this.comments.delete(eventId);
        this.predictions.delete(eventId);
        this.spark.delete(eventId);
        this.equipment.delete(eventId);
        await Promise.all([
            this.persistCatalog(),
            this.persistLabels(),
            this.persistSegments(),
            this.persistComments(),
            this.persistPredictions(),
            this.persistSparkDetections(),
            this.persistEquipmentDetections(),
        ]);
        await this.log({
            actor,
            action: "delete_event",
            event_id: eventId,
        });
        return true;
    }
    async addComment(eventId, author, text) {
        if (!this.catalog.has(eventId))
            return null;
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
    async log(entry) {
        const full = { ts: new Date().toISOString(), ...entry };
        this.activity.push(full);
        await fs_p.mkdir(LABELS_DIR, { recursive: true });
        await fs_p.appendFile(ACTIVITY_LOG_JSONL, JSON.stringify(full) + "\n");
    }
    async persistLabels() {
        await fs_p.mkdir(LABELS_DIR, { recursive: true });
        const lines = [];
        for (const [event_id, state] of this.labels) {
            if (!state.human_label)
                continue;
            lines.push(JSON.stringify({ event_id, ...state }));
        }
        await fs_p.writeFile(HUMAN_LABELS_JSONL, lines.join("\n") + (lines.length ? "\n" : ""));
    }
    async persistSegments() {
        await fs_p.mkdir(LABELS_DIR, { recursive: true });
        const lines = [];
        for (const segs of this.segments.values()) {
            for (const s of segs)
                lines.push(JSON.stringify(s));
        }
        await fs_p.writeFile(ARC_SEGMENTS_JSONL, lines.join("\n") + (lines.length ? "\n" : ""));
    }
    async persistPredictions() {
        await fs_p.mkdir(LABELS_DIR, { recursive: true });
        const lines = [];
        for (const [event_id, pred] of this.predictions) {
            lines.push(JSON.stringify({ event_id, ...pred }));
        }
        await fs_p.writeFile(VLM_PREDICTIONS_JSONL, lines.join("\n") + (lines.length ? "\n" : ""));
    }
    async persistEquipmentDetections() {
        await fs_p.mkdir(LABELS_DIR, { recursive: true });
        const lines = [];
        for (const result of this.equipment.values()) {
            lines.push(JSON.stringify(result));
        }
        await fs_p.writeFile(EQUIPMENT_DETECTIONS_JSONL, lines.join("\n") + (lines.length ? "\n" : ""));
    }
    async persistSparkDetections() {
        await fs_p.mkdir(LABELS_DIR, { recursive: true });
        const lines = [];
        for (const result of this.spark.values()) {
            lines.push(JSON.stringify(result));
        }
        await fs_p.writeFile(SPARK_PREDICTIONS_JSONL, lines.join("\n") + (lines.length ? "\n" : ""));
    }
    async persistCatalog() {
        await fs_p.mkdir(pathDir(EVENTS_JSONL), { recursive: true });
        const records = Array.from(this.catalog.values()).sort((a, b) => a.sort_key < b.sort_key ? 1 : -1);
        await fs_p.writeFile(EVENTS_JSONL, records.map((r) => JSON.stringify(r)).join("\n") + (records.length ? "\n" : ""));
    }
    async persistComments() {
        await fs_p.mkdir(LABELS_DIR, { recursive: true });
        const lines = [];
        for (const list of this.comments.values()) {
            for (const c of list)
                lines.push(JSON.stringify(c));
        }
        await fs_p.writeFile(COMMENTS_JSONL, lines.join("\n") + (lines.length ? "\n" : ""));
    }
}
function pathDir(file) {
    return file.replace(/[/\\][^/\\]+$/, "");
}
export const store = new Store();
