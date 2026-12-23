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
    "create_transaction": "Add transaction",
    "create_food_entry": "Add food entry",
    "log_workout": "Log workout",
    "create_template": "Create workout template",
    "analyze_food_entries": "Analyse food",
    "update_transaction": "Edit transaction",
    "delete_transaction": "Delete transaction",
    "set_transaction_status": "Change transaction status",
    "update_template": "Edit workout template",
    "delete_template": "Delete workout template",
    "update_log": "Edit workout log",
    "delete_log": "Delete workout log",
    "update_food_entry": "Edit food entry",
    "delete_food_entry": "Delete food entry",
    "create_vehicle": "Add vehicle",
    "create_entry": "Add car entry",
    "delete_entry": "Delete car entry",
    "delete_vehicle": "Delete vehicle",
    "set_goal_status": "Change goal status",
    "delete_goal": "Delete goal",
    "create_project": "Create project",
    "update_project": "Edit project",
    "delete_project": "Delete project",
    "project_work_now": "Work on it now",
    "hunt_create": "Create hunt",
    "hunt_update": "Edit hunt",
    "hunt_delete": "Delete hunt",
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
    "update_transaction",
    "delete_transaction",
    "set_transaction_status",
    "update_template",
    "delete_template",
    "update_log",
    "delete_log",
    "update_food_entry",
    "delete_food_entry",
    "create_entry",
    "delete_entry",
    "delete_vehicle",
    "set_goal_status",
    "delete_goal",
    # An idea mentioned in passing is asked about first, and work costs tokens.
    "create_project",
    "update_project",
    "delete_project",
    "project_work_now",
    "hunt_create",
    "hunt_update",
    "hunt_delete",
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
    if kind == "create_transaction":
        # Money is high-risk when the model itself wants confirmation;
        # an explicit imperative (flag off) still applies via decide().
        return True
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
        elif kind == "create_transaction":
            from app.models.schemas import TransactionCreate
            from app.services.finances import transactions as _tx

            tx = TransactionCreate.model_validate(payload)
            row = await _tx.create_transaction(
                session,
                type_=tx.type,
                title=tx.title,
                amount=tx.amount,
                at=tx.at,
                notes=tx.notes,
                domain=tx.domain,
                extra_domains=list(tx.extra_domains),
                project_id=tx.project_id,
            )
            ids.append(str(row.id))
            applied += 1
        elif kind == "create_food_entry":
            from datetime import date as _date

            from app.models.schemas import FoodEntryCreate
            from app.services.body import food as _food

            eaten = payload.get("eaten_on") or _date.today().isoformat()
            entry = await _food.add_food_entry(
                session,
                FoodEntryCreate.model_validate(
                    {"eaten_from": eaten, "eaten_to": eaten, "raw_text": payload.get("text") or ""}
                ),
            )
            ids.append(str(entry.id))
            applied += 1
        elif kind == "log_workout":
            from app.models.schemas import LogCreate
            from app.services.body import workouts as _workouts

            exercises = payload.get("exercises") or []
            template_id = UUID(str(payload["template_id"]))
            if not exercises:
                # No sets stated in chat: fill the template's plan
                # (one log set per planned set) instead of inventing
                # performance the user did not report.
                template = await _workouts.get_template(session, template_id)
                for planned in template.exercises or []:
                    sets = [
                        {
                            "reps": planned.get("reps"),
                            "duration_sec": planned.get("duration_sec"),
                            "weight_kg": planned.get("weight_kg"),
                        }
                        for _ in range(max(1, int(planned.get("sets") or 1)))
                    ]
                    exercises.append(
                        {"exercise_id": planned.get("exercise_id"), "sets": sets}
                    )
            log = await _workouts.log_workout(
                session,
                template_id,
                LogCreate.model_validate(
                    {
                        "performed_on": payload.get("performed_on"),
                        "duration_sec": payload.get("duration_sec"),
                        "notes": payload.get("notes"),
                        "exercises": exercises,
                    }
                ),
            )
            ids.append(str(log.id))
            applied += 1
        elif kind == "create_template":
            from app.models.schemas import TemplateCreate
            from app.services.body import workouts as _workouts

            template = await _workouts.create_template(
                session, TemplateCreate.model_validate(payload)
            )
            ids.append(str(template.id))
            applied += 1
        elif kind == "analyze_food_entries":
            from datetime import date as _date

            from app.services.body import food as _food

            target = _date.fromisoformat(str(payload.get("date")))
            entries, _total = await _food.list_food_entries(session, limit=50)
            matched = [
                entry for entry in entries if entry.eaten_from <= target <= entry.eaten_to
            ]
            if len(matched) == 1:
                # Single entry: full pipeline minus the Neuro comment
                # (the chat reply already summarises the day once).
                await _food.analyze_entry_now(session, matched[0], with_comment=False)
                analyzed = matched
            elif matched:
                # One batched LLM call for the whole day (fixed prefix
                # amortised) instead of one call per entry.
                analyzed = await _food.analyze_entries_batch_now(session, matched)
            else:
                analyzed = []
            for entry in analyzed:
                ids.append(str(entry.id))
                applied += 1
        elif kind == "update_transaction":
            from app.models.schemas import TransactionPatch
            from app.services.finances import transactions as _tx

            patch = TransactionPatch.model_validate(payload.get("fields") or {})
            changes = {
                k: v
                for k, v in patch.model_dump(exclude_unset=True).items()
                if v is not None or k in ("category_id", "domain", "extra_domains", "project_id")
            }
            row = await _tx.update_transaction(
                session, UUID(str(payload["transaction_id"])), changes
            )
            ids.append(str(row.id))
            applied += 1
        elif kind == "delete_transaction":
            from app.services.finances import transactions as _tx

            await _tx.delete_transaction(session, UUID(str(payload["transaction_id"])))
            applied += 1
        elif kind == "set_transaction_status":
            from datetime import datetime as _dt

            from app.services.finances import transactions as _tx

            at = payload.get("at")
            row = await _tx.set_status(
                session,
                UUID(str(payload["transaction_id"])),
                str(payload.get("status")),
                at=_dt.fromisoformat(str(at)) if at else None,
            )
            ids.append(str(row.id))
            applied += 1
        elif kind == "update_template":
            from app.models.schemas import TemplateUpdate
            from app.services.body import workouts as _workouts

            template = await _workouts.update_template(
                session,
                UUID(str(payload["template_id"])),
                TemplateUpdate.model_validate(payload.get("fields") or {}),
            )
            ids.append(str(template.id))
            applied += 1
        elif kind == "delete_template":
            from app.services.body import workouts as _workouts

            await _workouts.delete_template(session, UUID(str(payload["template_id"])))
            applied += 1
        elif kind == "update_log":
            from app.models.schemas import LogUpdate
            from app.services.body import workouts as _workouts

            log_id = UUID(str(payload["log_id"]))
            existing = await _workouts.get_log(session, log_id)
            await _workouts.update_log(
                session,
                log_id,
                LogUpdate.model_validate(
                    {
                        "performed_on": payload.get("performed_on") or existing.performed_on,
                        "duration_sec": payload.get("duration_sec", existing.duration_sec),
                        "notes": payload.get("notes", existing.notes),
                        "exercises": payload.get("exercises") or existing.exercises,
                    }
                ),
            )
            ids.append(str(log_id))
            applied += 1
        elif kind == "delete_log":
            from app.services.body import workouts as _workouts

            await _workouts.delete_log(session, UUID(str(payload["log_id"])))
            applied += 1
        elif kind == "update_food_entry":
            from app.models.schemas import FoodEntryUpdate
            from app.services.body import food as _food

            entry = await _food.update_food_entry(
                session,
                UUID(str(payload["entry_id"])),
                FoodEntryUpdate.model_validate(payload.get("fields") or {}),
            )
            ids.append(str(entry.id))
            applied += 1
        elif kind == "delete_food_entry":
            from app.services.body import food as _food

            await _food.delete_food_entry(session, UUID(str(payload["entry_id"])))
            applied += 1
        elif kind == "create_vehicle":
            from datetime import date as _date

            from app.models.schemas import VehicleCreate
            from app.services.car.vehicles import create_vehicle as _create_vehicle

            vehicle = await _create_vehicle(
                session,
                VehicleCreate.model_validate(payload.get("vehicle") or {}),
                today=_date.today(),
            )
            ids.append(str(vehicle.id))
            applied += 1
        elif kind == "create_entry":
            from app.models.schemas import CarEntryCreate
            from app.services.car.vehicles import create_entry as _create_entry

            entry = await _create_entry(
                session,
                UUID(str(payload["vehicle_id"])),
                CarEntryCreate.model_validate(
                    {
                        "kind": payload.get("kind") or "note",
                        "mileage_km": payload.get("mileage_km"),
                        "occurred_on": payload.get("occurred_on"),
                        "text": payload.get("text") or "",
                    }
                ),
            )
            ids.append(str(entry.id))
            applied += 1
        elif kind == "delete_entry":
            from app.services.car.vehicles import delete_entry as _delete_entry

            await _delete_entry(session, UUID(str(payload["entry_id"])))
            applied += 1
        elif kind == "delete_vehicle":
            from app.services.car.vehicles import delete_vehicle as _delete_vehicle

            await _delete_vehicle(session, UUID(str(payload["vehicle_id"])))
            applied += 1
        elif kind == "set_goal_status":
            from app.services.goals.goals import set_status as _set_goal_status

            goal = await _set_goal_status(
                session,
                UUID(str(payload["goal_id"])),
                status=str(payload.get("status")),
                target_date=(
                    __import__("datetime").date.fromisoformat(str(payload["target_date"]))
                    if payload.get("target_date")
                    else None
                ),
            )
            ids.append(str(goal.id))
            applied += 1
        elif kind == "delete_goal":
            await delete_goal(session, UUID(str(payload["goal_id"])))
            applied += 1
        elif kind in ("create_project", "update_project", "delete_project"):
            from app.models.schemas import ProjectCreate, ProjectUpdate
            from app.services.projects import projects as _projects

            fields = payload.get("fields") or {}
            if kind == "create_project":
                project = await _projects.create_project(
                    session, ProjectCreate.model_validate(fields)
                )
                ids.append(str(project.id))
            elif kind == "update_project":
                project = await _projects.update_project(
                    session,
                    UUID(str(payload["project_id"])),
                    ProjectUpdate.model_validate(fields),
                )
                ids.append(str(project.id))
            else:
                await _projects.delete_project(session, UUID(str(payload["project_id"])))
            applied += 1
        elif kind in ("hunt_create", "hunt_update", "hunt_delete"):
            from app.models.schemas import HuntCreate, HuntUpdate
            from app.services.hunt import hunts as _hunts

            fields = payload.get("fields") or {}
            if kind == "hunt_create":
                hunt = await _hunts.create_hunt(session, HuntCreate.model_validate(fields))
                ids.append(str(hunt.id))
            elif kind == "hunt_update":
                hunt = await _hunts.update_hunt(
                    session,
                    UUID(str(payload["hunt_id"])),
                    HuntUpdate.model_validate(fields),
                )
                ids.append(str(hunt.id))
            else:
                await _hunts.delete_hunt(session, UUID(str(payload["hunt_id"])))
            applied += 1
        elif kind == "project_work_now":
            from app.services.projects import work as _work

            project = await _work.start_quick(
                session, UUID(str(payload["project_id"])), str(payload.get("request") or "")
            )
            ids.append(str(project.id))
            applied += 1
        else:
            raise PendingActionStateError(f"Unknown chat action kind '{kind}'")
    if any(
        item.get("kind") == "create_goal"
        and (item.get("payload") or {}).get("target_amount_bam") is not None
        for item in items
    ):
        # A money goal applied from chat gets this month's planned
        # savings row now — the same Python helpers the finance daily
        # job runs, instead of waiting for a scheduler that is off by
        # default locally. Idempotent via the goal marker.
        from app.services.finances.dates import local_today
        from app.services.finances.links import create_monthly_goal_savings
        from app.services.goals.goals import refresh_goal_estimates

        today = local_today()
        await refresh_goal_estimates(session, today)
        await create_monthly_goal_savings(session, today)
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
        elif kind in (
            "create_transaction",
            "create_food_entry",
            "log_workout",
            "create_template",
        ):
            try:
                resource_id = next(id_iter)
            except StopIteration:
                break
            _undo = {
                "create_transaction": ("finances.transactions", "delete_transaction"),
                "create_food_entry": ("body.food", "delete_food_entry"),
                "log_workout": ("body.workouts", "delete_log"),
                "create_template": ("body.workouts", "delete_template"),
            }[kind]
            _mod = __import__(f"app.services.{_undo[0]}", fromlist=["x"])
            try:
                await getattr(_mod, _undo[1])(session, UUID(resource_id))
            except Exception:
                pass
    row.status = "undone"
    row.decided_at = _now()
    row.updated_at = _now()
    await session.commit()
    await session.refresh(row)
    return row
