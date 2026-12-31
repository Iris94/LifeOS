"""Neuro-facing services: the daily briefing over unread domain reports
and pending proposals, and Neuro's compressed chat memory.

Reports/proposals are marked presented only after a briefing that
actually contains them has been generated, so the first time the user
opens the app on a day Neuro can tell them about new recommendations.
Memory compression runs after every 10 processed Neuro chat messages and
keeps a bounded markdown document in the database (domain ``neuro``).
"""

import json
import logging
import re
from datetime import date, datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import async_session_factory
from app.models.agent import Agent
from app.models.agent_proposal import AgentProposal
from app.models.agent_report import AgentReport
from app.models.agent_run import AgentRun
from app.models.memory_note import MemoryNote
from app.models.neuro_briefing import NeuroBriefing
from app.services import documents
from app.services.agent_engine import AgentEngine, AgentEngineError
from app.services.finances.dates import local_today

logger = logging.getLogger(__name__)

NEURO_DOMAIN = "neuro"
NEURO_TITLE = "Neuro memory"
MEMORY_BATCH = 10
MEMORY_MAX_CHARS = 12000


class _MemoryNoteOut(BaseModel):
    kind: Literal["fact", "preference", "date", "commitment", "decision", "open_loop"]
    content: str = Field(min_length=1, max_length=1000)
    expires_at: date | None = None
    confidence: int | None = Field(default=None, ge=1, le=100)


class _MemoryCompressionOut(BaseModel):
    memory_md: str = Field(min_length=1)
    notes: list[_MemoryNoteOut] = Field(default_factory=list)


async def _neuro_agent(session: AsyncSession) -> Agent | None:
    result = await session.execute(select(Agent).where(Agent.slug == "neuro"))
    return result.scalars().first()


async def get_memory_document(session: AsyncSession):
    return await documents.get_document(session, NEURO_DOMAIN)


async def _unpresented(session: AsyncSession):
    reports = list((await session.execute(select(AgentReport))).scalars().all())
    reports = [r for r in reports if r.read_by_neuro_at is None]
    reports.sort(key=lambda r: (r.priority, r.created_at or datetime.min.replace(tzinfo=timezone.utc)))

    proposals = list((await session.execute(select(AgentProposal))).scalars().all())
    proposals = [p for p in proposals if p.status == "pending" and p.presented_at is None]
    proposals.sort(key=lambda p: p.created_at or datetime.min.replace(tzinfo=timezone.utc))
    return reports, proposals


# The briefing is spoken by the avatar: figures, quoted titles and Bosnian
# words would be read out wrong by an English voice.
_UNSPEAKABLE = re.compile(r"[\d\"“”„«»čćžšđČĆŽŠĐ]")
BRIEFING_MAX_SENTENCES = 3


def speakable(text: str, titles: list[str] | None = None) -> str:
    """The sentences of a briefing that can be read aloud, at most three.

    The contract already asks for this; code enforces it, because a model
    sometimes quotes a title or an amount anyway. Titles of one or two words
    are not matched: "Schedule" is also an ordinary word."""
    banned = [t.strip().lower() for t in titles or [] if len(t.split()) >= 3]
    lines = []
    for line in text.splitlines():
        line = re.sub(r"[*_`#]", "", line)
        line = re.sub(r"^\s*(?:[-•]\s*)?(?:\[[^\]]*\]\s*)?", "", line).strip()
        if line:
            lines.append(line if line[-1] in ".!?" else f"{line}.")
    sentences = re.split(r"(?<=[.!?])\s+", " ".join(lines))
    kept = [
        s
        for s in sentences
        if s
        and not _UNSPEAKABLE.search(s)
        and not any(title in s.lower() for title in banned)
    ]
    return " ".join(kept[:BRIEFING_MAX_SENTENCES])


def _spoken_fallback(has_council: bool, has_proposals: bool, has_reports: bool) -> str:
    """Said when the model is unavailable or nothing it wrote is speakable."""
    parts = []
    if has_council:
        parts.append("The council has met and its conclusions are ready to read.")
    if has_proposals:
        parts.append("Your agents are waiting for a decision from you on the Overview.")
    if has_reports:
        parts.append("There are new reports to read.")
    return " ".join(parts) or "No new domain recommendations today."


