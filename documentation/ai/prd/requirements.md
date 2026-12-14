# OACS Machine Learning — System Architecture Document

Contract Q115388 · PS Issue 2 Rev. 1 · Tuen Ma Line (TML) and Tung Chung Line (TCL).

## 1. Introduction

This document defines the machine learning deliverables for the Overhead Line Alarm Classification System (OACS):

1. The artificial intelligence (AI) backend that scores Overhead Line Pantograph Monitoring system (OPMS) alarms.

   [PS §3.3.19; §4.1.8.3; §4.5.7; §4.5.9; §3.3.19.4]
2. The training and retraining pipeline, and the model architecture.

   [PS §3.2.1.c; §3.2.1.d; §3.3.19.2–3.3.19.d; §4.4; §4.5; §5.4.1; §5.5]

Contract wording for these clauses is in **Appendix B**.

---

## 2. Deliverables

| Item | Deliverable                      | Summary                                                                                                                                                                                                                                                                                                                                                                                                               | Contract clauses (PS)                                                                                                                                                                                        |
| ---- | -------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 2.1  | AI backend                       | 1. Provide a FastAPI control plane and Docker orchestration for machine learning operations toward the main OACS backend. 2. Cover data ingest and clip availability, production inference and scoring, and production model monitoring. 3. Cover pipeline job orchestration and containerized portable hosting. 4. Expose platform API integration for machine learning fields, job metadata, and processed outputs. | §3.2.1.d.2–3; §3.3.19.1; §3.3.19.3; §3.3.19.4; §3.3.19.d §3.3.19.5.1.1; §3.3.19.5.2; §3.3.19.5.3; §3.3.19.5.6.1 §4.1.8.3; §4.2.1.4; §4.3.2.3.2–3 §4.3.2.7–4.3.2.9; §4.3.1 §4.5.3–4.5.10; §5.4.1 §5.5.4; §5.8 |
| 2.2  | Training and retraining pipeline | 1. Deliver an end-to-end flow from tagging and labelling through dataset preparation. 2. Implement processing and training inside containers, including feature engineering and distributed processing. 3. Define model registry semantics and training artefacts promoted by the AI backend orchestration layer.                                                                                                     | §3.3.19.3; §3.3.19.d §3.2.1.d; §4.5.3–4.5.6; §4.5.4 §4.5.8.2–4.5.8.3; §5.4.1                                                                                                                                 |
| 2.3  | Model architecture               | 1. Specify neural families (YOLO11n spark and equipment detectors, ViViT-B clip classifiers) per modality and line. 2. Publish taxonomy v0 class lists and overhead line naming rules. 3. Meet contract evaluation gates and Model Verification Record requirements.                                                                                                                                                  | §3.3.19.3; §4.4 §4.4.1–4.4.3 §5.5.3–5.5.6; §5.5.5                                                                                                                                                            |

### 2.1 AI backend

The AI backend shall use **FastAPI** as the HTTP Application Programming Interface (API) control plane for machine learning operations, including a **job scheduler** that enqueues recurring and on-demand work. It shall integrate with the main OACS backend for alarm and clip references, machine learning suggestions, job status, and orchestration callbacks. Inference, training, monitoring, and batch workloads shall run in **Docker** containers with pinned dependencies so the system adheres to cloud-agnostic design and may migrate between hosting environments without vendor lock-in.

[PS §4.1.8.3; §5.8.1–5.8.5]

| Item  | Responsibility                               | Summary                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           | Contract clauses (PS)                                                                                                                    |
| ----- | -------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------- |
| 2.1.1 | Data ingest and clip availability            | 1. Trigger or coordinate automatic export of OPMS alarm rows and paired five-second high-definition video clips from the operational source. 2. Land clips and alarm metadata in contract storage and keep the export connection open until the copy finishes. 3. Pre-process landed clips (container, frame rate, folders) before labelling and model scoring. 4. Per calendar `date` and railway line (Tuen Ma Line or Tung Chung Line): at least 800 clips on disk by 01:00 the next day, then start daily batch scoring.                                                                                      | §4.3.2.3.2; §4.3.2.3.3 §4.5.8.1; §4.5.9.1                                                                                                |
| 2.1.2 | Production inference and scoring             | 1. Run scheduled batch and on-demand inference on full source video for visible-light and infrared modalities. 2. Support multi-model endpoint serving and inference jobs on selected alarms. 3. Complete daily traffic-hour scoring with results available by the contract deadline. 4. Return machine learning suggestions and inference job outputs to the platform. 5. Score full source video clips so conclusions are consistent with the contract full-clip requirement.                                                                                                                                   | §3.3.19.3 §4.2.1.4.3–4.2.1.4.4.1.6 §4.5.7; §4.5.9.2 §5.5.4                                                                               |
| 2.1.3 | Production model monitoring                  | 1. Continuously monitor production machine learning model quality on the single production model endpoint. 2. Run scheduled monitoring jobs for data quality, bias drift, feature-attribution drift, and pipeline job health. 3. Publish metrics and data-science reporting outputs, including reports and charts derived from modelling results, for the main backend and Man Machine Interface to surface in dashboards.                                                                                                                                                                                        | §3.3.19.5.1.1; §3.3.19.5.2 §4.5.10; §4.5.10.7                                                                                            |
| 2.1.4 | Pipeline job orchestration                   | 1. Submit, track, and manage processing, training, registry, and deployment jobs. 2. Support processing workloads including feature engineering and distributed processing containers. 3. Manage model versions, approval status, and promotion to the production endpoint. 4. Schedule retrain from user-verified records per machine learning operations rules agreed with the Engineer. 5. Centralize training and labelling job history, including manually labelled and inference-labelled alarm records. 6. Enable automated, monitored pipeline execution and continuous training per the MLOps approach.  | §3.2.1.d.2 §3.3.19.1 §3.3.19.d; §3.3.19.5.6.1 §3.3.19.5.3 §4.2.1.4.1–4.2.1.4.2.3 §4.5.3–4.5.6; §4.5.4 §4.5.8.4; §5.4.1; §5.4.1.2–5.4.1.4 |
| 2.1.5 | Containerized execution and portable hosting | 1. Run inference, monitoring, processing, and training workloads in Docker images with pinned dependencies. 2. Execute on agreed local or on-premises hosts under cloud-agnostic design. 3. Supply portable execution environments for pipeline and training workloads per the agreed hosting model. 4. Migrate to Engineer-confirmed on-premises servers when requested.                                                                                                                                                                                                                                         | §4.1.8.3 §4.5.3.1; §4.5.5.1 §5.8.1–5.8.5                                                                                                 |
| 2.1.6 | OACS platform API integration                | 1. Expose HTTP APIs toward the main backend for machine learning module outputs, including suggestions that support acknowledge-and-verify workflows for continuous training. 2. Accept alarm and clip references and return training and inference job metadata and deployment status. 3. Provide predefined dataset field combinations with retrieve-create-update-delete semantics per the Engineer-approved methodology. 4. Use secure communication between the AI backend and the main backend per the Engineer-approved methodology and protocol. 5. Protect exposed endpoints from abusive call patterns. | §3.2.1.d.3; §3.3.19.4 §4.3.1; §4.3.2.7–4.3.2.9 §4.2.1.4.2.2; §4.2.1.4.2.4 §4.2.1.4.4.1                                                   |

PS §4.5.11 records that OPMS alarm data may be shared with external stakeholders for research and that third parties may host their own machine learning endpoints. That sharing arrangement is programme context recorded verbatim in **Appendix B**; items **2.1.1**–**2.1.6** above scope the AI backend deliverables.

#### 2.1.0 Application Programming Interface conventions

The artificial intelligence backend exposes Hypertext Transfer Protocol (HTTP) resources under a versioned prefix agreed with the Engineer, defaulting to `/api/v1/ml` on the machine learning service host. The main Overhead Line Alarm Classification System (OACS) application server calls these resources with a service credential; end users authenticate only to the main backend, which enforces role-based access before proxying machine learning requests. Request and response bodies use JavaScript Object Notation (JSON). Timestamps are in Coordinated Universal Time (UTC) with ISO-8601 formatting. Unless noted, list endpoints support `limit`, `offset`, and approved filter parameters matching the Particular Specification (PS) field combinations [PS §4.3.2.7].

| Concern | Implementation |
| -------- | ---------------- |
| Transport security | Transport Layer Security (TLS) 1.2 or higher between the main backend and the artificial intelligence backend [PS §4.3.1]. |
| Authentication | Bearer token or mutual TLS, as approved in the Design Approval Request. |
| Rate limiting | Per-client quotas on the machine learning service; HTTP `429 Too Many Requests` when exceeded [PS §4.3.2.9]. |
| Idempotency | `Idempotency-Key` header on `POST` job-creation requests so repeated submissions resolve to a single job and the original response. |

---

#### 2.1.1 Data ingest and clip availability

This section covers OPMS-to-storage export of alarm rows and five-second high-definition clips, pre-processing of those clips, and readiness checks before daily batch scoring. The main OACS database holds canonical alarms; the artificial intelligence backend tracks export and pre-process progress per calendar `date` and `line` (Tuen Ma Line = `TML`, Tung Chung Line = `TCL`). [PS §4.3.2.3.2; §4.3.2.3.3; §4.5.8.1; §4.5.9.1]

**Achievement approach**

- The **job scheduler** (item **2.1.4**) enqueues an **OPMS clip export** Docker worker for each (`date`, `line`). The worker copies alarm fields and five-second high-definition clip files from the on-premise OPMS source into contract storage (portable layout per the agreed no-Amazon Web Services delivery deviation).
- The control plane stores one **OPMS clip export** row per (`date`, `line`): `clip_minimum` (default `800`), `clip_count_on_disk`, `export_finished_at`, `preprocess_finished_at`, `clip_storage_uri`, `status` (`exporting`  `preprocessing`  `clips_ready`  `batch_scoring_queued`  `failed`).
- A **clip pre-processing** Docker job (item **2.1.4**) normalises container format, frame rate, and directory layout on the landed files.
- When `clip_count_on_disk >= clip_minimum` and local time is on or after 01:00 on the calendar day after `date`, status becomes `clips_ready` and the scheduler enqueues the **daily batch scoring** job (item **2.1.2**) for the same (`date`, `line`).

**Application Programming Interface**

The PS clauses in the table above require **automatic OPMS export** (§4.3.2.3.2), the **data connection** until clips land (§4.3.2.3.3), **pre-processing** (§4.5.8.1), and the **daily clip count and 01:00 cut-off** (§4.5.9.1). They do not name HTTP paths, `POST` versus `PATCH`, or a separate “queue batch scoring” call—those are scheduler and worker behaviour inside the AI backend.

What the PS does require for integration: the machine learning pipeline interfaces with the OACS API (§3.2.1.d.3); API data uses Engineer-approved field combinations (§4.3.2.7); and the platform supports retrieve-create-update-delete over the approved protocol (§4.3.2.8). Exact routes are fixed at design approval (**2.1.6**).

If the main backend or operations tooling needs visibility, expose **read** access to export state for each (`date`, `line`): `clip_count_on_disk`, `clip_minimum`, `export_finished_at`, `preprocess_finished_at`, `clip_storage_uri`, `status`. Worker progress updates stay inside the control plane unless the Engineer asks for them on the OACS API surface.

---

#### 2.1.2 Production inference and scoring

