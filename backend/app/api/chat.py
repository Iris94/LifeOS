import asyncio
import json
import logging
import re
from collections.abc import Awaitable, Callable
from datetime import date
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.responses import StreamingResponse

from app.core.database import get_db
from app.models.agent import Agent
from app.models.agent_proposal import AgentProposal
from app.models.chat_pending_action import ChatPendingAction
from app.models.schemas import (
    CarExtractOut,
    ChatActionOut,
    ChatConversationOut,
    ChatMessageOut,
    ChatRequest,
    ChatResponse,
    ChatSegment,
    GoalCreate,
    GoalUpdate,
    HuntCreate,
    HuntUpdate,
    ProjectCreate,
    ProjectUpdate,
    ScheduleExtractOut,
    TemplateCreate,
    TransactionCreate,
)
from app.services import chat_history, documents, neuro, research
from app.services.agent_engine import (
    AgentEngine,
    AgentEngineError,
    AgentInactiveError,
    AgentNotFoundError,
    find_domain_agent,
)
from app.services.body.errors import BodyNotFoundError, BodyValidationError
from app.services.body.exercises import catalogue_for_agent, catalogue_ids
from app.services.car.errors import CarNotFoundError, CarValidationError
from app.services.finances.errors import FinanceValidationError
from app.services.car.vehicles import list_entries, list_vehicles
from app.services.chat_routing import (
    actionable_tied_domains,
    names_project,
    route_domain,
    tied_domains,
)
from app.services.finances.dates import local_today
from app.services.goals.goals import create_goal, delete_goal, list_goals, set_status, update_goal
from app.services.llm_router import LLMRouterError
from app.services.orchestrator import actions as orchestrator_actions
from app.services.hunt.errors import HuntValidationError
from app.services.projects.errors import ProjectBusyError, ProjectValidationError
from app.services.proposals import (
    ProposalNotFoundError,
    ProposalStateError,
    get_proposal,
    revise_proposal,
)
from app.services.schedule.errors import ScheduleValidationError
from app.services.schedule.schedule import apply_actions, list_events, list_notes

logger = logging.getLogger(__name__)

router = APIRouter(tags=["chat"])

NEURO_SLUG = "neuro"
MEMORY_CONTEXT_MAX_CHARS = 12000
# Delegated turns get a pruned Neuro context (F6): shortened memory,
# only the routed domain's document, no memory notes, shorter thread.
DELEGATED_MEMORY_CONTEXT_MAX_CHARS = 6000
DELEGATED_RECENT_LIMIT = 10
SUBAGENT_SUMMARY_MAX_WORDS = 120


class GoalExtractOut(BaseModel):
    is_goal: bool = False
    requires_confirmation: bool = False
    reply: str = Field(min_length=1)
    goal: GoalCreate | None = None
    # Lifecycle action on an existing goal (chat parity with the Goals
    # page buttons): complete | failed | extend | delete | null.
    action: str | None = None
    new_target_date: date | None = None
    goal_id: str | None = None


class ClarifyAnswerOut(BaseModel):
    reply: str = Field(min_length=1)
    rule: str | None = None
    playbook_amendment: str | None = None


class FinanceActionIn(BaseModel):
    action: str = "create_transaction"
    transaction: "TransactionCreate | None" = None
    transaction_id: str | None = None
    fields: dict | None = None
    status: str | None = None
    at: str | None = None


class FinanceExtractOut(BaseModel):
    reply: str = Field(min_length=1)
    requires_confirmation: bool = False
    actions: list[FinanceActionIn] = Field(default_factory=list)


class BodyActionIn(BaseModel):
    action: str = ""
    text: str | None = None
    template_id: str | None = None
    log_id: str | None = None
    entry_id: str | None = None
    fields: dict | None = None
    performed_on: str | None = None
    exercises: list | None = None
    duration_sec: int | None = None
    notes: str | None = None
    template: "TemplateCreate | None" = None


class BodyExtractOut(BaseModel):
    reply: str = Field(min_length=1)
    requires_confirmation: bool = False
    actions: list[BodyActionIn] = Field(default_factory=list)


class ProjectActionIn(BaseModel):
    action: str
    project_id: str | None = None
    fields: dict | None = None
    request: str | None = None


class ProjectExtractOut(BaseModel):
    reply: str = Field(min_length=1)
    requires_confirmation: bool = False
    actions: list[ProjectActionIn] = Field(default_factory=list, max_length=10)


class HuntActionIn(BaseModel):
    action: str
    hunt_id: str | None = None
    fields: dict | None = None


class HuntExtractOut(BaseModel):
    reply: str = Field(min_length=1)
    requires_confirmation: bool = False
    actions: list[HuntActionIn] = Field(default_factory=list, max_length=10)


class ProposalModifyOut(BaseModel):
    reply: str = Field(min_length=1)
    title: str | None = None
    rationale: str | None = None
    payload: dict = Field(default_factory=dict)


async def _recent(
    session: AsyncSession,
    slug: str,
    limit: int = 20,
    conversation_id: UUID | None = None,
) -> list[dict]:
    return [
        {"role": m.role, "text": m.text}
        for m in await chat_history.recent_messages(
            session, slug, limit=limit, conversation_id=conversation_id
        )
    ]


async def _record_turn(
    session: AsyncSession,
    slug: str,
    user_text: str,
    reply: str,
    run_id: UUID | None,
    *,
    subagent_summary: str | None = None,
    conversation_id: UUID | None = None,
) -> tuple[UUID, UUID]:
    user_msg = await chat_history.record_message(
        session, agent_slug=slug, role="user", text=user_text, run_id=run_id,
        conversation_id=conversation_id,
    )
    assistant_msg = await chat_history.record_message(
        session,
        agent_slug=slug,
        role="assistant",
        text=reply,
        run_id=run_id,
        subagent_summary=subagent_summary,
        conversation_id=conversation_id,
    )
    return user_msg.id, assistant_msg.id


def _cap_words(text: str, limit: int = SUBAGENT_SUMMARY_MAX_WORDS) -> str:
    words = text.split()
    if len(words) <= limit:
        return text.strip()
    return " ".join(words[:limit]).rstrip() + "…"


def _roll_forward(day: date, today: date) -> date:
    """Next occurrence of month/day on or after today. The extract
    contracts already tell the model never to return a past date for a
    new goal/event, but Python enforces it: a stated "20 February"
    without a usable year must land on the next 20 February, not in a
    past February nobody will ever open again."""
    while day < today:
        try:
            day = day.replace(year=day.year + 1)
        except ValueError:  # 29 February in a non-leap year
            day = day.replace(year=day.year + 1, day=28)
    return day


async def _ensure_goal_savings(session: AsyncSession) -> None:
    """Refresh money-goal estimates and create this month's planned
    savings row right away. The same helpers run in the finance daily
    job; calling them on apply keeps the row from depending on the
    scheduler having run (it is off by default locally). Idempotent:
    the [goal:<id>:<period>] marker prevents duplicates."""
    from app.services.finances.links import create_monthly_goal_savings
    from app.services.goals.goals import refresh_goal_estimates

    today = local_today()
    await refresh_goal_estimates(session, today)
    await create_monthly_goal_savings(session, today)


async def _domain_input(
    session: AsyncSession, agent: Agent, message: str, *, recent_limit: int = 20
) -> tuple[dict, dict, int | None]:
    """Base worker-chat input: message + own domain document excerpt +
    own recent thread. Shared by direct worker chat and delegation."""
    input_data: dict = {"message": message}
    slim: dict = {"message": message, "agent": agent.slug, "domain": agent.domain}
    doc_version = None
    if agent.domain:
        doc = await documents.get_document(session, agent.domain)
        if doc is not None and doc.content_md.strip():
            doc_version = doc.version
            input_data["domain_document"] = {
                "domain": doc.domain,
                "title": doc.title,
                "version": doc.version,
                "content": documents.document_excerpt(doc.content_md),
            }
    input_data["recent_messages"] = await _recent(session, agent.slug, limit=recent_limit)
    slim["recent_messages"] = len(input_data["recent_messages"])
    slim["domain_doc_version"] = doc_version
    live = await _live_facts(session, agent.domain or "")
    if live:
        input_data["live_facts"] = live
    if agent.domain:
        from app.services import inbox as inbox_service

        facts = await inbox_service.unread(session, agent.domain)
        if facts:
            input_data["inbox_facts"] = facts
    return input_data, slim, doc_version


async def _live_facts(session: AsyncSession, domain: str) -> dict:
    """Fresh computed facts for summarising domains (body/finances),
    whose chat turns otherwise read only the last job's MD excerpt.
    Extract domains (goals/schedule/car) already receive live entity
    lists in their turn builders. Fail-soft: any error returns {} so a
    fact lookup can never break the chat turn. Phase 2 stopgap; the
    agent_inbox table (AGENT_UNIFORMITY phase 3) generalises this."""
    try:
        if domain == "body":
            from app.services.finances.links import list_domain_entries

            rows = await list_domain_entries(session, "body")
            tagged = [
                {
                    "title": row.get("title"),
                    # transactions_out emits amount/at (not amount_bam/occurred_at)
                    "amount_bam": (
                        float(row["amount"])
                        if row.get("amount") is not None
                        else None
                    ),
                    "type": row.get("type"),
                    "status": row.get("status"),
                    "occurred_at": str(row.get("at")),
                }
                for row in rows[:10]
                if isinstance(row, dict)
            ]
            today = local_today()
            events = sorted(
                (
                    event
                    for event in await list_events(session)
                    if event.domain == "body" and event.event_date >= today
                ),
                key=lambda event: event.event_date,
            )[:5]
            return {
                "tagged_finances_this_month": tagged,
                "upcoming_tagged_events": [
                    {"title": event.title, "date": str(event.event_date)}
                    for event in events
                ],
            }
        if domain == "finances":
            from app.services.finances.stats import get_overview

            overview = await get_overview(session, local_today())
            facts = json.loads(
                json.dumps(overview.get("facts") or {}, default=str)
            )
            today = local_today()
            events = sorted(
                (
                    event
                    for event in await list_events(session)
                    if event.amount_bam is not None and event.event_date >= today
                ),
                key=lambda event: event.event_date,
            )[:10]
            return {
                "month_facts": facts,
                "planned_savings": [
                    {
                        "title": row.get("title"),
                        "amount_bam": (
                            float(row["amount"])
                            if isinstance(row, dict) and row.get("amount") is not None
                            else None
                        ),
                    }
                    for row in overview.get("savings_planned", [])[:5]
                    if isinstance(row, dict)
                ],
                "upcoming_amount_events": [
                    {
                        "title": event.title,
                        "date": str(event.event_date),
                        "amount_bam": float(event.amount_bam),
                    }
                    for event in events
                ],
            }
        if domain == "projects":
            from app.services.projects.projects import (
                is_working,
                latest_published,
                list_projects,
                project_documents,
            )

            rows = []
            for project in await list_projects(session):
                if project.status == "done":
                    continue
                documents = await project_documents(session, project.id)
                waiting = next(
                    (doc for doc in documents if doc.status == "pending"), None
                )
                latest = latest_published(documents)
                rows.append(
                    {
                        "title": project.title,
                        "status": project.status,
                        "repo_full_name": project.repo_full_name,
                        "working": is_working(project),
                        "work_note": project.work_note or None,
                        "waiting_version": (
                            {"title": waiting.title, "mode": waiting.mode}
                            if waiting
                            else None
                        ),
                        "latest_version": latest.version if latest else None,
                    }
                )
            return {"projects": rows[:10]}
        if domain == "hunt":
            from app.services.hunt.hunts import hunt_facts, list_hunts

            today = local_today()
            rows = [
                await hunt_facts(session, hunt, today)
                for hunt in await list_hunts(session)
                if hunt.status == "active"
            ]
            return {"hunts": rows[:10]}
    except Exception:
        logger.warning("Live facts for %s failed", domain, exc_info=True)
    return {}


