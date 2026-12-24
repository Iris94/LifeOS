"""Hunt intake: after a new hunt, ask for the one missing thing that
would most change what the searches look for. Mirrors the projects
intake; hunts have no weekly living-document review in this phase."""

import json
import logging
from uuid import UUID

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.hunt import Hunt
from app.services.agent_engine import AgentEngine, find_domain_agent
from app.services.finances.dates import local_today
from app.services.hunt.hunts import DOMAIN, ask_question, get_hunt, hunt_facts

logger = logging.getLogger(__name__)


class HuntIntakeOut(BaseModel):
    question: str | None = None


async def run_intake(session: AsyncSession, hunt: Hunt) -> bool:
    """Looks at a new hunt once and asks for the one missing thing that
    matters most, if anything is missing. True when a question was asked."""
    agent = await find_domain_agent(session, DOMAIN)
    if agent is None:
        return False
    facts = await hunt_facts(session, hunt, local_today())
    run = await AgentEngine(session).run_agent(
        agent.slug,
        {"hunt": facts},
        triggered_by="user",
        task="hunt_intake",
        json_mode=True,
    )
    out = HuntIntakeOut.model_validate(
        json.loads((run.output_data or {}).get("result") or "")
    )
    return await ask_question(session, hunt, out.question or "", agent.id, run.id)


async def intake_background(hunt_id: UUID) -> None:
    """After the response of a new hunt: own session, never raises."""
    from app.core.database import async_session_factory

    try:
        async with async_session_factory() as session:
            await run_intake(session, await get_hunt(session, hunt_id))
    except Exception:
        logger.exception("Intake of hunt %s failed", hunt_id)
