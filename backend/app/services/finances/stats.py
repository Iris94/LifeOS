"""Finance aggregates: every number on the page and in agent context is
computed here from transactions. Charts read this live (real-time per
entry); cron jobs only turn the same facts into documents/reports."""

from collections import Counter
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.finance_category import FinanceCategory
from app.models.finance_transaction import FinanceTransaction
from app.models.subscription import Subscription, SubscriptionCycle
from app.services.finances.categories import ensure_system_categories

ZERO = Decimal("0.00")


def _money(value: Decimal) -> float:
    return float(value)


async def _all_transactions(session: AsyncSession) -> list[FinanceTransaction]:
    rows = list((await session.execute(select(FinanceTransaction))).scalars().all())
    rows.sort(key=lambda tx: tx.occurred_at)
    return rows


async def _category_map(session: AsyncSession) -> dict:
    categories = await ensure_system_categories(session)
    return {c.id: c for c in categories}


def _in_window(tx: FinanceTransaction, start: date, end: date) -> bool:
    return start <= tx.occurred_at.date() <= end


async def _subscription_facts(session: AsyncSession, as_of: date) -> dict:
    subs = list((await session.execute(select(Subscription))).scalars().all())
    cycles = list((await session.execute(select(SubscriptionCycle))).scalars().all())
    by_sub: dict[str, list[SubscriptionCycle]] = {}
    for cycle in cycles:
        by_sub.setdefault(str(cycle.subscription_id), []).append(cycle)

    upcoming = []
    missed_total = 0
    paid_this_month = 0
    for sub in subs:
        if not sub.is_active:
            continue
        sub_cycles = sorted(by_sub.get(str(sub.id), []), key=lambda c: c.due_date)
        missed = [c for c in sub_cycles if c.status == "missed"]
        missed_total += len(missed)
        paid_here = [
            c
            for c in sub_cycles
            if c.status == "paid"
            and c.due_date.year == as_of.year
            and c.due_date.month == as_of.month
        ]
        paid_this_month += len(paid_here)
        nxt = next(
            (c for c in sub_cycles if c.status in ("expected", "missed")), None
        )
        if nxt is not None and nxt.due_date <= as_of + timedelta(days=31):
            upcoming.append(
                {
                    "subscription": sub.name,
                    "due_date": str(nxt.due_date),
                    "status": nxt.status,
                    "expected_amount_bam": (
                        float(sub.expected_amount_bam)
                        if sub.expected_amount_bam is not None
                        else None
                    ),
                }
            )
    upcoming.sort(key=lambda item: item["due_date"])
    return {
        "active_subscriptions": sum(1 for s in subs if s.is_active),
        "missed_cycles": missed_total,
        "paid_this_month": paid_this_month,
        "upcoming": upcoming[:10],
    }


