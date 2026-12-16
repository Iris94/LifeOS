import time

from openai import APIConnectionError, APIStatusError, AsyncOpenAI
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decrypt_api_key
from app.models.agent import Agent
from app.models.ai_provider import AiProvider


class LLMRouterError(RuntimeError):
    """A provider/configuration problem safe to show to the user (no secrets)."""


class LLMRouter:
    """Standardised OpenAI-compatible client factory.

    Every call builds a client from the provider row bound to the agent:
    `base_url` in the database plus the Fernet-decrypted API key. Nothing
    is tied to a single provider (DeepSeek, Gemini, OpenRouter, local...).
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def create_client(self, provider: AiProvider) -> AsyncOpenAI:
        try:
            api_key = decrypt_api_key(provider.api_key_encrypted)
        except RuntimeError as exc:
            raise LLMRouterError(
                f"Provider '{provider.name}' API key cannot be decrypted (check FERNET_KEY)"
            ) from exc
        return AsyncOpenAI(api_key=api_key, base_url=provider.base_url, timeout=60.0)

    @staticmethod
    def model_for(agent: Agent, provider: AiProvider) -> str:
        return agent.model_override or provider.default_model

    async def _provider_for_agent(self, agent: Agent) -> AiProvider:
        if agent.provider_id is None:
            raise LLMRouterError(
                f"Agent '{agent.slug}' has no provider assigned (assign one in Settings)"
            )
        provider = await self._session.get(AiProvider, agent.provider_id)
        if provider is None:
            raise LLMRouterError(f"Agent '{agent.slug}' provider no longer exists")
        if not provider.is_active:
            raise LLMRouterError(f"Provider '{provider.name}' is inactive")
        return provider

    async def chat_completion(
        self, agent: Agent, messages: list[dict[str, str]]
    ) -> tuple[str, int | None, int | None, str]:
        provider = await self._provider_for_agent(agent)
        model = self.model_for(agent, provider)
        client = self.create_client(provider)
        try:
            response = await client.chat.completions.create(model=model, messages=messages)
        except APIConnectionError as exc:
            raise LLMRouterError(
                f"Could not connect to provider '{provider.name}' at {provider.base_url}"
            ) from exc
        except APIStatusError as exc:
            raise LLMRouterError(
                f"Provider '{provider.name}' returned HTTP {exc.status_code} "
                f"for model '{model}' (check API key and model name)"
            ) from exc

        content = ""
        if response.choices:
            message = response.choices[0].message
            content = message.content or ""
        usage = getattr(response, "usage", None)
        tokens_in = getattr(usage, "prompt_tokens", None) if usage else None
        tokens_out = getattr(usage, "completion_tokens", None) if usage else None
        return content, tokens_in, tokens_out, model

    async def test_connection(self, provider: AiProvider) -> int:
        """Ping the provider with a 1-token completion. Returns latency in ms."""
        client = self.create_client(provider)
        started = time.perf_counter()
        try:
            await client.chat.completions.create(
                model=provider.default_model,
                messages=[{"role": "user", "content": "ping"}],
                max_tokens=1,
            )
        except APIConnectionError as exc:
            raise LLMRouterError(
                f"Could not connect to provider '{provider.name}' at {provider.base_url}"
            ) from exc
        except APIStatusError as exc:
            raise LLMRouterError(
                f"Provider '{provider.name}' returned HTTP {exc.status_code} "
                f"for model '{provider.default_model}' (check API key and model name)"
            ) from exc
        return round((time.perf_counter() - started) * 1000)
