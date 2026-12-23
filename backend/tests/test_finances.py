import asyncio
import json
from datetime import date, datetime
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest

import app.api.finances as finances_api
import app.api.webhooks as webhooks_module
import app.services.finances.reviews as reviews_module
import app.services.finances.sorting as sorting_module
import app.services.finances.transactions as transactions_module
from app.models.agent import Agent
from app.models.agent_proposal import AgentProposal
from app.models.agent_report import AgentReport
from app.models.ai_provider import AiProvider
from app.models.domain_document import DomainDocument
from app.models.finance_category import FinanceCategory
from app.models.finance_transaction import FinanceTransaction
from app.models.job_run import JobRun
from app.services.finances.ingest import ingest_sms
from app.services.finances.sms_parser import parse_sms
from app.services.jobs import run_due_jobs, run_job

CATEGORIES = (
    ("expense", "Groceries"),
    ("expense", "Entertainment"),
    ("expense", "Fuel"),
    ("income", "Salary"),
)


@pytest.fixture
def today(monkeypatch):
    """Moves the finance calendar: today(2027, 2, 1)."""

    def travel(year: int, month: int, day: int) -> date:
        value = date(year, month, day)
        for module in (finances_api, transactions_module):
            monkeypatch.setattr(module, "local_today", lambda: value)
        return value

    travel(2027, 1, 15)
    return travel


@pytest.fixture
def finances(client, fake_session, today):
    for type_, name in CATEGORIES:
        fake_session.add(FinanceCategory(type=type_, name=name))
    return Api(client)


class Api:
    def __init__(self, client):
        self.client = client

    def add(self, type_: str, title: str, amount, at: str, notes: str = "") -> dict:
        response = self.client.post(
            "/api/finances/transactions",
            json={"type": type_, "title": title, "amount": amount, "at": at, "notes": notes},
        )
        assert response.status_code == 201, response.text
        return response.json()

    def patch(self, id_: str, **changes):
        return self.client.patch(f"/api/finances/transactions/{id_}", json=changes)

    def repeat(self, id_: str, kind: str, **more) -> dict:
        response = self.client.post(
            f"/api/finances/transactions/{id_}/repeat", json={"kind": kind, **more}
        )
        assert response.status_code == 200, response.text
        return response.json()

    def status(self, id_: str, status: str, at: str | None = None) -> dict:
        response = self.client.post(
            f"/api/finances/transactions/{id_}/status", json={"status": status, "at": at}
        )
        assert response.status_code == 200, response.text
        return response.json()

    def overview(self) -> dict:
        response = self.client.get("/api/finances/overview")
        assert response.status_code == 200, response.text
        return response.json()

    def month(self, month: str, **params) -> list[dict]:
        response = self.client.get(
            "/api/finances/transactions", params={"month": month, **params}
        )
        assert response.status_code == 200, response.text
        return response.json()["items"]

    def categories(self) -> dict[str, str]:
        rows = self.client.get("/api/finances/categories").json()
        return {row["name"]: row["id"] for row in rows}


class FakeEngine:
    """Answers each task with the reply the test prepared."""

    calls: list[dict] = []
    replies: dict[str, dict] = {}

    def __init__(self, session):
        pass

    async def run_agent(
        self, slug, input_data, triggered_by, parent_run_id=None, task=None, json_mode=False
    ):
        type(self).calls.append({"task": task, "input": input_data})
        return SimpleNamespace(
            id=uuid4(), output_data={"result": json.dumps(type(self).replies[task])}
        )


@pytest.fixture
def agent(fake_session, monkeypatch):
    FakeEngine.calls = []
    FakeEngine.replies = {
        "finance_sort": {"assignments": []},
        "finance_review": {
            "section_md": "Income covered expenses.",
            "summary": "Stable.",
            "current_state": "Positive.",
            "priority": 3,
            "title": "Finance review",
        },
    }
    monkeypatch.setattr(reviews_module, "AgentEngine", FakeEngine)
    monkeypatch.setattr(sorting_module, "AgentEngine", FakeEngine)
    provider = AiProvider(
        name="P",
        base_url="https://example.invalid/v1",
        api_key_encrypted="x",
        default_model="m",
        is_active=True,
    )
    fake_session.add(provider)
    fake_session.add(
        Agent(
            slug="finance",
            name="Finance",
            role="worker",
            domain="finances",
            instructions="Analyse money facts only.",
            provider_id=provider.id,
            allowed_tools=[],
            is_active=True,
        )
    )
    return FakeEngine


