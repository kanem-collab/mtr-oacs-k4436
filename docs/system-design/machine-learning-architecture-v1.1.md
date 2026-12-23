# OACS Machine Learning — System Architecture Document

Contract Q115388 · Tuen Ma Line (TML) and Tung Chung Line (TCL). Version 1.1. 23 December 2026.

## 1. Introduction

This document defines the machine learning deliverables for the Overhead Line Alarm Classification System (OACS):

1. The artificial intelligence (AI) backend that scores Overhead Line Pantograph Monitoring system (OPMS) alarms.
2. The training and retraining pipeline, and the model architecture.

The production stack is an arc timeline model on every frame of the clip, an RF-DETR detector with a DINOv2 visual encoder, a clip classifier on the whole clip, then fusion, mapping-table rules, and arc level. The production detector is RF-DETR with a DINOv2 visual encoder. YOLO is used for Label Studio retraining only. Pantograph instance segmentation is part of the RF-DETR stack. Temporal class 7 decisions use consecutive-frame RF-DETR detections and DINOv2 features. This document specifies that production stack.

The main OACS backend is the central backend. The AI backend reads clips and alarm records after the central backend has copied them into contract storage.

---

## 2. Deliverables

| Item | Deliverable | Summary |
| --- | --- | --- |
| 2.1 | AI backend | 1. Provide a FastAPI control plane and Docker orchestration for machine learning operations toward the main OACS backend. 2. Cover clip availability after the central backend copies clips into contract storage, production inference and scoring, and production model monitoring. 3. Cover pipeline job orchestration and containerized portable hosting. 4. Expose platform API integration for machine learning fields, job metadata, and processed outputs. |
| 2.2 | Training and retraining pipeline | 1. Deliver an end-to-end flow from tagging and labelling through dataset preparation. 2. Implement processing and training inside containers, including feature engineering and distributed processing. 3. Define model registry semantics and training artefacts promoted through item **2.1.4**. |
| 2.3 | Model architecture | 1. Specify the arc timeline model, RF-DETR detector with DINOv2 visual encoder, pantograph instance segmentation, whole-clip classifier, and temporal class 7 methods. 2. Publish the ten identified and ten false-positive class names and overhead line equipment naming rules. 3. Meet evaluation rules and Model Verification Record requirements. |

### 2.1 AI backend

The AI backend uses **FastAPI** as the HTTP Application Programming Interface (API) control plane for machine learning operations, including a **job scheduler** that enqueues recurring and on-demand work. It integrates with the main OACS backend for alarm and clip references, machine learning suggestions, job status, and job-completion callbacks. Inference, training, monitoring, and batch workloads run in **Docker** containers with pinned dependencies on local workstations and on-premises hosts.

| Item | Function | Summary |
| --- | --- | --- |
| 2.1.1 | Data ingest and clip availability | 1. Read clips and alarm records that the central backend has already landed in contract storage. 2. Pre-process landed clips (container, frame rate, folders) before labelling and model scoring. 3. Per calendar `date` and railway line (Tuen Ma Line or Tung Chung Line): at least 800 clips on disk by 01:00 the next day, then start daily batch scoring. 4. Finish daily inference by noon the next day. |
| 2.1.2 | Production inference and scoring | 1. Run scheduled batch and on-demand inference on full source video. 2. Support multi-model endpoint serving and inference jobs on selected alarms. 3. Complete daily traffic-hour scoring with results available by noon the next day. 4. Return layered machine learning suggestions and inference job outputs to the platform. 5. Score every frame of the clip. |
| 2.1.3 | Production model monitoring | 1. Continuously monitor production machine learning model quality on the single production model endpoint. 2. Run scheduled monitoring jobs for data quality, bias drift, feature-attribution drift, and pipeline job health. 3. Publish metrics and data-science reporting outputs, including reports and charts derived from modelling results, for the main backend and Man Machine Interface to surface in dashboards. |
| 2.1.4 | Pipeline job orchestration | 1. Submit, track, and manage processing, training, registry, and deployment jobs. 2. Support processing workloads including feature engineering and distributed processing containers. 3. Manage model versions, approval status, and promotion to the production endpoint. 4. Schedule retrain from user-verified records. 5. Centralize training and labelling job history, including manually labelled and inference-labelled alarm records. 6. Enable automated, monitored pipeline execution and continuous training from verified labels. |
| 2.1.5 | Containerized execution and portable hosting | 1. Run inference, monitoring, processing, and training workloads in Docker images with pinned dependencies. 2. Execute on local workstations and on-premises hosts. 3. Supply portable execution environments for pipeline and training workloads. |
| 2.1.6 | OACS platform API integration | 1. Expose HTTP APIs toward the main backend for machine learning module outputs, including suggestions that support acknowledge-and-verify workflows for continuous training. 2. Accept alarm and clip references and return training and inference job metadata and deployment status. 3. Provide predefined dataset field combinations with retrieve-create-update-delete semantics from the data dictionary. 4. Use secure communication between the AI backend and the main backend. 5. Protect exposed endpoints from abusive call patterns. |

