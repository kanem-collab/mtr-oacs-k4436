"""The AI routes moved from the Node demo server: workers, bulk runs, the staged batch and the
alarm queue. Fake workers (small Python scripts) stand in for the models."""

import asyncio
import os
import sys
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest
from httpx2 import AsyncClient

from tests.demo_data import (
    build_tree,
    create_demo_app,
    event,
    open_client,
    read_jsonl,
    signed_in,
    write_jsonl,
)

API = "/api/v1"

FAKE_VLM = """
import json, sys
print(json.dumps({"event": "ready"}), flush=True)
for line in sys.stdin:
    req = json.loads(line)
    if req["event_id"] == "bad":
        print(json.dumps({"id": req["id"], "error": "model failed"}), flush=True)
        continue
    print(json.dumps({"id": req["id"], "arc": req["side"] == "left", "confidence": 0.9,
                      "when": "t", "evidence": "e", "review": "strong_positive"}), flush=True)
"""

FAKE_DETECTOR = """
import json, os, sys, time
print(json.dumps({"event": "ready"}), flush=True)
for line in sys.stdin:
    req = json.loads(line)
    time.sleep(0.05)
    if req["event_id"] == "crash":
        sys.stderr.write("boom\\n"); sys.stderr.flush(); sys.exit(3)
    sides = {side: {"annotated_video": os.path.abspath(f"data/out/{req['event_id']}_{side}.mp4"),
                    "segments": [{"class_name": "section_insulator", "max_confidence": 0.8}]}
             for side in req["videos"]}
    print(json.dumps({"id": req["id"], "event_id": req["event_id"], "status": "analyzed",
                      "conf": req.get("conf"), "sides": sides,
                      "summary": {"detected": True, "peak_tier": "Arc flash",
                                  "max_spark_conf": 0.7, "segment_count": 2}}), flush=True)
"""


def playable(event_id: str, date: str, **values: Any) -> dict[str, Any]:
    present = {"path": "x", "size_bytes": 10, "is_zero_byte": False, "exists": True}
    return event(
        event_id,
        date,
        assets={"left_mp4": present, "right_mp4": {**present, "exists": False}},
        **values,
    )


def build_ai_tree(root: Path, *, workers: bool = True) -> Path:
    build_tree(root)
    write_jsonl(
        root / "data/curated/catalog/events.jsonl",
        [
            playable("200", "2026-04-01"),
            playable("bad", "2026-04-02"),
            playable("crash", "2026-04-03", queue=False),
            event("201", "2026-04-04"),  # no playable video
        ],
    )
    if workers:
        scripts = root / "ai" / "scripts"
        scripts.mkdir(parents=True)
        (scripts / "arc_vlm_server.py").write_text(FAKE_VLM)
        (scripts / "spark_detect_server.py").write_text(FAKE_DETECTOR)
        (scripts / "ohl_detect_server.py").write_text(FAKE_DETECTOR)
        for weights in ("w/section.pt", "w/neutral.pt", "w/spark.pt"):
            (root / weights).parent.mkdir(exist_ok=True)
            (root / weights).write_bytes(b"w")
    return root


def ai_settings(root: Path) -> dict[str, Any]:
    python = Path(sys.executable)
    return {
        "arc_vlm_python": python,
        "ohl_detect_python": python,
        "spark_detect_python": python,
        "ohl_section_insulator_weights": root / "w/section.pt",
        "ohl_neutral_section_weights": root / "w/neutral.pt",
        "spark_dualhead_weights": root / "w/spark.pt",
    }


@pytest.fixture
def root(tmp_path: Path) -> Path:
    return build_ai_tree(tmp_path / "repo")


@pytest.fixture
async def demo(root: Path) -> AsyncIterator[AsyncClient]:
    async for client in open_client(signed_in(create_demo_app(root, **ai_settings(root)))):
        yield client


def labels(root: Path, name: str) -> list[dict[str, Any]]:
    return read_jsonl(root / "data/curated/labels" / name)


async def wait_until_idle(client: AsyncClient, path: str) -> dict[str, Any]:
    for _ in range(200):
        status: dict[str, Any] = (await client.get(API + path)).json()
        if not status["running"]:
            return status
        await asyncio.sleep(0.05)
    raise AssertionError(f"{path} still running")


