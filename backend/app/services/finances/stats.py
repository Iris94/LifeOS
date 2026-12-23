"""Every finance number, computed from the table: the page, the charts and
what agents are told. See docs/FINANCES_SPEC.md, section 3."""

import copy
import time
from collections import Counter, defaultdict
from collections.abc import Iterable
from datetime import date, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.finance_monthly_item import FinanceMonthlyItem
from app.models.finance_transaction import FinanceTransaction
from app.models.goal import Goal
from app.services.goals.goals import OPEN_STATUSES, monthly_needed
from app.services.finances.categories import UNSORTED, category_names
from app.services.finances.dates import (
    as_local,
    day_in_month,
    day_start,
    first_day,
    last_day,
    month_of,
)
from app.services.finances.months import ZERO, month_rows, next_period

SAVINGS_LABELS = {None: "Extra money", "planned": "Planned"}

# --- Response cache -------------------------------------------------
# Overview/cash-flow recompute from the full transaction set on every
# call (~0.5s warm). A cheap version probe (row counts + newest
# updated_at across the tables that feed the numbers) keys a short
# in-process cache: any write anywhere (form, SMS, cron) changes the
# version, so stale numbers cannot outlive the write that changed
# them — no cron precompute or explicit invalidation wiring needed.
_STATS_CACHE_TTL_SECONDS = 120.0
_STATS_CACHE: dict[tuple, tuple[float, Any]] = {}


async def _data_version(session: AsyncSession) -> str:
    try:
        # One round trip: counts + newest updated_at per source table.
        row = (
            await session.execute(
                text(
                    "SELECT "
                    "(SELECT count(*)::text || ':' || coalesce(max(updated_at)::text, '') FROM transactions) || '|' || "
                    "(SELECT count(*)::text || ':' || coalesce(max(updated_at)::text, '') FROM finance_monthly_items) || '|' || "
                    "(SELECT count(*)::text || ':' || coalesce(max(updated_at)::text, '') FROM goals)"
                )
            )
        ).scalar()
        return str(row)
    except Exception:
        # Version probe unavailable (e.g. fake sessions in tests):
        # fall back to a unique version so every call recomputes.
        return f"uncached-{time.monotonic_ns()}"


async def _cached_stats(key: tuple, producer) -> Any:
    version = key[-1]
    cache_key = key
    now = time.monotonic()
    hit = _STATS_CACHE.get(cache_key)
    if hit is not None and now - hit[0] < _STATS_CACHE_TTL_SECONDS:
        return copy.deepcopy(hit[1])
    result = await producer()
    if len(_STATS_CACHE) > 64:
        _STATS_CACHE.clear()
    _STATS_CACHE[cache_key] = (now, copy.deepcopy(result))
    return result


def _sum(rows: Iterable[FinanceTransaction]) -> Decimal:
    return sum((row.amount_bam for row in rows), ZERO)


def category_label(row: FinanceTransaction, names: dict[UUID, str]) -> str:
    if row.type == "savings":
        return SAVINGS_LABELS.get(row.kind, "Extra money")
    return names.get(row.category_id, UNSORTED) if row.category_id else UNSORTED


async def _repeating_items(session: AsyncSession) -> dict[UUID, FinanceMonthlyItem]:
    result = await session.execute(select(FinanceMonthlyItem))
    return {item.id: item for item in result.scalars().all()}


async def yearly_items(session: AsyncSession) -> list[dict]:
    """What repeats once a year and when it is next due, the nearest first.
    A row exists only in its month, so the rest of the year shows these."""
    items = [
        {
            "id": item.id,
            "type": item.type,
            "kind": item.kind,
            "title": item.title,
            "amount": float(item.amount_bam),
            "next_due": day_in_month(next_period(item), item.day),
        }
        for item in (await _repeating_items(session)).values()
        if item.is_active and item.cadence == "yearly"
    ]
    return sorted(items, key=lambda item: (item["next_due"], item["title"]))


async def transactions_out(
    session: AsyncSession, rows: list[FinanceTransaction]
) -> list[dict]:
    names = await category_names(session)
    items = await _repeating_items(session)

    def repeating(row: FinanceTransaction) -> dict:
        item = items.get(row.monthly_id) if row.monthly_id else None
        return {
            "repeats": item is not None and item.is_active,
            "cadence": item.cadence if item is not None else None,
        }

    return [
        {
            "id": row.id,
            "type": row.type,
            "kind": row.kind,
            "status": row.status,
            "title": row.title,
            "notes": row.notes,
            "amount": float(row.amount_bam),
            "at": as_local(row.occurred_at).strftime("%Y-%m-%dT%H:%M"),
            "category_id": row.category_id,
            "category": category_label(row, names),
            "monthly_id": row.monthly_id,
            "period_month": row.period_month,
            "domain": row.domain,
            "extra_domains": list(row.extra_domains or []),
            "project_id": row.project_id,
            "closes_month": row.closes_month,
            **repeating(row),
            "source": row.source,
        }
        for row in rows
    ]


