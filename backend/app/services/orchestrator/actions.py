"""Pending chat actions: classification, storage, apply/undo.

A delegated turn returns structured action *intents* (a goal to create,
calendar actions). What happens next is a deterministic Python policy,
not the model's say-so:

- explicit imperative (model flag off) -> apply now;
- inferred but low-risk (a birthday mentioned in passing, a note, a
  goal without money) -> apply now as ``applied_auto`` so the chat card
  can offer Undo;
- inferred and risky (money amounts, updates, deletes) -> store as
  ``pending``; the stored payload is applied verbatim on Confirm,
  with no second LLM call.

Applying always goes through the same domain services the pages use
(``create_goal``, ``apply_actions_detailed``), so manual and agent
paths cannot diverge.
"""

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.chat_pending_action import ChatPendingAction
from app.models.schemas import CarEntryCreate, GoalCreate, VehicleUpdate
from app.services.car.errors import CarNotFoundError
from app.services.car.vehicles import create_entry, delete_entry, update_vehicle
from app.services.goals.goals import create_goal, delete_goal
from app.services.schedule.schedule import (
    apply_actions_detailed,
    delete_event,
    delete_note,
)

ACTION_LABELS = {
    "create_event": "Create event",
    "update_event": "Update event",
    "delete_event": "Delete event",
    "create_note": "Add note",
    "complete_note": "Complete note",
    "delete_note": "Delete note",
    "create_goal": "Create goal",
    "update_vehicle": "Update vehicle",
    "create_mileage_entry": "Add mileage reading",
}

_SCHEDULE_KINDS = {
    "create_event",
    "update_event",
    "delete_event",
    "create_note",
    "complete_note",
    "delete_note",
}

_HIGH_RISK_KINDS = {
    "update_event",
    "delete_event",
    "complete_note",
    "delete_note",
    "update_vehicle",
}


class PendingActionNotFoundError(LookupError):
    pass


class PendingActionStateError(ValueError):
    pass


def item_title(item: dict) -> str:
    if item.get("title"):
        return str(item["title"])
    payload = item.get("payload") or {}
    if item.get("kind") == "create_goal":
        return str(payload.get("title") or "Goal")
    event = payload.get("event") or {}
    note = payload.get("note") or {}
    return str(event.get("title") or note.get("text") or ACTION_LABELS.get(item.get("kind", ""), "Action"))


def action_title(items: list[dict]) -> str:
    if not items:
        return "Action"
    first = items[0]
    label = ACTION_LABELS.get(first.get("kind", ""), "Action")
    title = item_title(first)
    text = f"{label}: {title}" if title else label
    if len(items) > 1:
        text += f" (+{len(items) - 1} more)"
    return text[:300]


def item_is_high_risk(item: dict) -> bool:
    kind = item.get("kind", "")
    if kind in _HIGH_RISK_KINDS:
        return True
    payload = item.get("payload") or {}
    if kind == "create_goal":
        return payload.get("target_amount_bam") is not None
    if kind == "create_event":
        event = payload.get("event") or {}
        return event.get("amount_bam") is not None
    return False


def decide(items: list[dict], model_requires_confirmation: bool) -> str:
    """``confirm`` when an inferred action touches money or destroys/
    changes existing data; otherwise ``apply`` (imperatives always
    apply, low-risk inferences apply as auto with undo)."""
    if not items:
        return "apply"
    if model_requires_confirmation and any(item_is_high_risk(i) for i in items):
        return "confirm"
    return "apply"


async def apply_items(session: AsyncSession, items: list[dict]) -> tuple[int, list[str]]:
    """Apply normalized items through the domain services. Returns the
    applied count and the ids of created resources (in item order, for
    items that create one)."""
    applied = 0
    ids: list[str] = []
    for item in items:
        kind = item.get("kind", "")
        payload = item.get("payload") or {}
        if kind == "create_goal":
            goal = await create_goal(session, GoalCreate.model_validate(payload))
            ids.append(str(goal.id))
            applied += 1
        elif kind == "update_vehicle":
            vehicle = await update_vehicle(
                session,
                UUID(str(payload["vehicle_id"])),
                VehicleUpdate.model_validate(payload.get("fields") or {}),
            )
            ids.append(str(vehicle.id))
            applied += 1
        elif kind == "create_mileage_entry":
            entry = await create_entry(
                session,
                UUID(str(payload["vehicle_id"])),
                CarEntryCreate.model_validate(
                    {
                        "kind": "mileage",
                        "mileage_km": payload.get("mileage_km"),
                        "occurred_on": payload.get("occurred_on"),
                        "text": payload.get("text") or "",
                    }
                ),
            )
            ids.append(str(entry.id))
            applied += 1
        elif kind in _SCHEDULE_KINDS:
            count, created_ids = await apply_actions_detailed(session, [payload])
            applied += count
            ids.extend(created_ids)
        else:
            raise PendingActionStateError(f"Unknown chat action kind '{kind}'")
    return applied, ids


