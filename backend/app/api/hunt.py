from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.hunt import Hunt
from app.models.schemas import HuntCreate, HuntEntryOut, HuntEntryUpdate, HuntOut, HuntUpdate
from app.services.hunt import reviews
from app.services.hunt.errors import HuntNotFoundError, HuntValidationError
from app.services.hunt.hunts import (
    create_hunt,
    delete_hunt,
    get_hunt,
    list_entries,
    list_hunts,
    set_entry_status,
    update_hunt,
)
from app.services.hunt.hunts import attach_details

router = APIRouter(prefix="/hunt", tags=["hunt"])


@asynccontextmanager
async def _http_errors() -> AsyncIterator[None]:
    try:
        yield
    except HuntNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except HuntValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


async def _out(session: AsyncSession, hunt: Hunt) -> Hunt:
    await attach_details(session, [hunt])
    return hunt


@router.get("", response_model=list[HuntOut])
async def list_all(session: AsyncSession = Depends(get_db)) -> list:
    rows = await list_hunts(session)
    await attach_details(session, rows)
    return rows


@router.post("", response_model=HuntOut, status_code=201)
async def create(
    payload: HuntCreate,
    background_tasks: BackgroundTasks,
    session: AsyncSession = Depends(get_db),
) -> Hunt:
    async with _http_errors():
        hunt = await create_hunt(session, payload)
    background_tasks.add_task(reviews.intake_background, hunt.id)
    return await _out(session, hunt)


@router.get("/{hunt_id}", response_model=HuntOut)
async def get_one(hunt_id: UUID, session: AsyncSession = Depends(get_db)) -> Hunt:
    async with _http_errors():
        hunt = await get_hunt(session, hunt_id)
    return await _out(session, hunt)


@router.patch("/{hunt_id}", response_model=HuntOut)
async def update(
    hunt_id: UUID, payload: HuntUpdate, session: AsyncSession = Depends(get_db)
) -> Hunt:
    async with _http_errors():
        hunt = await update_hunt(session, hunt_id, payload)
    return await _out(session, hunt)


@router.delete("/{hunt_id}", status_code=204)
async def delete(hunt_id: UUID, session: AsyncSession = Depends(get_db)) -> None:
    async with _http_errors():
        await delete_hunt(session, hunt_id)


@router.get("/{hunt_id}/entries", response_model=list[HuntEntryOut])
async def entries(
    hunt_id: UUID,
    status: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_db),
) -> list:
    async with _http_errors():
        await get_hunt(session, hunt_id)
        return await list_entries(session, hunt_id, limit=limit, offset=offset, status=status)


@router.patch("/{hunt_id}/entries/{entry_id}", response_model=HuntEntryOut)
async def set_status(
    hunt_id: UUID,
    entry_id: UUID,
    payload: HuntEntryUpdate,
    session: AsyncSession = Depends(get_db),
):
    async with _http_errors():
        return await set_entry_status(session, hunt_id, entry_id, payload.status)