async def _goal_extract_turn(
    session: AsyncSession,
    engine: AgentEngine,
    agent: Agent,
    message: str,
    *,
    triggered_by: str,
    apply: bool = True,
    recent_override: list[dict] | None = None,
) -> tuple[GoalExtractOut, object, bool]:
    """One goal_extract turn; saves a stated new goal through create_goal.
    Returns (parsed output, run, whether a goal was created)."""
    input_data, slim, _doc_version = await _domain_input(session, agent, message)
    if recent_override is not None:
        # Delegated turns see the Neuro conversation, not only the
        # worker's own one-sided thread: a confirmation ("potvrđujem")
        # or a follow-up ("odvoji 50") carries none of the facts the
        # first message stated, and they must not be lost.
        input_data["recent_messages"] = recent_override
        slim["recent_messages"] = len(recent_override)
    input_data["current_date"] = local_today().isoformat()
    open_goal_rows = [
        goal
        for goal in await list_goals(session)
        if goal.status in ("active", "extended")
    ]
    input_data["open_goals"] = [goal.title for goal in open_goal_rows]
    slim["task"] = "goal_extract"
    slim["open_goals"] = len(input_data["open_goals"])
    run = await engine.run_agent(
        agent.slug,
        input_data,
        triggered_by=triggered_by,
        task="goal_extract",
        json_mode=True,
        persist_input=slim,
    )
    try:
        out = GoalExtractOut.model_validate(
            json.loads((run.output_data or {}).get("result") or "")
        )
    except (ValueError, ValidationError) as exc:
        raise ValueError(f"Agent returned an invalid reply: {exc}") from exc
    created = False
    if out.goal is not None and out.goal.target_date is not None:
        out.goal.target_date = _roll_forward(out.goal.target_date, local_today())
    if out.action in ("complete", "failed", "extend", "delete"):
        # Lifecycle parity with the Goals page buttons, via the same
        # set_status/delete services. Resolve by id or stated title.
        existing = next(
            (
                goal
                for goal in open_goal_rows
                if (out.goal_id and str(goal.id) == out.goal_id)
                or (
                    out.goal is not None
                    and goal.title.strip().lower() == out.goal.title.strip().lower()
                )
            ),
            None,
        )
        if existing is not None:
            out.goal_id = str(existing.id)
            if apply:
                if out.action == "delete":
                    await delete_goal(session, existing.id)
                elif out.action == "extend":
                    new_date = (
                        _roll_forward(out.new_target_date, local_today())
                        if out.new_target_date is not None
                        else None
                    )
                    await set_status(
                        session, existing.id, status="extended", target_date=new_date
                    )
                else:
                    await set_status(
                        session,
                        existing.id,
                        status="completed" if out.action == "complete" else "failed",
                    )
            out.is_goal = False
            out.goal = None
    if out.is_goal and out.goal is not None:
        existing = next(
            (
                goal
                for goal in open_goal_rows
                if goal.title.strip().lower() == out.goal.title.strip().lower()
            ),
            None,
        )
        if existing is not None:
            # Confirmation/follow-up turn for a goal that already exists
            # (often created bare, without amount/date): never duplicate
            # it — fill only the fields it is still missing, under the
            # same confirmation policy as a direct apply, and plan the
            # savings row once an amount is known.
            updates: dict = {}
            if existing.target_amount_bam is None and out.goal.target_amount_bam is not None:
                updates["target_amount_bam"] = out.goal.target_amount_bam
            if existing.target_date is None and out.goal.target_date is not None:
                updates["target_date"] = out.goal.target_date
            if existing.domain is None and out.goal.domain is not None:
                updates["domain"] = out.goal.domain
            if updates and (apply or not out.requires_confirmation):
                await update_goal(session, existing.id, GoalUpdate(**updates))
                if existing.target_amount_bam is not None or "target_amount_bam" in updates:
                    await _ensure_goal_savings(session)
            out.is_goal = False
            out.goal = None
        elif apply:
            await create_goal(session, out.goal)
            created = True
            if out.goal.target_amount_bam is not None:
                await _ensure_goal_savings(session)
    return out, run, created


async def _schedule_extract_turn(
    session: AsyncSession,
    engine: AgentEngine,
    agent: Agent,
    message: str,
    *,
    triggered_by: str,
    apply: bool = True,
    recent_override: list[dict] | None = None,
) -> tuple[ScheduleExtractOut, object, int]:
    """One schedule_extract turn; Herald's intents are validated and
    applied through apply_actions. Returns (output, run, applied count)."""
    input_data, slim, _doc_version = await _domain_input(session, agent, message)
    if recent_override is not None:
        input_data["recent_messages"] = recent_override
        slim["recent_messages"] = len(recent_override)
    input_data["current_date"] = local_today().isoformat()
    input_data["events"] = [
        {"id": str(e.id), "title": e.title, "date": str(e.event_date), "yearly": e.yearly}
        for e in await list_events(session)
    ]
    input_data["notes"] = [
        {"id": str(n.id), "text": n.text, "done": n.done}
        for n in await list_notes(session)
        if not n.done
    ]
    slim["task"] = "schedule_extract"
    run = await engine.run_agent(
        agent.slug,
        input_data,
        triggered_by=triggered_by,
        task="schedule_extract",
        json_mode=True,
        persist_input=slim,
    )
    try:
        out = ScheduleExtractOut.model_validate(
            json.loads((run.output_data or {}).get("result") or "")
        )
    except (ValueError, ValidationError) as exc:
        raise ValueError(f"Agent returned an invalid reply: {exc}") from exc
    # A one-off event dated in the past (the stated year already went
    # by) would silently land in a month nobody opens: roll it to its
    # next occurrence. Yearly occasions keep their month/day and roll
    # on the calendar by themselves.
    today = local_today()
    for action in out.actions:
        if (
            action.action == "create_event"
            and action.event is not None
            and not action.event.yearly
        ):
            action.event.event_date = _roll_forward(action.event.event_date, today)
    applied = 0
    if apply:
        applied = await apply_actions(
            session, [a.model_dump(mode="json") for a in out.actions]
        )
    return out, run, applied


def _car_action_items(agent: Agent, out: CarExtractOut, vehicles_by_id: dict) -> list[dict]:
    items = []
    for action in out.actions:
        vehicle = vehicles_by_id.get(str(action.vehicle_id)) if action.vehicle_id else None
        label = (
            f"{vehicle['make']} {vehicle['model']}" if vehicle else "Vehicle"
        )
        if action.action == "update_vehicle":
            items.append(
                {
                    "agent_slug": agent.slug,
                    "domain": "car",
                    "kind": "update_vehicle",
                    "title": f"Update vehicle: {label}",
                    "payload": {
                        "vehicle_id": str(action.vehicle_id),
                        "fields": action.fields or {},
                    },
                }
            )
        elif action.action == "create_vehicle" and action.vehicle is not None:
            items.append(
                {
                    "agent_slug": agent.slug,
                    "domain": "car",
                    "kind": "create_vehicle",
                    "title": f"Add vehicle: {action.vehicle.make} {action.vehicle.model}",
                    "payload": {"vehicle": action.vehicle.model_dump(mode="json")},
                }
            )
        elif action.action == "delete_vehicle" and action.vehicle_id:
            items.append(
                {
                    "agent_slug": agent.slug,
                    "domain": "car",
                    "kind": "delete_vehicle",
                    "title": f"Delete vehicle: {label}",
                    "payload": {"vehicle_id": str(action.vehicle_id)},
                }
            )
        elif action.action == "create_entry" and action.vehicle_id:
            items.append(
                {
                    "agent_slug": agent.slug,
                    "domain": "car",
                    "kind": "create_entry",
                    "title": f"Car entry: {label}",
                    "payload": {
                        "vehicle_id": str(action.vehicle_id),
                        "kind": action.kind or "note",
                        "mileage_km": action.mileage_km,
                        "occurred_on": str(action.occurred_on) if action.occurred_on else None,
                        "text": action.text or "",
                    },
                }
            )
        elif action.action == "delete_entry" and action.entry_id:
            items.append(
                {
                    "agent_slug": agent.slug,
                    "domain": "car",
                    "kind": "delete_entry",
                    "title": f"Delete car entry: {label}",
                    "payload": {"entry_id": str(action.entry_id)},
                }
            )
        elif action.action == "create_mileage_entry" and action.vehicle_id:
            items.append(
                {
                    "agent_slug": agent.slug,
                    "domain": "car",
                    "kind": "create_mileage_entry",
                    "title": f"Mileage entry: {label}",
                    "payload": {
                        "vehicle_id": str(action.vehicle_id),
                        "mileage_km": action.mileage_km,
                        "occurred_on": str(action.occurred_on) if action.occurred_on else None,
                        "text": action.text or "",
                    },
                }
            )
    return items


