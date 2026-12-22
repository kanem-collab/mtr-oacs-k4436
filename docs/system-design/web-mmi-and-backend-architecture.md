# OACS Web MMI and Main Backend — System Architecture

**Overhead Line Alarm Classification System (OACS) for Tuen Ma Line and Tung Chung Line**
MTR Contract Q115388 · Particular Specification Issue 2 Rev. 1

| Document | |
| -------- | - |
| Version | 1.0  |
| Date | 15 December 2026 |

---

## Executive summary

**What this covers.** This document describes the two parts of OACS that MTR staff and connected systems use directly:
- **Web MMI** (Man Machine Interface). The browser application in which staff:
  - review each alarm's video and confirm or correct the machine-learning (ML) result
  - follow up true alarms
  - watch trends and model accuracy
  - train and deploy models
  - administer users and settings
- **Main backend.** The server side. It:
  - collects alarms, video and images every day from the existing Overhead Line Pantograph Monitoring System (OPMS)
  - stores them and passes them to the ML service for classification
  - serves the Web MMI
  - provides the API used by Data Studio and external stakeholders

**Design in brief**
- **Web MMI:** a React / TypeScript single-page application on the commercially supported MUI X component library. It talks only to the backend.
- **Backend:** one modular Python / FastAPI application with PostgreSQL and S3-compatible object storage, running in containers. Its modules map one-to-one to the sub-systems named in the Particular Specification (PS).
- **Hosting:** MTR Data Studio's AWS platform, as set out in PS §3.1.10–3.1.12. The software itself is cloud-agnostic [PS §5.8]. The same release runs on MTR's on-premises server when the Engineer calls for it, with no vendor lock-in.

**For MTR's agreement:** the proposed roles, the F1 target shown on dashboards, and the final screen layout via a clickable prototype (Appendix D).

---

## 1. Introduction

### 1.1 Purpose and scope

This document gives an overview of the Web MMI and the main backend of OACS. For each part it shows what the Particular Specification (PS) requires and how the design meets it. It covers:
- the four MMI modules (Verification, Dashboard, Machine learning and Admin) and the notification screens [PS §4.2.1]
- the backend sub-systems [PS §4.1.8]:
  - the web server
  - the application server, with its security, data import and export, dashboard and analytics, configuration management and API modules
  - the database server
- integration with the ML service, hosting, migrations, operation and testing

**Not covered here:**
- ML models, training and scoring: see the *OACS Machine Learning — System Architecture*.
- The OPMS itself: an existing system that must not be changed or degraded [PS §4.1.3; §7.1.6].

### 1.2 Related documents

| Document | Used for |
| -------- | -------- |
| Particular Specification Q115388, Issue 2 Rev. 1 | All requirements |
| OACS Machine Learning — System Architecture | Models, training, scoring, monitoring |
| NANNAR openAPI v1.5 | The OPMS vendor's interface for collecting alarms, video and images |

### 1.3 Conventions

- `[PS §x]` marks a requirement in the Particular Specification.
- *Proposal* marks a design choice Kodifly submits to MTR's Engineer for approval, as the PS asks. For example, PS §4.1.5 asks the Contractor to propose the functions, user interface and graphical output.
- `[Input n]` marks information still needed from MTR or the OPMS vendor (Appendix E).

### 1.4 Prototype

PS Appendix C shows example screens "solely for visualizing the functionality". A clickable prototype of every screen in Appendix B, running on sample data, is submitted 15 days before design and development begin [PS §13]. The Engineer approves the real interaction, not static pictures.

---

## 2. Architecture

### 2.1 Context

```mermaid
flowchart LR
    staff["MTR staff<br/>(web browser)"]
    opms["OPMS<br/>(alarms, video)"]
    oacs["OACS<br/>Web MMI + Backend"]
    ml["ML service<br/>(classifies alarms)"]
    store[("Storage<br/>database, video, images")]
    ext["Data Studio and<br/>external users"]
    staff -- "① review, dashboards, admin" --> oacs
    opms -- "② daily alarms, video, images" --> oacs
    oacs <-- "③ score / results" --> ml
    oacs -- "④ store" --> store
    oacs -- "⑤ API, data warehouse" --> ext
```

1. MTR staff use the Web MMI to review alarms, see dashboards and manage the system.
2. Every day, OACS collects alarms, video and images from OPMS.
3. OACS sends alarms to the ML service, which classifies them and returns the results.
4. Alarms, labels, video and images are kept in OACS's database and S3 storage.
5. Data Studio and approved external users receive results through the API and the daily data-warehouse delivery.

### 2.2 Components

| Component | Role |
| --------- | ---- |
| **Web MMI** | Browser application with the Verification, Dashboard, Machine learning and Admin modules, plus notifications. |
| **Web server** | Serves the MMI, encrypts traffic, forwards API calls. |
| **Application server** | Handles every request from the MMI and from connected systems. |
| **Workers** | Run long tasks in the background: OPMS collection, imports and exports, reports, notifications. |
| **Scheduler** | Starts recurring tasks: daily collection, reminders, housekeeping. |
| **OPMS connector** | Collects alarms, video and images from OPMS. |
| **Database server** | Alarms, labels, users, configuration, audit trail. |
| **Object storage** | Video, images, import and export files, reports. |

### 2.3 Technology (proposal)

| Area | Choice |
| ---- | ------ |
| Web MMI | TypeScript, React, MUI with MUI X (data grid, date pickers, charts); API client generated from the backend's API description |
| Backend | Python (current supported release), **FastAPI** |
| Database | PostgreSQL (current supported release); schema migrations with Alembic |
| Object storage | S3 interface: AWS S3, or S3-compatible storage on premises |
| Web server and firewall | Web server with a web application firewall in front |
| Runtime | Containers on a container platform, on AWS and on premises |

Every component has a commercially supported distribution or licence (MUI X is a commercially licensed product with vendor support). This satisfies PS §5.1.3, which rules out unsupported free software. The full component list goes to the Engineer for approval.

### 2.4 Design principles

- **One modular application, not many services.** The backend's modules match the PS sub-systems [PS §4.1.8]. This is simpler to run, patch and migrate, especially on a single on-premises server.
- **The MMI talks only to the backend.** It never calls the ML service or OPMS directly, so every action is permission-checked and audited in one place.
- **The database is the single source of truth** for alarms and labels. A person's verdict is never overwritten by a machine.
- **Everything is auditable.** Every change records who, what and when.
- **Portable by default.** No cloud-specific code.
- **Lines are configuration.** Extending OACS to Light Rail, Kwun Tong or East Rail under the PS options means adding configuration, not code [PS §3.4].

### 2.5 Logical architecture

```mermaid
flowchart TB
    subgraph MMI["WEB MMI (in the browser)"]
        direction LR
        m1[Verification] ~~~ m2[Dashboard] ~~~ m3[Machine learning] ~~~ m4[Notifications] ~~~ m5[Admin]
    end
    subgraph API["API LAYER (every request passes through here)"]
        direction LR
        a1[Sign-in check] --> a2[Permission check] --> a3[Rate limit] --> a4[Audit record]
    end
    subgraph MOD["BUSINESS MODULES"]
        direction LR
        b1[Security] ~~~ b2[Verification] ~~~ b3[Dashboard] ~~~ b4[Notifications]
        b5[Data import/export] ~~~ b6[OPMS collection] ~~~ b7[ML integration] ~~~ b8[Configuration]
    end
    subgraph DEP["DATA AND CONNECTED SYSTEMS"]
        direction LR
        d1[(PostgreSQL)] ~~~ d2[(S3 storage)] ~~~ d3[ML service] ~~~ d4[OPMS] ~~~ d5[Email]
    end
    MMI -- HTTPS / JSON --> API --> MOD --> DEP
```

- **One codebase.** The same codebase runs as API servers, background workers, the scheduler and the OPMS connector.
- **Clear boundaries.** Each business module owns its data and exposes a defined interface. Modules never read each other's tables. This keeps the system modular as the PS requires, and lets a module be split out later if load demands it [PS §4.1.8].
- **One way in.** Every request, from the MMI or a connected system, passes through the same API layer. Authentication, permissions, rate limiting and audit are therefore applied consistently.

