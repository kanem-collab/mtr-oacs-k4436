#!/usr/bin/env python3
"""Run MiniCPM-V on an OPMS clip to check whether it can detect electric arcing.

This is an *evaluation* tool, not part of the demo's ground-truth pipeline.
It samples frames from a clip (default: a `*_right.mp4`) and asks the VLM a
focused question about whether a genuine pantograph/catenary electric arc is
visible and roughly when it happens.

Usage:
    python scripts/arc_vlm.py path/to/489952_right.mp4
    python scripts/arc_vlm.py clip.mp4 --max-frames 96 --detail fine
    python scripts/arc_vlm.py clip.mp4 --model openbmb/MiniCPM-V-4.6

Notes:
    * Needs the isolated env created by scripts/setup_arc_vlm.sh
      (transformers>=5.7.0, torch, torchvision, av).
    * Video is decoded with PyAV to avoid torchcodec/CUDA mismatches.
"""

from __future__ import annotations

import argparse
import re
import sys
import time
from pathlib import Path

DEFAULT_MODEL = "openbmb/MiniCPM-V-4.6"
MODEL_VERSION = "minicpm-v-4.6-arc-v2"

# Max frames sent to the model. Candidate-aware sampling keeps memory bounded
# while still including one-frame brightness/transient peaks and neighbors.
MAX_FRAMES = 72

# Domain-specific prompt. Arcing on MTR overhead lines = a brief, very bright
# spark/flash at the contact point between the pantograph and the contact wire,
# distinct from steady headlights, reflections, or sensor noise.
ARC_PROMPT = (
    "Inspect the pantograph-to-wire contact point (upper-left) in each labeled frame.\n\n"
    "An electric arc = a sudden tiny near-white blowout at that contact point for "
    "1–2 frames only, clearly brighter than the frames immediately before and after "
    "at the same spot.\n\n"
    "Glare along the wire, gradual lighting changes, steady visibility of the "
    "pantograph, or uniform scene brightening are NOT arcs.\n\n"
    "CRITICAL: Lines 1 and 4 MUST agree.\n"
    "- If no contact-point blowout exists → write ARC: No and say so in EVIDENCE.\n"
    "- If a blowout exists → write ARC: Yes, name the [t=Xs] frame in WHEN, and "
    "describe that blowout in EVIDENCE.\n"
    "- Never write ARC: Yes while EVIDENCE says there is no blowout.\n\n"
    "Reply with exactly four lines:\n"
    "1. ARC: Yes or No\n"
    "2. CONFIDENCE: <0-100>\n"
    "3. WHEN: <one or two [t=Xs] labels, or N/A>\n"
    "4. EVIDENCE: <one sentence; must match line 1>"
)

# v2 prompt: rely on visual comparison, not pixel statistics. Brightness hints in
# the intro are advisory only — persistent wire glints and scene glare can spike
# hot-pixel counts without being a true arc.
ARC_PROMPT_V2 = (
    "You are reviewing trackside pantograph footage for a genuine electric arc.\n\n"
    "Look ONLY at the pantograph-to-wire contact point (upper-left of each frame).\n"
    "A true arc is a sudden, localized electrical discharge at that exact spot — "
    "a tiny near-white flash lasting 1–2 frames, clearly different from the "
    "frames immediately before and after at the same pixel location.\n\n"
    "These are NOT arcs (answer No even if the scene gets brighter overall):\n"
    "- steady glints or reflections along the wire or insulators\n"
    "- headlights, tunnel lighting, or gradual exposure changes\n"
    "- the pantograph silhouette staying visible with no discrete discharge\n"
    "- broad glare that is not a pinpoint blowout at the contact point\n\n"
    "Compare neighboring frames at the contact point. A single isolated flash = arc.\n"
    "Ignore any brightness statistics in the intro — use your eyes.\n\n"
    "CRITICAL: Lines 1 and 4 MUST agree.\n"
    "- No contact-point flash → ARC: No\n"
    "- Contact-point flash → ARC: Yes, cite [t=Xs] in WHEN\n\n"
    "Reply with exactly four lines:\n"
    "1. ARC: Yes or No\n"
    "2. CONFIDENCE: <0-100>\n"
    "3. WHEN: <one or two [t=Xs] labels, or N/A>\n"
    "4. EVIDENCE: <one sentence; must match line 1>"
)


