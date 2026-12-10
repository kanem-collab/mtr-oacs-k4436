# Integration plan — dual-head spark + verification v5 (16 Dec demo)

**Principles:** Spark dual-head v2.1 is the primary on-screen detector. VLM stays secondary (AI Validation + incorrect-detection LS hints). This phase is **additive**: new JSONL, new frame JPGs, new code paths — no rewriting Gabriel’s catalog rows, human labels, or arc segments in bulk. **Batch pre-bake runs last**, manually, after the live path works. Verification is reached only via **Alarm Queue → Review detection** (`/verify/:event_id`); no sidebar entry.

**Build order:** (1) Python worker + per-model batch scripts → (2) server types/store/routes → (3) VLM + incorrect-flow LS hints (spark-aware) → (4) **Batch AI detection** + alarm-queue staging/import (Admin) → (5) replace `Verification.tsx` UI from prototype → (6) alarm queue columns/filters → (7) Admin retrain schedule + **Retrain AI now** → (8) remove prototype route/menu.

**Alarm queue vs full catalog:** Rescan can build a **large catalog** (`events.jsonl`). The queue hides only events with `metadata.in_alarm_queue === false` (unset = legacy rows still visible). **Replace** import sets false on non-selected rows. **Batch AI detection** stages scores before import (demo: selected sample only, per sprint todo).

**VLM:** Yes — it stays wired. Existing resident worker (`vlm.ts`), `POST /api/events/:id/run-vlm`, queue/admin bulk VLM, and `vlm_predictions.jsonl` batch all remain. After this integration the VLM is **not** removed; it is **demoted** to secondary **AI Validation** on the verification page and to **Label Studio pre-fill** when a reviewer marks a detection incorrect. It does **not** draw spark boxes or set queue tier labels (spark dual-head does that).

---

## Repository tree (add / modify only)

```
mtr-overhead-line-alarm/
├── ai/
│   └── scripts/
│       ├── spark_detect_server.py          A
│       ├── spark_predict_batch.py          A
│       ├── batch_ai_staging.py             A
│       └── retrain_spark_demo.py           A
├── data/curated/
│   ├── catalog/
│   │   └── alarm_queue_staging/              A   (one JSON manifest per batch run)
│   ├── labels/
│   │   └── spark_predictions.jsonl         A   (created by batch; git may omit or ship demo slice)
│   ├── spark_frames/                       A   (runtime JPGs; gitignore if large)
│   └── retraining/
│       ├── schedule.json                     A   (admin-edited cadence + thresholds)
│       └── last-job.json                     A   (written by server while a retrain runs)
├── demo/
│   ├── .env.example                        M
│   ├── README.md                           M
│   └── app/
│       ├── client/src/
│       │   ├── api.ts                      M
│       │   ├── AppShell.tsx                M
│       │   ├── styles.css                  M
│       │   ├── constants.ts                M
│       │   └── pages/
│       │       ├── Admin.tsx                 M
│       │       ├── AlarmQueue.tsx          M
│       │       └── Verification.tsx        M
│       └── server/
│           ├── config.ts                   M
│           ├── types.ts                    M
│           ├── spark.ts                    A
│           ├── batchAi.ts                  A
│           ├── retrain.ts                  M
│           ├── store.ts                    M
│           ├── index.ts                    M
│           ├── exports.ts                  M
│           └── analytics.ts                M
```

After integration, **delete** `demo/app/client/src/pages/VerificationNext.tsx` and its `/verify-next` route (cleanup once `Verification.tsx` owns the UX).

---

## 1. Python — resident spark worker (`spark_detect_server.py`)

Same shape as `ohl_detect_server.py`: one long-lived process, JSON lines on stdin/stdout, model loaded once.

**`emit(obj)`** — Input: dict. Output: none (writes one JSON line + flush to stdout). Used for `ready`, responses, and errors.

**`segments_from_scores(frame_scores, threshold, gap_fill_ms)`** — Input: list of `{frame_index, timestamp_ms, spark_conf}` sorted in time; threshold (default **0.45**); gap bridge **250 ms** (same idea as OHL `smooth_segments`). Output: list of `{start_ms, end_ms, duration_ms, frame_count, max_spark_conf}`. Walks frames in order; opens a run when `spark_conf >= threshold`; closes when below threshold unless the gap to the next above-threshold frame is ≤ 250 ms, then merges.

