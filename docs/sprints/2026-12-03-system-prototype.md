# Sprint

| | |
|--|--|
| **Window** | 3 Dec → 16 Dec 2026 |
| **MTR** | System Prototype demo **16 Dec** (planned first bi-weekly with Eunice Ngai) |
| **Internal freeze** | **11 Dec EOD HKT** — demo runs end-to-end on local clips; **AI model classes taxonomy** doc sent; Kane’s email to Eunice sent |
| **12–15 Dec** | Bug fixes, practice demo, script edits only |

**Outcome:** Alarm queue → open clip → pick labels from agreed class list → on-screen model suggestion from demo-rules → dashboard updates. Written note on what uses real data, what is faked, what needs MTR.

---

# Epics

| Epic | SP | Owner | What this actually is |
|------|-----|--------|------------------------|
| **E1 — MTR email & submissions** | 11 | Kane | 2 Dec pack, kick-off minutes to Wing Wong, email Eunice (API, samples, 16 Dec + bi-weekly) |
| **E2 — AI model classes taxonomy** | 9 | Nafis Ul Islam | Identified + false-positive categories for model and MMI, images, justification; **Eunice confirms**; if no reply by **Mon 8 Dec**, we proceed on the sent v0 for UI, Label Studio, and v1 training |
| **E3 — Demo WebMMI** | 20 | Zuha Umar (+ Nafis for catalog + demo suggestion) | `demo/` ready for 16 Dec demo |
| **E4 — Sample video for demo** | 5 | Nafis Ul Islam, Kane | List alarm clips we have; demo plays those files only |
| **E5 — Jira board** | 2 | Hira Khan | OACS board has epics/tickets below; URL in Slack |
| **E6 — Model development (from 9 Dec)** | 21 | Nafis Ul Islam | Event catalog, splits, baselines, training scripts, and **v1 model trained on every class** in the taxonomy (identified + false-positive). Done when inference runs in the demo path; metric log for sanity, no F1 gate this sprint. |
| | **47** | | E1–E5 |
| | **68** | | E1–E6 |

**Google Drive:** one job under **E1-5** — create confidential folder, add editors, post link in `#mtr-oacs-k4436`. Drafts stay in git until then.

---

# Tickets

### E1 — MTR email & submissions

| # | SP | Ticket | Done when |
|---|-----|--------|-----------|
| E1-1 | 2 | 2 Dec pack | Key Personnel, Master Programme, Schedule of Submissions — sent or draft to Wing Wong (Leo Yu review if needed) |
| E1-2 | 3 | Kick-off minutes | Kane → Leo Yu → Wing Wong; reviewer page removed |
| E1-3 | 2 | Email Eunice Ngai | OPMS API, platform/samples, IR video gap, ask her to confirm 16 Dec is first bi-weekly |
| E1-4 | 2 | What we show 16 Dec | Short note: real vs faked vs waiting on MTR |
| E1-5 | 2 | OACS Google Drive (if missing) | Create folder, add Kane/Hira/Nafis (+ others who need edit), post link — skip if done |

### E2 — AI model classes taxonomy

| # | SP | Ticket | Done when |
|---|-----|--------|-----------|
| E2-1 | 5 | Taxonomy v0 document | East Rail four sparks + false-positive set (contract ≤10+10); Eunice false-alarm rule; Appendix D equipment note; example frame per class + justification |
| E2-2 | 1 | Send to Eunice Ngai | Kane’s email or follow-up; ask her to confirm; copy in repo; PDF to Drive when E1-5 done |
| E2-3 | 3 | Label Studio project | Config matches taxonomy v0; bulk annotation opens on **Eunice confirm** or **Mon 8 Dec** (whichever comes first) |

### E3 — Demo WebMMI

| # | SP | Ticket | Done when |
|---|-----|--------|-----------|
| E3-1 | 3 | UI fix list | Repo + Kane Slack notes — only what 16 Dec needs |
| E3-2 | 8 | Demo UI | Nav, queue, verification; label dropdowns match taxonomy v0 |
| E3-3 | 5 | Model suggestion on screen | User sees a predicted class on the clip; demo-rules through **11 Dec**; then wire **E6-4 v1** multi-class output when trained |
| E3-4 | 2 | Demo script | 5–10 min steps, who clicks what |
| E3-5 | 2 | Practice demo **11 Dec** | Full run once; bug list |