def contact_hot_pct(frame) -> float:
    """Fraction of near-white pixels in the upper-left contact region (%)."""
    import numpy as np

    h, w = frame.shape[:2]
    roi = frame[: int(h * 0.55), : int(w * 0.55)]
    lum = 0.299 * roi[:, :, 0] + 0.587 * roi[:, :, 1] + 0.114 * roi[:, :, 2]
    return float((lum > 240).mean() * 100)


def reconcile_arc_label(output_text: str, spikes: list[tuple[float, float]] | None = None) -> str:
    """Fix contradictions between ARC: and EVIDENCE: lines in the model reply."""
    lower = output_text.lower()
    says_yes = bool(re.search(r"1\.\s*arc:\s*yes\b", lower))
    says_no = bool(re.search(r"1\.\s*arc:\s*no\b", lower))
    neg_evidence = any(
        p in lower
        for p in (
            "no frame shows",
            "no true arc",
            "no electric arc",
            "no unmistakable",
            "indicating no",
            "indicating no true arc",
            "without a contact-point blowout",
            "no contact-point blowout",
            "no contact blowout",
            "does not show",
            "do not show",
        )
    )
    pos_evidence = any(
        p in lower
        for p in (
            "shows a contact-point blowout",
            "shows a contact blowout",
            "shows a white blowout",
            "shows an intense white",
            "shows a sharp spark",
            "visible contact-point blowout",
            "visible white blowout",
            "electrical discharge at the contact",
            "blown-out near-white",
        )
    )
    if says_yes and neg_evidence and not pos_evidence:
        output_text = re.sub(
            r"(1\.\s*ARC:\s*)Yes\b",
            r"\1No",
            output_text,
            count=1,
            flags=re.IGNORECASE,
        )
        output_text = re.sub(
            r"3\.\s*WHEN:.*",
            "3. WHEN: N/A",
            output_text,
            count=1,
            flags=re.IGNORECASE,
        )
    elif says_no and pos_evidence and not neg_evidence:
        output_text = re.sub(
            r"(1\.\s*ARC:\s*)No\b",
            r"\1Yes",
            output_text,
            count=1,
            flags=re.IGNORECASE,
        )
    return output_text


def frame_sample_count(total_frames: int, max_frames: int = MAX_FRAMES) -> int:
    """Use every frame on short clips; cap long clips at max_frames."""
    if total_frames <= 0:
        return 0
    return min(total_frames, max_frames)