**`pick_peak_box(all_boxes)`** — Input: every detection box from both sides (`tier`, `spark_conf`, `tier_conf`, `timestamp_ms`, `side`, `box_xyxy`, …). Output: single peak record (highest `spark_conf`, tie-break by `tier_conf`). Drives queue primary tier and inspector default selection.

**`analyze_side(event_id, side, video_path, model, conf, annotated_root)`** — Input: paths and loaded `SparkDualHead`. Reads **every frame** (no stride). Per frame: `predict_frame` from `ai.pipeline.train.spark_dualhead`; store `spark_conf` = max box conf or 0; keep boxes when conf ≥ threshold; write annotated JPG for peak frame and for frames with boxes (under `spark_frames/<event_id>/`). Output: side block matching server `SparkDetectionResult.sides[left|right]` (video path, duration, `frame_scores`, `boxes`, `segments`, `peak`).

**`analyze_event(event_id, videos, conf)`** — Input: `{left?: abs path, right?: abs path}`. Output: full `SparkDetectionResult` JSON (status, model_version `spark-dualhead-v2.1`, summary with `detected`, peak tier, segment count). Clears old JPGs for that event id before write.

**`main` worker loop** — Stdin: `{id, event_id, videos, conf?}`. Stdout: `{event:"ready"}` once; then `{id, ...result}` or `{id, error}`. Reuses `.venv-yolo` (torch + ultralytics already there).

---

## 2. Python — catalogue batch (`spark_predict_batch.py`)

Mirrors `arc_vlm_batch.py`: merge-friendly JSONL, progress lines for humans/scripts.

**`load_existing(out_path)`** — Input: path to `spark_predictions.jsonl`. Output: `dict[event_id, record]` so re-runs do not drop other events.

**`write_all(out_path, preds)`** — Input: full map. Output: rewritten JSONL file.

**`build_manifest_from_catalog(catalog_jsonl)`** — Input: `data/curated/catalog/events.jsonl`. Output: list of `{event_id, videos:{left?,right?}}` with absolute mp4 paths where assets exist.

**`main`** — Loads dual-head once; for each manifest row calls `analyze_event`; prints `PROGRESS i/n event_id`; writes merged `spark_predictions.jsonl`. Usable from CLI **or** called by **Batch AI detection** (below). Not part of normal server startup.

---

## 2b. Python — headless batch orchestrator (`batch_ai_staging.py`)

Optional CLI twin of the Admin **Batch AI detection** button (same outputs, so ops can run without the UI).

**`run_batch(catalog_path, staging_dir, options)`** — Input: `events.jsonl`, output directory, flags `{spark, equipment, vlm, reanalyze}`. For each playable event: call spark `analyze_event`, equipment path (subprocess to worker one-shot or import OHL analyze from a shared function if added later), optional VLM via existing `arc_vlm_batch` manifest slice. **Does not** set `in_alarm_queue`. Writes **`alarm_queue_staging/<batch_id>.json`** (see §15).

**`main`** — `--catalog`, `--out-dir`, `--skip-vlm`, `--only-incomplete`. Prints `PROGRESS` / `DONE`.

---

## 3. Server — config (`config.ts`)

Add paths/constants only: `SPARK_PREDICTIONS_JSONL`, `SPARK_FRAMES_DIR`, `ALARM_QUEUE_STAGING_DIR` (`data/curated/catalog/alarm_queue_staging`), `SPARK_DETECT_PYTHON` (default same as `OHL_DETECT_PYTHON`), `SPARK_DETECT_SERVER_SCRIPT`, `SPARK_DUALHEAD_WEIGHTS` (default `models/experiments/spark-dualhead-yolo/v2.1/dualhead.pt` per `ai/pipeline/paths.py`). Document in `.env.example`.

---

## 4. Server — types (`types.ts`)

Add interfaces parallel to equipment (keep names obvious for a new reader):

- **`SparkDetectionBox`**, **`SparkFrameScore`**, **`SparkDetectionSegment`**, **`SparkAnnotatedFrame`**, **`SparkDetectionResult`** (with `sides`, `summary`, `status`, `error`, thresholds).