async def create_pending(
    session: AsyncSession,
    *,
    conversation_id: UUID | None,
    agent_slug: str,
    domain: str | None,
    title: str,
    payload: dict,
    run_id: UUID | None = None,
    rationale: str = "",
    status: str = "pending",
    applied_resource_ids: list[str] | None = None,
) -> ChatPendingAction:
    row = ChatPendingAction(
        conversation_id=conversation_id,
        agent_slug=agent_slug,
        domain=domain,
        kind="chat_action",
        title=title[:300],
        rationale=rationale,
        payload=payload,
        status=status,
        run_id=run_id,
        applied_resource_ids=applied_resource_ids or [],
        decided_at=datetime.now(timezone.utc) if status != "pending" else None,
    )
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return row


async def list_actions(
    session: AsyncSession, conversation_id: UUID | None = None
) -> list[ChatPendingAction]:
    stmt = select(ChatPendingAction)
    if conversation_id is not None:
        stmt = stmt.where(ChatPendingAction.conversation_id == conversation_id)
    rows = list(
        (await session.execute(stmt.order_by(ChatPendingAction.created_at.asc())))
        .scalars()
        .all()
    )
    return rows


async def _get_pending(session: AsyncSession, action_id: UUID) -> ChatPendingAction:
    row = await session.get(ChatPendingAction, action_id)
    if row is None:
        raise PendingActionNotFoundError("Chat action not found")
    return row


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def confirm_pending(session: AsyncSession, action_id: UUID) -> ChatPendingAction:
    row = await _get_pending(session, action_id)
    if row.status != "pending":
        raise PendingActionStateError(f"Action is {row.status}, not pending")
    items = (row.payload or {}).get("items") or []
    _applied, ids = await apply_items(session, items)
    row.status = "applied"
    row.applied_resource_ids = ids
    row.decided_at = _now()
    row.updated_at = _now()
    await session.commit()
    await session.refresh(row)
    return row


async def dismiss_pending(session: AsyncSession, action_id: UUID) -> ChatPendingAction:
    row = await _get_pending(session, action_id)
    if row.status != "pending":
        raise PendingActionStateError(f"Action is {row.status}, not pending")
    row.status = "dismissed"
    row.decided_at = _now()
    row.updated_at = _now()
    await session.commit()
    await session.refresh(row)
    return row


async def undo_pending(session: AsyncSession, action_id: UUID) -> ChatPendingAction:
    """Undo a low-risk auto-applied action by deleting what it created."""
    row = await _get_pending(session, action_id)
    if row.status != "applied_auto":
        raise PendingActionStateError(f"Action is {row.status}; only auto-applied actions can be undone")
    items = (row.payload or {}).get("items") or []
    ids = list(row.applied_resource_ids or [])
    from app.services.schedule.errors import ScheduleNotFoundError

    id_iter = iter(ids)
    for item in items:
        kind = item.get("kind", "")
        if kind == "create_event":
            try:
                event_id = next(id_iter)
            except StopIteration:
                break
            try:
                await delete_event(session, UUID(event_id))
            except ScheduleNotFoundError:
                pass
        elif kind == "create_note":
            try:
                note_id = next(id_iter)
            except StopIteration:
                break
            try:
                await delete_note(session, UUID(note_id))
            except ScheduleNotFoundError:
                pass
        elif kind == "create_mileage_entry":
            try:
                entry_id = next(id_iter)
            except StopIteration:
                break
            try:
                await delete_entry(session, UUID(entry_id))
            except CarNotFoundError:
                pass
        elif kind == "create_goal":
            try:
                goal_id = next(id_iter)
            except StopIteration:
                break
            await delete_goal(session, UUID(goal_id))
    row.status = "undone"
    row.decided_at = _now()
    row.updated_at = _now()
    await session.commit()
    await session.refresh(row)
    return row