This section covers **daily batch scoring** over landed OPMS clips and **on-demand scoring** on operator-selected alarms, using separate visible-light and infrared model packages, and returning **suggestions** to the main backend. [PS §3.3.19.3; §4.2.1.4.3–4.2.1.4.4.1.6; §4.5.7; §4.5.9.2; §5.5.4]

**Achievement approach**

- **Daily batch scoring:** For an OPMS clip export in `clips_ready`, scoring workers read each five-second high-definition clip (all frames or the agreed sampling rate) and emit one machine learning **suggestion** per OPMS alarm.
- **On-demand scoring:** The main backend passes a list of `alarm_id` values after MMI selection.
- **Production endpoint:** A long-lived inference container serves `predict`; FastAPI fronts batch workers and online calls and can host multiple approved model variants on one endpoint.
- **Modalities:** Visible-light and infrared clips pick up the matching model package from clip metadata.
- **Deadline:** Daily batch scoring finishes before noon local time on the calendar day after `date`.

**Application Programming Interface**

| Method | Path | Purpose |
| ------ | ---- | ------- |
| `POST` | `/api/v1/ml/inference/jobs` | Create **daily batch scoring** (`date`, `line`) or **on-demand scoring** (`alarm_ids`) job (`job_type`, `model_variant_ids`). |
| `GET` | `/api/v1/ml/inference/jobs` | List jobs with filters (`status`, `created_after`, `job_type`). |
| `GET` | `/api/v1/ml/inference/jobs/{job_id}` | Job name, timestamps, duration, status, model variants used. |
| `GET` | `/api/v1/ml/inference/jobs/{job_id}/alarms` | Paginated OPMS alarms scored in this job. |
| `GET` | `/api/v1/ml/inference/jobs/{job_id}/outputs` | Aggregate scoring output for the job. |
| `POST` | `/api/v1/ml/inference/predict` | Synchronous single-clip or small-batch predict against the production endpoint (`clip_uri`, `modality`, `alarm_id`). |
| `GET` | `/api/v1/ml/suggestions` | Query suggestions by `alarm_id`, `inference_job_id`, or time range for the main backend to persist. |

**Suggestion object (representative fields):** `alarm_id`, `modality` (`visible_light`  `infrared`), `predicted_class`, `confidence`, `model_version`, `full_clip_scored` (boolean), `artifact_uris` (annotated frames optional), `scored_at`.

---

#### 2.1.3 Production model monitoring

This section covers continuous quality checks on the production model endpoint, scheduled drift and job-health workers, and publication of metrics and chart-ready datasets for the main backend and MMI. [PS §3.3.19.5.1.1; §3.3.19.5.2; §4.5.10; §4.5.10.7]

**Achievement approach**

- A lightweight process on the production endpoint records latency, errors, and live model quality on that endpoint.
- The job scheduler enqueues drift Docker workers that compare live suggestion distributions to baselines (missing fields, outliers, feature shift).
- Job health monitoring tracks whether OPMS clip exports, daily batch scoring, training, and drift jobs finish inside agreed windows.
- The artificial intelligence backend writes metric time series and report tables; the main backend and MMI draw charts from those tables.

**Application Programming Interface**

| Method | Path | Purpose |
| ------ | ---- | ------- |
| `GET` | `/api/v1/ml/monitoring/endpoint-health` | Continuous endpoint metrics (availability, error fraction, latency percentiles). |
| `POST` | `/api/v1/ml/monitoring/jobs` | Trigger an on-demand monitoring job (`monitor_type`: `data_quality` \| `bias_drift` \| `feature_drift` \| `job_health`). |
| `GET` | `/api/v1/ml/monitoring/jobs/{job_id}` | Job status and summary statistics. |
| `GET` | `/api/v1/ml/monitoring/metrics` | Query metric series (`metric_name`, `from`, `to`, `granularity`). |
| `GET` | `/api/v1/ml/monitoring/reports` | List data-science reports available to the MMI (`report_type`, time filters). |
| `GET` | `/api/v1/ml/monitoring/reports/{report_id}` | Return chart configuration and tabular series (for example accuracy trend, confusion counts). |

---

#### 2.1.4 Pipeline job orchestration

This section covers the job scheduler, processing and training jobs, the model registry, deployment promotion, MLOps history, and retrain from verified labels in the main OACS database. [PS §3.2.1.d.2; §3.3.19.1; §3.3.19.d; §4.2.1.4.1–4.2.1.4.2.3; §4.5.3–4.5.6; §4.5.4; §4.5.8.4; §5.4.1; §5.4.1.2–5.4.1.4]

**Achievement approach**

- The **job scheduler** runs inside the FastAPI control plane (or a sibling scheduler container in the same stack). It stores Engineer-approved timers for OPMS clip export, daily batch scoring, drift checks, verified-label retrain, and job-health polling, and enqueues the matching Docker workers.
- The FastAPI service persists job metadata in a dedicated MLOps store (relational or document, Engineer-approved) while containers run the training pipeline entrypoints for processing, training, evaluation, and model registry writes.
- **Processing jobs** run feature engineering, validation, and optional Apache Spark steps from pipeline specs.
- **Training jobs** take dataset configuration from the main backend (classes, splits, modality) and expose training id, duration, and status to the MMI.
- **Model registry** stores versioned weights with approval state; promotion switches the production endpoint only after approval rules pass.
- **Retrain** timers pull Engineer-verified alarm labels from the main backend and start training jobs on the agreed cadence.
- Job history links each training run to manually labelled and inference-labelled alarms.

**Application Programming Interface**

| Method | Path | Purpose |
| ------ | ---- | ------- |
| `POST` | `/api/v1/ml/processing/jobs` | Start processing or feature-engineering container (`pipeline_spec_id`, `input_uris`). |
| `POST` | `/api/v1/ml/training/jobs` | Start training (`dataset_id`, `modality`, `hyperparameters`, `notes`). |
| `GET` | `/api/v1/ml/training/jobs` | List training jobs with filters. |
| `GET` | `/api/v1/ml/training/jobs/{job_id}` | Training id, name, timestamps, duration, status, deployment status. |
| `GET` | `/api/v1/ml/training/jobs/{job_id}/metrics` | Evaluation metrics (F1, confusion inputs) for MMI training views. |
| `GET` | `/api/v1/ml/models` | List registered model versions and approval state. |
| `POST` | `/api/v1/ml/models/{model_version_id}/promote` | Request promotion to production pending approval rules. |
| `POST` | `/api/v1/ml/retrain/schedules` | Configure automatic retrain (`schedule`, `source`: verified labels). |
| `POST` | `/api/v1/ml/retrain/trigger` | Engineer-initiated retrain from verified records. |

---

#### 2.1.5 Containerized execution and portable hosting

This section covers Docker images and on-premises execution for inference, monitoring, processing, and training. [PS §4.1.8.3; §4.5.3.1; §4.5.5.1; §5.8.1–5.8.5]

**Achievement approach**

- Each workload type has a versioned container image (inference, training, processing, monitoring) built from continuous integration with immutable tags, separate from the model registry of trained weights in item **2.1.4**.
- The control plane mounts read-only model weights, scratch space, and read-only `clip_storage_uri` from the OPMS clip export row for that (`date`, `line`).
- Python workloads execute on local workstations for development and on on-premises hosts for production, avoiding proprietary managed machine learning platforms in the delivered system.
- When the Engineer confirms on-premises migration, the same images deploy to the specified hardware appendix without source changes [PS §5.8.5].

**Application Programming Interface**

| Method | Path | Purpose |
| ------ | ---- | ------- |
| `GET` | `/api/v1/ml/health` | Liveness of the FastAPI control plane. |
| `GET` | `/api/v1/ml/ready` | Readiness including connectivity to job runner, registry, and storage. |
| `GET` | `/api/v1/ml/runtime/images` | List pinned image digests per workload role for audit. |

Operational deployment (Kubernetes, Docker Compose, or Engineer-specified orchestrator) is documented in the delivery runbook; the contract clauses require containerization rather than a specific orchestrator brand.

---

#### 2.1.6 OACS platform Application Programming Interface integration

This section covers how the main backend calls the APIs in **2.1.1**–**2.1.5**: operators use only the main backend and MMI; the main backend holds retrieve-create-update-delete access to machine learning fields and job metadata. [PS §3.2.1.d.3; §3.3.19.4; §4.3.2.7–4.3.2.9; §4.2.1.4.2.2; §4.2.1.4.2.4; §4.2.1.4.4.1]

**Achievement approach**

- The main OACS application server maps MMI actions to the machine learning paths in items **2.1.2**–**2.1.4** and persists suggestions, labels, and job rows in the primary application database.
- Field combinations exposed to integrators follow the Engineer-approved data dictionary (alarm identifiers, clip uniform resource identifiers, suggestion payloads, training job attributes).
- Acknowledge-and-verify workflows in the MMI update verified labels in the main database; the main backend notifies the artificial intelligence backend through retrain triggers and dataset export endpoints described in item **2.1.4** [PS §3.3.19.4.1–4.2].
- External stakeholder processed-data consumers continue to use the main OACS API module; the artificial intelligence backend supplies machine learning-enriched fields through the main backend’s aggregation layer where required [PS §1.5(b); §4.3.2.6–8].

**Application Programming Interface**

The resources in items **2.1.1**–**2.1.5** constitute the integration contract. The following cross-cutting rules apply to all `GET`, `POST`, `PUT`, `PATCH`, and `DELETE` operations [PS §4.3.2.8]:

- **Create:** `POST` on job and dataset resources the Engineer approves for machine learning operations.
- **Read:** `GET` on jobs, suggestions, models, metrics, reports, and any export status fields agreed for operations visibility.
- **Update:** `PATCH` or `PUT` on job rows and approval status where applicable.
- **Delete:** `DELETE` on cancellable jobs still in `queued` state (soft-delete with audit retained).

**Webhook (callback) optional pattern:** `POST` from the artificial intelligence backend to a main-backend URL registered at deploy time (`job_id`, `status`, `completed_at`, `result_uri`) so the application server updates MMI-visible state without polling.

---

### 2.2 Training and retraining pipeline

The training and retraining pipeline deliverable comprises Python entrypoints, curated datasets, container images, and training artefacts (versioned model weights, metrics, and evaluation plots). The artificial intelligence backend schedules pipeline jobs through item **2.1.4**, which also hosts the **model registry**: the versioned store of trained weights, approval state, and production promotion pointers described in that section. This section describes tagging and labelling to the volumes in the Particular Specification (PS), how verified annotations become training data, how training runs execute, and how training artefacts are written into the model registry before production promotion.

[PS §3.2.1.d; §3.3.19.3; §3.3.19.d; §4.5.3–4.5.6; §4.5.4; §4.5.8.2–4.5.8.3; §5.4.1]

