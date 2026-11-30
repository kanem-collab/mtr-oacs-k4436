# Machine learning — Contract Q115388

Scope: modelling, training, evaluation, and release of OPMS alarm classifiers for OACS on the Tuen Ma Line (TML) and Tung Chung Line (TCL). Sources: Particular Specification (PS, Issue 2, 24 Oct 2025), tender Q&A, and internal training records in `docs/models.mdc`. Clause references below are to the PS unless stated otherwise.

---

## 1. Performance required by contract

| Requirement | PS clause | Detail |
|-------------|-----------|--------|
| Classification metric | §3.3.19(a), §5.5.3 | **F1 ≥ 0.80** for each class (training/classification model). |
| East Rail benchmark | §3.3.19(a), §5.5.3 | On **normal spark, spark, excessive spark, yellow flame**, the delivered model shall **exceed EAL OACS** (same four classes). |
| Alternative wording | §5.5.3 | F1 **> 0.80** on all lines in scope, **or** better than EAL on the common classes above, unless the Engineer agrees otherwise. |
| Deployment verification | §5.5.6 | **Model Verification Record:** **F1 > 0.95** (stated as 95% accuracy) on **≥ 2 000** randomly selected **processed alarms per line** (TML and TCL), unless the Engineer agrees otherwise. Record includes predictions and human observation per fault ID. |
| Video input | §5.5.4 | Classify from **source video**; do not rely on undersampled still frames alone. |
| Equipment context | §5.5.5 | Spark typing shall use **nearby overhead-line equipment** (Appendix D; rule-based equipment naming from user mapping and detection). |
| Modalities | §3.3.19 | **Two models:** visible-light footage and **infrared** footage (separate training). |
| Labelling effort | §3.3.19 | Up to **10 identified data classes** and up to **10 false-positive classes**; up to **2 000 tagged samples per class** (Contractor performs tagging/labelling). |
| Retrain | §3.3.19(b), §4.5.8 | Scheduled retrain; monitor data quality, drift, and model metrics. |

**EAL reference numbers:** §5.5.3 states that EAL performance metrics are given in the specification (figure on printed **page 27** of the PS PDF). They do not extract reliably to text; read `docs/tender/particular_specification_for_q115388.pdf` at §5.5.3 or obtain the table from MTR. Until then, treat “beat EAL” as a **relative** gate on the four spark classes, not a fixed F1 in this repository.

**Letter of Acceptance (LoA):** PS §12.7 defines **Date for Commencement** as the LoA date. That date is **not recorded in this repository**. Calendar targets are **LoA + N weeks** (see §12.1 below).

---

## 2. Classes and labels

### 2.1 Mandatory spark classes (EAL-aligned)

These names appear in the PS and must be trained and evaluated:

1. Normal spark  
2. Spark  
3. Excessive spark  
4. Yellow flame  

Further **identified data classes** may include other arc types, **arc duration**, and **OHL equipment**, within the cap of ten classes, subject to Employer approval of the labelling scheme (§3.3.19, §4.1.2).

### 2.2 False-positive classes

Up to **ten** false-positive types; names are **not** fully listed in the PS (see Appendix H for examples). Definition and approval sit with the Employer and the verification workflow.

### 2.3 OPMS upstream

- Example OPMS alarm type in Appendix B: **excessive electric arc** (燃弧时长 / duration-based arcing alarm).  
- OACS ingests OPMS alarm media and applies ML; TP/FP/FN/TN are defined in §5.5.2 with respect to **predicted vs actual electric arc** on overhead-line images.

### 2.4 Labels in this codebase (demo / verification)

| Label set | Values | Where |
|-----------|--------|--------|
| Human verification (app) | `True Arc`, `No Arc`, `Uncertain` | `app/server/config.ts` |
| ViViT clip context (tender demo) | Overlap, Phase Break, Section Insulator | `docs/models.mdc` |
| Sample folder names | e.g. `Neutral Section`, `Overlap`, `Section Insulator` | **Context only** — not contract spark or FP ground truth |

Contract acceptance requires **verifier-confirmed** labels aligned with the approved taxonomy, not folder names from the sample drop.

---

## 3. Programme milestones (PS §12.1, base scope)

All dates are **Date for Commencement +** the offset below. Completion of the whole of the Works is **+ 52 weeks**.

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

Machine-learning deliverables (models, verification record, UAT evidence) align with the later items; **§5.5.6** verification is a acceptance gate, not a separate row in §12.1. Early submissions (e.g. Master Programme **7 days** from commencement, system design **45 days before** development) are listed in PS §13.

---

## 4. Operational ML requirements (selected)

From PS §4.5.9–§4.5.10 (paraphrased; see PDF for exact wording):

- Daily ingestion of a full traffic day’s data (cut-off and volume thresholds stated in PS, including **≥ 800** five-second HD clips per day in §4.5.9).  
- Daily batch inference with results by **no later than noon the next day**.  
- Production monitoring: data quality, model accuracy, drift, scheduled jobs.

Round 1/2 Q&A in `docs/tender/` describe Kodifly’s committed batch schedule, retrain triggers, and Tableau dashboard behaviour.

---

## 5. Accuracy already achieved in this repository (tender work)

These figures come from **internal training on sample/Label Studio data**. They support the **tender demo** (OHL equipment and clip context). They are **not** spark-classifier results and **do not** satisfy §5.5.3 or §5.5.6 for TML/TCL sign-off.

| Model | Task | Reported metric | Notes |
|-------|------|-----------------|--------|
| `yolo-section-insulator` | Bbox: section insulator | mAP50 **0.926** (P 0.914, R 0.887) | 210 train / 52 val images |
| `yolo-neutral-section-crop` | Bbox: neutral section on crops | mAP50 **0.919** (P 0.887, R 0.894) | 265 train / 66 val crops |
| `vivit-ohl-v3` | Clip class: Overlap / Phase Break / Section Insulator | Test acc **0.957**, macro-F1 **0.958** (254 clips) | Val acc 0.980 on best run |
| `vivit-side-v1` | Left vs right camera | Val acc **0.998** | Auxiliary |
| MiniCPM-V-4.6, LocateAnything-3B | Arc / grounding experiments | Not used for contract metrics | Inference-only; see `docs/models.mdc` |

**No trained production model** in the repository yet reports F1 on the four spark classes or on verification-module acceptance (F1 > 0.95 at 2k alarms/line).

---

## 6. Repository layout (ML)

- Scripts: `scripts/`  
- Weights and artefacts: `models/` (gitignored; see `LOCAL-DATA.md`)  
- OPMS media and `data/curated/labels/`: `data/` (gitignored)  
- Application inference hooks: `app/server/model.ts`, `app/server/config.ts`  
- Training inventory and procedures: `docs/models.mdc`  
- Labelling plan: `docs/tp-sample-identification-plan.mdc`  

**Contract PDFs:** `docs/tender/README.md`  
**EAL background (non-contract):** `docs/reference/9.5_OHLMonitoring_v4.pdf`  

**Open work items:** `docs/AI/TODO.md`