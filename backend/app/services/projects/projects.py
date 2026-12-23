"""Projects domain service: the project cards and what they are tied to.

The page, the chat and the jobs all go through these functions. Money and
versions are computed here; agents only read the result."""

from collections import Counter
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import get_args
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent_proposal import AgentProposal
from app.models.finance_transaction import FinanceTransaction
from app.models.goal import Goal
from app.models.project import Project, ProjectDocument
from app.models.schemas import IdentityColor, ProjectCreate, ProjectUpdate
from app.services import inbox
from app.services.agent_engine import find_domain_agent
from app.services.projects.errors import ProjectNotFoundError, ProjectValidationError

DOMAIN = "projects"
QUESTION_KIND = "project_question"
GOAL_KIND = "goal_complete"
OPEN_STATUSES = ("idea", "shaping", "active")
# Neighbours in the palette look alike, so the automatic choice jumps around.
_COLORS = get_args(IdentityColor)
COLOR_ORDER = _COLORS[9::3] + _COLORS[1::3] + _COLORS[2::3] + _COLORS[0:9:3]
# Work without a sign of life for this long has crashed.
STALE_AFTER = timedelta(minutes=30)


def is_working(project: Project) -> bool:
    started = project.work_started_at
    return started is not None and datetime.now(timezone.utc) - started < STALE_AFTER


async def get_project(session: AsyncSession, project_id: UUID) -> Project:
    project = await session.get(Project, project_id)
    if project is None:
        raise ProjectNotFoundError("Project not found")
    return project


async def list_projects(session: AsyncSession) -> list[Project]:
    result = await session.execute(select(Project).order_by(Project.created_at))
    return list(result.scalars().all())


async def project_documents(session: AsyncSession, project_id: UUID) -> list[ProjectDocument]:
    """Every version and proposal of a project, oldest first."""
    result = await session.execute(
        select(ProjectDocument)
        .where(ProjectDocument.project_id == project_id)
        .order_by(ProjectDocument.created_at)
    )
    return list(result.scalars().all())


async def get_document(session: AsyncSession, document_id: UUID) -> ProjectDocument:
    document = await session.get(ProjectDocument, document_id)
    if document is None:
        raise ProjectNotFoundError("Project document not found")
    return document


def latest_published(documents: list[ProjectDocument]) -> ProjectDocument | None:
    published = [doc for doc in documents if doc.status == "published"]
    return max(published, key=lambda doc: doc.version or 0, default=None)


async def spent(session: AsyncSession, project_id: UUID) -> Decimal:
    """What was really paid for the project; expected rows do not count."""
    result = await session.execute(
        select(FinanceTransaction).where(
            FinanceTransaction.project_id == project_id,
            FinanceTransaction.type == "expense",
            FinanceTransaction.status == "completed",
        )
    )
    return sum((Decimal(str(row.amount_bam)) for row in result.scalars().all()), Decimal("0"))


async def attach_details(session: AsyncSession, projects: list[Project]) -> None:
    """Sets the computed fields of ``ProjectOut``."""
    for project in projects:
        documents = await project_documents(session, project.id)
        latest = latest_published(documents)
        waiting = next((doc for doc in documents if doc.status == "pending"), None)
        project.working = is_working(project)  # type: ignore[attr-defined]
        project.spent_bam = await spent(session, project.id)  # type: ignore[attr-defined]
        project.latest_version = latest.version if latest else None  # type: ignore[attr-defined]
        project.waiting_document_id = waiting.id if waiting else None  # type: ignore[attr-defined]
        project.items = list(latest.items or []) if latest else []  # type: ignore[attr-defined]


def _targets(project: Project) -> list[str]:
    domains = [DOMAIN, *(project.extra_domains or [])]
    if project.budget_bam is not None:
        domains.append("finances")
    if project.goal_id is not None:
        domains.append("goals")
    if project.target_date is not None:
        domains.append("schedule")
    return domains


