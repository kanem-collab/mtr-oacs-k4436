#!/usr/bin/env python3
"""Create or update a Label Studio user (password from env — never commit passwords)."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from labelstudio_django_setup import setup_django  # noqa: E402

DEFAULT_DATA_DIR = REPO_ROOT / "data" / "labelstudio"


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    p.add_argument("--email", type=str, required=True)
    p.add_argument(
        "--password",
        type=str,
        default=os.environ.get("LABEL_STUDIO_PASSWORD", ""),
        help="Set LABEL_STUDIO_PASSWORD in the environment (not stored in repo).",
    )
    p.add_argument("--make-superuser", action="store_true")
    args = p.parse_args()

    if not args.password:
        print("error: pass --password or set LABEL_STUDIO_PASSWORD", file=sys.stderr)
        return 2

    setup_django(args.data_dir.resolve())

    from django.contrib.auth import get_user_model
    from organizations.models import Organization, OrganizationMember
    from projects.models import Project, ProjectMember

    User = get_user_model()
    org = Organization.objects.first()
    if not org:
        print("error: no organization — start Label Studio once with -b", file=sys.stderr)
        return 1

    user, created = User.objects.get_or_create(
        email=args.email,
        defaults={"username": args.email},
    )
    user.set_password(args.password)
    if args.make_superuser:
        user.is_superuser = True
        user.is_staff = True
    user.is_active = True
    user.save()

    OrganizationMember.objects.get_or_create(
        user=user,
        organization=org,
    )

    for project in Project.objects.filter(organization=org):
        ProjectMember.objects.get_or_create(
            user=user, project=project, defaults={"enabled": True}
        )

    action = "created" if created else "updated"
    print(f"{action} user {args.email!r} (org {org.title!r})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())