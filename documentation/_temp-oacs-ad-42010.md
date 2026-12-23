# Architecture description (draft)

**Entity of interest:** Delivered System (DS) — Overhead Line Alarm Classification System (OACS) for Tuen Ma Line (TML) and Tung Chung Line (TCL).

**Source:** Particular Specification (PS) Q115388 Issue 2 Rev. 1, as consolidated in `documentation/ai/prd/requirements.md`.

**Status:** Working draft for internal alignment. Not a contract submission.

**Purpose of this architecture description:** To express the Delivered System architecture for Contractor–Engineer alignment prior to System Design submission, and to map contractual machine learning and platform obligations to ISO/IEC/IEEE 42010 architecture elements.

---

## Architecture description identification and overview

- This architecture description expresses the architecture of the OACS Delivered System required under Contract Q115388.
- The purpose of the Overhead Line Alarm Classification System (OACS) is to reduce the false alarm rate from the Overhead Line Pantograph Monitoring system (OPMS) on TML and TCL using statistics and artificial intelligence, including machine learning (ML).
- Base contractual scope comprises TML and TCL; optional items in PS §3.4 (Light Rail Line, Kwun Tong Line, East Rail Line migration, and mast-counting machine learning model) are excluded from the base architecture unless the Employer exercises the relevant option.
- PS §4.1.8 requires a modular integrated system comprising: (1) web-based Man Machine Interface (MMI), (2) backend system, and (3) machine learning pipeline.
- PS §3.1.1 requires inclusion of the specified OPMS and capability to incorporate future OPMS expansion.
- PS §5.8 requires cloud-agnostic application design with container-based migration between public cloud and on-premises hosting.

---

## Identification of stakeholders

- **Employer (MTR Corporation Limited):** Acquirer and operator of the Delivered System; beneficiary of reduced OPMS false alarm handling effort.
- **Engineer:** Data Studio Data Engineer or Data Analyst; approval authority for methodologies, protocols, and submissions referenced in the PS (including communications and Application Programming Interface (API) design).
- **Contractor (Kodifly Limited):** Responsible for design, development, delivery, documentation, test and commissioning (T&C), and Defects Liability Period (DLP) support of the Delivered System.
- **Data Studio:** MTR data team (definition in Appendix A of `requirements.md`); referenced for cloud data lake integration in data import architecture (PS §4.3.2.3.3).
- **Maintenance and operations users:** Staff who verify alarms, administer users and roles, and consume dashboards and notifications via the web-based MMI.
- **External research stakeholders:** Parties that may receive OPMS alarm data and host external machine learning endpoints (PS §4.5.11).
- **Interfacing parties:** On-premise operation console and OPMS data sources; Amazon Web Services (AWS) cloud data lake (Simple Storage Service (S3)); systems reached through the OACS external API (PS §1.5(b), §4.3.2.3.3).

---

## Identification of stakeholder perspectives

- **Owner / operator perspective (Employer):** Correct alarm classification, auditability of human verification, adherence to acceptance metrics (including F1 score gates), and daily inference completion by noon following a full traffic-hour ingest window (PS §4.5.9).
- **Acquirer / governance perspective (Engineer):** Traceability of design to PS §§4–5, approval of security and analytics methodologies, and evidence for Model Verification Record submission (PS §5.5.6).
- **Builder / implementer perspective (Contractor):** Modular decomposition per PS §4.1.8, machine learning operations (MLOps) automation, and cloud-agnostic container deployment (PS §§5.4.1, 5.8).
- **User perspective (verifiers and administrators):** Verification workflow, labelling for continuous training, dashboard and notification behaviour (PS §§4.2.1, 3.3.19.c, 4.5.2).
- **Data / machine learning perspective:** Labelling scale, dual models (visible and infrared), pipeline execution on local workstations and AWS SageMaker, monitoring and retrain (PS §§3.3.19, 4.5, 5.4.1).

| Stakeholder (summary) | Primary concerns |
| --- | --- |
| Employer | False alarm reduction, operational throughput, daily batch inference window |
| Engineer | Traceability to PS, methodology approval, acceptance evidence (F1 gates, Model Verification Record) |
| Contractor | Modular delivery, MLOps automation, cloud-agnostic containers |
| Operations users | Verification, labelling, dashboards, notifications with correct location |
| External research parties | Data sharing and external inference integration in the Web User Interface |