| Item  | Responsibility                                     | Summary                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       | Contract clauses (PS)                                                                  |
| ----- | -------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------- |
| 2.2.1 | Tagging, labelling, and curated datasets           | 1. Tagging and labelling for visible-light and infrared footage to the class lists and sample ceilings in the PS. 2. Annotation projects on Label Studio or an Engineer-approved labelling platform fed by OPMS clips landed in item **2.1.1**. 3. Curated dataset manifests with stable naming, consumed by the training pipeline for preparation and training runs. 4. Links between each label and its source alarm, clip, and modality for machine learning operations audit.                                                                                                                                                                                                             | §3.3.19.3; §3.3.19.3.1–3 §4.5.8.1; §5.4.1.2.1–2                                        |
| 2.2.2 | Pre-processing, processing, and training execution | 1. Pre-process video before labelling and training, including feature engineering with image padding and image augmentation. 2. Run processing jobs for validation, feature engineering, evaluation, and interpretation inside customised containers, including optional Apache Spark workloads. 3. Execute training on local workstations and on-premises hosts with the same Python entrypoints and software development kit integration agreed for the delivered system. 4. Track pipeline step history and cache designated steps for reproducible re-runs. 5. Package training in dockerised images using detection, classification, and clip-level algorithms selected in item **2.3**. | §3.2.1.d; §3.3.19.d; §3.3.19.5.6.1–2 §4.5.3.1–5; §4.5.4; §4.5.5.1 §4.5.8.2–3; §5.4.1.3 |
| 2.2.3 | Model registry artefacts and promotion inputs      | 1. Emit versioned weights, metrics files, and evaluation plots for each training run into the model registry operated by item **2.1.4**. 2. Record approval metadata and continuous integration results required before production promotion. 3. Maintain model package groups that retain multiple versions until promotion retires superseded production weights. 4. Expose retrain triggers driven by verified labels supplied from the main Overhead Line Alarm Classification System (OACS) database.                                                                                                                                                                                    | §4.5.6.1–3 §4.5.8.4; §5.4.1.2–4                                                        |

#### 2.2.1 Tagging, labelling, and curated datasets

This section covers tagging, labelling, curated dataset manifests, and the feedback path from Man Machine Interface (MMI) confirmations into training data. [PS §3.3.19.3; §3.3.19.3.1–3; §4.5.8.1; §5.4.1.2.1–2]

**Achievement approach**

- Tagging and labelling cover visible-light and infrared clips for at least two trained model families, with up to ten electric-arc and overhead line equipment classes and up to ten false-positive classes, each class reaching up to two thousand samples where the PS requires volume.
- Label Studio, or an Engineer-approved equivalent, hosts projects for bounding boxes, spark-tier crops, timeline arc spans, and false-positive clip classes. The artificial intelligence backend may send model predictions as pre-labels; only human-verified exports enter curated training manifests.
- Curated dataset manifests record human labels, arc segment timing, and labelling-platform exports. The training pipeline consumes those manifests for dataset preparation and training runs.
- Video pre-processing in the pipeline normalises clips before labelling where the Engineer requires consistent frame rate, container format, and contact-region crops.
- MMI acknowledge-and-verify actions update verified labels in the main OACS database; the main backend exports those records for retrain jobs described in item **2.2.3** and orchestrated in item **2.1.4**.

**Application Programming Interface**

Labelling platforms integrate through Engineer-approved import and export flows. Training datasets are not exposed as a separate public HTTP surface; the main backend and item **2.1.4** training job APIs carry dataset identifiers agreed at design approval.

#### 2.2.2 Pre-processing, processing, and training execution

This section covers containerised pipeline execution from dataset validation through model training, including the Python language environment, optional notebooks, and distributed processing. [PS §3.2.1.d; §3.3.19.d; §3.3.19.5.6.1–2; §4.5.3.1–5; §4.5.4; §4.5.5.1; §4.5.8.2–3; §5.4.1.3]

**Achievement approach**

- The training pipeline ships as a Python package with command-line entrypoints for dataset export, training, and evaluation agreed with the Engineer at design approval.
- Processing containers run data validation, feature engineering, model evaluation, and interpretation steps defined in versioned pipeline specifications, using customised images and prebuilt images that include Apache Spark when distributed steps are enabled.
- Feature engineering applies image padding, image augmentation, and condition-targeted augmentation so models generalise across glare, lighting, and adverse scenes named in the PS and in Appendix H reference frames.
- Training containers build dockerised graphs defined in item **2.3** separately for visible-light and infrared footage and separately for Tuen Ma Line and Tung Chung Line fine-tunes where the PS requires line-specific models.
- The same entrypoints run on local workstations for development and on on-premises graphics processing unit hosts for production training, consistent with the agreed no-Amazon Web Services delivery deviation and cloud-agnostic container design.
- Notebooks attach to the training environment where the Engineer allows experiment work without bypassing model registry promotion gates in item **2.1.4**.
- Pipeline execution records step inputs, outputs, and cache keys so repeated runs reproduce prior training conditions.

**Application Programming Interface**

Processing and training are started through the artificial intelligence backend paths in item **2.1.4** (`/api/v1/ml/processing/jobs`, `/api/v1/ml/training/jobs`). The pipeline itself does not define operator-facing routes.

#### 2.2.3 Model registry artefacts and promotion inputs

This section covers training outputs written into the **model registry** in item **2.1.4**: versioned weight files on an Engineer-approved on-disk layout, plus approval metadata, model package groups, and promotion pointers the artificial intelligence backend exposes to the main backend. [PS §4.5.6.1–3; §4.5.8.4; §5.4.1.2–4]

**Achievement approach**

- Each completed training run writes versioned weight files, metric summaries, confusion inputs, and evaluation plots into that on-disk layout and registers the version through item **2.1.4**.
- Model package groups retain concurrent versions per model role until promotion selects a single production pointer per endpoint variant.
- Continuous integration pipelines attach approval metadata and automated checks before the promotion API in item **2.1.4** accepts a candidate version.
- Automatic retrain consumes verified alarm labels exported from the main backend on the schedule agreed with the Engineer, matching continuous training obligations without duplicating label authority outside the OACS database.

**Application Programming Interface**

Model registry reads and promotion requests use item **2.1.4** (`GET /api/v1/ml/models`, `POST /api/v1/ml/models/{model_version_id}/promote`, retrain schedules and triggers). No additional HTTP surface is required beyond that integration layer.

---

### 2.3 Model architecture

The model architecture deliverable is a **set of specialised neural checkpoints** (frame detectors and clip video classifiers) plus **deterministic post-processors** on their outputs. It matches the integrated demonstration weights and training recipes. The Particular Specification requires **at least two trained models** — one for visible-light footage and one for infrared (PS §3.3.19.3). **Taxonomy v0** (item **2.3.2**) defines the label space those heads are trained against; item **2.3.3** defines promotion gates **per modality**.

**Proposed delivery baseline.** Item **2.3.1** describes the architecture the project proposes to build (YOLO11n detection with RoI tier classification, overhead line YOLO detectors, ViViT-B clip classifiers). Appendix B still quotes PS wording that mentions other techniques (for example semantic segmentation or model stacking). Those alternatives are **not** in current scope unless the Engineer directs otherwise through data requirements or change control.

[PS §3.3.19.3; §3.3.19.3.1–2; §3.3.19.5.1.2–3; §3.3.19.5.6.3; §4.4; §4.4.1–4.4.3; §5.5.3–5.5.6; §5.5.5]

| Item  | Responsibility                                          | Summary                                                                                                                                                                                                                                                                                                                                                                                               | Contract clauses (PS)                             |
| ----- | ------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------- |
| 2.3.1 | Neural model families                                   | 1. Define frame models: YOLO11n object detectors (including detect-plus-RoI-classifier and multiclass-detect variants) and ViViT-B video classifiers. 2. Specify inputs, internal heads, output tensors, and training objectives for each family. 3. Host separate fine-tuned checkpoints per modality and per railway line where the PS requires distinct models.                                    | §3.3.19.3 §3.3.19.5.6.3 §4.4.1; §4.4.2.1–4 §5.5.4 |
| 2.3.2 | Taxonomy v0 and overhead line context                   | 1. Publish the ten identified and ten false-positive class names used to configure classifier heads and manifests. 2. Apply user-uploaded mapping tables, landmark sections, and detector outputs when naming overhead line equipment on the Man Machine Interface.                                                                                                                                   | §3.3.19.3.1–2 §5.5.5                              |
| 2.3.3 | Training splits, metrics gates, and verification record | 1. Split data by date and location into training, validation, and test sets for reported metrics. 2. Enforce per-class F1 score gates and East Rail Line baseline comparisons before promotion, independently for visible-light and infrared checkpoints. 3. Prepare Model Verification Record bundles with predictions, human observations on source video, and frame evidence per fault identifier. | §4.4.3 §3.3.19.5.1.2–3 §5.5.3; §5.5.6; §5.5.6.1–3 |

#### Visible-light and infrared model parity

**Parity (design intent).** Visible-light and infrared each get their own registry checkpoints for the same neural families in item **2.3.1** (YOLO11n spark detect + RoI tier classifier, overhead line YOLO pair, ViViT-B clip heads) and the same taxonomy v0 label space in item **2.3.2**. Inference in item **2.1.2** selects the package from clip metadata (`visible_light` or `infrared`). Tuen Ma Line and Tung Chung Line remain separate fine-tunes within each modality where the PS requires line-specific weights.

**Subject to data and Engineer approval.** Infrared is **not locked** to a byte-for-byte copy of the visible-light recipe. Tier heads, augmentation, which families are trained first, and class coverage (for example yellow flame or clip-level false-positive heads) for infrared may change as infrared tagging and labelling progress toward PS sample ceilings (up to two thousand samples per class where required). The Engineer approves infrared data requirements, any temporary gap versus visible-light capability, and promotion of infrared checkpoints under item **2.3.3** only when held-out metrics meet the same gates for that modality. The integrated demonstration may lead on visible-light weights until infrared manifests justify training and registry promotion.

#### 2.3.1 Neural model families

This section specifies **network structure**, not orchestration. Each family is packaged as a registry checkpoint (weights plus inference hyperparameters). Visible-light and infrared hold **separate** checkpoints; Tuen Ma Line versus Tung Chung Line may each add further fine-tunes of the same family layout. [PS §3.3.19.3; §3.3.19.5.6.3; §4.4.1; §4.4.2.1–4; §5.5.4]

**Inventory**

| Family                                     | Pretrained base                                                     | Input                                                                                                                                                  | Learned heads                                                                                                     | Primary outputs                                                                                                     |
| ------------------------------------------ | ------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------- |
| YOLO11n spark detect + RoI tier classifier | YOLO11n convolutional trunk (`yolo11n.pt`, ultralytics layers 0–22) | One RGB frame; letterbox to **640×640**                                                                                                                | YOLOv8-style **Detect** `nc=1` (spark box); **RoIAlign** on neck feature P3 → MLP → 3-way softmax (severity tier) | Per frame: `box_xyxy` (original pixels), `spark_conf`, `tier` ∈ {Normal spark, Spark, Excessive spark}, `tier_conf` |
| YOLO11n multiclass spark detector          | Full YOLO11n **DetectionModel**                                     | One RGB frame; letterbox per training recipe                                                                                                           | Single **Detect** `nc=3` (each tier is a detection class)                                                         | Per frame: tier-labelled boxes (alternate demonstration bundle)                                                     |
| Overhead line YOLO (insulator)             | YOLO11n                                                             | Full-resolution frame; optional temporal subsampling                                                                                                   | **Detect** `nc=1` section insulator                                                                               | Box list + confidences per sampled frame                                                                            |
| Overhead line YOLO (neutral section)       | YOLO11n                                                             | Detection crops (two-stage pipeline)                                                                                                                   | **Detect** `nc=1` phase break / neutral section                                                                   | Crop boxes + confidences                                                                                            |
| ViViT-B clip                               | `google/vivit-b-16x2-kinetics400`                                   | **32** RGB frames per clip; uniform temporal sample with configurable trim from clip start/end; optional left/right crop via auxiliary side classifier | `VivitForVideoClassification` linear head: `num_labels=3` (equipment context) or `num_labels=20` (taxonomy v0)    | Softmax vector over clip classes                                                                                    |