async def _car_extract_turn(
    session: AsyncSession,
    engine: AgentEngine,
    agent: Agent,
    message: str,
    *,
    triggered_by: str,
    apply: bool = True,
    recent_override: list[dict] | None = None,
) -> tuple[CarExtractOut, object, int, list[dict]]:
    """One car_extract turn (returns parsed output plus normalized items)."""
    input_data, slim, _doc_version = await _domain_input(session, agent, message)
    if recent_override is not None:
        input_data["recent_messages"] = recent_override
        slim["recent_messages"] = len(recent_override)
    vehicles_by_id: dict[str, dict] = {}
    vehicles = []
    for vehicle in await list_vehicles(session):
        entries = await list_entries(session, vehicle.id)
        readings = [e for e in entries if e.kind == "mileage" and e.mileage_km is not None]
        current_km = readings[-1].mileage_km if readings else vehicle.initial_mileage_km
        item = {
            "id": str(vehicle.id),
            "make": vehicle.make,
            "model": vehicle.model,
            "year": vehicle.year,
            "vin": vehicle.vin,
            "plates": vehicle.plates,
            "current_km": current_km,
            "initial_mileage_km": vehicle.initial_mileage_km,
            "next_service_km": vehicle.next_service_km,
            "registration_expires": str(vehicle.registration_expires)
            if vehicle.registration_expires
            else None,
            "purchase_date": str(vehicle.purchase_date) if vehicle.purchase_date else None,
        }
        vehicles.append(item)
        vehicles_by_id[item["id"]] = item
    input_data["vehicles"] = vehicles
    input_data["current_date"] = local_today().isoformat()
    slim["task"] = "car_extract"
    slim["vehicles"] = len(vehicles)
    run = await engine.run_agent(
        agent.slug,
        input_data,
        triggered_by=triggered_by,
        task="car_extract",
        json_mode=True,
        persist_input=slim,
    )
    try:
        out = CarExtractOut.model_validate(
            json.loads((run.output_data or {}).get("result") or "")
        )
    except (ValueError, ValidationError) as exc:
        raise ValueError(f"Agent returned an invalid reply: {exc}") from exc
    items = _car_action_items(agent, out, vehicles_by_id)
    if out.actions and not items:
        # Never let the reply claim a change the builder dropped.
        out.reply = (
            out.reply.rstrip()
            + "\n\nNote: I could not apply that change because required "
            "details were missing or unrecognised — please retry."
        )
    applied = 0
    if apply and items:
        applied, _ids = await orchestrator_actions.apply_items(session, items)
    return out, run, applied, items


_ACTION_VERBS = (
    "dodaj", "upiši", "upisi", "zabilježi", "zabiljezi", "napravi",
    "kreiraj", "platio", "plati", "odradio", "pojeo", "popio",
    "odvoji", "sačuvaj", "sacuvaj", "loguj", "evidentiraj",
)
# A turn that may design a new workout gets the full exercise catalogue
# in its input (food-only turns skip the ~55k chars). Matched over the
# current message plus the recent exchange, so a short "create it"
# after a planning discussion still counts.
_WORKOUT_DESIGN_RE = re.compile(
    r"trenin|train|workout|vježb|exercise|plan i program|training plan|workout plan|"
    r"(?:kreiraj|napravi|sastavi|sklopi|dizajnir\w*|create|design|build|make)"
    r"[^.!?\n]{0,40}(?:plan|program|workout|trening|training)",
    re.IGNORECASE,
)
_QUESTION_STARTERS = (
    "kako", "šta", "sta", "koliko", "kada", "zašto", "zasto", "je li",
    "da li", "možeš li", "mozes li", "smiješ li", "have", "how", "what",
    "when", "why", "can you", "should i",
)


def _looks_like_question(message: str) -> bool:
    """Pure information request (no action verb): extract attempts on
    these only burn a second LLM call on the summary fallback when the
    model answers prose. Imperative-flavoured questions still extract."""
    text = message.strip().lower()
    if any(verb in text for verb in _ACTION_VERBS):
        return False
    return text.endswith("?") or text.startswith(_QUESTION_STARTERS)


async def _finance_extract_turn(
    session: AsyncSession,
    engine: AgentEngine,
    agent: Agent,
    message: str,
    *,
    triggered_by: str,
    apply: bool = True,
    recent_override: list[dict] | None = None,
) -> tuple[FinanceExtractOut, object, int, list[dict]]:
    """One finance_extract turn; validated intents only ever reach
    apply_items (money policy lives in orchestrator/actions.decide)."""
    input_data, slim, _doc_version = await _domain_input(session, agent, message)
    if recent_override is not None:
        input_data["recent_messages"] = recent_override
        slim["recent_messages"] = len(recent_override)
    input_data["current_date"] = local_today().isoformat()
    from app.services.projects.projects import list_projects

    projects = [
        {"id": str(row.id), "title": row.title}
        for row in await list_projects(session)
        if row.status != "done"
    ]
    if projects:
        input_data["projects"] = projects
    slim["task"] = "finance_extract"
    run = await engine.run_agent(
        agent.slug,
        input_data,
        triggered_by=triggered_by,
        task="finance_extract",
        json_mode=True,
        persist_input=slim,
    )
    try:
        out = FinanceExtractOut.model_validate(
            json.loads((run.output_data or {}).get("result") or "")
        )
    except (ValueError, ValidationError) as exc:
        raise ValueError(f"Agent returned an invalid reply: {exc}") from exc
    items: list[dict] = []
    for action in out.actions:
        if action.action not in (
            "create_transaction",
            "update_transaction",
            "delete_transaction",
            "set_transaction_status",
            "",
        ):
            raise ValueError(f"Unknown finance action '{action.action}'")
        if action.action == "create_transaction" and action.transaction is not None:
            if str(action.transaction.project_id) not in {row["id"] for row in projects}:
                action.transaction.project_id = None
            items.append(
                {
                    "agent_slug": agent.slug,
                    "domain": "finances",
                    "kind": "create_transaction",
                    "payload": action.transaction.model_dump(mode="json"),
                }
            )
        elif action.action == "update_transaction" and action.transaction_id:
            items.append(
                {
                    "agent_slug": agent.slug,
                    "domain": "finances",
                    "kind": "update_transaction",
                    "payload": {
                        "transaction_id": action.transaction_id,
                        "fields": action.fields or {},
                    },
                }
            )
        elif action.action == "delete_transaction" and action.transaction_id:
            items.append(
                {
                    "agent_slug": agent.slug,
                    "domain": "finances",
                    "kind": "delete_transaction",
                    "payload": {"transaction_id": action.transaction_id},
                }
            )
        elif action.action == "set_transaction_status" and action.transaction_id and action.status:
            items.append(
                {
                    "agent_slug": agent.slug,
                    "domain": "finances",
                    "kind": "set_transaction_status",
                    "payload": {
                        "transaction_id": action.transaction_id,
                        "status": action.status,
                        "at": action.at,
                    },
                }
            )
    applied = 0
    if apply and items:
        applied, _ids = await orchestrator_actions.apply_items(session, items)
    return out, run, applied, items


async def _propose_workout_create(
    session: AsyncSession, agent: Agent, run, template_payload: dict, rationale: str
) -> str | None:
    """An agent-designed template from chat becomes a pending
    workout_create proposal — the user accepts, rejects or modifies it
    (Modify reopens the chat revision flow) — never a live template.
    Accepting applies it through the body services like every other
    proposal. Fail-soft: an invalid payload proposes nothing."""
    try:
        validated = TemplateCreate.model_validate(template_payload)
    except ValidationError as exc:
        logger.warning("Chat workout proposal dropped (invalid payload): %s", exc)
        return None
    proposal = AgentProposal(
        domain="body",
        agent_id=agent.id,
        run_id=run.id,
        kind="workout_create",
        title=validated.name,
        rationale=(rationale or "").strip()[:2000],
        payload=validated.model_dump(mode="json"),
        status="pending",
    )
    session.add(proposal)
    await session.commit()
    await session.refresh(proposal)
    return str(proposal.id)


async def _split_workout_creates(
    session: AsyncSession, agent: Agent, run, items: list[dict], rationale: str
) -> tuple[list[dict], list[str]]:
    """Split extracted items into proposal-bound create_template items
    and everything else (which keeps the normal apply/confirm policy)."""
    rest: list[dict] = []
    proposal_ids: list[str] = []
    for item in items:
        if item.get("kind") == "create_template":
            proposal_id = await _propose_workout_create(
                session, agent, run, item.get("payload") or {}, rationale
            )
            if proposal_id:
                proposal_ids.append(proposal_id)
        else:
            rest.append(item)
    return rest, proposal_ids


