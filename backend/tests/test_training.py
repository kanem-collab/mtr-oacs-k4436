"""The Training data page: coverage, decisions, sending to Label Studio and reading boxes back."""

import json
import re
import uuid
from collections.abc import AsyncIterator, Iterator
from typing import Any

import httpx2
import pytest
from httpx2 import AsyncClient

from tests.alarm_data import add_alarms, media_files, record
from tests.api_users import sign_in_as
from tests.verification_data import cleanup_reviews

pytestmark = pytest.mark.db

TOKEN = "test-token"
MEDIA_BASE = "http://oacs.test"


class FakeLabelStudio:
    """Enough of Label Studio's API for these tests."""

    def __init__(self) -> None:
        self.projects: dict[int, dict[str, Any]] = {}
        self.tasks: dict[int, dict[str, Any]] = {}
        self.fail_task_number: int | None = None  # refuse the nth task made
        self.made = 0
        self.next_id = 1

    def _id(self) -> int:
        self.next_id += 1
        return self.next_id

    def annotate(
        self, task_id: int, result: list[dict[str, Any]], *, cancelled: bool = False
    ) -> None:
        self.tasks[task_id].setdefault("annotations", []).append(
            {
                "result": result,
                "completed_by": 7,
                "was_cancelled": cancelled,
                "updated_at": f"2026-12-23T0{len(self.tasks[task_id]['annotations'])}:00:00Z",
            }
        )

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        if request.headers.get("Authorization") != f"Token {TOKEN}":
            return httpx2.Response(401)
        path, method = request.url.path, request.method
        body = json.loads(request.content) if request.content else {}
        if path == "/api/projects" and method == "GET":
            return httpx2.Response(200, json={"results": list(self.projects.values())})
        if path == "/api/projects" and method == "POST":
            project = {"id": self._id(), **body}
            self.projects[project["id"]] = project
            return httpx2.Response(201, json=project)
        if (m := re.fullmatch(r"/api/projects/(\d+)", path)) and method == "PATCH":
            self.projects[int(m[1])].update(body)
            return httpx2.Response(200, json=self.projects[int(m[1])])
        if path == "/api/tasks" and method == "POST":
            self.made += 1
            if self.made == self.fail_task_number:
                return httpx2.Response(500)
            task = {"id": self._id(), "project": body["project"], "data": body["data"]}
            self.tasks[task["id"]] = task
            return httpx2.Response(201, json=task)
        if (m := re.fullmatch(r"/api/tasks/(\d+)", path)) and method == "DELETE":
            self.tasks.pop(int(m[1]))
            return httpx2.Response(204)
        if (m := re.fullmatch(r"/api/projects/(\d+)/export", path)) and method == "GET":
            found = [t for t in self.tasks.values() if t["project"] == int(m[1])]
            return httpx2.Response(200, json=found)
        if path == "/api/users" and method == "GET":
            return httpx2.Response(200, json=[{"id": 7, "email": "boxer@example.com"}])
        return httpx2.Response(404)


@pytest.fixture(autouse=True)
def label_studio(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeLabelStudio]:
    fake = FakeLabelStudio()
    monkeypatch.setenv("OACS_LABEL_STUDIO_API_TOKEN", TOKEN)
    monkeypatch.setenv("OACS_LABEL_STUDIO_URL", "http://ls.test")
    monkeypatch.setenv("OACS_LABEL_STUDIO_MEDIA_BASE", MEDIA_BASE)
    monkeypatch.setattr(
        "oacs.services.training.label_studio.TRANSPORT", httpx2.MockTransport(fake.handle)
    )
    yield fake


@pytest.fixture
async def alarms(database_url: str) -> AsyncIterator[list[uuid.UUID]]:
    try:
        yield await add_alarms(
            database_url, [record(n, media=media_files(n)) for n in range(4)] + [record(4)]
        )
    finally:
        await cleanup_reviews(database_url)


@pytest.fixture
async def api(db_client: AsyncClient, database_url: str, alarms: list[uuid.UUID]) -> AsyncClient:
    await sign_in_as(db_client, database_url, ["admin"])
    return db_client


