import asyncio
import logging
import time
from dataclasses import dataclass, field

import httpx

from openai import (
    APIConnectionError,
    APIError,
    APIStatusError,
    APITimeoutError,
    AsyncOpenAI,
    Timeout,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decrypt_api_key
from app.models.agent import Agent
from app.models.ai_provider import AiProvider
from app.services import provider_fallback

logger = logging.getLogger(__name__)


class LLMRouterError(RuntimeError):
    """A provider/configuration problem safe to show to the user (no secrets)."""


CONNECT_TIMEOUT_SECONDS = 5.0
# Longest pause inside an answer that has already started.
STALL_TIMEOUT_SECONDS = 20.0
# Someone is watching a loader during a test, so it fails fast and never retries.
TEST_TIMEOUT_SECONDS = 20.0


def _silent(model: str) -> str:
    return (
        f"Model '{model}' did not answer in time. It may be overloaded; "
        "try again later or use another model"
    )


def _describe_error(exc: APIError, provider: AiProvider, model: str) -> LLMRouterError:
    """Say what went wrong in words that point at the setting to change."""
    # APITimeoutError is a subclass of APIConnectionError, so it goes first:
    # the server was reached, it just never answered.
    if isinstance(exc, APITimeoutError):
        return LLMRouterError(_silent(model))
    if isinstance(exc, APIConnectionError):
        return LLMRouterError(
            f"Could not connect to provider '{provider.name}' at {provider.base_url}"
        )
    if isinstance(exc, APIStatusError):
        code = exc.status_code
        if code in (401, 403):
            reason = "the API key was rejected"
        elif code == 404:
            reason = f"model '{model}' is not available for this key, or the base URL is wrong"
        elif code == 429:
            reason = "rate limit or quota reached"
        elif code >= 500:
            reason = f"model '{model}' is overloaded or down; try again later or use another model"
        else:
            reason = f"check the API key and model '{model}'"
        return LLMRouterError(f"Provider '{provider.name}' returned HTTP {code}: {reason}")
    return LLMRouterError(
        f"Provider '{provider.name}' sent an unexpected response for model '{model}'"
    )


@dataclass
class LLMReply:
    content: str
    provider: str
    model: str
    tokens_in: int | None = None
    tokens_out: int | None = None
    # The part of tokens_in the provider had cached; None when it does not say.
    tokens_cached: int | None = None
    # Why earlier providers were skipped, in the order they were asked.
    failures: list[str] = field(default_factory=list)


class LLMRouter:
    """Standardised OpenAI-compatible client factory.

    Every call builds a client from the provider row bound to the agent:
    `base_url` in the database plus the Fernet-decrypted API key. Nothing
    is tied to a single provider (DeepSeek, Gemini, OpenRouter, local...).
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def create_client(
        self,
        provider: AiProvider,
        timeout: float | Timeout = STALL_TIMEOUT_SECONDS,
    ) -> AsyncOpenAI:
        try:
            api_key = decrypt_api_key(provider.api_key_encrypted)
        except RuntimeError as exc:
            raise LLMRouterError(
                f"Provider '{provider.name}' API key cannot be decrypted (check FERNET_KEY)"
            ) from exc
        return AsyncOpenAI(
            api_key=api_key,
            base_url=provider.base_url,
            timeout=timeout,
            # Trying again is the job of the fallback, with another provider.
            max_retries=0,
        )

    @staticmethod
    def model_for(agent: Agent, provider: AiProvider) -> str:
        # The override names a model of the agent's own provider; another
        # provider would not know it.
        if agent.model_override and provider.id == agent.provider_id:
            return agent.model_override
        return provider.default_model

    async def _providers_for_agent(self, agent: Agent) -> list[AiProvider]:
        if agent.provider_id is None:
            raise LLMRouterError(
                f"Agent '{agent.slug}' has no provider assigned (assign one in Settings)"
            )
        result = await self._session.execute(
            select(AiProvider).order_by(AiProvider.created_at)
        )
        providers = provider_fallback.order_providers(
            list(result.scalars().all()), agent.provider_id
        )
        if not providers:
            raise LLMRouterError("There is no active provider (add one in Settings)")
        return providers

    async def chat_completion(
        self,
        agent: Agent,
        messages: list[dict[str, str]],
        json_mode: bool = False,
        own_provider_only: bool = False,
    ) -> LLMReply:
        """Ask the agent's provider; when it fails or stays silent, ask the next.
        With `json_mode` the provider is asked for a JSON object reply. With
        `own_provider_only` nobody else may see the messages; there is also
        nobody to hand over to, so that model gets time to think."""
        providers = await self._providers_for_agent(agent)
        if own_provider_only:
            return await self._ask_own(agent, providers, messages, json_mode)
        failures: list[str] = []
        for position, provider in enumerate(providers):
            limit = provider_fallback.first_token_limit(position, len(providers))
            try:
                reply = await self._ask(
                    provider,
                    self.model_for(agent, provider),
                    messages,
                    limit,
                    json_mode=json_mode,
                )
            except LLMRouterError as exc:
                provider_fallback.mark_failed(provider)
                failures.append(f"{provider.name}: {exc}")
                logger.warning("Provider '%s' failed: %s", provider.name, exc)
                continue
            provider_fallback.mark_healthy(provider)
            reply.failures = failures
            return reply
        raise LLMRouterError("No provider answered. " + " | ".join(failures))

    async def _ask_own(
        self,
        agent: Agent,
        providers: list[AiProvider],
        messages: list[dict[str, str]],
        json_mode: bool,
    ) -> LLMReply:
        own = next((p for p in providers if p.id == agent.provider_id), None)
        if own is None:
            raise LLMRouterError(
                f"The provider of agent '{agent.slug}' is not active, and nobody else "
                "may see this content"
            )
        # The answer may take minutes; no transaction stays open meanwhile.
        await self._session.commit()
        return await self._ask(
            own,
            self.model_for(agent, own),
            messages,
            provider_fallback.DEEP_FIRST_TOKEN_SECONDS,
            json_mode=json_mode,
            whole_answer=True,
        )

    async def _ask(
        self,
        provider: AiProvider,
        model: str,
        messages: list[dict[str, str]],
        first_token_seconds: float,
        json_mode: bool = False,
        whole_answer: bool = False,
    ) -> LLMReply:
        """One attempt. Reads the answer as a stream, because that is the only
        way to tell a silent model from one that is writing a long answer."""
        timeout = Timeout(
            max(first_token_seconds, STALL_TIMEOUT_SECONDS),
            connect=CONNECT_TIMEOUT_SECONDS,
        )
        reply = LLMReply(content="", provider=provider.name, model=model)
        client = self.create_client(provider, timeout=timeout)
        try:
            async with asyncio.timeout(first_token_seconds) as waiting:
                stream = await client.chat.completions.create(
                    model=model,
                    messages=messages,
                    stream=True,
                    stream_options={"include_usage": True},
                    **(
                        {"response_format": {"type": "json_object"}}
                        if json_mode
                        else {}
                    ),
                )
                cut = False
                async for chunk in stream:
                    if chunk.choices:
                        reason = getattr(chunk.choices[0], "finish_reason", None)
                        cut = cut or reason == "length"
                    if chunk.choices and chunk.choices[0].delta.content:
                        waiting.reschedule(None)  # It is talking: stop the clock.
                        reply.content += chunk.choices[0].delta.content
                    if chunk.usage:
                        reply.tokens_in = chunk.usage.prompt_tokens
                        reply.tokens_out = chunk.usage.completion_tokens
                        details = getattr(chunk.usage, "prompt_tokens_details", None)
                        reply.tokens_cached = getattr(details, "cached_tokens", None)
                if cut and whole_answer:
                    raise LLMRouterError(
                        f"Model '{model}' stopped in the middle of its answer because it "
                        "reached its output limit"
                    )
        except TimeoutError as exc:
            raise LLMRouterError(_silent(model)) from exc
        except APIError as exc:
            raise _describe_error(exc, provider, model) from exc
        finally:
            await client.close()
        return reply

    async def test_connection(self, provider: AiProvider) -> int:
        """Ping the provider with a 1-token completion. Returns latency in ms."""
        client = self.create_client(provider, timeout=TEST_TIMEOUT_SECONDS)
        started = time.perf_counter()
        try:
            await client.chat.completions.create(
                model=provider.default_model,
                messages=[{"role": "user", "content": "ping"}],
                max_tokens=1,
            )
        except APIError as exc:
            raise _describe_error(exc, provider, provider.default_model) from exc
        finally:
            await client.close()
        provider_fallback.mark_healthy(provider)
        return round((time.perf_counter() - started) * 1000)

    async def provider_balance(self, provider: AiProvider) -> dict:
        """Remaining balance where the provider reports one (DeepSeek).

        Returns ``{"supported": bool, "balances": [...], "error": str | None}``
        and never raises; other providers simply do not report a balance.
        """
        if "api.deepseek.com" not in (provider.base_url or ""):
            return {"supported": False, "balances": [], "error": None}
        try:
            api_key = decrypt_api_key(provider.api_key_encrypted)
        except RuntimeError:
            return {
                "supported": True,
                "balances": [],
                "error": "Provider API key cannot be decrypted (check FERNET_KEY)",
            }
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                response = await client.get(
                    "https://api.deepseek.com/user/balance",
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Accept": "application/json",
                    },
                )
        except httpx.HTTPError:
            return {
                "supported": True,
                "balances": [],
                "error": "Could not reach DeepSeek",
            }
        if response.status_code != 200:
            return {
                "supported": True,
                "balances": [],
                "error": f"DeepSeek answered with HTTP {response.status_code}",
            }
        try:
            infos = response.json().get("balance_infos") or []
        except (ValueError, AttributeError):
            return {
                "supported": True,
                "balances": [],
                "error": "DeepSeek sent an unexpected answer",
            }
        balances = [
            {
                "currency": str(row.get("currency") or ""),
                "total_balance": str(row.get("total_balance") or ""),
                "granted_balance": str(row.get("granted_balance") or ""),
                "topped_up_balance": str(row.get("topped_up_balance") or ""),
            }
            for row in infos
            if isinstance(row, dict)
        ]
        return {"supported": True, "balances": balances, "error": None}
