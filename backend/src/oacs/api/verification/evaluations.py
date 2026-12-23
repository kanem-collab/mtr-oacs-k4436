"""Held-out test results: POST /model-evaluations and GET /model-performance/held-out."""

import uuid
from http import HTTPStatus

from fastapi import APIRouter

from oacs.api.deps import Caller, DbSession, require_permission
from oacs.core.errors import ErrorResponse
from oacs.models.verification import ModelEvaluation
from oacs.schemas.verification.evaluation import (
    EvaluationCreate,
    EvaluationCreated,
    EvaluationResult,
    HeldOut,
    ModelVersion,
)
from oacs.services.audit.record import Actor
from oacs.services.auth.permissions import Permission
from oacs.services.verification.evaluations import (
    add_evaluation,
    get_evaluation,
    list_evaluations,
)

router = APIRouter()


@router.post(
    "/model-evaluations",
    status_code=HTTPStatus.CREATED,
    dependencies=[require_permission(Permission.ML_RUN)],
)
async def create_evaluation(
    body: EvaluationCreate, db: DbSession, caller: Caller
) -> EvaluationCreated:
    """Save how a model version did on the held-out test set.

    For the ML service, with a connected system's key. Scores are fractions from 0 to 1.
    """
    evaluation = await add_evaluation(db, Actor.of(caller), body.model_dump())
    return EvaluationCreated(id=evaluation.id)


def _result(evaluation: ModelEvaluation) -> EvaluationResult:
    return EvaluationResult.model_validate(
        {name: getattr(evaluation, name) for name in EvaluationResult.model_fields}
    )


@router.get(
    "/model-performance/held-out",
    dependencies=[require_permission(Permission.DASHBOARD_VIEW)],
    responses={404: {"model": ErrorResponse}},
)
async def held_out(db: DbSession, id: uuid.UUID | None = None) -> HeldOut:
    """The saved test results: every version, and one in full."""
    found = await list_evaluations(db)
    shown = await get_evaluation(db, id) if id else next(iter(found), None)
    return HeldOut(
        versions=[ModelVersion.model_validate(e) for e in found],
        result=_result(shown) if shown else None,
    )
