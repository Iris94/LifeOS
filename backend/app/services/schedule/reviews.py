"""Schedule daily job: Herald only speaks when something is actually
coming. Python computes the upcoming window (own events incl. yearly
recurrence, open notes, Neuro memory dates, goal deadlines, registration
expiry, unpaid monthly items); with an empty window the job ends at
``no_data`` without any LLM call."""

import json
from datetime import date, timedelta

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import Agent
from app.models.car_vehicle import CarVehicle
from app.models.finance_transaction import FinanceTransaction
from app.models.goal import Goal
from app.models.memory_note import MemoryNote
from app.models.schedule_event import ScheduleEvent
from app.models.schedule_note import ScheduleNote
from app.services.agent_engine import AgentEngine, find_domain_agent
from app.services.finances.dates import as_local
from app.services.goals.goals import OPEN_STATUSES
from app.services.reports import create_report


class ScheduleDailyOut(BaseModel):
    summary: str = Field(min_length=1)
    priority: int = Field(default=3, ge=1, le=3)
    notify: bool = False
    observations: list[str] = Field(default_factory=list)


async def find_schedule_agent(session: AsyncSession) -> Agent | None:
    return await find_domain_agent(session, "schedule")


def next_occurrence(event: ScheduleEvent, today: date) -> date:
    if not event.yearly:
        return event.event_date
    try:
        this_year = event.event_date.replace(year=today.year)
    except ValueError:
        # Feb 29 in a non-leap year is observed on Feb 28.
        this_year = event.event_date.replace(year=today.year, day=28)
    if this_year >= today:
        return this_year
    try:
        return this_year.replace(year=today.year + 1)
    except ValueError:
        return this_year.replace(year=today.year + 1, day=28)


async def collect_schedule_facts(session: AsyncSession, today: date) -> dict:
    events = list((await session.execute(select(ScheduleEvent))).scalars().all())
    upcoming = []
    overdue_events = []
    for event in events:
        occurrence = next_occurrence(event, today)
        days_until = (occurrence - today).days
        item = {
            "title": event.title,
            "date": str(occurrence),
            "kind": event.kind,
            "yearly": event.yearly,
            "days_until": days_until,
            "domain": event.domain,
            "amount_bam": float(event.amount_bam) if event.amount_bam is not None else None,
        }
        if 0 <= days_until <= event.remind_before_days:
            upcoming.append(item)
        elif not event.yearly and -7 <= days_until < 0:
            overdue_events.append(item)
    upcoming.sort(key=lambda item: item["days_until"])

    notes = list((await session.execute(select(ScheduleNote))).scalars().all())
    open_notes = [
        {
            "id": str(note.id),
            "text": note.text,
            "on_date": str(note.on_date) if note.on_date else None,
            "overdue": bool(note.on_date and note.on_date < today),
            "due_soon": bool(
                note.on_date and today <= note.on_date <= today + timedelta(days=7)
            ),
        }
        for note in notes
        if not note.done
    ]

    memory_notes = [
        {"kind": note.kind, "content": note.content, "expires_at": str(note.expires_at)}
        for note in (
            await session.execute(
                select(MemoryNote).where(
                    MemoryNote.expires_at.is_not(None),
                    MemoryNote.expires_at >= today,
                    MemoryNote.expires_at <= today + timedelta(days=30),
                )
            )
        ).scalars().all()
    ]

    goals = list(
        (
            await session.execute(
                select(Goal).where(
                    Goal.status.in_(OPEN_STATUSES),
                    Goal.target_date >= today,
                    Goal.target_date <= today + timedelta(days=30),
                )
            )
        ).scalars().all()
    )
    vehicles = list(
        (
            await session.execute(
                select(CarVehicle).where(
                    CarVehicle.registration_expires.is_not(None),
                    CarVehicle.registration_expires >= today,
                    CarVehicle.registration_expires <= today + timedelta(days=60),
                )
            )
        ).scalars().all()
    )
    unpaid = list(
        (
            await session.execute(
                select(FinanceTransaction).where(
                    FinanceTransaction.status == "expected",
                    FinanceTransaction.monthly_id.is_not(None),
                )
            )
        ).scalars().all()
    )
    unpaid_soon = [
        {
            "title": row.title,
            "type": row.type,
            "amount_bam": float(row.amount_bam),
            "due": str(as_local(row.occurred_at).date()),
        }
        for row in unpaid
        if today <= as_local(row.occurred_at).date() <= today + timedelta(days=14)
    ]

    return {
        "today": str(today),
        "upcoming_events": upcoming,
        "overdue_events": overdue_events,
        "open_notes": open_notes,
        "memory_dates": memory_notes,
        "goal_deadlines": [
            {"title": g.title, "target_date": str(g.target_date)} for g in goals
        ],
        "registration_due": [
            {
                "vehicle": f"{v.make} {v.model}",
                "registration_expires": str(v.registration_expires),
            }
            for v in vehicles
        ],
        "unpaid_monthly_due": unpaid_soon,
    }


def _has_something(facts: dict) -> bool:
    return any(
        [
            facts["upcoming_events"],
            facts["overdue_events"],
            facts["memory_dates"],
            facts["goal_deadlines"],
            facts["registration_due"],
            facts["unpaid_monthly_due"],
            any(n["overdue"] or n["due_soon"] for n in facts["open_notes"]),
        ]
    )


async def run_schedule_daily(
    session: AsyncSession,
    *,
    period_start: date,
    period_end: date,
    job_run_id=None,
) -> dict:
    today = period_start
    facts = await collect_schedule_facts(session, today)
    if not _has_something(facts):
        return {"outcome": "no_data", "period": [str(period_start), str(period_end)]}

    agent = await find_schedule_agent(session)
    if agent is None:
        return {"outcome": "no_agent"}

    run = await AgentEngine(session).run_agent(
        agent.slug,
        {"facts": facts},
        triggered_by="cron",
        task="schedule_daily",
        json_mode=True,
    )
    try:
        out = ScheduleDailyOut.model_validate(
            json.loads((run.output_data or {}).get("result") or "")
        )
    except (ValueError, ValidationError) as exc:
        raise ValueError(f"Invalid schedule daily response: {exc}") from exc

    report = None
    if out.notify or out.observations:
        report = await create_report(
            session,
            domain="schedule",
            agent_id=agent.id,
            run_id=run.id,
            title="Schedule",
            summary=out.summary,
            priority=out.priority,
            payload={
                "kind": "schedule_daily",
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
