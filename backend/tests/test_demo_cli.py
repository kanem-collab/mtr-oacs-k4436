"""oacs demo sync-queue / clear-queue / validate-detections, on a temporary demo tree."""

from collections.abc import Iterator
from pathlib import Path

import pytest

from oacs import cli
from oacs.services.demo.commands import inspect
from oacs.settings import get_settings
from tests.demo_data import build_tree, event, read_jsonl, write_jsonl


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    root = build_tree(tmp_path / "repo")
    write_jsonl(
        root / "data/curated/catalog/events.jsonl",
        [event("100", "2026-01-05"), event("487333", "2026-02-01"), event("488094", "2026-02-02")],
    )
    write_jsonl(
        root / "data/curated/labels/spark_predictions.jsonl",
        [
            {
                "event_id": "487333",
                "status": "analyzed",
                "sides": {
                    "left": {
                        "segments": [{"start_ms": 0, "end_ms": 100}],
                        "annotated_video": "data/bake/487333_left.mp4",
                    }
                },
                "summary": {},
            }
        ],
    )
    (root / "data/bake").mkdir()
    (root / "data/bake/487333_left.mp4").write_bytes(b"video")
    monkeypatch.setenv("OACS_DEMO_REPO_ROOT", str(root))
    get_settings.cache_clear()
    yield root
    get_settings.cache_clear()


def queue(root: Path) -> list[str]:
    rows = read_jsonl(root / "data/curated/catalog/events.jsonl")
    return [r["event_id"] for r in rows if r["metadata"].get("in_alarm_queue") is True]


def test_inspect_matches_console_log() -> None:
    assert inspect({"queue_size": 0, "cleared": 527}) == "{ queue_size: 0, cleared: 527 }"
    assert inspect({"queue_size": 5, "missing_event_ids": []}) == (
        "{ queue_size: 5, missing_event_ids: [] }"
    )
    long = {
        "queue_size": 5,
        "missing_event_ids": ["487333", "488094", "483376", "486857", "485688"],
    }
    assert inspect(long) == (
        "{\n  queue_size: 5,\n"
        "  missing_event_ids: [ '487333', '488094', '483376', '486857', '485688' ]\n}"
    )


def test_clear_queue(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert queue(root) == ["100", "487333", "488094"]
    assert cli.main(["demo", "clear-queue"]) == 0
    assert capsys.readouterr().out == "{ queue_size: 0, cleared: 3 }\n"
    assert queue(root) == []


def test_sync_queue(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["demo", "sync-queue"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "{ queue_size: 5, missing_event_ids: [ '483376', '486857', '485688' ] }"
    assert out[1:] == [
        "488094 SAMPLE_2_488094_right spark: not_analyzed ohl: not_analyzed",
        "487333 SAMPLE_1_487333_left spark: analyzed ohl: not_analyzed",
    ]
    assert sorted(queue(root)) == ["487333", "488094"]


def test_validate_detections(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["demo", "validate-detections"]) == 1
    captured = capsys.readouterr()
    assert captured.out.splitlines()[:2] == [
        "487333: jsonl sparkSegs=1 equipSegs=0 → ui ai=1 (spark=1 equip=0)",
        "  L playback OK (other) data/bake/487333_left.mp4",
    ]
    assert "FAIL 483376: no catalog view" in captured.err
    assert "  FAIL R playback missing or empty: ai/models/demos/" in captured.err
