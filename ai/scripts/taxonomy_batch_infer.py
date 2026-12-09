#!/usr/bin/env python3
"""Batch taxonomy ViViT inference → demo-compatible vlm_predictions.jsonl (label field = taxonomy class)."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import torch

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "ai" / "scripts"))
from oacs_taxonomy import FALSE_POSITIVE_CLASSES  # noqa: E402
from taxonomy_vivit_labels import ID2LABEL  # noqa: E402

FP_SET = set(FALSE_POSITIVE_CLASSES)
from train_vivit import ClipDataset  # noqa: E402
from transformers import VivitForVideoClassification, VivitImageProcessor  # noqa: E402


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifest", type=Path, required=True, help="JSONL with event_id, video, label_id optional")
    p.add_argument("--model-dir", type=Path, default=REPO_ROOT / "models" / "vivit-oacs-taxonomy-v1")
    p.add_argument("--out", type=Path, default=REPO_ROOT / "data" / "curated" / "labels" / "taxonomy_predictions.jsonl")
    args = p.parse_args()

    if not args.model_dir.is_dir():
        print(f"error: train first — missing {args.model_dir}", file=sys.stderr)
        return 1

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    processor = VivitImageProcessor.from_pretrained(args.model_dir)
    model = VivitForVideoClassification.from_pretrained(args.model_dir).to(device)
    model.eval()

    rows = [json.loads(ln) for ln in args.manifest.read_text(encoding="utf-8").splitlines() if ln.strip()]
    tmp_manifest = args.manifest
    ds = ClipDataset(tmp_manifest, processor, 32, 1.0, 1.0, REPO_ROOT)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as fout:
        for row in rows:
            eid = row["event_id"]
            # single-item infer
            idx = next(i for i, r in enumerate(ds.rows) if r["event_id"] == eid)
            batch = ds[idx]
            with torch.no_grad():
                logits = model(batch["pixel_values"].unsqueeze(0).to(device)).logits
                prob = torch.softmax(logits, dim=-1)[0]
                lid = int(prob.argmax().item())
                conf = float(prob[lid].item())
            label_name = ID2LABEL.get(lid, "Unknown")
            rec = {
                "event_id": eid,
                "label": label_name,
                "arc": label_name not in FP_SET,
                "confidence": conf,
                "when": None,
                "evidence": f"taxonomy-vivit class {label_name}",
                "model_version": "vivit-oacs-taxonomy-v1",
                "analyzed_at": datetime.now(timezone.utc).isoformat(),
            }
            fout.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(f"wrote {len(rows)} predictions -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())