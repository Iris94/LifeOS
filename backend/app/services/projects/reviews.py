"""Projects domain reviews: the question after a new project, the weekly and
monthly synthesis and the opinion pass. These see the project cards only,
never the repository, so they follow the same path as every other domain."""

import json
import logging
from datetime import date
from uuid import UUID

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.project import Project
from app.services import documents, inbox
from app.services.agent_engine import AgentEngine, find_domain_agent
from app.services.projects import plans
from app.services.projects.repository import redact
from app.services.projects.projects import (
    DOMAIN,
    OPEN_STATUSES,
    ask_question,
    get_project,
    latest_published,
    list_projects,
    project_documents,
    set_progress,
    spent,
)
from app.services.reports import create_report

logger = logging.getLogger(__name__)

PROJECTS_DOCUMENT_TITLE = "Projects review"
DUE_SOON_DAYS = 30


class ProgressOut(BaseModel):
    project_id: str
    progress_md: str = Field(min_length=1, max_length=8000)


class ProjectReviewOut(BaseModel):
    section_md: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    current_state: str | None = None
    priority: int = Field(default=3, ge=1, le=3)
    title: str | None = None
    progress: list[ProgressOut] = Field(default_factory=list)


class ProjectOpinionOut(BaseModel):
    summary: str = Field(min_length=1)
    priority: int = Field(default=3, ge=1, le=3)
    notify: bool = False
    observations: list[str] = Field(default_factory=list)


class ProjectIntakeOut(BaseModel):
    question: str | None = None


async def project_facts(session: AsyncSession, project: Project, today: date) -> dict:
    """One project in numbers and short texts, for reviews and the chat."""
    versions = await project_documents(session, project.id)
    latest = latest_published(versions)
    days_left = (project.target_date - today).days if project.target_date else None
    paid = await spent(session, project.id)
    return {
        "id": str(project.id),
        "title": project.title,
        "description": project.description[:600],
        "status": project.status,
        "where_it_stands": project.progress_md[:1200],
        "target_date": str(project.target_date) if project.target_date else None,
        "days_left": days_left,
        "overdue": bool(days_left is not None and days_left < 0 and project.status != "done"),
        "due_soon": bool(
            days_left is not None and 0 <= days_left <= DUE_SOON_DAYS and project.status != "done"
        ),
        "budget_bam": float(project.budget_bam) if project.budget_bam is not None else None,
        "spent_bam": float(paid),
        "over_budget": bool(project.budget_bam is not None and paid > project.budget_bam),
        "has_repository": bool(project.repo_full_name),
        "night_work": project.nightly_enabled,
        "requested_for_tonight": project.nightly_request,
        "latest_version": latest.version if latest else None,
        "open_items": [
            {"id": row["id"], "text": row["text"][:200], "status": row.get("status")}
            for row in plans.open_items(latest)[:20]
        ],
        "proposal_waits_for_user": any(doc.status == "pending" for doc in versions),
        "last_update": str(project.updated_at.date()) if project.updated_at else None,
    }


async def collect_project_facts(
    session: AsyncSession, period_start: date, period_end: date
) -> dict:
    projects = await list_projects(session)
    open_projects = [p for p in projects if p.status in OPEN_STATUSES]
    finished = [
        p
        for p in projects
        if p.status == "done" and period_start <= p.updated_at.date() <= period_end
    ]
    return {
        "period": {"start": str(period_start), "end": str(period_end)},
        "open_projects": [await project_facts(session, p, period_end) for p in open_projects],
        "paused_projects": [p.title for p in projects if p.status == "paused"],
        "finished_in_period": [p.title for p in finished],
    }


