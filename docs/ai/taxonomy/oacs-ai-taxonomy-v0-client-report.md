# AI Model Class definitions

<!--
**Prepared for:** MTR Corporation Limited
**Project:** Provision of Overhead Line Alarm Classification System and Dashboard (TML & TCL OACS)
**Contract no.:** K4436 / C6067 (Tender Ref. Q115388)
**Contractor:** Kodifly Limited
**Creation date:** 3 December 2026
-->

## Contents

| Section | Title |
|---|---|
| 1 | Introduction |
| 2 | Alarms with a confirmed arc or spark |
| 2.1 | Normal spark |
| 2.2 | Spark |
| 2.3 | Excessive spark |
| 2.4 | Yellow flame |
| 2.5 | Section insulator |
| 2.6 | Overlap |
| 2.7 | Neutral section / phase break |
| 2.8 | Arc, short duration |
| 2.9 | Arc, long duration |
| 2.10 | Arc, other |
| 3 | False alarms (no arc on the clip) |
| 3.1 | Tunnel paint / label |
| 3.2 | Ceiling grid |
| 3.3 | Black |
| 3.4 | Lighting |
| 3.5 | Star |
| 3.6 | Cloud |
| 3.7 | Sky |
| 3.8 | Building |
| 3.9 | Glare / reflection |
| 3.10 | Other false positive |

## 1. Introduction

This document defines AI model classes for pantograph arcing alarm video from the OHL-Pantograph Monitoring System (OPMS) under the Overhead Line Alarm Classification System (OACS). **Section 2** lists ten **identified** classes (2.1–2.10) for clips where an arc or spark is visible. **Section 3** lists ten **false-alarm** classes (3.1–3.10) where no arc or spark appears at the collector.

One alarm record layers fields from section 2: **one** spark type (2.1–2.4), **optional** equipment (2.5–2.7 when context applies), **one** duration band (2.8 or 2.9), and **2.10** only if 1–9 do not fit after review.

:::page-break:::

## 2. Alarms with a confirmed arc or spark

Each subsection below is one identified class. Class numbers match the contract list (1–10) and section numbers (2.1–2.10).

### 2.1 Normal spark

Assign **exactly one** of classes **1–4** per alarm. Tiers 1–3 are ordered by **relative size and brightness on the same clip** (RoI severity on the arc region after detection at score ≥ 0.45); tier 4 is flame-like discharge.

**Definition.** Brief low-intensity electrical discharge at the pantograph collector and contact wire, with a small luminous feature at the point of contact.

**Assignment criteria.**
- Visible arc or spark at the collector strip, identified event not a false alarm.
- Luminous region confined to a small area at the contact point, point source or short streak.
- Discharge does not dominate the collector head or produce wide-area sensor saturation.
- Lowest intensity and extent among classes 1 through 3 on the same clip or in comparative review.

![Normal spark](images/01-normal-spark-e501540.jpg)

**Fig:** Small spark at the pantograph collector on an OPMS roof-camera clip.

:::page-break:::

### 2.2 Spark

**Definition.** Clearly visible electrical discharge at the collector and contact wire, larger and brighter than a normal spark and below an excessive discharge.

**Assignment criteria.**
- Visible arc or spark at the collector strip.
- Luminous region plainly discernible against the scene and larger than class 1 on comparable footage.
- Collector structure largely recognizable with glare localized to the contact zone.
- Intensity and extent above class 1 and below class 3.

![Spark](images/02-spark-eIRSC-P10-1.jpg)

**Fig:** Moderate spark at the collector, IRSC tier reference still.

:::page-break:::

### 2.3 Excessive spark

**Definition.** High-intensity electrical discharge at the collector and contact wire with a large bright luminous region and substantial glare or bloom at the contact point.

**Assignment criteria.**
- Visible arc or spark at the collector strip.
- Luminous region beyond a compact point or streak, materially washing out detail at the contact.
- Most severe spark-type appearance among classes 1 through 3 by apparent size and brightness.
- Class 4 excluded, no flame-like warm-toned body as for yellow flame.

![Excessive spark](images/03-excessive-spark-e501813.jpg)

**Fig:** Large bright discharge at the collector on the right roof camera.

:::page-break:::

### 2.4 Yellow flame