#### 2.1.0 Application Programming Interface conventions

The artificial intelligence backend exposes Hypertext Transfer Protocol (HTTP) resources under a versioned prefix, defaulting to `/api/v1/ml` on the machine learning service host. The main Overhead Line Alarm Classification System (OACS) application server calls these resources with a service credential; end users authenticate to the main backend, which enforces role-based access before proxying machine learning requests. Request and response bodies use JavaScript Object Notation (JSON). Timestamps are in Coordinated Universal Time (UTC). List endpoints support `limit`, `offset`, and filter parameters matching the field combinations.

| Concern | Implementation |
| -------- | ---------------- |
| Transport security | Transport Layer Security (TLS) 1.2 or higher between the main backend and the artificial intelligence backend. |
| Authentication | Bearer token or mutual TLS. |
| Rate limiting | Per-client quotas on the machine learning service; HTTP `429 Too Many Requests` when exceeded. |
| Idempotency | `Idempotency-Key` header on `POST` job-creation requests. Repeated submissions with the same key resolve to a single job and the original response. |

---

#### 2.1.1 Data ingest and clip availability

This section covers reading of landed alarm rows and five-second high-definition clips, pre-processing of those clips, and readiness checks before daily batch scoring. OPMS alarm rows and paired clips land in contract storage. The main OACS database holds the alarm records. Landed-clip and pre-process progress is tracked per calendar `date` and `line` (Tuen Ma Line = `TML`, Tung Chung Line = `TCL`).

**Implementation**

- The **job scheduler** (item **2.1.4**) enqueues a **landed-clip readiness** Docker worker for each (`date`, `line`). The worker reads alarm fields and five-second high-definition clip files that the central backend has already copied into contract storage.
- The control plane stores one **landed-clip** row per (`date`, `line`): `clip_minimum` (default `800`), `clip_count_on_disk`, `landed_at`, `preprocess_finished_at`, `clip_storage_uri`, `status` (`awaiting_landing` \| `preprocessing` \| `clips_ready` \| `batch_scoring_queued` \| `failed`).
- A **clip pre-processing** Docker job (item **2.1.4**) normalises container format, frame rate, and directory layout on the landed files.
- When `clip_count_on_disk >= clip_minimum` and local time is on or after 01:00 on the calendar day after `date`, status becomes `clips_ready` and the scheduler enqueues the **daily batch scoring** job (item **2.1.2**) for the same (`date`, `line`).
- The job scheduler and Docker worker read landed clips, run pre-processing, wait until **800** clips are on disk and local time is on or after **01:00**, then start batch scoring. Daily inference finishes by noon the next day.
- Landed-clip state per (`date`, `line`) is stored as `clip_count_on_disk`, `clip_minimum`, `landed_at`, `preprocess_finished_at`, `clip_storage_uri`, and `status`. Selected fields may be mirrored on the main OACS API.

**AI backend input contract**

For each alarm the AI backend receives from the central backend:

- clip files
- alarm identifier
- timestamp
- track
- Tension Length, when already known
- chainage, when already known
- any mapping-table lookup the central backend has already resolved

---

#### 2.1.2 Production inference and scoring

This section covers **daily batch scoring** over landed OPMS clips and **on-demand scoring** on operator-selected alarms, and returning **suggestions** to the main backend.

**Implementation**

- **Daily batch scoring:** For a landed-clip row in `clips_ready`, scoring workers read every frame of the five-second high-definition clip and emit one machine learning **suggestion** per OPMS alarm.
- **On-demand scoring:** The main backend passes a list of `alarm_id` values after Man Machine Interface (MMI) selection.
- **Production endpoint:** A long-lived inference container serves `predict`; FastAPI fronts batch workers and online calls and can host multiple model variants on one endpoint.
- Daily batch scoring finishes before noon local time on the calendar day after `date`.

**Application Programming Interface**

| Method | Path | Purpose |
| ------ | ---- | ------- |
| `POST` | `/api/v1/ml/inference/jobs` | Create **daily batch scoring** (`date`, `line`) or **on-demand scoring** (`alarm_ids`) job (`job_type`, `model_variant_ids`). |
| `GET` | `/api/v1/ml/inference/jobs` | List jobs with filters (`status`, `created_after`, `job_type`). |
| `GET` | `/api/v1/ml/inference/jobs/{job_id}` | Job name, timestamps, duration, status, model variants used. |
| `GET` | `/api/v1/ml/inference/jobs/{job_id}/alarms` | Paginated OPMS alarms scored in this job. |
| `GET` | `/api/v1/ml/inference/jobs/{job_id}/outputs` | Aggregate scoring output for the job. |
| `POST` | `/api/v1/ml/inference/predict` | Synchronous single-clip or small-batch predict against the production endpoint (`clip_uri`, `alarm_id`). |
| `GET` | `/api/v1/ml/suggestions` | Query suggestions by `alarm_id`, `inference_job_id`, or time range for the main backend to persist. |

