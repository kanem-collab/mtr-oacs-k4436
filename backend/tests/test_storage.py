"""LocalStorage: byte ranges, sizes, and keys that try to leave the media root."""

from pathlib import Path

import pytest

from oacs.core.storage import LocalStorage, MediaNotFoundError

DATA = bytes(range(256)) * 1000  # 256,000 bytes, more than several chunks


@pytest.fixture
def storage(tmp_path: Path) -> LocalStorage:
    root = tmp_path / "media"
    (root / "Overlap").mkdir(parents=True)
    (root / "Overlap" / "1_left.mp4").write_bytes(DATA)
    (tmp_path / "secret.txt").write_text("outside the root")
    return LocalStorage(root)


async def read(storage: LocalStorage, key: str, start: int, end: int) -> bytes:
    return b"".join([chunk async for chunk in storage.read_range(key, start, end)])


async def test_size_and_exists(storage: LocalStorage) -> None:
    assert await storage.size("Overlap/1_left.mp4") == len(DATA)
    assert await storage.exists("Overlap/1_left.mp4")
    assert not await storage.exists("Overlap/missing.mp4")


@pytest.mark.parametrize(("start", "end"), [(0, 0), (0, 99), (100, 199_999), (0, len(DATA) - 1)])
async def test_read_range(storage: LocalStorage, start: int, end: int) -> None:
    assert await read(storage, "Overlap/1_left.mp4", start, end) == DATA[start : end + 1]


async def test_read_past_the_end_stops_at_the_end(storage: LocalStorage) -> None:
    got = await read(storage, "Overlap/1_left.mp4", len(DATA) - 10, len(DATA) + 50)
    assert got == DATA[-10:]


async def test_missing_file(storage: LocalStorage) -> None:
    with pytest.raises(MediaNotFoundError):
        await storage.size("Overlap/missing.mp4")


@pytest.mark.parametrize("key", ["", "../secret.txt", "Overlap/../../secret.txt", "/etc/hosts"])
async def test_keys_cannot_escape_the_root(storage: LocalStorage, key: str) -> None:
    assert not await storage.exists(key)
    with pytest.raises(MediaNotFoundError):
        await storage.size(key)


async def test_a_folder_is_not_a_file(storage: LocalStorage) -> None:
    assert not await storage.exists("Overlap")