async def list_month(
    session: AsyncSession, month: str, search: str, limit: int, offset: int
) -> dict:
    """One month of the table, newest first. A month is small enough to
    search in memory, over the same text the user sees."""
    items = await transactions_out(session, (await month_rows(session, month))[::-1])
    needle = search.strip().lower()
    if needle:
        items = [
            item
            for item in items
            if needle in f"{item['title']} {item['category']} {item['notes']}".lower()
        ]
    return {"items": items[offset : offset + limit], "total": len(items)}


async def overdue_rows(session: AsyncSession, month: str) -> list[FinanceTransaction]:
    """Still expected from earlier months, so still owed (or still to come)."""
    result = await session.execute(
        select(FinanceTransaction)
        .where(
            FinanceTransaction.status == "expected",
            FinanceTransaction.type != "savings",
            FinanceTransaction.occurred_at < day_start(first_day(month)),
        )
        .order_by(FinanceTransaction.occurred_at)
    )
    return list(result.scalars().all())


def month_facts(rows: list[FinanceTransaction]) -> dict[str, Decimal]:
    def pick(type_: str, status: str) -> Decimal:
        return _sum(row for row in rows if row.type == type_ and row.status == status)

    received = pick("income", "completed")
    spent = pick("expense", "completed")
    reserved = pick("expense", "expected")
    set_aside = _sum(
        row
        for row in rows
        if row.type == "savings" and row.kind == "planned" and row.status != "skipped"
    )
    return {
        "received": received,
        "expected_income": pick("income", "expected"),
        "spent": spent,
        "reserved": reserved,
        "set_aside": set_aside,
        "available": received - spent - reserved - set_aside,
        "in_hand": received - spent,
    }


def _by_category(
    rows: Iterable[FinanceTransaction], type_: str, names: dict[UUID, str]
) -> list[dict]:
    """Completed money per category, biggest first."""
    totals: dict[str, Decimal] = defaultdict(lambda: ZERO)
    for row in rows:
        if row.type == type_ and row.status == "completed":
            totals[category_label(row, names)] += row.amount_bam
    return [
        {"category": name, "amount": amount}
        for name, amount in sorted(totals.items(), key=lambda item: (-item[1], item[0]))
    ]


async def get_overview(session: AsyncSession, today: date) -> dict:
    version = await _data_version(session)
    return await _cached_stats(
        ("overview", month_of(today), version),
        lambda: _get_overview_uncached(session, today),
    )


async def _get_overview_uncached(session: AsyncSession, today: date) -> dict:
    month = month_of(today)
    this_month = await month_rows(session, month)
    rows = await overdue_rows(session, month) + this_month
    names = await category_names(session)
    saved = await session.execute(
        select(FinanceTransaction).where(
            FinanceTransaction.type == "savings", FinanceTransaction.status == "completed"
        )
    )
    # Monthly rows are listed one by one, so the totals leave them out:
    # together they make the month without counting anything twice.
    # Domain-tagged rows are excluded from the category totals too —
    # they are grouped per domain in ``domain_rows`` instead.
    one_off = [
        row
        for row in rows
        if row.monthly_id is None and row.domain is None and not row.extra_domains
    ]
    return {
        "month": month,
        "facts": month_facts(rows),
        "income": _by_category(one_off, "income", names),
        "expenses": _by_category(one_off, "expense", names),
        "savings_total": _sum(saved.scalars().all()),
        "savings_planned": await transactions_out(
            session,
            [r for r in this_month if r.type == "savings" and r.kind == "planned" and r.status == "expected"],
        ),
        "monthly": await transactions_out(
            session,
            [
                row
                for row in rows
                if row.monthly_id is not None
                or (row.kind == "planned" and row.type != "savings")
            ],
        ),
        "yearly": await yearly_items(session),
        "domain_rows": await transactions_out(
            session,
            [
                row
                for row in rows
                if (row.domain is not None or row.extra_domains)
                and row.status != "skipped"
            ],
        ),
    }


