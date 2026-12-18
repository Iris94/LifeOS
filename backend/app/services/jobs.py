"""Generic domain job runner: one registry, one execution path.

Scheduled runs (the in-app scheduler), CLI runs and API-triggered runs
all funnel through :func:`run_job`, so a manual test trigger exercises
exactly the code cron would. A job is claimed in ``job_runs`` before any
LLM call; the dedupe key makes a scheduled period run at most once
across laptops/processes sharing the database, while ``force`` reruns
are recorded as their own manual runs.
"""

import logging
import zlib
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.job_run import JobRun

logger = logging.getLogger(__name__)

SKIPPED_OUTCOMES = {"no_data", "no_agent", "not_due", "disabled"}


class JobNotFoundError(Exception):
    pass


@dataclass(frozen=True)
class JobDefinition:
    key: str
    domain: str
    cadence: str
    handler: str
    weekday: int | None = None  # Monday=0, for weekly jobs
    description: str = ""

    def as_dict(self) -> dict:
        return {
            "key": self.key,
            "domain": self.domain,
            "cadence": self.cadence,
            "weekday": self.weekday,
            "description": self.description,
        }


JOB_DEFINITIONS: tuple[JobDefinition, ...] = (
    JobDefinition(
        "body_daily", "body", "daily", "body_review",
        description="Daily body review over training and food entries",
    ),
    JobDefinition(
        "body_weekly", "body", "weekly", "body_review", weekday=4,
        description="Weekly body synthesis (runs on Fridays)",
    ),
    JobDefinition(
        "body_monthly", "body", "monthly", "body_review",
        description="Monthly body synthesis over the previous month (runs on the 1st)",
    ),
    JobDefinition(
        "body_proposal_review", "body", "proposal_review", "body_proposal_review",
        description="Trend-gated review that may create workout proposals",
    ),
    JobDefinition(
        "finance_daily", "finances", "daily", "finance_daily",
        description="Month turnover, open questions and sorting of new transactions",
    ),
    JobDefinition(
        "finance_weekly", "finances", "weekly", "finance_review", weekday=6,
        description="Weekly finance synthesis (runs on Sundays)",
    ),
    JobDefinition(
        "finance_monthly", "finances", "monthly", "finance_review",
        description="Monthly finance synthesis over the previous month (runs on the 1st)",
    ),
    JobDefinition(
        "finance_opinion", "finances", "opinion_review", "finance_opinion",
        description="Lightweight finance opinion every pseudo-random 5–10 days (off for now)",
    ),
    JobDefinition(
        "car_weekly", "car", "weekly", "car_review", weekday=4,
        description="Weekly car review over odometer readings and notes (runs on Fridays)",
    ),
    JobDefinition(
        "car_monthly", "car", "monthly", "car_review",
        description="Monthly car synthesis over the previous month (runs on the 1st)",
    ),
    JobDefinition(
        "car_opinion", "car", "opinion_review", "car_opinion",
        description="Lightweight car opinion every pseudo-random 5–10 days",
    ),
    JobDefinition(
        "goals_weekly", "goals", "weekly", "goal_review", weekday=4,
        description="Weekly goals review over open goals and deadlines (runs on Fridays)",
    ),
    JobDefinition(
        "goals_monthly", "goals", "monthly", "goal_review",
        description="Monthly goals synthesis over the previous month (runs on the 1st)",
    ),
    JobDefinition(
        "goals_opinion", "goals", "opinion_review", "goal_opinion",
        description="Lightweight goals opinion every pseudo-random 5–10 days",
    ),
    JobDefinition(
        "schedule_daily", "schedule", "daily", "schedule_daily",
        description="Daily schedule watch: only speaks when something is coming (gated in Python)",
    ),
    JobDefinition(
        "neuro_daily", "neuro", "daily", "neuro_daily",
        description="Neuro daily briefing from unread reports and proposals",
    ),
    JobDefinition(
        "neuro_memory", "neuro", "memory", "neuro_memory",
        description="Compress pending Neuro chat into the memory document",
    ),
    JobDefinition(
        "chat_retention", "neuro", "monthly", "chat_retention",
        description="Compress chat older than 90 days into memory/domain documents, delete the raw messages, slim old chat runs",
    ),
)


def find_definition(domain: str, cadence: str) -> JobDefinition:
    for definition in JOB_DEFINITIONS:
        if definition.domain == domain and definition.cadence == cadence:
            return definition
    raise JobNotFoundError(f"No job registered for domain '{domain}' cadence '{cadence}'")


def _month_window(as_of: date) -> tuple[date, date]:
    if as_of.day == 1:
        end = as_of - timedelta(days=1)
        start = end.replace(day=1)
        return start, end
    return as_of.replace(day=1), as_of