Extend **`EventView`** with **`spark_detection: SparkDetectionResult`**.

Extend **`CatalogRecord.metadata`** with optional **`in_alarm_queue?: boolean`** and **`alarm_queue_batch_id?: string`** — default **false** for new catalog rows; only **Import to alarm queue** flips selected events to true.

Leave **`model_prediction`** as VLM-only (`vlm_predictions.jsonl` + `run-vlm`). Do not overload it with YOLO tiers.

Add **`AlarmQueueStagingBatch`**, **`AlarmQueueStagingRow`** — staging manifest types (batch id, timestamps, job status, per-event AI summaries, `selected_for_import`, spark/equipment/vlm status).

---

## 5. Server — spark manager (`spark.ts`)

Clone `equipment.ts` pattern (one class, one export `spark` — no extra abstraction layers).

**`SparkManager.isAvailable()`** — Checks python, script, weights file exist. Output: boolean.

**`SparkManager.analyze(eventId, videos, options?)`** — Input: event id, `{left?,right?}` absolute paths, optional `confidenceThreshold`. Output: `Promise<SparkDetectionResult>`. Spawns/reuses child, assigns request id, writes stdin JSON, parses stdout response.

**`SparkManager.status()`** / **`shutdown()`** — Same responsibilities as equipment manager.

---

## 6. Server — store (`store.ts`)

**`loadSparkDetections()`** — Reads `spark_predictions.jsonl` into `Map<event_id, SparkDetectionResult>`. Called from `load()` alongside equipment and VLM.

**`upsertSparkDetection(eventId, result)`** — Input: full result. Updates map, **appends one line** to JSONL (same append style as equipment upsert — do not rewrite Gabriel’s other label files).

**`toView(rec)`** — Attach `spark_detection` from map or a shared `NOT_ANALYZED_SPARK` default (like `NOT_ANALYZED_EQUIPMENT`).

**`persistSparkDetections()`** — Mirror `persistEquipmentDetections` for `spark_predictions.jsonl`.

**`importAlarmQueueStaging(batchId, eventIds)`** — Input: staging batch id and admin-selected event ids. Merges staged spark/equipment/vlm records into live maps + JSONL files; sets `metadata.in_alarm_queue = true` (and batch id) on chosen catalog rows; clears `in_alarm_queue` on other rows if demo mode **replace queue** is selected. Calls `persistCatalog` + prediction persists; `store.load()` not required. Output: `{imported_count, queue_size}`.

**`deleteEvent` cleanup** — Also drop spark map entry (optional: leave JSONL line stale is OK for demo; document that delete is best-effort).

No changes to how human arc segments or labels are stored unless the user explicitly saves from the UI.

---

## 7. Server — routes (`index.ts`)

**`analyzeSparkOne(view)`** — Input: `EventView`. Resolves playable left/right mp4 paths (reuse existing `analyzableVideos` helper). Calls `spark.analyze`, relativizes annotated frame paths for HTTP media serve, `store.upsertSparkDetection`. Output: updated `EventView`.

**`POST /api/events/:id/run-spark-detection`** — Hero-event live run from verification or admin. 404 if no event; 500 if worker missing; JSON `EventView` on success.

**`POST /api/admin/run-spark-detection`** — Optional bulk over unverified events (same job struct as equipment/VLM jobs: `running`, `processed`, `total`). Not required for demo if batch JSONL is enough.

**`GET /api/admin/spark-detection-status`** — Job flags + `spark.status()`.

**`applyFilters`** — Default list endpoint: unless `?catalog=all`, exclude events with `metadata.in_alarm_queue === false`. Extend `prediction` / spark filters on derived display label (tier / no-arc / not analyzed), not on VLM `Arc`/`No Arc` alone.

**`queueSortValue`** — Allow sort on spark peak confidence or tier if queue column needs it.

---

## 8. Server — exports & analytics (`exports.ts`, `analytics.ts`)

**`exports.ts`** — Include `spark_predictions.jsonl` in admin export bundle (same pattern as `equipment_detections.jsonl`).

**`analytics.ts`** — For “model vs human” tiles, treat **spark** as the primary detector bucket where `spark_detection.summary.detected` is defined; keep VLM metrics separate or label them “AI Validation” so the ML page stays honest per contract wording.

