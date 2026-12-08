# Where Henry's briefing sits in the contract

**Contract:** Q115388, K4436 & C6067 — Overhead Line Alarm Classification System (OACS) and Dashboard for TML and TCL.

**From:** Henry Wong, 30 November 2026, to Leo, Kane, and Hira.

**Precedence Henry stated:** Purchase Order, Form of Tender, Schedule of Prices, MTR Conditions of Contract for IT Project (D/MTRCL/IT/COC/001/A4), Particular Specification. Kodifly declared full compliance, with no deviations. Round 2 and Round 3 Q&A replies are extra commitments at no extra cost. Round 3 is not in the attached pack; Waseem holds it.

| Briefing section | What it is | Governing document in the repo |
| --- | --- | --- |
| 1. The contract | Identity, value, dates, precedence | `po_102_8001012_0_us.pdf` (PO 8001012, 25 Nov 2026, delivery 30 Nov 2027). `appendix_q115388.pdf` (contacts, payment). `contract_doc_q115388.pdf` (signed Form of Tender, option prices, insurance annex, Schedule of Prices). Conditions of Contract are named but not in this folder. |
| 2. Background | Why OACS exists, lines, history | PS §1. OPMS false alarms on TML and TCL. EAL already has an older OACS. Public EAL overview: `docs/reference/9.5_OHLMonitoring_v4.pdf`. |
| 3. What we deliver | MMI, backend, models, MLOps, numbers, hosting, Q&A extras, DLP | PS §§3–5 (scope, functions, technical requirements). PS §5.5 (F1, verification record, video input). PS §5.8 and Appendix I (cloud-agnostic, on-premises move). PS §9.2 (DLP: report in 120 minutes, fix in 24 hours on a working day). Appendix E (quality plan shape). Round 1 and Round 2 PDFs for the rule builder, site-adjustment comparison, and F1-gated promotion. Round 3 moving-window and rule preview: not in the repo. |
| 4. Price breakdown | HK$1,280,000 and options | `contract_doc_q115388.pdf`, Schedule of Prices (Schedule A). Options: Light Rail 425k, Kwun Tong Line 425k, East Rail migration 450k, mast counting 200k. Option programmes are PS §§12.2–12.5. |
| 5. Programme | Week offsets and the design-submission clash | PS §12.1 base scope. PS §12.7 commencement is the Letter of Acceptance date. PS §13 System Design is 45 days before design starts, and the Prototype is 15 days before. That clash is real; Henry asked Wing to settle the order. |
| 6. Submissions due now | The submission register and insurance | PS §13 table (type of review and offset from commencement). PS Appendix A (fitness for duty; works safety classification N/A). Insurance: CoC 19.1/19.2 and Form of Tender Annex 2. Saad arranges the policies. |
| 7. Kick-off | Meeting, agenda, what to bring | Not a contract clause. Eunice Ngai's invite of 25 Nov, "[K4436&C6067] Pre-work Coordination Meeting with Kodifly". Teams 1 Dec 2026, 16:00–17:00 HKT. |
| 8. Contacts | MTR and Kodifly names | PO Appendix and Henry's note. Day-to-day Engineer-side lead: Wing Wong. |
| 9. Documents | File list and Drive links | `docs/tender/README.md`. SharePoint sample set "Q115388_TPQ" and the Sifu deal are outside the repo. |

Working assumption until the kick-off: commencement is 25 November 2026. PS §12.7 says commencement is the date in the Letter of Acceptance, which Henry treats as the PO.
