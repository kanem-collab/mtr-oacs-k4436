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

## Demo overlay (two-branch)

After `train spark` and `train ohl`:

```bash
.venv-yolo/bin/python -m ai.pipeline demo overlay --video path/to/clip.mp4 --spark-multiclass --ohl-structure
```

Default confidence floors: **sparks 0.3** (`--spark-conf`), **OHL / legacy / per-class heads 0.5** (`--conf`).

Outputs land under `ai/models/demos/model_yolo_v1/SAMPLE_<n>_<video_stem>/` for the current pipeline (`--spark-multiclass` / `--ohl-structure`). See `ai/models/demos/README.md`.

Single-branch examples: `--spark-multiclass` only, or `--ohl-structure` only. Via Make (from repo root): `make -C ai/pipeline overlay VIDEO=path/to/clip.mp4 EXTRA='--spark-multiclass --ohl-structure'`.