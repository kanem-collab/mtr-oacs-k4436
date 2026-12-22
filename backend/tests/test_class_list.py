"""The versioned class list."""

import uuid
from collections.abc import AsyncIterator
from typing import Any

import pytest
from httpx2 import AsyncClient

from tests.alarm_data import add_alarms, record
from tests.api_users import sign_in_as
from tests.verification_data import cleanup_reviews

pytestmark = pytest.mark.db

VERSIONS = "/api/v1/classes/versions"


@pytest.fixture
async def alarm(database_url: str) -> AsyncIterator[uuid.UUID]:
    try:
        yield (await add_alarms(database_url, [record(0)]))[0]
    finally:
        await cleanup_reviews(database_url)


@pytest.fixture
async def api(db_client: AsyncClient, database_url: str, alarm: uuid.UUID) -> AsyncClient:
    await sign_in_as(db_client, database_url, ["admin"])
    return db_client


async def current(api: AsyncClient) -> dict[str, Any]:
    response = await api.get("/api/v1/classes")
    assert response.status_code == 200, response.text
    found: dict[str, Any] = response.json()
    return found


async def test_first_list(api: AsyncClient) -> None:
    found = await current(api)
    assert found["version"] == 1
    groups = [c["group"] for c in found["classes"]]
    assert (groups.count("false_alarm"), len(groups)) == (10, 20)


async def test_new_version_keeps_old_labels(
    api: AsyncClient, alarm: uuid.UUID, database_url: str
) -> None:
    body = {"previous_label_id": None, "verdict": "true_alarm", "classes": ["star", "spark"]}
    assert (await api.post(f"/api/v1/alarms/{alarm}/review", json=body)).status_code == 201

    classes = [c for c in (await current(api))["classes"] if c["code"] not in ("star", "sky")]
    spotlight = classes[0] | {
        "code": "moving_spotlight",
        "name": "Moving spotlight",
        "group": "false_alarm",
        "replaces": ["star"],
    }
    change = {"based_on": 1, "classes": [*classes, spotlight]}
    # "sky" would vanish without anyone saying so.
    response = await api.post(VERSIONS, json=change)
    assert response.status_code == 400
    assert "sky" in response.json()["error"]["message"]
    response = await api.post(VERSIONS, json=change | {"retired": ["sky"]})
    assert response.status_code == 201, response.text
    assert response.json()["version"] == 2
    assert await current(api) == response.json()

    review = (await api.get(f"/api/v1/alarms/{alarm}/review")).json()
    assert [(c["code"], c["current_codes"]) for c in review["labels"][0]["classes"]] == [
        ("spark", ["spark"]),
        ("star", ["moving_spotlight"]),
    ]
    # Followed through a second change, and an old code can no longer be used.
    renamed = [
        c
        | ({"code": "spotlight", "replaces": ["moving_spotlight"]} if "moving" in c["code"] else {})
        for c in (await current(api))["classes"]
    ]
    assert (await api.post(VERSIONS, json={"based_on": 2, "classes": renamed})).status_code == 201
    review = (await api.get(f"/api/v1/alarms/{alarm}/review")).json()
    assert review["labels"][0]["classes"][1]["current_codes"] == ["spotlight"]
    body["previous_label_id"] = review["labels"][0]["id"]
    response = await api.post(f"/api/v1/alarms/{alarm}/review", json=body)
    assert response.json()["error"]["code"] == "invalid_class"


async def test_refused_changes(api: AsyncClient, database_url: str) -> None:
    classes = (await current(api))["classes"]
    for change, status in [
        ({"based_on": 7, "classes": classes}, 409),
        ({"based_on": 1, "classes": [*classes, classes[0]]}, 400),
        ({"based_on": 1, "classes": classes, "retired": ["star"]}, 400),
        ({"based_on": 1, "classes": classes, "retired": ["wizard"]}, 400),
        ({"based_on": 1, "classes": [classes[0] | {"threshold": 2}]}, 422),
    ]:
        assert (await api.post(VERSIONS, json=change)).status_code == status
    await sign_in_as(api, database_url, ["ml_engineer"])
    response = await api.post(VERSIONS, json={"based_on": 1, "classes": classes})
    assert response.status_code == 403
    assert (await current(api))["version"] == 1
