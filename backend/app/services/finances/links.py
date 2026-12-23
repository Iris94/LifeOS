"""Domain-tagged finance entries.

There are no user-managed "connections" between Finances and a domain:
a transaction may carry an origin ``domain`` tag (set in Finances or by
system paths here), and that domain's page/jobs read exactly the rows
with their tag. Entries land in the one transactions table through the
same helpers the manual form uses (``create_domain_entry`` here, the
monthly machinery in months.py)."""

from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.domains import Domain
from app.models.finance_monthly_item import FinanceMonthlyItem
from app.models.finance_transaction import FinanceTransaction
from app.models.schemas import DomainEntryCreate
from app.services.finances.categories import remembered_category
from app.services.finances.dates import LOCAL_TZ, first_day, local_today, month_of, shift_month
from app.services.finances.errors import FinanceValidationError
from app.services.finances.months import due_at, ensure_months, item_rows, sync_closings
from app.services.finances.questions import close_settled

CENT = Decimal("0.01")


async def _finish(session: AsyncSession, *months: str) -> None:
    await session.flush()
    await sync_closings(session, months)
    await close_settled(session)
    await session.commit()


async def _emit_domain_entry_inbox(session: AsyncSession, row: FinanceTransaction) -> None:
    from app.services import inbox

    await inbox.emit_many(
        session,
        [row.domain, *(row.extra_domains or [])],
        origin_domain=row.domain or "finances",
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


async def create_domain_entry(
    session: AsyncSession, payload: DomainEntryCreate
) -> FinanceTransaction:
    """One tagged money input for a domain (system/agent paths).

    - subscription/recurring: becomes (or reuses) a monthly item; a row
      for the entry month exists right away — completed when the date has
      passed, expected when it is still ahead.
    - planned (one-time): a single planned row; expected while its date
      is in the future, completed once the date has passed.
    Days are local (Europe/Sarajevo) like every finance date."""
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
                    FinanceMonthlyItem.cadence == "monthly",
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
                cadence="monthly",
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
        await _emit_domain_entry_inbox(session, row)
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
    await _emit_domain_entry_inbox(session, row)
    return row


async def list_domain_entries(
    session: AsyncSession, domain: str, month: str | None = None
) -> list[dict]:
    """One domain's finance rows for a month (current month by default),
    newest first — the cards on the domain page read the same table the
    Finances page totals do. Skipped rows are excluded, like elsewhere."""
    from app.services.finances.stats import transactions_out

    period = month or month_of(local_today())
    start = datetime.combine(first_day(period), time.min, tzinfo=LOCAL_TZ)
    end = datetime.combine(first_day(shift_month(period, 1)), time.min, tzinfo=LOCAL_TZ)
    rows = list(
        (
            await session.execute(
                select(FinanceTransaction)
                .where(
                    or_(
                        FinanceTransaction.domain == domain,
                        FinanceTransaction.extra_domains.any(domain),
                    ),
                    FinanceTransaction.status != "skipped",
                    FinanceTransaction.occurred_at >= start,
                    FinanceTransaction.occurred_at < end,
                )
                .order_by(FinanceTransaction.occurred_at.desc())
            )
        ).scalars().all()
    )
    return await transactions_out(session, rows)


async def create_due_schedule_expenses(session: AsyncSession, today: date) -> int:
    """Schedule events with an amount become expected Finances expenses in
    their month — once per occurrence, marked in the notes so re-runs and
    the daily job stay idempotent. System-derived from the event's own
    amount, so it is not gated on any link toggle."""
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
            # Keep an expected counterpart in sync when the event's
            # amount/title changed (completed history is never rewritten).
            if existing.status == "expected":
                new_amount = Decimal(str(event.amount_bam)).quantize(CENT)
                if existing.amount_bam != new_amount or existing.title != event.title:
                    existing.amount_bam = new_amount
                    existing.title = event.title
                    created += 1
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
    # Orphan sweep: expected counterparts whose event was deleted or no
    # longer carries an amount are removed; completed rows stay as
    # payment history.
    event_ids = {str(event.id) for event in events}
    orphans = (
        await session.execute(
            select(FinanceTransaction).where(
                FinanceTransaction.notes.contains("[schedule:"),
                FinanceTransaction.status == "expected",
            )
        )
    ).scalars().all()
    for row in orphans:
        marker_id = (row.notes or "").split("[schedule:", 1)[-1].split(":", 1)[0]
        if marker_id and marker_id not in event_ids:
            await session.delete(row)
            created += 1
    if created:
        await _finish(session, month_of(today))
    return created


async def create_monthly_goal_savings(session: AsyncSession, today: date) -> int:
    """One planned savings row per open money goal for the current month,
    in the amount of that month's deterministic estimate — marked in the
    notes so re-runs of the finance daily job stay idempotent.

    Deliberately not gated on the Goals<->Finances link toggle: the row
    derives from an explicit money goal, not a manual domain finance
    form. A later estimate change inside the same month does not mutate
    the row (snapshot semantics, one row per goal per month)."""
    from app.models.goal import Goal
    from app.services.goals.goals import OPEN_STATUSES, monthly_needed

    period = month_of(today)
    goals = list(
        (
            await session.execute(
                select(Goal).where(
                    Goal.status.in_(OPEN_STATUSES),
                    Goal.target_amount_bam.is_not(None),
                )
            )
        ).scalars().all()
    )
    created = 0
    for goal in goals:
        needed = monthly_needed(goal, today)
        if needed is None:
            continue
        marker = f"[goal:{goal.id}:{period}]"
        existing = (
            await session.execute(
                select(FinanceTransaction).where(FinanceTransaction.notes.contains(marker))
            )
        ).scalars().first()
        if existing is not None:
            continue
        session.add(
            FinanceTransaction(
                type="savings",
                kind="planned",
                status="expected",
                title=f"Goal: {goal.title}"[:160],
                notes=f"{marker} Monthly saving for goal {goal.title}",
                amount_bam=needed.quantize(CENT),
                occurred_at=datetime.combine(first_day(period), time(12), tzinfo=LOCAL_TZ),
                category_id=None,
                category_locked=False,
                domain="goals",
                source="system",
            )
        )
        created += 1
    if created:
        await _finish(session, period)
    return created
