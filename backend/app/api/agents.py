import re
import unicodedata

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.agent import Agent
from app.models.agent_report import AgentReport
from app.models.agent_run import AgentRun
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


def _is_neuro(agent: Agent) -> bool:
    return agent.role == "orchestrator" or agent.slug == "neuro"


async def _check_domain_free(
    session: AsyncSession, domain: str, exclude_id=None
) -> None:
    """One worker agent per domain (locked system design): a second
    worker for the same domain would never be picked by the jobs'
    first-added lookup anyway, so reject it at write time."""
    result = await session.execute(
        select(Agent).where(Agent.domain == domain, Agent.role == "worker")
    )
    for other in result.scalars().all():
        if exclude_id is None or other.id != exclude_id:
            raise HTTPException(
                status_code=409,
                detail=f"Domain '{domain}' already has a worker agent ('{other.slug}')",
            )


def _slugify(name: str) -> str:
    # đ does not decompose under NFKD, so map it by hand before stripping
    # the remaining diacritics (čćšž -> ccs z).
    mapped = name.replace("đ", "d").replace("Đ", "D")
    decomposed = unicodedata.normalize("NFKD", mapped)
    ascii_only = decomposed.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_only.lower()).strip("-")
    return slug[:90].rstrip("-") or "agent"


async def _unique_slug(session: AsyncSession, name: str) -> str:
    base = _slugify(name)
    candidate = base
    suffix = 2
    while True:
        existing = await session.execute(select(Agent).where(Agent.slug == candidate))
        if existing.scalars().first() is None:
            return candidate
        candidate = f"{base}-{suffix}"
        suffix += 1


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
    await _check_domain_free(session, payload.domain.value)
    agent = Agent(
        slug=await _unique_slug(session, payload.name),
        name=payload.name,
        role="worker",
        domain=payload.domain.value,
        instructions=payload.instructions,
        md_spec_path=None,
        provider_id=payload.provider_id,
        model_override=payload.model_override,
        color_key=payload.color_key,
        allowed_tools=[],
        is_active=True,
    )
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
    if _is_neuro(agent):
        if data.get("domain") is not None:
            raise HTTPException(status_code=409, detail="Neuro cannot be assigned a domain")
        if data.get("is_active") is False:
            raise HTTPException(status_code=409, detail="Neuro cannot be deactivated")
        if data.get("color_key") is not None:
            raise HTTPException(status_code=409, detail="Neuro colour cannot be changed")
    if (
        "instructions" in data
        and data["instructions"] is None
        and not agent.md_spec_path
    ):
        raise HTTPException(
            status_code=422,
            detail="instructions cannot be cleared: the agent has no spec file",
        )
    if "provider_id" in data:
        await _check_provider_exists(session, data["provider_id"])
    if not _is_neuro(agent) and data.get("domain") is not None:
        domain_value = data["domain"].value if hasattr(data["domain"], "value") else data["domain"]
        await _check_domain_free(session, domain_value, exclude_id=agent.id)
    for field, value in data.items():
        if field == "domain" and value is not None:
            value = value.value
        setattr(agent, field, value)
    await session.commit()
    await session.refresh(agent)
    return agent


@router.delete("/{slug}", status_code=204)
async def delete_agent(slug: str, session: AsyncSession = Depends(get_db)) -> Response:
    agent = await _get_agent_or_404(session, slug)
    if _is_neuro(agent):
        raise HTTPException(status_code=409, detail="Neuro cannot be deleted")
    for model in (AgentRun, AgentReport):
        rows = await session.execute(select(model).where(model.agent_id == agent.id))
        for row in list(rows.scalars().all()):
            await session.delete(row)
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
