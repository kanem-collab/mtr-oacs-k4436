# Internal huddle — 3 Dec 2026, 12:00 HKT

## Action items (numbered)

| # | Item | Owner | Due |
|---|------|--------|-----|
| 1 | 2 Dec submissions status; draft to Wing Wong if needed | Kane / Leo Yu | |
| 2 | Kick-off meeting minutes: Kane → Leo Yu → Wing Wong | Kane | |
| 3 | OPMS API + sample data from Eunice Ngai | Kane | |
| 4 | Confirm **16 Dec demo = first bi-weekly** (huddle + email Eunice); then ongoing cadence | Kane | |
| 5 | Org chart with names and contacts to MTR | Leo Yu | |
| 6 | 16 Dec System Prototype / MMI demo script | Zuha Umar / Nafis Ul Islam | |
| 7 | Early MMI date commitment to MTR | Kane | |
| 8 | Class definitions draft (1–2 pages + images) → Eunice Ngai | Nafis Ul Islam | |
| 9 | Jira board + epics | Hira Khan | |
| 10 | OACS Google Drive folder + post link in Slack | Hira Khan | |

Discussion bullets cite the appendix only (e.g. `[3.2]`). Same fact is never quoted twice in the body; when handover and kick-off agree, one appendix entry covers both.

---

## 1. 2 Dec submissions status; draft to Wing Wong if needed

**Discuss**

- **What “2 Dec submissions” means:** Three **separate documents**, one shared deadline — **7 days after contract commencement** (PO **25 Nov 2026** → about **2 Dec 2026**):
  1. **Key Personnel** — who is on the job (names/roles/contacts; often CVs); MTR **Approval**.
  2. **Contractor’s Master Programme** — master project schedule / milestones; MTR **Approval**.
  3. **Schedule of Submission** — your proposed dates for *all* other PS §13 deliverables later in the job; MTR **Comment** (not full sign-off like the first two).

  Contract source: [1.1]. Commencement date we’re using: [1.2].
- **Channel programme** records the same three deliverables on **2 Dec** (handover milestone + kick-off action — same pack, not two obligations). [1.3]
- **Kick-off:** MTR expects those three back from Kodifly; Leo Yu reviews before Kane sends. [1.4][1.5]
- **If late:** subject **“draft”** first, then formal to **Wing Wong**. [1.6][1.7]
- **Status:** no copies in repo — confirm sent/pending (Kane / Leo Yu / Slack).

---

## 2. Kick-off meeting minutes: Kane → Leo Yu → Wing Wong

**Discuss**

- **Already on Slack (Henry Wong, 1 Dec):** structured note + formal **Word DRAFT** in repo (`summary.md`, `minutes/…DRAFT.docx`) from Henry’s recording and Nafis Ul Islam’s transcript — **not** the same as minutes **sent to Wing Wong**. [2.1][2.2][2.7]
- **Still open (kick-off action):** Kane fills highlighted gaps in Word → Leo Yu review → Kane emails Wing Wong (drop internal reviewer page). Confirm in meeting: which step is done? [2.1]
- MTR contact split: Eunice Ngai (design); Wing Wong and Eddie Wong (project admin); Wing follows programme and payment only. [2.4]
- Minutes should faithfully capture priority items (early MMI, classes, false-alarm rule, waiting on MTR). [2.5]
- Kane owns in-person / MTR-facing meeting notes going forward (Slack 2 Dec thread). [2.6]
- Contract dates in transcript for minutes accuracy check. [2.3]

---

## 3. OPMS API + sample data from Eunice Ngai

**Discuss**

- **OPMS API:** Has MTR opened it since kick-off? Kane to request **docs, endpoint, auth, and test environment** (EAL connected today; TML/TCL path). [3.2][3.5]
- **If API not ready:** ask for **East Rail OACS platform accounts** and any **sample alarm media** they can share meanwhile. [3.4][3.8]
- **Huddle:** chase **sent or not**, and **target date** from Eunice. [3.7]

