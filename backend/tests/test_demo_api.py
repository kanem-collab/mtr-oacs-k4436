"""The demo routes moved from the Node demo server: reads, writes and the sign-in check.

Each test works on a temporary copy of a small demo data tree.
"""

import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from httpx2 import AsyncClient

from tests.demo_data import (
    build_tree,
    create_demo_app,
    open_client,
    read_jsonl,
    signed_in,
    write_jsonl,
)

API = "/api/v1"


@pytest.fixture
def root(tmp_path: Path) -> Path:
    return build_tree(tmp_path / "repo")


@pytest.fixture
def demo_app(root: Path) -> FastAPI:
    return signed_in(create_demo_app(root))


@pytest.fixture
async def demo(demo_app: FastAPI) -> AsyncIterator[AsyncClient]:
    async for client in open_client(demo_app):
        yield client


def labels(root: Path, name: str) -> list[dict[str, object]]:
    return read_jsonl(root / "data" / "curated" / "labels" / name)


# ------------------------------------------------------------------ sign-in


ROUTES = [
    ("GET", "/events"),
    ("GET", "/events/100"),
    ("DELETE", "/events/100"),
    ("POST", "/events/100/label-studio-window"),
    ("GET", "/events/100/corrections"),
    ("GET", "/label-studio/projects"),
    ("POST", "/events/100/verdict"),
    ("PUT", "/events/100/label"),
    ("PUT", "/events/100/segments"),
    ("POST", "/events/100/comments"),
    ("GET", "/stats"),
    ("GET", "/model-performance"),
    ("GET", "/model-performance/held-out"),
    ("GET", "/model-performance/live"),
    ("GET", "/issues"),
    ("GET", "/activity"),
    ("GET", "/exports/human_labels.csv"),
    ("GET", "/events/100/equipment-detections/export"),
    ("GET", "/media?path=data/x.jpg"),
]


@pytest.mark.parametrize(("method", "path"), ROUTES)
async def test_every_demo_route_needs_a_session(root: Path, method: str, path: str) -> None:
    async for client in open_client(create_demo_app(root)):
        response = await client.request(method, API + path, json={})
        assert response.status_code == 401
    # Nothing was written.
    assert len(labels(root, "activity_log.jsonl")) == 2


# ------------------------------------------------------------------ reads


async def test_queue_lists_only_alarm_queue_events_newest_first(demo: AsyncClient) -> None:
    body = (await demo.get(f"{API}/events")).json()
    assert body["total"] == 3
    assert body["page"] == 1
    assert body["pageSize"] == 20
    assert [e["event_id"] for e in body["items"]] == ["102", "101", "100"]


async def test_catalog_all_filters_sort_and_pages(demo: AsyncClient) -> None:
    async def ids(query: str) -> list[str]:
        response = await demo.get(f"{API}/events?catalog=all&{query}")
        return [e["event_id"] for e in response.json()["items"]]

    assert await ids("") == ["103", "102", "101", "100"]
    assert await ids("sortField=event_date&sortOrder=ascend") == ["100", "101", "102", "103"]
    assert await ids("status=verified") == ["101"]
    assert await ids("completeness=incomplete") == ["101"]
    assert await ids("context=Neutral%20Section,Nope") == ["101"]
    assert await ids("human_label=True%20Arc") == ["100"]
    assert await ids("hasArc=true") == ["100"]
    assert await ids("spark=detected") == ["102"]
    assert await ids("prediction=Arc%20flash") == ["102"]
    assert await ids("ohl=detected") == ["101"]
    assert await ids("dateFrom=2026-02-01&dateTo=2026-03-15") == ["102", "101"]
    assert await ids("search=03") == ["103"]
    assert await ids("pageSize=2&page=2") == ["101", "100"]
    # Number() coercion, as in the Node server: NaN pages answer null and no items.
    response = (await demo.get(f"{API}/events?page=abc")).json()
    assert response["page"] is None
    assert response["items"] == []


async def test_event_view_and_not_found(demo: AsyncClient) -> None:
    view = (await demo.get(f"{API}/events/100")).json()
    assert view["human_label"] == "True Arc"
    assert view["verification_status"] == "unverified"
    assert view["model_prediction"]["arc"] is True
    assert view["derived"] == {"has_temporal_label": True, "arc_duration_ms": 500}
    assert view["spark_detection"]["status"] == "not_analyzed"
    assert view["spark_detection"]["event_id"] == "100"
    assert view["detection_verdicts"] is None

    response = await demo.get(f"{API}/events/nope")
    assert response.status_code == 404
    assert response.json() == {"error": "not found"}
    assert response.headers["content-type"] == "application/json; charset=utf-8"


