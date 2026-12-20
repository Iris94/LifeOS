from uuid import UUID

from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.errors import raise_service_error
from app.core.database import get_db
from app.models.schemas import GoalCreate, GoalOut, GoalStatusUpdate, GoalUpdate
from app.services.goals.errors import GoalNotFoundError, GoalValidationError
from app.services.goals.goals import (
    attach_saved_this_month,
    create_goal,
    delete_goal,
    list_goals,
    set_status,
    update_goal,
)

router = APIRouter(prefix="/goals", tags=["goals"])


def _raise_service_error(exc: Exception) -> None:
    raise_service_error(
        exc, not_found_error=GoalNotFoundError, validation_error=GoalValidationError
    )


@router.get("", response_model=list[GoalOut])
async def get_goals(session: AsyncSession = Depends(get_db)) -> list:
    goals = await list_goals(session)
    await attach_saved_this_month(session, goals)
    return goals


@router.post("", response_model=GoalOut, status_code=201)
async def post_goal(payload: GoalCreate, session: AsyncSession = Depends(get_db)) -> object:
    return await create_goal(session, payload)


@router.patch("/{goal_id}", response_model=GoalOut)
async def patch_goal(
    goal_id: UUID, payload: GoalUpdate, session: AsyncSession = Depends(get_db)
) -> object:
    try:
        return await update_goal(session, goal_id, payload)
    except GoalNotFoundError as exc:
        _raise_service_error(exc)
        raise  # pragma: no cover


@router.patch("/{goal_id}/status", response_model=GoalOut)
async def patch_goal_status(
    goal_id: UUID, payload: GoalStatusUpdate, session: AsyncSession = Depends(get_db)
) -> object:
    try:
        return await set_status(
            session, goal_id, status=payload.status, target_date=payload.target_date
        )
    except (GoalNotFoundError, GoalValidationError) as exc:
        _raise_service_error(exc)
        raise  # pragma: no cover


@router.delete("/{goal_id}", status_code=204)
async def remove_goal(goal_id: UUID, session: AsyncSession = Depends(get_db)) -> Response:
    try:
        await delete_goal(session, goal_id)
    except GoalNotFoundError as exc:
        _raise_service_error(exc)
    return Response(status_code=204)
