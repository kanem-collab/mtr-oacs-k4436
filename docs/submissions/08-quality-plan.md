# Quality Plan

**Contract:** Q115388 — OACS for TML and TCL (K4436 & C6067)

**PS clauses:** §11.5, §13 Quality Plan, Appendix E (the example figure). Software work also follows the functional and technical requirements in PS §§4 and 5.

**Type of review:** Approval. Due 14 days from commencement. Working date: 9 December 2026.

**Status:** Draft. Appendix E in the PDF is a figure, not a clause list. This plan follows §11.5 and the acceptance numbers in §5.5. It will be revised and re-submitted when the Engineer asks for a change.

## What "done" means

| Check | Gate |
| --- | --- |
| Each class | F1 at least 0.80 (PS §3.3.19(a), §5.5.3) |
| Shared EAL classes | Better than the EAL model on normal spark, spark, excessive spark, and yellow flame |
| Model Verification Record | F1 greater than 0.95 on at least 2,000 randomly picked processed alarms per line, with prediction and human observation per fault ID (PS §5.5.6) |
| Input | Classification from source video, not from undersampled stills alone (PS §5.5.4) |
| Promotion | A new model replaces the live model only when the agreed F1 gate passes (Round 2 Q5) |
| Speed and uptime | Responses within 5 seconds for server, API, and charts. 99% availability target |

## How work is controlled

- Leo holds the submission register. Nothing in PS §13 is sent to MTR without his check against the clause and the date.
- Kane (title to confirm) holds the technical record: design, model metrics, release notes.
- Gabriel checks model evidence against PS §5.5 before a Model Verification Record is sent.
- Waseem is the authority for what the tender and the Q&A already promised. A new feature that is not in the PS or the Q&A is a change, not silent scope.
- Source is kept in the project repository. A Software Release Note follows each software change within 7 days (PS §13, Information).
- Freeware is not used in the Delivered System unless the Engineer has approved that component.

## Audits

Kodifly will audit its own work before each Approval submission: the document matches the clause, the date, and the data actually in hand.

The Engineer may audit Kodifly's quality system with at least 4 weeks' notice (PS §11.5.2). Kodifly will provide a person who can walk the auditor through the record and will hand over the recent internal audit notes that the auditor asks for.

## Design standards named in the PS

- Appendix F: Operation Engineering Standard S/CC-tel/DS/16(99), network security for operating railway data networks. The design submission will state how the AWS landing-zone build meets it.
- Appendix G: Design guide for the Data Studio interface. The OPMS-to-S3 import follows that guide once MTR issues the landing-zone detail.
