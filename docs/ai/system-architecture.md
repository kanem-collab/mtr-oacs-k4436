# OACS Machine Learning — System Architecture Document (PRD)

Contract Q115388 · PS Issue 2 Rev. 1 · Tuen Ma Line (TML) and Tung Chung Line (TCL).

**Authoritative OACS ML document.** Contract deliverable tables and PS clause references in **§2**; ML backends, pipeline, layer diagrams, and tensor spec in **§2.3**; verbatim PS requirements in **Appendix B**. MTR taxonomy illustrations: [`taxonomy/oacs-ai-taxonomy-v0-client-report.md`](taxonomy/oacs-ai-taxonomy-v0-client-report.md).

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
| 2.2  | Training and retraining pipeline | 1. Deliver an end-to-end flow from tagging and labelling through dataset preparation. 2. Implement processing and training inside containers, including feature engineering and distributed processing. 3. Define model registry semantics and training artefacts promoted through item **2.1.4**.                                                                                                     | §3.3.19.3; §3.3.19.d §3.2.1.d; §4.5.3–4.5.6; §4.5.4 §4.5.8.2–4.5.8.3; §5.4.1                                                                                                                                 |
| 2.3  | Model architecture               | 1. Specify production inference: RF-DETR-Seg pantograph ROI, RF-DETR-S (DINOv2) detection and tier head, ViViT-B clip classifier per modality and line, with successor checkpoints subject to MTR change control. 2. Publish the ten identified and ten false-positive class names and overhead line equipment naming rules, subject to MTR approval of the production list. 3. Meet PS evaluation rules and Model Verification Record requirements.                                                                                                                                                  | §3.3.19.3; §4.4 §4.4.1–4.4.3 §5.5.3–5.5.6; §5.5.5                                                                                                                                                            |

### 2.1 AI backend

The AI backend shall use **FastAPI** as the HTTP Application Programming Interface (API) control plane for machine learning operations, including a **job scheduler** that enqueues recurring and on-demand work. It shall integrate with the main OACS backend for alarm and clip references, machine learning suggestions, job status, and job-completion callbacks. Inference, training, monitoring, and batch workloads shall run in **Docker** containers with pinned dependencies so the system adheres to cloud-agnostic design and may migrate between agreed hosting environments.

[PS §4.1.8.3; §5.8.1–5.8.5]

| Item  | Responsibility                               | Summary                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           | Contract clauses (PS)                                                                                                                    |
| ----- | -------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------- |
| 2.1.1 | Data ingest and clip availability            | 1. Trigger or coordinate automatic export of OPMS alarm rows and paired five-second high-definition video clips from the operational source. 2. Land clips and alarm metadata in contract storage and keep the export connection open until the copy finishes. 3. Pre-process landed clips (container, frame rate, folders) before labelling and model scoring. 4. Per calendar `date` and railway line (Tuen Ma Line or Tung Chung Line): at least 800 clips on disk by 01:00 the next day, then start daily batch scoring.                                                                                      | §4.3.2.3.2; §4.3.2.3.3 §4.5.8.1; §4.5.9.1                                                                                                |
| 2.1.2 | Production inference and scoring             | 1. Run scheduled batch and on-demand inference on full source video for visible-light and infrared modalities. 2. Support multi-model endpoint serving and inference jobs on selected alarms. 3. Complete daily traffic-hour scoring with results available by the contract deadline. 4. Return machine learning suggestions and inference job outputs to the platform. 5. Score full source video clips so conclusions are consistent with the contract full-clip requirement.                                                                                                                                   | §3.3.19.3 §4.2.1.4.3–4.2.1.4.4.1.6 §4.5.7; §4.5.9.2 §5.5.4                                                                               |
| 2.1.3 | Production model monitoring                  | 1. Continuously monitor production machine learning model quality on the single production model endpoint. 2. Run scheduled monitoring jobs for data quality, bias drift, feature-attribution drift, and pipeline job health. 3. Publish metrics and data-science reporting outputs, including reports and charts derived from modelling results, for the main backend and Man Machine Interface to surface in dashboards.                                                                                                                                                                                        | §3.3.19.5.1.1; §3.3.19.5.2 §4.5.10; §4.5.10.7                                                                                            |
| 2.1.4 | Pipeline job orchestration                   | 1. Submit, track, and manage processing, training, registry, and deployment jobs. 2. Support processing workloads including feature engineering and distributed processing containers. 3. Manage model versions, approval status, and promotion to the production endpoint. 4. Schedule retrain from user-verified records per machine learning operations rules agreed with the Engineer. 5. Centralize training and labelling job history, including manually labelled and inference-labelled alarm records. 6. Enable automated, monitored pipeline execution and continuous training per the MLOps approach.  | §3.2.1.d.2 §3.3.19.1 §3.3.19.d; §3.3.19.5.6.1 §3.3.19.5.3 §4.2.1.4.1–4.2.1.4.2.3 §4.5.3–4.5.6; §4.5.4 §4.5.8.4; §5.4.1; §5.4.1.2–5.4.1.4 |
| 2.1.5 | Containerized execution and portable hosting | 1. Run inference, monitoring, processing, and training workloads in Docker images with pinned dependencies. 2. Execute on agreed local or on-premises hosts under cloud-agnostic design. 3. Supply portable execution environments for pipeline and training workloads per the agreed hosting model. 4. Migrate to Engineer-confirmed on-premises servers when requested.                                                                                                                                                                                                                                         | §4.1.8.3 §4.5.3.1; §4.5.5.1 §5.8.1–5.8.5                                                                                                 |
| 2.1.6 | OACS platform API integration                | 1. Expose HTTP APIs toward the main backend for machine learning module outputs, including suggestions that support acknowledge-and-verify workflows for continuous training. 2. Accept alarm and clip references and return training and inference job metadata and deployment status. 3. Provide predefined dataset field combinations with retrieve-create-update-delete semantics per the Engineer-approved methodology. 4. Use secure communication between the AI backend and the main backend per the Engineer-approved methodology and protocol. 5. Protect exposed endpoints from abusive call patterns. | §3.2.1.d.3; §3.3.19.4 §4.3.1; §4.3.2.7–4.3.2.9 §4.2.1.4.2.2; §4.2.1.4.2.4 §4.2.1.4.4.1                                                   |

