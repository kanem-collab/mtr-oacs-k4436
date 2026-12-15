#!/usr/bin/env python3
"""Import one Label Studio task via Django (local demo — no REST API token)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from labelstudio_django_setup import setup_django  # noqa: E402

DEFAULT_DATA_DIR = REPO_ROOT / "data" / "labelstudio"


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    p.add_argument("--project-id", type=int, required=True)
    p.add_argument("--data-json", type=str, required=True, help="Task data object as JSON")
    p.add_argument(
        "--predictions-json",
        type=str,
        default="",
        help="Optional prediction result array JSON (pre-annotations)",
    )
    args = p.parse_args()

    try:
        data = json.loads(args.data_json)
    except json.JSONDecodeError as exc:
        print(json.dumps({"error": f"invalid JSON: {exc}"}))
        return 1

    if not isinstance(data, dict):
        print(json.dumps({"error": "data-json must be a JSON object"}))
        return 1

    setup_django(args.data_dir.resolve())

    from projects.models import Project
    from tasks.models import Prediction, Task

    try:
        project = Project.objects.get(pk=args.project_id)
    except Project.DoesNotExist:
        print(json.dumps({"error": f"project id {args.project_id} not found"}))
        return 1

    predictions = None
    if args.predictions_json.strip():
        try:
            predictions = json.loads(args.predictions_json)
        except json.JSONDecodeError as exc:
            print(json.dumps({"error": f"invalid predictions JSON: {exc}"}))
            return 1
        if not isinstance(predictions, list):
            print(json.dumps({"error": "predictions-json must be a JSON array"}))
            return 1

    task = Task.objects.create(project=project, data=data, meta={})
    if predictions:
        Prediction.objects.create(
            task=task,
            result=predictions,
            model_version="oacs-demo",
            score=0.5,
        )
    print(json.dumps({"task_id": task.id, "error": None}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())