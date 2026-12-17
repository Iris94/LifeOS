"""Finance domain jobs: periodic reviews over computed money facts.

Python gathers the numbers (income, expenses by group/category,
uncategorized backlog, subscription arrears, latest known balance);
the finance worker only interprets them under a task contract and the
result lands as a section in the living finances document plus an
agent report for Neuro.

Learning period: while ``finance_settings.suggestions_enabled`` is off
(or the learning window is still running) this agent only reports
opinions — it must not create proposals yet. When the flag flips, the
proposal kinds it will be able to make are:

- ``category_assign``: bulk-assign Uncategorized transactions
- ``category_create``: create a detailed category (fixed group)
- ``category_merge``: merge one detailed category into another
- ``subscription_create`` / ``subscription_pause``: recurring changes
- ``budget_alert``: spending-group limit proposals

Those kinds get their own validated proposal payloads and Forge
acceptance then; nothing here applies agent output directly.
"""

import json
from datetime import date, datetime, timedelta, timezone

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import Agent
from app.models.agent_report import AgentReport
from app.services import documents
from app.services.agent_engine import AgentEngine
from app.services.finances.settings import get_settings, suggestions_effective
from app.services.finances.stats import collect_finance_facts

FINANCE_DOCUMENT_TITLE = "Finances review"


class FinanceReviewOut(BaseModel):
    section_md: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    current_state: str | None = None
    priority: int = Field(default=3, ge=1, le=3)
    title: str | None = None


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


async def run_finance_review(
    session: AsyncSession,
    *,
    cadence: str,
    period_start: date,
    period_end: date,
    job_run_id=None,
) -> dict:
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
            "cadence": cadence,
            "period": {"start": str(period_start), "end": str(period_end)},
            "facts": facts,
            "previous_document": (doc.content_md[-12000:] if doc else ""),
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
    }


async def run_finance_opinion_review(
    session: AsyncSession,
    *,
    period_start: date,
    period_end: date,
    job_run_id=None,
) -> dict:
    """Lightweight opinion pass (due every pseudo-random 5–10 days).
    Opinions and reports only while suggestions are disabled — see the
    module docstring for the future proposal kinds."""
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

    settings = await get_settings(session)
    suggestions_enabled = suggestions_effective(settings, period_end)

    doc = await documents.get_document(session, "finances")
    run = await AgentEngine(session).run_agent(
        agent.slug,
        {
            "period": {"start": str(period_start), "end": str(period_end)},
            "facts": facts,
            "previous_document": (doc.content_md[-12000:] if doc else ""),
            "suggestions_enabled": suggestions_enabled,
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
                "suggestions_enabled": suggestions_enabled,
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
        "suggestions_enabled": suggestions_enabled,
    }
