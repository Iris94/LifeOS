"""Body domain jobs: periodic reviews over computed training/food facts.

Python gathers the facts (the numbers always come from the tables, like
the progress chart), the worker agent only interprets them under a task
contract, and this service persists the result: a section in the living
body document, an agent report for Neuro, and — from the proposal review
— validated pending proposals the user can accept or reject. The agent
itself writes nothing.
"""

import json
import logging
from datetime import date, timedelta
from uuid import UUID

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.domains import Domain
from app.models.finance_transaction import FinanceTransaction
from app.models.food_entry import FoodEntry
from app.models.goal import Goal
from app.models.schedule_event import ScheduleEvent
from app.models.schemas import TemplateCreate, TemplateUpdate
from app.models.workout_log import WorkoutLog
from app.models.workout_template import WorkoutTemplate
from app.services import documents, research
from app.services.agent_engine import AgentEngine
from app.services.body import workouts as workouts_service
from app.services.body.food import find_body_agent
from app.services.finances.dates import day_start
from app.services.goals.goals import OPEN_STATUSES
from app.services.proposals import template_snapshot
from app.services.reports import create_report

logger = logging.getLogger(__name__)

BODY_DOCUMENT_TITLE = "Body review"

# Proposal-review gate thresholds (code, not personality): the agent is
# only called when the computed trend is worth interpreting.
PROPOSAL_REVIEW_WINDOW_DAYS = 14
_PLATEAU_PCT = 5.0
_DECLINE_PCT = -15.0
_RISE_PCT = 20.0
_MIN_SESSIONS_FOR_TREND = 3


class BodyReviewOut(BaseModel):
    section_md: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    current_state: str | None = None
    priority: int = Field(default=3, ge=1, le=3)
    title: str | None = None


class RawProposal(BaseModel):
    kind: str
    title: str = Field(min_length=1, max_length=300)
    rationale: str = ""
    template_id: str | None = None
    payload: dict = Field(default_factory=dict)


class BodyProposalReviewOut(BaseModel):
    should_propose: bool = False
    summary: str = Field(min_length=1)
    priority: int = Field(default=3, ge=1, le=3)
    notify: bool = False
    questions: list[str] = Field(default_factory=list)
    proposals: list[RawProposal] = Field(default_factory=list)


def _is_skipped(log: WorkoutLog) -> bool:
    return not log.is_timed and all(
        all((s.get("reps") or s.get("duration_sec") or 0) == 0 for s in ex.get("sets", []))
        for ex in log.exercises
    )


def _window_facts(logs, foods, start: date, end: date) -> dict:
    window_logs = [log for log in logs if start <= log.performed_on <= end]
    window_foods = [
        entry for entry in foods if entry.eaten_from <= end and entry.eaten_to >= start
    ]

    reps = 0
    minutes = 0
    missing_duration = 0
    skipped = 0
    per_template: dict[str, dict] = {}
    for log in window_logs:
        log_reps = sum(
            s.get("reps") or 0 for ex in log.exercises for s in ex.get("sets", [])
        )
        reps += log_reps
        if log.duration_sec is None:
            missing_duration += 1
        else:
            minutes += log.duration_sec / 60
        if _is_skipped(log):
            skipped += 1
        key = str(log.template_id) if log.template_id else log.workout_name
        bucket = per_template.setdefault(
            key,
            {
                "template_id": str(log.template_id) if log.template_id else None,
                "name": log.workout_name,
                "sessions": 0,
                "reps": 0,
                "minutes": 0,
                "last_on": None,
            },
        )
        bucket["sessions"] += 1
        bucket["reps"] += log_reps
        bucket["minutes"] += (log.duration_sec or 0) / 60
        if bucket["last_on"] is None or log.performed_on > bucket["last_on"]:
            bucket["last_on"] = log.performed_on
    for bucket in per_template.values():
        if bucket["last_on"] is not None:
            bucket["last_on"] = str(bucket["last_on"])

    proteins = [
        (entry.analysis["estimate"]["protein_g"])
        for entry in window_foods
        if entry.analysis_status == "done" and entry.analysis
    ]
    return {
        "period": {"start": str(start), "end": str(end)},
        "workouts": len(window_logs),
        "active_minutes": round(minutes),
        "missing_duration": missing_duration,
        "total_reps": reps,
        "skipped": skipped,
        "per_template": per_template,
        "food_entries": len(window_foods),
        "food_days": len({entry.eaten_from for entry in window_foods}),
        "food_statuses": {
            status: sum(1 for e in window_foods if e.analysis_status == status)
            for status in ("none", "pending", "done", "failed")
        },
        "avg_protein_g": round(sum(proteins) / len(proteins), 1) if proteins else None,
    }


