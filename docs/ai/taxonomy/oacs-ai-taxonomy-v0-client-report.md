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
| 2.1 | Ten spark and equipment classes |
| 2.2 | Overhead line equipment categories — section insulator, overlap, neutral section |
| 2.3 | Spark type |
| 2.3.1 | Normal spark |
| 2.3.2 | Spark |
| 2.3.3 | Excessive spark |
| 2.3.4 | Yellow flame |
| 2.4 | Arc duration |
| 2.4.1 | Short duration |
| 2.4.2 | Long duration |
| 2.4.3 | Arc, other |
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

This document defines AI model classes for pantograph arcing alarm video from the OHL-Pantograph Monitoring System (OPMS) under the Overhead Line Alarm Classification System (OACS). **Section 2** is for clips where an arc or spark is visible. **Section 3** is for clips where no arc or spark is visible on the video.

:::page-break:::

## 2. Alarms with a confirmed arc or spark

This section outlines the ten spark and equipment classes, how those classes layer onto a single alarm record, and the detection definition for each class.

### 2.1 Ten spark and equipment classes

| Class | Name | Recorded as |
|---|---|---|
| 1 | Normal spark | Spark type |
| 2 | Spark | Spark type |
| 3 | Excessive spark | Spark type |
| 4 | Yellow flame | Spark type |
| 5 | Section insulator | Overhead-line equipment |
| 6 | Overlap | Overhead-line equipment |
| 7 | Neutral section / phase break | Overhead-line equipment |
| 8 | Arc, short duration | Arc duration |
| 9 | Arc, long duration | Arc duration |
| 10 | Arc, other | Class 10 — arc, other |

Each alarm record combines these fields: one spark type (classes 1–4), one duration band (classes 8–9), and equipment categories **section insulator**, **overlap**, and **neutral section** (classes 5–7) when the equipment detector, clip context classifier, landmarks, or the mapping table apply. Class 10 applies only when classes 1–9 do not fit after review.

:::page-break:::

### 2.2 Overhead line equipment categories — section insulator, overlap, neutral section

Classes **5–7**. The equipment detector labels **section insulator** and **neutral section** boxes on the alarm video; the clip context classifier labels **overlap**. Landmarks and the mapping table may also apply. More than one category may appear on a clip.

![Overhead-line equipment detection](images/equipment-detection-showcase.jpg)

**Fig:** Equipment detector output on an alarm frame showing **section insulator** and **neutral section** bounding boxes on the overhead line.

#### Section insulator

**Definition.** Insulated break in the contact wire that separates two electrified sections while the pantograph remains in contact across it.

**Assignment criteria.**
- Record when section insulator hardware appears on the clip, or landmark or mapping table places the train at a section insulator during the arc.
- Equipment detection may run throughout the clip, not only on the peak frame.

#### Overlap

**Definition.** Overhead-line section where two contact-wire runs run parallel and the pantograph transfers between them.

**Assignment criteria.**
- Record when the clip context classifier labels the clip as overlap, or landmark or mapping table indicates an overlap during the arc.

#### Neutral section / phase break

**Definition.** Short unpowered gap between overhead-line sections fed from different electrical zones.

**Assignment criteria.**
- Record when detection, landmark, or mapping table indicates a neutral section or phase break during the arc.

:::page-break:::

### 2.3 Spark type

Classes **1–4**. One spark type per alarm.

#### 2.3.1 Normal spark

**Definition.** Brief low-intensity electrical discharge at the pantograph collector and contact wire, with a small luminous feature at the point of contact.

**Assignment criteria.**
- Visible arc or spark at the collector strip, identified event not a false alarm.
- Luminous region confined to a small area at the contact point, point source or short streak.
- Discharge does not dominate the collector head or produce wide-area sensor saturation.
- Lowest intensity and extent among classes 1 through 3 on the same clip or in comparative review.

![Normal spark](images/01-normal-spark-e501540.jpg)

