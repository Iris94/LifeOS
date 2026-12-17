"""Living domain documents: one markdown document per domain, edited in
place by jobs and agents. Every update snapshots the previous content as
a revision first, so "always edit the existing document" never loses
history. Neuro's chat memory is the ``neuro`` document."""

import re
from datetime import date, datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.domain_document import DomainDocument, DomainDocumentRevision

CURRENT_STATE_START = "<!-- current-state:start -->"
CURRENT_STATE_END = "<!-- current-state:end -->"


async def get_document(session: AsyncSession, domain: str) -> DomainDocument | None:
    result = await session.execute(
        select(DomainDocument).where(DomainDocument.domain == domain)
    )
    return result.scalars().first()


async def get_or_create_document(
    session: AsyncSession, domain: str, title: str
) -> DomainDocument:
    doc = await get_document(session, domain)
    if doc is not None:
        return doc
    doc = DomainDocument(domain=domain, title=title, content_md="", version=1)
    session.add(doc)
    await session.commit()
    await session.refresh(doc)
    return doc


def _snapshot(
    doc: DomainDocument,
    cadence: str | None,
    period_start: date | None,
    period_end: date | None,
    job_run_id: UUID | None,
    agent_run_id: UUID | None,
) -> DomainDocumentRevision:
    return DomainDocumentRevision(
        document_id=doc.id,
        version=doc.version,
        content_md=doc.content_md,
        cadence=cadence,
        period_start=period_start,
        period_end=period_end,
        job_run_id=job_run_id,
        agent_run_id=agent_run_id,
    )


def _with_current_state(content: str, title: str, current_state_md: str) -> str:
    block = (
        f"{CURRENT_STATE_START}\n## Current state\n\n{current_state_md.strip()}\n"
        f"{CURRENT_STATE_END}"
    )
    if CURRENT_STATE_START in content:
        return re.sub(
            re.escape(CURRENT_STATE_START) + r".*?" + re.escape(CURRENT_STATE_END),
            block,
            content,
            count=1,
            flags=re.DOTALL,
        )
    if not content.strip():
        return f"# {title}\n\n{block}\n"
    first_newline = content.find("\n")
    if first_newline == -1:
        return f"{content}\n\n{block}\n"
    return content[: first_newline + 1] + f"\n{block}\n" + content[first_newline + 1 :]


async def append_document_section(
    session: AsyncSession,
    *,
    domain: str,
    title: str,
    heading: str,
    section_md: str,
    cadence: str | None = None,
    period_start: date | None = None,
    period_end: date | None = None,
    job_run_id: UUID | None = None,
    agent_id: UUID | None = None,
    agent_run_id: UUID | None = None,
    current_state_md: str | None = None,
) -> tuple[DomainDocument, DomainDocumentRevision | None]:
    """Append one dated section (and optionally replace the current-state
    block) in the domain's single living document."""
    doc = await get_or_create_document(session, domain, title)
    revision = None
    if doc.content_md.strip():
        revision = _snapshot(doc, cadence, period_start, period_end, job_run_id, agent_run_id)
        session.add(revision)
        doc.version += 1
    content = doc.content_md or f"# {title}\n"
    if current_state_md:
        content = _with_current_state(content, title, current_state_md)
    content = content.rstrip() + f"\n\n## {heading}\n\n{section_md.strip()}\n"
    doc.content_md = content
    doc.title = title
    if agent_id is not None:
        doc.generated_by_agent_id = agent_id
    doc.updated_at = datetime.now(timezone.utc)
    await session.commit()
    await session.refresh(doc)
    return doc, revision


async def replace_document_content(
    session: AsyncSession,
    *,
    domain: str,
    title: str,
    content_md: str,
    cadence: str | None = None,
    job_run_id: UUID | None = None,
    agent_id: UUID | None = None,
    agent_run_id: UUID | None = None,
    watermark_run_id: UUID | None = None,
    watermark_at: datetime | None = None,
) -> tuple[DomainDocument, DomainDocumentRevision | None]:
    """Replace the whole document (Neuro memory compression), snapshotting
    the previous version first."""
    doc = await get_or_create_document(session, domain, title)
    revision = None
    if doc.content_md.strip():
        revision = _snapshot(doc, cadence, None, None, job_run_id, agent_run_id)
        session.add(revision)
        doc.version += 1
    doc.content_md = content_md.strip() + "\n"
    doc.title = title
    if agent_id is not None:
        doc.generated_by_agent_id = agent_id
    if watermark_run_id is not None:
        doc.watermark_run_id = watermark_run_id
        doc.watermark_at = watermark_at
    doc.updated_at = datetime.now(timezone.utc)
    await session.commit()
    await session.refresh(doc)
    return doc, revision


def document_excerpt(content: str, max_chars: int = 6000) -> str:
    """Bounded excerpt for LLM context: the current-state block (when the
    document has one) plus the most recent entries, never the whole
    living document as it grows."""
    if len(content) <= max_chars:
        return content
    match = re.search(
        re.escape(CURRENT_STATE_START) + r"(.*?)" + re.escape(CURRENT_STATE_END),
        content,
        flags=re.DOTALL,
    )
    if match:
        state = match.group(1).strip()
        if 0 < len(state) < max_chars - 200:
            tail = content[-(max_chars - len(state) - 40) :]
            return f"{state}\n\n... recent entries ...\n{tail}"
    return content[-max_chars:]


async def list_documents(session: AsyncSession) -> list[DomainDocument]:
    result = await session.execute(select(DomainDocument))
    return list(result.scalars().all())


async def list_revisions(
    session: AsyncSession, document_id: UUID
) -> list[DomainDocumentRevision]:
    result = await session.execute(
        select(DomainDocumentRevision).where(
            DomainDocumentRevision.document_id == document_id
        )
    )
    rows = list(result.scalars().all())
    rows.sort(key=lambda row: row.version, reverse=True)
    return rows
