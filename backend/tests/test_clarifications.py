import asyncio
import json
from types import SimpleNamespace

import app.api.chat as chat_module
import app.services.clarifications as clarifications_module
import app.services.neuro as neuro_module
from app.models.chat_message import ChatMessage
from app.models.domain_document import DomainDocument
from app.services.clarifications import looks_uncertain, maybe_clarification


def test_looks_uncertain_markers():
    assert looks_uncertain("ne znam da li da računam kalorije")
    assert looks_uncertain("možda je subscriptions?")
    assert looks_uncertain("should I add this to the calendar?")
    assert not looks_uncertain("Gym membership, 50 KM monthly")
    assert not looks_uncertain("Registration paid")


class FakeClarifyEngine:
    def __init__(self, session):
        pass

    async def run_agent(self, slug, input_data, triggered_by, **kwargs):
        from uuid import uuid4

        result = {
            "needs_clarification": True,
            "question": "Should this repeat monthly or was it one-time?",
            "proposed_rule": None,
        }
        return SimpleNamespace(id=uuid4(), output_data={"result": json.dumps(result)})


def test_maybe_clarification_asks_only_when_uncertain(fake_session, monkeypatch):
    monkeypatch.setattr(clarifications_module, "AgentEngine", FakeClarifyEngine)
    agent = SimpleNamespace(slug="ledger", domain="finances")

    asked = asyncio.run(
        maybe_clarification(
            fake_session,
            agent,
            domain="finances",
            title="Gym membership",
            context={"kind": "domain_entry"},
            user_text="ne znam da li je ovo svaki mjesec ili jednokratno",
        )
    )
    assert asked is not None
    assert asked["agent_slug"] == "ledger"
    assert "monthly" in asked["question"]

    # Certain text never reaches the model.
    certain = asyncio.run(
        maybe_clarification(
            fake_session,
            agent,
            domain="finances",
            title="Gym",
            context={},
            user_text="Gym membership 50 KM",
        )
    )
    assert certain is None


class FakeAnswerEngine:
    def __init__(self, session):
        pass

    async def get_agent(self, slug):
        from uuid import uuid4

        return SimpleNamespace(id=uuid4(), slug=slug, domain="finances")

    async def run_agent(self, slug, input_data, triggered_by, **kwargs):
        from uuid import uuid4

        assert kwargs.get("task") == "clarify_answer"
        result = {
            "reply": "Got it — gym memberships from Body will be recurring.",
            "rule": "Gym memberships entered from Body are recurring monthly expenses.",
        }
        return SimpleNamespace(id=uuid4(), output_data={"result": json.dumps(result)})


class FakeNeuroClarifyEngine:
    """Neuro final answers plainly; the clarify task goes to Ledger."""

    def __init__(self, session):
        pass

    async def get_agent(self, slug):
        from uuid import uuid4

        domain = None if slug == "neuro" else "finances"
        return SimpleNamespace(id=uuid4(), slug=slug, domain=domain, name=slug.title())

    async def run_agent(self, slug, input_data, triggered_by, **kwargs):
        from uuid import uuid4

        if kwargs.get("task") == "clarify_answer":
            assert slug == "ledger"
            assert triggered_by == "neuro"
            result = {
                "reply": "Got it — gym memberships from Body will be recurring.",
                "rule": "Gym memberships entered from Body are recurring monthly expenses.",
            }
            return SimpleNamespace(id=uuid4(), output_data={"result": json.dumps(result)})
        return SimpleNamespace(id=uuid4(), output_data={"result": "Zapisano kao pravilo."})


def test_clarify_answer_via_neuro_delegates_and_stores_rule(client, fake_session, monkeypatch):
    monkeypatch.setattr(chat_module, "AgentEngine", FakeNeuroClarifyEngine)

    async def _noop_background():
        return None

    monkeypatch.setattr(neuro_module, "compress_neuro_memory_background", _noop_background)

    response = client.post(
        "/api/chat",
        json={
            "message": "It repeats every month",
            "agent": "neuro",
            "clarification": {
                "question": "Should this repeat monthly or was it one-time?",
                "title": "Gym membership",
                "agent_slug": "ledger",
                "context": {"entry_kind": "recurring"},
            },
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["agent"] == "neuro"
    assert [s["kind"] for s in body["segments"]] == ["question", "summary", "answer"]
    assert body["segments"][1]["agent"] == "ledger"
    docs = fake_session.store[DomainDocument]
    assert len(docs) == 1
    assert "recurring monthly expenses" in docs[0].content_md
    # An event chat never enters the history.
    assert fake_session.store[ChatMessage] == []
    assert body["assistant_message_id"] is None


def test_clarify_answer_stores_rule_in_domain_document(client, fake_session, monkeypatch):
    monkeypatch.setattr(chat_module, "AgentEngine", FakeAnswerEngine)

    response = client.post(
        "/api/chat",
        json={
            "message": "It repeats every month",
            "agent": "ledger",
            "clarification": {
                "question": "Should this repeat monthly or was it one-time?",
                "title": "Gym membership",
                "context": {"entry_kind": "recurring"},
            },
        },
    )

    assert response.status_code == 200
    assert "recurring" in response.json()["reply"]
    docs = fake_session.store[DomainDocument]
    assert len(docs) == 1
    assert "Gym memberships entered from Body are recurring" in docs[0].content_md
