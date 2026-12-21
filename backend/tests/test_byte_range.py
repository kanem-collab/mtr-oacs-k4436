"""parse_range: the Range header forms browsers send, and the ones to ignore or refuse."""

import pytest

from oacs.core.byte_range import ByteRange, RangeNotSatisfiableError, parse_range

SIZE = 1000


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("bytes=0-99", ByteRange(0, 99)),
        ("bytes=100-", ByteRange(100, 999)),
        ("bytes=-50", ByteRange(950, 999)),
        ("bytes=-5000", ByteRange(0, 999)),
        ("bytes=900-5000", ByteRange(900, 999)),
        ("bytes=999-999", ByteRange(999, 999)),
        (" bytes=0-0 ", ByteRange(0, 0)),
    ],
)
def test_ranges(header: str, expected: ByteRange) -> None:
    assert parse_range(header, SIZE) == expected


@pytest.mark.parametrize(
    "header", [None, "", "bytes=-", "bytes=5-2", "items=0-9", "bytes=0-9,20-29", "bytes=a-b"]
)
def test_headers_ignored_send_the_whole_file(header: str | None) -> None:
    assert parse_range(header, SIZE) is None


@pytest.mark.parametrize("header", ["bytes=1000-", "bytes=5000-6000", "bytes=-0"])
def test_ranges_outside_the_file(header: str) -> None:
    with pytest.raises(RangeNotSatisfiableError):
        parse_range(header, SIZE)


def test_empty_file_ignores_ranges() -> None:
    assert parse_range("bytes=0-10", 0) is None


def test_content_range_and_length() -> None:
    assert ByteRange(100, 199).content_range(SIZE) == "bytes 100-199/1000"
    assert ByteRange(100, 199).length == 100
