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
EQUIPMENT_SHOWCASE_SRC = REPO / "docs" / "ai" / "taxonomy" / "images" / "source" / "equipment-showcase-source.png"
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

# OACS v0 defaults (configurable in MMI per PS §3.3.19.5.5.5)
ARC_SHORT_LONG_THRESHOLD_MS = 150
ARC_SEGMENT_MERGE_GAP_MS = 250
ARC_TIMELINE_SCORE_THRESHOLD = 0.45

MTR_EMAIL_FIGURES = (
    REPO / "docs/meetings/external/2026-12-15-catchup/mtr-email-figures"
)
MTR_ORCR_OVERLAP_EMAIL_SRC = (
    MTR_EMAIL_FIGURES / "MTR-EMAIL-2b-ORCR-NS-id_493317-from-David-Kan-email.jpg"
)
MTR_OCS_NEUTRAL_EMAIL_SRC = (
    MTR_EMAIL_FIGURES / "MTR-EMAIL-2a-OCS-NS-id_521236-from-David-Kan-email.jpg"
)
MTR_OCS_NEUTRAL_OPMS_SRC = (
    MTR_EMAIL_FIGURES / "SOURCE-OPMS-521236_left_frame46.jpg"
)
MTR_OCS_NEUTRAL_IMG = "mtr-ocs-neutral-section-e521236.jpg"
# Second sample frame from e493317.mp4 (was f15, f35, f55, f75, f95 — keep f35 only)
MTR_ORCR_PHASE_BREAK_FRAME = 35
MTR_ORCR_PHASE_BREAK_IMG = "mtr-orcr-phase-break-e493317-f035.jpg"

# §2.5 appearance examples (OPMS OSD speed on frame; curated from SI training exports)
# §2.6 overlap — OCS + ORCR examples (Label Studio export + MTR email id_493317)
OVERLAP_EXAMPLES: list[tuple[Path, str, str]] = [
    (
        REPO / "data/training/overlap/images/train/478453_f00144.jpg",
        "overlap-ocs-standard-e478453.jpg",
        "OCS standard overlap — Label Studio verified frame, OPMS clip **e478453** (~51 km/h): "
        "**four catenary wires** (two contact + two messenger) crossing at the junction.",
    ),
]
# ORCR composite copied in sync_overlap_example_images()
OVERLAP_ORCR_IMG = "overlap-orcr-e493317.jpg"

SECTION_INSULATOR_EXAMPLES: list[tuple[Path, str, str]] = [
    (
        REPO / "data/training/section_insulator/images/train/487521_f00079.jpg",
        "section-insulator-low-speed-e487521.jpg",
        "Low speed (~46 km/h, OPMS clip 487521): gate-like insulator and wire break readable.",
    ),
    (
        REPO / "data/training/section_insulator/images/train/483322_f00049.jpg",
        "section-insulator-high-speed-e483322.jpg",
        "Higher speed (~64 km/h, OPMS clip 483322): motion blur — twin horizontal strokes, one assembly.",
    ),
]


def equipment_system_context_lines() -> list[str]:
    """OCS vs ORCR context for overlap and neutral (§2.6–2.7); not used for section insulator (§2.5)."""
    return [
        "Classes **6–7** use the same names on catenary and rigid-rail lines; use the mapping table "
        "**system** column when the view is ambiguous.\n",
        "- **Overhead Catenary System (OCS)** — tensioned contact wire.\n",
        "- **Overhead Rigid Conductor Rail (ORCR)** — solid rigid aluminium profile (grooved contact "
        "surface); no catenary wire mesh or crisscross.",
        "",
    ]


