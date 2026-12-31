from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.agent_proposal import AgentProposal
from app.models.schemas import EventsSeenRequest
from app.services import neuro

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/briefing")
async def briefing(session: AsyncSession = Depends(get_db)) -> dict:
    """Today's Neuro briefing, generated/regenerated on first load of the
    day (and whenever new unpresented events arrived since)."""
    current = await neuro.ensure_daily_briefing(session)
    suggestions: list[str] = []
    if current.proposal_ids:
        proposals = list(
            (await session.execute(select(AgentProposal))).scalars().all()
        )
        by_id = {str(p.id): p.title for p in proposals}
        suggestions = [
            by_id[pid] for pid in current.proposal_ids if pid in by_id
        ][:3]
    # generatedAt is the briefing *version*: updated_at changes on every
    # same-day regeneration, so the avatar bubble can tell a new version
    # of today's briefing from the one already shown/spoken.
    generated_at = current.updated_at
    return {
        "agent": "neuro",
        "message": current.message,
        "suggestions": suggestions,
        "generatedAt": generated_at.isoformat() if generated_at else "",
        "reportIds": list(current.report_ids or []),
        "proposalIds": list(current.proposal_ids or []),
        "unseenCount": await neuro.unseen_event_count(session),
    }


@router.get("/events/count")
async def events_count(session: AsyncSession = Depends(get_db)) -> dict:
    return {"count": await neuro.unseen_event_count(session)}


@router.post("/events/seen")
async def events_seen(
    payload: EventsSeenRequest, session: AsyncSession = Depends(get_db)
) -> dict:
    seen = await neuro.mark_events_seen(
        session, payload.report_ids, payload.proposal_ids
    )
    return {"seen": seen, "count": await neuro.unseen_event_count(session)}