PS §4.5.11 records that OPMS alarm data may be shared with external stakeholders for research and that third parties may host their own machine learning endpoints. Appendix B records that sharing arrangement verbatim; items **2.1.1**–**2.1.6** above describe the AI backend.

#### 2.1.0 Application Programming Interface conventions

The artificial intelligence backend exposes Hypertext Transfer Protocol (HTTP) resources under a versioned prefix agreed with the Engineer, defaulting to `/api/v1/ml` on the machine learning service host. The main Overhead Line Alarm Classification System (OACS) application server calls these resources with a service credential; end users authenticate to the main backend, which enforces role-based access before proxying machine learning requests. Request and response bodies use JavaScript Object Notation (JSON). Timestamps are in Coordinated Universal Time (UTC). List endpoints support `limit`, `offset`, and approved filter parameters matching the Particular Specification (PS) field combinations [PS §4.3.2.7].

| Concern | Implementation |
| -------- | ---------------- |
| Transport security | Transport Layer Security (TLS) 1.2 or higher between the main backend and the artificial intelligence backend [PS §4.3.1]. |
| Authentication | Bearer token or mutual TLS, as approved in the Design Approval Request. |
| Rate limiting | Per-client quotas on the machine learning service; HTTP `429 Too Many Requests` when exceeded [PS §4.3.2.9]. |
| Idempotency | `Idempotency-Key` header on `POST` job-creation requests so repeated submissions resolve to a single job and the original response. |

---

#### 2.1.1 Data ingest and clip availability

This section covers OPMS-to-storage export of alarm rows and five-second high-definition clips, pre-processing of those clips, and readiness checks before daily batch scoring. The main OACS database holds canonical alarms; the artificial intelligence backend tracks export and pre-process progress per calendar `date` and `line` (Tuen Ma Line = `TML`, Tung Chung Line = `TCL`). [PS §4.3.2.3.2; §4.3.2.3.3; §4.5.8.1; §4.5.9.1]

**Implementation**

- The **job scheduler** (item **2.1.4**) enqueues an **OPMS clip export** Docker worker for each (`date`, `line`). The worker copies alarm fields and five-second high-definition clip files from the on-premise OPMS source into contract storage (portable layout per the agreed on-premises Docker delivery deviation).
- The control plane stores one **OPMS clip export** row per (`date`, `line`): `clip_minimum` (default `800`), `clip_count_on_disk`, `export_finished_at`, `preprocess_finished_at`, `clip_storage_uri`, `status` (`exporting` \| `preprocessing` \| `clips_ready` \| `batch_scoring_queued` \| `failed`).
- A **clip pre-processing** Docker job (item **2.1.4**) normalises container format, frame rate, and directory layout on the landed files.
- When `clip_count_on_disk >= clip_minimum` and local time is on or after 01:00 on the calendar day after `date`, status becomes `clips_ready` and the scheduler enqueues the **daily batch scoring** job (item **2.1.2**) for the same (`date`, `line`).
- Contract PS clauses §4.3.2.3.2–3.3, §4.5.8.1, and §4.5.9.1 map to **job scheduler** and **Docker worker** behaviour inside the AI backend (export, connection until clips land, pre-processing, **800** clips and **01:00** readiness, then batch scoring).
- OACS API integration for ingest metadata follows §3.2.1.d.3, §4.3.2.7, and §4.3.2.8 at design approval (**2.1.6**).
- Operations **read** model for export state per (`date`, `line`): `clip_count_on_disk`, `clip_minimum`, `export_finished_at`, `preprocess_finished_at`, `clip_storage_uri`, `status` (control plane by default; Engineer may mirror selected fields on the main OACS API).

---

#### 2.1.2 Production inference and scoring

This section covers **daily batch scoring** over landed OPMS clips and **on-demand scoring** on operator-selected alarms, using separate visible-light and infrared model packages, and returning **suggestions** to the main backend. [PS §3.3.19.3; §4.2.1.4.3–4.2.1.4.4.1.6; §4.5.7; §4.5.9.2; §5.5.4]

