"""Retraining, the holding area and demo uploads, moved from the Node demo server."""

import asyncio
import json
import sys
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest
from httpx2 import AsyncClient

from oacs.api.demo import uploads as uploads_route
from oacs.services.demo.uploads import event_id_from_name, infer_side
from tests.demo_data import (
    build_tree,
    create_demo_app,
    open_client,
    read_jsonl,
    signed_in,
    write_jsonl,
)

API = "/api/v1"

FAKE_TRAINING = """
import sys, time
print("args", sys.argv[1:], flush=True)
time.sleep(float(__import__("os").environ.get("FAKE_TRAIN_SECONDS", "0.3")))
sys.stderr.write("done\\n")
classes = sys.argv[sys.argv.index("--classes") + 1] if "--classes" in sys.argv else ""
sys.exit(2 if "fail" in classes else 0)
"""


def training_tree(root: Path, *, script: bool = True) -> Path:
    build_tree(root)
    write_jsonl(
        root / "data/curated/labels/spark_predictions.jsonl",
        [
            {
                "event_id": "100",
                "status": "analyzed",
                "summary": {"detected": True, "peak_tier": "Arc flash", "peak_tier_conf": 0.3},
            },
            {
                "event_id": "102",
                "status": "analyzed",
                "summary": {"detected": True, "peak_tier": None, "peak_tier_conf": 0.2},
            },
            {
                "event_id": "103",
                "status": "analyzed",
                "summary": {"detected": False, "peak_tier_conf": 0.9},
            },
        ],
    )
    if script:
        (root / "ai/scripts").mkdir(parents=True)
        (root / "ai/scripts/retrain_spark_demo.py").write_text(FAKE_TRAINING)
    return root


@pytest.fixture
def root(tmp_path: Path) -> Path:
    return training_tree(tmp_path / "repo")


def settings_for(**values: Any) -> dict[str, Any]:
    return {"spark_detect_python": Path(sys.executable), **values}


@pytest.fixture
async def demo(root: Path) -> AsyncIterator[AsyncClient]:
    async for client in open_client(signed_in(create_demo_app(root, **settings_for()))):
        yield client


def retraining(root: Path, name: str) -> Path:
    return root / "data/curated/retraining" / name


async def wait_for_job(client: AsyncClient) -> dict[str, Any]:
    for _ in range(200):
        job: dict[str, Any] = (await client.get(f"{API}/admin/retrain-status")).json()["job"]
        if not job["running"]:
            return job
        await asyncio.sleep(0.05)
    raise AssertionError("training still running")


STAGE3_ROUTES = [
    ("GET", "/admin/retrain-status"),
    ("PUT", "/admin/retrain-schedule"),
    ("POST", "/admin/retrain-now"),
    ("GET", "/admin/holding"),
    ("PUT", "/admin/holding/threshold"),
    ("POST", "/admin/holding/scan"),
    ("POST", "/admin/holding"),
    ("DELETE", "/admin/holding/100"),
    ("POST", "/admin/holding/release"),
    ("POST", "/uploads/demo-media"),
    ("POST", "/uploads/demo-media/import"),
]


@pytest.mark.parametrize(("method", "path"), STAGE3_ROUTES)
async def test_every_route_needs_a_session(root: Path, method: str, path: str) -> None:
    async for client in open_client(create_demo_app(root)):
        assert (await client.request(method, API + path, json={})).status_code == 401
    assert not (root / "data/curated/retraining").exists()


# ------------------------------------------------------------------ retraining


async def test_status_and_schedule(demo: AsyncClient, root: Path) -> None:
    status = (await demo.get(f"{API}/admin/retrain-status")).json()
    assert list(status) == [
        "schedule",
        "job",
        "readiness",
        "vlm_validation",
        "queued_incorrect_count",
        "classes",
        "well_covered_min",
    ]
    assert status["schedule"]["enabled"] is False
    assert status["job"]["running"] is False
    assert status["classes"] == [{"name": "No Arc", "count": 1, "well_covered": False}]

    bad = await demo.put(f"{API}/admin/retrain-schedule", json={"interval_days": 0})
    assert bad.status_code == 400
    assert bad.json() == {"error": "interval_days and min_verified_labels must be >= 1"}

    saved = await demo.put(
        f"{API}/admin/retrain-schedule", json={"enabled": True, "interval_days": 7.6}
    )
    schedule = saved.json()["schedule"]
    assert schedule["interval_days"] == 8
    assert schedule["next_run_at"] is not None
    on_disk = json.loads(retraining(root, "schedule.json").read_text())
    assert on_disk["interval_days"] == 8
    assert retraining(root, "schedule.json").read_text().startswith('{\n  "enabled": true')