def _pct(current: float, previous: float) -> float | None:
    if previous == 0:
        return None
    return round((current - previous) / previous * 100, 1)


async def collect_body_facts(
    session: AsyncSession,
    current_start: date,
    current_end: date,
    previous_start: date,
    previous_end: date,
) -> dict:
    logs = list((await session.execute(select(WorkoutLog))).scalars().all())
    foods = list((await session.execute(select(FoodEntry))).scalars().all())
    templates = list((await session.execute(select(WorkoutTemplate))).scalars().all())

    current_logs = [
        log for log in logs if current_start <= log.performed_on <= current_end
    ]
    current_logs.sort(key=lambda log: log.performed_on, reverse=True)
    window_foods = [
        entry
        for entry in foods
        if entry.eaten_from <= current_end and entry.eaten_to >= current_start
    ]
    window_foods.sort(key=lambda entry: entry.eaten_from, reverse=True)

    notes = [
        {"date": str(log.performed_on), "workout": log.workout_name, "notes": log.notes}
        for log in current_logs
        if log.notes
    ][:30]

    # Cross-domain rows tagged for Body (single origin tag on the row;
    # this assembler is the explicit consumer): gym costs from Finances,
    # body goals, and body-tagged calendar entries coming up.
    body_domain = Domain.BODY.value
    tagged_finances = list(
        (
            await session.execute(
                select(FinanceTransaction)
                .where(
                    or_(
                        FinanceTransaction.domain == body_domain,
                        FinanceTransaction.extra_domains.any(body_domain),
                    ),
                    FinanceTransaction.status != "skipped",
                    FinanceTransaction.occurred_at >= day_start(current_start),
                    FinanceTransaction.occurred_at < day_start(current_end + timedelta(days=1)),
                )
                .order_by(FinanceTransaction.occurred_at.desc())
            )
        ).scalars().all()
    )
    goals = list(
        (
            await session.execute(
                select(Goal).where(
                    Goal.domain == body_domain,
                    Goal.status.in_(OPEN_STATUSES),
                )
            )
        ).scalars().all()
    )
    from app.services.schedule.reviews import next_occurrence

    body_events = list(
        (
            await session.execute(
                select(ScheduleEvent).where(
                    or_(
                        ScheduleEvent.domain == body_domain,
                        ScheduleEvent.extra_domains.any(body_domain),
                    )
                )
            )
        ).scalars().all()
    )
    nearby_events = []
    for event in body_events:
        nxt = next_occurrence(event, current_start)
        if nxt <= current_end + timedelta(days=30):
            nearby_events.append({"title": event.title, "next_date": str(nxt), "kind": event.kind})
    nearby_events.sort(key=lambda item: item["next_date"])

    return {
        "current": _window_facts(logs, foods, current_start, current_end),
        "previous": _window_facts(logs, foods, previous_start, previous_end),
        "logs": [
            {
                "date": str(log.performed_on),
                "workout": log.workout_name,
                "environment": log.environment,
                "is_timed": log.is_timed,
                "duration_sec": log.duration_sec,
                "notes": log.notes,
                "exercises": log.exercises,
            }
            for log in current_logs[:100]
        ],
        "foods": [
            {
                "from": str(entry.eaten_from),
                "to": str(entry.eaten_to),
                # Summary-first context: once analysed, the short
                # summary + estimate carry the meaning and the raw
                # text is only a short fallback snippet.
                "text": entry.raw_text[:200] if entry.analysis else entry.raw_text[:500],
                "status": entry.analysis_status,
                "analysis_summary": (
                    entry.analysis.get("summary") if entry.analysis else None
                ),
                "estimate": (
                    entry.analysis.get("estimate") if entry.analysis else None
                ),
            }
            for entry in window_foods[:30]
        ],
        "notes": notes,
        "templates": [
            {
                "id": str(template.id),
                "name": template.name,
                "environment": template.environment,
                "color_key": template.color_key,
                "icon_key": template.icon_key,
                "is_timed": template.is_timed,
                "duration_sec": template.duration_sec,
                "exercises": template.exercises,
            }
            for template in templates[:50]
        ],
        "finances_tagged_body": {
            "spent_this_period_bam": float(
                sum(
                    r.amount_bam
                    for r in tagged_finances
                    if r.type == "expense" and r.status == "completed"
                )
            ),
            "rows": [
                {
                    "title": r.title,
                    "amount": float(r.amount_bam),
                    "type": r.type,
                    "kind": r.kind,
                    "status": r.status,
                    "date": str(r.occurred_at.date()),
                }
                for r in tagged_finances[:20]
            ],
        },
        "active_goals": [
            {
                "title": g.title,
                "status": g.status,
                "target_date": str(g.target_date) if g.target_date else None,
                "target_amount_bam": float(g.target_amount_bam)
                if g.target_amount_bam is not None
                else None,
                "monthly_saving_bam": float(g.monthly_saving_bam)
                if g.monthly_saving_bam is not None
                else None,
            }
            for g in goals
        ],
        "scheduled_body_events": nearby_events[:20],
    }