### E4 — Sample video for demo

| # | SP | Ticket | Done when |
|---|-----|--------|-----------|
| E4-1 | 2 | Clip inventory | Drive/git list; colour vs IR; line; OK for demo Y/N |
| E4-2 | 3 | Demo catalog | App demo uses inventory clips only |

### E5 — Jira board

| # | SP | Ticket | Done when |
|---|-----|--------|-----------|
| E5-1 | 2 | Board matches this doc | Epics E1–E6; tickets; blocked-by links; OACS URL in `#mtr-oacs-k4436` |

### E6 — Model development (starts **week of 9 Dec**)

E6-1 and E6-2 need **E4-1** + **E2-1** (complete identified + false-positive list for v1). **E6-4** needs **E2-2** sent + labels per class (Helan); same **Mon 8 Dec** rule — train on Kodifly v0 if Eunice is silent. See `ai/pipeline/README.md`.

| # | SP | Ticket | Done when |
|---|-----|--------|-----------|
| E6-1 | 3 | Event catalog + splits | Run `build_event_catalog.py` on inventory; train/val/test split by line/date; list bad media |
| E6-2 | 3 | Baseline + reproduce | Brightness/duration baseline; match YOLO/ViViT numbers in `ai/pipeline/MODELS.md` on fixed eval set |
| E6-3 | 5 | Training pipeline | Multi-class head for full taxonomy; VL both views; predictions export in `event_id` format for `demo/app/server` |
| E6-4 | 8 | Train v1 (all taxonomy labels) | One model covering **every** identified + false-positive class in E2-1; trained on human-reviewed labels; basic metric log only (accuracy not a gate this sprint) |
| E6-5 | 2 | IR training plan | Which events have IR; full IR training ticket after E1-3 / samples |

---

# Dependencies

### Critical path (16 Dec demo)

```
E4-1 Clip inventory
    → E2-1 AI model classes taxonomy v0
          → E4-2 Demo catalog
          → E3-2 Demo UI
                → E3-3 Model suggestion on screen (demo-rules)
                      → E3-4 Demo script
                            → E3-5 Practice demo (11 Dec)
```

### Taxonomy gate (Eunice)

Send **E2-2** by **Fri 5 Dec** (with Kane’s mail). **Eunice confirm** locks the list. **No reply by Mon 8 Dec 12:00 HKT** → Kodifly v0 is the working list for **E2-3**, **E3-2**, **E6-4**; note in repo when we switch.

### Other links

| Ticket | Needs |
|--------|--------|
| E3-1 | Repo access; class names after E2-1 |
| E2-3 | E2-1; open on confirm or Mon 8 Dec |
| E2-2 | E2-1; Drive optional until E1-5 |
| E1-4 | E3-4, E4-1 |
| E1-3 | E4-1; attach E2-2 when ready |

### Model development (E6)

```
E4-1 + E2-1 → E6-1 → E6-2 → E6-3
E2-2 sent (+ confirm or Mon 8 Dec) → labels → E6-4
E4-1 / E1-3 → E6-5
```

E6-1 / E6-2 from **9 Dec** (catalog and baselines). E6-4 is the post–**11 Dec** training slice once labels exist.

### Parallel with demo

E1-1, E1-2, E1-5, E5-1 — start 3–4 Dec.

### Later

OPMS live feed (after E1-3) · 9 Dec safety/quality/reliability plans · false-positive class training after taxonomy settled · contract verification runs · Kane’s extra dashboard pages.

---

**Source:** [meeting_summary.md](../meetings/internal/2026-12-03-huddle/meeting_summary.md) · [agenda.md](../meetings/internal/2026-12-03-huddle/agenda.md) · [3 Dec huddle](../meetings/internal/2026-12-03-huddle/README.md)