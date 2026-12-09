# OACS Demo Flow (internal)

How the 16 Dec prototype works: which model does what, when the VLM is used, and how retraining runs. Written 4 Dec 2026; not yet committed.

## Diagram

```mermaid
flowchart TD
  CLIPS["OPMS alarm clips<br/>left + right roof cameras"] --> VLM["MiniCPM-V 4.6<br/>batch arc screening<br/>runs once, before the demo"]
  CLIPS --> YOLO["YOLO11 insulator + neutral section<br/>static boxes, July run"]
  VLM --> MERGE["Glare rule<br/>strong arcs pass, weak flashes dropped"]
  MERGE --> QUEUE["Alarm queue<br/>each alarm carries the suggestion"]
  YOLO --> VERIFY
  CLIPS --> VERIFY["Verification<br/>both cameras synced<br/>reviewer marks arc start/end<br/>confirms or corrects"]
  QUEUE --> VERIFY

  VERIFY --> LABELS["Label store<br/>reviewer decisions"]
  LABELS --> PERF["Model performance<br/>confusion matrix, F1"]
  LABELS --> TRIGGER["Retraining trigger<br/>label count / monthly / drift / manual"]

  subgraph retrain["Retraining loop, per R2 Q5(c)-(d)"]
    TRAIN["Retrain the affected model"] --> GATE["Gate: per-class F1 on held-out data<br/>no regression vs in-service"]
    GATE --> DEPLOY["Blue-green deploy<br/>one-click rollback"]
    DEPLOY --> PREDICT["New model scores incoming alarms<br/>lowest-confidence clips queue first"]
  end

  TRIGGER --> TRAIN
  PREDICT -.-> QUEUE
```

## Which model is used where, today

| Task | Model | When it runs |
|---|---|---|
| Arc yes/no + rough timing | **MiniCPM-V 4.6 (VLM)** | Batch, once, before the demo; its output is the on-screen suggestion |
| Equipment boxes (insulator, neutral section) | **YOLO11** detectors, July run | Precomputed, static, shown on the verification screen |
| Spark type tiers 1 to 4 | **No model**, rules only | Not available in the demo |
| False-alarm classes 3.1 to 3.10 | **No model**, rules only | Not available in the demo |
| Dashboard, F1, confusion matrix | None, arithmetic on reviewer labels | Live, recomputed on every save |

## When the VLM is used

Today it is the only model with an opinion. Every arc suggestion in the queue is MiniCPM-V's batch output, filtered by the glare rule so its hallucinated single flashes on steady glare do not reach the reviewer. After the v1 detectors are trained, it stops being the suggestion engine entirely: it runs alongside the spark detector, and its only remaining job is disagreement mining, meaning any clip where it and the detector disagree goes to the front of the labelling queue. It never makes the final call in either phase.

## What the reviewer does

Open an alarm from the queue, watch both cameras synced on one playhead, drag the arc's start and end if present, and confirm or correct the suggestion: true arc, no arc, uncertain. Each decision is saved as a label. The demo screens do not change when trained models arrive; only the suggestion column fills in.

## Retraining process

1. Reviewer decisions accumulate in the label store; this is the only training signal.
2. A retrain fires on any of four triggers: verified-label count threshold, monthly schedule, drift alert, or manual kick (R2 Q5(c)).
3. The affected model retrains on the accumulated labels.
4. The candidate must clear per-class F1 on held-out data without regressing against the in-service model (R2 Q5(d)).
5. Deploy is blue-green with one-click rollback; promotion never happens on training metrics alone.
6. The new model scores incoming alarms, and the lowest-confidence clips plus VLM disagreements are queued first, so reviewer time goes where labels are worth most.

This is the same loop East Rail runs in production (IRSC paper, slide 9: inference, user verification, retraining, deployment). In the delivered system the loop is the same four triggers and gates, per the tender Q&A commitments recorded in `ai/README.md`.

## Demo today versus strategy target

