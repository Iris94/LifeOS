from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.agent import Agent
from app.models.ai_provider import AiProvider
from app.models.schemas import (
    AgentCreate,
    AgentResponse,
    AgentRunRequest,
    AgentRunResponse,
    AgentUpdate,
)
from app.services.agent_engine import (
    AgentEngine,
    AgentEngineError,
    AgentInactiveError,
    AgentNotFoundError,
)
from app.services.llm_router import LLMRouterError

router = APIRouter(prefix="/agents", tags=["agents"])


async def _get_agent_or_404(session: AsyncSession, slug: str) -> Agent:
    result = await session.execute(select(Agent).where(Agent.slug == slug))
    agent = result.scalars().first()
    if agent is None:
        raise HTTPException(status_code=404, detail=f"Agent '{slug}' not found")
    return agent


async def _check_provider_exists(session: AsyncSession, provider_id) -> None:
    if provider_id is not None:
        provider = await session.get(AiProvider, provider_id)
        if provider is None:
            raise HTTPException(status_code=422, detail="provider_id does not exist")


@router.get("", response_model=list[AgentResponse])
async def list_agents(session: AsyncSession = Depends(get_db)) -> list[Agent]:
    result = await session.execute(select(Agent).order_by(Agent.slug))
    return list(result.scalars().all())


@router.get("/{slug}", response_model=AgentResponse)
async def get_agent(slug: str, session: AsyncSession = Depends(get_db)) -> Agent:
    return await _get_agent_or_404(session, slug)


@router.post("", response_model=AgentResponse, status_code=201)
async def create_agent(
    payload: AgentCreate, session: AsyncSession = Depends(get_db)
) -> Agent:
    await _check_provider_exists(session, payload.provider_id)
    existing = await session.execute(select(Agent).where(Agent.slug == payload.slug))
    if existing.scalars().first() is not None:
        raise HTTPException(status_code=409, detail=f"Agent slug '{payload.slug}' already exists")
    agent = Agent(**payload.model_dump())
    session.add(agent)
    await session.commit()
    await session.refresh(agent)
    return agent


@router.patch("/{slug}", response_model=AgentResponse)
async def update_agent(
    slug: str, payload: AgentUpdate, session: AsyncSession = Depends(get_db)
) -> Agent:
    agent = await _get_agent_or_404(session, slug)
    data = payload.model_dump(exclude_unset=True)
    if "provider_id" in data:
        await _check_provider_exists(session, data["provider_id"])
    for field, value in data.items():
        setattr(agent, field, value)
    await session.commit()
    await session.refresh(agent)
    return agent


@router.delete("/{slug}", status_code=204)
async def delete_agent(slug: str, session: AsyncSession = Depends(get_db)) -> Response:
    agent = await _get_agent_or_404(session, slug)
    await session.delete(agent)
    await session.commit()
    return Response(status_code=204)


@router.post("/{slug}/run", response_model=AgentRunResponse)
async def run_agent(
    slug: str, payload: AgentRunRequest, session: AsyncSession = Depends(get_db)
) -> AgentRunResponse:
    engine = AgentEngine(session)
    try:
        run = await engine.run_agent(slug, payload.input, triggered_by="user")
    except AgentNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except AgentInactiveError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except (LLMRouterError, AgentEngineError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return AgentRunResponse(
        run_id=run.id,
        agent_slug=slug,
        status=run.status,
        output=run.output_data,
        error=run.error,
    )
