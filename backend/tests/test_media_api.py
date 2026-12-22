"""GET /media/{id}/content: whole files, byte ranges, missing files and protection."""

from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from httpx2 import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from oacs.main import create_app
from oacs.models.alarms import MediaFile
from oacs.settings import Environment, Settings
from tests.alarm_data import add_alarms, cleanup, media_files, record, sign_in
from tests.api_users import sign_in_as

pytestmark = pytest.mark.db

VIDEO = bytes(range(256)) * 400  # 102,400 bytes


@pytest.fixture
async def media_client(database_url: str, tmp_path: Path) -> AsyncIterator[AsyncClient]:
    """A signed-in client whose media root is a temporary folder holding alarm 0's files.

    Its right-hand video is recorded in the database but missing from storage.
    """
    folder = tmp_path / "test"
    folder.mkdir()
    for camera in ("left", "right"):
        (folder / f"0_{camera}.jpg").write_bytes(b"\xff\xd8 jpeg " + camera.encode())
    (folder / "0_left.mp4").write_bytes(VIDEO)
    await add_alarms(database_url, [record(0, media=media_files(0))])

    settings = Settings(
        environment=Environment.TEST,
        log_json=False,
        realtime_enabled=False,
        database_url=database_url,
        media_root=tmp_path,
        _env_file=None,
    )
    app = create_app(settings)
    try:
        async with (
            app.router.lifespan_context(app),
            AsyncClient(
                transport=ASGITransport(app=app, raise_app_exceptions=False),
                base_url="http://test",
            ) as client,
        ):
            await sign_in(client, database_url)
            yield client
    finally:
        await cleanup(database_url)


async def media_id(database_url: str, storage_key: str) -> str:
    engine = create_async_engine(database_url)
    try:
        async with AsyncSession(engine) as session:
            query = select(MediaFile.id).where(MediaFile.storage_key == storage_key)
            return str((await session.execute(query)).scalar_one())
    finally:
        await engine.dispose()


def url(media: str) -> str:
    return f"/api/v1/media/{media}/content"


async def test_whole_file(media_client: AsyncClient, database_url: str) -> None:
    response = await media_client.get(url(await media_id(database_url, "test/0_left.mp4")))
    assert response.status_code == 200
    assert response.content == VIDEO
    assert response.headers["content-type"] == "video/mp4"
    assert response.headers["content-length"] == str(len(VIDEO))
    assert response.headers["accept-ranges"] == "bytes"
    assert response.headers["cache-control"] == "private, max-age=300"


@pytest.mark.parametrize(
    ("header", "start", "end"),
    [("bytes=0-99", 0, 99), ("bytes=100000-", 100_000, 102_399), ("bytes=-50", 102_350, 102_399)],
)
async def test_byte_ranges(
    media_client: AsyncClient, database_url: str, header: str, start: int, end: int
) -> None:
    response = await media_client.get(
        url(await media_id(database_url, "test/0_left.mp4")), headers={"Range": header}
    )
    assert response.status_code == 206
    assert response.content == VIDEO[start : end + 1]
    assert response.headers["content-range"] == f"bytes {start}-{end}/{len(VIDEO)}"
    assert response.headers["content-length"] == str(end - start + 1)


async def test_range_outside_the_file(media_client: AsyncClient, database_url: str) -> None:
    response = await media_client.get(
        url(await media_id(database_url, "test/0_left.mp4")), headers={"Range": "bytes=999999-"}
    )
    assert response.status_code == 416
    assert response.headers["content-range"] == f"bytes */{len(VIDEO)}"


async def test_image(media_client: AsyncClient, database_url: str) -> None:
    response = await media_client.get(url(await media_id(database_url, "test/0_right.jpg")))
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"
    assert response.content.endswith(b"right")


async def test_file_missing_from_storage(media_client: AsyncClient, database_url: str) -> None:
    response = await media_client.get(url(await media_id(database_url, "test/0_right.mp4")))
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "media_not_found"


async def test_unknown_id(media_client: AsyncClient) -> None:
    response = await media_client.get(url("00000000-0000-0000-0000-000000000000"))
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "media_not_found"


async def test_thumbnail_url_from_the_list_works(media_client: AsyncClient) -> None:
    item = (await media_client.get("/api/v1/alarms")).json()["items"][0]
    response = await media_client.get(item["thumbnail_url"])
    assert response.status_code == 200
    assert response.content.endswith(b"left")


async def test_link_opens_one_file_without_a_session(media_client: AsyncClient) -> None:
    item = (await media_client.get("/api/v1/alarms")).json()["items"][0]
    detail = (await media_client.get(f"/api/v1/alarms/{item['id']}")).json()
    link, other = (m["url"] for m in detail["media"][:2])
    # With the session, the answer is only for this app's own origins.
    assert "access-control-allow-origin" not in (await media_client.get(link.split("?")[0])).headers
    media_client.cookies.clear()
    opened = await media_client.get(link)
    assert opened.status_code == 200
    # The link alone grants access, so another site's page (Label Studio) may read it.
    assert opened.headers["access-control-allow-origin"] == "*"
    # Not another file, not without its signature, and not a later expiry.
    path, query = link.split("?")
    assert (await media_client.get(f"{other.split('?')[0]}?{query}")).status_code == 401
    assert (await media_client.get(path)).status_code == 401
    later = link.replace("expires=", "expires=9")
    assert (await media_client.get(later)).status_code == 401


async def test_needs_alarms_view(media_client: AsyncClient, database_url: str) -> None:
    path = url(await media_id(database_url, "test/0_left.mp4"))
    await sign_in_as(media_client, database_url, [])
    denied = await media_client.get(path)
    assert (denied.status_code, denied.json()["error"]["code"]) == (403, "permission_denied")


async def test_needs_a_session(db_client: AsyncClient) -> None:
    assert (await db_client.get(url("00000000-0000-0000-0000-000000000000"))).status_code == 401
