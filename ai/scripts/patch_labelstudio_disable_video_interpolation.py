#!/usr/bin/env python3
"""Default video boxes to single-frame (interpolation off) in Label Studio OSS.

Label Studio defaults new VideoRectangle keyframes to enabled=true, so one box
visually spans the rest of the clip. For ~5s taxonomy clips we want one frame only.

Patches the prebuilt editor chunk in .venv-labelstudio (label-studio 1.23.x).
Re-run after `uv pip install -U label-studio`. Idempotent.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
CHUNK = (
    REPO_ROOT
    / ".venv-labelstudio/lib/python3.11/site-packages/web/dist/apps/labelstudio/358.js"
)

# Minified patterns from web/libs/editor VideoRegion + VideoRectangleRegion (v1.23.2).
REPLACEMENTS: tuple[tuple[str, str], ...] = (
    # addVideoRegion: first keyframe when drawing
    ("frame:e.frame,enabled:!0,rotation:0", "frame:e.frame,enabled:!1,rotation:0"),
    # VideoRectangleRegion.updateShape: brand-new keyframe
    ("Object.assign({},t,{frame:n,enabled:!0})", "Object.assign({},t,{frame:n,enabled:!1})"),
    # VideoRegion.addKeypoint: default enabled when no prior keypoint
    (
        "enabled:null==(o=null==r?void 0:r.enabled)||o,frame:t",
        "enabled:null!=(o=null==r?void 0:r.enabled)&&o,frame:t",
    ),
    # VideoRectangleRegion.updateShape: merge into sequence
    (
        "enabled:null==(a=null==o?void 0:o.enabled)||a,frame:n",
        "enabled:null!=(a=null==o?void 0:o.enabled)&&a,frame:n",
    ),
)

MARKER = "/* mtr: video interpolation default off */"


def main() -> int:
    if not CHUNK.is_file():
        print(f"error: editor chunk missing (install label-studio): {CHUNK}", file=sys.stderr)
        return 1

    text = CHUNK.read_text(encoding="utf-8")
    if MARKER in text:
        print(f"already patched: {CHUNK}")
        return 0

    original = text
    for old, new in REPLACEMENTS:
        if old not in text:
            print(f"error: pattern not found (label-studio version?): {old[:60]}...", file=sys.stderr)
            return 1
        text = text.replace(old, new, 1)

    if text == original:
        print("error: no changes applied", file=sys.stderr)
        return 1

    CHUNK.write_text(MARKER + text, encoding="utf-8")
    print(f"patched: {CHUNK}")
    print("restart Label Studio and hard-refresh the browser (Ctrl+Shift+R).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())