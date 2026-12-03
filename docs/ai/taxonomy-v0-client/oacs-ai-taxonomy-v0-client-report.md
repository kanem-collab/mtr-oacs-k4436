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
| 2 | Spark classes |
| 2.1 | Normal spark |
| 2.2 | Spark |
| 2.3 | Excessive spark |
| 2.4 | Yellow flame |
| 2.5 | Section insulator |
| 2.6 | Overlap |
| 2.7 | Phase break (neutral section) |
| 2.8 | Arc, short duration |
| 2.9 | Arc, long duration |
| 2.10 | Arc, other |
| 3 | False-positive classes |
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

This document outlines ten classes for identified arcs and sparks and ten false-positive classes on pantograph arcing alarm video from the OHL-Pantograph Monitoring System (OPMS) under the Overhead Line Alarm Classification System (OACS). The following sections include the definition, assignment criteria, and an example illustration from alarm clips or Particular Specification Appendix H where applicable.

:::page-break:::

## 2. Spark classes

Sections **2.1** through **2.10** apply when **plasma** appears on the alarm clip at the pantograph collector or on associated OHL equipment. Sections **2.1** through **2.4** cover spark **size** at the collector. Sections **2.5** through **2.7** cover **OHL position** (insulator, overlap, phase break). Sections **2.8** and **2.9** cover **arc duration**. Section **2.10** is the residual identified class when no other rule applies.

### 2.1 Normal spark

**Definition.** Brief low-intensity electrical discharge at the pantograph collector and contact wire, with a small luminous feature at the point of contact.

**Assignment criteria.**
- Visible arc or spark at the collector strip, identified event not a false alarm.
- Luminous region confined to a small area at the contact point, point source or short streak.
- Discharge does not dominate the collector head or produce wide-area sensor saturation.
- Lowest intensity and extent among classes 1 through 3 on the same clip or in comparative review.

![Normal spark](images/01-normal-spark-e501540.jpg)

**Fig:** Small spark at the pantograph collector on an OPMS roof-camera clip.

:::page-break:::

:::figure-page:::

### 2.2 Spark

**Definition.** Clearly visible electrical discharge at the collector and contact wire, larger and brighter than a normal spark and below an excessive discharge.

**Assignment criteria.**
- Visible arc or spark at the collector strip.
- Luminous region plainly discernible against the scene and larger than class 1 on comparable footage.
- Collector structure largely recognizable with glare localized to the contact zone.
- Intensity and extent above class 1 and below class 3.

![Spark](images/02-spark-eIRSC-P10-1.jpg)

**Fig:** Moderate spark at the collector, IRSC tier reference still.

:::end-figure-page:::

:::page-break:::

:::figure-page:::

### 2.3 Excessive spark

**Definition.** High-intensity electrical discharge at the collector and contact wire with a large bright luminous region and substantial glare or bloom at the contact point.

**Assignment criteria.**
- Visible arc or spark at the collector strip.
- Luminous region beyond a compact point or streak, materially washing out detail at the contact.
- Most severe spark-type appearance among classes 1 through 3 by apparent size and brightness.
- Class 4 excluded, no flame-like warm-toned body as for yellow flame.

![Excessive spark](images/03-excessive-spark-e501813.jpg)

**Fig:** Large bright discharge at the collector on the right roof camera.

:::end-figure-page:::

:::page-break:::

:::figure-page:::

### 2.4 Yellow flame

**Definition.** Severe contact discharge as a sustained flame-like luminous event at the collector and contact wire, distinct from the compact sparks of classes 1 through 3.

**Assignment criteria.**
- Visible discharge at the collector strip.
- Broad flame-like luminous body rather than a narrow spark or streak.
- Dominant visible colouration warm yellow or orange rather than a small white or blue point source.
- Extent and intensity above class 3 with plume-like or flame-like character, not a brief flash alone.

![Yellow flame](images/04-yellow-flame-eIRSC-P10.jpg)

**Fig:** Warm yellow-orange flare at the collector, IRSC tier reference still.

:::end-figure-page:::

:::page-break:::

:::figure-page:::

### 2.5 Section insulator

**Definition.** True arc on the clip with discharge associated with section insulator overhead-line equipment.