def _proposal_signals(current: dict, previous: dict) -> dict:
    reasons: list[str] = []
    reps_change = _pct(current["total_reps"], previous["total_reps"])
    minutes_change = _pct(current["active_minutes"], previous["active_minutes"])

    if current["workouts"] >= _MIN_SESSIONS_FOR_TREND:
        if reps_change is not None and reps_change <= _DECLINE_PCT:
            reasons.append(f"reps down {reps_change}% vs previous window")
        elif (
            reps_change is not None
            and abs(reps_change) <= _PLATEAU_PCT
            and current["total_reps"] > 0
        ):
            reasons.append("reps plateaued while training regularly")
        if reps_change is not None and reps_change >= _RISE_PCT:
            reasons.append(f"reps up {reps_change}% — progression candidate")
    if current["skipped"] >= 2:
        reasons.append(f"{current['skipped']} skipped/zero sessions")
    for key, bucket in current["per_template"].items():
        if bucket["sessions"] < _MIN_SESSIONS_FOR_TREND:
            continue
        prev_bucket = previous["per_template"].get(key)
        if not prev_bucket or not prev_bucket["reps"]:
            continue
        change = _pct(bucket["reps"], prev_bucket["reps"])
        if change is not None and (change <= _DECLINE_PCT or abs(change) <= _PLATEAU_PCT):
            reasons.append(f"'{bucket['name']}' trend {change}% over repeated sessions")
    if current["workouts"] == 0 and previous["workouts"] >= 3:
        reasons.append("no workouts in current window after an active previous one")

    return {
        "trigger": bool(reasons),
        "reasons": reasons,
        "workouts_change_pct": _pct(current["workouts"], previous["workouts"]),
        "reps_change_pct": reps_change,
        "minutes_change_pct": minutes_change,
    }


async def _monthly_web(session: AsyncSession, agent, facts: dict) -> list[dict]:
    """Ask the agent whether general web context would help this month.

    At most 2 queries, generic ones only; no queries, no search. Any
    failure returns [] so the monthly review never depends on the web.
    """
    try:
        run = await AgentEngine(session).run_agent(
            agent.slug,
            {"cadence": "monthly", "facts": facts},
            triggered_by="cron",
            task="body_research",
            json_mode=True,
        )
        raw = json.loads((run.output_data or {}).get("result") or "")
        queries = research.parse_queries(raw.get("queries") if isinstance(raw, dict) else None)[:2]
        return await research.search(session, queries) if queries else []
    except Exception:
        logger.exception("Body monthly web research failed")
        return []