---

## 9. Client — API (`api.ts`)

Mirror equipment types and calls:

- **`SparkDetectionResult`** (copy of server shape).
- **`EventView.spark_detection`**.
- **`runEventSparkDetection(id)`** → `POST .../run-spark-detection`.

---

## 10. Client — constants (`constants.ts`)

**`formatQueueAiLabel(view: EventView): string`** — Input: full event. Output: display string per demo todo, e.g. `Excessive spark · Phase break (neutral section)` or FP class placeholder when no arc segments detected, or `Not analyzed`. Implementation: peak tier from `spark_detection.summary`; append top OHL segment class from `equipment_detection` if present; no arc path uses rules stub until 10-class FP model exists.

**`sparkTierColor(tier)`** — For tags (reuse tier → color map from prototype).

Update **`MODEL_LABELS`** / filter options for non-alerts queue view to use taxonomy tiers + FP names, not VLM `Arc`/`No Arc` only.

---

## 11. Client — Alarm Queue (`AlarmQueue.tsx`)

- **Columns:** Merge “Confidence | Spark label | OHL label” into the contract shape (`Confidence`, combined **AI label** or keep two columns but drive both from `spark_detection` + equipment). Drop separate **human label** column per todo.
- **Filters:** “Non-alerts” selector filters on spark summary (no detection / FP suggestion), not `model_prediction.label === "No Arc"`.
- **Bulk actions:** Add “Run spark detection” for selected rows (calls `runEventSparkDetection`); keep equipment bulk; demote or relabel VLM bulk to “AI Validation (VLM)” so operators know it is not primary spark.
- **Entry:** Only **Review detection** opens `/verify/:id` (already wired); ensure no row-click navigation remains.
- **Copy:** Drop “click row to enter review” helper text if still present.

---

## 12. VLM wiring (secondary — not replaced by spark)

Most of this already exists; integration only **repoints UI copy** and **enriches LS tasks** with spark context.

**Already in repo (no architectural change):**

- **`demo/app/server/vlm.ts`** — resident MiniCPM worker; `analyzeEvent` merges left/right into `ModelPrediction`.
- **`POST /api/events/:id/run-vlm`** / **`POST /api/admin/run-vlm`** / **`GET /api/admin/vlm-status`** — live and bulk analysis.
- **`ai/scripts/arc_vlm_batch.py`** + **`data/curated/labels/vlm_predictions.jsonl`** — pre-demo batch (optional refresh after catalogue changes).
- **`demo/app/server/model.ts`** — `mergeVlmSideResults`, glare / weak-positive filtering.

**Modify `flagIncorrectForRetrain` in `retrain.ts`:**

- **Inputs:** unchanged (`EventView`, reviewer, LS project id/title).
- **Outputs:** unchanged `RetrainRecord`.
- **Behaviour change:** LS `model_summary` / `model_hint` / `arc_window` should describe **spark** as the detection under review (`spark_detection.summary.peak_tier`, peak time, base/tier conf) and cite **VLM** only as validator text (`model_prediction.evidence`, per-side `when`) — not “model said Arc/No Arc” as the primary story. Append incorrect spark tier to `next-batch.jsonl` row (`spark_label`, `spark_model_version`) alongside existing `model_label` (VLM) for downstream training manifests.

**Verification UI:**

- Top bar / inspector: **“AI Validation”** button calls existing `runEventVlm`; card reads `model_prediction.sides` (or event-level label when sides missing).
- No VLM boxes on canvas; no VLM gantt rows except optional “validator note” line in inspector if already analysed.

**Alarm queue:**

- Bulk **“AI Validation (VLM)”** — rename existing bulk VLM action; does not replace **Run spark detection**.

**Disagreement mining (demo-light):** Optional filter later: events where `spark_detection.summary.detected` disagrees with VLM `arc` — not required for 16 Dec if time-constrained; document as follow-up in Admin retrain card tooltip.

---

## 13. Client — Verification (`Verification.tsx`)

Replace the cluttered layout with the **v5 zones** from `VerificationV5Mockup.tsx` (frozen at `/verify-mockup`), but wire **real data** in `Verification.tsx` and **existing APIs** (`fetchEvent`, `saveSegments`, `recordVerdict`, comments, Label Studio project from hook).