**Definition.** Severe contact discharge as a sustained flame-like luminous event at the collector and contact wire, distinct from the compact sparks of classes 1 through 3.

**Assignment criteria.**
- Visible discharge at the collector strip.
- Broad flame-like luminous body rather than a narrow spark or streak.
- Dominant visible colouration warm yellow or orange rather than a small white or blue point source.
- Extent and intensity above class 3 with plume-like or flame-like character, not a brief flash alone.

![Yellow flame](images/04-yellow-flame-eIRSC-P10.jpg)

**Fig:** Warm yellow-orange flare at the collector, IRSC tier reference still.

:::page-break:::

### 2.5 Section insulator

Class **5** records **one** section insulator on the **contact wire** the pantograph touches. MTR does **not** require a separate class per traction system (catenary vs rigid rail).

**Definition.** A section insulator is an **insulated junction** on the contact wire where two electrically separated wire lengths meet. The pantograph stays on the wire as it crosses. In OPMS roof-camera views the assembly often looks like a **short bridge across the wire**: two parallel horizontal connectors or bars (a “gate”) over the contact line.

**How it looks in OPMS footage.**
- **Low speed / sharp frames:** the insulator body and connectors are readable; the wire break and hardware edges are distinct.
- **High speed / motion blur:** the same assembly smears into **two blurred horizontal strokes** (twin lines) on the wire. Label **class 5** when the clip shows **one** insulator location, even if detail is lost to blur.

**Assignment criteria.**
- Record class 5 when **one** section-insulator assembly appears during the arc, or the mapping table places the train at a **single** section insulator.
- **Two** insulator assemblies **in sequence** along the clip are class **7** (neutral section / phase break rules), not class 5.
- Arc at insulator hardware: record class 5 for equipment; classes 1–4 for spark severity.

![Section insulator example](images/section-insulator-low-speed-e487521.jpg)

**Fig:** Low speed (~46 km/h, OPMS clip 487521): gate-like insulator and wire break readable.

![Section insulator example](images/section-insulator-high-speed-e483322.jpg)

**Fig:** Higher speed (~64 km/h, OPMS clip 483322): motion blur — twin horizontal strokes, one assembly.

:::page-break:::

### 2.6 Overlap

Classes **6–7** use the same names on catenary and rigid-rail lines; use the mapping table **system** column when the view is ambiguous.

- **Overhead Catenary System (OCS)** — tensioned contact wire.

- **Overhead Rigid Conductor Rail (ORCR)** — solid rigid aluminium profile (grooved contact surface); no catenary wire mesh or crisscross.

**Definition.** Zone where the pantograph transfers from one fed contact-wire run to the next on the same route.

**OCS — standard overlap.** On catenary, the junction shows **four wires** (outgoing and incoming contact and messenger pairs) crossing or diverging — **not** a single side-by-side pair and **not** ORCR rigid segments.

**ORCR — overlap.** **Solid staggered aluminium segments** under the collector (no catenary crisscross); often **two rigid elements** visible; position along the clip steps **left then right once** — not the **left–right–left–right–left** sequence of class **7**.

**Assignment criteria.**
- Record when mapping or review places the train in an overlap on OCS or ORCR.
- On ORCR, do **not** use class 6 when the pattern over the clip is **left–right–left–right–left** (class **7** phase break).

![OCS overlap](images/overlap-ocs-standard-e478453.jpg)

**Fig:** OCS standard overlap — Label Studio verified frame, OPMS clip **e478453** (~51 km/h): **four catenary wires** (two contact + two messenger) crossing at the junction.

![ORCR overlap](images/overlap-orcr-e493317.jpg)

**Fig:** ORCR overlap — MTR bi-weekly email sample **id_493317** (IR still + staggered rigid-segment schematic). Not a section insulator and not the catenary four-wire junction.

:::page-break:::

### 2.7 Neutral section / phase break

**Definition.** Unpowered or phase-change zone on the contact wire. Class 7 covers **OCS neutral section** and **ORCR phase break**; rules differ by system.

**OCS — neutral section.** MTR defines this as **two consecutive section insulators (SIs)** — two **long insulator bodies next to each other** on the contact wire, not a single gate-like SI (class **5**).

**Assignment criteria (OCS).**
- Record class **7** when two SIs appear **in sequence** along the clip, or mapping places the train in an OCS neutral section.
- One SI alone → class **5**, even if a detector fires “neutral section” on a single frame.

