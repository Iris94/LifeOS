import asyncio
import json
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import app.api.chat as chat_module
import app.services.neuro as neuro_module
from app.models.agent import Agent
from app.models.agent_run import AgentRun
from app.models.car_vehicle import CarVehicle
from app.models.chat_message import ChatMessage
from app.models.domain_document import DomainDocument
from app.models.goal import Goal
from app.models.memory_note import MemoryNote
from app.models.schedule_event import ScheduleEvent
from app.services.chat_history import run_retention
from app.services.chat_routing import actionable_tied_domains, route_domain

CALLS: list[dict] = []


class DelegatingEngine:
    def __init__(self, session):
        self.session = session

    async def get_agent(self, slug):
        for agent in self.session.store[Agent]:
            if agent.slug == slug:
                return agent
        from app.services.agent_engine import AgentNotFoundError

        raise AgentNotFoundError(slug)

    async def run_agent(self, slug, input_data, triggered_by, **kwargs):
        CALLS.append(
            {"slug": slug, "input": input_data, "kwargs": kwargs, "triggered_by": triggered_by}
        )
        from uuid import uuid4

        if kwargs.get("task") == "chat_subagent":
            words = " ".join(f"w{i}" for i in range(130))
            return SimpleNamespace(id=uuid4(), output_data={"result": words})
        if kwargs.get("task") == "goal_extract":
            result = {
                "is_goal": True,
                "requires_confirmation": "mozda" in (input_data.get("message") or "").lower(),
                "reply": "Saved the goal: Mum gift.",
                "goal": {
                    "title": "Mum gift",
                    "text": "Birthday present.",
                    "domain": "goals",
                    "target_date": "2027-02-20",
                    "target_amount_bam": "100.00",
                },
            }
            return SimpleNamespace(id=uuid4(), output_data={"result": json.dumps(result)})
        if kwargs.get("task") == "car_extract":
            vehicle_id = input_data["vehicles"][0]["id"]
            result = {
                "reply": "Postavljen sljedeci mali servis na 185000 km.",
                "requires_confirmation": False,
                "actions": [
                    {
                        "action": "update_vehicle",
                        "vehicle_id": vehicle_id,
                        "fields": {"next_service_km": 185000},
                        "mileage_km": None,
                        "occurred_on": None,
                        "text": "",
                    }
                ],
            }
            return SimpleNamespace(id=uuid4(), output_data={"result": json.dumps(result)})
        if kwargs.get("task") == "schedule_extract":
            result = {
                "reply": "Saved — Mum's birthday, 20 February, every year.",
                "requires_confirmation": "rodjendan je"
                in (input_data.get("message") or "").lower(),
                "actions": [
                    {
                        "action": "create_event",
                        "event": {
                            "title": "Mum's birthday",
                            "event_date": "1990-02-20",
                            "kind": "birthday",
                            "yearly": True,
                            "remind_before_days": 7,
                            "notes": "",
                            "domain": None,
                            "amount_bam": None,
                        },
                        "note": None,
                        "event_id": None,
                        "note_id": None,
                    }
                ],
            }
            return SimpleNamespace(id=uuid4(), output_data={"result": json.dumps(result)})
        return SimpleNamespace(
            id=uuid4(), output_data={"result": "Here is the plan."}
        )


def _seed_agents(fake_session):
    neuro = Agent(
        id=uuid4(), slug="neuro", name="Neuro", role="orchestrator",
        domain=None, provider_id=uuid4(), md_spec_path="agents_specs/neuro.md",
        is_active=True,
    )
    kinetix = Agent(
        id=uuid4(), slug="kinetix", name="Kinetix", role="worker",
        domain="body", provider_id=uuid4(), instructions="coach",
        is_active=True,
    )
    summit = Agent(
        id=uuid4(), slug="summit", name="Summit", role="worker",
        domain="goals", provider_id=uuid4(), instructions="coach",
        is_active=True,
    )
    herald = Agent(
        id=uuid4(), slug="herald", name="Herald", role="worker",
        domain="schedule", provider_id=uuid4(), instructions="herald",
        is_active=True,
    )
    apex = Agent(
        id=uuid4(), slug="apex", name="Apex", role="worker",
        domain="car", provider_id=uuid4(), instructions="car",
        is_active=True,
    )
    fake_session.add(neuro)
    fake_session.add(kinetix)
    fake_session.add(summit)
    fake_session.add(herald)
    fake_session.add(apex)
    return neuro, kinetix


