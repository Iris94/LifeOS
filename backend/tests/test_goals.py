import asyncio
import json
from datetime import date, datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import app.api.chat as chat_module
from app.models.agent_inbox import AgentInbox
from app.models.agent_proposal import AgentProposal
from app.models.finance_transaction import FinanceTransaction
from app.models.goal import Goal
from app.services.finances.questions import answer as answer_question
from app.services.finances.questions import ask_goal_spend
from app.services.goals.goals import (
    find_spending_candidates,
    monthly_needed,
    refresh_goal_estimates,
)
from app.services.goals.reviews import run_goal_review
from app.services.proposals import accept_proposal

GOAL = {
    "title": "Buy a laptop",
    "text": "For work and editing.",
    "domain": "finances",
    "target_date": "2027-06-18",
    "target_amount_bam": "1800.00",
}


def test_create_list_and_status_flow(client, fake_session):
    created = client.post("/api/goals", json=GOAL)
    assert created.status_code == 201
    goal = created.json()
    assert goal["status"] == "active"
    assert goal["target_amount_bam"] == "1800.00"

    extended = client.patch(
        f"/api/goals/{goal['id']}/status",
        json={"status": "extended", "target_date": "2027-09-18"},
    )
    assert extended.status_code == 200
    assert extended.json()["status"] == "extended"
    assert extended.json()["target_date"] == "2027-09-18"

    bad_extend = client.patch(
        f"/api/goals/{goal['id']}/status",
        json={"status": "extended", "target_date": "2027-01-01"},
    )
    assert bad_extend.status_code == 422

    completed = client.patch(
        f"/api/goals/{goal['id']}/status", json={"status": "completed"}
    )
    assert completed.json()["status"] == "completed"

    listed = client.get("/api/goals")
    assert [g["title"] for g in listed.json()] == ["Buy a laptop"]


def test_status_change_and_extras_emit_inbox(client, fake_session):
    created = client.post(
        "/api/goals",
        json={
            "title": "Organise the party",
            "text": "",
            "domain": "body",
            "extra_domains": ["schedule"],
            "target_date": "2027-01-10",
            "target_amount_bam": None,
        },
    )
    assert created.status_code == 201
    goal = created.json()
    assert goal["extra_domains"] == ["schedule"]

    completed = client.patch(
        f"/api/goals/{goal['id']}/status", json={"status": "completed"}
    )
    assert completed.status_code == 200

    # The status change reaches every tagged domain's inbox with the new
    # status — completing a goal is a fact for them, not only for goals.
    facts = {
        row.domain: row
        for row in fake_session.store[AgentInbox]
        if row.source_id == goal["id"] and row.kind == "goal"
    }
    assert set(facts) == {"body", "schedule"}
    assert facts["body"].payload["status"] == "completed"
    assert facts["body"].payload["extra_domains"] == ["schedule"]
    assert facts["schedule"].payload["status"] == "completed"


def test_daily_overdue_goal_proposal_and_accept(fake_session):
    goal = Goal(
        id=uuid4(),
        title="Buy a laptop",
        text="",
        domain=None,
        target_date=date(2026, 12, 1),
        target_amount_bam=None,
        finance_note="",
        status="active",
        created_at=datetime(2026, 11, 1, tzinfo=timezone.utc),
        updated_at=datetime(2026, 11, 1, tzinfo=timezone.utc),
    )
    fake_session.add(goal)

    result = asyncio.run(
        run_goal_review(
            fake_session,
            cadence="daily",
            period_start=date(2026, 12, 21),
            period_end=date(2026, 12, 21),
        )
    )
    assert result["outcome"] == "done"
    assert result["proposals_created"] == 1
    proposal = fake_session.store[AgentProposal][0]
    assert proposal.kind == "goal_extend"
    assert proposal.payload["new_target_date"] == "2026-12-31"

    # Re-running the daily job does not duplicate the pending proposal.
    again = asyncio.run(
        run_goal_review(
            fake_session,
            cadence="daily",
            period_start=date(2026, 12, 21),
            period_end=date(2026, 12, 21),
        )
    )
    assert again["outcome"] == "no_data"
    assert len(fake_session.store[AgentProposal]) == 1

    applied = asyncio.run(accept_proposal(fake_session, proposal.id))
    assert applied.status == "applied"
    assert goal.status == "extended"
    assert goal.target_date == date(2026, 12, 31)