async def test_retrain_now(demo: AsyncClient, root: Path) -> None:
    started = (await demo.post(f"{API}/admin/retrain-now", json={"smoke": True})).json()
    assert started["ok"] is True
    assert started["job"]["running"] is True
    assert isinstance(started["job"]["pid"], int)
    busy = await demo.post(f"{API}/admin/retrain-now", json={})
    assert busy.status_code == 409
    assert busy.json() == {"ok": False, "error": "Retrain job already running"}
    job = await wait_for_job(demo)
    assert (job["exit_code"], job["error"], job["smoke"]) == (0, None, True)
    assert "args ['--smoke']" in job["log_tail"]
    assert "done" in retraining(root, "last-job.log").read_text()

    await demo.post(f"{API}/admin/retrain-now", json={"classes": ["fail", "", 3]})
    job = await wait_for_job(demo)
    assert job["error"] == "Retrain exited with code 2"
    log = read_jsonl(root / "data/curated/labels/activity_log.jsonl")[-1]
    assert (log["actor"], log["action"]) == ("admin", "retrain_spark")
    assert log["detail"] == "Retrain exited with code 2 · classes: fail, 3"


async def test_retrain_script_missing(tmp_path: Path) -> None:
    root = training_tree(tmp_path / "repo", script=False)
    async for client in open_client(signed_in(create_demo_app(root, **settings_for()))):
        response = await client.post(f"{API}/admin/retrain-now", json={})
        assert response.status_code == 409
        assert response.json()["error"].startswith("Retrain script missing at ")


async def test_scheduler_runs_a_due_retrain_only_when_enabled(root: Path) -> None:
    retraining(root, "schedule.json").parent.mkdir(parents=True)
    retraining(root, "schedule.json").write_text(
        json.dumps({"enabled": True, "interval_days": 3, "next_run_at": "2020-01-01T00:00:00Z"})
    )
    # Off by default in the test environment.
    async for _ in open_client(signed_in(create_demo_app(root, **settings_for()))):
        await asyncio.sleep(0.2)
    assert not retraining(root, "last-job.json").exists()

    app = signed_in(create_demo_app(root, **settings_for(demo_retrain_scheduler=True)))
    async for client in open_client(app):
        for _ in range(100):
            if retraining(root, "last-job.json").exists():
                break
            await asyncio.sleep(0.05)
        job = await wait_for_job(client)
        assert job["triggered_by"] == "schedule"
    schedule = json.loads(retraining(root, "schedule.json").read_text())
    assert schedule["next_run_at"] > "2026"