### 2.6 Deployment architecture (proposal)

**AWS, in the MTR Data Studio Landing Zone account [PS §3.1.10–3.1.12]**

```mermaid
flowchart TB
    net["MTR corporate network"]
    subgraph EDGE["EDGE — only part reachable from outside"]
        direction LR
        fw[Firewall] --> lb[Load balancer]
    end
    subgraph APP["APPLICATION — private, containers, 2 copies of each, 2 zones"]
        direction LR
        w[Web MMI] ~~~ api[API] ~~~ wk[Workers] ~~~ sch[Scheduler] ~~~ con[OPMS connector]
    end
    subgraph DATA["DATA — private, application only"]
        direction LR
        pg[("PostgreSQL<br/>+ standby")] ~~~ s3[(S3 storage)] ~~~ sec[Secrets]
    end
    net -- HTTPS --> EDGE --> APP -- TLS --> DATA
```

**On premises [PS §5.8.5].** The same layout runs on MTR's server: firewall, container platform, PostgreSQL, S3-compatible storage and a secrets store. A database standby is possible if a second server is provided [Input 9].

- The same container images and deployment package are used in both, and only the infrastructure settings differ [PS §5.8.4].
- Where the OPMS connector runs depends on the network route to OPMS [Input 4; risk R1].

### 2.7 Key data flows

**a) Daily pipeline** [PS §4.5.9]

```mermaid
sequenceDiagram
    autonumber
    participant SCH as Scheduler
    participant CON as OPMS connector
    participant OPMS
    participant DB as Database + S3
    participant ML as ML service
    participant MMI as Web MMI
    Note over SCH: Operating-day cut-off (no earlier than 1 AM)
    SCH->>CON: Start collection per line
    CON->>OPMS: Read the day's alarm records
    OPMS-->>CON: Alarms, video, images
    CON->>DB: Write alarms, media to object storage
    CON->>DB: Reconcile counts with OPMS, check 800-clip minimum
    CON->>ML: Score the operating day
    ML->>DB: Read clips from object storage
    ML-->>CON: Job complete
    CON->>DB: Store suggestions, refresh summary tables
    DB-->>MMI: Results visible by noon
    Note over DB: After noon: deliver to MTR data warehouse
```
1. At the operating-day cut-off, the scheduler starts OPMS collection for each line.
2. The connector reads the day's alarm records from OPMS, downloads video and images to object storage, and writes alarms to the database.
3. The backend reconciles counts with OPMS and checks the 800-clip minimum.
4. The backend asks the ML service to score the day. The ML service reads the clips from object storage.
5. The ML service reports completion. The backend stores each suggestion against its alarm and refreshes the summary tables.
6. Results are visible in the MMI by noon. Processed results are then delivered to the MTR data warehouse [PS §3.3.17].

**b) Verification** [PS §4.2.1.1; §3.3.19.4]

```mermaid
sequenceDiagram
    autonumber
    actor OP as Operator
    participant MMI as Web MMI
    participant API as Backend
    participant DB as Database
    participant S3 as Object storage
    actor ME as Maintenance Engineer
    OP->>MMI: Next unverified
    MMI->>API: Open alarm
    API->>DB: Lock alarm to this user
    API-->>MMI: Alarm, ML suggestion, short-lived media links
    MMI->>S3: Stream clips (in sync)
    OP->>MMI: Accept or correct the suggestion, save
    MMI->>API: Save label
    API->>DB: One transaction: label, verdict, arc segments, audit
    alt True alarm
        API->>DB: Create follow-up
        API-->>ME: Notify the line’s Maintenance Engineers
    end
```
1. An Operator opens the next unverified alarm. The backend locks it to that user.
2. The MMI streams the clips through short-lived links and shows the ML suggestion.
3. The Operator accepts or corrects the suggestion and saves. Label, verdict, arc segments and audit record are written in one transaction.
4. If it is a true alarm, a follow-up is created and the line's Maintenance Engineers are notified [PS §3.3.19.5.5.1].

**c) Training and deployment** [PS §4.2.1.4; §5.4.1.4]

```mermaid
sequenceDiagram
    autonumber
    actor ENG as Data / ML Engineer
    participant MMI as Web MMI
    participant API as Backend
    participant ML as ML service
    ENG->>MMI: Choose classes and data
    MMI->>API: New training
    API->>API: Build fixed dataset from human-verified labels
    API->>ML: Train
    ML-->>MMI: Progress, F1 curve, confusion matrix (via backend)
    ENG->>MMI: Request deployment
    MMI->>API: Deploy selected model
    API->>ML: Deployment request
    ML-->>API: Deployed, or reason refused
    Note over ML,API: On the retraining schedule, the ML service collects newly verified labels from the backend
```
1. A Data / ML Engineer chooses classes and data in the MMI. The backend builds a fixed dataset from human-verified labels.
2. The backend asks the ML service to train. Progress and results (F1 curve, confusion matrix) flow back to the MMI.
3. The engineer requests deployment. The ML service applies its approval rules and deploys, or explains why not.
4. On the retraining schedule, the ML service collects newly verified labels from the backend.

**d) External access** [PS §1.5(b); §4.5.11]
1. Data Studio or an external stakeholder authenticates as a registered connected system.
2. It reads approved views of processed data through the API, within its rate limit.
3. An external ML endpoint may return its own results, which are stored as external suggestions and shown in the MMI.

### 2.8 Data model

```mermaid
erDiagram
    LINE ||--o{ SECTION : has
    SECTION ||--o{ LOCATION : has
    LOCATION ||--o{ ALARM : "located at"
    ALARM ||--o{ MEDIA_FILE : "video and images"
    ALARM ||--o{ LABEL : "history, never overwritten"
    LABEL ||--o{ ARC_SEGMENT : has
    ALARM ||--o{ SUGGESTION : "ML results"
    ALARM ||--o| FOLLOW_UP : "true alarm"
    DATASET }o--o{ LABEL : "verified labels"
```

- **Users** hold one or more **roles** (each a set of permissions) and are assigned to **lines**.
- **Notification rules** produce **notifications** for users. **Datasets** group verified labels for training.
- An **audit record** is kept for every change.

| Entity | Holds |
| ------ | ----- |
| Alarm | One OPMS alarm: time, line, train, track, section, location, fault type and value, operating day, verification status, verdict |
| Media file | Location and checksum of each video clip and image in object storage |
| Label | A person's verdict and class. Never overwritten: each new label is added to the history |
| Arc segment | Start and end of an arc on a clip, attached to a label |
| Suggestion | An ML result (internal or external): class, confidence, model version |
| Follow-up | The follow-up task for a true alarm, with its closing note |
| Dataset | A fixed set of verified labels used for one training run |
| Audit record | Who did what, when, with before and after values |

### 2.9 External interfaces

