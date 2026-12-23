"""Everything that writes the finance table. Each call leaves the savings
row of a closed month and the open questions in step with the change."""

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.finance_monthly_item import FinanceMonthlyItem
from app.models.finance_transaction import FinanceTransaction
from app.models.project import Project
from app.services.finances import questions
from app.services.finances.categories import check_category, remembered_category
from app.services.finances.dates import as_local, local_today, month_of, shift_month
from app.services.finances.errors import FinanceNotFoundError, FinanceValidationError
from app.services.finances.months import (
    due_at,
    ensure_months,
    is_salary,
    item_rows,
    latest_period,
    salary_gross_amount,
    salary_net_amount,
    step_months,
    sync_closings,
)

CENT = Decimal("0.01")


async def get_transaction(session: AsyncSession, transaction_id: UUID) -> FinanceTransaction:
    row = await session.get(FinanceTransaction, transaction_id)
    if row is None:
        raise FinanceNotFoundError("Transaction not found")
    return row


async def _get_item(session: AsyncSession, item_id: UUID) -> FinanceMonthlyItem:
    item = await session.get(FinanceMonthlyItem, item_id)
    if item is None:
        raise FinanceNotFoundError("Monthly item not found")
    return item


async def _finish(session: AsyncSession, *months: str) -> None:
    await session.flush()
    await sync_closings(session, months)
    await questions.close_settled(session)
    await session.commit()


async def _set_project(
    session: AsyncSession, row: FinanceTransaction, project_id: UUID | None
) -> None:
    """Ties a row to one project; money without another tag becomes a
    projects row, so it is grouped with the rest of the project money."""
    if project_id is not None:
        if await session.get(Project, project_id) is None:
            raise FinanceValidationError("This project does not exist")
        if row.domain is None:
            row.domain = "projects"
    row.project_id = project_id


def _check_not_future(at: datetime) -> None:
    if as_local(at).date() > local_today():
        raise FinanceValidationError("This has not happened yet: choose today or an earlier date")


async def create_transaction(
    session: AsyncSession,
    *,
    type_: str,
    title: str,
    amount: Decimal,
    at: datetime,
    notes: str = "",
    source: str = "manual",
    domain: str | None = None,
    extra_domains: list[str] | None = None,
    project_id: UUID | None = None,
    **bank_details: Any,
) -> FinanceTransaction:
    at = as_local(at)
    _check_not_future(at)
    title = title.strip()
    # TEMPORARY hidden salary deduction (see months.HIDDEN_SALARY_DEDUCTION_KM):
    # a salary created here is stored net, with no trace of the offset.
    amount = salary_net_amount(title, type_, amount)
    row = FinanceTransaction(
        type=type_,
        status="completed",
        title=title,
        notes=notes.strip(),
        amount_bam=amount.quantize(CENT),
        occurred_at=at,
        category_id=await remembered_category(session, type_, title),
        category_locked=False,
        source=source,
        domain=domain,
        extra_domains=list(extra_domains or []),
        **bank_details,
    )
    await _set_project(session, row, project_id)
    session.add(row)
    await _finish(session, month_of(at))
    await session.refresh(row)
    from app.services import inbox

    await inbox.emit_many(
        session,
        [row.domain, *(row.extra_domains or [])],
        origin_domain="finances",
        source_table="transactions",
        source_id=str(row.id),
        kind="transaction",
        payload={
            "title": row.title,
            "type": row.type,
            "amount_bam": float(row.amount_bam),
            "status": row.status,
            "at": str(row.occurred_at),
            "domain": row.domain,
            "extra_domains": list(row.extra_domains or []),
        },
    )
    return row