def test_route_domain_clear_winner_and_tie():
    assert route_domain("kako mi ide trening ove sedmice?") == "body"
    assert route_domain("koliko sam platio registraciju auta?") == "car"
    assert route_domain("trening i novac") is None
    assert route_domain("zdravo") is None


def test_actionable_tied_domains_only_for_goals_schedule_tie():
    message = "mami rođendan 20. februara, odvoji 100 KM kao goal poklon"
    assert route_domain(message) is None
    # Goals leads; every other mentioned domain (finances: odvoji/poklon,
    # schedule: rođendan) gets its own delegated turn instead of being
    # dropped by the single-winner route.
    assert actionable_tied_domains(message) == ["goals", "finances", "schedule"]
    # Ordinary ties without goals stay unrouted, and goals alone is not
    # multi-domain.
    assert actionable_tied_domains("trening i novac") == []
    assert actionable_tied_domains("želim kupiti cilj") == []
    assert actionable_tied_domains("zdravo") == []
    # A goals message delegates the other domain even when goals scores
    # higher (no exact tie needed), goals first.
    assert actionable_tied_domains("imam goal da dobijem 5 kila misica") == ["goals", "body"]
    # A bare savings imperative reaches both the goals and finances agents.
    assert actionable_tied_domains("odvoji 50") == ["goals", "finances"]


