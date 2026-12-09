"""Four MiniCPM-V passes: Spark + three OHL structure classes (Label Studio queue)."""

from __future__ import annotations

import re
from typing import Any

from arc_vlm import ARC_PROMPT_V2

# pass_id → LS label string (draw this class on the video)
PASS_SPARK = "spark"
PASS_SECTION_INSULATOR = "section_insulator"
PASS_OVERLAP = "overlap"
PASS_PHASE_BREAK = "phase_break"

OACS_PASS_ORDER: list[str] = [
    PASS_SPARK,
    PASS_SECTION_INSULATOR,
    PASS_OVERLAP,
    PASS_PHASE_BREAK,
]

PASS_ID_TO_LABEL: dict[str, str] = {
    PASS_SPARK: "Spark",
    PASS_SECTION_INSULATOR: "Section insulator",
    PASS_OVERLAP: "Overlap",
    PASS_PHASE_BREAK: "Phase break (neutral section)",
}

STRUCTURE_DETECT_TEMPLATE = (
    "You are reviewing trackside pantograph footage from below the overhead line.\n\n"
    "{focus}\n\n"
    "Answer Yes only if the feature is clearly visible in at least one frame. "
    "Gradual lighting, motion blur alone, or uncertain glimpses → No.\n\n"
    "Reply with exactly four lines:\n"
    "1. DETECT: Yes or No\n"
    "2. CONFIDENCE: <0-100>\n"
    "3. WHEN: <one [t=Xs] label for the best frame, or N/A>\n"
    "4. EVIDENCE: <one sentence; must match line 1>"
)

SECTION_INSULATOR_PROMPT = STRUCTURE_DETECT_TEMPLATE.format(
    focus=(
        "Target: **section insulator** hardware — the insulated break in the contact wire "
        "(vertical/post insulator assembly, ceramic or composite stacks, hardware separating "
        "two electrified sections while the wire continues)."
    )
)

OVERLAP_PROMPT = STRUCTURE_DETECT_TEMPLATE.format(
    focus=(
        "Target: **overlap** zone — parallel contact-wire runs where the pantograph transfers "
        "between two wires (twin runs side by side, merging/splitting catenary in the overhead)."
    )
)

PHASE_BREAK_PROMPT = STRUCTURE_DETECT_TEMPLATE.format(
    focus=(
        "Target: **phase break / neutral section** — the short neutral (unpowered) gap between "
        "sections fed from different zones (distinct neutral-section hardware, gaps between "
        "energized segments)."
    )
)

PASS_ID_TO_PROMPT: dict[str, str] = {
    PASS_SPARK: ARC_PROMPT_V2,
    PASS_SECTION_INSULATOR: SECTION_INSULATOR_PROMPT,
    PASS_OVERLAP: OVERLAP_PROMPT,
    PASS_PHASE_BREAK: PHASE_BREAK_PROMPT,
}

MODEL_VERSION = "minicpm-v-4.6-oacs-passes-v1"

_LINE1_ARC = re.compile(r"^\s*1\.\s*ARC:\s*(Yes|No)\s*$", re.IGNORECASE | re.MULTILINE)
_LINE1_DETECT = re.compile(r"^\s*1\.\s*DETECT:\s*(Yes|No)\s*$", re.IGNORECASE | re.MULTILINE)
_CONF = re.compile(r"2\.\s*CONFIDENCE:\s*(\d+)", re.IGNORECASE)
_WHEN = re.compile(r"3\.\s*WHEN:\s*(.+)", re.IGNORECASE)
_EVIDENCE = re.compile(r"4\.\s*EVIDENCE:\s*(.+)", re.IGNORECASE | re.DOTALL)
_T_RE = re.compile(r"\[t=([0-9.]+)s\]")


def parse_pass_answer(output_text: str, *, is_spark_pass: bool) -> dict[str, Any]:
    """Parse 4-line VLM reply; spark pass uses ARC:, structure passes use DETECT:."""
    detected: bool | None = None
    if is_spark_pass:
        m = _LINE1_ARC.search(output_text)
    else:
        m = _LINE1_DETECT.search(output_text) or _LINE1_ARC.search(output_text)
    if m:
        detected = m.group(1).lower() == "yes"

    confidence = None
    m = _CONF.search(output_text)
    if m:
        confidence = max(0, min(100, int(m.group(1))))

    when = None
    m = _WHEN.search(output_text)
    if m:
        when_raw = m.group(1).strip()
        when = None if when_raw.upper().startswith("N/A") else when_raw

    peak_time_s: float | None = None
    if when:
        tm = _T_RE.search(when)
        if tm:
            peak_time_s = float(tm.group(1))

    evidence = None
    m = _EVIDENCE.search(output_text)
    if m:
        evidence = m.group(1).strip().split("\n")[0].strip()

    return {
        "detected": detected,
        "confidence": confidence,
        "when": when,
        "peak_time_s": peak_time_s,
        "evidence": evidence,
    }