# ------------------------------------------------------------------ sign-in


STAGE2_ROUTES = [
    ("POST", "/events/200/run-vlm"),
    ("POST", "/events/200/run-equipment-detection"),
    ("POST", "/events/200/run-spark-detection"),
    ("POST", "/admin/run-vlm"),
    ("GET", "/admin/vlm-status"),
    ("POST", "/admin/run-equipment-detection"),
    ("GET", "/admin/equipment-detection-status"),
    ("POST", "/admin/run-spark-detection"),
    ("GET", "/admin/spark-detection-status"),
    ("POST", "/admin/demo-alarm-queue"),
    ("POST", "/admin/clear-alarm-queue"),
    ("POST", "/admin/batch-ai-detection"),
    ("GET", "/admin/batch-ai-detection-status"),
    ("GET", "/admin/alarm-queue-staging/b"),
    ("PATCH", "/admin/alarm-queue-staging/b"),
    ("POST", "/admin/alarm-queue-staging/b/import"),
    ("POST", "/admin/reload-ai-jsonl"),
    ("POST", "/admin/rescan"),
]


@pytest.mark.parametrize(("method", "path"), STAGE2_ROUTES)
async def test_every_ai_route_needs_a_session(root: Path, method: str, path: str) -> None:
    async for client in open_client(create_demo_app(root, **ai_settings(root))):
        assert (await client.request(method, API + path, json={})).status_code == 401
    assert not (root / "data/curated/catalog/alarm_queue_staging").exists()


# ------------------------------------------------------------------ workers missing


async def test_unavailable_workers(tmp_path: Path) -> None:
    root = build_ai_tree(tmp_path / "repo", workers=False)
    async for client in open_client(signed_in(create_demo_app(root))):
        one = await client.post(f"{API}/events/200/run-vlm")
        assert one.status_code == 500
        assert one.json() == {
            "error": "VLM worker unavailable. Run ai/scripts/setup_arc_vlm.sh first."
        }
        bulk = await client.post(f"{API}/admin/run-spark-detection", json={})
        assert bulk.status_code == 500
        assert bulk.json()["ok"] is False
        assert (await client.post(f"{API}/events/nope/run-vlm")).status_code == 404
        status = (await client.get(f"{API}/admin/vlm-status")).json()
        assert status == {
            "running": False,
            "total": 0,
            "processed": 0,
            "lastEvent": None,
            "startedAt": None,
            "finishedAt": None,
            "error": None,
            "modelState": "cold",
            "modelError": None,
            "pending": 0,
        }
        # A batch still runs: each row records the missing worker.
        started = (await client.post(f"{API}/admin/batch-ai-detection", json={})).json()
        await wait_until_idle(client, "/admin/batch-ai-detection-status")
        batch = (await client.get(f"{API}/admin/alarm-queue-staging/{started['batch_id']}")).json()
        assert batch["status"] == "complete"
        assert batch["rows"][0]["spark_status"] == "error"
        assert batch["rows"][0]["error"] == "OHL worker unavailable"


# ------------------------------------------------------------------ one event


async def test_run_vlm_on_one_event(demo: AsyncClient, root: Path) -> None:
    response = await demo.post(f"{API}/events/200/run-vlm")
    assert response.status_code == 200
    prediction = response.json()["model_prediction"]
    assert (prediction["label"], prediction["arc"], prediction["confidence"]) == ("Arc", True, 0.9)
    assert labels(root, "vlm_predictions.jsonl")[-1]["event_id"] == "200"
    entry = labels(root, "activity_log.jsonl")[-1]
    assert list(entry) == ["ts", "actor", "action", "event_id", "detail"]
    assert (entry["action"], entry["event_id"], entry["detail"]) == ("run_vlm_event", "200", "Arc")
    failed = await demo.post(f"{API}/events/bad/run-vlm")
    assert failed.status_code == 500
    assert failed.json() == {"error": "model failed"}
    no_media = await demo.post(f"{API}/events/201/run-vlm")
    assert no_media.json() == {"error": "No playable media to analyze"}
    status = (await demo.get(f"{API}/admin/vlm-status")).json()
    assert status["modelState"] == "ready"