**Data loading (keep existing hooks, extend mapping):**

- Videos: `left_mp4` / `right_mp4` via existing media URL helper.
- Gantt + inspector: built from `event.spark_detection` and `event.equipment_detection`, not mock arrays.
- **Suggested arc segments:** On first open, if `arc_segments` is empty and spark has segments, show them as **suggested** on the control timeline (distinct style); **Accept** copies into editable `segments` state (does not auto-save).
- **AI Validation card:** `runEventVlm` + `model_prediction.sides` text; label UI “AI Validation”, not primary spark.
- **Run spark detection** button (hero events): `runEventSparkDetection`, refresh event.
- **Equipment overlay:** Reuse current hold-last-box logic from existing `Verification.tsx` canvas path; map boxes with letterbox rect.
- **Verdict row:** `recordVerdict` immediately (already on server); Correct / Incorrect → LS link using existing retrain flow + `LabelStudioProjectSelect` project id.
- **Save:** Still persists human arc segments + label only (unchanged contract).

**Functions stay in this file** unless the file grows unwieldy; only then split **`VerificationGantt.tsx`** and **`VerificationInspector.tsx`** in the same `pages/` folder (each holds a full zone, not one-liner helpers).

**Remove** dependence on prototype mocks (`EQ_BOXES`, fake event id).

---

## 14. Client — shell & styles (`AppShell.tsx`, `styles.css`)

- Remove menu items for **Verification** and **Verification (next)**.
- Keep route **`/verify/:id`** (and redirect bare `/verify` to queue or first event — current behavior).
- Move `vp-*` / gantt / inspector rules from the prototype section into shared verification styles; drop duplicate old verification timeline CSS that the new page replaces.

---

## 15. Admin — **Batch AI detection** and alarm-queue import (`batchAi.ts` + `Admin.tsx`)

One admin workflow to score **all catalog clips** and **stage** which events enter the alarm queue (matches upload staging → import, and the sprint item to pre-compute predictions before narrowing the demo queue).

### 15.1 Server — `batchAi.ts`

**`batchAiJob` state** — In-memory + mirrored in staging manifest: `{running, batch_id, total, processed, current_event_id, started_at, finished_at, error, options}`.

**`startBatchAiDetection(store, options)`** — Input: `{runSpark: true, runEquipment: true, runVlm: false, reanalyze: false, source: "catalog"}`. Collects all `store.catalog` events with playable mp4 (both sides or either — same rule as existing analyzers). For each event sequentially: `analyzeSparkOne`, equipment analyze, optional `analyzeOne` (VLM). After each event, append/update row in staging JSON under `ALARM_QUEUE_STAGING_DIR/<batch_id>.json` with summaries (`formatQueueAiLabel`-equivalent fields: tier, confidences, OHL class, VLM arc if run). Writes prediction payloads to **staging subfiles** `staging/<batch_id>/spark.jsonl` (append per event) so live `spark_predictions.jsonl` is untouched until import. Responds immediately to HTTP; work continues in background (same pattern as `run-vlm` admin job).

**`getLatestStagingBatch()`** / **`readStagingBatch(batchId)`** — Load manifest for Admin table.

**`updateStagingSelection(batchId, eventId, selected)`** — Toggle `selected_for_import` on rows (admin checkboxes).

**`importStagingToAlarmQueue(batchId, mode)`** — Input: `mode: "merge" | "replace"`. Calls `store.importAlarmQueueStaging`. Marks batch `status: imported`. Logs activity `import_alarm_queue_staging`.

**`defaultStagingSelection(row)`** — Input: staging row AI summaries. Output: boolean — default **true** for spark-detected alerts, **false** for non-alerts (supports demo “non-alerts” pool without putting them in queue until operator opts in).

### 15.2 Server — routes (`index.ts`)

**`POST /api/admin/batch-ai-detection`** — Body: `{ spark?, equipment?, vlm?, reanalyze? }`. Starts job; 409 if already running.

**`GET /api/admin/batch-ai-detection-status`** — Job progress + latest `batch_id`.

**`GET /api/admin/alarm-queue-staging/:batchId`** — Full manifest + rows for review table.

