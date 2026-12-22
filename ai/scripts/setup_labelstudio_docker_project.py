#!/usr/bin/env python3
"""Create or update the MTR_demo project in the Docker Label Studio, through its API.

For backend/docker-compose.label-studio.yml. Reads LABEL_STUDIO_API_TOKEN from the environment or
backend/.env. Safe to run again: tasks and annotations are kept.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
CONFIG = REPO_ROOT / "ai/labelstudio/labeling_config_mtr_demo.xml"
TITLE = "MTR_demo"
CLIPS = "/label-studio/files/curated/verdict_clips"  # where the compose file mounts them


def setting(name: str, default: str = "") -> str:
    if os.environ.get(name):
        return os.environ[name]
    env = REPO_ROOT / "backend/.env"
    for line in env.read_text(encoding="utf-8").splitlines() if env.is_file() else []:
        key, _, value = line.partition("=")
        if key.strip() == name:
            return value.strip().strip("\"'")
    return default


URL = f"http://localhost:{setting('LABEL_STUDIO_PORT', '8082')}"


def call(method: str, path: str, body: dict | None = None):
    request = urllib.request.Request(
        URL + path,
        method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={
            "Authorization": f"Token {setting('LABEL_STUDIO_API_TOKEN')}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        raise SystemExit(f"error: {method} {path}: {exc.code} {exc.read().decode()[:500]}") from exc
    except urllib.error.URLError as exc:
        raise SystemExit(f"error: Label Studio is not reachable at {URL}: {exc.reason}") from exc


def main() -> None:
    projects = call("GET", "/api/projects?page_size=1000")["results"]
    project = next((p for p in projects if p["title"] == TITLE), None)
    body = {"title": TITLE, "label_config": CONFIG.read_text(encoding="utf-8")}
    if project:
        project = call("PATCH", f"/api/projects/{project['id']}", body)
    else:
        project = call("POST", "/api/projects", body)

    # Label Studio serves a local file only if a storage of the project covers its folder.
    storages = call("GET", f"/api/storages/localfiles?project={project['id']}")
    if not any(s["path"] == CLIPS for s in storages):
        call(
            "POST",
            "/api/storages/localfiles",
            {"project": project["id"], "title": "Clips", "path": CLIPS, "use_blob_urls": True},
        )
    print(f"{TITLE}: {URL}/projects/{project['id']}/")


if __name__ == "__main__":
    main()