**Suggestion object (layered fields):** `alarm_id`, `spark_class` (classes 1–4), `equipment_class` (classes 5–7 when known), `equipment_id`, `duration_ms`, `arc_level` (classes 8–10: Arc Level 1, Arc Level 2, Arc Level 3), `residual_arc` (a residual arc on the contact wire or conductor rail that remains after classes 1–10 are applied, recorded as spark on the contact wire or conductor rail), `false_alarm_class` (when no arc is present), `confidence` for each returned field, `model_version`, `full_clip_scored` (boolean), `tension_length` when the AI backend resolved it from chainage and the mapping table, `artifact_uris` (supporting frame or clip reference), `uncertain` flag, `scored_at`.

**AI backend output contract**

For each alarm the AI backend returns spark class, equipment class, equipment identifier suggestion, Tension Length when known, arc duration in milliseconds, arc level, residual arc recorded as spark on the contact wire or conductor rail when a residual arc remains after classes 1–10 are applied, false-alarm class when applicable, confidence scores, model version, and supporting image or video references. Timestamp, track, and chainage stay on the central backend record unless the AI backend has read chainage from the clip.

---

#### 2.1.3 Production model monitoring

This section covers continuous quality checks on the production model endpoint, scheduled drift and job-health workers, and publication of metrics and reports for the main backend and MMI.

**Implementation**

- A lightweight process on the production endpoint records latency, errors, and live model quality on that endpoint.
- The job scheduler enqueues drift Docker workers that compare live suggestion distributions to baselines (missing fields, outliers, feature shift).
- Job health monitoring tracks whether landed-clip readiness, daily batch scoring, training, and drift jobs finish.
- The artificial intelligence backend writes metric time series and report tables; the main backend and MMI draw charts from those tables.
- Published metrics include held-out test metrics and metrics after verification of live alarms, split by spark class and by equipment class. F1 score is included. The AI backend also publishes model quality, data quality, bias drift, and feature-attribution drift.

**Application Programming Interface**

| Method | Path | Purpose |
| ------ | ---- | ------- |
| `GET` | `/api/v1/ml/monitoring/endpoint-health` | Continuous endpoint metrics (availability, error fraction, latency percentiles). |
| `POST` | `/api/v1/ml/monitoring/jobs` | Trigger an on-demand monitoring job. `monitor_type` is `data_quality`, `bias_drift`, `feature_drift`, or `job_health`. |
| `GET` | `/api/v1/ml/monitoring/jobs/{job_id}` | Job status and summary statistics. |
| `GET` | `/api/v1/ml/monitoring/metrics` | Query metric series (`metric_name`, `from`, `to`, `granularity`). |
| `GET` | `/api/v1/ml/monitoring/reports` | List data-science reports available to the MMI (`report_type`, time filters). |
| `GET` | `/api/v1/ml/monitoring/reports/{report_id}` | Return chart configuration and tabular series (for example accuracy trend, confusion counts). |

---

#### 2.1.4 Pipeline job orchestration

This section covers the job scheduler, processing and training jobs, the model registry, deployment promotion, MLOps history, and retrain from verified labels in the main OACS database.

**Implementation**

- The **job scheduler** runs inside the FastAPI control plane, or in a separate scheduler container in the same stack. It stores configured timers for landed-clip readiness, daily batch scoring, drift checks, verified-label retrain, and job-health polling, and enqueues the matching Docker workers.
- The FastAPI service persists job metadata in a dedicated MLOps store (relational or document) while containers run the training pipeline entrypoints for processing, training, evaluation, and model registry writes.
- **Processing jobs** run feature engineering, validation, and optional Apache Spark steps from pipeline specs.
- **Training jobs** take dataset configuration from the main backend (classes, splits) and expose training id, duration, and status to the MMI.
- **Model registry** stores versioned weights with approval state; promotion switches the production endpoint after approval rules pass.
- **Retrain** timers pull verified alarm labels from the main backend and start training jobs on the configured schedule. After a detection is marked incorrect and the corrected label is stored, that verified label enters the AI backend retrain queue.
- Job history links each training run to manually labelled and inference-labelled alarms.

**Application Programming Interface**

| Method | Path | Purpose |
| ------ | ---- | ------- |
| `POST` | `/api/v1/ml/processing/jobs` | Start processing or feature-engineering container (`pipeline_spec_id`, `input_uris`). |
| `POST` | `/api/v1/ml/training/jobs` | Start training (`dataset_id`, `hyperparameters`, `notes`). |
| `GET` | `/api/v1/ml/training/jobs` | List training jobs with filters. |
| `GET` | `/api/v1/ml/training/jobs/{job_id}` | Training id, name, timestamps, duration, status, deployment status. |
| `GET` | `/api/v1/ml/training/jobs/{job_id}/metrics` | Evaluation metrics (F1, confusion inputs) for MMI training views. |
| `GET` | `/api/v1/ml/models` | List registered model versions and approval state. |
| `POST` | `/api/v1/ml/models/{model_version_id}/promote` | Request promotion to production pending approval rules. |
| `POST` | `/api/v1/ml/retrain/schedules` | Configure automatic retrain (`schedule`, `source`: verified labels). |
| `POST` | `/api/v1/ml/retrain/trigger` | Retrain from verified records. |

