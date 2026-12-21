from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.errors import raise_service_error
from app.core.database import get_db
from app.models.schemas import GoalCreate, GoalOut, GoalStatusUpdate, GoalUpdate
from app.services.goals.errors import GoalNotFoundError, GoalValidationError
from app.services.goals.goals import (
    attach_saved_this_month,
    create_goal,
    delete_goal,
    get_goal,
    list_goals,
    set_status,
    update_goal,
)

router = APIRouter(prefix="/goals", tags=["goals"])


def _raise_service_error(exc: Exception) -> None:
    raise_service_error(
        exc, not_found_error=GoalNotFoundError, validation_error=GoalValidationError
    )


def _queue_ondemand(background_tasks: BackgroundTasks, goal: object) -> None:
    """Other domains a goal touches analyse it now (background), on every
    write path — create, update, status change and delete alike."""
    targets = {getattr(goal, "domain", None), *(getattr(goal, "extra_domains", None) or [])}
    if getattr(goal, "target_amount_bam", None) is not None:
        targets.add("finances")
    targets.discard(None)
    targets.discard("goals")
    if not targets:
        return
    from app.services.jobs import run_ondemand_background

    for domain in sorted(targets):
        background_tasks.add_task(run_ondemand_background, domain)


@router.get("", response_model=list[GoalOut])
async def get_goals(session: AsyncSession = Depends(get_db)) -> list:
    goals = await list_goals(session)
    await attach_saved_this_month(session, goals)
    return goals


@router.post("", response_model=GoalOut, status_code=201)
async def post_goal(
    payload: GoalCreate,
    background_tasks: BackgroundTasks,
    session: AsyncSession = Depends(get_db),
) -> object:
    goal = await create_goal(session, payload)
    _queue_ondemand(background_tasks, goal)
    from app.services.agent_engine import find_domain_agent
    from app.services.clarifications import maybe_clarification

    agent = await find_domain_agent(session, "goals")
    goal.clarification = await maybe_clarification(
        session,
        agent,
        domain="goals",
        title="Goal",
        context={"kind": "goal", "domain": payload.domain},
        user_text=f"{payload.title}\n{payload.text}",
    )
    return goal


@router.patch("/{goal_id}", response_model=GoalOut)
async def patch_goal(
    goal_id: UUID,
    payload: GoalUpdate,
    background_tasks: BackgroundTasks,
    session: AsyncSession = Depends(get_db),
) -> object:
    try:
        goal = await update_goal(session, goal_id, payload)
    except GoalNotFoundError as exc:
        _raise_service_error(exc)
        raise  # pragma: no cover
    _queue_ondemand(background_tasks, goal)
    return goal


@router.patch("/{goal_id}/status", response_model=GoalOut)
async def patch_goal_status(
    goal_id: UUID,
    payload: GoalStatusUpdate,
    background_tasks: BackgroundTasks,
    session: AsyncSession = Depends(get_db),
) -> object:
    try:
        goal = await set_status(
            session, goal_id, status=payload.status, target_date=payload.target_date
        )
    except (GoalNotFoundError, GoalValidationError) as exc:
        _raise_service_error(exc)
        raise  # pragma: no cover
    _queue_ondemand(background_tasks, goal)
    return goal


@router.delete("/{goal_id}", status_code=204)
async def remove_goal(
    goal_id: UUID, background_tasks: BackgroundTasks, session: AsyncSession = Depends(get_db)
) -> Response:
    try:
        goal = await get_goal(session, goal_id)
        await delete_goal(session, goal_id)
    except GoalNotFoundError as exc:
        _raise_service_error(exc)
        raise  # pragma: no cover
    _queue_ondemand(background_tasks, goal)
    return Response(status_code=204)