---

## 4. Bi-weekly with Eunice Ngai — email first, then first session at 16 Dec demo

**Discuss**

1. **Huddle:** confirm **16 Dec prototype demo** = **first bi-weekly technical** with Eunice Ngai (attendees, duration, who sends invite).
2. **Before 16 Dec:** Kane **emails** Eunice — API/samples (item 3), class defs (item 8), demo logistics — and **ask her to confirm** that session is the **first bi-weekly** and the **ongoing cadence** starts there. [4.1][4.3]
3. At **16 Dec:** run demo + short technical minutes; agree **next bi-weekly** date. Minutes on Drive (item 10). [4.3][4.5]

---

## 5. Org chart with names and contacts to MTR

**Discuss**

- Kick-off action owner Leo Yu; due “next week” from 1 Dec. [5.1]
- Wing Wong request (Leo Yu absent on kick-off call). [5.2]
- Kane’s verbal intro on the call is not the written deliverable. [5.3]
- Channel roster baseline for Leo Yu (not identical to kick-off spoken names). [5.4]
- Kick-off transcript also names delivery team (Nafis, Sarim, Suharom, Helan) — include on org chart if MTR-visible. [5.5]
- No org-chart file in repo yet — agree format (email/phone per PS expectations) and send path (Wing Wong).

---

## 6. 16 Dec System Prototype / MMI demo script

**Discuss**

- Internal run-of-show owners: Zuha Umar / Nafis Ul Islam (distinct from who sends the PS submission pack). [6.1]
- **16 Dec** programme milestone = **Prototype** (handover + kick-off agree). [6.2] [6.3]
- PS §13 label: **System Prototype** (Approval). [6.4]
- Demo content priority: presentable MMI, false-alarm separation, visible workflow; API-fed clips if we have access by then. [6.6]
- Repo prototype: `demo/` WebMMI (verification, queue, dashboard). [6.7]
- PRD success criteria for demo beats (labelling, queue, dashboard). [6.8]
- Four-module narrative for scene order (verification → dashboard → admin → ML). [6.5]
- Script must state live vs mocked (PRD non-goals). [6.9]
- Delivery lead: PK team with Nafis Ul Islam — sync script with build status. [6.10]

---

## 7. Early MMI date commitment to MTR

**Discuss**

- Kane owns MTR-facing date (calendar commitment, not only 16 Dec submission). [7.1]
- Kick-off Kodifly action: tell MTR how soon early MMI can be shown. [7.2]
- Definition: separate false alarms; semi-finished UI acceptable; trends later. [7.3]
- What date Kane commits to MTR (early show vs **16 Dec** prototype). [7.4][7.5]
- Kane role: day-to-day / QA and MTR communication (not sole builder). [7.6]

---

## 8. AI Model Class definitions draft (1–2 pages + images) → Eunice Ngai

**Discuss**

1. Agree **v0 class list** today (identified + false-positive); owner + **date to Eunice Ngai**.
2. **Must include:** East Rail four sparks; **≤10 identified + ≤10 false-positive** (contract); Eunice false-alarm rule; no temp class; IR = B&W low-light. [8.1][8.3][8.5][8.7][8.8]
3. **Must cite contract:** Appendix D (size + OHL equipment vs East Rail size-only). [8.4]
4. Example images — note East Rail exports may be **unverified**. [8.6]
5. Send class-definitions draft to **Eunice by email before 16 Dec**; confirm at **first bi-weekly** (demo session — item 4). [8.2]
6. **After Eunice confirms** definitions → **Nafis** dispatches **labeling** to data annotator (**Helan**); approved doc + Label Studio spec — no bulk label before that. [8.1][5.5]

---

## 9. Jira board + epics

**Discuss**

