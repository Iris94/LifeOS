import json
import logging
from datetime import date, datetime, timedelta, timezone
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import async_session_factory
from app.core.domains import Domain
from app.models.agent import Agent
from app.models.agent_report import AgentReport
from app.models.food_entry import FoodEntry
from app.models.schemas import FoodAnalysisOut, FoodEntryCreate, FoodEntryUpdate
from app.services.agent_engine import AgentEngine, find_domain_agent
from app.services.body.errors import BodyNotFoundError, BodyValidationError
from app.services.finances.dates import local_today

logger = logging.getLogger(__name__)

PENDING_TIMEOUT = timedelta(minutes=3)


def _validate_period(eaten_from: date, eaten_to: date) -> None:
    if eaten_to < eaten_from:
        raise BodyValidationError("eaten_to must not be before eaten_from")
    if (eaten_to - eaten_from).days > 31:
        raise BodyValidationError("A food entry covers at most 31 days")


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def _is_stale(entry: FoodEntry, now: datetime | None = None) -> bool:
    if entry.analysis_status != "pending" or entry.analysis_started_at is None:
        return False
    now = now or datetime.now(timezone.utc)
    return now - _aware(entry.analysis_started_at) > PENDING_TIMEOUT


async def refresh_stale(session: AsyncSession, entry: FoodEntry) -> FoodEntry:
    """A pending analysis older than 3 minutes (e.g. the server restarted
    mid-job) reads as failed."""
    if _is_stale(entry):
        entry.analysis_status = "failed"
        if not entry.analysis_error:
            entry.analysis_error = "Analysis timed out after 3 minutes."
        await session.commit()
        await session.refresh(entry)
    return entry


async def get_entry(session: AsyncSession, entry_id) -> FoodEntry:
    result = await session.execute(
        select(FoodEntry).where(FoodEntry.id == entry_id)
    )
    entry = result.scalars().first()
    if entry is None:
        raise BodyNotFoundError("Food entry not found")
    return entry


async def find_body_agent(session: AsyncSession) -> Agent | None:
    return await find_domain_agent(session, Domain.BODY.value)


async def _clear_analysis(session: AsyncSession, entry: FoodEntry, status: str) -> None:
    entry.analysis_status = status
    entry.analysis = None
    entry.analysis_error = None
    entry.neuro_comment = None
    entry.analysis_started_at = None
    await session.commit()
    await session.refresh(entry)


async def _begin_analysis(session: AsyncSession, entry: FoodEntry) -> datetime:
    started_at = datetime.now(timezone.utc)
    entry.analysis_status = "pending"
    entry.analysis = None
    entry.analysis_error = None
    entry.neuro_comment = None
    entry.analysis_started_at = started_at
    await session.commit()
    await session.refresh(entry)
    return started_at


async def schedule_analysis(
    background_tasks: Any, session: AsyncSession, entry: FoodEntry
) -> FoodEntry:
    """Starts the background analysis when a body agent exists; without one
    the entry simply stays saved with status none."""
    agent = await find_body_agent(session)
    if agent is None:
        return entry
    started_at = await _begin_analysis(session, entry)
    background_tasks.add_task(run_food_analysis, entry.id, started_at)
    return entry


async def analyze_entry_now(
    session: AsyncSession, entry: FoodEntry, *, with_comment: bool = True
) -> FoodEntry:
    """On-demand analysis (chat request), run inline in this turn.

    Entry creation no longer forces an analysis call: saving is just a
    record. Analysis happens when the user asks (chat `analyze_food`
    action) — this runs the same job immediately and returns the
    refreshed entry (with Neuro's comment when available)."""
    if await find_body_agent(session) is None:
        return entry
    started_at = await _begin_analysis(session, entry)
    await run_food_analysis(entry.id, started_at, with_comment=with_comment)
    return await get_entry(session, entry.id)


class _FoodBatchItem(FoodAnalysisOut):
    entry_id: str = Field(min_length=1)


class _FoodBatchOut(BaseModel):
    analyses: list[_FoodBatchItem]


