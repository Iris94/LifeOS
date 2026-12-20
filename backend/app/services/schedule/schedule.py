"""Schedule domain service: calendar events and agent-managed notes.

Herald edits the calendar through ONE method — ``apply_actions`` — fed by
the chat extractor (and by nothing else human-facing: the user reads the
calendar, the agent maintains it). The REST endpoints below call the same
per-action helpers."""

from datetime import date, datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.schedule_event import ScheduleEvent
from app.models.schedule_note import ScheduleNote
from app.models.schemas import (
    ScheduleEventCreate,
    ScheduleEventUpdate,
    ScheduleNoteCreate,
)
from app.services.schedule.errors import ScheduleNotFoundError, ScheduleValidationError


async def get_event(session: AsyncSession, event_id: UUID) -> ScheduleEvent:
    event = await session.get(ScheduleEvent, event_id)
    if event is None:
        raise ScheduleNotFoundError("Event not found")
    return event


async def list_events(session: AsyncSession) -> list[ScheduleEvent]:
    result = await session.execute(
        select(ScheduleEvent).order_by(ScheduleEvent.event_date, ScheduleEvent.title)
    )
    return list(result.scalars().all())


async def create_event(session: AsyncSession, payload: ScheduleEventCreate) -> ScheduleEvent:
    """Idempotent on (title, event_date): the same fact from conversation
    twice must not duplicate the calendar."""
    existing = (
        await session.execute(
            select(ScheduleEvent).where(
                ScheduleEvent.title == payload.title,
                ScheduleEvent.event_date == payload.event_date,
            )
        )
    ).scalars().first()
    if existing is not None:
        return existing
    event = ScheduleEvent(**payload.model_dump())
    session.add(event)
    await session.commit()
    await session.refresh(event)
    return event


async def update_event(
    session: AsyncSession, event_id: UUID, payload: ScheduleEventUpdate
) -> ScheduleEvent:
    event = await get_event(session, event_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(event, field, value)
    event.updated_at = datetime.now(timezone.utc)
    await session.commit()
    await session.refresh(event)
    return event


async def delete_event(session: AsyncSession, event_id: UUID) -> None:
    event = await get_event(session, event_id)
    await session.delete(event)
    await session.commit()


async def get_note(session: AsyncSession, note_id: UUID) -> ScheduleNote:
    note = await session.get(ScheduleNote, note_id)
    if note is None:
        raise ScheduleNotFoundError("Note not found")
    return note


async def list_notes(session: AsyncSession) -> list[ScheduleNote]:
    result = await session.execute(
        select(ScheduleNote).order_by(ScheduleNote.done, ScheduleNote.on_date, ScheduleNote.created_at)
    )
    return list(result.scalars().all())


async def create_note(session: AsyncSession, payload: ScheduleNoteCreate) -> ScheduleNote:
    note = ScheduleNote(**payload.model_dump(), done=False)
    session.add(note)
    await session.commit()
    await session.refresh(note)
    return note


async def set_note_done(session: AsyncSession, note_id: UUID, done: bool) -> ScheduleNote:
    note = await get_note(session, note_id)
    note.done = done
    note.updated_at = datetime.now(timezone.utc)
    await session.commit()
    await session.refresh(note)
    return note


async def delete_note(session: AsyncSession, note_id: UUID) -> None:
    note = await get_note(session, note_id)
    await session.delete(note)
    await session.commit()


async def apply_actions(session: AsyncSession, actions: list[dict]) -> int:
    """The one edit path for conversation-driven changes. Each action is
    validated through the same schemas the API uses; returns how many
    actions were applied."""
    applied, _ids = await apply_actions_detailed(session, actions)
    return applied


async def apply_actions_detailed(
    session: AsyncSession, actions: list[dict]
) -> tuple[int, list[str]]:
    """Like apply_actions, plus the ids of created/updated resources (in
    action order, for actions that produce one) — the chat undo path
    needs to know exactly which rows an auto-applied action created."""
    applied = 0
    resource_ids: list[str] = []
    for raw in actions:
        action = raw.get("action")
        if action == "create_event":
            payload = ScheduleEventCreate.model_validate(raw.get("event") or {})
            event = await create_event(session, payload)
            resource_ids.append(str(event.id))
        elif action == "update_event":
            if raw.get("event_id") is None:
                raise ScheduleValidationError("update_event needs event_id")
            payload = ScheduleEventUpdate.model_validate(raw.get("event") or {})
            event = await update_event(session, UUID(str(raw["event_id"])), payload)
            resource_ids.append(str(event.id))
        elif action == "delete_event":
            if raw.get("event_id") is None:
                raise ScheduleValidationError("delete_event needs event_id")
            await delete_event(session, UUID(str(raw["event_id"])))
        elif action == "create_note":
            payload = ScheduleNoteCreate.model_validate(raw.get("note") or {})
            note = await create_note(session, payload)
            resource_ids.append(str(note.id))
        elif action == "complete_note":
            if raw.get("note_id") is None:
                raise ScheduleValidationError("complete_note needs note_id")
            await set_note_done(session, UUID(str(raw["note_id"])), True)
        elif action == "delete_note":
            if raw.get("note_id") is None:
                raise ScheduleValidationError("delete_note needs note_id")
            await delete_note(session, UUID(str(raw["note_id"])))
        else:
            raise ScheduleValidationError(f"Unknown schedule action '{action}'")
        applied += 1
    return applied, resource_ids
