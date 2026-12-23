# AI Model Class definitions

<!--
**Prepared for:** MTR Corporation Limited
**Project:** Provision of Overhead Line Alarm Classification System and Dashboard (TML & TCL OACS)
**Contract no.:** K4436 / C6067 (Tender Ref. Q115388)
**Contractor:** Kodifly Limited
**Version:** 1
**Creation date:** 3 December 2026
**Revision date:** 23 December 2026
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
| 2.8 | Arc Level 1 |
| 2.9 | Arc Level 2 |
| 2.10 | Arc Level 3 |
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

This document defines AI model classes for pantograph arcing alarm video from the OHL-Pantograph Monitoring System (OPMS) under the Overhead Line Alarm Classification System (OACS). This report is Version 1, revised 23 December 2026. **Section 2** lists ten **identified** classes (2.1–2.10) for clips where an arc or spark is visible. **Section 3** lists ten **false-alarm** classes (3.1–3.10) where no arc or spark appears at the collector.

One alarm record carries fields from section 2: **one** spark type (2.1–2.4), overhead-line equipment (2.5–2.7 when context applies), and **one** arc level (2.8, 2.9, or 2.10). A residual arc is an arc on the contact wire or conductor rail that remains after spark type, equipment class, and arc level are recorded. A residual arc is recorded as spark on the contact wire or conductor rail. Equipment classes 2.5–2.7 also carry the mapping-table equipment identifier.

Equipment classes apply to hardware on the contact wire or conductor rail that the pantograph touches. Transmission elements above the contact wire are named from the mapping table and rules.

:::page-break:::

## 2. Alarms with a confirmed arc or spark

Each subsection below is one identified class. Class numbers match the contract list (1–10) and section numbers (2.1–2.10).

### 2.1 Normal spark

Assign **exactly one** of classes **1–4** per alarm. Tiers 1–3 are ordered by **relative size and brightness on the same clip**. Spark severity is scored on the arc region after detection at score ≥ 0.45. Nearby section insulator, overlap, or neutral section / phase break is considered when assigning spark type. A normal-sized spark near overhead-line equipment is Normal spark.

**Definition.** Brief low-intensity electrical discharge at the pantograph collector and contact wire, with a small luminous feature at the point of contact.

**Assignment criteria.**
- Visible arc or spark at the collector strip.
- Luminous region confined to a small area at the contact point, point source or short streak.
- Discharge is local to the collector head.
- Lowest intensity and extent among classes 1 through 3 on the same clip.

![Normal spark](images-v1/01-normal-spark-irsc.jpg)

**Fig:** Small spark at the pantograph collector, East Rail Line reference still.

:::page-break:::

### 2.2 Spark

**Definition.** Clearly visible electrical discharge at the collector and contact wire, larger and brighter than a normal spark and below an excessive discharge.

**Assignment criteria.**
- Visible arc or spark at the collector strip.
- Luminous region plainly discernible against the scene and larger than class 1 on comparable footage.
- Collector structure remains largely recognizable, with glare localized to the contact zone.
- Intensity and extent above class 1 and below class 3.
- Nearby section insulator, overlap, or neutral section / phase break is considered when assigning spark type.

![Spark](images-v1/02-spark-eIRSC-P10-1.jpg)

**Fig:** Moderate spark at the collector, IRSC tier reference still.

:::page-break:::

### 2.3 Excessive spark

**Definition.** High-intensity electrical discharge at the collector and contact wire with a large bright luminous region and substantial glare or bloom at the contact point.

**Assignment criteria.**
- Visible arc or spark at the collector strip.
- Luminous region beyond a compact point or streak, materially washing out detail at the contact.
- Most severe spark-type appearance among classes 1 through 3 by apparent size and brightness.
- The discharge body is compact white or blue. Yellow flame is recorded as class 4.
- Nearby section insulator, overlap, or neutral section / phase break is considered when assigning spark type.

![Excessive spark](images-v1/03-excessive-spark-e501813.jpg)

**Fig:** Large bright discharge at the collector on the right roof camera.

:::page-break:::

### 2.4 Yellow flame

**Definition.** Severe contact discharge as a sustained flame-like luminous event at the collector and contact wire, distinct from the compact sparks of classes 1 through 3.

**Assignment criteria.**
- Visible discharge at the collector strip.
- Broad flame-like luminous body.
- Dominant visible colouration warm yellow or orange.
- Extent and intensity above class 3 with plume-like or flame-like character, sustained beyond a brief flash.
- Nearby section insulator, overlap, or neutral section / phase break is considered when assigning spark type.

![Yellow flame](images-v1/04-yellow-flame-eIRSC-P10.jpg)

**Fig:** Warm yellow-orange flare at the collector, East Rail Line reference still.

