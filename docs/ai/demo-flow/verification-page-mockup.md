# Verification page — UI mockup (v5, for review)

Zones: **top bar (event + transport)** → video row → pure-control timeline → detection gantt → detected-frames gallery → **selection-bound inspector** (right column). Styling adapts the existing Kodifly/Ant Design language (brand `#1677FF`, Plus Jakarta Sans, Pro layout).

v5 changes — risk resolutions incorporated:
- Gantt rows split into **L (top) / R (bottom) sub-lanes** — same-side bars never collide.
- **Selecting a bar switches the active side** to the bar's side.
- **Verdicts persist immediately** (reversible); Save covers staged human bars only.
- **VLM validation covers spark-class detections only**; equipment bars show "not VLM-validated".
- **LS task clips padded** (±0.75 s, minimum 2 s total) — never a 6-frame clip.
- Legacy classless segments render as **neutral ghosts on the control timeline**; their stored human_label is kept, not derived.
- LS lifecycle hardening: local save never blocked by LS (bars show *pending sync*), annotated LS tasks are never silently deleted, project_id+task_id stored per bar, task_key dedupe on re-save.
- Equipment overlay: **hold-last-box** between samples; boxes mapped to the letterboxed video rect.

## 1. Full page

```
┌────────────────────────────────────────────────────────────────────────────────┬──────────────┐
│ ZONE 0 · TOP BAR                                                              │ INSPECTOR    │
│                                                                              │              │
│ Event 488094_right — ● VERIFIED / ○ NOT VERIFIED                             │ AI DETECTION  │
│                                                                              │ — Excessive   │
│ [▶ Play both] [↻ Loop] [◂|▸ step]  active: [L ●][R ○]   0:02.28 / 0:06.00     │  spark        │
│                                                                              │       LEFT ▐█ │
│                                              [VLM Validation] [ℹ Clip info] [Next ▸]│         │
├────────────────────────────────────────────────────────────────────────────────┤              │
│ ZONE 1 · VIDEO ROW (synced, shared playhead, single scrub below)              │ ┌──────────┐ │
│                                                                              │ │ ▣ detected│ │
│  ┌═══════════════════════════════┐  ┌───────────────────────────────┐         │ │   frame    │ │
│  ║                               ║  │                               │         │ │ (zoomable)│ │
│  ║   LEFT CAMERA  (ACTIVE —      ║  │   RIGHT CAMERA                │         │ └──────────┘ │
│  ║   bold border; bar clicks     ║  │                               │         │  base 0.65   │
│  ║   switch this)               ║  │                               │         │  tier 0.97   │
│  ║   ┌────┐                      ║  │         ┌──────────────┐       │         │  peak 2.28 s │
│  ║   │SI ◄┼── equipment overlay ║  │         │ phase break   │◄──────│         │              │
│  ║   └────┘   follows playback,  ║  │         └──────────────┘       │         │ VLM ✓ holds:  │
│  ║   hold-last-box on sample     ║  │   (hold-last-box between       │         │ bright arc at │
│  ║   gaps, letterbox-mapped      ║  │    12 fps samples)            │         │ contact point │
│  ║                               ║  │                               │         │              │
│  ║  [LEFT]                       ║  │                        [RIGHT]│         │ IS THIS       │
│  └═══════════════════════════════┘  └───────────────────────────────┘         │ DETECTION    │
│                                                                              │ CORRECT?      │
├────────────────────────────────────────────────────────────────────────────────┤              │
│ ZONE 2 · CONTROL TIMELINE (single shared scrub — no per-side timelines)       │ [✓ Correct]   │
│   verdict clicks persist immediately — reversible                              │ [✗ Incorrect→ │
│  ┌ghost▒▒▒┐                                                           │  LS #23811]   │
│  ─●━━▒▒▒▒▒▒━━[▓▓▓▓]━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━     │   ↗ open task │
│   ▲playhead ▲legacy ghost   selection 2.28–2.48 s                             ├──────────────┤
│                                class: [ Excessive spark      ▾ ]             │ STAGED (2)    │
│                                [ + Add to timeline ]  (active side = LEFT)  │ • 2.28–2.60 s │
│  keys: Space play · i/[ mark in · o/] mark out                               │   Excessive   │
├────────────────────────────────────────────────────────────────────────────────┤   spark (L)  │
│ ZONE 3 · DETECTION GANTT — click a bar to select it AND switch active side   │ • …           │
│  each class row = two sub-lanes: L (top) · R (bottom)                        │              │
│                                                                              │              │
│  class                 0s     1s     2s     3s     4s     5s     6s          │              │
│  ──────────────────────────────────────────────────────────────────────────  │ [Save]        │
│  Normal spark    L ───│──────│──────│──────│──────│──────│──────│──         │  (persists +  │
│                  R ───│──────│──────│──────│──────│──────│──────│──         │   sends to LS)│
│  Spark           L ───│──────│──────│──────│──────│──────│──────│──         │ [Next ▸]      │
│                  R ───│──────│──────│──────│──────│──────│──────│──         ├──────────────┤
│  Excessive spark L ───│──────│ ▓▓▓▓▓│▓▓▓✓  │──────│──────│──────│── ◄selected│ [Comments …]  │
│                  R ───│──────│ ░░░░ │──────│──────│──────│──────│──         │              │
│  Yellow flame    L ───│──────│──────│──────│──────│──────│──────│──         │              │
│                  R ───│──────│──────│──────│──────│──────│──────│──         │              │
│  Section insulator L ─│──────│──────│──────│──────│──────│──────│──         │              │
│                   R ──│──────│──────│──────│──────│──────│──────│──         │              │
│  Overlap         L ───│──────│──────│──────│──────│──────│──────│──         │              │
│                  R ───│──────│──────│──────│──────│──────│──────│──         │              │
│  Neutral section/     │      │  ████████████████ (R)                        │              │
│    phase break   L ───│──────│──────│──────│──────│──────│──────│──         │              │
│  False detection L ───│──────│──────│──────│──────│──────│──────│──         │              │
│                  R ───│──────│──────│──────│──────│──────│──────│──         │              │
│                                                                              │              │
│  ▓ AI solid + ✓verified · ░ human striped · ⌇ staged dashed · ██ OHL        │              │
│  LS #id tag = sent for relabelling (clickable) · ⟳ pending-sync (LS down)    │              │
├────────────────────────────────────────────────────────────────────────────────┤              │
│ ZONE 4 · DETECTED FRAMES (exact inference-frame JPGs, boxes burned in)        │              │
│  click = seek timeline + select detection                                    │              │
│  ┌────────┐ ┌────────┐ ┌────────┐ ┌────────┐ ┌────────┐                     │              │
│  │ ▣ L f58│ │ ▣ L f59│ │ ▣ R f58│ │ ▣ R f61│ │ ▣ R f64│                     │              │
│  └────────┘ └────────┘ └────────┘ └────────┘ └────────┘                     │              │
└────────────────────────────────────────────────────────────────────────────────┴──────────────┘
```