---

## Identification of concerns

- **False alarm reduction:** Minimise incorrect OPMS alarms through machine learning classification and statistical inference on dashboards; spark class shall consider overhead line equipment per PS Appendix D, and overhead line equipment names shall be assigned through a rule-based approach using a user-uploaded mapping table, landmark session, and equipment detection results (PS §§1.3, 1.5.5, 4.2.1.2.2, 5.5.5, Appendices D and B as `requirements.md` Appendices C and F).
- **Model performance and acceptance:** The system shall support model quality metrics; the classification model shall identify each class with F1 greater than or equal to 0.80 (PS §3.3.19.a). Model evaluation shall achieve F1 greater than 0.80 for all lines in scope **or** exceed existing East Rail Line performance on shared classes (normal spark, spark, excessive spark, yellow flame), unless the Engineer approves otherwise (PS §5.5.3). The Contractor shall submit general performance data unless the Engineer approves otherwise (PS §5.5.1). Deployment is gated by a Model Verification Record with F1 greater than 0.95 on at least 2,000 randomly selected processed alarms per line, unless the Engineer approves otherwise, with per-fault-identifier prediction, video observation, and prediction-input observation (PS §5.5.6).
- **Labelling and class schema:** Up to ten identified data classes including electric arc types, arc duration, and overhead line equipment, and up to ten false-positive classes informed by PS Appendix H exemplars (for example tunnel paint, lighting, sky, cloud); tagging and labelling with up to 2,000 samples per class; separate models for visible light and infrared footage (PS §§3.3.19.3, Appendix H).
- **Machine learning deliverable documentation:** Design, implementation, configuration, testing, commissioning, and training documentation for the machine learning model and associated functions (PS §3.3.19.2).
- **Human verification and continuous training:** Users acknowledge alarm records, confirm true labels, and feed verified records into automated retrain (PS §§3.3.19.4, 4.5.8.4, 5.4.1.4).
- **Operational throughput:** Daily ingestion of full traffic-hour data (cut-off no earlier than 01:00 next day; ≥ 800 five-second High-Definition clips) and inference results available no later than noon the next day (PS §4.5.9).
- **Security and abuse resistance:** Secure client–application and web–database communication (methodology subject to Engineer approval); identity, credential, and authorisation management; restriction of frequent API calls (PS §§4.3.1, 4.3.2, 4.3.2.9).
- **Data connectivity:** Automatic export from on-premise operation console to MTR cloud data lake in AWS S3; external API for processed data and optional external inference endpoints (PS §§4.3.2.3.2–3.3, 1.5(b), 4.5.11).
- **Monitoring and drift:** Data quality, bias drift, feature attribution drift, model quality metrics, and scheduled retrain jobs (PS §§3.3.19.b, 4.5.10).
- **MLOps lineage:** Centralised history of data-science models and training runs, including manually labelled alarm records and inference-labelled alarm records (PS §5.4.1.2).
- **Evaluation definitions:** True Positive, False Positive, False Negative, and True Negative for alarms are defined for performance reporting and model verification (PS §5.5.2).
- **Notifications:** Pop-up Man Machine Interface (MMI) messages, email, follow-up when a verified alarm is confirmed true, monthly reminders for outstanding unverified alarms, increased alarm count at a location, user-defined custom alarm logic, configurable thresholds, and accurate occurrence location in alarm details (PS §§3.3.19.c, 4.5.2).
- **Model development quality:** Optimised convolutional neural network or other architectures with efficient hyperparameter setting, evaluated against designed metrics (PS §4.4.1); image padding and image augmentation as part of feature engineering (PS §§3.3.19.5.6.2, 4.5.8.2).
- **Portability:** Cloud-agnostic design without dependency on proprietary vendor-specific resources, services, databases, or Application Programming Interfaces (APIs); containerised deployment and on-premises migration when the Engineer confirms (PS §§5.8.1–5.8.5; on-premises hardware per PS Appendix I, stub in `requirements.md` Appendix E).

