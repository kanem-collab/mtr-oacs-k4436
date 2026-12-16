from fastapi import FastAPI
from httpx2 import AsyncClient

from oacs.core.errors import NotFoundError
from oacs.core.request_id import REQUEST_ID_HEADER


async def test_unknown_route_uses_error_format(client: AsyncClient) -> None:
    response = await client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    error = response.json()["error"]
    assert error["code"] == "not_found"
    assert error["reference"] == response.headers[REQUEST_ID_HEADER]


async def test_app_error_maps_to_status(app: FastAPI, client: AsyncClient) -> None:
    @app.get("/boom")
    async def boom() -> None:
        raise NotFoundError("Alarm 42 not found")

    response = await client.get("/boom")
    assert response.status_code == 404
    assert response.json()["error"]["message"] == "Alarm 42 not found"


async def test_unhandled_error_hides_details(app: FastAPI, client: AsyncClient) -> None:
    @app.get("/crash")
    async def crash() -> None:
        raise RuntimeError("secret internals")

    response = await client.get("/crash")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert "secret" not in response.text


async def test_request_id_is_echoed_when_valid(client: AsyncClient) -> None:
    response = await client.get("/health/live", headers={REQUEST_ID_HEADER: "abc-123"})
    assert response.headers[REQUEST_ID_HEADER] == "abc-123"


async def test_request_id_is_replaced_when_invalid(client: AsyncClient) -> None:
    response = await client.get("/health/live", headers={REQUEST_ID_HEADER: "bad id\n"})
    assert response.headers[REQUEST_ID_HEADER] != "bad id\n"
    assert len(response.headers[REQUEST_ID_HEADER]) == 32
