from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.schemas import (
    FinanceCategoryCreate,
    FinanceCategoryOut,
    MarkPaidRequest,
    PaginatedTransactions,
    SubscriptionCreate,
    SubscriptionOut,
    TransactionCreate,
    TransactionOut,
    TransactionPatch,
)
from app.models.subscription import Subscription, SubscriptionCycle
from app.services.finances import ingest, stats
from app.services.finances.categories import ensure_category, ensure_system_categories
from app.services.finances.errors import FinanceNotFoundError, FinanceValidationError
from app.services.finances.ingest import first_due_on_or_after, generate_cycles

router = APIRouter(prefix="/finances", tags=["finances"])


def _tx_out(tx, categories_by_id) -> dict:
    category = categories_by_id.get(tx.category_id)
    return {
        "id": tx.id,
        "type": tx.type,
        "amount_bam": float(tx.amount_bam),
        "original_amount": float(tx.original_amount) if tx.original_amount is not None else None,
        "original_currency": tx.original_currency,
        "fx_estimated": tx.fx_estimated,
        "balance_after_bam": float(tx.balance_after_bam) if tx.balance_after_bam is not None else None,
        "merchant": tx.merchant,
        "category_id": tx.category_id,
        "category_name": category.name if category else None,
        "category_group": category.group if category else None,
        "subscription_id": tx.subscription_id,
        "subscription_cycle_id": tx.subscription_cycle_id,
        "source": tx.source,
        "occurred_at": tx.occurred_at,
        "created_at": tx.created_at,
        "updated_at": tx.updated_at,
    }


async def _category_map(session: AsyncSession) -> dict:
    categories = await ensure_system_categories(session)
    return {c.id: c for c in categories}


@router.get("/summary")
async def summary(
    as_of: date | None = Query(default=None),
    session: AsyncSession = Depends(get_db),
) -> dict:
    return await stats.get_summary(session, as_of or date.today())


@router.get("/stats")
async def chart_stats(
    start: date,
    end: date,
    group_by: str = Query(default="day"),
    session: AsyncSession = Depends(get_db),
) -> dict:
    if group_by not in ("day", "group", "category"):
        raise HTTPException(status_code=422, detail="group_by must be day, group or category")
    if end < start:
        raise HTTPException(status_code=422, detail="end must not be before start")
    if group_by == "day" and (end - start).days > 366:
        raise HTTPException(status_code=422, detail="day series is limited to 366 days")
    return await stats.get_chart_data(session, start, end, group_by)


@router.get("/categories", response_model=list[FinanceCategoryOut])
async def list_categories(session: AsyncSession = Depends(get_db)) -> list:
    return await ensure_system_categories(session)


@router.post("/categories", response_model=FinanceCategoryOut, status_code=201)
async def create_category(
    payload: FinanceCategoryCreate, session: AsyncSession = Depends(get_db)
) -> object:
    try:
        return await ensure_category(
            session, payload.name, payload.group, payload.merchant_keywords
        )
    except FinanceValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


async def _subscription_out(session: AsyncSession, sub: Subscription) -> dict:
    cycles = list(
        (
            await session.execute(
                select(SubscriptionCycle).where(
                    SubscriptionCycle.subscription_id == sub.id
                )
            )
        ).scalars().all()
    )
    missed = sum(1 for c in cycles if c.status == "missed")
    return {
        "id": sub.id,
        "name": sub.name,
        "merchant_keywords": sub.merchant_keywords or [],
        "expected_amount_bam": (
            float(sub.expected_amount_bam) if sub.expected_amount_bam is not None else None
        ),
        "billing_day": sub.billing_day,
        "category_id": sub.category_id,
        "last_paid_at": sub.last_paid_at,
        "next_due_date": sub.next_due_date,
        "missed_cycles": missed,
        "is_active": sub.is_active,
        "created_at": sub.created_at,
        "updated_at": sub.updated_at,
    }


@router.get("/subscriptions", response_model=list[SubscriptionOut])
async def list_subscriptions(session: AsyncSession = Depends(get_db)) -> list[dict]:
    await ingest.roll_cycles(session, date.today())
    subs = list((await session.execute(select(Subscription))).scalars().all())
    subs.sort(key=lambda s: s.name.lower())
    return [await _subscription_out(session, sub) for sub in subs]


@router.post("/subscriptions", response_model=SubscriptionOut, status_code=201)
async def create_subscription(
    payload: SubscriptionCreate, session: AsyncSession = Depends(get_db)
) -> dict:
    if payload.category_id is not None:
        categories = await _category_map(session)
        if payload.category_id not in categories:
            raise HTTPException(status_code=422, detail="Unknown category")
    today = date.today()
    first_due = payload.first_due_date or first_due_on_or_after(payload.billing_day, today)
    keywords = [k.strip().upper() for k in payload.merchant_keywords if k.strip()]
    if not keywords:
        full = payload.name.strip().upper()
        first_word = payload.name.strip().split()[0].upper()
        keywords = [full] if first_word == full else [full, first_word]
    sub = Subscription(
        name=payload.name.strip(),
        merchant_keywords=keywords,
        expected_amount_bam=(
            Decimal(str(payload.expected_amount_bam))
            if payload.expected_amount_bam is not None
            else None
        ),
        billing_day=payload.billing_day,
        category_id=payload.category_id,
        next_due_date=first_due,
        is_active=True,
    )
    session.add(sub)
    await session.commit()
    await session.refresh(sub)
    await generate_cycles(session, sub, first_due)
    await session.commit()
    await session.refresh(sub)
    return await _subscription_out(session, sub)