async def ensure_daily_briefing(
    session: AsyncSession, briefing_date: date | None = None
) -> NeuroBriefing:
    """Return today's briefing, (re)generating it when new unpresented
    reports/proposals have arrived since it was last built. Presented
    items are marked only after a message containing them exists."""
    briefing_date = briefing_date or local_today()
    result = await session.execute(
        select(NeuroBriefing).where(NeuroBriefing.briefing_date == briefing_date)
    )
    existing = result.scalars().first()

    new_reports, new_proposals = await _unpresented(session)

    # A fresh unseen council also counts as news: without this check a
    # same-day council generated after the briefing was built would be
    # swallowed by the early return until tomorrow.
    from app.services import council as council_service

    council_row = await council_service.latest_visible(session)
    council_unseen = (
        {"title": council_row.title, "summary": council_row.summary}
        if council_row is not None
        and council_row.viewed_at is None
        and council_row.summary.strip()
        else None
    )
    # Only a council newer than the briefing is news. An unseen one stays
    # unseen for days, and the app asks every 30 seconds.
    never = datetime.min.replace(tzinfo=timezone.utc)
    council_is_news = (
        council_unseen is not None
        and existing is not None
        and (council_row.created_at or never) > (existing.updated_at or never)
    )
    if existing is not None and not new_reports and not new_proposals and not council_is_news:
        return existing

    reports, proposals = list(new_reports), list(new_proposals)
    if existing is not None:
        # Regenerate over the whole day so far, not just the new batch.
        all_reports = list((await session.execute(select(AgentReport))).scalars().all())
        all_proposals = list(
            (await session.execute(select(AgentProposal))).scalars().all()
        )
        reports_by_id = {str(r.id): r for r in all_reports}
        proposals_by_id = {str(p.id): p for p in all_proposals}
        merged_reports = {
            str(r.id): r
            for r in (reports_by_id[pid] for pid in (existing.report_ids or []) if pid in reports_by_id)
        }
        merged_reports.update({str(r.id): r for r in new_reports})
        merged_proposals = {
            str(p.id): p
            for p in (
                proposals_by_id[pid]
                for pid in (existing.proposal_ids or [])
                if pid in proposals_by_id
            )
        }
        merged_proposals.update({str(p.id): p for p in new_proposals})
        reports = sorted(
            merged_reports.values(),
            key=lambda r: (r.priority, r.created_at or datetime.min.replace(tzinfo=timezone.utc)),
        )
        proposals = sorted(
            merged_proposals.values(),
            key=lambda p: p.created_at or datetime.min.replace(tzinfo=timezone.utc),
        )

    agents = list((await session.execute(select(Agent))).scalars().all())
    agent_names = {agent.id: agent.name for agent in agents}

    run_id = None
    if reports or proposals or council_unseen:
        message = ""
        neuro = await _neuro_agent(session)
        if neuro is not None:
            try:
                briefing_input: dict = {
                    "date": str(briefing_date),
                    "reports": [
                        {
                            "domain": r.domain,
                            "agent": agent_names.get(r.agent_id),
                            "title": r.title,
                            "summary": r.summary,
                            "priority": r.priority,
                        }
                        for r in reports[:10]
                    ],
                    "pending_proposals": [
                        {
                            "id": str(p.id),
                            "domain": p.domain,
                            "agent": agent_names.get(p.agent_id),
                            "kind": p.kind,
                            "title": p.title,
                            "rationale": p.rationale,
                        }
                        for p in proposals[:10]
                    ],
                }
                if council_unseen:
                    briefing_input["council"] = council_unseen
                run = await AgentEngine(session).run_agent(
                    "neuro",
                    briefing_input,
                    triggered_by="cron",
                    task="neuro_daily_briefing",
                )
                run_id = run.id
                message = speakable(
                    (run.output_data or {}).get("result") or "",
                    [p.title for p in proposals] + [r.title for r in reports],
                )
            except Exception:
                logger.exception("Neuro briefing generation failed; using fallback")
        if not message:
            message = _spoken_fallback(
                council_unseen is not None,
                any(p.status == "pending" for p in proposals),
                bool(reports),
            )
    else:
        message = "No new domain recommendations today."

    now = datetime.now(timezone.utc)
    if existing is not None:
        existing.message = message
        if run_id is not None:
            existing.agent_run_id = run_id
        existing.report_ids = [str(r.id) for r in reports]
        existing.proposal_ids = [str(p.id) for p in proposals]
        existing.updated_at = now
        for report in new_reports:
            report.read_by_neuro_at = now
        for proposal in new_proposals:
            proposal.presented_at = now
        await session.commit()
        await session.refresh(existing)
        return existing

    briefing = NeuroBriefing(
        briefing_date=briefing_date,
        message=message,
        agent_run_id=run_id,
        report_ids=[str(r.id) for r in reports],
        proposal_ids=[str(p.id) for p in proposals],
    )
    session.add(briefing)
    for report in reports:
        report.read_by_neuro_at = now
    for proposal in proposals:
        proposal.presented_at = now
    try:
        await session.commit()
    except Exception:
        await session.rollback()
        result = await session.execute(
            select(NeuroBriefing).where(NeuroBriefing.briefing_date == briefing_date)
        )
        raced = result.scalars().first()
        if raced is not None:
            return raced
        raise
    await session.refresh(briefing)
    return briefing