async def _emit(session: AsyncSession, project: Project) -> None:
    await inbox.emit_many(
        session,
        _targets(project),
        origin_domain=DOMAIN,
        source_table="projects",
        source_id=str(project.id),
        kind="project",
        payload={
            "title": project.title,
            "status": project.status,
            "target_date": str(project.target_date) if project.target_date else None,
            "budget_bam": float(project.budget_bam) if project.budget_bam is not None else None,
        },
    )


async def _check_goal(session: AsyncSession, goal_id: UUID | None) -> None:
    if goal_id is not None and await session.get(Goal, goal_id) is None:
        raise ProjectValidationError("This goal does not exist")


async def _check_repo_free(
    session: AsyncSession,
    repo_full_name: str | None,
    exclude_id: UUID | None = None,
) -> None:
    """One project per repository, whoever links it (page, chat, agent)."""
    if not repo_full_name:
        return
    result = await session.execute(
        select(Project).where(Project.repo_full_name == repo_full_name)
    )
    owner = next(
        (row for row in result.scalars().all() if row.id != exclude_id), None
    )
    if owner is not None:
        raise ProjectValidationError(
            f"Repository '{repo_full_name}' is already linked to project '{owner.title}'"
        )


async def _free_color(session: AsyncSession) -> str:
    used = Counter(row.color_key for row in await list_projects(session))
    return min(COLOR_ORDER, key=lambda key: used[key])


async def create_project(session: AsyncSession, payload: ProjectCreate) -> Project:
    await _check_goal(session, payload.goal_id)
    await _check_repo_free(session, payload.repo_full_name)
    values = payload.model_dump()
    values["repo_branch"] = values["repo_branch"] or "main"
    values["color_key"] = values["color_key"] or await _free_color(session)
    project = Project(
        **values,
        progress_md="",
        progress_previous_md="",
        work_note="",
        work_failed=False,
    )
    session.add(project)
    try:
        await session.commit()
    except IntegrityError as exc:  # the unique constraint raced the check above
        await session.rollback()
        raise ProjectValidationError(
            f"Repository '{payload.repo_full_name}' is already linked to another project"
        ) from exc
    await session.refresh(project)
    await _emit(session, project)
    return project


async def update_project(
    session: AsyncSession, project_id: UUID, payload: ProjectUpdate
) -> Project:
    project = await get_project(session, project_id)
    before = set(_targets(project))
    was_done = project.status == "done"
    changes = payload.model_dump(exclude_unset=True)
    for field in ("title", "description", "progress_md", "status", "extra_domains",
                  "repo_branch", "nightly_enabled"):
        # These columns are never empty; null in a request means "no change".
        if field in changes and changes[field] is None:
            del changes[field]
    if "color_key" in changes and changes["color_key"] is None:
        changes["color_key"] = await _free_color(session)
    if "goal_id" in changes:
        await _check_goal(session, changes["goal_id"])
    if "repo_full_name" in changes:
        await _check_repo_free(
            session, changes["repo_full_name"], exclude_id=project.id
        )
    if "progress_md" in changes:
        set_progress(project, changes.pop("progress_md"))
    new_repo = changes.get("repo_full_name", project.repo_full_name)
    new_branch = changes.get("repo_branch", project.repo_branch)
    if (new_repo, new_branch) != (project.repo_full_name, project.repo_branch):
        # Another history: what was read of the old one means nothing here.
        project.last_seen_sha = None
        project.last_checked_at = None
    if "nightly_request" in changes:
        changes["nightly_request"] = (changes["nightly_request"] or "").strip() or None
    for field, value in changes.items():
        setattr(project, field, value)
    project.updated_at = datetime.now(timezone.utc)
    try:
        await session.commit()
    except IntegrityError as exc:  # the unique constraint raced the check above
        await session.rollback()
        raise ProjectValidationError(
            f"Repository '{changes.get('repo_full_name')}' is already linked to another project"
        ) from exc
    await session.refresh(project)
    await _emit(session, project)
    gone = before - set(_targets(project))
    if gone:
        await inbox.tombstone(
            session,
            sorted(gone),
            origin_domain=DOMAIN,
            source_table="projects",
            source_id=str(project.id),
            payload={"title": project.title, "status": project.status},
        )
    if project.status == "done" and not was_done:
        await _ask_about_goal(session, project)
    return project


