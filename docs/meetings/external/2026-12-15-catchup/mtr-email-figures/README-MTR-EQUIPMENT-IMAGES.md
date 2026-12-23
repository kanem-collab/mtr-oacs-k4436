# MTR equipment images — from David Kan email (15 Dec 2026)

**Source PDF:** [../mtr-biweekly-design-meeting-email.pdf](../mtr-biweekly-design-meeting-email.pdf)  
**Extracted:** `pdfimages` + full pages `email-page-*.jpg` in this folder.

Do **not** confuse the two email figures below: they are **different OPMS events**, **different traction systems**, both class **7** equipment but **different rules**.

---

## Email item 2a — OCS neutral section `id_521236` (class 7 on OCS)

**MTR wording (email):**

- An **OCS neutral section** = **two consecutive section insulators (SIs)**.
- The sample shows **two long section insulators next to each other** → label **Neutral Section**, **not** a single Section Insulator (class 5).
- Caption in email: **OCS NS: id_521236**

**Image embedded in the email (exact extract):**

![MTR email 2a — OCS NS id_521236](./MTR-EMAIL-2a-OCS-NS-id_521236-from-David-Kan-email.jpg)

**Same OPMS clip, full roof-camera frame** (not cropped; event `521236_left`, frame 46 — matches MTR timestamp/station OSD in email):

![OPMS source 521236](./SOURCE-OPMS-521236_left_frame46.jpg)

| MTR says | Class |
|----------|--------|
| **One** SI assembly | **5** Section insulator |
| **Two** SIs in sequence along clip / two long bodies as in diagram | **7** Neutral section (OCS) |

---

## Email item 2b — ORCR phase break `id_493317` (class 7 on ORCR)

**MTR wording (email):**

- **ORCR phase break** = busbar/wire layout **left–right–left–right–left** over **multiple frames**.
- Not a **standard overlap** (**left–right** only).
- Caption in email: **ORCR NS: id_493317** (MTR uses “NS” on mapping; treat as **phase break** on ORCR in taxonomy §2.7).

**Image embedded in the email (exact extract — IR still + MTR schematic):**

![MTR email 2b — ORCR NS id_493317](./MTR-EMAIL-2b-ORCR-NS-id_493317-from-David-Kan-email.jpg)

**Same OPMS clip — five frames for L–R pattern** (from `data/test_data/493317.mp4`; not in email, for temporal review only):

| f15 | f35 | f55 | f75 | f95 |
|-----|-----|-----|-----|-----|
| ![f15](./SOURCE-OPMS-493317_frame15.jpg) | ![f35](./SOURCE-OPMS-493317_frame35.jpg) | ![f55](./SOURCE-OPMS-493317_frame55.jpg) | ![f75](./SOURCE-OPMS-493317_frame75.jpg) | ![f95](./SOURCE-OPMS-493317_frame95.jpg) |

---

## Contrast only — single section insulator (class 5)

**Not in David’s email.** Included so “one SI” has a picture that is **not** 521236.

- OPMS clip **e522031** — one gate-like SI on OCS, taxonomy class **5**.

![Reference class 5 — single SI e522031](./REFERENCE-class5-section-insulator-single-SI-e522031.jpg)

---

## Full email pages (context)

| Page | File |
|------|------|
| Items 2a + 2b in the table | [email-page-4.jpg](./email-page-4.jpg) |
| Item 2b + item 3 (493317 next to segmentation text) | [email-page-5.jpg](./email-page-5.jpg) |
| **ORCR overlap** (class 6 — same email extract as 2b crop; staggered rigid segments) | [MTR-EMAIL-2b…493317](./MTR-EMAIL-2b-ORCR-NS-id_493317-from-David-Kan-email.jpg) → taxonomy §2.6 `overlap-orcr-e493317.jpg` |
| Item 2a text only | [email-page-3.jpg](./email-page-3.jpg) |

---

## One-line map (no mixing)

| Image | Event ID | System | MTR label | Your class |
|-------|----------|--------|-----------|------------|
| Email crop + diagram | **521236** | **OCS** | **Neutral section** (two SIs) | **7** |
| Email crop + schematic | **493317** | **ORCR** | **Phase break / NS** (L–R–L–R–L) | **7** |
| Reference e522031 | 522031 | OCS (typical) | Single **section insulator** | **5** |