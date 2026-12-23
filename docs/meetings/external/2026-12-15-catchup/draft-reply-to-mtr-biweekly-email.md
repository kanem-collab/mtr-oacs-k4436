# Draft email — reply to David Kan (15 Dec 2026 bi-weekly follow-up)

**To:** CHU David Siu Kan <davidskchu@mtr.com.hk>  
**Cc:** (as per thread — Wing, Eunice, Issac, Edward, John. Kodifly: Henry, Saad, Kristal, Hira)  
**Subject:** RE: [K4436&C6067] OACS TML&TCL Bii-Weekly Design Meeting — ML architecture clarifications

---

Dear David,

We wish to clarify the following matters in response to your email:

**1. Machine learning architecture**

- The **production machine learning design is unchanged** from the 1 December kick-off. It remains pipeline stages A through E, the **RF-DETR detector with DINOv2 visual encoder**, and the models and training specification we presented there. As the **production architecture is unchanged**, we are **not proposing an alternative design**; **evaluation metrics** for RF-DETR will be reported under that specification as training proceeds.

- The **15 December session** demonstrated the **Label Studio retraining workflow**. As we were still **expecting confirmation of the class list from the MTR for the AI model**, we had not started bulk labelling. As such, we used **YOLO for this session only** as a simplified detector to illustrate **retraining end to end** on the proposed classes, before the class list was finalised.

- We **will not use YOLO** for production training or inference. Going forwards, **retraining and delivery will follow the kick-off design** using RF-DETR with the DINOv2 visual encoder.

**2. Temporal analysis — OCS neutral section versus standard section insulator (item 2a), and sample annotation**

- We acknowledge your description of an **OCS neutral section** as **two consecutive section insulators** and your requirement for **temporal analysis using DINOv2-derived features across consecutive frames**. We will address this through **per-frame structure detection** and **temporal analysis over consecutive frames**, including **DINOv2-derived features** where required. We note your comment on sample **OCS NS id_521236** (Section 2.7) and will **revise the annotation and caption** to identify the assembly as a **neutral section**.

**3. Temporal analysis — ORCR phase break versus standard overlap (item 2b)**

- We acknowledge your requirement to distinguish an **ORCR phase break**, including the **alternating busbar arrangement (left, right, left, right, left)**, from a **standard overlap** through analysis across multiple frames. We will address this through **multi-frame temporal analysis** within the kick-off pipeline design.

**4. Pantograph instance segmentation and false alarm reduction (item 3)**

- We acknowledge your requirement for **pixel-level segmentation** around the **pantograph and its contact area**, including reduction of false alarms from **direct sunlight, glare, and reflections from building windows**. For delivery we will use **RF-DETR instance segmentation** on each frame before arc detection and severity classification.

Yours faithfully,  
Nafis Ul Islam  
Lead Engineer, Artificial Intelligence  
Kodifly Limited