"""Finance domain jobs.

- daily: turns the month, asks about what stayed open, sorts new rows
- weekly / monthly: the agent interprets computed facts into a section of
  the living document and a report for Neuro
- opinion: a second look, off until there is enough history

The agent never computes a number and never writes one."""

import json
from datetime import date, datetime, timedelta, timezone

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import Agent
from app.models.agent_report import AgentReport
from app.models.finance_transaction import FinanceTransaction
from app.services import documents
from app.services.agent_engine import AgentEngine
from app.services.finances.categories import category_names, title_key
from app.services.finances.months import ensure_months
from app.services.finances.questions import ask_category, ask_month_questions
from app.services.finances.sorting import sort_new_transactions
from app.services.finances.stats import collect_finance_facts

# Switch on once there are about three months of real transactions.
OPINION_JOB_ENABLED = False

FINANCE_DOCUMENT_TITLE = "Finances review"


class BetterCategory(BaseModel):
    title: str = Field(min_length=1)
    category: str = Field(min_length=1, max_length=64)


class FinanceReviewOut(BaseModel):
    section_md: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    current_state: str | None = None
    priority: int = Field(default=3, ge=1, le=3)
    title: str | None = None
    better_categories: list[BetterCategory] = Field(default_factory=list)


class FinanceOpinionOut(BaseModel):
    summary: str = Field(min_length=1)
    priority: int = Field(default=3, ge=1, le=3)
    notify: bool = False
    observations: list[str] = Field(default_factory=list)


async def find_finance_agent(session: AsyncSession) -> Agent | None:
    agents = list((await session.execute(select(Agent))).scalars().all())
    candidates = [
        agent
        for agent in agents
        if agent.domain == "finances"
        and agent.role == "worker"
        and agent.is_active
        and agent.provider_id is not None
    ]
    if not candidates:
        return None
    candidates.sort(
        key=lambda agent: agent.created_at or datetime.min.replace(tzinfo=timezone.utc)
    )
    return candidates[0]


async def _create_report(
    session: AsyncSession,
    *,
    agent_id,
    run_id,
    title: str,
    summary: str,
    priority: int,
    payload: dict,
) -> AgentReport:
    report = AgentReport(
        agent_id=agent_id,
        run_id=run_id,
        domain="finances",
        title=title[:300],
        summary=summary,
        priority=max(1, min(3, priority)),
        payload=payload,
    )
    session.add(report)
    await session.commit()
    await session.refresh(report)
    return report


async def run_finance_daily(session: AsyncSession, *, today: date) -> dict:
    """Covers every day since the last run by itself: it looks at what is
    open or unsorted, not at a period."""
    await ensure_months(session, today)
    agent = await find_finance_agent(session)
    asked = await ask_month_questions(session, today, agent.id if agent else None)
    sorting = await sort_new_transactions(session, agent)
    return {"outcome": "done", "month_questions": asked, "sorting": sorting,
            "agent_run_id": sorting.get("agent_run_id")}


async def _ask_better_categories(
    session: AsyncSession, suggestions: list[BetterCategory], agent: Agent, run_id
) -> int:
    asked = 0
    names = await category_names(session)
    for item in suggestions[:3]:
        result = await session.execute(
            select(FinanceTransaction).where(
                FinanceTransaction.type == "expense",
                func.lower(FinanceTransaction.title) == title_key(item.title),
            )
        )
        rows = list(result.scalars().all())
        if not rows or any(row.category_locked for row in rows):
            continue
        if any(names.get(row.category_id, "").lower() == title_key(item.category) for row in rows):
            continue
        asked += await ask_category(
            session,
            type_="expense",
            title=rows[0].title,
            count=len(rows),
            suggestion=item.category.strip(),
            is_better=True,
            agent_id=agent.id,
            run_id=run_id,
        )
    await session.commit()
    return asked


