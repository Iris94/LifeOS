"""Transaction ingestion shared by manual entry and SMS webhook.

Subscription matching is cycle-based: a subscription repeats monthly,
each expected month is its own cycle row, a merchant-matched transaction
pays the oldest open cycle (any amount — price changes do not matter),
and later same-merchant transactions in the same cycle are ordinary
expenses. Unpaid cycles stay visible as arrears instead of disappearing.
"""

import calendar
import hashlib
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.finance_transaction import FinanceTransaction
from app.models.subscription import Subscription, SubscriptionCycle
from app.services.finances.categories import ensure_category, match_category
from app.services.finances.errors import FinanceNotFoundError, FinanceValidationError
from app.services.finances.settings import touch_learning_start
from app.services.finances.sms_parser import parse_sms

GRACE_DAYS = 7
MATCH_LOOKBACK_DAYS = 62
STATIC_RATES = {
    "USD": Decimal("1.80"),
    "EUR": Decimal("1.95583"),
    "RSD": Decimal("0.0167"),
    "GBP": Decimal("2.27"),
    "CHF": Decimal("2.05"),
}


def _monthly_date(year: int, month: int, billing_day: int) -> date:
    day = min(billing_day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def _add_month(d: date, billing_day: int | None) -> date:
    month = d.month + 1
    year = d.year + (month - 1) // 12
    month = (month - 1) % 12 + 1
    return _monthly_date(year, month, billing_day or d.day)


def first_due_on_or_after(billing_day: int | None, from_date: date) -> date:
    if billing_day is None:
        return from_date.replace(day=1) if from_date.day == 1 else _add_month(
            from_date.replace(day=1), 1
        )
    candidate = _monthly_date(from_date.year, from_date.month, billing_day)
    if candidate >= from_date:
        return candidate
    return _add_month(candidate, billing_day)


async def _cycles_for(session: AsyncSession, subscription_id) -> list[SubscriptionCycle]:
    rows = list(
        (
            await session.execute(
                select(SubscriptionCycle).where(
                    SubscriptionCycle.subscription_id == subscription_id
                )
            )
        ).scalars().all()
    )
    rows.sort(key=lambda c: c.due_date)
    return rows


async def generate_cycles(
    session: AsyncSession, subscription: Subscription, upto: date
) -> list[SubscriptionCycle]:
    """Ensure expected cycles exist up to ``upto`` and refresh next_due."""
    cycles = await _cycles_for(session, subscription.id)
    by_period = {c.period_month: c for c in cycles}
    cursor = subscription.next_due_date
    if cursor is None:
        unpaid = [c for c in cycles if c.status in ("expected", "missed")]
        cursor = unpaid[0].due_date if unpaid else first_due_on_or_after(
            subscription.billing_day, date.today()
        )
    while cursor <= upto:
        period = f"{cursor.year:04d}-{cursor.month:02d}"
        if period not in by_period:
            cycle = SubscriptionCycle(
                subscription_id=subscription.id,
                due_date=cursor,
                period_month=period,
                status="expected",
            )
            session.add(cycle)
            cycles.append(cycle)
            by_period[period] = cycle
        cursor = _add_month(cursor, subscription.billing_day)
    cycles.sort(key=lambda c: c.due_date)
    unpaid = [c for c in cycles if c.status in ("expected", "missed")]
    subscription.next_due_date = unpaid[0].due_date if unpaid else cursor
    return cycles


async def roll_cycles(session: AsyncSession, as_of: date) -> None:
    """Generate upcoming cycles and mark overdue expected ones missed."""
    subs = list((await session.execute(select(Subscription))).scalars().all())
    for sub in subs:
        if not sub.is_active:
            continue
        cycles = await generate_cycles(session, sub, as_of + timedelta(days=35))
        changed = False
        for cycle in cycles:
            if cycle.status == "expected" and cycle.due_date < as_of - timedelta(days=GRACE_DAYS):
                cycle.status = "missed"
                cycle.updated_at = datetime.now(timezone.utc)
                changed = True
        if changed:
            sub.updated_at = datetime.now(timezone.utc)
    await session.commit()


def _keywords(sub: Subscription) -> list[str]:
    keywords = [str(k).upper() for k in (sub.merchant_keywords or []) if str(k).strip()]
    if keywords:
        return keywords
    first_word = sub.name.strip().split()[0].upper() if sub.name.strip() else ""
    return [kw for kw in (sub.name.upper(), first_word) if kw]


async def match_subscription(
    session: AsyncSession, merchant: str, occurred: date
) -> tuple[Subscription, SubscriptionCycle] | None:
    """Oldest open cycle a merchant-matched transaction pays: due within
    [occurred - MATCH_LOOKBACK_DAYS, occurred + GRACE_DAYS]."""
    subs = list((await session.execute(select(Subscription))).scalars().all())
    haystack = merchant.upper()
    for sub in sorted((s for s in subs if s.is_active), key=lambda s: s.name.lower()):
        if not any(kw in haystack for kw in _keywords(sub)):
            continue
        cycles = await generate_cycles(session, sub, occurred + timedelta(days=GRACE_DAYS + 1))
        for cycle in cycles:
            if cycle.status not in ("expected", "missed"):
                continue
            if cycle.due_date <= occurred + timedelta(days=GRACE_DAYS) and (
                occurred - cycle.due_date
            ).days <= MATCH_LOOKBACK_DAYS:
                return sub, cycle
    return None


async def _link_cycle(
    session: AsyncSession,
    subscription: Subscription,
    cycle: SubscriptionCycle,
    tx: FinanceTransaction,
) -> None:
    cycle.status = "paid"
    cycle.transaction_id = tx.id
    cycle.paid_at = tx.occurred_at
    cycle.amount_paid_bam = tx.amount_bam
    cycle.updated_at = datetime.now(timezone.utc)
    subscription.last_paid_at = tx.occurred_at
    subscription.updated_at = datetime.now(timezone.utc)
    await generate_cycles(
        session, subscription, cycle.due_date + timedelta(days=40)
    )
    await session.commit()


async def create_transaction(
    session: AsyncSession,
    *,
    tx_type: str,
    amount_bam: Decimal,
    merchant: str,
    occurred_at: datetime,
    source: str,
    category_id=None,
    category_name: str | None = None,
    category_group: str | None = None,
    original_amount: Decimal | None = None,
    original_currency: str = "BAM",
    fx_estimated: bool = False,
    balance_after_bam: Decimal | None = None,
    raw_sms: str | None = None,
    external_hash: str | None = None,
    skip_subscription_match: bool = False,
) -> FinanceTransaction:
    await touch_learning_start(session, occurred_at.date())
    amount = Decimal(str(amount_bam)).quantize(Decimal("0.01")).copy_abs()

    # Subscriptions are out of the product surface for now: no automatic
    # cycle matching on ingestion. Tomorrow's recurring-payment detector
    # (same merchant paid ~3 months running -> event asking "is this a
    # subscription?") replaces this; matching stays dormant until then.
    matched_sub = None
    matched_cycle = None
    _ = skip_subscription_match

    if category_id is not None:
        resolved_category_id = category_id
    elif matched_sub is not None and matched_sub.category_id is not None:
        resolved_category_id = matched_sub.category_id
    elif category_name:
        group = category_group or ("income" if tx_type == "income" else "lifestyle")
        category = await ensure_category(session, category_name, group)
        resolved_category_id = category.id
    else:
        resolved_category_id = (await match_category(session, merchant, tx_type)).id

    tx = FinanceTransaction(
        type=tx_type,
        amount_bam=amount,
        original_amount=original_amount,
        original_currency=original_currency or "BAM",
        fx_estimated=fx_estimated,
        balance_after_bam=balance_after_bam,
        merchant=merchant.strip()[:160],
        category_id=resolved_category_id,
        subscription_id=matched_sub.id if matched_sub else None,
        subscription_cycle_id=matched_cycle.id if matched_cycle else None,
        source=source,
        occurred_at=occurred_at,
        raw_sms=raw_sms,
        external_hash=external_hash,
    )
    session.add(tx)
    await session.commit()
    await session.refresh(tx)

    if matched_sub is not None and matched_cycle is not None:
        await _link_cycle(session, matched_sub, matched_cycle, tx)
        await session.refresh(tx)
    return tx


async def mark_subscription_paid(
    session: AsyncSession,
    subscription_id,
    *,
    amount_bam: Decimal,
    occurred_at: datetime,
) -> FinanceTransaction:
    """Manual payment: records a real expense transaction (the money
    leaves the balance) and closes the oldest open cycle."""
    sub = await session.get(Subscription, subscription_id)
    if sub is None:
        raise FinanceNotFoundError("Subscription not found")
    if not sub.is_active:
        raise FinanceValidationError("Subscription is not active")
    cycles = await generate_cycles(
        session, sub, occurred_at.date() + timedelta(days=GRACE_DAYS + 1)
    )
    open_cycles = [c for c in cycles if c.status in ("expected", "missed")]
    if not open_cycles:
        raise FinanceValidationError("No unpaid cycle for this subscription")
    cycle = open_cycles[0]
    tx = await create_transaction(
        session,
        tx_type="expense",
        amount_bam=amount_bam,
        merchant=sub.name,
        occurred_at=occurred_at,
        source="manual",
        category_id=sub.category_id,
        skip_subscription_match=True,
    )
    tx.subscription_id = sub.id
    tx.subscription_cycle_id = cycle.id
    await session.commit()
    await _link_cycle(session, sub, cycle, tx)
    await session.refresh(tx)
    return tx


async def ingest_sms(
    session: AsyncSession, *, sender: str, raw_text: str, received_at: datetime | None = None
) -> dict:
    external_hash = hashlib.sha256(f"{sender}\n{raw_text}".encode()).hexdigest()
    existing = list(
        (await session.execute(select(FinanceTransaction))).scalars().all()
    )
    for tx in existing:
        if tx.external_hash == external_hash:
            return {"outcome": "duplicate", "transaction_id": str(tx.id)}

    parsed = parse_sms(raw_text)
    if parsed.status != "ok":
        return {"outcome": parsed.status}

    assert parsed.amount is not None and parsed.occurred_at is not None and parsed.type
    fx_estimated = False
    if parsed.currency == "BAM" or parsed.currency is None:
        amount_bam = parsed.amount
    else:
        amount_bam = None
        if parsed.balance_after_bam is not None:
            prior = [
                tx
                for tx in existing
                if tx.balance_after_bam is not None and tx.occurred_at <= parsed.occurred_at
            ]
            prior.sort(key=lambda tx: tx.occurred_at, reverse=True)
            if prior:
                prev_balance = prior[0].balance_after_bam
                if parsed.type == "income":
                    delta = parsed.balance_after_bam - prev_balance
                else:
                    delta = prev_balance - parsed.balance_after_bam
                if delta > 0:
                    amount_bam = delta
        if amount_bam is None:
            rate = STATIC_RATES.get(parsed.currency or "")
            amount_bam = parsed.amount * rate if rate else parsed.amount
            fx_estimated = True

    tx = await create_transaction(
        session,
        tx_type=parsed.type,
        amount_bam=amount_bam,
        merchant=parsed.merchant or "Unknown",
        occurred_at=parsed.occurred_at,
        source="sms",
        original_amount=parsed.amount,
        original_currency=parsed.currency or "BAM",
        fx_estimated=fx_estimated,
        balance_after_bam=parsed.balance_after_bam,
        raw_sms=raw_text,
        external_hash=external_hash,
    )
    return {"outcome": "created", "transaction_id": str(tx.id)}
