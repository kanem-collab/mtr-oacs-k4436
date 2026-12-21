"""Dashboard numbers: GET /stats and GET /model-performance (analytics.ts)."""

from typing import Any

from oacs.services.demo import js
from oacs.services.demo.js import get, truthy
from oacs.services.demo.vlm import human_is_arc_positive, model_is_arc_positive


def _inc(counts: dict[str, Any], key: Any, by: Any = 1) -> None:
    k = js.property_key(key)
    counts[k] = js.coalesce(counts.get(k), 0) + by


def _to_pairs(counts: dict[str, Any]) -> list[dict[str, Any]]:
    # Array.prototype.sort is stable, as is sorted().
    entries = js.object_entries(counts)
    ordered = sorted(entries, key=lambda kv: -kv[1])
    return [{"name": name, "value": value} for name, value in ordered]


def build_stats(views: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(views)
    complete = verified = true_arc = with_segments = 0
    arc_duration_ms: Any = 0
    ai_spark_analyzed = model_candidates = 0
    equipment_analyzed = equipment_detected = 0
    equipment_segments: Any = 0

    by_context: dict[str, Any] = {}
    verified_by_context: dict[str, Any] = {}
    human_label_counts: dict[str, Any] = {}
    fp_categories: dict[str, Any] = {}
    label_by_context: dict[str, dict[str, Any]] = {}
    trend_map: dict[str, Any] = {}

    for v in views:
        if truthy(get(v, "media_complete")):
            complete += 1
        if get(v, "verification_status") == "verified":
            verified += 1
        context = get(v, "context_label")
        _inc(by_context, context)

        if model_is_arc_positive(get(v, "model_prediction")):
            model_candidates += 1
        if get(get(v, "spark_detection"), "status") == "analyzed":
            ai_spark_analyzed += 1
        equipment = get(v, "equipment_detection")
        if get(equipment, "status") == "analyzed":
            equipment_analyzed += 1
            summary = get(equipment, "summary")
            equipment_segments = js.add(equipment_segments, get(summary, "segment_count"))
            if truthy(get(summary, "detected")):
                equipment_detected += 1

        human_label = get(v, "human_label")
        if truthy(human_label):
            _inc(human_label_counts, human_label)
            _inc(verified_by_context, context)
            per_context = label_by_context.setdefault(js.property_key(context), {})
            _inc(per_context, human_label)
            if human_label == "True Arc":
                true_arc += 1
            if human_label == "No Arc":
                _inc(fp_categories, context)

        if len(get(v, "arc_segments")):
            with_segments += 1
            duration = js.coalesce(get(get(v, "derived"), "arc_duration_ms"), 0)
            arc_duration_ms = js.add(arc_duration_ms, duration)

        event_date = get(v, "event_date")
        if truthy(event_date):
            _inc(trend_map, str(event_date)[:7])

    trend = [
        {"month": month, "count": count}
        for month, count in sorted(js.object_entries(trend_map), key=lambda kv: kv[0])
    ]

    return {
        "total_events": total,
        "complete_events": complete,
        "incomplete_events": total - complete,
        "verified_events": verified,
        "unverified_events": total - verified,
        "true_arc_events": true_arc,
        "events_with_segments": with_segments,
        "arc_footage_ms": arc_duration_ms,
        "arc_footage_seconds": js.js_round(js.to_number(arc_duration_ms) / 100) / 10,
        "raw_alarms": total,
        "ai_spark_analyzed_events": ai_spark_analyzed,
        "ai_filtered_candidates": model_candidates,
        "equipment_analyzed_events": equipment_analyzed,
        "equipment_detected_events": equipment_detected,
        "equipment_detection_segments": equipment_segments,
        "by_context": _to_pairs(by_context),
        "verified_by_context": _to_pairs(verified_by_context),
        "human_label_counts": _to_pairs(human_label_counts),
        "fp_categories": _to_pairs(fp_categories),
        "label_by_context": label_by_context,
        "trend": trend,
    }


ARC_CLASSES = ["True Arc"]


def build_model_performance(views: list[dict[str, Any]]) -> dict[str, Any]:
    tp = fp = fn = tn = 0
    evaluated = excluded_uncertain = 0
    label_counts: dict[str, Any] = {}
    disagreements: list[dict[str, Any]] = []

    for v in views:
        human_label = get(v, "human_label")
        if not truthy(human_label):
            continue
        _inc(label_counts, human_label)

        human_pos = human_is_arc_positive(human_label)
        if human_pos is None:
            excluded_uncertain += 1
            continue
        prediction = get(v, "model_prediction")
        # Only score events the VLM has analysed.
        if get(prediction, "arc") is None:
            continue
        model_pos = model_is_arc_positive(prediction)
        evaluated += 1
        if model_pos and human_pos:
            tp += 1
        elif model_pos and not human_pos:
            fp += 1
        elif not model_pos and human_pos:
            fn += 1
        else:
            tn += 1
        if model_pos != human_pos:
            disagreements.append(
                {
                    "event_id": get(v, "event_id"),
                    "context_label": get(v, "context_label"),
                    "model_label": get(prediction, "label"),
                    "confidence": get(prediction, "confidence"),
                    "human_label": human_label,
                }
            )

    precision = tp / (tp + fp) if tp + fp > 0 else None
    recall = tp / (tp + fn) if tp + fn > 0 else None
    f1 = (
        (2 * precision * recall) / (precision + recall)
        if precision is not None and recall is not None and precision + recall > 0
        else None
    )

    labelled_total = sum(label_counts.values())
    positives = js.coalesce(label_counts.get("True Arc"), 0)
    readiness = {
        "labelled_total": labelled_total,
        "positives_total": positives,
        "target_min_labels": 200,
        "target_min_positives": 40,
        "ready": labelled_total >= 200 and positives >= 40 and evaluated >= 50,
        "progress_labels": js.js_min(1, labelled_total / 200),
        "progress_positives": js.js_min(1, positives / 40),
    }

    return {
        "confusion": {"tp": tp, "fp": fp, "fn": fn, "tn": tn},
        "evaluated": evaluated,
        "excluded_uncertain": excluded_uncertain,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "target_f1": 0.8,
        "label_counts": [{"name": k, "value": n} for k, n in js.object_entries(label_counts)],
        "arc_classes": ARC_CLASSES,
        "readiness": readiness,
        "disagreements": disagreements[:50],
        "has_ground_truth": labelled_total > 0,
    }