| Interface | Direction | Protocol | Authentication | Frequency | PS |
| --------- | --------- | -------- | -------------- | --------- | -- |
| OPMS (vendor openAPI) | OPMS → OACS | HTTP REST (vendor's API; see risk R1) | OPMS account and access key | Daily at cut-off; history load before go-live | §4.3.2.3.2; §4.5.9.1 |
| ML service | Both ways | HTTPS REST | Service credential | Daily scoring; on demand; job notifications | §3.2.1.d; §4.2.1.4 |
| Object storage (data lake) | OACS ↔ storage; ML service reads | S3 API over HTTPS | Service credential | Continuous | §4.3.2.3.3 |
| MTR data warehouse | OACS → Data Studio | As set by PS Appendix G [Input 1] | Service credential | Daily after noon | §3.3.17 |
| Data Studio and external stakeholders | They → OACS | HTTPS REST (OACS API) | Registered connected system | On demand, rate-limited | §1.5(b); §4.5.11 |
| Email relay | OACS → MTR mail | SMTP over TLS | Relay credential [Input 7] | On notification | §3.3.19.5.4.2 |
| MTR single sign-on (optional) | OACS ↔ identity provider | Standard single sign-on protocol | — | On login | Appendix D, item 8 |

### 2.10 Security architecture

[PS §4.3.1; §4.3.2; §5.3.4; §5.6–5.7; Appendix F]

**Trust zones**

| Zone | Contains | Reachable from |
| ---- | -------- | -------------- |
| Edge | Firewall, load balancer | MTR corporate network and approved connected systems |
| Application | Web, API, workers, scheduler, connector | Edge only |
| Data | Database, object storage, secrets | Application zone only |

**Controls**
- **Encryption.**
  - In transit: TLS on every connection, between networks and inside the system [PS §5.6.2].
  - At rest (*proposal*): the database, object storage and backups are encrypted with managed keys.
- **Identity.**
  - People sign in with personal accounts.
  - Connected systems use their own credentials.
  - Every API call is authenticated and authorised [PS §5.3.4].
- **Least privilege.**
  - Roles grant only the permissions needed.
  - Each component has its own database account with only the rights it needs.
  - Connected systems see only approved views.
- **Protection.** A firewall filters requests [PS §5.7.4], and rate limits apply per user and per system [PS §4.3.2.9].
- **Accountability.** Every change is in the audit trail [PS §4.1.7]. Logs never contain passwords or keys.
- **Vulnerability management.** Components and images are scanned on every change. Patches are applied without degrading functions [PS §4.1.4]. A penetration test runs before go-live.
- **Standard.** The design follows MTR's network security standard in PS Appendix F [Input 1].

### 2.11 Availability and resilience

- **No single point of failure on AWS.**
  - Web, API and worker services run as at least two copies across two availability zones.
  - The database has a standby in a second zone.
  - Object storage is replicated by AWS.
- **Scaling.** API servers and workers hold no data, so copies are added as load grows. The database can be moved to a larger server or given a read-only copy for reporting [PS §5.3.1].
- **When a dependency fails, the rest keeps working:**

| If this is unavailable | What still works | What happens |
| ---------------------- | ---------------- | ------------ |
| ML service | Alarm collection, verification of collected alarms, dashboards | Scoring requests queue and resume; a banner shows in the MMI |
| OPMS | Everything already collected | Collection retries; an alert is raised if the day is late |
| Email relay | Pop-up notifications | Emails retry and are recorded |
| One application server | All functions, on the remaining copies | It is replaced automatically |

- **Recovery.** Continuous database backup with point-in-time restore, plus restore tests every quarter. This sits within the 24-hour fix commitment [PS §9.2.3].

### 2.12 Observability

- **Logs.** Every component writes structured logs, kept for 180 days [PS §5.3.3].
- **Metrics.** Response times, errors, job backlogs, daily data counts, scoring completion, database and storage health.
- **Tracing.** One reference number follows each request through the MMI, API, workers and audit trail, so support can trace any action end to end.
- **Alerts.** Faults and missed deadlines alert the Kodifly support team, supporting the 120-minute reporting commitment [PS §9.2.2].

### 2.13 Non-functional requirements

| Requirement | Mechanism | Section |
| ----------- | --------- | ------- |
| 99% or more [PS §5.1.1] | Redundant services, database standby, monitoring with defined measures | 2.11, 15 |
| Responses within 5 seconds [PS §5.1.2; §5.3.2] | Pre-computed figures, server-side paging, on-demand loading | 6.2, 14 |
| Login within 5 seconds; automatic logout [PS §5.2.1] | Fast session check; idle and maximum session time-outs | 4 |
| No degradation with multiple users [PS §5.2.1] | Stateless scaling; load test on staging | 2.11, 14 |
| Supported software only [PS §5.1.3] | Commercially supported components | 2.3 |
| Secure communication and firewall [PS §4.3.1; §5.6–5.7] | Trust zones, TLS, firewall, private subnets | 2.10, 11.1 |
| API sessions, credentials, rate limits [PS §5.3.4; §4.3.2.9] | Per-call authentication, time-outs, quotas | 11.2 |
| 180-day logs [PS §5.3.3] | Automatic housekeeping | 9.2 |
| Expansion capability [PS §5.3.1] | Stateless application servers; scalable database | 2.11, 11.3 |
| Cloud-agnostic, on-premises ready [PS §5.8] | Containers, no cloud-specific code, migration procedure | 2.6, 12 |
| Daily data and results by noon [PS §4.5.9] | Scheduled pipeline with reconciliation and alerts | 2.7, 10, 13 |

---

## 3. Users and roles (proposal)

> **PS:** user privileges granted by predefined user roles; the access right of each role proposed by the Contractor and approved by the Engineer; different MMIs, information and functions per role [§5.2.1–5.2.2]; create, modify and delete roles [§4.2.1.3.2].

| Role | Main tasks | Based on | Start page |
| ---- | ---------- | -------- | ---------- |
| **Operator** | Review alarms; accept or correct the ML result; label alarms and arc segments | Verification and labelling [PS §4.2.1.1; §3.3.19.4]; the PS refers to "operators" doing labelling [PS §4.2.1.2.8] | Alarm queue |
| **Maintenance Engineer** | Follow up true alarms; watch trends and locations; compare before and after site work; manage alert rules | True-alarm follow-up [PS §3.3.19.5.5.1]; location alerts and user rules [PS §3.3.19.5.5.3–5]; site adjustment [PS §4.2.1.2.10] | Dashboard overview |
| **Data / ML Engineer** | Train, evaluate, deploy and retrain models; run inference; import and export data | ML module [PS §4.2.1.4]; data management [PS §4.2.1.3.3]; the PS Engineer is a Data Studio Data Engineer or Data Analyst [PS §2.1] | Training results |
| **Administrator** | Manage users, roles, parameters and reference data; view the audit log | Admin module [PS §4.2.1.3]; configuration [PS §4.3.2.5]; activity log [PS §4.1.7] | Dashboard overview |
| **Viewer** | View dashboards and alarms only | Read access for MTR staff who need figures but do not label or configure [PS §4.2.1.2] | Dashboard overview |

- One user can hold more than one role.
- Operators and Maintenance Engineers are assigned to one or more lines (TML, TCL). Their queue, follow-ups and notifications default to those lines [Input 6].
- Administrators can create further roles or change these ones [PS §4.2.1.3.2].
- Access per screen is in Appendix B.
- The proposal is reviewed with MTR against its user groups before the Engineer approves it [Input 10].

---

## 4. Sign-in, security and navigation

> **PS:** manage users, credentials and rights; authenticate other applications and systems [§4.3.2.2]; login and logout [§4.2.1.3.1]; login within 5 seconds; automatic logout after a fixed period; Chrome, Firefox and Edge [§5.2.1]; activity log [§4.1.7].

### 4.1 In the MMI

- **Login.** Username and password, then the role's start page. The first screen is ready within 5 seconds of an authenticated session [PS §5.2.1].
- **Automatic logout.** A timer shows the remaining session time and warns before an idle time-out. At the limit the user is signed out and returned to the login page [PS §5.2.1].
- **Role-based screens.** Menus and actions are built from the user's permissions, so each role sees only what it may use [PS §5.2.1].
- **Layout:**
  - **Header:** line selector (TML, TCL, all), which sets the default line on every page; notifications bell; user menu.
  - **Side menu:** Verification, Dashboard, Machine learning, Notifications, Admin.
- **Common behaviour on every screen:**

| Situation | What the user sees |
| --------- | ------------------ |
| Loading | Placeholder shapes where content will appear; never a blank page |
| Nothing found | A clear "no results" message with a button to reset filters |
| Not allowed | The action is hidden or greyed out, with the reason |
| Session ended | A message, then the login page; after login the user returns to where they were |
| Record changed by someone else | A message showing the change, with the choice to reload |
| Connected service unavailable | A banner naming the service, with the time of the last good data |
| Unsaved changes | A warning before leaving the page; label drafts survive a page refresh |

### 4.2 In the backend (security module)

- **Users and passwords.** Accounts are stored in OACS. Passwords are kept only as secure hashes, and repeated failed logins lock the account. The design can later connect to MTR single sign-on.
- **Sessions.** Each request carries a short-lived credential, and the server checks it on every call. Sessions end after an idle period and a maximum duration, both proposed by Kodifly and approved by the Engineer [PS §5.2.1].
- **Permissions.** A permission is one action (for example "label an alarm"). A role is a set of permissions. The server checks permission on every request, whatever the screen shows.
- **Connected systems.** The ML service, OPMS connector, Data Studio and external stakeholders each have their own credential and limited rights [PS §4.3.2.2.2].
- **Audit trail.** Every login, change, label, import, export and configuration change records who, what, when, and the before and after values. It is written in the same transaction as the change and cannot be edited [PS §4.1.7].
- **Secrets.** Passwords and keys are held in a secrets store, never in code or logs.

---

## 5. Verification

> **PS:** query alarm information; view and edit an alarm (e.g. add tags); label alarms manually [§4.2.1.1]; acknowledge ML results and confirm the true label for continuous training [§3.3.19.4]; classes include electric arc types and their duration [§3.3.19.3.1]; location in the alarm details [§3.3.19.5.5.6]; history of manual and ML labels [§5.4.1.2]. PS Appendix C, Figures 2a–2b.

### 5.1 Alarm queue (screen)

**Purpose.** Find alarms and work through them.

- **Filters:**
  - date
  - line, train, track, section, location
  - fault type
  - visible light or infrared
  - verification status, verdict
  - ML class and confidence
  - tags
- **Columns:**
  - time and OPMS fault ID
  - line, section, track, distance
  - equipment
  - fault type and value
  - thumbnail
  - ML suggestion with confidence
  - human label and verdict
  - status
  - follow-up
- **Next unverified.** Opens the oldest unverified alarm matching the filters. This is the main way Operators clear the daily backlog.
- **Bulk actions:**
  - add tags
  - run ML inference on the selection
  - export
  - set a **false-alarm verdict** on many alarms at once, for obvious cases. This is available to Maintenance Engineers, Data / ML Engineers and Administrators, and needs a reason. Each alarm is marked as bulk-labelled, so bulk labels can be included or excluded when building training datasets.
- **Saved views and live updates.** Each user keeps named filter sets. Rows update when someone else starts reviewing or labels an alarm.

### 5.2 Alarm review (screen)

**Purpose.** Decide whether an alarm is real, and label it.

```mermaid
flowchart LR
    subgraph LEFT["Main area"]
        direction TB
        v["Video: every camera clip, played in sync,<br/>with ML detections drawn on top"]
        t["Timeline: ML confidence · ML arcs ·<br/>equipment · your arc segments"]
        v --- t
    end
    subgraph RIGHT["Side panel"]
        direction TB
        p1[Alarm details] --- p2[ML suggestion] --- p3[Label form] --- p4[Follow-up] --- p5[History and comments]
    end
    LEFT ~~~ RIGHT
```

**Video.** Every camera clip supplied with the alarm plays in sync, with frame stepping, slow motion and loop. ML detections (sparks and overhead line equipment) can be shown or hidden.

**Timeline.**
- One axis shows the ML spark confidence, the ML arc segments, the detected equipment, and the Operator's own **arc segments**.
- Arc segments record the start and duration of each arc. These are needed because the PS classes include "electric arc types and their duration" [PS §3.3.19.3.1].
- Users drag to create or adjust a segment, or accept the ML segments.

**Details.**
- **OPMS details:** time, line, train, section, track, distance from last station, speed, fault type, value, grade.
- **Location and equipment name** [PS §3.3.19.5.5.6].
- **ML suggestion:** class, confidence, model version. An external stakeholder's result, when present, is shown beside it [PS §4.5.11.3].

**Label form.**
- **Verdict:** true alarm, false alarm or uncertain.
- **Class:** from the MTR-approved list.
- **Arc segments and tags.**
- **Buttons:** **Accept suggestion** (one click when the ML is right), **Save**, **Save & next**.

**Also on the page:**
- Follow-up status, closed here by Maintenance Engineers with a note.
- Label history and comments.
- Keyboard shortcuts for play, frame step, verdict, class and save.

### 5.3 Backend behaviour

```mermaid
stateDiagram-v2
    direction LR
    [*] --> Unverified
    Unverified --> InReview: Operator opens (locked)
    InReview --> Unverified: released
    InReview --> Verified: save
    Verified --> FollowUp: true alarm
    FollowUp --> Closed: Maintenance Engineer closes with note
    Verified --> [*]: false alarm
    Closed --> [*]
```

- **One save, one transaction.** Verdict, class, arc segments, tags and audit entry are recorded together.
- **Accept or correct.** Both outcomes are recorded and feed the accuracy figures and retraining [PS §3.3.19.4].
- **Only people set verdicts.** An ML suggestion never changes a human label.
- **Review lock.** An alarm being reviewed is locked to one user. Others can view it and see who holds it.
- **History.** Labels are never overwritten. Each new label is added, so the full history stays available [PS §5.4.1.2].
- **Label Studio.** Labels made by the ML team in Label Studio are imported as drafts and never replace verified labels.
- **Follow-up.** A true alarm opens a follow-up task for the Maintenance Engineers assigned to that line.

---

## 6. Dashboard and analytics

> **PS:** reports, charts and statistics with filtering and sorting [§4.2.1.2.1; §4.3.2.4.1]; statistical inference of false-alarm probability, method approved by the Engineer [§4.2.1.2.2; §4.3.2.4.2]; label effort on a separate page [§4.2.1.2.3]; predicted vs ground truth [§4.2.1.2.4]; accuracy and retraining [§4.2.1.2.5–6]; performance trend [§4.2.1.2.7]; operator activity [§4.2.1.2.8]; export [§4.2.1.2.9]; before and after site adjustment [§4.2.1.2.10]; alarm summary and trend [§4.5.1]; model performance [§4.2.2]; modelling reports [§4.5.10.7]; charts within 5 seconds; no impact on Data Studio [§5.3.2]. PS Appendix C, Figure 3.

### 6.1 Dashboard pages (screens)

**On every page:**
- The same filter bar: date range, line, track, section, location, visible light or infrared, model version.
- Every chart exports as PNG or CSV, or can be added to a PDF report [PS §4.2.1.2.9].
- Clicking a value opens the matching alarms in the queue.
- Each chart has a short note explaining what it measures.

| Page | Shows | PS |
| ---- | ----- | -- |
| **Overview** | Key figures: alarms, share verified, true and false alarms, open follow-ups, unverified backlog. Alarm trend, top locations, model status. | §4.5.1 |
| **Alarms** | Trend by day, week or month; location hotspots; section and track breakdown. **False-alarm probability** by line, location and fault type, with the number of likely false alarms awaiting review. | §4.2.1.2.1–2 |
| **Model accuracy** | Accuracy on verified alarms with fault counts. Predicted vs verified, weekly and monthly (confusion table). Trend of verified ground truth. Retraining indicator. | §4.2.1.2.4–7; §4.2.2 |
| **Label effort** | Labelling per user, by day or month, fault section, main line, and up/down/all track. | §4.2.1.2.3 |
| **Operator activity** | Labelling frequency per operator; share of suggestions accepted and corrected. | §4.2.1.2.8 |
| **Site adjustment** | Alarms before and after a chosen maintenance date and location, with the change and its confidence range. | §4.2.1.2.10 |
| **System health** | Per day and line: alarms collected, clips against the 800 minimum, scoring finished against noon. Data quality, drift and job health reports from the ML service. | §4.5.9; §4.5.10.7 |

### 6.2 Backend behaviour (dashboard and analytics module)

- **Pre-computed figures.** Charts read summary tables, never raw alarms, so every chart is ready within 5 seconds [PS §5.3.2]. The tables refresh after each OPMS run and whenever labels change.
- **False-alarm probability.** For each line, location and fault type, the backend estimates the chance an alarm is false from verified history, with a confidence range. Small groups are flagged as low evidence. The method is submitted for Engineer approval [PS §4.3.2.4.2].
- **Retraining indicator.** It warns when accuracy on verified alarms falls, or a class drops below the F1 target [PS §4.2.1.2.5–6].
- **PDF reports** are produced by printing the same chart the user sees, so exports always match the screen.
- **No effect on Data Studio.** The module uses only OACS data and OACS servers [PS §5.3.2].

---

## 7. Machine learning

> **PS:** new training with input data configuration [§4.2.1.4.1]; training results with ID, storage, creation time, duration, status and deployment status [§4.2.1.4.2.2]; deploy the selected model [§4.2.1.4.2.3]; F1 curve and confusion matrix [§4.2.1.4.2.4]; one-click inference on selected alarms [§4.2.1.4.3]; inference results with ID, creation time, duration, status, alarm records and output [§4.2.1.4.4]; ML pipeline interfacing with the API [§3.2.1.d]; continuous training from verified records [§5.4.1.4]; external stakeholder endpoint with results in the MMI [§4.5.11]. PS Appendix C, Figures 4a–5d.

### 7.1 Machine learning screens

| Screen | What the user does | PS figure |
| ------ | ------------------ | --------- |
| New training | Choose a dataset of verified labels (visible light or infrared, lines, classes, include bulk labels or not), the model type and its settings; start. | 4a |
| Training results | List of training jobs with every PS field, filtered and sorted. Detail page with F1 curve, confusion matrix and per-class scores against the F1 target. | 4b, 4c |
| Models and deployment | Model versions with approval status and scores; request deployment. The ML service decides, and the MMI shows its reason if it refuses. | — |
| New inference | Select alarms in the queue and run inference with one click. Progress and results appear without leaving the page. | 5a–5c |
| Inference results | List of inference jobs with every PS field; detail page with scored alarms and output summary. | 5d |
| Retraining | View and change the retraining schedule; start retraining from newly verified labels [PS §3.3.19.5.3]. | — |

### 7.2 Backend integration with the ML service

| Backend owns | ML service owns |
| ------------ | --------------- |
| Alarms, labels, verdicts, users | Training, scoring and monitoring jobs |
| Stored ML suggestions | Model versions and deployment approval |
| Training datasets | Clip pre-processing |

- **Training.**
  - The backend builds a dataset from **human-verified** labels, fixed once created so training can be repeated exactly [PS §4.5.3.4].
  - It then asks the ML service to train.
  - Deployment requests pass through to the ML service, which decides.
- **Scoring.**
  - The backend requests daily batch scoring when each operating day is ready, and on-demand scoring when a user selects alarms.
  - Results are stored as suggestions on each alarm.
- **Job status.** The ML service notifies the backend when a job finishes. The backend also checks unfinished jobs regularly, so nothing gets stuck.
- **Monitoring.** Data quality, drift and job health reports from the ML service appear on the System health page [PS §4.5.10.7].
- **Retraining.** The ML service collects newly verified labels from the backend on its retraining schedule [PS §5.4.1.4].
- **Equipment mapping.** When a new equipment mapping table is activated, the backend tells the ML service, so equipment naming uses the same version [PS §5.5.5].
- **External endpoint.** An external stakeholder reads alarm data through the API and returns its results, which appear in the MMI beside the OACS result [PS §4.5.11].

---

## 8. Notifications

> **PS:** pop-up message in the MMI and email [§3.3.19.5.4]; follow-up of true alarms; monthly reminder for unverified alarms; increased alarm count at a location; user-defined alarm logic; thresholds configurable in the MMI; location in the alarm details [§3.3.19.5.5]; notification with a data-flow chart [§4.5.2].

### 8.1 Built-in notifications (proposal)

| Notification | Trigger | Received by | PS |
| ------------ | ------- | ----------- | -- |
| True alarm to follow up | An Operator verifies a true alarm | Maintenance Engineers assigned to the line | §3.3.19.5.5.1 |
| Monthly reminder | First day of each month: alarms still unverified | Operators and Maintenance Engineers assigned to the line | §3.3.19.5.5.2 |
| Rising count at a location | A location's count is unusually high against its own recent level | Maintenance Engineers assigned to the line | §3.3.19.5.5.3 |
| Daily data or scoring late | The day's data or results are not ready in time | Data / ML Engineers and Administrators | supports §4.5.9 |
| Retraining advised; model monitoring problem | Indicator turns red, or the ML service reports a problem | Data / ML Engineers | supports §3.3.19.5.3; §4.5.10 |
| Job finished | An import, export or ML job completes | The user who started it | — |

### 8.2 Screens

- **Pop-ups and list.** New notifications appear live as pop-ups and stay in a notification list with read and unread status [PS §3.3.19.5.4.1].
- **Rules.**
  - Built-in and user rules, each showing scope, condition, recipients and an on/off switch.
  - Maintenance Engineers and Administrators create and edit rules.
  - Recipients can be roles, lines or named users.
- **Creating a rule** [PS §3.3.19.5.5.4–5]:
  - **From a template (default).** Templates include MTR's examples, "alarm count rises N days in a row" and "alarms exceed X times the usual level". The user picks the location and edits the numbers.
  - **Advanced.** A step-by-step form: where, what to measure, over what period, the condition, and who receives it.
  - **Preview.** Either way, the rule can be tested against past data before saving.
- **Thresholds** are edited in the rule, or in Admin → Parameters for system-wide values [PS §3.3.19.5.5.5].
- **Email preferences.** Each user chooses which categories reach them by email.

### 8.3 Backend behaviour

- **Delivery.** Pop-ups are pushed live to the MMI. Emails go through MTR's mail relay [Input 7].
- **Location.** Every alarm notification includes line, track, section, distance and equipment name [PS §3.3.19.5.5.6].
- **Data-flow chart** (*proposal*). A one-page PDF attached to the notification. It shows the alarm's path from OPMS alarm to stored clip, ML result and human verdict, with the location trend [PS §4.5.2.3].

---

## 9. Admin, data and configuration

> **PS:** create, modify and delete users and roles [§4.2.1.3.1–2]; import and export alarm records, labelled records and images [§4.2.1.3.3]; import and export in common file formats [§4.3.2.3.1; §5.2.3]; system configuration [§4.3.2.5.1]; parameters for global variables, layout and colour [§4.3.2.5.2]; logs kept 180 days with self-housekeeping; configuration documented [§5.3.3]; activity log [§4.1.7]. PS Appendix C, Figures 1a–1e.

### 9.1 Admin screens

| Screen | What it does | PS figure |
| ------ | ------------ | --------- |
| Users | List, create, edit, disable and delete users; reset passwords; assign roles and lines | 1a, 1b |
| Roles | Create, edit and delete roles with a permission grid; default roles can be copied but not deleted | 1c |
| Data | Export alarm records, labels or media with filters and a format; import from templates with a validation preview and error report; track each job | 1d, 1e |
| Reference data | Sections and locations; upload, check and activate the equipment mapping table [PS §5.5.5]; maintenance dates for the Site adjustment page | — |
| Parameters | Time-outs, thresholds, schedule times, layout and colours, with validation | — |
| Audit log | Search the activity log; see before-and-after values for each change | — |
| System | Read-only system settings and OPMS connection status; register systems that use the API (Data Studio, external stakeholders) | — |

### 9.2 Backend behaviour

- **Import and export (data import and export module):**
  - **Export:** alarm records, labelled records, ML-labelled records, video and images, charts and reports.
  - **Import:** alarm records, labels, media, the equipment mapping table and maintenance dates, each from a template.
  - **Formats:** CSV, Excel, JSON Lines, ZIP for media, PNG and PDF for charts.
  - Each import file is validated row by row, with an error report. An import **never overwrites a label a person has verified**.
  - Jobs run in the background, and the user is notified when a file is ready.
- **Configuration (configuration management module):**
  - **System configuration** (database, proxy, routes, connections) is version-controlled per environment, visible read-only with secrets hidden, and changed only through a controlled release.
  - **Parameters** are validated and audited.
  - **The equipment mapping table** is versioned, with one active per line [Input 5].
- **Logs.** Logs are kept for **180 days**, and a daily job deletes older entries [PS §5.3.3].
- **Documentation.** A configuration reference is generated with each release and included in the O&M manual [PS §5.3.3].

---

## 10. OPMS data collection

> **PS:** an automatic script to export the data and video files from the data source [§4.3.2.3.2]; connection to the MTR cloud data lake in AWS S3 [§4.3.2.3.3]; daily ingestion of full traffic-hour data with a data cut-off no earlier than 1 AM next day and no less than 800 five-second HD clips [§4.5.9.1]; results no later than noon next day [§4.5.9.2]; processed results and videos into the MTR data warehouse [§3.3.17].

- **Source.** The OPMS vendor's (NANNAR) openAPI. It provides:
  - an access key from an OPMS account
  - alarm records per line, train and date range (at most 7 days per request)
  - video and image downloads per alarm

  TML is line `tml2`, train `T27`; TCL is line `tcl2`, train `T16`.
- **Daily run.** Each alarm belongs to an **operating day** that ends at the data cut-off, no earlier than 1 AM. Collection for the day starts at the cut-off [Input 2]. When the day is complete, the backend asks the ML service to start daily scoring, so results are ready by noon [PS §4.5.9.2].
- **What is stored.**
  - Each OPMS record becomes an OACS alarm: time, line, train, track, fault section, distance from last station, fault type, fault value, grade.
  - The original record is also kept, so alarms can be rebuilt if the mapping is corrected.
  - Video and images go to object storage with a checksum [Input 3].
- **Checks.**
  - After each run, the alarm count is reconciled with OPMS, and the clip count is compared with the 800 minimum.
  - Each OPMS error type has a defined response: retry, renew the key, or stop and alert.
- **History.** Past OPMS data is loaded in 7-day windows before go-live.
- **Data lake and warehouse.** Video, images and OPMS records are stored in S3, which on AWS is the Data Studio data lake [PS §4.3.2.3.3]. Each day after noon, processed results (alarm details, ML result, human verdict) and their videos are delivered to the MTR data warehouse, in the format set by PS Appendix G [PS §3.3.17] [Input 1].
- **Security.** The OPMS openAPI (v1.5) is specified over HTTP, with credentials passed as URL parameters (risk R1).
  - The preferred fix is HTTPS from the vendor, raised through MTR.
  - Otherwise the connector runs on an isolated host and forwards data over TLS.
  - Credentials are never written to logs [PS §5.6.2] [Input 4].
- **No impact on OPMS.** The connector only reads from OPMS. Tests never use live OPMS [PS §4.1.3; §7.1.6].

---

## 11. Web server, API and database

### 11.1 Web server

> **PS:** secure client communication [§4.3.1]; TLS between networks [§5.6.2]; access from the MTR corporate network [§5.6.1]; firewall with configurable allow, block and count rules [§5.7.2–5.7.4]; backend in a private subnet [§5.7.1]; secure link to the database [§4.3.2.1].

- **Encryption.** HTTPS only, using the SSL certificate and DNS hostname the Employer provides [PS §3.2.3]. The application server reaches the database over TLS, and each part of the system has its own database account with only the rights it needs.
- **Firewall.** It filters on IP address, HTTP headers, body and URL, and blocks SQL injection and cross-site scripting [PS §5.7.4]. Rules are configuration, so they change without a release.
- **Network.** Only the firewall and web server are reachable. Everything else is in the private subnet. The design follows MTR's network security standard (PS Appendix F) [Input 1].
- **Video and images.** The backend checks permission, then gives the browser a short-lived link to the file.

### 11.2 API module

> **PS:** API for external interfaces to retrieve processed data [§1.5(b)]; predefined field combinations [§4.3.2.7]; GET, POST, PUT, PATCH, DELETE to multiple interfaces at once [§4.3.2.8]; frequent calls prohibited [§4.3.2.9]; success and failure handling, credentials per call, re-authentication, maximum and idle session time-outs [§5.3.4].

- **Style.** REST over HTTPS with JSON, versioned. FastAPI generates the full API description (OpenAPI) with every release, and the MMI's client is generated from it.
- **Field combinations.** Each record type offers a small set of named views (for example summary, detail and export), listed in a data dictionary the Engineer approves [PS §4.3.2.7].
- **Simultaneous use.**
  - All five methods are supported.
  - If two users change the same record at once, the second change is refused rather than silently overwriting the first.
  - A job sent twice by accident runs once [PS §4.3.2.8].
- **Sessions.** Every call is authenticated. Sessions end at a maximum run time and after inactivity; the PS examples are 60 and 30 minutes [PS §5.3.4].
- **Errors.** Standard HTTP status codes, plus one error format with a code, message and reference number [PS §5.3.4].
- **Rate limiting.** Each user and system has a request quota, and the firewall adds a second limit by IP address [PS §4.3.2.9].
- **External access.** Data Studio and external stakeholders get read-only access to the approved views [PS §1.5(b)].

### 11.3 Database server

> **PS:** storage, update and backup [§4.3.3]; expansion capability [§5.3.1].

- **Contents:**
  - users and roles
  - lines and reference data
  - alarms and media references
  - labels and history
  - ML suggestions
  - summary tables
  - notification rules
  - configuration
  - audit trail

  Video and images live in object storage; the database holds only their location and checksum.
- **Time and size.** Times are stored in UTC and shown in Hong Kong Time. Large tables are split by month to keep date searches fast.
- **Backup.** Continuous backup with point-in-time restore, regular full backups, and quarterly restore tests.
- **Expansion.** Application servers hold no data, so more can be added. The database can move to a larger server or gain a read-only copy for reporting. The scope of expansion is proposed in the Design Approval Request [PS §5.3.1].
- **Capacity.** Storage is sized from alarms per day, file sizes and retention period, once MTR provides them [Input 8].

---

## 12. Hosting, releases and migrations

> **PS:** AWS account in the MTR Data Studio Landing Zone [§3.1.10]; cloud fees until end of the Defects Liability Period [§3.1.11]; migration to the Data Studio platform before completion [§3.1.12]; cloud-agnostic, container-based, no vendor-specific dependencies [§5.8.1–5.8.4]; on-premises migration on confirmation [§5.8.5]; work in Non-Traffic Hours without affecting existing systems [§4.1.3]; release notes within 7 days [§13].

### 12.1 Hosting

- **Containers.** Every component, including the web server that serves the MMI, runs as a container. The same software runs on AWS and on premises [PS §5.8.4].
- **No lock-in.** Application code uses no AWS-specific service other than the S3 storage interface, which on-premises storage also provides. AWS-specific items live only in the infrastructure settings [PS §5.8.3].
- **Environments:**
  - development, test and staging
  - production on MTR Data Studio's AWS platform, as set out in PS §3.1.10–3.1.12
  - the on-premises server, supported by the same release when the Engineer calls for it [PS §5.8.5] [Input 9]

### 12.2 Releases

- Every change is tested, scanned and signed automatically.
- Releases go out in Non-Traffic Hours with release notes within 7 days [PS §4.1.3; §13].
- **The backend is released first.** The MMI uses new backend features only once they are live.
- Open browsers are asked to reload when a new MMI version is out, and unsaved label edits are kept.
- Saved views and preferences carry a version and are converted automatically when their format changes.
- Class names and colours come from the backend, so an MTR-approved class change needs no MMI release.

### 12.3 Database migrations

- Every structural change is an Alembic migration kept with the code.
- **Add first, remove later.** New structures are added in one release and old ones removed in a later one. Old and new versions can run side by side, and a release can be rolled back.
- **No long locks.** Large changes avoid long table locks and run in small batches.
- **Order.** Migrations run as a one-off step before each release, in Non-Traffic Hours, after a database snapshot [PS §4.1.3].
- **Automated checks:** build from empty; step back and forward; code and database match; run against a copy of production.
- **Reference data.** Roles, permissions, the class list, lines and default settings are applied by the same step.
  - An MTR-approved class change maps old classes to new ones and keeps the label history.
  - Default settings never overwrite values an administrator has changed.

### 12.4 Environment moves and data loads

- **Moves.** The system moves to the MTR Data Studio AWS platform before completion [PS §3.1.12], and to the on-premises server when the Engineer confirms [PS §5.8.5].
- **Procedure:**
  1. Install the same release in the target.
  2. Copy the database and files continuously.
  3. Freeze the source in Non-Traffic Hours.
  4. Switch over and verify counts and checksums.
  5. Keep the source available for rollback.
- **Data loads.** Before go-live: OPMS history and Label Studio labels. If Option 3 is exercised: data from the East Rail Line OACS.

---

## 13. Daily timeline

```mermaid
flowchart LR
    c["<b>Cut-off</b><br/>(no earlier than 1 AM)<br/>Collect OPMS alarms,<br/>video, images"] --> e["<b>Collection done</b><br/>Start ML scoring"]
    e --> n["<b>By noon</b><br/>Results in the MMI"]
    n --> w["<b>After noon</b><br/>Deliver to MTR<br/>data warehouse"]
```

| When | What | PS |
| ---- | ---- | -- |
| Operating-day cut-off (no earlier than 1 AM) | Collect the day's OPMS alarms, video and images | §4.5.9.1 |
| When collection completes | Start daily ML scoring | §4.5.9.2 |
| By noon | Results available in the MMI | §4.5.9.2 |
| After noon | Deliver results to the MTR data warehouse | §3.3.17 |
| Daily | Delete logs older than 180 days | §5.3.3 |
| First of each month | Unverified-alarm reminder | §3.3.19.5.5.2 |
| Continuously | Refresh summary tables; evaluate notification rules | §5.3.2; §3.3.19.5.5 |

If data or results are late, an alert goes to the Data / ML Engineers and Administrators.

---

## 14. Performance, browsers and accessibility

> **PS:** responses within 5 seconds [§5.1.2]; login within 5 seconds; Chrome, Firefox and Edge; no degradation with multiple users [§5.2.1]; charts within 5 seconds of a click [§5.3.2].

- **Speed:**
  - MMI modules load on demand.
  - Tables page and filter on the server.
  - Charts read pre-computed figures.
  - The next alarm's video loads in advance during review.

  Automated tests measure login and chart times on every release.
- **Load.** A load test on staging, using user and alarm volumes from MTR, shows that performance holds under concurrent use [PS §5.2.1] [Input 8].
- **Browsers.** Current versions of Google Chrome, Mozilla Firefox and Microsoft Edge [PS §5.2.1]. Layouts are checked on the displays of the Operation and Maintenance Notebooks the Employer provides [PS §6.1–6.2] [Input 11].
- **Accessibility** (*proposal*). Full keyboard access, readable contrast, and information never conveyed by colour alone.
- **Security in the browser.** No passwords or tokens in the browser's permanent storage. Text from users and OPMS is shown as plain text only.

---

## 15. Operation and maintenance

> **PS:** 99% or more [§5.1.1]; security patches without degradation [§4.1.4]; report crashes within 120 minutes and fix within 24 hours [§9.2.2–9.2.3]; maximum availability in Traffic Hours and easy maintenance [§11.3].

- **Monitoring.** Response times, errors, job backlogs, daily data counts, scoring completion, database and storage health. Alerts go to the Kodifly support team so faults are reported within 120 minutes [PS §9.2.2].
- **99% target.** PS §5.1.1 sets the target; how it is measured is proposed here. *Proposal:* availability during Traffic Hours, share of responses within 5 seconds, and share of days with results by noon, each measured monthly.
- **Patching.** Operating-system and library patches are tested in full before release [PS §4.1.4].
- **Recovery.** Documented recovery procedures use the backups in section 11.3, within the 24-hour fix commitment [PS §9.2.3].

---

## 16. Testing and commissioning

> **PS:** T&C plan approved before testing; tests must not affect OPMS [§7.1]; UAT witnessed by the Engineer, plan 4 weeks before, report within 2 weeks [§7.2].

- **Backend tests:**
  - individual functions
  - every API function against every role
  - migrations
  - the ML service and OPMS interfaces
  - failure scenarios (OPMS or ML service down)
- **MMI tests:** browser tests in Chrome, Firefox and Edge for each role's main tasks:
  - login and automatic logout
  - review and labelling
  - follow-up notifications
  - dashboard filters and exports
  - training, deployment request and inference
  - rule creation
  - user and role management
  - import and export

  Accessibility and speed checks run on every release.
- **Security tests:** OWASP verification checklist, component scanning, and a penetration test before go-live.
- **Load test:** see section 14.
- **UAT:** each test script traces to a PS clause in Appendix A.

---

## Appendix A. Compliance matrix

| PS clause | Section |
| --------- | ------- |
| 1.5(a), 3.2.1.a–b Web MMI and backend | 2, 4–11 |
| 1.5(b) External API | 2.9, 11.2 |
| 3.1.10–3.1.12 AWS Landing Zone and migration | 12 |
| 3.1.13 Appendices F and G | 10, 11.1 |
| 3.2.3 Hostname, SSL certificate, Tableau licences | 11.1, Appendix D |
| 3.3.17 Data warehouse | 10 |
| 3.3.19.3.1 Arc types and duration | 5.2 |
| 3.3.19.4 Acknowledge and confirm labels | 5 |
| 3.3.19.5.4–5 Notifications | 8 |
| 3.4 Options (additional lines) | 2.4, 12.4 |
| 4.1.3, 7.1.6 No impact on existing systems | 10, 12 |
| 4.1.4 Security patches | 15 |
| 4.1.5 Proposed interface for approval | 1.4 |
| 4.1.7 Activity log | 4.2, 9.1 |
| 4.1.8 Sub-systems, modular design | 2.2, 2.5 |
| 4.2.1.1 Verification | 5 |
| 4.2.1.2 Dashboard | 6 |
| 4.2.1.3 Admin, users, roles, data | 3, 9 |
| 4.2.1.4 Machine learning module | 7 |
| 4.2.2 Model performance | 6, 7 |
| 4.2.3 PS Appendix C | 1.4, 5–9 |
| 4.3.1, 4.3.2.1 Secure communication | 11.1 |
| 4.3.2.2 Security module | 4.2 |
| 4.3.2.3 Data import and export | 9.2, 10 |
| 4.3.2.4 Dashboard and analytics | 6.2 |
| 4.3.2.5 Configuration and parameters | 9 |
| 4.3.2.6–4.3.2.9 API module | 11.2 |
| 4.3.3 Database | 11.3 |
| 4.5.1 Alarm summary | 6 |
| 4.5.2 Workflow notification | 8 |
| 4.5.9 Daily ingestion and inference | 2.7, 10, 13 |
| 4.5.10.7 Modelling reports | 6, 7.2 |
| 4.5.11 External endpoint | 5.2, 7.2 |
| 5.1.1 99% or more | 2.11, 15 |
| 5.1.2, 5.3.2 5-second responses | 6.2, 14 |
| 5.1.3 Supported software only | 2.3 |
| 5.2.1–5.2.3 Login, time-out, roles, browsers, export | 3, 4, 9, 14 |
| 5.3.1 Expansion | 2.11, 11.3 |
| 5.3.3 180-day logs; documented configuration | 9.2 |
| 5.3.4 API sessions and error handling | 11.2 |
| 5.6–5.7 Network and firewall | 2.10, 11.1 |
| 5.8 Cloud-agnostic, on premises | 2.6, 12 |
| 7 Testing and commissioning | 16 |
| 9.2 Maintenance during the DLP | 15 |
| 12.1 Programme of work | Appendix C |
| 13 Submissions: prototype, release notes | 1.4, 12.2 |

---

## Appendix B. Screens and access by role (proposal)

✓ = full use · V = view only · blank = no access

| Module | Screen | Operator | Maintenance Engineer | Data / ML Engineer | Administrator | Viewer |
| ------ | ------ | :-: | :-: | :-: | :-: | :-: |
| Verification | Alarm queue, Alarm review | ✓ | ✓ | ✓ | ✓ | V |
| Verification | Bulk false-alarm verdict | | ✓ | ✓ | ✓ | |
| Verification | Close true-alarm follow-up | | ✓ | | ✓ | |
| Dashboard | Overview, Alarms, Model accuracy, Label effort, Site adjustment, System health | V | V | V | V | V |
| Dashboard | Operator activity | own figures | V | V | V | |
| Dashboard | Export charts and reports | ✓ | ✓ | ✓ | ✓ | ✓ |
| Machine learning | New training, Training results, Models and deployment, New inference, Inference results, Retraining | | V | ✓ | ✓ | |
| Notifications | Notification list | ✓ | ✓ | ✓ | ✓ | ✓ |
| Notifications | Rules | | ✓ | V | ✓ | |
| Admin | Data: export | | ✓ | ✓ | ✓ | |
| Admin | Data: import | | | ✓ | ✓ | |
| Admin | Reference data | | ✓ | | ✓ | |
| Admin | Users, Roles, Parameters, Audit log, System | | | | ✓ | |
| Account | Own profile, password, email preferences | ✓ | ✓ | ✓ | ✓ | ✓ |

---

## Appendix C. Risks and mitigations

| # | Risk | Impact | Mitigation |
| - | ---- | ------ | ---------- |
| R1 | The OPMS openAPI (v1.5) is specified over HTTP, with credentials passed as URL parameters | Credentials could be exposed; conflicts with PS §5.6.2 | Request HTTPS through MTR. Meanwhile, run the connector on an isolated host, forward over TLS, keep credentials out of logs. Recorded in the security design [PS §3.3.6]. |
| R2 | Late access to OPMS data and an OPMS account | Tuen Ma Line integration is due 10 weeks from commencement [PS §12.1] | Request access at kick-off. Build against the published API with a simulator until real data arrives. |
| R3 | OPMS download format not yet seen | Media handling and the review screen cannot be finalised | File handling is configuration, finalised when samples arrive [Input 3]. Unrecognised files are kept, never lost. |
| R4 | Fewer than 800 alarms on a quiet day | The daily minimum [PS §4.5.9.1] cannot be shown that day | Report the actual count against the minimum daily; agree the acceptance treatment with the Engineer. |
| R5 | On-premises server specification unknown [PS Appendix I] | Standby database and capacity on premises may be limited | Single-node deployment supported; capacity checked against the specification before migration [Input 9]. |
| R6 | MTR standards in PS Appendices F and G not yet received | Network and data-warehouse interfaces may need adjustment | Design follows the PS clauses now; compliance review on receipt [Input 1]. |

---

## Appendix D. Open decisions

| # | Decision | Recommendation | To be agreed with |
| - | -------- | -------------- | ----------------- |
| 1 | Ownership of daily OPMS collection: backend or ML service | Backend, which holds the master alarm records; the ML service is notified when each day is ready | Kodifly; Engineer to note |
| 2 | Interpretation of the 1 AM data cut-off [PS §4.5.9.1] | Collection starts at the cut-off; results by noon [PS §4.5.9.2] | Engineer |
| 3 | Production hosting | MTR Data Studio's AWS platform, as set out in PS §3.1.10–3.1.12; on-premises ready [PS §5.8.5] | MTR |
| 4 | Roles and access rights [PS §5.2.1] | Five roles in section 3 and Appendix B | Engineer |
| 5 | F1 target shown on dashboards: 0.80 [PS §3.3.19.5.1.2] or 0.95 [PS §5.5.6] | 0.80 as the per-class gate; 0.95 as the Model Verification Record target | MTR |
| 6 | Tableau (licences offered by the Employer [PS §3.2.3]) | Built-in dashboard; Tableau optional | MTR |
| 7 | Content of the data-flow chart [PS §4.5.2.3] | One-page PDF (section 8.3) | Engineer |
| 8 | Single sign-on | Local accounts now; ready to connect to MTR single sign-on | MTR |
| 9 | Interface language | English, ready for Traditional Chinese | MTR |
| 10 | Final screen layout | Clickable prototype for Engineer approval [PS §13] | Engineer |

---

## Appendix E. Inputs required from MTR and the OPMS vendor

| # | Input | From | Needed for |
| - | ----- | ---- | ---------- |
| 1 | PS Appendices F and G (network security standard; Data Studio interface guide) | MTR | Security design; data-warehouse delivery |
| 2 | Operating-day cut-off time per line | Engineer | Daily OPMS collection |
| 3 | OPMS download format, sample alarms with video and images, field formats and units | OPMS vendor via MTR | OPMS collection; review screen |
| 4 | Network route to OPMS; OACS account; HTTPS | MTR, OPMS vendor | OPMS collection |
| 5 | Equipment mapping table format and first version | MTR | Equipment naming [PS §5.5.5] |
| 6 | Which MTR staff cover each line | MTR | Follow-up and notification recipients |
| 7 | Email relay details | MTR | Email notifications |
| 8 | Alarms per day, concurrent users, data retention period | MTR | Capacity and load testing |
| 9 | AWS Landing Zone details; PS Appendix I server specification | MTR Data Studio | Hosting |
| 10 | MTR user groups | MTR, Engineer | Approval of proposed roles [PS §5.2.1] |
| 11 | PCs and screens MTR users will use | MTR | Performance and layout testing |

---

## Appendix F. Glossary

| Term | Meaning |
| ---- | ------- |
| Arc segment | The start and end time of an electric arc on a video clip. |
| Contractor | Kodifly. |
| DLP | Defects Liability Period: 2 years after acceptance. |
| Employer | MTR Corporation Limited. |
| Engineer | MTR's representative who reviews and approves the work: a Data Studio Data Engineer or Data Analyst [PS §2.1]. |
| F1 score | A standard measure of classification accuracy, combining precision and recall. |
| Inference | Running the ML model on alarms to get its suggested class. |
| MMI | Man Machine Interface: the OACS web application. |
| Non-Traffic Hours | When trains are not running; used for installation and releases [PS §2.1]. |
| OACS | Overhead Line Alarm Classification System: the system being delivered. |
| OPMS | Overhead Line Pantograph Monitoring System: the existing on-board system that raises the alarms. |
| Operating day | The day of train service; it ends at the data cut-off, no earlier than 1 AM. |
| PS | Particular Specification: the contract's technical requirements. |
| UAT | User Acceptance Test, witnessed by the Engineer. |

---

## Appendix G. Key architecture decisions

| # | Decision | Why | Alternatives considered |
| - | -------- | --- | ----------------------- |
| 1 | **One modular backend application** rather than separate microservices | Simpler to run, patch and migrate, especially on a single on-premises server; modules still map to the PS sub-systems and can be split later [PS §4.1.8] | Microservices: more moving parts and operational cost for no benefit at this scale |
| 2 | **Python and FastAPI** for the backend | Same language as the ML service; typed requests; generates the API description automatically; efficient with many simultaneous calls | Node.js: a second language beside the ML service |
| 3 | **PostgreSQL** as the single database, also holding the job queue | Reliable transactions for labels and audit; one fewer component to run and patch | A separate message broker: added only if load testing shows a need |
| 4 | **S3 interface** for video and images | The same code works with AWS S3, the Data Studio data lake, and on-premises storage [PS §4.3.2.3.3; §5.8] | Files in the database: poor performance and backup size |
| 5 | **Containers** | Identical runtime on AWS and on premises, as the PS requires; automatic restart and scaling [PS §5.8.2; §5.8.4] | Software installed directly on servers: harder to move between environments |
| 6 | **The MMI talks only to the backend** | Every action is permission-checked and audited in one place; the ML service and OPMS stay hidden from browsers | The MMI calling the ML service directly: split security and audit |
| 7 | **Pre-computed dashboard figures** | Guarantees the 5-second chart requirement as data grows [PS §5.3.2] | Querying raw alarms on each click: slows as data grows |
| 8 | **React with MUI X** for the MMI | Commercial support satisfies PS §5.1.3; mature data grid and charts for a data-heavy interface | Ant Design: no commercial support route |
| 9 | **Labels never overwritten** | Full history for MLOps tracking [PS §5.4.1.2]; a person's verdict is never lost | Updating labels in place: history lost |