def test_monthly_needed_and_refresh(client, fake_session):
    created = client.post("/api/goals", json=GOAL).json()
    stored: Goal = fake_session.store[Goal][0]

    needed = monthly_needed(stored, date(2026, 12, 18))
    # 2026-12 -> 2027-06 inclusive is 7 months; 1800 / 7 = 257.142857 -> 257.14
    assert needed == Decimal("257.14")

    changed = asyncio.run(refresh_goal_estimates(fake_session, date(2026, 12, 18)))
    assert changed == 1
    assert stored.monthly_saving_bam == Decimal("257.14")
    assert "257.14 KM/month" in stored.finance_note
    assert created["id"]


def test_spending_candidate_and_answer_completion(fake_session):
    goal = Goal(
        id=uuid4(),
        title="Buy a laptop",
        text="",
        domain="finances",
        target_date=date(2027, 6, 18),
        target_amount_bam=Decimal("1800.00"),
        finance_note="",
        status="active",
        created_at=datetime(2026, 12, 1, tzinfo=timezone.utc),
    )
    fake_session.add(goal)
    tx = FinanceTransaction(
        id=uuid4(),
        type="expense",
        status="completed",
        title="Laptop shop",
        notes="",
        amount_bam=Decimal("1500.00"),
        occurred_at=datetime(2026, 12, 17, tzinfo=timezone.utc),
        source="manual",
    )
    fake_session.add(tx)

    async def run():
        candidates = await find_spending_candidates(fake_session)
        assert len(candidates) == 1
        asked = await ask_goal_spend(
            fake_session,
            goal_id=candidates[0]["goal_id"],
            goal_title=candidates[0]["goal_title"],
            transaction_id=candidates[0]["transaction_id"],
            title=candidates[0]["title"],
            amount=candidates[0]["amount_bam"],
        )
        assert asked is True
        proposal = fake_session.store[AgentProposal][0]
        await answer_question(fake_session, proposal, {"choice": "completed"})

    asyncio.run(run())
    assert goal.status == "completed"


class FakeGoalsEngine:
    def __init__(self, session):
        pass

    async def get_agent(self, slug):
        return SimpleNamespace(slug=slug, domain="goals")

    async def run_agent(self, slug, input_data, triggered_by, **kwargs):
        assert kwargs.get("task") == "goal_extract"
        result = {
            "is_goal": True,
            "reply": "Saved: Buy a laptop by the end of summer.",
            "goal": {
                "title": "Buy a laptop",
                "text": "For work.",
                "domain": "finances",
                "target_date": "2027-08-31",
                "target_amount_bam": "1800.00",
            },
        }
        return SimpleNamespace(id=uuid4(), status="done", output_data={"result": json.dumps(result)})


def test_chat_with_goals_agent_creates_goal(client, fake_session, monkeypatch):
    monkeypatch.setattr(chat_module, "AgentEngine", FakeGoalsEngine)

    response = client.post(
        "/api/chat",
        json={"message": "I want to buy a laptop by the end of summer, about 1800 KM", "agent": "summit"},
    )

    assert response.status_code == 200
    assert response.json()["agent"] == "summit"
    assert "Buy a laptop" in response.json()["reply"]
    goals = fake_session.store[Goal]
    assert len(goals) == 1
    assert goals[0].title == "Buy a laptop"
    # A date that has passed moves to the next year.
    expected = chat_module._roll_forward(date(2027, 8, 31), chat_module.local_today())
    assert goals[0].target_date == expected
