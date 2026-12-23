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


# ---------------------------------------------------------------- retraining runs


async def boxed_alarm(
    api: AsyncClient, label_studio: FakeLabelStudio, alarm: uuid.UUID, classes: list[str]
) -> None:
    """Review the alarm, send its left camera for training and submit a box for it."""
    await review(api, alarm, "true_alarm" if classes else "false_alarm", classes)
    before = set(label_studio.tasks)
    await decide(api, [alarm], "training", cameras=["left"])
    (task,) = set(label_studio.tasks) - before
    box = {"type": "videorectangle", "value": {"labels": ["Spark"], "sequence": []}}
    label_studio.annotate(task, [box] if classes else [])
    assert (await api.post("/api/v1/training/refresh")).status_code == 200


async def run_preview(api: AsyncClient, *groups: str) -> dict[str, int]:
    response = await api.get("/api/v1/training/runs/preview", params={"group": list(groups)})
    assert response.status_code == 200, response.text
    found: dict[str, int] = response.json()
    return found


async def test_a_run_takes_the_boxed_alarms_of_its_classes(
    api: AsyncClient, alarms: list[uuid.UUID], label_studio: FakeLabelStudio
) -> None:
    await boxed_alarm(api, label_studio, alarms[0], ["excessive_spark", "section_insulator"])
    await boxed_alarm(api, label_studio, alarms[1], ["yellow_flame"])
    await boxed_alarm(api, label_studio, alarms[2], [])  # a false alarm, nothing boxed
    await review(api, alarms[3], "true_alarm", ["excessive_spark"])
    await decide(api, [alarms[3]], "training", cameras=["left"])  # sent, not boxed yet
    # An alarm with two chosen classes counts once.
    assert await run_preview(api, "excessive_spark", "section_insulator") == {
        "alarms": 1,
        "clips": 1,
        "boxes": 1,
    }
    assert (await run_preview(api, "false_alarm"))["alarms"] == 1
    assert await run_preview(api) == {"alarms": 0, "clips": 0, "boxes": 0}

    response = await api.post(
        "/api/v1/training/runs", json={"groups": ["yellow_flame", "excessive_spark"]}
    )
    assert response.status_code == 201, response.text
    run = response.json()
    assert (run["groups"], run["alarms"], run["boxes"], run["status"]) == (
        ["excessive_spark", "yellow_flame"],
        2,
        2,
        "waiting",
    )
    assert run["class_list_version"] == 2 and run["started_by"] == "Test User"

    # The run keeps its boxes when they change in Label Studio afterwards.
    for task in label_studio.tasks.values():
        label_studio.annotate(task["id"], [])
    await api.post("/api/v1/training/refresh")
    snapshot = await api.get(f"/api/v1/training/runs/{run['id']}/snapshot")
    assert snapshot.status_code == 200
    assert 'filename="oacs-run-' in snapshot.headers["content-disposition"]
    body = snapshot.json()
    assert body["run"] == run["number"] and body["classes"] == run["groups"]
    assert {c["alarm"] for c in body["clips"]} == {"1000", "1001"}
    assert all(len(c["boxes"]) == 1 and c["video"].endswith("_left.mp4") for c in body["clips"])

    listed = (await api.get("/api/v1/training/runs")).json()
    assert [r["id"] for r in listed] == [run["id"]]


async def test_a_run_needs_boxed_alarms(
    api: AsyncClient, alarms: list[uuid.UUID], database_url: str
) -> None:
    await review(api, alarms[0], "true_alarm", ["spark"])
    await decide(api, [alarms[0]], "test")  # kept for testing: never trained on
    for body, code in (
        ({"groups": ["spark"]}, "nothing_to_train"),
        ({"groups": ["lighting"]}, "invalid_class"),
    ):
        response = await api.post("/api/v1/training/runs", json=body)
        assert (response.status_code, response.json()["error"]["code"]) == (400, code)
    assert (await api.post("/api/v1/training/runs", json={"groups": []})).status_code == 422
    assert (await api.get(f"/api/v1/training/runs/{uuid.uuid4()}/snapshot")).status_code == 404
    await sign_in_as(api, database_url, ["operator"])
    assert (await api.get("/api/v1/training/runs")).status_code == 403


# ---------------------------------------------------------------- the staging area


async def staging(api: AsyncClient) -> dict[str, Any]:
    response = await api.get("/api/v1/training/staging")
    assert response.status_code == 200, response.text
    found: dict[str, Any] = response.json()
    return found


async def test_held_alarms_wait_until_a_group_is_full(
    api: AsyncClient, alarms: list[uuid.UUID], label_studio: FakeLabelStudio
) -> None:
    await review(api, alarms[0], "true_alarm", ["yellow_flame", "spark"])
    for alarm in alarms[1:4]:
        await review(api, alarm, "true_alarm", ["yellow_flame"])
    await decide(api, alarms[:4], "hold")
    found = await staging(api)
    assert (found["threshold"], found["min"], found["max"]) == (8, 8, 10)
    groups = {g["group"]: g for g in found["groups"]}
    # In class-list order; an alarm with two classes waits in both groups.
    assert list(groups) == ["spark", "yellow_flame"]
    assert (groups["yellow_flame"]["count"], groups["yellow_flame"]["ready"]) == (4, False)
    assert groups["spark"]["alarms"][0]["image"].startswith("/api/v1/media/")

    # Too few: refused, and nothing is sent.
    url = "/api/v1/training/staging/yellow_flame/release"
    response = await api.post(url, json={"cameras": ["left"]})
    assert response.json()["error"]["code"] == "group_not_ready"
    assert label_studio.tasks == {}

    # The threshold stays between 8 and 10.
    for bad in (7, 11):
        response = await api.put("/api/v1/training/staging/threshold", json={"threshold": bad})
        assert response.json()["error"]["code"] == "invalid_threshold"
    put = await api.put("/api/v1/training/staging/threshold", json={"threshold": 9})
    assert put.json() == {"threshold": 9}
    assert (await staging(api))["threshold"] == 9


async def test_a_full_group_is_released_together(
    api: AsyncClient, database_url: str, label_studio: FakeLabelStudio
) -> None:
    many = await add_alarms(database_url, [record(n, media=media_files(n)) for n in range(10, 18)])
    for alarm in many:
        await review(api, alarm, "true_alarm", ["overlap"])
    await decide(api, many, "hold")
    assert (await staging(api))["groups"][0]["ready"] is True
    response = await api.post(
        "/api/v1/training/staging/overlap/release", json={"cameras": ["left", "right"]}
    )
    assert response.status_code == 200, response.text
    assert (len(response.json()["done"]), response.json()["failed"]) == (8, [])
    assert len(label_studio.tasks) == 16
    assert (await staging(api))["groups"] == []
    row = (await coverage(api))["overlap"]
    assert (row["training"], row["hold"]) == (8, 0)
    assert (
        await api.post("/api/v1/training/staging/overlap/release", json={"cameras": ["left"]})
    ).json()["error"]["code"] == "nothing_held"
    assert (
        await api.post("/api/v1/training/staging/overlap/release", json={"cameras": []})
    ).status_code == 422