async def test_stats_and_model_performance(demo: AsyncClient) -> None:
    stats = (await demo.get(f"{API}/stats")).json()
    assert stats["total_events"] == 4
    assert stats["true_arc_events"] == 1
    assert stats["arc_footage_seconds"] == 0.5
    assert stats["by_context"][0] == {"name": "Overlap", "value": 3}
    assert stats["trend"][0] == {"month": "2026-01", "count": 1}

    perf = (await demo.get(f"{API}/model-performance")).json()
    assert perf["confusion"] == {"tp": 1, "fp": 0, "fn": 0, "tn": 0}
    assert perf["precision"] == 1
    assert perf["readiness"]["labelled_total"] == 2


async def test_metric_files_issues_and_activity(demo: AsyncClient) -> None:
    held_out = (await demo.get(f"{API}/model-performance/held-out")).json()
    assert held_out["model"] == "v2.1"
    assert "dataset_note" not in held_out  # undefined in the Node server: left out
    assert held_out["per_class"][0]["train_images"] == 120
    live = (await demo.get(f"{API}/model-performance/live")).json()
    assert live["is_sample"] is False
    assert live["reviewed_detections"] == 8

    issues = (await demo.get(f"{API}/issues")).json()
    # CRLF lines split on "\n" only, as the Node server did.
    assert issues["rows"][0] == {
        "key": "0",
        "event_id": "100",
        "issue_type": "missing_file",
        "side\r": "left\r",
    }
    activity = (await demo.get(f"{API}/activity")).json()
    assert [e["action"] for e in activity["entries"]] == ["second", "first"]


async def test_label_studio_without_label_studio(demo: AsyncClient) -> None:
    projects = (await demo.get(f"{API}/label-studio/projects")).json()
    assert projects["configured"] is False
    assert projects["projects"] == []
    assert projects["error"] == "Label Studio venv missing"
    corrections = (await demo.get(f"{API}/events/100/corrections")).json()
    assert corrections == {"label_studio_url": "http://127.0.0.1:8081", "corrections": []}
    assert (await demo.get(f"{API}/events/nope/corrections")).status_code == 404


async def test_empty_store_when_there_are_no_files(tmp_path: Path) -> None:
    async for client in open_client(signed_in(create_demo_app(tmp_path / "missing"))):
        body = (await client.get(f"{API}/events?catalog=all")).json()
        assert body == {"total": 0, "page": 1, "pageSize": 20, "items": []}
        assert (await client.get(f"{API}/issues")).json() == {"csv": "", "rows": []}


async def test_reloads_files_changed_on_disk(demo: AsyncClient, root: Path) -> None:
    assert (await demo.get(f"{API}/events/102")).json()["human_label"] is None
    # Another process (the Node server) rewrites a file.
    write_jsonl(
        root / "data/curated/labels/human_labels.jsonl",
        [{"event_id": "102", "human_label": "Uncertain", "reviewer": "x", "reviewed_at": "t"}],
    )
    view = (await demo.get(f"{API}/events/102")).json()
    assert view["human_label"] == "Uncertain"
    assert (await demo.get(f"{API}/events/100")).json()["human_label"] is None


# ------------------------------------------------------------------ writes


async def test_set_and_clear_label(demo: AsyncClient, root: Path) -> None:
    response = await demo.put(f"{API}/events/102/label", json={"human_label": "No Arc"})
    assert response.status_code == 200
    assert response.json()["verification_status"] == "verified"
    assert response.json()["reviewer"] == "alex"
    rows = labels(root, "human_labels.jsonl")
    assert rows[-1]["event_id"] == "102"
    assert list(rows[-1]) == [
        "event_id",
        "human_label",
        "reviewer",
        "reviewed_at",
        "verification_status",
    ]

    cleared = (await demo.put(f"{API}/events/102/label", json={"human_label": None})).json()
    assert cleared["human_label"] is None
    assert cleared["verification_status"] == "unverified"
    assert all(r["event_id"] != "102" for r in labels(root, "human_labels.jsonl"))
    log = labels(root, "activity_log.jsonl")
    assert log[-1]["action"] == "set_label"
    assert log[-1]["detail"] == "(cleared)"
    assert (await demo.put(f"{API}/events/nope/label", json={})).status_code == 404


