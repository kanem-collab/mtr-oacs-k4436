"""Every alarm and media route is mounted, documented, and behind the sign-in check.

That /alarms/filters is matched before /alarms/{alarm_id} is shown by test_filters_endpoint in
test_alarms_api.py: if it were not, "filters" would be read as an alarm ID and get a 422.
"""

import pytest
from fastapi import FastAPI
from httpx2 import AsyncClient

ROUTES = {
    ("get", "/api/v1/alarms"),
    ("get", "/api/v1/alarms/filters"),
    ("get", "/api/v1/alarms/{alarm_id}"),
    ("get", "/api/v1/media/{media_id}/content"),
}
SAMPLE_ID = "00000000-0000-0000-0000-000000000000"


def test_routes_are_in_the_openapi_description(app: FastAPI) -> None:
    paths = app.openapi()["paths"]
    documented = {(method, path) for path, ops in paths.items() for method in ops}
    assert documented >= ROUTES


@pytest.mark.db
@pytest.mark.parametrize(
    "path",
    sorted(p.replace("{alarm_id}", SAMPLE_ID).replace("{media_id}", SAMPLE_ID) for _, p in ROUTES),
)
async def test_every_route_needs_a_session(db_client: AsyncClient, path: str) -> None:
    response = await db_client.get(path)
    assert response.status_code == 401