- Hira Khan owner; huddle outcome = board URL + epic list posted to channel. [9.1]
- Saad (Muhammad Saad Shahid Anwel) assigned project ownership tooling to Hira Khan on 2 Dec Slack thread. [9.4]
- Meetings index: huddle covers Jira/Drive setup. [9.2]
- Suggested epics from programme (align boards to PS milestones). [9.3]
- Repo has no Jira project key yet — decide naming (K4436 / Q115388) and who has admin.

---

## 10. OACS Google Drive folder + post link in Slack

**Discuss**

- Hira Khan to create confidential OACS folder and pin/link in `#mtr-oacs-k4436`. [10.1]
- Same Saad thread as Jira. [10.4]
- Channel already referenced in docs — link post should match handover confidentiality. [10.2] [10.3]
- Folder structure: kick-off minutes, submissions, class-definitions draft, telecon minutes, programme (agree in meeting).

---

## Appendix — sources

Paths relative to repo root. Line numbers refer to the cited file (or note if summarised).

### Item 1

**[1.1]** — `docs/tender/particular_specification_for_q115388.txt` @ 13–25

```
PS §13 — first submissions after commencement:

| Submission | Due | Review |
|------------|-----|--------|
| Key Personnel | 7 days after Commencement of the Works | Approval |
| Contractor's Master Programme | 7 days from Commencement of the Works | Approval |
| Schedule of Submission | 7 days from Commencement of the Works | Comment |
```

**[1.2]** — `docs/contract/programme/handover-2026-11-30.md` @ 15

```
| PO date | 25 Nov 2026 |
```

**[1.3]** — `docs/contract/programme/handover-2026-11-30.md; docs/meetings/external/2026-12-01-kickoff/summary.md` @ 43; 34

```
| **2 Dec** | Key Personnel, Master Programme, Schedule of Submissions |
| All | **2 Dec:** Key personnel, master programme, schedule of submissions. |
```

**[1.4]** — `docs/meetings/external/2026-12-01-kickoff/transcripts/english.md` @ 1827:1835

```
[42:52.240 → 42:54.400] on the Kodifly side, hand back three
[42:54.560 → 42:56.500] items. The first is
[42:57.180 → 42:58.160] Key Personnel
[43:01.400 → 43:02.560] Contract Master Program
[43:02.820 → 43:04.100] and the Schedule Submission.
```

**[1.5]** — `docs/meetings/external/2026-12-01-kickoff/transcripts/english.md` @ 885

```
[16:16.480 → 16:19.160] will be reviewed by Leo first,
```

**[1.6]** — `docs/meetings/external/2026-12-01-kickoff/summary.md` @ 24

```
- **Submissions:** Email with **"draft"** in the subject first, then formal submission for Wing's attention.
```

**[1.7]** — `docs/contract/programme/handover-2026-11-30.md` @ 71

```
| Day-to-day lead | Wing Wong — wingw@mtr.com.hk · 3929 3262 |
```

### Item 2

**[2.1]** — `docs/meetings/external/2026-12-01-kickoff/summary.md` @ 3:3

```
**Status:** DRAFT (Henry Wong, 1 Dec 2026). Kane to fill highlighted gaps in Word; Leo to review; Kane sends to Wing after deleting reviewer notes page.
```

**[2.2]** — `docs/meetings/external/2026-12-01-kickoff/summary.md` @ 11–12

```
| [`minutes/MTR-OACS-kickoff-minutes-1Dec2026-DRAFT.docx`](minutes/MTR-OACS-kickoff-minutes-1Dec2026-DRAFT.docx) | Formal draft minutes |
| [`transcripts/english.md`](transcripts/english.md) | Full English transcript |
```

**[2.3]** — `docs/meetings/external/2026-12-01-kickoff/transcripts/english.md` @ 377–379

```
our official start date is 25 November 2026,
and the completion date is 30 November 2027.
```

**[2.4]** — `docs/meetings/external/2026-12-01-kickoff/summary.md` @ 23

```
- **Contacts:** **Eunice** — design; **Wing** and **Eddie Wong** — project admin; Wing follows programme and payment only.
```