def select_candidate_indices(total: int, hot_scores: list[float], max_frames: int) -> list[int]:
    """Select bounded frames while preserving one-frame bright candidates."""
    if total <= max_frames:
        return list(range(total))

    import numpy as np

    selected: set[int] = set(np.linspace(0, total - 1, max(1, max_frames // 2), dtype=int))
    top_n = min(12, total)
    for idx in sorted(range(total), key=lambda i: hot_scores[i], reverse=True)[:top_n]:
        for j in (idx - 1, idx, idx + 1):
            if 0 <= j < total:
                selected.add(j)

    if len(selected) > max_frames:
        ranked = sorted(selected, key=lambda i: (hot_scores[i], -abs(i - total / 2)), reverse=True)
        selected = set(ranked[:max_frames])

    return sorted(selected)


def brightness_isolation_signal(video_path: Path) -> dict:
    """Return the eval-derived brightness/isolation signal for one clip.

    This is not a standalone classifier. It is a calibration signal for VLM
    positives: the hard-case eval showed that an isolated peak is useful for
    spotting strong positives, while non-isolated peaks should be reviewed.
    """
    import numpy as np
    from transformers.video_utils import load_video

    playable = resolve_playable_video(video_path)
    frames, md = load_video(str(playable.resolve()))
    total = int(frames.shape[0])
    hot_scores = [
        contact_hot_pct(np.asarray(frames[i]).astype("uint8"))
        for i in range(total)
    ]
    if not hot_scores:
        return {
            "peak_time": None,
            "peak_hot_pct": 0.0,
            "neighbor_hot_pct": 0.0,
            "isolation_ratio": 0.0,
            "strong_isolated_peak": False,
        }

    peak_idx = max(range(total), key=lambda i: hot_scores[i])
    peak = hot_scores[peak_idx]
    neighbor = max(
        hot_scores[peak_idx - 1] if peak_idx > 0 else 0.0,
        hot_scores[peak_idx + 1] if peak_idx + 1 < total else 0.0,
    )
    isolation_ratio = peak / (neighbor + 1e-6)
    return {
        "peak_time": round(float(peak_idx) / md.fps, 2),
        "peak_hot_pct": round(peak, 6),
        "neighbor_hot_pct": round(neighbor, 6),
        "isolation_ratio": round(isolation_ratio, 3),
        "strong_isolated_peak": peak >= 0.1 and isolation_ratio >= 5.0,
    }


def resolve_playable_video(video_path: Path) -> Path:
    """Prefer the primary clip; fall back to a .browser.mp4 remux when decode fails."""
    candidates = [video_path]
    if video_path.suffix == ".mp4":
        browser = video_path.with_name(f"{video_path.stem}.browser.mp4")
        if browser != video_path:
            candidates.append(browser)
    from transformers.video_utils import load_video

    for candidate in candidates:
        if not candidate.exists():
            continue
        try:
            frames, _md = load_video(str(candidate.resolve()))
            if int(frames.shape[0]) > 0:
                return candidate
        except Exception:
            continue
    return video_path


def merge_side_predictions(
    sides: dict[str, dict],
    *,
    model_version: str = MODEL_VERSION,
    analyzed_at: str | None = None,
) -> dict:
    """Merge per-camera arc predictions using the calibrated event-level rule."""
    from datetime import datetime, timezone

    if not sides:
        return {
            "arc": None,
            "label": "Not analyzed",
            "confidence": None,
            "when": None,
            "evidence": None,
            "model_version": model_version,
            "analyzed_at": analyzed_at,
            "sides": {},
        }

    has_calibration_metadata = any(s.get("review") or s.get("signal") for s in sides.values())
    actionable_sides = [
        s
        for s in sides.values()
        if s.get("arc") is True
        and (
            s.get("review") == "strong_positive"
            or (s.get("signal") or {}).get("strong_isolated_peak") is True
        )
    ]
    any_arc = bool(actionable_sides) if has_calibration_metadata else any(s.get("arc") for s in sides.values())
    any_false = any(s.get("arc") is False for s in sides.values())
    only_weak_arc = (
        has_calibration_metadata
        and not any_arc
        and any(s.get("arc") is True for s in sides.values())
    )
    arc: bool | None
    if any_arc:
        arc = True
    elif only_weak_arc or any_false:
        arc = False
    else:
        arc = None

    conf_source = actionable_sides if arc is True and has_calibration_metadata else sides.values()
    confs = [s["confidence"] for s in conf_source if isinstance(s.get("confidence"), int)]
    if arc is True and confs:
        confidence = max(confs)
    elif confs:
        confidence = min(confs)
    else:
        confidence = None

    when_parts = []
    evidence_parts = []
    for side in ("left", "right"):
        if side not in sides:
            continue
        s = sides[side]
        if s.get("when"):
            when_parts.append(f"{side} {s['when']}")
        if s.get("evidence"):
            evidence_parts.append(f"{side}: {s['evidence']}")

    display_sides = {}
    for side, value in sides.items():
        if (
            has_calibration_metadata
            and value.get("arc") is True
            and value not in actionable_sides
        ):
            display_sides[side] = {**value, "arc": False}
        else:
            display_sides[side] = value

    return {
        "arc": arc,
        "label": "Arc" if arc else ("No Arc" if arc is False else "Not analyzed"),
        "confidence": (confidence / 100.0) if isinstance(confidence, int) else None,
        "when": "; ".join(when_parts) if when_parts else None,
        "evidence": " | ".join(evidence_parts) if evidence_parts else None,
        "model_version": model_version,
        "analyzed_at": analyzed_at or datetime.now(timezone.utc).isoformat(),
        "sides": display_sides,
    }


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("video", type=Path, help="Path to the .mp4 clip to analyze.")
    p.add_argument("--model", default=DEFAULT_MODEL, help=f"HF model id (default: {DEFAULT_MODEL}).")
    p.add_argument("--mode", choices=["frames", "video"], default="frames",
                   help="'frames' (default): feed full-res frames each labeled with its [t=Xs] "
                        "timestamp, so the model can ground its WHEN answer. 'video': use the "
                        "model's built-in video sampler (1 main frame/sec + optional stacked sub-frames).")
    # frames-mode options
    p.add_argument("--num-frames", type=int, default=MAX_FRAMES,
                   help="frames mode: max frames to sample; short clips use every frame (default: 150).")
    p.add_argument("--max-slice-nums", type=int, default=1,
                   help="frames mode: HD slices per frame. 1 = downscale whole frame (cheap); "
                        ">1 preserves detail for tiny sparks at higher VRAM cost (default: 1).")
    # video-mode options
    p.add_argument("--max-frames", type=int, default=300,
                   help="video mode: max main frames (NOTE: for clips shorter than this many "
                        "*seconds* the model only takes 1 frame/sec regardless).")
    p.add_argument("--stack-frames", type=int, default=1,
                   help="video mode: sub-frames/sec to surface transient sparks (1=off, 3 or 5 "
                        "recommended). Needs the fix in scripts/patch_minicpmv.py.")
    # shared
    p.add_argument("--detail", choices=["fast", "fine"], default="fine",
                   help="'fine' (4x) keeps more visual tokens to spot small bright sparks; "
                        "'fast' (16x) is lighter on VRAM (default: fine).")
    p.add_argument("--max-new-tokens", type=int, default=512)
    p.add_argument("--prompt", default=ARC_PROMPT_V2, help="Override the question sent to the model.")
    p.add_argument("--save-frames", type=Path, default=None, metavar="DIR",
                   help="frames mode: also write each sampled frame to DIR as "
                        "<stem>_NN_t<seconds>.png (the exact images sent to the model), for debugging.")
    return p.parse_args()


def build_frames_content(video_path: Path, num_frames: int, prompt: str, save_dir: Path | None = None):
    """Sample evenly spaced full-res frames and interleave each with its timestamp label."""
    import numpy as np
    from PIL import Image
    from transformers.video_utils import load_video

    playable = resolve_playable_video(video_path)
    frames, md = load_video(str(playable.resolve()))
    total = frames.shape[0]

    if save_dir is not None:
        save_dir.mkdir(parents=True, exist_ok=True)

    all_hot: list[float] = []
    for i in range(total):
        frame = np.asarray(frames[i]).astype("uint8")
        all_hot.append(contact_hot_pct(frame))

    idxs = select_candidate_indices(total, all_hot, frame_sample_count(total, num_frames))
    spikes: list[tuple[float, float]] = []
    pil_frames: list = []
    for i in idxs:
        t = round(float(i) / md.fps, 2)
        frame = np.asarray(frames[i]).astype("uint8")
        hot = all_hot[i]
        spikes.append((t, hot))
        pil_frames.append(Image.fromarray(frame))

    top = sorted(spikes, key=lambda x: x[1], reverse=True)[:3]
    significant = [(t, h) for t, h in top if h >= 0.1]
    if significant:
        peak_hint = ", ".join(f"[t={t:.2f}s] ({h:.2f}% hot pixels)" for t, h in significant)
        peak_note = (
            f"Advisory brightness peaks at the contact point (may be glare, not arc): {peak_hint}."
        )
    else:
        peak_note = (
            "No strong contact-point brightness peaks in this sample (advisory only — "
            "arcs can still be visible without a large hot-pixel spike)."
        )
    n = len(idxs)
    intro = (
        f"Below are {n} still frames sampled in time order from a single "
        f"{md.duration:.1f}-second trackside clip of a train pantograph on the overhead "
        f"contact wire. Each frame is immediately preceded by its timestamp label "
        f"[t=SECONDS] measured from the start of the clip. Use ONLY these labels when "
        f"reporting any time.\n\n"
        f"Focus on the pantograph-wire contact point in the upper-left. Compare each "
        f"frame to its neighbors at that exact spot — a true arc is a sudden "
        f"single-frame white blowout there.\n"
        f"{peak_note}"
    )
    content = [{"type": "text", "text": intro}]
    for k, ((t, _hot), img) in enumerate(zip(spikes, pil_frames, strict=True)):
        content.append({"type": "text", "text": f"[t={t:.2f}s]"})
        content.append({"type": "image", "image": img})
        if save_dir is not None:
            img.save(save_dir / f"{video_path.stem}_{k:02d}_t{t:.2f}.png")
    content.append({"type": "text", "text": prompt})
    if save_dir is not None:
        print(f"[arc_vlm] saved {n} frames to {save_dir}", flush=True)
    return content, [t for t, _hot in spikes], spikes


def load_model(model_id: str = DEFAULT_MODEL):
    """Load the VLM + processor once so callers can analyze many clips."""
    from transformers import AutoModelForImageTextToText, AutoProcessor

    processor = AutoProcessor.from_pretrained(model_id, trust_remote_code=True)
    model = AutoModelForImageTextToText.from_pretrained(
        model_id,
        torch_dtype="auto",
        device_map="auto",
        trust_remote_code=True,
    )
    model.eval()
    return model, processor


def analyze_frames(
    model,
    processor,
    video_path: Path,
    num_frames: int = MAX_FRAMES,
    max_slice_nums: int = 1,
    detail: str = "fast",
    max_new_tokens: int = 512,
    prompt: str = ARC_PROMPT_V2,
    save_dir: Path | None = None,
    reconcile_arc: bool = True,
) -> str:
    """Run frames-mode VLM analysis; optionally reconcile ARC/EVIDENCE (spark pass only)."""
    import torch

    downsample_mode = "4x" if detail == "fine" else "16x"
    content, _times, spikes = build_frames_content(video_path, num_frames, prompt, save_dir)
    messages = [{"role": "user", "content": content}]
    inputs = processor.apply_chat_template(
        messages,
        tokenize=True,
        add_generation_prompt=True,
        return_dict=True,
        return_tensors="pt",
        downsample_mode=downsample_mode,
        max_slice_nums=max_slice_nums,
        use_image_id=False,
    ).to(model.device)
    with torch.no_grad():
        generated_ids = model.generate(
            **inputs,
            downsample_mode=downsample_mode,
            max_new_tokens=max_new_tokens,
            logits_to_keep=1,
            do_sample=False,
        )
    trimmed = [out[len(inp):] for inp, out in zip(inputs.input_ids, generated_ids)]
    text = processor.batch_decode(
        trimmed, skip_special_tokens=True, clean_up_tokenization_spaces=False
    )[0]
    return reconcile_arc_label(text.strip(), spikes)


def analyze_event_videos(
    model,
    processor,
    videos: dict[str, Path],
    *,
    num_frames: int = MAX_FRAMES,
    max_slice_nums: int = 1,
    detail: str = "fast",
    max_new_tokens: int = 512,
    prompt: str = ARC_PROMPT_V2,
) -> dict:
    """Analyze left and/or right clips; merge into one event-level prediction."""
    from datetime import datetime, timezone

    sides: dict[str, dict] = {}
    for side in ("left", "right"):
        path = videos.get(side)
        if path is None:
            continue
        text = analyze_frames(
            model,
            processor,
            path,
            num_frames=num_frames,
            max_slice_nums=max_slice_nums,
            detail=detail,
            max_new_tokens=max_new_tokens,
            prompt=prompt,
        )
        sides[side] = parse_arc_result(text)
    return merge_side_predictions(
        sides,
        analyzed_at=datetime.now(timezone.utc).isoformat(),
    )


def parse_arc_result(output_text: str) -> dict:
    """Parse the 4-line model answer into a structured prediction dict."""
    arc = None
    m = re.search(r"^\s*1\.\s*ARC:\s*(Yes|No)\s*$", output_text, re.IGNORECASE | re.MULTILINE)
    if m:
        arc = m.group(1).lower() == "yes"

    confidence = None
    m = re.search(r"2\.\s*CONFIDENCE:\s*(\d+)", output_text, re.IGNORECASE)
    if m:
        confidence = max(0, min(100, int(m.group(1))))

    when = None
    m = re.search(r"3\.\s*WHEN:\s*(.+)", output_text, re.IGNORECASE)
    if m:
        when_raw = m.group(1).strip()
        when = None if when_raw.upper().startswith("N/A") else when_raw

    evidence = None
    m = re.search(r"4\.\s*EVIDENCE:\s*(.+)", output_text, re.IGNORECASE | re.DOTALL)
    if m:
        evidence = m.group(1).strip().split("\n")[0].strip()

    return {"arc": arc, "confidence": confidence, "when": when, "evidence": evidence}


def main() -> int:
    args = parse_args()
    if not args.video.exists():
        print(f"error: video not found: {args.video}", file=sys.stderr)
        return 2

    if args.save_frames is not None and args.mode != "frames":
        print("[arc_vlm] note: --save-frames only applies to frames mode; ignoring.", file=sys.stderr)

    import torch  # imported here so --help works without the heavy env

    downsample_mode = "4x" if args.detail == "fine" else "16x"

    print(f"[arc_vlm] loading {args.model} ...", flush=True)
    t0 = time.time()
    model, processor = load_model(args.model)
    print(f"[arc_vlm] model ready in {time.time() - t0:.1f}s", flush=True)

    t1 = time.time()
    if args.mode == "frames":
        print(f"[arc_vlm] analyzing {args.video.name} "
              f"(frames mode: {args.num_frames} labeled frames, "
              f"slices={args.max_slice_nums}, {downsample_mode}) ...", flush=True)
        output_text = analyze_frames(
            model,
            processor,
            args.video,
            num_frames=args.num_frames,
            max_slice_nums=args.max_slice_nums,
            detail=args.detail,
            max_new_tokens=args.max_new_tokens,
            prompt=args.prompt,
            save_dir=args.save_frames,
        )
    else:
        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "video", "url": str(args.video.resolve())},
                    {"type": "text", "text": args.prompt},
                ],
            }
        ]
        inputs = processor.apply_chat_template(
            messages,
            tokenize=True,
            add_generation_prompt=True,
            return_dict=True,
            return_tensors="pt",
            downsample_mode=downsample_mode,
            max_num_frames=args.max_frames,
            stack_frames=args.stack_frames,
            max_slice_nums=1,
            use_image_id=False,
        ).to(model.device)
        print(f"[arc_vlm] analyzing {args.video.name} "
              f"(video mode: <= {args.max_frames} frames, stack={args.stack_frames}, {downsample_mode}) ...",
              flush=True)
        with torch.no_grad():
            generated_ids = model.generate(
                **inputs,
                downsample_mode=downsample_mode,
                max_new_tokens=args.max_new_tokens,
                logits_to_keep=1,
                do_sample=False,
            )
        trimmed = [out[len(inp):] for inp, out in zip(inputs.input_ids, generated_ids)]
        output_text = processor.batch_decode(
            trimmed, skip_special_tokens=True, clean_up_tokenization_spaces=False
        )[0].strip()

    print("\n" + "=" * 70)
    print(f"CLIP: {args.video}")
    print("=" * 70)
    print(output_text)
    print("=" * 70)
    print(f"[arc_vlm] inference {time.time() - t1:.1f}s", flush=True)
    if torch.cuda.is_available():
        print(f"[arc_vlm] peak VRAM: {torch.cuda.max_memory_allocated() / 1e9:.2f} GB", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