async def _body_extract_turn(
    session: AsyncSession,
    engine: AgentEngine,
    agent: Agent,
    message: str,
    *,
    triggered_by: str,
    apply: bool = True,
    recent_override: list[dict] | None = None,
) -> tuple[BodyExtractOut, object, int, list[dict]]:
    """One body_extract turn (food entry / workout log / new template),
    applied through orchestrator apply_items like every other domain."""
    from app.services.body.workouts import (
        list_logs,
        list_templates,
        normalize_template_payload,
    )

    input_data, slim, _doc_version = await _domain_input(session, agent, message)
    if recent_override is not None:
        input_data["recent_messages"] = recent_override
        slim["recent_messages"] = len(recent_override)
    input_data["current_date"] = local_today().isoformat()
    template_models = await list_templates(session)
    valid_template_ids = {str(t.id) for t in template_models}
    # An agent-designed template may use any catalogue exercise (the
    # user-facing picker works the same way); apply-time validation in
    # the body services re-checks every id against the catalogue.
    valid_exercise_ids = catalogue_ids()
    # Recent logged sessions let the agent design from history (real
    # frequency, environment and loads) instead of asking the user.
    recent_log_rows, _total_logs = await list_logs(session, limit=8)
    input_data["recent_logs"] = [
        {
            "performed_on": str(log.performed_on),
            "workout_name": log.workout_name,
            "exercises": [
                {
                    "name": ex.get("name"),
                    "mode": ex.get("mode"),
                    "sets": ex.get("sets"),
                }
                for ex in (log.exercises or [])
                if isinstance(ex, dict)
            ],
        }
        for log in recent_log_rows
    ]
    slim["recent_logs"] = len(recent_log_rows)
    recent_texts = [
        m.get("text", "")
        for m in (recent_override or input_data.get("recent_messages") or [])
        if isinstance(m, dict)
    ]
    if _WORKOUT_DESIGN_RE.search(" ".join([message, *recent_texts])):
        catalogue = catalogue_for_agent()
        input_data["exercise_catalogue"] = catalogue
        slim["exercise_catalogue"] = len(catalogue)
    input_data["templates"] = [
        {
            "id": str(t.id),
            "name": t.name,
            "exercises": [
                {
                    "exercise_id": ex.get("exercise_id"),
                    "name": ex.get("name"),
                }
                for ex in (t.exercises or [])
                if isinstance(ex, dict)
            ],
        }
        for t in template_models
    ]
    slim["task"] = "body_extract"
    run = await engine.run_agent(
        agent.slug,
        input_data,
        triggered_by=triggered_by,
        task="body_extract",
        json_mode=True,
        persist_input=slim,
    )
    try:
        raw_out = json.loads((run.output_data or {}).get("result") or "")
        if isinstance(raw_out, dict):
            # Models copy the per-set log shape into templates (and omit
            # environment); collapse to the planned shape Python expects
            # instead of failing the whole turn to a summary fallback.
            default_environment = (
                recent_log_rows[0].environment if recent_log_rows else "gym"
            )
            for action in raw_out.get("actions") or []:
                if isinstance(action, dict) and isinstance(action.get("template"), dict):
                    action["template"] = normalize_template_payload(
                        action["template"], default_environment=default_environment
                    )
        out = BodyExtractOut.model_validate(raw_out)
    except (ValueError, ValidationError) as exc:
        raise ValueError(f"Agent returned an invalid reply: {exc}") from exc
    today = local_today().isoformat()
    items: list[dict] = []
    for action in out.actions:
        if action.action == "create_food_entry" and (action.text or "").strip():
            items.append(
                {
                    "agent_slug": agent.slug,
                    "domain": "body",
                    "kind": "create_food_entry",
                    "payload": {
                        "text": action.text.strip(),
                        "eaten_on": action.performed_on or today,
                    },
                }
            )
        elif action.action == "log_workout" and action.template_id and action.template_id in valid_template_ids:
            items.append(
                {
                    "agent_slug": agent.slug,
                    "domain": "body",
                    "kind": "log_workout",
                    "payload": {
                        "template_id": action.template_id,
                        "performed_on": action.performed_on or today,
                        "exercises": action.exercises,
                        "duration_sec": action.duration_sec,
                        "notes": action.notes,
                    },
                }
            )
        elif action.action == "analyze_food":
            items.append(
                {
                    "agent_slug": agent.slug,
                    "domain": "body",
                    "kind": "analyze_food_entries",
                    "payload": {"date": action.performed_on or today},
                }
            )
        elif action.action == "update_template" and action.template_id:
            items.append(
                {
                    "agent_slug": agent.slug,
                    "domain": "body",
                    "kind": "update_template",
                    "payload": {
                        "template_id": action.template_id,
                        "fields": action.fields or {},
                    },
                }
            )
        elif action.action == "delete_template" and action.template_id:
            items.append(
                {
                    "agent_slug": agent.slug,
                    "domain": "body",
                    "kind": "delete_template",
                    "payload": {"template_id": action.template_id},
                }
            )
        elif action.action == "update_log" and action.log_id:
            items.append(
                {
                    "agent_slug": agent.slug,
                    "domain": "body",
                    "kind": "update_log",
                    "payload": {
                        "log_id": action.log_id,
                        "performed_on": action.performed_on,
                        "exercises": action.exercises,
                        "duration_sec": action.duration_sec,
                        "notes": action.notes,
                    },
                }
            )
        elif action.action == "delete_log" and action.log_id:
            items.append(
                {
                    "agent_slug": agent.slug,
                    "domain": "body",
                    "kind": "delete_log",
                    "payload": {"log_id": action.log_id},
                }
            )
        elif action.action == "update_food_entry" and action.entry_id:
            items.append(
                {
                    "agent_slug": agent.slug,
                    "domain": "body",
                    "kind": "update_food_entry",
                    "payload": {
                        "entry_id": action.entry_id,
                        "fields": action.fields or {},
                    },
                }
            )
        elif action.action == "delete_food_entry" and action.entry_id:
            items.append(
                {
                    "agent_slug": agent.slug,
                    "domain": "body",
                    "kind": "delete_food_entry",
                    "payload": {"entry_id": action.entry_id},
                }
            )
        elif (
            action.action == "create_template"
            and action.template is not None
            and (
                not valid_exercise_ids
                or all(
                    ex.exercise_id in valid_exercise_ids
                    for ex in action.template.exercises
                )
            )
        ):
            items.append(
                {
                    "agent_slug": agent.slug,
                    "domain": "body",
                    "kind": "create_template",
                    "payload": action.template.model_dump(mode="json"),
                }
            )
        elif action.action and action.action not in (
            "create_food_entry",
            "log_workout",
            "create_template",
            "analyze_food",
            "update_template",
            "delete_template",
            "update_log",
            "delete_log",
            "update_food_entry",
            "delete_food_entry",
        ):
            raise ValueError(f"Unknown body action '{action.action}'")
        # Known action with invalid parameters (unknown template or
        # exercise ids): dropped here so apply never burns a second
        # LLM call on the summary fallback.
    created_templates = sum(1 for a in out.actions if a.action == "create_template")
    proposed_templates = sum(1 for i in items if i.get("kind") == "create_template")
    noted = False
    if created_templates > proposed_templates:
        # Never let the reply claim a proposal that does not exist.
        logger.warning(
            "Body extract dropped %d create_template action(s) with "
            "unrecognised exercise ids; telling the user",
            created_templates - proposed_templates,
        )
        out.reply = (
            out.reply.rstrip()
            + "\n\nNote: I could not propose that template because some "
            "exercises were not recognised — please ask me to retry."
        )
        noted = True
    if out.actions and not items and not noted:
        out.reply = (
            out.reply.rstrip()
            + "\n\nNote: I could not apply that change because some "
            "details were missing or unrecognised — please retry."
        )
    applied = 0
    if apply and items:
        applied, _ids = await orchestrator_actions.apply_items(session, items)
    return out, run, applied, items


_PROJECT_ACTIONS = {
    "create_project": "create_project",
    "update_project": "update_project",
    "delete_project": "delete_project",
    "work_now": "project_work_now",
}
# A repository is connected on the page, where the token's list is.
_PROJECT_CHAT_FIELDS = (
    "title", "description", "status", "target_date", "budget_bam", "nightly_enabled",
)


async def _project_extract_turn(
    session: AsyncSession,
    engine: AgentEngine,
    agent: Agent,
    message: str,
    *,
    triggered_by: str,
    recent_override: list[dict] | None = None,
) -> tuple[ProjectExtractOut, object, list[dict]]:
    """One project_extract turn. Returns the output, the run and the
    validated items; the caller applies them or asks first."""
    from app.services.projects.projects import list_projects
    from app.services.projects.reviews import project_facts

    input_data, slim, _doc_version = await _domain_input(session, agent, message)
    if recent_override is not None:
        input_data["recent_messages"] = recent_override
        slim["recent_messages"] = len(recent_override)
    today = local_today()
    input_data["current_date"] = today.isoformat()
    rows = await list_projects(session)
    input_data["projects"] = [await project_facts(session, row, today) for row in rows]
    slim["task"] = "project_extract"
    slim["projects"] = len(rows)
    run = await engine.run_agent(
        agent.slug,
        input_data,
        triggered_by=triggered_by,
        task="project_extract",
        json_mode=True,
        persist_input=slim,
    )
    try:
        out = ProjectExtractOut.model_validate(
            json.loads((run.output_data or {}).get("result") or "")
        )
    except (ValueError, ValidationError) as exc:
        raise ValueError(f"Agent returned an invalid reply: {exc}") from exc
    titles = {str(row.id): row.title for row in rows}
    items: list[dict] = []
    for action in out.actions:
        kind = _PROJECT_ACTIONS.get(action.action)
        if kind is None:
            raise ValueError(f"Unknown project action '{action.action}'")
        fields = {
            key: value
            for key, value in (action.fields or {}).items()
            if key in _PROJECT_CHAT_FIELDS
        }
        if action.action == "create_project":
            ProjectCreate.model_validate(fields)
            title, payload = str(fields["title"]), {"fields": fields}
        elif action.project_id in titles:
            title = titles[action.project_id]
            payload = {"project_id": action.project_id}
            if action.action == "update_project":
                ProjectUpdate.model_validate(fields)
                payload["fields"] = fields
            elif action.action == "work_now":
                request = (action.request or "").strip()
                # Empty now means: look at the repository and bring the
                # progress up to date; a version only if the plan must change.
                payload["request"] = request[:4000]
        else:
            continue
        items.append(
            {
                "agent_slug": agent.slug,
                "domain": "projects",
                "kind": kind,
                "title": title,
                "payload": payload,
            }
        )
    return out, run, items


_HUNT_ACTIONS = {
    "create_hunt": "hunt_create",
    "update_hunt": "hunt_update",
    "delete_hunt": "hunt_delete",
}
_HUNT_CHAT_FIELDS = (
    "title", "description", "kind", "status", "keywords", "include_domains",
    "exclude_terms", "geography", "price_min", "price_max", "price_currency",
    "max_age_days", "want_contacts", "schedule_kind", "interval_days",
    "weekday", "month_day", "goal_id",
)


async def _hunt_extract_turn(
    session: AsyncSession,
    engine: AgentEngine,
    agent: Agent,
    message: str,
    *,
    triggered_by: str,
    recent_override: list[dict] | None = None,
) -> tuple[HuntExtractOut, object, list[dict]]:
    """One hunt_extract turn: hunt changes only, never an immediate search."""
    from app.services.hunt.hunts import hunt_facts, list_hunts

    input_data, slim, _doc_version = await _domain_input(session, agent, message)
    if recent_override is not None:
        input_data["recent_messages"] = recent_override
        slim["recent_messages"] = len(recent_override)
    today = local_today()
    input_data["current_date"] = today.isoformat()
    rows = await list_hunts(session)
    input_data["hunts"] = [await hunt_facts(session, row, today) for row in rows]
    slim["task"] = "hunt_extract"
    slim["hunts"] = len(rows)
    run = await engine.run_agent(
        agent.slug,
        input_data,
        triggered_by=triggered_by,
        task="hunt_extract",
        json_mode=True,
        persist_input=slim,
    )
    try:
        out = HuntExtractOut.model_validate(
            json.loads((run.output_data or {}).get("result") or "")
        )
    except (ValueError, ValidationError) as exc:
        raise ValueError(f"Agent returned an invalid reply: {exc}") from exc
    titles = {str(row.id): row.title for row in rows}
    items: list[dict] = []
    for action in out.actions:
        kind = _HUNT_ACTIONS.get(action.action)
        if kind is None:
            raise ValueError(f"Unknown hunt action '{action.action}'")
        fields = {
            key: value
            for key, value in (action.fields or {}).items()
            if key in _HUNT_CHAT_FIELDS
        }
        if action.action == "create_hunt":
            HuntCreate.model_validate(fields)
            title, payload = str(fields["title"]), {"fields": fields}
        elif action.hunt_id in titles:
            title = titles[action.hunt_id]
            payload = {"hunt_id": action.hunt_id}
            if action.action == "update_hunt":
                HuntUpdate.model_validate(fields)
                payload["fields"] = fields
        else:
            continue
        items.append(
            {
                "agent_slug": agent.slug,
                "domain": "hunt",
                "kind": kind,
                "title": title,
                "payload": payload,
            }
        )
    return out, run, items


