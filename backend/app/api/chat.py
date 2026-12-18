import json

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.agent import Agent
from app.models.schemas import ChatRequest, ChatResponse, GoalCreate, ScheduleExtractOut
from app.services import documents, neuro
from app.services.agent_engine import (
    AgentEngine,
    AgentEngineError,
    AgentInactiveError,
    AgentNotFoundError,
)
from app.services.llm_router import LLMRouterError
from app.services.goals.goals import create_goal, list_goals
from app.services.schedule.errors import ScheduleValidationError
from app.services.schedule.schedule import apply_actions, list_events, list_notes
from app.services.proposals import (
    ProposalNotFoundError,
    ProposalStateError,
    get_proposal,
    revise_proposal,
)

router = APIRouter(tags=["chat"])

NEURO_SLUG = "neuro"
MEMORY_CONTEXT_MAX_CHARS = 12000


class GoalExtractOut(BaseModel):
    is_goal: bool = False
    reply: str = Field(min_length=1)
    goal: GoalCreate | None = None


class ProposalModifyOut(BaseModel):
    reply: str = Field(min_length=1)
    title: str | None = None
    rationale: str | None = None
    payload: dict = Field(default_factory=dict)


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
    if agent.domain:
        doc = await documents.get_document(session, agent.domain)
        if doc is not None and doc.content_md.strip():
            input_data["domain_document"] = {
                "domain": doc.domain,
                "title": doc.title,
                "version": doc.version,
                "content": documents.document_excerpt(doc.content_md),
            }

    try:
        if agent.domain == "goals":
            # The goals agent doubles as the chat goal-capture: one
            # structured turn either answers normally or saves a new goal
            # through the same service the Goals page uses.
            input_data["open_goals"] = [
                goal.title
                for goal in await list_goals(session)
                if goal.status in ("active", "extended")
            ]
            run = await engine.run_agent(
                agent.slug,
                input_data,
                triggered_by="user",
                task="goal_extract",
                json_mode=True,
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
            return ChatResponse(reply=out.reply.strip(), agent=agent.slug)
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
            run = await engine.run_agent(
                agent.slug,
                input_data,
                triggered_by="user",
                task="schedule_extract",
                json_mode=True,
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
            return ChatResponse(reply=out.reply.strip(), agent=agent.slug)
        run = await engine.run_agent(agent.slug, input_data, triggered_by="user")
    except AgentNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except AgentInactiveError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except (LLMRouterError, AgentEngineError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    reply = ""
    if run.output_data:
        reply = run.output_data.get("result") or ""
    return ChatResponse(reply=reply, agent=agent.slug)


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
    try:
        run = await engine.run_agent(
            agent.slug,
            input_data,
            triggered_by="user",
            task="proposal_modify",
            json_mode=True,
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

    return ChatResponse(
        reply=out.reply.strip() or "I revised the proposal.",
        agent=agent.slug,
    )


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
    try:
        run = await engine.run_agent(
            NEURO_SLUG,
            input_data,
            triggered_by="user",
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
    return ChatResponse(reply=reply, agent=NEURO_SLUG)
