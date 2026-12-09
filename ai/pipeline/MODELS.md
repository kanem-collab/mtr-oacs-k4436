# Model registry

Weights are gitignored under `models/`. Taxonomy experiments may appear under `ai/models/` until promoted.

| ID | Task | Weights | mAP50 (val) | Notes |
|----|------|---------|-------------|--------|
| `yolo-section-insulator` | Section insulator bbox | `models/yolo-section-insulator/best.pt` | **0.926** | Production; 210 train / 52 val |
| `yolo-neutral-section-crop` | Neutral section in crops | `models/yolo-neutral-section-crop/best.pt` | **0.919** | Two-stage; not full frame |
| `vivit-ohl-v3` | Overlap / phase break / insulator clip | `models/vivit-ohl-v3/model.safetensors` | macro-F1 **0.958** test | Clip context, not bbox |
| `vivit-side-v1` | Left vs right camera | `models/vivit-side-v1/side_classifier.pt` | — | Aux |
| MiniCPM-V-4.6 | Arc screening (demo / disagreement) | HF cache | — | Not production gate |

**Crop “neutral section”** = LS bbox class on detection crops, not OPMS folder names. See `export_neutral_section_crops_to_yolo.py`.

Reproduce insulator: `export_labelstudio_to_yolo.py` + `train_yolo_section_insulator.py` (after pipeline train targets exist).