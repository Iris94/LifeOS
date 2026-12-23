"""Which provider to ask next, and how long to wait for it.

The agent's own provider always goes first. When it does not answer, the other
active providers follow in the order they were added in Settings. A provider
that just failed moves to the back of the queue for a short while, so only the
first message pays for the wait and not every one after it.
"""

import time
from uuid import UUID

from app.models.ai_provider import AiProvider

# How long a model may stay silent before the next provider is asked. This is
# the wait for the first words only: an answer that is being written is never
# cut off, however long it takes.
FIRST_TOKEN_SECONDS = 8.0
# Nobody left to ask, so it is better to wait than to give up.
LAST_FIRST_TOKEN_SECONDS = 45.0
# Work that only the agent's own provider may do, often with a model that
# thinks for minutes before the first word.
DEEP_FIRST_TOKEN_SECONDS = 600.0
COOLDOWN_SECONDS = 120.0

# In memory on purpose: losing it on a restart only costs one extra wait.
_failed_until: dict[UUID, float] = {}


def mark_failed(provider: AiProvider) -> None:
    _failed_until[provider.id] = time.monotonic() + COOLDOWN_SECONDS


def mark_healthy(provider: AiProvider) -> None:
    _failed_until.pop(provider.id, None)


def is_cooling_down(provider: AiProvider) -> bool:
    return _failed_until.get(provider.id, 0.0) > time.monotonic()


def order_providers(
    providers: list[AiProvider], assigned_id: UUID | None
) -> list[AiProvider]:
    """Active providers in the order to try them; `providers` comes oldest first."""
    active = [provider for provider in providers if provider.is_active]
    # sorted() is stable, so equal providers keep the order they came in.
    return sorted(
        active,
        key=lambda provider: (is_cooling_down(provider), provider.id != assigned_id),
    )


def first_token_limit(position: int, total: int) -> float:
    return LAST_FIRST_TOKEN_SECONDS if position == total - 1 else FIRST_TOKEN_SECONDS
