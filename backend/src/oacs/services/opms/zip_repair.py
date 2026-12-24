"""Zip files that OPMS cuts short.

OPMS sends whole blocks of 1024 bytes. Usually it pads the last one, but for some alarms it
drops the few bytes past the last whole block, every time the file is asked for. What is lost
is part of the 22-byte record that ends a zip file. The files and their list are all there, so
that record can be written again. Each file still has its own checksum, checked on reading.
"""

import struct
import zipfile
from pathlib import Path

_ENTRY = b"PK\x01\x02"
_END = b"PK\x05\x06"
_ENTRY_SIZE = 46
_END_SIZE = 22


def repair_end(archive: Path) -> bool:
    """Complete the end of ``archive`` if only that is missing. Returns whether it did."""
    if zipfile.is_zipfile(archive):
        return False
    data = archive.read_bytes()
    start = data.find(_ENTRY)
    while start >= 0:
        end, count = _walk(data, start)
        rest = data[end:]
        if len(rest) < _END_SIZE and rest[:4] == _END[: len(rest)]:
            break
        start = data.find(_ENTRY, start + 1)
    else:
        return False
    if start > 0xFFFFFFFF or count > 0xFFFF:  # needs another format, which OPMS does not send
        return False
    with archive.open("r+b") as file:
        file.seek(end)
        file.write(struct.pack("<4s4H2LH", _END, 0, 0, count, count, end - start, start, 0))
    return True


def _walk(data: bytes, position: int) -> tuple[int, int]:
    """Where the list of files that starts here ends, and how many it has."""
    count = 0
    while data.startswith(_ENTRY, position) and position + _ENTRY_SIZE <= len(data):
        name, extra, comment = struct.unpack_from("<3H", data, position + 28)
        following = position + _ENTRY_SIZE + name + extra + comment
        if following > len(data):
            break
        position = following
        count += 1
    return position, count