async def update_transaction(
    session: AsyncSession, transaction_id: UUID, changes: dict[str, Any]
) -> FinanceTransaction:
    """``changes`` holds only the fields the user sent (type, title, amount,
    at, notes, category_id)."""
    row = await get_transaction(session, transaction_id)
    before_domains = [row.domain, *(row.extra_domains or [])]
    before = month_of(row.occurred_at)

    new_type = changes.get("type", row.type)
    if new_type != row.type:
        if row.type == "savings" or row.monthly_id is not None:
            raise FinanceValidationError("The type of this transaction cannot change")
        # Categories belong to a type, so the old one no longer fits.
        row.type = new_type
        row.category_id = None
        row.category_locked = False
    if "category_id" in changes and changes["category_id"] != row.category_id:
        if row.type == "savings":
            raise FinanceValidationError("Savings have no category")
        if changes["category_id"] is not None:
            await check_category(session, changes["category_id"], row.type)
        row.category_id = changes["category_id"]
        row.category_locked = True
    if "amount" in changes:
        amount = changes["amount"].quantize(CENT)
        if amount <= 0 and row.type != "savings":
            raise FinanceValidationError("The amount must be above zero")
        if row.closes_month is not None and amount != row.amount_bam:
            row.source = "manual"
        row.amount_bam = amount
    if "at" in changes and as_local(changes["at"]) != as_local(row.occurred_at):
        if row.closes_month is not None:
            raise FinanceValidationError("The date of this savings row is fixed")
        if row.status == "completed":
            _check_not_future(changes["at"])
        row.occurred_at = as_local(changes["at"])
    if "title" in changes:
        row.title = changes["title"].strip()
    if "notes" in changes:
        row.notes = changes["notes"].strip()
    if "domain" in changes:
        row.domain = changes["domain"]
    if "extra_domains" in changes:
        row.extra_domains = list(changes["extra_domains"] or [])
    if "project_id" in changes:
        await _set_project(session, row, changes["project_id"])
    elif "domain" in changes and row.domain != "projects":
        row.project_id = None

    await _teach_item(session, row)
    row.updated_at = datetime.now(timezone.utc)
    await _finish(session, before, month_of(row.occurred_at))
    await session.refresh(row)
    from app.services import inbox

    current_domains = [row.domain, *(row.extra_domains or [])]
    await inbox.emit_many(
        session,
        current_domains,
        origin_domain="finances",
        source_table="transactions",
        source_id=str(row.id),
        kind="transaction",
        payload={
            "title": row.title,
            "type": row.type,
            "amount_bam": float(row.amount_bam),
            "status": row.status,
            "at": str(row.occurred_at),
            "domain": row.domain,
            "extra_domains": list(row.extra_domains or []),
        },
    )
    removed = [d for d in before_domains if d and d not in current_domains]
    if removed:
        await inbox.tombstone(
            session,
            removed,
            origin_domain="finances",
            source_table="transactions",
            source_id=str(row.id),
            payload={
                "title": row.title,
                "type": row.type,
                "amount_bam": float(row.amount_bam),
                "status": row.status,
            },
        )
    return row


async def _teach_item(session: AsyncSession, row: FinanceTransaction) -> None:
    """The newest row of a repeating item decides what the next one expects."""
    if row.monthly_id is None:
        return
    item = await _get_item(session, row.monthly_id)
    if row.period_month is None or row.period_month < latest_period(item):
        return
    item.title = row.title
    # Salary rows are stored net (hidden deduction above); teaching the
    # net amount back into the template would deduct it twice.
    if not is_salary(row.title, row.type):
        item.amount_bam = row.amount_bam
    if row.status == "expected":
        item.day = as_local(row.occurred_at).day
    item.updated_at = datetime.now(timezone.utc)


async def delete_transaction(session: AsyncSession, transaction_id: UUID) -> None:
    row = await get_transaction(session, transaction_id)
    if row.closes_month is not None:
        raise FinanceValidationError("This row closes a month. Correct its amount instead")
    month = month_of(row.occurred_at)
    domains = [row.domain, *(row.extra_domains or [])]
    source_id = str(row.id)
    snapshot = {
        "title": row.title,
        "type": row.type,
        "amount_bam": float(row.amount_bam),
        "status": row.status,
        "domain": row.domain,
        "extra_domains": list(row.extra_domains or []),
    }
    await session.delete(row)
    await _finish(session, month)
    from app.services import inbox

    await inbox.tombstone(
        session,
        domains,
        origin_domain="finances",
        source_table="transactions",
        source_id=source_id,
        payload=snapshot,
    )


