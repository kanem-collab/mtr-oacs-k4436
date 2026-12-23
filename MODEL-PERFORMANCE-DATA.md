# Model performance data

The page has two sources, served at `/api/v1/model-performance/held-out` and
`/api/v1/model-performance/live`.

**Held-out test set.** Read from the `model_evaluations` table, one row per test of a model
version. Nothing is overwritten. The ML service sends a result with a connected system's key to
`POST /api/v1/model-evaluations`; scores are fractions from 0 to 1. See
`backend/src/oacs/schemas/verification/evaluation.py` for the fields.

**Live (human-verified).** Counted from the database: reviewers' Correct and Incorrect verdicts on
the model's detections (loader: `backend/src/oacs/services/verification/metrics.py`). Only the
newest verdict on each detection counts. A reviewer can say why a detection was wrong (`reason`:
`wrong_box`, `wrong_class` or `false_positive`); the review screen does not ask for it yet.
