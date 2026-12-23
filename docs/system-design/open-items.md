# OACS Web MMI and Main Backend — Open Items

**Overhead Line Alarm Classification System (OACS) for Tuen Ma Line and Tung Chung Line**
MTR Contract Q115388 · 23 December 2026

This list goes with *OACS Web MMI and Main Backend — System Architecture*, version 1.0. It covers the risks, the decisions to be agreed, and the information needed from MTR and the OPMS vendor. "Input" numbers refer to section 3. "PS" is the Particular Specification.

---

## 1. Risks and mitigations

| # | Risk | Impact | Mitigation |
| - | ---- | ------ | ---------- |
| R1 | The OPMS interface is specified over HTTP, with credentials passed in the web address | Credentials could be exposed; conflicts with PS §5.6.2 | Use HTTPS, an encrypted tunnel or a reverse proxy inside MTR's network ([section 10](web-mmi-and-backend-architecture.md#10-opms-data-collection)). No production collection over plain HTTP on an open network. MTR's choice is needed [input 4]. |
| R2 | Late access to OPMS data. On 15 December 2026 the OPMS interface returned an account error; MTR is checking | Tuen Ma Line integration is due 10 weeks from commencement [PS §12.1] | Follow up with MTR [input 4]. Build against the published interface specification with a simulator until real data arrives. |
| R3 | OPMS download format not yet seen | Media handling and the review screen cannot be finalised | File handling is configuration, finalised when samples arrive [input 3]. Unrecognised files are kept, never lost. |
| R4 | Fewer than 800 alarms on a quiet day | The daily minimum [PS §4.5.9] cannot be shown that day | Report the actual count against the minimum daily; agree the acceptance treatment with the Engineer. |
| R5 | Too little labelled training data: about 50 clips used so far, against a working minimum of about 30 images per class; no infrared footage | Weak classes; the infrared model cannot be trained | Request labelled clips and infrared footage [input 12]; train the weak classes first. |
| R6 | MTR standards in PS Appendices F and G not yet received | Network and Data Studio interfaces may need adjustment | Design follows the PS clauses now; compliance review on receipt [input 1]. |
| R7 | The on-premises server's specification and number are not confirmed | Capacity, GPU performance and the 99% availability requirement cannot be confirmed; a single server is a single point of failure | Obtain PS Appendix I and MTR's decision [input 9]; recommend a second server; keep backups on separate storage |
| R8 | MTR has not yet confirmed fully local hosting | Hosting and data interfaces would need redesign | Obtain the Engineer's written confirmation [PS §5.8.5] |

---

## 2. Open decisions

| # | Decision | Recommendation | To be agreed with |
| - | -------- | -------------- | ----------------- |
| 1 | Interpretation of the 1 AM data cut-off [PS §4.5.9] | Collection starts at the cut-off; results no later than noon | Engineer |
| 2 | Who approves a model for production | Administrator; the person who trained it does not approve it | Engineer |
| 3 | Roles and access rights [PS §5.2.1] | Five roles in [section 3](web-mmi-and-backend-architecture.md#3-users-and-roles-proposal) and [Appendix B](web-mmi-and-backend-architecture.md#appendix-b-screens-and-access-by-role-proposal) | Engineer |
| 4 | How long label history, rule versions and model decisions are kept | Life of the system | Engineer |
| 5 | Content of the data-flow chart [PS §4.5.2] | One-page PDF ([section 8.3](web-mmi-and-backend-architecture.md#83-backend-behaviour)) | Engineer |
| 6 | Encrypted route to OPMS | HTTPS on the OPMS interface ([section 10](web-mmi-and-backend-architecture.md#10-opms-data-collection)) | MTR, OPMS vendor |
| 7 | Further alarm rule types raised at the kick-off meeting | Work out the set together | MTR |
| 8 | Final screen layout | Clickable prototype for Engineer approval [PS §13] | Engineer |
| 9 | Open-source components without commercial support [PS §5.1.3] | List each in the SBOM with a support route or a request for approval | Engineer |
| 10 | Timing of the System Prototype and System Design. PS §13 asks for 15 and 45 days before design and development start; PS §12.1 gives 4 weeks for the Tuen Ma Line design | Follow the PS §12.1 dates | Engineer |
| 11 | Fully local hosting in place of cloud hosting [PS §3.1.10–3.1.12] | On premises, on the Engineer's confirmation under PS §5.8.5 | Engineer |
| 12 | One server or two | Two, with the second as standby | Engineer |
| 13 | Completion date: 24 November 2027 [PS §12.1] or 30 November 2027 (purchase order) | Work to 24 November 2027 | MTR |

**Set by the PS, not open:** the F1 targets. Each class reaches at least 0.80, the four classes shared with East Rail Line beat the East Rail model, and the Model Verification Record shows more than 0.95 [PS §3.3.19 a.; §5.5.6].

---

## 3. Inputs required from MTR and the OPMS vendor

The dates are *proposed* and are to be aligned with the Master Programme [PS §12.8].

| # | Input | From | Needed for | Needed by |
| - | ----- | ---- | ---------- | --------- |
| 1 | PS Appendices F and G: network security standard S/CC-tel/DS/16(99) and Data Studio interface guide S/CC-tel/DS/19(99) | MTR | Design compliance document; Data Studio interface | 6 January 2027 |
| 2 | Operating-day cut-off time per line | Engineer | Daily OPMS collection | 6 January 2027 |
| 3 | OPMS download format, sample alarms with video and images, field formats and units | OPMS vendor via MTR | OPMS collection; review screen | 6 January 2027 |
| 4 | Working OPMS account and IP access; the choice of encrypted route | MTR, OPMS vendor | OPMS collection (**blocking**) | 6 January 2027 |
| 5 | Equipment mapping table with chainage, and the tensioning diagram; the overlap list when ready | MTR | Equipment naming [PS §5.5.5] | 13 January 2027 |
| 6 | Which MTR staff cover each line | MTR | Follow-up and notification recipients | 20 January 2027 |
| 7 | Email relay details | MTR | Email notifications | 13 January 2027 |
| 8 | Alarms per day, concurrent users, data retention period | MTR | Capacity and load testing | 13 January 2027 |
| 9 | On-premises server or servers and their specification [PS Appendix I], including GPU; backup storage; remote access for support; DNS hostname and SSL certificate | MTR | Hosting | 13 January 2027 |
| 10 | MTR user groups | MTR, Engineer | Approval of proposed roles [PS §5.2.1] | 13 January 2027 |
| 11 | Operation and Maintenance Notebooks, or their screen details | MTR | Performance and layout testing | 20 January 2027 |
| 12 | More labelled clips (about 30 images per class), and infrared footage | MTR | Training both models | 13 January 2027 |
| 13 | Approved class list | MTR | Labelling; class list | 6 January 2027 |
| 14 | East Rail Line model results and class examples, by platform access or export | MTR | Reference for the four shared classes [PS §5.5.3] | 6 January 2027 |
