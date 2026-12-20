import asyncio
import json
import logging
from collections.abc import Awaitable, Callable
from datetime import date
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.responses import StreamingResponse

from app.core.database import get_db
from app.models.agent import Agent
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
    ScheduleExtractOut,
)
from app.services import chat_history, documents, neuro
from app.services.agent_engine import (
    AgentEngine,
    AgentEngineError,
    AgentInactiveError,
    AgentNotFoundError,
    find_domain_agent,
)
from app.services.car.errors import CarNotFoundError, CarValidationError
from app.services.car.vehicles import list_entries, list_vehicles
from app.services.chat_routing import actionable_tied_domains, route_domain
from app.services.goals.goals import create_goal, list_goals
from app.services.llm_router import LLMRouterError
from app.services.orchestrator import actions as orchestrator_actions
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


class ClarifyAnswerOut(BaseModel):
    reply: str = Field(min_length=1)
    rule: str | None = None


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
    return input_data, slim, doc_version


async def _goal_extract_turn(
    session: AsyncSession,
    engine: AgentEngine,
    agent: Agent,
    message: str,
    *,
    triggered_by: str,
    apply: bool = True,
) -> tuple[GoalExtractOut, object, bool]:
    """One goal_extract turn; saves a stated new goal through create_goal.
    Returns (parsed output, run, whether a goal was created)."""
    input_data, slim, _doc_version = await _domain_input(session, agent, message)
    input_data["open_goals"] = [
        goal.title
        for goal in await list_goals(session)
        if goal.status in ("active", "extended")
    ]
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
    if apply and out.is_goal and out.goal is not None:
        await create_goal(session, out.goal)
        created = True
    return out, run, created


async def _schedule_extract_turn(
    session: AsyncSession,
    engine: AgentEngine,
    agent: Agent,
    message: str,
    *,
    triggered_by: str,
    apply: bool = True,
) -> tuple[ScheduleExtractOut, object, int]:
    """One schedule_extract turn; Herald's intents are validated and
    applied through apply_actions. Returns (output, run, applied count)."""
    input_data, slim, _doc_version = await _domain_input(session, agent, message)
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
        else:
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
) -> tuple[CarExtractOut, object, int, list[dict]]:
    """One car_extract turn (returns parsed output plus normalized items)."""
    input_data, slim, _doc_version = await _domain_input(session, agent, message)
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
    input_data["current_date"] = date.today().isoformat()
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
    applied = 0
    if apply and items:
        applied, _ids = await orchestrator_actions.apply_items(session, items)
    return out, run, applied, items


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
            heading=f"Entry rule — {date.today().isoformat()}",
            section_md=rule,
            cadence="clarify_answer",
            agent_id=agent.id,
            agent_run_id=run.id,
        )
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
            user_id, assistant_id = await _record_turn(
                session, agent.slug, payload.message, out.reply.strip(), run.id, conversation_id=payload.conversation_id
            )
            return ChatResponse(
                reply=out.reply.strip(),
                agent=agent.slug,
                user_message_id=user_id,
                assistant_message_id=assistant_id,
            )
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
        input_data, slim, _doc_version = await _domain_input(
            session, agent, payload.message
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
    """One chat turn that revises a pending proposal in place (Briefing
    Modify): the proposal's own agent rewrites title/rationale/payload from
    the user's requested changes; acceptance still happens in Briefing."""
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
    user_id, assistant_id = await _record_turn(
        session, agent.slug, payload.message, reply, run.id, conversation_id=payload.conversation_id
    )
    return ChatResponse(
        reply=reply,
        agent=agent.slug,
        user_message_id=user_id,
        assistant_message_id=assistant_id,
    )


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
        }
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
            session, engine, agent, payload.message, triggered_by="neuro", apply=False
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
        result = await _finish_items(
            items, model_requires=out.requires_confirmation, summary=summary, run=run,
            task="goal_extract",
        )
        return result
    if domain == "schedule":
        out, run, _applied = await _schedule_extract_turn(
            session, engine, agent, payload.message, triggered_by="neuro", apply=False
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
            session, engine, agent, payload.message, triggered_by="neuro", apply=False
        )
        summary = _cap_words(out.reply.strip())
        if not summary:
            return None
        result = await _finish_items(
            items, model_requires=out.requires_confirmation, summary=summary, run=run,
            task="car_extract",
        )
        return result
    doc = await documents.get_document(session, domain) if domain else None
    input_data: dict = {
        "message": payload.message,
        "recent_messages": await _recent(session, agent.slug, limit=DELEGATED_RECENT_LIMIT),
    }
    if doc is not None and doc.content_md.strip():
        input_data["domain_document"] = documents.document_excerpt(doc.content_md)
    slim = {
        "message": payload.message,
        "agent": agent.slug,
        "domain": domain,
        "task": "chat_subagent",
        "domain_doc_version": doc.version if doc else None,
        "recent_messages": len(input_data["recent_messages"]),
    }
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
        routed = route_domain(payload.message)
        routed_domains = [routed] if routed else actionable_tied_domains(payload.message)
    for domain in routed_domains:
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
        ) as exc:
            logger.warning("Delegation to %s failed, answering directly: %s", domain, exc)
            if on_event is not None:
                await on_event({"type": "delegation_failed", "domain": domain})
            continue
        if result is not None:
            result["domain"] = domain
            delegations.append(result)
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
    delegated_domains = {item["domain"] for item in delegations}
    _memory_limit = (
        DELEGATED_MEMORY_CONTEXT_MAX_CHARS if delegations else MEMORY_CONTEXT_MAX_CHARS
    )

    input_data: dict = {"message": payload.message}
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

    slim: dict = {
        "message": payload.message,
        "agent": NEURO_SLUG,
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
