"""Chat history storage and the monthly retention job.

One thread per agent in ``chat_messages``. Retention (monthly): first
compress (Neuro memory via its existing watermark flow; worker agents'
old threads into their domain documents when there is enough material),
then delete raw messages older than 90 days, then slim old chat
``agent_runs`` down to metadata. Nothing here runs on a per-message path
except recording."""

from datetime import date, datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import Agent
from app.models.agent_run import AgentRun
from app.models.chat_message import ChatMessage
from app.services import documents
from app.services.finances.dates import local_today

RETENTION_DAYS = 90
RECENT_LIMIT = 20


async def record_message(
    session: AsyncSession,
    *,
    agent_slug: str,
    role: str,
    text: str,
    run_id: UUID | None = None,
    subagent_summary: str | None = None,
    conversation_id: UUID | None = None,
) -> ChatMessage:
    message = ChatMessage(
        agent_slug=agent_slug,
        role=role,
        text=text,
        subagent_summary=subagent_summary,
        run_id=run_id,
        conversation_id=conversation_id,
    )
    session.add(message)
    await session.commit()
    await session.refresh(message)
    return message


async def recent_messages(
    session: AsyncSession,
    agent_slug: str,
    limit: int = RECENT_LIMIT,
    conversation_id: UUID | None = None,
) -> list[ChatMessage]:
    stmt = select(ChatMessage).where(ChatMessage.agent_slug == agent_slug)
    if conversation_id is not None:
        stmt = stmt.where(ChatMessage.conversation_id == conversation_id)
    rows = list(
        (await session.execute(stmt.order_by(ChatMessage.created_at.desc()).limit(limit)))
        .scalars()
        .all()
    )
    return rows[::-1]


async def history(
    session: AsyncSession,
    agent_slug: str,
    limit: int = 200,
    conversation_id: UUID | None = None,
) -> list[ChatMessage]:
    return await recent_messages(
        session, agent_slug, limit=limit, conversation_id=conversation_id
    )


async def list_conversations(session: AsyncSession, agent_slug: str) -> list[dict]:
    """Session summaries for the history panel, most recently active first."""
    rows = list(
        (
            await session.execute(
                select(ChatMessage)
                .where(ChatMessage.agent_slug == agent_slug)
                .order_by(ChatMessage.created_at.asc())
            )
        ).scalars().all()
    )
    rows.sort(key=lambda r: (r.created_at or datetime.min.replace(tzinfo=timezone.utc)))
    grouped: dict[object, dict] = {}
    order: list[object] = []
    for row in rows:
        key = row.conversation_id
        if key not in grouped:
            grouped[key] = {
                "id": key,
                "agent_slug": agent_slug,
                "started_at": row.created_at,
                "last_at": row.created_at,
                "message_count": 0,
                "preview": (row.text or "")[:120],
            }
            order.append(key)
        group = grouped[key]
        group["last_at"] = row.created_at
        group["message_count"] += 1
        if group["preview"] == "" and row.text:
            group["preview"] = row.text[:120]
    return sorted(
        (grouped[key] for key in order),
        key=lambda g: g["last_at"],
        reverse=True,
    )


