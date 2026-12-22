"""The Training data page: GET /training/coverage, GET /training/candidates, POST
/training/decisions and POST /training/refresh."""

from datetime import timedelta
from enum import Enum
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from oacs.api.deps import AppSettings, CurrentAuth, DbSession, Links, require_permission
from oacs.core.errors import ErrorResponse
from oacs.schemas.training import (
    CandidateOut,
    CoverageOut,
    CoverageRowOut,
    DecisionIn,
    DecisionsOut,
    Failure,
    RefreshOut,
)
from oacs.services.audit.record import Actor
from oacs.services.auth.permissions import Permission
from oacs.services.auth.users import display_names
from oacs.services.training.label_studio import LabelStudio
from oacs.services.training.picks import Sender, candidates, coverage, decide, refresh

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
    settings: AppSettings,
    request: Request,
    label_studio: LabelStudioApi,
) -> DecisionsOut:
    """Decide about each of these alarms. Training sends each camera's video to Label Studio.
    Training and test are final. Every alarm succeeds or fails by itself."""
    sender = Sender(
        label_studio=label_studio,
        project_title=settings.label_studio_training_project,
        signer=request.app.state.link_signer,
        link_lifetime=timedelta(days=settings.label_studio_link_days),
        media_base=settings.label_studio_media_base,
    )
    outcome = await decide(db, Actor.of(auth), sender, body.alarm_ids, body.purpose, body.cameras)
    return DecisionsOut(
        done=outcome.done,
        failed=[Failure(alarm_id=a, message=m) for a, m in outcome.failed],
    )


@router.post("/refresh", responses={502: {"model": ErrorResponse}})
async def training_refresh(db: DbSession, label_studio: LabelStudioApi) -> RefreshOut:
    """Read the boxes people have submitted in Label Studio."""
    return RefreshOut(changed=await refresh(db, label_studio))