**Primary spark frame model — YOLO11n object detection with RoI severity classification**

This is a **custom multi-task extension of YOLO11n**, not a separate model taxonomy. Architecturally it is:

- A **single-stage object detector** (YOLO family, nano variant) that predicts one bounding-box class (spark region).
- Plus a **region classifier** on pooled neck features for each predicted box (the same pattern as Faster R-CNN’s box head, but the RoIs come from the YOLO detections on the shared P3 map).

One forward pass through the shared trunk per frame:

1. **Convolutional trunk** — Pretrained YOLO11n modules 0–22 (PAN-FPN neck) yield P3, P4, P5 feature maps (P3 stride 8).
2. **Detection head** — Ultralytics **Detect** head with `nc=1`. Trained with **v8DetectionLoss**; at inference, non-maximum suppression (`conf` / IoU thresholds; demonstration default `conf=0.45`).
3. **RoI severity classifier** — For each box after NMS, **RoIAlign** on P3 (`4×4` bins, scale 1/8) → flatten → two-layer MLP (hidden **128**, ReLU) → **three** logits → softmax for mutually exclusive spark tiers. Tier strings match taxonomy v0 classes 1–3 (item **2.3.2**).

**Training (demonstration recipe v2.1)** — Letterbox 640; train-only augmentations; **120** epochs, cosine schedule; loss = detection loss + tier cross-entropy on ground-truth boxes. The demonstration registry stores the fine-tuned weights as one checkpoint file per modality/line.

**Yellow flame** (taxonomy class 4) has no fourth logit on this RoI classifier yet; label it via ViViT taxonomy training or a future four-way RoI head when data allows.

**Alternate frame model — YOLO11n multiclass detection (**`nc=3`**)**

Standard ultralytics **DetectionModel**: three detection classes (normal spark, spark, excessive spark) with no separate RoI classifier. The demonstration can load this bundle instead of detect-plus-RoI when comparing training recipes.

**Overhead line YOLO pair**

Two independent Ultralytics **YOLO** checkpoints:

- **Insulator model** — full-frame object detection; class vocabulary is a single section-insulator label.
- **Neutral-section model** — runs on crops derived from the labelling export (crop boxes are not full-frame OPMS semantics). Each head uses standard YOLO box regression and class confidence.

Equipment segment post-processing (minimum frame count, duration ms, gap bridging on timestamps) is **algorithmic**, not a learned layer.

**ViViT-B clip classifiers**

Architecture follows Hugging Face **VivitForVideoClassification**: patch embedding over a spatio-temporal tube, transformer encoder, linear classifier.

- **Equipment-context head (**`num_labels=3`**)** — Overlap, Phase Break, Section Insulator (demo class strings tied to OPMS context folders).
- **Taxonomy head (**`num_labels=20`**)** — softmax over all identified and false-positive names in item **2.3.2** when trained with the twenty-class manifest flag.
- **Preprocessor** — `VivitImageProcessor` with `interpolate_pos_encoding=True` at inference when frame count differs from pretraining.
- **Optional side auxiliary** — small ViViT-based left/right camera classifier crops the horizontal field before the main clip forward pass.

Training defaults: Adam-style fine-tuning (`lr≈2e-5`), small batch, few epochs on jsonl manifests built from curated clips.

**Deterministic post-processors on model outputs**

These are not neural layers but are part of the published scoring semantics:

- **Arc segments** — From per-frame `spark_conf` series: threshold, then merge runs separated by gaps ≤ **250 ms** (demonstration spark worker). Yields `start_ms`, `end_ms`, `duration_ms` for duration-band labels (taxonomy classes 8–9) once Engineer-agreed thresholds are applied.
- **Peak selection** — Highest `spark_conf` box (tie-break `tier_conf`) defines the default tier for queue display.
- **Overhead line equipment naming** — Rule layer over detector boxes, landmark session, and user mapping table (PS Appendix D); see item **2.3.2**.

**Application Programming Interface**

Inference hosts load one family per worker process in item **2.1.2**. Registry versions in item **2.1.4** record family id, `num_labels` or tier count, and inference hyperparameters (`conf`, `num_frames`, trim seconds).

#### 2.3.2 Taxonomy v0 and overhead line context

This section is the **label schema** for training manifests, classifier `id2label` maps, and suggestion strings. [PS §3.3.19.3.1–2; §5.5.5]

Per-class label volume targets follow the PS sample ceilings (up to two thousand samples per class where applicable). Appendix H reference frames in this document illustrate false-positive appearance classes.

**Identified classes (ten)**

| # | Class name |
| - | ---------- |
| 1 | Normal spark |
| 2 | Spark |
| 3 | Excessive spark |
| 4 | Yellow flame |
| 5 | Section insulator |
| 6 | Overlap |
| 7 | Phase break (neutral section) |
| 8 | Arc — short duration |
| 9 | Arc — long duration |
| 10 | Arc — other |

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

**Labelling-only class:** **False detection** — clip is not one of the ten identified classes; queues exports for false-positive training.

Overhead line equipment naming on the Man Machine Interface combines detector outputs with user mapping tables and landmark session context, consistent with Appendix D examples in **Appendix C** of this document.

#### 2.3.3 Training splits, metrics gates, and verification record

This section covers how models are evaluated before promotion and what evidence accompanies deployment acceptance. [PS §4.4.3; §3.3.19.5.1.2–3; §5.5.3; §5.5.6; §5.5.6.1–3]

**Achievement approach**

- Training, validation, and test partitions split by calendar date and location rather than random frames, so tunnel, lighting, and rolling-stock conditions do not leak between splits.
- Visible-light and infrared each maintain splits and metrics; an infrared checkpoint promotes only when infrared held-out data satisfies the gates below, even if visible-light models are already in production (see visible-light and infrared model parity under item **2.3**).
- Each class reports F1 score on held-out data; classification models target F1 greater than or equal to 0.80 unless the Engineer approves an alternative, and spark tiers shared with East Rail Line OACS must exceed the East Rail baseline where those classes exist.
- Promotion through item **2.1.4** requires per-class F1 review without regression against the in-service production model unless the Engineer documents an exception.
- Model Verification Record submissions include prediction files with fault identifiers, human observations on source video clips, and observation on the frames or images used for scoring, meeting the PS accuracy and sample-count rules for each line unless the Engineer approves otherwise.
- Full-clip scoring uses frame coverage adequate to avoid conclusions that contradict the source five-second high-definition clip.

**Application Programming Interface**

Evaluation metrics surface through `GET /api/v1/ml/training/jobs/{job_id}/metrics` in item **2.1.4** for Man Machine Interface training views. Model Verification Record artefacts are deliverable documents linked to registry versions and are not duplicated as a separate inference API.

---

## Appendix A. Definitions and abbreviations

The following items are taken from the Particular Specification [2.1] [2.2] [2.3]. Definitions in the Conditions of Contract also apply to the Particular Specification [2.1].

**A-1. Contractor** — The Contractor shall be responsible for the works in this project. [2.1]

**A-2. Data Studio** — An MTR data team, responsible for the collection and integration of data from various asset for performing cross-system analytics. [2.1]

**A-3. Delivered System (DS)** — Refers collectively to all the systems, and software to be provided by the Contractor under the Contract. [2.1]

**A-4. Engineer** — Refers Data Studio Data Engineer or Data Analyst. [2.1]

**A-5. Non-Traffic Hours (NTH)** — For railway lines where traction current is switched off after close of traffic – period between the time traction current is actually switched off at close of traffic and the time of switching on traction current published in the Working Timetable or amended in a Traffic Notice or other publication. For railway lines where traction current is not switched off after close of traffic – period between the time of passage of the last train at close of traffic and the running of the first train published in the Working Timetable or amended in a Traffic Notice or other publication. [2.1]

**A-6. Traffic Hours (TH)** — For railway lines where traction current is switched off after close of traffic – period between when the time traction current is switched on each morning and the time when it is switched off at night. For railway lines where traction current is not switched off after close of traffic – period between the time of the first train each morning and the actual time of the last train at night. [2.1]

**A-7. API** — Application Programming Interface. [2.2]

**A-8. AWS** — Amazon Web Services. [2.2]

**A-9. CDN** — Corporate Data Network. [2.2]

**A-10. CICD** — Continuous Integration / Continuous Deployment. [2.2]

**A-11. CNN** — Convolutional Neural Network. [2.2]

**A-12. DAR** — Design Approval Request. [2.2]

**A-13. DLP** — Defects Liability Period. [2.2]

**A-14. HDMI** — High Definition Multimedia Interface. [2.2]

**A-15. JSON** — JavaScript Object Notation. [2.2]

**A-16. ML** — Machine Learning. [2.2]

**A-17. MMI** — Man Machine Interface. [2.2]

**A-18. NTP** — Network Time Protocol. [2.2]

**A-19. OACS** — Overhead Line Alarm Classification System. [2.2]

**A-20. OHL** — Overhead Line. [2.2]

**A-21. OPMS** — Overhead Line Pantograph Monitoring system. [2.2]

**A-22. O&M** — Operations and Maintenance. [2.2]

**A-23. PMPC** — Performance Monitor and Production Control. [2.2]

**A-24. PS** — Particular Specification. [2.2]

**A-25. S3** — Simple Storage Service. [2.2]

**A-26. T&C** — Test and Commissioning. [2.2]

**A-27. UAT** — User Acceptance Test. [2.2]

**A-28. WAF** — Web Application Firewall. [2.2]

**A-29. EAL** — East Rail Line. [2.3]

**A-30. KTL** — Kwun Tong Line. [2.3]

**A-31. LRL** — Light Rail Line. [2.3]

**A-32. TCL** — Tung Chung Line. [2.3]

**A-33. TML** — Tuen Ma Line. [2.3]

---

## Appendix B. Contract requirements

Verbatim extracts from Particular Specification Q115388 (Issue 2, Rev. 1). ++**Machine learning module**++, ++**model**++, and ++**pipeline**++ clauses only.

### How to read this appendix

Each **PS ###** section may include contract lead-in text above the table, then the requirement table. **Item** = that section’s PS clause root; **Subitem** = full dotted path for each bullet; **Type** and **Requirement** as below.

| Column | Meaning |
| ------ | ------- |
| **Item** | PS clause root for the section (e.g. `3.3.19`, `4.2.1`, `1.5(a)`). Same value for every row in that section’s table. |
| **Subitem** | Full PS reference (e.g. `4.2.1.1.1`, `3.2.1.c`, `4.5.11.35`). |
| **Type** | `[ML]`, `[Pipeline]`, `[Approach]`, or `[API]`. |
| **Requirement (verbatim)** | PS wording for that row. |

### Deliverable prefixes

| Prefix | Meaning |
|--------|---------|
| **[ML]** | Models, labels, metrics, labelling, inference outputs, model performance |
| **[Pipeline]** | Training/inference jobs, deploy, registry, ingest, pre-processing, MLOps execution |
| **[Approach]** | Design choices, analytics method, MLOps, deployment constraints |
| **[API]** | Interfaces and data access (MMI, OACS API, job/dataset CRUD) |

### PS 1.1 — Introduction

| Item | Subitem | Type           | Requirement (verbatim)                                                                                                                                                                                                   |
| ---- | ------- | -------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 1.1  | —       | **[Approach]** | This Particular Specification (PS) describes the requirements for the Overhead Line Alarm Classification System (OACS) development project for enhancing Overhead Line Pantograph Monitoring system (OPMS) of TML & TCL. |

