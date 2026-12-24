"""Zips that OPMS cuts short."""

import zipfile
from pathlib import Path

import pytest

from oacs.services.opms.ingest import store_files, to_record
from oacs.services.opms.zip_repair import repair_end
from tests.opms_fake import RAW, archive

WHOLE = archive("m/552392_left.jpg", "m/552392_left.mp4")


@pytest.mark.parametrize("missing", range(1, 23))
def test_a_missing_end_is_written_again(tmp_path: Path, missing: int) -> None:
    zipped = tmp_path / "a.zip"
    zipped.write_bytes(WHOLE[:-missing])
    assert repair_end(zipped)
    assert zipped.read_bytes() == WHOLE


@pytest.mark.parametrize(
    "content", [WHOLE, WHOLE + b"\0" * 700, WHOLE[:-23], WHOLE[:60], b"not a zip", b""]
)
def test_anything_else_is_left_alone(tmp_path: Path, content: bytes) -> None:
    zipped = tmp_path / "a.zip"
    zipped.write_bytes(content)
    assert not repair_end(zipped)
    assert zipped.read_bytes() == content


def test_files_of_a_cut_download_are_stored(tmp_path: Path) -> None:
    zipped = tmp_path / "a.zip"
    zipped.write_bytes(WHOLE[:-7])  # as OPMS sends alarm 552686
    unpacked = store_files(zipped, [to_record(RAW, "tml")], tmp_path / "media")
    assert len(unpacked.media["552392"]) == 2
    assert zipfile.is_zipfile(zipped)
