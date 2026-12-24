from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.project import Project, ProjectDocument
from app.models.schemas import (
    ProjectCreate,
    ProjectDocumentOut,
    ProjectOut,
    ProjectResponseIn,
    ProjectUpdate,
    ProjectWorkRequest,
)
from app.services.integrations import github
from app.services.integrations.store import IntegrationError
from app.services.projects import plans, projects, reviews, work
from app.services.projects.errors import (
    ProjectBusyError,
    ProjectNotFoundError,
    ProjectValidationError,
)

router = APIRouter(prefix="/projects", tags=["projects"])


@asynccontextmanager
async def _http_errors() -> AsyncIterator[None]:
    try:
        yield
    except ProjectNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ProjectValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (ProjectBusyError, IntegrationError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


async def _out(session: AsyncSession, project: Project) -> Project:
    await projects.attach_details(session, [project])
    return project


async def _check_repository(
    session: AsyncSession, payload: ProjectCreate | ProjectUpdate
) -> None:
    """A repository is linked only when the token really sees it and it is a
    personal one. Without a chosen branch, its default branch is followed."""
    if not payload.repo_full_name:
        return
    async with await github.connect(session) as client:
        repository = await client.repository(payload.repo_full_name)
    payload.repo_full_name = repository["full_name"]
    if not payload.repo_branch:
        payload.repo_branch = repository["default_branch"]


def _queue_ondemand(background_tasks: BackgroundTasks, project: Project) -> None:
    """The domains the user tagged look at the project now."""
    from app.services.jobs import run_ondemand_background

    for domain in sorted(set(project.extra_domains or []) - {projects.DOMAIN}):
        background_tasks.add_task(run_ondemand_background, domain)


@router.get("", response_model=list[ProjectOut])
async def list_projects(session: AsyncSession = Depends(get_db)) -> list:
    rows = await projects.list_projects(session)
    await projects.attach_details(session, rows)
    return rows


@router.post("", response_model=ProjectOut, status_code=201)
async def create_project(
    payload: ProjectCreate,
    background_tasks: BackgroundTasks,
    session: AsyncSession = Depends(get_db),
) -> Project:
    async with _http_errors():
        await _check_repository(session, payload)
        project = await projects.create_project(session, payload)
    background_tasks.add_task(reviews.intake_background, project.id)
    _queue_ondemand(background_tasks, project)
    return await _out(session, project)


@router.patch("/{project_id}", response_model=ProjectOut)
async def update_project(
    project_id: UUID,
    payload: ProjectUpdate,
    background_tasks: BackgroundTasks,
    session: AsyncSession = Depends(get_db),
) -> Project:
    async with _http_errors():
        await _check_repository(session, payload)
        project = await projects.update_project(session, project_id, payload)
    _queue_ondemand(background_tasks, project)
    return await _out(session, project)


@router.delete("/{project_id}", status_code=204)
async def delete_project(project_id: UUID, session: AsyncSession = Depends(get_db)) -> None:
    async with _http_errors():
        await projects.delete_project(session, project_id)


@router.post("/{project_id}/work", response_model=ProjectOut, status_code=202)
async def order_work(
    project_id: UUID, payload: ProjectWorkRequest, session: AsyncSession = Depends(get_db)
) -> Project:
    async with _http_errors():
        project = await work.start_quick(session, project_id, payload.request.strip())
    return await _out(session, project)


@router.get("/{project_id}/documents", response_model=list[ProjectDocumentOut])
async def list_documents(project_id: UUID, session: AsyncSession = Depends(get_db)) -> list:
    """Finished versions, newest first. A draft is still being written, and an
    accepted change is part of the version it changed."""
    rows = await projects.project_documents(session, project_id)
    return [
        row
        for row in reversed(rows)
        if row.status != "draft" and not (row.status == "published" and row.version is None)
    ]


@router.patch("/documents/{document_id}/response", response_model=ProjectDocumentOut)
async def save_response(
    document_id: UUID, payload: ProjectResponseIn, session: AsyncSession = Depends(get_db)
) -> ProjectDocument:
    async with _http_errors():
        return await plans.answer(session, document_id, payload.response_md)


@router.get("/documents/{document_id}", response_model=ProjectDocumentOut)
async def get_document(
    document_id: UUID, session: AsyncSession = Depends(get_db)
) -> ProjectDocumentOut:
    """One version with its text, read from the repository when it is there."""
    async with _http_errors():
        row = await projects.get_document(session, document_id)
        result = ProjectDocumentOut.model_validate(row)
        if row.status == "published":
            result.content_md = await plans.read_published(session, row)
        return result
