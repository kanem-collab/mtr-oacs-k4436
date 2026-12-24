"""Held-out test results, one per test of a model version. They are only ever added."""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from oacs.core.errors import AppError
from oacs.models.verification import ModelEvaluation
from oacs.services.audit.record import Actor, record_change


async def add_evaluation(
    session: AsyncSession, actor: Actor, values: dict[str, Any]
) -> ModelEvaluation:
    evaluation = ModelEvaluation(**values)
    session.add(evaluation)
    await session.flush()
    await record_change(
        session,
        actor,
        "model.evaluated",
        entity=("model_evaluation", evaluation.id),
        after={"model": f"{evaluation.model_name} {evaluation.model_version}"},
    )
    return evaluation


async def list_evaluations(session: AsyncSession) -> list[ModelEvaluation]:
    """Newest first."""
    query = select(ModelEvaluation).order_by(ModelEvaluation.created_at.desc())
    return list(await session.scalars(query))


async def get_evaluation(session: AsyncSession, evaluation_id: uuid.UUID) -> ModelEvaluation:
    evaluation = await session.get(ModelEvaluation, evaluation_id)
    if evaluation is None:
        raise AppError("No such test result", code="evaluation_not_found", status_code=404)
    return evaluation
