from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import encrypt_api_key
from app.models.agent import Agent
from app.models.ai_provider import AiProvider
from app.models.schemas import (
    ProviderCreate,
    ProviderResponse,
    ProviderUpdate,
    TestConnectionResponse,
)
from app.services.llm_router import LLMRouter, LLMRouterError

router = APIRouter(prefix="/providers", tags=["providers"])


async def _get_provider_or_404(session: AsyncSession, provider_id: UUID) -> AiProvider:
    provider = await session.get(AiProvider, provider_id)
    if provider is None:
        raise HTTPException(status_code=404, detail="Provider not found")
    return provider


@router.get("", response_model=list[ProviderResponse])
async def list_providers(session: AsyncSession = Depends(get_db)) -> list[AiProvider]:
    result = await session.execute(select(AiProvider).order_by(AiProvider.created_at))
    return list(result.scalars().all())


@router.get("/{provider_id}", response_model=ProviderResponse)
async def get_provider(
    provider_id: UUID, session: AsyncSession = Depends(get_db)
) -> AiProvider:
    return await _get_provider_or_404(session, provider_id)


@router.post("", response_model=ProviderResponse, status_code=201)
async def create_provider(
    payload: ProviderCreate, session: AsyncSession = Depends(get_db)
) -> AiProvider:
    provider = AiProvider(
        name=payload.name,
        base_url=str(payload.base_url).rstrip("/"),
        api_key_encrypted=encrypt_api_key(payload.api_key),
        default_model=payload.default_model,
        is_active=payload.is_active,
    )
    session.add(provider)
    await session.commit()
    await session.refresh(provider)
    return provider


@router.patch("/{provider_id}", response_model=ProviderResponse)
async def update_provider(
    provider_id: UUID,
    payload: ProviderUpdate,
    session: AsyncSession = Depends(get_db),
) -> AiProvider:
    provider = await _get_provider_or_404(session, provider_id)
    data = payload.model_dump(exclude_unset=True)
    api_key = data.pop("api_key", None)
    if api_key:
        provider.api_key_encrypted = encrypt_api_key(api_key)
    if data.get("base_url") is not None:
        data["base_url"] = str(data["base_url"]).rstrip("/")
    for field, value in data.items():
        setattr(provider, field, value)
    await session.commit()
    await session.refresh(provider)
    return provider


@router.delete("/{provider_id}", status_code=204)
async def delete_provider(
    provider_id: UUID, session: AsyncSession = Depends(get_db)
) -> Response:
    provider = await _get_provider_or_404(session, provider_id)
    result = await session.execute(
        select(Agent).where(Agent.provider_id == provider_id)
    )
    assigned = result.scalars().first()
    if assigned is not None:
        raise HTTPException(
            status_code=409,
            detail=f"Provider is assigned to agent '{assigned.slug}'; reassign it first",
        )
    await session.delete(provider)
    await session.commit()
    return Response(status_code=204)


@router.post("/{provider_id}/test", response_model=TestConnectionResponse)
async def test_provider_connection(
    provider_id: UUID, session: AsyncSession = Depends(get_db)
) -> TestConnectionResponse:
    provider = await _get_provider_or_404(session, provider_id)
    router_service = LLMRouter(session)
    try:
        latency_ms = await router_service.test_connection(provider)
    except LLMRouterError as exc:
        return TestConnectionResponse(
            ok=False,
            provider_id=provider.id,
            model=provider.default_model,
            error=str(exc),
        )
    return TestConnectionResponse(
        ok=True,
        provider_id=provider.id,
        model=provider.default_model,
        latency_ms=latency_ms,
    )