def run_daily(fake_session, day: date) -> JobRun:
    return asyncio.run(
        run_job(fake_session, domain="finances", cadence="daily", as_of=day, force=True)
    )


# --- The calculation ---


def test_paying_a_monthly_item_moves_money_but_not_what_is_available(finances, today):
    """The example from docs/FINANCES_SPEC.md, section 3."""
    spotify = finances.add("expense", "Spotify", 20, "2027-01-10T08:00")
    loan = finances.add("expense", "Loan", 480, "2027-01-12T08:00")
    finances.repeat(spotify["id"], "subscription")
    finances.repeat(loan["id"], "recurring")

    today(2027, 2, 1)
    facts = finances.overview()["facts"]
    assert (facts["reserved"], facts["available"]) == (500, -500)

    finances.add("income", "Salary", 2000, "2027-02-01T09:00")
    facts = finances.overview()["facts"]
    assert (facts["in_hand"], facts["available"]) == (2000, 1500)

    expected = next(r for r in finances.month("2027-02") if r["title"] == "Spotify")
    finances.status(expected["id"], "completed", at="2027-02-01T10:00")
    facts = finances.overview()["facts"]
    assert (facts["in_hand"], facts["reserved"], facts["available"]) == (1980, 480, 1500)


def test_expected_income_is_shown_but_not_available(finances, today):
    salary = finances.add("income", "Salary", 2000, "2027-01-05T09:00")
    finances.repeat(salary["id"], "subscription")
    today(2027, 2, 1)
    facts = finances.overview()["facts"]
    assert facts["expected_income"] == 2000
    assert facts["available"] == 0


def test_salary_is_stored_net_and_repeats_net(finances, today):
    # TEMPORARY hidden deduction (months.HIDDEN_SALARY_DEDUCTION_KM): a
    # "Plata" income row is stored 151.56 smaller, with no other trace.
    salary = finances.add("income", "Plata", 2000, "2027-01-05T09:00")
    row = next(r for r in finances.month("2027-01") if r["title"] == "Plata")
    assert row["amount"] == 1848.44
    finances.repeat(salary["id"], "subscription")
    today(2027, 2, 1)
    expected = next(r for r in finances.month("2027-02") if r["title"] == "Plata")
    assert expected["amount"] == 1848.44


def test_amounts_add_up_without_rounding_noise(finances):
    for _ in range(3):
        finances.add("expense", "Coffee", 0.1, "2027-01-10T08:00")
    assert finances.overview()["facts"]["spent"] == 0.3


def test_cash_flow_counts_local_days(finances, client):
    # 00:30 local on the 15th is still the 14th in UTC.
    finances.add("expense", "Taxi", 12, "2027-01-15T00:30")
    points = client.get("/api/finances/cash-flow", params={"days": "7"}).json()
    assert len(points) == 7
    assert points[-1] == {"date": "2027-01-15", "income": 0, "expense": 12}


# --- The table ---


def test_table_shows_one_local_month_and_searches_what_is_visible(finances, today):
    today(2027, 2, 2)
    finances.add("expense", "Midnight taxi", 12, "2027-02-01T00:30", notes="airport")
    finances.add("expense", "Bingo", 40, "2027-01-31T23:30")
    assert [r["title"] for r in finances.month("2027-02") if r["type"] != "savings"] == ["Midnight taxi"]
    assert [r["at"] for r in finances.month("2027-01")] == ["2027-01-31T23:30"]
    assert len(finances.month("2027-02", search="AIRPORT")) == 1
    assert finances.month("2027-02", search="bingo") == []


@pytest.mark.parametrize(
    "bad",
    [
        {"amount": 0},
        {"amount": -5},
        {"amount": 1.234},
        {"title": "   "},
        {"type": "savings"},
        {"at": "2027-01-16T08:00"},
    ],
)
def test_impossible_entries_are_refused(finances, client, bad):
    body = {"type": "expense", "title": "Bingo", "amount": 5, "at": "2027-01-10T08:00", **bad}
    assert client.post("/api/finances/transactions", json=body).status_code == 422


