import asyncio
from datetime import date
from decimal import Decimal

from app.models.finance_monthly_item import FinanceMonthlyItem
from app.models.finance_transaction import FinanceTransaction
from app.models.schedule_event import ScheduleEvent
from app.services.finances.dates import local_today
from app.services.finances.links import create_due_schedule_expenses


def _connect(client, domain="body"):
    response = client.put(f"/api/finances/links/{domain}", json={"connected": True})
    assert response.status_code == 200
    return response


def test_links_default_disconnected_and_toggle(client):
    listed = client.get("/api/finances/links")
    assert listed.status_code == 200
    by_domain = {row["domain"]: row["connected"] for row in listed.json()}
    assert by_domain == {"body": False, "goals": False, "car": False, "schedule": False}

    _connect(client, "body")
    listed = client.get("/api/finances/links").json()
    assert next(row for row in listed if row["domain"] == "body")["connected"] is True


def test_domain_entry_requires_connection(client):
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
    assert response.status_code == 422


def test_domain_entry_planned_and_recurring_land_in_the_table(client, fake_session):
    _connect(client, "body")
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
    _connect(client, "car")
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
    _connect(client, "schedule")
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
