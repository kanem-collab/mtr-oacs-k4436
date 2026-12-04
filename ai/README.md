# Machine learning — Contract Q115388

```
ai/
  README.md, TODO.md, models.mdc, research-dossier.mdc, tp-sample-identification-plan.mdc
  scripts/       training, eval, VLM, catalog, Label Studio helpers
  labelstudio/   LS configs + section_insulator ML backend
```

**Master doc** for ML on OACS. PS §1.3: reduce OPMS false alarms using **statistics and AI**. Base delivery is a **pilot** (TML+TCL) with architecture **convertible** to other lines (§3.4). Scope: modelling, training, evaluation, release, MLOps, verification. Sources: PS (Issue 2, 24 Oct 2025), tender Q&A (`docs/tender/round_*_qa_*.pdf`), `ai/models.mdc`. Clause refs are PS unless stated.

**Model strategy v1** (4 Dec 2026): [docs/ai/model-strategy/model-strategy.md](../docs/ai/model-strategy/model-strategy.md): per-class detection plan (model, justification, training strategy), generalization/adverse-lighting plan, Label Studio training loop, phasing.

Working taxonomy below until Employer / Engineer approval of design and submissions (§4.1.1, §4.1.2, §13). PS §3.3.19: **≤10 identified data classes**, **≤10 false-positive classes**.

**Class definitions draft (PDF):** [docs/ai/taxonomy/oacs-ai-taxonomy-v0-client-report.pdf](../docs/ai/taxonomy/oacs-ai-taxonomy-v0-client-report.pdf) — regen: `python ai/scripts/build_taxonomy_client_pack.py`. Pack index: [docs/ai/taxonomy/README.md](../docs/ai/taxonomy/README.md). Images: [docs/ai/taxonomy/images/](../docs/ai/taxonomy/images/).  
**Constants:** `ai/oacs_taxonomy.py` · **Label Studio:** `ai/labelstudio/labeling_config_oacs_taxonomy.xml` · **Example picker:** `python ai/scripts/select_taxonomy_examples.py`

---

## Identified data classes (10)

| # | Class | PS / source |
|---|--------|-------------|
| 1 | Normal spark | §3.3.19, App. D — size + OHL equipment (not EAL-only size) |
| 2 | Spark | §3.3.19 |
| 3 | Excessive spark | §3.3.19 |
| 4 | Yellow flame | §3.3.19 — beat EAL on 1–4 |
| 5 | Section insulator | App. D, §5.5.5 |
| 6 | Overlap | App. D, §5.5.5 (contract wording: transition element); ViViT clip context class |
| 7 | Neutral section / phase break | App. D, §5.5.5 |
| 8 | Arc — short duration | §3.3.19 — confirm 燃弧时长 with MTR |
| 9 | Arc — long duration | §3.3.19 |
| 10 | Arc — other | §3.3.19 — catch-all; Employer may rename |

## False-positive classes (10)

| # | Class | PS / source |
|---|--------|-------------|
| 1 | Tunnel paint / label | App. H |
| 2 | Ceiling grid | App. H |
| 3 | Black | App. H |
| 4 | Lighting | App. H |
| 5 | Star | App. H |
| 6 | Cloud | App. H |
| 7 | Sky | App. H |
| 8 | Building | App. H |
| 9 | Glare / reflection | Kodifly v0 — Employer may rename |
| 10 | Other false positive | Kodifly v0 catch-all — Employer may rename |

Further identified classes may include other arc types, duration, and OHL equipment within the cap (§3.3.19). FP names are partly illustrative (App. H); names and approval sit with Employer and the verification workflow.

---

## 1. Model performance and acceptance

