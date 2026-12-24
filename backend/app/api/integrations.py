from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.schemas import (
    IntegrationOut,
    IntegrationSecret,
    IntegrationTestOut,
    RepositoryOut,
)
from app.services import research, voice_stt
from app.services.integrations import github, store
from app.services.integrations.store import IntegrationError

router = APIRouter(prefix="/integrations", tags=["integrations"])

IntegrationKind = Literal["github", "exa", "tavily", "groq"]


@router.get("", response_model=list[IntegrationOut])
async def list_integrations(session: AsyncSession = Depends(get_db)) -> list[dict]:
    return await store.list_integrations(session)


@router.put("/{kind}", status_code=204)
async def save_integration(
    kind: IntegrationKind, payload: IntegrationSecret, session: AsyncSession = Depends(get_db)
) -> None:
    await store.save_secret(session, kind, payload.secret)


@router.delete("/{kind}", status_code=204)
async def remove_integration(
    kind: IntegrationKind, session: AsyncSession = Depends(get_db)
) -> None:
    await store.delete_integration(session, kind)


@router.post("/{kind}/test", response_model=IntegrationTestOut)
async def test_integration(
    kind: IntegrationKind, session: AsyncSession = Depends(get_db)
) -> dict:
    """Asks the service one small question with the stored secret."""
    try:
        secret = await store.get_secret(session, kind)
        if secret is None:
            raise HTTPException(status_code=404, detail="This service is not connected")
        if kind == "github":
            async with github.GitHub(secret) as client:
                count = len(await client.repositories())
            detail = f"{count} personal {'repository' if count == 1 else 'repositories'}"
        elif kind == voice_stt.KIND:
            await voice_stt.check_key(secret)
            detail = "Voice input works"
        else:
            # A test is a paid request too.
            if not await store.count_use(session, kind):
                raise HTTPException(
                    status_code=429, detail="Today's searches are used up. Try again tomorrow"
                )
            await research.ask(
                kind, secret, research.SearchQuery(query="FastAPI release notes", max_results=1)
            )
            detail = "Search works"
    except IntegrationError as exc:
        await store.mark(session, kind, str(exc))
        return {"ok": False, "detail": str(exc)}
    await store.mark(session, kind)
    return {"ok": True, "detail": detail}


@router.get("/github/repositories", response_model=list[RepositoryOut])
async def list_repositories(session: AsyncSession = Depends(get_db)) -> list[dict]:
    try:
        async with await github.connect(session) as client:
            return await client.repositories()
    except IntegrationError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