### PS 1.3 — General Information

| Item | Subitem | Type           | Requirement (verbatim)                                                                                                                                                                         |
| ---- | ------- | -------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1.3  | —       | **[Approach]** | This project is to develop the OACS that is powered by statistics and other AI technologies, which aims to reduce the false alarm rate from Overhead Line Pantograph Monitoring system (OPMS). |

### PS 1.5(a)

a) To design and deliver an OACS application for reducing the false alarm including but not limited to:

| Item    | Subitem        | Type                                                                              | Requirement (verbatim) |
| ------- | -------------- | --------------------------------------------------------------------------------- | ---------------------- |
| 1.5(a)  | 1.5.1          | **[API]**                                                                         | Web-based MMI          |
| 1.5.1.1 | **[API]**      | Verification module                                                               |                        |
| 1.5.1.2 | **[API]**      | Dashboard module                                                                  |                        |
| 1.5.1.3 | **[API]**      | Admin module                                                                      |                        |
| 1.5.1.4 | **[ML]**       | ++**Machine learning module**++                                                   |                        |
| 1.5.2   | **[API]**      | Backend system                                                                    |                        |
| 1.5.2.1 | **[API]**      | Dashboard and analytics backend module                                            |                        |
| 1.5.2.2 | **[API]**      | Security module                                                                   |                        |
| 1.5.2.3 | **[API]**      | Data import and export module                                                     |                        |
| 1.5.2.4 | **[API]**      | Database and network configuration management module                              |                        |
| 1.5.2.5 | **[API]**      | API module                                                                        |                        |
| 1.5.3   | **[ML]**       | ++**Machine Learning Models**++                                                   |                        |
| 1.5.4   | **[Pipeline]** | ++**Machine learning pipelines**++                                                |                        |
| 1.5.5   | **[Approach]** | For examples of false alarms from OPMS, please refer to Appendix B under this PS. |                        |

### PS 1.5(b)

| Item   | Subitem | Type      | Requirement (verbatim)                                                                                                         |
| ------ | ------- | --------- | ------------------------------------------------------------------------------------------------------------------------------ |
| 1.5(b) | —       | **[API]** | The provision of an Application Program Interface (API) of OACS application for external interface to retrieve processed data. |

### PS 3.1.1 — The OACS shall include the specified OPMS and shall be capable of incorporating future OPMS expansion into the OACS.

The scope of this project shall include:

| Item    | Subitem        | Type                                                               | Requirement (verbatim) |
| ------- | -------------- | ------------------------------------------------------------------ | ---------------------- |
| 3.1.1   | 3.1.1.1        | **[Approach]**                                                     | ++**Tuen Ma Line**++   |
| 3.1.1.2 | **[Approach]** | ++**Tung Chung Line**++                                            |                        |
| 3.1.1.3 | —              | ~~Light Rail Line (Optional)~~                                     |                        |
| 3.1.1.4 | —              | ~~Kwun Tong Line (Optional)~~                                      |                        |
| 3.1.1.5 | —              | ~~East Rail Line (Optional, migration of existing model)~~         |                        |
| 3.1.1.6 | —              | ~~Machine learning model counting the number of masts (Optional)~~ |                        |

### PS 3.2.1.c — ++**Machine learning model**++

| Item    | Subitem | Type     | Requirement (verbatim)                                                 |
| ------- | ------- | -------- | ---------------------------------------------------------------------- |
| 3.2.1.c | —       | **[ML]** | Detail requirement as stated in Section 4 and 5 in this Specification. |

### PS 3.2.1.d — ++**Machine learning pipeline**++

| Item      | Subitem        | Type                                                                                                               | Requirement (verbatim)          |
| --------- | -------------- | ------------------------------------------------------------------------------------------------------------------ | ------------------------------- |
| 3.2.1.d   | 3.2.1.d.1      | **[Pipeline]**                                                                                                     | Workflow and alarm notification |
| 3.2.1.d.2 | **[Approach]** | Adopt ++**MLOps approach**++ to ++**monitor the machine learning pipeline and enable continuous model training**++ |                                 |
| 3.2.1.d.3 | **[API]**      | Interfacing with API endpoint                                                                                      |                                 |
| 3.2.1.d.4 | **[Pipeline]** | Detail requirements as stated in Section 4 and 5 in this Specification.                                            |                                 |

### PS 3.3.19 — Provision of the ++**Machine learning service**++ including but not limited to ++**pipelines**++, ++**model**++ and ++**labelling**++ platform:

| Item       | Subitem  | Type                                                                                                                                                                                                                                                                              | Requirement (verbatim)                                                                                                                                                                                                       |
| ---------- | -------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 3.3.19     | 3.3.19.1 | **[Pipeline]**                                                                                                                                                                                                                                                                    | The Contractor shall supply and configure the below AWS services to enable the workflow and alarm notification and adopt the approach to ++**monitor the machine learning pipeline and enable continuous model training**++. |
| 3.3.19.2   | **[ML]** | The Contractor shall supply the design, implement, configuration, testing, commissioning, and training documentation for the provision of the ++**machine learning model**++ and associated functionality.                                                                        |                                                                                                                                                                                                                              |
| 3.3.19.3   | **[ML]** | The Contractor shall perform the ++**tagging & labelling**++ tasks and other preparation tasks required to train at least two ++**machine learning models**++, one for ++**visible light footage**++ and the other for ++**infrared footage**++, with the following requirements: |                                                                                                                                                                                                                              |
| 3.3.19.3.1 | **[ML]** | Include up to 10 identified data classes, including but not limited to different electric arc types and their duration and OHL equipment.                                                                                                                                         |                                                                                                                                                                                                                              |
| 3.3.19.3.2 | **[ML]** | Include up to 10 false positive classes.                                                                                                                                                                                                                                          |                                                                                                                                                                                                                              |
| 3.3.19.3.3 | **[ML]** | Each class should be tagged with up to 2000 samples.                                                                                                                                                                                                                              |                                                                                                                                                                                                                              |
| 3.3.19.4   | **[ML]** | The Contractor shall design the ++**machine learning module**++ to achieve the following functionalities:                                                                                                                                                                         |                                                                                                                                                                                                                              |
| 3.3.19.4.1 | **[ML]** | Acknowledge the alarm records by verifying the result interfered by each ++**machine learning model**++.                                                                                                                                                                          |                                                                                                                                                                                                                              |
| 3.3.19.4.2 | **[ML]** | Verify the default label and confirm the true label for ++**continuous model training**++ for each ++**machine learning model**++.                                                                                                                                                |                                                                                                                                                                                                                              |
| 3.3.19.5   | **[ML]** | The Contractor shall design the functionality of the ++**machine learning module**++ to achieve the following technical requirements:                                                                                                                                             |                                                                                                                                                                                                                              |

*(In the issued PS PDF (Issue 2 Rev. 1), no enumerated AWS services appear after “configure the below AWS services” on pages 10–11.)*

### PS 3.3.19.a — ++**Machine learning model**++ performance:

| Item         | Subitem    | Type                                                                                                                                                                  | Requirement (verbatim)    |
| ------------ | ---------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------- |
| 3.3.19.a     | 3.3.19.5.1 | **[ML]**                                                                                                                                                              | False alarm rate metrics: |
| 3.3.19.5.1.1 | **[ML]**   | The System shall support ++**model quality metrics**++, such as ++**accuracy monitoring**++                                                                           |                           |
| 3.3.19.5.1.2 | **[ML]**   | The classification model shall be able to accurately identify each class by F1 >= 0.80.                                                                               |                           |
| 3.3.19.5.1.3 | **[ML]**   | For classes that exist in the current EAL OACS, namely normal spark, spark, excessive spark and yellow flame, the performance of the model should exceed that in EAL. |                           |

### PS 3.3.19.b — ++**Machine learning model**++ quality:

| Item       | Subitem        | Type                                                                                           | Requirement (verbatim)                                                                                                                                                                                                                 |
| ---------- | -------------- | ---------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 3.3.19.b   | 3.3.19.5.2     | **[ML]**                                                                                       | The System shall support ++**data quality monitoring**++ (e.g. missing data), ++**bias drift monitoring**++ (e.g. outlier detection), ++**feature attribution drift monitoring**++ (e.g. data distribution shift) in the scheduled job |
| 3.3.19.5.3 | **[Pipeline]** | The ++**model retrain**++ shall be scheduled to maintain the accuracy of the OACS application. |                                                                                                                                                                                                                                        |

### PS 3.3.19.c — Machine learning workflow and alarm notification

| Item         | Subitem    | Type                                                                                                                                         | Requirement (verbatim)                                                        |
| ------------ | ---------- | -------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------- |
| 3.3.19.c     | 3.3.19.5.4 | **[API]**                                                                                                                                    | The Delivered System shall include the following types of alarm notification: |
| 3.3.19.5.4.1 | **[API]**  | Pop-up message in the MMI.                                                                                                                   |                                                                               |
| 3.3.19.5.4.2 | **[API]**  | Email notification.                                                                                                                          |                                                                               |
| 3.3.19.5.5   | **[API]**  | The alarm notification shall fulfill the following:                                                                                          |                                                                               |
| 3.3.19.5.5.1 | **[API]**  | Delivered System shall be able to send out notification to user for following up if the verified alarm is a true alarm by the above methods: |                                                                               |
| 3.3.19.5.5.2 | **[API]**  | Delivered System shall be able to send out reminder to user for outstanding alarm that has not been verified for every month.                |                                                                               |
| 3.3.19.5.5.3 | **[API]**  | Delivered System shall be able to send out notification for increased alarm count at a particular location.                                  |                                                                               |
| 3.3.19.5.5.4 | **[API]**  | Delivered System shall be able to allow user to set custom alarm on user defined logic.                                                      |                                                                               |
| 3.3.19.5.5.5 | **[API]**  | Delivered system shall allow users to configure the alarm thresholds in the MMI.                                                             |                                                                               |
| 3.3.19.5.5.6 | **[API]**  | The Delivered System shall identify the location of the occurrence accurately and include this information in the alarm details.             |                                                                               |

### PS 3.3.19.d — ++**Machine learning pipeline**++

| Item         | Subitem        | Type                                                                                                                                                                                                                                                                                                             | Requirement (verbatim)                                     |
| ------------ | -------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------- |
| 3.3.19.d     | 3.3.19.5.6     | **[Pipeline]**                                                                                                                                                                                                                                                                                                   | ++**Data pre-processing and model training**++ environment |
| 3.3.19.5.6.1 | **[Pipeline]** | The ++**machine learning pipeline**++ shall be able to be performed in Python language on both ++**local workstation**++ and ++**AWS SageMaker**++.                                                                                                                                                              |                                                            |
| 3.3.19.5.6.2 | **[ML]**       | ++**Feature engineering**++ shall be performed include but not limited to ++**image padding**++ and ++**image augmentation**++ to facilitate model training.                                                                                                                                                     |                                                            |
| 3.3.19.5.6.3 | **[ML]**       | Different machine learning or deep learning algorithms shall be developed in OACS ++**machine learning module**++ including but not limited to ++**image classification algorithm**++, ++**semantic segmentation algorithm**++ or ++**object detection algorithm**++ to minimize the fault alarm rate from OPMS. |                                                            |

