import asyncio
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from openai import APIConnectionError, APIStatusError, APITimeoutError

import app.services.llm_router as llm_router_module
from app.core.security import encrypt_api_key
from app.models.agent import Agent
from app.models.ai_provider import AiProvider
from app.services import provider_fallback
from app.services.llm_router import LLMRouter, LLMRouterError
from fakes import FakeSession


def chunk(text=None, usage=None):
    choices = [] if text is None else [SimpleNamespace(delta=SimpleNamespace(content=text))]
    return SimpleNamespace(choices=choices, usage=usage)


class FakeCompletions:
    captured: dict = {}
    error: Exception | None = None
    # Per model: an exception to raise, or seconds of silence before each word.
    behaviour: dict = {}
    asked: list = []

    async def create(self, **kwargs):
        FakeCompletions.captured = kwargs
        FakeCompletions.asked.append(kwargs["model"])
        if FakeCompletions.error is not None:
            raise FakeCompletions.error
        behaviour = FakeCompletions.behaviour.get(kwargs["model"], 0)
        if isinstance(behaviour, Exception):
            raise behaviour
        if kwargs.get("stream"):
            return self._stream(behaviour)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="pong"))],
            usage=SimpleNamespace(prompt_tokens=3, completion_tokens=1),
        )

    async def _stream(self, pauses):
        for word, pause in zip(("po", "ng"), pauses if pauses else (0, 0)):
            await asyncio.sleep(pause)
            yield chunk(word)
        yield chunk(usage=SimpleNamespace(prompt_tokens=3, completion_tokens=1))


class FakeAsyncOpenAI:
    instances: list = []

    def __init__(self, api_key=None, base_url=None, timeout=None, max_retries=None):
        self.api_key = api_key
        self.base_url = base_url
        self.timeout = timeout
        self.max_retries = max_retries
        self.chat = SimpleNamespace(completions=FakeCompletions())
        FakeAsyncOpenAI.instances.append(self)

    async def close(self):
        pass


@pytest.fixture
def fake_openai(monkeypatch):
    FakeAsyncOpenAI.instances.clear()
    FakeCompletions.captured = {}
    FakeCompletions.error = None
    FakeCompletions.behaviour = {}
    FakeCompletions.asked = []
    provider_fallback._failed_until.clear()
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
    # One short attempt: the user is watching a loader.
    assert fake_openai.instances[-1].timeout == 20.0
    assert fake_openai.instances[-1].max_retries == 0


REQUEST = httpx.Request("POST", "https://example.test/v1/chat/completions")


def status_error(code: int) -> APIStatusError:
    return APIStatusError("boom", response=httpx.Response(code, request=REQUEST), body=None)


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (APITimeoutError(request=REQUEST), "did not answer in time"),
        (APIConnectionError(request=REQUEST), "Could not connect"),
        (status_error(401), "API key was rejected"),
        (status_error(404), "is not available"),
        (status_error(429), "quota"),
        (status_error(503), "overloaded"),
    ],
)
def test_errors_name_the_real_cause(fake_openai, error, message):
    FakeCompletions.error = error

    with pytest.raises(LLMRouterError, match=message):
        asyncio.run(LLMRouter(session=object()).test_connection(make_provider()))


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

    reply = asyncio.run(
        LLMRouter(session=session).chat_completion(agent, [{"role": "user", "content": "hi"}])
    )

    assert (reply.content, reply.provider, reply.model) == ("pong", "Test Provider", "model-a")
    assert (reply.tokens_in, reply.tokens_out, reply.failures) == (3, 1, [])
    assert fake_openai.instances[-1].api_key == "sk-secret-123"


def ask_neuro(*providers, model_override=None):
    """Neuro is assigned to the first provider."""
    agent = Agent(
        slug="neuro", provider_id=providers[0].id, model_override=model_override
    )
    session = FakeSession()
    session.store[AiProvider].extend(providers)
    return asyncio.run(
        LLMRouter(session=session).chat_completion(agent, [{"role": "user", "content": "hi"}])
    )


def google_and_deepseek():
    return (
        make_provider(name="Google", default_model="flash"),
        make_provider(name="DeepSeek", default_model="chat"),
    )