**`PATCH /api/admin/alarm-queue-staging/:batchId`** — Body: `{ selections: { event_id, selected }[] }`.

**`POST /api/admin/alarm-queue-staging/:batchId/import`** — Body: `{ mode: "merge" | "replace" }`. Commits to live queue + label JSONL files.

### 15.3 Client — `Admin.tsx`

New card **“Batch AI detection”** (above or beside retraining):

- Short copy: runs spark + OHL (+ optional VLM) on **every event in the catalog**; results stay **staged** until you import.
- Checkboxes: Spark (default on), OHL (default on), VLM validator (default off for speed).
- **Run batch AI detection** — starts job; progress bar from status poll.
- When complete: table of staged events — columns Event ID, AI label (tier · OHL), confidence, spark/OHL/VLM status, **Import** checkbox (pre-ticked per alert/non-alert rule).
- Buttons: **Select all alerts** / **Select none**; **Import to alarm queue** (merge vs replace radio — replace clears `in_alarm_queue` on events not in selection, for demo sample-only queue).
- Link: “Open alarm queue” after import.

### 15.4 Client — `api.ts`

**`startBatchAiDetection(opts)`**, **`fetchBatchAiStatus()`**, **`fetchAlarmQueueStaging(batchId)`**, **`patchAlarmQueueStaging(batchId, selections)`**, **`importAlarmQueueStaging(batchId, mode)`**.

### 15.5 CLI alternative

**`batch_ai_staging.py`** — Same manifest format as server job; use for long overnight runs. Admin import can load the latest manifest from disk on server restart (`GET` lists batches in `alarm_queue_staging/`).

---

## 16. Admin — retrain schedule and **Retrain AI now** (`Admin.tsx` + server)

Demo goal: show the **continuous retraining loop** from the contract (manual kick + scheduled cadence + label threshold), without building a full MLOps platform. One background job at a time; status visible in Admin.

### 16.1 Python — `retrain_spark_demo.py`

Single entry point the Node server spawns (same pattern as detector workers, but **one-shot**, not resident).

**`count_training_signals(repo_root)`** — Reads `human_labels.jsonl`, `arc_segments.jsonl`, `retraining/next-batch.jsonl`. Output: `{verified_labels, arc_positives, incorrect_flags}` for readiness display.

**`build_spark_training_manifest(repo_root, out_path)`** — Input: label files + catalog. Output: JSONL manifest compatible with existing Admin export `training_manifest.jsonl` shape (or writes directly under `data/curated/retraining/manifest.jsonl`). Only verified / incorrect-flagged rows; no catalog mutation.

**`run_spark_train(manifest_path, device, smoke: bool)`** — Invokes existing recipe: `python -m ai.pipeline train spark-dualhead --device N` (or `--smoke` for demo dry-runs). Output: writes candidate weights under a **versioned subfolder** (e.g. `ai/models/spark-dualhead-yolo/v2.1-candidate-<iso-date>/dualhead.pt`) and a small **`metrics.json`** (val tier accuracy / box IoU if available from trainer logs). Does **not** overwrite production `dualhead.pt` until an explicit promote step (demo: manual copy or future Admin “Promote” button — out of scope unless time allows).

**`main`** — CLI: `--smoke`, `--device`, `--manifest`. Prints `PROGRESS` / `DONE` / `ERROR` lines to stdout for the server to parse into `last-job.json`.

### 16.2 Server — extend `retrain.ts` (same file as LS incorrect flow)

**`readRetrainSchedule()`** / **`writeRetrainSchedule(schedule)`** — Input/output: `RetrainSchedule` object persisted in `data/curated/retraining/schedule.json`. Fields: `enabled` (bool), `interval_days` (number, default 30), `min_verified_labels` (number, reuse analytics readiness target), `run_when_ready` (bool — fire when label count crosses threshold), `last_scheduled_check_at`, `next_run_at` (ISO strings).

**`readRetrainJob()`** / **`writeRetrainJob(job)`** — `last-job.json`: `{running, started_at, finished_at, pid, exit_code, log_tail, smoke, triggered_by: "manual" | "schedule" | "threshold", error}`.

**`getRetrainStatus(store)`** — Output: `{schedule, job, readiness, queued_incorrect_count}` where readiness comes from existing analytics readiness helpers (same numbers as Model Performance page).