| Requirement | PS clause | Detail |
|-------------|-----------|--------|
| General performance data | §5.5.1 | Contractor submits general performance data unless Engineer agrees otherwise. |
| Confusion semantics | §5.5.2 | TP/FP/FN/TN defined for predicted vs actual arc on overhead-line images. |
| Classification metric | §3.3.19, §5.5.3 | **F1 ≥ 0.80** per class (also stated as F1 > 0.80 for all lines in scope). |
| East Rail benchmark | §3.3.19, §5.5.3 | On **normal spark, spark, excessive spark, yellow flame**, exceed **EAL OACS**. |
| Alternative gate | §5.5.3 | F1 > 0.80 on all in-scope lines **or** beat EAL on common spark classes, unless Engineer agrees otherwise. |
| Deployment verification | §5.5.6 | **Model Verification Record:** **F1 > 0.95** on **≥ 2 000** random **processed alarms per line** (TML, TCL). Per sample: model prediction, human observation from source video, human observation from prediction inputs — all with fault ID. |
| Video input | §5.5.4 | Use **source video**; avoid conclusions from undersampled stills (low fps / lost temporal info). |
| Equipment context | §5.5.5, **App. D** | Spark type uses **OHL equipment** (incl. transition element, insulator, overlap, etc.). **EAL:** size only. **OACS:** size **and** equipment; **NormalSpark** includes small spark not covering OHL **or** normal-sized spark **near** OHL. **User-uploaded mapping table**, landmark section, detection. |
| Modalities | §3.3.19 | **Visible light + infrared** — separate training **per model**. |
| Models per line (tender) | R2 §3.3.19 | **One VL + one IR per in-scope line** (TML, TCL); datasets version-controlled per model version. |
| Labelling effort | §3.3.19 | Contractor tagging/labelling; up to **2 000 samples per class**. |
| False-alarm objective | §3.3.19, §5.5.3 | Models and algorithms shall **minimize OPMS fault alarm rate**. |
| Promotion / deploy | R2 Q5(d) | **Held-out verified** eval; **no regression** vs in-service; **blue-green** + **one-click rollback**; per-class F1 (incl. beat EAL on 4 spark classes) before promote. |
| Below-threshold F1 | R2 §3.3.19(a) | Per-class F1 below gate → **block release** / retrain before go-live. |
| UI / API latency | §5.1.2 | Charts, dashboard, API responses **≤ 5 s** unless Engineer agrees otherwise. |

**EAL numbers:** table on printed **page 27** of the PS PDF — read `docs/tender/particular_specification_for_q115388.pdf` §5.5.3 or get from MTR.

**LoA:** §12.7 Date for Commencement; calendar = **LoA + N weeks** (§12.1). LoA not in this repo.

---

## 2. ML service deliverable (§3.3.19)

| Area | PS requirement |
|------|----------------|
| Supply | Configure **AWS services** for workflow, alarm notification, pipeline monitoring, **continuous model training**. |
| Lifecycle | Design, implement, configure, test, commission; **training documentation** for ML models and related functions. |
| Labelling platform | Part of ML service — tagging/labelling and prep for **≥2 models** (visible + IR). |
| MLOps | Adopt MLOps to monitor pipeline and enable continuous training (§3.3.19, §5.4.1). |

---

## 3. Verification workflow and label store

| Requirement | PS clause | Detail |
|-------------|-----------|--------|
| Acknowledge ML result | §3.3.19 | Users verify / acknowledge alarm records **interfered** (influenced) by each ML model. |
| True labels for training | §3.3.19 | Verify default label; **confirm true label** for continuous training **per model**. |
| Verification MMI | §4.2.1 | Query alarms; view/edit/tag; **manual label** alarm records. |
| One-click inference label | §4.2.1 (ML admin) | Label selected records via **one-click ML inference**; batch inference admin and history (job id, time, duration, status, records, output). |
| Centralized history | §5.4.1 | Centralize **all** data-science **models + training information**; **manual** and **inference** labels; automated monitored pipeline; retrain from verified records. |
| Verification audit | §4.1.7; R2 Q5 | Immutable log: **operator ID**, **timestamp**, **action** per verification decision. |
| MMI model charts | §4.2.2; R2 | Per-class **precision/recall/F1**, **confusion matrix**, **F1–confidence curve** — **EAL reference output format** (§5.5.3). |
| Batch → verification | R2 Q5(a) | Nightly batch in Verification Module by **08:00** (hard deadline **noon** §4.5.9); operator reviews **class + confidence**; accept/reject/reclassify. |
| Label store (tender) | R2 Q5 | Versioned labels (Feature Store + S3 snapshots); Model Registry ↔ dataset snapshot. |
| Retrain triggers | R2 Q5(c) | **Configurable** verified-label count threshold, **monthly**, **drift alerts**, performance decline, **manual** from ML module. |