---

## Identification of aspects

- **Functional aspect:** Verification, dashboard, admin, and machine learning modules on the MMI; backend modules for security, import/export, analytics, configuration, and API; pipeline stages from pre-processing through registry, endpoint inference, and monitoring (PS §§4.1.8, 4.2.1, 4.3.2, 4.5).
- **Informational aspect:** OPMS alarm and video records, manual and inference labels, training and inference job metadata, model metrics (including F1 curve and confusion matrix), and fields exposed through the OACS API (PS §§4.2.1.4, 4.3.2.7, 5.5).
- **Structural aspect:** Three-tier backend (web server, application server, database server) and separable machine learning pipeline (PS §4.1.8).
- **Behavioural aspect:** Alarm notification rules, scheduled retrain, daily batch inference window, and user-driven model deployment from the MMI (PS §§3.3.19.c, 4.2.1.4.2.3, 4.5.9).
- **Quality aspect:** Model and data monitoring in production; operator activity and label-effort tracking (PS §§4.2.1.2.3–2.8, 4.5.10).
- **Lifecycle aspect:** Design through T&C, source code and Operations and Maintenance (O&M) manual delivery, and DLP rectification obligations referenced elsewhere in the PS (outside the ML extracts in `requirements.md`).

---

## Inclusion of architecture viewpoints

| Viewpoint | Frames concerns (summary) | Conventions (summary) |
| --- | --- | --- |
| **Operational / functional** | MMI workflows, notifications, verification and labelling | Module boundaries per PS §4.1.8 and §4.2.1; illustrative layouts per PS Appendix C (figures in issued PS) |
| **Logical / application** | Backend modules, API surface, external interfaces | Application server decomposition per PS §4.3.2 |
| **Machine learning** | Models, pipeline stages, MLOps, metrics | PS §§3.3.19, 4.4–4.5, 5.4.1, 5.5; structural diagrams and module lists as model kinds; metrics tables for F1 and confusion matrix |
| **Deployment / infrastructure** | AWS services, SageMaker, containers, S3 data path, secure communications | PS §§3.3.19.1, 4.5.3, 4.3.1–4.3.2, 5.8 |
| **Information / data** | Datasets, labels, inference inputs from source video; false-alarm and false-positive exemplars | PS §§5.5.4, 4.3.2.3, §5.5.5, Appendices B, D, H |

---

## Inclusion of architecture views

### Operational / functional view

- Web-based OACS Man Machine Interface (MMI) delivers verification (query, view, edit, manual label), dashboard (reports, statistical inference, monthly and weekly comparison of predicted versus ground-truth data, accuracy charts for correct versus incorrect spark labels, fault-count charts to judge retrain need, forecast of model performance from verified ground-truth trends, label-effort and operator-activity tracking, export, and site-adjustment comparison), admin (user, role, data import/export), and machine learning module functions (training, results, deploy, inference jobs including one-click batch inference labelling) per PS §§4.2.1, 4.2.3.
- Machine learning module acknowledges alarms by verifying model inference results and supports default-label confirmation for continuous training (PS §3.3.19.4).
- Workflow notifications include follow-up for detected alarms, reminders for unverified alarms, and data-flow-chart attachments where required (PS §4.5.2).
- The Man Machine Interface (MMI) shall visualise machine learning model performance (PS §4.2.2).
- Pipeline-facing summary dashboards shall monitor defect alarm counts and trends (PS §4.5.1).

### Logical / application view

- **Web server** hosts the web-based MMI (PS §4.1.8.2.1).
- **Application server** comprises security, data import and export, dashboard and analytics backend, database and network configuration management, and OACS API modules (PS §§4.1.8.2.2, 4.3.2).
- **Database server** persists application and operational data (PS §4.1.8.2.3).
- OACS provides an Application Programming Interface (API) for external retrieval of processed data (PS §1.5(b)).

### Machine learning view

