import { humanIsArcPositive, modelIsArcPositive } from "./model.js";
function inc(map, key, by = 1) {
    map[key] = (map[key] ?? 0) + by;
}
export function buildStats(views) {
    const total = views.length;
    let complete = 0;
    let verified = 0;
    let trueArc = 0;
    let withSegments = 0;
    let arcDurationMs = 0;
    let aiSparkAnalyzed = 0;
    let modelCandidatePositives = 0;
    let equipmentAnalyzed = 0;
    let equipmentDetected = 0;
    let equipmentSegments = 0;
    const byContext = {};
    const verifiedByContext = {};
    const humanLabelCounts = {};
    const fpCategories = {};
    const labelByContext = {};
    const trendMap = {};
    for (const v of views) {
        if (v.media_complete)
            complete++;
        if (v.verification_status === "verified")
            verified++;
        inc(byContext, v.context_label);
        if (modelIsArcPositive(v.model_prediction))
            modelCandidatePositives++;
        if (v.spark_detection.status === "analyzed")
            aiSparkAnalyzed++;
        if (v.equipment_detection.status === "analyzed") {
            equipmentAnalyzed++;
            equipmentSegments += v.equipment_detection.summary.segment_count;
            if (v.equipment_detection.summary.detected)
                equipmentDetected++;
        }
        if (v.human_label) {
            inc(humanLabelCounts, v.human_label);
            inc(verifiedByContext, v.context_label);
            labelByContext[v.context_label] ??= {};
            inc(labelByContext[v.context_label], v.human_label);
            if (v.human_label === "True Arc")
                trueArc++;
            if (v.human_label === "No Arc") {
                inc(fpCategories, v.context_label);
            }
        }
        if (v.arc_segments.length) {
            withSegments++;
            arcDurationMs += v.derived.arc_duration_ms ?? 0;
        }
        if (v.event_date)
            inc(trendMap, v.event_date.slice(0, 7));
    }
    const trend = Object.entries(trendMap)
        .sort(([a], [b]) => (a < b ? -1 : 1))
        .map(([month, count]) => ({ month, count }));
    return {
        total_events: total,
        complete_events: complete,
        incomplete_events: total - complete,
        verified_events: verified,
        unverified_events: total - verified,
        true_arc_events: trueArc,
        events_with_segments: withSegments,
        arc_footage_ms: arcDurationMs,
        arc_footage_seconds: Math.round(arcDurationMs / 100) / 10,
        raw_alarms: total,
        ai_spark_analyzed_events: aiSparkAnalyzed,
        ai_filtered_candidates: modelCandidatePositives,
        equipment_analyzed_events: equipmentAnalyzed,
        equipment_detected_events: equipmentDetected,
        equipment_detection_segments: equipmentSegments,
        by_context: toPairs(byContext),
        verified_by_context: toPairs(verifiedByContext),
        human_label_counts: toPairs(humanLabelCounts),
        fp_categories: toPairs(fpCategories),
        label_by_context: labelByContext,
        trend,
    };
}
function toPairs(map) {
    return Object.entries(map)
        .sort(([, a], [, b]) => b - a)
        .map(([name, value]) => ({ name, value }));
}
const ARC_CLASSES = ["True Arc"];
export function buildModelPerformance(views) {
    let tp = 0;
    let fp = 0;
    let fn = 0;
    let tn = 0;
    let evaluated = 0;
    let excludedUncertain = 0;
    const labelCounts = {};
    const disagreements = [];
    for (const v of views) {
        if (!v.human_label)
            continue;
        inc(labelCounts, v.human_label);
        const humanPos = humanIsArcPositive(v.human_label);
        if (humanPos === null) {
            excludedUncertain++;
            continue;
        }
        // Only score events the VLM has actually analyzed.
        if (v.model_prediction.arc === null)
            continue;
        const modelPos = modelIsArcPositive(v.model_prediction);
        evaluated++;
        if (modelPos && humanPos)
            tp++;
        else if (modelPos && !humanPos)
            fp++;
        else if (!modelPos && humanPos)
            fn++;
        else
            tn++;
        if (modelPos !== humanPos) {
            disagreements.push({
                event_id: v.event_id,
                context_label: v.context_label,
                model_label: v.model_prediction.label,
                confidence: v.model_prediction.confidence,
                human_label: v.human_label,
            });
        }
    }
    const precision = tp + fp > 0 ? tp / (tp + fp) : null;
    const recall = tp + fn > 0 ? tp / (tp + fn) : null;
    const f1 = precision !== null && recall !== null && precision + recall > 0
        ? (2 * precision * recall) / (precision + recall)
        : null;
    const labelledTotal = Object.values(labelCounts).reduce((a, b) => a + b, 0);
    const positives = labelCounts["True Arc"] ?? 0;
    // Readiness heuristic for the demo.
    const readiness = {
        labelled_total: labelledTotal,
        positives_total: positives,
        target_min_labels: 200,
        target_min_positives: 40,
        ready: labelledTotal >= 200 && positives >= 40 && evaluated >= 50,
        progress_labels: Math.min(1, labelledTotal / 200),
        progress_positives: Math.min(1, positives / 40),
    };
    return {
        confusion: { tp, fp, fn, tn },
        evaluated,
        excluded_uncertain: excludedUncertain,
        precision,
        recall,
        f1,
        target_f1: 0.8,
        label_counts: Object.entries(labelCounts).map(([name, value]) => ({
            name,
            value,
        })),
        arc_classes: ARC_CLASSES,
        readiness,
        disagreements: disagreements.slice(0, 50),
        has_ground_truth: labelledTotal > 0,
    };
}