def period_for(
    definition: JobDefinition,
    as_of: date,
    *,
    last_success_end: date | None = None,
    period_start: date | None = None,
    period_end: date | None = None,
) -> tuple[date, date]:
    if period_start is not None or period_end is not None:
        start = period_start or (period_end or as_of)
        end = period_end or as_of
        if end < start:
            raise ValueError("period_end must not be before period_start")
        return start, end
    if definition.cadence == "daily" and definition.domain == "body":
        # Cover everything since the last processed day, so days the app
        # was off are not silently skipped.
        if last_success_end is not None and last_success_end < as_of:
            return last_success_end + timedelta(days=1), as_of
        return as_of, as_of
    if definition.cadence == "weekly":
        return as_of - timedelta(days=6), as_of
    if definition.cadence == "monthly":
        return _month_window(as_of)
    if definition.cadence == "proposal_review":
        return as_of - timedelta(days=13), as_of
    if definition.cadence == "opinion_review":
        return as_of - timedelta(days=13), as_of
    return as_of, as_of


async def _runs_for(session: AsyncSession, job_key: str) -> list[JobRun]:
    result = await session.execute(select(JobRun).where(JobRun.job_key == job_key))
    return list(result.scalars().all())


async def _last_success_end(session: AsyncSession, job_key: str) -> date | None:
    ends = [
        run.period_end
        for run in await _runs_for(session, job_key)
        if run.status == "succeeded"
    ]
    return max(ends) if ends else None


async def _existing_for_period(
    session: AsyncSession, job_key: str, start: date, end: date
) -> JobRun | None:
    for run in await _runs_for(session, job_key):
        if (
            run.period_start == start
            and run.period_end == end
            and run.status in ("succeeded", "running")
        ):
            return run
    return None


def is_due(
    definition: JobDefinition,
    as_of: date,
    *,
    last_success_end: date | None,
    last_success_at: datetime | None,
) -> bool:
    if definition.cadence == "memory":
        return False  # event-driven from chat; manual runs still work
    if definition.cadence == "daily":
        return last_success_end is None or last_success_end < as_of
    if definition.cadence == "weekly":
        if definition.weekday is not None and as_of.weekday() != definition.weekday:
            return False
        return last_success_end != as_of
    if definition.cadence == "monthly":
        if as_of.day != 1:
            return False
        _start, end = _month_window(as_of)
        return last_success_end is None or last_success_end < end
    if definition.cadence == "proposal_review":
        if last_success_end is None:
            return True
        return (as_of - last_success_end).days >= 10
    if definition.cadence == "opinion_review":
        from app.services.finances.reviews import OPINION_JOB_ENABLED

        if not OPINION_JOB_ENABLED:
            return False
        if last_success_end is None:
            return True
        # Deterministic pseudo-random interval in [5, 10] days derived
        # from the last run's period end (stable across processes).
        interval = 5 + (zlib.crc32(last_success_end.isoformat().encode()) % 6)
        return (as_of - last_success_end).days >= interval
    return False


def _due_day(definition: JobDefinition, as_of: date) -> date:
    """Finance reviews missed on their own day (computer off) are still due
    later: the last Sunday, the last 1st. Other domains run on the day."""
    if definition.domain == "finances":
        if definition.cadence == "weekly" and definition.weekday is not None:
            return as_of - timedelta(days=(as_of.weekday() - definition.weekday) % 7)
        if definition.cadence == "monthly":
            return as_of.replace(day=1)
    return as_of


async def _dispatch(session: AsyncSession, definition: JobDefinition, run: JobRun) -> dict:
    if definition.handler == "body_review":
        from app.services.body import reviews

        return await reviews.run_body_review(
            session,
            cadence=definition.cadence,
            period_start=run.period_start,
            period_end=run.period_end,
            job_run_id=run.id,
        )
    if definition.handler == "finance_daily":
        from app.services.finances import reviews

        return await reviews.run_finance_daily(session, today=run.period_end)
    if definition.handler == "finance_review":
        from app.services.finances import reviews

        return await reviews.run_finance_review(
            session,
            cadence=definition.cadence,
            period_start=run.period_start,
            period_end=run.period_end,
            job_run_id=run.id,
        )
    if definition.handler == "finance_opinion":
        from app.services.finances import reviews

        return await reviews.run_finance_opinion_review(
            session,
            period_start=run.period_start,
            period_end=run.period_end,
            job_run_id=run.id,
        )
    if definition.handler == "car_review":
        from app.services.car import reviews

        return await reviews.run_car_review(
            session,
            cadence=definition.cadence,
            period_start=run.period_start,
            period_end=run.period_end,
            job_run_id=run.id,
        )
    if definition.handler == "car_opinion":
        from app.services.car import reviews

        return await reviews.run_car_opinion_review(
            session,
            period_start=run.period_start,
            period_end=run.period_end,
            job_run_id=run.id,
        )
    if definition.handler == "goal_review":
        from app.services.goals import reviews

        return await reviews.run_goal_review(
            session,
            cadence=definition.cadence,
            period_start=run.period_start,
            period_end=run.period_end,
            job_run_id=run.id,
        )
    if definition.handler == "goal_opinion":
        from app.services.goals import reviews

        return await reviews.run_goal_opinion_review(
            session,
            period_start=run.period_start,
            period_end=run.period_end,
            job_run_id=run.id,
        )
    if definition.handler == "schedule_daily":
        from app.services.schedule import reviews

        return await reviews.run_schedule_daily(
            session,
            period_start=run.period_start,
            period_end=run.period_end,
            job_run_id=run.id,
        )
    if definition.handler == "chat_retention":
        from app.services import chat_history

        return await chat_history.run_retention(session, today=run.period_end)
    if definition.handler == "body_proposal_review":
        from app.services.body import reviews

        return await reviews.run_body_proposal_review(
            session,
            period_start=run.period_start,
            period_end=run.period_end,
            job_run_id=run.id,
        )
    if definition.handler == "neuro_daily":
        from app.services import neuro

        briefing = await neuro.ensure_daily_briefing(session, run.period_start)
        return {
            "outcome": "done",
            "briefing_id": str(briefing.id),
            "briefing_date": str(briefing.briefing_date),
        }
    if definition.handler == "neuro_memory":
        from app.services import neuro

        return await neuro.maybe_compress_neuro_memory(session, force=True)
    raise JobNotFoundError(f"No handler registered for '{definition.handler}'")