## 2. Top bar (Zone 0) specification

| Element | Behaviour |
|---|---|
| `Event <number> — ● VERIFIED / ○ NOT VERIFIED` (top left) | Verified = every AI detection carries a verdict AND no staged bars remain. Verdicts persist immediately; Save covers staged bars only |
| `▶ Play both` | Plays both cameras on the shared playhead |
| `↻ Loop` | Loops playback of the current segment or full clip |
| `◂ ▸ step` | Frame stepping (±1 frame at 25 fps) |
| Active indicator `[L ●][R ○]` | Click to switch; **selecting a gantt bar or gallery frame switches active side to that detection's side automatically**; active screen bold border; marks apply to active side |
| Play time `0:02.28 / 0:06.00` | Single timeline clock |
| `VLM Validation` | **Spark-class detections only.** Per spark detection: holds / does not hold + one line of evidence. Proposes nothing new. Equipment bars show "not VLM-validated" |
| `ℹ Clip info` | Immediately left of `Next ▸`; opens the metadata popup (§3). Includes derived label readout |
| `Next ▸` | Next unverified event; **if staged bars exist, a confirm dialog offers Save / Discard / Cancel (unsaved-changes guard)** |

## 3. Clip info popup (from `ℹ Clip info`)

```
┌─ Event 488094_right ──────────────────────────────── [✕] ─┐
│ Event ID        488094_right                             │
│ Date            2026-06-25 · Tuen Ma Line · 2 mile       │
│ Context         Overlap section (source folder)          │
│ Media           left mp4 6.0s 25fps · right mp4 6.0s     │
│ Catalog         source_group, sort_key, aliases           │
│ Models          spark-dualhead-v2.1 · yolo-ohl-v1 ·       │
│                 minicpm-v-4.6 (validator, spark-only)    │
│ Metadata        overlay_arc_duration_ms, media_complete  │
│ ── Derived labels ─────────────────────────────────────  │
│ human_label     True Arc   (derived: saved spark bar)     │
│ event verdict   2/2 AI detections verified · 0 staged     │
│ Legacy note     1 classless segment kept from previous    │
│                 review (rendered as ghost on timeline)     │
└──────────────────────────────────────────────────────────┘
```
Legacy events (no class bars, stored `True Arc` from the previous UI): **the stored value is kept, not re-derived** — derivation applies only to bars.