async def _clarify_turn(
    session: AsyncSession, engine: AgentEngine, agent: Agent, message: str, clarification, *, triggered_by: str
) -> tuple[ClarifyAnswerOut, object]:
    """One clarify_answer turn: the owning agent answers the user's
    clarification and may store it as a durable entry rule in its
    domain document. Raises ValueError on an invalid agent reply."""
    input_data, slim, _doc_version = await _domain_input(session, agent, message)
    input_data["clarification"] = {
        "question": clarification.question,
        "title": clarification.title,
        "context": clarification.context,
    }
    slim["task"] = "clarify_answer"
    run = await engine.run_agent(
        agent.slug,
        input_data,
        triggered_by=triggered_by,
        task="clarify_answer",
        json_mode=True,
        persist_input=slim,
    )
    try:
        out = ClarifyAnswerOut.model_validate(
            json.loads((run.output_data or {}).get("result") or "")
        )
    except (ValueError, ValidationError) as exc:
        raise ValueError(f"Agent returned an invalid reply: {exc}") from exc
    rule = (out.rule or "").strip()
    if rule and agent.domain:
        doc = await documents.get_document(session, agent.domain)
        await documents.append_document_section(
            session,
            domain=agent.domain,
            title=doc.title if doc else f"{agent.domain.title()} notes",
            heading=f"Entry rule — {local_today().isoformat()}",
            section_md=rule,
            cadence="clarify_answer",
            agent_id=agent.id,
            agent_run_id=run.id,
        )
    amendment = (out.playbook_amendment or "").strip()
    if amendment and agent.domain:
        # General behaviour lessons do not enter the playbook directly:
        # they become an Overview proposal and apply only on acceptance
        # (services/proposals.py records it in playbook_amendments).
        session.add(
            AgentProposal(
                domain=agent.domain,
                agent_id=agent.id,
                run_id=run.id,
                kind="playbook_amendment",
                title=f"Playbook amendment: {amendment[:72]}",
                rationale=(
                    "Proposed by the agent during a clarification. It "
                    "joins the playbook only after you accept it here; "
                    "it never overrides confirmation or safety rules."
                ),
                payload={"amendment": amendment[:2000]},
            )
        )
        await session.commit()
    return out, run


