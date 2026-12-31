from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.schemas import (
    LogCreate,
    LogUpdate,
    TemplateCreate,
    TemplateUpdate,
    WorkoutLogInput,
)
from app.models.workout_log import WorkoutLog
from app.models.workout_template import WorkoutTemplate
from app.services.body.errors import BodyNotFoundError, BodyValidationError
from app.services.body.exercises import get_exercise


def normalize_template_payload(
    payload: dict, default_environment: str = "gym"
) -> dict:
    """Collapse a model-emitted template payload into the planned shape
    ``TemplateCreate`` expects. Models routinely copy the *log* shape
    (per-set entries, sometimes no environment/mode) into templates;
    without this the whole extract turn fails validation and falls
    back to a summary that claims a save which never happened.
    Per-set variance collapses to the first set's numbers (the planned
    shape carries one reps/duration per exercise); the user can refine
    via proposal Modify. The exercise ``name`` is dropped — the server
    writes it from the catalogue at apply time."""
    if not isinstance(payload, dict):
        return payload
    normalized = dict(payload)
    if not normalized.get("environment"):
        normalized["environment"] = default_environment
    exercises: list[dict] = []
    for entry in normalized.get("exercises") or []:
        if not isinstance(entry, dict):
            continue
        exercise = {k: v for k, v in entry.items() if k != "name"}
        sets = exercise.get("sets")
        if isinstance(sets, list):
            entries = [s for s in sets if isinstance(s, dict)]
            reps_values = [s["reps"] for s in entries if s.get("reps") is not None]
            duration_values = [
                s["duration_sec"] for s in entries if s.get("duration_sec") is not None
            ]
            weight_values = [
                s["weight_kg"] for s in entries if s.get("weight_kg") is not None
            ]
            exercise["sets"] = len(entries) or None
            if duration_values and not reps_values:
                exercise["mode"] = "time"
                exercise["duration_sec"] = duration_values[0]
                exercise["reps"] = None
            else:
                exercise["mode"] = "reps"
                exercise["reps"] = reps_values[0] if reps_values else None
                exercise["duration_sec"] = None
            if weight_values:
                exercise["weight_kg"] = weight_values[0]
        if not exercise.get("mode"):
            exercise["mode"] = (
                "time" if exercise.get("duration_sec") is not None else "reps"
            )
        exercises.append(exercise)
    normalized["exercises"] = exercises
    return normalized


def _planned_exercises(payload: TemplateCreate | TemplateUpdate) -> list[dict]:
    """Validates the planned exercises against the catalogue and normalizes
    them into the stored JSON shape (the server writes the exercise name,
    never trusts the client's)."""
    planned: list[dict] = []
    for exercise in payload.exercises:
        catalog_entry = get_exercise(exercise.exercise_id)
        if catalog_entry is None:
            raise BodyValidationError(f"Unknown exercise '{exercise.exercise_id}'")
        if payload.is_timed:
            planned.append(
                {
                    "exercise_id": exercise.exercise_id,
                    "name": catalog_entry["name"],
                    "mode": exercise.mode,
                    "sets": None,
                    "reps": None,
                    "duration_sec": None,
                    "weight_kg": None,
                }
            )
            continue
        if exercise.sets is None:
            raise BodyValidationError(
                f"Exercise '{exercise.exercise_id}' needs a set count"
            )
        if exercise.mode == "reps":
            if exercise.reps is None:
                raise BodyValidationError(
                    f"Exercise '{exercise.exercise_id}' needs repetitions"
                )
            reps, duration_sec = exercise.reps, None
        else:
            if exercise.duration_sec is None:
                raise BodyValidationError(
                    f"Exercise '{exercise.exercise_id}' needs a duration in seconds"
                )
            reps, duration_sec = None, exercise.duration_sec
        planned.append(
            {
                "exercise_id": exercise.exercise_id,
                "name": catalog_entry["name"],
                "mode": exercise.mode,
                "sets": exercise.sets,
                "reps": reps,
                "duration_sec": duration_sec,
                "weight_kg": exercise.weight_kg,
            }
        )
    return planned


async def _get_template_or_none(
    session: AsyncSession, template_id
) -> WorkoutTemplate | None:
    result = await session.execute(
        select(WorkoutTemplate).where(WorkoutTemplate.id == template_id)
    )
    return result.scalars().first()


async def get_template(session: AsyncSession, template_id) -> WorkoutTemplate:
    template = await _get_template_or_none(session, template_id)
    if template is None:
        raise BodyNotFoundError("Workout template not found")
    return template


async def create_template(
    session: AsyncSession, payload: TemplateCreate, actor: str = "user"
) -> WorkoutTemplate:
    template = WorkoutTemplate(
        name=payload.name,
        environment=payload.environment,
        color_key=payload.color_key,
        icon_key=payload.icon_key,
        is_timed=payload.is_timed,
        duration_sec=payload.duration_sec if payload.is_timed else None,
        exercises=_planned_exercises(payload),
        created_by=actor,
    )
    session.add(template)
    await session.commit()
    await session.refresh(template)
    return template


