# OACS AI Model Strategy

# Per-class detection plan

**Labelled data** below is verified against `data/curated/labels/` (44 human labels: 14 True Arc / 30 No Arc; 19 arc segments with start/end/duration in ms) and `ai/pipeline/MODELS.md` as of 4 Dec. The 16 Dec demo requires no new labelling: the prototype runs on demo-rules suggestions and the existing labelled set (`docs/sprints/2026-12-03-system-prototype.md`), and staff confirmations during the demo become the first real labels. Bulk labelling starts only after Eunice confirms the class list (huddle item 8; internal fallback Mon 8 Dec).

## All 20 classes: model and label status

| Class | Name | Model | Labelled data | Min. new labels (floor) |
|---|---|---|---|---|
| 1 | Normal spark | Spark detector (RF-DETR-S) `arc` box → peak frame → ConvNeXt-T severity classifier (one model, 4 tiers) | **None** | 200 arc boxes (shared with tiers) + 100 tier crops |
| 2 | Spark | Spark detector (RF-DETR-S) `arc` box → peak frame → ConvNeXt-T severity classifier | **None** | 200 arc boxes (shared with tiers) + 100 tier crops |
| 3 | Excessive spark | Spark detector (RF-DETR-S) `arc` box → peak frame → ConvNeXt-T severity classifier | **None** | 200 arc boxes (shared with tiers) + 100 tier crops |
| 4 | Yellow flame | Spark detector (RF-DETR-S) `arc` box → peak frame → ConvNeXt-T severity classifier; IR variant uses shape and temporal extent (no colour cue) | **None** | 200 arc boxes (shared with tiers) + 100 tier crops (oversampled in training) |
| 5 | Section insulator | Structure detector (RF-DETR-S) full frame | **Yes**: 1,922 LS tasks → 210 train / 52 val | 0 (200 floor already covered) |
| 6 | Overlap | ViViT-B clip classifier (Overlap context class, already trained) | **Yes**: 1,181 train / 254 val / 254 test clips, folder-derived (ai/pipeline/MODELS.md §3) | 0 |
| 7 | Neutral section / phase break | Structure detector (RF-DETR-S) full frame (replaces crop stage) | **Partial**: crop-level only, 331 bboxes → 265 train / 66 val, no full-frame labels | 200 full-frame boxes |
| 8 | Arc, short duration | Spark detector per-frame scores + hysteresis | **Partial**: 19 arc segments; band TBD with MTR | ~30 more arc segments (~50 floor, both bands) |
| 9 | Arc, long duration | Spark detector per-frame scores + hysteresis | **Partial**: 19 arc segments; band TBD with MTR | ~30 more arc segments (~50 floor, both bands) |
| 10 | Arc, other | No model; residual → human queue | **None** | 0 |
| 3.1 | Tunnel paint / label | ViViT-B 10-class FP clip classifier, gated behind arc detector | **None** | 100 clips |
| 3.2 | Ceiling grid | ViViT-B 10-class FP clip classifier, gated behind arc detector | **None** | 100 clips |
| 3.3 | Black | ViViT-B 10-class FP clip classifier, gated behind arc detector | **None** | 100 clips |
| 3.4 | Lighting | ViViT-B 10-class FP clip classifier, gated behind arc detector | **None** | 100 clips |
| 3.5 | Star | ViViT-B 10-class FP clip classifier, gated behind arc detector | **None** | 100 clips |
| 3.6 | Cloud | ViViT-B 10-class FP clip classifier, gated behind arc detector | **None** | 100 clips |
| 3.7 | Sky | ViViT-B 10-class FP clip classifier, gated behind arc detector | **None** | 100 clips |
| 3.8 | Building | ViViT-B 10-class FP clip classifier, gated behind arc detector | **None** | 100 clips |
| 3.9 | Glare / reflection | ViViT-B 10-class FP clip classifier, gated behind arc detector | **None** | 100 clips |
| 3.10 | Other false positive | ViViT-B + open-set rejection → human queue | **None** | 100 clips |

