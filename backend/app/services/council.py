"""Council: a periodic round-table of Neuro and every domain agent.

Generation is fully computer-choreographed, never agent-improvised:
Neuro opens with the cross-domain picture and 1–2 questions, every
domain agent gives a <=120-word statement from its own document +
inbox facts, Neuro interjects twice, agents answer the questions,
Neuro closes with the synthesis that Neuro's daily summary then prioritises.
The transcript is stored whole in ``council_sessions``; only the
latest session is presented, a viewed one leaves the stage three
days after viewing, and an unseen older one is replaced by a new
council. Each agent keeps only its own spoken lines (they already
live in its domain document synthesis); the closing summary is what
the Overview surfaces.
"""

import json
import logging
from datetime import datetime, timedelta, timezone
from uuid import UUID

from pydantic import AliasChoices, BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import Agent
from app.models.council_session import CouncilSession
from app.services import documents, inbox
from app.services.agent_engine import AgentEngine, find_domain_agent

logger = logging.getLogger(__name__)

DOMAIN_ORDER = ("body", "finances", "car", "goals", "schedule", "projects", "hunt")
VIEW_WINDOW_DAYS = 3


class _OpeningOut(BaseModel):
    opening: str
    questions: list[str] = []


class _ClosingOut(BaseModel):
    title: str = ""
    summary: str


def _cap_words(text: str, limit: int) -> str:
    words = text.split()
    if len(words) <= limit:
        return text.strip()
    return " ".join(words[:limit]).rstrip() + "…"


async def _domain_context(session: AsyncSession, domain: str) -> dict:
    doc = await documents.get_document(session, domain)
    return {
        "domain": domain,
        "document_excerpt": (
            documents.document_excerpt(doc.content_md, 4000) if doc else ""
        ),
        "inbox_facts": await inbox.unread(session, domain, limit=5),
    }


def _transcript_view(transcript: list[dict], limit: int = 14) -> list[dict]:
    return [
        {
            "agent": m.get("agent_name"),
            "round": m.get("round"),
            "kind": m.get("kind"),
            "text": (m.get("text") or "")[:400],
        }
        for m in transcript[-limit:]
    ]


class _TranslationItem(BaseModel):
    index: int
    # Models often echo the input key name ("text") despite the
    # contract asking for text_bs; accept both.
    text_bs: str = Field(validation_alias=AliasChoices("text_bs", "text"))


class _TranslationOut(BaseModel):
    title_bs: str = ""
    summary_bs: str = ""
    messages_bs: list[_TranslationItem] = []


async def translate_council_texts(
    session: AsyncSession, title: str, summary: str, transcript: list[dict]
) -> tuple[str, str, list[dict]]:
    """Bosnian display translation of a council (English stays stored).

    One Neuro call; on any failure returns empty bs fields and the
    untouched transcript (frontend falls back to the English text)."""
    try:
        run = await AgentEngine(session).run_agent(
            "neuro",
            {
                "title": title,
                "summary": summary,
                "messages": [
                    {"index": i, "text": m.get("text") or ""}
                    for i, m in enumerate(transcript)
                ],
            },
            triggered_by="cron",
            task="council_translate",
            json_mode=True,
        )
        parsed = _TranslationOut.model_validate(
            json.loads((run.output_data or {}).get("result") or "")
        )
    except Exception:
        logger.exception("Council translation failed; keeping English only")
        return "", "", transcript
    by_index = {item.index: item.text_bs for item in parsed.messages_bs}
    translated = []
    for i, message in enumerate(transcript):
        copy = dict(message)
        if by_index.get(i):
            copy["text_bs"] = by_index[i]
        translated.append(copy)
    return parsed.title_bs.strip(), parsed.summary_bs.strip(), translated


async def translate_council_row(session: AsyncSession, row: CouncilSession) -> CouncilSession:
    """Backfill Bosnian fields on an existing stored council."""
    title_bs, summary_bs, transcript = await translate_council_texts(
        session, row.title, row.summary, list(row.transcript or [])
    )
    row.title_bs = title_bs
    row.summary_bs = summary_bs
    row.transcript = transcript
    await session.commit()
    await session.refresh(row)
    return row