---

#### 2.1.5 Containerized execution and portable hosting

This section covers Docker images and on-premises execution for inference, monitoring, processing, and training.

**Implementation**

- Each workload type has a versioned container image (inference, training, processing, monitoring) built from continuous integration with immutable tags; trained weights register through the model registry in item **2.1.4**.
- The control plane mounts read-only model weights, scratch space, and read-only `clip_storage_uri` from the landed-clip row for that (`date`, `line`).
- Python workloads execute on local workstations for development and on-premises hosts for production.
- The same images deploy to on-premises hardware with unchanged application source.

**Application Programming Interface**

| Method | Path | Purpose |
| ------ | ---- | ------- |
| `GET` | `/api/v1/ml/health` | Liveness of the FastAPI control plane. |
| `GET` | `/api/v1/ml/ready` | Readiness including connectivity to job runner, registry, and storage. |
| `GET` | `/api/v1/ml/runtime/images` | List pinned image digests per workload role for audit. |

Operational deployment (Kubernetes, Docker Compose, or a specified orchestrator) is documented in the delivery runbook alongside the container images above.

---

#### 2.1.6 OACS platform Application Programming Interface integration

This section covers how the main backend calls the APIs in **2.1.1**–**2.1.5**: operators use the main backend and MMI; the main backend holds retrieve-create-update-delete access to machine learning fields and job metadata.

**Implementation**

- The main OACS application server maps MMI actions to the machine learning paths in items **2.1.2**–**2.1.4** and persists suggestions, labels, and job rows in the primary application database.
- Field combinations exposed to integrators follow the data dictionary (alarm identifiers, clip uniform resource identifiers, suggestion payloads, training job attributes).
- Acknowledge-and-verify workflows in the MMI update verified labels in the main database; the main backend notifies the artificial intelligence backend through retrain triggers and dataset export endpoints described in item **2.1.4**.
- External processed-data consumers use the main OACS API module. Machine learning fields reach those consumers through the main backend.

**Application Programming Interface**

The resources in items **2.1.1**–**2.1.5** constitute the integration contract. The following cross-cutting rules apply to all `GET`, `POST`, `PUT`, `PATCH`, and `DELETE` operations:

- **Create:** `POST` on job and dataset resources used for machine learning operations.
- **Read:** `GET` on jobs, suggestions, models, metrics, reports, and export status fields.
- **Update:** `PATCH` or `PUT` on job rows and approval status where applicable.
- **Delete:** `DELETE` on cancellable jobs still in `queued` state (soft-delete with audit retained).

**Webhook (callback) optional pattern:** `POST` from the artificial intelligence backend to a main-backend URL registered at deploy time (`job_id`, `status`, `completed_at`, `result_uri`). The application server then receives push updates for MMI-visible job state.

---

### 2.2 Training and retraining pipeline

The training and retraining pipeline deliverable comprises Python entrypoints, curated datasets, container images, and training artefacts (versioned model weights, metrics, and evaluation plots). The artificial intelligence backend schedules pipeline jobs through item **2.1.4**, which also hosts the **model registry**: the versioned store of trained weights, approval state, and production promotion pointers described in that section. This section describes tagging and labelling to the class lists and sample ceilings, how verified annotations become training data, how training runs execute, and how training artefacts are written into the model registry before production promotion.

| Item | Function | Summary |
| --- | --- | --- |
| 2.2.1 | Tagging, labelling, and curated datasets | 1. Tagging and labelling for OPMS footage to the class lists and sample ceilings. 2. Annotation projects on Label Studio or a labelling platform fed by OPMS clips landed in item **2.1.1**. 3. Curated dataset manifests with stable naming, consumed by the training pipeline for preparation and training runs. 4. Links between each label and its source alarm and clip for machine learning operations audit. |
| 2.2.2 | Pre-processing, processing, and training execution | 1. Pre-process video before labelling and training, including feature engineering with image padding and image augmentation. 2. Run processing jobs for validation, feature engineering, evaluation, and interpretation inside customised containers, including optional Apache Spark workloads. 3. Execute training on local workstations and on-premises hosts with the same Python entrypoints. 4. Track pipeline step history and cache designated steps for reproducible re-runs. 5. Package training in dockerised images using detection, classification, segmentation, and clip-level algorithms selected in item **2.3**. |
| 2.2.3 | Model registry artefacts and promotion inputs | 1. Emit versioned weights, metrics files, and evaluation plots for each training run into the model registry operated by item **2.1.4**. 2. Record approval metadata and continuous integration results required before production promotion. 3. Maintain model package groups that retain multiple versions until promotion retires superseded production weights. 4. Expose retrain triggers driven by verified labels supplied from the main Overhead Line Alarm Classification System (OACS) database. |

#### 2.2.1 Tagging, labelling, and curated datasets

