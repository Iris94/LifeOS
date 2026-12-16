import asyncio
from types import SimpleNamespace
from uuid import uuid4

import pytest

import app.services.llm_router as llm_router_module
from app.core.security import encrypt_api_key
from app.models.agent import Agent
from app.models.ai_provider import AiProvider
from app.services.llm_router import LLMRouter, LLMRouterError
from fakes import FakeSession


class FakeCompletions:
    captured: dict = {}

    async def create(self, **kwargs):
        FakeCompletions.captured = kwargs
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="pong"))],
            usage=SimpleNamespace(prompt_tokens=3, completion_tokens=1),
        )


class FakeAsyncOpenAI:
    instances: list = []

    def __init__(self, api_key=None, base_url=None, timeout=None):
        self.api_key = api_key
        self.base_url = base_url
        self.timeout = timeout
        self.chat = SimpleNamespace(completions=FakeCompletions())
        FakeAsyncOpenAI.instances.append(self)


@pytest.fixture
def fake_openai(monkeypatch):
    FakeAsyncOpenAI.instances.clear()
    FakeCompletions.captured = {}
    monkeypatch.setattr(llm_router_module, "AsyncOpenAI", FakeAsyncOpenAI)
    return FakeAsyncOpenAI


def make_provider(**overrides) -> AiProvider:
    provider = AiProvider(
        name="Test Provider",
        base_url="https://example.test/v1",
        api_key_encrypted=encrypt_api_key("sk-secret-123"),
        default_model="model-a",
        is_active=True,
    )
    provider.id = uuid4()
    for key, value in overrides.items():
        setattr(provider, key, value)
    return provider


def test_create_client_uses_stored_base_url_and_decrypted_key(fake_openai):
    provider = make_provider()
    router = LLMRouter(session=object())

    client = router.create_client(provider)

    assert client is fake_openai.instances[-1]
    assert client.api_key == "sk-secret-123"
    assert client.base_url == "https://example.test/v1"


def test_test_connection_pings_default_model(fake_openai):
    provider = make_provider()
    router = LLMRouter(session=object())

    latency_ms = asyncio.run(router.test_connection(provider))

    assert isinstance(latency_ms, int) and latency_ms >= 0
    assert FakeCompletions.captured["model"] == "model-a"
    assert FakeCompletions.captured["max_tokens"] == 1


def test_chat_completion_through_assigned_provider(fake_openai):
    provider = make_provider()
    agent = Agent(
        slug="neuro",
        name="Neuro",
        role="orchestrator",
        md_spec_path="agents_specs/neuro.md",
        provider_id=provider.id,
        is_active=True,
    )
    session = FakeSession()
    session.store[AiProvider].append(provider)
    router = LLMRouter(session=session)

    content, tokens_in, tokens_out, model = asyncio.run(
        router.chat_completion(agent, [{"role": "user", "content": "hi"}])
    )

    assert content == "pong"
    assert (tokens_in, tokens_out, model) == (3, 1, "model-a")
    assert fake_openai.instances[-1].api_key == "sk-secret-123"


def test_undecryptable_key_raises_router_error(fake_openai):
    provider = make_provider(api_key_encrypted="not-a-valid-ciphertext")
    router = LLMRouter(session=object())

    with pytest.raises(LLMRouterError, match="cannot be decrypted"):
        router.create_client(provider)