3.4 Options
The overhead line alarm classification system and dashboard for TML and TCL will be implemented as a pilot scheme. The OACS setup should be able to be converted for use on other existing lines as an optional item.
This option will not be included in the initial cost. Only the costs related to design adjustments, delivery, testing, and commissioning for other lines will be charged under the optional item.
The followings are the Options to Contract which may be exercised by the Employer any time prior to the latest date for exercising of each Option stated in the Form of Tender:

### PS 3.4.1–3.4.5 — Optional items

| Item  | Subitem        | Type                                                                                                                                                                                                | Requirement (verbatim)                                                                                                              |
| ----- | -------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------- |
| 3.4.1 | —              | **[ML]**                                                                                                                                                                                            | 3.4.1 Option 1 – Expand the provision of the Delivered System to the following line with Machine learning service: Light Rail Line. |
| 3.4.2 | **[ML]**       | 3.4.2 Option 2 – Expand the provision of the Delivered System to the following line with Machine learning service: Kwun Tong Line.                                                                  |                                                                                                                                     |
| 3.4.3 | **[ML]**       | 3.4.3 Option 3 – Provision of the Delivered System in addition to the migration of MTR existing OACS of the following line with Machine learning service: East Rail Line.                           |                                                                                                                                     |
| 3.4.4 | **[ML]**       | 3.4.4 Option 4 – Provision of a machine learning model integrated with the platform which can count the number of masts appeared before and after the electric arc occurrence in the video footage. |                                                                                                                                     |
| 3.4.5 | **[Approach]** | 3.4.5 In the event of Option 1 / Option 2 / Option 3 / Option 4 exercised by the Employer, the Contractor shall conduct the design, delivery, test and commissioning.                               |                                                                                                                                     |

### PS 4.1.8

The Contractor shall ensure that development of the Delivered System shall be modular based design allowing for future line expansion and development with minimal changes, to achieve the false alarm rate reduction. It is an integrated system consisting of the following sub-systems, namely:

| Item        | Subitem        | Type                                               | Requirement (verbatim) |
| ----------- | -------------- | -------------------------------------------------- | ---------------------- |
| 4.1.8       | 4.1.8.1        | **[API]**                                          | Web-based MMI:         |
| 4.1.8.1.1   | **[API]**      | Verification module                                |                        |
| 4.1.8.1.2   | **[API]**      | Dashboard module                                   |                        |
| 4.1.8.1.3   | **[API]**      | Admin module                                       |                        |
| 4.1.8.1.4   | **[ML]**       | ++**Machine learning module**++                    |                        |
| 4.1.8.2     | **[API]**      | Backend system                                     |                        |
| 4.1.8.2.1   | **[API]**      | Web server (i.e. host of web-based MMI)            |                        |
| 4.1.8.2.2   | **[API]**      | Application server                                 |                        |
| 4.1.8.2.2.1 | **[API]**      | Security module                                    |                        |
| 4.1.8.2.2.2 | **[API]**      | Data import and export module                      |                        |
| 4.1.8.2.2.3 | **[API]**      | Dashboard and analytics backend module             |                        |
| 4.1.8.2.2.4 | **[API]**      | Database & network configuration management module |                        |
| 4.1.8.2.2.5 | **[API]**      | API module                                         |                        |
| 4.1.8.2.3   | **[API]**      | Database server                                    |                        |
| 4.1.8.3     | **[Pipeline]** | ++**Machine learning pipeline**++                  |                        |

### PS 4.2.1

The Contractor shall design, develop, and deliver a user-friendly web-based OACS MMI to support the below operation functions:

| Item          | Subitem        | Type                                                                                                                                                                                                                                                                                    | Requirement (verbatim) |
| ------------- | -------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------- |
| 4.2.1         | 4.2.1.1        | **[API]**                                                                                                                                                                                                                                                                               | Verification module    |
| 4.2.1.1.1     | **[API]**      | Query alarm information.                                                                                                                                                                                                                                                                |                        |
| 4.2.1.1.2     | **[API]**      | View and edit (e.g. add tagging) an alarm information view.                                                                                                                                                                                                                             |                        |
| 4.2.1.1.3     | **[ML]**       | Label the alarm records manually.                                                                                                                                                                                                                                                       |                        |
| 4.2.1.2       | **[API]**      | Dashboard module                                                                                                                                                                                                                                                                        |                        |
| 4.2.1.2.1     | **[API]**      | View and interact with reports, charts, dashboard, and the statistical analysis conducted by the Delivered System with the predefined combination of the fields in concerned datasets of the OACS with filtering and sorting functions available to the user.                           |                        |
| 4.2.1.2.2     | **[Approach]** | View and interact with resources within dashboard module with statistical inference conducted by the Delivered System to minimize the false alarm numbers.                                                                                                                              |                        |
| 4.2.1.2.3     | **[ML]**       | Review the label effort by tracking the maintenance ground truth activity by user in a separate page, and can be filtered based on daily/monthly, fault section, mainline, up/down/all track criteria.                                                                                  |                        |
| 4.2.1.2.4     | **[ML]**       | Quick review on prospective of predicted/ ground truth data in monthly / weekly format.                                                                                                                                                                                                 |                        |
| 4.2.1.2.5     | **[ML]**       | Take model accuracy chart as reference, in compare ground truth result of correct/wrong spark to evaluate necessary of process retrain on ML model.                                                                                                                                     |                        |
| 4.2.1.2.6     | **[ML]**       | Consider the necessity of retraining the ML model by clearly display the number of fault in the chart.                                                                                                                                                                                  |                        |
| 4.2.1.2.7     | **[ML]**       | Forecast whether the model's performance will improve or decline in the future by visualizing the percentage change of the verified ground truth.                                                                                                                                       |                        |
| 4.2.1.2.8     | **[API]**      | Monitor operator performance via activity chart, which evaluates the frequency of labelling work performed by different operators.                                                                                                                                                      |                        |
| 4.2.1.2.9     | **[API]**      | Export reports and graphs.                                                                                                                                                                                                                                                              |                        |
| 4.2.1.2.10    | **[API]**      | Compare results of before and after site adjustments by flexible dashboard filters.                                                                                                                                                                                                     |                        |
| 4.2.1.3       | **[API]**      | Admin module                                                                                                                                                                                                                                                                            |                        |
| 4.2.1.3.1     | **[API]**      | User management module                                                                                                                                                                                                                                                                  |                        |
| 4.2.1.3.1.1   | **[API]**      | Create a user                                                                                                                                                                                                                                                                           |                        |
| 4.2.1.3.1.2   | **[API]**      | Modify a user                                                                                                                                                                                                                                                                           |                        |
| 4.2.1.3.1.3   | **[API]**      | Delete a user                                                                                                                                                                                                                                                                           |                        |
| 4.2.1.3.1.4   | **[API]**      | User Login                                                                                                                                                                                                                                                                              |                        |
| 4.2.1.3.1.5   | **[API]**      | User Logout                                                                                                                                                                                                                                                                             |                        |
| 4.2.1.3.2     | **[API]**      | Role management module                                                                                                                                                                                                                                                                  |                        |
| 4.2.1.3.2.1   | **[API]**      | Create a role                                                                                                                                                                                                                                                                           |                        |
| 4.2.1.3.2.2   | **[API]**      | Modify a role                                                                                                                                                                                                                                                                           |                        |
| 4.2.1.3.2.3   | **[API]**      | Delete a role                                                                                                                                                                                                                                                                           |                        |
| 4.2.1.3.3     | **[API]**      | Data management module                                                                                                                                                                                                                                                                  |                        |
| 4.2.1.3.3.1   | **[API]**      | Import and export an alarm information (e.g. manual labelled records and inference labelled records) and associated information (e.g. image)                                                                                                                                            |                        |
| 4.2.1.4       | **[ML]**       | Machine learning module                                                                                                                                                                                                                                                                 |                        |
| 4.2.1.4.1     | **[Pipeline]** | Model training – New Training module                                                                                                                                                                                                                                                    |                        |
| 4.2.1.4.1.1   | **[Pipeline]** | Train a new model with the input data configuration                                                                                                                                                                                                                                     |                        |
| 4.2.1.4.2     | **[Pipeline]** | Model training - Training result module                                                                                                                                                                                                                                                 |                        |
| 4.2.1.4.2.1   | **[Pipeline]** | Train a new model                                                                                                                                                                                                                                                                       |                        |
| 4.2.1.4.2.2   | **[API]**      | Review the trained model performance in concerned datasets of the OACS with filtering and sorting functions available to the user, including but not limited to:                                                                                                                        |                        |
| 4.2.1.4.2.2.1 | **[API]**      | Training id/ Name                                                                                                                                                                                                                                                                       |                        |
| 4.2.1.4.2.2.2 | **[API]**      | Trained model storage                                                                                                                                                                                                                                                                   |                        |
| 4.2.1.4.2.2.3 | **[API]**      | Training job creation time                                                                                                                                                                                                                                                              |                        |
| 4.2.1.4.2.2.4 | **[API]**      | Training job duration                                                                                                                                                                                                                                                                   |                        |
| 4.2.1.4.2.2.5 | **[API]**      | Training job status                                                                                                                                                                                                                                                                     |                        |
| 4.2.1.4.2.2.6 | **[API]**      | Deployment status                                                                                                                                                                                                                                                                       |                        |
| 4.2.1.4.2.3   | **[Pipeline]** | Deploy the selected model                                                                                                                                                                                                                                                               |                        |
| 4.2.1.4.2.4   | **[ML]**       | Build the reports, charts, and dashboard, and conduct the statistical analysis by the predefined combination of the fields in concerned datasets of the OACS machine learning training result with filtering and sorting functions available to the user, including but not limited to: |                        |
| 4.2.1.4.2.4.1 | **[ML]**       | F1 curve                                                                                                                                                                                                                                                                                |                        |
| 4.2.1.4.2.4.2 | **[ML]**       | Confusion Matrix                                                                                                                                                                                                                                                                        |                        |
| 4.2.1.4.3     | **[Pipeline]** | Inference Admin - New inference job module                                                                                                                                                                                                                                              |                        |
| 4.2.1.4.3.1   | **[ML]**       | Label the selected alarm records with one-click functionality by the machine learning model inference functionality                                                                                                                                                                     |                        |
| 4.2.1.4.3.2   | **[ML]**       | Label the selected alarm records with the machine learning model inference functionality                                                                                                                                                                                                |                        |
| 4.2.1.4.4     | **[Pipeline]** | Inference Admin – Inference result module                                                                                                                                                                                                                                               |                        |
| 4.2.1.4.4.1   | **[API]**      | Query and view the historical inference record in concerned datasets of the OACS with filtering and sorting functions available to the user, including but not limited to:                                                                                                              |                        |
| 4.2.1.4.4.1.1 | **[API]**      | Inference job id/ Name                                                                                                                                                                                                                                                                  |                        |
| 4.2.1.4.4.1.2 | **[API]**      | Inference job creation time                                                                                                                                                                                                                                                             |                        |
| 4.2.1.4.4.1.3 | **[API]**      | Inference job duration                                                                                                                                                                                                                                                                  |                        |
| 4.2.1.4.4.1.4 | **[API]**      | Inference job status                                                                                                                                                                                                                                                                    |                        |
| 4.2.1.4.4.1.5 | **[API]**      | Inference job alarm records                                                                                                                                                                                                                                                             |                        |
| 4.2.1.4.4.1.6 | **[ML]**       | Inference job output                                                                                                                                                                                                                                                                    |                        |

