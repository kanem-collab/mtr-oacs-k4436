# Runbook

Operator entry: [`ai/pipeline/README.md`](../../../ai/pipeline/README.md)

```bash
cd /path/to/mtr-overhead-line-alarm
python -m ai.pipeline -h
make -C ai/pipeline help
```

## OHL structure (2-class insulator branch)

After taxonomy export:

```bash
.venv-labelstudio/bin/python -m ai.pipeline prepare ohl-structure
.venv-yolo/bin/python -m ai.pipeline train ohl
```

Or via Make from repo root: `make -C ai/pipeline prepare-ohl` then `make -C ai/pipeline train-ohl`.

## Spark dual-head (experimental)

Same `spark_tiers` dataset as the 3-class YOLO model, but one network with two heads: class-agnostic spark detection (nc=1) plus a tier classifier on RoI-pooled features.

```bash
.venv-yolo/bin/python -m ai.pipeline train spark-dualhead --device 0
.venv-yolo/bin/python -m ai.pipeline train spark-dualhead --smoke --device 0
```

Or: `make -C ai/pipeline train-spark-dualhead`. Weights: `ai/models/spark-dualhead-yolo/v2.1/dualhead.pt` (versioned folders: `v2.0/` = early-stopped run, `v2.1/` = full 120-epoch recipe).

Demo overlay (dual-head spark + optional OHL; outputs under `ai/models/demos/model_yolo_v2.1/`):

```bash
.venv-yolo/bin/python -m ai.pipeline demo overlay --video path/to/clip.mp4 --spark-dualhead --ohl-structure
```

Use `--spark-conf` (default 0.45) as the stage-1 spark confidence floor.

## Demo overlay (two-branch)

After `train spark` and `train ohl`:

```bash
.venv-yolo/bin/python -m ai.pipeline demo overlay --video path/to/clip.mp4 --spark-multiclass --ohl-structure
```

Default confidence floors: **sparks 0.45** (`--spark-conf`), **OHL / legacy / per-class heads 0.5** (`--conf`).

Outputs land under `ai/models/demos/model_yolo_v1/SAMPLE_<n>_<video_stem>/` for the current pipeline (`--spark-multiclass` / `--ohl-structure`). See `ai/models/demos/README.md`.

Single-branch examples: `--spark-multiclass` only, or `--ohl-structure` only. Via Make (from repo root): `make -C ai/pipeline overlay VIDEO=path/to/clip.mp4 EXTRA='--spark-multiclass --ohl-structure'`.