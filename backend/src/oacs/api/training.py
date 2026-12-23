"""The Training Data and Model Training pages: GET /training/coverage, GET /training/candidates,
POST /training/decisions, POST /training/refresh, and the retraining runs under /training/runs."""

import json
import uuid
from datetime import timedelta
from enum import Enum
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response

from oacs.api.deps import AppSettings, CurrentAuth, DbSession, Links, require_permission
from oacs.core.errors import ErrorResponse
from oacs.models.alarms import Alarm
from oacs.models.training import TrainingRun
from oacs.models.training.setting import HOLD_THRESHOLD_MAX, HOLD_THRESHOLD_MIN
from oacs.schemas.alarms.media import MediaLinks
from oacs.schemas.training import (
    CandidateOut,
    CoverageOut,
    CoverageRowOut,
    DecisionIn,
    DecisionsOut,
    Failure,
    HeldAlarm,
    RefreshOut,
    ReleaseIn,
    RunIn,
    RunOut,
    RunPreview,
    StagingGroup,
    StagingOut,
    ThresholdIn,
)
from oacs.services.audit.record import Actor
from oacs.services.auth.permissions import Permission
from oacs.services.auth.users import display_names
from oacs.services.training.label_studio import LabelStudio
from oacs.services.training.picks import Sender, candidates, coverage, decide, refresh
from oacs.services.training.runs import get_run, list_runs, preview, snapshot, start_run
from oacs.services.training.staging import Group as StagingGroupFound
from oacs.services.training.staging import groups as staging_groups
from oacs.services.training.staging import release, set_threshold
from oacs.services.training.staging import settings as staging_settings
from oacs.settings import Settings

TAGS: list[str | Enum] = ["training"]

router = APIRouter(
    prefix="/training", tags=TAGS, dependencies=[require_permission(Permission.ML_TRAIN)]
)


def get_label_studio(request: Request) -> LabelStudio:
    found: LabelStudio = request.app.state.label_studio
    return found


LabelStudioApi = Annotated[LabelStudio, Depends(get_label_studio)]


@router.get("/coverage")
async def training_coverage(db: DbSession, label_studio: LabelStudioApi) -> CoverageOut:
    """Each class's verified alarms, and how many are for training, testing, held or skipped."""
    return CoverageOut(
        rows=[CoverageRowOut.build(r) for r in await coverage(db)],
        label_studio_url=label_studio.url,
    )


@router.get("/candidates", responses={400: {"model": ErrorResponse}})
async def training_candidates(
    db: DbSession,
    links: Links,
    label_studio: LabelStudioApi,
    group: Annotated[str, Query(description='A class code, or "false_alarm"')],
) -> list[CandidateOut]:
    """The verified alarms of one class, newest first, with what was decided about each."""
    found = await candidates(db, group)
    names = await display_names(db, {c.pick.decided_by for c in found if c.pick})
    return [CandidateOut.build(c, links, label_studio, names) for c in found]


@router.post("/decisions")
async def training_decisions(
    body: DecisionIn,
    db: DbSession,
    auth: CurrentAuth,
    app_settings: AppSettings,
    request: Request,
    label_studio: LabelStudioApi,
) -> DecisionsOut:
    """Decide about each of these alarms. Training sends each camera's video to Label Studio.
    Training and test are final. Every alarm succeeds or fails by itself."""
    sender = _sender(request, app_settings, label_studio)
    outcome = await decide(db, Actor.of(auth), sender, body.alarm_ids, body.purpose, body.cameras)
    return DecisionsOut(
        done=outcome.done,
        failed=[Failure(alarm_id=a, message=m) for a, m in outcome.failed],
    )


@router.post("/refresh", responses={502: {"model": ErrorResponse}})
async def training_refresh(db: DbSession, label_studio: LabelStudioApi) -> RefreshOut:
    """Read the boxes people have submitted in Label Studio."""
    return RefreshOut(changed=await refresh(db, label_studio))


Groups = Annotated[list[str], Query(alias="group")]


@router.get("/runs/preview", responses={400: {"model": ErrorResponse}})
async def run_preview(db: DbSession, groups: Groups = []) -> RunPreview:  # noqa: B006
    """How many boxed alarms, clips and boxes a run of these classes would learn from."""
    found = await preview(db, groups)
    return RunPreview(alarms=found.alarms, clips=found.clips, boxes=found.boxes)


