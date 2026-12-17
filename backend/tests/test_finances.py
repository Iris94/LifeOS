import asyncio
import json
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import app.api.webhooks as webhooks_module
import app.services.finances.reviews as reviews_module
from app.models.agent import Agent
from app.models.agent_proposal import AgentProposal
from app.models.ai_provider import AiProvider
from app.models.domain_document import DomainDocument
from app.models.finance_transaction import FinanceTransaction
from app.models.subscription import SubscriptionCycle
from app.services.finances.ingest import create_transaction, ingest_sms
from app.services.finances.sms_parser import parse_sms
from app.services.jobs import run_job

TODAY = date.today()


class FakeEngine:
    calls: list[dict] = []

    def __init__(self, session):
        self.session = session

    async def run_agent(
        self, slug, input_data, triggered_by, parent_run_id=None, task=None, json_mode=False
    ):
        type(self).calls.append({"slug": slug, "task": task, "input": input_data})
        if task == "finance_opinion":
            result = json.dumps(
                {
                    "summary": "Spending is up this week.",
                    "priority": 2,
                    "notify": True,
                    "observations": ["Groceries dominate."],
                }
            )
        else:
            result = json.dumps(
                {
                    "section_md": "Income covered expenses this week.",
                    "summary": "Stable week.",
                    "current_state": "Cash flow positive.",
                    "priority": 3,
                    "title": "Finance review",
                }
            )
        return SimpleNamespace(id=uuid4(), status="done", output_data={"result": result})


def _seed_finance_agent(fake_session):
    provider = AiProvider(
        name="P",
        base_url="https://example.invalid/v1",
        api_key_encrypted="x",
        default_model="m",
        is_active=True,
    )
    fake_session.add(provider)
    agent = Agent(
        slug="finance-mentor",
        name="Finance Mentor",
        role="worker",
        domain="finances",
        instructions="Analyse money facts only.",
        provider_id=provider.id,
        allowed_tools=[],
        is_active=True,
    )
    fake_session.add(agent)
    return agent


def _occurred(day: date, hour: int = 12) -> datetime:
    return datetime(day.year, day.month, day.day, hour, 0, tzinfo=timezone.utc)


def test_sms_parser_patterns():
    expense = parse_sms(
        "Postovani, 15.12.2026 u 12:50 izvrsena je transakcija karticom u iznosu od "
        "5.54 USD. Mjesto: OPENCODE. Raspolozivo stanje Vaseg racuna je 10.27 BAM."
    )
    assert expense.status == "ok" and expense.type == "expense"
    assert expense.amount == Decimal("5.54") and expense.currency == "USD"
    assert expense.merchant == "OPENCODE"
    assert expense.balance_after_bam == Decimal("10.27")

    rsd = parse_sms(
        "Postovani, 14.12.2026 u 08:18 izvrsena je transakcija karticom u iznosu od "
        "678.00 RSD. Mjesto: PETROL PETROVAR.6805. Raspolozivo stanje Vaseg racuna je 63.31 BA"
    )
    assert rsd.status == "ok" and rsd.merchant == "PETROL PETROVAR.6805"
    assert rsd.amount == Decimal("678.00")

    income = parse_sms(
        "Postovani, 01.12.2026 u 09:00 ste ostvarili priliv na Vas racun u iznosu od "
        "1500.00 BAM. Raspolozivo stanje Vaseg racuna je 2000.00 BAM."
    )
    assert income.type == "income" and income.merchant == "Bank Transfer / Income"

    atm = parse_sms(
        "Postovani, 10.12.2026 u 11:00 ostvarena je transakcija karticom u iznosu od "
        "100.00 BAM. Mjesto: BANKOMAT SARAJEVO. Raspolozivo stanje Vaseg racuna je 900.00 BAM."
    )
    assert atm.type == "atm_withdrawal"

    otp = parse_sms("Vas kod za autorizaciju transakcije je 123456.")
    assert otp.status == "ignored"
    assert parse_sms("random text").status == "unparsed"