async def collect_finance_facts(
    session: AsyncSession,
    current_start: date,
    current_end: date,
    previous_start: date,
    previous_end: date,
) -> dict:
    txs = await _all_transactions(session)
    categories = await _category_map(session)

    def window_facts(start: date, end: date) -> dict:
        window = [tx for tx in txs if _in_window(tx, start, end)]
        income = sum((tx.amount_bam for tx in window if tx.type == "income"), ZERO)
        expenses = sum((tx.amount_bam for tx in window if tx.type == "expense"), ZERO)
        atm = sum(
            (tx.amount_bam for tx in window if tx.type == "atm_withdrawal"), ZERO
        )
        by_group: dict[str, Decimal] = {}
        by_category: dict[str, Decimal] = {}
        for tx in window:
            if tx.type == "income":
                continue
            category = categories.get(tx.category_id)
            group = category.group if category else "other"
            name = category.name if category else "Uncategorized"
            by_group[group] = by_group.get(group, ZERO) + tx.amount_bam
            by_category[name] = by_category.get(name, ZERO) + tx.amount_bam
        uncategorized = [
            tx
            for tx in window
            if categories.get(tx.category_id) is None
            or categories[tx.category_id].name == "Uncategorized"
        ]
        merchants = Counter(
            tx.merchant for tx in window if tx.type in ("expense", "atm_withdrawal")
        )
        return {
            "period": {"start": str(start), "end": str(end)},
            "transactions": len(window),
            "income_bam": _money(income),
            "expenses_bam": _money(expenses),
            "atm_bam": _money(atm),
            "net_bam": _money(income - expenses - atm),
            "by_group_bam": {k: _money(v) for k, v in sorted(by_group.items())},
            "by_category_bam": {
                k: _money(v)
                for k, v in sorted(by_category.items(), key=lambda kv: kv[1], reverse=True)[:15]
            },
            "uncategorized_count": len(uncategorized),
            "uncategorized_bam": _money(
                sum((tx.amount_bam for tx in uncategorized), ZERO)
            ),
            "top_merchants": [
                {"merchant": name, "count": count}
                for name, count in merchants.most_common(10)
            ],
        }

    balance_tx = [
        tx
        for tx in txs
        if tx.balance_after_bam is not None and tx.occurred_at.date() <= current_end
    ]
    latest_balance = balance_tx[-1] if balance_tx else None

    current_new = [
        tx for tx in txs if _in_window(tx, current_start, current_end)
    ]
    return {
        "current": window_facts(current_start, current_end),
        "previous": window_facts(previous_start, previous_end),
        "balance_bam": (
            _money(latest_balance.balance_after_bam) if latest_balance else None
        ),
        "balance_as_of": (
            latest_balance.occurred_at.date().isoformat() if latest_balance else None
        ),
        "subscriptions": await _subscription_facts(session, current_end),
        "recent_transactions": [
            {
                "date": tx.occurred_at.date().isoformat(),
                "type": tx.type,
                "merchant": tx.merchant,
                "amount_bam": _money(tx.amount_bam),
                "category": (
                    categories[tx.category_id].name
                    if tx.category_id in categories
                    else "Uncategorized"
                ),
                "source": tx.source,
            }
            for tx in sorted(
                current_new,
                key=lambda tx: tx.occurred_at,
                reverse=True,
            )[:50]
        ],
    }


async def get_summary(session: AsyncSession, as_of: date) -> dict:
    month_start = as_of.replace(day=1)
    facts = await collect_finance_facts(
        session,
        month_start,
        as_of,
        month_start - timedelta(days=32),
        month_start - timedelta(days=1),
    )
    current = facts["current"]
    return {
        "as_of": str(as_of),
        "current_balance_bam": facts["balance_bam"],
        "balance_as_of": facts["balance_as_of"],
        "month_income_bam": current["income_bam"],
        "month_expenses_bam": current["expenses_bam"],
        "month_atm_bam": current["atm_bam"],
        "breakdown_by_group": current["by_group_bam"],
        "upcoming_subscriptions": facts["subscriptions"]["upcoming"],
        "missed_cycles": facts["subscriptions"]["missed_cycles"],
        "paid_this_month": facts["subscriptions"]["paid_this_month"],
    }


async def get_chart_data(
    session: AsyncSession, start: date, end: date, group_by: str
) -> dict:
    txs = await _all_transactions(session)
    window = [tx for tx in txs if _in_window(tx, start, end)]

    if group_by == "day":
        points = []
        day = start
        while day <= end:
            day_txs = [tx for tx in window if tx.occurred_at.date() == day]
            points.append(
                {
                    "date": str(day),
                    "expenses": _money(
                        sum(
                            (tx.amount_bam for tx in day_txs if tx.type == "expense"),
                            ZERO,
                        )
                    ),
                    "income": _money(
                        sum(
                            (tx.amount_bam for tx in day_txs if tx.type == "income"),
                            ZERO,
                        )
                    ),
                    "atm": _money(
                        sum(
                            (
                                tx.amount_bam
                                for tx in day_txs
                                if tx.type == "atm_withdrawal"
                            ),
                            ZERO,
                        )
                    ),
                }
            )
            day += timedelta(days=1)
        return {"group_by": "day", "points": points}

    categories = await _category_map(session)
    totals: dict[str, Decimal] = {}
    for tx in window:
        if tx.type == "income" and group_by != "category":
            continue
        category = categories.get(tx.category_id)
        if group_by == "category":
            if tx.type == "income":
                continue
            label = category.name if category else "Uncategorized"
        else:  # group
            label = category.group if category else "other"
        totals[label] = totals.get(label, ZERO) + tx.amount_bam
    points = [
        {"label": label, "value": _money(value)}
        for label, value in sorted(totals.items(), key=lambda kv: kv[1], reverse=True)
    ]
    if group_by == "category":
        points = points[:12]
    return {"group_by": group_by, "points": points}