:::page-break:::

### 2.5 Section insulator

Class **5** records **one** section insulator on the **contact wire** the pantograph touches.

**Definition.** A section insulator is an **insulated junction** on the contact wire where two electrically separated wire lengths meet. The pantograph stays on the wire as it crosses. In OPMS roof-camera views the assembly appears as a **short bridge across the wire**: two parallel horizontal connectors or bars (a “gate”) over the contact line.

**Appearance in OPMS footage.**
- **Low speed / sharp frames:** the insulator body and connectors are readable; the wire break and hardware edges are distinct.
- **High speed / motion blur:** the same assembly smears into **two blurred horizontal strokes** (twin lines) on the wire. Class **5** applies when the clip shows **one** insulator location, even if detail is lost to blur.

**Assignment criteria.**
- Record class 5 when **one** section-insulator assembly appears during the arc, or the mapping table places the train at a **single** section insulator.
- **Two** insulator assemblies **in sequence** along the clip are class **7**.
- Arc at insulator hardware: record class 5 for equipment and classes 1–4 for spark severity.
- Record the mapping-table equipment identifier with class 5.

![Section insulator example](images-v1/section-insulator-low-speed-e487521.jpg)

**Fig:** Low speed (~46 km/h, OPMS clip 487521): gate-like insulator and wire break readable.

![Section insulator example](images-v1/section-insulator-high-speed-e483322.jpg)

**Fig:** Higher speed (~64 km/h, OPMS clip 483322): motion blur, twin horizontal strokes, one assembly.

![Section insulator with arc](images-v1/05-section-insulator-arc-e501540.jpg)

**Fig:** Arc at the section insulator on OPMS clip 501540. Record class 5 for equipment and classes 1–4 for spark severity.

:::page-break:::

### 2.6 Overlap

Class **6** is named Overlap. Overhead Catenary System overlap and Overhead Rigid Conductor Rail overlap are recorded separately inside class 6.

Classes **6–7** use the same names on catenary and rigid-rail lines. Use the mapping table system field when the view is ambiguous.

- **Overhead Catenary System (OCS)** — tensioned contact wire.

- **Overhead Rigid Conductor Rail (ORCR)** — solid rigid aluminium profile with a grooved contact surface.

**Definition.** Zone where the pantograph transfers from one fed contact-wire run to the next on the same route.

**OCS — overlap.** On catenary, the junction shows **four wires** (outgoing and incoming contact and messenger pairs) crossing or diverging.

**ORCR — overlap.** **Solid staggered aluminium segments** under the collector; often **two rigid elements** visible; position along the clip steps **left then right once**.

**Assignment criteria.**
- Record class 6 when mapping places the train in an overlap on OCS or ORCR, or when the clip shows overlap hardware.
- On ORCR, class 6 applies when the pattern over the clip is **left–right**.
- Record the mapping-table equipment identifier and the Tension Length pair.

![OCS overlap](images-v1/overlap-ocs-e494076.jpg)

**Fig:** Overhead Catenary System overlap, OPMS clip **494076**: four catenary wires crossing at the junction.

![ORCR overlap](images-v1/overlap-orcr-e519277.jpg)

**Fig:** Overhead Rigid Conductor Rail overlap, OPMS clip **519277**: staggered rigid segments under the collector.

:::page-break:::

### 2.7 Neutral section / phase break

**Definition.** Unpowered or phase-change zone on the contact wire. Class 7 covers **OCS neutral section** and **ORCR phase break**; rules differ by system. Section insulator, overlap, and neutral section / phase break are separate identified classes.

**OCS — neutral section.** An Overhead Catenary System neutral section is **two consecutive section insulators** — two **long insulator bodies next to each other** on the contact wire.

**Assignment criteria (OCS).**
- Record class **7** when two section insulators appear **in sequence** along the clip, or mapping places the train in an OCS neutral section.
- One section insulator on a single frame is class **5**.
- Record the mapping-table equipment identifier with class 7.

![OCS neutral section](images-v1/ocs-neutral-section-e521236.jpg)

**Fig:** Overhead Catenary System neutral section, OPMS clip **521236**: two long section insulators next to each other.

![OCS neutral section detail](images-v1/ocs-neutral-section-e521236-crop.jpg)

**Fig:** Detail from OPMS clip **521236**: two long section-insulator bodies on the contact wire.

**ORCR — phase break.** Phase or neutral transition on **Overhead Rigid Conductor Rail (ORCR)**. ORCR is a **rigid, solid aluminium conductor profile** with the contact surface in a **grooved underside**. OPMS views show **staggered rigid segments**, insulators, and guidewheels. The temporal cue is contact or busbar position alternating **left–right–left–right–left** along the clip. Class 7 is decided from the whole clip sequence.