async def _worker_chat(
    session: AsyncSession, engine: AgentEngine, payload: ChatRequest
) -> ChatResponse:
    """Direct chat with a worker agent: its own domain document excerpt is
    the only context (no Neuro memory, no other domains)."""
    try:
        agent = await engine.get_agent(payload.agent)
    except AgentNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except AgentInactiveError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    try:
        if payload.clarification is not None:
            # Answering a sub-agent's entry clarification: the answer may
            # become a durable rule in that agent's domain document.
            try:
                out, run = await _clarify_turn(
                    session, engine, agent, payload.message, payload.clarification,
                    triggered_by="user",
                )
            except ValueError as exc:
                raise HTTPException(
                    status_code=502, detail=f"Agent returned an invalid reply: {exc}"
                ) from exc
            # Event chats (clarifications, proposal revisions) never enter
            # the chat history; the rule or the revision is what is kept.
            return ChatResponse(reply=out.reply.strip(), agent=agent.slug)
        if agent.domain == "goals":
            # The goals agent doubles as the chat goal-capture: one
            # structured turn either answers normally or saves a new goal
            # through the same service the Goals page uses.
            try:
                out, run, _created = await _goal_extract_turn(
                    session, engine, agent, payload.message, triggered_by="user"
                )
            except ValueError as exc:
                raise HTTPException(
                    status_code=502, detail=f"Agent returned an invalid reply: {exc}"
                ) from exc
            user_id, assistant_id = await _record_turn(
                session, agent.slug, payload.message, out.reply.strip(), run.id, conversation_id=payload.conversation_id
            )
            return ChatResponse(
                reply=out.reply.strip(),
                agent=agent.slug,
                user_message_id=user_id,
                assistant_message_id=assistant_id,
            )
        if agent.domain == "schedule":
            # Herald edits the calendar only through apply_actions: the
            # extractor returns intents, Python validates and applies them.
            try:
                out, run, _applied = await _schedule_extract_turn(
                    session, engine, agent, payload.message, triggered_by="user"
                )
            except (ScheduleValidationError, ValidationError) as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
            except ValueError as exc:
                raise HTTPException(
                    status_code=502, detail=f"Agent returned an invalid reply: {exc}"
                ) from exc
            user_id, assistant_id = await _record_turn(
                session, agent.slug, payload.message, out.reply.strip(), run.id, conversation_id=payload.conversation_id
            )
            return ChatResponse(
                reply=out.reply.strip(),
                agent=agent.slug,
                user_message_id=user_id,
                assistant_message_id=assistant_id,
            )
        if agent.domain == "car":
            # Apex edits vehicle fields only through validated intents:
            # Python applies them via the same vehicle/entry services
            # the Car page uses.
            try:
                out, run, _applied, _items = await _car_extract_turn(
                    session, engine, agent, payload.message, triggered_by="user"
                )
            except CarNotFoundError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            except (ScheduleValidationError, ValidationError, CarValidationError) as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
            except ValueError as exc:
                raise HTTPException(
                    status_code=502, detail=f"Agent returned an invalid reply: {exc}"
                ) from exc
            user_id, assistant_id = await _record_turn(
                session, agent.slug, payload.message, out.reply.strip(), run.id, conversation_id=payload.conversation_id
            )
            return ChatResponse(
                reply=out.reply.strip(),
                agent=agent.slug,
                user_message_id=user_id,
                assistant_message_id=assistant_id,
            )
        if agent.domain == "projects":
            try:
                out, run, items = await _project_extract_turn(
                    session, engine, agent, payload.message, triggered_by="user"
                )
                reply = out.reply.strip()
                if orchestrator_actions.decide(items, out.requires_confirmation) == "confirm":
                    await orchestrator_actions.create_pending(
                        session,
                        conversation_id=payload.conversation_id,
                        agent_slug=agent.slug,
                        domain=agent.domain,
                        title=orchestrator_actions.action_title(items),
                        payload={"items": items, "worker_reply": reply},
                        run_id=run.id,
                        rationale=reply,
                    )
                elif items:
                    await orchestrator_actions.apply_items(session, items)
            except (ProjectBusyError, ProjectValidationError) as exc:
                raise HTTPException(status_code=409, detail=str(exc)) from exc
            except ValueError as exc:
                raise HTTPException(
                    status_code=502, detail=f"Agent returned an invalid reply: {exc}"
                ) from exc
            user_id, assistant_id = await _record_turn(
                session, agent.slug, payload.message, reply, run.id,
                conversation_id=payload.conversation_id,
            )
            return ChatResponse(
                reply=reply,
                agent=agent.slug,
                user_message_id=user_id,
                assistant_message_id=assistant_id,
            )
        if agent.domain == "hunt":
            try:
                out, run, items = await _hunt_extract_turn(
                    session, engine, agent, payload.message, triggered_by="user"
                )
                reply = out.reply.strip()
                if orchestrator_actions.decide(items, out.requires_confirmation) == "confirm":
                    await orchestrator_actions.create_pending(
                        session,
                        conversation_id=payload.conversation_id,
                        agent_slug=agent.slug,
                        domain=agent.domain,
                        title=orchestrator_actions.action_title(items),
                        payload={"items": items, "worker_reply": reply},
                        run_id=run.id,
                        rationale=reply,
                    )
                elif items:
                    await orchestrator_actions.apply_items(session, items)
            except HuntValidationError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
            except ValueError as exc:
                raise HTTPException(
                    status_code=502, detail=f"Agent returned an invalid reply: {exc}"
                ) from exc
            user_id, assistant_id = await _record_turn(
                session, agent.slug, payload.message, reply, run.id,
                conversation_id=payload.conversation_id,
            )
            return ChatResponse(
                reply=reply,
                agent=agent.slug,
                user_message_id=user_id,
                assistant_message_id=assistant_id,
            )
        extract_failed = False
        if agent.domain in ("finances", "body") and not _looks_like_question(payload.message):
            # Extract-first direct chat; a non-JSON reply (questions,
            # weak models) falls through to the plain summary turn below
            # instead of failing the conversation.
            try:
                if agent.domain == "finances":
                    out, run, _applied, items = await _finance_extract_turn(
                        session, engine, agent, payload.message, triggered_by="user", apply=False
                    )
                else:
                    out, run, _applied, items = await _body_extract_turn(
                        session, engine, agent, payload.message, triggered_by="user", apply=False
                    )
                # Same deterministic confirmation policy as delegated
                # turns: inferred money/updates wait as a pending card,
                # explicit imperatives apply now.
                if items:
                    # Agent-designed templates become Overview proposals
                    # (accept/reject/modify there), never live templates.
                    items, _proposal_ids = await _split_workout_creates(
                        session, agent, run, items, out.reply.strip()
                    )
                if items:
                    if orchestrator_actions.decide(items, out.requires_confirmation) == "confirm":
                        await orchestrator_actions.create_pending(
                            session,
                            conversation_id=payload.conversation_id,
                            agent_slug=agent.slug,
                            domain=agent.domain,
                            title=orchestrator_actions.action_title(items),
                            payload={"items": items, "worker_reply": out.reply.strip()},
                            run_id=run.id,
                            rationale=out.reply.strip(),
                        )
                    else:
                        await orchestrator_actions.apply_items(session, items)
                user_id, assistant_id = await _record_turn(
                    session, agent.slug, payload.message, out.reply.strip(), run.id, conversation_id=payload.conversation_id
                )
                return ChatResponse(
                    reply=out.reply.strip(),
                    agent=agent.slug,
                    user_message_id=user_id,
                    assistant_message_id=assistant_id,
                )
            except (
                ValidationError,
                ValueError,
                BodyValidationError,
                BodyNotFoundError,
                FinanceValidationError,
            ):
                extract_failed = True
        input_data, slim, _doc_version = await _domain_input(
            session, agent, payload.message
        )
        if extract_failed:
            # The summary must not invent the save the extract failed to do.
            input_data["extraction_note"] = (
                "A structured extraction attempt for this turn just failed, "
                "so nothing was saved, logged or proposed by it. Do not say "
                "anything was created, saved, proposed or booked; tell the "
                "user the write did not go through and to retry."
            )
        run = await engine.run_agent(
            agent.slug, input_data, triggered_by="user", persist_input=slim
        )
    except AgentNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except AgentInactiveError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except (LLMRouterError, AgentEngineError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    reply = ""
    if run.output_data:
        reply = run.output_data.get("result") or ""
    user_id, assistant_id = await _record_turn(
        session, agent.slug, payload.message, reply, run.id, conversation_id=payload.conversation_id
    )
    return ChatResponse(
        reply=reply,
        agent=agent.slug,
        user_message_id=user_id,
        assistant_message_id=assistant_id,
    )


async def _modify_proposal(
    session: AsyncSession, engine: AgentEngine, payload: ChatRequest
) -> ChatResponse:
    """One chat turn that revises a pending proposal in place (Modify
    with agent): the proposal's own agent rewrites title/rationale/payload from
    the user's requested changes; acceptance still happens on the Overview.
    The turn is not chat history: the revised proposal is what is kept."""
    assert payload.proposal_id is not None
    try:
        proposal = await get_proposal(session, payload.proposal_id)
    except ProposalNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Proposal not found") from exc
    if proposal.status != "pending":
        raise HTTPException(status_code=409, detail=f"Proposal is {proposal.status}")
    agent = (
        await session.get(Agent, proposal.agent_id) if proposal.agent_id is not None else None
    )
    if agent is None:
        raise HTTPException(
            status_code=409, detail="This proposal has no agent to revise it"
        )

    if proposal.kind == "project_document":
        # The text lives in the document, so the agent rewrites only the
        # chapters the user asked about.
        from app.services.projects.work import modify_document

        try:
            reply = await modify_document(session, proposal, agent, payload.message)
        except (ProjectBusyError, ProjectValidationError) as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except (LLMRouterError, AgentEngineError, ValueError) as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return ChatResponse(reply=reply, agent=agent.slug)

    input_data = {
        "message": payload.message,
        "proposal": {
            "id": str(proposal.id),
            "kind": proposal.kind,
            "domain": proposal.domain,
            "title": proposal.title,
            "rationale": proposal.rationale,
            "payload": proposal.payload,
            "base_snapshot": proposal.base_snapshot,
        },
    }
    if proposal.domain == "body":
        # Revising a workout proposal may swap in exercises that are not
        # in the current payload yet — give the revision the catalogue.
        input_data["exercise_catalogue"] = catalogue_for_agent()
    slim = {
        "message": payload.message,
        "agent": agent.slug,
        "task": "proposal_modify",
        "proposal_id": str(proposal.id),
        "kind": proposal.kind,
    }
    try:
        run = await engine.run_agent(
            agent.slug,
            input_data,
            triggered_by="user",
            task="proposal_modify",
            json_mode=True,
            persist_input=slim,
        )
    except AgentNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except AgentInactiveError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except (LLMRouterError, AgentEngineError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    try:
        out = ProposalModifyOut.model_validate(
            json.loads((run.output_data or {}).get("result") or "")
        )
    except (ValueError, ValidationError) as exc:
        raise HTTPException(
            status_code=502, detail=f"Agent returned an invalid revision: {exc}"
        ) from exc

    try:
        await revise_proposal(
            session,
            proposal.id,
            title=out.title,
            rationale=out.rationale,
            payload=out.payload,
        )
    except ProposalStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=f"Invalid revised payload: {exc}") from exc

    reply = out.reply.strip() or "I revised the proposal."
    return ChatResponse(reply=reply, agent=agent.slug)


async def _delegate_one(
    session: AsyncSession,
    engine: AgentEngine,
    payload: ChatRequest,
    domain: str,
    agent: Agent | None = None,
    on_event: Callable[[dict], Awaitable[None]] | None = None,
) -> dict | None:
    """One delegated turn for a domain.

    Goals and Schedule reuse their direct-chat extraction tasks, so a
    delegated message can actually create the goal / calendar change —
    not just describe it. Other domains summarise (<=120 words) as
    before. Returns {agent, summary, run, task, action_applied,
    actions_applied}, or None when there is no usable agent or the
    agent produced nothing (Neuro then answers directly). Parse and
    validation failures propagate; the caller falls back to Neuro.
    A pre-resolved agent may be passed (the streaming path resolves it
    first so it can emit the routed event before the call starts).
    """
    agent = agent or await find_domain_agent(session, domain)
    if agent is None:
        return None

    # The worker's own thread holds only past summaries, never the
    # user's words — follow-up turns ("potvrđujem", "odvoji 50") would
    # lose every fact stated earlier. Within one conversation the
    # delegated turn therefore reads the Neuro thread as its recent
    # messages (the current message is already in the input).
    conversation_recent = None
    if payload.conversation_id is not None:
        conversation_recent = await _recent(
            session, NEURO_SLUG, limit=10, conversation_id=payload.conversation_id
        )

    async def _finish_items(
        items: list[dict], *, model_requires: bool, summary: str, run, task: str
    ) -> dict:
        """Apply or hold the extracted items per the orchestrator policy."""
        result: dict = {
            "agent": agent,
            "summary": summary,
            "run": run,
            "task": task,
            "action_applied": False,
            "actions_applied": 0,
            "pending_action_id": None,
            "auto_action_id": None,
            "proposal_ids": [],
        }
        if not items:
            return result
        # Agent-designed templates become Overview proposals, not live
        # templates; everything else keeps the apply/confirm policy.
        proposed_names = [
            str((item.get("payload") or {}).get("name") or "")
            for item in items
            if item.get("kind") == "create_template"
        ]
        items, proposal_ids = await _split_workout_creates(
            session, agent, run, items, summary
        )
        result["proposal_ids"] = proposal_ids
        if proposal_ids and on_event is not None:
            await on_event(
                {
                    "type": "progress",
                    "domain": domain,
                    "agent": agent.slug,
                    "agent_name": agent.name,
                    "label": f"Proposed on the Overview: {proposed_names[0] if proposed_names else 'new workout'}",
                }
            )
        if not items:
            return result
        title = orchestrator_actions.action_title(items)
        if orchestrator_actions.decide(items, model_requires) == "confirm":
            row = await orchestrator_actions.create_pending(
                session,
                conversation_id=payload.conversation_id,
                agent_slug=agent.slug,
                domain=domain,
                title=title,
                payload={"items": items, "worker_reply": summary},
                run_id=run.id,
                rationale=summary,
                status="pending",
            )
            result["pending_action_id"] = row.id
            return result
        if on_event is not None:
            await on_event(
                {
                    "type": "progress",
                    "domain": domain,
                    "agent": agent.slug,
                    "agent_name": agent.name,
                    "label": f"Applying: {title}",
                }
            )
        applied, ids = await orchestrator_actions.apply_items(session, items)
        result["action_applied"] = applied > 0
        result["actions_applied"] = applied
        if on_event is not None and applied:
            await on_event(
                {
                    "type": "progress",
                    "domain": domain,
                    "agent": agent.slug,
                    "agent_name": agent.name,
                    "label": f"Saved: {title}",
                }
            )
        if model_requires and applied:
            # Low-risk inference applied on the user's behalf: keep the
            # row so the chat card can offer Undo.
            row = await orchestrator_actions.create_pending(
                session,
                conversation_id=payload.conversation_id,
                agent_slug=agent.slug,
                domain=domain,
                title=title,
                payload={"items": items, "worker_reply": summary},
                run_id=run.id,
                rationale=summary,
                status="applied_auto",
                applied_resource_ids=ids,
            )
            result["auto_action_id"] = row.id
        return result

    if domain == "goals":
        out, run, _created = await _goal_extract_turn(
            session, engine, agent, payload.message, triggered_by="neuro", apply=False,
            recent_override=conversation_recent,
        )
        summary = _cap_words(out.reply.strip())
        if not summary:
            return None
        items = []
        if out.is_goal and out.goal is not None:
            items = [
                {
                    "agent_slug": agent.slug,
                    "domain": "goals",
                    "kind": "create_goal",
                    "payload": out.goal.model_dump(mode="json"),
                }
            ]
        elif out.action in ("complete", "failed", "extend") and out.goal_id:
            items = [
                {
                    "agent_slug": agent.slug,
                    "domain": "goals",
                    "kind": "set_goal_status",
                    "payload": {
                        "goal_id": out.goal_id,
                        "status": {
                            "complete": "completed",
                            "failed": "failed",
                            "extend": "extended",
                        }[out.action],
                        "target_date": (
                            str(out.new_target_date) if out.new_target_date else None
                        ),
                    },
                }
            ]
        elif out.action == "delete" and out.goal_id:
            items = [
                {
                    "agent_slug": agent.slug,
                    "domain": "goals",
                    "kind": "delete_goal",
                    "payload": {"goal_id": out.goal_id},
                }
            ]
        result = await _finish_items(
            items, model_requires=out.requires_confirmation, summary=summary, run=run,
            task="goal_extract",
        )
        return result
    if domain == "schedule":
        out, run, _applied = await _schedule_extract_turn(
            session, engine, agent, payload.message, triggered_by="neuro", apply=False,
            recent_override=conversation_recent,
        )
        summary = _cap_words(out.reply.strip())
        if not summary:
            return None
        items = [
            {
                "agent_slug": agent.slug,
                "domain": "schedule",
                "kind": action.action,
                "payload": action.model_dump(mode="json"),
            }
            for action in out.actions
        ]
        result = await _finish_items(
            items, model_requires=out.requires_confirmation, summary=summary, run=run,
            task="schedule_extract",
        )
        return result
    if domain == "car":
        out, run, _applied, items = await _car_extract_turn(
            session, engine, agent, payload.message, triggered_by="neuro", apply=False,
            recent_override=conversation_recent,
        )
        summary = _cap_words(out.reply.strip())
        if not summary:
            return None
        result = await _finish_items(
            items, model_requires=out.requires_confirmation, summary=summary, run=run,
            task="car_extract",
        )
        return result
    if domain == "projects":
        out, run, items = await _project_extract_turn(
            session, engine, agent, payload.message, triggered_by="neuro",
            recent_override=conversation_recent,
        )
        summary = _cap_words(out.reply.strip())
        if not summary:
            return None
        try:
            return await _finish_items(
                items, model_requires=out.requires_confirmation, summary=summary, run=run,
                task="project_extract",
            )
        except (ProjectBusyError, ProjectValidationError) as exc:
            # The user must hear why nothing was started.
            return await _finish_items(
                [], model_requires=False, summary=f"Not done: {exc}.", run=run,
                task="project_extract",
            )
    if domain == "hunt":
        out, run, items = await _hunt_extract_turn(
            session, engine, agent, payload.message, triggered_by="neuro",
            recent_override=conversation_recent,
        )
        summary = _cap_words(out.reply.strip())
        if not summary:
            return None
        try:
            return await _finish_items(
                items, model_requires=out.requires_confirmation, summary=summary, run=run,
                task="hunt_extract",
            )
        except HuntValidationError as exc:
            return await _finish_items(
                [], model_requires=False, summary=f"Not done: {exc}.", run=run,
                task="hunt_extract",
            )
    extract_failed = False
    if domain in ("finances", "body") and not _looks_like_question(payload.message):
        # Extract-first delegation with summary fallback: a weak model
        # that answers prose instead of action JSON still contributes
        # its ≤120-word summary below instead of dropping the domain.
        try:
            if domain == "finances":
                out, run, _applied, items = await _finance_extract_turn(
                    session, engine, agent, payload.message, triggered_by="neuro", apply=False,
                    recent_override=conversation_recent,
                )
                task_name = "finance_extract"
            else:
                out, run, _applied, items = await _body_extract_turn(
                    session, engine, agent, payload.message, triggered_by="neuro", apply=False,
                    recent_override=conversation_recent,
                )
                task_name = "body_extract"
            summary = _cap_words(out.reply.strip())
            if summary:
                return await _finish_items(
                    items, model_requires=out.requires_confirmation, summary=summary, run=run,
                    task=task_name,
                )
        except (
            ValueError,
            ValidationError,
            BodyValidationError,
            BodyNotFoundError,
            FinanceValidationError,
        ) as exc:
            logger.warning(
                "Extract delegation to %s failed (%s); falling back to summary",
                domain, exc,
            )
            extract_failed = True
    doc = await documents.get_document(session, domain) if domain else None
    input_data: dict = {
        "message": payload.message,
        "recent_messages": (
            conversation_recent
            if conversation_recent is not None
            else await _recent(session, agent.slug, limit=DELEGATED_RECENT_LIMIT)
        ),
    }
    if doc is not None and doc.content_md.strip():
        input_data["domain_document"] = documents.document_excerpt(doc.content_md)
    live = await _live_facts(session, domain)
    if live:
        input_data["live_facts"] = live
    from app.services import inbox as inbox_service

    inbox_facts = await inbox_service.unread(session, domain)
    if inbox_facts:
        input_data["inbox_facts"] = inbox_facts
    if extract_failed:
        # The summary must not invent the save the extract failed to do.
        input_data["extraction_note"] = (
            "A structured extraction attempt for this turn just failed, "
            "so nothing was saved, logged or proposed by it. Do not say "
            "anything was created, saved, proposed or booked; tell the "
            "user the write did not go through and to retry."
        )
    slim = {
        "message": payload.message,
        "agent": agent.slug,
        "domain": domain,
        "task": "chat_subagent",
        "domain_doc_version": doc.version if doc else None,
        "recent_messages": len(input_data["recent_messages"]),
    }
    if extract_failed:
        slim["extraction_failed"] = True
    run = await engine.run_agent(
        agent.slug,
        input_data,
        triggered_by="neuro",
        task="chat_subagent",
        json_mode=False,
        persist_input=slim,
    )
    summary = _cap_words(((run.output_data or {}).get("result") or "").strip())
    if not summary:
        return None
    return {
        "agent": agent,
        "summary": summary,
        "run": run,
        "task": "chat_subagent",
        "action_applied": False,
        "actions_applied": 0,
    }


@router.get("/chat/actions", response_model=list[ChatActionOut])
async def get_chat_actions(
    conversation_id: UUID | None = Query(default=None),
    session: AsyncSession = Depends(get_db),
) -> list:
    return await orchestrator_actions.list_actions(session, conversation_id)


@router.post("/chat/actions/{action_id}/confirm", response_model=ChatActionOut)
async def confirm_chat_action(
    action_id: UUID, session: AsyncSession = Depends(get_db)
) -> ChatPendingAction:
    try:
        return await orchestrator_actions.confirm_pending(session, action_id)
    except orchestrator_actions.PendingActionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except orchestrator_actions.PendingActionStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except (ValueError, ScheduleValidationError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/chat/actions/{action_id}/dismiss", response_model=ChatActionOut)
async def dismiss_chat_action(
    action_id: UUID, session: AsyncSession = Depends(get_db)
) -> ChatPendingAction:
    try:
        return await orchestrator_actions.dismiss_pending(session, action_id)
    except orchestrator_actions.PendingActionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except orchestrator_actions.PendingActionStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/chat/actions/{action_id}/undo", response_model=ChatActionOut)
async def undo_chat_action(
    action_id: UUID, session: AsyncSession = Depends(get_db)
) -> ChatPendingAction:
    try:
        return await orchestrator_actions.undo_pending(session, action_id)
    except orchestrator_actions.PendingActionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except orchestrator_actions.PendingActionStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ScheduleValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/chat/conversations", response_model=list[ChatConversationOut])
async def get_chat_conversations(
    agent: str = Query(default="neuro", max_length=100),
    session: AsyncSession = Depends(get_db),
) -> list[dict]:
    return await chat_history.list_conversations(
        session, agent.strip().lower() or "neuro"
    )


@router.get("/chat/history", response_model=list[ChatMessageOut])
async def get_chat_history(
    agent: str = Query(default="neuro", max_length=100),
    limit: int = Query(default=200, ge=1, le=500),
    conversation_id: UUID | None = Query(default=None),
    session: AsyncSession = Depends(get_db),
) -> list:
    return await chat_history.history(
        session,
        agent.strip().lower() or "neuro",
        limit=limit,
        conversation_id=conversation_id,
    )


async def _run_one_delegation(
    session: AsyncSession,
    engine: AgentEngine,
    payload: ChatRequest,
    domain: str,
    on_event: Callable[[dict], Awaitable[None]] | None,
) -> dict | None:
    """One delegation with its streaming events, awaited to completion
    before returning (callers run delegations strictly sequentially:
    wave 2 must not start until wave 1's actions are committed).
    Returns the delegation result with ``domain`` set, or None on any
    agent/validation failure (caller falls back to a direct answer)."""
    try:
        resolved_agent = None
        if on_event is not None:
            resolved_agent = await find_domain_agent(session, domain)
            if resolved_agent is not None:
                await on_event(
                    {
                        "type": "routed",
                        "domain": domain,
                        "agent": resolved_agent.slug,
                        "agent_name": resolved_agent.name,
                    }
                )
        result = await _delegate_one(
            session, engine, payload, domain, agent=resolved_agent, on_event=on_event
        )
    except (
        LLMRouterError,
        AgentEngineError,
        ValueError,
        ScheduleValidationError,
        CarValidationError,
        CarNotFoundError,
        BodyValidationError,
        BodyNotFoundError,
        FinanceValidationError,
    ) as exc:
        logger.warning("Delegation to %s failed, answering directly: %s", domain, exc)
        if on_event is not None:
            await on_event({"type": "delegation_failed", "domain": domain})
        return None
    if result is not None:
        result["domain"] = domain
        if on_event is not None:
            await on_event(
                {
                    "type": "subagent_summary",
                    "domain": domain,
                    "agent": result["agent"].slug,
                    "agent_name": result["agent"].name,
                    "text": result["summary"],
                    "task": result["task"],
                    "action_applied": result["action_applied"],
                    "actions_applied": result["actions_applied"],
                }
            )
    return result


async def _neuro_turn(
    session: AsyncSession,
    engine: AgentEngine,
    payload: ChatRequest,
    background_tasks: BackgroundTasks,
    on_event: Callable[[dict], Awaitable[None]] | None = None,
) -> ChatResponse:
    """The Neuro branch: delegate (if routed), then answer with the
    (possibly pruned) context. `on_event` is the streaming sink — it
    receives routed / subagent_summary / delegation_failed phase dicts
    as they happen; the stored turn is exactly the JSON path's.
    """

    # Delegation first: when the topic clearly belongs to one domain (or,
    # for an exact goals+schedule tie, to both actionable domains), that
    # domain's agent acts/summarises before Neuro answers. Knowing the
    # delegated domains up front lets the Neuro context below be pruned
    # (F6): only their documents, shortened memory, no memory notes.
    delegations: list[dict] = []
    routed_domains: list[str] = []
    clarification_slug = ""
    if payload.clarification is not None:
        clarification_slug = payload.clarification.agent_slug or str(
            payload.clarification.context.get("agent_slug") or ""
        )
    if clarification_slug:
        # The user is answering an entry clarification in the main chat:
        # Neuro delegates the clarify_answer turn to the asking agent
        # (which may store the answer as a durable rule), instead of
        # routing by keywords.
        try:
            clarify_agent = await engine.get_agent(clarification_slug)
        except AgentNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except AgentInactiveError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        if on_event is not None:
            await on_event(
                {
                    "type": "routed",
                    "domain": clarify_agent.domain or clarify_agent.slug,
                    "agent": clarify_agent.slug,
                    "agent_name": clarify_agent.name,
                }
            )
        try:
            clarify_out, clarify_run = await _clarify_turn(
                session, engine, clarify_agent, payload.message, payload.clarification,
                triggered_by="neuro",
            )
        except AgentNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except AgentInactiveError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except (LLMRouterError, AgentEngineError) as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(
                status_code=502, detail=f"Agent returned an invalid reply: {exc}"
            ) from exc
        clarify_summary = _cap_words(clarify_out.reply.strip())
        if clarify_summary:
            delegations.append(
                {
                    "agent": clarify_agent,
                    "summary": clarify_summary,
                    "run": clarify_run,
                    "task": "clarify_answer",
                    "action_applied": True,
                    "actions_applied": 1,
                    "domain": clarify_agent.domain or clarify_agent.slug,
                }
            )
            if on_event is not None:
                await on_event(
                    {
                        "type": "subagent_summary",
                        "domain": clarify_agent.domain or clarify_agent.slug,
                        "agent": clarify_agent.slug,
                        "agent_name": clarify_agent.name,
                        "text": clarify_summary,
                        "task": "clarify_answer",
                        "action_applied": True,
                        "actions_applied": 1,
                    }
                )
    else:
        # A goals-led multi-domain message delegates every mentioned
        # domain (goals first); only otherwise does the single winner
        # route. Checking the winner first would silently drop e.g.
        # Herald/Ledger whenever goals merely scored higher.
        multi = actionable_tied_domains(payload.message)
        if multi:
            routed_domains = multi
        else:
            routed = route_domain(payload.message)
            routed_domains = [routed] if routed else tied_domains(payload.message)
        if "projects" not in routed_domains:
            from app.services.projects.projects import list_projects

            named = names_project(
                payload.message, [row.title for row in await list_projects(session)]
            )
            # One word of a title may be a coincidence, so it only decides
            # when no other domain was recognised.
            if named == "title" or (named and not routed_domains):
                routed_domains = [*routed_domains, "projects"]
        if (
            not routed_domains
            and payload.conversation_id is not None
            and len(payload.message.split()) <= 10
        ):
            # Short follow-ups ("its 2027 thats ok", "potvrđujem") carry
            # no domain keyword of their own: inherit the domain the
            # recent exchange was about, instead of answering in a void
            # where Neuro promises the agent will act but never calls it.
            recent_ctx = await _recent(
                session, NEURO_SLUG, limit=6, conversation_id=payload.conversation_id
            )
            inherited = route_domain(" ".join(m["text"] for m in recent_ctx[-4:]))
            if inherited:
                routed_domains = [inherited]
    # Wave-2 snapshot: inbox facts created by this turn's applied
    # actions (below) chain-react into untouched domains.
    from app.services import inbox as _inbox

    _inbox_before = {
        d: await _inbox.unread_ids(session, d)
        for d in ("body", "finances", "car", "goals", "schedule", "projects")
    }
    for domain in routed_domains:
        result = await _run_one_delegation(session, engine, payload, domain, on_event)
        if result is not None:
            delegations.append(result)
    # Wave 2 (chaining): if wave-1 actions emitted fresh inbox facts
    # for a domain that has not run yet in this turn, delegate that
    # domain now (max two), sequentially, with the same streaming
    # events as wave 1 — e.g. a birthday event chains into Ledger's
    # financial assessment within the same answer.
    if delegations and any(item.get("action_applied") for item in delegations):
        _already = {item["domain"] for item in delegations}
        _chained = 0
        for domain in ("body", "finances", "car", "goals", "schedule", "projects"):
            if _chained >= 2:
                break
            if domain in _already:
                continue
            _new_ids = await _inbox.unread_ids(session, domain) - _inbox_before.get(domain, set())
            if not _new_ids:
                continue
            _chained += 1
            result = await _run_one_delegation(session, engine, payload, domain, on_event)
            if result is not None:
                delegations.append(result)
    delegated_domains = {item["domain"] for item in delegations}
    _memory_limit = (
        DELEGATED_MEMORY_CONTEXT_MAX_CHARS if delegations else MEMORY_CONTEXT_MAX_CHARS
    )

    input_data: dict = {"message": payload.message}
    failed_delegations = [d for d in routed_domains if d not in delegated_domains]
    if failed_delegations:
        # A failed delegation must never become a claimed save: Neuro
        # answers directly from the user message alone and would
        # otherwise happily confirm writes that never happened.
        input_data["delegation_note"] = (
            f"Delegation to {', '.join(failed_delegations)} failed this "
            "turn, so nothing was saved, logged or proposed by them. "
            "Do not claim any save happened; say the write did not go "
            "through and ask the user to retry."
        )
    # Context is topical, not route-based: Neuro receives its durable
    # memory (the shared history when the topic is unspecified) plus an
    # excerpt of every living domain document, and picks the relevant
    # domain from what the user actually said. `current_route` is still
    # accepted on the request for compatibility but intentionally unused.
    memory_doc = await documents.get_document(session, neuro.NEURO_DOMAIN)
    if memory_doc is not None and memory_doc.content_md.strip():
        input_data["memory"] = {
            "version": memory_doc.version,
            "content": memory_doc.content_md[-_memory_limit:],
        }
    domain_docs = []
    for doc in await documents.list_documents(session):
        if doc.domain == neuro.NEURO_DOMAIN or not doc.content_md.strip():
            continue
        if delegated_domains and doc.domain not in delegated_domains:
            continue
        domain_docs.append(
            {
                "domain": doc.domain,
                "title": doc.title,
                "version": doc.version,
                "updated_at": str(doc.updated_at) if doc.updated_at else None,
                "content": documents.document_excerpt(doc.content_md),
            }
        )
    domain_docs.sort(key=lambda item: item["domain"])
    if domain_docs:
        input_data["domain_documents"] = domain_docs
    notes = [] if delegations else await neuro.upcoming_memory_notes(session, limit=20)
    if notes:
        input_data["memory_notes"] = [
            {
                "kind": note.kind,
                "content": note.content,
                "expires_at": str(note.expires_at) if note.expires_at else None,
            }
            for note in notes
        ]
    recent = await _recent(
        session,
        NEURO_SLUG,
        limit=DELEGATED_RECENT_LIMIT if delegations else 20,
        conversation_id=payload.conversation_id,
    )
    if recent:
        input_data["recent_messages"] = recent

    if payload.voice:
        input_data["voice_mode"] = (
            "This reply will be read aloud in a British voice. Answer in "
            "English in at most 70 words: 2-4 short plain sentences, no "
            "lists, links, code, tables or markdown emphasis. Everything "
            "you would normally do still applies; only the length and "
            "the spoken plainness change."
        )

    web_results = 0
    # A search the hunt agent took over runs at night; it is not done twice.
    hunt_took_it = any(
        item["domain"] == "hunt" and (item["action_applied"] or item.get("pending_action_id"))
        for item in delegations
    )
    if (
        payload.clarification is None
        and not hunt_took_it
        and research.asks_for_web(payload.message)
    ):
        web = await research.look_up(session, engine, NEURO_SLUG, payload.message, recent)
        input_data["web_search"] = web
        web_results = len(web.get("results") or [])

    slim: dict = {
        "message": payload.message,
        "agent": NEURO_SLUG,
        "web_results": web_results,
        "memory_version": memory_doc.version if memory_doc else None,
        "domain_docs": [
            {"domain": d["domain"], "version": d["version"], "chars": len(d["content"])}
            for d in domain_docs
        ],
        "memory_notes": len(notes),
        "recent_messages": len(recent),
    }

    # Delegation already ran above; attach its outcome to Neuro's input.
    # The dialogue is presentation only — stored are the user message,
    # the final reply and the summary (plus the summary in the worker's
    # own thread, recorded after the Neuro turn below).
    segments: list[ChatSegment] = []
    subagent_summary: str | None = None
    parent_run_id = None
    if delegations:
        parent_run_id = delegations[-1]["run"].id

        def _delegated_view(item: dict) -> dict:
            return {
                "domain": item["domain"],
                "agent": item["agent"].slug,
                "agent_name": item["agent"].name,
                "summary": item["summary"],
                "task": item["task"],
                "action_applied": item["action_applied"],
                "actions_applied": item["actions_applied"],
            }

        if len(delegations) == 1:
            subagent_summary = delegations[0]["summary"]
            input_data["delegated"] = _delegated_view(delegations[0])
            slim["delegated_domain"] = delegations[0]["domain"]
        else:
            subagent_summary = "\n\n".join(
                f"{item['agent'].name}: {item['summary']}" for item in delegations
            )
            input_data["delegated"] = [_delegated_view(item) for item in delegations]
        slim["delegated_domains"] = [item["domain"] for item in delegations]
        for item in delegations:
            segments.append(
                ChatSegment(
                    agent=NEURO_SLUG,
                    kind="question",
                    text=f"Let me check with {item['agent'].name} ({item['domain']}).",
                )
            )
            segments.append(
                ChatSegment(agent=item["agent"].slug, kind="summary", text=item["summary"])
            )

    try:
        run = await engine.run_agent(
            NEURO_SLUG,
            input_data,
            triggered_by="user",
            parent_run_id=parent_run_id,
            persist_input=slim,
        )
    except AgentNotFoundError as exc:
        raise HTTPException(
            status_code=503,
            detail="Neuro agent is not configured (run: python -m app.seed)",
        ) from exc
    except AgentInactiveError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except (LLMRouterError, AgentEngineError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    # After every 10 processed messages the background task compresses
    # the new chat into the bounded memory document.
    background_tasks.add_task(neuro.compress_neuro_memory_background)

    reply = ""
    if run.output_data:
        reply = run.output_data.get("result") or ""
    user_id = assistant_id = None
    # Answering an agent's question about an entry is an event chat: it
    # never enters the history, the learned rule is what is kept.
    if payload.clarification is None:
        user_id, assistant_id = await _record_turn(
            session,
            NEURO_SLUG,
            payload.message,
            reply,
            run.id,
            subagent_summary=subagent_summary,
            conversation_id=payload.conversation_id,
        )
        # The delegated summary also lives in the worker's own thread (same
        # run), so opening that agent's chat shows what it answered.
        for item in delegations:
            await chat_history.record_message(
                session,
                agent_slug=item["agent"].slug,
                role="assistant",
                text=item["summary"],
                run_id=item["run"].id,
                conversation_id=payload.conversation_id,
            )
    if segments:
        segments.append(ChatSegment(agent=NEURO_SLUG, kind="answer", text=reply))
    return ChatResponse(
        reply=reply,
        agent=NEURO_SLUG,
        segments=segments,
        subagent_summary=subagent_summary,
        user_message_id=user_id,
        assistant_message_id=assistant_id,
        pending_action_id=next(
            (i.get("pending_action_id") for i in delegations if i.get("pending_action_id")), None
        ),
        auto_action_id=next(
            (i.get("auto_action_id") for i in delegations if i.get("auto_action_id")), None
        ),
    )


async def _chat_stream(
    session: AsyncSession,
    engine: AgentEngine,
    payload: ChatRequest,
    background_tasks: BackgroundTasks,
):
    """NDJSON phase stream for one chat turn: routed / subagent_summary
    events as the delegation happens, then one final event carrying the
    full ChatResponse (or one error event). The turn itself — DB writes
    included — is the same code path as the JSON endpoint."""
    queue: asyncio.Queue[dict] = asyncio.Queue()

    async def emit(event: dict) -> None:
        await queue.put(event)

    async def runner() -> ChatResponse:
        if payload.proposal_id is not None:
            return await _modify_proposal(session, engine, payload)
        if payload.agent != NEURO_SLUG:
            return await _worker_chat(session, engine, payload)
        return await _neuro_turn(session, engine, payload, background_tasks, on_event=emit)

    task = asyncio.create_task(runner())
    try:
        while not task.done() or not queue.empty():
            try:
                event = await asyncio.wait_for(queue.get(), timeout=0.05)
            except asyncio.TimeoutError:
                continue
            yield json.dumps(event, ensure_ascii=False) + "\n"
        response = task.result()
    except HTTPException as exc:
        yield json.dumps({"type": "error", "detail": str(exc.detail)}, ensure_ascii=False) + "\n"
        return
    except Exception:  # noqa: BLE001 - stream already started; surface as an event
        logger.exception("Streaming chat turn failed")
        yield json.dumps(
            {"type": "error", "detail": "Chat failed unexpectedly."}, ensure_ascii=False
        ) + "\n"
        return
    yield json.dumps(
        {"type": "final", "response": response.model_dump(mode="json")}, ensure_ascii=False
    ) + "\n"


@router.post("/chat", response_model=ChatResponse)
async def chat(
    payload: ChatRequest,
    background_tasks: BackgroundTasks,
    stream: bool = Query(default=False),
    session: AsyncSession = Depends(get_db),
) -> ChatResponse:
    engine = AgentEngine(session)
    if stream:
        return StreamingResponse(
            _chat_stream(session, engine, payload, background_tasks),
            media_type="application/x-ndjson",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
            background=background_tasks,
        )
    if payload.proposal_id is not None:
        return await _modify_proposal(session, engine, payload)
    if payload.agent != NEURO_SLUG:
        return await _worker_chat(session, engine, payload)
    return await _neuro_turn(session, engine, payload, background_tasks)
