# Internal huddle — 3 Dec 2026, 12:00 HKT

**Purpose:** Align PK/Kane/Hira on 2 Dec submissions, 16 Dec prototype, roles, MTR blockers, and Jira/Drive.

**Attendees (expected):** Hira Khan, Kane, Nafis Ul Islam, Zuha Umar (+ Hassan / PK as needed)  
**Context:** [#mtr-oacs-k4436](https://kodiflylimited.slack.com/archives/C0CMU5VFRE2) — Saad asked for PK-led delivery, Jira/Drive, and clarity after kick-off (2 Dec thread).

**Goal:** One shared picture of **submissions status**, **16 Dec prototype**, **roles**, and **MTR dependencies** — leave with owners and dates.

---

## Agenda (60 min max)

| # | Topic | Time | Outcome |
|---|--------|------|---------|
| 1 | **Submissions fire drill** — 2 Dec pack (key personnel, master programme, schedule of submissions): sent or not? If late, who drafts today and to Wing by when? | 10m | Confirmed status + next email (draft vs formal) |
| 2 | **Kick-off minutes to MTR** — DRAFT in repo; Kane gaps / Leo review / send to Wing | 5m | Owner + target send date |
| 3 | **16 Dec prototype scope** — What MTR sees: early WebMMI + stub AI suggestion, not contract F1. Align on modules (queue, clip review, false/true, export labels) | 15m | Written one-pager “prototype = …” for Kane/Eunice |
| 4 | **Technical workstream (PK + Nafis)** — Class definitions doc (1–2 pp + images), demo path (`demo/app`), catalog/data until OPMS API | 10m | Nafis/Zuha tasks + deadline before Eunice sign-off |
| 5 | **MTR blockers** — OPMS API, S3, EAL platform login, John equipment map, Wing distro list. Who chases Eunice/Wing? | 5m | Kane chase list + update channel weekly |
| 6 | **9 Dec & 23 Dec** — Safety/Quality/Reliability plans (9th); TML system design (23rd). Who writes what; ML sections for Nafis | 5m | Outline owners |
| 7 | **Ops** — Central Drive, Jira project/board, naming, confidential handling (Saad/Hira) | 10m | Links in Slack channel when live |
| 8 | **Standing rhythm** — Bi-weekly tech with Eunice (Kane); internal weekly sync; 4-week rolling programme | 5m | Calendar holds |

---

## Proposed action items (assign in meeting)

### Programme / MTR (Kane / Hira / Leo)

- [ ] Confirm **2 Dec submissions** status; if outstanding, complete **draft** emails to Wing today.
- [ ] **Kick-off minutes:** Kane complete Word draft → Leo review → send Wing (delete reviewer page).
- [ ] Email Eunice (cc Wing as needed): **data request** — OPMS API spec, S3 sample access, EAL OACS login, timeline.
- [ ] Schedule **bi-weekly technical** with Eunice; template for short minutes.
- [ ] Leo: **org chart** with contacts (kick-off action, due ~next week).

### Prototype / MMI (Zuha + Nafis + Kane)

- [ ] Agree **16 Dec demo script** (5–10 min walkthrough): alarm list → clip → AI suggestion (stub OK) → human false/true → save label.
- [ ] Document **early MMI date** we can commit to MTR (ingest: upload/catalog until API lands).
- [ ] Kane: customer-facing wording — “workflow prototype; model accuracy is phase 2.”

### ML / classes (Nafis)

- [ ] Draft **class definitions** (East Rail set + Eunice “flash away from contact = false”) with 2–3 example frames each — route to Eunice for sign-off before training.
- [ ] Keep **ai/TODO.md** aligned with prototype (catalog OK; production F1 blocked on MTR schema + data).

### Ops (Hira + Hassan)

- [ ] **Jira board** + epics: Submissions, Prototype 16 Dec, MTR data, System design 23 Dec, ML.
- [ ] **Google Drive** root for OACS; link in Slack; tender + minutes already in git under `docs/`.
- [ ] Confirm **contract key personnel** names match what was/will be submitted.

---

## Decisions to capture (fill in during meeting)

| Decision | Owner | Notes |
|----------|--------|-------|
| 2 Dec submissions status | | |
| Prototype scope sign-off | | |
| Class doc due date | | |
| Jira / Drive URLs | | |
| Next internal sync | | |

---

## Reference (repo)

- Contract handover: [`docs/contract/programme/handover-2026-11-30.md`](../../contract/programme/handover-2026-11-30.md)
- Kick-off summary: [`../../external/2026-12-01-kickoff/summary.md`](../../external/2026-12-01-kickoff/summary.md)
- Demo: `demo/app` · ML: `ai/README.md`