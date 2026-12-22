"""GET /api/v1/media?path=...: ranges, path safety, and the media token for Label Studio."""

from collections.abc import AsyncIterator
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from httpx2 import AsyncClient

from oacs.api.demo import media as media_route
from oacs.services.auth.errors import NotAuthenticatedError
from oacs.services.auth.sessions import AuthContext
from tests.demo_data import create_demo_app, open_client

API = "/api/v1/media"
VIDEO = bytes(range(256)) * 40  # 10,240 bytes
SESSION = "valid-test-session"


@pytest.fixture
def root(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    (repo / "data" / "clips").mkdir(parents=True)
    (repo / "data" / "clips" / "a.browser.mp4").write_bytes(VIDEO)
    (repo / "data" / "clips" / "b.jpg").write_bytes(b"\xff\xd8 jpeg")
    (repo / "data" / "clips" / "empty.png").write_bytes(b"")
    (repo / "data" / "clips" / "notes.txt").write_bytes(b"text")
    (repo / "secret.txt").write_bytes(b"outside the served folders")
    return repo


@pytest.fixture(autouse=True)
def fake_sessions(monkeypatch: pytest.MonkeyPatch) -> None:
    """One cookie value counts as signed in; checking real sessions needs PostgreSQL."""

    async def authenticate(_db: object, token: str | None, *_: object, **__: object) -> object:
        if token != SESSION:
            raise NotAuthenticatedError()
        return AuthContext(
            user=MagicMock(must_change_password=False),
            session=MagicMock(),
            permissions=frozenset({"alarms.view"}),
        )

    monkeypatch.setattr(media_route, "authenticate_token", authenticate)


async def client_for(app: FastAPI, *, session: bool = True) -> AsyncIterator[AsyncClient]:
    async for client in open_client(app):
        if session:
            client.cookies.set("oacs_session", SESSION)
        yield client


@pytest.fixture
async def media(root: Path) -> AsyncIterator[AsyncClient]:
    async for client in client_for(create_demo_app(root)):
        yield client


def url(path: str) -> str:
    return f"{API}?path={path}"


async def test_whole_file(media: AsyncClient) -> None:
    response = await media.get(url("data/clips/a.browser.mp4"))
    assert response.status_code == 200
    assert response.content == VIDEO
    assert response.headers["content-type"] == "video/mp4"
    assert response.headers["content-length"] == str(len(VIDEO))
    assert response.headers["accept-ranges"] == "bytes"
    assert response.headers["cache-control"] == "no-store"
    jpg = await media.get(url("data/clips/b.jpg"))
    assert jpg.headers["content-type"] == "image/jpeg"
    txt = await media.get(url("data/clips/notes.txt"))
    assert txt.headers["content-type"] == "application/octet-stream"


@pytest.mark.parametrize(
    ("header", "start", "end"),
    [
        ("bytes=0-99", 0, 99),
        ("bytes=100-", 100, len(VIDEO) - 1),
        ("bytes=10-999999", 10, len(VIDEO) - 1),
        # As the Node server read it: an empty start is 0, not "the last N bytes".
        ("bytes=-500", 0, 500),
        # A header it could not read is the whole file, still as a 206.
        ("items=1-2", 0, len(VIDEO) - 1),
    ],
)
async def test_ranges(media: AsyncClient, header: str, start: int, end: int) -> None:
    response = await media.get(url("data/clips/a.browser.mp4"), headers={"Range": header})
    assert response.status_code == 206
    assert response.content == VIDEO[start : end + 1]
    assert response.headers["content-range"] == f"bytes {start}-{end}/{len(VIDEO)}"
    assert response.headers["content-length"] == str(end - start + 1)


@pytest.mark.parametrize("header", ["bytes=999999-", "bytes=50-10"])
async def test_unsatisfiable_range(media: AsyncClient, header: str) -> None:
    response = await media.get(url("data/clips/a.browser.mp4"), headers={"Range": header})
    assert response.status_code == 416
    assert response.headers["content-range"] == f"bytes */{len(VIDEO)}"
    assert response.content == b""


@pytest.mark.parametrize(
    "path",
    [
        "secret.txt",
        "../secret.txt",
        "data/../secret.txt",
        "data/clips/../../secret.txt",
        "/etc/passwd",
        "data/clips/missing.mp4",
        "data/clips",
        "data/clips/a.browser.mp4%00.jpg",
    ],
)
async def test_paths_outside_the_served_folders_are_not_found(
    media: AsyncClient, path: str
) -> None:
    response = await media.get(url(path))
    assert response.status_code == 404
    assert response.text == "not found"


async def test_missing_path_and_empty_file(media: AsyncClient) -> None:
    missing = await media.get(API)
    assert (missing.status_code, missing.text) == (400, "path required")
    empty = await media.get(url("data/clips/empty.png"))
    assert (empty.status_code, empty.text) == (409, "zero-byte file")


async def test_needs_a_session_without_a_token(root: Path) -> None:
    async for client in client_for(create_demo_app(root), session=False):
        assert (await client.get(url("data/clips/b.jpg"))).status_code == 401
        # No token is configured, so a token does not help.
        assert (await client.get(url("data/clips/b.jpg") + "&token=x")).status_code == 401


async def test_media_token_instead_of_a_session(root: Path) -> None:
    app = create_demo_app(root, media_token="s3cret-token")
    async for client in client_for(app, session=False):
        ok = await client.get(url("data/clips/b.jpg") + "&token=s3cret-token")
        assert ok.status_code == 200
        assert ok.content == b"\xff\xd8 jpeg"
        wrong = await client.get(url("data/clips/b.jpg") + "&token=wrong")
        assert wrong.status_code == 401
        # The token never opens anything but this route.
        other = await client.get("/api/v1/events?token=s3cret-token")
        assert other.status_code == 401


async def test_session_still_works_with_a_token_configured(root: Path) -> None:
    app = create_demo_app(root, media_token="s3cret-token")
    async for client in client_for(app):
        assert (await client.get(url("data/clips/b.jpg"))).status_code == 200


def test_demo_media_and_alarm_media_routes_are_separate(root: Path) -> None:
    paths = create_demo_app(root).openapi()["paths"]
    assert "get" in paths["/api/v1/media"]
    assert "get" in paths["/api/v1/media/{media_id}/content"]
