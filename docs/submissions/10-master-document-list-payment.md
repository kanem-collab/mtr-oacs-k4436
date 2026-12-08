# Master Document List for Payment Certification

**K4436 & C6067 — Provision of Overhead Line Alarm Classification System and Dashboard for TML & TCL**
**Contract Q115388 · Purchase Order 8001012**

| | |
|---|---|
| Contractor | Kodifly Limited |
| Document reference | KDF-MTR-MDL-001 |
| Version | 0.1 draft |
| Date | 30 November 2026 |
| Purpose of issue | For Kodifly review, then submission to the Engineer |
| Model | BEEO list KDF-BEEO-MDL-001, adapted to this contract |

## Document control

| Version | Date | Description | Prepared by | Approved by |
|---|---|---|---|---|
| 0.1 | 30 Nov 2026 | Draft for internal review. Commencement assumed 25 Nov 2026. | Kodifly | |

## 1. Purpose

This list is the checklist for payment certification. The PO Appendix requires a payment application to the Engineer. The Engineer verifies that the work is complete to MTR's satisfaction. Kodifly then sends the official invoice, for the verified amount, to Financial Control Department at MTR Headquarters.

The contract is a fixed lump sum of **HK$1,280,000**. There is no remeasurement. The Pricing Document preamble (paragraphs 13 and 14) allows an interim certificate for a Schedule A item, or for a substantially complete portion of an item where the work is phased. TML and TCL are those portions. The Engineer decides the sum. This list does not set percentages. It states which accepted submissions substantiate each priced item.

Options (Light Rail, Kwun Tong Line, East Rail migration, mast counting) are not in the HK$1,280,000. They are certified only if MTR takes the option up.

## 2. How a certificate is earned

| Step | What happens |
|---|---|
| 1 | Kodifly submits the documents named against the Schedule A item. |
| 2 | The Engineer accepts them under the review type in PS §13 (Approval, Comment, or Information). |
| 3 | Kodifly applies for payment of that item, or of the TML or TCL portion where the item is split. |
| 4 | The Engineer certifies the amount he considers appropriate. |
| 5 | Kodifly invoices Financial Control for the certified amount. |

Dates below use commencement = 25 November 2026. Confirm that date with Wing before this list is sent.

## 3. Schedule A items and the documents that support them

### 3.1 Preliminaries

| Ref | Schedule A item | Amount (HK$) | Submissions that substantiate it | When the evidence exists |
|---|---|---|---|---|
| P1 | 1.1 Project management, including design submission, meetings and co-ordination | 150,000 | Key Personnel; Master Programme; Schedule of Submissions; monthly progress meeting record and monthly contract status report | First portion after the 2 Dec 2026 submissions are accepted. Further portions against monthly reports. Balance at completion of the Works. |
| P2 | 1.2 Insurances | 25,000 | Employees' Compensation policy with MTR named and endorsements W204 and W348; third-party policy (CoC 19.1 and 19.2, Form of Tender Annex 2) | When the policies are in force and the Engineer has them |
| P3 | 1.3 Working drawings, as-built drawings and associated documentation | 25,000 | System Design (TML, then TCL); as-built drawings and the document set issued with T&C completion | TML design portion at the TML design acceptance; balance with as-built at T&C |

### 3.2 Scope of works — system

These items are one sum each. Preamble paragraph 14 allows a TML portion and a TCL portion once that portion is substantially complete.

| Ref | Schedule A item | Amount (HK$) | Submissions that substantiate it | TML portion | TCL portion |
|---|---|---|---|---|---|
| S1 | 2.1 Web user interface | 50,000 | System Design (MMI); developed UI; UAT record for the verification, dashboard and admin screens | After TML UI acceptance (working date 13 Jan 2027) | After TCL UI acceptance (17 Mar 2027) |
| S2 | 2.2 Backend system | 50,000 | System Design (API and backend); implemented services; functional and interfacing test record | After TML implementation (3 Feb 2027) | After TCL implementation (7 Apr 2027) |
| S3 | 2.3 Data extraction and connection from OPMS to OACS, TML and TCL | 25,000 | Design of the OPMS-to-S3 import; a demonstrated full traffic day (at least 800 HD clips of 5 s, cut-off no earlier than 1:00 am) with results by noon the next day | TML day demonstrated | TCL day demonstrated |
| S4 | 2.4 Source code management | 25,000 | Source code issued under PS §13, 7 days after completion of T&C, with the software release notes for the accepted build | — | Whole item at T&C completion |

