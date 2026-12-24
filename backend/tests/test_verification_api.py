"""Reviewing alarms through the API: suggestions, labels, detection reviews and status."""

import asyncio
import uuid
from collections.abc import AsyncIterator
from typing import Any

import pytest
from httpx2 import AsyncClient

from oacs.services.verification.status import after_verdict
from tests.alarm_data import add_alarms, record
from tests.api_users import sign_in_as
from tests.verification_data import cleanup_reviews, detection, fetch, suggestion


@pytest.mark.parametrize(
    ("status", "verdict", "expected"),
    [
        ("unverified", "true_alarm", "verified"),
        ("in_review", "false_alarm", "verified"),
        ("unverified", "uncertain", "in_review"),
        ("follow_up", "true_alarm", "follow_up"),
        ("closed", "true_alarm", "closed"),
        ("closed", "false_alarm", "verified"),
        ("follow_up", "uncertain", "in_review"),
    ],
)
def test_status_after_a_verdict(status: str, verdict: str, expected: str) -> None:
    assert after_verdict(status, verdict) == expected


@pytest.fixture
async def alarms(database_url: str) -> AsyncIterator[list[uuid.UUID]]:
    try:
        yield await add_alarms(
            database_url,
            [record(0), record(1), record(2, line_code="tcl", train_no="T16")],
        )
    finally:
        await cleanup_reviews(database_url)


@pytest.fixture
async def api(db_client: AsyncClient, database_url: str, alarms: list[uuid.UUID]) -> AsyncClient:
    await sign_in_as(db_client, database_url, ["ml_engineer"])
    return db_client


def url(alarm: uuid.UUID, path: str = "review") -> str:
    return f"/api/v1/alarms/{alarm}/{path}"


async def ok(response: Any, status: int = 201) -> Any:
    assert response.status_code == status, response.text
    return response.json()


async def suggest(api: AsyncClient, alarm: uuid.UUID, **values: Any) -> dict[str, Any]:
    """Save a suggestion; returns it as the review shows it."""
    created = await ok(await api.post(url(alarm, "suggestions"), json=suggestion(**values)))
    found = (await ok(await api.get(url(alarm)), 200))["suggestions"]
    return next(s for s in found if s["id"] == created["id"])


def label(**values: Any) -> dict[str, Any]:
    return {"previous_label_id": None, "verdict": "true_alarm"} | values


def error(response: Any) -> tuple[int, str]:
    return response.status_code, response.json()["error"]["code"]


@pytest.mark.db
async def test_suggestion_does_not_decide(api: AsyncClient, alarms: list[uuid.UUID]) -> None:
    saved = await suggest(api, alarms[0])
    # Each class has its own threshold; results below it are kept.
    assert [(c["code"], c["counts"]) for c in saved["classes"]] == [
        ("section_insulator", True),
        ("spark", False),
    ]
    assert [(d["camera"], d["class"]["counts"]) for d in saved["detections"]] == [
        ("left", True),
        ("right", False),
    ]
    assert saved["detections"][0]["box"] == {"x": 0.5, "y": 0.5, "width": 0.1, "height": 0.2}
    review = await ok(await api.get(url(alarms[0])), 200)
    assert review["verification_status"] == "unverified"
    assert review["labels"] == []


@pytest.mark.db
async def test_newest_run_of_each_model(api: AsyncClient, alarms: list[uuid.UUID]) -> None:
    await suggest(api, alarms[0])
    newer = await suggest(api, alarms[0], model_version="2.2")
    video = await suggest(
        api,
        alarms[0],
        model_name="arc-video",
        model_type="video",
        detections=[detection(frame_end=40, end_ms=1600)],
    )
    found = (await ok(await api.get(url(alarms[0])), 200))["suggestions"]
    assert [s["id"] for s in found] == [video["id"], newer["id"]]


