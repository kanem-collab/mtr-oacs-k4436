# MTR follow-up — Classes · Model (by action type)

**Sources:** David Kan email (15 Dec 2026); bi-weekly transcript (15 Dec 2026).  
**Attribution:** [David Kan — email], [David Kan — meeting], [Eunice Ngai — meeting], [Edwin — meeting].

### Glossary (plain language — use these in client docs)

MTR runs two kinds of overhead traction hardware. Your class rules must say **which system** the clip is on.

| Short form | Full form | What it means in practice |
| --- | --- | --- |
| **OCS** | **Overhead Catenary System** | Traditional **tensioned contact wire** (plus messenger/auxiliary wires). Edwin: “single contact wire” look on many Tuen Ma / legacy shots. Equipment (section insulator, overlap, neutral section) **looks different** here than on rigid rail. |
| **ORCR** | **Overhead Rigid Conductor Rail** | **Rigid aluminium conductor profile** with a grooved **contact wire** in the bottom (no tensioning weights). Used on many tunnel extensions; Tuen Wan Line retrofit references this. Edwin: “soft wire” / aluminium block in the wire, guidewheels, rectangular scars in video. |
| **OCR** (meeting speech) | Usually **ORCR** | In the 15 Dec transcript, “OCR” is informal/speech-to-text for the **same rigid-rail system** as ORCR — not a third system. Prefer **Overhead Rigid Conductor Rail (ORCR)** in writing. |
| **RCR** (meeting speech) | Likely **ORCR** | Edwin/David also said “RCR overlap” / “RCR phase break”; treat as **Overhead Rigid Conductor Rail (ORCR)** unless MTR sends a different written expansion. |
| **SI** | **Section insulator** | Insulated break in the **contact wire** (pantograph stays on the wire across it). |
| **NS** | **Neutral section** | Unpowered gap between sections fed from different electrical zones. In MTR mapping tables, **NS** is also an **equipment ID prefix** (e.g. neutral-section asset `id_521236`). |
| **Phase break** | **Phase break (neutral transition)** | On **ORCR**, often the same operational problem as “neutral section”: where phases/systems change. David’s email ties **phase break** to **left–right–left–right–left** busbar/wire layout over frames. |
| **Overlap** | **Overlap (contact-wire transfer)** | Stretch where the pantograph moves between two parallel contact-wire runs. **Definition differs** on Overhead Catenary System vs Overhead Rigid Conductor Rail. |
| **L–R / L–R–L–R–L** | **Left vs right side (along the clip)** | Edwin/David: **standard overlap** ≈ alternating **left then right** wire/busbar once per step along the train movement; **ORCR phase break** ≈ **five** steps **left–right–left–right–left** — needs **multiple frames**, not one still. |
| **OPMS** | **Overhead Line — Pantograph Monitoring System** | On-train roof cameras + alarms; source of five-second clips. |
| **OEM duration** | **Original equipment manufacturer arc duration** | Duration OPMS already computes; Edwin asked how your **Arc — short duration** / **Arc — long duration** classes relate to that. |
| **MMI** | **Man–machine interface** | Reviewer dashboard (alarm queue, verification). |
| **OSD** | **On-screen display** | Telemetry burned into the top of OPMS video (station, chainage, etc.). |
| **Chainage** | **Linear location along the track** | Distance along the line (UP track / DOWN track); used with MTR’s equipment mapping table. |
| **RF-DETR** | **RF-DETR detector** | Production object detector in kick-off (with **DINOv2** visual encoder). |
| **DINOv2** | **DINOv2 visual encoder** | Backbone/encoder inside the kick-off detector; David refers to “Dyno/DINO” in speech. |
| **ROI** | **Region of interest** | Image area scored for arc/spark (ideally pantograph + contact patch, not the whole roof). |
| **TML / TCL** | **Tuen Ma Line / Tung Chung Line** | Contract pilot lines. |
| **EAL** | **East Rail Line** | Existing reference OACS; sample clips Eunice mentioned (~60% accuracy). |
| **PS** | **Particular Specification** | Contract technical spec (class counts, F1 gates). |

---

### Counts (84 line-items across Classes + Model)

| Type | Classes | Model | **Total** |
| --- | ---: | ---: | ---: |
| **TO CHANGE** | 22 | 2 | **24** |
| **TO ADD** | 13 | 21 | **34** |
| **Confirm · explain · validate** | 12 | 14 | **26** |

**Confirm · explain · validate** = written confirmation, methodology explanation, metrics as training proceeds, joint agreement with MTR, cadence/process, or **MTR-side** follow-up — not an explicit repo/doc/label fix by you alone.

---

## Part 1 — Classes

### TO CHANGE (wrong or outdated — fix explicitly)