@router.delete("/subscriptions/{subscription_id}", status_code=204)
async def delete_subscription(
    subscription_id: UUID, session: AsyncSession = Depends(get_db)
) -> None:
    sub = await session.get(Subscription, subscription_id)
    if sub is None:
        raise HTTPException(status_code=404, detail="Subscription not found")
    cycles = list(
        (
            await session.execute(
                select(SubscriptionCycle).where(
                    SubscriptionCycle.subscription_id == subscription_id
                )
            )
        ).scalars().all()
    )
    for cycle in cycles:
        await session.delete(cycle)
    await session.delete(sub)
    await session.commit()


@router.post("/subscriptions/{subscription_id}/mark-paid", response_model=TransactionOut)
async def mark_paid(
    subscription_id: UUID,
    payload: MarkPaidRequest,
    session: AsyncSession = Depends(get_db),
) -> dict:
    try:
        tx = await ingest.mark_subscription_paid(
            session,
            subscription_id,
            amount_bam=Decimal(str(payload.amount_bam)),
            occurred_at=payload.occurred_at,
        )
    except FinanceNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except FinanceValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _tx_out(tx, await _category_map(session))


@router.get("/transactions", response_model=PaginatedTransactions)
async def list_transactions(
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    category_id: UUID | None = Query(default=None),
    type: str | None = Query(default=None),
    search: str | None = Query(default=None),
    session: AsyncSession = Depends(get_db),
) -> dict:
    from app.models.finance_transaction import FinanceTransaction

    txs = list((await session.execute(select(FinanceTransaction))).scalars().all())
    txs.sort(key=lambda tx: tx.occurred_at, reverse=True)
    if category_id is not None:
        txs = [tx for tx in txs if tx.category_id == category_id]
    if type is not None:
        txs = [tx for tx in txs if tx.type == type]
    if search:
        needle = search.lower()
        txs = [tx for tx in txs if needle in tx.merchant.lower()]
    total = len(txs)
    page = txs[offset : offset + limit]
    categories = await _category_map(session)
    return {"items": [_tx_out(tx, categories) for tx in page], "total": total}


@router.post("/transactions", response_model=TransactionOut, status_code=201)
async def create_transaction(
    payload: TransactionCreate, session: AsyncSession = Depends(get_db)
) -> dict:
    if payload.category_id is not None:
        categories = await _category_map(session)
        if payload.category_id not in categories:
            raise HTTPException(status_code=422, detail="Unknown category")
    tx = await ingest.create_transaction(
        session,
        tx_type=payload.type,
        amount_bam=Decimal(str(payload.amount_bam)),
        merchant=payload.merchant,
        occurred_at=payload.occurred_at,
        source="manual",
        category_id=payload.category_id,
        category_name=payload.category_name,
        category_group=payload.category_group,
    )
    return _tx_out(tx, await _category_map(session))


@router.patch("/transactions/{tx_id}", response_model=TransactionOut)
async def patch_transaction(
    tx_id: UUID,
    payload: TransactionPatch,
    session: AsyncSession = Depends(get_db),
) -> dict:
    from app.models.finance_transaction import FinanceTransaction

    tx = await session.get(FinanceTransaction, tx_id)
    if tx is None:
        raise HTTPException(status_code=404, detail="Transaction not found")
    if payload.category_id is not None:
        categories = await _category_map(session)
        if payload.category_id not in categories:
            raise HTTPException(status_code=422, detail="Unknown category")
        tx.category_id = payload.category_id
    if payload.merchant is not None:
        tx.merchant = payload.merchant.strip()
    if payload.amount_bam is not None:
        tx.amount_bam = Decimal(str(payload.amount_bam)).quantize(Decimal("0.01"))
    if payload.type is not None:
        tx.type = payload.type
    if payload.occurred_at is not None:
        tx.occurred_at = payload.occurred_at
    tx.updated_at = datetime.now(timezone.utc)
    await session.commit()
    await session.refresh(tx)
    return _tx_out(tx, await _category_map(session))


@router.delete("/transactions/{tx_id}", status_code=204)
async def delete_transaction(
    tx_id: UUID, session: AsyncSession = Depends(get_db)
) -> None:
    from app.models.finance_transaction import FinanceTransaction

    tx = await session.get(FinanceTransaction, tx_id)
    if tx is None:
        raise HTTPException(status_code=404, detail="Transaction not found")
    await session.delete(tx)
    await session.commit()