@pytest.mark.db
async def test_save_everything_at_once(
    api: AsyncClient, alarms: list[uuid.UUID], database_url: str
) -> None:
    saved = await suggest(api, alarms[0])
    boxes = [d["id"] for d in saved["detections"]]
    review = await ok(
        await api.post(
            url(alarms[0]),
            json=label(
                classes=["section_insulator", "excessive_spark"],
                segments=[{"camera": "left", "start_ms": 100, "end_ms": 900}],
                tags=["night", " night ", "tunnel"],
                note=" Clear arc ",
                detections=[
                    {"detection_id": boxes[0], "verdict": "correct"},
                    {"detection_id": boxes[1], "verdict": "incorrect", "note": "Lamp"},
                ],
            ),
        )
    )
    assert review["verification_status"] == "verified"
    (made,) = review["labels"]
    assert (made["verdict"], made["source"], made["by"]) == ("true_alarm", "review", "Test User")
    # In the class list's order.
    assert [c["code"] for c in made["classes"]] == ["excessive_spark", "section_insulator"]
    assert made["segments"] == [{"camera": "left", "start_ms": 100, "end_ms": 900}]
    assert (made["tags"], made["note"]) == (["night", "tunnel"], "Clear arc")
    reviews = [d["review"] for d in review["suggestions"][0]["detections"]]
    assert [(r["verdict"], r["note"]) for r in reviews] == [
        ("correct", None),
        ("incorrect", "Lamp"),
    ]
    queue = await ok(await api.get("/api/v1/alarms", params={"status": "verified"}), 200)
    assert [a["id"] for a in queue["items"]] == [str(alarms[0])]

    (log,) = await fetch(
        database_url,
        "SELECT * FROM audit_records WHERE entity_id = :id AND action = 'alarm.labelled'",
        id=str(alarms[0]),
    )
    assert log["user_id"] is not None
    assert log["before"]["status"] == "unverified"
    assert log["after"]["verdict"] == "true_alarm"
    assert log["after"]["detections"] == {boxes[0]: "correct", boxes[1]: "incorrect"}


@pytest.mark.db
async def test_history_and_conflict(api: AsyncClient, alarms: list[uuid.UUID]) -> None:
    first = (await ok(await api.post(url(alarms[0]), json=label())))["labels"][0]["id"]
    # Someone who had not seen the first label cannot bury it.
    assert error(await api.post(url(alarms[0]), json=label())) == (409, "label_changed")
    second = await ok(
        await api.post(url(alarms[0]), json=label(previous_label_id=first, verdict="false_alarm"))
    )
    assert [x["verdict"] for x in second["labels"]] == ["false_alarm", "true_alarm"]


@pytest.mark.db
async def test_two_reviewers_at_once(api: AsyncClient, alarms: list[uuid.UUID]) -> None:
    answers = await asyncio.gather(
        *(api.post(url(alarms[0]), json=label(verdict=v)) for v in ("true_alarm", "false_alarm"))
    )
    assert sorted(a.status_code for a in answers) == [201, 409]
    assert len((await ok(await api.get(url(alarms[0])), 200))["labels"]) == 1


@pytest.mark.db
async def test_a_refused_save_leaves_nothing(
    api: AsyncClient, alarms: list[uuid.UUID], database_url: str
) -> None:
    mine = await suggest(api, alarms[0])
    other = await suggest(api, alarms[1])
    good = {"detection_id": mine["detections"][0]["id"], "verdict": "correct"}
    foreign = {"detection_id": other["detections"][0]["id"], "verdict": "correct"}
    refused = [
        (label(classes=["wizard"]), (400, "invalid_class")),
        (label(detections=[good, foreign]), (404, "detection_not_found")),
        (label(detections=[good, good]), (400, "duplicate_detection")),
        (label(accepted_suggestion_id=other["id"]), (404, "suggestion_not_found")),
        (label(verdict="maybe"), (422, "validation_error")),
        ({"verdict": "true_alarm"}, (422, "validation_error")),
        (
            label(segments=[{"camera": "left", "start_ms": 5, "end_ms": 5}]),
            (422, "validation_error"),
        ),
    ]
    for body, expected in refused:
        assert error(await api.post(url(alarms[0]), json=body)) == expected, body
    review = await ok(await api.get(url(alarms[0])), 200)
    assert (review["verification_status"], review["labels"]) == ("unverified", [])
    assert all(d["review"] is None for d in review["suggestions"][0]["detections"])
    assert not await fetch(
        database_url,
        "SELECT 1 FROM audit_records WHERE entity_id = :id AND action = 'alarm.labelled'",
        id=str(alarms[0]),
    )


@pytest.mark.db
async def test_review_one_detection(api: AsyncClient, alarms: list[uuid.UUID]) -> None:
    box = (await suggest(api, alarms[0]))["detections"][0]["id"]
    path = url(alarms[0], f"detections/{box}/review")
    await ok(await api.post(path, json={"verdict": "correct"}))
    review = await ok(await api.post(path, json={"verdict": "incorrect"}))
    assert review["verification_status"] == "in_review"
    assert review["labels"] == []
    assert review["suggestions"][0]["detections"][0]["review"]["verdict"] == "incorrect"
    wrong_alarm = url(alarms[1], f"detections/{box}/review")
    assert error(await api.post(wrong_alarm, json={"verdict": "correct"})) == (
        404,
        "detection_not_found",
    )


