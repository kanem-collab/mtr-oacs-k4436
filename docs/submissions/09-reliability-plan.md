# Reliability Plan

**Contract:** Q115388 — OACS for TML and TCL (K4436 & C6067)

**PS clauses:** §5 technical requirements (availability and response), §9.2 maintenance during the Defects Liability Period, §13 Reliability Plan.

**Type of review:** Approval. Due 14 days from commencement. Working date: 9 December 2026.

**Status:** Draft. Numbers below are the contract numbers, not measured results. Measured results come later in the Model Verification Record and the T&C records.

## Targets the system is built to

| Target | Figure | Where it is used |
| --- | --- | --- |
| Availability | 99% | Web, API, and inference jobs while the system is in service |
| Response | Within 5 seconds | Server, API, and dashboard charts |
| Daily ingest | A full traffic day, at least 800 HD clips of 5 seconds, cut-off no earlier than 1:00 am | Results available by noon the next day |
| Classification | F1 at least 0.80 on every class, and better than EAL on the four shared spark classes | Before a model is offered for deployment |
| Verification | F1 greater than 0.95 on at least 2,000 random processed alarms per line | Model Verification Record after UAT |

## What is watched

- Ingest: clips received, clips failed, time from OPMS drop to result.
- Inference: job success, job failure, time to complete the daily batch.
- Model: F1 per class against the last agreed ground truth, and drift against the training set.
- Application: API errors, chart timeouts over 5 seconds, failed sign-ins.
- Hosting: AWS account health inside the MTR landing zone. WAF in front of the web server. TLS on the path. Logs kept 180 days.

A failed daily batch is an incident, not a silent retry, once the system is accepted.

## Defects Liability Period

The DLP is 2 years from acceptance. Kodifly pays the cloud cost until the end of the DLP. HK$150,000 of the contract price is the allowance for that cost.

| Event | Clock | Who |
| --- | --- | --- |
| Crash or corruption of the Delivered System | Tell Wing within 120 minutes on a working day | Leo |
| Same event | Fix within 24 hours on a working day | Kane, title to confirm |
| Model below the F1 gate after a retrain | Do not promote. The previous approved model stays live | Gabriel |

Notification to MTR staff for an operational alarm is a product function (pop-up and email). It is separate from Leo's 120-minute report to the Engineer.

## Recovery

1. Leo tells Wing what failed, when it was seen, and what users can still do.
2. The live model is left in place unless the failure is the model itself returning corrupt output. In that case the last approved model is restored.
3. The fix is recorded in a Software Release Note within 7 days of the change.
4. If Kodifly does not provide the maintenance, MTR may buy the repair and charge Kodifly (PS §9.2.4).

## Not claimed in this draft

This plan does not attach a measured availability report. There is no production system yet. The first evidence will be the T&C records.