This section covers tagging, labelling, curated dataset manifests, and the feedback path from Man Machine Interface (MMI) confirmations into training data.

**Implementation**

- Tagging and labelling cover OPMS clips, with up to ten electric-arc and overhead line equipment classes and up to ten false-positive classes, each class reaching up to two thousand samples.
- Label Studio offers all ten identified classes and all ten false-positive classes.
- Label Studio hosts projects for bounding boxes, spark-tier crops, timeline arc spans, pantograph masks, and false-positive clip classes. The box can be moved and resized. A false detection can be submitted with no box. Spark severity, equipment identifier, and arc duration are separate fields on the same alarm. For classes 5, 6, and 7, the mapping-table equipment identifier and the equipment type are recorded. Class 7 is marked on the whole clip when two section insulators appear in sequence, or when the Overhead Rigid Conductor Rail busbar sequence is left–right–left–right–left. The artificial intelligence backend may send model predictions as pre-labels; verified exports enter curated training manifests.
- Curated dataset manifests record verified labels, arc segment timing, and labelling-platform exports. The training pipeline consumes those manifests for dataset preparation and training runs.
- Video pre-processing in the pipeline normalises clips before labelling for consistent frame rate, container format, and contact-region crops.
- MMI acknowledge-and-verify actions update verified labels in the main OACS database; the main backend exports those records for retrain jobs described in item **2.2.3** and orchestrated in item **2.1.4**.
- Labelling platforms integrate through import and export flows into curated manifests on contract storage.
- Each curated dataset is registered under a **`dataset_id`**. Training runs start with **`POST /api/v1/ml/training/jobs`** in item **2.1.4** using that id.
- Retrain adds Normal spark clips only when that class is short of examples. Examples for one class, for example Excessive spark or Yellow flame, can be added or removed and that class retrained without rebuilding the whole dataset. An atypical verified frame stays in a hold queue until eight to ten similar frames exist.

#### 2.2.2 Pre-processing, processing, and training execution

This section covers containerised pipeline execution from dataset validation through model training, including the Python language environment, optional notebooks, and distributed processing.

**Implementation**

- The training pipeline ships as a Python package with command-line entrypoints for dataset export, training, and evaluation for the delivered system.
- Processing containers run data validation, feature engineering, model evaluation, and interpretation steps defined in versioned pipeline specifications, using customised images and prebuilt images that include Apache Spark when distributed steps are enabled.
- Feature engineering applies image padding, image augmentation, and condition-targeted augmentation for glare, lighting, and adverse scenes in the false-positive class list.
- Training containers run the model families defined in item **2.3**. Tuen Ma Line and Tung Chung Line use separate fine-tunes where line-specific models are required.
- The same entrypoints run on local workstations for development and on-premises graphics processing unit hosts for production training.
- Notebooks attach to the training environment for experiment work; promotion still follows model registry gates in item **2.1.4**.
- Pipeline execution records step inputs, outputs, and cache keys. Repeated runs reproduce prior training conditions.
- Processing and training jobs are created through item **2.1.4** (`POST /api/v1/ml/processing/jobs`, `POST /api/v1/ml/training/jobs`).

#### 2.2.3 Model registry artefacts and promotion inputs

This section covers training outputs written into the **model registry** in item **2.1.4**: versioned weight files on the registry on-disk layout, plus approval metadata, model package groups, and promotion pointers the artificial intelligence backend exposes to the main backend.

**Implementation**

- Each completed training run writes versioned weight files, metric summaries, confusion inputs, and evaluation plots into that on-disk layout and registers the version through item **2.1.4**.
- Model package groups retain concurrent versions per model role until promotion selects a single production pointer per endpoint variant.
- Continuous integration pipelines attach approval metadata and automated checks before the promotion API in item **2.1.4** accepts a candidate version.
- Automatic retrain consumes verified alarm labels exported from the main backend on the configured schedule; the main OACS database is the label authority.
- Registry listing, promotion, and retrain triggers use the HTTP resources in item **2.1.4** (`GET /api/v1/ml/models`, `POST /api/v1/ml/models/{model_version_id}/promote`, retrain schedules and triggers).

---

### 2.3 Model architecture

The model architecture is the production stack: arc timeline on every frame of the clip, RF-DETR detector with DINOv2 visual encoder, pantograph instance segmentation, whole-clip classifier, then fusion, mapping-table rules, and arc level. Item **2.3.2** lists class names; item **2.3.3** defines evaluation and Model Verification Record gates.

Item **2.3.1** lists the model families, their layers, and the purpose of each layer. Each trained model version enters the model registry and reaches production through the gates in item **2.3.3** and promotion through item **2.1.4**. Class names in item **2.3.2** follow the ten identified and ten false-positive lists.

Item **2.3.1** specifies the arc timeline model, RF-DETR detection and pantograph instance segmentation with DINOv2 features, temporal class 7 methods, and the whole-clip classifier. Pantograph instance segmentation produces the pantograph and contact-area masks. Those masks reduce false alarms from sunlight, sun glare, and window reflections.

