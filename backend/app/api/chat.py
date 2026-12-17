from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.schemas import ChatRequest, ChatResponse
from app.services import documents, neuro
from app.services.agent_engine import (
    AgentEngine,
    AgentEngineError,
    AgentInactiveError,
    AgentNotFoundError,
)
from app.services.llm_router import LLMRouterError

router = APIRouter(tags=["chat"])

NEURO_SLUG = "neuro"
MEMORY_CONTEXT_MAX_CHARS = 12000


@router.post("/chat", response_model=ChatResponse)
async def chat(
    payload: ChatRequest,
    background_tasks: BackgroundTasks,
    session: AsyncSession = Depends(get_db),
) -> ChatResponse:
    engine = AgentEngine(session)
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