**Implementation**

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

**Suggestion object (example fields):** `alarm_id`, `modality` (`visible_light` \| `infrared`), `predicted_class`, `confidence`, `model_version`, `full_clip_scored` (boolean), `artifact_uris` (annotated frames optional), `scored_at`.

---

#### 2.1.3 Production model monitoring

This section covers continuous quality checks on the production model endpoint, scheduled drift and job-health workers, and publication of metrics and reports for the main backend and MMI. [PS §3.3.19.5.1.1; §3.3.19.5.2; §4.5.10; §4.5.10.7]

**Implementation**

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

**Implementation**

- The **job scheduler** runs inside the FastAPI control plane (or a sibling scheduler container in the same stack). It stores Engineer-approved timers for OPMS clip export, daily batch scoring, drift checks, verified-label retrain, and job-health polling, and enqueues the matching Docker workers.
- The FastAPI service persists job metadata in a dedicated MLOps store (relational or document, Engineer-approved) while containers run the training pipeline entrypoints for processing, training, evaluation, and model registry writes.
- **Processing jobs** run feature engineering, validation, and optional Apache Spark steps from pipeline specs.
- **Training jobs** take dataset configuration from the main backend (classes, splits, modality) and expose training id, duration, and status to the MMI.
- **Model registry** stores versioned weights with approval state; promotion switches the production endpoint after approval rules pass.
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

**Implementation**

- Each workload type has a versioned container image (inference, training, processing, monitoring) built from continuous integration with immutable tags; trained weights register through the model registry in item **2.1.4**.
- The control plane mounts read-only model weights, scratch space, and read-only `clip_storage_uri` from the OPMS clip export row for that (`date`, `line`).
- Python workloads execute on local workstations for development and on on-premises hosts for production under the agreed Docker delivery model.
- When the Engineer confirms on-premises migration, the same images deploy to the specified hardware appendix with unchanged application source [PS §5.8.5].

**Application Programming Interface**

| Method | Path | Purpose |
| ------ | ---- | ------- |
| `GET` | `/api/v1/ml/health` | Liveness of the FastAPI control plane. |
| `GET` | `/api/v1/ml/ready` | Readiness including connectivity to job runner, registry, and storage. |
| `GET` | `/api/v1/ml/runtime/images` | List pinned image digests per workload role for audit. |

Operational deployment (Kubernetes, Docker Compose, or an Engineer-specified orchestrator) is documented in the delivery runbook alongside the container images above.

---

#### 2.1.6 OACS platform Application Programming Interface integration

This section covers how the main backend calls the APIs in **2.1.1**–**2.1.5**: operators use the main backend and MMI; the main backend holds retrieve-create-update-delete access to machine learning fields and job metadata. [PS §3.2.1.d.3; §3.3.19.4; §4.3.2.7–4.3.2.9; §4.2.1.4.2.2; §4.2.1.4.2.4; §4.2.1.4.4.1]

**Implementation**

- The main OACS application server maps MMI actions to the machine learning paths in items **2.1.2**–**2.1.4** and persists suggestions, labels, and job rows in the primary application database.
- Field combinations exposed to integrators follow the Engineer-approved data dictionary (alarm identifiers, clip uniform resource identifiers, suggestion payloads, training job attributes).
- Acknowledge-and-verify workflows in the MMI update verified labels in the main database; the main backend notifies the artificial intelligence backend through retrain triggers and dataset export endpoints described in item **2.1.4** [PS §3.3.19.4.1–4.2].
- External stakeholder processed-data consumers use the main OACS API module; machine learning-enriched fields reach them through the main backend where required [PS §1.5(b); §4.3.2.6–8].

**Application Programming Interface**

The resources in items **2.1.1**–**2.1.5** constitute the integration contract. The following cross-cutting rules apply to all `GET`, `POST`, `PUT`, `PATCH`, and `DELETE` operations [PS §4.3.2.8]:

- **Create:** `POST` on job and dataset resources the Engineer approves for machine learning operations.
- **Read:** `GET` on jobs, suggestions, models, metrics, reports, and any export status fields agreed for operations visibility.
- **Update:** `PATCH` or `PUT` on job rows and approval status where applicable.
- **Delete:** `DELETE` on cancellable jobs still in `queued` state (soft-delete with audit retained).

**Webhook (callback) optional pattern:** `POST` from the artificial intelligence backend to a main-backend URL registered at deploy time (`job_id`, `status`, `completed_at`, `result_uri`) so the application server receives push updates for MMI-visible job state.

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

**Implementation**