| Item | Function | Summary |
| --- | --- | --- |
| 2.3.1 | Frame and clip models | 1. Define the arc timeline model, RF-DETR detector with DINOv2 visual encoder, pantograph instance segmentation, temporal class 7 methods, and the whole-clip classifier. 2. Specify the layers and purpose of each model family. 3. Host separate fine-tuned checkpoints per railway line where distinct models are required. |
| 2.3.2 | Alarm class labels and overhead line equipment naming | 1. Publish the ten identified and ten false-positive class names used to configure classifier heads and manifests. 2. Apply user-uploaded mapping tables, landmark sections, chainage, and detector outputs when naming overhead line equipment and equipment identifier. |
| 2.3.3 | Evaluation splits and Model Verification Record | 1. Split data by date and location into training, validation, and test sets for reported metrics. 2. Enforce per-class F1 score gates and East Rail Line baseline comparisons before promotion. 3. Prepare Model Verification Record bundles with predictions, observations on source video, and frame evidence per fault identifier. |

#### 2.3.1 Frame and clip models

This section specifies the model families, their layers, and the purpose of each layer. Each family is packaged as a registry checkpoint (weights plus inference hyperparameters). Tuen Ma Line and Tung Chung Line may each add further fine-tunes of the same family layout.

**Pipeline**

| Step | Stage | What it does |
| --- | --- | --- |
| A | Alarm and clips | The clip and the alarm record are read. Current station, next station, direction, distance from the previous station, and readable chainage are taken from the on-screen telemetry block, then that block is masked. |
| B | Arc timeline | Every frame of the clip is scored. The arc timeline model returns arc start, end, peak, and duration. |
| C | Pantograph region | RF-DETR-Seg-S instance segmentation outputs a pantograph mask and a contact-area mask on each frame. Arc detection and spark severity run inside that region. Bright regions outside the mask are ignored when deciding whether a spark or arc is present. |
| D | Detector | RF-DETR-S with DINOv2 visual encoder returns arc boxes, equipment detections, and DINOv2 features. |
| E | Clip classifier | The whole-clip classifier returns arc type or false-alarm class. |
| F | Temporal class 7 | Consecutive-frame RF-DETR detections and DINOv2 features decide Overhead Catenary System neutral section and Overhead Rigid Conductor Rail phase break. |
| G | Decision | Fusion, the nearby-equipment spark-type rule, mapping table, and arc level return the layered suggestion. |

**Inventory**

| Family | Purpose |
| ------ | ------- |
| Arc timeline model | Score every frame of the clip and return arc start, end, peak, and duration. |
| RF-DETR-Seg-S | Produce a pantograph mask and a contact-area mask on each frame. |
| RF-DETR-S with DINOv2 visual encoder | Detect arcs and overhead-line equipment, return DINOv2 features, and score spark severity. |
| Whole-clip classifier | Return arc type or false-alarm class for the whole clip. |
| Temporal class 7 | Decide Overhead Catenary System neutral section and Overhead Rigid Conductor Rail phase break from consecutive frames. |

**Arc timeline model**

The arc timeline model scores every frame of the clip. Per-frame arc scores yield start, end, peak, and duration. Consecutive runs separated by gaps of at most 250 milliseconds are merged. Duration for Arc Level 1, Arc Level 2, and Arc Level 3 uses this full-clip measurement. When the Pantograph Monitoring System overlay duration is accepted for the alarm, that overlay duration is used for the arc level.

| Layer | Purpose |
| ----- | ------- |
| Frame score | Score each frame of the clip for arc presence. |
| Timeline | Return arc start, end, peak, and duration on the full clip. |
| Merge | Join consecutive arc runs separated by gaps of at most 250 milliseconds. |

**Pantograph instance segmentation — RF-DETR-Seg-S**

RF-DETR-Seg-S delineates the pantograph contour and the contact area on each frame and tracks that region frame by frame. Arc detection and spark severity run inside the mask. Bright regions outside the mask, including direct sunlight, sun glare, and reflections from building windows, are ignored when deciding whether a spark or arc is present.

| Layer | Purpose |
| ----- | ------- |
| Input | Camera frame for pantograph segmentation. |
| Patch embedding | Frame representation for the encoder. |
| Position embedding | Spatial location in the frame. |
| DINOv2 encoder | Visual features of the pantograph. |
| Feature projector | Features for mask prediction. |
| Query embedding | Candidate pantograph instances. |
| Decoder | Pantograph instance features. |
| Class head | Pantograph instance identity. |
| Mask head | Pantograph and contact-area mask. |

**RF-DETR-S detector with DINOv2 visual encoder**

The detector runs on frames after the on-screen telemetry block is masked and after the pantograph mask is applied. It returns arc boxes and equipment detections for hardware on the contact wire or conductor rail that the pantograph touches. Transmission elements above the contact wire are named from the mapping table and rules. DINOv2 features from consecutive frames feed temporal class 7. Class 7 is decided from that consecutive-frame sequence.

