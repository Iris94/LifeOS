from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import encrypt_api_key
from app.models.agent import Agent
from app.models.agent_run import AgentRun
from app.models.ai_provider import AiProvider
from app.models.schemas import (
    ProviderBalanceResponse,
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


async def _attach_usage(session: AsyncSession, providers: list[AiProvider]) -> None:
    """Last-30-days tokens/runs from our own run log, by provider name.

    `agent_runs.output_data.provider` records who actually answered, so
    this stays true even after an agent is reassigned to another provider.
    """
    since = datetime.now(timezone.utc) - timedelta(days=30)
    result = await session.execute(
        select(AgentRun).where(AgentRun.created_at >= since)
    )
    totals: dict[str, list[int]] = {}
    for run in result.scalars().all():
        name = str((run.output_data or {}).get("provider") or "")
        if not name:
            continue
        bucket = totals.setdefault(name, [0, 0, 0])
        bucket[0] += run.tokens_in or 0
        bucket[1] += run.tokens_out or 0
        bucket[2] += 1
    for provider in providers:
        tokens_in, tokens_out, runs = totals.get(provider.name, [0, 0, 0])
        provider.tokens_30d_in = tokens_in  # type: ignore[attr-defined]
        provider.tokens_30d_out = tokens_out  # type: ignore[attr-defined]
        provider.runs_30d = runs  # type: ignore[attr-defined]


@router.get("", response_model=list[ProviderResponse])
async def list_providers(session: AsyncSession = Depends(get_db)) -> list[AiProvider]:
    result = await session.execute(select(AiProvider).order_by(AiProvider.created_at))
    providers = list(result.scalars().all())
    await _attach_usage(session, providers)
    return providers


@router.get("/{provider_id}", response_model=ProviderResponse)
async def get_provider(
    provider_id: UUID, session: AsyncSession = Depends(get_db)
) -> AiProvider:
    provider = await _get_provider_or_404(session, provider_id)
    await _attach_usage(session, [provider])
    return provider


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


@router.post("/{provider_id}/balance", response_model=ProviderBalanceResponse)
async def provider_balance(
    provider_id: UUID, session: AsyncSession = Depends(get_db)
) -> ProviderBalanceResponse:
    provider = await _get_provider_or_404(session, provider_id)
    return ProviderBalanceResponse(**await LLMRouter(session).provider_balance(provider))
