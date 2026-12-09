#!/usr/bin/env python3
"""Relabel videorectangle annotations in the taxonomy LS project (completion JSON only)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "ai"))
sys.path.insert(0, str(REPO_ROOT / "ai" / "scripts"))

from labelstudio_django_setup import setup_django  # noqa: E402

from oacs_taxonomy import CLASS_ID_TO_LABEL, IDENTIFIED_CLASSES  # noqa: E402

DEFAULT_DB = REPO_ROOT / "data" / "labelstudio" / "label_studio.sqlite3"


def _relayout_result(result: list[dict], from_label: str, to_label: str) -> tuple[list[dict], int]:
    changes = 0
    out: list[dict] = []
    for item in result:
        item = dict(item)
        if item.get("type") != "videorectangle":
            out.append(item)
            continue
        val = dict(item.get("value") or {})
        for key in ("labels", "rectanglelabels"):
            if key not in val:
                continue
            labs = list(val[key] or [])
            new_labs = [to_label if x == from_label else x for x in labs]
            if new_labs != labs:
                changes += 1
            val[key] = new_labs
        item["value"] = val
        out.append(item)
    return out, changes


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--from-label", required=True, choices=IDENTIFIED_CLASSES)
    p.add_argument("--to-label", required=True, choices=IDENTIFIED_CLASSES)
    p.add_argument("--project", default="Positive classes (10)")
    p.add_argument("--db", type=Path, default=DEFAULT_DB)
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()

    if args.from_label == args.to_label:
        print("from-label and to-label must differ", file=sys.stderr)
        return 1

    setup_django(REPO_ROOT / "data" / "labelstudio")

    from projects.models import Project
    from tasks.models import Annotation

    project = Project.objects.filter(title=args.project).first()
    if not project:
        print(f"project not found: {args.project!r}", file=sys.stderr)
        return 1

    completions = Annotation.objects.filter(task__project_id=project.id, was_cancelled=False)
    touched_tasks: set[int] = set()
    box_changes = 0
    completion_changes = 0

    for ann in completions:
        result = ann.result or []
        new_result, n = _relayout_result(result, args.from_label, args.to_label)
        if n == 0:
            continue
        box_changes += n
        completion_changes += 1
        touched_tasks.add(ann.task_id)
        if not args.dry_run:
            ann.result = new_result
            ann.save(update_fields=["result"])

    print(
        f"project {project.id} ({project.title!r}): "
        f"{completion_changes} completions, {box_changes} box relabels, "
        f"{len(touched_tasks)} tasks"
    )
    print(f"  {args.from_label!r} -> {args.to_label!r}")
    if args.dry_run:
        print("  (dry-run — no DB writes)")
    else:
        to_id = next(k for k, v in CLASS_ID_TO_LABEL.items() if v == args.to_label)
        print(f"  export class_id hint: {to_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())