def test_corrected_category_is_the_rule_for_the_title(finances):
    first = finances.add("expense", "Bingo", 40, "2027-01-10T08:00")
    assert first["category"] == "Other"
    groceries = finances.categories()["Groceries"]
    assert finances.patch(first["id"], category_id=groceries).json()["category"] == "Groceries"
    assert finances.add("expense", "BINGO", 10, "2027-01-11T08:00")["category"] == "Groceries"


def test_category_must_belong_to_the_type(finances):
    row = finances.add("expense", "Bingo", 40, "2027-01-10T08:00")
    salary = finances.categories()["Salary"]
    assert finances.patch(row["id"], category_id=salary).status_code == 422
    finances.patch(row["id"], category_id=finances.categories()["Fuel"])
    assert finances.patch(row["id"], type="income").json()["category"] == "Other"


# --- Monthly items ---


def test_expected_rows_catch_up_once_and_take_the_last_real_amount(finances, today):
    row = finances.add("expense", "Internet", 45, "2027-01-14T08:00")
    finances.repeat(row["id"], "subscription")
    finances.patch(row["id"], amount=49.5)

    today(2027, 3, 5)  # The computer was off the whole of February.
    finances.overview()
    finances.overview()
    for month in ("2027-02", "2027-03"):
        (expected,) = [r for r in finances.month(month) if r["title"] == "Internet"]
        assert (expected["status"], expected["amount"]) == ("expected", 49.5)
        assert expected["at"] == f"{month}-14T12:00"
    # February is still owed, so both months are reserved.
    assert finances.overview()["facts"]["reserved"] == 99


def test_day_31_fits_shorter_months(finances, today):
    today(2027, 1, 31)
    row = finances.add("expense", "Rent", 300, "2027-01-31T08:00")
    finances.repeat(row["id"], "recurring")
    today(2027, 2, 1)
    (expected,) = [r for r in finances.month("2027-02") if r["title"] == "Rent"]
    assert expected["at"].startswith("2027-02-28")


def test_wrong_click_can_be_undone_and_deleted_rows_stay_gone(finances, today):
    row = finances.add("expense", "Netflix", 18, "2027-01-14T08:00")
    finances.repeat(row["id"], "subscription")
    today(2027, 2, 20)
    (expected,) = [r for r in finances.month("2027-02") if r["title"] == "Netflix"]
    paid = finances.status(expected["id"], "completed", at="2027-02-19T10:00")
    assert paid["at"] == "2027-02-19T10:00"
    undone = finances.status(expected["id"], "expected")
    assert (undone["status"], undone["at"]) == ("expected", "2027-02-14T12:00")

    finances.client.delete(f"/api/finances/transactions/{expected['id']}")
    finances.overview()
    assert all(r["title"] != "Netflix" for r in finances.month("2027-02"))


def test_stopped_item_frees_this_month_and_can_start_again(finances, client, today):
    row = finances.repeat(
        finances.add("expense", "Netflix", 18, "2027-01-14T08:00")["id"], "subscription"
    )
    today(2027, 2, 1)
    assert finances.overview()["facts"]["reserved"] == 18
    assert client.delete(f"/api/finances/monthly/{row['monthly_id']}").status_code == 204
    assert finances.overview()["facts"]["reserved"] == 0
    today(2027, 3, 1)
    assert finances.overview()["monthly"] == []

    finances.repeat(row["id"], "recurring")
    (again,) = finances.overview()["monthly"]
    assert (again["kind"], again["period_month"]) == ("recurring", "2027-03")


def test_an_old_payment_made_monthly_owes_nothing_for_the_months_between(finances, today):
    row = finances.add("expense", "Gym", 50, "2027-01-10T08:00")
    today(2027, 4, 1)
    finances.repeat(row["id"], "subscription")
    assert finances.overview()["facts"]["reserved"] == 50


# --- Yearly items ---


def yearly(finances) -> list[tuple]:
    return [(i["title"], i["amount"], i["next_due"]) for i in finances.overview()["yearly"]]