async def review(api: AsyncClient, alarm: uuid.UUID, verdict: str, classes: list[str]) -> None:
    body = {"previous_label_id": None, "verdict": verdict, "classes": classes}
    response = await api.post(f"/api/v1/alarms/{alarm}/review", json=body)
    assert response.status_code == 201, response.text


async def coverage(api: AsyncClient) -> dict[str, dict[str, Any]]:
    response = await api.get("/api/v1/training/coverage")
    assert response.status_code == 200, response.text
    found = response.json()
    assert found["targets"] == {"training": 25, "test": 5}
    assert found["label_studio_url"] == "http://ls.test"
    return {r["group"]: r for r in found["rows"]}


async def decide(api: AsyncClient, alarms: list[uuid.UUID], purpose: str, **values: Any) -> Any:
    body = {"alarm_ids": [str(a) for a in alarms], "purpose": purpose} | values
    response = await api.post("/api/v1/training/decisions", json=body)
    assert response.status_code == 200, response.text
    return response.json()


async def candidate(api: AsyncClient, group: str, alarm: uuid.UUID) -> dict[str, Any]:
    response = await api.get("/api/v1/training/candidates", params={"group": group})
    assert response.status_code == 200, response.text
    found: dict[str, Any] = next(c for c in response.json() if c["alarm_id"] == str(alarm))
    return found


async def test_coverage(api: AsyncClient, alarms: list[uuid.UUID]) -> None:
    await review(api, alarms[0], "true_alarm", ["excessive_spark", "section_insulator"])
    await review(api, alarms[1], "true_alarm", ["excessive_spark"])
    await review(api, alarms[2], "false_alarm", [])
    await review(api, alarms[3], "uncertain", ["spark"])  # not verified
    rows = await coverage(api)
    assert [g for g in rows][:3] == ["normal_spark", "spark", "excessive_spark"]
    assert list(rows)[-1] == "false_alarm"
    counts = {g: r["verified"] for g, r in rows.items() if r["verified"]}
    assert counts == {"excessive_spark": 2, "section_insulator": 1, "false_alarm": 1}


async def test_send_for_training(
    api: AsyncClient, alarms: list[uuid.UUID], label_studio: FakeLabelStudio
) -> None:
    await review(api, alarms[0], "true_alarm", ["excessive_spark"])
    outcome = await decide(api, [alarms[0]], "training", cameras=["left", "right"])
    assert outcome == {"done": [str(alarms[0])], "failed": []}

    (project,) = label_studio.projects.values()
    assert project["title"] == "OACS training"
    assert 'value="Excessive spark"' in project["label_config"]
    tasks = sorted(label_studio.tasks.values(), key=lambda t: t["data"]["camera"])
    assert [t["data"]["camera"] for t in tasks] == ["left", "right"]
    data = tasks[0]["data"]
    assert data["oacs_alarm_id"] == str(alarms[0])
    assert data["verified"] == "Verified: True alarm — Excessive spark"
    assert re.fullmatch(
        rf"{MEDIA_BASE}/api/v1/media/[0-9a-f-]+/content\?expires=\d+&signature=\S+", data["video"]
    )
    # The signed link is accepted without a session: the file is missing, not forbidden.
    api.cookies.clear()
    opened = await api.get(data["video"].removeprefix(MEDIA_BASE))
    assert opened.status_code == 404, opened.text


async def test_decisions_are_final(
    api: AsyncClient, alarms: list[uuid.UUID], label_studio: FakeLabelStudio
) -> None:
    for alarm in alarms[:2]:
        await review(api, alarm, "true_alarm", ["spark"])
    await decide(api, [alarms[0]], "training", cameras=["left"])
    await decide(api, [alarms[1]], "test")
    again = await decide(api, alarms[:2], "training", cameras=["left"])
    assert again["done"] == []
    assert {f["message"] for f in again["failed"]} == {
        "Already sent for training",
        "Kept for testing",
    }
    assert len(label_studio.tasks) == 1
    row = (await coverage(api))["spark"]
    assert (row["training"], row["test"]) == (1, 1)