async def test_run_spark_and_equipment_on_one_event(demo: AsyncClient, root: Path) -> None:
    spark = (await demo.post(f"{API}/events/200/run-spark-detection")).json()["spark_detection"]
    assert spark["conf"] == 0.45
    # Worker paths are stored relative to the repository root.
    assert spark["sides"]["left"]["annotated_video"] == "data/out/200_left.mp4"
    assert spark["sides"]["left"]["video"] == "data/Overlap/200_left.mp4"
    assert "right" not in spark["sides"]
    assert labels(root, "spark_predictions.jsonl")[-1]["event_id"] == "200"

    equipment = await demo.post(
        f"{API}/events/200/run-equipment-detection", json={"confidenceThreshold": 0.3}
    )
    assert equipment.json()["equipment_detection"]["conf"] == 0.3
    assert labels(root, "activity_log.jsonl")[-1]["detail"] == "2 segment(s) @ conf 30%"
    clamped = await demo.post(f"{API}/events/200/run-equipment-detection", json={"conf": "5"})
    assert clamped.json()["equipment_detection"]["conf"] == 0.99


async def test_a_crashed_worker_is_restarted(demo: AsyncClient) -> None:
    crashed = await demo.post(f"{API}/events/crash/run-spark-detection")
    assert crashed.status_code == 500
    assert crashed.json()["error"].startswith("Spark detector exited (code 3).")
    assert "boom" in crashed.json()["error"]
    status = (await demo.get(f"{API}/admin/spark-detection-status")).json()
    assert status["modelState"] == "cold"
    again = await demo.post(f"{API}/events/200/run-spark-detection")
    assert again.status_code == 200


# ------------------------------------------------------------------ bulk runs


async def test_bulk_spark_run(demo: AsyncClient, root: Path) -> None:
    started = await demo.post(f"{API}/admin/run-spark-detection", json={})
    assert started.json() == {"ok": True, "started": True, "total": 3}
    busy = await demo.post(f"{API}/admin/run-spark-detection", json={})
    assert busy.status_code == 409
    assert busy.json() == {"ok": False, "error": "Spark detection already running"}
    status = await wait_until_idle(demo, "/admin/spark-detection-status")
    assert (status["processed"], status["total"]) == (3, 3)
    assert status["error"].startswith("crash: Spark detector exited")
    assert labels(root, "activity_log.jsonl")[-1]["detail"] == "analyzed 3/3 events"
    # Only the event that failed is left to analyse.
    again = await demo.post(f"{API}/admin/run-spark-detection", json={})
    assert again.json() == {"ok": True, "started": True, "total": 1}
    await wait_until_idle(demo, "/admin/spark-detection-status")


# ------------------------------------------------------------------ staged batch and queue


async def test_batch_stage_select_and_import(demo: AsyncClient, root: Path) -> None:
    started = (
        await demo.post(f"{API}/admin/batch-ai-detection", json={"limit": "3", "vlm": True})
    ).json()
    assert started["total"] == 3  # newest first: crash, bad, 200
    batch_id = started["batch_id"]
    status = await wait_until_idle(demo, "/admin/batch-ai-detection-status")
    assert status["latest_batch_id"] == batch_id
    assert status["options"] == {
        "runSpark": True,
        "runEquipment": True,
        "runVlm": True,
        "reanalyze": False,
        "source": "catalog",
        "limit": 3,
    }
    batch = (await demo.get(f"{API}/admin/alarm-queue-staging/{batch_id}")).json()
    rows = {r["event_id"]: r for r in batch["rows"]}
    assert rows["200"]["ai_label"] == "Arc flash · section_insulator"
    assert rows["200"]["selected_for_import"] is True
    assert rows["bad"]["vlm_status"] == "error"
    assert rows["bad"]["selected_for_import"] is False
    assert rows["crash"]["spark_status"] == "error"
    assert rows["crash"]["error"].startswith("crash: Spark detector exited")
    staging = root / "data/curated/catalog/alarm_queue_staging"
    assert (staging / f"{batch_id}.json").read_text().startswith('{\n  "batch_id"')
    assert len(read_jsonl(staging / batch_id / "spark.jsonl")) == 2
    # The live AI files are untouched until the import.
    assert all(r["event_id"] != "200" for r in labels(root, "spark_predictions.jsonl"))

    patched = await demo.patch(
        f"{API}/admin/alarm-queue-staging/{batch_id}",
        json={"selections": [{"event_id": "bad", "selected": 0}, {"selected": True}]},
    )
    assert {r["event_id"]: r["selected_for_import"] for r in patched.json()["rows"]} == {
        "crash": False,
        "bad": False,
        "200": True,
    }
    imported = await demo.post(
        f"{API}/admin/alarm-queue-staging/{batch_id}/import", json={"mode": "replace"}
    )
    assert imported.json() == {"ok": True, "imported_count": 1, "queue_size": 1}
    queue = (await demo.get(f"{API}/events")).json()
    assert [e["event_id"] for e in queue["items"]] == ["200"]
    assert queue["items"][0]["metadata"]["alarm_queue_batch_id"] == batch_id
    assert labels(root, "spark_predictions.jsonl")[-1]["event_id"] == "200"

    missing = await demo.post(f"{API}/admin/alarm-queue-staging/nope/import", json={})
    assert missing.status_code == 400
    assert missing.json() == {"error": "staging batch not found"}
    assert (await demo.get(f"{API}/admin/alarm-queue-staging/nope")).status_code == 404
    bad = await demo.patch(f"{API}/admin/alarm-queue-staging/{batch_id}", json={})
    assert bad.json() == {"error": "selections[] required"}