## 4. VLM Validation popover

The VLM **checks the existing spark detections only — it proposes nothing new.**

```
┌─ VLM Validation — spark detections ─────────────── [✕] ─┐
│ 2 spark detections checked:                            │
│ ✓ Excessive spark  L 2.28–2.52s — holds: bright        │
│   isolated arc at the contact point                    │
│ ✗ Normal spark  R 3.10–3.40s — does not hold: no       │
│   visible arc in segment; possible reflection          │
│                                                        │
│ Equipment detections: not VLM-validated                │
│ (out of model competence)                              │
│                                                        │
│ The VLM confirms or challenges detections that are     │
│ already on the timeline. It never adds a new box,     │
│ class, or segment.                                     │
│ [Re-run validation]                                    │
└────────────────────────────────────────────────────────┘
```
Advisory only: never sets a verdict. If it disagrees with an already-✓ detection, the bar keeps its ✓ with a small ⚠ marker — reviewer attention, not a change.

## 5. Selection rules

| Action | Result |
|---|---|
| Event opens | First spark-class AI detection auto-selected; active side becomes that detection's side |
| Click gantt bar | Bar selected; **active side switches to the bar's side**; playhead seeks to bar start |
| Click gallery frame | Timeline seeks to the frame's timestamp; owning detection selected; active side switches |
| Switch active camera manually | Bold border moves; subsequent marks/staged bars apply to the new active side |

## 6. Rendering rules

| Surface | What it shows |
|---|---|
| Video (live) | **Equipment overlays only**, synced to playback. Hold-last-box between the detector's 12 fps samples (no flicker, no interpolation of position). Box coordinates mapped to the **letterboxed video rect**, not the element box. Nothing spark-class is drawn on the video |
| Control timeline | Playhead, selection, **legacy ghost segments** (classless, neutral grey, non-interactive) |
| Gantt (Zone 3) | Bars per class row, **two sub-lanes per row: L top, R bottom**. AI solid + ✓ when verified; human striped-over-AI (same class + side + time overlap); staged dashed; `LS #id` tag clickable; `⟳ pending-sync` state when LS was down at send time |
| Gallery (Zone 4) | Exact inference-frame JPGs, boxes burned in |
| Inspector frame | Same burned-in JPG for the selected detection, zoomable |

## 7. Label Studio lifecycle rules

