import asyncio
import json
from datetime import date
from types import SimpleNamespace

import app.api.chat as chat_module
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