async def analyze_entries_batch_now(
    session: AsyncSession, entries: list[FoodEntry]
) -> list[FoodEntry]:
    """Batch on-demand analysis: ONE analyze call for many entries.

    The fixed system prefix (spec + playbook + contract) dominates a
    per-entry call; batching amortises it across the day's entries.
    No per-entry Neuro comments (the chat reply summarises the day);
    a report is still written per entry. Unparseable replies mark
    every entry failed with the plain user sentence."""
    if not entries:
        return entries
    agent = await find_body_agent(session)
    if agent is None:
        return entries
    for entry in entries:
        await _begin_analysis(session, entry)
    engine = AgentEngine(session)
    payload_entries = [
        {
            "entry_id": str(entry.id),
            "food_text": entry.raw_text[:1000],
            "period": {
                "from": entry.eaten_from.isoformat(),
                "to": entry.eaten_to.isoformat(),
            },
        }
        for entry in entries
    ]
    try:
        run = await engine.run_agent(
            agent.slug,
            {"entries": payload_entries},
            triggered_by="user",
            task="analyze_food_batch",
            json_mode=True,
        )
        parsed = _FoodBatchOut.model_validate(
            json.loads((run.output_data or {}).get("result") or "")
        )
        by_id = {item.entry_id: item for item in parsed.analyses}
    except Exception:
        logger.warning("Invalid batch food analysis", exc_info=True)
        for entry in entries:
            entry.analysis_status = "failed"
            entry.analysis_error = (
                "Invalid analysis response: the agent did not answer in the "
                "expected format. Try again."
            )
        await session.commit()
        return entries
    done = []
    for entry in entries:
        item = by_id.get(str(entry.id))
        if item is None:
            entry.analysis_status = "failed"
            entry.analysis_error = "Invalid analysis response: missing entry result."
            continue
        entry.analysis = item.model_dump(exclude={"entry_id"})
        entry.analysis_status = "done"
        entry.analysis_error = None
        session.add(
            AgentReport(
                agent_id=agent.id,
                run_id=run.id,
                domain=Domain.BODY.value,
                title="Food analysis",
                summary=item.summary,
                priority=item.priority,
                payload={"kind": "food_analysis", "food_entry_id": str(entry.id)},
            )
        )
        done.append(entry)
    await session.commit()
    return done


async def add_food_entry(
    session: AsyncSession,
    payload: FoodEntryCreate,
    actor: str = "user",
    background_tasks: Any = None,
) -> FoodEntry:
    _validate_period(payload.eaten_from, payload.eaten_to)
    entry = FoodEntry(
        eaten_from=payload.eaten_from,
        eaten_to=payload.eaten_to,
        raw_text=payload.raw_text,
        analysis_status="none",
        analysis=None,
        analysis_error=None,
        neuro_comment=None,
        analysis_started_at=None,
        created_by=actor,
    )
    session.add(entry)
    await session.commit()
    await session.refresh(entry)
    from app.services import inbox

    await inbox.emit(
        session,
        domain="body",
        origin_domain="body",
        source_table="food_entries",
        source_id=str(entry.id),
        kind="food_entry",
        payload={"text": entry.raw_text[:300], "eaten_from": str(entry.eaten_from)},
    )
    if background_tasks is not None:
        entry = await schedule_analysis(background_tasks, session, entry)
    return entry


async def update_food_entry(
    session: AsyncSession,
    entry_id,
    payload: FoodEntryUpdate,
    actor: str = "user",
    background_tasks: Any = None,
) -> FoodEntry:
    entry = await get_entry(session, entry_id)
    data = payload.model_dump(exclude_unset=True)
    text_changed = "raw_text" in data and data["raw_text"] != entry.raw_text
    eaten_from = data.get("eaten_from", entry.eaten_from)
    eaten_to = data.get("eaten_to", entry.eaten_to)
    _validate_period(eaten_from, eaten_to)
    for field, value in data.items():
        setattr(entry, field, value)
    await session.commit()
    await session.refresh(entry)

    if text_changed:
        # New text invalidates the old analysis and starts a fresh one; the
        # token check in run_food_analysis keeps the old job from writing
        # its result over this.
        await _clear_analysis(session, entry, "none")
        if background_tasks is not None:
            entry = await schedule_analysis(background_tasks, session, entry)
    return entry


async def delete_food_entry(session: AsyncSession, entry_id) -> None:
    entry = await get_entry(session, entry_id)
    await session.delete(entry)
    await session.commit()


