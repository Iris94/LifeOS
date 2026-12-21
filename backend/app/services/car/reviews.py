"""Car domain jobs: weekly/monthly reviews over odometer readings and
notes, plus the standard opinion pass. Python computes every number
(distances, rates, upcoming registration); the agent only interprets."""

import json
from datetime import date, timedelta

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import Agent
from app.models.agent_proposal import AgentProposal
from app.models.car_entry import CarEntry
from app.models.car_vehicle import CarVehicle
from app.services import documents
from app.services.agent_engine import AgentEngine, find_domain_agent
from app.services.reports import create_report

CAR_DOCUMENT_TITLE = "Car review"
REGISTRATION_WINDOW_DAYS = 60


class CarReviewOut(BaseModel):
    section_md: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    current_state: str | None = None
    priority: int = Field(default=3, ge=1, le=3)
    title: str | None = None


class CarOpinionOut(BaseModel):
    summary: str = Field(min_length=1)
    priority: int = Field(default=3, ge=1, le=3)
    notify: bool = False
    observations: list[str] = Field(default_factory=list)


async def find_car_agent(session: AsyncSession) -> Agent | None:
    return await find_domain_agent(session, "car")


def _latest_mileage(entries: list[CarEntry], on_or_before: date) -> CarEntry | None:
    readings = [
        e for e in entries if e.kind == "mileage" and e.occurred_on <= on_or_before
    ]
    return readings[-1] if readings else None


async def collect_car_facts(
    session: AsyncSession,
    current_start: date,
    current_end: date,
    previous_start: date,
    previous_end: date,
) -> dict:
    vehicles = list(
        (await session.execute(select(CarVehicle).order_by(CarVehicle.created_at))).scalars().all()
    )
    entries = list(
        (
            await session.execute(
                select(CarEntry).order_by(CarEntry.occurred_on, CarEntry.created_at)
            )
        ).scalars().all()
    )

    vehicle_facts = []
    for vehicle in vehicles:
        own = [e for e in entries if e.vehicle_id == vehicle.id]
        current_readings = [
            e for e in own if e.kind == "mileage" and current_start <= e.occurred_on <= current_end
        ]
        previous_readings = [
            e for e in own if e.kind == "mileage" and previous_start <= e.occurred_on <= previous_end
        ]
        start_reading = _latest_mileage(own, previous_end)
        end_reading = _latest_mileage(own, current_end)
        driven_current = (
            end_reading.mileage_km - start_reading.mileage_km
            if end_reading and start_reading
            else None
        )
        driven_previous = None
        if previous_readings:
            before_previous = _latest_mileage(own, previous_start - timedelta(days=1))
            if before_previous is not None:
                driven_previous = previous_readings[-1].mileage_km - before_previous.mileage_km
        notes = [
            {"date": str(e.occurred_on), "text": e.text}
            for e in own
            if current_start <= e.occurred_on <= current_end and (e.text or "").strip()
        ]
        services = [
            {
                "date": str(e.occurred_on),
                "text": e.text,
                "mileage_km": e.mileage_km,
            }
            for e in own
            if e.kind == "service" and current_start <= e.occurred_on <= current_end
        ]
        current_km = end_reading.mileage_km if end_reading else vehicle.initial_mileage_km
        small_remaining = (
            vehicle.next_service_km - current_km
            if vehicle.next_service_km is not None and current_km is not None
            else None
        )
        # Big service is a fixed 60,000 km interval anchored at the last
        # big service actually performed (or the purchase/initial
        # mileage when none is logged yet) — not at absolute odometer
        # multiples. Computed, never stored.
        big_anchor_km = vehicle.initial_mileage_km
        for entry in own:
            if (
                entry.kind == "service"
                and entry.mileage_km is not None
                and (entry.text or "").lower().startswith("big service")
            ):
                big_anchor_km = entry.mileage_km
        next_big_service_km = big_anchor_km + 60_000 if big_anchor_km is not None else None
        vehicle_facts.append(
            {
                "vehicle": {
                    "make": vehicle.make,
                    "model": vehicle.model,
                    "year": vehicle.year,
                    "body_type": vehicle.body_type,
                    "engine": vehicle.engine,
                    "fuel_type": vehicle.fuel_type,
                    "vin": vehicle.vin,
                    "plates": vehicle.plates,
                    "purchase_date": str(vehicle.purchase_date) if vehicle.purchase_date else None,
                    "initial_mileage_km": vehicle.initial_mileage_km,
                    "next_service_km": vehicle.next_service_km,
                    "registration_expires": (
                        str(vehicle.registration_expires) if vehicle.registration_expires else None
                    ),
                    "registration_due_soon": bool(
                        vehicle.registration_expires
                        and vehicle.registration_expires <= current_end + timedelta(days=REGISTRATION_WINDOW_DAYS)
                        and vehicle.registration_expires >= current_start
                    ),
                },
                "current_km": current_km,
                "next_big_service_km": next_big_service_km,
                "km_until_next_big_service": (
                    next_big_service_km - current_km
                    if next_big_service_km is not None and current_km is not None
                    else None
                ),
                "driven_current_km": driven_current,
                "driven_previous_km": driven_previous,
                "readings_current": len(current_readings),
                "readings_previous": len(previous_readings),
                "services_current": services[-20:],
                "small_service_remaining_km": small_remaining,
                "small_service_due_soon": small_remaining is not None and small_remaining <= 1000,
                "big_service_due_soon": bool(
                    next_big_service_km is not None
                    and current_km is not None
                    and next_big_service_km - current_km <= 5000
                ),
                "notes": notes[-20:],
            }
        )

    return {
        "period": {"start": str(current_start), "end": str(current_end)},
        "vehicles": vehicle_facts,
        "entry_count": sum(
            1 for e in entries if current_start <= e.occurred_on <= current_end
        ),
    }


