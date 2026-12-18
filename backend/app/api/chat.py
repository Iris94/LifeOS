import json
import logging
from datetime import date
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.agent import Agent
from app.models.schemas import (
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
from app.services.chat_routing import route_domain
from app.services.goals.goals import create_goal, list_goals
from app.services.llm_router import LLMRouterError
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
SUBAGENT_SUMMARY_MAX_WORDS = 120


class GoalExtractOut(BaseModel):
    is_goal: bool = False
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


async def _recent(session: AsyncSession, slug: str) -> list[dict]:
    return [
        {"role": m.role, "text": m.text}
        for m in await chat_history.recent_messages(session, slug)
    ]


async def _record_turn(
    session: AsyncSession,
    slug: str,
    user_text: str,
    reply: str,
    run_id: UUID | None,
    *,
    subagent_summary: str | None = None,
) -> tuple[UUID, UUID]:
    user_msg = await chat_history.record_message(
        session, agent_slug=slug, role="user", text=user_text, run_id=run_id
    )
    assistant_msg = await chat_history.record_message(
        session,
        agent_slug=slug,
        role="assistant",
        text=reply,
        run_id=run_id,
        subagent_summary=subagent_summary,
    )
    return user_msg.id, assistant_msg.id


def _cap_words(text: str, limit: int = SUBAGENT_SUMMARY_MAX_WORDS) -> str:
    words = text.split()
    if len(words) <= limit:
        return text.strip()
    return " ".join(words[:limit]).rstrip() + "…"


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

    input_data: dict = {"message": payload.message}
    slim: dict = {"message": payload.message, "agent": agent.slug, "domain": agent.domain}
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
    input_data["recent_messages"] = await _recent(session, agent.slug)
    slim["recent_messages"] = len(input_data["recent_messages"])
    slim["domain_doc_version"] = doc_version

    try:
        if payload.clarification is not None:
            # Answering a sub-agent's entry clarification: the answer may
            # become a durable rule in that agent's domain document.
            input_data["clarification"] = {
                "question": payload.clarification.question,
                "title": payload.clarification.title,
                "context": payload.clarification.context,
            }
            slim["task"] = "clarify_answer"
            run = await engine.run_agent(
                agent.slug,
                input_data,
                triggered_by="user",
                task="clarify_answer",
                json_mode=True,
                persist_input=slim,
            )
            try:
                out = ClarifyAnswerOut.model_validate(
                    json.loads((run.output_data or {}).get("result") or "")
                )
            except (ValueError, ValidationError) as exc:
                raise HTTPException(
                    status_code=502, detail=f"Agent returned an invalid reply: {exc}"
                ) from exc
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
            user_id, assistant_id = await _record_turn(
                session, agent.slug, payload.message, out.reply.strip(), run.id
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
                triggered_by="user",
                task="goal_extract",
                json_mode=True,
                persist_input=slim,
            )
            try:
                out = GoalExtractOut.model_validate(
                    json.loads((run.output_data or {}).get("result") or "")
                )
            except (ValueError, ValidationError) as exc:
                raise HTTPException(
                    status_code=502, detail=f"Agent returned an invalid reply: {exc}"
                ) from exc
            if out.is_goal and out.goal is not None:
                await create_goal(session, out.goal)
            user_id, assistant_id = await _record_turn(
                session, agent.slug, payload.message, out.reply.strip(), run.id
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
                triggered_by="user",
                task="schedule_extract",
                json_mode=True,
                persist_input=slim,
            )
            try:
                out = ScheduleExtractOut.model_validate(
                    json.loads((run.output_data or {}).get("result") or "")
                )
            except (ValueError, ValidationError) as exc:
                raise HTTPException(
                    status_code=502, detail=f"Agent returned an invalid reply: {exc}"
                ) from exc
            try:
                await apply_actions(
                    session, [a.model_dump(mode="json") for a in out.actions]
                )
            except (ScheduleValidationError, ValidationError) as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
            user_id, assistant_id = await _record_turn(
                session, agent.slug, payload.message, out.reply.strip(), run.id
            )
            return ChatResponse(
                reply=out.reply.strip(),
                agent=agent.slug,
                user_message_id=user_id,
                assistant_message_id=assistant_id,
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
        session, agent.slug, payload.message, reply, run.id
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
        session, agent.slug, payload.message, reply, run.id
    )
    return ChatResponse(
        reply=reply,
        agent=agent.slug,
        user_message_id=user_id,
        assistant_message_id=assistant_id,
    )


async def _delegate(
    session: AsyncSession, engine: AgentEngine, payload: ChatRequest, domain: str
) -> tuple[Agent, str, object] | None:
    """Ask the domain agent for a <=120-word summary. None when there is
    no usable agent or the call fails (Neuro then answers directly)."""
    agent = await find_domain_agent(session, domain)
    if agent is None:
        return None
    doc = await documents.get_document(session, domain) if domain else None
    input_data: dict = {
        "message": payload.message,
        "recent_messages": await _recent(session, agent.slug),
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
    return agent, summary, run


@router.get("/chat/history", response_model=list[ChatMessageOut])
async def get_chat_history(
    agent: str = Query(default="neuro", max_length=100),
    limit: int = Query(default=200, ge=1, le=500),
    session: AsyncSession = Depends(get_db),
) -> list:
    return await chat_history.history(session, agent.strip().lower() or "neuro", limit=limit)


@router.post("/chat", response_model=ChatResponse)
async def chat(
    payload: ChatRequest,
    background_tasks: BackgroundTasks,
    session: AsyncSession = Depends(get_db),
) -> ChatResponse:
    engine = AgentEngine(session)
    if payload.proposal_id is not None:
        return await _modify_proposal(session, engine, payload)
    if payload.agent != NEURO_SLUG:
        return await _worker_chat(session, engine, payload)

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
            "content": memory_doc.content_md[-MEMORY_CONTEXT_MAX_CHARS:],
        }
    domain_docs = []
    for doc in await documents.list_documents(session):
        if doc.domain == neuro.NEURO_DOMAIN or not doc.content_md.strip():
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
    notes = await neuro.upcoming_memory_notes(session, limit=20)
    if notes:
        input_data["memory_notes"] = [
            {
                "kind": note.kind,
                "content": note.content,
                "expires_at": str(note.expires_at) if note.expires_at else None,
            }
            for note in notes
        ]
    recent = await _recent(session, NEURO_SLUG)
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

    # Delegation: when the topic clearly belongs to one domain, that
    # domain's agent summarises first (<=120 words); Neuro then answers
    # with the summary in context. The dialogue is presentation only —
    # stored are the user message, the final reply and the summary.
    segments: list[ChatSegment] = []
    subagent_summary: str | None = None
    parent_run_id = None
    routed = route_domain(payload.message)
    if routed:
        try:
            delegated = await _delegate(session, engine, payload, routed)
        except (LLMRouterError, AgentEngineError) as exc:
            logger.warning("Delegation to %s failed, answering directly: %s", routed, exc)
            delegated = None
        if delegated is not None:
            agent, subagent_summary, sub_run = delegated
            parent_run_id = sub_run.id
            input_data["delegated"] = {
                "domain": routed,
                "agent": agent.slug,
                "agent_name": agent.name,
                "summary": subagent_summary,
            }
            slim["delegated_domain"] = routed
            segments = [
                ChatSegment(
                    agent=NEURO_SLUG,
                    kind="question",
                    text=f"Let me check with {agent.name} ({routed}).",
                ),
                ChatSegment(agent=agent.slug, kind="summary", text=subagent_summary),
            ]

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
    )