![OCS neutral section](images/mtr-ocs-neutral-section-e521236.jpg)

**Fig:** OCS neutral section — MTR bi-weekly email **id_521236** (reference diagram + OPMS sample with **two SIs** highlighted).

**ORCR — phase break.** Phase or neutral transition on **Overhead Rigid Conductor Rail (ORCR)**. ORCR is a **rigid, solid aluminium conductor profile** — a continuous structural rail with the contact surface in a **grooved underside** — **not** a tensioned catenary with messenger, auxiliary, or **crisscrossing** wires. OPMS views show **staggered rigid segments**, insulators, and guidewheels. The temporal cue is contact/busbar position alternating **left–right–left–right–left** along the clip — use **multiple frames**, not the class **6** overlap still (id_493317 email crop).

**Assignment criteria (ORCR).**
- Record when positions alternate **left–right–left–right–left** along the clip, or mapping indicates phase break on ORCR.
- Pattern **left–right** only → class **6** (overlap), not class 7.

![ORCR phase break sample](images/mtr-orcr-phase-break-e493317-f035.jpg)

**Fig:** OPMS clip **e493317** — second sampled roof-camera frame (ORCR line; review with multi-frame L–R–L–R–L rule above).

:::page-break:::

### 2.8 Arc, short duration

Assign **at most one** of classes **8** and **9** per alarm. Measure duration on the **full clip** with the arc timeline model (arc score ≥ 0.45; merge gaps ≤ 250 ms). Short vs long uses a **150 ms** threshold. Pantograph Monitoring System duration on the overlay is used when the reviewer accepts it.

**Definition.** Verified arc duration **strictly below 150 ms** on the clip.

**Assignment criteria.**
- Start and end from the **arc timeline model** on the full clip (per-frame arc score ≥ 0.45, consecutive runs merged across gaps ≤ 250 ms).
- If a human segment or Pantograph Monitoring System arc duration is accepted in verification, use that duration for the band; otherwise use the arc timeline.
- Multiple flashes at the same location with gaps ≤ 250 ms count as **one** arc segment.

![Arc, short duration](images/08-arc-short-duration-e501388.jpg)

**Fig:** Brief arc at the collector (150 ms threshold; example segment 60 ms, clip e501388).

:::page-break:::

:::figure-page:::

### 2.9 Arc, long duration

**Definition.** Verified arc duration **at or above 150 ms** on the clip.

**Assignment criteria.**
- Same timing sources and merge rules as class 8.
- Duration is taken from the full clip, not from the peak frame still.

![Arc, long duration](images/09-arc-long-duration-e501364.jpg)

**Fig:** Sustained arc at the collector (150 ms threshold; example segment 234 ms, clip e501364).

:::end-figure-page:::

:::page-break:::

:::figure-page:::

### 2.10 Arc, other

**Definition.** True arc not meeting classes 1 through 9 after the labeling order.

**Assignment criteria.**
- Plasma visible, not a false-positive.
- Spark tiers 1 through 4, equipment 5 through 7, and duration 8 and 9 each applied where relevant and excluded.
- **Do not** use class 10 for arcs at a **section insulator** when class 5 equipment context applies.
- Residual class only when spark type, equipment, and duration rules in this section do not apply; never used when there is no arc on the clip.

![Arc, other](images/10-arc-other-e501540.jpg)

**Fig:** Contact discharge not covered by spark type, equipment, or duration classes above.

:::end-figure-page:::

:::page-break:::

## 3. False alarms (no arc on the clip)

Each subsection is one false-alarm class (3.1–3.10) for OPMS alarms with no plasma at the pantograph–contact-wire contact point.

### 3.1 Tunnel paint / label

**Definition.** Alarm with no plasma at the collector where the bright region comes from tunnel paint, signage, or fixed tunnel structure.

**Assignment criteria.**
- No verified arc on the clip under Appendix B.
- Visual cause matching Particular Specification Appendix H tunnel paint or label pattern.
- Not assigned to identified classes 1 through 10.

![Tunnel paint / label](images/fp01-tunnel-paint-label.jpg)

**Fig:** Tunnel paint or signage with no arc at the collector, Appendix H reference.

:::page-break:::

:::figure-page:::

### 3.2 Ceiling grid

