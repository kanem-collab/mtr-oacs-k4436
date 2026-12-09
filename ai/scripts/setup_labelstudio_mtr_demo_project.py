#!/usr/bin/env python3
"""Create or update the MTR_demo Label Studio project (OACS incorrect-detection queue)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from labelstudio_django_setup import setup_django  # noqa: E402

DEFAULT_DATA_DIR = REPO_ROOT / "data" / "labelstudio"
DEFAULT_CONFIG = REPO_ROOT / "ai/labelstudio/labeling_config_mtr_demo.xml"
PROJECT_TITLE = "MTR_demo"


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    p.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    p.add_argument("--project", type=str, default=PROJECT_TITLE)
    args = p.parse_args()

    if not args.config.is_file():
        print(f"error: config missing: {args.config}")
        return 1

    setup_django(args.data_dir.resolve())

    from django.contrib.auth import get_user_model
    from fsm.state_choices import ProjectStateChoices
    from fsm.state_models import ProjectState
    from organizations.models import Organization
    from projects.models import Project, ProjectMember, ProjectSummary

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

    port = __import__("os").environ.get("LABEL_STUDIO_PORT", "8081")
    print(f"project: {project.title!r} (id={project.id}, created={created})")
    print(f"open: http://localhost:{port}/projects/{project.id}/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())