async def run_job(
    session: AsyncSession,
    *,
    domain: str,
    cadence: str,
    trigger: str = "manual",
    as_of: date | None = None,
    period_start: date | None = None,
    period_end: date | None = None,
    force: bool = False,
) -> JobRun:
    definition = find_definition(domain, cadence)
    as_of = as_of or date.today()
    last_end = await _last_success_end(session, definition.key)
    start, end = period_for(
        definition,
        as_of,
        last_success_end=last_end,
        period_start=period_start,
        period_end=period_end,
    )

    if not force:
        existing = await _existing_for_period(session, definition.key, start, end)
        if existing is not None:
            return existing

    dedupe_key = (
        f"{definition.key}:{start}:{end}:manual:{uuid4().hex[:8]}"
        if force
        else f"{definition.key}:{start}:{end}"
    )
    run = JobRun(
        job_key=definition.key,
        domain=definition.domain,
        cadence=definition.cadence,
        period_start=start,
        period_end=end,
        trigger=trigger,
        status="running",
        dedupe_key=dedupe_key,
        started_at=datetime.now(timezone.utc),
    )
    session.add(run)
    try:
        await session.commit()
    except Exception:
        await session.rollback()
        if force:
            raise
        existing = await _existing_for_period(session, definition.key, start, end)
        if existing is not None:
            return existing
        raise
    await session.refresh(run)

    try:
        result = await _dispatch(session, definition, run)
    except Exception as exc:
        run.status = "failed"
        run.error = str(exc)[:2000]
        run.finished_at = datetime.now(timezone.utc)
        run.updated_at = run.finished_at
        await session.commit()
        await session.refresh(run)
        raise

    outcome = result.get("outcome", "done") if isinstance(result, dict) else "done"
    run.status = "skipped" if outcome in SKIPPED_OUTCOMES else "succeeded"
    run.output = result if isinstance(result, dict) else {"result": result}
    agent_run_id = run.output.get("agent_run_id")
    if agent_run_id:
        try:
            run.agent_run_id = UUID(str(agent_run_id))
        except ValueError:
            pass
    run.finished_at = datetime.now(timezone.utc)
    run.updated_at = run.finished_at
    await session.commit()
    await session.refresh(run)
    return run


async def run_due_jobs(
    session: AsyncSession, *, as_of: date | None = None, trigger: str = "scheduler"
) -> list[JobRun]:
    as_of = as_of or date.today()
    runs: list[JobRun] = []
    for definition in JOB_DEFINITIONS:
        key_runs = await _runs_for(session, definition.key)
        succeeded = [r for r in key_runs if r.status == "succeeded"]
        last_end = max((r.period_end for r in succeeded), default=None)
        last_at = max(
            (r.finished_at or r.created_at for r in succeeded if r.finished_at or r.created_at),
            default=None,
        )
        due_day = _due_day(definition, as_of)
        if not is_due(
            definition, due_day, last_success_end=last_end, last_success_at=last_at
        ):
            continue
        if definition.domain == "finances":
            # Skipped (no data yet) or failed: not again for the same period.
            start, end = period_for(definition, due_day, last_success_end=last_end)
            if any(r.period_start == start and r.period_end == end for r in key_runs):
                continue
        try:
            runs.append(
                await run_job(
                    session,
                    domain=definition.domain,
                    cadence=definition.cadence,
                    trigger=trigger,
                    as_of=due_day,
                )
            )
        except Exception:
            logger.exception("Scheduled job %s failed", definition.key)
    return runs


async def list_job_runs(session: AsyncSession, limit: int = 20) -> list[JobRun]:
    rows = list((await session.execute(select(JobRun))).scalars().all())
    rows.sort(
        key=lambda r: r.created_at or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )
    return rows[:limit]