@router.get("/runs")
async def training_runs(db: DbSession) -> list[RunOut]:
    """Every retraining run, newest first."""
    runs = await list_runs(db)
    names = await display_names(db, {r.created_by for r in runs})
    return [_run(r, names) for r in runs]


@router.post("/runs", status_code=201, responses={400: {"model": ErrorResponse}})
async def start_training_run(body: RunIn, db: DbSession, auth: CurrentAuth) -> RunOut:
    """Start a run: keep a fixed copy of the boxed alarms of these classes."""
    run = await start_run(db, Actor.of(auth), body.groups)
    return _run(run, await display_names(db, {run.created_by}))


@router.get(
    "/runs/{run_id}/snapshot",
    responses={200: {"content": {"application/json": {}}}, 404: {"model": ErrorResponse}},
)
async def run_snapshot(run_id: uuid.UUID, db: DbSession) -> Response:
    """The run as a file for the ML team: each clip, where its video is, and its boxes."""
    run = await get_run(db, run_id)
    body = json.dumps(await snapshot(db, run), ensure_ascii=False, indent=2)
    return Response(
        body,
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="oacs-run-{run.number}.json"'},
    )


def _run(run: TrainingRun, names: dict[uuid.UUID, str]) -> RunOut:
    return RunOut(
        id=run.id,
        number=run.number,
        groups=run.groups,
        class_list_version=run.class_list_version,
        status=run.status,
        alarms=run.alarms,
        clips=run.clips,
        boxes=run.boxes,
        started_by=names.get(run.created_by, ""),
        started_at=run.created_at,
    )


def _sender(request: Request, app_settings: Settings, label_studio: LabelStudio) -> Sender:
    return Sender(
        label_studio=label_studio,
        project_title=app_settings.label_studio_training_project,
        signer=request.app.state.link_signer,
        link_lifetime=timedelta(days=app_settings.label_studio_link_days),
        media_base=app_settings.label_studio_media_base,
    )


@router.get("/staging")
async def staging(db: DbSession, links: Links) -> StagingOut:
    """Held alarms by class, and the threshold at which a group is released."""
    threshold = (await staging_settings(db)).hold_threshold
    return StagingOut(
        threshold=threshold,
        min=HOLD_THRESHOLD_MIN,
        max=HOLD_THRESHOLD_MAX,
        groups=[_group(g, threshold, links) for g in await staging_groups(db)],
    )


@router.put("/staging/threshold", responses={400: {"model": ErrorResponse}})
async def staging_threshold(body: ThresholdIn, db: DbSession, auth: CurrentAuth) -> ThresholdIn:
    """How many similar held alarms a class needs before they are released together."""
    found = await set_threshold(db, Actor.of(auth), body.threshold)
    return ThresholdIn(threshold=found.hold_threshold)


@router.post("/staging/{group}/release", responses={400: {"model": ErrorResponse}})
async def staging_release(
    group: str,
    body: ReleaseIn,
    db: DbSession,
    auth: CurrentAuth,
    app_settings: AppSettings,
    request: Request,
    label_studio: LabelStudioApi,
) -> DecisionsOut:
    """Send a full group's held alarms to Label Studio together."""
    sender = _sender(request, app_settings, label_studio)
    outcome = await release(db, Actor.of(auth), sender, group, body.cameras)
    return DecisionsOut(
        done=outcome.done,
        failed=[Failure(alarm_id=a, message=m) for a, m in outcome.failed],
    )


def _group(group: StagingGroupFound, threshold: int, links: MediaLinks) -> StagingGroup:
    def held(alarm: Alarm) -> HeldAlarm:
        images = {m.camera: m for m in alarm.media if m.kind == "image"}
        image = images.get("left") or images.get("right")
        return HeldAlarm(
            alarm_id=alarm.id,
            source_alarm_id=alarm.source_alarm_id,
            occurred_at=alarm.occurred_at,
            image=links.url(image.id) if image else None,
            videos=sorted({m.camera for m in alarm.media if m.kind == "video"}),
        )

    return StagingGroup(
        group=group.group,
        name=group.name,
        colour=group.colour,
        count=len(group.alarms),
        ready=len(group.alarms) >= threshold,
        alarms=[held(a) for a in group.alarms],
    )