async def _run_review(
    session: AsyncSession,
    *,
    cadence: str,
    period_start: date,
    period_end: date,
    job_run_id=None,
    opinion: bool,
) -> dict:
    facts = await collect_project_facts(session, period_start, period_end)
    period = [str(period_start), str(period_end)]
    if not facts["open_projects"] and not facts["finished_in_period"]:
        return {"outcome": "no_data", "period": period}
    agent = await find_domain_agent(session, DOMAIN)
    if agent is None:
        return {"outcome": "no_agent"}

    doc = await documents.get_document(session, DOMAIN)
    run = await AgentEngine(session).run_agent(
        agent.slug,
        {
            "cadence": cadence,
            "period": facts["period"],
            "facts": facts,
            # What happened since the last review, before it is marked read.
            **({} if opinion else {"inbox_facts": await inbox.unread(session, DOMAIN, limit=30)}),
            "previous_document": (
                documents.document_excerpt(doc.content_md, 12000) if doc else ""
            ),
        },
        triggered_by="cron",
        task="project_opinion" if opinion else "project_review",
        json_mode=True,
    )
    shape = ProjectOpinionOut if opinion else ProjectReviewOut
    try:
        out = shape.model_validate(json.loads((run.output_data or {}).get("result") or ""))
    except (ValueError, ValidationError) as exc:
        raise ValueError(f"Invalid project review response: {exc}") from exc

    if isinstance(out, ProjectOpinionOut):
        report = None
        if out.notify or out.observations:
            report = await create_report(
                session,
                domain=DOMAIN,
                agent_id=agent.id,
                run_id=run.id,
                title="Projects opinion",
                summary=out.summary,
                priority=out.priority,
                payload={
                    "kind": "project_opinion",
                    "period_start": period[0],
                    "period_end": period[1],
                    "observations": out.observations,
                },
            )
        return {
            "outcome": "done",
            "agent_run_id": str(run.id),
            "report_id": str(report.id) if report else None,
        }

    await _update_progress(session, out.progress)
    heading = f"{cadence.title()} review — {period_start} to {period_end}"
    doc, revision = await documents.append_document_section(
        session,
        domain=DOMAIN,
        title=PROJECTS_DOCUMENT_TITLE,
        heading=heading,
        section_md=out.section_md,
        cadence=cadence,
        period_start=period_start,
        period_end=period_end,
        job_run_id=job_run_id,
        agent_id=agent.id,
        agent_run_id=run.id,
        current_state_md=out.current_state,
    )
    report = await create_report(
        session,
        domain=DOMAIN,
        agent_id=agent.id,
        run_id=run.id,
        title=out.title or heading,
        summary=out.summary,
        priority=out.priority,
        payload={
            "kind": "project_review",
            "cadence": cadence,
            "period_start": period[0],
            "period_end": period[1],
            "document_id": str(doc.id),
            "document_version": doc.version,
        },
    )
    return {
        "outcome": "done",
        "agent_run_id": str(run.id),
        "document_id": str(doc.id),
        "document_version": doc.version,
        "revision_id": str(revision.id) if revision else None,
        "report_id": str(report.id),
    }


async def _update_progress(session: AsyncSession, rows: list[ProgressOut]) -> None:
    """Writes "where it stands" for open projects; the text before stays."""
    new = {row.project_id: redact(row.progress_md) for row in rows}
    for project in await list_projects(session):
        if project.status in OPEN_STATUSES and str(project.id) in new:
            set_progress(project, new[str(project.id)])
    await session.commit()


async def run_project_review(session: AsyncSession, **kwargs) -> dict:
    return await _run_review(session, opinion=False, **kwargs)


async def run_project_opinion_review(session: AsyncSession, **kwargs) -> dict:
    return await _run_review(session, cadence="opinion", opinion=True, **kwargs)


async def run_intake(session: AsyncSession, project: Project) -> bool:
    """Looks at a new project once and asks for the one thing that matters
    most, if anything is missing. True when a question was asked."""
    agent = await find_domain_agent(session, DOMAIN)
    if agent is None:
        return False
    run = await AgentEngine(session).run_agent(
        agent.slug,
        {
            "project": {
                "title": project.title,
                "description": project.description,
                "status": project.status,
                "target_date": str(project.target_date) if project.target_date else None,
                "budget_bam": (
                    float(project.budget_bam) if project.budget_bam is not None else None
                ),
                "has_repository": bool(project.repo_full_name),
            }
        },
        triggered_by="user",
        task="project_intake",
        json_mode=True,
    )
    out = ProjectIntakeOut.model_validate(
        json.loads((run.output_data or {}).get("result") or "")
    )
    return await ask_question(session, project, out.question or "", agent.id, run.id)


async def intake_background(project_id: UUID) -> None:
    """After the response of a new project: own session, never raises."""
    from app.core.database import async_session_factory

    try:
        async with async_session_factory() as session:
            await run_intake(session, await get_project(session, project_id))
    except Exception:
        logger.exception("Intake of project %s failed", project_id)
