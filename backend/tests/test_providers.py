from uuid import UUID, uuid4

import app.api.providers as providers_module
from app.core.security import decrypt_api_key
from app.models.agent import Agent
from app.models.ai_provider import AiProvider
from app.services.llm_router import LLMRouterError

CREATE_PAYLOAD = {
    "name": "DeepSeek",
    "base_url": "https://api.deepseek.com/v1",
    "api_key": "sk-live-secret",
    "default_model": "deepseek-chat",
}


def test_create_provider_encrypts_key_and_hides_it(client, fake_session):
    response = client.post("/api/providers", json=CREATE_PAYLOAD)

    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "DeepSeek"
    assert "api_key" not in body
    assert "api_key_encrypted" not in body

    stored: AiProvider = fake_session.store[AiProvider][0]
    assert stored.api_key_encrypted != "sk-live-secret"
    assert decrypt_api_key(stored.api_key_encrypted) == "sk-live-secret"


def test_list_get_and_404(client):
    created = client.post("/api/providers", json=CREATE_PAYLOAD).json()

    listing = client.get("/api/providers")
    assert listing.status_code == 200
    assert [row["id"] for row in listing.json()] == [created["id"]]

    fetched = client.get(f"/api/providers/{created['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["default_model"] == "deepseek-chat"

    assert client.get(f"/api/providers/{uuid4()}").status_code == 404


def test_update_rotates_key_only_when_provided(client, fake_session):
    created = client.post("/api/providers", json=CREATE_PAYLOAD).json()
    stored: AiProvider = fake_session.store[AiProvider][0]

    renamed = client.patch(f"/api/providers/{created['id']}", json={"name": "Renamed"})
    assert renamed.status_code == 200
    assert decrypt_api_key(stored.api_key_encrypted) == "sk-live-secret"

    rotated = client.patch(
        f"/api/providers/{created['id']}", json={"api_key": "sk-rotated"}
    )
    assert rotated.status_code == 200
    assert decrypt_api_key(stored.api_key_encrypted) == "sk-rotated"


def test_pasted_whitespace_around_the_key_is_removed(client, fake_session):
    created = client.post(
        "/api/providers", json={**CREATE_PAYLOAD, "api_key": " sk-live-secret\n"}
    ).json()
    stored: AiProvider = fake_session.store[AiProvider][0]
    assert decrypt_api_key(stored.api_key_encrypted) == "sk-live-secret"

    client.patch(f"/api/providers/{created['id']}", json={"api_key": "sk-rotated "})
    assert decrypt_api_key(stored.api_key_encrypted) == "sk-rotated"

    blank = client.patch(f"/api/providers/{created['id']}", json={"api_key": "  "})
    assert blank.status_code == 422


def test_delete_blocked_while_assigned_then_succeeds(client, fake_session):
    created = client.post("/api/providers", json=CREATE_PAYLOAD).json()
    provider_id = created["id"]
    fake_session.store[Agent].append(
        Agent(
            slug="neuro",
            name="Neuro",
            role="orchestrator",
            md_spec_path="agents_specs/neuro.md",
            provider_id=UUID(provider_id),
        )
    )

    blocked = client.delete(f"/api/providers/{provider_id}")
    assert blocked.status_code == 409

    fake_session.store[Agent].clear()
    deleted = client.delete(f"/api/providers/{provider_id}")
    assert deleted.status_code == 204
    assert client.get(f"/api/providers/{provider_id}").status_code == 404


class OkRouter:
    def __init__(self, session):
        pass

    async def test_connection(self, provider):
        return 42


class FailingRouter:
    def __init__(self, session):
        pass

    async def test_connection(self, provider):
        raise LLMRouterError("provider down")


def test_test_connection_success_and_failure(client, monkeypatch):
    created = client.post("/api/providers", json=CREATE_PAYLOAD).json()

    monkeypatch.setattr(providers_module, "LLMRouter", OkRouter)
    ok = client.post(f"/api/providers/{created['id']}/test")
    assert ok.status_code == 200
    assert ok.json() == {
        "ok": True,
        "provider_id": created["id"],
        "model": "deepseek-chat",
        "latency_ms": 42,
        "error": None,
    }

    monkeypatch.setattr(providers_module, "LLMRouter", FailingRouter)
    failed = client.post(f"/api/providers/{created['id']}/test")
    assert failed.status_code == 200
    body = failed.json()
    assert body["ok"] is False
    assert body["error"] == "provider down"
    assert body["latency_ms"] is None