### PS 4.2.2

| Item  | Subitem | Type     | Requirement (verbatim)                                                                                                |
| ----- | ------- | -------- | --------------------------------------------------------------------------------------------------------------------- |
| 4.2.2 | —       | **[ML]** | 4.2.2 The web user interface of OACS shall allow the user to visualise the performance of the machine learning model. |

### PS 4.2.3

| Item  | Subitem | Type      | Requirement (verbatim)                                          |
| ----- | ------- | --------- | --------------------------------------------------------------- |
| 4.2.3 | —       | **[API]** | 4.2.3 The suggested web-based OACS MMI refer to the Appendix C. |

 *(PS Appendix C: Machine learning module MMI examples Figures 4a–5d are figures only in Issue 2 Rev. 1.)*

### PS 4.3.1

| Item  | Subitem | Type      | Requirement (verbatim)                                                                                                                                                                                 |
| ----- | ------- | --------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 4.3.1 | —       | **[API]** | The provision of the secure communication between the client and the application server. The methodology and technical protocol used shall be proposed by the Contractor and approved by the Engineer. |

### PS 4.3.2

| Item      | Subitem        | Type                                                                                                                                                                                                                                                                                                                               | Requirement (verbatim)                                                                                                                                                                                  |
| --------- | -------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 4.3.2     | 4.3.2.1        | **[API]**                                                                                                                                                                                                                                                                                                                          | The provision of the secure communication between the web server and the database server. The methodology and technical protocol used shall be proposed by the Contractor and approved by the Engineer. |
| 4.3.2.2   | **[API]**      | Security module                                                                                                                                                                                                                                                                                                                    |                                                                                                                                                                                                         |
| 4.3.2.2.1 | **[API]**      | Manage user identity, user credential and authorization rights (e.g. Create, delete, update)                                                                                                                                                                                                                                       |                                                                                                                                                                                                         |
| 4.3.2.2.2 | **[API]**      | Authenticate access to different applications and systems.                                                                                                                                                                                                                                                                         |                                                                                                                                                                                                         |
| 4.3.2.3   | **[Pipeline]** | Data import and export module                                                                                                                                                                                                                                                                                                      |                                                                                                                                                                                                         |
| 4.3.2.3.1 | **[API]**      | Allow the user to import and export the desired data in common file formats.                                                                                                                                                                                                                                                       |                                                                                                                                                                                                         |
| 4.3.2.3.2 | **[Pipeline]** | The Contractor shall design and develop an automatic script to export the data and the video files from the data source.                                                                                                                                                                                                           |                                                                                                                                                                                                         |
| 4.3.2.3.3 | **[Pipeline]** | The Contractor shall be responsible for the data connection for existing data source from extraction from on-premise operation console to the MTR cloud data lake in AWS S3.                                                                                                                                                       |                                                                                                                                                                                                         |
| 4.3.2.4   | **[Approach]** | Dashboard and analytics backend module                                                                                                                                                                                                                                                                                             |                                                                                                                                                                                                         |
| 4.3.2.4.1 | **[API]**      | Allow the user to build the reports, chart and dashboard and conduct the statistical analysis by defining the predefined combination of the fields in concerned datasets of the OACS with filtering and sorting functions available to the user. The methodology shall be proposed by the Contractor and approved by the Engineer. |                                                                                                                                                                                                         |
| 4.3.2.4.2 | **[Approach]** | Allow the user to conduct the statistical inference to suggest the probability of the false alarm rate to minimize the false alarm rate. The methodology shall be proposed by the Contractor and approved by the Engineer.                                                                                                         |                                                                                                                                                                                                         |
| 4.3.2.5   | **[API]**      | Database & network configuration management module                                                                                                                                                                                                                                                                                 |                                                                                                                                                                                                         |
| 4.3.2.5.1 | **[API]**      | System configuration (e.g. database configuration, proxy setting, route setting)                                                                                                                                                                                                                                                   |                                                                                                                                                                                                         |
| 4.3.2.5.2 | **[API]**      | Parameters setting (e.g. global variable, layout, color)                                                                                                                                                                                                                                                                           |                                                                                                                                                                                                         |
| 4.3.2.6   | **[API]**      | API module for OACS                                                                                                                                                                                                                                                                                                                |                                                                                                                                                                                                         |
| 4.3.2.7   | **[API]**      | The provision of API data shall be the predefined combination of the fields in concerned datasets of the OACS available to the user. The methodology shall be proposed by the Contractor and approved by the Engineer.                                                                                                             |                                                                                                                                                                                                         |
| 4.3.2.8   | **[API]**      | The API shall support retrieving, creating, updating, and deleting the data to multiple interfaces concurrently through a standard protocol (POST, PUT, PATCH, DELETE, GET) approved by the Employer’s Engineer.                                                                                                                   |                                                                                                                                                                                                         |
| 4.3.2.9   | **[API]**      | The Contractor shall ensure that the frequent API call is prohibited in the Platform to protect from any kind of attack.                                                                                                                                                                                                           |                                                                                                                                                                                                         |

### PS 4.4 — ++**Machine learning model**++

4.4.2 The computer vision algorithms or machine learning techniques shall include but not be limited to:

| Item    | Subitem  | Type                                                                                                                                                                                                                                                                       | Requirement (verbatim)                                                                                                                                                                                                                                                      |
| ------- | -------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 4.4     | 4.4.1    | **[ML]**                                                                                                                                                                                                                                                                   | 4.4.1 The Contractor shall design, develop, and deliver the optimized CNN-based or other architectures with efficient hyperparameter setting to minimize the false alarm rate, which shall be evaluated by the designed metrics, unless otherwise approved by the Engineer. |
| 4.4.2.1 | **[ML]** | Convolution Neural Network (CNN)                                                                                                                                                                                                                                           |                                                                                                                                                                                                                                                                             |
| 4.4.2.2 | **[ML]** | Object Detection Algorithm                                                                                                                                                                                                                                                 |                                                                                                                                                                                                                                                                             |
| 4.4.2.3 | **[ML]** | Single or multiple-step models                                                                                                                                                                                                                                             |                                                                                                                                                                                                                                                                             |
| 4.4.2.4 | **[ML]** | Model stacking                                                                                                                                                                                                                                                             |                                                                                                                                                                                                                                                                             |
| 4.4.3   | **[ML]** | 4.4.3 The Contractor shall evaluate the quality of the model predictions by splitting training data into a training set, testing set and validating set. The performance of the model shall meet the performance requirement as stated in Section 5 in this Specification. |                                                                                                                                                                                                                                                                             |

### PS 4.5 — ++**Machine learning pipeline**++

### PS 4.5.1 — Alarm Summary

| Item  | Subitem | Type      | Requirement (verbatim)                                                                      |
| ----- | ------- | --------- | ------------------------------------------------------------------------------------------- |
| 4.5.1 | 4.5.1.1 | **[API]** | The OACS shall include summary dashboards to monitor the number and trend of defect alarms. |

### PS 4.5.2 — Workflow Notification

| Item    | Subitem   | Type                                                                                                            | Requirement (verbatim)                                                                             |
| ------- | --------- | --------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------- |
| 4.5.2   | 4.5.2.1   | **[API]**                                                                                                       | The OACS shall be able to send out a notification to the user to follow up if alarms are detected. |
| 4.5.2.2 | **[API]** | The OACS shall be able to send out a reminder to the user for any outstanding alarm that has not been verified. |                                                                                                    |
| 4.5.2.3 | **[API]** | The OACS shall be able to send out notification to the user with a data flow chart attached.                    |                                                                                                    |

### PS 4.5.3 — ++**Training Environment**++

| Item    | Subitem        | Type                                                                                         | Requirement (verbatim)                                                                                                            |
| ------- | -------------- | -------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------- |
| 4.5.3   | 4.5.3.1        | **[Pipeline]**                                                                               | The ++**machine learning pipeline**++ shall be able to be performed on both ++**local workstations**++ and ++**AWS SageMaker**++. |
| 4.5.3.2 | **[Pipeline]** | The environment shall support ++**Python SDK**++ integration.                                |                                                                                                                                   |
| 4.5.3.3 | **[Pipeline]** | The environment shall support integration with notebooks.                                    |                                                                                                                                   |
| 4.5.3.4 | **[Pipeline]** | The environment shall provide tracking of the history of data within the pipeline execution. |                                                                                                                                   |
| 4.5.3.5 | **[Pipeline]** | The environment shall support caching designated steps in the pipeline.                      |                                                                                                                                   |

### PS 4.5.4 — ++**Processing Job**++

| Item    | Subitem        | Type                                                                                                                                                        | Requirement (verbatim)                                                                                                                                                |
| ------- | -------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 4.5.4   | 4.5.4.1        | **[Pipeline]**                                                                                                                                              | The pipeline shall support data processing workloads, such as ++**feature engineering**++, data validation, model evaluation and model interpretation in a container. |
| 4.5.4.2 | **[Pipeline]** | The pipeline shall support customised container images.                                                                                                     |                                                                                                                                                                       |
| 4.5.4.3 | **[Pipeline]** | The pipeline shall provide prebuilt Docker images which include ++**Apache Spark**++ and other dependencies needed to run distributed data processing jobs. |                                                                                                                                                                       |

### PS 4.5.5 — ++**Training Job**++

| Item  | Subitem | Type           | Requirement (verbatim)                                                                                                                                                                                                                                       |
| ----- | ------- | -------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 4.5.5 | 4.5.5.1 | **[Pipeline]** | The ++**training environment**++ shall be ++**dockerised**++ with computer vision-based algorithms built such as ++**image classification algorithm**++, ++**semantic segmentation algorithm**++ or ++**object detection algorithm**++ for image processing. |

### PS 4.5.6 — ++**Model Registry**++

| Item    | Subitem        | Type                                                                                                 | Requirement (verbatim)                                                                         |
| ------- | -------------- | ---------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| 4.5.6   | 4.5.6.1        | **[Pipeline]**                                                                                       | The pipeline shall support model versions management and managing the models’ approval status. |
| 4.5.6.2 | **[Pipeline]** | The pipeline shall support automating model deployment with ++**CICD**++.                            |                                                                                                |
| 4.5.6.3 | **[Pipeline]** | The pipeline shall support creating model package groups that contain different versions of a model. |                                                                                                |

### PS 4.5.7 — End point

| Item    | Subitem        | Type                                                                                         | Requirement (verbatim)                                                            |
| ------- | -------------- | -------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------- |
| 4.5.7   | 4.5.7.1        | **[Pipeline]**                                                                               | The pipeline shall support a persistent endpoint to get one prediction at a time. |
| 4.5.7.2 | **[Pipeline]** | The pipeline shall support running multiple models in the same endpoint.                     |                                                                                   |
| 4.5.7.3 | **[Pipeline]** | The pipeline shall support running multiple variants of a model in the same endpoint.        |                                                                                   |
| 4.5.7.4 | **[Pipeline]** | The pipeline shall support running combinations of models and variants in the same endpoint. |                                                                                   |
| 4.5.7.5 | **[Pipeline]** | The pipeline shall support getting inferences on entire datasets.                            |                                                                                   |

### PS 4.5.8 — ++**Data pre-processing and model training**++