**[2.5]** — `docs/meetings/external/2026-12-01-kickoff/summary.md` @ 19–21

```
- **Priority:** An MMI that separates false alarms. Eunice wants an **early MMI** that pulls clips through the API; **accuracy does not matter** at that stage.
- **False alarm rule (Eunice):** A flash **away** from the point where the pantograph touches the wire is a false alarm.
- **Classes:** Follow the current **East Rail** set. **Temperature detection** is out of scope. **Infrared** means the black-and-white low-light footage.
```

**[2.6]** — `docs/meetings/external/2026-12-01-kickoff/summary.md` @ 47–48

```
- Saad asked Kane to own in-person meeting notes going forward.
- PK team (with Nafis) to lead delivery; Kane provides on-ground support and MTR communication.
```

**[2.7]** — `docs/meetings/external/2026-12-01-kickoff/summary.md` @ 5

```
**Source:** [#mtr-oacs-k4436](https://kodiflylimited.slack.com/archives/C0CMU5VFRE2/p1796126106044079) — built from Henry's recording and Nafis's transcript.
```

### Item 3

**[3.1]** — `docs/contract/programme/handover-2026-11-30.md` @ 77:79

```
MTR had **not** sent production data at channel setup; kick-off listed Eunice to provide account, S3 samples, and OPMS API.
```

**[3.2]** — `docs/meetings/external/2026-12-01-kickoff/transcripts/english.md` @ 1963:1967

```
[45:57.020 → 46:00.740] Actually, there will be an API.
[46:01.560 → 46:05.480] But the API is still waiting for the contract to be ready.
[46:06.200 → 46:08.300] Hopefully it will come this week.
```

**[3.3]** — `docs/meetings/external/2026-12-01-kickoff/transcripts/english.md` @ 1473:1487

```
[32:03.220 → 32:06.660] Also, I'll try, from our S3,
[32:08.640 → 32:10.120] I won't pull much,
[32:10.240 → 32:11.620] because it costs money again.
[32:15.600 → 32:17.840] I'll see how to pull some data
[32:17.980 → 32:19.360] and share it with you.
```

**[3.4]** — `docs/meetings/external/2026-12-01-kickoff/transcripts/english.md` @ 1165:1173

```
[24:19.780 → 24:25.760] Um, this — I suggest, could we open an account
[24:26.020 → 24:29.940] for Kodifly to take a look at our current East Rail Line model's
[24:31.400 → 24:34.320] output results, some examples like that?
[24:34.820 → 24:36.700] But for those, I have to remind you:
[24:36.700 → 24:38.920] not every one of them has been user verified.
```

**[3.5]** — `docs/meetings/external/2026-12-01-kickoff/transcripts/english.md` @ 1977:1979

```
[46:25.420 → 46:27.860] Actually, the Tuen Ma Line and Tung Chung Line don't have it.
[46:28.300 → 46:29.900] The East Rail Line is connected.
```

**[3.6]** — `ai/README.md` @ 177:177

```
| OPMS → cloud | §4.3.2 (import) | Automatic export of data and video from on-prem OPMS console to **MTR Data Studio AWS S3** data lake. |
```

**[3.7]** — `docs/contract/programme/handover-2026-11-30.md` @ 73:73

```
| Design (technical) | Eunice Ngai (per kick-off minutes) |
```

**[3.10]** — `docs/meetings/external/2026-12-01-kickoff/transcripts/english.md` @ 2397–2405

```
[57:12.920 → 57:15.400] When it comes to testing and UAT,
[57:17.260 → 57:21.640] they will also be done in our company Kodifly's testing environment.
[57:23.100 → 57:25.580] And before the whole project wraps up,
[57:26.260 → 57:28.800] we'll move the entire production system
[57:28.800 → 57:32.460] back to the MTR Data Studio platform to run on.
```

**[3.11]** — `docs/meetings/external/2026-12-01-kickoff/transcripts/english.md` @ 507–513

