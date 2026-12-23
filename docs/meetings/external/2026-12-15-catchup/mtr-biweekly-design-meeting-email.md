# MTR — OACS TML & TCL bi-weekly design meeting (email)

Structured extract from [mtr-biweekly-design-meeting-email.pdf](./mtr-biweekly-design-meeting-email.pdf) (David Kan → Kodifly, 15 Dec 2026). Wording follows the email; layout normalized for reading.

---

## Email header

| Field | Details |
| --- | --- |
| **From** | CHU David Siu Kan &lt;davidskchu@mtr.com.hk&gt; |
| **Sent** | Tue, 15 Dec 2026, 14:37 (HKT) |
| **Subject** | [K4436&C6067] OACS TML&TCL Bii-Weekly Design Meeting |
| **To** | henry@kodifly.com, mssanwel@kodifly.com, kristal@kodifly.com, Hira Khan |
| **Cc** | WONG W Wing, NGAI Eunice Man, WU Issac Yun Hong, YAN Edward Ka Wa, CHONG John Wing Tsun |

**Body (intro)**

Dear Kodifly team,

Further to the recent data analysis demonstration in the bi-weekly meeting on 15/12/2026, we would like to seek clarification on the proposed machine learning architecture and highlight several operational requirements that need to be addressed in the model development.

Please refer to our comments and clarification requests below.

---

## Comments and clarification requests

| No. | Item | Observations and operational requirements | Clarification / action required |
| --- | --- | --- | --- |
| **1** | **ML architecture — DINOv2 + RF-DETR vs. YOLO** | Your previous presentation in the previous bi-weekly meeting under **“Proposed ML Pipeline”** and **“Models and Training”** explicitly specified an **RF-DETR detector with a DINOv2 backbone**. However, the recent demonstration appeared to adopt a **YOLO-based** approach. | Please explain the technical rationale behind this change and confirm whether YOLO is being used for **preliminary testing only** or as a **permanent replacement**. Please also provide **comparative performance results** to justify the change. |
| **—** | *(Embedded reference — proposed ML pipeline)* | See [§ Proposed ML pipeline](#proposed-ml-pipeline-kodifly-kickoff-reference-in-email) below (reproduced in the email as the kickoff diagram). | — |
| **—** | **Models and training** | See [§ Models and training](#models-and-training-table-in-email) below. | — |
| **2a** | **Temporal analysis — OCS neutral section vs. standard SI** | An **OCS neutral section** consists of **two consecutive section insulators (SIs)**. Single-frame detection may incorrectly classify a neutral section as a standard SI. **Temporal analysis using DINOv2-extracted features across consecutive frames** is required to recognise the complete equipment configuration. | Please demonstrate how the model captures the **sequential occurrence of two SIs** and differentiates a **neutral section** from a **standard SI**. |
| **—** | **Annotation correction (sample image)** | Identify the equipment in the sample image as a **“Neutral Section”** — Page 4, Section 2.2 (PDF page 5). The image shows **two long section insulators positioned next to each other**. | Please **revise the image annotation and caption** to identify the assembly as a **neutral section**. *(PDF figure: OCS NS: id_521236.)* |
| **2b** | **Temporal analysis — ORCR phase break vs. standard overlap** | An **ORCR phase break** has a distinctive **alternating busbar arrangement (left–right–left–right–left)**. This structural sequence needs to be analysed **across multiple frames** to distinguish it from a standard **overlap**. | Please demonstrate how the model performs **time-series analysis** to recognise the alternating busbar sequence and correctly classify a **phase break**. *(PDF figure: ORCR NS: id_493317.)* |
| **3** | **Pantograph instance segmentation and false alarm reduction** | Relying solely on rectangular **YOLO bounding boxes** as the region of interest (ROI) may include **irrelevant background areas**, resulting in false alarms caused by **direct sunlight, sun glare, and reflections from building windows**. **RF-DETR-based instance segmentation** is required to accurately delineate the **pantograph contour** and dynamically track its position on a **frame-by-frame** basis. | Please demonstrate how **pixel-level segmentation** will be implemented to dynamically define the ROI around the pantograph and its **contact area**, and how **environmental interference** will be excluded to minimise false alarms. |

---

## Proposed ML pipeline (Kodifly kickoff reference in email)

*Summary text in the email:*

> An arc model scores every frame of both clips, a detector measures the arc and nearby equipment, and a clip classifier and the Appendix D rule decide the class.

| Step | Stage | What it does |
| --- | --- | --- |
| **A** | Alarm and clips | Alarm time and the OPMS snapshot anchor the search. |
| **B** | Arc timeline — small arc detector | **Every frame, both cameras** → arc **start, end, peak**. |
| **C** | Detector — **RF-DETR, DINOv2 backbone**, on the top frames | **Arc box and size**; **equipment boxes**. |
| **D** | Clip classifier — video model on the **whole clip** | **Arc type**; **false-alarm class**. |
| **E** | Decision — fusion, Appendix D rule, mapping table | **Class**; **duration (OPMS)**; **equipment**; **location**. |

**Footnotes shown on the diagram**

| Note | Text |
| --- | --- |
| Brightness baseline | Tested on the 44 clips Kodifly labelled for the July demo: brightness cannot separate arcs from lights, so a learned model times the arc. |
| Stats | **7 of 19** marked arcs found by brightness alone; **48 of 59** no-arc clips as bright as an arc. |
| Modalities | **2** models of each kind: visible, infrared. |

---

## Models and training (table in email)

> Kodifly trains an arc timeline model, a detector and a clip classifier for each footage type, and measures every class by its **F1 at alarm level**.

| Model | Input | Output | Training | Measure |
| --- | --- | --- | --- | --- |
| **Arc timeline model** | Every frame of both clips, reduced | Arc score per frame: start, end, peak | Frames inside and outside the marked arcs | Timing against marked arcs |
| **RF-DETR detector, DINOv2 backbone** | Top frames; OPMS text masked | Boxes: arc and equipment | Boxed frames; padding, brightness and blur augmentation | mAP per class |
| **Clip classifier** | The whole clip | Arc type or false-alarm class | One label per alarm; balanced sampling | F1 per class |
| **Fusion and rules** | Steps B–D, OPMS record, mapping table | Class, duration, equipment, location | Thresholds per class, tuned for F1 | F1 per alarm (PS 5.5.2) |

---

## Closing request

We would appreciate it if you could address the above items and provide an **updated ML architecture**, **implementation methodology**, and **relevant validation results** ahead of the next demonstration.

Should you propose an alternative to the originally proposed **DINOv2 + RF-DETR** architecture, please provide sufficient **technical justification** and **comparative testing results** to demonstrate that the alternative can achieve equivalent or better performance against the above operational requirements.

---

## Signature

Best regards,

**David SK Chu**  
OHL Renewal Engineer — OHL Renewal  
IMD-PS-OHLR  
Hong Kong Transport Services  
MTR Corporation Limited  
davidskchu@mtr.com.hk  
Tel (852) 6101 1315  
www.mtr.com.hk

---

## Appendix — original meeting series (forwarded)

| Field | Details |
| --- | --- |
| **From** | NGAI Eunice Man &lt;EUNICEN@mtr.com.hk&gt; |
| **Sent** | Tuesday, 15 December 2026, 16:53 |
| **Subject** | [K4436&C6067] OACS TML&TCL Bii-Weekly Design Meeting |
| **When** | Every 2 weeks on Tuesday, effective 15/12/2026 until 31/03/2027, 16:00–17:00 (UTC+08:00) |
| **Where** | Microsoft Teams Meeting |