**Assignment criteria (ORCR).**
- Record class 7 when positions alternate **left–right–left–right–left** along the clip, or mapping indicates phase break on ORCR.
- Pattern **left–right** only is class **6**.
- Record the mapping-table equipment identifier with class 7.

![ORCR phase break sample](images-v1/orcr-phase-break-e493317-f015.jpg)

**Fig:** OPMS clip **493317**, earlier frame: Overhead Rigid Conductor Rail contact position on the right of the collector.

![ORCR phase break sample](images-v1/orcr-phase-break-e493317-f095.jpg)

**Fig:** OPMS clip **493317**, later frame: contact position has moved toward the left of the collector. Class 7 uses the left–right–left–right–left sequence across the clip.

:::page-break:::

:::figure-page:::

### 2.8 Arc Level 1

Assign **exactly one** of classes **8**, **9**, and **10** per alarm. Duration is measured on the **full clip** with the arc timeline model (arc score ≥ 0.45; merge gaps ≤ 250 ms). When the Pantograph Monitoring System overlay duration is accepted for the alarm, that overlay duration is used for the arc level. Multiple flashes at the same location that belong to one alarm are recorded as one classified event. Flashes separated by gaps of at most 250 milliseconds count as one arc segment.

- Arc Level 1: longer than 800 milliseconds
- Arc Level 2: 100 to 800 milliseconds
- Arc Level 3: 5 milliseconds to below 100 milliseconds

A duration of 100 milliseconds is Arc Level 2. A duration of 800 milliseconds is Arc Level 2. The alarm record carries arc duration in milliseconds.

**Definition.** Arc on the full clip longer than 800 milliseconds, recorded as class 8.

**Assignment criteria.**
- Start and end from the **arc timeline model** on the full clip (per-frame arc score ≥ 0.45, consecutive runs merged across gaps ≤ 250 ms).
- When the Pantograph Monitoring System overlay duration is accepted for the alarm, that overlay duration is used for the arc level; otherwise the arc timeline duration is used.
- Multiple flashes at the same location with gaps ≤ 250 ms count as **one** arc segment.
- Record class 8 when the duration is longer than 800 milliseconds.

![Arc Level 1](images-v1/03-excessive-spark-e501813.jpg)

**Fig:** Arc at the collector, OPMS clip 501813. Class 8 is recorded when the measured full-clip duration is longer than 800 milliseconds.

:::end-figure-page:::

:::page-break:::

:::figure-page:::

### 2.9 Arc Level 2

**Definition.** Arc on the full clip from 100 milliseconds to 800 milliseconds, recorded as class 9.

**Assignment criteria.**
- Same timing sources and merge rules as class 8.
- Duration is taken from the full clip.
- Record class 9 when the duration is from 100 milliseconds to 800 milliseconds.

![Arc Level 2](images-v1/09-arc-long-duration-e501364.jpg)

**Fig:** Arc at the collector, OPMS clip 501364, 234 milliseconds.

:::end-figure-page:::

:::page-break:::

:::figure-page:::

### 2.10 Arc Level 3

**Definition.** Arc on the full clip from 5 milliseconds to below 100 milliseconds, recorded as class 10.

**Assignment criteria.**
- Same timing sources and merge rules as class 8.
- Duration is taken from the full clip.
- Record class 10 when the duration is from 5 milliseconds to below 100 milliseconds.
- A duration of 100 milliseconds is class 9.

![Arc Level 3](images-v1/08-arc-short-duration-e501388.jpg)

**Fig:** Arc at the collector, OPMS clip 501388, 60 milliseconds.

:::end-figure-page:::

:::page-break:::

:::figure-page:::

A residual arc is an arc on the contact wire or conductor rail that remains after spark classes 1 through 4, equipment classes 5 through 7, and arc levels 8 through 10 are applied. A residual arc is recorded as spark on the contact wire or conductor rail. An arc at a section insulator is class 5 for equipment, with spark severity in classes 1 through 4.

![Residual arc](images-v1/10-arc-other-e881556.jpg)

**Fig:** Spark on the contact wire, East Rail Line clip 881556.

:::end-figure-page:::

:::page-break:::

## 3. False alarms (no arc on the clip)

Each subsection is one false-alarm class (3.1–3.10) for OPMS alarms with no plasma at the pantograph–contact-wire contact point.

### 3.1 Tunnel paint / label

**Definition.** Alarm with no plasma at the collector where the bright region comes from tunnel paint, signage, or fixed tunnel structure.

**Assignment criteria.**
- No verified arc on the clip.
- Visual cause matching the tunnel paint or label pattern.
- Record this false-alarm class.

![Tunnel paint / label](images-v1/fp01-tunnel-paint-label.jpg)