async def run_finance_review(
    session: AsyncSession,
    *,
    cadence: str,
    period_start: date,
    period_end: date,
    job_run_id=None,
) -> dict:
    agent = await find_finance_agent(session)
    if cadence == "monthly":
        # The day after a finished month is the first of the next one.
        day_after = period_end + timedelta(days=1)
        await ensure_months(session, day_after)
        await ask_month_questions(session, day_after, agent.id if agent else None)

    span = (period_end - period_start).days + 1
    previous_end = period_start - timedelta(days=1)
    previous_start = previous_end - timedelta(days=span - 1)
    facts = await collect_finance_facts(
        session, period_start, period_end, previous_start, previous_end
    )
    if facts["current"]["transactions"] == 0:
        return {"outcome": "no_data", "period": [str(period_start), str(period_end)]}
    if agent is None:
        return {"outcome": "no_agent"}

    doc = await documents.get_document(session, "finances")
    run = await AgentEngine(session).run_agent(
        agent.slug,
        {
            "cadence": cadence,
            "period": {"start": str(period_start), "end": str(period_end)},
            "facts": facts,
            "previous_document": (documents.document_excerpt(doc.content_md, 12000) if doc else ""),
        },
        triggered_by="cron",
        task="finance_review",
        json_mode=True,
    )
    try:
        out = FinanceReviewOut.model_validate(
            json.loads((run.output_data or {}).get("result") or "")
        )
    except (ValueError, ValidationError) as exc:
        raise ValueError(f"Invalid finance review response: {exc}") from exc

    heading = f"{cadence.title()} review — {period_start} to {period_end}"
    doc, revision = await documents.append_document_section(
        session,
        domain="finances",
        title=FINANCE_DOCUMENT_TITLE,
        heading=heading,
        section_md=out.section_md,
        cadence=cadence,
        period_start=period_start,
        period_end=period_end,
        job_run_id=job_run_id,
        agent_id=agent.id,
        agent_run_id=run.id,
        current_state_md=out.current_state,
    )
    report = await _create_report(
        session,
        agent_id=agent.id,
        run_id=run.id,
        title=out.title or heading,
        summary=out.summary,
        priority=out.priority,
        payload={
            "kind": "finance_review",
            "cadence": cadence,
            "period_start": str(period_start),
            "period_end": str(period_end),
            "document_id": str(doc.id),
            "document_version": doc.version,
        },
    )
    return {
        "outcome": "done",
        "agent_run_id": str(run.id),
        "document_id": str(doc.id),
        "document_version": doc.version,
        "revision_id": str(revision.id) if revision else None,
        "report_id": str(report.id),
        "category_questions": await _ask_better_categories(
            session, out.better_categories, agent, run.id
        ),
    }


async def run_finance_opinion_review(
    session: AsyncSession,
    *,
    period_start: date,
    period_end: date,
    job_run_id=None,
) -> dict:
    """Lightweight opinion pass (due every pseudo-random 5–10 days)."""
    if not OPINION_JOB_ENABLED:
        return {"outcome": "disabled"}
    span = (period_end - period_start).days + 1
    previous_end = period_start - timedelta(days=1)
    previous_start = previous_end - timedelta(days=span - 1)
    facts = await collect_finance_facts(
        session, period_start, period_end, previous_start, previous_end
    )
    if facts["current"]["transactions"] == 0:
        return {"outcome": "no_data", "period": [str(period_start), str(period_end)]}

    agent = await find_finance_agent(session)
    if agent is None:
        return {"outcome": "no_agent"}

    doc = await documents.get_document(session, "finances")
    run = await AgentEngine(session).run_agent(
        agent.slug,
        {
            "period": {"start": str(period_start), "end": str(period_end)},
            "facts": facts,
            "previous_document": (documents.document_excerpt(doc.content_md, 12000) if doc else ""),
        },
        triggered_by="cron",
        task="finance_opinion",
        json_mode=True,
    )
    try:
        out = FinanceOpinionOut.model_validate(
            json.loads((run.output_data or {}).get("result") or "")
        )
    except (ValueError, ValidationError) as exc:
        raise ValueError(f"Invalid finance opinion response: {exc}") from exc

    report = None
    if out.notify or out.observations:
        report = await _create_report(
            session,
            agent_id=agent.id,
            run_id=run.id,
            title="Finance opinion",
            summary=out.summary,
            priority=out.priority,
            payload={
                "kind": "finance_opinion",
                "observations": out.observations,
                "period_start": str(period_start),
                "period_end": str(period_end),
            },
        )

    section_lines = [out.summary] + [f"- {obs}" for obs in out.observations]
    doc, revision = await documents.append_document_section(
        session,
        domain="finances",
        title=FINANCE_DOCUMENT_TITLE,
        heading=f"Opinion review — {period_start} to {period_end}",
        section_md="\n".join(section_lines),
        cadence="opinion_review",
        period_start=period_start,
        period_end=period_end,
        job_run_id=job_run_id,
        agent_id=agent.id,
        agent_run_id=run.id,
    )
    return {
        "outcome": "done" if report else "no_opinion",
        "agent_run_id": str(run.id),
        "document_id": str(doc.id),
        "revision_id": str(revision.id) if revision else None,
        "report_id": str(report.id) if report else None,
    }
