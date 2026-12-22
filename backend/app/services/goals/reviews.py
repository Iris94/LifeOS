"""Goals domain jobs: weekly/monthly reviews over open goals and their
deadlines, plus the standard opinion pass. Python computes the numbers
(days left, overdue, monthly saving estimates); the agent only interprets."""

import json
from datetime import date, timedelta

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import Agent
from app.models.agent_proposal import AgentProposal
from app.models.goal import Goal
from app.services import documents
from app.services.agent_engine import AgentEngine, find_domain_agent
from app.services.goals.goals import OPEN_STATUSES, monthly_needed
from app.services.reports import create_report

GOALS_DOCUMENT_TITLE = "Goals review"
DUE_SOON_DAYS = 30


class GoalReviewOut(BaseModel):
    section_md: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    current_state: str | None = None
    priority: int = Field(default=3, ge=1, le=3)
    title: str | None = None


class GoalOpinionOut(BaseModel):
    summary: str = Field(min_length=1)
    priority: int = Field(default=3, ge=1, le=3)
    notify: bool = False
    observations: list[str] = Field(default_factory=list)


async def find_goals_agent(session: AsyncSession) -> Agent | None:
    return await find_domain_agent(session, "goals")


async def collect_goal_facts(
    session: AsyncSession, period_start: date, period_end: date
) -> dict:
    goals = list(
        (await session.execute(select(Goal).order_by(Goal.target_date))).scalars().all()
    )
    open_goals = [g for g in goals if g.status in OPEN_STATUSES]
    decided_recently = [
        g
        for g in goals
        if g.status in ("completed", "failed")
        and period_start <= g.updated_at.date() <= period_end
    ]

    def facts(goal: Goal) -> dict:
        needed = monthly_needed(goal, period_end)
        # target_date is optional by design: a dateless goal has no
        # countdown, is never overdue and never due soon.
        days_left = (
            (goal.target_date - period_end).days if goal.target_date else None
        )
        return {
            "title": goal.title,
            "text": goal.text[:300],
            "domain": goal.domain,
            "status": goal.status,
            "target_date": str(goal.target_date) if goal.target_date else None,
            "days_left": days_left,
            "overdue": bool(
                goal.target_date
                and goal.target_date < period_end
                and goal.status in OPEN_STATUSES
            ),
            "due_soon": bool(
                days_left is not None
                and 0 <= days_left <= DUE_SOON_DAYS
                and goal.status in OPEN_STATUSES
            ),
            "target_amount_bam": (
                float(goal.target_amount_bam) if goal.target_amount_bam is not None else None
            ),
            "monthly_saving_bam": float(needed) if needed is not None else None,
            "finance_note": goal.finance_note,
        }

    return {
        "period": {"start": str(period_start), "end": str(period_end)},
        "open_goals": [facts(g) for g in open_goals],
        "decided_in_period": [facts(g) for g in decided_recently],
        "open_count": len(open_goals),
        "overdue_count": sum(
            1
            for g in open_goals
            if g.target_date is not None and g.target_date < period_end
        ),
    }


async def _produce_overdue_extend_proposals(
    session: AsyncSession, period_end: date, agent: Agent | None
) -> int:
    """Deterministic producer (daily ops, no LLM): every open goal past
    its deadline becomes a ``goal_extend`` proposal on the Overview — accept
    applies the extension through the goals service. Deduped against
    pending/rejected proposals for the same goal."""
    overdue = list(
        (
            await session.execute(
                select(Goal).where(
                    Goal.status.in_(OPEN_STATUSES),
                    Goal.target_date.is_not(None),
                    Goal.target_date < period_end,
                )
            )
        ).scalars().all()
    )
    if not overdue:
        return 0
    pending = (
        await session.execute(
            select(AgentProposal).where(
                AgentProposal.domain == "goals",
                AgentProposal.kind == "goal_extend",
                AgentProposal.status.in_(["pending", "rejected"]),
            )
        )
    ).scalars().all()
    pending_ids = {(p.payload or {}).get("goal_id") for p in pending}
    created = 0
    for goal in overdue:
        if str(goal.id) in pending_ids:
            continue
        new_target = goal.target_date + timedelta(days=30)
        if new_target <= period_end:
            new_target = period_end + timedelta(days=30)
        session.add(
            AgentProposal(
                domain="goals",
                agent_id=agent.id if agent else None,
                kind="goal_extend",
                title=f"Extend deadline: {goal.title}"[:300],
                rationale=(
                    f"Goal '{goal.title}' passed its deadline on "
                    f"{goal.target_date} and is still open. Accept to move "
                    f"it to {new_target}."
                ),
                payload={
                    "goal_id": str(goal.id),
                    "title": goal.title,
                    "old_target_date": str(goal.target_date),
                    "new_target_date": str(new_target),
                },
                status="pending",
            )
        )
        created += 1
    if created:
        await session.commit()
    return created


