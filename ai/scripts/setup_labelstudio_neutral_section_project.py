#!/usr/bin/env python3
"""Create mtr_neutral_section project in the main Label Studio instance and import tasks."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = REPO_ROOT / "data" / "labelstudio"
DEFAULT_CONFIG = REPO_ROOT / "ai/labelstudio/labeling_config_neutral_section.xml"
DEFAULT_IMPORT = REPO_ROOT / "data/labelstudio/neutral_section_tasks.json"
DEFAULT_FRAMES = REPO_ROOT / "data" / "curated" / "frames"
PROJECT_TITLE = "mtr_neutral_section"
LS_REL_DIR = "yolo crops"


def setup_django(data_dir: Path) -> None:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "core.settings.label_studio")
    os.environ["LABEL_STUDIO_BASE_DATA_DIR"] = str(data_dir)
    ls_pkg = REPO_ROOT / ".venv-labelstudio/lib/python3.11/site-packages/label_studio"
    if not ls_pkg.is_dir():
        raise SystemExit("error: .venv-labelstudio not found")
    sys.path.insert(0, str(ls_pkg))
    os.chdir(ls_pkg)
    import django

    django.setup()


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    p.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    p.add_argument("--import-json", type=Path, default=DEFAULT_IMPORT)
    p.add_argument("--project", type=str, default=PROJECT_TITLE)
    args = p.parse_args()

    setup_django(args.data_dir.resolve())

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

    storage_path = (DEFAULT_FRAMES / LS_REL_DIR).resolve()
    storage, storage_created = LocalFilesImportStorage.objects.get_or_create(
        project=project,
        path=str(storage_path),
        defaults={"use_blob_urls": True, "title": f"{LS_REL_DIR} frames"},
    )
    print(
        f"local storage: {'created' if storage_created else 'exists'} "
        f"(id={storage.id}, path={storage.path})"
    )

    tasks = json.loads(args.import_json.read_text(encoding="utf-8"))
    deleted, _ = Task.objects.filter(project=project).delete()
    print(f"project: {project.title!r} (id={project.id}, created={created})")
    print(f"deleted {deleted} old tasks")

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

    print(f"imported {len(tasks)} tasks, {pred_count} predictions")
    print(f"open: http://localhost:8081/projects/{project.id}/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