async def _rows_between(
    session: AsyncSession, start: date, end: date
) -> list[FinanceTransaction]:
    result = await session.execute(
        select(FinanceTransaction)
        .where(
            FinanceTransaction.occurred_at >= day_start(start),
            FinanceTransaction.occurred_at < day_start(end + timedelta(days=1)),
            FinanceTransaction.status == "completed",
        )
        .order_by(FinanceTransaction.occurred_at)
    )
    return list(result.scalars().all())


async def get_cash_flow(session: AsyncSession, today: date, days: int) -> list[dict]:
    version = await _data_version(session)
    return await _cached_stats(
        ("cashflow", today.isoformat(), days, version),
        lambda: _get_cash_flow_uncached(session, today, days),
    )


async def _get_cash_flow_uncached(
    session: AsyncSession, today: date, days: int
) -> list[dict]:
    """Completed income and expenses per local day, ending today."""
    start = today - timedelta(days=days - 1)
    totals: dict[date, dict[str, Decimal]] = defaultdict(lambda: defaultdict(lambda: ZERO))
    for row in await _rows_between(session, start, today):
        totals[as_local(row.occurred_at).date()][row.type] += row.amount_bam
    return [
        {"date": day, "income": totals[day]["income"], "expense": totals[day]["expense"]}
        for day in (start + timedelta(days=offset) for offset in range(days))
    ]


async def collect_finance_facts(
    session: AsyncSession, start: date, end: date, previous_start: date, previous_end: date
) -> dict:
    """What a review is allowed to talk about."""
    names = await category_names(session)

    async def window(first: date, last: date) -> tuple[dict, list[FinanceTransaction]]:
        rows = [row for row in await _rows_between(session, first, last) if row.type != "savings"]
        income = _sum(row for row in rows if row.type == "income")
        spent = _sum(row for row in rows if row.type == "expense")
        titles = Counter(row.title for row in rows if row.type == "expense")
        return {
            "period": {"start": str(first), "end": str(last)},
            "transactions": len(rows),
            "income_bam": float(income),
            "spent_bam": float(spent),
            "difference_bam": float(income - spent),
            "income_by_category_bam": _totals(rows, "income", names),
            "spent_by_category_bam": _totals(rows, "expense", names),
            "most_frequent_expenses": [
                {"title": title, "count": count} for title, count in titles.most_common(10)
            ],
        }, rows

    current, rows = await window(start, end)
    previous, _ = await window(previous_start, previous_end)
    month = month_of(end)
    in_month = await overdue_rows(session, month) + await month_rows(session, month)
    goal_rows = list(
        (
            await session.execute(
                select(Goal)
                .where(Goal.status.in_(OPEN_STATUSES))
                .order_by(Goal.target_date)
            )
        ).scalars().all()
    )
    return {
        "current": current,
        "previous": previous,
        "month": {
            "month": month,
            "days_left": (last_day(month) - end).days,
            **{f"{key}_bam": float(value) for key, value in month_facts(in_month).items()},
        },
        "unpaid_monthly": [
            {
                "title": row.title,
                "type": row.type,
                "kind": row.kind,
                "due": str(as_local(row.occurred_at).date()),
                "amount_bam": float(row.amount_bam),
            }
            for row in in_month
            if row.monthly_id is not None and row.status == "expected"
        ],
        "yearly_costs_and_income": [
            {
                "title": item["title"],
                "type": item["type"],
                "next_due": str(item["next_due"]),
                "amount_bam": item["amount"],
            }
            for item in await yearly_items(session)
        ],
        "goals": [
            {
                "title": goal.title,
                "domain": goal.domain,
                "status": goal.status,
                "target_date": str(goal.target_date) if goal.target_date else None,
                "target_amount_bam": (
                    float(goal.target_amount_bam) if goal.target_amount_bam is not None else None
                ),
                "monthly_needed_bam": (
                    float(needed) if (needed := monthly_needed(goal, end)) is not None else None
                ),
                "finance_note": goal.finance_note,
            }
            for goal in goal_rows
        ],
        "transactions": [
            {
                "date": str(as_local(row.occurred_at).date()),
                "type": row.type,
                "title": row.title,
                "amount_bam": float(row.amount_bam),
                "category": category_label(row, names),
                "notes": row.notes[:300],
            }
            for row in rows[::-1][:60]
        ],
    }


def _totals(
    rows: list[FinanceTransaction], type_: str, names: dict[UUID, str]
) -> dict[str, float]:
    return {item["category"]: float(item["amount"]) for item in _by_category(rows, type_, names)}
