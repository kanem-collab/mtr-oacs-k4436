"""POST /alarms/{id}/media."""

import uuid
from pathlib import Path

import pytest
from httpx2 import AsyncClient, Response

from tests.alarm_data import add_alarms, media_files, record
from tests.api_users import sign_in_as
from tests.test_media_api import media_client  # noqa: F401

pytestmark = pytest.mark.db
JPEG = b"\xff\xd8\xff\xe0 a picture"
MP4 = b"\x00\x00\x00\x18ftypisom a clip"


async def upload(client: AsyncClient, alarm: object, data: bytes, camera: str = "left") -> Response:
    return await client.post(
        f"/api/v1/alarms/{alarm}/media", data={"camera": camera}, files={"file": ("x.bin", data)}
    )


async def test_fill_an_alarm_that_has_images_only(
    media_client: AsyncClient,  # noqa: F811
    database_url: str,
    tmp_path: Path,
) -> None:
    (alarm,) = await add_alarms(database_url, [record(1, media=media_files(1, kinds=["image"]))])
    first = await upload(media_client, alarm, MP4)
    assert first.status_code == 201, first.text
    assert not first.json()["media_complete"]
    second = (await upload(media_client, alarm, MP4 + b"2", "right")).json()
    assert second["media_complete"] and len(second["media"]) == 4

    clip = next(m for m in second["media"] if (m["kind"], m["camera"]) == ("video", "right"))
    assert (await media_client.get(clip["url"])).content == MP4 + b"2"

    # What is there stays.
    again = await upload(media_client, alarm, JPEG)
    assert (again.status_code, again.json()["error"]["code"]) == (409, "media_exists")
    stored = [path for path in (tmp_path / "uploads").rglob("*") if path.is_file()]
    assert len(stored) == 2


async def test_refusals(media_client: AsyncClient, database_url: str) -> None:  # noqa: F811
    (alarm,) = await add_alarms(database_url, [record(2)])
    page = await upload(media_client, alarm, b"<script>")
    assert page.json()["error"]["code"] == "invalid_file"
    assert (await upload(media_client, alarm, JPEG, "middle")).status_code == 422
    assert (await upload(media_client, uuid.uuid4(), JPEG)).status_code == 404
    await sign_in_as(media_client, database_url, ["viewer"])
    assert (await upload(media_client, alarm, JPEG)).status_code == 403