async def _compress_worker_threads(
    session: AsyncSession, cutoff: datetime
) -> tuple[dict[str, int], set[str]]:
    """Summarise each worker agent's pre-cutoff thread into its domain
    document (only when there is enough material to be worth a call).
    Returns (compressed counts, slugs whose compression came back empty
    and whose raw messages must survive this run)."""
    from app.services.agent_engine import AgentEngine

    compressed: dict[str, int] = {}
    failed: set[str] = set()
    agents = list((await session.execute(select(Agent))).scalars().all())
    for agent in agents:
        if not agent.domain or agent.slug == "neuro":
            continue
        old = list(
            (
                await session.execute(
                    select(ChatMessage)
                    .where(
                        ChatMessage.agent_slug == agent.slug,
                        ChatMessage.created_at < cutoff,
                    )
                    .order_by(ChatMessage.created_at)
                )
            ).scalars().all()
        )
        if len(old) < 5:
            continue
        doc = await documents.get_document(session, agent.domain)
        run = await AgentEngine(session).run_agent(
            agent.slug,
            {
                "messages": [
                    {
                        "role": m.role,
                        "text": m.text[:2000],
                        "at": str(m.created_at) if m.created_at else None,
                    }
                    for m in old
                ],
                "previous_document": (
                    documents.document_excerpt(doc.content_md, 12000) if doc else ""
                ),
            },
            triggered_by="cron",
            task="chat_compress",
            json_mode=False,
        )
        section = ((run.output_data or {}).get("result") or "").strip()
        if not section:
            failed.add(agent.slug)
            continue
        await documents.append_document_section(
            session,
            domain=agent.domain,
            title=f"{agent.domain.title()} notes",
            heading=f"Compressed chat — before {cutoff.date().isoformat()}",
            section_md=section,
            cadence="chat_retention",
            agent_id=agent.id,
            agent_run_id=run.id,
        )
        compressed[agent.slug] = len(old)
    return compressed, failed


async def _trim_old_chat_runs(session: AsyncSession, cutoff: datetime) -> int:
    """Slim pre-cutoff chat runs to metadata: the message text lives in
    chat_messages, and the full model input (memory + documents) must not
    accumulate forever in agent_runs."""
    agents = {
        a.id: a.slug
        for a in (await session.execute(select(Agent))).scalars().all()
    }
    runs = list(
        (
            await session.execute(
                select(AgentRun).where(
                    AgentRun.triggered_by == "user",
                    AgentRun.created_at < cutoff,
                )
            )
        ).scalars().all()
    )
    trimmed = 0
    for run in runs:
        changed = False
        if isinstance(run.input_data, dict) and "message" in run.input_data:
            message = str(run.input_data.get("message") or "")
            run.input_data = {
                "trimmed": True,
                "agent": agents.get(run.agent_id),
                "message_chars": len(message),
            }
            changed = True
        if isinstance(run.output_data, dict) and "result" in run.output_data:
            result = str(run.output_data.get("result") or "")
            run.output_data = {
                "trimmed": True,
                "provider": run.output_data.get("provider"),
                "model": run.output_data.get("model"),
                "failures": run.output_data.get("failures"),
                "result_chars": len(result),
            }
            changed = True
        if changed:
            trimmed += 1
    if trimmed:
        await session.commit()
    return trimmed


async def run_retention(
    session: AsyncSession, *, today: date | None = None
) -> dict:
    """Monthly: compress what is worth keeping, delete raw older than
    90 days, slim old chat runs. Neuro memory compression is drained
    first (it owns the watermark) so nothing is deleted uncompressed."""
    from app.services import neuro

    today = today or local_today()
    cutoff = datetime.combine(today - timedelta(days=RETENTION_DAYS), datetime.min.time(), tzinfo=timezone.utc)

    drained = 0
    for _ in range(5):
        result = await neuro.maybe_compress_neuro_memory(session, force=True)
        if result.get("outcome") != "done":
            break
        drained += int(result.get("processed") or 0)
        if int(result.get("processed") or 0) < 20:
            break

    compressed, failed = await _compress_worker_threads(session, cutoff)

    old = list(
        (
            await session.execute(
                select(ChatMessage).where(ChatMessage.created_at < cutoff)
            )
        ).scalars().all()
    )
    # Agents whose compression came back empty keep their raw messages
    # for the next monthly run instead of losing them uncompressed.
    protected = set(failed)

    deleted = 0
    for message in old:
        if message.agent_slug in protected:
            continue
        await session.delete(message)
        deleted += 1
    if deleted:
        await session.commit()

    trimmed = await _trim_old_chat_runs(session, cutoff)
    return {
        "outcome": "done",
        "neuro_messages_compressed": drained,
        "worker_threads_compressed": compressed,
        "messages_deleted": deleted,
        "runs_trimmed": trimmed,
        "cutoff": cutoff.date().isoformat(),
    }
