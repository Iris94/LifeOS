from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.schemas import JobDefinitionOut, JobRunOut, JobRunRequest
from app.services.jobs import JOB_DEFINITIONS, JobNotFoundError, list_job_runs, run_job

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("/definitions", response_model=list[JobDefinitionOut])
async def list_definitions() -> list[dict]:
    return [d.as_dict() for d in JOB_DEFINITIONS]


@router.get("/runs", response_model=list[JobRunOut])
async def list_runs(
    limit: int = Query(default=20, ge=1, le=100),
    session: AsyncSession = Depends(get_db),
) -> list:
    return await list_job_runs(session, limit=limit)


@router.post("/run", response_model=JobRunOut)
async def run_job_endpoint(
    payload: JobRunRequest, session: AsyncSession = Depends(get_db)
) -> object:
    try:
        return await run_job(
            session,
            domain=payload.domain,
            cadence=payload.cadence,
            trigger="api",
            as_of=payload.as_of,
            period_start=payload.period_start,
            period_end=payload.period_end,
            force=payload.force,
        )
    except JobNotFoundError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)[:500]) from exc
