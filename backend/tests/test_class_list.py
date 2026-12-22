"""The versioned class list."""

import uuid
from collections.abc import AsyncIterator
from typing import Any

import pytest
from httpx2 import AsyncClient

from tests.alarm_data import add_alarms, record
from tests.api_users import sign_in_as
from tests.verification_data import cleanup_reviews, fetch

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


TEN = [
    "normal_spark",
    "spark",
    "excessive_spark",
    "yellow_flame",
    "section_insulator",
    "overlap",
    "phase_break_neutral_section",
    "arc_short_duration",
    "arc_long_duration",
    "arc_other",
]


async def test_migrated_list(api: AsyncClient, database_url: str) -> None:
    """The ten classes of the classification table, each carried over from the first list."""
    found = await current(api)
    assert found["version"] == 2
    assert [c["code"] for c in found["classes"]] == TEN
    assert found["classes"][6]["name"] == "Neutral section / phase break"
    carried = await fetch(
        database_url,
        "SELECT a.code FROM class_remaps r JOIN alarm_classes a ON a.id = r.from_class_id "
        "JOIN class_lists l ON l.id = a.class_list_id WHERE l.version = 1",
    )
    assert sorted(r["code"] for r in carried) == sorted(TEN)


async def test_new_version_keeps_old_labels(
    api: AsyncClient, alarm: uuid.UUID, database_url: str
) -> None:
    body = {
        "previous_label_id": None,
        "verdict": "true_alarm",
        "classes": ["yellow_flame", "spark"],
    }
    assert (await api.post(f"/api/v1/alarms/{alarm}/review", json=body)).status_code == 201

    base = (await current(api))["version"]
    classes = [
        c for c in (await current(api))["classes"] if c["code"] not in ("yellow_flame", "arc_other")
    ]
    flame = classes[0] | {
        "code": "orange_flame",
        "name": "Orange flame",
        "replaces": ["yellow_flame"],
    }
    change = {"based_on": base, "classes": [*classes, flame]}
    # "arc_other" would vanish without anyone saying so.
    response = await api.post(VERSIONS, json=change)
    assert response.status_code == 400
    assert "arc_other" in response.json()["error"]["message"]
    response = await api.post(VERSIONS, json=change | {"retired": ["arc_other"]})
    assert response.status_code == 201, response.text
    assert response.json()["version"] == base + 1
    assert await current(api) == response.json()

    review = (await api.get(f"/api/v1/alarms/{alarm}/review")).json()
    assert [(c["code"], c["current_codes"]) for c in review["labels"][0]["classes"]] == [
        ("spark", ["spark"]),
        ("yellow_flame", ["orange_flame"]),
    ]
    # Followed through a second change, and an old code can no longer be used.
    renamed = [
        c | ({"code": "flame", "replaces": ["orange_flame"]} if c["code"] == "orange_flame" else {})
        for c in (await current(api))["classes"]
    ]
    assert (
        await api.post(VERSIONS, json={"based_on": base + 1, "classes": renamed})
    ).status_code == 201
    review = (await api.get(f"/api/v1/alarms/{alarm}/review")).json()
    assert review["labels"][0]["classes"][1]["current_codes"] == ["flame"]
    body["previous_label_id"] = review["labels"][0]["id"]
    response = await api.post(f"/api/v1/alarms/{alarm}/review", json=body)
    assert response.json()["error"]["code"] == "invalid_class"


async def test_refused_changes(api: AsyncClient, database_url: str) -> None:
    found = await current(api)
    base, classes = found["version"], found["classes"]
    for change, status in [
        ({"based_on": base + 5, "classes": classes}, 409),
        ({"based_on": base, "classes": [*classes, classes[0]]}, 400),
        ({"based_on": base, "classes": classes, "retired": ["spark"]}, 400),
        ({"based_on": base, "classes": classes, "retired": ["wizard"]}, 400),
        ({"based_on": base, "classes": [classes[0] | {"threshold": 2}]}, 422),
    ]:
        assert (await api.post(VERSIONS, json=change)).status_code == status
    await sign_in_as(api, database_url, ["ml_engineer"])
    response = await api.post(VERSIONS, json={"based_on": base, "classes": classes})
    assert response.status_code == 403
    assert (await current(api))["version"] == base