@pytest.mark.db
async def test_status_moves(api: AsyncClient, alarms: list[uuid.UUID], database_url: str) -> None:
    path = url(alarms[0], "status")

    async def move(status: str, **more: Any) -> Any:
        return await api.post(path, json={"status": status} | more)

    assert error(await move("follow_up")) == (409, "invalid_status")
    assert (await move("in_review")).json() == {"verification_status": "in_review"}
    assert (await move("unverified")).status_code == 200
    # Only a verdict verifies an alarm.
    assert error(await move("verified")) == (422, "validation_error")

    first = (await ok(await api.post(url(alarms[0]), json=label(verdict="false_alarm"))))["labels"]
    assert error(await move("follow_up")) == (409, "invalid_status")
    await ok(await api.post(url(alarms[0]), json=label(previous_label_id=first[0]["id"])))
    assert (await move("follow_up")).status_code == 200
    # An ML engineer cannot close it; a maintenance engineer can, with a note.
    assert error(await move("closed", note="Fixed")) == (403, "permission_denied")
    await sign_in_as(api, database_url, ["maintenance_engineer"])
    assert error(await move("closed")) == (400, "note_required")
    assert (await move("closed", note="Fixed")).status_code == 200


@pytest.mark.db
async def test_uncertain_keeps_its_review_open(api: AsyncClient, alarms: list[uuid.UUID]) -> None:
    review = await ok(await api.post(url(alarms[0]), json=label(verdict="uncertain")))
    assert review["verification_status"] == "in_review"
    response = await api.post(url(alarms[0], "status"), json={"status": "unverified"})
    assert error(response) == (409, "invalid_status")


@pytest.mark.db
async def test_next_unverified(api: AsyncClient, alarms: list[uuid.UUID]) -> None:
    async def following(**params: Any) -> str | None:
        found = await ok(await api.get("/api/v1/alarms/next-unverified", params=params), 200)
        return found and found["id"]

    assert await following() == str(alarms[0])
    assert await following(line="tcl") == str(alarms[2])
    await ok(await api.post(url(alarms[0]), json=label()))
    assert await following() == str(alarms[1])
    assert await following(train="none") is None
    assert await following(context_label="none") is None


@pytest.mark.db
async def test_who_may_do_what(
    api: AsyncClient, alarms: list[uuid.UUID], database_url: str
) -> None:
    denied = (403, "permission_denied")
    await sign_in_as(api, database_url, ["viewer"])
    assert (await api.get(url(alarms[0]))).status_code == 200
    assert error(await api.post(url(alarms[0]), json=label())) == denied
    assert error(await api.post(url(alarms[0], "status"), json={"status": "in_review"})) == denied
    await sign_in_as(api, database_url, ["operator"])
    assert error(await api.post(url(alarms[0], "suggestions"), json=suggestion())) == denied
    assert (await api.post(url(alarms[0]), json=label())).status_code == 201


@pytest.mark.db
async def test_a_system_suggests_but_never_labels(
    api: AsyncClient, alarms: list[uuid.UUID], database_url: str
) -> None:
    await sign_in_as(api, database_url, ["admin"])
    system = await ok(
        await api.post(
            "/api/v1/systems",
            json={
                "name": f"ML {uuid.uuid4().hex[:8]}",
                "permissions": ["ml.run", "alarms.view", "alarms.review"],
            },
        )
    )
    key = await ok(await api.post(f"/api/v1/systems/{system['id']}/keys", json={}))
    api.cookies.clear()
    headers = {"Authorization": f"Bearer {key['key']}"}
    await ok(await api.post(url(alarms[0], "suggestions"), json=suggestion(), headers=headers))
    assert (await api.post(url(alarms[0]), json=label(), headers=headers)).status_code == 403
    (log,) = await fetch(
        database_url,
        "SELECT * FROM audit_records WHERE entity_id = :id",
        id=str(alarms[0]),
    )
    assert (str(log["system_id"]), log["user_id"]) == (system["id"], None)


@pytest.mark.db
@pytest.mark.parametrize(
    "bad",
    [
        {"classes": [{"code": "wizard", "confidence": 0.5}]},
        {"classes": [{"code": "spark", "confidence": 0.5}] * 2},
        {"classes": [{"code": "spark", "confidence": 1.5}]},
        {"detections": [detection(frame_end=9)]},
        {"detections": [detection(box={"x": 0.5, "y": 0.5, "width": 0, "height": 0.1})]},
        {"detections": [detection(camera="roof")]},
    ],
)
async def test_bad_suggestions(
    api: AsyncClient, alarms: list[uuid.UUID], bad: dict[str, Any]
) -> None:
    response = await api.post(url(alarms[0], "suggestions"), json=suggestion(**bad))
    assert response.status_code in (400, 422), response.text
    assert (await ok(await api.get(url(alarms[0])), 200))["suggestions"] == []


