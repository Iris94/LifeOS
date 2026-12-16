"""Seeds the default orchestrator agent.

Idempotent: running it again never duplicates the neuro agent row.
Usage (from backend/):  python -m app.seed
"""

import asyncio

from sqlalchemy import select

from app.core.database import async_session_factory
from app.models.agent import Agent


async def seed_neuro() -> None:
    async with async_session_factory() as session:
        result = await session.execute(select(Agent).where(Agent.slug == "neuro"))
        if result.scalars().first() is not None:
            print("Agent 'neuro' already exists, nothing to do.")
            return
        session.add(
            Agent(
                slug="neuro",
                name="Neuro",
                role="orchestrator",
                md_spec_path="agents_specs/neuro.md",
                provider_id=None,
                model_override=None,
                allowed_tools=[],
                cron_schedule=None,
                is_active=True,
            )
        )
        await session.commit()
        print("Seeded default agent 'neuro'. Assign a provider in Settings.")


async def main() -> None:
    await seed_neuro()


if __name__ == "__main__":
    asyncio.run(main())