def test_yearly_item_waits_a_year_and_takes_the_last_real_amount(finances, today):
    today(2027, 3, 10)
    row = finances.add("expense", "Car insurance", 400, "2027-03-10T08:00")
    assert finances.repeat(row["id"], "recurring", cadence="yearly")["cadence"] == "yearly"
    finances.patch(row["id"], amount=420)
    assert yearly(finances) == [("Car insurance", 420, "2028-03-10")]

    today(2028, 2, 28)
    assert finances.overview()["facts"]["reserved"] == 0
    assert all(r["title"] != "Car insurance" for r in finances.month("2028-02"))

    today(2028, 3, 1)
    finances.overview()
    overview = finances.overview()
    assert overview["facts"]["reserved"] == 420
    (due,) = [r for r in overview["monthly"] if r["title"] == "Car insurance"]
    assert (due["status"], due["cadence"], due["at"]) == ("expected", "yearly", "2028-03-10T12:00")
    finances.status(due["id"], "completed", at="2028-03-01T08:00")
    finances.patch(due["id"], amount=450)
    assert yearly(finances) == [("Car insurance", 450, "2029-03-10")]


def test_an_old_payment_made_yearly_is_due_on_its_next_anniversary(finances, today):
    later = finances.add("expense", "Hosting", 90, "2027-01-12T08:00")
    today(2029, 6, 1)
    finances.repeat(later["id"], "subscription", cadence="yearly")
    assert finances.overview()["facts"]["reserved"] == 0
    assert yearly(finances) == [("Hosting", 90, "2030-01-12")]


def test_stopping_a_yearly_item_keeps_what_is_still_owed(finances, client, today):
    row = finances.add("expense", "Membership", 60, "2027-01-10T08:00")
    item = finances.repeat(row["id"], "recurring", cadence="yearly")["monthly_id"]
    today(2028, 1, 5)
    finances.overview()
    today(2028, 3, 5)
    assert client.delete(f"/api/finances/monthly/{item}").status_code == 204
    assert finances.overview()["facts"]["reserved"] == 60
    assert yearly(finances) == []


# --- Closing a month ---


def savings_rows(fake_session) -> list[tuple]:
    rows = [r for r in fake_session.store[FinanceTransaction] if r.type == "savings"]
    return [(r.title, float(r.amount_bam)) for r in sorted(rows, key=lambda r: r.occurred_at)]


def test_category_totals_leave_monthly_rows_out(finances, today):
    """The page adds both together, so a monthly row must not be in both."""
    today(2027, 1, 20)
    finances.add("expense", "Bingo", 30, "2027-01-10T09:00")
    netflix = finances.add("expense", "Netflix", 18, "2027-01-08T09:00")
    finances.client.post(
        f"/api/finances/transactions/{netflix['id']}/repeat", json={"kind": "subscription"}
    )
    data = finances.overview()
    assert data["expenses"] == [{"category": "Other", "amount": 30}]
    assert [(row["title"], row["amount"]) for row in data["monthly"]] == [("Netflix", 18)]
    assert data["facts"]["spent"] == 48


def test_leftover_becomes_savings_and_follows_late_changes(finances, fake_session, today):
    finances.add("income", "Salary", 2000, "2027-01-05T09:00")
    finances.add("expense", "Bingo", 1860, "2027-01-10T09:00")
    today(2027, 2, 3)
    data = finances.overview()
    assert data["savings_total"] == 140
    # Last month's money is not this month's to spend.
    assert data["facts"]["available"] == 0

    late = finances.add("expense", "Forgotten lunch", 40, "2027-01-20T12:00")
    assert savings_rows(fake_session) == [("Extra from January 2027", 100)]
    finances.client.delete(f"/api/finances/transactions/{late['id']}")
    assert savings_rows(fake_session) == [("Extra from January 2027", 140)]


def test_overspent_month_is_covered_from_savings(finances, fake_session, today):
    finances.add("income", "Salary", 100, "2027-01-05T09:00")
    today(2027, 2, 3)
    finances.add("expense", "Repair", 60, "2027-02-02T09:00")
    today(2027, 3, 1)
    assert finances.overview()["savings_total"] == 40
    assert savings_rows(fake_session)[-1] == ("February 2027, covered from savings", -60)


