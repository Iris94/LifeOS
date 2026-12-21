import asyncio
import json
from datetime import date
from types import SimpleNamespace

import app.api.chat as chat_module
from app.models.agent_inbox import AgentInbox
from app.models.schedule_event import ScheduleEvent
from app.models.schedule_note import ScheduleNote
from app.services.schedule.reviews import collect_schedule_facts, run_schedule_daily
from app.services.schedule.schedule import apply_actions

EVENT = {
    "title": "Mum's birthday",
    "event_date": "1990-03-14",
    "kind": "birthday",
    "yearly": True,
    "remind_before_days": 7,
    "notes": "",
    "domain": None,
    "amount_bam": None,
}


def test_create_event_is_idempotent_on_title_and_date(client, fake_session):
    first = client.post("/api/schedule/events", json=EVENT)
    assert first.status_code == 201
    again = client.post("/api/schedule/events", json=EVENT)
    assert again.status_code == 201
    assert again.json()["id"] == first.json()["id"]
    assert len(fake_session.store[ScheduleEvent]) == 1


def test_event_extras_emit_and_delete_tombstones(client, fake_session):
    created = client.post(
        "/api/schedule/events",
        json={**EVENT, "domain": "goals", "extra_domains": ["body"]},
    )
    assert created.status_code == 201
    event = created.json()
    assert event["extra_domains"] == ["body"]

    facts = {
        row.domain: row
        for row in fake_session.store[AgentInbox]
        if row.source_id == event["id"] and row.kind == "event"
    }
    # EVENT is a birthday, so finances gets the fact too (occasion rule).
    assert set(facts) == {"goals", "body", "finances"}
    assert facts["body"].payload["extra_domains"] == ["body"]

    deleted = client.delete(f"/api/schedule/events/{event['id']}")
    assert deleted.status_code == 204
    notices = [
        row
        for row in fake_session.store[AgentInbox]
        if row.source_id == event["id"] and row.kind == "deleted"
    ]
    assert {row.domain for row in notices} == {"goals", "body"}
    assert notices[0].payload["title"] == "Mum's birthday"


def test_manual_event_with_amount_creates_finance_expense_now(client, fake_session):
    from app.models.finance_transaction import FinanceTransaction
    from app.services.finances.dates import local_today

    today = local_today()
    created = client.post(
        "/api/schedule/events",
        json={
            **EVENT,
            "kind": "event",
            "yearly": False,
            "event_date": today.isoformat(),
            "domain": "goals",
            "amount_bam": "200.00",
        },
    )
    assert created.status_code == 201
    event_id = created.json()["id"]
    marker = f"[schedule:{event_id}:{today.isoformat()}]"
    rows = [
        row
        for row in fake_session.store[FinanceTransaction]
        if marker in (row.notes or "")
    ]
    assert len(rows) == 1
    assert rows[0].status == "expected"
    assert rows[0].domain == "goals"


def test_notes_complete_and_delete(client, fake_session):
    note = client.post(
        "/api/schedule/notes", json={"text": "Call the dentist", "on_date": "2026-12-20"}
    )
    assert note.status_code == 201
    done = client.patch(f"/api/schedule/notes/{note.json()['id']}/done")
    assert done.json()["done"] is True
    assert fake_session.store[ScheduleNote][0].done is True


def test_apply_actions_create_and_delete_event(fake_session):
    async def run():
        applied = await apply_actions(
            fake_session,
            [{"action": "create_event", "event": EVENT}],
        )
        assert applied == 1
        event = fake_session.store[ScheduleEvent][0]
        applied = await apply_actions(
            fake_session,
            [{"action": "delete_event", "event_id": str(event.id)}],
        )
        assert applied == 1

    asyncio.run(run())
    assert fake_session.store[ScheduleEvent] == []


def test_daily_facts_roll_yearly_birthday_into_window(fake_session):
    fake_session.add(ScheduleEvent(**{**EVENT, "event_date": date(1990, 3, 14)}))

    async def run():
        facts = await collect_schedule_facts(fake_session, date(2026, 3, 10))
        assert facts["upcoming_events"][0]["title"] == "Mum's birthday"
        assert facts["upcoming_events"][0]["date"] == "2026-03-14"
        assert facts["upcoming_events"][0]["days_until"] == 4

    asyncio.run(run())


def test_daily_job_without_anything_coming_is_no_data(fake_session):
    result = asyncio.run(
        run_schedule_daily(
            fake_session,
            period_start=date(2026, 12, 18),
            period_end=date(2026, 12, 18),
        )
    )
    assert result["outcome"] == "no_data"


class FakeScheduleEngine:
    def __init__(self, session):
        pass

    async def get_agent(self, slug):
        return SimpleNamespace(slug=slug, domain="schedule")

    async def run_agent(self, slug, input_data, triggered_by, **kwargs):
        assert kwargs.get("task") == "schedule_extract"
        result = {
            "reply": "Saved — Mum's birthday, 14 March, every year.",
            "actions": [
                {
                    "action": "create_event",
                    "event": EVENT,
                    "note": None,
                    "event_id": None,
                    "note_id": None,
                }
            ],
        }
        from uuid import uuid4

        return SimpleNamespace(id=uuid4(), status="done", output_data={"result": json.dumps(result)})


def test_chat_with_herald_creates_event(client, fake_session, monkeypatch):
    monkeypatch.setattr(chat_module, "AgentEngine", FakeScheduleEngine)

    response = client.post(
        "/api/chat",
        json={"message": "Mum's birthday is on 14 March every year", "agent": "herald"},
    )

    assert response.status_code == 200
    assert response.json()["agent"] == "herald"
    events = fake_session.store[ScheduleEvent]
    assert len(events) == 1
    assert events[0].title == "Mum's birthday"
    assert events[0].yearly is True