**Codebase (interim):** `True Arc` / `No Arc` / `Uncertain` — `demo/app/server/config.ts`. Demo ViViT OHL classes — `ai/models.mdc`. Sample folder names — context only, not contract ground truth.

**OPMS context:** App. B example — excessive electric arc (燃弧时长). OACS classifies ingested alarm media.

---

## 4. ML-module alarm notifications (§3.3.19(c))

Delivered system shall notify via **MMI pop-up** and **email**, including:

| Notification type | Detail |
|-------------------|--------|
| True alarm follow-up | Notify users when verified alarm is true. |
| Outstanding verification | Monthly reminder for unverified alarms. |
| Location spike | Notify on increased alarm count at a location. |
| Custom logic | User-defined custom alarms. |
| Thresholds | User-configurable in MMI. |
| Location accuracy | Occurrence location in alarm details. |
| Custom rules (tender) | R2 Q2–Q3 | **Rule Builder**: parameters, **aggregations/expressions**, AND/OR; **preview** on history; **version/restore**; nightly **post-batch** + **on-demand** eval. |

---

## 5. Model design (§4.4)

| Requirement | PS clause | Detail |
|-------------|-----------|--------|
| Architecture | §4.4.1 | Optimized **CNN or other**; hyperparameters; minimize false alarms per **Engineer-approved designed metrics**. |
| Techniques | §4.4.2; R2 | **CNN**, **object detection** (incl. **arc localisation**), single/multi-step (**coarse-to-fine**), **stacking** + **learned VL+IR fusion**. |
| Design approval | R2 §4.4.1; §4.1.5 | CV **architecture**, algorithm choice (classify/segment/detect), **designed metrics** — Engineer approval at **System Design**. |
| Evaluation splits | §4.4.3; R2 | **Train / val / test**; **class-stratified**; monitor **per-class F1** during training; must meet §5.5.x. |

---

## 6. Pipeline, training, and algorithms

| Requirement | PS clause | Detail |
|-------------|-----------|--------|
| Preprocessing | §4.5.8; R2 | Video → image sets before labelling; frames at **native OPMS frame rate**; IR **thermal calibration**. |
| Feature engineering | §3.3.19(d), §4.5.8; R2 | **Padding**; augmentation incl. **jitter, crop, noise injection, rotation, colour jitter**. |
| Algorithms (module) | §3.3.19(d), §4.5.5, §4.5.8 | **Classification**, **semantic segmentation**, **object detection** — minimize OPMS fault alarms. |
| Auto retrain | §4.5.8, §5.4.1 | Routine update: **retrain from user-verified labels**. |
| Dashboard analytics | §4.2.1 | F1 curves, confusion matrix, retrain necessity charts, operator labelling activity, exports. |

### §4.5 pipeline (SageMaker-style)

| Subclause | Requirement |
|-----------|-------------|
| §4.5.1 | Summary dashboards: defect alarm **counts and trends**. |
| §4.5.2 | Workflow notifications: follow-up on detected alarms; **outstanding unverified** reminders; notification may attach **data-flow chart**. |
| §4.5.3 | Training environment: **local workstation + SageMaker**; **Python SDK**; **notebooks**; pipeline **execution history**; **cached** pipeline steps. |
| §4.5.4 | Processing jobs: feature engineering, **data validation**, model evaluation, **interpretation** in **containers**; custom images; **Spark** / prebuilt distributed processing images. |
| §4.5.5 | Training jobs: **dockerized** CV training (classification / segmentation / detection). |
| §4.5.6 | **Model registry**: version management, **approval status**, **CI/CD**; package groups **per line + modality (VL/IR)**. |
| §4.5.7 | **Endpoints** + **batch transform** (R2): single-record; **VL + IR parallel**; variants/combinations; dataset-scale batch jobs. |
| §4.5.8–9 | See preprocessing, retrain, and **§6 Batch inference** below. |
| §4.5.10–11 | See **§8 Monitoring** and **§9 External API**. |