- Tagging and labelling cover visible-light and infrared clips for at least two trained model families, with up to ten electric-arc and overhead line equipment classes and up to ten false-positive classes, each class reaching up to two thousand samples where the PS requires volume.
- Label Studio, or an Engineer-approved equivalent, hosts projects for bounding boxes, spark-tier crops, timeline arc spans, and false-positive clip classes. The artificial intelligence backend may send model predictions as pre-labels; human-verified exports enter curated training manifests.
- Curated dataset manifests record human labels, arc segment timing, and labelling-platform exports. The training pipeline consumes those manifests for dataset preparation and training runs.
- Video pre-processing in the pipeline normalises clips before labelling where the Engineer requires consistent frame rate, container format, and contact-region crops.
- MMI acknowledge-and-verify actions update verified labels in the main OACS database; the main backend exports those records for retrain jobs described in item **2.2.3** and orchestrated in item **2.1.4**.
- Labelling platforms integrate through Engineer-approved import and export flows into curated manifests on contract storage.
- The main backend registers each curated dataset under a design-approved **`dataset_id`**; training runs start when the main backend calls **`POST /api/v1/ml/training/jobs`** in item **2.1.4** with that id (see item **2.1.4**).

#### 2.2.2 Pre-processing, processing, and training execution

This section covers containerised pipeline execution from dataset validation through model training, including the Python language environment, optional notebooks, and distributed processing. [PS §3.2.1.d; §3.3.19.d; §3.3.19.5.6.1–2; §4.5.3.1–5; §4.5.4; §4.5.5.1; §4.5.8.2–3; §5.4.1.3]

**Implementation**

- The training pipeline ships as a Python package with command-line entrypoints for dataset export, training, and evaluation agreed with the Engineer at design approval.
- Processing containers run data validation, feature engineering, model evaluation, and interpretation steps defined in versioned pipeline specifications, using customised images and prebuilt images that include Apache Spark when distributed steps are enabled.
- Feature engineering applies image padding, image augmentation, and condition-targeted augmentation so models generalise across glare, lighting, and adverse scenes named in the PS and in Appendix H reference frames.
- Training containers build dockerised graphs defined in item **2.3** separately for visible-light and infrared footage and separately for Tuen Ma Line and Tung Chung Line fine-tunes where the PS requires line-specific models.
- The same entrypoints run on local workstations for development and on on-premises graphics processing unit hosts for production training, consistent with the agreed on-premises Docker delivery deviation and cloud-agnostic container design.
- Notebooks attach to the training environment where the Engineer allows experiment work; promotion still follows model registry gates in item **2.1.4**.
- Pipeline execution records step inputs, outputs, and cache keys so repeated runs reproduce prior training conditions.
- Processing and training jobs are created through item **2.1.4** (`POST /api/v1/ml/processing/jobs`, `POST /api/v1/ml/training/jobs`).

#### 2.2.3 Model registry artefacts and promotion inputs

This section covers training outputs written into the **model registry** in item **2.1.4**: versioned weight files on an Engineer-approved on-disk layout, plus approval metadata, model package groups, and promotion pointers the artificial intelligence backend exposes to the main backend. [PS §4.5.6.1–3; §4.5.8.4; §5.4.1.2–4]

**Implementation**

- Each completed training run writes versioned weight files, metric summaries, confusion inputs, and evaluation plots into that on-disk layout and registers the version through item **2.1.4**.
- Model package groups retain concurrent versions per model role until promotion selects a single production pointer per endpoint variant.
- Continuous integration pipelines attach approval metadata and automated checks before the promotion API in item **2.1.4** accepts a candidate version.
- Automatic retrain consumes verified alarm labels exported from the main backend on the schedule agreed with the Engineer; the main OACS database remains the label authority.
- Registry listing, promotion, and retrain triggers use the HTTP resources in item **2.1.4** (`GET /api/v1/ml/models`, `POST /api/v1/ml/models/{model_version_id}/promote`, retrain schedules and triggers).

---

### 2.3 Model architecture

Production inference follows the **1 December kick-off** pipeline (**stages A–E**): **RF-DETR** detectors with **DINOv2** encoder, plus **ViViT-B** clip classification, with **pantograph instance segmentation** (MTR bi-weekly item 3, December 2025). The Particular Specification requires **at least two trained model families per role** — visible-light and infrared (PS §3.3.19.3). Item **2.3.2** lists class names; item **2.3.3** defines evaluation and Model Verification Record gates per modality.

**Change control.** Checkpoint families in item **2.3.1** may evolve with data and MTR direction; each successor enters the model registry only after item **2.3.3** gates and promotion through item **2.1.4**. **MTR approves** the production class list before heads and labelling volumes are frozen.


[PS §3.3.19.3; §3.3.19.3.1–2; §3.3.19.5.1.2–3; §3.3.19.5.6.3; §4.4; §4.4.1–4.4.3; §5.5.3–5.5.6; §5.5.5]

