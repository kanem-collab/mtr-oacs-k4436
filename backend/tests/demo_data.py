"""A small demo data tree (catalog, labels, AI results) and an app that reads it.

Tests run against a temporary copy, never the repository's data/ folder.
"""

import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

from fastapi import FastAPI
from httpx2 import ASGITransport, AsyncClient

from oacs.api.deps import get_caller
from oacs.main import create_app
from oacs.services.auth.permissions import Permission
from oacs.services.auth.sessions import AuthContext
from oacs.settings import Environment, Settings


def event(event_id: str, date: str, *, queue: bool = True, **values: Any) -> dict[str, Any]:
    return {
        "event_id": event_id,
        "event_date": date,
        "sort_key": f"{date}_{event_id}",
        "source_group": "Overlap",
        "context_label": "Overlap",
        "left_jpg": None,
        "right_jpg": None,
        "left_mp4": f"data/Overlap/{event_id}_left.mp4",
        "right_mp4": None,
        "media_complete": True,
        "metadata": {"in_alarm_queue": queue},
        **values,
    }


EVENTS = [
    event("100", "2026-01-05"),
    event("101", "2026-02-10", context_label="Neutral Section", media_complete=False),
    event("102", "2026-03-15"),
    event("103", "2026-03-20", queue=False),
]


def write_jsonl(path: Path, rows: list[Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


def read_jsonl(path: Path) -> list[Any]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def build_tree(root: Path) -> Path:
    """Write the demo files under ``root`` (a stand-in for the repository root)."""
    curated = root / "data" / "curated"
    write_jsonl(curated / "catalog" / "events.jsonl", EVENTS)
    labels = curated / "labels"
    write_jsonl(
        labels / "human_labels.jsonl",
        [
            {"event_id": "100", "human_label": "True Arc", "reviewer": "ann", "reviewed_at": "t1"},
            {
                "event_id": "101",
                "human_label": "No Arc",
                "reviewer": "bob",
                "reviewed_at": "t2",
                "verification_status": "verified",
            },
        ],
    )
    write_jsonl(
        labels / "arc_segments.jsonl",
        [
            {
                "event_id": "100",
                "segment_id": "seg-1",
                "view": "left",
                "start_ms": 100,
                "end_ms": 600,
                "duration_ms": 500,
                "reviewer": "ann",
                "reviewed_at": "t1",
            },
        ],
    )
    write_jsonl(
        labels / "comments.jsonl",
        [
            {
                "event_id": "102",
                "comment_id": "c-1",
                "author": "ann",
                "text": "hi",
                "created_at": "t",
            }
        ],
    )
    write_jsonl(
        labels / "vlm_predictions.jsonl",
        [
            {
                "event_id": "100",
                "label": "Arc",
                "arc": True,
                "confidence": 0.9,
                "when": None,
                "evidence": None,
                "model_version": "m",
                "analyzed_at": "a",
            }
        ],
    )
    write_jsonl(
        labels / "spark_predictions.jsonl",
        [
            {
                "event_id": "102",
                "status": "analyzed",
                "model_version": "s",
                "sides": {},
                "summary": {
                    "detected": True,
                    "peak_tier": "Arc flash",
                    "max_spark_conf": 0.8,
                    "box_count": 1,
                    "segment_count": 1,
                    "peak_timestamp_ms": 10,
                },
            }
        ],
    )
    write_jsonl(
        labels / "equipment_detections.jsonl",
        [
            {
                "event_id": "101",
                "status": "analyzed",
                "model_version": "y",
                "sides": {
                    "left": {
                        "segments": [
                            {
                                "side": "left",
                                "class_name": "section_insulator",
                                "start_ms": 0,
                                "end_ms": 400,
                                "duration_ms": 400,
                                "max_confidence": 0.87,
                                "mean_confidence": 0.6,
                                "frame_count": 10,
                                "box_count": 12,
                            }
                        ]
                    }
                },
                "summary": {"detected": True, "segment_count": 1, "box_count": 12},
            }
        ],
    )
    write_jsonl(
        labels / "activity_log.jsonl",
        [
            {"ts": "2026-01-01T00:00:00.000Z", "actor": "a", "action": "first"},
            {"ts": "2026-01-02T00:00:00.000Z", "actor": "a", "action": "second"},
        ],
    )
    (curated / "catalog" / "media_issues.csv").write_text(
        "event_id,issue_type,side\r\n100,missing_file,left\r\n101,zero_byte,right\r\n"
    )
    perf = root / "datasets" / "model_performance"
    perf.mkdir(parents=True)
    (perf / "dummy_held_out_meta.csv").write_text(
        "key,value\nis_sample,true\nmodel,v2.1\nspark_f1,0.5\nspark_map50,0.4\n"
        "ohl_f1,0.7\nohl_map50,0.6\ntarget_images_per_class,300\n"
    )
    (perf / "dummy_held_out_per_class.csv").write_text(
        "group,name,precision,recall,f1,train_images\nspark,Arc flash,0.5,0.25,0.33,120\n"
    )
    (perf / "dummy_held_out_right_wrong.csv").write_text("group,right,wrong\nspark,10,5\n")
    (perf / "dummy_live_meta.csv").write_text("key,value\nis_sample,false\n")
    (perf / "dummy_live_right_wrong.csv").write_text(
        "group,right,wrong\nspark,3,1\nequipment,2,2\n"
    )
    (perf / "dummy_live_incorrect_reasons.csv").write_text("reason,count\nwrong_box,2\n")
    return root


def demo_settings(root: Path, **values: Any) -> Settings:
    return Settings(
        environment=Environment.TEST,
        log_json=False,
        realtime_enabled=False,
        demo_repo_root=root,
        label_studio_python=root / "no-python",
        _env_file=None,
        **values,
    )


def signed_in(app: FastAPI) -> FastAPI:
    """Skip the session check (it needs PostgreSQL), as a user with every permission."""
    context = AuthContext(
        user=MagicMock(must_change_password=False, username="alex"),
        session=MagicMock(),
        permissions=frozenset(Permission),
    )
    app.dependency_overrides[get_caller] = lambda: context
    return app


async def open_client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test"
        ) as client,
    ):
        yield client


def create_demo_app(root: Path, **values: Any) -> FastAPI:
    return create_app(demo_settings(root, **values))
