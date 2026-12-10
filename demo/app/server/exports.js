import fs_p from "node:fs/promises";
import path from "node:path";
import { EXPORTS_DIR } from "./config.js";
function csvCell(value) {
    const s = value === null || value === undefined ? "" : String(value);
    if (/[",\n]/.test(s))
        return '"' + s.replace(/"/g, '""') + '"';
    return s;
}
function toCsv(rows, headers) {
    const lines = [headers.join(",")];
    for (const row of rows) {
        lines.push(headers.map((h) => csvCell(row[h])).join(","));
    }
    return lines.join("\n") + "\n";
}
export function generateExport(name, views, filter) {
    switch (name) {
        case "arc_segments.jsonl": {
            const lines = [];
            for (const v of views) {
                for (const s of v.arc_segments)
                    lines.push(JSON.stringify(s));
            }
            return jsonl("arc_segments.jsonl", lines);
        }
        case "equipment_detections.jsonl": {
            const lines = views
                .filter((v) => v.equipment_detection.status === "analyzed")
                .map((v) => JSON.stringify(v.equipment_detection));
            return jsonl("equipment_detections.jsonl", lines);
        }
        case "spark_predictions.jsonl": {
            const lines = views
                .filter((v) => v.spark_detection.status === "analyzed")
                .map((v) => JSON.stringify(v.spark_detection));
            return jsonl("spark_predictions.jsonl", lines);
        }
        case "equipment_detection_segments.csv": {
            const rows = [];
            for (const v of views) {
                for (const side of ["left", "right"]) {
                    for (const s of v.equipment_detection.sides[side]?.segments ?? []) {
                        rows.push({
                            event_id: v.event_id,
                            event_date: v.event_date,
                            context_label: v.context_label,
                            side,
                            class_name: s.class_name,
                            start_ms: s.start_ms,
                            end_ms: s.end_ms,
                            duration_ms: s.duration_ms,
                            max_confidence: s.max_confidence,
                            mean_confidence: s.mean_confidence,
                            frame_count: s.frame_count,
                            box_count: s.box_count,
                        });
                    }
                }
            }
            return {
                filename: "equipment_detection_segments.csv",
                contentType: "text/csv",
                body: toCsv(rows, [
                    "event_id",
                    "event_date",
                    "context_label",
                    "side",
                    "class_name",
                    "start_ms",
                    "end_ms",
                    "duration_ms",
                    "max_confidence",
                    "mean_confidence",
                    "frame_count",
                    "box_count",
                ]),
            };
        }
        case "human_labels.csv": {
            const rows = views
                .filter((v) => v.human_label)
                .map((v) => ({
                event_id: v.event_id,
                event_date: v.event_date,
                context_label: v.context_label,
                human_label: v.human_label,
                verification_status: v.verification_status,
                reviewer: v.reviewer,
                reviewed_at: v.reviewed_at,
                arc_segment_count: v.arc_segments.length,
                arc_duration_ms: v.derived.arc_duration_ms ?? "",
                model_label: v.model_prediction.label,
                model_confidence: v.model_prediction.confidence,
            }));
            return {
                filename: "human_labels.csv",
                contentType: "text/csv",
                body: toCsv(rows, [
                    "event_id",
                    "event_date",
                    "context_label",
                    "human_label",
                    "verification_status",
                    "reviewer",
                    "reviewed_at",
                    "arc_segment_count",
                    "arc_duration_ms",
                    "model_label",
                    "model_confidence",
                ]),
            };
        }
        case "true_arc_clips.csv": {
            const selected = views.filter((v) => {
                if (filter === "any_segment")
                    return v.arc_segments.length > 0;
                if (filter === "labelled_no_arc")
                    return v.human_label && v.arc_segments.length === 0;
                return v.human_label === "True Arc";
            });
            const rows = selected.map((v) => ({
                event_id: v.event_id,
                event_date: v.event_date,
                context_label: v.context_label,
                human_label: v.human_label,
                arc_segment_count: v.arc_segments.length,
                arc_duration_ms: v.derived.arc_duration_ms ?? "",
                left_mp4: v.left_mp4,
                right_mp4: v.right_mp4,
            }));
            return {
                filename: "true_arc_clips.csv",
                contentType: "text/csv",
                body: toCsv(rows, [
                    "event_id",
                    "event_date",
                    "context_label",
                    "human_label",
                    "arc_segment_count",
                    "arc_duration_ms",
                    "left_mp4",
                    "right_mp4",
                ]),
            };
        }
        case "training_manifest.jsonl": {
            const lines = [];
            for (const v of views) {
                if (!v.human_label)
                    continue;
                lines.push(JSON.stringify({
                    event_id: v.event_id,
                    context_label: v.context_label,
                    clip_label: v.human_label,
                    has_temporal_label: v.derived.has_temporal_label,
                    arc_duration_ms: v.derived.arc_duration_ms,
                    segments: v.arc_segments.map((s) => ({
                        start_ms: s.start_ms,
                        end_ms: s.end_ms,
                        view: s.view,
                    })),
                    media: {
                        left_mp4: v.left_mp4,
                        right_mp4: v.right_mp4,
                        left_jpg: v.left_jpg,
                        right_jpg: v.right_jpg,
                    },
                }));
            }
            return jsonl("training_manifest.jsonl", lines);
        }
    }
}
function jsonl(filename, lines) {
    return {
        filename,
        contentType: "application/x-ndjson",
        body: lines.join("\n") + (lines.length ? "\n" : ""),
    };
}
/** Also persist exports to data/curated/exports for downstream tooling. */
export async function persistExport(result) {
    await fs_p.mkdir(EXPORTS_DIR, { recursive: true });
    const dest = path.join(EXPORTS_DIR, result.filename);
    await fs_p.writeFile(dest, result.body);
    return dest;
}