def test_manual_transaction_categories_and_subscription_cycle(client, fake_session):
    groceries = client.post(
        "/api/finances/transactions",
        json={
            "type": "expense",
            "amount_bam": 42.5,
            "merchant": "BINGO MARKET",
            "occurred_at": _occurred(TODAY).isoformat(),
        },
    )
    assert groceries.status_code == 201, groceries.text
    assert groceries.json()["category_name"] == "Groceries"

    unknown = client.post(
        "/api/finances/transactions",
        json={
            "type": "expense",
            "amount_bam": 9.99,
            "merchant": "MYSTERY SHOP",
            "occurred_at": _occurred(TODAY).isoformat(),
        },
    )
    assert unknown.json()["category_name"] == "Uncategorized"

    sub = client.post(
        "/api/finances/subscriptions",
        json={
            "name": "Spotify",
            "expected_amount_bam": 10.99,
            "billing_day": TODAY.day,
            "first_due_date": TODAY.isoformat(),
        },
    )
    assert sub.status_code == 201, sub.text
    sub_id = sub.json()["id"]

    # Subscriptions were removed from the product surface: ingestion no
    # longer auto-matches cycles (recurring detection comes tomorrow).
    first = client.post(
        "/api/finances/transactions",
        json={
            "type": "expense",
            "amount_bam": 11.99,
            "merchant": "SPOTIFY",
            "occurred_at": _occurred(TODAY).isoformat(),
        },
    )
    assert first.json()["subscription_id"] is None
    assert first.json()["category_name"] == "Subscriptions"
    cycles = fake_session.store[SubscriptionCycle]
    paid = [c for c in cycles if c.status == "paid"]
    assert len(paid) == 0

    second = client.post(
        "/api/finances/transactions",
        json={
            "type": "expense",
            "amount_bam": 11.99,
            "merchant": "SPOTIFY",
            "occurred_at": _occurred(TODAY).isoformat(),
        },
    )
    assert second.json()["subscription_id"] is None

    listing = client.get("/api/finances/subscriptions").json()
    assert listing[0]["missed_cycles"] == 0
    assert listing[0]["next_due_date"] == TODAY.isoformat()  # cycle still open (dormant)


def test_late_subscription_payment_matches_oldest_cycle(client, fake_session):
    due = TODAY - timedelta(days=18)
    sub = client.post(
        "/api/finances/subscriptions",
        json={
            "name": "OpenCode Go",
            "expected_amount_bam": 10.0,
            "billing_day": due.day,
            "first_due_date": due.isoformat(),
        },
    ).json()
    tx = client.post(
        "/api/finances/transactions",
        json={
            "type": "expense",
            "amount_bam": 10.0,
            "merchant": "OPENCODE",
            "occurred_at": _occurred(TODAY).isoformat(),
        },
    )
    # Matching is dormant (see ingest.py): the cycle stays open until
    # tomorrow's recurring-payment detector decides.
    assert tx.json()["subscription_id"] is None


def test_mark_paid_creates_transaction_and_closes_cycle(client, fake_session):
    sub = client.post(
        "/api/finances/subscriptions",
        json={
            "name": "Novotel",
            "expected_amount_bam": 229.0,
            "billing_day": TODAY.day,
            "first_due_date": TODAY.isoformat(),
        },
    ).json()

    response = client.post(
        f"/api/finances/subscriptions/{sub['id']}/mark-paid",
        json={"amount_bam": 229.0, "occurred_at": _occurred(TODAY).isoformat()},
    )
    assert response.status_code == 200, response.text
    assert response.json()["merchant"] == "Novotel"
    cycles = fake_session.store[SubscriptionCycle]
    assert any(c.status == "paid" for c in cycles)
    total = client.get("/api/finances/transactions").json()["total"]
    assert total == 1