1. **Figure + caption** for **Overhead Catenary System neutral section**, equipment id **`id_521236`** (PDF §2.7): label assembly **Neutral section**, not single **Section insulator**. [David Kan — email]

2. **Definitions + figures + training labels:** separate **Section insulator** vs **Overhead Catenary System neutral section** (stop mixing; fix sample images). [David Kan — email] [Edwin — meeting]

3. **Taxonomy text:** **Overhead Catenary System neutral section** = **two consecutive section insulators** in sequence; rules must forbid single-frame neutral = one section insulator. [David Kan — email] [Edwin — meeting]

4. **Taxonomy text:** split **Overhead Catenary System** vs **Overhead Rigid Conductor Rail** behaviour for overlap, neutral section, phase break, section insulator (same class names, different rules). [Edwin — meeting]

5. **Taxonomy text:** **Overhead Catenary System overlap** vs **Overhead Rigid Conductor Rail overlap** — two definitions, not one. [Edwin — meeting]

6. **Taxonomy scope:** equipment classes only for **contact wire** (what the pantograph touches); narrow wording so you do not over-claim unrelated overhead structure. [Edwin — meeting]

7. **Taxonomy text:** **transmission element** — state not detector-trained; mapping table / rules only. [Edwin — meeting]

8. **Taxonomy text:** **Overhead Rigid Conductor Rail** neutral section / phase break vs **Overhead Catenary System** neutral section where visuals differ. [Edwin — meeting]

9. **Taxonomy + labels** for **Overhead Rigid Conductor Rail neutral section**, equipment id **`id_493317`:** **phase break** (left–right–left–right–left along the clip), not **overlap** (left–right only). [David Kan — email] [Edwin — meeting]

10. **Duration classes 8–9:** taxonomy v0 assigns **150 ms** short/long on arc-timeline primary segment (250 ms gap merge, 0.45 score); document how that relates to **Pantograph Monitoring System overlay duration** when accepted in MMI. [Edwin — meeting]

11. **Event aggregation rules:** multiple flashes same scope — document MTR preference for **one classified event** where possible. [Edwin — meeting]

12. **Man–machine interface / taxonomy copy:** **layered record** (spark types 1–4, equipment 5–7, duration 8–9, residual 10) — fix confusing single “class number” presentation. [Edwin — meeting]

13. **Spark tiers 1–4:** document **how thresholds** are set (comparative / model — whatever you actually use). [Edwin — meeting]

14. **False positive Star (3.5):** revise definition/examples for Hong Kong (**spotlight** vs star); reduce East Rail Line–only star imagery. [Edwin — meeting]

15. **Section insulator “diamond” / mis-framed arcing row:** fix class table + framework diagram placement → **Section insulator** context, not wrong residual bucket. [Edwin — meeting]

16. **Assignment criteria:** pantograph-only arc vs arc at equipment. [Edwin — meeting]

17. **Taxonomy narrative:** Eunice **false-alarm rule** (flash away from pantograph–contact-wire contact point). [Eunice Ngai — meeting]

18. **False-positive §3.9 Glare/reflection:** align wording with excluding non-contact bright regions. [David Kan — email, item 3]

19. **Regenerate class PDF** and sync `oacs-ai-taxonomy-v0-client-report.md`, images, `ai/oacs_taxonomy.py`, Label Studio config after content fixes above. [David Kan — email] [Edwin — meeting]

20. **Audit + correct** curated labels / demo samples (section insulator, neutral section, Overhead Catenary System vs Overhead Rigid Conductor Rail overlap, phase break), including **521236**, **493317**. [David Kan — email] [Edwin — meeting]

21. Incorporate **all 15 Dec class corrections** before freezing bulk labelling (content pass on v0 doc). [David Kan — email, intro] [Edwin — meeting]

22. **Overhead Rigid Conductor Rail labelling rules** (single-wire look, aluminium hardware, **system tag per clip**). [Edwin — meeting]

### TO ADD (new scope — capabilities, data, or product)

1. **Ingest MTR mapping table** (equipment neutral-section ids, **Overhead Catenary System vs Overhead Rigid Conductor Rail**, chainage, equipment id) for **equipment naming** on alarms. [Edwin — meeting]

2. **Resolve equipment on clip** using chainage + **distance from previous station** + mapping (e.g. 300 m / D123641 vs D12394). [David Kan — meeting] [Edwin — meeting]

3. **Adopt MTR chainage conventions** (UP track / DOWN track, tensioning diagrams, Wu Kai Sha → Ma On Shan). [Edwin — meeting]

4. **Process for 200+ overlap rows** in mapping (when Edwin provides updates). [Edwin — meeting]