async def test_segments(demo: AsyncClient, root: Path) -> None:
    response = await demo.put(
        f"{API}/events/102/segments",
        json={"segments": [{"start_ms": 100.5, "end_ms": 900.4, "note": "n"}, {"start_ms": 5}]},
    )
    segs = response.json()["arc_segments"]
    assert segs[0]["segment_id"] == "seg-1"
    assert segs[0]["view"] == "both"
    assert (segs[0]["start_ms"], segs[0]["end_ms"], segs[0]["duration_ms"]) == (101, 900, 800)
    assert segs[1]["end_ms"] is None  # Math.round(undefined) is NaN, written as null
    assert "note" not in segs[1]
    assert len(labels(root, "arc_segments.jsonl")) == 3
    # Saving again keeps the author of what has not changed; anything else is the caller's,
    # whatever name the request gives.
    old = (await demo.get(f"{API}/events/100")).json()["arc_segments"][0]
    assert old["reviewer"] == "ann"
    moved = {**old, "segment_id": "new", "reviewer": "ann"}
    again = await demo.put(f"{API}/events/100/segments", json={"segments": [old, moved]})
    assert [s["reviewer"] for s in again.json()["arc_segments"]] == ["ann", "alex"]
    bad = await demo.put(f"{API}/events/102/segments", json={"segments": "x"})
    assert bad.status_code == 400
    assert bad.json() == {"error": "segments must be an array"}


async def test_comments(demo: AsyncClient, root: Path) -> None:
    response = await demo.post(
        f"{API}/events/100/comments", json={"text": "  look  ", "author": "ann"}
    )
    comment = response.json()["comments"][-1]
    assert comment["text"] == "look"
    assert comment["author"] == "alex"
    assert comment["comment_id"].startswith("c-")
    assert labels(root, "comments.jsonl")[-1]["text"] == "look"
    empty = await demo.post(f"{API}/events/100/comments", json={"text": "   "})
    assert empty.json() == {"error": "text required"}


async def test_verdicts(demo: AsyncClient, root: Path) -> None:
    detection = {"detection_id": "d1", "side": "left", "start_ms": 0, "end_ms": 500}
    bad = await demo.post(f"{API}/events/102/verdict", json={"verdict": "maybe"})
    assert bad.status_code == 400
    missing = await demo.post(f"{API}/events/102/verdict", json={"verdict": "correct"})
    assert missing.status_code == 400

    correct = await demo.post(
        f"{API}/events/102/verdict", json={"verdict": "correct", "detection": detection}
    )
    assert correct.status_code == 200
    assert not (root / "data/curated/retraining/next-batch.jsonl").exists()

    incorrect = await demo.post(
        f"{API}/events/101/verdict",
        json={"verdict": "incorrect", "reviewer": "rev", "detection": detection},
    )
    view = incorrect.json()
    assert view["detection_verdict"] == "incorrect"
    assert view["detection_verdicts"]["d1"]["verdict"] == "incorrect"
    assert view["detection_verdicts"]["d1"]["side"] == "left"
    assert view["human_label"] == "No Arc"  # an earlier label is kept
    queued = read_jsonl(root / "data/curated/retraining/next-batch.jsonl")
    assert queued[0]["event_id"] == "101"
    assert queued[0]["clip_mp4"] is None  # no source video in the test tree
    last = labels(root, "activity_log.jsonl")[-1]
    assert last["actor"] == "alex"  # not the name in the request
    assert last["action"] == "flag_incorrect"
    assert last["detail"] == "d1: incorrect"


async def test_verdicts_per_detection(demo: AsyncClient, root: Path) -> None:
    """Each detection keeps its own verdict; the event is verified once all have one."""

    def det(i: int) -> dict[str, object]:
        return {
            "detection_id": f"d{i}",
            "side": "right",
            "start_ms": i * 100,
            "end_ms": i * 100 + 50,
        }

    async def send(i: int, verdict: str) -> dict[str, Any]:
        res = await demo.post(
            f"{API}/events/102/verdict",
            json={"verdict": verdict, "detection": det(i), "total_ai_detections": 2},
        )
        assert res.status_code == 200
        body: dict[str, Any] = res.json()
        return body

    first = await send(1, "incorrect")
    assert first["verification_status"] == "unverified"  # 1 of 2 detections reviewed
    assert first["detection_verdict"] == "incorrect"
    assert first["human_label"] == "Detection incorrect"
    assert first["retrain"] is not None
    assert first["detection_verdicts"]["d1"]["ls_task_id"] is None

    second = await send(2, "correct")
    assert second["verification_status"] == "verified"
    assert set(second["detection_verdicts"]) == {"d1", "d2"}
    assert second["detection_verdict"] == "incorrect"  # d1 is still incorrect
    assert second["retrain"] == first["retrain"]  # kept by a correct verdict
    assert "ls_task_id" not in second["detection_verdicts"]["d2"]

    changed = await send(1, "correct")  # a new verdict replaces d1's
    assert changed["detection_verdicts"]["d1"]["verdict"] == "correct"
    assert changed["detection_verdict"] == "correct"
    assert changed["human_label"] == "Detection correct"

    saved = {r["event_id"]: r for r in labels(root, "human_labels.jsonl")}["102"]
    assert set(saved["detection_verdicts"]) == {"d1", "d2"}
    assert [e["detail"] for e in labels(root, "activity_log.jsonl")[-3:]] == [
        "d1: incorrect",
        "d2: correct",
        "d1: correct",
    ]