| Item  | Responsibility                                          | Summary                                                                                                                                                                                                                                                                                                                                                                                               | Contract clauses (PS)                             |
| ----- | ------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------- |
| 2.3.1 | Frame and clip models                                   | 1. Define **three** production networks per modality: RF-DETR-Seg-S (pantograph mask), RF-DETR-S (arc and equipment detection + tier head on peak crop), ViViT-B (clip-level overlap and false-alarm classes). 2. Specify inputs, layer purposes, and output tensors in item **2.3.1** below. 3. Host separate fine-tuned checkpoints per modality and per railway line where the PS requires distinct models.                                    | §3.3.19.3 §3.3.19.5.6.3 §4.4.1; §4.4.2.1–4 §5.5.4 |
| 2.3.2 | Alarm class labels and OHL equipment naming             | 1. Publish the ten identified and ten false-positive class names used to configure classifier heads and manifests, subject to MTR approval of the production list. 2. Apply user-uploaded mapping tables, landmark sections, and detector outputs when naming overhead line equipment on the Man Machine Interface.                                                                                                                                   | §3.3.19.3.1–2 §5.5.5                              |
| 2.3.3 | Evaluation splits and Model Verification Record | 1. Split data by date and location into training, validation, and test sets for reported metrics. 2. Enforce per-class F1 score gates and East Rail Line baseline comparisons before promotion, independently for visible-light and infrared checkpoints. 3. Prepare Model Verification Record bundles with predictions, human observations on source video, and frame evidence per fault identifier. | §4.4.3 §3.3.19.5.1.2–3 §5.5.3; §5.5.6; §5.5.6.1–3 |

#### Visible-light and infrared models

Visible-light and infrared each have separate registry checkpoints for the same three networks in item **2.3.1** and the same class names in item **2.3.2**. Item **2.1.2** selects weights from clip metadata (`visible_light` or `infrared`). Tuen Ma Line and Tung Chung Line use separate fine-tunes where the PS requires line-specific weights. Infrared tier training uses shape and extent on the peak crop where visible-light uses colour for yellow flame (PS §3.3.19.3; taxonomy class 4).

#### 2.3.1 Production inference architecture

[PS §3.3.19.3; §3.3.19.5.6.3; §4.4.1; §4.4.2.1–4; §5.5.4]

**Per-alarm path (kick-off A–E)**

```mermaid
flowchart TD
  OPMS["A · OPMS alarm + clips"] --> PRE["Preprocess · OSD mask · VL/IR"]
  PRE --> SEG["S · RF-DETR-Seg · pantograph mask"]
  SEG --> DET["C · RF-DETR-S · masked det every frame"]
  DET -->|"arc at contact"| TIM["B · s(t) → hysteresis → Δt"]
  DET -->|"no arc"| CLIP["D · ViViT clip · FP 3.x · overlap 6"]
  TIM --> TIER["T · tier head · 224² peak crop same checkpoint"]
  TIM --> FUSE["E · fusion Appendix D + mapping"]
  TIER --> FUSE
  CLIP --> FUSE
  DET --> FUSE
```

| Kick-off stage | Implementation |
| -------------- | -------------- |
| A | Two clips × T frames; fixed OSD rectangle masks telemetry pixels |
| S | RF-DETR-Seg-S → pantograph + contact ROI mask (MTR item 3) |
| B | Per-frame **`arc`** score → median w=3 → hysteresis (on≥2 off≥1) → duration bands 8–9 |
| C | **`arc`**, `section_insulator`, `neutral_section` boxes; **per query** class (multiple classes per frame allowed) |
| T | At **t_peak**: pad **`arc` box** on H₀×W₀ → **224×224** → DINOv2 + tier MLP → classes **1–4** |
| D | **32×224²** ViViT-B: overlap **6** and false-positive **3.1–3.10** when no contact arc |
| E | Layered record; OCS twin SI vs ORCR L-R-L-R-L for class **7** |

**Shared pantograph tensor (seg + det).** One uniform resize **864×480** (16∶9, no letterbox) from H₀×W₀; ~415k active pixels; width divisible by **12** (seg patches) and **16** (det patches). Section-insulator training at native ~**1536 px** long side may use a separate forward where labels require it; arc path uses the shared **864×480** tensor. Comparison of letterbox vs stretch: `system-architecture/figures/letterbox-vs-stretch-1920x1080.png`.

**Registry inventory (production)**

| Network | Base | Input | Outputs |
| ------- | ---- | ----- | ------- |
| RF-DETR-Seg-S | COCO RF-DETR-Seg + DINOv2 | 864×480 RGB / frame | Pantograph mask 864×480 |
| RF-DETR-S | COCO RF-DETR-S + DINOv2 | Masked 864×480 / frame; 224² crop at peak | Boxes + **`arc`** s(t); tier **1–4** at peak |
| ViViT-B-16×2 | `google/vivit-b-16x2-kinetics400` | 32×224² / clip | Logits: overlap + FP classes |

**Model architecture (layers and tensors).**

**Cumulative depth.** Rows in the specification table first appear at the depth shown (alarm → preprocess → seg → det/time → tiers → clip → fusion → train gate).

| Depth | Stage |
| ----- | ----- |
| 0 | 0 alarm tensors |
| 1 | 1 preprocess |
| 2 | 2 seg ROI |
| 3 | 3 detect + time |
| 4 | 4 tiers |
| 5 | 5 clip D |
| 6 | 6 fusion |
| 7 | 7 train gate |

**Running forward specification** (T≈125, H₀×W₀ typically 1920×1080). Shapes like `2880×384` are **grid cells × feature width**, not per-cell class labels until a task head runs.

