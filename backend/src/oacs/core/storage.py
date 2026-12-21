"""Where video and images live. Code asks this module for files by key, never for paths.

A key is a relative path such as ``Overlap/2026/01/05/147528_left.mp4``. Locally it is resolved
under the media root; on S3 it will be the object key. Swapping the backend is a settings
change [PS §5.8].
"""

from collections.abc import AsyncIterator
from pathlib import Path
from typing import Protocol

import anyio

from oacs.core.errors import NotFoundError

CHUNK_BYTES = 64 * 1024


class MediaNotFoundError(NotFoundError):
    code = "media_not_found"


class Storage(Protocol):
    async def exists(self, key: str) -> bool: ...

    async def size(self, key: str) -> int:
        """Size in bytes. Raises MediaNotFoundError if the file is missing."""
        ...

    def read_range(self, key: str, start: int, end: int) -> AsyncIterator[bytes]:
        """Bytes ``start`` to ``end`` inclusive, in chunks."""
        ...


class LocalStorage:
    """Files under a folder on this machine: the demo data, or on-premises storage."""

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    def _path(self, key: str) -> Path:
        # The database already rejects keys with a leading "/" or "..". This is the second
        # guard: whatever the key, the resolved path must stay inside the root.
        path = (self.root / key).resolve()
        if not key or not path.is_relative_to(self.root):
            raise MediaNotFoundError("Media file not found")
        return path

    async def exists(self, key: str) -> bool:
        try:
            path = self._path(key)
        except MediaNotFoundError:
            return False
        return await anyio.Path(path).is_file()

    async def size(self, key: str) -> int:
        path = anyio.Path(self._path(key))
        if not await path.is_file():
            raise MediaNotFoundError("Media file not found")
        return (await path.stat()).st_size

    async def read_range(self, key: str, start: int, end: int) -> AsyncIterator[bytes]:
        if start < 0 or end < start:
            raise ValueError("invalid byte range")
        path = self._path(key)
        remaining = end - start + 1
        async with await anyio.open_file(path, "rb") as handle:
            await handle.seek(start)
            while remaining > 0:
                chunk = await handle.read(min(CHUNK_BYTES, remaining))
                if not chunk:
                    break
                remaining -= len(chunk)
                yield chunk


def create_storage(media_root: Path) -> Storage:
    return LocalStorage(media_root)