def unread_reports(
    reports: list[AgentReport], proposals: list[AgentProposal]
) -> list[AgentReport]:
    """Reports the user has not confirmed as seen. A review that carries
    proposals is the same event as its proposals, so it is left out."""
    parent_report_ids = {p.report_id for p in proposals if p.report_id is not None}
    return [
        r for r in reports if r.user_seen_at is None and r.id not in parent_report_ids
    ]


async def unseen_event_count(session: AsyncSession) -> int:
    """Overview badge: every pending proposal (it waits for a decision, not
    for being looked at) plus the unread reports."""
    proposals = list((await session.execute(select(AgentProposal))).scalars().all())
    reports = list((await session.execute(select(AgentReport))).scalars().all())
    pending = [p for p in proposals if p.status == "pending"]
    return len(pending) + len(unread_reports(reports, proposals))


async def mark_events_seen(
    session: AsyncSession, report_ids: list, proposal_ids: list
) -> int:
    now = datetime.now(timezone.utc)
    seen = 0
    if report_ids:
        reports = list((await session.execute(select(AgentReport))).scalars().all())
        wanted = {str(rid) for rid in report_ids}
        for report in reports:
            if str(report.id) in wanted and report.user_seen_at is None:
                report.user_seen_at = now
                seen += 1
    if proposal_ids:
        proposals = list((await session.execute(select(AgentProposal))).scalars().all())
        wanted = {str(pid) for pid in proposal_ids}
        for proposal in proposals:
            if str(proposal.id) in wanted and proposal.user_seen_at is None:
                proposal.user_seen_at = now
                seen += 1
    await session.commit()
    return seen


async def upcoming_memory_notes(
    session: AsyncSession, limit: int = 20
) -> list[MemoryNote]:
    """Unexpired durable notes, soonest expiry first (no-expiry last)."""
    notes = list((await session.execute(select(MemoryNote))).scalars().all())
    today = local_today()
    notes = [n for n in notes if n.expires_at is None or n.expires_at >= today]
    notes.sort(
        key=lambda n: (
            n.expires_at is None,
            n.expires_at or date.max,
            -(n.created_at.timestamp() if n.created_at else 0),
        )
    )
    return notes[:limit]


async def _neuro_chat_runs(session: AsyncSession, doc) -> list[AgentRun]:
    neuro = await _neuro_agent(session)
    if neuro is None:
        return []
    runs = list(
        (
            await session.execute(
                select(AgentRun).where(AgentRun.agent_id == neuro.id)
            )
        ).scalars().all()
    )
    runs = [
        r
        for r in runs
        if r.triggered_by == "user" and r.status == "done" and r.output_data
    ]
    runs.sort(key=lambda r: r.created_at or datetime.min.replace(tzinfo=timezone.utc))
    if doc is not None and doc.watermark_at is not None:
        runs = [
            r for r in runs if (r.created_at or datetime.min.replace(tzinfo=timezone.utc)) > doc.watermark_at
        ]
    return runs