**Fig:** Small spark at the pantograph collector on an OPMS roof-camera clip.

:::page-break:::

#### 2.3.2 Spark

**Definition.** Clearly visible electrical discharge at the collector and contact wire, larger and brighter than a normal spark and below an excessive discharge.

**Assignment criteria.**
- Visible arc or spark at the collector strip.
- Luminous region plainly discernible against the scene and larger than class 1 on comparable footage.
- Collector structure largely recognizable with glare localized to the contact zone.
- Intensity and extent above class 1 and below class 3.

![Spark](images/02-spark-eIRSC-P10-1.jpg)

**Fig:** Moderate spark at the collector, IRSC tier reference still.

:::page-break:::

#### 2.3.3 Excessive spark

**Definition.** High-intensity electrical discharge at the collector and contact wire with a large bright luminous region and substantial glare or bloom at the contact point.

**Assignment criteria.**
- Visible arc or spark at the collector strip.
- Luminous region beyond a compact point or streak, materially washing out detail at the contact.
- Most severe spark-type appearance among classes 1 through 3 by apparent size and brightness.
- Class 4 excluded, no flame-like warm-toned body as for yellow flame.

![Excessive spark](images/03-excessive-spark-e501813.jpg)

**Fig:** Large bright discharge at the collector on the right roof camera.

:::page-break:::

#### 2.3.4 Yellow flame

**Definition.** Severe contact discharge as a sustained flame-like luminous event at the collector and contact wire, distinct from the compact sparks of classes 1 through 3.

**Assignment criteria.**
- Visible discharge at the collector strip.
- Broad flame-like luminous body rather than a narrow spark or streak.
- Dominant visible colouration warm yellow or orange rather than a small white or blue point source.
- Extent and intensity above class 3 with plume-like or flame-like character, not a brief flash alone.

![Yellow flame](images/04-yellow-flame-eIRSC-P10.jpg)

**Fig:** Warm yellow-orange flare at the collector, IRSC tier reference still.

:::page-break:::

### 2.4 Arc duration

Classes **8–9**. Record arc start, end, and duration in milliseconds on the full clip. Classify **short** or **long** using the agreed duration threshold.

#### 2.4.1 Short duration

**Definition.** Verified arc duration on the clip below the long-duration threshold.

**Assignment criteria.**
- Plasma visible with start and end timing from human segment or arc-duration overlay when trusted.
- Duration strictly below the long-duration threshold.
- Duration is taken from the full clip, not from the peak frame still.

![Short duration](images/08-arc-short-duration-e501388.jpg)

**Fig:** Brief arc at the collector, short-duration discharge example.

:::page-break:::

:::figure-page:::

#### 2.4.2 Long duration

**Definition.** Verified arc duration on the clip at or above the long-duration threshold.

**Assignment criteria.**
- Plasma visible with start and end timing from human segment or arc-duration overlay when trusted.
- Duration at or above the long-duration threshold.
- Duration is taken from the full clip, not from the peak frame still.

![Long duration](images/09-arc-long-duration-e501364.jpg)

**Fig:** Sustained arc at the collector, long-duration discharge example.

:::end-figure-page:::

:::page-break:::

:::figure-page:::

#### 2.4.3 Arc, other

**Definition.** True arc not meeting classes 1 through 9 after the labeling order.

**Assignment criteria.**
- Plasma visible, not a false-positive.
- Spark tiers 1 through 4, equipment 5 through 7, and duration 8 and 9 each applied where relevant and excluded.
- Residual class only when spark type, equipment, and duration rules in this section do not apply; never used when there is no arc on the clip.

![Arc, other](images/10-arc-other-e501540.jpg)

**Fig:** Contact discharge not covered by spark type, equipment, or duration classes above.

:::end-figure-page:::

:::page-break:::

## 3. False alarms (no arc on the clip)

This section outlines the ten false-alarm classes and the detection definition for each class, for clips where no arc or spark appears at the pantograph collector.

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