def identified_class_body(class_num: int) -> list[str]:
    """Markdown body (no heading) for identified class 1–10."""
    fname, eid, _view, _note, _seg_idx = IDENTIFIED_PEAKS[class_num - 1]
    img_name = identified_dest_name(fname, eid)

    if class_num in SPARK_TIER_DEFINITIONS:
        lines = [SPARK_TIER_DEFINITIONS[class_num], ""]
        if class_num == 1:
            lines = [
                "Assign **exactly one** of classes **1–4** per alarm. Tiers 1–3 are ordered by **relative "
                "size and brightness on the same clip** (RoI severity on the arc region after detection at "
                f"score ≥ {ARC_TIMELINE_SCORE_THRESHOLD:g}); tier 4 is flame-like discharge.",
                "",
                *lines,
            ]
        lines += [
            f"![{IDENTIFIED_META[class_num - 1][1]}](images/{img_name})",
            "",
            identified_image_description(class_num),
            "",
        ]
        return lines

    if class_num == 5:
        block = [
            "Class **5** records **one** section insulator on the **contact wire** the pantograph touches. "
            "MTR does **not** require a separate class per traction system (catenary vs rigid rail).",
            "",
            "**Definition.** A section insulator is an **insulated junction** on the contact wire where two "
            "electrically separated wire lengths meet. The pantograph stays on the wire as it crosses. In "
            "OPMS roof-camera views the assembly often looks like a **short bridge across the wire**: two "
            "parallel horizontal connectors or bars (a “gate”) over the contact line.",
            "",
            "**How it looks in OPMS footage.**",
            "- **Low speed / sharp frames:** the insulator body and connectors are readable; the wire break "
            "and hardware edges are distinct.",
            "- **High speed / motion blur:** the same assembly smears into **two blurred horizontal strokes** "
            "(twin lines) on the wire. Label **class 5** when the clip shows **one** insulator location, even "
            "if detail is lost to blur.",
            "",
            "**Assignment criteria.**",
            "- Record class 5 when **one** section-insulator assembly appears during the arc, or the mapping "
            "table places the train at a **single** section insulator.",
            "- **Two** insulator assemblies **in sequence** along the clip are class **7** (neutral section / "
            "phase break rules), not class 5.",
            "- Arc at insulator hardware: record class 5 for equipment; classes 1–4 for spark severity.",
            "",
        ]
        for _src, out_name, caption in SECTION_INSULATOR_EXAMPLES:
            block += [
                f"![Section insulator example](images/{out_name})",
                "",
                f"**Fig:** {caption}",
                "",
            ]
        return block

    if class_num == 6:
        block = [
            *equipment_system_context_lines(),
            "**Definition.** Zone where the pantograph transfers from one fed contact-wire run to the next on "
            "the same route.",
            "",
            "**OCS — standard overlap.** On catenary, the junction shows **four wires** (outgoing and incoming "
            "contact and messenger pairs) crossing or diverging — **not** a single side-by-side pair and "
            "**not** ORCR rigid segments.",
            "",
            "**ORCR — overlap.** **Solid staggered aluminium segments** under the collector (no catenary "
            "crisscross); often **two rigid elements** visible; position along the clip steps **left then "
            "right once** — not the **left–right–left–right–left** sequence of class **7**.",
            "",
            "**Assignment criteria.**",
            "- Record when mapping or review places the train in an overlap on OCS or ORCR.",
            "- On ORCR, do **not** use class 6 when the pattern over the clip is **left–right–left–right–left** "
            "(class **7** phase break).",
            "",
        ]
        for _src, out_name, caption in OVERLAP_EXAMPLES:
            block += [
                f"![OCS overlap](images/{out_name})",
                "",
                f"**Fig:** {caption}",
                "",
            ]
        block += [
            f"![ORCR overlap](images/{OVERLAP_ORCR_IMG})",
            "",
            "**Fig:** ORCR overlap — MTR bi-weekly email sample **id_493317** (IR still + staggered rigid-"
            "segment schematic). Not a section insulator and not the catenary four-wire junction.",
            "",
        ]
        return block

    if class_num == 7:
        lines = [
            "**Definition.** Unpowered or phase-change zone on the contact wire. Class 7 covers **OCS neutral "
            "section** and **ORCR phase break**; rules differ by system.",
            "",
            "**OCS — neutral section.** MTR defines this as **two consecutive section insulators (SIs)** — "
            "two **long insulator bodies next to each other** on the contact wire, not a single gate-like "
            "SI (class **5**).",
            "",
            "**Assignment criteria (OCS).**",
            "- Record class **7** when two SIs appear **in sequence** along the clip, or mapping places "
            "the train in an OCS neutral section.",
            "- One SI alone → class **5**, even if a detector fires “neutral section” on a single frame.",
            "",
            f"![OCS neutral section](images/{MTR_OCS_NEUTRAL_IMG})",
            "",
            "**Fig:** OCS neutral section — MTR bi-weekly email **id_521236** (reference diagram + OPMS "
            "sample with **two SIs** highlighted).",
            "",
            "**ORCR — phase break.** Phase or neutral transition on **Overhead Rigid Conductor Rail (ORCR)**. "
            "ORCR is a **rigid, solid aluminium conductor profile** — a continuous structural rail with the "
            "contact surface in a **grooved underside** — **not** a tensioned catenary with messenger, "
            "auxiliary, or **crisscrossing** wires. OPMS views show **staggered rigid segments**, "
            "insulators, and guidewheels. The temporal cue is contact/busbar position alternating "
            "**left–right–left–right–left** along the clip — use **multiple frames**, not the class **6** "
            "overlap still (id_493317 email crop).",
            "",
            "**Assignment criteria (ORCR).**",
            "- Record when positions alternate **left–right–left–right–left** along the clip, or mapping "
            "indicates phase break on ORCR.",
            "- Pattern **left–right** only → class **6** (overlap), not class 7.",
            "",
            f"![ORCR phase break sample](images/{MTR_ORCR_PHASE_BREAK_IMG})",
            "",
            "**Fig:** OPMS clip **e493317** — second sampled roof-camera frame (ORCR line; review with "
            "multi-frame L–R–L–R–L rule above).",
            "",
        ]
        return lines

    if class_num in (8, 9):
        lines = []
        if class_num == 8:
            lines += [
                "Assign **at most one** of classes **8** and **9** per alarm. Measure duration on the **full "
                "clip** with the arc timeline model (arc score ≥ "
                f"{ARC_TIMELINE_SCORE_THRESHOLD:g}; merge gaps ≤ {ARC_SEGMENT_MERGE_GAP_MS} ms). "
                f"Short vs long uses a **{ARC_SHORT_LONG_THRESHOLD_MS} ms** threshold. Pantograph Monitoring "
                "System duration on the overlay is used when the reviewer accepts it.",
                "",
            ]
        lines += [
            OTHER_IDENTIFIED_DEFINITIONS[class_num],
            "",
            f"![{IDENTIFIED_META[class_num - 1][1]}](images/{img_name})",
            "",
            identified_image_description(class_num),
            "",
        ]
        return lines

    if class_num == 10:
        return [
            OTHER_IDENTIFIED_DEFINITIONS[10],
            "",
            f"![Arc, other](images/{img_name})",
            "",
            identified_image_description(10),
            "",
        ]

    return []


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
    (
        "06-overlap.jpg",
        "478453",
        "right",
        "Label Studio overlap — four-wire OCS junction (not e501481 parallel pair)",
        0,
    ),
    ("07-phase-break.jpg", "521236", "left", "OCS neutral section — MTR id_521236 (not single SI)", 0),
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
    ("501364", "right"): 1762,
    ("522031", "left"): 2941,
    ("521236", "left"): 2173,
}

