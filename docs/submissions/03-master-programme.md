# Contractor's Master Programme

**Contract:** Q115388 — OACS for TML and TCL (K4436 & C6067)

**PS clauses:** §12.1 base scope, §12.6 (dates may move with the Engineer's approval), §12.7 (commencement is the Letter of Acceptance), §12.8 (dates by which the Engineer must deliver information).

**Type of review:** Approval. Due 7 days from commencement. Working date: 2 December 2026.

**Status:** Draft. Every date below uses commencement = 25 November 2026 and must be confirmed with Wing before submission.

The PO states delivery on 30 November 2027. PS §12.1 completion of the whole of the Works is commencement + 52 weeks, which is 24 November 2027 on this assumption. The kick-off should record which date governs.

## Base scope (TML and TCL)

| PS item | Work | Contract offset | Working date |
| --- | --- | --- | --- |
| 1 | Commencement | Letter of Acceptance | 25 Nov 2026 |
| 2 | System design for API, MMI, and backend (TML) | + 4 weeks | 23 Dec 2026 |
| 3 | System development and UI (TML) | + 7 weeks | 13 Jan 2027 |
| 4 | Implementation, testing, integration, and maintenance (TML) | + 10 weeks | 3 Feb 2027 |
| 5 | System design for API, MMI, and backend (TCL) | + 13 weeks | 24 Feb 2027 |
| 6 | System development and UI (TCL) | + 16 weeks | 17 Mar 2027 |
| 7 | Implementation, testing, integration, and maintenance (TCL) | + 19 weeks | 7 Apr 2027 |
| 8 | Training plan and material | + 46 weeks | 13 Oct 2027 |
| 9 | Operation manual | + 48 weeks | 27 Oct 2027 |
| 10 | Test and commissioning specification and record | + 50 weeks | 10 Nov 2027 |
| 11 | Completion of the whole of the Works | + 52 weeks | 24 Nov 2027 |

Options in PS §§12.2–12.5 (Light Rail, Kwun Tong Line, East Rail migration, mast counting) start only when MTR confirms the option. They are not on this base programme. MTR may take them up until 52 weeks after award.

## Information the Engineer must deliver (PS §12.8)

The programme cannot hold the dates above unless this information arrives. Requested at the kick-off; detail is in the data request.

| Information | Needed by | Why |
| --- | --- | --- |
| OPMS video and alarm export for TML and TCL, including a full traffic day (at least 800 HD clips of 5 seconds) | Before TML system design closes (23 Dec 2026) | Ingest design and the noon-next-day processing commitment |
| EAL OACS metrics for normal spark, spark, excessive spark, and yellow flame | Before model training acceptance criteria are frozen | PS §5.5.3: beat EAL on those four classes |
| Equipment mapping table (Appendix D naming) | Before TML design closes | Spark type uses nearby OHL equipment |
| AWS Landing Zone account, DNS hostname, SSL certificate | Before implementation (3 Feb 2027 for TML) | Hosting is in MTR Data Studio's landing zone |
| Free-issue notebooks (operation and maintenance) | Before training material (13 Oct 2027) | PS free-issue list |
| Maintenance-date sample (CSV or XLSX) | Before the dashboard comparison view is designed | Round 2 Q4 site-adjustment comparison |

## Clash to settle at the kick-off

PS §13 requires the System Design submission 45 days before design and development start, and the System Prototype 15 days before that start. PS §12.1 requires TML system design to be complete four weeks after commencement. Those two instructions do not fit together. Henry asked that the order be agreed with Wing. Until then, this programme follows §12.1 and records §13 as an open point, not as a silent waiver.

## Also running beside the build

- 2-week rolling programme before any works start, and a 4-week rolling programme every week (PS §12 and §13).
- Monthly progress meeting and monthly contract status report.
- Defects Liability Period: 2 years from acceptance. Report a crash or corruption within 120 minutes on a working day, and fix it within 24 hours on a working day (PS §9.2).