async def run_car_review(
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
    facts = await collect_car_facts(
        session, period_start, period_end, previous_start, previous_end
    )
    if facts["entry_count"] == 0:
        return {"outcome": "no_data", "period": [str(period_start), str(period_end)]}

    agent = await find_car_agent(session)
    if agent is None:
        return {"outcome": "no_agent"}

    doc = await documents.get_document(session, "car")
    run = await AgentEngine(session).run_agent(
        agent.slug,
        {
            "cadence": cadence,
            "period": {"start": str(period_start), "end": str(period_end)},
            "facts": facts,
            "previous_document": (documents.document_excerpt(doc.content_md, 12000) if doc else ""),
        },
        triggered_by="cron",
        task="car_review",
        json_mode=True,
    )
    try:
        out = CarReviewOut.model_validate(
            json.loads((run.output_data or {}).get("result") or "")
        )
    except (ValueError, ValidationError) as exc:
        raise ValueError(f"Invalid car review response: {exc}") from exc

    heading = f"{cadence.title()} review — {period_start} to {period_end}"
    doc, revision = await documents.append_document_section(
        session,
        domain="car",
        title=CAR_DOCUMENT_TITLE,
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
        domain="car",
        agent_id=agent.id,
        run_id=run.id,
        title=out.title or heading,
        summary=out.summary,
        priority=out.priority,
        payload={
            "kind": "car_review",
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


async def _propose_due_service_goals(session, agent, facts, run_id, report_id) -> int:
    """One pending/applied goal_create proposal per due vehicle.

    Deterministic (Python facts only): a small/big service inside its
    computed window becomes a savings-goal proposal in the goals
    domain. Rejected proposals may be re-proposed on a later run;
    pending/applied ones never duplicate.
    """
    created = 0
    for vehicle_fact in facts.get("vehicles", []):
        if not (
            vehicle_fact.get("small_service_due_soon")
            or vehicle_fact.get("big_service_due_soon")
        ):
            continue
        vehicle = vehicle_fact.get("vehicle") or {}
        name = f"{vehicle.get('make') or ''} {vehicle.get('model') or ''}".strip()
        if not name:
            continue
        remaining = vehicle_fact.get("small_service_remaining_km")
        title = f"Save for {name} service"
        existing = (
            await session.execute(
                select(AgentProposal).where(
                    AgentProposal.kind == "goal_create",
                    AgentProposal.title == title,
                    AgentProposal.status.in_(["pending", "applied"]),
                )
            )
        ).scalars().first()
        if existing is not None:
            continue
        session.add(
            AgentProposal(
                domain="goals",
                agent_id=agent.id,
                run_id=run_id,
                report_id=report_id,
                kind="goal_create",
                title=title,
                rationale=(
                    f"{name} is near the next service"
                    + (f" ({remaining} km left)" if remaining is not None else "")
                    + ". Apex proposes a savings goal; set the amount when you accept."
                ),
                payload={
                    "title": title,
                    "text": "Service coming due based on odometer facts.",
                    "domain": "car",
                    "target_date": None,
                    "target_amount_bam": None,
                },
            )
        )
        await session.commit()
        created += 1
    return created


async def run_car_opinion_review(
    session: AsyncSession,
    *,
    period_start: date,
    period_end: date,
    job_run_id=None,
) -> dict:
    """Lightweight opinion pass (pseudo-random 14–21 days)."""
    span = (period_end - period_start).days + 1
    previous_end = period_start - timedelta(days=1)
    previous_start = previous_end - timedelta(days=span - 1)
    facts = await collect_car_facts(
        session, period_start, period_end, previous_start, previous_end
    )
    if facts["entry_count"] == 0:
        # No new entries — but a due service on an idle car still
        # deserves its deterministic proposal (no LLM call needed).
        agent = await find_car_agent(session)
        if agent is None:
            return {"outcome": "no_agent"}
        created = await _propose_due_service_goals(session, agent, facts, None, None)
        return {
            "outcome": "done" if created else "no_data",
            "period": [str(period_start), str(period_end)],
            "proposals_created": created,
        }

    agent = await find_car_agent(session)
    if agent is None:
        return {"outcome": "no_agent"}

    doc = await documents.get_document(session, "car")
    run = await AgentEngine(session).run_agent(
        agent.slug,
        {
            "period": {"start": str(period_start), "end": str(period_end)},
            "facts": facts,
            "previous_document": (documents.document_excerpt(doc.content_md, 12000) if doc else ""),
        },
        triggered_by="cron",
        task="car_opinion",
        json_mode=True,
    )
    try:
        out = CarOpinionOut.model_validate(
            json.loads((run.output_data or {}).get("result") or "")
        )
    except (ValueError, ValidationError) as exc:
        raise ValueError(f"Invalid car opinion response: {exc}") from exc

    report = None
    if out.notify or out.observations:
        report = await create_report(
            session,
            domain="car",
            agent_id=agent.id,
            run_id=run.id,
            title="Car opinion",
            summary=out.summary,
            priority=out.priority,
            payload={
                "kind": "car_opinion",
                "period_start": str(period_start),
                "period_end": str(period_end),
                "observations": out.observations,
            },
        )
    await _propose_due_service_goals(
        session, agent, facts, run.id, report.id if report else None
    )
    return {
        "outcome": "done",
        "agent_run_id": str(run.id),
        "report_id": str(report.id) if report else None,
    }