| Layer | Demo today | Strategy target |
|---|---|---|
| Arc yes/no + timing | MiniCPM-V batch + glare rule | Trained spark detector on every frame; hysteresis gives start, end, duration |
| Spark type 1 to 4 | Rules only | Severity classifier on the peak frame |
| Equipment 5 and 7 | Static YOLO11 boxes | Retrained structure detector |
| Overlap 6 | None | ViViT clip context class, already trained |
| False alarms 3.1 to 3.10 | Rules only | ViViT 10-class clip classifier, gated behind the arc detector |
| VLM | On-screen suggestion engine | Disagreement mining only |

## Target architecture

The delivered system extends this demo rather than replacing it: the screens, the workflow, and the predictions-versus-truth discipline carry over; the suggestion source, the store, and the training machinery are added around them.

The architecture is two flows of different shape, so it is drawn as two top-down diagrams: the per-alarm path is a straight line, and the training loop is a cycle.

**Per-alarm path, top to bottom:**

```mermaid
flowchart TD
  OPMS["OPMS alarms via API"] --> DB["Alarm database<br/>one row per alarm"]
  DB --> SPARK["Spark detector<br/>scores every frame of both cameras"]
  SPARK -->|"arc found"| DUR["Hysteresis<br/>start, end, duration band"]
  SPARK -->|"no arc"| FPC["False-alarm clip classifier"]
  DUR --> SEV["Severity classifier<br/>spark type from the peak frame"]
  DUR --> EQ["Structure detector<br/>insulator + neutral section"]
  DUR --> CTX["Clip context classifier<br/>overlap"]
  DUR --> REC["Alarm record<br/>type + duration + equipment"]
  SEV --> REC
  EQ --> REC
  CTX --> REC
  FPC -->|"false-alarm class"| REC
  REC --> MMI["MMI<br/>reviewer confirms or corrects each layer"]
```

**Training loop, read strictly top to bottom; the restart is the final box, not a drawn back edge:**

```mermaid
flowchart TD
  WKR["Model worker<br/>scores alarms, sends predictions as pre-labels"] --> LS["Label Studio<br/>annotators make boxes, tiers, FP classes"]
  VLM["VLM, offline parallel pass<br/>never writes the alarm record"] -->|"disagreements queue first"| LS
  LS -->|"verified annotations"| LDB["Label database<br/>verified labels only"]
  MMI["MMI confirmations<br/>arc yes/no, arc spans"] --> LDB
  LDB --> TRN["Retraining job<br/>trigger: label count, monthly, drift, manual"]
  TRN --> GATE["Gate<br/>per-class F1 on held-out data<br/>no regression vs in-service model"]
  GATE --> REG["Registry, blue-green deploy<br/>one-click rollback"]
  REG --> NEW["New model version<br/>replaces the worker's current model,<br/>the loop restarts at the top"]
```

**Components, one line each.**

| Component | Role |
|---|---|
| Alarm intake | Pulls OPMS alarms and media; the only entry point into the alarm database |
| Model worker | Batch job that runs the four models per alarm and writes the layered suggestion; upgraded only through the registry, never edits reviewer truth |
| Alarm record | One row per alarm: spark type, duration, equipment, or the false-alarm class when no arc exists |
| MMI | The demo app grown up: same screens and API surface, database-backed, multi-user |
| Label Studio | The annotation tool where bulk labels are made: arc and equipment boxes, spark-tier crops, FP clip classes, arc time spans; worker predictions arrive as pre-labels, verified labels export to training |
| Retraining job | A triggered job, not a platform: exports verified labels and runs the training scripts for the affected model; fires on label count, monthly, drift, or manual |
| Gate and registry | Candidate models face per-class F1 with no regression, then blue-green deployment with one-click rollback |
| VLM | Offline parallel pass that never writes the alarm record; disagreements and low-confidence clips queue first in Label Studio |

**What carries over from the demo, what is new.** Carries over: the queue, the synced verification screen, the timeline arc marking, the exports, and the rule that only reviewer decisions count as truth. New: the model worker replaces the VLM batch as the suggestion source, the JSONL files become a real database, users and audit appear, and Label Studio plus the training service close the loop. The layered record is the contract with the taxonomy: spark type, duration, and equipment coexist on one alarm, and the false-alarm path exists only when the spark detector finds no arc.
