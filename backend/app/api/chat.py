from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.schemas import ChatRequest, ChatResponse
from app.services.agent_engine import (
    AgentEngine,
    AgentEngineError,
    AgentInactiveError,
    AgentNotFoundError,
)
from app.services.llm_router import LLMRouterError

router = APIRouter(tags=["chat"])

NEURO_SLUG = "neuro"


@router.post("/chat", response_model=ChatResponse)
async def chat(payload: ChatRequest, session: AsyncSession = Depends(get_db)) -> ChatResponse:
    engine = AgentEngine(session)
    try:
        run = await engine.run_agent(
            NEURO_SLUG,
            {"message": payload.message, "current_route": payload.current_route},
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

    reply = ""
    if run.output_data:
        reply = run.output_data.get("result") or ""
    return ChatResponse(reply=reply, agent=NEURO_SLUG)