| Item    | Subitem        | Type                                                                                                                                                                                                                                                                                       | Requirement (verbatim)                                                                                          |
| ------- | -------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------- |
| 4.5.8   | 4.5.8.1        | **[Pipeline]**                                                                                                                                                                                                                                                                             | The Contractor shall pre-process the video to ensure the image dataset could be available before the labelling. |
| 4.5.8.2 | **[ML]**       | The Contractor shall perform appropriate ++**feature engineering**++, including but not limited to ++**image padding**++ and ++**image augmentation**++ to facilitate model training.                                                                                                      |                                                                                                                 |
| 4.5.8.3 | **[ML]**       | The Contractor shall use computer vision-based algorithms such as ++**image classification algorithm**++, ++**semantic segmentation algorithm**++ or ++**object detection algorithm**++ for developing the ++**machine learning models**++ to minimise the fault alarm received from OPMS. |                                                                                                                 |
| 4.5.8.4 | **[Pipeline]** | The OACS shall provide an automatic routine update to retrain the model with the verified record labelled from the user.                                                                                                                                                                   |                                                                                                                 |

### PS 4.5.9 — ++**Model Inferencing**++

| Item    | Subitem        | Type                                                                                                                                 | Requirement (verbatim)                                                                                                                                                                     |
| ------- | -------------- | ------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 4.5.9   | 4.5.9.1        | **[Pipeline]**                                                                                                                       | The OACS shall support daily ingestion of full day traffic hour data with data cut-off no earlier than 1AM next day and no less than 800 High-Definition video clips of 5 second duration. |
| 4.5.9.2 | **[Pipeline]** | The OACS shall support daily inference of full day traffic hour data and complete with result available no later than noon next day. |                                                                                                                                                                                            |

### PS 4.5.10 — ++**Model Monitoring**++

| Item     | Subitem        | Type                                                                                                                   | Requirement (verbatim)                                                                                                        |
| -------- | -------------- | ---------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------- |
| 4.5.10   | 4.5.10.1       | **[ML]**                                                                                                               | The OACS shall continuously monitor the quality of ++**machine learning models**++ in production for a single model endpoint. |
| 4.5.10.2 | **[ML]**       | The OACS shall support ++**data quality monitoring**++.                                                                |                                                                                                                               |
| 4.5.10.3 | **[ML]**       | The OACS shall support ++**model quality metrics**++, such as ++**accuracy monitoring**++.                             |                                                                                                                               |
| 4.5.10.4 | **[ML]**       | The OACS shall support ++**bias drift monitoring**++.                                                                  |                                                                                                                               |
| 4.5.10.5 | **[ML]**       | The OACS shall support ++**feature attribution drift monitoring**++.                                                   |                                                                                                                               |
| 4.5.10.6 | **[Pipeline]** | The OACS shall support scheduled job monitoring.                                                                       |                                                                                                                               |
| 4.5.10.7 | **[API]**      | The OACS shall support the reports, charts, and dashboard from all data science modelling result in the web-based MMI. |                                                                                                                               |

### PS 4.5.11 — Interfacing with external API endpoint

| Item     | Subitem   | Type                                                                                                                             | Requirement (verbatim)                                                                                                                                                                 |
| -------- | --------- | -------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 4.5.11   | 4.5.11.1  | **[API]**                                                                                                                        | The OPMS alarm data will be shared with external stakeholders for research purposes. In addition, external stakeholders will develop and host their ++**machine learning endpoint**++. |
| 4.5.11.2 | **[API]** | ++**The Contractor shall provide data connection and API interface for inferencing the alarm result by an external endpoint.**++ |                                                                                                                                                                                        |
| 4.5.11.3 | **[API]** | The OACS shall be able to incorporate the ++**inferencing result by an external endpoint**++ in the Web User Interface.          |                                                                                                                                                                                        |

### PS 5.4.1 — ++**Machine learning operations (MLOps)**++

| Item      | Subitem        | Type                                                                                                                                                                                                   | Requirement (verbatim)                                                                                                   |
| --------- | -------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------ |
| 5.4.1     | —              | **[Approach]**                                                                                                                                                                                         | 5.4.1 The Contractor shall design and develop the OACS by adopting machine learning operations (++**MLOps**++) approach. |
| 5.4.1.2   | **[Pipeline]** | The historical status of all data science model and all data science training information can be tracked and centralized during the ++**machine learning operations**++, including but not limited to: |                                                                                                                          |
| 5.4.1.2.1 | **[ML]**       | Manually labelled alarm records                                                                                                                                                                        |                                                                                                                          |
| 5.4.1.2.2 | **[ML]**       | Labelled alarm records by machine learning mode inference                                                                                                                                              |                                                                                                                          |
| 5.4.1.3   | **[Pipeline]** | The ++**machine learning pipeline**++ shall be ++**automated and monitored**++.                                                                                                                        |                                                                                                                          |
| 5.4.1.4   | **[Pipeline]** | ++**Continuous training**++ shall be enabled to retrain the ML model with the verified record from the user.                                                                                           |                                                                                                                          |

### PS 5.5 — ++**Machine learning model**++ training and evaluation

| Item | Subitem | Type     | Requirement (verbatim)                                                                              |
| ---- | ------- | -------- | --------------------------------------------------------------------------------------------------- |
| 5.5  | 5.5.1   | **[ML]** | 5.5.1 The Contractor submit the general performance data unless otherwise approved by the Engineer. |

|                         | Predicted               |                     |
| ----------------------- | ----------------------- | ------------------- |
|                         | Image with Electric Arc | Overhead Line image |
| Image with Electric Arc | TP (True Positive)      | FN (False Negative) |
| Overhead Line image     | FP (False Positive)     | TN (True Negative)  |

| Item    | Subitem  | Type                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       | Requirement (verbatim)                                                                                                 |
| ------- | -------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------- |
| 5.5     | 5.5.2    | **[ML]**                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   | True Positive (TP), False Positive (FP), False Negative (FN) and True Negative (TN) of the alarm are defined as below: |
| 5.5.3   | **[ML]** | 5.5.3 The performance of ++**machine learning model**++ shall be evaluated by the ++**F1 score**++ to ensure the false alarm rate could be minimized. The ++**machine learning model**++ shall achieve ++**F1 score**++ > 0.80 for all lines included in the OACS or at least better than existing models in EAL for classes in common (i.e. normal spark, spark, yellow flame and excessive spark), unless otherwise approved by the Engineer. Below are the performance metrics for EAL: |                                                                                                                        |
| 5.5.4   | **[ML]** | 5.5.4 The Delivered System should capture all important information in source video and eliminate inconsistent conclusion drawn from sampled images with image’s source video clip, include but not limited to loss of information caused by inadequate frame sampling frequency (low fps image capture).                                                                                                                                                                                  |                                                                                                                        |
| 5.5.5   | **[ML]** | 5.5.5 The Delivered System should consider overhead line equipment when determining the type of spark refer to Appendix D, and shall implement a rule-based approach to mark the name of the overhead line equipment according to a mapping table uploaded by the user, the landmark session and the detection result for overhead lines equipment.                                                                                                                                        |                                                                                                                        |
| 5.5.6   | **[ML]** | 5.5.6 The Contractor shall submit the ++**Model Verification Record**++ of the verification for the ++**machine learning model**++ for deployment with 95% accuracy achieved (i.e., ++**F1 score**++ > 0.95) with at least 2000 randomly selected processed alarm for each line, unless otherwise approved by the Engineer, each with the following:                                                                                                                                       |                                                                                                                        |
| 5.5.6.1 | **[ML]** | Model prediction result with all samples’ fault ID                                                                                                                                                                                                                                                                                                                                                                                                                                         |                                                                                                                        |
| 5.5.6.2 | **[ML]** | Actual observation from the source video clip with all samples’ fault ID                                                                                                                                                                                                                                                                                                                                                                                                                   |                                                                                                                        |
| 5.5.6.3 | **[ML]** | Actual observation from the source used for model prediction, e.g., images, with all samples’ fault ID                                                                                                                                                                                                                                                                                                                                                                                     |                                                                                                                        |

*(In the issued PS PDF, the performance metrics for EAL following §5.5.3 appear as a figure on page 27; they are not machine-readable text.)*

### PS 5.8 — Cloud-Agnostic Design

| Item  | Subitem        | Type                                                                                                                                                                                                                                              | Requirement (verbatim)                                                                                                                                                                                    |
| ----- | -------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 5.8   | 5.8.1          | **[Approach]**                                                                                                                                                                                                                                    | 5.8.1 The application must be a cloud-agnostic software application to ensure deployment across multiple cloud platforms (e.g., AWS, Azure, Alibaba) and on-premises environments without vendor lock-in. |
| 5.8.2 | **[Pipeline]** | 5.8.2 The application must be designed to enable easy migration between cloud and on-premises environments (i.e. use of container).                                                                                                               |                                                                                                                                                                                                           |
| 5.8.3 | **[Approach]** | 5.8.3 The application must avoid dependency on proprietary vendor specific resources, services, databases, and APIs.                                                                                                                              |                                                                                                                                                                                                           |
| 5.8.4 | **[Pipeline]** | 5.8.4 The application should utilize ++**containerization**++ and include all necessary dependencies to ensure functionality on any supported platform to ensure consistent runtime behavior across different cloud and on-premises environments. |                                                                                                                                                                                                           |
| 5.8.5 | **[Pipeline]** | 5.8.5 Upon confirmation from the Engineer, the contractor shall migrate the application to on-premises server provided. The technical specifications of the server can be found in Appendix I.                                                    |                                                                                                                                                                                                           |

---

## Appendix C. PS Appendix D — Spark type example (verbatim)

APPENDIX D - SPARK TYPE EXAMPLE

The type of spark should consider the presence of overhead line equipment near the spark:

Model in OACS of EAL:

- Class of spark is only determined by the spark size in the picture.
- NormalSpark = small spark that did not cover the OHL in the picture.

Model of Delivered System:

- Class of spark determined by spark size AND presence of other OHL equipment in the picture.
- NormalSpark include small spark that did not cover the OHL in the picture AND normal-sized spark near OHL equipment.

The below type of OHL equipment should be included in the consideration of the classification of the type of spark:

*(In the issued PS PDF, the OHL equipment list continues as a figure on page 54; it is not machine-readable text.)*

---

## Appendix D. PS Appendix H — False positive cases example (verbatim)

APPENDIX H – FALSE POSITIVE CASES EXAMPLE

| Case | Example |
| ---- | ------- |
| Tunnel Paint / Label | |
| Celling Grid | |
| Black | |
| Lighting | |
| Star | |
| Cloud | |
| Sky | |
| Building | |

*(PS lists an “Example” image for each case; those examples are figures only in Issue 2 Rev. 1.)*

---

## Appendix E. PS Appendix I — Hardware specification (verbatim)

APPENDIX I - HARDWARE SPECIFICATION

Please refer separate document.

---

## Appendix F. PS Appendix B — Examples of false alarms from OPMS (verbatim)

APPENDIX B - Examples of False Alarms from OPMS

The following are the image examples of the excessive electric arc alarms from OPMS, including true and false alarm. In the both cases below, OPMS gives “Excessive electric arc” alarm. However, only one of them has visible electric arc hence should be regarded as true alarm from OPMS, while the other is a false alarm from OPMS.

| Alarm Type | OPMS Alarm | Image |
| ---------- | ---------- | ----- |
| True Alarm | Excessive electric arc (燃弧时长) | *(figure in PS)* |
| False Alarm | Excessive electric arc (燃弧时长) | *(figure in PS)* |

*(Example images are figures only in Issue 2 Rev. 1; table structure and alarm type labels are verbatim from the PS.)*

