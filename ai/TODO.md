# Machine learning work list — OACS (Q115388)

**Maintainer:** Nafis Islam (Nafis2k2)  
**Purpose:** Record dependencies, preparation, modelling, and acceptance tasks for OPMS alarm classification. Mark items complete in place; add dates or links to commits and reports where useful.

---

## 1. Employer and project inputs (prerequisites)

1.1. East Rail OACS reference metrics and a defined comparison method for the four spark classes named in the PS.  
1.2. Specification of the production OPMS feed: file layout, metadata, and whether each clip is visible light, infrared, or both.  
1.3. Approved label schema (up to ten identified data classes and up to ten false-positive classes).  
1.4. Rule for combining left- and right-camera views in a single alarm decision.  
1.5. Confirmation whether arc duration (燃弧时长) from OPMS is authoritative for training and evaluation.

---

## 2. Data preparation

2.1. Confirm local copies of `data/` and `models/` against `LOCAL-DATA.md`.  
2.2. Build the event catalog (`ai/scripts/build_event_catalog.py` → `data/curated/catalog/events.jsonl`).  
2.3. Write and apply a split policy (by line and by date) for training, validation, and hold-out test.  
2.4. List corrupt or zero-byte media and exclude or repair before training.

---

## 3. Visible-light modelling

3.1. Reproduce tender-period overhead-line equipment results (YOLO and ViViT) and record metrics as in `ai/models.mdc`.  
3.2. Establish a non-learned arc baseline (brightness and duration where metadata exists); report false-positive and false-negative rates on a fixed evaluation set.  
3.3. Train a short-clip classifier using both camera views; report per-class F1 on TML and TCL subsets.  
3.4. Export model outputs in a stable `event_id` format for ingestion by the application server.

3.5. After verified labels exist: train the four spark classes required by the PS; meet F1 ≥ 0.80 per class and exceed EAL on those classes when reference data is available.  
3.6. Add false-positive typing once the Employer approves the class list.

---

## 4. Infrared modelling

4.1. Confirm which alarms include infrared footage in the available data.  
4.2. Train a separate infrared model on the same label schema (PS §3.3.19).  
4.3. Define visible–infrared fusion only after each single-modality model is stable on held-out data.

---

## 5. Deployment and acceptance

5.1. Provide a batch inference job suitable for scheduled runs (see Round 2 Q&A).  
5.2. Align prediction storage with `demo/app/server` expectations.  
5.3. Implement retraining on a label-count threshold and on a monthly schedule, as committed in tender Q&A.  
5.4. Prepare the model verification record: at least two thousand processed alarms per line, F1 > 0.95 under §5.5.6.  
5.5. Document each release: training data version, metrics, and known failure modes.

---

## Out of scope unless directed otherwise

- Deployed classification using a vision–language model as the sole decision engine.  
- Supervised spark training that treats sample folder names as ground-truth class labels.