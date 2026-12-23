from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.agent import Agent
from app.models.agent_proposal import AgentProposal
from app.models.agent_report import AgentReport
from app.models.schemas import (
    AgentProposalDecision,
    AgentProposalOut,
    AgentReportOut,
    DomainDocumentOut,
)
from app.services import documents, neuro
from app.services.body.errors import BodyNotFoundError, BodyValidationError
from app.services.finances.errors import FinanceValidationError
from app.services.goals.errors import GoalNotFoundError
from app.services.integrations.store import IntegrationError
from app.services.projects.errors import ProjectNotFoundError, ProjectValidationError
from app.services.proposals import (
    ProposalConflictError,
    ProposalNotFoundError,
    ProposalStateError,
    accept_proposal,
    list_proposals,
    reject_proposal,
)

router = APIRouter(tags=["forge"])


@router.get("/proposals", response_model=list[AgentProposalOut])
async def list_proposals_endpoint(
    status: str | None = Query(default=None),
    domain: str | None = Query(default=None),
    session: AsyncSession = Depends(get_db),
) -> list:
    return await list_proposals(session, status=status, domain=domain)


@router.post("/proposals/{proposal_id}/accept", response_model=AgentProposalOut)
async def accept_proposal_endpoint(
    proposal_id: UUID,
    payload: AgentProposalDecision | None = None,
    session: AsyncSession = Depends(get_db),
) -> object:
    try:
        return await accept_proposal(
            session, proposal_id, payload.answer if payload else None
        )
    except ProposalNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (ProposalConflictError, ProposalStateError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except (
        BodyNotFoundError,
        GoalNotFoundError,
        ProjectNotFoundError,
        IntegrationError,
    ) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except (BodyValidationError, FinanceValidationError, ProjectValidationError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/proposals/{proposal_id}/reject", response_model=AgentProposalOut)
async def reject_proposal_endpoint(
    proposal_id: UUID,
    payload: AgentProposalDecision | None = None,
    session: AsyncSession = Depends(get_db),
) -> object:
    try:
        return await reject_proposal(session, proposal_id)
    except ProposalNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (ProposalStateError, ProjectNotFoundError, ProjectValidationError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/documents", response_model=list[DomainDocumentOut])
async def list_documents_endpoint(
    session: AsyncSession = Depends(get_db),
) -> list:
    rows = await documents.list_documents(session)
    rows.sort(key=lambda r: r.domain)
    return rows


@router.get("/documents/{domain}", response_model=DomainDocumentOut)
async def get_document_endpoint(
    domain: str, session: AsyncSession = Depends(get_db)
) -> object:
    doc = await documents.get_document(session, domain)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found")
    return doc


@router.get("/agent-reports", response_model=list[AgentReportOut])
async def list_reports_endpoint(
    domain: str | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
    unseen: bool = Query(default=False),
    session: AsyncSession = Depends(get_db),
) -> list[dict]:
    reports = list((await session.execute(select(AgentReport))).scalars().all())
    if domain is not None:
        reports = [r for r in reports if r.domain == domain]
    if unseen:
        proposals = list((await session.execute(select(AgentProposal))).scalars().all())
        reports = neuro.unread_reports(reports, proposals)
    reports.sort(
        key=lambda r: r.created_at or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )
    agents = list((await session.execute(select(Agent))).scalars().all())
    names = {agent.id: agent.name for agent in agents}
    return [
        {
            "id": r.id,
            "domain": r.domain,
            "agent_id": r.agent_id,
            "agent_name": names.get(r.agent_id),
            "run_id": r.run_id,
            "title": r.title,
            "summary": r.summary,
            "priority": r.priority,
            "payload": r.payload,
            "read_by_neuro_at": r.read_by_neuro_at,
            "user_seen_at": r.user_seen_at,
            "created_at": r.created_at,
        }
        for r in reports[:limit]
    ]