async def test_hold_skip_and_clear(api: AsyncClient, alarms: list[uuid.UUID]) -> None:
    await review(api, alarms[0], "true_alarm", ["yellow_flame"])
    await decide(api, [alarms[0]], "hold")
    assert (await coverage(api))["yellow_flame"]["hold"] == 1
    await decide(api, [alarms[0]], "skip")
    row = (await coverage(api))["yellow_flame"]
    assert (row["hold"], row["skip"]) == (0, 1)
    await decide(api, [alarms[0]], "clear")
    assert (await candidate(api, "yellow_flame", alarms[0]))["pick"] is None
    # A held alarm can still be sent.
    await decide(api, [alarms[0]], "hold")
    assert (await decide(api, [alarms[0]], "training", cameras=["right"]))["failed"] == []


async def test_a_failed_send_keeps_nothing(
    api: AsyncClient, alarms: list[uuid.UUID], label_studio: FakeLabelStudio
) -> None:
    await review(api, alarms[0], "true_alarm", ["spark"])
    label_studio.fail_task_number = 2
    outcome = await decide(api, [alarms[0]], "training", cameras=["left", "right"])
    assert outcome["done"] == []
    assert "HTTP 500" in outcome["failed"][0]["message"]
    assert label_studio.tasks == {}  # the first camera's task was taken back
    assert (await candidate(api, "spark", alarms[0]))["pick"] is None


async def test_refresh_reads_the_boxes(
    api: AsyncClient, alarms: list[uuid.UUID], label_studio: FakeLabelStudio
) -> None:
    await review(api, alarms[0], "true_alarm", ["excessive_spark"])
    await decide(api, [alarms[0]], "training", cameras=["left", "right"])
    tasks = {t["data"]["camera"]: t["id"] for t in label_studio.tasks.values()}
    box = {"type": "videorectangle", "value": {"labels": ["Excessive spark"], "sequence": []}}
    label_studio.annotate(tasks["left"], [box])
    label_studio.annotate(tasks["right"], [box], cancelled=True)
    response = await api.post("/api/v1/training/refresh")
    assert response.json() == {"changed": 1}
    found = {
        t["camera"]: t
        for t in (await candidate(api, "excessive_spark", alarms[0]))["pick"]["tasks"]
    }
    assert (found["left"]["boxes"], found["left"]["box_classes"]) == (1, ["Excessive spark"])
    assert found["left"]["annotated_by"] == "boxer@example.com"
    assert (
        found["left"]["url"]
        == f"http://ls.test/projects/{label_studio.tasks[tasks['left']]['project']}/data?task={tasks['left']}"
    )
    assert found["right"]["boxes"] is None  # skipped, not submitted
    assert (await coverage(api))["excessive_spark"]["boxed"] == 0
    label_studio.annotate(tasks["right"], [])  # nothing there
    await api.post("/api/v1/training/refresh")
    assert (await coverage(api))["excessive_spark"]["boxed"] == 1
    assert (await api.post("/api/v1/training/refresh")).json() == {"changed": 0}


async def test_refused(api: AsyncClient, alarms: list[uuid.UUID], database_url: str) -> None:
    await review(api, alarms[0], "uncertain", ["spark"])
    await review(api, alarms[1], "true_alarm", ["spark"])
    outcome = await decide(api, [alarms[0], alarms[4]], "test")
    assert [f["message"] for f in outcome["failed"]] == ["Not verified yet", "Not verified yet"]
    for body in (
        {"alarm_ids": [str(alarms[1])], "purpose": "training"},
        {"alarm_ids": [str(alarms[1])], "purpose": "hold", "cameras": ["left"]},
        {"alarm_ids": [], "purpose": "hold"},
    ):
        assert (await api.post("/api/v1/training/decisions", json=body)).status_code == 422
    response = await api.get("/api/v1/training/candidates", params={"group": "lighting"})
    assert response.json()["error"]["code"] == "invalid_class"
    await sign_in_as(api, database_url, ["operator"])
    assert (await api.get("/api/v1/training/coverage")).status_code == 403