**Assignment criteria.**
- Plasma visible on the clip, not a false-positive under Appendix H.
- Section insulator assembly in frame or section-insulator landmark in the OHL equipment mapping table.
- Luminous discharge on or immediately beside that insulator hardware, not only an isolated pantograph-to-wire flash with no insulator present.
- Classes 6 and 7 excluded.
- Spark size band 1 through 4 may be recorded together with this equipment context.

![Section insulator](images/05-section-insulator-e522031.jpg)

**Fig:** Arc at the collector with section-insulator hardware visible overhead.

:::end-figure-page:::

:::page-break:::

:::figure-page:::

### 2.6 Overlap

**Definition.** True arc on the clip with train on overlap track catenary.

**Assignment criteria.**
- Plasma visible at the pantograph collector and contact wire.
- Overlap track position in the OHL equipment mapping table, overlap landmark or detection.
- Classes 5 and 7 excluded.
- Spark size band 1 through 4 may be recorded together with this equipment context.

![Overlap](images/06-overlap-e501481.jpg)

**Fig:** Arc at the collector in the vicinity of overlap track equipment.

:::end-figure-page:::

:::page-break:::

:::figure-page:::

### 2.7 Phase break (neutral section)

**Definition.** True arc on the clip in a neutral section or phase break region.

**Assignment criteria.**
- Plasma visible at the pantograph collector and contact wire.
- Neutral section or phase break position in the OHL equipment mapping table, neutral-section or phase-break landmark or detection.
- Classes 5 and 6 excluded.
- Spark size band 1 through 4 may be recorded together with this equipment context.

![Phase break (neutral section)](images/07-phase-break-e501388.jpg)

**Fig:** Arc at the collector near neutral section or phase-break equipment.

:::end-figure-page:::

:::page-break:::

:::figure-page:::

### 2.8 Arc, short duration

**Definition.** True arc with verified duration on the clip below the long-duration threshold.

**Assignment criteria.**
- Plasma visible with start and end timing from human segment or arc-duration overlay when trusted.
- Equipment classes 5 through 7 excluded.
- Duration strictly below the long-duration threshold.
- Peak frame illustration only. Class 8 versus 9 from duration on the full clip, not from one still.

![Arc, short duration](images/08-arc-short-duration-e501388.jpg)

**Fig:** Brief arc at the collector, short-duration discharge example.

:::end-figure-page:::

:::page-break:::

:::figure-page:::

### 2.9 Arc, long duration

**Definition.** True arc with verified duration on the clip at or above the long-duration threshold.

**Assignment criteria.**
- Plasma visible with start and end timing from human segment or arc-duration overlay when trusted.
- Equipment classes 5 through 7 excluded.
- Duration at or above the long-duration threshold.
- Peak frame illustration only. Class 8 versus 9 from duration on the full clip, not from one still.

![Arc, long duration](images/09-arc-long-duration-e501364.jpg)

**Fig:** Sustained arc at the collector, long-duration discharge example.

:::end-figure-page:::

:::page-break:::

:::figure-page:::

### 2.10 Arc, other

**Definition.** True arc not meeting classes 1 through 9 after the labeling order.

**Assignment criteria.**
- Plasma visible, not a false-positive.
- Spark tiers 1 through 4, equipment 5 through 7, and duration 8 and 9 each applied where relevant and excluded.
- Residual class only when no other identified class applies, never for no arc on the clip.

![Arc, other](images/10-arc-other-e501540.jpg)

**Fig:** Contact discharge not covered by classes 2.1 through 2.9.

:::end-figure-page:::

:::page-break:::

## 3. False-positive classes

Sections **3.1** through **3.10** apply when **no plasma** from an arc or spark appears on the clip while the OPMS alarm fired. Sections **3.1** through **3.8** follow visual patterns in Particular Specification **Appendix H**. Sections **3.9** and **3.10** cover glare and other non-arc triggers.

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

**Definition.** Alarm with no plasma where the trigger matches a small isolated bright point, for example a distant light.

**Assignment criteria.**
- No verified arc on the clip.
- Visual cause matching Appendix H star or point-source pattern.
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