```
[05:02.660 → 05:07.780] some mockup things. We can — and earlier, they were very kind
[05:08.140 → 05:11.340] I mean, colleagues have already given us some data
[05:11.420 → 05:16.000] So actually we can use that data to play around with for now
```

**[3.8]** — `docs/meetings/external/2026-12-01-kickoff/summary.md` @ 41

```
- **Eunice:** East Rail OACS platform account, sample data from S3, OPMS API (expected that week).
```

**[3.9]** — `docs/meetings/external/2026-12-01-kickoff/summary.md` @ 19

```
- **Priority:** An MMI that separates false alarms. Eunice wants an **early MMI** that pulls clips through the API; **accuracy does not matter** at that stage.
```

### Item 4

**[4.1]** — `docs/meetings/external/2026-12-01-kickoff/summary.md` @ 33:33

```
| Kane | Agree **bi-weekly technical telecon** with Eunice; keep short minutes. |
```

**[4.2]** — `docs/meetings/external/2026-12-01-kickoff/transcripts/english.md` @ 2481:2497

```
[59:34.080 → 59:36.500] setting up a bi-weekly telecom meeting?
[59:42.920 → 59:46.040] you'd just talk about the telecom items,
[59:46.200 → 59:48.980] for example, as mentioned just now, what urgent needs you have,
[59:48.980 → 59:50.460] what data sources you need to get,
[59:50.460 → 59:52.940] anything on the MMI design,
[59:58.740 → 59:59.940] that is, the programs for the next two weeks.
```

**[4.3]** — `docs/meetings/external/2026-12-01-kickoff/transcripts/english.md` @ 2503:2507

```
[01:00:10.380 → 01:00:12.400] or will Eunice arrange it?
[01:00:14.160 → 01:00:15.760] I'll arrange it, I'll arrange it.
```

**[4.4]** — `docs/meetings/external/2026-12-01-kickoff/transcripts/english.md` @ 2569:2575

```
[01:01:23.420 → 01:01:25.600] Ah Kane, can you and Eunice coordinate?
[01:01:25.600 → 01:01:28.860] We'll see when that bi-weekly meeting will be.
[01:01:28.860 → 01:01:30.980] Yes, for your telecon you don't need to wait for me.
[01:01:30.980 → 01:01:32.280] You can sort out the telecon amongst yourselves.
```

**[4.5]** — `docs/meetings/external/2026-12-01-kickoff/transcripts/english.md` @ 2515:2519

```
[01:00:21.620 → 01:00:23.800] I'd attend on an optional basis,
[01:00:25.120 → 01:00:28.080] and also help write the simple meeting minutes,
[01:00:28.300 → 01:00:29.000] just a few sentences.
```

### Item 5

**[5.1]** — `docs/meetings/external/2026-12-01-kickoff/summary.md` @ 30:30

```
| Leo | Send org chart with names and contacts (next week). |
```

**[5.2]** — `docs/meetings/external/2026-12-01-kickoff/transcripts/english.md` @ 255:259

```
[06:12.400 → 06:15.280] give us your org chart,
[06:15.660 → 06:19.220] with everyone's details and contacts in it, and give it to us.
[06:21.400 → 06:24.340] Hand it over to us next week.
```

**[5.3]** — `docs/meetings/external/2026-12-01-kickoff/transcripts/english.md` @ 851:855

```
[15:11.220 → 15:15.480] Organization Chart. On our Kodifly side, Leo will be
[15:18.920 → 15:24.960] And I'm Kane; I'm responsible for keeping full track of the day-to-day progress and taking on the QA role.
```

**[5.4]** — `docs/contract/programme/handover-2026-11-30.md` @ 58:65

```
## Kodifly team (channel)

| Role | Person |
|------|--------|
| PM | Leo Yu |
| Day-to-day / QA lead | Kane |
| Project coordination | Hira Khan |
| Finance | Muhammad Saad Shahid Anwel |
```

