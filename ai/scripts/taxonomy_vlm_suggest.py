"""Map arc VLM output + MTR folder context → one taxonomy class suggestion (pre-label only)."""

from __future__ import annotations

import re

from taxonomy_vivit_labels import CONTEXT_TO_EQUIPMENT_HINT

_RANGE_RE = re.compile(
    r"between\s+\[?t=([0-9.]+)s\]?\s+and\s+\[?t=([0-9.]+)s\]?",
    re.IGNORECASE,
)
_T_RE = re.compile(r"\[t=([0-9.]+)s\]")


def _evidence_blob(pred: dict | None, side: str) -> str:
    if not pred:
        return ""
    parts: list[str] = []
    s = (pred.get("sides") or {}).get(side) or {}
    if s.get("evidence"):
        parts.append(str(s["evidence"]))
    if pred.get("evidence"):
        parts.append(str(pred["evidence"]))
    return " ".join(parts).lower()


def _arc_span_sec(evidence: str) -> float | None:
    m = _RANGE_RE.search(evidence)
    if m:
        return abs(float(m.group(2)) - float(m.group(1)))
    times = [float(x) for x in _T_RE.findall(evidence)]
    if len(times) >= 2:
        return abs(max(times) - min(times))
    return None


def _contact_arc_language(evidence: str) -> bool:
    keys = (
        "contact",
        "pantograph",
        "flash",
        "blowout",
        "spark",
        "arc",
        "wire",
        "localized",
        "white",
    )
    return any(k in evidence for k in keys)


def _spark_tier(evidence: str, peak_hot_pct: float) -> str:
    if "yellow" in evidence or "flame" in evidence:
        return "Yellow flame"
    if "excessive" in evidence or (peak_hot_pct >= 12.0 and "blowout" in evidence):
        return "Excessive spark"
    if peak_hot_pct >= 12.0:
        return "Excessive spark"
    if peak_hot_pct < 0.9 or "single-frame" in evidence:
        return "Normal spark"
    if "1–2 frame" in evidence or "1-2 frame" in evidence or "2 frame" in evidence:
        return "Normal spark"
    return "Spark"


def _false_positive_guess(evidence: str) -> str:
    rules = (
        (("glare", "reflection", "specular"), "Glare / reflection"),
        (("light", "lamp", "ceiling light"), "Lighting"),
        (("grid", "ceiling"), "Ceiling grid"),
        (("tunnel", "paint", "label"), "Tunnel paint / label"),
        (("sky", "cloud"), "Sky"),
        (("building",), "Building"),
        (("star",), "Star"),
    )
    for keys, label in rules:
        if any(k in evidence for k in keys):
            return label
    return "Other false positive"


def suggest_taxonomy(
    *,
    context_label: str | None,
    vlm_arc: bool | None,
    pred: dict | None,
    camera_side: str,
) -> tuple[str, str]:
    """
    Returns (polarity, class_name) where class_name is one identified or FP label.
    """
    evidence = _evidence_blob(pred, camera_side)
    side = (pred.get("sides") or {}).get(camera_side) or {} if pred else {}
    sig = side.get("signal") or {}
    peak_hot = float(sig.get("peak_hot_pct") or 0.0)

    if vlm_arc is False:
        return "false_positive", _false_positive_guess(evidence)

    if vlm_arc is not True:
        equip = CONTEXT_TO_EQUIPMENT_HINT.get(context_label or "")
        if equip:
            return "identified", equip
        return "identified", "Arc — other"

    span = _arc_span_sec(evidence)
    if span is not None and span >= 1.5 and not _contact_arc_language(evidence):
        return "identified", "Arc — long duration"
    if span is not None and span < 0.35 and _contact_arc_language(evidence):
        return "identified", "Arc — short duration"

    if _contact_arc_language(evidence):
        return "identified", _spark_tier(evidence, peak_hot)

    equip = CONTEXT_TO_EQUIPMENT_HINT.get(context_label or "")
    if equip:
        return "identified", equip

    return "identified", "Arc — other"