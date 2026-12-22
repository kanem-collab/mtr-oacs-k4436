"""Label Studio's REST API, for the clips an administrator sends to have boxes drawn.

Label Studio keeps its own copy of what is sent: the task's data, with a signed link to the
video, and the annotations people submit. OACS records the task IDs and reads the annotations
back.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Any

import httpx2

from oacs.core.errors import AppError

# Tests put a fake Label Studio here.
TRANSPORT: httpx2.AsyncBaseTransport | None = None
TIMEOUT_SECONDS = 20


class LabelStudioError(AppError):
    code = "label_studio_error"
    status_code = 502


@dataclass(frozen=True, slots=True)
class Annotation:
    result: list[dict[str, Any]]
    by: str | None
    at: datetime | None


class LabelStudio:
    def __init__(self, url: str, token: str) -> None:
        self.url = url.rstrip("/")
        self._token = token

    def task_url(self, project_id: int, task_id: int) -> str:
        """Where a person opens the task."""
        return f"{self.url}/projects/{project_id}/data?task={task_id}"

    async def ensure_project(self, title: str, label_config: str) -> int:
        """The project with this title, made or brought in step with ``label_config``."""
        found = await self._call("GET", "/api/projects", params={"page_size": 1000})
        projects = found["results"] if isinstance(found, dict) else found
        project = next((p for p in projects if p.get("title") == title), None)
        if project is None:
            made = await self._call(
                "POST", "/api/projects", json={"title": title, "label_config": label_config}
            )
            return int(made["id"])
        if project.get("label_config") != label_config:
            # Refused if it would drop a class that annotations already use.
            await self._call(
                "PATCH", f"/api/projects/{project['id']}", json={"label_config": label_config}
            )
        return int(project["id"])

    async def create_task(self, project_id: int, data: dict[str, Any]) -> int:
        made = await self._call("POST", "/api/tasks", json={"project": project_id, "data": data})
        return int(made["id"])

    async def delete_task(self, task_id: int) -> None:
        await self._call("DELETE", f"/api/tasks/{task_id}")

    async def annotations(self, project_id: int) -> dict[int, Annotation]:
        """The newest submitted annotation of each task that has one, by task ID."""
        tasks = await self._call(
            "GET",
            f"/api/projects/{project_id}/export",
            params={"exportType": "JSON", "download_all_tasks": "true"},
        )
        users = await self._call("GET", "/api/users")
        emails = {u["id"]: u.get("email") for u in users}
        found: dict[int, Annotation] = {}
        for task in tasks:
            submitted = [a for a in task.get("annotations") or [] if not a.get("was_cancelled")]
            if not submitted:
                continue
            newest = max(submitted, key=lambda a: a.get("updated_at") or "")
            by = newest.get("completed_by")
            email = by.get("email") if isinstance(by, dict) else emails.get(by)
            at = newest.get("updated_at")
            found[int(task["id"])] = Annotation(
                result=list(newest.get("result") or []),
                by=email,
                at=datetime.fromisoformat(at.replace("Z", "+00:00")) if at else None,
            )
        return found

    async def _call(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> Any:
        if not self._token:
            raise LabelStudioError("Set OACS_LABEL_STUDIO_API_TOKEN to use Label Studio")
        try:
            async with httpx2.AsyncClient(
                base_url=self.url,
                headers={"Authorization": f"Token {self._token}"},
                timeout=TIMEOUT_SECONDS,
                transport=TRANSPORT,
            ) as client:
                response = await client.request(method, path, json=json, params=params)
        except httpx2.HTTPError:
            raise LabelStudioError(f"Label Studio is not reachable at {self.url}") from None
        if response.status_code >= 400:
            raise LabelStudioError(
                f"Label Studio refused {method} {path.split('?')[0]}: HTTP {response.status_code}"
            )
        return response.json() if response.content else None
