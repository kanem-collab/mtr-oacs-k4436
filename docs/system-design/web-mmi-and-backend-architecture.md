# OACS Web MMI and Main Backend — System Architecture

**Overhead Line Alarm Classification System (OACS) for Tuen Ma Line and Tung Chung Line**
MTR Contract Q115388 · Particular Specification Issue 2 Rev. 1

| Document | |
| -------- | - |
| Version | 1.0 |
| Date | 23 December 2026 |
| Reviewers | Henry Wong, Leo Yu |
| Companion document | *OACS Machine Learning — System Architecture* (the "ML document") |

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
  - makes results available to Data Studio and external stakeholders

**Design in brief**
- **Web MMI:** a single-page application that runs in the browser. It talks only to the backend. The dashboards are built into it.
- **Backend:** one modular application with a relational database, a job queue for background work and file storage, all running in containers on the server. Its modules map one-to-one to the sub-systems named in the Particular Specification (PS).
- **Daily results:** ready no later than noon the next day [PS §4.5.9].
- **Availability:** 99% or more [PS §5.1.1].

---

## 1. Introduction

### 1.1 Purpose and scope

This document gives an overview of the Web MMI and the main backend of OACS. For each part it shows what the Particular Specification (PS) requires and how the design meets it. It covers:
- the four MMI modules (Verification, Dashboard, Machine learning and Admin) and the notification screens [PS §4.2.1]
- the backend sub-systems [PS §4.1.8]:
  - the web server
  - the application server, with its security, data import and export, dashboard and analytics, configuration management and integration modules
  - the database server
- integration with the ML service, hosting, migrations, operation and testing

### 1.2 Conventions

