from types import SimpleNamespace

import app.api.chat as chat_module
import app.services.neuro as neuro_module
from app.models.domain_document import DomainDocument
from app.models.memory_note import MemoryNote
from app.services.agent_engine import AgentNotFoundError
from app.services.llm_router import LLMRouterError

captured: dict = {}


class FakeEngine:
    def __init__(self, session):
        captured["session"] = session

    async def get_agent(self, slug):
        return SimpleNamespace(slug=slug, domain="body")

    async def run_agent(self, slug, input_data, triggered_by, **kwargs):
        captured["slug"] = slug
        captured["input"] = input_data
        captured["triggered_by"] = triggered_by
        captured["kwargs"] = kwargs
        from uuid import uuid4

        return SimpleNamespace(
            id=uuid4(), status="done", output_data={"result": "Hello from Neuro"}
        )


class ModifyEngine:
    def __init__(self, session):
        captured["session"] = session

    async def get_agent(self, slug):
        return SimpleNamespace(slug=slug, domain="body")

    async def run_agent(self, slug, input_data, triggered_by, **kwargs):
        captured["slug"] = slug
        captured["input"] = input_data
        captured["kwargs"] = kwargs
        revised = {
            "reply": "Done — now 4 sets.",
            "title": "Push day v2",
            "rationale": "User asked for more volume.",
            "payload": {
                "name": "Push day v2",
                "environment": "home",
                "color_key": None,
                "icon_key": None,
                "is_timed": False,
                "duration_sec": None,
                "exercises": [
                    {
                        "exercise_id": "push-up",
                        "mode": "reps",
                        "sets": 4,
                        "reps": 10,
                        "duration_sec": None,
                        "weight_kg": None,
                    }
                ],
            },
        }
        import json
        from uuid import uuid4

        return SimpleNamespace(
            id=uuid4(), status="done", output_data={"result": json.dumps(revised)}
        )


class FailingEngine:
    def __init__(self, session):
        pass

    async def get_agent(self, slug):
        return SimpleNamespace(slug=slug, domain="body")

    async def run_agent(self, slug, input_data, triggered_by, **kwargs):
        raise LLMRouterError("provider down")


class MissingEngine:
    def __init__(self, session):
        pass

    async def run_agent(self, slug, input_data, triggered_by, **kwargs):
        raise AgentNotFoundError("Agent 'neuro' not found")


def test_chat_passes_memory_and_domain_documents_not_the_route(
    client, fake_session, monkeypatch
):
    monkeypatch.setattr(chat_module, "AgentEngine", FakeEngine)

    async def _noop_background():
        return None

    monkeypatch.setattr(
        neuro_module, "compress_neuro_memory_background", _noop_background
    )
    fake_session.add(
        DomainDocument(
            domain="neuro",
            title="Neuro memory",
            content_md="User prefers morning workouts.",
            version=3,
        )
    )
    fake_session.add(
        MemoryNote(kind="date", content="Call on 2026-12-20", expires_at=None)
    )
    fake_session.add(
        DomainDocument(
            domain="body",
            title="Body review",
            content_md="<!-- current-state:start -->\nBody state: consistent.\n<!-- current-state:end -->\n\n## Daily review\n\nTrained well.",
            version=2,
        )
    )

    # current_route is still accepted for compatibility but must not leak
    # into the model input: context is topical, not route-based.
    response = client.post(
        "/api/chat", json={"message": "how are my trainings?", "current_route": "/body"}
    )

    assert response.status_code == 200
    assert response.json()["reply"] == "Hello from Neuro"
    assert response.json()["agent"] == "neuro"
    assert response.json()["user_message_id"]
    assert response.json()["assistant_message_id"]
    assert captured["slug"] == "neuro"
    assert captured["triggered_by"] == "user"
    sent = captured["input"]
    assert sent["message"] == "how are my trainings?"
    assert "current_route" not in sent
    assert sent["memory"] == {
        "version": 3,
        "content": "User prefers morning workouts.",
    }
    assert len(sent["domain_documents"]) == 1
    body_doc = sent["domain_documents"][0]
    assert body_doc["domain"] == "body"
    assert "Body state: consistent." in body_doc["content"]
    assert sent["memory_notes"] == [
        {"kind": "date", "content": "Call on 2026-12-20", "expires_at": None}
    ]