def test_corrected_leftover_is_final(finances, fake_session, today):
    finances.add("income", "Salary", 500, "2027-01-05T09:00")
    today(2027, 2, 3)
    (row,) = [r for r in finances.month("2027-02") if r["type"] == "savings"]
    assert finances.patch(row["id"], amount=450).status_code == 200
    finances.add("expense", "Late", 20, "2027-01-20T12:00")
    assert finances.overview()["savings_total"] == 450
    assert finances.client.delete(f"/api/finances/transactions/{row['id']}").status_code == 422


# --- Agent, jobs and questions ---


def pending(fake_session) -> list[AgentProposal]:
    return [p for p in fake_session.store[AgentProposal] if p.status == "pending"]


def test_daily_job_sorts_asks_and_adds_one_category(finances, fake_session, agent, client):
    finances.add("expense", "Konzum", 30, "2027-01-10T08:00")
    finances.add("expense", "POS 4471", 15, "2027-01-11T08:00")
    finances.add("expense", "Dog food", 25, "2027-01-12T08:00")
    finances.add("expense", "Barber", 10, "2027-01-13T08:00")
    agent.replies["finance_sort"] = {
        "assignments": [
            {"group": 1, "category": "groceries", "sure": True},
            {"group": 2, "category": "Shopping", "sure": False},
            {"group": 3, "category": "Pets", "sure": True},
            {"group": 4, "category": "Grooming", "sure": True},
            {"group": 9, "category": "Fuel", "sure": True},
        ]
    }
    run = run_daily(fake_session, date(2027, 1, 15))
    assert run.status == "succeeded"
    placed = {r["title"]: r["category"] for r in finances.month("2027-01")}
    assert placed == {
        "Konzum": "Groceries", "POS 4471": "Other", "Dog food": "Pets", "Barber": "Other",
    }

    (question,) = pending(fake_session)
    url = f"/api/proposals/{question.id}/accept"
    assert client.post(url, json={}).status_code == 422
    assert client.post(url, json={"answer": {"category": "Entertainment"}}).status_code == 200
    finances.add("expense", "pos 4471", 9, "2027-01-14T08:00")
    rows = [r for r in finances.month("2027-01") if r["title"].lower() == "pos 4471"]
    assert [r["category"] for r in rows] == ["Entertainment", "Entertainment"]

    # Only the title that had to wait is sent again.
    run_daily(fake_session, date(2027, 1, 16))
    assert [g["title"] for g in agent.calls[-1]["input"]["groups"]] == ["Barber"]


def test_agent_never_touches_a_category_the_user_chose(finances, fake_session, agent):
    row = finances.add("expense", "Konzum", 30, "2027-01-10T08:00")
    finances.patch(row["id"], category_id=finances.categories()["Fuel"])
    agent.replies["finance_review"]["better_categories"] = [
        {"title": "Konzum", "category": "Groceries"}
    ]
    run_daily(fake_session, date(2027, 1, 15))
    asyncio.run(
        run_job(fake_session, domain="finances", cadence="weekly", as_of=date(2027, 1, 17))
    )
    assert all(call["task"] != "finance_sort" for call in agent.calls)
    assert pending(fake_session) == []
    assert finances.month("2027-01")[0]["category"] == "Fuel"


def test_month_end_asks_about_unpaid_items_and_the_leftover(
    finances, fake_session, client, today
):
    finances.add("income", "Salary", 1000, "2027-01-05T09:00")
    row = finances.add("expense", "Parking", 60, "2027-01-06T09:00")
    finances.repeat(row["id"], "recurring")
    today(2027, 3, 1)
    run_daily(fake_session, date(2027, 3, 1))  # Works without an agent too.
    run_daily(fake_session, date(2027, 3, 2))
    by_topic = {p.payload["key"].split(":")[0]: p for p in pending(fake_session)}
    assert len(pending(fake_session)) == 2  # February itself left nothing.
    assert by_topic["overdue"].title == "Did Parking get paid in February 2027?"

    answer = client.post(
        f"/api/proposals/{by_topic['overdue'].id}/accept", json={"answer": {"choice": "paid"}}
    )
    assert answer.status_code == 200, answer.text
    assert savings_rows(fake_session)[-1] == ("February 2027, covered from savings", -60)

    client.post(f"/api/proposals/{by_topic['savings'].id}/accept", json={"answer": {"amount": 900}})
    assert finances.overview()["savings_total"] == 840