async def run_body_review(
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
    facts = await collect_body_facts(
        session, period_start, period_end, previous_start, previous_end
    )
    current = facts["current"]
    if current["workouts"] == 0 and current["food_entries"] == 0:
        return {"outcome": "no_data", "period": [str(period_start), str(period_end)]}

    agent = await find_body_agent(session)
    if agent is None:
        return {"outcome": "no_agent"}

    doc = await documents.get_document(session, "body")
    input_data: dict = {
        "cadence": cadence,
        "period": {"start": str(period_start), "end": str(period_end)},
        "facts": facts,
        "previous_document": (documents.document_excerpt(doc.content_md, 12000) if doc else ""),
    }
    # Monthly only: general web context for this month's training types.
    # The agent words at most 2 queries; research enforces privacy and
    # the daily provider limits, and any failure leaves the review as it was.
    if cadence == "monthly" and await research.is_connected(session):
        web_results = await _monthly_web(session, agent, facts)
        if web_results:
            input_data["web_results"] = web_results
    run = await AgentEngine(session).run_agent(
        agent.slug,
        input_data,
        triggered_by="cron",
        task="body_review",
        json_mode=True,
    )
    try:
        out = BodyReviewOut.model_validate(
            json.loads((run.output_data or {}).get("result") or "")
        )
    except (ValueError, ValidationError) as exc:
        raise ValueError(f"Invalid body review response: {exc}") from exc

    heading = f"{cadence.replace('_', ' ').title()} review — {period_start} to {period_end}"
    doc, revision = await documents.append_document_section(
        session,
        domain="body",
        title=BODY_DOCUMENT_TITLE,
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
        domain="body",
        agent_id=agent.id,
        run_id=run.id,
        title=out.title or heading,
        summary=out.summary,
        priority=out.priority,
        payload={
            "kind": "body_review",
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


async def _persist_proposal(session, agent, run, report_id, raw: RawProposal) -> str:
    from app.models.agent_proposal import AgentProposal

    if raw.kind == "question":
        question = str(raw.payload.get("question") or raw.rationale).strip()
        if not question:
            raise ValueError("question proposal without a question")
        proposal = AgentProposal(
            domain="body",
            agent_id=agent.id,
            run_id=run.id,
            report_id=report_id,
            kind="question",
            title=raw.title,
            rationale=raw.rationale,
            payload={"question": question[:1000]},
            status="pending",
        )
    elif raw.kind == "workout_create":
        validated = TemplateCreate.model_validate(raw.payload)
        proposal = AgentProposal(
            domain="body",
            agent_id=agent.id,
            run_id=run.id,
            report_id=report_id,
            kind="workout_create",
            title=raw.title,
            rationale=raw.rationale,
            payload=validated.model_dump(mode="json"),
            status="pending",
        )
    elif raw.kind == "workout_update":
        if not raw.template_id:
            raise ValueError("workout_update without template_id")
        try:
            template_uuid = UUID(str(raw.template_id))
        except ValueError as exc:
            raise ValueError(f"invalid template_id '{raw.template_id}'") from exc
        template = await workouts_service.get_template(session, template_uuid)
        validated = TemplateUpdate.model_validate(raw.payload)
        snapshot = template_snapshot(template)
        comparable = dict(snapshot)
        comparable["exercises"] = [
            {k: v for k, v in exercise.items() if k != "name"}
            for exercise in snapshot["exercises"]
        ]
        if validated.model_dump(mode="json") == comparable:
            raise ValueError("workout_update does not change anything")
        proposal = AgentProposal(
            domain="body",
            agent_id=agent.id,
            run_id=run.id,
            report_id=report_id,
            kind="workout_update",
            title=raw.title,
            rationale=raw.rationale,
            payload=validated.model_dump(mode="json"),
            base_template_id=template.id,
            base_snapshot=snapshot,
            status="pending",
        )
    else:
        raise ValueError(f"unknown proposal kind '{raw.kind}'")

    session.add(proposal)
    await session.commit()
    await session.refresh(proposal)
    return str(proposal.id)


async def run_body_proposal_review(
    session: AsyncSession,
    *,
    period_start: date,
    period_end: date,
    job_run_id=None,
) -> dict:
    span = (period_end - period_start).days + 1
    previous_end = period_start - timedelta(days=1)
    previous_start = previous_end - timedelta(days=span - 1)
    facts = await collect_body_facts(
        session, period_start, period_end, previous_start, previous_end
    )
    signals = _proposal_signals(facts["current"], facts["previous"])
    if not signals["trigger"]:
        return {"outcome": "no_signal", "signals": signals}

    agent = await find_body_agent(session)
    if agent is None:
        return {"outcome": "no_agent", "signals": signals}

    doc = await documents.get_document(session, "body")
    run = await AgentEngine(session).run_agent(
        agent.slug,
        {
            "period": {"start": str(period_start), "end": str(period_end)},
            "signals": signals,
            "facts": facts,
            "previous_document": (documents.document_excerpt(doc.content_md, 12000) if doc else ""),
        },
        triggered_by="cron",
        task="body_proposal_review",
        json_mode=True,
    )
    try:
        out = BodyProposalReviewOut.model_validate(
            json.loads((run.output_data or {}).get("result") or "")
        )
    except (ValueError, ValidationError) as exc:
        raise ValueError(f"Invalid proposal review response: {exc}") from exc

    report = None
    if out.should_propose or out.notify or out.questions:
        report = await create_report(
            session,
            domain="body",
            agent_id=agent.id,
            run_id=run.id,
            title="Body proposal review",
            summary=out.summary,
            priority=out.priority,
            payload={
                "kind": "body_proposal_review",
                "period_start": str(period_start),
                "period_end": str(period_end),
                "signals": signals,
            },
        )

    proposal_ids: list[str] = []
    invalid: list[str] = []
    raw_proposals = list(out.proposals)
    for question in out.questions:
        raw_proposals.append(
            RawProposal(
                kind="question",
                title="Question from your coach",
                rationale=out.summary,
                payload={"question": question},
            )
        )
    if out.should_propose:
        for raw in raw_proposals:
            try:
                proposal_ids.append(
                    await _persist_proposal(
                        session, agent, run, report.id if report else None, raw
                    )
                )
            except Exception as exc:  # invalid agent payload: skip, record why
                invalid.append(f"{raw.kind}: {exc}")

    return {
        "outcome": "done" if (proposal_ids or report) else "no_proposal",
        "agent_run_id": str(run.id),
        "report_id": str(report.id) if report else None,
        "proposal_ids": proposal_ids,
        "invalid_proposals": invalid,
        "signals": signals,
    }


class BodyOpinionOut(BaseModel):
    summary: str = Field(min_length=1)
    priority: int = Field(default=3, ge=1, le=3)
    notify: bool = False
    observations: list[str] = Field(default_factory=list)


async def run_body_opinion_review(
    session: AsyncSession,
    *,
    period_start: date,
    period_end: date,
    job_run_id=None,
) -> dict:
    """Lightweight opinion pass over computed body facts + document."""
    span = (period_end - period_start).days + 1
    previous_end = period_start - timedelta(days=1)
    previous_start = previous_end - timedelta(days=span - 1)
    facts = await collect_body_facts(
        session, period_start, period_end, previous_start, previous_end
    )
    current = facts["current"]
    if current["workouts"] == 0 and current["food_entries"] == 0:
        return {"outcome": "no_data", "period": [str(period_start), str(period_end)]}

    agent = await find_body_agent(session)
    if agent is None:
        return {"outcome": "no_agent"}

    doc = await documents.get_document(session, "body")
    run = await AgentEngine(session).run_agent(
        agent.slug,
        {
            "period": {"start": str(period_start), "end": str(period_end)},
            "facts": facts,
            "previous_document": (documents.document_excerpt(doc.content_md, 12000) if doc else ""),
        },
        triggered_by="cron",
        task="body_opinion",
        json_mode=True,
    )
    try:
        out = BodyOpinionOut.model_validate(
            json.loads((run.output_data or {}).get("result") or "")
        )
    except (ValueError, ValidationError) as exc:
        raise ValueError(f"Invalid body opinion response: {exc}") from exc

    report = None
    if out.notify or out.observations:
        report = await create_report(
            session,
            domain="body",
            agent_id=agent.id,
            run_id=run.id,
            title="Body opinion",
            summary=out.summary,
            priority=out.priority,
            payload={
                "kind": "body_opinion",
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