async def test_shutdown_stops_a_running_training(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_TRAIN_SECONDS", "30")
    async for client in open_client(signed_in(create_demo_app(root, **settings_for()))):
        await client.post(f"{API}/admin/retrain-now", json={})
    job = json.loads(retraining(root, "last-job.json").read_text())
    assert job["running"] is False
    assert job["exit_code"] is None
    assert job["error"] == "Retrain exited with code null"


# ------------------------------------------------------------------ holding


async def test_holding(demo: AsyncClient, root: Path) -> None:
    state = (await demo.get(f"{API}/admin/holding")).json()
    assert state == {"threshold": 8, "min": 8, "max": 10, "total": 0, "groups": []}
    assert (await demo.put(f"{API}/admin/holding/threshold", json={"threshold": "x"})).json() == {
        "error": "threshold must be a number"
    }
    assert (await demo.put(f"{API}/admin/holding/threshold", json={"threshold": 3})).json()[
        "threshold"
    ] == 8

    scanned = (await demo.post(f"{API}/admin/holding/scan")).json()
    # Unverified with a low spark-tier confidence: 100 (0.3) and 102 (0.2); 103 (0.9) is not.
    assert scanned["added"] == 2
    assert {g["group"] for g in scanned["groups"]} == {"Arc flash", "Spark"}
    added = (await demo.post(f"{API}/admin/holding", json={"event_ids": ["103", "100", 5]})).json()
    assert added["added"] == 1
    assert added["total"] == 3

    not_ready = await demo.post(f"{API}/admin/holding/release", json={"group": "Spark"})
    assert not_ready.status_code == 409
    removed = (await demo.delete(f"{API}/admin/holding/103")).json()
    assert (removed["ok"], removed["total"]) == (True, 2)
    assert (await demo.delete(f"{API}/admin/holding/103")).json()["ok"] is False

    holding_file = retraining(root, "holding.json")
    data = json.loads(holding_file.read_text())
    data["threshold"] = 1  # read back clamped to 8, so add enough items for one group
    data["items"] += [{**data["items"][0], "event_id": f"x{i}"} for i in range(7)]
    holding_file.write_text(json.dumps(data))
    group = data["items"][0]["group"]
    released = (await demo.post(f"{API}/admin/holding/release", json={"group": group})).json()
    assert released["released"] == 8
    rows = read_jsonl(root / "data/curated/retraining/next-batch.jsonl")
    assert [r["reason"] for r in rows] == ["atypical_batch_release"]  # only real events


# ------------------------------------------------------------------ uploads


def test_name_rules() -> None:
    assert event_id_from_name("487333_left.mp4") == "487333"
    assert event_id_from_name("cam_right_990200.mov") == "990200"
    assert event_id_from_name("My Clip (1)_LHS.m4v") == "My_Clip_1_"
    assert infer_side("990100 L") == ("left", 0.9)
    assert infer_side("clip") == ("unknown", 0.2)


def form(*files: tuple[str, str, bytes, str]) -> list[tuple[str, tuple[str, bytes, str]]]:
    return [(field, (name, data, ctype)) for field, name, data, ctype in files]


async def test_upload_and_import(demo: AsyncClient, root: Path) -> None:
    response = await demo.post(
        f"{API}/uploads/demo-media",
        files=form(
            ("media", "990100_left.mp4", b"left video", "video/mp4"),
            ("media", "990100_right.mp4", b"right video", "video/mp4"),
            ("media", "990100_left.jpg", b"left image", "image/jpeg"),
            ("media", "B_left.jpg", b"b", "image/jpeg"),
            ("media", "a_left.jpg", b"a", "image/jpeg"),
            ("media", "notes.txt", b"not media", "text/plain"),
        ),
        data={"note": "ignored"},
    )
    assert response.status_code == 200
    batch = response.json()
    assert [f["original_name"] for f in batch["files"]] == [
        "990100_left.mp4",
        "990100_right.mp4",
        "990100_left.jpg",
        "B_left.jpg",
        "a_left.jpg",
    ]
    # Grouped by proposed event, in localeCompare order (digits, then letters ignoring case).
    assert [g["event_id"] for g in batch["groups"]] == ["990100", "a", "B"]
    group = batch["groups"][0]
    assert group["left_video"]["size_bytes"] == len(b"left video")
    assert group["warnings"] == []
    folder = root / "data/raw/demo_uploads" / batch["batch_id"]
    assert (folder / "staging_manifest.json").exists()
    assert (root / group["left_video"]["stored_path"]).read_bytes() == b"left video"

    ids = {f["original_name"]: f["file_id"] for f in batch["files"]}
    imported = await demo.post(
        f"{API}/uploads/demo-media/import",
        json={
            "batch_id": batch["batch_id"],
            "groups": [
                {
                    "event_id": " 990100 new ",
                    "left_video_id": ids["990100_left.mp4"],
                    "right_video_id": ids["990100_right.mp4"],
                    "left_image_id": ids["990100_left.jpg"],
                },
                {"event_id": "   "},
            ],
        },
    )
    assert imported.json() == {"ok": True, "imported": 1, "event_ids": ["990100_new"]}
    view = (await demo.get(f"{API}/events/990100_new")).json()
    assert view["source_group"] == "demo_upload"
    assert view["context_label"] == "Section Insulator"
    assert view["media_complete"] is True
    assert view["aliases"] == ["990100_left.mp4", "990100_right.mp4", "990100_left.jpg"]

    again = await demo.post(
        f"{API}/uploads/demo-media/import",
        json={"batch_id": batch["batch_id"], "groups": [{"event_id": "990100_new"}]},
    )
    assert again.status_code == 409
    assert again.json() == {"error": "Duplicate event id(s): 990100_new"}
    number = await demo.post(
        f"{API}/uploads/demo-media/import",
        json={"batch_id": batch["batch_id"], "groups": [{"event_id": 5}]},
    )
    assert number.status_code == 500  # the Node server never answered this one


async def test_upload_errors(demo: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    async def post(*files: tuple[str, str, bytes, str]) -> Any:
        return await demo.post(f"{API}/uploads/demo-media", files=form(*files))

    empty = await demo.post(f"{API}/uploads/demo-media", data={"x": "1"})
    assert (empty.status_code, empty.json()) == (400, {"error": "No media files uploaded"})
    other = await post(("other", "a.mp4", b"x", "video/mp4"))
    assert (other.status_code, other.json()) == (500, {"error": "Unexpected field"})
    too_many = await post(*[("media", f"{i}.jpg", b"x", "image/jpeg") for i in range(81)])
    assert (too_many.status_code, too_many.json()) == (500, {"error": "Too many files"})
    monkeypatch.setattr(uploads_route, "MAX_FILE_BYTES", 3)
    big = await post(("media", "a.mp4", b"four", "video/mp4"))
    assert (big.status_code, big.json()) == (500, {"error": "File too large"})
    missing = await demo.post(
        f"{API}/uploads/demo-media/import", json={"batch_id": "nope", "groups": []}
    )
    assert missing.status_code == 404
    bad = await demo.post(f"{API}/uploads/demo-media/import", json={})
    assert bad.json() == {"error": "batch_id and groups[] are required"}