@pytest.mark.parametrize("code", [401, 404, 429, 503])
def test_failed_provider_hands_over_to_the_next_one(fake_openai, code):
    FakeCompletions.behaviour = {"flash": status_error(code)}

    reply = ask_neuro(*google_and_deepseek())

    assert (reply.content, reply.provider, reply.model) == ("pong", "DeepSeek", "chat")
    assert len(reply.failures) == 1 and f"HTTP {code}" in reply.failures[0]


def test_silent_provider_is_dropped_after_the_first_token_limit(fake_openai, monkeypatch):
    monkeypatch.setattr(provider_fallback, "FIRST_TOKEN_SECONDS", 0.05)
    FakeCompletions.behaviour = {"flash": (30, 0)}

    reply = ask_neuro(*google_and_deepseek())

    assert reply.provider == "DeepSeek"
    assert "did not answer in time" in reply.failures[0]


def test_slow_answer_that_has_started_is_not_cut_off(fake_openai, monkeypatch):
    monkeypatch.setattr(provider_fallback, "FIRST_TOKEN_SECONDS", 0.05)
    FakeCompletions.behaviour = {"flash": (0, 0.2)}

    reply = ask_neuro(*google_and_deepseek())

    assert (reply.content, reply.provider) == ("pong", "Google")


def test_failed_provider_is_asked_last_until_it_cools_down(fake_openai, monkeypatch):
    google, deepseek = google_and_deepseek()
    FakeCompletions.behaviour = {"flash": status_error(503)}
    ask_neuro(google, deepseek)

    ask_neuro(google, deepseek)
    assert FakeCompletions.asked == ["flash", "chat", "chat"]

    monkeypatch.setitem(provider_fallback._failed_until, google.id, 0.0)
    FakeCompletions.behaviour = {}
    assert ask_neuro(google, deepseek).provider == "Google"


def test_cached_tokens_are_read_and_a_cut_answer_is_refused(monkeypatch):
    def reply(finish_reason):
        async def stream():
            yield SimpleNamespace(
                choices=[SimpleNamespace(
                    delta=SimpleNamespace(content="Hi"), finish_reason=finish_reason)],
                usage=SimpleNamespace(
                    prompt_tokens=9, completion_tokens=1,
                    prompt_tokens_details=SimpleNamespace(cached_tokens=7)),
            )

        async def create(**kwargs):
            return stream()

        async def close():
            return None

        return SimpleNamespace(
            chat=SimpleNamespace(completions=SimpleNamespace(create=create)), close=close)

    router = LLMRouter(None)
    provider = SimpleNamespace(name="P")
    monkeypatch.setattr(router, "create_client", lambda *a, **k: reply("stop"))
    answer = asyncio.run(router._ask(provider, "m", [], 5, whole_answer=True))
    assert (answer.content, answer.tokens_in, answer.tokens_cached) == ("Hi", 9, 7)
    monkeypatch.setattr(router, "create_client", lambda *a, **k: reply("length"))
    with pytest.raises(LLMRouterError, match="output limit"):
        asyncio.run(router._ask(provider, "m", [], 5, whole_answer=True))


def test_model_override_is_not_sent_to_another_provider(fake_openai):
    FakeCompletions.behaviour = {"flash-pro": status_error(503)}

    ask_neuro(*google_and_deepseek(), model_override="flash-pro")

    assert FakeCompletions.asked == ["flash-pro", "chat"]


def test_real_client_hands_over_when_nothing_listens():
    # No fake here: the real SDK has to accept our timeouts and raise our errors.
    provider_fallback._failed_until.clear()
    google, deepseek = google_and_deepseek()
    google.base_url = deepseek.base_url = "http://127.0.0.1:9/v1"

    with pytest.raises(LLMRouterError, match="Google: Could not connect.*DeepSeek: Could not"):
        ask_neuro(google, deepseek)


def test_inactive_provider_is_never_asked(fake_openai):
    google, deepseek = google_and_deepseek()
    deepseek.is_active = False
    FakeCompletions.behaviour = {"flash": status_error(503)}

    with pytest.raises(LLMRouterError, match="No provider answered. Google"):
        ask_neuro(google, deepseek)
    assert FakeCompletions.asked == ["flash"]


def test_undecryptable_key_raises_router_error(fake_openai):
    provider = make_provider(api_key_encrypted="not-a-valid-ciphertext")
    router = LLMRouter(session=object())

    with pytest.raises(LLMRouterError, match="cannot be decrypted"):
        router.create_client(provider)
