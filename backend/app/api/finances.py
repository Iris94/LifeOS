import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.errors import raise_service_error
from app.core.database import get_db
from app.models.finance_transaction import FinanceTransaction
from app.models.schemas import (
    CashFlowPoint,
    DomainEntryCreate,
    FinanceCategoryOut,
    FinanceOverviewOut,
    LinkableDomain,
    MonthlyKindRequest,
    PaginatedTransactions,
    RepeatRequest,
    TransactionCreate,
    TransactionOut,
    TransactionPatch,
    TransactionStatusRequest,
)
from app.services.clarifications import maybe_clarification
from app.services.finances import links as links_service
from app.services.finances import stats, transactions
from app.services.finances.reviews import find_finance_agent
from app.services.finances.categories import list_categories
from app.services.finances.dates import local_today, month_of
from app.services.finances.errors import FinanceNotFoundError, FinanceValidationError
from app.services.finances.months import ensure_months

router = APIRouter(prefix="/finances", tags=["finances"])


def _queue_ondemand(background_tasks: BackgroundTasks, row: FinanceTransaction) -> None:
    """Domains a transaction is tagged for analyse it now (background),
    on every write path — create, update, status, repeat and delete."""
    targets = {row.domain, *(row.extra_domains or [])}
    targets.discard(None)
    targets.discard("finances")
    if not targets:
        return
    from app.services.jobs import run_ondemand_background

    for domain in sorted(targets):
        background_tasks.add_task(run_ondemand_background, domain)


@asynccontextmanager
async def _http_errors() -> AsyncIterator[None]:
    try:
        yield
    except (FinanceNotFoundError, FinanceValidationError) as exc:
        raise_service_error(
            exc,
            not_found_error=FinanceNotFoundError,
            validation_error=FinanceValidationError,
        )


async def _out(session: AsyncSession, row: FinanceTransaction) -> dict:
    (item,) = await stats.transactions_out(session, [row])
    return item


@router.get("/overview", response_model=FinanceOverviewOut)
async def overview(session: AsyncSession = Depends(get_db)) -> dict:
    today = local_today()
    await ensure_months(session, today)
    return await stats.get_overview(session, today)


@router.get("/cash-flow", response_model=list[CashFlowPoint])
async def cash_flow(
    days: Literal["7", "30", "90"] = Query(default="30"),
    session: AsyncSession = Depends(get_db),
) -> list[dict]:
    return await stats.get_cash_flow(session, local_today(), int(days))


@router.get("/domain-entries", response_model=list[TransactionOut])
async def get_domain_entries(
    domain: LinkableDomain,
    month: str | None = Query(default=None),
    session: AsyncSession = Depends(get_db),
) -> list[dict]:
    if month is not None and not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", month):
        raise HTTPException(status_code=422, detail="month must look like 2027-01")
    today = local_today()
    await ensure_months(session, today)
    return await links_service.list_domain_entries(session, domain, month)


@router.post("/domain-entries", response_model=TransactionOut, status_code=201)
async def post_domain_entry(
    payload: DomainEntryCreate, session: AsyncSession = Depends(get_db)
) -> dict:
    async with _http_errors():
        row = await links_service.create_domain_entry(session, payload)
    out = await _out(session, row)
    out["clarification"] = await maybe_clarification(
        session,
        await find_finance_agent(session),
        domain="finances",
        title=payload.title,
        context={
            "kind": "domain_entry",
            "domain": payload.domain,
            "type": payload.type,
            "entry_kind": payload.kind,
            "amount": str(payload.amount),
            "on_date": str(payload.on_date) if payload.on_date else None,
        },
        user_text=payload.notes,
    )
    return out


@router.get("/categories", response_model=list[FinanceCategoryOut])
async def categories(session: AsyncSession = Depends(get_db)) -> list:
    return await list_categories(session)


@router.get("/transactions", response_model=PaginatedTransactions)
async def list_transactions(
    month: str | None = Query(default=None),
    search: str = Query(default="", max_length=160),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_db),
) -> dict:
    today = local_today()
    if month is not None and not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", month):
        raise HTTPException(status_code=422, detail="month must look like 2027-01")
    # The table can load before the overview does on the first of a month.
    await ensure_months(session, today)
    return await stats.list_month(session, month or month_of(today), search, limit, offset)


@router.post("/transactions", response_model=TransactionOut, status_code=201)
async def create_transaction(
    payload: TransactionCreate,
    background_tasks: BackgroundTasks,
    session: AsyncSession = Depends(get_db),
) -> dict:
    async with _http_errors():
        row = await transactions.create_transaction(
            session,
            type_=payload.type,
            title=payload.title,
            amount=payload.amount,
            at=payload.at,
            notes=payload.notes,
            domain=payload.domain,
            extra_domains=list(payload.extra_domains),
            project_id=payload.project_id,
        )
    _queue_ondemand(background_tasks, row)
    return await _out(session, row)


@router.patch("/transactions/{transaction_id}", response_model=TransactionOut)
async def update_transaction(
    transaction_id: UUID,
    payload: TransactionPatch,
    background_tasks: BackgroundTasks,
    session: AsyncSession = Depends(get_db),
) -> dict:
    changes = {
        key: value
        for key, value in payload.model_dump(exclude_unset=True).items()
        if value is not None or key in ("category_id", "domain", "project_id")
    }
    async with _http_errors():
        row = await transactions.update_transaction(session, transaction_id, changes)
    _queue_ondemand(background_tasks, row)
    return await _out(session, row)


@router.delete("/transactions/{transaction_id}", status_code=204)
async def delete_transaction(
    transaction_id: UUID,
    background_tasks: BackgroundTasks,
    session: AsyncSession = Depends(get_db),
) -> None:
    async with _http_errors():
        row = await transactions.get_transaction(session, transaction_id)
        await transactions.delete_transaction(session, transaction_id)
    _queue_ondemand(background_tasks, row)


@router.post("/transactions/{transaction_id}/status", response_model=TransactionOut)
async def set_status(
    transaction_id: UUID,
    payload: TransactionStatusRequest,
    background_tasks: BackgroundTasks,
    session: AsyncSession = Depends(get_db),
) -> dict:
    async with _http_errors():
        row = await transactions.set_status(
            session, transaction_id, payload.status, at=payload.at
        )
    _queue_ondemand(background_tasks, row)
    return await _out(session, row)


@router.post("/transactions/{transaction_id}/repeat", response_model=TransactionOut)
async def repeat_monthly(
    transaction_id: UUID,
    payload: RepeatRequest,
    background_tasks: BackgroundTasks,
    session: AsyncSession = Depends(get_db),
) -> dict:
    async with _http_errors():
        row = await transactions.repeat_monthly(
            session, transaction_id, payload.kind, payload.cadence
        )
    _queue_ondemand(background_tasks, row)
    return await _out(session, row)


@router.patch("/monthly/{item_id}", status_code=204)
async def change_monthly_kind(
    item_id: UUID, payload: MonthlyKindRequest, session: AsyncSession = Depends(get_db)
) -> None:
    async with _http_errors():
        await transactions.change_monthly_kind(session, item_id, payload.kind)


@router.delete("/monthly/{item_id}", status_code=204)
async def stop_monthly(item_id: UUID, session: AsyncSession = Depends(get_db)) -> None:
    async with _http_errors():
        await transactions.stop_monthly(session, item_id)
