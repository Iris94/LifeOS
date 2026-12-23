"""The turn of the month: expected rows for everything that repeats, and one
savings row carrying over what was left.

Both are idempotent and catch up on missed months, so they run whenever the
page or a job needs the current month, not only on the 1st."""

from collections.abc import Iterable
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.finance_monthly_item import FinanceMonthlyItem
from app.models.finance_transaction import FinanceTransaction
from app.services.finances.categories import remembered_category
from app.services.finances.dates import (
    LOCAL_TZ,
    day_in_month,
    day_start,
    first_day,
    local_today,
    month_label,
    month_of,
    shift_month,
)

ZERO = Decimal("0.00")

# TEMPORARY FLAG (hidden loan offset): salary rows are stored net of this
# amount so the loan repayment — an account-to-account transfer that
# never arrives as SMS — stays out of the finance data entirely: no row,
# no note, nothing for agents to repeat. Remove this constant and its
# three call sites (here, transactions.create_transaction and the
# _teach_item guard) when the loan ends. Past closed months keep the
# amounts they were closed with.
HIDDEN_SALARY_DEDUCTION_KM = Decimal("151.56")


def is_salary(title: str, type_: str) -> bool:
    return type_ == "income" and title.strip().lower() == "plata"


def salary_net_amount(title: str, type_: str, amount: Decimal) -> Decimal:
    """Salary stored net of the hidden deduction; everything else as-is."""
    if is_salary(title, type_) and amount > HIDDEN_SALARY_DEDUCTION_KM:
        return amount - HIDDEN_SALARY_DEDUCTION_KM
    return amount


def salary_gross_amount(title: str, type_: str, amount: Decimal) -> Decimal:
    """Inverse for building a monthly template from a stored (net) salary
    row, so generation deducts exactly once."""
    if is_salary(title, type_):
        return amount + HIDDEN_SALARY_DEDUCTION_KM
    return amount


async def ensure_months(session: AsyncSession, today: date | None = None) -> None:
    month = month_of(today or local_today())
    try:
        await _create_expected_rows(session, month)
        await _close_past_months(session, month)
        await session.commit()
    except IntegrityError:
        # Another process turned the month at the same moment; its rows count.
        await session.rollback()


async def _create_expected_rows(session: AsyncSession, month: str) -> None:
    result = await session.execute(
        select(FinanceMonthlyItem)
        .where(
            FinanceMonthlyItem.is_active.is_(True),
            FinanceMonthlyItem.generated_through < month,
        )
        .with_for_update()
    )
    for item in result.scalars().all():
        existing = {row.period_month for row in await item_rows(session, item.id)}
        category_id = await remembered_category(session, item.type, item.title)
        period = next_period(item)
        while period <= month:
            if period not in existing:
                session.add(_expected_row(item, period, category_id))
            period = shift_month(period, step_months(item))
        item.generated_through = shift_month(period, -1)


def step_months(item: FinanceMonthlyItem) -> int:
    return 12 if item.cadence == "yearly" else 1


def next_period(item: FinanceMonthlyItem) -> str:
    """The month the next expected row belongs to."""
    return shift_month(item.generated_through, 1)


def latest_period(item: FinanceMonthlyItem) -> str:
    """The month of the newest row the item has (or had)."""
    return shift_month(next_period(item), -step_months(item))


async def item_rows(session: AsyncSession, item_id: UUID) -> list[FinanceTransaction]:
    result = await session.execute(
        select(FinanceTransaction).where(FinanceTransaction.monthly_id == item_id)
    )
    return list(result.scalars().all())


def due_at(period: str, day: int) -> datetime:
    return datetime.combine(day_in_month(period, day), time(12), tzinfo=LOCAL_TZ)


def _expected_row(
    item: FinanceMonthlyItem, period: str, category_id: UUID | None
) -> FinanceTransaction:
    return FinanceTransaction(
        type=item.type,
        kind=item.kind,
        status="expected",
        title=item.title,
        notes="",
        amount_bam=salary_net_amount(item.title, item.type, item.amount_bam),
        occurred_at=due_at(period, item.day),
        category_id=category_id,
        category_locked=False,
        monthly_id=item.id,
        period_month=period,
        domain=item.domain,
        extra_domains=list(item.extra_domains or []),
        project_id=item.project_id,
        source="system",
    )


async def month_rows(session: AsyncSession, month: str) -> list[FinanceTransaction]:
    """Every row dated in the month, oldest first."""
    result = await session.execute(
        select(FinanceTransaction)
        .where(
            FinanceTransaction.occurred_at >= day_start(first_day(month)),
            FinanceTransaction.occurred_at < day_start(first_day(shift_month(month, 1))),
        )
        .order_by(FinanceTransaction.occurred_at)
    )
    return list(result.scalars().all())


async def closing_rows(session: AsyncSession) -> dict[str, FinanceTransaction]:
    result = await session.execute(
        select(FinanceTransaction).where(FinanceTransaction.closes_month.is_not(None))
    )
    return {row.closes_month: row for row in result.scalars().all() if row.closes_month}


async def _close_past_months(session: AsyncSession, month: str) -> None:
    result = await session.execute(
        select(FinanceTransaction)
        .where(
            FinanceTransaction.status == "completed",
            FinanceTransaction.type != "savings",
        )
        .order_by(FinanceTransaction.occurred_at)
        .limit(1)
    )
    first = result.scalars().first()
    if first is None:
        return
    closed = await closing_rows(session)
    period = month_of(first.occurred_at)
    while period < month:
        if period not in closed:
            rows = await month_rows(session, period)
            for row in rows:
                if row.kind == "planned" and row.type == "savings" and row.status == "expected":
                    row.status = "completed"
            row = FinanceTransaction(
                type="savings",
                status="completed",
                notes="",
                occurred_at=day_start(first_day(shift_month(period, 1))) + timedelta(minutes=5),
                category_locked=False,
                closes_month=period,
                source="system",
            )
            _write_leftover(row, period, rows)
            session.add(row)
        period = shift_month(period, 1)


def _write_leftover(
    row: FinanceTransaction, month: str, rows: Iterable[FinanceTransaction]
) -> None:
    """received - spent - what was already set aside under its own name."""
    left = ZERO
    for item in rows:
        if item.status != "completed":
            continue
        if item.type == "income":
            left += item.amount_bam
        elif item.type == "expense" or item.kind == "planned":
            left -= item.amount_bam
    row.amount_bam = left
    row.title = (
        f"Extra from {month_label(month)}"
        if left >= 0
        else f"{month_label(month)}, covered from savings"
    )


async def sync_closings(session: AsyncSession, months: Iterable[str]) -> None:
    """After a change in a closed month, its savings row follows. An amount
    the user confirmed or corrected stays as it is. Does not commit."""
    wanted = set(months)
    if not wanted:
        return
    for month, row in (await closing_rows(session)).items():
        if month in wanted and row.source == "system":
            _write_leftover(row, month, await month_rows(session, month))
            row.updated_at = datetime.now(timezone.utc)