---

## 6a. ML module MMI (training and data IO)

| Capability | PS clause | Detail |
|------------|-----------|--------|
| New training job | §4.2.1 | Train new model with **input data configuration**. |
| Training results | §4.2.1 | Filter/sort training jobs: id/name, **model storage**, creation time, duration, status, **deployment status**; **deploy selected model**. |
| Training analytics | §4.2.1 | F1 curve, confusion matrix on training-result datasets. |
| Inference admin | §4.2.1 | One-click and batch inference labelling; historical inference jobs (see §3). |
| Import / export | §4.2.1, §4.3.2 | Import/export alarms incl. **manual labels**, **inference labels**, and **images**. |

---

## 6b. Data path and downstream integration

| Requirement | PS clause | Detail |
|-------------|-----------|--------|
| OPMS → cloud | §4.3.2 (import) | Automatic export of data and video from on-prem OPMS console to **MTR Data Studio AWS S3** data lake. |
| Processed outputs | §3.3.17 | Integrate **processed alarm results and videos** into **MTR data warehouse**. |
| Data Studio | §3.1.10, §5.3.3 | Landing-zone AWS account setup; dashboard/analytics compatible with Data Studio (**no negative impact** on existing Data Studio services). |
| Dashboard platform | R2 §4.2.1 | **Tableau Enterprise**; Employer free-issue **Creator + Explorer** licences. |
| Cloud-agnostic ML | §5.8.1–§5.8.5 | **Containerized** training/inference; portable cloud/on-prem; **on-prem migration** when Engineer confirms (App. I). |

### Dashboard analytics (ML)

| Capability | PS / tender |
|------------|-------------|
| False-alarm probability | §4.3.2 — statistical inference (Engineer-approved method) |
| Label effort | §4.2.1 — dedicated page; daily/monthly; section/line/track filters |
| Ground truth vs prediction | §4.2.1 — weekly/monthly predicted vs verified |
| Retrain signals | §4.2.1 — spark correct/wrong, fault counts, verified-GT % trend |
| Performance forecast | §4.2.1 — forecast **improve vs decline** from verified-GT % change |
| Site adjustment | R2 Q4 — maintenance import (file/manual); **before/after arcing KPIs** (% change); chart reference lines; export |
| FP rate trends | R2 Q5(e) — per line and class |

---

## 7. Batch inference (§4.5.9)

| Step | Requirement |
|------|-------------|
| Ingest | Daily full traffic-day data; cut-off **no earlier than 01:00 next day**; **≥ 800** HD clips of **5 s** duration. |
| Infer | Daily inference on full traffic-day; results in DB **by 08:00** (tender target); **no later than noon** (PS). |

---

## 8. Production monitoring (§4.5.10, §3.3.19(b))

| Monitor | Required |
|---------|----------|
| Single model endpoint | Continuous production quality monitoring. |
| Data quality | e.g. missing data |
| Model quality metrics | e.g. accuracy monitoring |
| Bias drift | Outlier / bias drift |
| Feature attribution drift | Distribution shift |
| Scheduled jobs | Job monitoring |
| MMI reporting | Reports, charts, dashboard from data-science / modelling outputs |
| Eval metrics (tender) | R2 §3.3.19(a) | **Precision, recall, per-class F1** on labelled evaluation set (Model Monitor). |

Scheduled **model retrain** to maintain OACS accuracy (§3.3.19(b)).

---

## 9. External inference API (§4.5.11)

| Requirement | Detail |
|-------------|--------|
| Context | OPMS alarm data may be shared; external parties may host ML endpoints. |
| Contractor | Provide **data connection and API** for external endpoint inference. |
| OACS | Incorporate external results in **Web UI**; ingest **class, confidence, bounding box** (R2 §4.5.11; RBAC/rate limits as designed). |

---

## 10. Programme (PS §12.1, base scope)

Completion of the whole of the Works: **+ 52 weeks** from LoA.

