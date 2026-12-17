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

    async def run_agent(self, slug, input_data, triggered_by):
        captured["slug"] = slug
        captured["input"] = input_data
        captured["triggered_by"] = triggered_by
        return SimpleNamespace(
            status="done", output_data={"result": "Hello from Neuro"}
        )


class FailingEngine:
    def __init__(self, session):
        pass

    async def run_agent(self, slug, input_data, triggered_by):
        raise LLMRouterError("provider down")


class MissingEngine:
    def __init__(self, session):
        pass

    async def run_agent(self, slug, input_data, triggered_by):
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
    assert response.json() == {"reply": "Hello from Neuro", "agent": "neuro"}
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


def test_chat_provider_failure_is_502(client, monkeypatch):
    monkeypatch.setattr(chat_module, "AgentEngine", FailingEngine)

    response = client.post("/api/chat", json={"message": "hi"})

    assert response.status_code == 502
    assert "provider down" in response.json()["detail"]


def test_chat_without_seeded_neuro_is_503(client, monkeypatch):
    monkeypatch.setattr(chat_module, "AgentEngine", MissingEngine)

    response = client.post("/api/chat", json={"message": "hi"})

    assert response.status_code == 503