**Definition.** Alarm with no plasma where the trigger matches ribbed tunnel ceiling or repeating ceiling pattern.

**Assignment criteria.**
- No verified arc on the clip.
- Visual cause matching Appendix H ceiling grid pattern.
- Not assigned to identified classes 1 through 10.

![Ceiling grid](images/fp02-ceiling-grid.jpg)

**Fig:** Ribbed tunnel ceiling pattern with no contact discharge.

:::end-figure-page:::

:::page-break:::

:::figure-page:::

### 3.3 Black

**Definition.** Alarm with no plasma where the frame is effectively black or the scene has no visible structure to assess.

**Assignment criteria.**
- No verified arc on the clip.
- Visual cause matching Appendix H black or no-scene pattern.
- Not assigned to identified classes 1 through 10.

![Black](images/fp03-black.jpg)

**Fig:** Low-light or blank scene with no assessable arc.

:::end-figure-page:::

:::page-break:::

:::figure-page:::

### 3.4 Lighting

**Definition.** Alarm with no plasma where the trigger matches tunnel or wayside lighting bloom.

**Assignment criteria.**
- No verified arc on the clip.
- Visual cause matching Appendix H lighting pattern.
- Not assigned to identified classes 1 through 10.

![Lighting](images/fp04-lighting.jpg)

**Fig:** Tunnel lighting bloom away from the collector.

:::end-figure-page:::

:::page-break:::

:::figure-page:::

### 3.5 Star

**Definition.** Alarm with no plasma where the trigger matches a small isolated bright point.

**Assignment criteria.**
- No verified arc at the pantograph–contact-wire contact point.
- Visual cause matching Appendix H star or point-source pattern.
- A **moving wayside spotlight** is usually **Lighting** or **Glare / reflection**, not star.
- Not assigned to identified classes 1 through 10.

![Star](images/fp05-star.jpg)

**Fig:** Isolated bright point in the scene, for example a distant light.

:::end-figure-page:::

:::page-break:::

:::figure-page:::

### 3.6 Cloud

**Definition.** Alarm with no plasma in open section where cloud or sky texture matches the false trigger.

**Assignment criteria.**
- No verified arc on the clip.
- Visual cause matching Appendix H cloud pattern.
- Not assigned to identified classes 1 through 10.

![Cloud](images/fp06-cloud.jpg)

**Fig:** Open-section cloud texture with no plasma at the wire.

:::end-figure-page:::

:::page-break:::

:::figure-page:::

### 3.7 Sky

**Definition.** Alarm with no plasma where open-sky wash-out or sun appears in the field of view.

**Assignment criteria.**
- No verified arc on the clip.
- Visual cause matching Appendix H sky pattern.
- Not assigned to identified classes 1 through 10.

![Sky](images/fp07-sky.jpg)

**Fig:** Sky or sun wash-out in open section.

:::end-figure-page:::

:::page-break:::

:::figure-page:::

### 3.8 Building

**Definition.** Alarm with no plasma where a building or distant structure appears in the background.

**Assignment criteria.**
- No verified arc on the clip.
- Visual cause matching Appendix H building pattern.
- Not assigned to identified classes 1 through 10.

![Building](images/fp08-building.jpg)

**Fig:** Distant building or structure in the background.

:::end-figure-page:::

:::page-break:::

:::figure-page:::

### 3.9 Glare / reflection

**Definition.** Alarm with no plasma where specular glare comes from OHL metal, cantilever, or pantograph hardware, not tunnel lighting alone.

**Assignment criteria.**
- No verified arc on the clip.
- Glare from reflection or floodlight bloom, not contact discharge.
- Visual pattern not matching FP 1 through 8.

![Glare / reflection](images/fp09-glare-reflection.jpg)

**Fig:** Specular glare from metal or sky with no arc at the collector.

:::end-figure-page:::

:::page-break:::

:::figure-page:::

### 3.10 Other false positive

**Definition.** Alarm with no plasma not covered by FP 1 through 9.

**Assignment criteria.**
- No verified arc on the clip, human No Arc or equivalent.
- OPMS arc alarm with no discharge at the collector on the video.
- No other false-positive class among FP 1 through 9 applies.

![Other false positive](images/fp10-other-false-positive.jpg)

**Fig:** OPMS alarm frame with no visible arc at the contact point.

:::end-figure-page:::