async def test_label_studio_window_validation(demo: AsyncClient) -> None:
    bad = await demo.post(f"{API}/events/100/label-studio-window", json={"side": "top"})
    assert bad.status_code == 400
    result = await demo.post(
        f"{API}/events/100/label-studio-window",
        json={"side": "left", "start_ms": 10, "end_ms": 5},
    )
    assert result.json()["error"] == "end_ms must be after start_ms"
    unavailable = await demo.post(
        f"{API}/events/100/label-studio-window",
        json={"side": "left", "start_ms": 10, "end_ms": 50},
    )
    assert unavailable.json()["error"].startswith("Label Studio import unavailable")


async def test_bad_bodies(demo: AsyncClient) -> None:
    broken = await demo.put(
        f"{API}/events/100/label",
        content=b'{"human_label": ',
        headers={"content-type": "application/json"},
    )
    assert broken.status_code == 400
    # A body that is not JSON is ignored, as express.json() ignored it.
    text = await demo.put(
        f"{API}/events/100/label", content=b"x", headers={"content-type": "text/plain"}
    )
    assert text.status_code == 200
    assert text.json()["human_label"] is None


async def test_delete_event(demo: AsyncClient, root: Path) -> None:
    response = await demo.delete(f"{API}/events/100")
    assert response.json() == {"ok": True, "event_id": "100"}
    assert (await demo.get(f"{API}/events/100")).status_code == 404
    events = read_jsonl(root / "data/curated/catalog/events.jsonl")
    assert [e["event_id"] for e in events] == ["103", "102", "101"]
    assert all(r["event_id"] != "100" for r in labels(root, "human_labels.jsonl"))
    assert labels(root, "arc_segments.jsonl") == []
    assert labels(root, "vlm_predictions.jsonl") == []
    assert (await demo.delete(f"{API}/events/100")).status_code == 404


async def test_exports(demo: AsyncClient, root: Path) -> None:
    response = await demo.get(f"{API}/exports/human_labels.csv")
    assert response.headers["content-type"] == "text/csv; charset=utf-8"
    assert response.headers["content-disposition"] == 'attachment; filename="human_labels.csv"'
    lines = response.text.splitlines()
    assert lines[0].startswith("event_id,event_date,context_label,human_label")
    assert lines[1].startswith("101,2026-02-10,Neutral Section,No Arc,verified,bob")
    saved = root / "data/curated/exports/human_labels.csv"
    assert saved.read_text() == response.text
    assert labels(root, "activity_log.jsonl")[-1]["detail"] == "human_labels.csv"

    manifest = await demo.get(f"{API}/exports/training_manifest.jsonl")
    assert manifest.headers["content-type"] == "application/x-ndjson; charset=utf-8"
    first, second = (json.loads(line) for line in manifest.text.splitlines())
    assert (first["event_id"], first["segments"]) == ("101", [])
    assert second["segments"] == [{"start_ms": 100, "end_ms": 600, "view": "left"}]
    clips = await demo.get(f"{API}/exports/true_arc_clips.csv?filter=any_segment")
    assert clips.text.splitlines()[1].startswith("100,")
    unknown = await demo.get(f"{API}/exports/nope.csv")
    assert unknown.status_code == 404
    assert unknown.json() == {"error": "unknown export"}


async def test_equipment_detection_export(demo: AsyncClient, root: Path) -> None:
    response = await demo.get(f"{API}/events/101/equipment-detections/export")
    assert response.headers["content-disposition"] == (
        'attachment; filename="101_equipment_detections.json"'
    )
    assert response.text.startswith('{\n  "event_id": "101",\n  "status": "analyzed"')
    assert response.text.endswith("}\n")
    assert labels(root, "activity_log.jsonl")[-1]["action"] == "export_equipment_detection"