def test_neuro_delegates_and_caps_summary(client, fake_session, monkeypatch):
    monkeypatch.setattr(chat_module, "AgentEngine", DelegatingEngine)

    async def _noop_background():
        return None

    monkeypatch.setattr(neuro_module, "compress_neuro_memory_background", _noop_background)
    _seed_agents(fake_session)
    CALLS.clear()

    response = client.post(
        "/api/chat", json={"message": "kako mi ide trening ove sedmice?"}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["reply"] == "Here is the plan."
    assert [s["kind"] for s in body["segments"]] == ["question", "summary", "answer"]
    assert body["segments"][1]["agent"] == "kinetix"
    summary_words = body["subagent_summary"].split()
    assert len(summary_words) == 120

    # Pure question: extract is skipped entirely (one summary call, no
    # wasted extract attempt), then Neuro final with a slim persisted
    # input (no memory/documents copies).
    assert CALLS[0]["slug"] == "kinetix"
    assert CALLS[0]["kwargs"]["task"] == "chat_subagent"
    assert all(c["kwargs"].get("task") != "body_extract" for c in CALLS)
    neuro_call = CALLS[-1]
    assert neuro_call["slug"] == "neuro"
    assert neuro_call["input"]["delegated"]["domain"] == "body"
    persist = neuro_call["kwargs"]["persist_input"]
    assert "memory" not in persist
    assert "domain_documents" not in persist
    assert persist["delegated_domain"] == "body"

    stored = fake_session.store[ChatMessage]
    assert [m.role for m in stored] == ["user", "assistant", "assistant"]
    assert stored[1].agent_slug == "neuro"
    assert stored[1].subagent_summary == body["subagent_summary"]
    # The summary also lives in the worker's own thread (same run).
    assert stored[2].agent_slug == "kinetix"
    assert stored[2].text == body["subagent_summary"]
    assert stored[2].run_id is not None


def _noop_background_setup(monkeypatch):
    async def _noop_background():
        return None

    monkeypatch.setattr(neuro_module, "compress_neuro_memory_background", _noop_background)


def test_neuro_delegation_to_goals_creates_goal(client, fake_session, monkeypatch):
    monkeypatch.setattr(chat_module, "AgentEngine", DelegatingEngine)
    _noop_background_setup(monkeypatch)
    _seed_agents(fake_session)
    CALLS.clear()

    response = client.post(
        "/api/chat",
        json={"message": "želim kupiti poklon za mamu, cilj je 100 KM do 20. februara"},
    )

    assert response.status_code == 200
    body = response.json()
    # The explicit date also delegates schedule (date signal), so both
    # agents contribute segments before Neuro's answer.
    assert [s["kind"] for s in body["segments"]] == [
        "question", "summary", "question", "summary", "answer",
    ]
    assert body["segments"][1]["agent"] == "summit"
    goals = fake_session.store[Goal]
    assert len(goals) == 1
    assert goals[0].title == "Mum gift"
    assert CALLS[0]["kwargs"]["task"] == "goal_extract"
    assert CALLS[0]["triggered_by"] == "neuro"
    delegated = CALLS[-1]["input"]["delegated"]
    assert delegated[0]["task"] == "goal_extract"
    assert delegated[0]["action_applied"] is True
    worker_rows = [m for m in fake_session.store[ChatMessage] if m.agent_slug == "summit"]
    assert len(worker_rows) == 1
    assert worker_rows[0].role == "assistant"


def test_neuro_delegation_to_schedule_creates_event_once(client, fake_session, monkeypatch):
    monkeypatch.setattr(chat_module, "AgentEngine", DelegatingEngine)
    _noop_background_setup(monkeypatch)
    _seed_agents(fake_session)
    CALLS.clear()

    message = {"message": "Mum's birthday is on 20 February every year"}
    first = client.post("/api/chat", json=message)
    second = client.post("/api/chat", json=message)

    assert first.status_code == 200
    assert second.status_code == 200
    events = fake_session.store[ScheduleEvent]
    assert len(events) == 1
    assert events[0].title == "Mum's birthday"
    assert events[0].yearly is True
    assert CALLS[0]["kwargs"]["task"] == "schedule_extract"
    delegated = [c for c in CALLS if c["slug"] == "neuro"][-1]["input"]["delegated"]
    assert delegated["task"] == "schedule_extract"
    assert delegated["actions_applied"] >= 1


def test_roll_forward_never_lands_in_the_past():
    from app.api.chat import _roll_forward

    today = date(2026, 12, 20)
    assert _roll_forward(date(2026, 2, 20), today) == date(2027, 2, 20)
    assert _roll_forward(date(2027, 2, 20), today) == date(2027, 2, 20)
    assert _roll_forward(date(2026, 12, 20), today) == date(2026, 12, 20)
    assert _roll_forward(date(2024, 2, 29), date(2025, 3, 1)) == date(2026, 2, 28)


def test_goal_extract_fills_bare_existing_goal_and_plans_savings(client, fake_session, monkeypatch):
    from app.models.finance_transaction import FinanceTransaction
    from app.services.finances.dates import local_today

    monkeypatch.setattr(chat_module, "AgentEngine", DelegatingEngine)
    _noop_background_setup(monkeypatch)
    _seed_agents(fake_session)
    CALLS.clear()
    # A goal created bare by an earlier confirmation turn: no amount,
    # no date, so the finance daily job could never plan savings for it.
    bare = Goal(
        id=uuid4(), title="Mum gift", text="Birthday present.", domain="goals",
        target_date=None, target_amount_bam=None, status="active", finance_note="",
    )
    fake_session.add(bare)

    response = client.post(
        "/api/chat",
        json={
            "message": "odvoji novac za poklon za mamu do 20. februara",
            "agent": "summit",
        },
    )

    assert response.status_code == 200
    goals = fake_session.store[Goal]
    assert len(goals) == 1  # merged, not duplicated
    assert goals[0].target_amount_bam is not None
    assert goals[0].target_date == chat_module._roll_forward(date(2027, 2, 20), local_today())
    # The extract turn knows today (the contracts resolve dates against it).
    assert CALLS[0]["input"]["current_date"] == local_today().isoformat()
    # This month's planned savings row exists immediately, marker and all.
    rows = [r for r in fake_session.store[FinanceTransaction] if r.domain == "goals"]
    assert len(rows) == 1
    assert rows[0].type == "savings"
    assert rows[0].kind == "planned"
    assert f"[goal:{bare.id}:" in (rows[0].notes or "")


def test_schedule_extract_rolls_past_one_off_event_to_next_occurrence(client, fake_session, monkeypatch):
    from app.services.finances.dates import local_today

    class PastEventEngine(DelegatingEngine):
        async def run_agent(self, slug, input_data, triggered_by, **kwargs):
            if kwargs.get("task") == "schedule_extract":
                CALLS.append({"slug": slug, "input": input_data, "kwargs": kwargs})
                result = {
                    "reply": "Saved — deadline 20 February.",
                    "requires_confirmation": False,
                    "actions": [
                        {
                            "action": "create_event",
                            "event": {
                                "title": "Gift deadline",
                                "event_date": "2026-02-20",
                                "kind": "deadline",
                                "yearly": False,
                                "remind_before_days": 7,
                                "notes": "",
                                "domain": None,
                                "amount_bam": None,
                            },
                            "note": None,
                            "event_id": None,
                            "note_id": None,
                        }
                    ],
                }
                return SimpleNamespace(id=uuid4(), output_data={"result": json.dumps(result)})
            return await super().run_agent(slug, input_data, triggered_by, **kwargs)

    monkeypatch.setattr(chat_module, "AgentEngine", PastEventEngine)
    _noop_background_setup(monkeypatch)
    _seed_agents(fake_session)
    CALLS.clear()

    response = client.post(
        "/api/chat",
        json={"message": "rok za poklon je 20. februar", "agent": "herald"},
    )

    assert response.status_code == 200
    events = fake_session.store[ScheduleEvent]
    assert len(events) == 1
    assert events[0].event_date >= local_today()
    assert (events[0].event_date.month, events[0].event_date.day) == (2, 20)
    assert CALLS[0]["input"]["current_date"] == local_today().isoformat()


def test_delegated_turn_reads_neuro_conversation_recent(client, fake_session, monkeypatch):
    monkeypatch.setattr(chat_module, "AgentEngine", DelegatingEngine)
    _noop_background_setup(monkeypatch)
    _seed_agents(fake_session)
    CALLS.clear()
    conversation_id = uuid4()
    fake_session.add(
        ChatMessage(
            id=uuid4(), agent_slug="neuro", role="user",
            text="mami rođendan 20. februara, poklon 100 KM",
            conversation_id=conversation_id,
        )
    )

    response = client.post(
        "/api/chat",
        json={
            "message": "želim kupiti poklon za mamu, cilj je 100 KM do 20. februara",
            "conversation_id": str(conversation_id),
        },
    )

    assert response.status_code == 200
    worker_call = CALLS[0]
    assert worker_call["slug"] == "summit"
    recent_texts = [m["text"] for m in worker_call["input"]["recent_messages"]]
    assert "mami rođendan 20. februara, poklon 100 KM" in recent_texts


def test_delegated_invalid_extract_falls_back_to_direct_neuro(client, fake_session, monkeypatch):
    class InvalidEngine(DelegatingEngine):
        async def run_agent(self, slug, input_data, triggered_by, **kwargs):
            if kwargs.get("task") == "goal_extract":
                CALLS.append({"slug": slug, "input": input_data, "kwargs": kwargs})
                return SimpleNamespace(id=uuid4(), output_data={"result": "not json"})
            return await super().run_agent(slug, input_data, triggered_by, **kwargs)

    monkeypatch.setattr(chat_module, "AgentEngine", InvalidEngine)
    _noop_background_setup(monkeypatch)
    _seed_agents(fake_session)
    CALLS.clear()

    response = client.post(
        "/api/chat",
        json={"message": "želim kupiti poklon za mamu, cilj je 100 KM do 20. februara"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["reply"] == "Here is the plan."
    # Goals delegation failed and fell back, but the date signal also
    # delegated schedule, whose summary still reaches Neuro.
    assert [s["kind"] for s in body["segments"]] == ["question", "summary", "answer"]
    assert body["segments"][1]["agent"] != "summit"
    assert fake_session.store[Goal] == []
    assert CALLS[-1]["input"]["delegated"]["domain"] == "schedule"


def test_delegated_turn_prunes_neuro_context(client, fake_session, monkeypatch):
    monkeypatch.setattr(chat_module, "AgentEngine", DelegatingEngine)
    _noop_background_setup(monkeypatch)
    _seed_agents(fake_session)
    fake_session.add(
        DomainDocument(domain="neuro", title="Neuro memory", content_md="n" * 13000, version=1)
    )
    fake_session.add(
        DomainDocument(domain="body", title="Body", content_md="body document", version=1)
    )
    fake_session.add(
        DomainDocument(domain="finances", title="Finances", content_md="finances secret", version=1)
    )
    fake_session.add(
        MemoryNote(kind="fact", content="a durable note", expires_at=date(2027, 1, 1))
    )
    base = datetime(2026, 12, 18, 9, 0, tzinfo=timezone.utc)
    for i in range(15):
        fake_session.store[ChatMessage].append(
            ChatMessage(
                id=uuid4(), agent_slug="neuro", role="user",
                text=f"earlier {i}", created_at=base + timedelta(minutes=i),
            )
        )
    CALLS.clear()

    response = client.post(
        "/api/chat", json={"message": "kako mi ide trening ove sedmice?"}
    )

    assert response.status_code == 200
    neuro_input = CALLS[-1]["input"]
    assert [d["domain"] for d in neuro_input["domain_documents"]] == ["body"]
    assert len(neuro_input["memory"]["content"]) == 6000
    assert len(neuro_input["recent_messages"]) == 10
    assert "memory_notes" not in neuro_input
    persist = CALLS[-1]["kwargs"]["persist_input"]
    assert [d["domain"] for d in persist["domain_docs"]] == ["body"]
    assert persist["memory_notes"] == 0
    assert persist["recent_messages"] == 10


def _ndjson(response):
    assert response.status_code == 200
    return [json.loads(line) for line in response.text.splitlines() if line.strip()]


def test_chat_stream_delegated_turn_emits_phases_then_final(client, fake_session, monkeypatch):
    monkeypatch.setattr(chat_module, "AgentEngine", DelegatingEngine)
    _noop_background_setup(monkeypatch)
    _seed_agents(fake_session)
    CALLS.clear()

    response = client.post(
        "/api/chat?stream=true", json={"message": "kako mi ide trening ove sedmice?"}
    )

    events = _ndjson(response)
    assert [e["type"] for e in events] == ["routed", "subagent_summary", "final"]
    assert events[0]["domain"] == "body"
    assert events[0]["agent"] == "kinetix"
    assert events[1]["agent"] == "kinetix"
    final = events[2]["response"]
    assert final["reply"] == "Here is the plan."
    assert [s["kind"] for s in final["segments"]] == ["question", "summary", "answer"]
    assert final["assistant_message_id"]
    stored = fake_session.store[ChatMessage]
    assert [m.agent_slug for m in stored] == ["neuro", "neuro", "kinetix"]


def test_chat_stream_direct_worker_is_single_final_event(client, fake_session, monkeypatch):
    monkeypatch.setattr(chat_module, "AgentEngine", DelegatingEngine)
    _noop_background_setup(monkeypatch)
    _seed_agents(fake_session)

    response = client.post(
        "/api/chat?stream=true",
        json={"message": "želim kupiti poklon, cilj 100 KM", "agent": "summit"},
    )

    events = _ndjson(response)
    assert [e["type"] for e in events] == ["final"]
    assert events[0]["response"]["agent"] == "summit"
    assert len(fake_session.store[Goal]) == 1


def test_chat_stream_delegation_failure_falls_back_to_final(client, fake_session, monkeypatch):
    class InvalidEngine(DelegatingEngine):
        async def run_agent(self, slug, input_data, triggered_by, **kwargs):
            if kwargs.get("task") == "goal_extract":
                CALLS.append(
                    {"slug": slug, "input": input_data, "kwargs": kwargs,
                     "triggered_by": triggered_by}
                )
                return SimpleNamespace(id=uuid4(), output_data={"result": "not json"})
            return await super().run_agent(slug, input_data, triggered_by, **kwargs)

    monkeypatch.setattr(chat_module, "AgentEngine", InvalidEngine)
    _noop_background_setup(monkeypatch)
    _seed_agents(fake_session)
    CALLS.clear()

    response = client.post(
        "/api/chat?stream=true",
        json={"message": "želim kupiti poklon za mamu, cilj je 100 KM do 20. februara"},
    )

    events = _ndjson(response)
    types = [e["type"] for e in events]
    # Goals delegation fails, schedule (date signal) still succeeds,
    # and the stream ends in a normal final answer.
    assert types[0] == "routed"
    assert "delegation_failed" in types
    assert types[-1] == "final"
    assert events[-1]["response"]["reply"] == "Here is the plan."
    assert fake_session.store[Goal] == []


def test_chat_stream_final_failure_is_single_error_event(client, fake_session, monkeypatch):
    from app.services.llm_router import LLMRouterError

    class FailingEngine(DelegatingEngine):
        async def run_agent(self, slug, input_data, triggered_by, **kwargs):
            if slug == "neuro":
                raise LLMRouterError("provider down")
            return await super().run_agent(slug, input_data, triggered_by, **kwargs)

    monkeypatch.setattr(chat_module, "AgentEngine", FailingEngine)
    _noop_background_setup(monkeypatch)
    _seed_agents(fake_session)

    response = client.post("/api/chat?stream=true", json={"message": "zdravo"})

    events = _ndjson(response)
    assert len(events) == 1
    assert events[0]["type"] == "error"
    assert "provider down" in events[0]["detail"]
    assert fake_session.store[ChatMessage] == []


def test_conversations_are_isolated_and_listed(client, fake_session, monkeypatch):
    monkeypatch.setattr(chat_module, "AgentEngine", DelegatingEngine)
    _noop_background_setup(monkeypatch)
    _seed_agents(fake_session)
    CALLS.clear()
    first_id, second_id = uuid4(), uuid4()

    client.post(
        "/api/chat",
        json={"message": "zdravo iz prve sesije", "conversation_id": str(first_id)},
    )
    client.post(
        "/api/chat",
        json={"message": "nesto drugo u drugoj sesiji", "conversation_id": str(second_id)},
    )

    stored = fake_session.store[ChatMessage]
    assert {m.conversation_id for m in stored if m.agent_slug == "neuro"} == {first_id, second_id}

    first_history = client.get(f"/api/chat/history?agent=neuro&conversation_id={first_id}").json()
    assert [m["text"] for m in first_history] == ["zdravo iz prve sesije", "Here is the plan."]
    assert all(m["conversation_id"] == str(first_id) for m in first_history)

    convs = client.get("/api/chat/conversations?agent=neuro").json()
    assert len(convs) == 2
    previews = {c["preview"] for c in convs}
    assert previews == {"zdravo iz prve sesije", "nesto drugo u drugoj sesiji"}
    assert all(c["message_count"] == 2 for c in convs)


def test_inferred_financial_goal_waits_for_confirmation(client, fake_session, monkeypatch):
    monkeypatch.setattr(chat_module, "AgentEngine", DelegatingEngine)
    _noop_background_setup(monkeypatch)
    _seed_agents(fake_session)
    CALLS.clear()

    response = client.post(
        "/api/chat",
        json={"message": "mozda bih trebao cilj kupiti poklon curi do 15 augusta"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["pending_action_id"]
    assert body["auto_action_id"] is None
    assert fake_session.store[Goal] == []

    actions = client.get("/api/chat/actions").json()
    assert len(actions) == 1
    assert actions[0]["status"] == "pending"
    assert actions[0]["id"] == body["pending_action_id"]

    confirmed = client.post(f"/api/chat/actions/{body['pending_action_id']}/confirm")
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "applied"
    assert len(fake_session.store[Goal]) == 1

    again = client.post(f"/api/chat/actions/{body['pending_action_id']}/confirm")
    assert again.status_code == 409


def test_inferred_birthday_applies_auto_and_can_be_undone(client, fake_session, monkeypatch):
    monkeypatch.setattr(chat_module, "AgentEngine", DelegatingEngine)
    _noop_background_setup(monkeypatch)
    _seed_agents(fake_session)
    CALLS.clear()

    response = client.post(
        "/api/chat", json={"message": "curin rodjendan je 15 augusta"}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["auto_action_id"]
    assert body["pending_action_id"] is None
    assert len(fake_session.store[ScheduleEvent]) == 1

    undone = client.post(f"/api/chat/actions/{body['auto_action_id']}/undo")
    assert undone.status_code == 200
    assert undone.json()["status"] == "undone"
    assert fake_session.store[ScheduleEvent] == []


def test_neuro_delegation_to_car_updates_next_service(client, fake_session, monkeypatch):
    monkeypatch.setattr(chat_module, "AgentEngine", DelegatingEngine)
    _noop_background_setup(monkeypatch)
    _seed_agents(fake_session)
    vehicle = CarVehicle(make="Volkswagen", model="Golf", year=2019)
    fake_session.add(vehicle)
    CALLS.clear()

    response = client.post(
        "/api/chat",
        json={"message": "sljedeci mali servis je na 185000 kilometara"},
    )

    assert response.status_code == 200
    body = response.json()
    assert [s["kind"] for s in body["segments"]] == ["question", "summary", "answer"]
    assert body["segments"][1]["agent"] == "apex"
    assert vehicle.next_service_km == 185000
    assert CALLS[0]["kwargs"]["task"] == "car_extract"


def test_history_endpoint_returns_only_that_agent(client, fake_session):
    fake_session.add(
        ChatMessage(agent_slug="kinetix", role="user", text="coach?", created_at=datetime.now(timezone.utc))
    )
    fake_session.add(
        ChatMessage(agent_slug="neuro", role="assistant", text="hi", created_at=datetime.now(timezone.utc))
    )

    response = client.get("/api/chat/history?agent=kinetix")

    assert response.status_code == 200
    rows = response.json()
    assert len(rows) == 1
    assert rows[0]["text"] == "coach?"


def test_retention_deletes_old_and_trims_runs(client, fake_session, monkeypatch):
    async def fake_compress(session, *, force=False):
        return {"outcome": "done", "processed": 0}

    monkeypatch.setattr(neuro_module, "maybe_compress_neuro_memory", fake_compress)
    neuro, _kinetix = _seed_agents(fake_session)
    old_at = datetime(2026, 8, 1, tzinfo=timezone.utc)
    recent_at = datetime.now(timezone.utc) - timedelta(days=1)
    for slug, at in [("neuro", old_at), ("neuro", recent_at), ("kinetix", old_at)]:
        fake_session.store[ChatMessage].append(
            ChatMessage(
                id=uuid4(), agent_slug=slug, role="user", text="old or new", created_at=at
            )
        )
    fake_session.add(
        AgentRun(
            agent_id=neuro.id,
            triggered_by="user",
            status="done",
            input_data={"message": "hello", "memory": {"content": "x" * 5000}},
            output_data={"result": "hi", "provider": "p", "model": "m", "failures": []},
            created_at=old_at,
        )
    )

    result = asyncio.run(run_retention(fake_session, today=date(2026, 12, 18)))

    assert result["messages_deleted"] == 2
    remaining = fake_session.store[ChatMessage]
    assert len(remaining) == 1
    assert remaining[0].agent_slug == "neuro"
    run = fake_session.store[AgentRun][0]
    assert run.input_data["trimmed"] is True
    assert "memory" not in run.input_data
    assert run.output_data["provider"] == "p"
    assert "result" not in run.output_data