@pytest.mark.db
async def test_unknown_alarm(api: AsyncClient) -> None:
    missing = uuid.uuid4()
    for response in (
        await api.get(url(missing)),
        await api.post(url(missing), json=label()),
        await api.post(url(missing, "status"), json={"status": "in_review"}),
        await api.post(url(missing, "suggestions"), json=suggestion()),
    ):
        assert error(response) == (404, "alarm_not_found")


@pytest.mark.db
async def test_live_model_performance(api: AsyncClient, alarms: list[uuid.UUID]) -> None:
    async def live() -> dict[str, Any]:
        return await ok(await api.get("/api/v1/model-performance/live"), 200)

    assert (await live())["reviewed_detections"] == 0

    saved = await suggest(
        api, alarms[0], detections=[detection(), detection(class_code="section_insulator")]
    )
    boxes = {d["class"]["code"]: d["id"] for d in saved["detections"]}

    async def review(code: str, verdict: str, reason: str | None = None) -> None:
        path = url(alarms[0], f"detections/{boxes[code]}/review")
        response = await api.post(path, json={"verdict": verdict, "reason": reason})
        assert response.is_success, response.text

    await review("spark", "incorrect")
    await review("spark", "correct")  # a changed mind counts once
    await review("section_insulator", "incorrect", "wrong_box")

    path = url(alarms[0], f"detections/{boxes['spark']}/review")
    refused = await api.post(path, json={"verdict": "correct", "reason": "wrong_box"})
    assert refused.status_code == 422, refused.text

    found = await live()
    assert found["incorrect_reasons"] == [{"reason": "wrong_box", "count": 1}]
    assert found["is_sample"] is False
    assert found["reviewed_detections"] == 2
    assert found["right_wrong"] == [
        {"group": "spark", "right": 1, "wrong": 0},
        {"group": "no_spark", "right": 0, "wrong": 0},
        {"group": "equipment", "right": 0, "wrong": 1},
    ]
    named = {c.get("name", c["group"]): (c["right"], c["wrong"]) for c in found["by_class"]}
    assert len(named) == 11  # the ten classes and false alarms
    assert named["Spark"] == (1, 0)
    assert named["Section insulator"] == (0, 1)
    assert named["no_spark"] == (0, 0)


def evaluation(**values: Any) -> dict[str, Any]:
    return {
        "model_name": "yolo-spark",
        "model_version": "1.0",
        "model_type": "frame",
        "spark_f1": 0.5,
        "spark_map50": 0.4,
        "ohl_f1": 0.7,
        "ohl_map50": 0.6,
        "target_images_per_class": 300,
        "per_class": [
            {
                "group": "spark",
                "name": "Spark",
                "precision": 0.5,
                "recall": 0.25,
                "f1": 0.33,
                "train_images": 120,
            }
        ],
        "right_wrong": [{"group": "spark", "right": 10, "wrong": 5}],
    } | values


@pytest.mark.db
async def test_held_out_results_by_version(api: AsyncClient) -> None:
    path = "/api/v1/model-performance/held-out"
    assert await ok(await api.get(path), 200) == {"versions": [], "result": None}

    first = await ok(await api.post("/api/v1/model-evaluations", json=evaluation()))
    await ok(await api.post("/api/v1/model-evaluations", json=evaluation(model_version="2.0")))

    newest = await ok(await api.get(path), 200)
    assert [v["model_version"] for v in newest["versions"]] == ["2.0", "1.0"]
    assert newest["result"]["model_version"] == "2.0"
    older = await ok(await api.get(path, params={"id": first["id"]}), 200)
    assert older["result"]["model_version"] == "1.0"
    assert older["result"]["per_class"][0]["train_images"] == 120
    assert error(await api.get(path, params={"id": str(uuid.uuid4())})) == (
        404,
        "evaluation_not_found",
    )
    bad = await api.post("/api/v1/model-evaluations", json=evaluation(spark_f1=51))
    assert bad.status_code == 422, bad.text
    half = [evaluation()["per_class"][0] | {"right": 3}]
    bad = await api.post("/api/v1/model-evaluations", json=evaluation(per_class=half))
    assert bad.status_code == 422, bad.text
    twice = evaluation()["right_wrong"] * 2
    bad = await api.post("/api/v1/model-evaluations", json=evaluation(right_wrong=twice))
    assert bad.status_code == 422, bad.text
