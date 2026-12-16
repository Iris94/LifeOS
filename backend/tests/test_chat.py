from types import SimpleNamespace

import app.api.chat as chat_module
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


def test_chat_returns_reply_and_passes_route_context(client, monkeypatch):
    monkeypatch.setattr(chat_module, "AgentEngine", FakeEngine)

    response = client.post(
        "/api/chat", json={"message": "hi", "current_route": "/health"}
    )

    assert response.status_code == 200
    assert response.json() == {"reply": "Hello from Neuro", "agent": "neuro"}
    assert captured["slug"] == "neuro"
    assert captured["input"] == {"message": "hi", "current_route": "/health"}
    assert captured["triggered_by"] == "user"


def test_chat_provider_failure_is_502(client, monkeypatch):
    monkeypatch.setattr(chat_module, "AgentEngine", FailingEngine)

    response = client.post("/api/chat", json={"message": "hi"})

    assert response.status_code == 502
    assert "provider down" in response.json()["detail"]


def test_chat_without_seeded_neuro_is_503(client, monkeypatch):
    monkeypatch.setattr(chat_module, "AgentEngine", MissingEngine)

    response = client.post("/api/chat", json={"message": "hi"})

    assert response.status_code == 503
