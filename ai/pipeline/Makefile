# Thin shortcuts — real code is: python -m ai.pipeline (from repo root)
ROOT := $(abspath ../..)
PY_LS := cd $(ROOT) && $(ROOT)/.venv-labelstudio/bin/python -m ai.pipeline
PY_YOLO := cd $(ROOT) && $(ROOT)/.venv-yolo/bin/python -m ai.pipeline
VAL ?= 0.2
CONF ?= 0.5
DEVICE ?= 0

.PHONY: help ls export prepare-spark prepare-ohl train-spark train-spark-dualhead train-ohl overlay overlay-legacy-si

help:
	@echo "Pipeline (run from repo): python -m ai.pipeline <command>"
	@echo ""
	@echo "make ls"
	@echo "make export [VAL=0.2]"
	@echo "make prepare-spark"
	@echo "make train-spark          # after prepare-spark (GPU)"
	@echo "make train-spark-dualhead # experimental dual-head spark (GPU)"
	@echo "make overlay EVENT=488094 [EXTRA='--legacy-section-insulator']"

ls:
	bash $(ROOT)/ai/scripts/start_labelstudio.sh

export:
	$(PY_LS) export taxonomy --val-fraction $(VAL) --keep-legacy

prepare-spark:
	$(PY_LS) prepare spark-dataset

train-spark:
	$(PY_YOLO) train spark --device $(DEVICE)

train-spark-dualhead:
	$(PY_YOLO) train spark-dualhead --device $(DEVICE)

prepare-ohl:
	$(PY_LS) prepare ohl-structure

train-spark:
	$(PY_YOLO) train spark --device $(DEVICE)

train-ohl:
	$(PY_YOLO) train ohl --device $(DEVICE)
	@test -n "$(EVENT)$(VIDEO)" || (echo "Set EVENT= or VIDEO="; exit 1)
	@if [ -n "$(EVENT)" ]; then \
	  $(PY_YOLO) demo overlay --event-id $(EVENT) --conf $(CONF) --device $(DEVICE) $(EXTRA); \
	else \
	  $(PY_YOLO) demo overlay --video "$(VIDEO)" --conf $(CONF) --device $(DEVICE) $(EXTRA); \
	fi

overlay-legacy-si:
	@test -n "$(VIDEO)" || (echo "Set VIDEO="; exit 1)
	$(PY_YOLO) demo overlay --video "$(VIDEO)" --legacy-section-insulator --conf $(CONF) --device $(DEVICE)