- Two machine learning models (visible light and infrared) trained from Contractor-led tagging and labelling with the class counts specified in PS §3.3.19.3.
- Algorithms include convolutional neural network (CNN) and other techniques such as object detection, multi-step models, and model stacking, with train/validation/test evaluation against PS §5 performance (PS §4.4).
- **Training environment (PS §4.5.3):** Execution on local workstations and AWS SageMaker with Python; Python Software Development Kit (SDK) integration; notebook integration; history of data within pipeline runs; caching of designated steps.
- **Processing jobs (PS §4.5.4):** Containerised feature engineering, validation, evaluation, and interpretation; customised container images; prebuilt images including Apache Spark for distributed data processing.
- **Training jobs (PS §4.5.5):** Dockerised computer-vision training (classification, semantic segmentation, object detection).
- **Model registry (PS §4.5.6):** Version management, Engineer-facing approval status, model package groups, and deployment automation through Continuous Integration / Continuous Deployment (CICD).
- **Inference endpoints (PS §4.5.7):** Persistent single-request endpoints; concurrent models, variants, and combinations on a shared endpoint; batch inference over full datasets.
- **Remaining pipeline (PS §4.5.8–4.5.11):** Video pre-processing before labelling; image padding and image augmentation; automatic retrain from user-verified labels; daily traffic-hour ingest and next-day inference window; production monitoring for a single model endpoint including metrics surfaced on the MMI (§4.5.10); pipeline interfacing with the OACS Application Programming Interface (API) (§3.2.1.d.3); data connection, inferencing via external endpoints, and display of external inference results in the Web User Interface (§4.5.11).

### Deployment / infrastructure view

- Contractor configures AWS services to support workflow, alarm notification, pipeline monitoring, and continuous training (enumerated services in issued PS figures; obligation stated in PS §3.3.19.1).
- Data path: extraction from on-premise operation console to MTR cloud data lake in AWS S3 (PS §4.3.2.3.3).
- Application shall remain deployable on AWS, Azure, Alibaba, or on-premises without vendor-specific dependencies, using containers (PS §5.8).

### Information / data view

- Classification shall use source video information rather than undersampled still frames alone (PS §5.5.4).
- Spark class determination shall consider nearby OHL equipment and user-uploaded equipment mapping, landmarks, and detection results (PS §5.5.5, Appendix D).
- False-positive exemplar categories are listed in PS Appendix H (`requirements.md` Appendix D).
- OPMS true-alarm versus false-alarm examples (same OPMS alarm type, different visible arc) are listed in PS Appendix B (`requirements.md` Appendix F) and inform labelling scope per §1.5.5.

---

## Inclusion of view components

- **Verification module** — alarm query, edit, manual labelling (PS §4.2.1.1).
- **Dashboard module** — analytics, inference for false-alarm reduction, ML performance and retrain visualisation, operator activity (PS §4.2.1.2).
- **Admin module** — users, roles, alarm data import/export (PS §4.2.1.3).
- **Machine learning module (MMI)** — new training, training results, deployment, inference job creation (including one-click and standard inference labelling), and inference result history with query, filter, and output review (PS §4.2.1.4).
- **Security module** — identity, credentials, authorisation, authentication (PS §4.3.2.2).
- **Data import and export module** — file import/export; automated export script; OPMS-to-S3 connection (PS §4.3.2.3).
- **Dashboard and analytics backend** — report and dashboard construction; statistical inference for false-alarm probability (methodologies subject to Engineer approval) (PS §4.3.2.4).
- **API module** — field combinations for OACS datasets; REST-style verbs subject to Engineer approval; rate limiting against abuse (PS §4.3.2.6–4.3.2.9).
- **Pipeline segments** — alarm summary (§4.5.1); workflow notification hooks (§4.5.2); training environment with notebooks, SDK, run history, step cache (§4.5.3); Spark-capable processing jobs (§4.5.4); dockerised training jobs (§4.5.5); registry with approval and package groups plus CICD (§4.5.6); multi-model or multi-variant endpoints and batch inference (§4.5.7); pre-processing, feature engineering, and verified-label retrain (§4.5.8); daily ingest and inference Service Level Objective (§4.5.9); production monitors surfaced on the MMI (§4.5.10); external endpoint bridge (§4.5.11).
- **MLOps trace store** — persisted manual labels, inference labels, and training job history under machine learning operations (PS §5.4.1.2).