async def _run_review(
    session: AsyncSession,
    *,
    cadence: str = "opinion",
    period_start: date,
    period_end: date,
    job_run_id=None,
    opinion: bool,
) -> dict:
    facts = await collect_goal_facts(session, period_start, period_end)
    agent = None
    if cadence == "daily":
        # Daily goals check is deterministic ops first: overdue goals
        # become extend proposals without any LLM call; only days a goal
        # was decided (completed/failed) additionally produce a review.
        agent = await find_goals_agent(session)
        produced = await _produce_overdue_extend_proposals(session, period_end, agent)
        if not facts["decided_in_period"]:
            if produced:
                return {
                    "outcome": "done",
                    "proposals_created": produced,
                    "period": [str(period_start), str(period_end)],
                }
            return {"outcome": "no_data", "period": [str(period_start), str(period_end)]}
    if facts["open_count"] == 0 and not facts["decided_in_period"]:
        return {"outcome": "no_data", "period": [str(period_start), str(period_end)]}

    if agent is None:
        agent = await find_goals_agent(session)
    if agent is None:
        return {"outcome": "no_agent"}

    doc = await documents.get_document(session, "goals")
    if opinion:
        run = await AgentEngine(session).run_agent(
            agent.slug,
            {
                "period": {"start": str(period_start), "end": str(period_end)},
                "facts": facts,
                "previous_document": (documents.document_excerpt(doc.content_md, 12000) if doc else ""),
            },
            triggered_by="cron",
            task="goal_opinion",
            json_mode=True,
        )
        try:
            out = GoalOpinionOut.model_validate(
                json.loads((run.output_data or {}).get("result") or "")
            )
        except (ValueError, ValidationError) as exc:
            raise ValueError(f"Invalid goal opinion response: {exc}") from exc
        report = None
        if out.notify or out.observations:
            report = await create_report(
                session,
                domain="goals",
                agent_id=agent.id,
                run_id=run.id,
                title="Goals opinion",
                summary=out.summary,
                priority=out.priority,
                payload={
                    "kind": "goal_opinion",
                    "period_start": str(period_start),
                    "period_end": str(period_end),
                    "observations": out.observations,
                },
            )
        return {
            "outcome": "done",
            "agent_run_id": str(run.id),
            "report_id": str(report.id) if report else None,
        }

    run = await AgentEngine(session).run_agent(
        agent.slug,
        {
            "cadence": cadence,
            "period": {"start": str(period_start), "end": str(period_end)},
            "facts": facts,
            "previous_document": (documents.document_excerpt(doc.content_md, 12000) if doc else ""),
        },
        triggered_by="cron",
        task="goal_review",
        json_mode=True,
    )
    try:
        out = GoalReviewOut.model_validate(
            json.loads((run.output_data or {}).get("result") or "")
        )
    except (ValueError, ValidationError) as exc:
        raise ValueError(f"Invalid goal review response: {exc}") from exc

    heading = f"{cadence.title()} review — {period_start} to {period_end}"
    doc, revision = await documents.append_document_section(
        session,
        domain="goals",
        title=GOALS_DOCUMENT_TITLE,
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
    report = await create_report(
        session,
        domain="goals",
        agent_id=agent.id,
        run_id=run.id,
        title=out.title or heading,
        summary=out.summary,
        priority=out.priority,
        payload={
            "kind": "goal_review",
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


async def run_goal_review(session: AsyncSession, **kwargs) -> dict:
    return await _run_review(session, opinion=False, **kwargs)


async def run_goal_opinion_review(session: AsyncSession, **kwargs) -> dict:
    return await _run_review(session, opinion=True, **kwargs)
