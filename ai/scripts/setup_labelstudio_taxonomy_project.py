#!/usr/bin/env python3
"""Create mtr_oacs_taxonomy_v0 project and import triage tasks."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from labelstudio_django_setup import setup_django  # noqa: E402
from labelstudio_taxonomy_queue import task_key_from_row  # noqa: E402

DEFAULT_DATA_DIR = REPO_ROOT / "data" / "labelstudio"
DEFAULT_CONFIG = REPO_ROOT / "ai/labelstudio/labeling_config_oacs_taxonomy.xml"
DEFAULT_IMPORT = REPO_ROOT / "data/labelstudio_taxonomy/taxonomy_tasks.json"
PROJECT_TITLE = "LABEL HERE — positive classes (10)"
MEDIA_ROOT = REPO_ROOT / "data"


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    p.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    p.add_argument("--import-json", type=Path, default=DEFAULT_IMPORT)
    p.add_argument("--project", type=str, default=PROJECT_TITLE)
    p.add_argument("--replace-tasks", action="store_true", help="Delete existing tasks before import.")
    p.add_argument(
        "--append-tasks",
        action="store_true",
        help="Keep existing tasks; only add tasks whose task_key is not already queued.",
    )
    p.add_argument(
        "--config-only",
        action="store_true",
        help="Update labeling config only (no task import).",
    )
    args = p.parse_args()

    setup_django(args.data_dir.resolve())

    if args.config_only:
        from organizations.models import Organization
        from projects.models import Project

        org = Organization.objects.first()
        label_config = args.config.read_text(encoding="utf-8")
        project = Project.objects.filter(title=args.project).first()
        if not project and args.project.startswith("LABEL HERE"):
            project = Project.objects.filter(title="Positive classes (10)").first()
        if not project:
            print(f"error: project {args.project!r} missing")
            return 1
        project.label_config = label_config
        if org and project.organization_id != org.id:
            project.organization = org
        project.save(update_fields=["label_config", "organization"])
        print(f"updated label config for {args.project!r} (id={project.id})")
        return 0

    if not args.import_json.is_file():
        print(f"error: {args.import_json} missing — run build_labelstudio_taxonomy_tasks.py")
        return 1

    from django.contrib.auth import get_user_model
    from fsm.state_choices import ProjectStateChoices
    from fsm.state_models import ProjectState
    from io_storages.localfiles.models import LocalFilesImportStorage
    from organizations.models import Organization
    from projects.models import Project, ProjectMember, ProjectSummary
    from tasks.models import Prediction, Task

    org = Organization.objects.first()
    User = get_user_model()
    label_config = args.config.read_text(encoding="utf-8")
    project = Project.objects.filter(title=args.project).first()
    if not project and "positive classes" in args.project.lower():
        project = Project.objects.filter(title="Positive classes (10)").first()
    if not project and args.project.startswith("LABEL HERE"):
        project = Project.objects.filter(title="Positive classes (10)").first()
    created = False
    if not project:
        project, created = Project.objects.get_or_create(
            title=args.project,
            defaults={"label_config": label_config, "organization": org},
        )
    updated = False
    if org and project.organization_id != org.id:
        project.organization = org
        updated = True
    if not project.created_by_id:
        project.created_by = User.objects.filter(is_active=True).first()
        updated = True
    if project.label_config != label_config:
        project.label_config = label_config
        updated = True
    if updated:
        project.save()

    for attr, val in (
        ("show_collab_predictions", False),
        ("show_prediction_events", False),
        ("evaluate_predictions_automatically", False),
        ("show_skip_button", True),
    ):
        if hasattr(project, attr):
            setattr(project, attr, val)
    if hasattr(project, "is_published"):
        project.is_published = True
    project.save()

    for user in User.objects.filter(is_active=True):
        ProjectMember.objects.get_or_create(
            user=user, project=project, defaults={"enabled": True}
        )
    if not ProjectState.objects.filter(project=project).exists():
        creator = project.created_by
        ProjectState.objects.create(
            project=project,
            organization_id=project.organization_id,
            state=ProjectStateChoices.CREATED,
            triggered_by=creator,
            created_by_id=creator.id if creator else None,
        )
    ProjectSummary.objects.get_or_create(project=project)

    storage_path = MEDIA_ROOT.resolve()
    storage, storage_created = LocalFilesImportStorage.objects.get_or_create(
        project=project,
        path=str(storage_path),
        defaults={"use_blob_urls": True, "title": "OPMS data (MTR sample)"},
    )
    print(
        f"local storage: {'created' if storage_created else 'exists'} "
        f"(id={storage.id}, path={storage.path})"
    )

    if args.replace_tasks and args.append_tasks:
        print("error: use --replace-tasks or --append-tasks, not both")
        return 1

    tasks = json.loads(args.import_json.read_text(encoding="utf-8"))
    if args.replace_tasks:
        deleted, _ = Task.objects.filter(project=project).delete()
        print(f"deleted {deleted} old tasks")

    existing_keys: set[str] = set()
    if args.append_tasks:
        for t in Task.objects.filter(project=project).only("data", "meta"):
            data = t.data or {}
            meta = t.meta or {}
            k = task_key_from_row(data, meta)
            if k:
                existing_keys.add(k)

    before = Task.objects.filter(project=project).count()
    pred_count = 0
    skipped_dup = 0
    for item in tasks:
        k = task_key_from_row(item.get("data") or {}, item.get("meta") or {})
        if args.append_tasks and k and k in existing_keys:
            skipped_dup += 1
            continue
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
        if k:
            existing_keys.add(k)

    after = Task.objects.filter(project=project).count()
    print(f"project: {project.title!r} (id={project.id}, created={created})")
    if args.append_tasks and skipped_dup:
        print(f"skipped {skipped_dup} duplicate task_key(s) already queued")
    print(f"tasks: {before} -> {after} (+{after - before} new)")
    print(f"predictions: {pred_count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())