"""Reading MTR's equipment mapping table, an Excel file with a header row on each sheet."""

import zipfile
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from oacs.core.errors import AppError

METRES = 1000  # MTR's table is in kilometres


class InvalidMappingFileError(AppError):
    code = "invalid_mapping_file"


@contextmanager
def open_table(path: Path) -> Iterator[Any]:
    try:
        book = load_workbook(path, read_only=True, data_only=True)
    except (OSError, InvalidFileException, zipfile.BadZipFile, KeyError) as error:
        raise InvalidMappingFileError(f"Cannot read {path.name} as an Excel file") from error
    try:
        yield book
    finally:
        book.close()


def sheet_rows(book: Any, title: str, columns: Sequence[str]) -> Iterator[tuple[str, list[Any]]]:
    """Each row that is not empty: where it is, and its values in these columns."""
    if title not in book.sheetnames:
        raise InvalidMappingFileError(f"The file has no sheet {title!r}")
    rows = book[title].iter_rows(values_only=True)
    header = [str(cell or "").strip() for cell in next(rows, ())]
    if missing := [name for name in columns if name not in header]:
        raise InvalidMappingFileError(f"Sheet {title!r} has no column {', '.join(missing)}")
    places = [header.index(name) for name in columns]
    for number, row in enumerate(rows, start=2):
        if any(cell is not None for cell in row):
            yield (
                f"{title} row {number}",
                [row[place] if place < len(row) else None for place in places],
            )


def metres(value: Any, where: str) -> Decimal:
    try:
        # Excel keeps 127.26 as a binary fraction; a millimetre is more than precise enough.
        number = round(Decimal(str(value)) * METRES, 3)
    except InvalidOperation:
        raise InvalidMappingFileError(f"{where}: {value!r} is not a chainage") from None
    if not number.is_finite() or number < 0:
        raise InvalidMappingFileError(f"{where}: {value!r} is not a chainage")
    return number