# Verified LS export frames (no arc catalogue / peak ffmpeg)
IDENTIFIED_LABELLED_FRAME: dict[str, Path] = {
    "06-overlap.jpg": OVERLAP_EXAMPLES[0][0],
    "07-phase-break.jpg": MTR_OCS_NEUTRAL_OPMS_SRC,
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
    5: "Single section insulator on the contact wire (class 5; clip e522031).",
    6: "OCS standard overlap — four-wire junction (Label Studio clip e478453).",
    7: "Neutral section or phase break on the contact wire (class 7; events 521236 / 493317).",
    8: f"Brief arc at the collector ({ARC_SHORT_LONG_THRESHOLD_MS} ms threshold; example segment 60 ms, clip e501388).",
    9: f"Sustained arc at the collector ({ARC_SHORT_LONG_THRESHOLD_MS} ms threshold; example segment 234 ms, clip e501364).",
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
        labelled = IDENTIFIED_LABELLED_FRAME.get(fname)
        if labelled is not None:
            if not labelled.is_file():
                warnings.append(f"Missing labelled frame {labelled}")
            else:
                shutil.copy2(labelled, dest)
                normalize_client_image(dest)
            continue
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
        f"**Definition.** Verified arc duration **strictly below {ARC_SHORT_LONG_THRESHOLD_MS} ms** on the clip.\n\n"
        "**Assignment criteria.**\n"
        "- Start and end from the **arc timeline model** on the full clip (per-frame arc score ≥ "
        f"{ARC_TIMELINE_SCORE_THRESHOLD:g}, consecutive runs merged across gaps ≤ "
        f"{ARC_SEGMENT_MERGE_GAP_MS} ms).\n"
        "- If a human segment or Pantograph Monitoring System arc duration is accepted in verification, "
        f"use that duration for the band; otherwise use the arc timeline.\n"
        "- Multiple flashes at the same location with gaps ≤ "
        f"{ARC_SEGMENT_MERGE_GAP_MS} ms count as **one** arc segment."
    ),
    9: (
        f"**Definition.** Verified arc duration **at or above {ARC_SHORT_LONG_THRESHOLD_MS} ms** on the clip.\n\n"
        "**Assignment criteria.**\n"
        "- Same timing sources and merge rules as class 8.\n"
        "- Duration is taken from the full clip, not from the peak frame still."
    ),
    10: (
        "**Definition.** True arc not meeting classes 1 through 9 after the labeling order.\n\n"
        "**Assignment criteria.**\n"
        "- Plasma visible, not a false-positive.\n"
        "- Spark tiers 1 through 4, equipment 5 through 7, and duration 8 and 9 each applied where relevant and "
        "excluded.\n"
        "- **Do not** use class 10 for arcs at a **section insulator** when class 5 equipment context applies.\n"
        "- Residual class only when spark type, equipment, and duration rules in this section do not apply; "
        "never used when there is no arc on the clip."
    ),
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
        "**Definition.** Alarm with no plasma where the trigger matches a small isolated bright point.\n\n"
        "**Assignment criteria.**\n"
        "- No verified arc at the pantograph–contact-wire contact point.\n"
        "- Visual cause matching Appendix H star or point-source pattern.\n"
        "- A **moving wayside spotlight** is usually **Lighting** or **Glare / reflection**, not star.\n"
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


