"""The media issues list the demo pages show (GET /issues)."""

import os
from typing import Any

from oacs.services.demo import js
from oacs.services.demo.paths import DemoPaths


def _read_text(path: str) -> str:
    # The Node server read files as UTF-8 and kept a byte order mark; so does this.
    # newline="": keep \r\n as it is; the Node server split on "\n" alone.
    with open(path, encoding="utf-8", errors="replace", newline="") as f:
        return f.read()


def media_issues(paths: DemoPaths) -> dict[str, Any]:
    """The media issues CSV as rows keyed by its header, each with a ``key`` (its index)."""
    path = paths.media_issues_csv
    if not os.path.exists(path):
        return {"csv": "", "rows": []}
    header, *lines = js.trim(_read_text(path)).split("\n")
    cols = header.split(",")
    rows = []
    for i, line in enumerate(line for line in lines if line):
        cells = line.split(",")
        row: dict[str, Any] = {"key": str(i)}
        for idx, c in enumerate(cols):
            row[c] = cells[idx] if idx < len(cells) else ""
        rows.append(row)
    return {"rows": rows}
