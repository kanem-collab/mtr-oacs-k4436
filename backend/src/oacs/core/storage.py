"""Where video and images live. Code asks this module for files by key, never for paths.

A key is a relative path such as ``Overlap/2026/01/05/147528_left.mp4``. Locally it is resolved
under the media root; on S3 it will be the object key. Swapping the backend is a settings
change [PS §5.8].
"""

import hashlib
import shutil
from collections.abc import AsyncIterator
from pathlib import Path
from typing import BinaryIO, Protocol

import anyio
import anyio.to_thread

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

    async def save(self, key: str, file: BinaryIO) -> bytes:
        """Store all of ``file``, whole or not at all. Returns its SHA-256."""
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

    async def save(self, key: str, file: BinaryIO) -> bytes:
        return await anyio.to_thread.run_sync(self._save, self._path(key), file)

    def _save(self, path: Path, file: BinaryIO) -> bytes:
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_name(path.name + ".part")
        try:
            file.seek(0)
            with part.open("wb") as target:
                shutil.copyfileobj(file, target)
            with part.open("rb") as stored:
                digest = hashlib.file_digest(stored, "sha256").digest()
            part.replace(path)
        finally:
            part.unlink(missing_ok=True)
        return digest


def create_storage(media_root: Path) -> Storage:
    return LocalStorage(media_root)