The floors are measured where we can measure them: the 200-per-detector-class figure comes from our own 210-image run reaching 0.926 mAP50 (ai/pipeline/MODELS.md §1). The 100-per-class figures for the classifier classes are estimates. These floors make the models run; the F1 ≥ 0.80 gate (PS §5.5.3) may force higher counts, and PS §3.3.19 allows up to 2,000 samples per class. Per-class detail follows.

## Classes 1–4: Spark type (Normal spark · Spark · Excessive spark · Yellow flame)

One severity classifier outputs all four tiers. The tiers are mutually exclusive and exactly one applies per alarm.

- **Use:** RF-DETR-S finds the `arc` box on every frame, selects the peak frame by score, and the severity classifier labels the arc crop including the collector strip and contact area.
- **Justification:** East Rail's OACS is a fine-tuned YOLOv5 with tiers ordered by spark size, using detection and classification as two steps (IRSC s.7–8, s.10), and it runs in production with 16,242 sparks classified between January and March 2025 (IRSC s.10). Recent literature agrees: YOLOv8n reached 97.7 mAP@0.5 on a public pantograph-arc set ([ICICCS 2026](https://doi.org/10.1109/iciccs67901.2026.11502582), a small conference paper and corroboration rather than a benchmark). Severity is a comparative problem by our own class definitions ("lowest among 1–3 on the same clip", taxonomy §2.3.1). The choice of a separate classifier over a four-class detector is our inference and should be settled by ablation on our validation data before commitment.
- **Training strategy:**
  - Crops from peak frames of human-verified `arc_segments` (`data/curated/labels/arc_segments.jsonl`); label in LS with side-by-side reference panels (class 1 vs 3 on screen together).
  - **Imbalance is known:** EAL production data = 12,007 / 2,362 / 1,235 / **638** (yellow flame ≈ 4%, IRSC s.10). Oversample yellow flame, apply focal loss, and report per-class F1 (the contract gate, PS §5.5.3), never accuracy.
  - Per-class confidence thresholds tuned on held-out validation, matching the EAL "best confidence threshold" methodology we must exceed (0.87–0.97).
  - VL and IR are trained separately (PS §3.3.19). IR is black-and-white, so the warm-colour cue that defines yellow flame does not exist (kick-off `summary.md`: "Infrared means the black-and-white low-light footage"); the IR variant uses extent, bloom shape, and temporal duration. Document this for MTR.
  - TML and TCL receive separate fine-tunes from the same code on different data slices.