| ID | Tensor in | Transform | Tensor out | Depth ≥ |
| -- | --------- | --------- | ---------- | ------- |
| A0 | alarm_id | OPMS API · left + right clip | 2 × (T×H₀×W₀×3)  T≈125  RGB | 0 |
| A1 | H₀×W₀ | multiply OSD mask (fixed rect) | same shape · telemetry zeroed | 1 |
| A2 | modality tag | route stream | VL tensor  ·  IR tensor (duplicate weights) | 1 |
| S0 | H₀×W₀ frame VL or IR | resize → 864×480 (16∶9, shared) + normalize | 864×480×3  pantograph tensor | 2 |
| S1 | 864×480 | patch embed  p=12 | 72×40 grid → 2880 tokens × d=384 | 2 |
| S2 | 2880×384 | DINOv2 windowed-small ×12 blocks (2 windows) | 2880×384 | 2 |
| S3 | blocks {3,6,9,12} | FPN projector → P4 | memory map  d→256 | 2 |
| S4 | 100 queries ×256 | DETR decoder ×4  (8 SA · 16 CA heads) | 100 × (cls + mask coeffs) | 2 |
| S5 | mask coeffs | bilinear upsample | mask ∈ {0,1}^{864×480}  pantograph ROI | 2 |
| C0 | 864×480×3 ∧ ROI mask | mask gate (same resize as S0) | 864×480×3  RF-DETR-S | 3 |
| C1 | 864×480 | patch embed  p=16 | 54×30 → 1620 tokens × d=384 | 3 |
| C2 | 1620×384 | same DINOv2 family · separate weights | 1620×384 | 3 |
| C3 | 300 queries ×256 | DETR decoder ×3 | 300 × (cls logits + box) | 3 |
| C4 | cls head | argmax over {arc, SI, neutral, ∅} | boxes + scores per frame | 3 |
| B0 | arc class score | max over 300 queries each frame | s(t)  scalar per frame | 3 |
| B1 | s(t) | median filter w=3 | s′(t) | 3 |
| B2 | s′(t) | hysteresis on≥2 off≥1 | t_start, t_peak, t_end, Δt ms | 3 |
| T0 | t_peak · arc box on H₀×W₀ | expand pad · resize crop | 224×224×3  source pixels | 4 |
| T1 | 224² | patch embed p=16 · DINOv2 (det checkpoint) | 14×14 tokens ×384 | 4 |
| T2 | 196×384 | tier head (GAP + MLP) | 4 logits  tiers 1–4 | 4 |
| D0 | 32 frames ×224² | uniform sample over T | clip tensor  stage D | 5 |
| D1 | clip | video encoder (fine-tuned) | class logits overlap-6 + FP 3.1–3.10 | 5 |
| E0 | Δt, tier, boxes, D logits, map row | Appendix D + contact-point rule | layered record draft | 6 |
| E1 | traction OCS | overlap=4-wire · §7=twin SI | equipment fields | 6 |
| E2 | traction ORCR | overlap=stagger · §7=L-R-L-R-L | equipment fields | 6 |
| M0 | verified labels | retrain trigger | candidate checkpoint | 7 |
| M1 | held-out alarms | per-class F1 gate | registry deploy | 7 |

##### Neural network #1 · RF-DETR-Seg-S (MTR item 3)

```mermaid
flowchart LR
  I["Input 864×480"] --> P["Patches 72×40 p12"]
  P --> E["DINOv2 x12"]
  E --> M["Memory 2880×256"]
  M --> D["Decoder x4"]
  D --> Q["Queries 100×256"]
  Q --> Mask["Mask 864×480"]
```