def test_worker_chat_sends_only_its_domain_document(client, fake_session, monkeypatch):
    monkeypatch.setattr(chat_module, "AgentEngine", FakeEngine)
    fake_session.add(
        DomainDocument(
            domain="body",
            title="Body review",
            content_md="Body state: consistent.",
            version=2,
        )
    )

    response = client.post("/api/chat", json={"message": "how is my training?", "agent": "kinetix"})

    assert response.status_code == 200
    assert response.json()["agent"] == "kinetix"
    assert captured["slug"] == "kinetix"
    sent = captured["input"]
    assert sent["domain_document"]["domain"] == "body"
    assert "memory" not in sent
    assert "domain_documents" not in sent


def _seed_proposal(fake_session, *, status="pending"):
    from uuid import uuid4

    from app.models.agent import Agent
    from app.models.agent_proposal import AgentProposal

    agent = Agent(
        id=uuid4(), slug="kinetix", name="Kinetix", role="worker",
        domain="body", instructions="coach", is_active=True,
    )
    fake_session.add(agent)
    proposal = AgentProposal(
        id=uuid4(),
        domain="body",
        agent_id=agent.id,
        kind="workout_create",
        title="Push day",
        rationale="Start simple.",
        payload={
            "name": "Push day",
            "environment": "home",
            "color_key": None,
            "icon_key": None,
            "is_timed": False,
            "duration_sec": None,
            "exercises": [
                {
                    "exercise_id": "push-up",
                    "mode": "reps",
                    "sets": 3,
                    "reps": 10,
                    "duration_sec": None,
                    "weight_kg": None,
                }
            ],
        },
        status=status,
    )
    fake_session.add(proposal)
    return proposal


def test_modify_proposal_revises_payload_in_place(client, fake_session, monkeypatch):
    monkeypatch.setattr(chat_module, "AgentEngine", ModifyEngine)
    proposal = _seed_proposal(fake_session)

    response = client.post(
        "/api/chat",
        json={"message": "make it 4 sets", "proposal_id": str(proposal.id)},
    )

    assert response.status_code == 200
    assert response.json()["reply"] == "Done — now 4 sets."
    assert response.json()["agent"] == "kinetix"
    # An event chat never enters the history.
    assert response.json()["assistant_message_id"] is None
    assert captured["kwargs"].get("task") == "proposal_modify"
    assert proposal.status == "pending"
    assert proposal.title == "Push day v2"
    assert proposal.payload["name"] == "Push day v2"
    assert proposal.payload["exercises"][0]["sets"] == 4


def test_modify_decided_proposal_is_409(client, fake_session, monkeypatch):
    monkeypatch.setattr(chat_module, "AgentEngine", ModifyEngine)
    proposal = _seed_proposal(fake_session, status="rejected")

    response = client.post(
        "/api/chat",
        json={"message": "change it", "proposal_id": str(proposal.id)},
    )

    assert response.status_code == 409


def test_chat_provider_failure_is_502(client, monkeypatch):
    monkeypatch.setattr(chat_module, "AgentEngine", FailingEngine)

    response = client.post("/api/chat", json={"message": "hi"})

    assert response.status_code == 502
    assert "provider down" in response.json()["detail"]


def test_chat_without_seeded_neuro_is_503(client, monkeypatch):
    monkeypatch.setattr(chat_module, "AgentEngine", MissingEngine)

    response = client.post("/api/chat", json={"message": "hi"})

    assert response.status_code == 503