def sync_mtr_reference_frames() -> None:
    """MTR bi-weekly samples id_521236 (OCS neutral) and id_493317 (ORCR phase break)."""
    test = REPO / "data" / "test_data"
    orcr = test / "493317.mp4"
    ocs_out = OUT_DIR / MTR_OCS_NEUTRAL_IMG
    if MTR_OCS_NEUTRAL_EMAIL_SRC.is_file():
        shutil.copy2(MTR_OCS_NEUTRAL_EMAIL_SRC, ocs_out)
        normalize_client_image(ocs_out)
    for stale in (
        "mtr-orcr-phase-break-e493317-f015.jpg",
        "mtr-orcr-phase-break-e493317-f055.jpg",
        "mtr-orcr-phase-break-e493317-f075.jpg",
        "mtr-orcr-phase-break-e493317-f095.jpg",
    ):
        (OUT_DIR / stale).unlink(missing_ok=True)
    if orcr.is_file():
        dest = OUT_DIR / MTR_ORCR_PHASE_BREAK_IMG
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(orcr),
                "-vf",
                f"select=eq(n\\,{MTR_ORCR_PHASE_BREAK_FRAME})",
                "-vframes",
                "1",
                str(dest),
            ],
            check=False,
            capture_output=True,
        )
        if dest.is_file():
            normalize_client_image(dest)


