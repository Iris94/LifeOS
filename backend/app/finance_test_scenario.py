"""Sample finance data for trying the page out (development only).

Two past months and the current one, written through the same services the
API uses, so expected rows and savings appear by themselves. Every row made
here starts its notes with [TEST]; cleanup finds them by that and leaves
everything else alone.

    python -m app.finance_test_scenario seed --apply
    python -m app.finance_test_scenario cleanup --apply
"""

import argparse
import asyncio
from datetime import datetime, time
from decimal import Decimal

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import async_session_factory
from app.models.agent_proposal import AgentProposal
from app.models.finance_monthly_item import FinanceMonthlyItem
from app.models.finance_transaction import FinanceTransaction
from app.services.finances.categories import list_categories, title_key
from app.services.finances.dates import (
    LOCAL_TZ,
    as_local,
    day_in_month,
    local_today,
    month_of,
    shift_month,
)
from app.services.finances.months import closing_rows, sync_closings
from app.services.finances.questions import KIND
from app.services.finances.transactions import create_transaction, repeat_monthly, set_status

MARKER = "[TEST]"

# (type, title, amount, day, category; None = left for the agent to sort)
TWO_MONTHS_AGO = [
    ("income", "Plata", "2300.00", 5, "Salary"),
    ("expense", "Kirija", "500.00", 5, "Home & Bills"),
    ("expense", "Bingo", "318.40", 9, "Groceries"),
    ("expense", "Petrol", "140.00", 12, "Fuel"),
    ("expense", "Zimska jakna", "229.90", 17, "Shopping"),
    ("expense", "Restoran Park", "84.50", 24, "Food & Drinks"),
]
LAST_MONTH = [
    ("income", "Freelance web stranica", "450.00", 18, "Side hustle"),
    ("income", "Pozajmica od brata", "200.00", 21, "Loan"),
    ("expense", "Bingo", "112.35", 4, "Groceries"),
    ("expense", "Konzum", "68.20", 11, "Groceries"),
    ("expense", "Bingo", "94.10", 19, "Groceries"),
    ("expense", "Petrol", "90.00", 7, "Fuel"),
    ("expense", "Hifa", "80.00", 22, "Fuel"),
    ("expense", "Restoran Park", "62.00", 14, "Food & Drinks"),
    ("expense", "Pekara", "12.40", 16, "Food & Drinks"),
    ("expense", "Kino", "24.00", 15, "Entertainment"),
    ("expense", "Apoteka", "31.70", 13, "Health"),
    ("expense", "Patike", "159.00", 25, "Shopping"),
]
THIS_MONTH = [
    ("income", "Freelance logo", "350.00", 11, "Side hustle"),
    ("income", "Prodaja starog bicikla", "180.00", 13, "Side hustle"),
    ("expense", "Bingo", "104.60", 2, "Groceries"),
    ("expense", "Konzum", "57.85", 6, "Groceries"),
    ("expense", "Bingo", "88.15", 12, "Groceries"),
    ("expense", "Pijaca", "34.00", 14, "Groceries"),
    ("expense", "Petrol", "95.00", 4, "Fuel"),
    ("expense", "Hifa", "70.00", 15, "Fuel"),
    ("expense", "Restoran Park", "73.50", 5, "Food & Drinks"),
    ("expense", "Pekara", "9.80", 8, "Food & Drinks"),
    ("expense", "Kafana", "41.20", 13, "Food & Drinks"),
    ("expense", "Kino", "26.00", 7, "Entertainment"),
    ("expense", "Steam igrica", "49.99", 14, "Entertainment"),
    ("expense", "Apoteka", "18.90", 3, "Health"),
    ("expense", "Stomatolog", "80.00", 10, "Health"),
    ("expense", "Pokloni", "135.00", 15, "Shopping"),
    ("expense", "Majstor za bojler", "60.00", 9, "Home & Bills"),
    ("expense", "POS 8841", "12.00", 11, None),
    ("expense", "Uplatnica 4471", "45.00", 12, None),
]
# (type, title, amount, day, category, kind, already settled this month)
MONTHLY = [
    ("income", "Plata", "2400.00", 5, "Salary", "subscription", True),
    ("income", "Najam garaze", "150.00", 10, "Side hustle", "subscription", False),
    ("expense", "Teretana", "60.00", 3, "Health", "subscription", True),
    ("expense", "Netflix", "25.90", 8, "Entertainment", "subscription", True),
    ("expense", "Telemach internet", "49.90", 10, "Home & Bills", "subscription", True),
    ("expense", "Spotify", "9.99", 19, "Entertainment", "subscription", False),
    ("expense", "iCloud", "5.90", 20, "Entertainment", "subscription", False),
    ("expense", "Kirija", "500.00", 5, "Home & Bills", "recurring", True),
    ("expense", "Telefon", "35.00", 14, "Home & Bills", "recurring", True),
    ("expense", "Struja", "87.40", 16, "Home & Bills", "recurring", False),
    ("expense", "Voda", "22.30", 18, "Home & Bills", "recurring", False),
]
PLANNED_SAVINGS = ("Ljetovanje", "200.00", 28)