- *Reference* under a heading lists the Particular Specification (PS) clauses that section answers. [Appendix A](#appendix-a-compliance-matrix) gives the full list.
- *Proposal* marks a design choice Kodifly submits to MTR's Engineer for approval, as the PS asks. For example, PS §4.1.5 asks Kodifly to propose the functions, user interface and graphical output.
- Risks, open decisions and the information still needed from MTR are listed in the separate *Open Items* document.

### 1.3 Prototype

PS Appendix C shows example screens "solely for visualizing the functionality". A clickable prototype of every screen in [Appendix B](#appendix-b-screens-and-access-by-role-proposal), running on sample data, is submitted for the Engineer's approval [PS §13]. The Engineer approves the real interaction, not static pictures.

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
    oacs -- "⑤ results" --> ext
```

### 2.2 Components

| Component | Role |
| --------- | ---- |
| **Web MMI** | Browser application with the Verification, Dashboard, Machine learning and Admin modules, plus notifications. |
| **Web server** | Serves the MMI, encrypts traffic, forwards requests to the application server. |
| **Application server** | Handles every request from the MMI and from connected systems. |
| **Workers** | Run long tasks in the background: OPMS collection, imports and exports, reports, notifications. |
| **Scheduler** | Starts recurring tasks: daily collection, reminders, housekeeping. |
| **OPMS connector** | Collects alarms, video and images from OPMS. |
| **Job queue** | Holds background jobs until a worker is free. |
| **Label Studio** | Annotation tool in which reviewers correct detection boxes and classes. |
| **Database server** | Alarms, labels, users, configuration, audit trail. |
| **File storage** | Video, images, import and export files, reports. |

### 2.3 Technology

*Reference: [PS §3.3.14]*

**In use today**

| Layer | Technology | Why it fits |
| ----- | ---------- | ----------- |
| Web MMI | React and TypeScript, with Ant Design | One browser application with consistent tables, forms and charts |
| Web server | nginx | Single entry point for users and connected systems |
| Backend | Python with FastAPI | Same language as the ML service; modules match the PS sub-systems |
| Background jobs | Celery with Redis | Long tasks run outside user requests and are retried if they fail |
| Database | PostgreSQL | Reliable transactions for labels, verdicts and the audit trail |
| File storage | The server's own disk | Keeps video and images local, with access controlled by the backend |
| Annotation | Label Studio | Ready-made tool for correcting detection boxes |
| Deployment | Docker containers | The same installation runs on any suitable server |

The ML models are described in the ML document.

**Planned, not built yet** (*proposal*)

| Area | Plan |
| ---- | ---- |
| Live updates in the MMI | Pushed over WebSocket. Built in the backend; the MMI does not use it yet |
| HTTPS and mutual TLS | TLS termination at nginx and mutual TLS between services. The development setup is not encrypted |
| Web application firewall and gateway | Firewall module and request limits on nginx |
| Monitoring and alerts | Metrics, log aggregation and email alerts on the OACS server |
| ML service interface | Scoring and training as a separate service ([section 7.2](#72-backend-integration-with-the-ml-service)). The current demonstration runs the AI programs directly from the backend |
| Email | Sending through MTR's mail relay |

**Software licences.** Much of this stack is open source. PS §5.1.3 does not allow free-licence software without commercial technical support unless the Engineer approves it. The Software Bill of Materials (SBOM) lists every component and version, its licence and its support route, and components without commercial support are submitted for the Engineer's approval. Kodifly pays all licence fees until the end of the DLP.

### 2.4 Design principles

*Reference: [PS §3.4, §4.1.8, §5.8.1–5.8.4]*

- **One modular application, not many services.** The backend's modules match the PS sub-systems. This is simpler to run, patch and migrate.
- **The MMI talks only to the backend.** It never calls the ML service or OPMS directly, so every action is permission-checked and audited in one place.
- **The database is the single source of truth** for alarms and labels. A person's verdict is never overwritten by a machine.
- **Everything is auditable.** Every change records who, what and when.
- **Portable by default.** No component depends on a cloud provider's own service, so the same containers run on any suitable server.
- **Lines are data, not separate systems.** The design is modular so that further lines can be added with minimal change. Light Rail, Kwun Tong, East Rail and mast counting are priced options and are not part of this design.

### 2.5 Logical architecture

```mermaid
flowchart TB
    subgraph MMI["WEB MMI (in the browser)"]
        direction LR
        m1[Verification] ~~~ m2[Dashboard] ~~~ m3[Machine learning] ~~~ m4[Notifications] ~~~ m5[Admin]
    end
    subgraph API["REQUEST LAYER (every request passes through here)"]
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
        d1[(PostgreSQL)] ~~~ d6[(Redis job queue)] ~~~ d2[(File storage)] ~~~ d3[ML service] ~~~ d4[OPMS] ~~~ d7[Label Studio] ~~~ d5[Email]
    end
    MMI -- HTTPS / JSON --> API --> MOD --> DEP
```

| Layer | Responsibility | Key design choice |
| ----- | -------------- | ----------------- |
| **Web MMI** | Presents screens and collects user input | Holds no business rules, so every decision is made and checked in the backend |
| **Request layer** | Checks sign-in, permission and request limits, and records the audit entry | Every request takes the same path, so no module can bypass security |
| **Business modules** | Carry out the work of each PS sub-system | Each module has a clear responsibility, so a change stays within one module as far as possible |
| **Data and connected systems** | Store data and exchange it with OPMS, the ML service, Label Studio and email | Each external system sits behind its own connector, so a change on their side stays contained |

**Two ways of working.** Quick actions, such as opening an alarm or saving a label, are answered immediately. Long tasks, such as OPMS collection, scoring, training and exports, go through the job queue. Users can keep working while these run, and a task that fails is retried.

### 2.6 Deployment architecture (proposal)

*Reference: [PS §5.6.1, §5.8.2, §5.8.5]*

```mermaid
flowchart TB
    net["MTR corporate network<br/>MMI users, Data Studio, approved external systems"]
    subgraph EDGE["EDGE — the only part users and other systems can reach"]
        direction LR
        fw[Web application firewall] --> lb[nginx: web server, gateway]
    end
    subgraph APP["APPLICATION — private container network"]
        direction LR
        api[Application server] ~~~ wk[Workers] ~~~ sch[Scheduler] ~~~ con[OPMS connector] ~~~ ls[Label Studio] ~~~ ml[ML service]
    end
    subgraph DATA["DATA — private, reached from the application zone only"]
        direction LR
        pg[(PostgreSQL)] ~~~ rd[(Redis job queue)] ~~~ ob[(File storage)] ~~~ sec[Secrets]
    end
    bk[("Backup storage<br/>separate from the server")]
    net -- HTTPS --> EDGE -- mutual TLS --> APP -- TLS --> DATA
    DATA -- encrypted backup --> bk
```

- **Server.** OACS runs on the server MTR provides, to the hardware specification in PS Appendix I. The ML service needs a graphics processor (GPU); its sizing is in the ML document.
- **OPMS connector.** It runs on the OACS server and needs a network route to OPMS.
- **Moving later.** The same container images can be installed on another server without changing the application.

### 2.7 Key data flows

*Reference: [PS §1.5(b), §3.3.19, §4.2.1, §4.5.9, §4.5.11, §5.4.1]*

**a) Daily pipeline**

```mermaid
sequenceDiagram
    autonumber
    participant SCH as Scheduler
    participant CON as Backend (connector, workers)
    participant OPMS
    participant DB as Database + file storage
    participant ML as ML service
    participant MMI as Web MMI
    Note over SCH: Operating-day cut-off (no earlier than 1 AM)
    SCH->>CON: Start collection per line
    CON->>OPMS: Read the day's alarm records
    OPMS-->>CON: Alarms, video, images
    CON->>DB: Write alarms, media to file storage
    CON->>DB: Reconcile counts with OPMS, check 800-clip minimum
    CON->>ML: Request scoring (operating day, line)
    ML->>DB: Read clips from file storage
    ML-->>CON: Scoring complete
    CON->>DB: Store suggestions, refresh summary tables
    DB-->>MMI: Results visible no later than noon
    Note over DB: Data Studio can then read the results
```

[Section 13](#13-daily-timeline) gives the timing of each step.

**b) Verification**

```mermaid
sequenceDiagram
    autonumber
    actor OP as Operator
    participant MMI as Web MMI
    participant API as Backend
    participant DB as Database
    participant ST as File storage
    actor ME as Maintenance Engineer
    OP->>MMI: Next unverified
    MMI->>API: Open alarm
    API-->>MMI: Alarm, ML suggestion, short-lived media links
    MMI->>API: Request clip through its link
    API->>ST: Read clip
    API-->>MMI: Stream clip
    OP->>MMI: Accept or correct the suggestion, save
    MMI->>API: Save label
    API->>DB: One transaction: label, verdict, arc segments, audit
    alt True alarm
        API->>DB: Create follow-up
        API-->>ME: Notify the line’s Maintenance Engineers
    end
```

**c) Training and deployment**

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
    ML-->>API: Evaluation gate result, model is Pending
    actor APP as Approver
    Note over API,ML: Production also needs the Model Verification Record (F1 above 0.95)
    APP->>MMI: Approve or reject
    MMI->>API: Decision, recorded with name and time
    API->>ML: Promote approved model (blue-green)
    ML-->>API: In service, previous model kept for rollback
```

[Section 7.2](#72-backend-integration-with-the-ml-service) describes evaluation, approval and rollback.

**d) External access**

*Data coming in: the OPMS API.* OACS collects alarms through the API of MTR's Overhead Line Pantograph Monitoring System (NANNAR Hong Kong openAPI, v1.5). OACS only reads from it.

| Operation | What OACS uses it for |
| --------- | --------------------- |
| `getKey` | Signs in with the OPMS account and receives an access key |
| `query` | Lists the alarms for a line, train and date range, up to 7 days per request |
| `download` | Downloads the video and images, for one alarm or for a page of alarms, as a zip file |

If the key expires, OACS requests a new one, and calls that fail on a network error are retried. [Section 10](#10-opms-data-collection) describes the daily collection and the encrypted route.

*Data going out: Data Studio and external stakeholders*
1. Data Studio or an external stakeholder signs in to OACS as a registered connected system.
2. It reads approved views of processed data, within its request limit.
3. An external stakeholder with permission can send back its own ML results (class, confidence, bounding box). They are stored as external suggestions and shown in the MMI beside the OACS result ([section 11.2](#112-integration-module)).

**e) Correcting a detection in Label Studio** [15 December meeting]
1. In alarm review, the Operator marks a detection incorrect and sends it to Label Studio.
2. In Label Studio they move or resize the box, change the class, or remove the box if there is nothing there.
3. The backend reads the submitted correction and adds it to the alarm's label history in the database. A removed box is stored as a false positive.
4. Training uses corrections only from the database. Label Studio never feeds training directly.

### 2.8 Data model

- **Users** are given access through **roles** (each a set of permissions) and are assigned to **lines**.
- **Notification rules** produce **notifications** for users. **Datasets** group verified labels for training.
- An **audit record** is kept for every change.

| Entity | Holds |
| ------ | ----- |
| Alarm | One OPMS alarm: time, line, train, track (up / down), mainline, section, previous and next station, distance from previous station, chainage, speed, equipment, fault type and value, operating day, verification status, verdict |
| Media file | Location and checksum of each video clip and image in file storage |
| Label | A person's verdict and class. Never overwritten: each new label is added to the history |
| Arc segment | Start and end of an arc on a clip, attached to a label |
| Suggestion | An ML result: one or more classes with confidence, model version, and source (visible light, infrared, fused, or external) |
| Detection | One box in a suggestion: frame, camera, class, confidence, coordinates, and whether a person marked it correct |
| Class | Shared class list: code, name, overhead-line system, confidence threshold |
| Alarm rule | A rule and all its versions; each trigger is logged with the values that caused it |
| Model decision | Approval, rejection or rollback of a model version: who, when and why |
| Maintenance event | Date, equipment or fault section, line, track, description of the works |
| Follow-up | The follow-up task for a true alarm, with its closing note |
| Dataset | A fixed set of verified labels used for one training run |
| Audit record | Who did what, when, with before and after values |

**Where data lives** (*proposal*). The database holds all records, labels and history. File storage holds video, images, training files, exports and model files. The ML service keeps the register of model versions, and the backend keeps the approval decisions.

### 2.9 External interfaces

*Reference: [PS §1.5(b), §3.2.1.d, §3.3.17, §3.3.19, §4.2.1, §4.3.2, §4.3.3, §4.5.9, §4.5.11]*

| Interface | Direction | Protocol | Authentication | Frequency |
| --------- | --------- | -------- | -------------- | --------- |
| OPMS API (NANNAR openAPI v1.5) | OPMS → OACS | The vendor specifies HTTP; production needs an encrypted route ([section 10](#10-opms-data-collection)) | OPMS account and access key | Daily at cut-off; history load before go-live |
| ML service | Both ways | HTTPS | Mutual TLS and service credential | Daily scoring; on demand; job notifications |
| File storage | Backend and ML service ↔ a shared folder on the OACS server | File system | Folder permissions for each container; the ML service has read-only access to clips | Continuous |
| Data Studio | Data Studio reads results and videos from OACS | HTTPS through the OACS gateway, following S/CC-tel/DS/19(99) | Its own credential | On demand, once daily results are ready |
| External stakeholders | Read alarm data; send back their own ML results | HTTPS through the OACS gateway | A credential for each caller | On demand, rate-limited |
| Email relay | OACS → MTR mail | SMTP over TLS | Relay credential from MTR | On notification |
| Label Studio | Both ways | HTTPS | Service credential | When a detection is sent for correction |

### 2.10 Security architecture

*Reference: [PS §3.3.6, §4.1.4, §4.1.7, §4.3.1, §4.3.2, §5.3.4, §5.6–5.7]*

The three zones (edge, application and data) are shown in [section 2.6](#26-deployment-architecture-proposal). Users and connected systems reach only the edge, and only the application zone reaches the data.

**Controls**
- **Encryption.**
  - In transit: TLS 1.2 minimum, TLS 1.3 preferred, on every connection. HTTP is redirected to HTTPS.
  - Between the parts of the system: mutual TLS, so each side authenticates with a certificate. Database connections use TLS with server-certificate validation.
  - At rest (*proposal*): the database, file storage and backups are encrypted. The keys are kept in the secrets store, separate from the data.
- **Identity.**
  - People sign in with personal accounts.
  - Connected systems use their own credentials.
  - Every request is authenticated and authorised. Connected systems are checked at both the gateway and the application.
- **Least privilege.**
  - Roles grant only the permissions needed.
  - Each component has its own database account with only the rights it needs.
  - Connected systems see only approved views.
  - Reviewers reach Label Studio through the edge, with the same encryption and an account of their own.
- **Protection.** A web application firewall in front of the web server filters on IP address, HTTP headers, body and URL, and blocks SQL injection and cross-site scripting. Each rule can allow, block or count requests. Request limits apply per user and per system.
- **Accountability.** Every change is in the audit trail. Logs never contain passwords or keys.
- **Vulnerability management.** Components and images are scanned on every change. Patches are tested in full before release and applied without degrading functions.
- **Standard.** The design follows MTR's network security standard in PS Appendix F.
- **Approval.** Kodifly presents the security design and network configuration to the relevant MTR committees and addresses their comments through to approval.

### 2.11 Availability and resilience

*Reference: [PS §4.1.3, §5.3.1, §9.2.3]*

- **Faults inside the server.** Each component runs in its own container with a health check. A container that fails is restarted automatically.
- **Failure of the server.** This depends on the hardware MTR provides:
  - **With two servers (recommended, *proposal*):** the second holds a standby copy of the database and files and takes over by a documented procedure.
  - **With one server:** OACS is unavailable until the server is repaired or the backup is restored on another. The 99% requirement then depends on MTR's hardware support.
- **Releases.** Updates are installed in Non-Traffic Hours, in windows the Engineer approves. The MMI may be briefly unavailable while an update is installed.
- **Scaling.** The application server and workers hold no data, so more capacity can be added without redesign. The database can be moved to a larger server or given a read-only copy for reporting. The databases this applies to are proposed to the Engineer in a Design Approval Request (DAR).
- **When a dependency fails, the rest keeps working:**

| If this is unavailable | What still works | What happens |
| ---------------------- | ---------------- | ------------ |
| ML service | Alarm collection, verification of collected alarms, dashboards | Scoring requests queue and resume; a banner shows in the MMI |
| OPMS | Everything already collected | Collection retries; an alert is raised if the day is late |
| Label Studio | Review with correct / incorrect | Corrections wait until it is back |
| Email relay | Pop-up notifications | Emails retry and are recorded |
| Web server or application server | Background jobs already running | The MMI is unavailable for the short time the container takes to restart |
| Workers | Review, labelling and dashboards | Background jobs wait in the queue until the worker restarts |

- **Recovery.** Continuous database backup with point-in-time recovery, and daily backup of files, to storage separate from the server. Recovery works towards the 24-hour fix commitment.

---

## 3. Users and roles (proposal)

*Reference: [PS §2.1, §3.3.19, §4.1.7, §4.2.1, §4.3.2]*

| Role | Main tasks | Start page |
| ---- | ---------- | ---------- |
| **Operator** | Review alarms; accept or correct the ML result; label alarms and arc segments | Alarm queue |
| **Maintenance Engineer** | Follow up true alarms; watch trends and locations; compare before and after site work; manage alert rules | Dashboard overview |
| **Data / ML Engineer** | Train, evaluate, deploy and retrain models; run inference; import and export data | Training results |
| **Administrator** | Manage users, roles, parameters and reference data; view the audit log | Dashboard overview |
| **Viewer** | View dashboards and alarms only | Dashboard overview |

- Operators and Maintenance Engineers are assigned to one or more lines (TML, TCL). Their queue, follow-ups and notifications default to those lines.
- Administrators can create further roles or change these ones.
- Access per screen is in [Appendix B](#appendix-b-screens-and-access-by-role-proposal).
- The proposal is reviewed with MTR against its user groups before the Engineer approves it.

---

## 4. Sign-in, security and navigation

### 4.1 In the MMI

*Reference: [PS §5.2.1]*

- **Login.** Username and password, then the role's start page. The first screen is ready within 5 seconds of an authenticated session.
- **Automatic logout.** A timer shows the remaining session time and warns before an idle time-out. At the limit the user is signed out and returned to the login page.
- **Role-based screens.** Menus and actions are built from the user's permissions, so each role sees only what it may use.
- **Layout:**
  - **Header:** line selector (TML, TCL, all), which sets the default line on every page; notifications bell; user menu.
  - **Side menu:** Verification, Dashboard, Machine learning, Notifications, Admin.
- **Clear messages.** Every screen tells the user when data is loading, nothing is found, an action is not allowed, or a connected service is unavailable. Unsaved label edits are kept.

### 4.2 In the backend (security module)

*Reference: [PS §4.1.7, §4.3.2, §5.2.1]*

- **Users and passwords.** Accounts are stored in OACS. Passwords are stored only as salted hashes, and repeated failed logins lock the account.
- **Sessions.** Each request carries a short-lived session credential, validated by the server on every call. Sessions end after an idle period and a maximum duration, both proposed by Kodifly and approved by the Engineer.
- **Permissions.** A permission is one action (for example "label an alarm"). A role is a set of permissions. The server checks permission on every request, whatever the screen shows.
- **Connected systems.** The ML service, OPMS connector, Data Studio and external stakeholders each have limited rights.
- **Audit trail.** Every login, change, label, import, export and configuration change records who, what, when, and the before and after values. It is written in the same transaction as the change and is append-only.
- **Secrets.** Passwords and keys are held in a secrets store, never in code or logs.

---

## 5. Verification

### 5.1 Alarm queue (screen)

**Purpose.** Find alarms and work through them.

- **Filters.** Date, line, mainline, train, track, section, location, previous and next station, human label, ML class and confidence, fault type, footage type, verification status, verdict and tags.
- **Columns.** Time, OPMS fault ID, location, speed, equipment, fault type and value, thumbnail, ML classes with confidence, human label, verdict, status and follow-up.
- **Next unverified.** Opens the oldest unverified alarm matching the filters. This is the main way Operators clear the daily backlog.
- **Bulk actions.** Add tags, run ML inference or export, each shown only to roles with that permission ([Appendix B](#appendix-b-screens-and-access-by-role-proposal)).
- **Saved views and live updates.** Each user keeps named filter sets. Rows update when someone else labels an alarm.

### 5.2 Alarm review (screen)

*Reference: [PS §3.3.19, §4.5.11]*

**Purpose.** Decide whether an alarm is real, and label it.

**Video.** The clips supplied with the alarm play on the page. ML detections (sparks and overhead line equipment) can be shown or hidden.

**Timeline.**
- One axis shows the ML spark confidence, the ML arc segments, the detected equipment, and the Operator's own **arc segments**.
- Arc segments record the start and duration of each arc. These are needed because the PS classes include "electric arc types and their duration".
- Users accept the ML segments or enter their own start and end.

**Details.**
- **OPMS details:** time, line, train, section, track, previous station, next station, distance from the previous station, speed, fault type, value, grade.
- **Location and equipment name.**
- **ML suggestion:** the result for each footage type (visible light, infrared) and the fused result, each with its classes, confidence and model version. A clip receives every class whose confidence passes that class's threshold. Thresholds are kept in the shared class list and shown to the user.
- **Detections:** each box can be marked correct or incorrect. The MMI does not edit boxes: an incorrect one is sent to Label Studio ([section 2.7](#27-key-data-flows) e).
- **External result.** An external stakeholder's result, when present, is shown beside it.

**Label form.**
- **Verdict:** true alarm or false alarm. If the reviewer cannot decide, the alarm stays in review until it has a verdict.
- **Class:** one or more, from the MTR-approved list.
- **Arc segments and tags.**
- **Buttons:** **Accept suggestion** (one click when the ML is right), **Save**, **Save & next**.

**Also on the page:**
- Follow-up status, closed here by Maintenance Engineers with a note.
- Label history and comments.
- Keyboard shortcuts for play, frame step, verdict, class and save.

### 5.3 Backend behaviour

*Reference: [PS §3.3.19, §5.4.1]*

```mermaid
stateDiagram-v2
    direction LR
    [*] --> Unverified
    Unverified --> InReview: Operator opens
    InReview --> Unverified: released
    InReview --> Verified: save
    Verified --> FollowUp: true alarm
    FollowUp --> Closed: Maintenance Engineer closes with note
    Verified --> [*]: false alarm
    Closed --> [*]
```

- **Atomic save.** Verdict, class, arc segments, tags and audit entry are written in one database transaction, so no partial record is left.
- **Accept or correct.** Both outcomes are recorded and feed the accuracy figures and retraining.
- **Only people set verdicts.** An ML suggestion never changes a human label.
- **Concurrent edits.** Optimistic locking: if someone else saved the alarm first, the second save is refused and the newer label is shown.
- **History.** Labels are never overwritten. Each new label is added, so the full history stays available.
- **Label Studio.** There is one path. A correction submitted in Label Studio is written to the database as a new human label with its author, and training reads it from there ([section 2.7](#27-key-data-flows) e).
- **Follow-up.** A true alarm opens a follow-up task for the Maintenance Engineers assigned to that line.

---

## 6. Dashboard and analytics

The dashboards are built into the Web MMI, so users stay in one application with one sign-in and one set of access rights. The backend computes the figures and the MMI displays them. No separate dashboard licences are needed.

### 6.1 Dashboard pages (screens)

*Reference: [PS §4.2.1, §4.2.2, §4.3.2, §4.5.1, §4.5.9]*

**On every page:**
- The same filter bar: date range, line, mainline, up / down / all track, fault section, location, alarm class, visible light or infrared, model version.
- Reports and charts export to PDF and CSV with one click.
- Clicking a value opens the matching alarms in the queue.
- Each chart has a short note explaining what it measures.

| Page | Shows |
| ---- | ----- |
| **Overview** | Key figures: alarms, share verified, true and false alarms, open follow-ups, unverified backlog, shown **per line and per class**. Daily, weekly and monthly alarm trend, top locations, model status. |
| **Alarms** | Trend by day, week or month; location hotspots; section and track breakdown. **False-alarm rate trend** per line and class. **False-alarm probability** by line, location and fault type, with the number of likely false alarms awaiting review. |
| **Station trend** | Alarms per station by month, showing which stations are rising, with a report to download [15 December meeting]. |
| **Model accuracy** | Two views, never mixed [15 December meeting]. **Held-out test set:** results of each model version on data kept out of training. **Live:** results on new alarms, measured from what people have verified, with right and wrong counts for spark, no spark and equipment. Fault counts per class and period; predicted vs verified, weekly and monthly; percentage change of verified ground truth; retraining indicator. |
| **Label effort** | Labelling per user, by day or month, fault section, main line, and up/down/all track. |
| **Operator activity** | Labelling frequency per operator; share of suggestions accepted and corrected. |
| **Site adjustment** | Arcing before and after maintenance work ([section 6.3](#63-site-adjustment-page)). |
| **Report builder** (*proposal*) | Users build their own report: choose from the approved field combinations, filter, sort, pick a table or chart type, then save or export it. |
| **System health** | Per day and line: alarms collected, clips against the 800 minimum, scoring finished against the noon limit. Model quality and drift are in the Machine learning module ([section 7.1](#71-machine-learning-screens)). |

### 6.2 Backend behaviour (dashboard and analytics module)

*Reference: [PS §4.2.1, §4.3.2, §5.3.2]*

- **Pre-computed figures.** Charts read summary tables, never raw alarms, so every chart is ready within 5 seconds. The tables refresh after each OPMS run and whenever labels change.
- **False-alarm probability.** For each line, location and fault type, the backend estimates the chance an alarm is false from verified history, with a confidence range. Small groups are flagged as low evidence. The method is submitted for Engineer approval.
- **Two performance views.** Held-out results come from the ML service's evaluation of each model version and do not change. Live results are computed by the backend from detection reviews and verified labels.
- **Retraining indicator.** It warns when live accuracy falls, or a class drops below F1 0.80.
- **No effect on Data Studio.** The module uses only OACS data on the OACS server, so it adds no load to Data Studio's services. It can run on any server that supports containers.
- **Capacity.** The figures are computed on the OACS server. If reporting load grows, a read-only copy of the database is added. This method is submitted for the Engineer's approval.

### 6.3 Site adjustment page

*Reference: [PS §4.1.5, §4.2.1]*

This page compares arcing before and after maintenance work.

- **Maintenance dates.** Imported from CSV or XLSX in the Admin module, or entered one at a time. Each record has the date, equipment or fault section, line, up / down track and a description of the works.
- **Chart.** Each maintenance date is a labelled vertical line on the time chart. Daily figures can be switched to weekly or monthly.
- **Windows.** 7, 14 or 30 days before and after, or a custom range. The two windows are set separately.
- **Filters.** Equipment, fault section, line, mainline, up / down / all track and alarm class.
- **Parameters.** The user chooses one or more:
  - measured: daily alarm count, alarm count per class, total arcing duration
  - calculated: average arc duration per day, alarms per day, percentage change
- **Summary panel.** Each chosen parameter before and after, with the percentage change.
- **Export.** The chart and its data.

The screen layout and the import template go to the Engineer for approval.

---

## 7. Machine learning

### 7.1 Machine learning screens

*Reference: [PS §3.3.19, §4.2.1, §4.2.3, §4.5.10]*

| Screen | What the user does |
| ------ | ------------------ |
| New training | Choose a dataset of verified labels (visible light or infrared, lines), the **classes** to train, the model type and its settings; start. |
| Training results | List of training jobs with every PS field, filtered and sorted. Detail page in the format of the East Rail Line (EAL) reference outputs: precision, recall and F1 per class, confusion matrix and F1-confidence curve. |
| Models and deployment | Model versions with scores and status: **Pending, Approved or Rejected**. Approve or reject with a reason; see which model is in service; **roll back** to the previous model with one click. |
| New inference | Select alarms in the queue and run inference with one click. Progress and results appear without leaving the page. |
| Inference results | List of inference jobs with every PS field; detail page with scored alarms and output summary. |
| Retraining | See and set the four triggers; choose classes; start retraining now. |
| Staging area | Unusual images held back per class until enough similar ones exist to train on together. |
| Model monitoring | Results of the nightly checks: data quality, model quality, bias drift, feature attribution drift and job health, as charts and reports. |

### 7.2 Backend integration with the ML service

*Reference: [PS §3.3.19, §4.2.1, §4.5.6, §4.5.8, §5.4.1, §5.5.5, §5.5.6]*

**One owner for each step** (*proposal*)

| Step | Owner |
| ---- | ----- |
| Collect alarms and clips from OPMS | Backend only |
| Decide that an operating day is ready, and start scoring | Backend |
| Pre-process clips, score, and fuse the visible-light and infrared results | ML service |
| Report that a job has ended | ML service notifies the backend; the backend also checks job status, so a lost message never stalls the pipeline |
| Store suggestions, labels and verdicts | Backend |
| Build training datasets from verified labels | Backend |
| Train and evaluate models; hold model versions | ML service |
| Approve, reject or roll back a model | A named person in the MMI; the ML service carries it out |
| Nightly model monitoring | ML service; shown in the Machine learning module |

**Scoring results.** For each alarm the ML service returns a result for each footage type and one fused result. Each has its classes, confidences, boxes and model version.

**Retraining** starts in any of four ways, so that the model is retrained on a schedule and from verified labels:
1. the number of newly verified labels reaches a threshold set in the MMI
2. once a month
3. a drift alert from model monitoring
4. an authorised user starts it

**Choosing what to train on** [15 December meeting]
- The user picks classes, so a well-covered class such as normal spark can be left out and a weak or special class trained on its own.
- Unusual images wait in the staging area until about 8–10 similar ones exist, then are released together. The release count is 10 (*proposal*).

**Deployment**
1. **Evaluation gate.** On held-out verified alarms, every class reaches F1 of at least 0.80, the four classes shared with East Rail Line (normal spark, spark, excessive spark, yellow flame) beat the East Rail reference, and performance is no worse than the model in service.
2. **Model Verification Record.** Sign-off for production also needs the record described below, with F1 above 0.95.
3. **Approval.** A model that passes the gate is Pending until a named approver approves or rejects it. The decision, person, time and reason are recorded. Who may approve is proposed in [Appendix B](#appendix-b-screens-and-access-by-role-proposal).
4. **Blue-green deployment.** The new model is started beside the old one, and traffic is switched once its health checks pass.
5. **Rollback.** The previous model is kept, and one click returns to it.

**Model Verification Record**
- The requirement is F1 above 0.95 on at least 2,000 randomly selected processed alarms for each line.
- The backend draws the random sample for a line and period, and records how it was drawn so it can be repeated.
- It exports, for each alarm: fault ID, model prediction, the verified observation from the source clip, and the source images used for the prediction.
- The record is submitted within 7 days of completing all UAT.

**Equipment mapping.** When a new equipment mapping table is activated, the backend tells the ML service, so equipment naming uses the same version.

**Infrared.** In this contract, infrared means the black-and-white footage recorded in low light. MTR confirmed at the kick-off meeting that temperature detection is out of scope. Infrared footage is still needed from MTR.

---

## 8. Notifications

### 8.1 Built-in notifications (proposal)

*Reference: [PS §3.3.19, §4.5.2, §4.5.9, §4.5.10]*

| Notification | Trigger | Received by |
| ------------ | ------- | ----------- |
| New alarms to review | Daily results are ready and alarms have been detected | Operators assigned to the line |
| True alarm to follow up | An Operator verifies a true alarm | Maintenance Engineers assigned to the line |
| Monthly reminder | First day of each month: alarms still unverified | Operators and Maintenance Engineers assigned to the line |
| Rising count at a location | A location's count rises beyond a threshold set in the MMI | Maintenance Engineers assigned to the line |
| Daily results late | Results are running late against the noon limit; escalated if not ready at noon | Data / ML Engineers and Administrators |
| Retraining advised; model monitoring problem | Indicator turns red, or the ML service reports a problem | Data / ML Engineers |
| Job finished | An import, export or ML job completes | The user who started it |

### 8.2 Screens

*Reference: [PS §3.3.19]*

- **Pop-ups and list.** New notifications appear live as pop-ups and stay in a notification list with read and unread status.
- **Rules.**
  - Built-in and user rules, each showing scope, condition, recipients and an on/off switch.
  - Maintenance Engineers and Administrators create and edit rules.
  - Recipients can be roles, lines or named users.
- **What a rule is made of:**

  | Part | Choices |
  | ---- | ------- |
  | Parameter | Daily alarm count (total or per class), verified true alarms, total or average arcing duration, count per location, count per equipment |
  | Aggregation | SUM, AVG, COUNT, MAX, MIN, over a rolling window of N days |
  | Condition | >, ≥, <, rises N days in a row, percentage change, ratio to a baseline or moving average, such as the last 30 days or two months |
  | Threshold | A number typed in the MMI |
  | Scope | Line, mainline, fault section, up / down / all track, location, equipment type |
  | Action | Pop-up, email, or both |

- **Combining.** Several conditions can be joined with AND / OR in one rule.
- **Templates.** MTR's two examples are ready to use: "alarm count rises 3 days in a row" and "alarms are at least 1.5 times the baseline".
- **Editing.** Every number and parameter is edited in place, with no software change. Rules can be switched off and on without deleting them.
- **Versions.** Each save creates a new version with the editor, the time and the before and after values. Earlier versions can be viewed and restored.
- **Preview.** A rule can be run against past alarms to see the dates on which it would have triggered.
- **Still to agree with MTR.** At the kick-off MTR also asked for rules such as "an increase on 3 of the past 7 days". The rule set is to be worked out together.
- **Email preferences.** Each user chooses which categories reach them by email.

### 8.3 Backend behaviour

*Reference: [PS §3.3.19, §4.5.2]*

- **When rules run.** Every night, straight after scoring finishes, and on demand when an authorised user asks.
- **Trigger log.** Each trigger records the rule version, the values that caused it, the time and who was notified.
- **Delivery.** Pop-ups are pushed live to the MMI. Emails go through MTR's mail relay.
- **Location.** Every alarm notification includes line, track, section, previous and next station, distance and equipment name.
- **Data-flow chart** (*proposal*). A one-page PDF attached to the notification. It shows the alarm's path from OPMS alarm to stored clip, ML result and human verdict, with the location trend.

---

## 9. Admin, data and configuration

### 9.1 Admin screens

*Reference: [PS §4.2.1, §4.2.3, §5.5.5]*

| Screen | What it does |
| ------ | ------------ |
| Users | List, create, edit, disable and delete users; reset passwords; assign roles and lines |
| Roles | Create, edit and delete roles with a permission grid; default roles can be copied but not deleted |
| Data | Export alarm records, labels or media with filters and a format; import from templates with a validation preview and error report; track each job |
| Reference data | Sections and locations; upload, check and activate the equipment mapping table; maintenance dates for the Site adjustment page, by file or by hand; the shared class list with confidence thresholds |
| Parameters | Time-outs, thresholds, schedule times, layout and colours, with validation |
| Audit log | Search the activity log; see before-and-after values for each change in the last 180 days |
| System | Read-only system settings and OPMS connection status; register connected systems (Data Studio, external stakeholders) |

### 9.2 Backend behaviour

*Reference: [PS §5.3.3]*

- **Import and export (data import and export module):**
  - **Export:** alarm records, labelled records, ML-labelled records, video and images, charts and reports.
  - **Import:** alarm records, labels, media, the equipment mapping table and maintenance dates, each from a template.
  - **Formats:** CSV, Excel (XLSX) and JSON for records; MP4 for video; JPEG and PNG for images; PDF and CSV for reports.
  - Each import file is validated row by row, with an error report. An import **never overwrites a label a person has verified**.
  - Jobs run in the background, and the user is notified when a file is ready.
- **Configuration (configuration management module):**
  - **System configuration** (database, proxy, routes, connections) is version-controlled per environment, read-only in the MMI with secrets masked, and changed only through a controlled release.
  - **Parameters** are validated and audited.
  - **The equipment mapping table** is versioned, with one active per line.
- **Logs and history are kept separately.**
  - **Activity and system logs** are kept for **180 days**, and a daily job deletes older entries.
  - **Label history, rule versions and model decisions** are business records, not logs. The 180-day job never deletes them (*proposal:* kept for the life of the system).
- **Documentation.** A configuration reference is generated with each release and included in the O&M manual.

---

## 10. OPMS data collection

*Reference: [PS §3.3.17, §4.1.3, §4.3.2, §4.5.9, §5.6.2, §7.1.6]*

- **Source.** The OPMS API (NANNAR openAPI v1.5). It provides:
  - an access key from an OPMS account
  - alarm records per line, train and date range (at most 7 days per request)
  - video and image downloads per alarm

  TML is line `tml2`, train `T27`; TCL is line `tcl2`, train `T16`.
- **Daily run.** Each alarm belongs to an **operating day** that ends at the data cut-off, no earlier than 1 AM. Collection for the day starts at the cut-off. When the day is complete, the backend asks the ML service to start daily scoring, so results are ready no later than noon.
- **What is stored.**
  - Each OPMS record becomes an OACS alarm: time, line, train, track, fault section, previous and next station, distance from the previous station, speed, fault type, fault value, grade.
  - The original record is also kept, so alarms can be rebuilt if the mapping is corrected.
  - Video and images go to file storage, each with a checksum to verify integrity.
- **Checks.**
  - After each run, the alarm count is reconciled with OPMS, and the clip count is compared with the 800 minimum.
  - Each OPMS error type has a defined response: retry, renew the key, or stop and alert.
- **History.** Past OPMS data is loaded in 7-day windows before go-live.
- **Local storage.** Video, images and OPMS records are stored only on the OACS server. No copy is sent to a public cloud ([Appendix D](#appendix-d-departures-from-the-particular-specification)).
- **Data Studio.** Data Studio reads the processed results (alarm details, ML result, human verdict) and their videos from OACS, inside MTR's network. The interface follows S/CC-tel/DS/19(99).
- **Automatic collection.** MTR has confirmed the vendor's interface as the way to collect data (15 December meeting). A scheduled job uses it, which meets the PS request for an automatic export script. See [Appendix D](#appendix-d-departures-from-the-particular-specification).
- **Security.** The OPMS interface is specified over HTTP, with credentials in the web address. PS §5.6.2 requires encryption between networks, so production does not collect over plain HTTP on an open network. The options, in order of preference:
  1. MTR or the vendor enables HTTPS on the OPMS interface.
  2. MTR provides an encrypted tunnel between OPMS and OACS.
  3. A reverse proxy next to OPMS, inside MTR's network, makes the HTTP call locally and forwards the data over TLS.

  In every case credentials are kept in the secrets store and never written to logs. MTR's choice is needed.
- **No impact on OPMS.** The connector only reads from OPMS. Tests never use live OPMS.

### 10.1 Location and equipment

*Reference: [PS §5.5.5]*

- **Fields.** Previous station, next station, distance from the previous station, up / down track and speed [15 December meeting].
- **Source.** The OPMS record. If it lacks a field, the ML service reads it from the text at the top left of the clip. The source of each value is recorded.
- **Chainage.** Worked out from the station's chainage, the distance and the direction of travel. It rises in one direction and falls in the other.
- **Equipment.** Named by rule from three sources, as the PS requires: MTR's mapping table (looked up by chainage and track), the section of line, and the equipment the ML service detects in the clip. The result gives the overhead-line system, equipment type and equipment ID.
- **If a field is missing,** the alarm is still collected and reviewed, and the location shows as "not available".

---

## 11. Web server, integration and database

### 11.1 Web server

*Reference: [PS §3.2.3, §5.7.1]*

- **Address.** Users open the MMI over HTTPS, using the hostname and SSL certificate MTR provides.
- **Network.** Only the entry point (firewall and web server) can be reached. Everything else is on private networks inside the server. [Section 2.10](#210-security-architecture) describes the security controls.
- **Video and images.** The backend checks permission, then streams the file to the browser through a short-lived link. The storage folder is never exposed.

### 11.2 Integration module

*Reference: [PS §1.5(b), §4.3.2, §4.5.11, §5.3.4]*

This module is the single, controlled way for other systems to exchange data with OACS.

- **Reading.** Data Studio and external stakeholders see approved views of the processed data, not the database itself. The Engineer approves which fields each view contains.
- **Sending ML results.** External stakeholders can send back their own results: class, confidence and bounding box. These are stored under the sender's name and shown beside the OACS result. They cannot change an alarm, a label or an OACS result.
- **Access control.** Each system has its own credential, permissions and request limit. Sessions end after inactivity and at a maximum duration.
- **Consistency.** Optimistic locking prevents two users from overwriting each other's changes, and a repeated request is processed only once.
- **Interface specification.** Submitted separately for the Engineer's approval.

### 11.3 Database server

- **Contents.** All records in the data model ([section 2.8](#28-data-model)), the summary tables and the configuration. Video and images live in file storage, and the database holds only their location and checksum.
- **Time and size.** Times are stored in UTC and shown in Hong Kong Time. Large tables are partitioned by month to keep date-range queries fast.
- **Capacity.** Storage is sized from alarms per day, file sizes and retention period, once MTR provides them.

---

## 12. Hosting, releases and migrations

### 12.1 Hosting

*Reference: [PS §5.8.2–5.8.5]*

- **Production** runs on premises, on the server MTR provides. The PS makes this move subject to the Engineer's confirmation.
- **Development, testing and UAT** run on Kodifly's own workstations and test environment.
- **Repeatable.** The installation is defined as code, so it can be reproduced on another server.

### 12.2 Releases

*Reference: [PS §3.3.1, §4.1.3, §13]*

- Every change is tested and scanned automatically.
- Releases are installed in Non-Traffic Hours, in windows the Engineer approves, with release notes within 7 days.
- Open browsers are asked to reload when a new version is out, and unsaved label edits are kept.
- A class change approved by MTR needs no new MMI version.

**Source code management**
- All source code is under Git version control, with branch protection, mandatory code review and full change history.
- Every deployed build is traceable to a tagged version of the source.
- The complete source code is handed over within 7 days of completing T&C.

### 12.3 Database migrations

*Reference: [PS §4.1.3]*

- Schema changes are versioned migrations, tested on a copy of production. They run in Non-Traffic Hours after a database snapshot.
- Migrations are backward-compatible (expand, then contract), so a release can be rolled back.
- When MTR approves a class change, old classes are matched to the new ones and the label history is kept.
- Settings that an administrator has changed are never overwritten.

### 12.4 Environment moves and data loads

*Reference: [PS §5.8.5]*

- **Installation.** The system is installed on the on-premises server and moved there from Kodifly's test environment before completion.
- **Procedure.** The same release is installed on the target and the data is copied across. The switch-over takes place in Non-Traffic Hours, after record counts and checksums are verified. The source is kept for rollback.
- **Data loads.** Before go-live: OPMS history and Label Studio labels. If Option 3 is exercised: the East Rail Line OACS data and its existing model, which also serves as the reference for the four shared classes.

---

## 13. Daily timeline

*Reference: [PS §3.3.17, §3.3.19, §4.5.9]*

| When | What |
| ---- | ---- |
| Operating-day cut-off (no earlier than 1 AM) | Collect the day's OPMS alarms, video and images |
| When collection completes | Start daily ML scoring |
| No later than noon | Results available in the MMI |
| Straight after scoring | Evaluate alarm rules; results available to Data Studio |
| Alert time, set before noon | If results are running late: alert the on-call engineer, Data / ML Engineers and Administrators |
| Noon | Contract limit. If results are still not ready: escalate to Kodifly's project manager, who informs the Engineer |

The escalation route at noon is a *proposal*.

---

## 14. Performance, browsers and accessibility

*Reference: [PS §5.2.1, §6.1–6.2]*

- **Speed.** MMI modules are lazy-loaded, tables use server-side pagination and filtering, charts read pre-computed summary tables, and the next alarm's video is prefetched during review. Automated tests measure login and chart times on every release.
- **Load.** A load test on staging, using user and alarm volumes from MTR, shows that performance holds under concurrent use.
- **Browsers.** Current versions of Google Chrome, Mozilla Firefox and Microsoft Edge. Layouts are checked on the displays of the Operation and Maintenance Notebooks MTR provides.
- **Accessibility** (*proposal*). Full keyboard access, readable contrast, and information never conveyed by colour alone.
- **Security in the browser.** No passwords or tokens are kept in persistent browser storage. User and OPMS text is escaped on output to prevent cross-site scripting.

---

## 15. Operation and maintenance

*Reference: [PS §4.5.9, §5.1.1, §5.1.2, §9.2.1, §9.2.2–9.2.3, §11.3.1, §11.4.1]*

- **Monitoring.** Response times, errors, job backlogs, daily data counts, scoring completion, database and storage health. Problems that could crash or corrupt the system are reported to the Engineer within 120 minutes and fixed within 24 hours, during the normal working day.
- **On-call.** The monitoring system emails the on-call engineer. Remote access for support is agreed with MTR. Names and phone numbers go in the O&M Manual.
- **Scope of the 99%.** PS §5.1.1 applies 99% to functionality, operability, performance (accuracy, availability and speed), reliability and safety. Model accuracy is judged by the F1 criteria in PS §3.3.19 a., §5.5.3 and §5.5.6. How the rest is measured is proposed below for the Engineer's approval.
- **Service targets,** measured and reported monthly (the measures are a *proposal*):
  - Availability of 99% or more: share of minutes in which the MMI and application server pass their health checks.
  - Response within 5 seconds: share of requests answered within 5 seconds.
  - Daily results by noon: share of days with results ready on time.
- **Warranty.** Two years of warranty service and technical support, alongside the DLP.
- **Maintainability.** Proposed for the Engineer's approval: monitoring, log housekeeping, automatic restart of failed containers, and scripted releases with rollback.

---

## 16. Testing and commissioning

*Reference: [PS §7, §10, §11.1, §13]*

- **Backend tests** cover every function against every role, database migrations, the OPMS and ML service interfaces, external results, and failure of a connected system.
- **MMI tests** cover each role's main tasks in Chrome, Firefox and Edge, with accessibility and speed checks on every release.
- **Recovery test:** restore from backup, and server failover if a second server is provided.
- **Security tests:** access rights for every role, encryption, and component scanning.
- **Load test:** see [section 14](#14-performance-browsers-and-accessibility).
- **UAT:** each test script traces to a PS clause in [Appendix A](#appendix-a-compliance-matrix). The Engineer's representative witnesses the tests.

**Submissions.** Test plans and records, training material, manuals, updated architecture documents and source code are submitted at the times set in PS §7, §10, §11.1 and §13. Where two clauses give different dates, the earlier one is used.

---

## Appendix A. Compliance matrix

| PS clause | Section |
| --------- | ------- |
| 1.5(a), 3.2.1.a–b Web MMI and backend | 2, 4–11 |
| 1.5(b) External API | 2.9, 11.2 |
| 3.1.10–3.1.12, 3.3.18 Cloud hosting and fees | Not used: see 12.1, [Appendix D](#appendix-d-departures-from-the-particular-specification) |
| 3.1.13 Appendices F and G | 2.10, 10 |
| 3.1.8, 3.3.14 Licences and SBOM | 2.3 |
| 3.2.3 Hostname and SSL certificate | 11.1 |
| 3.2.3 Dashboard platform | 6 |
| 3.3.1 Source code management | 12.2 |
| 3.3.6 Security design to MTR's committees | 2.10 |
| 3.3.4 Validated requirement list | [Appendix A](#appendix-a-compliance-matrix) |
| 3.3.16, 10 Training | 16 |
| 3.3.17 Results and videos for the data warehouse | 2.9, 10, [Appendix D](#appendix-d-departures-from-the-particular-specification) |
| 3.3.19 (Labelling) Arc types and duration | 5.2 |
| 3.3.19 (Verification) Acknowledge and confirm labels | 5 |
| 3.3.19 a., b. Model performance, quality and retraining | 7 |
| 3.3.19 c. Notifications | 8 |
| 3.3.19 d. Machine learning pipeline | ML document |
| 3.4 Options (additional lines, mast counting) | 2.4, 12.4 |
| 4.1.3, 7.1.6 No impact on existing systems | 10, 12 |
| 4.1.4 Security patches | 2.10 |
| 4.1.1, 4.1.5 Prototype and proposed interface for approval | 1.3 |
| 4.1.7 Activity log | 4.2, 9.1 |
| 4.1.8 Sub-systems, modular design | 2.2, 2.5 |
| 4.2.1 – Verification | 5 |
| 4.2.1 – Dashboard | 6 |
| 4.2.1 – Admin: users, roles, data | 3, 9 |
| 4.2.1 – ML: machine learning module | 7 |
| 4.2.2 Model performance | 6, 7 |
| 4.2.3 PS Appendix C | 1.3, 5–9 |
| 4.3.1, 4.3.2 – Application Server: secure communication | 2.10 |
| 4.3.2 – Security | 4.2 |
| 4.3.2 – Data Import and Export | 9.2, 10 |
| 4.3.2 – Dashboard and Analytics | 6.2 |
| 4.3.2 – Configuration and parameters | 9 |
| 4.3.2 – API | 11.2 |
| 4.3.3 Database | 2.11, 11.3 |
| 4.5.1 Alarm summary | 6 |
| 4.5.2 Workflow notification | 8 |
| 4.4, 4.5.3–4.5.5, 4.5.7–4.5.8 Models, training and endpoint | ML document |
| 4.5.9 Daily ingestion and inference | 2.7, 10, 13 |
| 4.5.6 Model registry and approval | 7 |
| 4.5.10 Modelling reports | 7.1 |
| 4.5.11 External endpoint | 5.2, 11.2 |
| 5.1.1 99% or more | 2.11, 15 |
| 5.1.2, 5.3.2 5-second responses | 6.2, 14 |
| 5.1.3 Supported software | 2.3 |
| 5.2.1–5.2.3 Login, time-out, roles, browsers, export | 3, 4, 9, 14 |
| 5.3.1 Expansion | 2.11 |
| 5.3.2 Dashboard capacity, licences, no impact on Data Studio | 6, 6.2 |
| 5.3.3 180-day logs; documented configuration | 9.2 |
| 5.3.4 API sessions and error handling | 11.2 |
| 5.4 MLOps, history of labels and training | 5.3, 7.2, ML document |
| 5.5.1–5.5.4 Model evaluation and video sampling | 7.2, ML document |
| 5.6–5.7 Network and firewall | 2.6, 2.10, 11.1 |
| 5.5.5 Equipment mapping | 10.1 |
| 5.5.6 Model Verification Record | 7.2 |
| 5.8 Cloud-agnostic, on premises | 2.6, 12 |
| 6 Hardware (free-issued notebooks) | 14 |
| 7 Testing and commissioning | 16 |
| 8 Safety management | Safety Plan (separate submission) |
| 9.1 No adverse effect; ease of operation | 10, 15 |
| 9.2 Maintenance during the DLP | 15 |
| 11.1 Documentation | 9.2, 16 |
| 11.2, 11.5 Meetings and quality assurance | Project management; Quality Plan (separate submission) |
| 11.4 Warranty | 15 |
| 11.3 Availability and maintainability | 2.11, 15 |
| 12.1 Programme of work | Master Programme (separate submission) |
| 12.8 Dates for the Engineer's information | Open Items (separate document) |
| 13 Submissions | 1.3, 12.2, 16 |

---

## Appendix B. Screens and access by role (proposal)

✓ = full use · V = view only · blank = no access

| Module | Screen | Operator | Maintenance Engineer | Data / ML Engineer | Administrator | Viewer |
| ------ | ------ | :-: | :-: | :-: | :-: | :-: |
| Verification | Alarm queue, Alarm review | ✓ | ✓ | ✓ | ✓ | V |
| Verification | Mark detections; send to Label Studio | ✓ | ✓ | ✓ | ✓ | |
| Verification | Close true-alarm follow-up | | ✓ | | ✓ | |
| Dashboard | Overview, Alarms, Station trend, Model accuracy, Label effort, Site adjustment, System health | V | V | V | V | V |
| Dashboard | Report builder | ✓ | ✓ | ✓ | ✓ | |
| Dashboard | Operator activity | own figures | V | V | V | |
| Dashboard | Export charts and reports | ✓ | ✓ | ✓ | ✓ | ✓ |
| Machine learning | New training, Training results, New inference, Inference results, Retraining, Staging area, Model monitoring | | V | ✓ | ✓ | |
| Machine learning | Models and deployment: view | | V | V | V | |
| Machine learning | Models and deployment: approve, reject, roll back | | | | ✓ | |
| Notifications | Notification list | ✓ | ✓ | ✓ | ✓ | ✓ |
| Notifications | Rules | | ✓ | V | ✓ | |
| Admin | Data: export | | ✓ | ✓ | ✓ | |
| Admin | Data: import | | | ✓ | ✓ | |
| Admin | Reference data | | ✓ | | ✓ | |
| Admin | Users, Roles, Parameters, Audit log, System | | | | ✓ | |
| Account | Own profile, password, email preferences | ✓ | ✓ | ✓ | ✓ | ✓ |

---

## Appendix C. Glossary

| Term | Meaning |
| ---- | ------- |
| API | Application Programming Interface: how one system exchanges data with another. |
| Arc segment | The start and end time of an electric arc on a video clip. |
| Blue-green deployment | Running the new version beside the old one and switching over once it is healthy. |
| Chainage | Position along the line, used to locate equipment. |
| Container | A package holding a program and everything it needs, so it runs the same way on any server. |
| DAR | Design Approval Request: a request for the Engineer to approve a design item. |
| DLP | Defects Liability Period: 2 years from acceptance. |
| EAL | East Rail Line, whose existing OACS is the reference for the four shared classes. |
| Engineer | MTR's representative who reviews and approves the work: a Data Studio Data Engineer or Data Analyst [PS §2.1]. |
| F1 score | A standard measure of classification accuracy, combining precision and recall. |
| Fused result | One result combining the visible-light and infrared results for an alarm. |
| GPU | Graphics processing unit: the hardware that runs the ML models. |
| Held-out test set | Verified data kept out of training and used only to measure a model. |
| Inference | Running the ML model on alarms to get its suggested class. |
| Infrared | The black-and-white footage recorded in low light. It does not measure temperature. |
| ML service | The machine-learning part of OACS, called the "AI backend" in the ML document. |
| MMI | Man Machine Interface: the OACS web application. |
| Mutual TLS | TLS in which both sides prove their identity with a certificate. |
| Non-Traffic Hours | The period after close of traffic when traction current is switched off or, where it stays on, between the last train and the first train. Used for installation and releases [PS §2.1]. |
| OACS | Overhead Line Alarm Classification System: the system being delivered. |
| Operating day | The day of train service; it ends at the data cut-off, no earlier than 1 AM. |
| OPMS | Overhead Line Pantograph Monitoring System: the existing on-board system that raises the alarms. |
| Optimistic locking | Rejecting a save if the record has changed since it was opened. |
| PS | Particular Specification: the contract's technical requirements. |
| SBOM | Software Bill of Materials: the list of software components and their licences. |
| T&C | Testing and commissioning. |
| TLS | The standard way of encrypting data between systems. HTTPS is web traffic protected by TLS. |
| TML, TCL | Tuen Ma Line, Tung Chung Line. OPMS calls them `tml2` and `tcl2`. |
| UAT | User Acceptance Test, witnessed by the Engineer. |

---

## Appendix D. Departures from the Particular Specification

Each one needs the Engineer's written agreement, which is still to be obtained.

| # | PS requirement | This design | Reason |
| - | -------------- | ----------- | ------ |
| 1 | Hosting on MTR Data Studio's AWS platform [§3.1.10–3.1.12] | Fully local, on the server MTR provides. See [section 2.6](#26-deployment-architecture-proposal) | PS §5.8.5 provides for an on-premises server on the Engineer's confirmation |
| 2 | AWS services for the ML workflow [§3.3.19], and an ML pipeline that runs on both a local workstation and SageMaker [§3.3.19 d., §4.5.3] | The ML pipeline runs in containers on local machines only | Follows from item 1 |
| 3 | Data taken from the OPMS operation console to MTR's cloud data lake in AWS S3 [§4.3.2 – Data Import and Export] | Data collected through the OPMS interface and stored on the OACS server | MTR confirmed this method (15 December meeting); no data is sent to the cloud |
| 4 | Processed alarm results and videos integrated to the MTR data warehouse [§3.3.17] | Data Studio reads the results and videos from OACS. OACS does not copy them to the warehouse | No data is sent to the cloud |

Open-source components without commercial support also need the Engineer's approval [PS §5.1.3].
