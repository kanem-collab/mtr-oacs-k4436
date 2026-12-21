"""oacs seed-alarms, run as from a terminal against the test database."""

import asyncio
import json
from collections.abc import AsyncIterator
from pathlib import Path

import pytest

from oacs import cli
from tests.alarm_data import cleanup

pytestmark = pytest.mark.db


@pytest.fixture(autouse=True)
async def clean(database_url: str) -> AsyncIterator[None]:
    # The command commits for real.
    yield
    await cleanup(database_url)


async def run(argv: list[str]) -> int:
    # The command runs its own event loop, like it does from a terminal.
    return await asyncio.to_thread(cli.main, argv)


async def test_dummy_then_reset(capsys: pytest.CaptureFixture[str]) -> None:
    assert await run(["seed-alarms", "--dummy", "3"]) == 0
    assert "3 alarms created, 0 updated, 0 media files" in capsys.readouterr().out

    assert await run(["seed-alarms", "--reset", "--dummy", "2"]) == 0
    out = capsys.readouterr().out
    assert "Deleted 3 demo alarms" in out
    assert "2 alarms created" in out


async def test_catalog(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    catalog = tmp_path / "events.jsonl"
    rows = [
        {"event_id": "1", "event_date": "2026-01-05", "context_label": "Overlap", "assets": {}},
        {"event_id": "2", "event_date": None, "assets": {}},
    ]
    catalog.write_text("\n".join(json.dumps(r) for r in rows))
    assert await run(["seed-alarms", "--catalog", str(catalog)]) == 0
    assert (
        "1 alarms created, 0 updated, 0 media files, 1 skipped (no date)" in capsys.readouterr().out
    )


async def test_missing_catalog_is_an_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert await run(["seed-alarms", "--catalog", str(tmp_path / "nope.jsonl")]) == 1
    assert "Catalog not found" in capsys.readouterr().err


def test_catalog_and_dummy_cannot_be_combined(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        cli.main(["seed-alarms", "--catalog", "x.jsonl", "--dummy", "3"])
    assert "not allowed with" in capsys.readouterr().err