| Layer | Input shape | Output shape | Purpose | Mechanism |
| ----- | ----------- | ------------ | ------- | ----------- |
| 0 · input | H₀×W₀ RGB (VL or IR) | B×3×480×864 | Put every camera frame on the same canvas the weights expect. Keep 16∶9 so the pantograph is not squashed and there are no gray bars. | Uniform resize from H₀×W₀ to 864×480 |
| 1 · patch embed | B×3×480×864 | B×2880×384 | Grid on the 864×480 frame: 72 columns × 40 rows = 2880 cells. Each cell is one tiny 12×12-pixel image (12 pixels wide, 12 pixels tall, RGB). The model reads each tiny image once. On 1080p before resize, each 12×12 cell matches roughly 27×27 camera pixels. Output is one description per cell (not a full pantograph outline yet). | Conv2d 12×12, stride 12: each 12×12×3 patch → one 384-number vector (2880 vectors total) |
| 2 · pos embed | B×2880×384 | B×2880×384 | Patch embed throws away the grid — the network only sees a numbered list of 2880 descriptions. Two patches can look alike (bright metal vs glare). On a cab view, sky is usually top rows, pantograph lower-centre — position tells the model which list entries are allowed to form the pantograph. Without this, swapping list order would not change the answer; on a real image, order (screen location) must matter. | Add a fixed 72×40 position signature to each of the 2880 vectors |
| 3–14 · encoder | B×2880×384 | B×2880×384 | A single 12×12 patch cannot know if bright pixels are spark, glare, or sky reflection — neighbours provide context. After 12 rounds, each cell’s description uses evidence from across the frame (wire next to horn, sky above windows). | 12× DINOv2 ViT block (self-attention + MLP) |
| 3a · one ViT block (×12) | B×2880×384 | B×2880×384 | One refinement round: every cell may revise its description after comparing with all 2879 other cells. Example: a bright cell borrows context from cells below it (collector) vs cells above (sky). | Multi-head self-attention over 2880 positions, residual add, MLP per position |
| 15 · FPN projector | 4× B×2880×384 (layers 3,6,9,12) | B×2880×256 | Thin horn edges need shallow layers; large pantograph bulk needs deeper layers. Fuse four depths into one 2880-cell workbook (256 numbers per cell) for drawing the outline. | Concat/project multi-depth encoder outputs → 256-d per grid cell |
| 16 · query embed | (100 learned slots) | B×100×256 | Start 100 empty ‘object slots’ (not tied to image pixels yet). Training assigns one slot to mean ‘the pantograph instance’; other slots soak up duplicate/background predictions. | Lookup table: slot index → initial 256-number vector |
| 17–20 · decoder (×4) | B×100×256 slots, B×2880×256 image workbook | B×100×256 | Each slot asks the 2880-cell workbook: which cells belong to my object? Four passes move slots from blank guesses to aligning with the real pantograph region. | 4× DETR decoder (slot self-attn, then slots attend to 2880 cells) |
| 17a · one decoder layer | B×100×256 slots, B×2880×256 workbook | B×100×256 slots | One pass: slots coordinate with each other, then pull evidence from the image grid, then update slot vectors. | Self-attn on 100 slots → cross-attn slots×2880 → FFN |
| 21 · class head | B×100×256 | B×100×(K+1) logits | Pick which candidate is the real pantograph (discard the rest). | Linear layer per query → class scores |
| 22 · mask head | B×100×256 + memory | B×100×480×864 | Draw inside/outside for every pixel at full frame size. Winning mask = MTR ROI (where arcs are allowed) + contour for the UI. | Query vectors dot-product with upsampled memory → mask logits |

##### Neural network #2 · RF-DETR-S — full-frame pass (arc + equipment)

```mermaid
flowchart LR
  I["Masked 864×480"] --> P["Patches 54×30 p16"]
  P --> E["DINOv2 x12"]
  E --> M["Memory 1620×256"]
  M --> D["Decoder x3"]
  D --> Q["Queries 300×256"]
  Q --> H["Class 5 + Box 4 per query"]
```

| Layer | Input shape | Output shape | Purpose | Mechanism |
| ----- | ----------- | ------------ | ------- | ----------- |
| 0 · input | H₀×W₀ masked frame | B×3×480×864 | Run detection only inside the pantograph region from seg. Stop sunlight on buildings/windows from being scored as arcs. | Element-wise multiply RGB by ROI mask (outside = 0) |
| 1 · patch embed | B×3×480×864 | B×1620×384 | Grid on the same 864×480 frame: 54 columns × 30 rows = 1620 cells. Each cell is one 16×16-pixel image (16×16 RGB). One read per cell for spark / hardware / background. | Conv2d 16×16, stride 16: each 16×16×3 patch → one 384-number vector (1620 vectors total) |
| 2–13 · encoder | B×1620×384 | B×1620×384 | Use surrounding metal/context so a weak spark is not read as noise. Separate weights from the segmentation model. | 12× DINOv2 ViT block on 54×30 grid |
| 14 · projector | 4× B×1620×384 (layers 3,6,9,12) | B×1620×256 | Fuse shallow + deep features into one 1620-cell workbook for box placement. | FPN-style multi-scale → 256 numbers per cell |
| 15 · query embed | (300 learned slots) | B×300×256 | Hold up to 300 draft rectangles per frame. Room for multiple arcs plus section insulator / neutral section boxes. | Learned embedding table, 300 rows |
| 16–18 · decoder (×3) | B×300×256 slots, B×1620×256 workbook | B×300×256 | Each of 300 draft boxes asks the 1620-cell grid where an arc or hardware piece is. Three passes nudge boxes onto real sparks/clamps and away from empty regions. | 3× DETR decoder (slot self-attn, then slots attend to 1620 cells) |
| 19 · class head | B×300×256 | B×300×5 | Label each box: arc, section insulator, neutral section, or empty. Arc scores feed the per-frame spark timeline. | Linear → 5 class logits per query |
| 20 · box head | B×300×256 | B×300×4 | Store box centre and size for each detection. Map back to original 1080p for tier crop and hysteresis timing. | Linear → (cx, cy, w, h) in [0,1] per query |

##### Neural network #2 · RF-DETR-S — tier branch at t_peak (same checkpoint)

```mermaid
flowchart LR
  C["Peak crop 224²"] --> P["Patches 14×14"]
  P --> E["DINOv2 shared"]
  E --> T["Tier 4 logits"]
```