async def maybe_compress_neuro_memory(
    session: AsyncSession, *, force: bool = False, extra_material: str | None = None
) -> dict:
    """Compress unprocessed Neuro chat into the memory document once at
    least MEMORY_BATCH new messages exist (or immediately when forced).
    ``extra_material`` (accepted imported notes) joins the transcript as
    one more exchange, so an accepted import can fold into the memory
    document without polluting chat history — and even with no fresh
    chat runs at all."""
    doc = await get_memory_document(session)
    runs = await _neuro_chat_runs(session, doc)
    threshold = 1 if force else MEMORY_BATCH
    if len(runs) < threshold and not extra_material:
        return {"outcome": "not_due", "pending": len(runs)}
    batch = runs[:20]

    neuro = await _neuro_agent(session)
    if neuro is None:
        return {"outcome": "no_neuro", "pending": len(runs)}

    transcript = []
    for run in batch:
        transcript.append(
            {
                "user": (run.input_data or {}).get("message", ""),
                "neuro": (run.output_data or {}).get("result", ""),
                "at": str(run.created_at) if run.created_at else None,
            }
        )
    if extra_material:
        transcript.append(
            {
                "user": "[Accepted imported conversation notes]",
                "neuro": extra_material.strip(),
                "at": None,
            }
        )
    run = await AgentEngine(session).run_agent(
        "neuro",
        {
            "current_memory": doc.content_md if doc else "",
            "messages": transcript,
        },
        triggered_by="cron",
        task="neuro_memory_compress",
    )
    raw = ((run.output_data or {}).get("result") or "").strip()
    if not raw:
        raise AgentEngineError("Neuro memory compression returned empty content")
    content = raw
    notes_out: list[_MemoryNoteOut] = []
    try:
        parsed = _MemoryCompressionOut.model_validate(json.loads(raw))
        content = parsed.memory_md.strip()
        notes_out = parsed.notes
    except (ValueError, ValidationError):
        if raw.startswith("{"):
            raise AgentEngineError("Neuro memory compression returned invalid JSON")
        # Plain-markdown replies still compress; they just yield no notes.
    if not content:
        raise AgentEngineError("Neuro memory compression returned empty memory")
    if len(content) > MEMORY_MAX_CHARS:
        cut = content.rfind("\n", 0, MEMORY_MAX_CHARS)
        content = content[: cut if cut > 0 else MEMORY_MAX_CHARS]

    # Insert only new durable notes (dedupe on kind + normalized content).
    existing_notes = list((await session.execute(select(MemoryNote))).scalars().all())
    known = {(n.kind, n.content.strip().lower()) for n in existing_notes}
    notes_added = 0
    for note in notes_out:
        key = (note.kind, note.content.strip().lower())
        if key in known:
            continue
        known.add(key)
        session.add(
            MemoryNote(
                kind=note.kind,
                content=note.content.strip(),
                source_run_id=run.id,
                confidence=note.confidence,
                expires_at=note.expires_at,
            )
        )
        notes_added += 1
    if notes_added:
        await session.commit()

    last = batch[-1] if batch else None
    doc, revision = await documents.replace_document_content(
        session,
        domain=NEURO_DOMAIN,
        title=NEURO_TITLE,
        content_md=content,
        cadence="memory_compress",
        agent_id=neuro.id,
        agent_run_id=run.id,
        watermark_run_id=last.id if last else None,
        watermark_at=last.created_at if last else None,
    )
    return {
        "outcome": "done",
        "processed": len(batch),
        "notes_added": notes_added,
        "document_id": str(doc.id),
        "document_version": doc.version,
        "revision_id": str(revision.id) if revision else None,
        "agent_run_id": str(run.id),
    }


async def compress_neuro_memory_background() -> None:
    try:
        async with async_session_factory() as session:
            await maybe_compress_neuro_memory(session)
    except Exception:
        logger.exception("Neuro memory compression failed")
