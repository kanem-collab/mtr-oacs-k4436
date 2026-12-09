#!/usr/bin/env python3
"""Prefix bbox task image URLs so DOCUMENT_ROOT can be repo data/ (single LS instance)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from urllib.parse import quote, unquote, urlparse, parse_qs

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "ai" / "scripts"))
from labelstudio_django_setup import setup_django  # noqa: E402

PREFIX = "curated/frames/"
BBOX_PROJECTS = ("mtr_section_insulator", "mtr_neutral_section")


def fix_url(url: str) -> str | None:
    if not url or not url.startswith("/data/local-files/"):
        return None
    parsed = urlparse(url)
    qs = parse_qs(parsed.query)
    rel = unquote(qs.get("d", [""])[0]).replace("\\", "/")
    if not rel or rel.startswith(PREFIX) or rel.startswith("curated/clips/"):
        return None
    new_rel = PREFIX + rel.lstrip("/")
    return f"/data/local-files/?d={quote(new_rel, safe='/')}"


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data-dir", type=Path, default=REPO_ROOT / "data" / "labelstudio")
    args = p.parse_args()
    setup_django(args.data_dir.resolve())

    from projects.models import Project
    from tasks.models import Task

    updated = 0
    for title in BBOX_PROJECTS:
        proj = Project.objects.filter(title=title).first()
        if not proj:
            continue
        for task in Task.objects.filter(project=proj):
            data = dict(task.data or {})
            new_url = fix_url(data.get("image", ""))
            if new_url:
                data["image"] = new_url
                task.data = data
                task.save(update_fields=["data"])
                updated += 1
    print(f"updated {updated} bbox task image URLs with {PREFIX!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())