def _at(month: str, day: int, hour: int = 12) -> datetime:
    return datetime.combine(day_in_month(month, day), time(hour), tzinfo=LOCAL_TZ)


async def _marked(session: AsyncSession) -> list[FinanceTransaction]:
    result = await session.execute(
        select(FinanceTransaction).where(FinanceTransaction.notes.startswith(MARKER, autoescape=True))
    )
    return list(result.scalars().all())


async def seed(session: AsyncSession, *, apply: bool) -> None:
    if await _marked(session):
        print("Test data is already there. Run cleanup first.")
        return
    today = local_today()
    month = month_of(today)
    previous = shift_month(month, -1)
    plan = [
        (shift_month(month, -2), TWO_MONTHS_AGO),
        (previous, LAST_MONTH),
        (month, THIS_MONTH),
    ]
    print(f"Months {plan[0][0]} to {month}, {len(MONTHLY)} monthly items.")
    if not apply:
        print("Nothing written; add --apply.")
        return
    category_ids = {(c.type, c.name): c.id for c in await list_categories(session)}

    async def add(type_: str, title: str, amount: str, at: datetime, category: str | None):
        row = await create_transaction(
            session, type_=type_, title=title, amount=Decimal(amount), at=at, notes=MARKER
        )
        if category is not None:
            row.category_id = category_ids[(type_, category)]
            await session.commit()
        return row

    for period, rows in plan:
        for type_, title, amount, day, category in rows:
            at = _at(period, day)
            if at.date() <= today:
                await add(type_, title, amount, at, category)

    for type_, title, amount, day, category, kind, settled in MONTHLY:
        first = await add(type_, title, amount, _at(previous, day, 9), category)
        await repeat_monthly(session, first.id, kind, today)
        due = _at(month, day, 9)
        if settled and due.date() <= today:
            result = await session.execute(
                select(FinanceTransaction).where(
                    FinanceTransaction.monthly_id == first.monthly_id,
                    FinanceTransaction.period_month == month,
                )
            )
            await set_status(session, result.scalar_one().id, "completed", at=due)

    title, amount, day = PLANNED_SAVINGS
    session.add(
        FinanceTransaction(
            type="savings",
            kind="planned",
            status="expected",
            title=title,
            notes=MARKER,
            amount_bam=Decimal(amount),
            occurred_at=_at(month, day),
            category_locked=False,
            source="system",
        )
    )
    await session.commit()
    print("Done.")


async def cleanup(session: AsyncSession, *, apply: bool) -> None:
    marked = await _marked(session)
    item_ids = {row.monthly_id for row in marked if row.monthly_id}
    result = await session.execute(
        select(FinanceTransaction).where(FinanceTransaction.monthly_id.in_(item_ids))
    )
    rows = {row.id: row for row in [*marked, *result.scalars().all()]}
    months = {month_of(as_local(row.occurred_at)) for row in rows.values()}
    print(f"{len(rows)} transactions and {len(item_ids)} monthly items.")
    if not apply:
        print("Nothing deleted; add --apply.")
        return
    titles = {title_key(row.title) for row in rows.values()}
    await session.execute(
        delete(FinanceTransaction).where(FinanceTransaction.id.in_(list(rows)))
    )
    await session.execute(delete(FinanceMonthlyItem).where(FinanceMonthlyItem.id.in_(item_ids)))
    await session.flush()

    # Savings of a month that held only test data go with it, even if their
    # amount was corrected while testing.
    closings = await closing_rows(session)
    first_real = None
    for row in (await session.execute(select(FinanceTransaction))).scalars().all():
        if row.type != "savings" and row.status == "completed":
            period = month_of(as_local(row.occurred_at))
            first_real = min(first_real or period, period)
    for month, row in closings.items():
        if first_real is None or month < first_real:
            rows[row.id] = row
            await session.delete(row)
    await session.flush()
    await sync_closings(session, months)

    gone = {str(row_id) for row_id in rows}
    result = await session.execute(select(AgentProposal).where(AgentProposal.kind == KIND))
    for proposal in result.scalars().all():
        payload = proposal.payload
        if payload.get("transaction_id") in gone or title_key(payload.get("title", "")) in titles:
            await session.delete(proposal)
    await session.commit()
    print("Done.")


async def _main(mode: str, apply: bool) -> None:
    async with async_session_factory() as session:
        await (seed if mode == "seed" else cleanup)(session, apply=apply)


def main() -> None:
    parser = argparse.ArgumentParser(prog="app.finance_test_scenario", description=__doc__)
    parser.add_argument("mode", choices=["seed", "cleanup"])
    parser.add_argument("--apply", action="store_true", help="really write to the database")
    args = parser.parse_args()
    asyncio.run(_main(args.mode, args.apply))


if __name__ == "__main__":
    main()
