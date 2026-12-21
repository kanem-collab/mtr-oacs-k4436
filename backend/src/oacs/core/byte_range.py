"""The HTTP Range header, for streaming video so the browser can seek (RFC 9110 §14).

Only a single range is supported. Browsers ask for one at a time when playing video, and a
request for several is answered with the whole file, which the RFC allows.
"""

import re
from dataclasses import dataclass
from http import HTTPStatus

from oacs.core.errors import AppError

_SINGLE = re.compile(r"bytes=(\d*)-(\d*)")


class RangeNotSatisfiableError(AppError):
    status_code = HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE
    code = "range_not_satisfiable"

    def __init__(self, size: int) -> None:
        super().__init__("The requested byte range is outside the file")
        self.size = size


@dataclass(frozen=True)
class ByteRange:
    start: int
    end: int  # inclusive

    @property
    def length(self) -> int:
        return self.end - self.start + 1

    def content_range(self, size: int) -> str:
        return f"bytes {self.start}-{self.end}/{size}"


def parse_range(header: str | None, size: int) -> ByteRange | None:
    """The range to send, or None to send the whole file.

    None for no header, a header that is not a single byte range, or an empty file. Raises
    RangeNotSatisfiableError for a well-formed range that lies outside the file.
    """
    if not header or size == 0:
        return None
    match = _SINGLE.fullmatch(header.strip())
    if not match:
        return None
    first, last = match.groups()
    if not first and not last:
        return None
    if not first:
        # bytes=-N: the last N bytes.
        suffix = int(last)
        if suffix == 0:
            raise RangeNotSatisfiableError(size)
        return ByteRange(max(size - suffix, 0), size - 1)
    start = int(first)
    if last and int(last) < start:
        return None  # invalid syntax: ignore the header
    if start >= size:
        raise RangeNotSatisfiableError(size)
    end = int(last) if last else size - 1
    return ByteRange(start, min(end, size - 1))
