#!/usr/bin/env python3
"""Idempotently patch the MiniCPM-V 4.6 implementation in the active env.

transformers 5.x ships two bugs that bite this arc-detection use case:

1. Video processor (`video_processing_minicpmv4_6.py::_preprocess`)
   Stage 1 builds the interleaved `visual_units` (main frames + per-second
   composites) and derives `num_frames_per_video` from it, but Stage 2 encodes
   the raw `videos` tensor instead. Token count and vision features then disagree
   whenever `stack_frames > 1`:
       ValueError: Multimodal features and tokens do not match, tokens: N, features: M
   Fix: group `visual_units` (not `videos`) in Stage 2.

2. CausalLM head (`modeling_minicpmv4_6.py::forward`)
   `logits = self.lm_head(hidden_states)` runs over the *entire* sequence and
   ignores `logits_to_keep`. With many image tokens and a ~248k vocab this
   allocates multiple GB during prefill and OOMs a 10 GB GPU. Fix: honor
   `logits_to_keep` and only project the requested tail of positions.

Safe to run repeatedly; invoked by setup_arc_vlm.sh after (re)installing
transformers, since pip reinstalls clobber site-packages edits.

Usage:
    python scripts/patch_minicpmv.py     # uses the running interpreter's env
"""

from __future__ import annotations

import sys
from pathlib import Path

PKG = "transformers/models/minicpmv4_6"

# Each patch: (relative file, marker-substring-if-applied, find, replace)
PATCHES = [
    (
        f"{PKG}/video_processing_minicpmv4_6.py",
        "group_videos_by_shape(visual_units)",
        "        # Stage 2 — Resize, split, normalise and reshape each unit independently.\n"
        "        grouped_videos, grouped_videos_index = group_videos_by_shape(videos)",
        "        # Stage 2 — Resize, split, normalise and reshape each unit independently.\n"
        "        # NOTE (local patch, scripts/patch_minicpmv.py): group the interleaved\n"
        "        # `visual_units` built in Stage 1 (main frames + composites), not the raw\n"
        "        # `videos`, so token count matches vision features when stack_frames > 1.\n"
        "        grouped_videos, grouped_videos_index = group_videos_by_shape(visual_units)",
    ),
    (
        f"{PKG}/modeling_minicpmv4_6.py",
        "logits_to_keep: int = 0,  # local patch",
        "        use_cache: bool | None = None,\n"
        "        downsample_mode: str | None = None,\n"
        "        **kwargs: Unpack[TransformersKwargs],\n"
        "    ) -> tuple | CausalLMOutputWithPast:",
        "        use_cache: bool | None = None,\n"
        "        downsample_mode: str | None = None,\n"
        "        logits_to_keep: int = 0,  # local patch: enables last-token-only lm_head projection\n"
        "        **kwargs: Unpack[TransformersKwargs],\n"
        "    ) -> tuple | CausalLMOutputWithPast:",
    ),
    (
        f"{PKG}/modeling_minicpmv4_6.py",
        "# NOTE (local patch): honor logits_to_keep",
        "        hidden_states = outputs[0]\n        logits = self.lm_head(hidden_states)",
        "        hidden_states = outputs[0]\n"
        "        # NOTE (local patch): honor logits_to_keep to avoid projecting the whole\n"
        "        # sequence through the ~248k-vocab head (multi-GB / OOM during prefill).\n"
        "        slice_indices = (\n"
        "            slice(-logits_to_keep, None)\n"
        "            if isinstance(logits_to_keep, int) and logits_to_keep != 0\n"
        "            else slice(None)\n"
        "        )\n"
        "        logits = self.lm_head(hidden_states[:, slice_indices, :])",
    ),
]


def find_pkg_file(rel: str) -> Path | None:
    for base in map(Path, sys.path):
        cand = base / rel
        if cand.is_file():
            return cand
    return None


def main() -> int:
    rc = 0
    for rel, marker, find, replace in PATCHES:
        target = find_pkg_file(rel)
        if target is None:
            print(f"error: could not locate {rel} on sys.path. "
                  "Run with the venv python (.venv-arc-vlm/bin/python).", file=sys.stderr)
            rc = 2
            continue
        text = target.read_text()
        if marker in text:
            print(f"[patch] already applied: {rel}")
            continue
        if find not in text:
            print(f"error: expected anchor not found in {rel}; transformers version may differ.",
                  file=sys.stderr)
            rc = 1
            continue
        target.write_text(text.replace(find, replace, 1))
        print(f"[patch] applied: {rel}")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