async def generate_council(session: AsyncSession) -> CouncilSession | None:
    """Run one council end to end and persist it. Returns None when
    Neuro is not configured."""
    neuro = (
        await session.execute(select(Agent).where(Agent.slug == "neuro"))
    ).scalars().first()
    if neuro is None:
        return None
    engine = AgentEngine(session)

    participants: list[tuple[str, Agent]] = []
    for domain in DOMAIN_ORDER:
        agent = await find_domain_agent(session, domain)
        if agent is not None:
            participants.append((domain, agent))

    memory_doc = await documents.get_document(session, "neuro")
    contexts = {
        domain: await _domain_context(session, domain) for domain, _ in participants
    }
    transcript: list[dict] = []

    def add(round_no: int, kind: str, agent: Agent, domain: str | None, text: str) -> None:
        transcript.append(
            {
                "round": round_no,
                "kind": kind,
                "agent_slug": agent.slug,
                "agent_name": agent.name,
                "domain": domain,
                "text": text,
            }
        )

    # Round 1 — Neuro opens with the whole picture + agenda questions.
    questions: list[str] = []
    try:
        run = await engine.run_agent(
            "neuro",
            {
                "memory_excerpt": (
                    documents.document_excerpt(memory_doc.content_md, 4000)
                    if memory_doc
                    else ""
                ),
                "domains": [
                    {"agent": agent.name, **contexts[domain]}
                    for domain, agent in participants
                ],
            },
            triggered_by="cron",
            task="council_opening",
            json_mode=True,
        )
        raw = (run.output_data or {}).get("result") or ""
        try:
            opening = _OpeningOut.model_validate(json.loads(raw))
            opening_text, questions = opening.opening.strip(), opening.questions[:2]
        except (ValueError, ValidationError):
            opening_text, questions = raw.strip(), []
    except Exception:
        logger.exception("Council opening failed")
        opening_text = "Council convenes to review the overall situation across domains."
    if opening_text:
        add(1, "opening", neuro, None, _cap_words(opening_text, 120))

    # Round 1 — statements in domain order, Neuro interjects twice.
    statements_ok = 0
    for index, (domain, agent) in enumerate(participants):
        try:
            run = await engine.run_agent(
                agent.slug,
                {
                    "round": 1,
                    "role": "statement",
                    "transcript_so_far": _transcript_view(transcript),
                    "your_domain_facts": contexts[domain],
                },
                triggered_by="cron",
                task="council_statement",
            )
            text = _cap_words(((run.output_data or {}).get("result") or "").strip(), 120)
        except Exception:
            logger.exception("Council statement failed for %s", domain)
            text = ""
        if text:
            statements_ok += 1
            add(1, "statement", agent, domain, text)
        if index in (1, 3):
            try:
                run = await engine.run_agent(
                    "neuro",
                    {
                        "round": 1,
                        "role": "interjection",
                        "transcript_so_far": _transcript_view(transcript),
                    },
                    triggered_by="cron",
                    task="council_statement",
                )
                text = _cap_words(
                    ((run.output_data or {}).get("result") or "").strip(), 45
                )
            except Exception:
                logger.exception("Council interjection failed")
                text = ""
            if text:
                add(1, "interjection", neuro, None, text)

    # Round 2 — every agent answers the opening questions from its angle.
    if questions:
        for domain, agent in participants:
            try:
                run = await engine.run_agent(
                    agent.slug,
                    {
                        "round": 2,
                        "role": "response",
                        "questions": questions,
                        "transcript_so_far": _transcript_view(transcript),
                        "your_domain_facts": contexts[domain],
                    },
                    triggered_by="cron",
                    task="council_statement",
                )
                text = _cap_words(
                    ((run.output_data or {}).get("result") or "").strip(), 120
                )
            except Exception:
                logger.exception("Council response failed for %s", domain)
                text = ""
            if text:
                add(2, "response", agent, domain, text)

    # Round 3 — Neuro closes; the summary is what the Overview shows.
    summary = ""
    title = ""
    try:
        run = await engine.run_agent(
            "neuro",
            {"transcript": _transcript_view(transcript, limit=30)},
            triggered_by="cron",
            task="council_closing",
            json_mode=True,
        )
        raw = (run.output_data or {}).get("result") or ""
        try:
            closing = _ClosingOut.model_validate(json.loads(raw))
            summary, title = closing.summary.strip(), closing.title.strip()
        except (ValueError, ValidationError):
            summary = raw.strip()
    except Exception:
        logger.exception("Council closing failed")
    if summary:
        add(3, "closing", neuro, None, _cap_words(summary, 170))

    if statements_ok == 0 and not summary:
        # Total failure (e.g. provider outage on window day): persist
        # nothing and report no_agent upstream, so the quarter slot is
        # NOT consumed and the scheduler retries on a later tick
        # instead of burning this quarter's only council.
        logger.warning("Council generation failed entirely; nothing persisted")
        return None
    if not summary:
        summary = (
            f"Council convened with {statements_ok} domain statement(s); "
            "the closing synthesis was unavailable this time."
        )
    now = datetime.now(timezone.utc)
    if not title:
        title = f"Council — {now.date().isoformat()}"
    title_bs, summary_bs, transcript = await translate_council_texts(
        session, title[:300], _cap_words(summary, 200), transcript
    )
    row = CouncilSession(
        title=title[:300],
        summary=_cap_words(summary, 200),
        title_bs=title_bs[:300],
        summary_bs=summary_bs,
        transcript=transcript,
    )
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return row


async def latest_visible(session: AsyncSession) -> CouncilSession | None:
    """The stage shows only the newest council: unseen until viewed,
    then for three more days; afterwards it leaves the stage."""
    try:
        row = (
            await session.execute(
                select(CouncilSession).order_by(CouncilSession.created_at.desc()).limit(1)
            )
        ).scalars().first()
    except Exception:
        logger.warning("Council latest lookup failed", exc_info=True)
        return None
    if row is None:
        return None
    if row.viewed_at is not None:
        viewed = row.viewed_at
        if viewed.tzinfo is None:
            viewed = viewed.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) > viewed + timedelta(days=VIEW_WINDOW_DAYS):
            return None
    return row


async def mark_viewed(session: AsyncSession, session_id: UUID) -> CouncilSession | None:
    row = await session.get(CouncilSession, session_id)
    if row is None:
        return None
    if row.viewed_at is None:
        row.viewed_at = datetime.now(timezone.utc)
        await session.commit()
        await session.refresh(row)
    return row