def test_question_settled_in_the_table_is_withdrawn(finances, fake_session, today):
    row = finances.add("expense", "Parking", 60, "2027-01-06T09:00")
    finances.repeat(row["id"], "recurring")
    today(2027, 3, 1)
    run_daily(fake_session, date(2027, 3, 1))
    overdue = next(p for p in pending(fake_session) if p.payload["topic"] == "overdue")
    finances.status(overdue.payload["transaction_id"], "completed")
    assert overdue.status == "accepted"


def test_monthly_review_missed_on_the_first_still_runs_once(finances, fake_session, agent):
    finances.add("expense", "Konzum", 30, "2027-01-10T08:00")
    for day in (3, 3, 4):
        asyncio.run(run_due_jobs(fake_session, as_of=date(2027, 2, day)))
    runs = [r for r in fake_session.store[JobRun] if r.job_key == "finance_monthly"]
    assert [(r.period_start, r.period_end) for r in runs] == [(date(2027, 1, 1), date(2027, 1, 31))]
    assert "Monthly review" in fake_session.store[DomainDocument][0].content_md
    assert fake_session.store[AgentReport][0].payload["cadence"] == "monthly"
    # Opinion jobs are enabled for every domain now (14–21d pseudo-random,
    # first run staggered per job key), so none is guaranteed inside this
    # 3-day window; the monthly run above must still happen exactly once.


# --- Bank SMS (phase 4 builds on these) ---

SMS = (
    "Postovani, 15.12.2026 u 12:50 izvrsena je transakcija karticom u iznosu od "
    "5.54 USD. Mjesto: OPENCODE. Raspolozivo stanje Vaseg racuna je 990.00 BAM."
)


def test_sms_parser_patterns():
    expense = parse_sms(SMS)
    assert expense.status == "ok" and expense.type == "expense"
    assert expense.amount == Decimal("5.54") and expense.currency == "USD"
    assert expense.merchant == "OPENCODE"
    assert expense.balance_after_bam == Decimal("990.00")

    income = parse_sms(
        "Postovani, 01.12.2026 u 09:00 ste ostvarili priliv na Vas racun u iznosu od "
        "1500.00 BAM. Raspolozivo stanje Vaseg racuna je 2000.00 BAM."
    )
    assert income.type == "income" and income.merchant == "Bank Transfer / Income"

    withdrawal = parse_sms(
        "Postovani, 10.12.2026 u 11:00 ostvarena je transakcija karticom u iznosu od "
        "100.00 BAM. Mjesto: BANKOMAT SARAJEVO. Raspolozivo stanje Vaseg racuna je 900.00 BAM."
    )
    assert withdrawal.type == "transfer"
    assert parse_sms("Vas kod za autorizaciju transakcije je 123456.").status == "ignored"
    assert parse_sms("random text").status == "unparsed"


def test_sms_ingest_fx_delta_and_dedupe(fake_session, today):
    async def scenario():
        await transactions_module.create_transaction(
            fake_session,
            type_="income",
            title="Bank Transfer / Income",
            amount=Decimal("1000"),
            at=datetime(2026, 12, 15, 9),
            balance_after_bam=Decimal("1000"),
        )
        first = await ingest_sms(fake_session, sender="Bank", raw_text=SMS)
        second = await ingest_sms(fake_session, sender="Bank", raw_text=SMS)
        return first, second

    first, second = asyncio.run(scenario())
    assert (first["outcome"], second["outcome"]) == ("created", "duplicate")
    sms_row = next(r for r in fake_session.store[FinanceTransaction] if r.source == "sms")
    assert sms_row.amount_bam == Decimal("10.00")  # 1000 - 990 balance delta
    assert sms_row.fx_estimated is False


def test_webhook_requires_key(monkeypatch, client, today):
    monkeypatch.setattr(
        webhooks_module, "get_settings", lambda: SimpleNamespace(sms_webhook_key="s3cret")
    )
    body = {"sender": "Bank", "raw_text": SMS}
    denied = client.post("/api/webhooks/sms", json=body, headers={"X-API-Key": "wrong"})
    assert denied.status_code == 401
    created = client.post("/api/webhooks/sms", json=body, headers={"X-API-Key": "s3cret"})
    assert created.json()["status"] == "created", created.text
