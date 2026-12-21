"""The VLM arc check's stored predictions, combined per event (model.ts)."""

from typing import Any

from oacs.services.demo.js import get, truthy

MODEL_VERSION = "minicpm-v-4.6-arc-v2"

# The prediction shown before the VLM has looked at an event. One shared object, as in the
# Node server, so two unanalysed events compare equal (===) when the queue is sorted by it.
NOT_ANALYZED: dict[str, Any] = {
    "label": "Not analyzed",
    "arc": None,
    "confidence": 0,
    "when": None,
    "evidence": None,
    "model_version": MODEL_VERSION,
    "analyzed_at": None,
}


def _side_label(arc: Any) -> str:
    if arc is True:
        return "Arc"
    if arc is False:
        return "No Arc"
    return "Not analyzed"


def _is_actionable_arc(side: Any) -> bool:
    if get(side, "arc") is not True:
        return False
    # The VLM can see a "single flash" in steady glare: a weak positive counts only when the
    # calibration signal found an isolated peak.
    return (
        get(side, "review") == "strong_positive"
        or get(get(side, "signal"), "strong_isolated_peak") is True
    )


def _is_number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def merge_vlm_side_results(sides: Any, analyzed_at: Any) -> dict[str, Any]:
    """Combine the left and right clip results into one event prediction."""
    left, right = get(sides, "left"), get(sides, "right")
    if not truthy(left) and not truthy(right):
        return NOT_ANALYZED

    sides_list = [left, right]
    has_calibration = any(
        truthy(get(s, "review")) or truthy(get(s, "signal")) for s in sides_list if truthy(s)
    )
    actionable = [s for s in sides_list if truthy(s) and _is_actionable_arc(s)]
    any_arc = (
        len(actionable) > 0
        if has_calibration
        else get(left, "arc") is True or get(right, "arc") is True
    )
    both_no = get(left, "arc") is False and get(right, "arc") is False
    one_no = (get(left, "arc") is False and not truthy(right)) or (
        get(right, "arc") is False and not truthy(left)
    )
    only_weak_arc = (
        has_calibration and not any_arc and (get(left, "arc") is True or get(right, "arc") is True)
    )

    arc: bool | None = None
    if any_arc:
        arc = True
    elif only_weak_arc or both_no or one_no:
        arc = False

    source = actionable if arc is True and has_calibration else sides_list
    confs = [get(s, "confidence") for s in source if truthy(s)]
    numbers = [c for c in confs if _is_number(c)]
    confidence: Any = 0
    if numbers:
        confidence = _js_extreme(numbers, highest=arc is True)

    display: dict[str, Any] = {}
    for name in ("left", "right"):
        value = get(sides, name)
        if not truthy(value):
            continue
        if has_calibration and get(value, "arc") is True and not _is_actionable_arc(value):
            shown = dict(value)
            shown["arc"] = False
            display[name] = shown
        else:
            display[name] = value

    return {
        "label": _side_label(arc),
        "arc": arc,
        "confidence": confidence,
        # Per-side when/evidence live under "sides"; the event-level fields stay empty.
        "when": None,
        "evidence": None,
        "model_version": MODEL_VERSION,
        "analyzed_at": analyzed_at,
        "sides": display if has_calibration else sides,
    }


def _js_extreme(values: list[Any], *, highest: bool) -> Any:
    """``Math.max(...values)`` / ``Math.min(...values)``: NaN wins."""
    for v in values:
        if isinstance(v, float) and v != v:
            return v
    return max(values) if highest else min(values)


def model_is_arc_positive(pred: Any) -> bool:
    return get(pred, "arc") is True


def human_is_arc_positive(label: Any) -> bool | None:
    if label == "True Arc":
        return True
    if label == "Uncertain":
        return None  # left out of precision and recall
    return False