---

## Recording of architecture correspondences

### Consistency within an architecture description

- Every subsystem in PS §4.1.8 is allocated to operational, logical, machine learning, or deployment views; substantive machine learning themes in `requirements.md` Appendix B are mapped in concerns and views above (figure-only PS content excluded).

### Correspondences

- PS §4.1.8 subsystems **refine** PS §1.5(a) deliverable list (same module names: MMI, backend, models, pipelines).
- PS §4.2.1 **specialises** PS §4.1.8.1 (MMI modules and behaviours).
- PS §4.3.2 **specialises** PS §4.1.8.2 (backend modules).
- PS §4.5 **specialises** PS §4.1.8.3 (machine learning pipeline).
- PS §3.2.1.c–d and §3.3.19 **trace to** PS §§4–5 (detail requirements by reference).
- PS §5.5.3–5.5.6 **constrain** PS §4.4.3 model quality acceptance.
- PS §5.8 **constrains** deployment choices for all container-hosted components in §4.5.
- **Machine learning pipeline ↔ application server:** Processing, registry, and endpoint services expose status and results through the OACS API module and Man Machine Interface (MMI) machine learning screens (PS §§4.3.2, 4.2.1.4).
- **Information view ↔ operational view:** Spark class and false-positive labels in verification align with training datasets and monitoring dashboards (PS §§4.2.1, 5.5.5).
- **Deployment view ↔ logical view:** Container images for pipeline jobs run in AWS SageMaker and portable hosts per PS §5.8 while application tiers remain web, application, and database servers (PS §§4.1.8, 4.5.3, 5.8).

### Correspondence methods

- Requirement identifiers (PS clause and sub-clause) as recorded in Appendix B of `requirements.md`.
- **[ML]**, **[Pipeline]**, **[API]**, and **[Approach]** typing in Appendix B indicates primary architectural allocation.

---

## Recording of architecture decisions and rationale

### Decision recording

- **Modular decomposition:** Adopt PS §4.1.8 three-subsystem structure (web MMI, backend, machine learning pipeline) as the authoritative logical decomposition.
- **Dual-modality models:** Provide separate visible-light and infrared machine learning models (PS §3.3.19.3).
- **MLOps:** Adopt machine learning operations approach with automated, monitored pipeline, centralised label and training lineage (manual and inference-derived), and continuous training from user-verified labels (PS §§3.2.1.d.2, 5.4.1).
- **Distributed preprocessing:** Use containerised processing including Apache Spark where PS §4.5.4 requires distributed data workloads.
- **Endpoint composition:** Expose inference through endpoints that may host multiple models, variants, or combinations as required by PS §4.5.7.
- **Algorithm portfolio:** Employ CNN-based and additional computer vision techniques (object detection, segmentation, classification, stacking) as needed to meet §5 metrics (PS §4.4).
- **Hosting:** Implement on AWS with SageMaker and Simple Storage Service (S3) data lake connectivity while preserving cloud-agnostic container packaging (PS §§3.3.19, 4.5.3, 5.8).
- **Spark and equipment handling:** Classify sparks using size and proximity to overhead line equipment per Delivered System rules in PS Appendix D (`requirements.md` Appendix C), distinct from East Rail Line size-only rules; apply rule-based overhead line equipment naming per PS §5.5.5.

### Rationale recording

- Modular design is **mandated** by PS §4.1.8 for false-alarm reduction and future line expansion with minimal change.
- Dual models are **mandated** by PS §3.3.19.3 for visible and infrared OPMS footage.
- F1-based acceptance and Model Verification Record thresholds implement the Employer’s contractual quality bar for deployment, subject to Engineer approval where the Particular Specification (PS) allows alternative evidence (PS §§3.3.19.a, 5.5.3, 5.5.6).
- Cloud-agnostic containers implement PS §5.8 portability and on-premises migration when the Engineer confirms.
- Methodologies for secure communication, analytics, and API field selection remain **subject to Engineer approval** under PS §§4.3.1, 4.3.2.4, 4.3.2.7; these are recorded as open decisions pending System Design approval, with options and protocols to be proposed by the Contractor.