5. **Decide and document Hong Kong path:** video detection + landmark vs mapping-only on man–machine interface. [Edwin — meeting]

6. **Verification UI:** after verify, show whether **human-approved class was correct** (class-quality view). [Eunice Ngai — meeting]

7. **Retrain curation:** policy to **skip oversampling normal spark**; queue **atypical** frames until **~8–10** similar. [Eunice Ngai — meeting]

8. **Per-class dataset thin/split** for retrain (e.g. excessive spark vs yellow flame) without full-dataset retrain. [David Kan — meeting] [Eunice Ngai — meeting]

9. **Label Studio / verify:** **Incorrect → Send to Label Studio** (end-to-end if still partial). [Eunice Ngai — meeting]

10. **Label Studio:** editable boxes + **submit with no box** for false detection (production-harden if demo-only). [Eunice Ngai — meeting]

11. **Full 10 identified + 10 false-positive** labels in labelling UI (after MTR confirms list). [Eunice Ngai — meeting]

12. **Overhead Rigid Conductor Rail overlap review:** track Edwin’s further overlap comments when he sends them. [Edwin — meeting]

13. **Duration class inputs:** pipeline must use **artificial-intelligence arc timing on full clip** (if not already wired everywhere) for classes 8–9. [Edwin — meeting] [Kane Mak — meeting]

### Confirm · explain · validate

1. **Confirm production class list** with MTR (identified + false-positive); you are **waiting on their confirmation** as well as publishing fixes. [David Kan — email, intro] [Kodifly draft reply]

2. **Overhead Catenary System single-contact-wire clips:** section insulator detection is acceptable to MTR on typical footage (Edwin: no problem on those). [Edwin — meeting] — *acknowledge in class guide, no definition flip.*

3. **Validate duration threshold** (**150 ms** in taxonomy v0) and flash-count rules (**250 ms** merge) with MTR; adjust in MMI if needed. [Edwin — meeting]

4. **State in writing** that duration timing uses **full-clip AI**, not peak frame only (confirm existing design). [Edwin — meeting] [Kane Mak — meeting]

5. **Resend** revised class PDF when TO CHANGE items are done (transmittal, not new content). [David Kan — email]

6. Edwin **will add** overlap feedback and **will update** large overlap mapping **later** (MTR-owned timing). [Edwin — meeting]

7. Edwin **will share** tensioning/mapping materials **for joint study** (receive + confirm format). [Edwin — meeting]

8. **Particular Specification framing:** up to **10 + 10** classes (kick-off/email) — confirm you remain within contract scheme. [David Kan — email]