### 3.3 Machine learning

| Ref | Schedule A item | Amount (HK$) | Submissions that substantiate it | Working date |
|---|---|---|---|---|
| M1 | 2.5(a) Labelling and preprocessing, TML | 15,000 | Labelling record for TML: class scheme agreed with the Engineer, up to 10 classes and 10 false-positive classes, samples tagged by Kodifly | With TML model training |
| M2 | 2.5(b) Labelling and preprocessing, TCL | 15,000 | Same record for TCL | With TCL model training |
| M3 | 2.5(c) Training, evaluation and fine-tuning, TML | 100,000 | Training results: F1 by class, F1 curve, confusion matrix. F1 at least 0.80 on every class, and better than the EAL model on normal spark, spark, excessive spark and yellow flame | Before TML deployment |
| M4 | 2.5(d) Training, evaluation and fine-tuning, TCL | 100,000 | Same results for TCL | Before TCL deployment |
| M5 | 2.5(e) Deployment of a model with satisfactory performance, TML | 30,000 | Deployed model record, and the Model Verification Record for TML: F1 greater than 0.95 on at least 2,000 randomly picked processed alarms, with prediction and human observation per fault ID | 7 days after UAT for that line |
| M6 | 2.5(g) Deployment of a model with satisfactory performance, TCL | 30,000 | Same record for TCL | 7 days after UAT for that line |
| M7 | 2.5(f) Continuous retraining pipeline, TML | 50,000 | Retrain pipeline in service: user-verified labels flow into training; a model is promoted only when the F1 gate passes (Round 2 Q5) | With TML deployment |
| M8 | 2.5(h) Continuous retraining pipeline, TCL | 50,000 | Same pipeline covering TCL | With TCL deployment |

### 3.4 Cloud cost

| Ref | Schedule A item | Amount (HK$) | Submissions that substantiate it | When |
|---|---|---|---|---|
| C1 | 2.6 Public cloud subscription during the Works and the 24-month DLP | 150,000 | Hosting record: AWS account in the MTR Data Studio landing zone, WAF, TLS, logs retained 180 days, and the cloud invoices for the period being certified | In portions over the Works and the DLP, against invoices. Not a single sum at acceptance. Ends at the end of the DLP. |

### 3.5 Test, training, and close-out

| Ref | Schedule A item | Amount (HK$) | Submissions that substantiate it | When |
|---|---|---|---|---|
| T1 | 3.1 Functional and interfacing tests | 30,000 | T&C records of the functional and interfacing tests | 7 days after each off-site test |
| T2 | 3.2 User acceptance test | 30,000 | UAT plan, UAT specification, and UAT record | Record 7 days after UAT |
| T3 | 3.3 System cut-over | 15,000 | Cut-over record: live service on the agreed hostname, previous path retired | At cut-over |
| T4 | 4 Training (PS §10) | 15,000 | Training plan, training manual, and attendance record. The session is at least 4 hours. | Plan 8 weeks before training; manual 14 days before; record after the session |
| T5 | 5 Defects Liability Period, 2 years | 300,000 | Monthly DLP report. A crash or corruption reported to the Engineer within 120 minutes on a working day, and fixed within 24 hours on a working day (PS §9.2). | In portions across the 24 months after acceptance, as the Engineer certifies. Not invoiced in full at the start of the DLP. |

**Base total: HK$1,280,000.**

## 4. Acceptance arrangement

1. Soft copy to the Engineer (Wing Wong, unless he names a delegate). Hard copy if he asks.
2. Acceptance is written, and is entered against the reference in section 3 (date and initials).
3. A payment application names the references and the Schedule A items, and attaches the acceptance.
4. After certification, the invoice for the verified amount goes to Financial Control Department, MTR Headquarters Building (PO Appendix, section 6).
5. A portion is not claimed twice. TML money and TCL money on the same Schedule A line are shown as separate lines on the application.

## 5. Approval

| Submitted by (Contractor) | Certified by (Engineer) |
|---|---|
| Name: Leo Yu | Name: |
| Post: Project Manager, Kodifly Limited | Post: |
| Signature: | Signature: |
| Date: | Date: |
