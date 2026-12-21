from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.schemas import CouncilOut
from app.services import council as council_service

router = APIRouter(prefix="/council", tags=["council"])


@router.get("/latest", response_model=CouncilOut | None)
async def latest_council(session: AsyncSession = Depends(get_db)) -> object:
    row = await council_service.latest_visible(session)
    return CouncilOut.from_row(row) if row is not None else None


@router.post("/{session_id}/seen", response_model=CouncilOut)
async def mark_council_seen(
    session_id: UUID, session: AsyncSession = Depends(get_db)
) -> object:
    row = await council_service.mark_viewed(session, session_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Council session not found")
    return CouncilOut.from_row(row)
