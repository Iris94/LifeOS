"""Agent reports: the short summary a domain review leaves for Neuro.

Shared by every domain review (the mechanics are system-level); what goes
into the summary and payload stays domain-specific in the caller.
"""

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent_report import AgentReport


async def create_report(
    session: AsyncSession,
    *,
    domain: str,
    agent_id,
    run_id,
    title: str,
    summary: str,
    priority: int,
    payload: dict,
) -> AgentReport:
    report = AgentReport(
        agent_id=agent_id,
        run_id=run_id,
        domain=domain,
        title=title[:300],
        summary=summary,
        priority=max(1, min(3, priority)),
        payload=payload,
    )
    session.add(report)
    await session.commit()
    await session.refresh(report)
    return report
