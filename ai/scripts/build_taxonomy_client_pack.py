#!/usr/bin/env python3
"""Build client-facing taxonomy pack — contract FP frames + OPMS arc peak frames."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

REPO = Path(__file__).resolve().parents[2]
OUT_DIR = REPO / "docs" / "ai" / "taxonomy" / "images"
APH_SRC = REPO / "docs" / "ai" / "taxonomy" / "images" / "appendix-h-source"
# Visually verified warm EAL still — TCL roof VL has no yellow flame in human arc set
IRSC_TIER_DIR = REPO / "docs" / "ai" / "taxonomy" / "images" / "irsc-2025-eal-spark-tiers"
NORMAL_SPARK_IRSC = IRSC_TIER_DIR / "spark-001.jpg"
YELLOW_FLAME_IRSC = IRSC_TIER_DIR / "spark-004.jpg"
IRSC_STILL_BY_OUTFILE: dict[str, Path] = {
    "02-spark.jpg": NORMAL_SPARK_IRSC,
    "04-yellow-flame.jpg": YELLOW_FLAME_IRSC,
}
PRODUCT_AI_ROOT = Path("/home/dethcube/Documents/product-ai")
PRODUCT_AI_DIR = PRODUCT_AI_ROOT / "PRDs" / "OACS-MTR"
PRODUCT_AI_MD = PRODUCT_AI_DIR / "oacs-ai-taxonomy-v0-client-report.md"
PRODUCT_AI_IMG = PRODUCT_AI_DIR / "images"
PRODUCT_AI_PDF_SCRIPT = PRODUCT_AI_ROOT / "scripts" / "md-to-pdf.py"
PRODUCT_AI_PDF = PRODUCT_AI_DIR / "reports" / "oacs-ai-taxonomy-v0-client-report.pdf"
REPO_CLIENT_DIR = REPO / "docs" / "ai" / "taxonomy"
REPO_CLIENT_PDF = REPO_CLIENT_DIR / "oacs-ai-taxonomy-v0-client-report.pdf"
REPO_CLIENT_MD = REPO_CLIENT_DIR / "oacs-ai-taxonomy-v0-client-report.md"
PS_PDF = REPO / "docs" / "tender" / "particular_specification_for_q115388.pdf"
EQUIPMENT_SHOWCASE_SRC = REPO / "image.png"
EQUIPMENT_SHOWCASE_OUT = "equipment-detection-showcase.jpg"
CLIENT_IMG_WIDTH = 720

SPARK_TIER_TITLES: list[tuple[int, str]] = [
    (1, "Normal spark"),
    (2, "Spark"),
    (3, "Excessive spark"),
    (4, "Yellow flame"),
]

DURATION_TITLES: list[tuple[int, str, str]] = [
    (8, "Short duration", "08-arc-short-duration"),
    (9, "Long duration", "09-arc-long-duration"),
]

EQUIPMENT_TYPE_BLOCKS: list[tuple[str, str]] = [
    (
        "Section insulator",
        "**Definition.** Insulated break in the contact wire that separates two electrified sections "
        "while the pantograph remains in contact across it.\n\n"
        "**Assignment criteria.**\n"
        "- Record when section insulator hardware appears on the clip, or landmark or mapping table "
        "places the train at a section insulator during the arc.\n"
        "- Equipment detection may run throughout the clip, not only on the peak frame.",
    ),
    (
        "Overlap",
        "**Definition.** Overhead-line section where two contact-wire runs run parallel and the "
        "pantograph transfers between them.\n\n"
        "**Assignment criteria.**\n"
        "- Record when the clip context classifier labels the clip as overlap, or landmark or "
        "mapping table indicates an overlap during the arc.",
    ),
    (
        "Neutral section / phase break",
        "**Definition.** Short unpowered gap between overhead-line sections fed from different "
        "electrical zones.\n\n"
        "**Assignment criteria.**\n"
        "- Record when detection, landmark, or mapping table indicates a neutral section or phase "
        "break during the arc.",
    ),
]


CATALOG = REPO / "data/curated/catalog/events.jsonl"
SEGMENTS = REPO / "data/curated/labels/arc_segments.jsonl"
HUMAN = REPO / "data/curated/labels/human_labels.jsonl"

# pdfimages -f 58 -l 61 (Issue 2 PS) — filenames verified against rendered appendix pages
APP_H_MAP: list[tuple[str, str]] = [
    ("fp01-tunnel-paint-label.jpg", "aph-002.jpg"),
    ("fp02-ceiling-grid.jpg", "aph-010.jpg"),
    ("fp03-black.jpg", "aph-012.jpg"),
    ("fp04-lighting.jpg", "aph-014.jpg"),
    ("fp05-star.jpg", "aph-020.jpg"),
    ("fp06-cloud.jpg", "aph-026.jpg"),
    ("fp07-sky.jpg", "aph-032.jpg"),
    ("fp08-building.jpg", "aph-034.jpg"),
]

# Peak arc frame from human arc_segments (ms) — must show visible arc flash
# out_file, event_id, view, note, segment_index — frame = brightest ms inside segment (not midpoint)
# Prefer **left** roof camera (full pantograph); right only when left is IR/grey with no RGB arc (tier 3).
IDENTIFIED_PEAKS: list[tuple[str, str, str, str, int]] = [
    ("01-normal-spark.jpg", "501540", "left", "", 0),
    ("02-spark.jpg", "IRSC-P10-1", "irsc", "", 0),
    ("03-excessive-spark.jpg", "501813", "right", "Large cyan bloom — left cam IR only on this clip", 0),
    ("04-yellow-flame.jpg", "IRSC-P10", "irsc", "IRSC 2025 p.10 still — warm flare (not in TCL OPMS sample)", 0),
    ("05-section-insulator.jpg", "522031", "left", "Section Insulator sample — arc at collector with insulator hardware in view", 0),
    ("06-overlap.jpg", "501481", "right", "Overlap folder sample — arc at collector", 0),
    ("07-phase-break.jpg", "501388", "left", "Neutral Section folder sample — arc at collector", 0),
    ("08-arc-short-duration.jpg", "501388", "left", "Human-verified arc segment 60 ms (example for class 8)", 0),
    ("09-arc-long-duration.jpg", "501364", "right", "Human-verified arc segment 234 ms (example for class 9)", 0),
    ("10-arc-other.jpg", "501540", "left", "Visible contact discharge (peak frame) — class 10 if 1–9 rejected", 0),
]

FP10_EVENT = ("501791", "data/Overlap/2026/12/31/501791_left.jpg")
FP9_FILE = ("fp09-glare-reflection.jpg", "aph-030.jpg")  # Sun/glare in sky (Appendix H Sky page)

# Hand-picked ms inside arc_segments (auto brightest-ms often hits insulators / grey IR blow-out)
PEAK_MS_BY_OUTFILE: dict[str, int] = {
    "01-normal-spark.jpg": 2410,
    "10-arc-other.jpg": 2410,
}

PEAK_MS_OVERRIDE: dict[tuple[str, str], int] = {
    ("501813", "right"): 1969,
    ("501388", "left"): 3031,
    ("501481", "right"): 1513,
    ("501364", "right"): 1762,
    ("522031", "left"): 2941,
}

# Legacy flat names (pre event-id suffix) — removed on rebuild so previews cannot show stale file cache
LEGACY_IDENTIFIED_IMAGES = [
    "01-normal-spark.jpg",
    "02-spark.jpg",
    "03-excessive-spark.jpg",
    "04-yellow-flame.jpg",
    "05-section-insulator.jpg",
    "06-overlap.jpg",
    "07-phase-break.jpg",
    "08-arc-short-duration.jpg",
    "09-arc-long-duration.jpg",
    "10-arc-other.jpg",
]

def is_identified_pack_image(filename: str) -> bool:
    for stem in LEGACY_IDENTIFIED_IMAGES:
        base = stem[: -len(".jpg")] if stem.endswith(".jpg") else stem
        if filename == stem or filename.startswith(f"{base}-e"):
            return True
    return False


def identified_dest_name(base_jpg: str, event_id: str) -> str:
    stem = base_jpg[: -len(".jpg")] if base_jpg.endswith(".jpg") else base_jpg
    return f"{stem}-e{event_id}.jpg"


IDENTIFIED_IMAGE_DESC: dict[int, str] = {
    1: "Small spark at the pantograph collector on an OPMS roof-camera clip.",
    2: "Moderate spark at the collector, IRSC tier reference still.",
    3: "Large bright discharge at the collector on the right roof camera.",
    4: "Warm yellow-orange flare at the collector, IRSC tier reference still.",
    5: "Arc at the collector with section-insulator hardware visible overhead.",
    6: "Arc at the collector near an overlap (OHL equipment per Appendix D).",
    7: "Arc at the collector near neutral section or phase-break equipment.",
    8: "Brief arc at the collector, short-duration discharge example.",
    9: "Sustained arc at the collector, long-duration discharge example.",
    10: "Contact discharge not covered by spark type, equipment, or duration classes above.",
}


def identified_image_description(class_num: int) -> str:
    return f"**Fig:** {IDENTIFIED_IMAGE_DESC[class_num]}"


FP_IMAGE_DESC: dict[int, str] = {
    1: "Tunnel paint or signage with no arc at the collector, Appendix H reference.",
    2: "Ribbed tunnel ceiling pattern with no contact discharge.",
    3: "Low-light or blank scene with no assessable arc.",
    4: "Tunnel lighting bloom away from the collector.",
    5: "Isolated bright point in the scene, for example a distant light.",
    6: "Open-section cloud texture with no plasma at the wire.",
    7: "Sky or sun wash-out in open section.",
    8: "Distant building or structure in the background.",
    9: "Specular glare from metal or sky with no arc at the collector.",
    10: "OPMS alarm frame with no visible arc at the contact point.",
}


def false_positive_image_description(class_num: int) -> str:
    return f"**Fig:** {FP_IMAGE_DESC[class_num]}"


def normalize_client_image(path: Path) -> None:
    im = Image.open(path).convert("RGB")
    w, h = im.size
    if w != CLIENT_IMG_WIDTH:
        nh = max(1, int(h * CLIENT_IMG_WIDTH / w))
        im = im.resize((CLIENT_IMG_WIDTH, nh), Image.Resampling.LANCZOS)
    im.save(path, quality=90)


def visual_qa_arc(path: Path) -> dict[str, object]:
    """Heuristic: contact-zone ROI must have compact high-luminance pixels (not whole-frame blowout)."""
    arr = np.array(Image.open(path).convert("RGB"))
    gray = arr.mean(axis=2)
    h, w = gray.shape
    roi = gray[int(h * 0.08) : int(h * 0.38), int(w * 0.12) : int(w * 0.72)]
    mx = float(roi.max())
    hot = int((roi > max(200, mx * 0.82)).sum())
    ok = mx >= 210 and hot >= 4
    return {"ok": ok, "detail": f"roi_max={mx:.0f} hot_px={hot}"}


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True, capture_output=True)


def ensure_appendix_h_assets() -> None:
    APH_SRC.mkdir(parents=True, exist_ok=True)
    prefix = APH_SRC / "aph"
    if not PS_PDF.is_file():
        raise SystemExit(f"Missing {PS_PDF}")
    run(["pdfimages", "-f", "58", "-l", "61", "-j", str(PS_PDF), str(prefix)])


def load_events() -> dict[str, dict]:
    out: dict[str, dict] = {}
    for line in CATALOG.read_text().splitlines():
        if line.strip():
            r = json.loads(line)
            out[r["event_id"]] = r
    return out


def load_segments() -> dict[str, list[dict]]:
    by: dict[str, list[dict]] = {}
    for line in SEGMENTS.read_text().splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        by.setdefault(r["event_id"], []).append(r)
    return by


def load_verified() -> dict[str, str]:
    out: dict[str, str] = {}
    if not HUMAN.is_file():
        return out
    for line in HUMAN.read_text().splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if r.get("verification_status") == "verified":
            out[r["event_id"]] = r.get("human_label") or ""
    return out


def roi_max(path: Path) -> float:
    arr = np.array(Image.open(path).convert("L"))
    h, w = arr.shape
    roi = arr[int(h * 0.3) : int(h * 0.75), int(w * 0.25) : int(w * 0.75)]
    return float(roi.max())


def brightest_ms_in_window(video: Path, start_ms: int, end_ms: int, step: int = 40) -> int:
    best_mx, best_ms = 0.0, start_ms
    for ms in range(start_ms, end_ms + 1, step):
        fd, tmp = tempfile.mkstemp(suffix=".jpg")
        os.close(fd)
        try:
            run(
                [
                    "ffmpeg",
                    "-y",
                    "-ss",
                    f"{ms / 1000:.3f}",
                    "-i",
                    str(video),
                    "-frames:v",
                    "1",
                    "-q:v",
                    "5",
                    tmp,
                ]
            )
            mx = roi_max(Path(tmp))
            if mx > best_mx:
                best_mx, best_ms = mx, ms
        finally:
            Path(tmp).unlink(missing_ok=True)
    return best_ms


def extract_mp4_frame(video: Path, ms: int, dest: Path) -> None:
    sec = max(0.0, ms / 1000.0)
    run(
        [
            "ffmpeg",
            "-y",
            "-ss",
            f"{sec:.3f}",
            "-i",
            str(video),
            "-frames:v",
            "1",
            "-q:v",
            "2",
            str(dest),
        ]
    )


def pick_segment_ms(segments: list[dict], idx: int, view: str) -> int:
    seg = segments[idx]
    v = view
    if seg.get("view") == "both":
        v = view
    elif seg.get("view") in ("left", "right"):
        v = seg["view"]
    start, end = int(seg["start_ms"]), int(seg["end_ms"])
    return (start + end) // 2


def build_identified(events: dict, segments: dict) -> list[str]:
    warnings: list[str] = []
    for fname, eid, view, note, seg_idx in IDENTIFIED_PEAKS:
        dest = OUT_DIR / identified_dest_name(fname, eid)
        if view == "irsc":
            src = IRSC_STILL_BY_OUTFILE.get(fname, YELLOW_FLAME_IRSC)
            if not src.is_file():
                warnings.append(f"Missing IRSC still {src}")
                continue
            Image.open(src).convert("RGB").save(dest, quality=92)
            normalize_client_image(dest)
            arc = visual_qa_arc(dest)
            if not arc["ok"]:
                warnings.append(f"QA {fname}: weak/no contact arc ({arc['detail']})")
            continue
        if view == "jpg":
            ev = events.get(eid)
            rel = (ev or {}).get("left_jpg") or "data/Section Insulator/Open Section/09/27/487895_left.jpg"
            src = REPO / rel
            if src.is_file():
                shutil.copy2(src, dest)
                arc = visual_qa_arc(dest)
                if not arc["ok"]:
                    warnings.append(f"QA {fname}: weak/no contact arc ({arc['detail']})")
            else:
                warnings.append(f"Missing {src}")
            continue
        ev = events.get(eid)
        if not ev:
            warnings.append(f"No catalog event {eid}")
            continue
        segs = segments.get(eid, [])
        if not segs:
            warnings.append(f"No arc_segments for {eid}")
            continue
        seg = segs[seg_idx]
        vview = view
        if seg.get("view") == "both":
            vview = view
        elif seg.get("view") in ("left", "right"):
            vview = seg["view"]
        key = f"{vview}_mp4"
        rel = ev.get(key)
        if not rel:
            warnings.append(f"No {key} for {eid}")
            continue
        video = REPO / rel
        if not video.is_file():
            warnings.append(f"Missing video {rel}")
            continue
        if fname in PEAK_MS_BY_OUTFILE:
            ms = PEAK_MS_BY_OUTFILE[fname]
        elif (ovr := PEAK_MS_OVERRIDE.get((eid, vview))) is not None:
            ms = ovr
        else:
            ms = brightest_ms_in_window(video, int(seg["start_ms"]), int(seg["end_ms"]))
        try:
            extract_mp4_frame(video, ms, dest)
            normalize_client_image(dest)
            arc = visual_qa_arc(dest)
            if not arc["ok"]:
                warnings.append(f"QA {fname} ({eid} @{ms}ms): weak/no contact arc ({arc['detail']})")
        except subprocess.CalledProcessError as e:
            warnings.append(f"ffmpeg failed {eid}: {e.stderr.decode()[:200]}")
    return warnings


def build_fp() -> list[str]:
    warnings: list[str] = []
    ensure_appendix_h_assets()
    for out_name, aph_name in APP_H_MAP:
        src = APH_SRC / aph_name
        if not src.is_file():
            warnings.append(f"Missing Appendix H {aph_name}")
            continue
        shutil.copy2(src, OUT_DIR / out_name)
        normalize_client_image(OUT_DIR / out_name)
    aph_glare = APH_SRC / FP9_FILE[1]
    if aph_glare.is_file():
        shutil.copy2(aph_glare, OUT_DIR / FP9_FILE[0])
        normalize_client_image(OUT_DIR / FP9_FILE[0])
    eid, rel = FP10_EVENT
    src = REPO / rel
    if src.is_file():
        shutil.copy2(src, OUT_DIR / "fp10-other-false-positive.jpg")
        normalize_client_image(OUT_DIR / "fp10-other-false-positive.jpg")
    else:
        warnings.append(f"Missing FP10 {rel}")
    return warnings


# Classes 1–4: full definition text in SPARK_TIER_DEFINITIONS (IDENTIFIED_META body unused for 1–4).
SPARK_TIER_DEFINITIONS: dict[int, str] = {
    1: (
        "**Definition.** Brief low-intensity electrical discharge at the pantograph collector and contact wire, "
        "with a small luminous feature at the point of contact.\n\n"
        "**Assignment criteria.**\n"
        "- Visible arc or spark at the collector strip, identified event not a false alarm.\n"
        "- Luminous region confined to a small area at the contact point, point source or short streak.\n"
        "- Discharge does not dominate the collector head or produce wide-area sensor saturation.\n"
        "- Lowest intensity and extent among classes 1 through 3 on the same clip or in comparative review."
    ),
    2: (
        "**Definition.** Clearly visible electrical discharge at the collector and contact wire, larger and "
        "brighter than a normal spark and below an excessive discharge.\n\n"
        "**Assignment criteria.**\n"
        "- Visible arc or spark at the collector strip.\n"
        "- Luminous region plainly discernible against the scene and larger than class 1 on comparable footage.\n"
        "- Collector structure largely recognizable with glare localized to the contact zone.\n"
        "- Intensity and extent above class 1 and below class 3."
    ),
    3: (
        "**Definition.** High-intensity electrical discharge at the collector and contact wire with a large "
        "bright luminous region and substantial glare or bloom at the contact point.\n\n"
        "**Assignment criteria.**\n"
        "- Visible arc or spark at the collector strip.\n"
        "- Luminous region beyond a compact point or streak, materially washing out detail at the contact.\n"
        "- Most severe spark-type appearance among classes 1 through 3 by apparent size and brightness.\n"
        "- Class 4 excluded, no flame-like warm-toned body as for yellow flame."
    ),
    4: (
        "**Definition.** Severe contact discharge as a sustained flame-like luminous event at the collector and "
        "contact wire, distinct from the compact sparks of classes 1 through 3.\n\n"
        "**Assignment criteria.**\n"
        "- Visible discharge at the collector strip.\n"
        "- Broad flame-like luminous body rather than a narrow spark or streak.\n"
        "- Dominant visible colouration warm yellow or orange rather than a small white or blue point source.\n"
        "- Extent and intensity above class 3 with plume-like or flame-like character, not a brief flash alone."
    ),
}

OTHER_IDENTIFIED_DEFINITIONS: dict[int, str] = {
    8: (
        "**Definition.** Verified arc duration on the clip below the long-duration threshold.\n\n"
        "**Assignment criteria.**\n"
        "- Plasma visible with start and end timing from human segment or arc-duration overlay when trusted.\n"
        "- Duration strictly below the long-duration threshold.\n"
        "- Duration is taken from the full clip, not from the peak frame still."
    ),
    9: (
        "**Definition.** Verified arc duration on the clip at or above the long-duration threshold.\n\n"
        "**Assignment criteria.**\n"
        "- Plasma visible with start and end timing from human segment or arc-duration overlay when trusted.\n"
        "- Duration at or above the long-duration threshold.\n"
        "- Duration is taken from the full clip, not from the peak frame still."
    ),
    10: (
        "**Definition.** True arc not meeting classes 1 through 9 after the labeling order.\n\n"
        "**Assignment criteria.**\n"
        "- Plasma visible, not a false-positive.\n"
        "- Spark tiers 1 through 4, equipment 5 through 7, and duration 8 and 9 each applied where relevant and "
        "excluded.\n"
        "- Residual class only when spark type, equipment, and duration rules in this section do not apply; "
        "never used when there is no arc on the clip."
    ),
}

IDENTIFIED_LAYER_BY_CLASS: dict[int, str] = {
    1: "Spark type",
    2: "Spark type",
    3: "Spark type",
    4: "Spark type",
    5: "Overhead-line equipment",
    6: "Overhead-line equipment",
    7: "Overhead-line equipment",
    8: "Arc duration",
    9: "Arc duration",
    10: "Class 10 — arc, other",
}

IDENTIFIED_META: list[tuple[int, str, str]] = [
    (1, "Normal spark", ""),
    (2, "Spark", ""),
    (3, "Excessive spark", ""),
    (4, "Yellow flame", ""),
    (5, "Section insulator", ""),
    (6, "Overlap", ""),
    (7, "Neutral section / phase break", ""),
    (8, "Arc, short duration", ""),
    (9, "Arc, long duration", ""),
    (10, "Arc, other", ""),
]

FP_DEFINITIONS: dict[int, str] = {
    1: (
        "**Definition.** Alarm with no plasma at the collector where the bright region comes from tunnel paint, "
        "signage, or fixed tunnel structure.\n\n"
        "**Assignment criteria.**\n"
        "- No verified arc on the clip under Appendix B.\n"
        "- Visual cause matching Particular Specification Appendix H tunnel paint or label pattern.\n"
        "- Not assigned to identified classes 1 through 10."
    ),
    2: (
        "**Definition.** Alarm with no plasma where the trigger matches ribbed tunnel ceiling or repeating ceiling "
        "pattern.\n\n"
        "**Assignment criteria.**\n"
        "- No verified arc on the clip.\n"
        "- Visual cause matching Appendix H ceiling grid pattern.\n"
        "- Not assigned to identified classes 1 through 10."
    ),
    3: (
        "**Definition.** Alarm with no plasma where the frame is effectively black or the scene has no visible "
        "structure to assess.\n\n"
        "**Assignment criteria.**\n"
        "- No verified arc on the clip.\n"
        "- Visual cause matching Appendix H black or no-scene pattern.\n"
        "- Not assigned to identified classes 1 through 10."
    ),
    4: (
        "**Definition.** Alarm with no plasma where the trigger matches tunnel or wayside lighting bloom.\n\n"
        "**Assignment criteria.**\n"
        "- No verified arc on the clip.\n"
        "- Visual cause matching Appendix H lighting pattern.\n"
        "- Not assigned to identified classes 1 through 10."
    ),
    5: (
        "**Definition.** Alarm with no plasma where the trigger matches a small isolated bright point, for example "
        "a distant light.\n\n"
        "**Assignment criteria.**\n"
        "- No verified arc on the clip.\n"
        "- Visual cause matching Appendix H star or point-source pattern.\n"
        "- Not assigned to identified classes 1 through 10."
    ),
    6: (
        "**Definition.** Alarm with no plasma in open section where cloud or sky texture matches the false trigger.\n\n"
        "**Assignment criteria.**\n"
        "- No verified arc on the clip.\n"
        "- Visual cause matching Appendix H cloud pattern.\n"
        "- Not assigned to identified classes 1 through 10."
    ),
    7: (
        "**Definition.** Alarm with no plasma where open-sky wash-out or sun appears in the field of view.\n\n"
        "**Assignment criteria.**\n"
        "- No verified arc on the clip.\n"
        "- Visual cause matching Appendix H sky pattern.\n"
        "- Not assigned to identified classes 1 through 10."
    ),
    8: (
        "**Definition.** Alarm with no plasma where a building or distant structure appears in the background.\n\n"
        "**Assignment criteria.**\n"
        "- No verified arc on the clip.\n"
        "- Visual cause matching Appendix H building pattern.\n"
        "- Not assigned to identified classes 1 through 10."
    ),
    9: (
        "**Definition.** Alarm with no plasma where specular glare comes from OHL metal, cantilever, or pantograph "
        "hardware, not tunnel lighting alone.\n\n"
        "**Assignment criteria.**\n"
        "- No verified arc on the clip.\n"
        "- Glare from reflection or floodlight bloom, not contact discharge.\n"
        "- Visual pattern not matching FP 1 through 8."
    ),
    10: (
        "**Definition.** Alarm with no plasma not covered by FP 1 through 9.\n\n"
        "**Assignment criteria.**\n"
        "- No verified arc on the clip, human No Arc or equivalent.\n"
        "- OPMS arc alarm with no discharge at the collector on the video.\n"
        "- No other false-positive class among FP 1 through 9 applies."
    ),
}

FP_META: list[tuple[int, str, str, str]] = [
    (1, "Tunnel paint / label", "fp01-tunnel-paint-label.jpg", "Appendix H — MTR reference (red box: false trigger on tunnel paint/structure)."),
    (2, "Ceiling grid", "fp02-ceiling-grid.jpg", "Appendix H — ribbed tunnel ceiling pattern."),
    (3, "Black", "fp03-black.jpg", "Appendix H — low/no visible scene."),
    (4, "Lighting", "fp04-lighting.jpg", "Appendix H — tunnel lighting bloom."),
    (5, "Star", "fp05-star.jpg", "Appendix H — small bright point (e.g. distant light)."),
    (6, "Cloud", "fp06-cloud.jpg", "Appendix H — cloud in open section."),
    (7, "Sky", "fp07-sky.jpg", "Appendix H — sky / sun wash-out."),
    (8, "Building", "fp08-building.jpg", "Appendix H — building in background."),
    (9, "Glare / reflection", "fp09-glare-reflection.jpg", "Kodifly v0 — Appendix H style sun/glare false trigger."),
    (10, "Other false positive", "fp10-other-false-positive.jpg", "Kodifly v0 — human **No Arc**; Appendix B pattern (alarm, no plasma in frame)."),
]

PEAK_EVENTS = {row[1]: row for row in IDENTIFIED_PEAKS}


def sync_equipment_showcase_image() -> None:
    if not EQUIPMENT_SHOWCASE_SRC.is_file():
        return
    dest = OUT_DIR / EQUIPMENT_SHOWCASE_OUT
    im = Image.open(EQUIPMENT_SHOWCASE_SRC).convert("RGB")
    w, h = im.size
    if w != CLIENT_IMG_WIDTH:
        nh = max(1, int(h * CLIENT_IMG_WIDTH / w))
        im = im.resize((CLIENT_IMG_WIDTH, nh), Image.Resampling.LANCZOS)
    im.save(dest, quality=90)


def sync_product_ai_images() -> None:
    PRODUCT_AI_IMG.mkdir(parents=True, exist_ok=True)
    for path in OUT_DIR.glob("*.jpg"):
        shutil.copy2(path, PRODUCT_AI_IMG / path.name)


def write_pm_client_report_md() -> None:
    """ISDS / product-ai PM report layout: true-arc vs false-alarm class definitions."""
    PRODUCT_AI_DIR.mkdir(parents=True, exist_ok=True)
    report_date = "3 December 2026"
    lines = [
        "# AI Model Class definitions",
        "",
        "<!--",
        "**Prepared for:** MTR Corporation Limited",
        "**Project:** Provision of Overhead Line Alarm Classification System and Dashboard (TML & TCL OACS)",
        "**Contract no.:** K4436 / C6067 (Tender Ref. Q115388)",
        "**Contractor:** Kodifly Limited",
        f"**Creation date:** {report_date}",
        "-->",
        "",
        "## Contents",
        "",
        "| Section | Title |",
        "|---|---|",
        "| 1 | Introduction |",
        "| 2 | Alarms with a confirmed arc or spark |",
        "| 2.1 | Ten spark and equipment classes |",
        "| 2.2 | Overhead line equipment categories — section insulator, overlap, neutral section |",
        "| 2.3 | Spark type |",
    ]
    for num, title in SPARK_TIER_TITLES:
        lines.append(f"| 2.3.{num} | {title} |")
    lines.append("| 2.4 | Arc duration |")
    for i, (_num, title, _stem) in enumerate(DURATION_TITLES, start=1):
        lines.append(f"| 2.4.{i} | {title} |")
    lines.append("| 2.4.3 | Arc, other |")
    lines.append("| 3 | False alarms (no arc on the clip) |")
    for num, title, _img, _just in FP_META:
        lines.append(f"| 3.{num} | {title} |")
    lines += [
        "",
        "## 1. Introduction",
        "",
        "This document defines AI model classes for pantograph arcing alarm video from the "
        "OHL-Pantograph Monitoring System (OPMS) under the Overhead Line Alarm Classification System "
        "(OACS). **Section 2** is for clips where an arc or spark is visible. **Section 3** is for clips "
        "where no arc or spark is visible on the video.",
        "",
        ":::page-break:::",
        "",
        "## 2. Alarms with a confirmed arc or spark",
        "",
        "This section outlines the ten spark and equipment classes, how those classes layer onto a single "
        "alarm record, and the detection definition for each class.",
        "",
        "### 2.1 Ten spark and equipment classes",
        "",
        "| Class | Name | Recorded as |",
        "|---|---|---|",
    ]
    for num, title, _body in IDENTIFIED_META:
        layer = IDENTIFIED_LAYER_BY_CLASS[num]
        lines.append(f"| {num} | {title} | {layer} |")
    lines += [
        "",
        "Each alarm record combines these fields: one spark type (classes 1–4), one duration band "
        "(classes 8–9), and equipment categories **section insulator**, **overlap**, and **neutral "
        "section** (classes 5–7) when the equipment detector, clip context classifier, landmarks, or "
        "the mapping table apply. Class 10 applies only when classes 1–9 do not fit after review.",
        "",
        ":::page-break:::",
        "",
        "### 2.2 Overhead line equipment categories — section insulator, overlap, neutral section",
        "",
        "Classes **5–7**. The equipment detector labels **section insulator** and **neutral "
        "section** boxes on the alarm video; the clip context classifier labels **overlap**. "
        "Landmarks and the mapping table may also apply. More than one category may appear on a clip.",
        "",
    ]
    if (OUT_DIR / EQUIPMENT_SHOWCASE_OUT).is_file():
        lines += [
            f"![Overhead-line equipment detection](images/{EQUIPMENT_SHOWCASE_OUT})",
            "",
            "**Fig:** Equipment detector output on an alarm frame showing **section insulator** and "
            "**neutral section** bounding boxes on the overhead line.",
            "",
        ]
    for title, body in EQUIPMENT_TYPE_BLOCKS:
        lines += [f"#### {title}", "", body, ""]
    lines += [
        ":::page-break:::",
        "",
        "### 2.3 Spark type",
        "",
        "Classes **1–4**. One spark type per alarm.",
        "",
    ]
    for num, title in SPARK_TIER_TITLES:
        fname, eid, _view, _note, _seg_idx = IDENTIFIED_PEAKS[num - 1]
        img_name = identified_dest_name(fname, eid)
        if num > 1:
            lines += [":::page-break:::", ""]
        lines += [
            f"#### 2.3.{num} {title}",
            "",
            SPARK_TIER_DEFINITIONS[num],
            "",
            f"![{title}](images/{img_name})",
            "",
            identified_image_description(num),
            "",
        ]
    lines += [
        ":::page-break:::",
        "",
        "### 2.4 Arc duration",
        "",
        "Classes **8–9**. Record arc start, end, and duration in milliseconds on the full clip. Classify "
        "**short** or **long** using the agreed duration threshold.",
        "",
    ]
    for i, (num, title, _stem) in enumerate(DURATION_TITLES):
        fname, eid, _view, _note, _seg_idx = IDENTIFIED_PEAKS[num - 1]
        img_name = identified_dest_name(fname, eid)
        if i > 0:
            lines += [":::page-break:::", "", ":::figure-page:::", ""]
        lines += [
            f"#### 2.4.{i + 1} {title}",
            "",
            OTHER_IDENTIFIED_DEFINITIONS[num],
            "",
            f"![{title}](images/{img_name})",
            "",
            identified_image_description(num),
            "",
        ]
        if i > 0:
            lines += [":::end-figure-page:::", ""]
    num = 10
    title = IDENTIFIED_META[9][1]
    fname, eid, _view, _note, _seg_idx = IDENTIFIED_PEAKS[num - 1]
    img_name = identified_dest_name(fname, eid)
    lines += [
        ":::page-break:::",
        "",
        ":::figure-page:::",
        "",
        f"#### 2.4.3 {title}",
        "",
        OTHER_IDENTIFIED_DEFINITIONS[num],
        "",
        f"![{title}](images/{img_name})",
        "",
        identified_image_description(num),
        "",
        ":::end-figure-page:::",
        "",
        ":::page-break:::",
        "",
        "## 3. False alarms (no arc on the clip)",
        "",
        "This section outlines the ten false-alarm classes and the detection definition for each class, "
        "for clips where no arc or spark appears at the pantograph collector.",
        "",
    ]
    for num, title, img, _just in FP_META:
        if num > 1:
            lines += [":::page-break:::", "", ":::figure-page:::", ""]
        lines += [
            f"### 3.{num} {title}",
            "",
            FP_DEFINITIONS[num],
            "",
            f"![{title}](images/{img})",
            "",
            false_positive_image_description(num),
            "",
        ]
        if num > 1:
            lines += [":::end-figure-page:::", ""]
    PRODUCT_AI_MD.write_text("\n".join(lines), encoding="utf-8")


def render_pm_client_report_pdf() -> None:
    if not PRODUCT_AI_PDF_SCRIPT.is_file():
        return
    PRODUCT_AI_PDF.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [sys.executable, str(PRODUCT_AI_PDF_SCRIPT), str(PRODUCT_AI_MD)],
        check=False,
    )


def sync_repo_client_deliverables() -> None:
    """Copy Product-AI MD/PDF into repo so workspace-relative links open in the editor."""
    REPO_CLIENT_DIR.mkdir(parents=True, exist_ok=True)
    if PRODUCT_AI_MD.is_file():
        shutil.copy2(PRODUCT_AI_MD, REPO_CLIENT_MD)
    if PRODUCT_AI_PDF.is_file():
        shutil.copy2(PRODUCT_AI_PDF, REPO_CLIENT_PDF)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for legacy in LEGACY_IDENTIFIED_IMAGES:
        (OUT_DIR / legacy).unlink(missing_ok=True)
    current_identified = {identified_dest_name(p[0], p[1]) for p in IDENTIFIED_PEAKS}
    for stale in OUT_DIR.glob("*-e*.jpg"):
        if stale.name not in current_identified and is_identified_pack_image(stale.name):
            stale.unlink(missing_ok=True)
    events = load_events()
    segments = load_segments()
    w = build_identified(events, segments) + build_fp()
    for img in OUT_DIR.glob("*.jpg"):
        if is_identified_pack_image(img.name):
            continue
        normalize_client_image(img)
    sync_equipment_showcase_image()
    sync_product_ai_images()
    write_pm_client_report_md()
    render_pm_client_report_pdf()
    sync_repo_client_deliverables()
    if PRODUCT_AI_MD.is_file():
        print(f"Wrote {PRODUCT_AI_MD}")
    if PRODUCT_AI_PDF.is_file():
        print(f"Wrote {PRODUCT_AI_PDF}")
    if REPO_CLIENT_PDF.is_file():
        print(f"Wrote {REPO_CLIENT_PDF}")
    for x in w:
        print("WARN:", x)


if __name__ == "__main__":
    main()