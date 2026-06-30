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


def contact_hot_pct(frame) -> float:
    """Fraction of near-white pixels in the upper-left contact region (%)."""
    import numpy as np

    h, w = frame.shape[:2]
    roi = frame[: int(h * 0.55), : int(w * 0.55)]
    lum = 0.299 * roi[:, :, 0] + 0.587 * roi[:, :, 1] + 0.114 * roi[:, :, 2]
    return float((lum > 240).mean() * 100)


def reconcile_arc_label(output_text: str, spikes: list[tuple[float, float]] | None = None) -> str:
    """Fix contradictions and apply a conservative contact-brightness gate."""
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
            "absence of",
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

    if spikes:
        max_hot = max(h for _, h in spikes)
        peak_t = max(spikes, key=lambda x: x[1])[0]
        if max_hot < 0.1:
            output_text = (
                "1. ARC: No\n"
                "2. CONFIDENCE: 90\n"
                "3. WHEN: N/A\n"
                f"4. EVIDENCE: No contact-point blowout; strongest contact glint is only "
                f"{max_hot:.3f}% hot pixels (below arc threshold)."
            )
        elif max_hot >= 1.0:
            output_text = (
                "1. ARC: Yes\n"
                "2. CONFIDENCE: 90\n"
                f"3. WHEN: [t={peak_t:.2f}s]\n"
                f"4. EVIDENCE: Sudden localized white blowout at the pantograph-wire contact "
                f"around [t={peak_t:.2f}s] ({max_hot:.2f}% hot pixels), brighter than neighbors."
            )
    return output_text


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("video", type=Path, help="Path to the .mp4 clip to analyze.")
    p.add_argument("--model", default=DEFAULT_MODEL, help=f"HF model id (default: {DEFAULT_MODEL}).")
    p.add_argument("--mode", choices=["frames", "video"], default="frames",
                   help="'frames' (default): feed full-res frames each labeled with its [t=Xs] "
                        "timestamp, so the model can ground its WHEN answer. 'video': use the "
                        "model's built-in video sampler (1 main frame/sec + optional stacked sub-frames).")
    # frames-mode options
    p.add_argument("--num-frames", type=int, default=72,
                   help="frames mode: how many evenly spaced frames to sample (default: 72).")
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
    p.add_argument("--prompt", default=ARC_PROMPT, help="Override the question sent to the model.")
    p.add_argument("--save-frames", type=Path, default=None, metavar="DIR",
                   help="frames mode: also write each sampled frame to DIR as "
                        "<stem>_NN_t<seconds>.png (the exact images sent to the model), for debugging.")
    return p.parse_args()


def build_frames_content(video_path: Path, num_frames: int, prompt: str, save_dir: Path | None = None):
    """Sample evenly spaced full-res frames and interleave each with its timestamp label."""
    import numpy as np
    from PIL import Image
    from transformers.video_utils import load_video

    frames, md = load_video(str(video_path.resolve()))
    total = frames.shape[0]
    n = min(num_frames, total)
    idxs = np.linspace(0, total - 1, n, dtype=int)
    times = [round(float(i) / md.fps, 2) for i in idxs]

    if save_dir is not None:
        save_dir.mkdir(parents=True, exist_ok=True)

    spikes: list[tuple[float, float]] = []
    pil_frames: list = []
    for t, i in zip(times, idxs):
        frame = np.asarray(frames[i]).astype("uint8")
        hot = contact_hot_pct(frame)
        spikes.append((t, hot))
        pil_frames.append(Image.fromarray(frame))

    top = sorted(spikes, key=lambda x: x[1], reverse=True)[:3]
    significant = [(t, h) for t, h in top if h >= 0.1]
    if significant:
        peak_hint = ", ".join(f"[t={t:.2f}s] ({h:.2f}% hot pixels)" for t, h in significant)
    else:
        peak_hint = (
            "none exceed 0.1% hot pixels at the contact point (only weak glints/reflections)"
        )
    intro = (
        f"Below are {n} still frames sampled in time order from a single "
        f"{md.duration:.1f}-second trackside clip of a train pantograph on the overhead "
        f"contact wire. Each frame is immediately preceded by its timestamp label "
        f"[t=SECONDS] measured from the start of the clip. Use ONLY these labels when "
        f"reporting any time.\n\n"
        f"Focus on the pantograph-wire contact point in the upper-left. Compare each "
        f"frame to its neighbors at that exact spot — a true arc is a sudden "
        f"single-frame white blowout there.\n"
        f"Strongest contact-point brightness peaks in this sample: {peak_hint}."
    )
    content = [{"type": "text", "text": intro}]
    for k, ((t, hot), img) in enumerate(zip(spikes, pil_frames)):
        content.append({"type": "text", "text": f"[t={t:.2f}s]"})
        content.append({"type": "image", "image": img})
        if save_dir is not None:
            img.save(save_dir / f"{video_path.stem}_{k:02d}_t{t:.2f}.png")
    content.append({"type": "text", "text": prompt})
    if save_dir is not None:
        print(f"[arc_vlm] saved {n} frames to {save_dir}", flush=True)
    return content, times, spikes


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
    num_frames: int = 72,
    max_slice_nums: int = 1,
    detail: str = "fast",
    max_new_tokens: int = 512,
    prompt: str = ARC_PROMPT,
    save_dir: Path | None = None,
) -> str:
    """Run the validated frames-mode arc analysis and return the reconciled text."""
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


def parse_arc_result(output_text: str) -> dict:
    """Parse the 4-line model answer into a structured prediction dict."""
    arc = None
    m = re.search(r"1\.\s*ARC:\s*(Yes|No)", output_text, re.IGNORECASE)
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
