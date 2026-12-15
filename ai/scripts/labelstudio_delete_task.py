#!/usr/bin/env python3
"""Delete one Label Studio task via Django (local demo)."""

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
    p.add_argument("--task-id", type=int, required=True)
    args = p.parse_args()

    setup_django(args.data_dir.resolve())

    from tasks.models import Task

    try:
        task = Task.objects.get(pk=args.task_id)
    except Task.DoesNotExist:
        print(json.dumps({"deleted": True, "task_id": args.task_id, "error": None, "already_gone": True}))
        return 0

    task.delete()
    print(json.dumps({"deleted": True, "task_id": args.task_id, "error": None}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())