- **Labelled data: none.** Existing labels are Arc/No-Arc only (`human_labels.jsonl`: 14 True Arc / 30 No Arc); no tier labels exist.
- **Papers & weights:**
  - RF-DETR-S: [paper, ICLR 2026](https://arxiv.org/abs/2511.09554); COCO checkpoints **Apache 2.0**, auto-download via `pip install rfdetr` ([pretrained list](https://rfdetr.roboflow.com/latest/learn/pretrained/)). Nano/Small/Medium/Large only; Atto–Pico/XL/2XL ship under Roboflow PML and should be avoided. **Training required:** fine-tune our 3 classes.
  - Severity classifier, ConvNeXt-T: [paper, CVPR 2022](https://arxiv.org/abs/2201.03545); timm **V1** weights Apache 2.0 (`convnext_tiny.fb_in22k_ft_in1k`, `convnext_nano.in12k_ft_in1k`). ConvNeXt **V2** weights are CC-BY-NC (non-commercial) and must not be used. **Training required:** fine-tune on peak crops.

## Class 5: Section insulator

- **Use:** RF-DETR-S, class `section_insulator`, full frame, native high resolution.
- **Justification:** The class is already detectable: our YOLO11n reaches mAP50 0.926 (mAP50-95 0.527 on 52 val images, ai/pipeline/MODELS.md §1). The open problems are licensing, localization quality, and dataset size: AGPL blocks delivery, boxes are loose at high IoU, and a 210-image training set carries overfitting risk (ai/pipeline/MODELS.md §1). RF-DETR-S addresses all three: Apache 2.0, +9 COCO AP50-95 over YOLO11-S at equal latency (53.0 vs 44.4, [RF-DETR benchmarks](https://rfdetr.roboflow.com/latest/learn/benchmarks/)), and reuse of the existing 1,922 LS annotations (ai/pipeline/MODELS.md §1).
- **Training strategy:**
  - Re-export the `mtr_section_insulator` LS project (1,922 annotated tasks, ai/pipeline/MODELS.md §1; YOLO txt → COCO json) into the unified 3-class dataset.
  - Train at **native 1536 px**: native high resolution outperformed all slicing configurations, and both clearly outperformed 640-native inference (0.75 / 0.74 / 0.50 mAP50; [MDPI Sensors UAV study](https://www.mdpi.com/1424-8220/26/23/7396)).
  - Add hard negatives: `Overlap` and Appendix H frames (PS Appendix H) as explicit background.
  - SAHI slicing (512–640 tiles, 20–30% overlap) held in reserve for far-away hardware: +6.8 AP without retraining in FCOS ([SAHI docs](https://obss.github.io/sahi/)); VisDrone mAP50 28.35→39.30 with slicing fine-tune ([ICONS-IoT 2025](https://doi.org/10.1109/icons-iot65216.2025.11211466)).
- **Labelled data: yes.** 1,922 LS tasks → 210 train / 52 val (ai/pipeline/MODELS.md §1); sufficient to start, thin for TML/TCL coverage.
- **Papers & weights:** RF-DETR-S: [paper, ICLR 2026](https://arxiv.org/abs/2511.09554); COCO checkpoints Apache 2.0, auto-download. **Training required:** fine-tune. Fallback D-FINE-S: [paper, ICLR 2025](https://arxiv.org/abs/2410.13842); COCO checkpoints Apache 2.0 (Objects365 checkpoints **not** commercial-cleared); training required. Detector decision: one-day bake-off, YOLO11s vs RF-DETR-S on the same labels and validation split, winner ships; YOLO ships closed-source only with an Ultralytics Enterprise License ([license page](https://www.ultralytics.com/license)).

## Class 6: Overlap

- **Use:** ViViT-B clip classifier, existing Overlap context class, records overlap on the alarm; the mapping table and landmarks supplement. No bounding-box detector is involved.
- **Justification:** The model is already trained and measured: F1 0.966 on Overlap from the 3-class clip classifier (ai/pipeline/MODELS.md §3). The box detector does not label overlap, but clip-level classification does, which is sufficient for recording the category on the alarm.
- **Training strategy:** None required. The training labels derive from the OPMS folder structure (`data/Overlap/`, ai/pipeline/MODELS.md §3); human verification of those folder-derived labels is worthwhile before using them beyond context recording.
- **Labelled data: yes.** 1,181 train / 254 val / 254 test clips, folder-derived (ai/pipeline/MODELS.md §3).
- **Papers & weights:** ViViT-B, same as Classes 3.1–3.10 (paper and HF weights there).

## Class 7: Neutral section / phase break

- **Use:** RF-DETR-S, class `neutral_section`, **full frame**, replacing the current two-stage crop pipeline.
- **Justification:** The crop model shows the appearance is learnable (mAP50 0.919 on crops, ai/pipeline/MODELS.md §2), but it only fires after the insulator detector triggers (two-stage crop pipeline, ai/pipeline/MODELS.md §2), leaving a coverage hole for neutral sections that appear without an insulator detection first. A single full-frame structure detector closes the hole and simplifies the stack.
- **Training strategy:**
  - Convert the 331 crop annotations back to full-frame coordinates (ai/pipeline/MODELS.md §2; scripted, since crops came from detector boxes and the offset is recoverable).
  - Mine additional full-frame neutral-section boxes from `data/Neutral Section/` clips with LocateAnything/Gemini pre-labels, then have humans verify in LS.
  - Watch the insulator–neutral-section confusion pair (the two look similar in frame); evaluate the confusion matrix before promoting.
- **Labelled data: partial.** Crop-level only: 379 LS tasks (331 with bboxes) → 265 train / 66 val crops (ai/pipeline/MODELS.md §2); no full-frame labels.
- **Papers & weights:** detector per Class 5 (RF-DETR-S, paper and weights there). Pre-labeler LocateAnything-3B: open weights ([NVIDIA HF](https://huggingface.co/nvidia/LocateAnything-3B)), already in `models/`, **no training**.

## Classes 8–9: Arc duration (short / long)

- **Use:** No new model. Per-frame `arc` scores from RF-DETR-S, a median filter, then **hysteresis** (on ≥ 2 frames, off ≥ 1) yield start, end, and duration in ms; the band follows the threshold agreed with MTR.
- **Justification:** PS §5.5.4 requires full-clip video and forbids conclusions from stills (via `ai/README.md` §1), and scoring every frame is the compliant design. Hysteresis is a few lines of code; a dedicated temporal model is unjustified until proven necessary.
- **Training strategy:**
  - Supervision already exists: human `arc_segments` (start/end ms, `data/curated/labels/arc_segments.jsonl`); evaluate boundary error in frames or ms on held-out clips.
  - **Upgrade path (only if boundaries miss F1):** [ActionFormer, ECCV 2022](https://arxiv.org/abs/2202.07925), which classifies each frame and regresses distances to onset and offset; MIT code + pretrained models on [GitHub](https://github.com/happyharrycn/actionformer_release). It trains on our per-frame features, so **training is required only if adopted**. Efficiency variants exist (Temporal Zoom Networks, −36% FLOPs, [arXiv 2511.03943](https://arxiv.org/html/2511.03943v3)). Do not adopt preemptively.
  - Threshold short-vs-long: open with MTR (taxonomy §2.4).
- **Labelled data: partial.** 19 human arc segments with start/end/duration ms (`arc_segments.jsonl`); no short/long band labels (threshold open with MTR).

## Class 10: Arc, other

- **Use:** No model. Residual logic: arc detected (gate passed) but no tier, equipment, or duration band fits after review, so the alarm routes to the human queue.
- **Justification:** Taxonomy defines it as residual, "never used when there is no arc on the clip" (taxonomy §2.4.3); it is a record-keeping class, not a detection target.
- **Training strategy:** None; the human decision feeds back through the MMI loop as a new label.
- **Labelled data: none.** Review decisions create labels incidentally.

## Classes 3.1–3.10: False alarms (Appendix H patterns etc.)

- **Use:** ViViT-B clip classifier, 10 classes, **gated**: it only runs when the frame-level arc detector reports no arc. Uncertainty triggers open-set rejection into 3.10 and the human queue.
- **Justification:** Our ViViT-B pipeline is proven (macro-F1 0.958 on the current 3-class clip task, ai/pipeline/MODELS.md §3), so extending its schema is the least-effort path. VideoMAE V2 is stronger on benchmarks (K400 90.0 vs ViViT-L 81.7; 1,011M params, [backbone survey](https://arxiv.org/html/2405.05584v1)) but its ~1B parameters are unnecessary at our scale. Two-stage gating keeps the FP classifier from ever seeing real arcs, and calibrated rejection (MSP threshold on validation; [ORE, arXiv 2103.02603](https://arxiv.org/html/2103.02603v2); [PostMax, ECCV 2024](https://www.ecva.net/papers/eccv_2024/papers_ECCV/papers/01043.pdf)) keeps class 3.10 accurate when an unknown trigger appears; this is the adverse-lighting false-detection defence.
- **Training strategy:**
  - Retrain `train_vivit.py` with 10 FP classes: Appendix H reference frames (PS Appendix H) + FP-10 no-arc clips + glare set.
  - Calibrate per-class thresholds on held-out validation; low max-score rejects to 3.10.
  - Swap to VideoMAE-B fine-tune **only if** FP-class F1 < 0.80 on validation.
- **Labelled data: none.** No FP-type labels exist; the first batch is Appendix H frames plus no-arc clips.
- **Papers & weights:**
  - ViViT-B: [paper](https://arxiv.org/abs/2103.15691); open weights [`google/vivit-b-16x2-kinetics400`](https://huggingface.co/google/vivit-b-16x2-kinetics400) on HF (356 MB), already our base. **Training required:** retrain 10 FP classes.
  - VideoMAE-B fallback: [paper](https://arxiv.org/abs/2203.12602); MCG-NJU open weights on HF; **training required if adopted**.

---

# Generalization (anti-overfit, adverse-lighting defence)

1. **Splits by date + location, never random frames.** Random splits place the same tunnel, night, and train in both training and test data and inflate results. Keep frozen per-version test sets. This is already our stated policy (kick-off speaker notes: "split by date and location rather than at random").
2. **Mask the red OSD telemetry overlay.** The identical text block on every OPMS frame (visible in all taxonomy images) is a textbook shortcut feature; a single bounding-box mask removes it.
3. **Condition-targeted augmentation** (Albumentations, [arXiv 1809.06839](https://arxiv.org/abs/1809.06839)): `RandomSunFlare(physics_based)`, `LensFlare`, `PlanckianJitter`, `PhotoMetricDistort`, motion blur, noise ([transform docs](https://albumentations.ai/docs/api-reference/albumentations/augmentations/pixel/transforms/)). These synthesise the FP-3.4–3.9 glare and lighting family and cover PS §4.5.8's named transforms. Pair each original with its augmented copy in-batch so clear-condition performance is preserved ([structured augmentation strategy, arXiv 2408.17311](https://arxiv.org/html/2408.17311)); avoid extreme settings on every transform.
4. **Continuous hard-negative mining:** Appendix H frames (PS Appendix H) and Eunice-rule frames (kick-off `summary.md`: flash away from contact is a false alarm) as detector background; every MMI correction in production becomes a new hard negative automatically.
5. **Open-set rejection with calibrated thresholds** ([ORE](https://arxiv.org/html/2103.02603v2), [PostMax](https://www.ecva.net/papers/eccv_2024/papers_ECCV/papers/01043.pdf)) routes low-confidence outputs to the human queue instead of producing confident predictions on unknowns.
6. **Small-object recall:** ROI contact crop (side classifier + auto-crop, ai/pipeline/MODELS.md §4) for sparks; native 1536 px for equipment ([MDPI study](https://www.mdpi.com/1424-8220/26/23/7396)); SAHI in reserve ([SAHI docs](https://obss.github.io/sahi/)).
7. **Per-class calibration + per-class thresholds**, the EAL comparison methodology, per PS §5.5.3.
8. **Separate fine-tunes per line and modality (TML/TCL × VL/IR)**, a PS §3.3.19 requirement that also serves as the deployment-scale generalization strategy.

# Model architecture

The delivered system extends the demo app rather than replacing it: the model worker runs batch per alarm and writes one layered record, the MMI is the demo's screens grown up, and Label Studio plus the training service close the loop.

The architecture is two flows of different shape, so it is drawn as two top-down diagrams: the per-alarm path is a straight line, and the training loop is a cycle.

**Per-alarm path, top to bottom:**

```mermaid
flowchart TD
  OPMS["OPMS alarms via API"] --> DB["Alarm database<br/>one row per alarm"]
  DB --> SPARK["Spark detector<br/>scores every frame of both cameras"]
  SPARK -->|"arc found"| DUR["Hysteresis<br/>start, end, duration band"]
  SPARK -->|"no arc"| FPC["False-alarm clip classifier"]
  DUR --> SEV["Severity classifier<br/>spark type from the peak frame"]
  DUR --> EQ["Structure detector<br/>insulator + neutral section"]
  DUR --> CTX["Clip context classifier<br/>overlap"]
  DUR --> REC["Alarm record<br/>type + duration + equipment"]
  SEV --> REC
  EQ --> REC
  CTX --> REC
  FPC -->|"false-alarm class"| REC
  REC --> MMI["MMI<br/>reviewer confirms or corrects each layer"]
```

**Training loop, read strictly top to bottom; the restart is the final box, not a drawn back edge:**

```mermaid
flowchart TD
  WKR["Model worker<br/>scores alarms, sends predictions as pre-labels"] --> LS["Label Studio<br/>annotators make boxes, tiers, FP classes"]
  VLM["VLM, offline parallel pass<br/>never writes the alarm record"] -->|"disagreements queue first"| LS
  LS -->|"verified annotations"| LDB["Label database<br/>verified labels only"]
  MMI["MMI confirmations<br/>arc yes/no, arc spans"] --> LDB
  LDB --> TRN["Retraining job<br/>trigger: label count, monthly, drift, manual"]
  TRN --> GATE["Gate<br/>per-class F1 on held-out data<br/>no regression vs in-service model"]
  GATE --> REG["Registry, blue-green deploy<br/>one-click rollback"]
  REG --> NEW["New model version<br/>replaces the worker's current model,<br/>the loop restarts at the top"]
```

**Components:**

| Component | Role |
|---|---|
| Alarm intake | Pulls OPMS alarms and media; the only entry point into the alarm database |
| Model worker | Batch job running the four models per alarm; writes the layered suggestion; upgraded only through the registry, never edits reviewer truth |
| Alarm record | One row per alarm in the alarm database: spark type, duration, and equipment layers when arc is present; the false-alarm class when it is not |
| MMI | The demo app grown up: same screens and API surface, database-backed, multi-user |
| Label Studio | The annotation tool where bulk labels are made: arc and equipment boxes, spark-tier crops, FP clip classes, arc time spans; the worker's predictions arrive as pre-labels through the ML backend, and verified labels export to the training datasets |
| Retraining job | A triggered job, not a platform: exports verified labels and runs the training scripts for the affected model; fires on label count, monthly, drift, or manual per R2 Q5(c) |
| Gate and registry | Candidate models face per-class F1 with no regression per R2 Q5(d), then blue-green deployment with one-click rollback |
| VLM | MiniCPM-V 4.5 / 4.6, Apache 2.0 ([paper](https://arxiv.org/html/2509.18154) / [HF](https://huggingface.co/openbmb/MiniCPM-V-4.6)); inference only; an offline parallel pass that never writes the alarm record, whose disagreements and low-confidence clips queue first in Label Studio |

**Label Studio stays the annotation hub** (Apache 2.0, [GitHub](https://github.com/HumanSignal/label-studio/); self-hosted; already the label source of truth, with the ML backend pattern running). `TimelineLabels` covers arc start/end spans ([docs](https://labelstud.io/tags/timelinelabels)); keyframe-interpolated video boxes are supported. Roboflow is disqualified because it is a SaaS upload of MTR media; CVAT provides no capability that justifies migration ([comparison](https://habr.com/ru/articles/969000/)). Community Edition has no automated active learning, so the loop is scripted via the API ([active-learning docs](https://github.com/HumanSignal/label-studio/blob/develop/docs/source/guide/active_learning.md)).

This mirrors East Rail's production loop (IRSC s.9: inference, user verification, retraining, deployment). What carries over from the demo: the queue, the synced verification screen, the timeline arc marking, the exports, and the rule that only reviewer decisions count as truth. What is new: the model worker replaces the VLM batch as the suggestion source, the JSONL files become a real database, and the training service adds the gates and blue-green deployment.

# Open items

EAL test set + scoring method · short/long ms threshold · IR clip availability · present "one VL + one IR model per line" as one classification service per line/modality.

# References

**Detectors / licensing:** [RF-DETR benchmarks](https://rfdetr.roboflow.com/latest/learn/benchmarks/) · [YOLOv12 NeurIPS 2025](https://papers.nips.cc/paper_files/paper/2025/file/7103444259031cc58051f8c9a4868533-Paper-Conference.pdf) · [Ultralytics AGPL scope](https://www.ultralytics.com/license) + [on-prem answer](https://community.ultralytics.com/t/yolov11-agpl-license-for-on-premises-use/1529) · [D-FINE](https://github.com/Peterande/D-FINE) + [Objects365 caveat](https://github.com/Peterande/D-FINE/issues/357) · [DEIM](https://playground.roboflow.com/models/intellindust-ai-lab/deim)

**Arc detection:** [Improved YOLOv5, SMC 2024](https://doi.org/10.1109/smc54092.2024.10830975) · [YOLOv5 vs v8, ICICCS 2026](https://doi.org/10.1109/iciccs67901.2026.11502582) · [ArcMSF, TIM 2023](https://doi.org/10.1109/tim.2023.3267365) · [Open-AD dataset](https://huggingface.co/datasets/hdong51/Open-AD) · [Roboflow pantograph sets](https://universe.roboflow.com/ebrar-srw3b/pantograph-arcing-x5p78)

**Small objects:** [SAHI](https://obss.github.io/sahi/) · [VisDrone+SAHI, ICONS-IoT 2025](https://doi.org/10.1109/icons-iot65216.2025.11211466) · [resolution study](https://www.mdpi.com/1424-8220/26/23/7396)

**Video / temporal:** [ViViT](https://arxiv.org/abs/2103.15691) · [VideoMAE V2 numbers](https://arxiv.org/html/2405.05584v1) · [ActionFormer](https://arxiv.org/abs/2202.07925) · [Temporal Zoom Networks](https://arxiv.org/html/2511.03943v3)

**Open-set:** [ORE](https://arxiv.org/html/2103.02603v2) · [OW-DETR](https://openaccess.thecvf.com/content/CVPR2022/html/Gupta_OW-DETR_Open-World_Detection_Transformer_CVPR_2022_paper.html) · [UNKAD](https://arxiv.org/html/2208.11641) · [PostMax, ECCV 2024](https://www.ecva.net/papers/eccv_2024/papers_ECCV/papers/01043.pdf)

**Augmentation:** [Structured augmentation strategy](https://arxiv.org/html/2408.17311) · [Albumentations](https://arxiv.org/abs/1809.06839) + [LensFlare/SunFlare docs](https://albumentations.ai/docs/api-reference/albumentations/augmentations/pixel/transforms/)

**VLMs:** [Qwen2.5-VL](https://arxiv.org/abs/2502.13923) · [InternVL3](https://arxiv.org/abs/2504.10479) · [MiniCPM-V 4.5](https://arxiv.org/html/2509.18154) · [MiniCPM-V 4.6](https://huggingface.co/openbmb/MiniCPM-V-4.6/blob/main/README.md)

**Annotation:** [Label Studio](https://github.com/HumanSignal/label-studio/) · [TimelineLabels](https://labelstud.io/tags/timelinelabels) · [active learning docs](https://github.com/HumanSignal/label-studio/blob/develop/docs/source/guide/active_learning.md) · [CVAT/LS/Roboflow comparison](https://habr.com/ru/articles/969000/)

**Internal:** `docs/reference/9.5_OHLMonitoring_v4.pdf` (East Rail YOLOv5 OACS, retraining loop, class distribution) · `ai/pipeline/MODELS.md` (our metrics) · kick-off speaker notes (brightness-baseline failure; EAL F1) · `ai/README.md` §1 (contract gates)