async def test_clear_and_demo_queue(demo: AsyncClient, root: Path) -> None:
    cleared = (await demo.post(f"{API}/admin/clear-alarm-queue")).json()
    assert cleared == {"ok": True, "queue_size": 0, "cleared": 4}
    assert (await demo.get(f"{API}/events")).json()["total"] == 0
    demo_queue = (await demo.post(f"{API}/admin/demo-alarm-queue")).json()
    assert demo_queue["queue_size"] == 5
    assert demo_queue["missing_event_ids"] == ["487333", "488094", "483376", "486857", "485688"]
    events = read_jsonl(root / "data/curated/catalog/events.jsonl")
    assert all(e["metadata"] == {"in_alarm_queue": False} for e in events)


async def test_reload_ai_files_and_rescan(demo: AsyncClient, root: Path) -> None:
    write_jsonl(
        root / "data/curated/labels/spark_predictions.jsonl",
        [{"event_id": "200", "status": "error", "summary": {}}],
    )
    assert (await demo.post(f"{API}/admin/reload-ai-jsonl")).json() == {"ok": True}
    view = (await demo.get(f"{API}/events/200")).json()
    assert view["spark_detection"]["status"] == "error"

    failed = await demo.post(f"{API}/admin/rescan")
    assert failed.status_code == 500
    assert failed.json()["ok"] is False
    assert "build_event_catalog.py" in failed.json()["error"]

    (root / "ai/scripts/build_event_catalog.py").write_text(
        "from pathlib import Path\n"
        "p = Path('data/curated/catalog/events.jsonl')\n"
        "p.write_text(p.read_text().splitlines()[0] + '\\n')\n"
        "print('rebuilt')\n"
    )
    rescanned = (await demo.post(f"{API}/admin/rescan")).json()
    assert rescanned == {"ok": True, "output": "rebuilt", "events": 1}


async def test_shutdown_stops_workers_and_jobs(root: Path) -> None:
    app = signed_in(create_demo_app(root, **ai_settings(root)))
    async for client in open_client(app):
        await client.post(f"{API}/events/200/run-spark-detection")
        proc = app.state.demo_ai.workers.spark._proc
        assert proc is not None
        await client.post(f"{API}/admin/run-equipment-detection", json={})
        task = app.state.demo_ai.equipment_job.task
    assert proc.returncode is not None
    assert task.done()
    with pytest.raises(ProcessLookupError):
        os.kill(proc.pid, 0)


def test_routes_are_documented(root: Path) -> None:
    paths = create_demo_app(root).openapi()["paths"]
    for method, path in STAGE2_ROUTES:
        template = path.replace("/200/", "/{event_id}/").replace("staging/b", "staging/{batch_id}")
        assert method.lower() in paths[API + template], template