**`startRetrainJob(options)`** — Input: `{smoke?: boolean, triggeredBy: string}`. If `job.running`, throw. Spawns `retrain_spark_demo.py` detached with stdout/stderr appended to `data/curated/retraining/last-job.log`, updates `last-job.json`. On exit, log activity `retrain_spark` success/failure. Does not block HTTP thread (fire-and-forget child + `child.on("exit")`).

**`maybeRunScheduledRetrain(store)`** — Called on server boot and every hour via `setInterval` in `index.ts`. If `schedule.enabled` and now ≥ `next_run_at`, or `run_when_ready` and readiness.ready and not run since last success, call `startRetrainJob({ triggeredBy: "schedule" })` then bump `next_run_at` by `interval_days`.

### 16.3 Server — routes (`index.ts`)

**`GET /api/admin/retrain-status`** — Returns `getRetrainStatus()`.

**`PUT /api/admin/retrain-schedule`** — Body: partial `RetrainSchedule`; validates numbers ≥ 1; writes file; recomputes `next_run_at`.

**`POST /api/admin/retrain-now`** — Body: optional `{ smoke: true }`. Starts manual job; 409 if already running.

No automatic **promote to production** in this slice — demo narrative: “candidate trained; F1 gate + blue-green” stays on Model Performance / README text until delivery phase.

### 16.4 Client — `Admin.tsx`

New card **“AI retraining (spark dual-head)”**:

- Shows readiness progress (same targets as Model Performance — call `GET /api/admin/retrain-status` or reuse `fetchPerformance` + retrain endpoint).
- **Schedule:** toggle enabled, number inputs for interval (days) and min verified labels, switch “also run when readiness threshold met”.
- **Retrain AI now** primary button; secondary **“Smoke retrain (quick)”** sets `smoke: true`.
- Job panel: running spinner, last finished time, last error, tail of log (poll status every 5s while `running`).
- Short note: incorrect detections queue via Verification → `next-batch.jsonl`; VLM fills LS hints; full train uses verified labels + manifest.

### 16.5 Client — `api.ts`

**`fetchRetrainStatus()`**, **`updateRetrainSchedule(schedule)`**, **`runRetrainNow({ smoke? })`** — thin wrappers for the routes above.

### 16.6 Types (`types.ts`)

**`RetrainSchedule`**, **`RetrainJobStatus`** — shared between server and client (duplicate interface in `api.ts` as today for other types).

---

## 17. Demo docs (`demo/README.md`)

Short operator notes: spark worker env, **Batch AI detection → stage → import** vs single-event **Run spark detection**, where JPGs land, that VLM is validation-only, and that the alarm queue is the `in_alarm_queue` subset of the catalog.

---

## What we explicitly do **not** do in this integration

- No new npm/python packages beyond existing YOLO venv.
- No `spark/utils/` or `lib/verification/helpers/` with single functions.
- No sidebar verification tab.
- No mutating `events.jsonl` or live prediction JSONL during **batch AI detection** — only on explicit **Import to alarm queue** (and rescan/import uploads as today). Human labels never bulk-overwritten.
- No VLM-driven spark boxes or tiers on screen.
- No removing or disabling the VLM worker — only changing what the UI treats as primary.
- No automatic production weight swap or blue-green deploy from Admin (candidate train + status only for demo).
- No git backup/tag step in this plan (row-replacement phase only, per earlier decision).

---

## Verification checklist (before batch bake)

1. Open queue → **Review detection** → page loads real clips.
2. Spark gantt bars and peak frame gallery match pre-baked or live-run JSON for one hero event.
3. Suggested segment → Accept → Save writes `arc_segments.jsonl` only after user action.
4. **AI Validation (VLM)** button updates validator card only; queue tier unchanged.
5. Incorrect → LS opens MTR_demo task with spark + VLM hint fields; `next-batch.jsonl` append; catalog unchanged.
6. Admin → **Batch AI detection** on full catalog → staging table fills → import selected sample events → alarm queue shows only imported rows with tier labels.
7. Admin → set schedule → **Retrain AI now** (smoke) shows `running` then `finished` in status panel.
8. Optional: `batch_ai_staging.py` or `spark_predict_batch.py` CLI produces the same staging manifest without the UI.