| Layer | Input shape | Output shape | Purpose | Mechanism |
| ----- | ----------- | ------------ | ------- | ----------- |
| 21 · crop (peak only) | t_peak, arc box | B×3×224×224 | Magnify plasma + contact strip on source resolution, not 864×480 det grid. One crop per alarm after peak is known. | Pad box on H₀×W₀ → resize 224×224 |
| 22 · patch embed | B×3×224×224 | B×196×384 | Same patch grid family as det (p=16), smaller field of view. | Conv patchify 16×16 → 14×14 tokens |
| 23 · DINOv2 trunk | B×196×384 | B×196×384 | Reuse RF-DETR-S backbone weights (shared checkpoint with full-frame det). Fine texture for tiers 1–3 vs 4 without four det classes. | 12× windowed ViT block (same module as C2) |
| 24 · tier head | B×196×384 | B×4 | One mutually exclusive tier per alarm (taxonomy 2.1–2.4). Does not run every frame; does not replace arc cls for s(t). | Token GAP + linear → 4 logits |

##### Neural network #3 · ViViT-B stage D (overlap + false alarm)

```mermaid
flowchart LR
  F["32 frames 224²"] --> U["Tubelet embed"]
  U --> X["ViViT x12"]
  X --> Pool["Pool 768-d"]
  Pool --> H["FP + overlap head"]
```

| Layer | Input shape | Output shape | Purpose | Mechanism |
| ----- | ----------- | ------------ | ------- | ----------- |
| 0 · input | clip ±1 s trim | B×32×3×224×224 | Represent the whole alarm clip, not a single frame. Capture motion and scene context for false-positive vs overlap. | Uniform sample 32 frames across trimmed clip |
| 1 · tubelet embed | 32 frames | B×N×768 | Fold short stretches of time + space into chunks. Fewer pieces than 32 separate full-frame ViTs. | 3D conv tubelets (16×16 spatial, depth 2 frames) |
| 2–13 · transformer | B×N×768 | B×N×768 | Relate chunks across the clip (e.g. sustained glare vs train at overlap). Whole-clip semantics for stage D. | 12× ViViT transformer block |
| 14 · pool | B×N×768 | B×768 | Collapse all clip chunks into one 768-number description of the whole alarm. | CLS token or mean over N chunk vectors |
| 15 · head | B×768 | B×C logits | Assign clip-level FP class or overlap (taxonomy stage D). Does not replace per-frame arc boxes. | Linear classifier → C taxonomy labels |

**Scoring rules after neural outputs**

- **Arc segments (8–9)** — From per-frame **`arc`** scores (B0–B2); merge gaps ≤ **250 ms**; full source video per PS §5.5.4.
- **Peak** — Frame with max **`arc`** score selects **t_peak** and tier crop.
- **Equipment 5–7** — Detector boxes plus multi-frame fusion (OCS two SI vs ORCR stagger); mapping table PS §5.5.5.
- **False alarm** — No contact **`arc`** → clip classifier path only; Eunice rule: flash away from collector is false alarm.
- Registry records family id, modality, line, and inference hyperparameters (item **2.1.4**).

#### 2.3.2 Alarm class labels and OHL equipment naming

This section lists **PS alarm class names** for training manifests, classifier `id2label` maps, and suggestion strings, and how **overhead line equipment** names attach on the Man Machine Interface. [PS §3.3.19.3.1–2; §5.5.5]

The tables below are the **working class set** for design and labelling. **MTR approves** the production list (including any rename, merge, or split) before training manifests and `num_labels` heads are locked for promotion and Model Verification Record evidence.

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

**Label Studio queue label:** **False detection** — marks clips outside the ten identified classes for false-positive training queues.

Overhead line equipment naming on the Man Machine Interface combines detector outputs, user mapping tables, and landmark session data per PS §5.5.5 and Appendix D examples in **Appendix C** of this document.

#### 2.3.3 Evaluation splits and Model Verification Record

This section covers how models are evaluated before promotion and what evidence accompanies deployment acceptance. [PS §4.4.3; §3.3.19.5.1.2–3; §5.5.3; §5.5.6; §5.5.6.1–3]

**Implementation**

- Training, validation, and test partitions split by calendar date and location so each alarm stays in one split for tunnel, lighting, and rolling-stock conditions.
- Visible-light and infrared each maintain splits and metrics; infrared promotion uses infrared held-out results (see **Visible-light and infrared models** under item **2.3**).
- Each class reports F1 score on held-out data; classification models target F1 greater than or equal to 0.80, or an Engineer-approved alternative, and spark tiers shared with East Rail Line OACS exceed the East Rail baseline where those classes exist.
- Promotion through item **2.1.4** requires per-class F1 review that meets or beats the in-service production model, or follows an Engineer-documented exception.
- Model Verification Record submissions include prediction files with fault identifiers, human observations on source video clips, and observation on the frames or images used for scoring, under the PS accuracy and sample-count rules for each line or an Engineer-approved variation.
- Full-clip scoring uses frame coverage aligned with the source five-second high-definition clip.
- Training evaluation metrics for the Man Machine Interface surface through `GET /api/v1/ml/training/jobs/{job_id}/metrics` in item **2.1.4**. Model Verification Record artefacts are deliverable documents linked to registry versions.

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

