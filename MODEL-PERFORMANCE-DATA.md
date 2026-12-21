# Model performance data

The Model Performance page reads small CSV files from `datasets/model_performance/`
(loader: `demo/app/server/modelPerformanceTiers.ts`, served at `/api/model-performance/held-out`
and `/api/model-performance/live`).

All files there are DUMMY data: they are named `dummy_*.csv` and `is_sample,true` in the
`*_meta.csv` files makes the page show the "Sample data" tag. To use real results, replace the rows,
set `is_sample,false`, and point the loader at the new file names. The page picks the change up on
the next request, with no restart.

- `dummy_held_out_*`: the AI team's fixed test-set results
- `dummy_live_*`: counts of detections that human reviewers marked Correct or Incorrect
