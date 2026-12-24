"""Generic domain job runner: one registry, one execution path.

Scheduled runs (the in-app scheduler), CLI runs and API-triggered runs
all funnel through :func:`run_job`, so a manual test trigger exercises
exactly the code cron would. A job is claimed in ``job_runs`` before any
LLM call; the dedupe key makes a scheduled period run at most once
across laptops/processes sharing the database, while ``force`` reruns
are recorded as their own manual runs.
"""

import logging
import time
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
    month_day: int = 1  # day of month for monthly jobs (staggered per domain)
    description: str = ""

    def as_dict(self) -> dict:
        return {
            "key": self.key,
            "domain": self.domain,
            "cadence": self.cadence,
            "weekday": self.weekday,
            "month_day": self.month_day,
            "description": self.description,
        }


JOB_DEFINITIONS: tuple[JobDefinition, ...] = (
    JobDefinition(
        "body_daily", "body", "daily", "body_review",
        description="Daily body review over training and food entries",
    ),
    JobDefinition(
        "body_weekly", "body", "weekly", "body_review", weekday=0,
        description="Weekly body synthesis (runs on Mondays)",
    ),
    JobDefinition(
        "body_monthly", "body", "monthly", "body_review", month_day=2,
        description="Monthly body synthesis over the previous month (runs on the 2nd)",
    ),
    JobDefinition(
        "body_proposal_review", "body", "proposal_review", "body_proposal_review",
        description="Trend-gated review that may create workout proposals",
    ),
    JobDefinition(
        "body_opinion", "body", "opinion_review", "body_opinion",
        description="Lightweight body opinion every pseudo-random 14–21 days",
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
        description="Lightweight finance opinion every pseudo-random 14–21 days",
    ),
    JobDefinition(
        "car_daily", "car", "daily", "car_review",
        description="Daily car check: only speaks on days with new entries (gated in Python)",
    ),
    JobDefinition(
        "car_weekly", "car", "weekly", "car_review", weekday=1,
        description="Weekly car review over odometer readings and notes (runs on Tuesdays)",
    ),
    JobDefinition(
        "car_monthly", "car", "monthly", "car_review", month_day=3,
        description="Monthly car synthesis over the previous month (runs on the 3rd)",
    ),
    JobDefinition(
        "car_opinion", "car", "opinion_review", "car_opinion",
        description="Lightweight car opinion every pseudo-random 14–21 days",
    ),
    JobDefinition(
        "goals_daily", "goals", "daily", "goal_review",
        description="Daily goals check: only speaks on days a goal was decided (gated in Python)",
    ),
    JobDefinition(
        "goals_weekly", "goals", "weekly", "goal_review", weekday=2,
        description="Weekly goals review over open goals and deadlines (runs on Wednesdays)",
    ),
    JobDefinition(
        "goals_monthly", "goals", "monthly", "goal_review", month_day=4,
        description="Monthly goals synthesis over the previous month (runs on the 4th)",
    ),
    JobDefinition(
        "goals_opinion", "goals", "opinion_review", "goal_opinion",
        description="Lightweight goals opinion every pseudo-random 14–21 days",
    ),
    JobDefinition(
        "schedule_daily", "schedule", "daily", "schedule_daily",
        description="Daily schedule watch: only speaks when something is coming (gated in Python)",
    ),
    JobDefinition(
        "schedule_weekly", "schedule", "weekly", "schedule_review", weekday=3,
        description="Weekly schedule synthesis over the coming window (runs on Thursdays)",
    ),
    JobDefinition(
        "schedule_monthly", "schedule", "monthly", "schedule_review", month_day=5,
        description="Monthly schedule synthesis over the previous month (runs on the 5th)",
    ),
    JobDefinition(
        "schedule_opinion", "schedule", "opinion_review", "schedule_opinion",
        description="Lightweight schedule opinion every pseudo-random 14–21 days",
    ),
    JobDefinition(
        "projects_weekly", "projects", "weekly", "project_review", weekday=4,
        description="Weekly projects review over open projects and deadlines (runs on Fridays)",
    ),
    JobDefinition(
        "projects_monthly", "projects", "monthly", "project_review", month_day=6,
        description="Monthly projects synthesis over the previous month (runs on the 6th)",
    ),
    JobDefinition(
        "projects_opinion", "projects", "opinion_review", "project_opinion",
        description="Lightweight projects opinion every pseudo-random 14–21 days",
    ),
    JobDefinition(
        "projects_nightly", "projects", "nightly", "project_nightly",
        description="Reads new commits and writes architecture versions, after 06:00 (gated in Python)",
    ),
    JobDefinition(
        "hunt_scan", "hunt", "daily", "hunt_scan",
        description="Runs the hunts that are due today on their own cadence (gated in Python)",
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
        "council", "neuro", "council", "council",
        description="Council of all agents every pseudo-random 75–105 days (max 4/year)",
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
    """The full previous calendar month, whatever day the monthly job
    runs on (domains stagger their month-day; synthesis always covers
    the month that just closed)."""
    end = as_of.replace(day=1) - timedelta(days=1)
    start = end.replace(day=1)
    return start, end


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
        start = as_of - timedelta(days=6)
        if last_success_end is not None and last_success_end < start - timedelta(days=1):
            # Long outage: catch up everything since the last success
            # in one synthesis instead of silently dropping weeks.
            start = last_success_end + timedelta(days=1)
        return start, as_of
    if definition.cadence == "monthly":
        start, end = _month_window(as_of)
        if last_success_end is not None and last_success_end < start - timedelta(days=1):
            start = last_success_end + timedelta(days=1)
        return start, end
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
            and run.status in ("succeeded", "running", "skipped")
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
    if definition.cadence == "nightly":
        return False  # has its own loop: run_nightly_if_due
    if definition.cadence == "council":
        # One council per calendar quarter, on a pseudo-random day in
        # the first 14 days of the quarter: gaps between consecutive
        # councils always land in [76, 105] days and every year gets
        # exactly four (machine uptime permitting; missed quarters
        # catch up on the next tick inside the same quarter).
        quarter = (as_of.month - 1) // 3
        return as_of >= council_window_start(as_of.year, quarter)
    if definition.cadence == "daily":
        return last_success_end is None or last_success_end < as_of
    if definition.cadence == "weekly":
        if definition.weekday is not None and as_of.weekday() != definition.weekday:
            return False
        return last_success_end != as_of
    if definition.cadence == "monthly":
        if as_of.day != definition.month_day:
            return False
        _start, end = _month_window(as_of)
        return last_success_end is None or last_success_end < end
    if definition.cadence == "proposal_review":
        if last_success_end is None:
            return True
        return (as_of - last_success_end).days >= 10
    if definition.cadence == "opinion_review":
        if last_success_end is None:
            # First-ever run: stagger domains across a 14-day cycle by
            # job key so enabling opinion does not fire everything at once.
            return (as_of.toordinal() + zlib.crc32(definition.key.encode())) % 14 == 0
        # Deterministic pseudo-random interval in [14, 21] days, seeded
        # per job key so domains do not all fire on the same day and the
        # interval is stable across processes. (Previously a single
        # finances-owned flag gated every domain's opinion job.)
        seed = f"{definition.key}:{last_success_end.isoformat()}".encode()
        interval = 14 + (zlib.crc32(seed) % 8)
        return (as_of - last_success_end).days >= interval
    return False


def _due_day(definition: JobDefinition, as_of: date) -> date:
    """Reviews missed on their own day (computer off) are still due
    later: the last scheduled weekday / this month's month-day anchor.
    Monthly windows always cover the previous full month."""
    if definition.cadence == "weekly" and definition.weekday is not None:
        return as_of - timedelta(days=(as_of.weekday() - definition.weekday) % 7)
    if definition.cadence == "monthly":
        if as_of.day >= definition.month_day:
            return as_of.replace(day=definition.month_day)
        return as_of
    return as_of


async def _dispatch(
    session: AsyncSession, definition: JobDefinition, run: JobRun, *, force: bool = False
) -> dict:
    if definition.handler == "body_opinion":
        from app.services.body import reviews

        return await reviews.run_body_opinion_review(
            session,
            period_start=run.period_start,
            period_end=run.period_end,
            job_run_id=run.id,
        )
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
    if definition.handler == "project_review":
        from app.services.projects import reviews

        return await reviews.run_project_review(
            session,
            cadence=definition.cadence,
            period_start=run.period_start,
            period_end=run.period_end,
            job_run_id=run.id,
        )
    if definition.handler == "project_opinion":
        from app.services.projects import reviews

        return await reviews.run_project_opinion_review(
            session,
            period_start=run.period_start,
            period_end=run.period_end,
            job_run_id=run.id,
        )
    if definition.handler == "project_nightly":
        from app.services.projects import work

        return await work.run_nightly(session)
    if definition.handler == "hunt_scan":
        from app.services.hunt import work

        return await work.run_due_hunts(session, force=force)
    if definition.handler == "schedule_review":
        from app.services.schedule import reviews

        return await reviews.run_schedule_review(
            session,
            cadence=definition.cadence,
            period_start=run.period_start,
            period_end=run.period_end,
            job_run_id=run.id,
        )
    if definition.handler == "schedule_opinion":
        from app.services.schedule import reviews

        return await reviews.run_schedule_opinion_review(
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
    if definition.handler == "council":
        from app.services import council as council_service

        row = await council_service.generate_council(session)
        if row is None:
            return {"outcome": "no_agent"}
        return {"outcome": "done", "council_id": str(row.id)}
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


ONDEMAND_THROTTLE_SECONDS = 1800
_ondemand_last_run: dict[str, float] = {}


def council_window_start(year: int, quarter: int) -> date:
    """First due day of a council quarter (offset 0–13 days into
    Jan/Apr/Jul/Oct), pseudo-random per year+quarter."""
    offset = zlib.crc32(f"council:{year}:{quarter}".encode()) % 14
    return date(year, quarter * 3 + 1, 1) + timedelta(days=offset)


async def run_ondemand_analysis(session: AsyncSession, domain: str) -> dict:
    """One-off synthesis review for a domain, outside the cadence grid.

    Used by chain triggers: a manual entry tagged for another domain,
    or a chat action whose inbox fallout touches a new domain, runs the
    affected domain's normal review pipeline now (last-7-days facts +
    document) instead of waiting for its weekly slot. Same assemblers
    and contracts as the scheduled review; cadence="ondemand" only
    changes the heading/current-state semantics.
    """
    from app.services.finances.dates import local_today

    # Throttle: manual-entry triggers can fire several times a minute;
    # one review per domain per window is enough (the next weekly slot
    # synthesises the rest; chat still reads inbox facts live).
    now = time.monotonic()
    last = _ondemand_last_run.get(domain)
    if last is not None and now - last < ONDEMAND_THROTTLE_SECONDS:
        return {"outcome": "throttled", "domain": domain}
    _ondemand_last_run[domain] = now

    today = local_today()
    start = today - timedelta(days=6)
    if domain == "body":
        from app.services.body import reviews

        return await reviews.run_body_review(
            session, cadence="ondemand", period_start=start, period_end=today
        )
    if domain == "finances":
        from app.services.finances import reviews

        return await reviews.run_finance_review(
            session, cadence="ondemand", period_start=start, period_end=today
        )
    if domain == "car":
        from app.services.car import reviews

        return await reviews.run_car_review(
            session, cadence="ondemand", period_start=start, period_end=today
        )
    if domain == "goals":
        from app.services.goals import reviews

        return await reviews.run_goal_review(
            session, cadence="ondemand", period_start=start, period_end=today
        )
    if domain == "schedule":
        from app.services.schedule import reviews

        return await reviews.run_schedule_review(
            session, cadence="ondemand", period_start=start, period_end=today
        )
    if domain == "projects":
        from app.services.projects import reviews

        return await reviews.run_project_review(
            session, cadence="ondemand", period_start=start, period_end=today
        )
    return {"outcome": "no_agent", "domain": domain}


async def run_ondemand_background(domain: str) -> None:
    """Background-task entry point for endpoint-triggered analyses:
    own session, failures logged, never raised into the response."""
    from app.core.database import async_session_factory

    try:
        async with async_session_factory() as session:
            await run_ondemand_analysis(session, domain)
    except Exception:
        logger.exception("On-demand %s analysis failed", domain)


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
    if as_of is None:
        from app.services.finances.dates import local_today

        as_of = local_today()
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
        result = await _dispatch(session, definition, run, force=force)
    except Exception as exc:
        run.status = "failed"
        run.error = str(exc)[:2000]
        run.finished_at = datetime.now(timezone.utc)
        run.updated_at = run.finished_at
        await session.commit()
        await session.refresh(run)
        raise

    outcome = result.get("outcome", "done") if isinstance(result, dict) else "done"
    if (
        outcome not in SKIPPED_OUTCOMES
        and definition.cadence in ("weekly", "monthly")
        and definition.domain in ("body", "finances", "car", "goals", "schedule", "projects")
    ):
        # Only synthesis reviews consume the inbox: they re-query the
        # same tables into the domain document. Daily ops, opinion and
        # proposal passes never read inbox_facts, so consuming there
        # would silently lose facts chat has not synthesised yet.
        # Rows emitted during the run (created after period_end) stay.
        from app.services import inbox

        cutoff = datetime.combine(
            run.period_end + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc
        )
        await inbox.consume(session, definition.domain, before=cutoff)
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
    if as_of is None:
        # Scheduler "today" is Europe/Sarajevo (finances.dates), not the
        # server's system date (the VPS runs UTC).
        from app.services.finances.dates import local_today

        as_of = local_today()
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
        # Opinion intervals key off the last *attempt* (a skipped/no-data
        # pass should also wait out the interval, not retry every tick);
        # everything else keys off the last success.
        due_end = last_end
        if definition.cadence == "opinion_review":
            attempts = [
                r.period_end
                for r in key_runs
                if r.status in ("succeeded", "skipped")
            ]
            due_end = max(attempts, default=None)
        if not is_due(
            definition, due_day, last_success_end=due_end, last_success_at=last_at
        ):
            continue
        if definition.cadence == "council":
            # One per quarter: skip if this quarter already had one.
            quarter = (as_of.month - 1) // 3
            if any(
                r.period_end.year == as_of.year
                and (r.period_end.month - 1) // 3 == quarter
                for r in succeeded
            ):
                continue
        # Already attempted (succeeded/skipped/running) for this exact
        # period: never again this period, for every domain — otherwise
        # gated jobs re-run every scheduler tick and hit dedupe errors.
        start, end = period_for(definition, due_day, last_success_end=last_end)
        if any(
            r.period_start == start
            and r.period_end == end
            and r.status in ("succeeded", "skipped", "running")
            for r in key_runs
        ):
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


# Local hours in which the night work may start. Before four, late work of
# the day before could still be missing; after noon it would surprise the user.
# Not earlier: DeepSeek doubles its price on weekdays from 01:00 to 04:00 UTC.
NIGHTLY_FROM_HOUR = 6
NIGHTLY_UNTIL_HOUR = 12


async def run_nightly_if_due(
    session: AsyncSession, *, now: datetime | None = None
) -> JobRun | None:
    """Starts the night work once per local day, whatever came of it. A
    failed project is retried inside the run and continues the next night."""
    from app.services.finances.dates import LOCAL_TZ

    now = now or datetime.now(LOCAL_TZ)
    if not NIGHTLY_FROM_HOUR <= now.hour < NIGHTLY_UNTIL_HOUR:
        return None
    today = now.date()
    definition = find_definition("projects", "nightly")
    if any(run.period_end == today for run in await _runs_for(session, definition.key)):
        return None
    return await run_job(
        session, domain="projects", cadence="nightly", trigger="scheduler", as_of=today
    )


async def list_job_runs(session: AsyncSession, limit: int = 20) -> list[JobRun]:
    rows = list((await session.execute(select(JobRun))).scalars().all())
    rows.sort(
        key=lambda r: r.created_at or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )
    return rows[:limit]
