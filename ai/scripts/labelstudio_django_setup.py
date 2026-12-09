"""Shared Django bootstrap for headless Label Studio scripts."""

from __future__ import annotations

import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def setup_django(data_dir: Path) -> None:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "core.settings.label_studio")
    os.environ["LABEL_STUDIO_BASE_DATA_DIR"] = str(data_dir.resolve())
    ls_pkg = REPO_ROOT / ".venv-labelstudio/lib/python3.11/site-packages/label_studio"
    if not ls_pkg.is_dir():
        raise SystemExit("error: .venv-labelstudio not found — run ai/scripts/setup_labelstudio_taxonomy.sh")
    if str(ls_pkg) not in sys.path:
        sys.path.insert(0, str(ls_pkg))
    os.chdir(ls_pkg)
    import django

    django.setup()