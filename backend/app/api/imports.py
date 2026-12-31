"""Import one pasted/uploaded conversation with another AI assistant.

Neuro extracts durable items into pending proposals (see
services/conversation_import.py); nothing is written directly.
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.services import conversation_import
from app.services.agent_engine import AgentEngineError
from app.services.llm_router import LLMRouterError

router = APIRouter(prefix="/import", tags=["import"])


class ImportConversationRequest(BaseModel):
    text: str = Field(min_length=1, max_length=120_000)
    source: str = Field(default="", max_length=200)


class ImportConversationOut(BaseModel):
    items: int
    proposals_created: int
    memory_notes: int
    dropped: int


@router.post("/conversation", response_model=ImportConversationOut)
async def import_conversation(
    payload: ImportConversationRequest,
    session: AsyncSession = Depends(get_db),
) -> dict:
    text = payload.text.strip()
    if not text:
        raise HTTPException(status_code=422, detail="Conversation text is empty")
    try:
        return await conversation_import.import_conversation(
            session, text, source=payload.source
        )
    except (LLMRouterError, AgentEngineError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=502, detail=f"Agent returned an invalid reply: {exc}"
        ) from exc
