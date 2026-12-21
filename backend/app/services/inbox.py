"""Agent inbox: latest facts per domain, before any job synthesises them.

Domain services emit on create/update (one row per target domain); chat
turns read unconsumed rows as live context and successful domain reviews
mark their domain's rows consumed (see jobs.run_job). This is the
uniform live-facts path for every domain — the per-domain live lists in
chat extracts (open goals, events, vehicles) remain for actions that
need entity ids.
"""

import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent_inbox import AgentInbox

logger = logging.getLogger(__name__)


async def emit(
    session: AsyncSession,
    *,
    domain: str,
    origin_domain: str | None,
    source_table: str,
    source_id: str,
    kind: str,
    payload: dict,
) -> None:
    """Upsert one fact for a target domain. Fail-soft: an inbox write
    must never break the user action that produced the fact."""
    try:
        result = await session.execute(
            select(AgentInbox).where(
                AgentInbox.domain == domain,
                AgentInbox.source_table == source_table,
                AgentInbox.source_id == source_id,
                AgentInbox.kind == kind,
            )
        )
        row = result.scalars().first()
        if row is None:
            session.add(
                AgentInbox(
                    domain=domain,
                    origin_domain=origin_domain,
                    source_table=source_table,
                    source_id=source_id,
                    kind=kind,
                    payload=payload,
                )
            )
        else:
            row.origin_domain = origin_domain
            row.payload = payload
            row.consumed_at = None
            row.created_at = datetime.now(timezone.utc)
        await session.commit()
    except Exception:
        logger.warning("Inbox emit failed for %s/%s", domain, kind, exc_info=True)
        try:
            await session.rollback()
        except Exception:
            pass


async def emit_many(session: AsyncSession, domains: list[str], **kwargs) -> None:
    """Emit the same fact to several target domains (primary + extras),
    de-duplicated, skipping empties."""
    seen: list[str] = []
    for domain in domains:
        if domain and domain not in seen:
            seen.append(domain)
    for domain in seen:
        await emit(session, domain=domain, **kwargs)


async def unread_ids(session: AsyncSession, domain: str) -> set[str]:
    """Ids of currently unread facts (wave-2 snapshot/diff helper)."""
    try:
        result = await session.execute(
            select(AgentInbox.id).where(
                AgentInbox.domain == domain, AgentInbox.consumed_at.is_(None)
            )
        )
        return {str(row[0]) for row in result.all()}
    except Exception:
        logger.warning("Inbox id read failed for %s", domain, exc_info=True)
        return set()


async def unread(session: AsyncSession, domain: str, limit: int = 15) -> list[dict]:
    """Latest unconsumed facts for a domain, newest first."""
    try:
        result = await session.execute(
            select(AgentInbox)
            .where(AgentInbox.domain == domain, AgentInbox.consumed_at.is_(None))
            .order_by(AgentInbox.created_at.desc())
            .limit(limit)
        )
        return [
            {
                "origin_domain": row.origin_domain,
                "source_table": row.source_table,
                "kind": row.kind,
                "payload": row.payload,
                "created_at": str(row.created_at),
            }
            for row in result.scalars().all()
        ]
    except Exception:
        logger.warning("Inbox read failed for %s", domain, exc_info=True)
        return []


async def tombstone(
    session: AsyncSession,
    domains: list[str],
    *,
    origin_domain: str | None,
    source_table: str,
    source_id: str,
    payload: dict | None = None,
) -> None:
    """Emit a deleted-fact notice to domains that previously saw the
    entity (untag/delete), so agents stop acting on the stale fact.
    ``payload`` carries the last-known snapshot (title/status/…) so the
    receiving agent can tell *what* disappeared without re-querying."""
    await emit_many(
        session,
        domains,
        origin_domain=origin_domain,
        source_table=source_table,
        source_id=source_id,
        kind="deleted",
        payload=payload or {},
    )


async def consume(
    session: AsyncSession, domain: str, before: datetime | None = None
) -> None:
    """Mark a domain's inbox rows consumed (a synthesis review has
    re-queried the same tables into the document). Rows created after
    ``before`` (emitted mid-review) stay unread. Fail-soft."""
    try:
        stmt = select(AgentInbox).where(
            AgentInbox.domain == domain, AgentInbox.consumed_at.is_(None)
        )
        if before is not None:
            stmt = stmt.where(AgentInbox.created_at <= before)
        result = await session.execute(stmt)
        now = datetime.now(timezone.utc)
        for row in result.scalars().all():
            row.consumed_at = now
        await session.commit()
    except Exception:
        logger.warning("Inbox consume failed for %s", domain, exc_info=True)
        try:
            await session.rollback()
        except Exception:
            pass