9. **Glare false-positive** ties to model region of interest (class doc cross-reference only until TO CHANGE #18 done). [David Kan — email]

10. **Bulk labelling gate:** do not scale Label Studio until list confirmed + TO CHANGE doc pass done. [Eunice Ngai — meeting] [David Kan — email]

11. **Class list incorporates** MTR operational language (neutral section = two section insulators, etc.) — validate with them on resend. [David Kan — email] [Edwin — meeting]

12. **Mapping + chainage** accuracy — MTR offers location data if you are confident using chainage (readiness check, not a doc edit). [Edwin — meeting]

---

## Part 2 — Model

### TO CHANGE (fix wrong implementation or misleading demo vs committed design)

1. **Stop presenting YOLO as production path** in comms/demos; align all external material with **RF-DETR + DINOv2** kick-off. [David Kan — email] [Kodifly draft reply]

2. **Architecture / strategy docs** that still describe demo-only YOLO boxes as delivery **region of interest** — rewrite to **RF-DETR** (+ instance segmentation per email item 3). [David Kan — email] [David Kan — meeting]

### TO ADD (new engineering, integrations, deliverables)

1. **Email + doc pack:** explain **15 Dec YOLO** vs kick-off **RF-DETR / DINOv2** (session-only retrain demo). [David Kan — email]

2. **Updated machine learning architecture** (diagram + narrative) before next bi-weekly. [David Kan — email]

3. **Implementation methodology** (how email items 2a, 2b, and 3 are met in training and inference). [David Kan — email]

4. **Validation reporting** as training runs: **F1 per alarm**, **mean average precision per class**, arc **timing** vs human marks (kick-off table). [David Kan — email]

5. **Temporal model design** for **Overhead Catenary System neutral section** (two section insulators in sequence; **DINOv2** features across frames). [David Kan — email]

6. **Temporal model design** for **Overhead Rigid Conductor Rail phase break** vs overlap on equipment id **`id_493317`**. [David Kan — email] [David Kan — meeting]

7. **RF-DETR instance segmentation:** pantograph + **contact area**, frame-by-frame region of interest before arc / spark tier. [David Kan — email]

8. **Design:** region of interest / logic to drop **sun, glare, window reflections** from arc scoring. [David Kan — email] [David Kan — meeting] [Edwin — meeting]

9. **User interface / API:** show **tighter pantograph region of interest** (segmentation/contour), not only full-panel YOLO box. [David Kan — meeting]

10. **Multi-frame context** in production when box-only detector fails false positive / false negative (performance gate). [David Kan — meeting] [Edwin — meeting]

11. **Pantograph Monitoring System application programming interface fix** + bulk **Tuen Ma Line** (and line-wide) clip pull — replace per-case frontend download. [Eunice Ngai — meeting] [Kane Mak — meeting]

12. **Higher training volume** than ~50 clips per run (target Particular Specification / internal minimums per class). [Edwin — meeting] [Kane Mak — meeting]

13. **Extract chainage / stations** from on-screen display or API for analytics and mapping fusion. [David Kan — meeting] [Eunice Ngai — meeting]

14. **Extract speed** (if feasible) and **show on dashboard**. [Eunice Ngai — meeting]

15. **Integrate original-equipment-manufacturer / API alarm location fields** with model pipeline (David’s DINOv2 question). [David Kan — meeting]

16. **Dashboard:** model metrics on **held-out test** and on **post-verify live** data. [Eunice Ngai — meeting]

17. **Dashboard:** spark + equipment metric breakdowns after verify. [Eunice Ngai — meeting]

18. **Trend analysis:** monthly alarms per station (export/analytics). [David Kan — meeting]

19. **Admin flow:** verify **Incorrect → Label Studio → retrain**. [Eunice Ngai — meeting]

20. **On-screen display mask** documented in architecture for MTR (red telemetry block). [Internal strategy → MTR-facing arch]

21. **Visible-light + infrared** twin model families in architecture doc (kick-off footnote). [David Kan — email]

### Confirm · explain · validate

1. **Confirm YOLO is preliminary / session-only**, not permanent replacement for RF-DETR + DINOv2. [David Kan — email]

2. **Confirm production stack** remains kick-off **pipeline A–E** (arc timeline every frame → RF-DETR + DINOv2 on top frames → clip classifier → fusion + mapping table). [David Kan — email]

3. **Comparative YOLO vs RF-DETR metrics:** only required if you claim an architecture **change**; else report RF-DETR under kick-off spec. [David Kan — email]

4. **Future alternative** to DINOv2 + RF-DETR: justification + comparative tests (**if ever proposed**). [David Kan — email]

5. **Retain brightness baseline footnote** (44 clips) as rationale for learned arc timeline. [David Kan — email]

6. **Train/measure** per embedded kick-off models table (arc timeline, RF-DETR, clip classifier, fusion). [David Kan — email] — *confirm plan matches Particular Specification; not a new architecture.*

7. **15 Dec = Label Studio retrain workflow demo**; production train/infer = RF-DETR path. [David Kan — email] [Kodifly draft reply]

8. **Clarify internally/MTR:** what data is **ingested** vs what Wing/Eunice think was downloaded. [Eunice Ngai — meeting]

9. **East Rail Line sample ~60%** — acknowledge; improve with Tuen Ma Line / more data (validation target, not a doc typo). [Eunice Ngai — meeting]

10. Edwin **will reply** on API/data blockers (MTR). [Edwin — meeting]; Edward check API users [Eunice Ngai — meeting].

11. **Bi-weekly** design meetings (fortnightly, Microsoft Teams). [Eunice Ngai — meeting]

12. **Send reply** to David; attach architecture + class PDF when ready. [David Kan — email]

13. **Data analysis depth** — David: **no rush** on full pass; chainage collection on roadmap for later demo. [David Kan — meeting]

14. **Performance-dependent:** keep current bounding boxes if false-positive / false-negative rates acceptable (David). [David Kan — meeting] — *validation gate, not forced TO ADD #10.*

---

## Cross-reference (David Kan email → action type)

| Email item | Mostly |
| --- | --- |
| 1 YOLO vs RF-DETR | Model **Confirm** (reply) + **TO CHANGE** (external alignment) |
| 2a Overhead Catenary System neutral vs section insulator | Classes **TO CHANGE** + Model **TO ADD** (temporal) |
| 2a `id_521236` | Classes **TO CHANGE** |
| 2b Overhead Rigid Conductor Rail phase break vs overlap | Classes **TO CHANGE** + Model **TO ADD** (temporal) |
| 3 Pantograph segmentation / glare | Model **TO ADD** + Classes **TO CHANGE** (glare false-positive wording) |
| Closing architecture / methodology / results | Model **TO ADD** (deliverables) + **Confirm** (metrics) |

*Last updated: 2026-12-21.*