| Rule | Detail |
|---|---|
| Never blocks | Save always persists locally first. If LS is down, bars show `⟳ pending-sync` and tasks are queued; a Sync button retries |
| Clip trimming | Per segment, **±0.75 s context padding, minimum 2 s total**, clipped to source bounds — never a 6-frame clip |
| Task identity | `task_key` = event + class + side + range hash. Re-saving replaces (delete + create), never duplicates |
| Task location | `project_id + task_id` stored per bar at creation; delete always targets the creation project, even if the dropdown changed |
| Annotated tasks | Edit/revert of a bar whose LS task already has annotations: **no silent delete** — dialog offers keep-both (new task alongside) or explicit confirm to delete |
| Batch import | One Django process imports all staged segments per Save (no per-bar 1.5 s startup) |
| Concurrency | Single-reviewer for the prototype; multi-user record locking is delivered-system scope (known limitation, recorded) |

## 8. Derived labels (no UI element asks these)

| Legacy field | Derived from |
|---|---|
| `human_label` = True Arc | Any saved human bar with class in {Normal spark, Spark, Excessive spark, Yellow flame} |
| `human_label` = No Arc | Saved human bar with class `False detection`, or saved with no spark-class bar |
| `human_label` = Uncertain | Event saved with no human bars at all |
| Legacy events | Stored `human_label` from the previous UI is **kept verbatim**; derivation applies only where class bars exist |
| Event verified badge | Every AI detection carries a verdict AND no staged bars remain |
| Per-detection verdict | correct (✓, reversible, persists immediately) / incorrect → padded trimmed segment sent to LS with `LS #id` tag + deep link |
| ML page / F1 source | Binary arc re-pointed to the **spark detector** (any spark bar = arc), replacing the VLM as the scored model |

## 9. Interaction states

**Adding a human bar (staged, applies to active side).**
```
  ──●━━━━━━━━[▓▓▓▓▓▓]━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
   selection 2.28–2.60 s (LEFT active)  class: [ Excessive spark     ▾ ]
                                       ┌──────────────────────────┐
                                       │ Normal spark             │
                                       │ Spark                    │
                                       │ Excessive spark          │
                                       │ Yellow flame             │
                                       │ Section insulator        │
                                       │ Overlap                  │
                                       │ Neutral section / phase… │
                                       │ False detection          │
                                       └──────────────────────────┘
                                 [ + Add to timeline ]   (Esc cancels)
```

**Next ▸ with staged bars (unsaved-changes guard).**
```
  ┌─ Unsaved staged detections ────────────────────── [✕] ─┐
  │ 2 staged bars will be lost.                           │
  │ [Save first]   [Discard & continue]   [Cancel]        │
  └───────────────────────────────────────────────────────┘
```

**Zoom modal (gallery or inspector frame click).**
```
  ┌──────────────────────────────────────────────────────────────┐
  │  L f58 — 2.28 s                                    [✕ close] │
  │  ┌────────────────────────────────────────────────────────┐ │
  │  │        ┌─────────────────────┐                          │ │
  │  │        │  Excessive spark     │  ← burned-in box + label │ │
  │  │        │  0.97 · base 0.65    │                          │ │
  │  │        └─────────────────────┘                          │ │
  │  └────────────────────────────────────────────────────────┘ │
  │  ◂ prev frame    frame 58 of 251        next frame ▸         │
  └──────────────────────────────────────────────────────────────┘
```

**Empty state (no detections, nothing staged).**
```
  (no detections — select a range above, pick a class, add; or mark False detection and Save)
```

## 10. Class colours (match Label Studio config)

| Class | Colour |
|---|---|
| Normal spark | `#FFC107` amber |
| Spark | `#FF9800` orange |
| Excessive spark | `#F44336` red |
| Yellow flame | `#FFEB3B` yellow |
| Section insulator | `#9C27B0` purple |
| Overlap | `#3F51B5` indigo |
| Neutral section / phase break | `#2196F3` blue |
| False detection | `#5D4037` brown |

Human bars: same colour, CSS striped; staged: dashed outline; AI bars: solid fill, 70% opacity behind stripes; verified AI bars: ✓ badge; sent-for-relabelling: `LS #id` tag; pending-sync: `⟳`.

Styling adapts the existing app: Ant Design components, Kodifly brand `#1677FF`, Plus Jakarta Sans, Pro-layout header and breadcrumb.