**[5.5]** — `docs/meetings/external/2026-12-01-kickoff/transcripts/english.md` @ 861:873

```
[15:38.900 → 15:41.660] delivery team. For our AI part there's Navis,
[15:41.660 → 15:43.000] on the ML side there's Sarim,
[15:43.620 → 15:45.700] for frontend and backend there's Suharom,
[15:45.700 → 15:48.760] and for labeling there's Helan following up on it.
```

### Item 6

**[6.1]** — (this huddle) action items table row 6 — owners Zuha Umar / Nafis Ul Islam

**[6.2]** — `docs/contract/programme/handover-2026-11-30.md` @ 45:45

```
| **16 Dec** | Prototype |
```

**[6.3]** — `docs/meetings/external/2026-12-01-kickoff/summary.md` @ 36:36

```
| All | **16 Dec:** Prototype. |
```

**[6.4]** — `docs/tender/particular_specification_for_q115388.txt` @ 35:37

```
15 days before the commencement of the
System Prototype       design and development for the Delivered             Approval
```

**[6.5]** — `docs/meetings/external/2026-12-01-kickoff/transcripts/english.md` @ 761:783

```
[12:41.280 → 12:43.580] the WebMMI has 4 modules
[12:53.560 → 12:55.720] pull up some alarms to look at
[12:58.360 → 13:00.460] The second is the dashboard
[13:02.200 → 13:04.100] The third is App admin
```

**[6.6]** — `docs/meetings/external/2026-12-01-kickoff/summary.md` @ 19

```
- **Priority:** An MMI that separates false alarms. Eunice wants an **early MMI** that pulls clips through the API; **accuracy does not matter** at that stage.
```

**[6.7]** — `demo/README.md` @ 1–8

```
# Demo (WebMMI prototype)
Local **OACS WebMMI** and deploy helpers.
- `app/` — React + Express demo (verification, queue, dashboard, VLM/YOLO hooks)
```

**[6.8]** — `docs/prd.mdc` @ 541–550

```
## Success Criteria For Demo
(list of demo acceptance bullets in file)
```

**[6.9]** — `docs/prd.mdc` @ 23–31

```
## Non-Goals For Demo
(list in file — no production AWS, no real Data Studio API, etc.)
```

**[6.10]** — `docs/meetings/external/2026-12-01-kickoff/summary.md` @ 48

```
- PK team (with Nafis) to lead delivery; Kane provides on-ground support and MTR communication.
```

### Item 7

**[7.1]** — (this huddle) action items table row 7 — owner Kane

**[7.2]** — `docs/meetings/external/2026-12-01-kickoff/summary.md` @ 32:32

```
| Kodifly | Tell MTR how soon we can show the **early MMI**. |
```

**[7.3]** — `docs/meetings/external/2026-12-01-kickoff/transcripts/english.md` @ 485:497

```
[04:12.260 → 04:16.780] at this moment we're actually not too concerned about it
[04:25.700 → 04:28.940] that can display those arcing clips
[04:35.000 → 04:41.340] I hope this part can come out as a semi-finished product to look at sooner
```

**[7.4]** — `docs/contract/programme/handover-2026-11-30.md` @ 45:45

```
| **16 Dec** | Prototype |
```

**[7.5]** — `docs/meetings/external/2026-12-01-kickoff/transcripts/english.md` @ 417:429

```
[09:15.660 → 09:18.040] first milestone
[09:18.400 → 09:21.480] get something produced as soon as possible
[09:21.880 → 09:24.280] If you really want to see it earlier, then take a look
[09:24.460 → 09:26.280] Now is the right time
```

**[7.6]** — `docs/contract/programme/handover-2026-11-30.md` @ 63:63

```
| Day-to-day / QA lead | Kane |
```

**[7.7]** — `docs/meetings/external/2026-12-01-kickoff/summary.md` @ 41

