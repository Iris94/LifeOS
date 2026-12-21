from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.errors import raise_service_error
from app.core.database import get_db
from app.models.schemas import (
    ScheduleEventCreate,
    ScheduleEventOut,
    ScheduleEventUpdate,
    ScheduleNoteCreate,
    ScheduleNoteOut,
)
from app.services.schedule.errors import ScheduleNotFoundError, ScheduleValidationError
from app.services.schedule.schedule import (
    create_event,
    create_note,
    delete_event,
    delete_note,
    get_event,
    list_events,
    list_notes,
    set_note_done,
    update_event,
)

router = APIRouter(prefix="/schedule", tags=["schedule"])


def _raise_service_error(exc: Exception) -> None:
    raise_service_error(
        exc,
        not_found_error=ScheduleNotFoundError,
        validation_error=ScheduleValidationError,
    )


def _queue_ondemand(background_tasks: BackgroundTasks, event: object) -> None:
    """Other domains an event touches analyse it now (background), on
    every write path — create, update and delete alike. Amount-carrying
    and occasion events always reach finances."""
    targets = {
        getattr(event, "domain", None),
        *(getattr(event, "extra_domains", None) or []),
    }
    if getattr(event, "amount_bam", None) is not None or getattr(event, "kind", None) in (
        "birthday",
        "deadline",
    ):
        targets.add("finances")
    targets.discard(None)
    targets.discard("schedule")
    if not targets:
        return
    from app.services.jobs import run_ondemand_background

    for domain in sorted(targets):
        background_tasks.add_task(run_ondemand_background, domain)


@router.get("/events", response_model=list[ScheduleEventOut])
async def get_events(session: AsyncSession = Depends(get_db)) -> list:
    return await list_events(session)


@router.post("/events", response_model=ScheduleEventOut, status_code=201)
async def post_event(
    payload: ScheduleEventCreate,
    background_tasks: BackgroundTasks,
    session: AsyncSession = Depends(get_db),
) -> object:
    event = await create_event(session, payload)
    _queue_ondemand(background_tasks, event)
    from app.services.agent_engine import find_domain_agent
    from app.services.clarifications import maybe_clarification

    agent = await find_domain_agent(session, "schedule")
    event.clarification = await maybe_clarification(
        session,
        agent,
        domain="schedule",
        title="Calendar event",
        context={"kind": "event", "event_date": str(payload.event_date)},
        user_text=f"{payload.title}\n{payload.notes}",
    )
    return event


@router.patch("/events/{event_id}", response_model=ScheduleEventOut)
async def patch_event(
    event_id: UUID,
    payload: ScheduleEventUpdate,
    background_tasks: BackgroundTasks,
    session: AsyncSession = Depends(get_db),
) -> object:
    try:
        event = await update_event(session, event_id, payload)
    except ScheduleNotFoundError as exc:
        _raise_service_error(exc)
        raise  # pragma: no cover
    _queue_ondemand(background_tasks, event)
    return event


@router.delete("/events/{event_id}", status_code=204)
async def remove_event(
    event_id: UUID, background_tasks: BackgroundTasks, session: AsyncSession = Depends(get_db)
) -> Response:
    try:
        event = await get_event(session, event_id)
        await delete_event(session, event_id)
    except ScheduleNotFoundError as exc:
        _raise_service_error(exc)
        raise  # pragma: no cover
    _queue_ondemand(background_tasks, event)
    return Response(status_code=204)


@router.get("/notes", response_model=list[ScheduleNoteOut])
async def get_notes(session: AsyncSession = Depends(get_db)) -> list:
    return await list_notes(session)


@router.post("/notes", response_model=ScheduleNoteOut, status_code=201)
async def post_note(
    payload: ScheduleNoteCreate, session: AsyncSession = Depends(get_db)
) -> object:
    return await create_note(session, payload)


@router.patch("/notes/{note_id}/done", response_model=ScheduleNoteOut)
async def patch_note_done(
    note_id: UUID, session: AsyncSession = Depends(get_db)
) -> object:
    try:
        return await set_note_done(session, note_id, True)
    except ScheduleNotFoundError as exc:
        _raise_service_error(exc)
        raise  # pragma: no cover


@router.delete("/notes/{note_id}", status_code=204)
async def remove_note(
    note_id: UUID, session: AsyncSession = Depends(get_db)
) -> Response:
    try:
        await delete_note(session, note_id)
    except ScheduleNotFoundError as exc:
        _raise_service_error(exc)
    return Response(status_code=204)