async def set_status(
    session: AsyncSession,
    transaction_id: UUID,
    status: str,
    *,
    at: datetime | None = None,
) -> FinanceTransaction:
    """Paid or received (``at`` is when, now by default), skipped, or back to
    expected after a wrong click. Repeating the same call changes nothing."""
    row = await get_transaction(session, transaction_id)
    if row.status == status:
        return row
    if row.monthly_id is None and row.kind != "planned":
        raise FinanceValidationError("Only monthly or planned transactions can change status")
    before = month_of(row.occurred_at)
    item = await _get_item(session, row.monthly_id) if row.monthly_id is not None else None
    if status == "completed":
        row.occurred_at = as_local(at) if at else datetime.now(timezone.utc)
        _check_not_future(row.occurred_at)
    elif status == "expected" and item is not None and row.period_month is not None:
        row.occurred_at = due_at(row.period_month, item.day)
    # A planned row going back to expected keeps its planned date.
    row.status = status
    row.updated_at = datetime.now(timezone.utc)
    await _finish(session, before, month_of(row.occurred_at))
    await session.refresh(row)
    return row


async def repeat_monthly(
    session: AsyncSession,
    transaction_id: UUID,
    kind: str,
    cadence: str = "monthly",
    today: date | None = None,
) -> FinanceTransaction:
    """Makes an existing transaction the first one of a monthly or yearly
    item."""
    row = await get_transaction(session, transaction_id)
    if row.type == "savings" or row.kind == "planned":
        raise FinanceValidationError("Only income and expenses can repeat")
    month = month_of(today or local_today())
    at = as_local(row.occurred_at)
    if row.monthly_id is not None:
        item = await _get_item(session, row.monthly_id)
        if item.is_active:
            return row
        item.is_active = True
        if row.domain:
            item.domain = row.domain
        if row.extra_domains:
            item.extra_domains = list(row.extra_domains)
        if row.project_id:
            item.project_id = row.project_id
    else:
        item = FinanceMonthlyItem(
            type=row.type,
            title=row.title,
            # A stored salary row is already net; the template keeps the
            # gross amount so generation deducts exactly once.
            amount_bam=salary_gross_amount(row.title, row.type, row.amount_bam),
            day=at.day,
            domain=row.domain,
            extra_domains=list(row.extra_domains or []),
            project_id=row.project_id,
            is_active=True,
        )
    period = row.period_month or month_of(at)
    item.kind = kind
    item.cadence = cadence
    # What fell due between an old transaction and this month is not owed.
    due = shift_month(period, step_months(item))
    while due < month:
        due = shift_month(due, step_months(item))
    item.generated_through = shift_month(due, -1)
    item.updated_at = datetime.now(timezone.utc)
    session.add(item)
    await session.flush()
    row.kind = kind
    row.monthly_id = item.id
    row.period_month = period
    row.updated_at = datetime.now(timezone.utc)
    await session.commit()
    await ensure_months(session, today)
    await session.refresh(row)
    return row


async def change_monthly_kind(session: AsyncSession, item_id: UUID, kind: str) -> None:
    item = await _get_item(session, item_id)
    item.kind = kind
    item.updated_at = datetime.now(timezone.utc)
    for row in await item_rows(session, item_id):
        if row.status == "expected" or row.period_month == latest_period(item):
            row.kind = kind
    await session.commit()


async def stop_monthly(session: AsyncSession, item_id: UUID) -> None:
    """No new rows. This month's unpaid row goes too; older unpaid ones
    stay, they may still be owed."""
    item = await _get_item(session, item_id)
    item.is_active = False
    item.updated_at = datetime.now(timezone.utc)
    month = month_of(local_today())
    for row in await item_rows(session, item_id):
        if row.status == "expected" and row.period_month == month:
            await session.delete(row)
    await _finish(session)