```
- **Eunice:** East Rail OACS platform account, sample data from S3, OPMS API (expected that week).
```

### Item 8

**[8.1]** — `docs/meetings/external/2026-12-01-kickoff/summary.md` @ 31:31

```
| Kodifly | 1–2 page **class definitions** with example images for MTR users to agree before training. |
```

**[8.2]** — `docs/meetings/external/2026-12-01-kickoff/transcripts/english.md` @ 1101:1102

```
[22:31.120 → 22:34.420] You really need to be very clear about the definition of each class.
```

**[8.3]** — `docs/meetings/external/2026-12-01-kickoff/transcripts/english.md` @ 735:737

```
[11:33.840 → 11:38.780] The four photos above follow the four archetypes from the East Rail side
[11:39.020 → 11:41.960] The first one is normal spark, spark, excessive spark, and yellow flame
```

**[8.4]** — `ai/README.md` @ 61:61

```
| Equipment context | §5.5.5, **App. D** | Spark type uses **OHL equipment** (incl. transition element, insulator, overlap, etc.). **EAL:** size only. **OACS:** size **and** equipment; **NormalSpark** includes small spark not covering OHL **or** normal-sized spark **near** OHL. **User-uploaded mapping table**, landmark section, detection. |
```

**[8.5]** — `ai/README.md` @ 12:12

```
Working taxonomy below until Employer / Engineer approval of design and submissions (§4.1.1, §4.1.2, §13). PS §3.3.19: **≤10 identified data classes**, **≤10 false-positive classes**.
```

**[8.6]** — `docs/meetings/external/2026-12-01-kickoff/transcripts/english.md` @ 1172:1173

```
[24:36.700 → 24:38.920] not every one of them has been user verified.
```

**[8.7]** — `docs/meetings/external/2026-12-01-kickoff/summary.md` @ 21

```
- **Classes:** Follow the current **East Rail** set. **Temperature detection** is out of scope. **Infrared** means the black-and-white low-light footage.
```

**[8.8]** — `docs/meetings/external/2026-12-01-kickoff/summary.md` @ 20

```
- **False alarm rule (Eunice):** A flash **away** from the point where the pantograph touches the wire is a false alarm.
```

### Item 9

**[9.1]** — (this huddle) action items table row 9 — owner Hira Khan

**[9.2]** — `docs/meetings/README.md` @ 8:8

```
| 2026-12-03 | Internal | PK delivery huddle (12:00 HKT) | Submissions, 16 Dec prototype, **class definitions v0**, labelling path, MTR blockers, Jira/Drive | [`internal/2026-12-03-huddle/`](internal/2026-12-03-huddle/agenda.md) |
```

**[9.3]** — `docs/contract/programme/handover-2026-11-30.md` @ 43:49

```
| **2 Dec** | Key Personnel, Master Programme, Schedule of Submissions |
| **9 Dec** | Safety, Quality and Reliability Plans |
| **16 Dec** | Prototype |
| **23 Dec** | TML system design complete |
| 13 Jan | TML development |
| 3 Feb | TML integrated |
| 7 Apr | TCL |
```

**[9.4]** — `docs/meetings/external/2026-12-01-kickoff/summary.md` @ 49

```
- Hira to drive action plan, Drive folder, Jira board (project ownership per Saad).
```

### Item 10

**[10.1]** — (this huddle) action items table row 10 — owner Hira Khan

**[10.2]** — `docs/meetings/README.md` @ 3:4

```
MTR OACS meeting notes and agendas. Source thread: [#mtr-oacs-k4436](https://kodiflylimited.slack.com/archives/C0CMU5VFRE2).
```

**[10.3]** — `docs/contract/programme/handover-2026-11-30.md` @ 5:5

```
**Confidential — Kodifly / MTR internal only.**
```

**[10.4]** — `docs/meetings/external/2026-12-01-kickoff/summary.md` @ 49

```
- Hira to drive action plan, Drive folder, Jira board (project ownership per Saad).
```