def sync_section_insulator_example_images() -> list[str]:
    """Copy labelled SI training frames for §2.5 low- vs high-speed appearance."""
    warnings: list[str] = []
    for src, out_name, _caption in SECTION_INSULATOR_EXAMPLES:
        dest = OUT_DIR / out_name
        if not src.is_file():
            warnings.append(f"Missing section insulator example {src}")
            continue
        shutil.copy2(src, dest)
        normalize_client_image(dest)
    return warnings


def sync_overlap_example_images() -> list[str]:
    """OCS (Label Studio) + ORCR (MTR email) overlap stills for §2.6."""
    warnings: list[str] = []
    for src, out_name, _caption in OVERLAP_EXAMPLES:
        dest = OUT_DIR / out_name
        if not src.is_file():
            warnings.append(f"Missing OCS overlap example {src}")
            continue
        shutil.copy2(src, dest)
        normalize_client_image(dest)
    dest = OUT_DIR / OVERLAP_ORCR_IMG
    if not MTR_ORCR_OVERLAP_EMAIL_SRC.is_file():
        warnings.append(f"Missing ORCR overlap email figure {MTR_ORCR_OVERLAP_EMAIL_SRC}")
    else:
        shutil.copy2(MTR_ORCR_OVERLAP_EMAIL_SRC, dest)
        normalize_client_image(dest)
    return warnings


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
    ]
    for num, title, _body in IDENTIFIED_META:
        lines.append(f"| 2.{num} | {title} |")
    lines.append("| 3 | False alarms (no arc on the clip) |")
    for num, title, _img, _just in FP_META:
        lines.append(f"| 3.{num} | {title} |")
    lines += [
        "",
        "## 1. Introduction",
        "",
        "This document defines AI model classes for pantograph arcing alarm video from the "
        "OHL-Pantograph Monitoring System (OPMS) under the Overhead Line Alarm Classification System "
        "(OACS). **Section 2** lists ten **identified** classes (2.1–2.10) for clips where an arc or spark "
        "is visible. **Section 3** lists ten **false-alarm** classes (3.1–3.10) where no arc or spark "
        "appears at the collector.",
        "",
        "One alarm record layers fields from section 2: **one** spark type (2.1–2.4), **optional** "
        "equipment (2.5–2.7 when context applies), **one** duration band (2.8 or 2.9), and **2.10** only if "
        "1–9 do not fit after review.",
        "",
        ":::page-break:::",
        "",
        "## 2. Alarms with a confirmed arc or spark",
        "",
        "Each subsection below is one identified class. Class numbers match the contract list (1–10) and "
        "section numbers (2.1–2.10).",
        "",
    ]
    for num, title, _body in IDENTIFIED_META:
        wrap = False
        if num > 1:
            wrap = num in (9, 10)
            if wrap:
                lines += [":::page-break:::", "", ":::figure-page:::", ""]
            else:
                lines += [":::page-break:::", ""]
        lines += [
            f"### 2.{num} {title}",
            "",
            *identified_class_body(num),
        ]
        if wrap:
            lines += [":::end-figure-page:::", ""]
    lines += [
        ":::page-break:::",
        "",
        "## 3. False alarms (no arc on the clip)",
        "",
        "Each subsection is one false-alarm class (3.1–3.10) for OPMS alarms with no plasma at the "
        "pantograph–contact-wire contact point.",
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
    sync_mtr_reference_frames()
    w += sync_section_insulator_example_images() + sync_overlap_example_images()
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