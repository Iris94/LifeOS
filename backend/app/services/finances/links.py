"""Domain <-> Finances links.

A connected domain shows its finance form; entries typed there land in
the same transactions table through the same helpers the manual form
uses (``create_domain_entry`` here, the monthly machinery in months.py).
Disconnecting only hides the forms/groups — rows keep their domain tag
and stay in the totals."""

from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.domains import Domain
from app.models.finance_domain_link import FinanceDomainLink
from app.models.finance_monthly_item import FinanceMonthlyItem
from app.models.finance_transaction import FinanceTransaction
from app.models.schemas import DomainEntryCreate
from app.services.finances.categories import remembered_category
from app.services.finances.dates import LOCAL_TZ, local_today, month_of, shift_month
from app.services.finances.errors import FinanceValidationError
from app.services.finances.months import due_at, ensure_months, item_rows, sync_closings
from app.services.finances.questions import close_settled

LINKABLE_DOMAINS = ("body", "goals", "car", "schedule")
CENT = Decimal("0.01")


async def list_links(session: AsyncSession) -> list[dict]:
    rows = list((await session.execute(select(FinanceDomainLink))).scalars().all())
    by_domain = {row.domain: row.connected for row in rows}
    return [
        {"domain": domain, "connected": by_domain.get(domain, False)}
        for domain in LINKABLE_DOMAINS
    ]


async def _get_link(session: AsyncSession, domain: str) -> FinanceDomainLink | None:
    result = await session.execute(
        select(FinanceDomainLink).where(FinanceDomainLink.domain == domain)
    )
    return result.scalars().first()


async def is_connected(session: AsyncSession, domain: str) -> bool:
    row = await _get_link(session, domain)
    return bool(row and row.connected)


async def set_link(session: AsyncSession, domain: str, connected: bool) -> dict:
    row = await _get_link(session, domain)
    if row is None:
        row = FinanceDomainLink(domain=domain, connected=connected)
        session.add(row)
    else:
        row.connected = connected
    await session.commit()
    return {"domain": domain, "connected": connected}


async def _finish(session: AsyncSession, *months: str) -> None:
    await session.flush()
    await sync_closings(session, months)
    await close_settled(session)
    await session.commit()


async def create_domain_entry(
    session: AsyncSession, payload: DomainEntryCreate
) -> FinanceTransaction:
    """One money input from a connected domain's finance form.

    - subscription/recurring: becomes (or reuses) a monthly item; a row
      for the entry month exists right away — completed when the date has
      passed, expected when it is still ahead.
    - planned (one-time): a single planned row; expected while its date
      is in the future, completed once the date has passed.
    Days are local (Europe/Sarajevo) like every finance date."""
    if not await is_connected(session, payload.domain):
        raise FinanceValidationError(f"Domain '{payload.domain}' is not connected to Finances")
    if payload.type == "savings" and payload.kind in ("subscription", "recurring"):
        raise FinanceValidationError("Savings cannot repeat monthly; use a planned date")

    today = local_today()
    on = payload.on_date or today
    at = datetime.combine(on, time(12), tzinfo=LOCAL_TZ)
    amount = Decimal(str(payload.amount)).quantize(CENT)
    title = payload.title.strip()
    notes = (payload.notes or "").strip()
    category_id = await remembered_category(session, payload.type, title)

    if payload.kind in ("subscription", "recurring"):
        item = (
            await session.execute(
                select(FinanceMonthlyItem).where(
                    FinanceMonthlyItem.title == title,
                    FinanceMonthlyItem.type == payload.type,
                    FinanceMonthlyItem.domain == payload.domain,
                    FinanceMonthlyItem.is_active.is_(True),
                )
            )
        ).scalars().first()
        period = month_of(on)
        if item is None:
            generated_through = (
                max(period, shift_month(month_of(today), -1)) if period <= month_of(today) else period
            )
            item = FinanceMonthlyItem(
                type=payload.type,
                kind=payload.kind,
                title=title,
                amount_bam=amount,
                day=on.day,
                domain=payload.domain,
                generated_through=generated_through,
                is_active=True,
            )
            session.add(item)
            await session.flush()
        else:
            item.kind = payload.kind
            item.amount_bam = amount
            item.day = on.day
        existing = {row.period_month for row in await item_rows(session, item.id)}
        if period in existing:
            rows = await item_rows(session, item.id)
            row = next(r for r in rows if r.period_month == period)
            return row
        row = FinanceTransaction(
            type=payload.type,
            kind=payload.kind,
            status="completed" if on <= today else "expected",
            title=title,
            notes=notes,
            amount_bam=amount,
            occurred_at=due_at(period, on.day) if on > today else at,
            category_id=category_id,
            category_locked=False,
            monthly_id=item.id,
            period_month=period,
            domain=payload.domain,
            source="manual",
        )
        session.add(row)
        await _finish(session, month_of(at))
        await session.refresh(row)
        return row

    row = FinanceTransaction(
        type=payload.type,
        kind="planned",
        status="completed" if on <= today else "expected",
        title=title,
        notes=notes,
        amount_bam=amount,
        occurred_at=at,
        category_id=category_id,
        category_locked=False,
        domain=payload.domain,
        source="manual",
    )
    session.add(row)
    await _finish(session, month_of(at))
    await session.refresh(row)
    return row


async def create_due_schedule_expenses(session: AsyncSession, today: date) -> int:
    """Schedule events with an amount become expected Finances expenses in
    their month — once per occurrence, marked in the notes so re-runs and
    the daily job stay idempotent. Only when Schedule is connected."""
    if not await is_connected(session, Domain.SCHEDULE.value):
        return 0
    from app.models.schedule_event import ScheduleEvent
    from app.services.schedule.reviews import next_occurrence

    events = list(
        (
            await session.execute(
                select(ScheduleEvent).where(ScheduleEvent.amount_bam.is_not(None))
            )
        ).scalars().all()
    )
    created = 0
    for event in events:
        occurrence = next_occurrence(event, today)
        if occurrence.year != today.year or occurrence.month != today.month:
            continue
        marker = f"[schedule:{event.id}:{occurrence.isoformat()}]"
        existing = (
            await session.execute(
                select(FinanceTransaction).where(FinanceTransaction.notes.contains(marker))
            )
        ).scalars().first()
        if existing is not None:
            continue
        session.add(
            FinanceTransaction(
                type="expense",
                kind="planned",
                status="expected",
                title=event.title,
                notes=f"{marker} {event.notes}".strip(),
                amount_bam=Decimal(str(event.amount_bam)).quantize(CENT),
                occurred_at=datetime.combine(occurrence, time(12), tzinfo=LOCAL_TZ),
                category_id=await remembered_category(session, "expense", event.title),
                category_locked=False,
                domain=event.domain or Domain.SCHEDULE.value,
                source="manual",
            )
        )
        created += 1
    if created:
        await _finish(session, month_of(today))
    return created
