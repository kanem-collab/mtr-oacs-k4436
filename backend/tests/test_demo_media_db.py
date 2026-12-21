"""With a real session: the demo media route and the alarm media route both serve files."""

from pathlib import Path

import pytest

from tests.alarm_data import add_alarms, cleanup, media_files, record, sign_in
from tests.demo_data import create_demo_app, open_client
from tests.test_media_api import media_id

pytestmark = pytest.mark.db


async def test_both_media_routes_work(database_url: str, tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    folder = repo / "data" / "test"
    folder.mkdir(parents=True)
    for camera in ("left", "right"):
        (folder / f"0_{camera}.jpg").write_bytes(b"\xff\xd8 " + camera.encode())
        (folder / f"0_{camera}.mp4").write_bytes(b"video " + camera.encode())
    await add_alarms(database_url, [record(0, media=media_files(0))])
    app = create_demo_app(repo, database_url=database_url, media_root=repo / "data")
    try:
        async for client in open_client(app):
            assert (await client.get("/api/v1/media?path=data/test/0_left.jpg")).status_code == 401
            await sign_in(client, database_url)

            demo = await client.get("/api/v1/media?path=data/test/0_left.jpg")
            assert demo.status_code == 200
            assert demo.content == b"\xff\xd8 left"

            alarm_media = await media_id(database_url, "test/0_left.jpg")
            content = await client.get(f"/api/v1/media/{alarm_media}/content")
            assert content.status_code == 200
            assert content.content == b"\xff\xd8 left"
            assert content.headers["cache-control"] == "private, max-age=300"
    finally:
        await cleanup(database_url)