def set_progress(project: Project, text: str) -> bool:
    """Replaces "where it stands" and keeps the text before it."""
    text = text.strip()
    if text == project.progress_md:
        return False
    project.progress_previous_md = project.progress_md
    project.progress_md = text
    project.progress_updated_at = datetime.now(timezone.utc)
    return True


async def delete_project(session: AsyncSession, project_id: UUID) -> None:
    """Removes the project from Life OS. The repository is not touched."""
    project = await get_project(session, project_id)
    if is_working(project):
        raise ProjectValidationError("The agent is working on this project. Try again later")
    targets, title, status = _targets(project), project.title, project.status
    for proposal in await _open_proposals(session, project_id):
        proposal.status = "rejected"
        proposal.decided_at = datetime.now(timezone.utc)
    for document in await project_documents(session, project_id):
        await session.delete(document)
    # Deselect first: once the project is gone its repository is free to be
    # linked to another project.
    project.repo_full_name = None
    await session.delete(project)
    await session.commit()
    await inbox.tombstone(
        session,
        targets,
        origin_domain=DOMAIN,
        source_table="projects",
        source_id=str(project_id),
        payload={"title": title, "status": status},
    )


async def _open_proposals(
    session: AsyncSession, project_id: UUID, kind: str | None = None
) -> list[AgentProposal]:
    result = await session.execute(
        select(AgentProposal).where(
            AgentProposal.domain == DOMAIN, AgentProposal.status == "pending"
        )
    )
    return [
        row
        for row in result.scalars().all()
        if (row.payload or {}).get("project_id") == str(project_id)
        and (kind is None or row.kind == kind)
    ]


async def _ask_about_goal(session: AsyncSession, project: Project) -> None:
    """A finished project never completes its goal by itself."""
    if project.goal_id is None or await _open_proposals(session, project.id, GOAL_KIND):
        return
    goal = await session.get(Goal, project.goal_id)
    if goal is None or goal.status not in ("active", "extended"):
        return
    agent = await find_domain_agent(session, DOMAIN)
    session.add(
        AgentProposal(
            domain=DOMAIN,
            agent_id=agent.id if agent else None,
            kind=GOAL_KIND,
            title=f"Is the goal reached: {goal.title}"[:300],
            rationale=(
                f"The project '{project.title}' is done and belongs to this goal. "
                "Accept to mark the goal as completed."
            ),
            payload={
                "project_id": str(project.id),
                "goal_id": str(goal.id),
                "title": goal.title,
            },
            status="pending",
        )
    )
    await session.commit()


async def ask_question(
    session: AsyncSession, project: Project, question: str, agent_id=None, run_id=None
) -> bool:
    """One open question per project, answered on the Overview."""
    question = question.strip()[:1000]
    if not question or await _open_proposals(session, project.id, QUESTION_KIND):
        return False
    session.add(
        AgentProposal(
            domain=DOMAIN,
            agent_id=agent_id,
            run_id=run_id,
            kind=QUESTION_KIND,
            title=f"Question about {project.title}"[:300],
            rationale="",
            payload={"project_id": str(project.id), "question": question},
            status="pending",
        )
    )
    await session.commit()
    return True


async def answer_question(session: AsyncSession, proposal: AgentProposal, text: str) -> Project:
    """The answer is the user's own text, so it joins the description."""
    text = text.strip()
    if not text:
        raise ProjectValidationError("Write an answer first")
    payload = proposal.payload or {}
    project = await get_project(session, UUID(str(payload.get("project_id"))))
    note = f"{payload.get('question')}\n{text}"
    project.description = f"{project.description}\n\n{note}".strip()
    project.updated_at = datetime.now(timezone.utc)
    return project