async def list_food_entries(
    session: AsyncSession, limit: int = 20, offset: int = 0
) -> tuple[list[FoodEntry], int]:
    """Newest period first, one server page at a time."""
    total = await session.execute(select(func.count()).select_from(FoodEntry))
    result = await session.execute(
        select(FoodEntry)
        .order_by(FoodEntry.eaten_from.desc(), FoodEntry.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    entries = list(result.scalars().all())
    changed = False
    for entry in entries:
        if _is_stale(entry):
            entry.analysis_status = "failed"
            if not entry.analysis_error:
                entry.analysis_error = "Analysis timed out after 3 minutes."
            changed = True
    if changed:
        await session.commit()
        for entry in entries:
            await session.refresh(entry)
    return entries, total.scalar_one()


async def _current_entry(
    session: AsyncSession, entry_id, started_at: datetime
) -> FoodEntry | None:
    """Reloads the entry and confirms this job still owns it: the stored
    analysis_started_at token must be the one the job began with."""
    result = await session.execute(
        select(FoodEntry).where(FoodEntry.id == entry_id)
    )
    entry = result.scalars().first()
    if entry is None:
        return None
    await session.refresh(entry)
    if entry.analysis_started_at is None:
        return None
    if _aware(entry.analysis_started_at) != _aware(started_at):
        return None
    return entry


def _period_label(entry: FoodEntry) -> str:
    """Human period for Neuro's opening line, derived in code so the
    wording never depends on the model guessing dates."""
    today = local_today()
    start, end = entry.eaten_from, entry.eaten_to
    if start == end:
        if end == today:
            return "today"
        if end == today - timedelta(days=1):
            return "yesterday"
        return str(end)
    if end == today and (end - start).days == 2:
        return "the last 3 days"
    return f"{start} to {end}"


async def _fail(
    session: AsyncSession, entry_id, started_at: datetime, message: str
) -> None:
    entry = await _current_entry(session, entry_id, started_at)
    if entry is None:
        return
    entry.analysis_status = "failed"
    entry.analysis_error = message[:2000]
    entry.neuro_comment = None
    await session.commit()


async def run_food_analysis(entry_id, started_at: datetime, with_comment: bool = True) -> None:
    """Background job: body agent analyses the food text, Neuro comments on
    the report. Runs in its own session — the request session is closed."""
    try:
        async with async_session_factory() as session:
            entry = await _current_entry(session, entry_id, started_at)
            if entry is None:
                return
            agent = await find_body_agent(session)
            if agent is None:
                entry = await _current_entry(session, entry_id, started_at)
                if entry is not None:
                    await _clear_analysis(session, entry, "none")
                return

            engine = AgentEngine(session)
            period = {
                "from": entry.eaten_from.isoformat(),
                "to": entry.eaten_to.isoformat(),
            }
            try:
                run = await engine.run_agent(
                    agent.slug,
                    {"food_text": entry.raw_text, "period": period},
                    triggered_by="user",
                    task="analyze_food",
                    json_mode=True,
                )
            except Exception as exc:
                await _fail(session, entry_id, started_at, str(exc))
                return

            try:
                analysis = FoodAnalysisOut.model_validate(
                    json.loads((run.output_data or {}).get("result") or "")
                )
            except Exception:
                # The details are for the log; the user gets a plain sentence.
                logger.warning("Invalid analysis for entry %s", entry_id, exc_info=True)
                await _fail(
                    session,
                    entry_id,
                    started_at,
                    "Invalid analysis response: the agent did not answer in the "
                    "expected format. Try again.",
                )
                return

            # The text may have been edited while the agent worked: only
            # write when this job still owns the entry.
            entry = await _current_entry(session, entry_id, started_at)
            if entry is None:
                return
            entry.analysis = analysis.model_dump()
            entry.analysis_error = None
            session.add(
                AgentReport(
                    agent_id=agent.id,
                    run_id=run.id,
                    domain=Domain.BODY.value,
                    title="Food analysis",
                    summary=analysis.summary,
                    priority=analysis.priority,
                    payload={
                        "kind": "food_analysis",
                        "food_entry_id": str(entry.id),
                    },
                )
            )
            await session.commit()

            comment = None
            if with_comment:
                try:
                    neuro_run = await engine.run_agent(
                        "neuro",
                        {
                            "report": {
                                "analyzed_by": agent.name,
                                "period_label": _period_label(entry),
                                "summary": analysis.summary,
                                "estimate": analysis.estimate.model_dump(),
                                "observations": analysis.observations,
                                "priority": analysis.priority,
                                "period": period,
                            }
                        },
                        triggered_by="user",
                        parent_run_id=run.id,
                        task="neuro_food_comment",
                    )
                    comment = (
                        ((neuro_run.output_data or {}).get("result") or "").strip()[:2000]
                        or None
                    )
                except Exception:
                    # Neuro failing never loses the analysis itself.
                    comment = None

            entry = await _current_entry(session, entry_id, started_at)
            if entry is None:
                return
            entry.neuro_comment = comment
            entry.analysis_status = "done"
            entry.analysis_error = None
            await session.commit()
    except Exception as exc:
        logger.exception("Food analysis job failed for entry %s", entry_id)
        try:
            async with async_session_factory() as session:
                await _fail(session, entry_id, started_at, str(exc))
        except Exception:
            logger.exception("Could not mark food entry %s as failed", entry_id)