def test_sms_ingest_fx_delta_and_dedupe(fake_session):
    async def scenario():
        previous = await create_transaction(
            fake_session,
            tx_type="income",
            amount_bam=Decimal("1000"),
            merchant="Bank Transfer / Income",
            occurred_at=_occurred(date(2026, 12, 15), 9),
            source="manual",
            balance_after_bam=Decimal("1000"),
        )
        raw = (
            "Postovani, 15.12.2026 u 12:50 izvrsena je transakcija karticom u iznosu od "
            "5.54 USD. Mjesto: OPENCODE. Raspolozivo stanje Vaseg racuna je 990.00 BAM."
        )
        # Pin the parsed date to today-ish by using a same-day balance chain:
        first = await ingest_sms(fake_session, sender="ProCredit", raw_text=raw)
        second = await ingest_sms(fake_session, sender="ProCredit", raw_text=raw)
        return previous, first, second

    _previous, first, second = asyncio.run(scenario())
    assert first["outcome"] == "created"
    assert second["outcome"] == "duplicate"
    txs = fake_session.store[FinanceTransaction]
    assert len(txs) == 2
    sms_tx = next(tx for tx in txs if tx.source == "sms")
    assert sms_tx.amount_bam == Decimal("10.00")  # 1000 - 990 balance delta
    assert sms_tx.fx_estimated is False


def test_webhook_requires_key(monkeypatch, client, fake_session):
    monkeypatch.setattr(
        webhooks_module, "get_settings", lambda: SimpleNamespace(sms_webhook_key="s3cret")
    )
    raw = (
        "Postovani, 15.12.2026 u 12:50 izvrsena je transakcija karticom u iznosu od "
        "5.54 USD. Mjesto: OPENCODE. Raspolozivo stanje Vaseg racuna je 10.27 BAM."
    )
    denied = client.post(
        "/api/webhooks/sms",
        json={"sender": "ProCredit", "raw_text": raw},
        headers={"X-API-Key": "wrong"},
    )
    assert denied.status_code == 401
    created = client.post(
        "/api/webhooks/sms",
        json={"sender": "ProCredit", "raw_text": raw},
        headers={"X-API-Key": "s3cret"},
    )
    assert created.status_code == 200, created.text
    assert created.json()["status"] == "created"


def test_summary_and_chart_stats(client, fake_session):
    client.post(
        "/api/finances/transactions",
        json={
            "type": "income",
            "amount_bam": 1500,
            "merchant": "Salary",
            "occurred_at": _occurred(TODAY.replace(day=1)).isoformat(),
        },
    )
    client.post(
        "/api/finances/transactions",
        json={
            "type": "expense",
            "amount_bam": 42.5,
            "merchant": "BINGO MARKET",
            "occurred_at": _occurred(TODAY).isoformat(),
        },
    )
    summary = client.get("/api/finances/summary", params={"as_of": TODAY.isoformat()}).json()
    assert summary["month_income_bam"] == 1500.0
    assert summary["month_expenses_bam"] == 42.5
    assert summary["breakdown_by_group"]["essential"] == 42.5

    chart = client.get(
        "/api/finances/stats",
        params={"start": TODAY.isoformat(), "end": TODAY.isoformat(), "group_by": "day"},
    ).json()
    assert chart["points"] == [{"date": TODAY.isoformat(), "expenses": 42.5, "income": 0.0, "atm": 0.0}]


def test_finance_jobs_opinion_only_while_disabled(fake_session, monkeypatch):
    FakeEngine.calls = []
    monkeypatch.setattr(reviews_module, "AgentEngine", FakeEngine)
    _seed_finance_agent(fake_session)
    asyncio.run(
        create_transaction(
            fake_session,
            tx_type="expense",
            amount_bam=Decimal("42.50"),
            merchant="BINGO MARKET",
            occurred_at=_occurred(TODAY),
            source="manual",
        )
    )

    daily = asyncio.run(
        run_job(fake_session, domain="finances", cadence="daily", as_of=TODAY, force=True)
    )
    assert daily.status == "succeeded", daily.output
    docs = fake_session.store[DomainDocument]
    assert docs and docs[0].domain == "finances"
    assert "Daily review" in docs[0].content_md

    opinion = asyncio.run(
        run_job(
            fake_session, domain="finances", cadence="opinion_review", as_of=TODAY, force=True
        )
    )
    assert opinion.output["suggestions_enabled"] is False
    assert opinion.output["report_id"] is not None
    assert fake_session.store[AgentProposal] == []
