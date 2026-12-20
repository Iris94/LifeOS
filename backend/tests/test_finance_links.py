import asyncio
from datetime import date
from decimal import Decimal

from app.models.finance_monthly_item import FinanceMonthlyItem
from app.models.finance_transaction import FinanceTransaction
from app.models.goal import Goal
from app.models.schedule_event import ScheduleEvent
from app.services.finances.dates import local_today
from app.services.finances.links import create_due_schedule_expenses, create_monthly_goal_savings
from app.services.goals.goals import attach_saved_this_month


def test_domain_entry_needs_no_connection(client):
    response = client.post(
        "/api/finances/domain-entries",
        json={
            "domain": "body",
            "type": "expense",
            "title": "Gym membership",
            "amount": "50.00",
            "kind": "recurring",
        },
    )
    assert response.status_code == 201
    assert response.json()["domain"] == "body"


def test_domain_entry_planned_and_recurring_land_in_the_table(client, fake_session):
    today = local_today().isoformat()

    planned = client.post(
        "/api/finances/domain-entries",
        json={
            "domain": "body",
            "type": "expense",
            "title": "Protein powder",
            "amount": "80.00",
            "kind": "planned",
            "on_date": today,
            "notes": "From Body",
        },
    )
    assert planned.status_code == 201
    assert planned.json()["domain"] == "body"
    assert planned.json()["kind"] == "planned"

    recurring = client.post(
        "/api/finances/domain-entries",
        json={
            "domain": "body",
            "type": "expense",
            "title": "Gym membership",
            "amount": "50.00",
            "kind": "recurring",
            "on_date": today,
        },
    )
    assert recurring.status_code == 201
    assert recurring.json()["monthly_id"] is not None
    items = fake_session.store[FinanceMonthlyItem]
    assert len(items) == 1
    assert items[0].domain == "body"

    overview = client.get("/api/finances/overview").json()
    domain_titles = {row["title"] for row in overview["domain_rows"]}
    assert domain_titles == {"Protein powder", "Gym membership"}
    # Domain rows are not also in the category totals (counted once).
    assert all(t["category"] != "Gym membership" for t in overview["expenses"])


def test_future_planned_domain_entry_is_expected(client):
    future = (local_today().replace(day=28) ).isoformat()
    # Move one month ahead safely.
    import datetime as _dt

    base = local_today().replace(day=1)
    nxt = (base + _dt.timedelta(days=32)).replace(day=15)
    future = nxt.isoformat()

    created = client.post(
        "/api/finances/domain-entries",
        json={
            "domain": "car",
            "type": "expense",
            "title": "Registration",
            "amount": "250.00",
            "kind": "planned",
            "on_date": future,
            "notes": "Registration due",
        },
    )
    assert created.status_code == 201
    assert created.json()["status"] == "expected"
    assert created.json()["domain"] == "car"


def test_schedule_expense_created_once_when_due(client, fake_session):
    today = local_today()
    fake_session.add(
        ScheduleEvent(
            title="Registration",
            event_date=today,
            kind="deadline",
            yearly=False,
            remind_before_days=7,
            notes="",
            domain="car",
            amount_bam=Decimal("250.00"),
        )
    )

    async def run():
        first = await create_due_schedule_expenses(fake_session, today)
        second = await create_due_schedule_expenses(fake_session, today)
        return first, second

    first, second = asyncio.run(run())
    assert (first, second) == (1, 0)
    rows = [r for r in fake_session.store[FinanceTransaction] if r.domain == "car"]
    assert len(rows) == 1
    assert rows[0].kind == "planned"
    assert rows[0].status == "expected"


def test_list_domain_entries_by_domain_and_month(client):
    today = local_today().isoformat()
    client.post(
        "/api/finances/domain-entries",
        json={
            "domain": "body",
            "type": "expense",
            "title": "Protein powder",
            "amount": "80.00",
            "kind": "planned",
            "on_date": today,
        },
    )

    listed = client.get("/api/finances/domain-entries?domain=body")
    assert listed.status_code == 200
    rows = listed.json()
    assert [r["title"] for r in rows] == ["Protein powder"]
    assert rows[0]["domain"] == "body"

    other = client.get("/api/finances/domain-entries?domain=car")
    assert other.json() == []

    past = client.get("/api/finances/domain-entries?domain=body&month=2020-01")
    assert past.json() == []

    assert client.get("/api/finances/domain-entries?domain=body&month=2020-13").status_code == 422
    assert client.get("/api/finances/domain-entries?domain=nope").status_code == 422


def test_goal_savings_created_once_per_month_and_attached(client, fake_session):
    client.post(
        "/api/goals",
        json={
            "title": "Mum gift",
            "text": "Birthday present.",
            "domain": "goals",
            "target_date": "2027-02-20",
            "target_amount_bam": "100.00",
        },
    )
    client.post(
        "/api/goals",
        json={
            "title": "No amount goal",
            "text": "",
            "domain": None,
            "target_date": "2027-02-20",
            "target_amount_bam": None,
        },
    )
    goal = fake_session.store[Goal][0]

    async def run():
        dec = date(2026, 12, 18)
        first = await create_monthly_goal_savings(fake_session, dec)
        second = await create_monthly_goal_savings(fake_session, dec)
        await attach_saved_this_month(fake_session, [goal], today=dec)
        jan = await create_monthly_goal_savings(fake_session, date(2027, 1, 10))
        return first, second, jan

    first, second, jan = asyncio.run(run())
    # Dec 2026 -> Feb 2027 inclusive is 3 months: 100 / 3 = 33.33.
    assert (first, second, jan) == (1, 0, 1)
    rows = [r for r in fake_session.store[FinanceTransaction] if r.domain == "goals"]
    assert len(rows) == 2
    dec_row = next(r for r in rows if "2026-12" in (r.notes or ""))
    assert dec_row.type == "savings"
    assert dec_row.kind == "planned"
    assert dec_row.status == "expected"
    assert dec_row.source == "system"
    assert dec_row.amount_bam == Decimal("33.33")
    assert f"[goal:{goal.id}:2026-12]" in dec_row.notes
    assert goal.saved_this_month_bam == Decimal("33.33")


def test_transaction_domain_tag_create_patch_and_clear(client):
    created = client.post(
        "/api/finances/transactions",
        json={
            "type": "expense",
            "title": "Gym membership",
            "amount": "50.00",
            "at": f"{local_today().isoformat()}T12:00",
            "domain": "body",
        },
    )
    assert created.status_code == 201
    assert created.json()["domain"] == "body"
    tx_id = created.json()["id"]

    retagged = client.patch(f"/api/finances/transactions/{tx_id}", json={"domain": "goals"})
    assert retagged.status_code == 200
    assert retagged.json()["domain"] == "goals"

    cleared = client.patch(f"/api/finances/transactions/{tx_id}", json={"domain": None})
    assert cleared.status_code == 200
    assert cleared.json()["domain"] is None
