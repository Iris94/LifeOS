from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.errors import raise_service_error as _raise_domain_error
from app.core.database import get_db
from app.models.schemas import (
    ExerciseSearchResponse,
    FoodEntryCreate,
    FoodEntryResponse,
    FoodEntryUpdate,
    LogCreate,
    LogResponse,
    LogUpdate,
    PaginatedFoodEntries,
    PaginatedWorkoutLogs,
    ProgressResponse,
    TemplateCreate,
    TemplateResponse,
    TemplateUpdate,
)
from app.services.body import food as food_service
from app.services.clarifications import maybe_clarification
from app.services.body import workouts as workouts_service
from app.services.body.errors import BodyNotFoundError, BodyValidationError
from app.services.body.exercises import search_exercises
from app.services.body.progress import METRICS, get_progress

router = APIRouter(prefix="/body", tags=["body"])

ENVIRONMENTS = {"home", "calisthenics", "gym"}


def _raise_service_error(exc: Exception) -> None:
    _raise_domain_error(
        exc, not_found_error=BodyNotFoundError, validation_error=BodyValidationError
    )


@router.get("/exercises", response_model=ExerciseSearchResponse)
async def list_exercises(
    environment: str | None = None,
    q: str | None = None,
    muscle: str | None = None,
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
) -> dict:
    if environment is not None and environment not in ENVIRONMENTS:
        raise HTTPException(status_code=422, detail="Unknown environment")
    return search_exercises(
        environment=environment, query=q, muscle=muscle, limit=limit, offset=offset
    )


@router.get("/workouts", response_model=list[TemplateResponse])
async def list_workouts(
    session: AsyncSession = Depends(get_db),
) -> list:
    return await workouts_service.list_templates(session)


@router.post("/workouts", response_model=TemplateResponse, status_code=201)
async def create_workout(
    payload: TemplateCreate, session: AsyncSession = Depends(get_db)
) -> object:
    try:
        return await workouts_service.create_template(session, payload)
    except (BodyNotFoundError, BodyValidationError) as exc:
        _raise_service_error(exc)


@router.put("/workouts/{template_id}", response_model=TemplateResponse)
async def update_workout(
    template_id: UUID, payload: TemplateUpdate, session: AsyncSession = Depends(get_db)
) -> object:
    try:
        return await workouts_service.update_template(session, template_id, payload)
    except (BodyNotFoundError, BodyValidationError) as exc:
        _raise_service_error(exc)


@router.delete("/workouts/{template_id}", status_code=204)
async def delete_workout(
    template_id: UUID, session: AsyncSession = Depends(get_db)
) -> Response:
    try:
        await workouts_service.delete_template(session, template_id)
    except (BodyNotFoundError, BodyValidationError) as exc:
        _raise_service_error(exc)
    return Response(status_code=204)


@router.get("/workout-logs", response_model=PaginatedWorkoutLogs)
async def list_workout_logs(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_db),
) -> dict:
    items, total = await workouts_service.list_logs(session, limit, offset)
    return {"items": items, "total": total}


@router.post("/workouts/{template_id}/logs", response_model=LogResponse, status_code=201)
async def create_workout_log(
    template_id: UUID, payload: LogCreate, session: AsyncSession = Depends(get_db)
) -> object:
    try:
        return await workouts_service.log_workout(session, template_id, payload)
    except (BodyNotFoundError, BodyValidationError) as exc:
        _raise_service_error(exc)


@router.put("/workout-logs/{log_id}", response_model=LogResponse)
async def update_workout_log(
    log_id: UUID, payload: LogUpdate, session: AsyncSession = Depends(get_db)
) -> object:
    try:
        return await workouts_service.update_log(session, log_id, payload)
    except (BodyNotFoundError, BodyValidationError) as exc:
        _raise_service_error(exc)


@router.delete("/workout-logs/{log_id}", status_code=204)
async def delete_workout_log(
    log_id: UUID, session: AsyncSession = Depends(get_db)
) -> Response:
    try:
        await workouts_service.delete_log(session, log_id)
    except (BodyNotFoundError, BodyValidationError) as exc:
        _raise_service_error(exc)
    return Response(status_code=204)


@router.get("/progress", response_model=ProgressResponse)
async def progress(
    metric: str = "workouts",
    weeks: int = Query(default=12, ge=1, le=52),
    exercise_id: str | None = None,
    session: AsyncSession = Depends(get_db),
) -> dict:
    if metric not in METRICS:
        raise HTTPException(status_code=422, detail="Unknown progress metric")
    try:
        return await get_progress(session, metric, weeks, exercise_id)
    except (BodyNotFoundError, BodyValidationError) as exc:
        _raise_service_error(exc)


@router.get("/food", response_model=PaginatedFoodEntries)
async def list_food(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_db),
) -> dict:
    items, total = await food_service.list_food_entries(session, limit, offset)
    return {"items": items, "total": total}


@router.get("/food/{entry_id}", response_model=FoodEntryResponse)
async def get_food(
    entry_id: UUID, session: AsyncSession = Depends(get_db)
) -> object:
    try:
        entry = await food_service.get_entry(session, entry_id)
        return await food_service.refresh_stale(session, entry)
    except (BodyNotFoundError, BodyValidationError) as exc:
        _raise_service_error(exc)


@router.post("/food", response_model=FoodEntryResponse, status_code=201)
async def create_food(
    background_tasks: BackgroundTasks,
    payload: FoodEntryCreate,
    session: AsyncSession = Depends(get_db),
) -> object:
    try:
        entry = await food_service.add_food_entry(
            session, payload, background_tasks=background_tasks
        )
        agent = await food_service.find_body_agent(session)
        entry.clarification = await maybe_clarification(
            session,
            agent,
            domain="body",
            title="Food entry",
            context={
                "kind": "food",
                "eaten_from": str(payload.eaten_from),
                "eaten_to": str(payload.eaten_to),
            },
            user_text=payload.raw_text,
        )
        return entry
    except (BodyNotFoundError, BodyValidationError) as exc:
        _raise_service_error(exc)


@router.patch("/food/{entry_id}", response_model=FoodEntryResponse)
async def patch_food(
    background_tasks: BackgroundTasks,
    entry_id: UUID,
    payload: FoodEntryUpdate,
    session: AsyncSession = Depends(get_db),
) -> object:
    try:
        return await food_service.update_food_entry(
            session, entry_id, payload, background_tasks=background_tasks
        )
    except (BodyNotFoundError, BodyValidationError) as exc:
        _raise_service_error(exc)


@router.post("/food/{entry_id}/analyze", response_model=FoodEntryResponse)
async def analyze_food(
    background_tasks: BackgroundTasks,
    entry_id: UUID,
    session: AsyncSession = Depends(get_db),
) -> object:
    try:
        entry = await food_service.get_entry(session, entry_id)
        entry = await food_service.refresh_stale(session, entry)
        agent = await food_service.find_body_agent(session)
        if agent is None:
            raise HTTPException(
                status_code=409, detail="No active body agent with a provider"
            )
        if entry.analysis_status == "pending":
            raise HTTPException(status_code=409, detail="Analysis already running")
        return await food_service.schedule_analysis(background_tasks, session, entry)
    except (BodyNotFoundError, BodyValidationError) as exc:
        _raise_service_error(exc)


@router.delete("/food/{entry_id}", status_code=204)
async def delete_food(
    entry_id: UUID, session: AsyncSession = Depends(get_db)
) -> Response:
    try:
        await food_service.delete_food_entry(session, entry_id)
    except (BodyNotFoundError, BodyValidationError) as exc:
        _raise_service_error(exc)
    return Response(status_code=204)
