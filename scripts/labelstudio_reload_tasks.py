#!/usr/bin/env python3
"""Replace all tasks in a Label Studio project from an import JSON file."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--project", type=str, default="mtr_section_insulator")
    p.add_argument("--import-json", type=Path, required=True)
    p.add_argument("--data-dir", type=Path, default=REPO_ROOT / "data" / "labelstudio")
    args = p.parse_args()

    import_json = (REPO_ROOT / args.import_json).resolve() if not args.import_json.is_absolute() else args.import_json.resolve()
    data_dir = args.data_dir.resolve() if args.data_dir.is_absolute() else (REPO_ROOT / args.data_dir).resolve()

    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "core.settings.label_studio")
    os.environ["LABEL_STUDIO_BASE_DATA_DIR"] = str(data_dir)

    ls_pkg = None
    for venv in (".venv-labelstudio",):
        candidate = REPO_ROOT / venv / "lib" / "python3.11" / "site-packages" / "label_studio"
        if candidate.is_dir():
            ls_pkg = candidate
            break
    if ls_pkg is None:
        print("error: .venv-labelstudio not found", file=sys.stderr)
        return 1

    sys.path.insert(0, str(ls_pkg))
    os.chdir(ls_pkg)

    import django

    django.setup()

    from projects.models import Project
    from tasks.models import Prediction, Task

    tasks = json.loads(import_json.read_text(encoding="utf-8"))
    project = Project.objects.get(title=args.project)
    deleted, _ = Task.objects.filter(project=project).delete()
    print(f"deleted {deleted} related rows for project {project.title!r}")

    pred_count = 0
    for item in tasks:
        task = Task.objects.create(
            project=project,
            data=item["data"],
            meta=item.get("meta", {}),
        )
        for pred in item.get("predictions") or []:
            Prediction.objects.create(
                task=task,
                project=project,
                result=pred.get("result", []),
                score=pred.get("score"),
                model_version=pred.get("model_version", ""),
            )
            pred_count += 1

    print(f"imported {len(tasks)} tasks into {project.title!r}")
    if pred_count:
        print(f"imported {pred_count} predictions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