async def update_template(
    session: AsyncSession, template_id, payload: TemplateUpdate, actor: str = "user"
) -> WorkoutTemplate:
    template = await get_template(session, template_id)
    template.name = payload.name
    template.environment = payload.environment
    template.color_key = payload.color_key
    template.icon_key = payload.icon_key
    template.is_timed = payload.is_timed
    template.duration_sec = payload.duration_sec if payload.is_timed else None
    template.exercises = _planned_exercises(payload)
    await session.commit()
    await session.refresh(template)
    return template


async def delete_template(session: AsyncSession, template_id) -> None:
    template = await get_template(session, template_id)
    # The logs keep their own copy; only the link to the template goes away
    # (the FK does this in the database, this keeps in-memory sessions honest).
    logs = await session.execute(
        select(WorkoutLog).where(WorkoutLog.template_id == template_id)
    )
    for log in logs.scalars().all():
        log.template_id = None
    await session.delete(template)
    await session.commit()


async def list_templates(session: AsyncSession) -> list[WorkoutTemplate]:
    """Templates newest first, each with last_performed_on attached. Two
    queries total (templates + one grouped query), never one per card."""
    result = await session.execute(
        select(WorkoutTemplate).order_by(WorkoutTemplate.created_at.desc())
    )
    templates = list(result.scalars().all())

    last_dates = await session.execute(
        select(WorkoutLog.template_id, func.max(WorkoutLog.performed_on)).group_by(
            WorkoutLog.template_id
        )
    )
    last_performed = {template_id: day for template_id, day in last_dates.all()}
    for template in templates:
        template.last_performed_on = last_performed.get(template.id)
    return templates


def _normalized_log_exercises(
    planned: list[dict], payload: WorkoutLogInput
) -> list[dict]:
    """The logged exercises must be the template's (or the old log's), in the
    same order — only the per-set numbers may differ. Values are normalized
    by mode: reps sets carry no seconds, timed sets carry no reps."""
    if [entry.exercise_id for entry in payload.exercises] != [
        entry["exercise_id"] for entry in planned
    ]:
        raise BodyValidationError(
            "The logged exercises must match the workout's exercise list"
        )
    normalized: list[dict] = []
    for planned_entry, logged in zip(planned, payload.exercises, strict=True):
        sets = []
        for workout_set in logged.sets:
            if planned_entry["mode"] == "reps":
                sets.append(
                    {
                        "reps": workout_set.reps or 0,
                        "duration_sec": None,
                        "weight_kg": workout_set.weight_kg,
                    }
                )
            else:
                sets.append(
                    {
                        "reps": None,
                        "duration_sec": workout_set.duration_sec or 0,
                        "weight_kg": workout_set.weight_kg,
                    }
                )
        normalized.append(
            {
                "exercise_id": planned_entry["exercise_id"],
                "name": planned_entry["name"],
                "mode": planned_entry["mode"],
                "sets": sets,
            }
        )
    return normalized


def _check_duration(is_timed: bool, duration_sec: int | None) -> None:
    if is_timed and duration_sec is None:
        raise BodyValidationError("A timed workout needs its duration")


async def get_log(session: AsyncSession, log_id) -> WorkoutLog:
    result = await session.execute(
        select(WorkoutLog).where(WorkoutLog.id == log_id)
    )
    log = result.scalars().first()
    if log is None:
        raise BodyNotFoundError("Workout log not found")
    return log


async def log_workout(
    session: AsyncSession, template_id, payload: LogCreate, actor: str = "user"
) -> WorkoutLog:
    template = await get_template(session, template_id)
    _check_duration(template.is_timed, payload.duration_sec)
    log = WorkoutLog(
        template_id=template.id,
        workout_name=template.name,
        environment=template.environment,
        color_key=template.color_key,
        icon_key=template.icon_key,
        is_timed=template.is_timed,
        performed_on=payload.performed_on,
        duration_sec=payload.duration_sec,
        exercises=_normalized_log_exercises(template.exercises, payload),
        notes=payload.notes,
        created_by=actor,
    )
    session.add(log)
    await session.commit()
    await session.refresh(log)
    from app.services import inbox

    await inbox.emit(
        session,
        domain="body",
        origin_domain="body",
        source_table="workout_logs",
        source_id=str(log.id),
        kind="workout_log",
        payload={
            "workout_name": log.workout_name,
            "performed_on": str(log.performed_on),
            "notes": (log.notes or "")[:300],
        },
    )
    return log


async def update_log(
    session: AsyncSession, log_id, payload: LogUpdate, actor: str = "user"
) -> WorkoutLog:
    log = await get_log(session, log_id)
    _check_duration(log.is_timed, payload.duration_sec)
    log.performed_on = payload.performed_on
    log.duration_sec = payload.duration_sec
    log.exercises = _normalized_log_exercises(log.exercises, payload)
    log.notes = payload.notes
    await session.commit()
    await session.refresh(log)
    return log


async def delete_log(session: AsyncSession, log_id) -> None:
    log = await get_log(session, log_id)
    await session.delete(log)
    await session.commit()


async def list_logs(
    session: AsyncSession, limit: int = 20, offset: int = 0
) -> tuple[list[WorkoutLog], int]:
    """Newest performed first, one server page at a time."""
    total = await session.execute(select(func.count()).select_from(WorkoutLog))
    result = await session.execute(
        select(WorkoutLog)
        .order_by(WorkoutLog.performed_on.desc(), WorkoutLog.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(result.scalars().all()), total.scalar_one()
