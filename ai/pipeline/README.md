# OACS ML pipeline

Code lives here in **five steps**. Each step is a folder; each command is `python -m ai.pipeline <step> …` from the **repo root**.

Class names and ids: `ai/oacs_taxonomy.py`  
Shipped weights (registry): [MODELS.md](MODELS.md)  
Why we train what we train: `docs/ai/model-strategy/model-strategy.md`

## Layout (read top to bottom)

```
ai/pipeline/
  paths.py           # every important folder (one place)
  cli.py             # wires commands to the steps below
  export/            # Step 2 — Label Studio → data/training/
  prepare/           # Step 3 — combine exports (e.g. spark tiers)
  train/             # Step 4 — YOLO training
  demo/              # Step 5 — overlay boxes on video
```

**Step 1 (label)** is Label Studio — not Python here. Start it with `make ls` or `bash ai/scripts/start_labelstudio.sh`.

## Typical flows

### Taxonomy bbox class (one detector per class — legacy path)

```bash
# 2 — pull keyframes + boxes from LS
.venv-labelstudio/bin/python -m ai.pipeline export taxonomy --val-fraction 0.2

# 4 — train one class (needs .venv-yolo + GPU)
.venv-yolo/bin/python -m ai.pipeline train taxonomy-class --class excessive_spark

# 5 — visualize (six heads or flags for legacy / spark-multi)
.venv-yolo/bin/python -m ai.pipeline demo overlay --event-id 488094
```

### Spark tiers (preferred — one model, three classes)

```bash
.venv-labelstudio/bin/python -m ai.pipeline export taxonomy
.venv-labelstudio/bin/python -m ai.pipeline prepare spark-dataset
.venv-yolo/bin/python -m ai.pipeline train spark
.venv-yolo/bin/python -m ai.pipeline demo overlay --event-id 488094 --spark-multiclass
```

### Production section insulator

```bash
.venv-labelstudio/bin/python -m ai.pipeline export section-insulator
.venv-yolo/bin/python -m ai.pipeline train section-insulator
.venv-yolo/bin/python -m ai.pipeline demo overlay --video path.mp4 --legacy-section-insulator
```

## Commands (short)

| Step | Command |
|------|---------|
| 2a | `python -m ai.pipeline export taxonomy` |
| 2b | `python -m ai.pipeline export section-insulator` |
| 3 | `python -m ai.pipeline prepare spark-dataset` |
| 4 | `python -m ai.pipeline train taxonomy-class --class <id>` |
| 4 | `python -m ai.pipeline train spark` |
| 4 | `python -m ai.pipeline train section-insulator` |
| 5 | `python -m ai.pipeline demo overlay --event-id …` |

`make -C ai/pipeline help` wraps the same commands with the right virtualenv.

## `ai/scripts/`

Queue tooling, VLM batches, ViViT, Label Studio setup — **not** part of this pipeline. Do not add new training logic there; extend `export/`, `prepare/`, `train/`, or `demo/` instead.