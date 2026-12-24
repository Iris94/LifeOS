from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import Agent
from app.models.agent_report import AgentReport
from app.models.workout_log import WorkoutLog
from app.services.body.errors import BodyValidationError
from app.services.finances.dates import local_today

METRICS = ("workouts", "minutes", "reps", "best_set")
_UNITS = {
    "workouts": "workouts",
    "minutes": "minutes",
    "reps": "reps",
}


def _monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def _number(value: float) -> float | int:
    return int(value) if float(value).is_integer() else round(float(value), 2)


async def _focus(session: AsyncSession) -> dict | None:
    result = await session.execute(
        select(AgentReport)
        .where(
            AgentReport.domain == "body",
            AgentReport.payload.contains({"kind": "progress_focus"}),
        )
        .order_by(AgentReport.created_at.desc())
        .limit(1)
    )
    latest = result.scalars().first()
    if latest is None:
        return None
    agent_name = "Agent"
    agent_result = await session.execute(
        select(Agent).where(Agent.id == latest.agent_id)
    )
    agent = agent_result.scalars().first()
    if agent is not None:
        agent_name = agent.name
    return {"note": latest.summary, "agent": agent_name}


async def set_progress_focus(
    session: AsyncSession,
    agent: Agent,
    metric: str,
    exercise_id: str | None,
    note: str,
) -> AgentReport:
    """The function a body agent will later use to steer the chart: it picks
    the measure and writes one sentence. It can never send numbers — those
    always come from the logs. Nothing calls this yet."""
    if metric not in METRICS:
        raise BodyValidationError(f"Unknown progress metric '{metric}'")
    if metric == "best_set" and not exercise_id:
        raise BodyValidationError("The best_set metric needs an exercise")
    cleaned = note.strip()
    if not cleaned:
        raise BodyValidationError("The focus note must not be empty")

    report = AgentReport(
        agent_id=agent.id,
        run_id=None,
        domain="body",
        title="Progress focus",
        summary=cleaned,
        priority=2,
        payload={
            "kind": "progress_focus",
            "metric": metric,
            "exercise_id": exercise_id,
        },
    )
    session.add(report)
    await session.commit()
    await session.refresh(report)
    return report


async def get_progress(
    session: AsyncSession,
    metric: str,
    weeks: int = 12,
    exercise_id: str | None = None,
    today: date | None = None,
) -> dict:
    """Weekly series for the chart. Weeks start on Monday; empty weeks are
    0, except best_set, where they stay empty (null). The comparison pits
    the last 4 weeks against the previous 4."""
    if metric not in METRICS:
        raise BodyValidationError(f"Unknown progress metric '{metric}'")
    if metric == "best_set" and not exercise_id:
        raise BodyValidationError("The best_set metric needs an exercise")
    if weeks < 1:
        raise BodyValidationError("weeks must be at least 1")

    today = today or local_today()
    current_monday = _monday(today)
    first_monday = current_monday - timedelta(weeks=weeks - 1)
    week_starts = [first_monday + timedelta(weeks=index) for index in range(weeks)]
    week_index = {start: index for index, start in enumerate(week_starts)}

    result = await session.execute(
        select(WorkoutLog).where(WorkoutLog.performed_on >= first_monday)
    )
    logs = result.scalars().all()

    values: list[float | None] = [0 if metric != "best_set" else None] * weeks
    missing_duration = 0
    best_set_unit = "reps"

    for log in logs:
        index = week_index.get(_monday(log.performed_on))
        if index is None:
            continue
        if metric == "workouts":
            values[index] = (values[index] or 0) + 1
        elif metric == "minutes":
            if log.duration_sec is None:
                missing_duration += 1
            else:
                values[index] = (values[index] or 0) + log.duration_sec / 60
        elif metric == "reps":
            total = sum(
                workout_set.get("reps") or 0
                for exercise in log.exercises
                for workout_set in exercise.get("sets", [])
            )
            values[index] = (values[index] or 0) + total
        else:  # best_set
            for exercise in log.exercises:
                if exercise.get("exercise_id") != exercise_id:
                    continue
                mode = exercise.get("mode")
                key = "duration_sec" if mode == "time" else "reps"
                if mode == "time":
                    best_set_unit = "seconds"
                for workout_set in exercise.get("sets", []):
                    candidate = workout_set.get(key)
                    if candidate is None:
                        continue
                    if values[index] is None or candidate > values[index]:
                        values[index] = candidate

    def _window_total(window: list[float | None], *, best: bool) -> float:
        present = [value for value in window if value is not None]
        if best:
            return max(present) if present else 0
        return sum(present)

    current_window = values[-4:]
    previous_window = values[-8:-4] if weeks >= 8 else []
    current = _window_total(current_window, best=metric == "best_set")
    previous = _window_total(previous_window, best=metric == "best_set")
    change_pct = (
        None
        if previous == 0
        else round((current - previous) / previous * 100, 1)
    )

    return {
        "metric": metric,
        "unit": best_set_unit if metric == "best_set" else _UNITS[metric],
        "points": [
            {
                "week_start": start,
                "value": None if value is None else _number(value),
            }
            for start, value in zip(week_starts, values, strict=True)
        ],
        "comparison": {
            "current": _number(current),
            "previous": _number(previous),
            "change_pct": change_pct,
        },
        "missing_duration": missing_duration,
        "focus": await _focus(session),
    }