| Item | Milestone | Weeks from LoA |
|------|-----------|----------------|
| 2 | System design — API, MMI, backend (TML) | +4 |
| 3 | System development and UI (TML) | +7 |
| 4 | Implementation, test, integration, maintenance (TML) | +10 |
| 5 | System design — API, MMI, backend (TCL) | +13 |
| 6 | System development and UI (TCL) | +16 |
| 7 | Implementation, test, integration, maintenance (TCL) | +19 |
| 8 | Training plan and material | +46 |
| 9 | Operation manual | +48 |
| 10 | Test and commissioning specification and record | +50 |
| 11 | **Completion of the whole of the Works** | **+52** |

§5.5.6 verification is an acceptance gate alongside later milestones. Early submissions: Master Programme **7 days** from commencement; system design **45 days before** development (§13).

---

## 11. Contract options (not base TML+TCL unless exercised)

| Option | PS | ML note |
|--------|-----|---------|
| 1 | §3.4.1 | Expand OACS + ML to **Light Rail**. |
| 2 | §3.4.2 | Expand to **Kwun Tong Line**. |
| 3 | §3.4.3 | Other lines + migrate existing **East Rail** OACS. |
| 4 | §3.4.4, §12.5 | **Mast-counting** model — optional; if exercised, design **+4w** … completion **+26w** from option confirmation. |

---

## 12. Deliverables adjacent to ML (base contract)

| Item | PS clause | ML relevance |
|------|-----------|--------------|
| Plans / manuals / records | §3.3.15 | Training docs, verification record, commissioning evidence. |
| MTR staff training | §3.3.16; §10 | **≥ 4 h** training; manual covers verification, labelling, ML module (§13 / §10.2 submission timings). |
| Priced ML work (contract) | Schedule of Prices | TML/TCL: **train/eval/fine-tune**, deploy on satisfactory performance, **continuous-retrain** pipelines. |
| Tool licences | §3.3.14 | ML libs / cloud tools through **DLP** (2 years). |
| DLP | §3.3.18 | ML service in scope through **2-year DLP**; Contractor pays **cloud subscription + pay-as-you-go** through DLP. |
| UAT / T&C | §7.1.1, §7.2.1 | Demonstrate PS **§4–§5** incl. F1 gates, daily inference SLA; witnessed UAT. |
| Verification record submit | §13 | **Model Verification Record** due **7 days after all UAT** (approval submission). |

---

## 13. Accuracy in this repo (tender demo — not spark sign-off)

Internal sample / Label Studio training only. **Does not** satisfy §5.5.3 or §5.5.6 for TML/TCL production.

| Model | Task | Metric | Notes |
|-------|------|--------|--------|
| `yolo-section-insulator` | Bbox: section insulator | mAP50 **0.926** | 210 train / 52 val |
| `yolo-neutral-section-crop` | Bbox: neutral section | mAP50 **0.919** | 265 train / 66 val |
| `vivit-ohl-v3` | Overlap / Phase Break / Section Insulator | val acc **0.980** (current best) | Held-out **0.957 / F1 0.958** = `vivit-ohl-v2` test |
| `vivit-side-v1` | Left vs right camera | val acc **0.998** | Auxiliary |
| MiniCPM-V, LocateAnything-3B | Arc / grounding experiments | N/A for contract | `ai/models.mdc` |

No production model here yet reports F1 on the four spark classes or §5.5.6 at 2k alarms/line.

---

## 14. Repo layout (ML)

| Path | Purpose |
|------|---------|
| `ai/scripts/` | Training / eval scripts |
| `models/` | Weights (gitignored; `LOCAL-DATA.md`) |
| `data/` | OPMS media, `data/curated/labels/` (gitignored) |
| `demo/app/server/model.ts`, `config.ts` | Inference hooks |
| `ai/labelstudio/` | Labelling projects |
| `ai/models.mdc` | Training inventory |
| `ai/tp-sample-identification-plan.mdc` | Labelling plan |
| `docs/tender/README.md` | Contract PDF index |
| [docs/reference/9.5_OHLMonitoring_v4.pdf](../docs/reference/9.5_OHLMonitoring_v4.pdf) | EAL background (non-contract) — OPMS + OACS IRSC |
| `ai/TODO.md` | Numbered work list |