**Fig:** Tunnel paint or signage with no arc at the collector.

:::page-break:::

:::figure-page:::

### 3.2 Ceiling grid

**Definition.** Alarm with no plasma where the trigger matches ribbed tunnel ceiling or repeating ceiling pattern.

**Assignment criteria.**
- No verified arc on the clip.
- Visual cause matching the ceiling grid pattern.
- Record this false-alarm class.

![Ceiling grid](images-v1/fp02-ceiling-grid.jpg)

**Fig:** Ribbed tunnel ceiling pattern with no contact discharge.

:::end-figure-page:::

:::page-break:::

:::figure-page:::

### 3.3 Black

**Definition.** Alarm with no plasma where the frame is effectively black or the scene has no visible structure to assess.

**Assignment criteria.**
- No verified arc on the clip.
- Visual cause matching the black or no-scene pattern.
- Record this false-alarm class.

![Black](images-v1/fp03-black.jpg)

**Fig:** Low-light or blank scene with no assessable arc.

:::end-figure-page:::

:::page-break:::

### 3.4 Lighting

**Definition.** Alarm with no plasma where the trigger matches tunnel or wayside lighting bloom, including a wayside spotlight from an adjacent wayside area.

**Assignment criteria.**
- No verified arc on the clip.
- Visual cause matching the lighting pattern, or a wayside spotlight from an adjacent wayside area.
- Record this false-alarm class.

![Lighting](images-v1/fp04-lighting.jpg)

**Fig:** Tunnel lighting bloom away from the collector.

:::figure-page:::

![Lighting](images-v1/fp04-lighting-court-spotlight.jpg)

**Fig:** Wayside spotlight from an adjacent wayside area at the right edge of the frame, recorded as Lighting.

:::end-figure-page:::

:::page-break:::

:::figure-page:::

### 3.5 Star

**Definition.** Alarm with no plasma where the trigger matches a small isolated bright point.

**Assignment criteria.**
- No verified arc at the pantograph–contact-wire contact point.
- Visual cause matching the star or point-source pattern.
- A moving wayside spotlight is recorded as Lighting or Glare / reflection.
- Record this false-alarm class.

![Star](images-v1/fp05-star.jpg)

**Fig:** Isolated bright point in the scene, marked at the lower right of the frame.

:::end-figure-page:::

:::page-break:::

:::figure-page:::

### 3.6 Cloud

**Definition.** Alarm with no plasma in open section where cloud or sky texture matches the false trigger.

**Assignment criteria.**
- No verified arc on the clip.
- Visual cause matching the cloud pattern.
- Record this false-alarm class.

![Cloud](images-v1/fp06-cloud.jpg)

**Fig:** Open-section cloud texture with no plasma at the wire.

:::end-figure-page:::

:::page-break:::

:::figure-page:::

### 3.7 Sky

**Definition.** Alarm with no plasma where open-sky wash-out or sun appears in the field of view.

**Assignment criteria.**
- No verified arc on the clip.
- Visual cause matching the sky pattern.
- Record this false-alarm class.

![Sky](images-v1/fp07-sky.jpg)

**Fig:** Sky or sun wash-out in open section.

:::end-figure-page:::

:::page-break:::

:::figure-page:::

### 3.8 Building

**Definition.** Alarm with no plasma where a building or distant structure appears in the background.

**Assignment criteria.**
- No verified arc on the clip.
- Visual cause matching the building pattern.
- Record this false-alarm class.

![Building](images-v1/fp08-building.jpg)

**Fig:** Distant building or structure in the background.

:::end-figure-page:::

:::page-break:::

:::figure-page:::

### 3.9 Glare / reflection

**Definition.** Alarm with no plasma where a bright region lies away from the pantograph–contact-wire contact point. Direct sunlight, sun glare, and reflections from building windows are scored as false alarms.

**Assignment criteria.**
- No verified arc on the clip.
- Bright region away from the contact point, including sunlight, sun glare, window reflection, or specular glare from overhead-line metal.
- Visual pattern outside false-positive classes 1 through 8.

![Glare / reflection](images-v1/fp09-glare-reflection.jpg)

**Fig:** Specular glare from metal or sky with no arc at the collector.

:::end-figure-page:::

:::page-break:::

:::figure-page:::

### 3.10 Other false positive

**Definition.** Alarm with no plasma outside false-positive classes 1 through 9.

**Assignment criteria.**
- No verified arc on the clip.
- OPMS arc alarm with no discharge at the collector on the video.
- No other false-positive class among classes 1 through 9 applies.

![Other false positive](images-v1/fp10-other-false-positive.jpg)

**Fig:** OPMS alarm frame with no visible arc at the contact point.

:::end-figure-page:::