| Layer | Purpose |
| ----- | ------- |
| Input | Masked camera frame for detection. |
| Patch embedding | Frame representation for the encoder. |
| DINOv2 encoder | Visual features of sparks and hardware. |
| Feature projector | Features for detection. |
| Query embedding | Candidate arcs and overhead-line equipment. |
| Decoder | Detection features. |
| Class head | Detection label: arc, section insulator, overlap hardware, or empty. |
| Box head | Detection box. |

**RF-DETR-S spark-severity branch at the peak frame**

After the arc timeline selects the peak frame, the arc box is cropped from the source frame and scored by a severity head that uses the RF-DETR-S DINOv2 encoder. The head returns one of Normal spark, Spark, Excessive spark, or Yellow flame. Spark severity is scored on the arc region at score threshold 0.45.

| Layer | Purpose |
| ----- | ------- |
| Peak crop | Arc region on the peak frame. |
| Patch embedding | Crop representation for the encoder. |
| DINOv2 encoder | Spark appearance features. |
| Severity head | One spark class for the alarm. |

**Whole-clip classifier**

The clip classifier scores the whole clip and returns arc type or false-alarm class, with confidence. Arc timeline scoring uses every frame of the clip.

| Layer | Purpose |
| ----- | ------- |
| Input | Alarm clip for whole-clip classification. |
| Segment embedding | Short stretches of the clip. |
| Transformer | Clip segments across time. |
| Pooling | One clip description. |
| Class head | Arc type or false-alarm class. |

**Temporal class 7**

Class 7 is decided from consecutive frames of the same clip, using RF-DETR-S detections and DINOv2 features from those consecutive frames.

| System | Sequence that assigns class 7 | Sequence that assigns another class |
| ------ | ----------------------------- | ----------------------------------- |
| Overhead Catenary System | Two section insulators appear in sequence across consecutive frames. | One section insulator on a single frame is class 5. |
| Overhead Rigid Conductor Rail | Busbar or contact position follows left–right–left–right–left across the clip. | A left–right sequence only is class 6 overlap. |

A per-clip system tag, Overhead Catenary System or Overhead Rigid Conductor Rail, is taken from the mapping table when the video view is ambiguous. The same consecutive-frame DINOv2 features distinguish a complete Overhead Catenary System neutral section from a single section insulator.

**On-screen telemetry**

Before masking, the AI backend reads current station, next station, direction, distance from the previous station, and any readable chainage text from the on-screen telemetry block. The block is then masked before detection.

**Scoring rules after neural outputs**

- **Arc segments** — From the full-clip arc timeline: threshold 0.45, then merge runs separated by gaps ≤ **250 ms**. Yields `start_ms`, `end_ms`, `duration_ms` for Arc Level 1, Arc Level 2, and Arc Level 3.
- **Spark severity** — Scored on the arc region inside the pantograph and contact-area mask at score threshold 0.45. Nearby section insulator, overlap, or neutral section / phase break is considered when assigning spark type. A normal-sized spark near overhead-line equipment is Normal spark.
- **Arc level** — Class 8 Arc Level 1: longer than 800 milliseconds. Class 9 Arc Level 2: 100 to 800 milliseconds. Class 10 Arc Level 3: 5 milliseconds to below 100 milliseconds. A duration of 100 milliseconds is Arc Level 2. A duration of 800 milliseconds is Arc Level 2. The alarm record carries arc duration in milliseconds.
- **Residual arc** — A residual arc is an arc on the contact wire or conductor rail that remains after spark class, equipment class, and arc level are recorded. A residual arc is recorded as spark on the contact wire or conductor rail. An arc at a section insulator is class 5 for equipment, with spark severity in classes 1 through 4.
- **Overhead line equipment naming** — Rule layer over detector boxes, mapping table, landmark or chainage fields, and Tension Length; see item **2.3.2**.
- Registry versions in item **2.1.4** record family id and inference hyperparameters.

#### 2.3.2 Alarm class labels and overhead line equipment naming

This section lists **alarm class names** for training manifests, classifier `id2label` maps, and suggestion strings, and how **overhead line equipment** names and equipment identifiers attach on the Man Machine Interface.

The tables below are the class set for design and labelling.

Per-class label volume targets follow the sample ceilings, up to two thousand samples per class.

**Identified classes (ten)**

| # | Class name |
| - | ---------- |
| 1 | Normal spark |
| 2 | Spark |
| 3 | Excessive spark |
| 4 | Yellow flame |
| 5 | Section insulator |
| 6 | Overlap |
| 7 | Neutral section / phase break |
| 8 | Arc Level 1 |
| 9 | Arc Level 2 |
| 10 | Arc Level 3 |

**False-positive classes (ten)**

| # | Class name |
| - | ---------- |
| 1 | Tunnel paint / label |
| 2 | Ceiling grid |
| 3 | Black |
| 4 | Lighting |
| 5 | Star |
| 6 | Cloud |
| 7 | Sky |
| 8 | Building |
| 9 | Glare / reflection |
| 10 | Other false positive |

**Label Studio queue label:** **False detection** — marks clips outside the ten identified classes for false-positive training queues.

Overhead-line output classes are section insulator, Overhead Catenary System overlap, Overhead Rigid Conductor Rail overlap, Overhead Catenary System neutral section, and Overhead Rigid Conductor Rail phase break. Each of those outputs carries a confidence value. The mapping-table equipment identifier is also returned. For overlaps, the Tension Length pair is returned. Class 6 records Overhead Catenary System overlap and Overhead Rigid Conductor Rail overlap.

A per-clip system tag, Overhead Catenary System or Overhead Rigid Conductor Rail, is taken from the mapping table when the video view is ambiguous.

**Mapping table and Tension Length**

The AI backend uses TML Equipment ID mapping v1 with the workbook sheets and columns as supplied:

- Sheet `SI & NS`: Track, `Preflix `, Chainage, Equipment ID, ITEM. ITEM values include SI (section insulator), OCS NS (Overhead Catenary System neutral section), and ORCR NS (Overhead Rigid Conductor Rail neutral section). Chainage on this sheet is in kilometres.
- Sheet `OVERLAP`: Tension Length (TL), Equipment Type, Drawing Chainage, Endpoint A, Endpoint B. Chainage on this sheet is mixed: track-prefixed strings such as U107+690, track-prefixed decimals such as D102.132 or U98.200, and bare numbers such as 102.117.
- Sheet `System Boundarys`: Line, Class, C/R, UP Track FromM, UP Track ToM, DN Track FromM, DN Track ToM. C/R distinguishes Overhead Catenary System and Overhead Rigid Conductor Rail. FromM and ToM on this sheet are kilometre-scale numbers. Down-track ranges run from a higher chainage to a lower chainage.
- Sheets `TML UP` and `TML DN`: Landmark FromM, Landmark ToM, Landmark, Station Midpoint, including platform landmarks. Those FromM and ToM values are kilometre-scale numbers. Some landmark ranges run from a higher chainage to a lower chainage.

The Tuen Ma Line tension-length layout drawing places Tension Length sections along the line. Each Tuen Ma Line alarm is joined to a Tension Length and equipment identifier using chainage, the OVERLAP sheet endpoints, the SI & NS sheet, and the platform landmarks.

Chainage is converted to one common unit before joining. `SI & NS` stores kilometres. `OVERLAP` stores a mix of track-prefixed strings, track-prefixed decimals, and bare numbers. System-boundary and platform-landmark FromM and ToM values are kilometre-scale numbers. Every FromM/ToM pair and every overlap Endpoint A/Endpoint B pair is treated as unordered range ends. After conversion, track, chainage, and system boundary are matched, then Equipment ID and Tension Length are assigned.

An accuracy check is run on the mapping workbook before use. Landmark rows whose Station Midpoint falls outside the FromM-ToM span are flagged, including `TML DN` Platform(MOS), `TML UP` Platform(HUH), and `TML DN` Platform(HOM). A conflicting landmark row is excluded from equipment identity.

**Chainage**

Chainage is read from visible trackside markers on the clip when those markers are readable, and from readable on-screen telemetry before that block is masked. Distance from the platform is inferred from chainage and the mapping table. Current station, next station, and distance from the previous station, together with chainage and the mapping table, place the alarm between stations.

A chainage reading is validated against the chainage supplied by the central backend and against TML Equipment ID mapping v1. The alarm is marked uncertain when those sources disagree.

**Uncertain cases**

When chainage markers are missing or unreadable, equipment is obscured or motion-blurred, more than one asset appears in the same frame, or equipment classification confidence is low, the AI backend returns the detector result, the confidence, and an uncertain flag. The mapping table, Tension Length diagram, and chainage supplied by the central backend are then used to choose the equipment identifier, or the identifier is left empty.

Nearby equipment also feeds the spark-type rule. The alarm record carries the equipment identifier.

#### 2.3.3 Evaluation splits and Model Verification Record

This section covers how models are evaluated before promotion and what evidence accompanies deployment acceptance.

**Implementation**

- Training, validation, and test partitions split by calendar date and location, with each alarm kept in one split for tunnel, lighting, and rolling-stock conditions.
- Each class reports F1 score on held-out data; classification models target F1 greater than or equal to 0.80, and spark tiers shared with East Rail Line OACS exceed the East Rail baseline where those classes exist.
- Promotion through item **2.1.4** requires per-class F1 review that meets or beats the in-service production model.
- Model Verification Record submissions include prediction files with fault identifiers, observations on source video clips, and observation on the frames or images used for scoring. The Model Verification Record F1 score is greater than 0.95 on at least 2000 randomly selected processed alarms for each line.
- Full-clip scoring uses every frame of the clip.
- Training evaluation metrics for the Man Machine Interface surface through `GET /api/v1/ml/training/jobs/{job_id}/metrics` in item **2.1.4**. Model Verification Record artefacts are deliverable documents linked to registry versions.

---
