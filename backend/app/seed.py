"""Seeds the default orchestrator agent, optionally syncs worker specs.

Idempotent: running it again never duplicates the neuro agent row.
Usage (from backend/):  python -m app.seed [--sync-specs]

--sync-specs copies each worker agent's spec file (its ``md_spec_path``)
into the DB ``instructions`` column, replacing stale copies. Worker
instructions in the DB take precedence over the file at runtime, so a
spec edit only takes effect after this sync (or a manual Settings edit).
Neuro is excluded: his spec file is the live source.
"""

import asyncio
import sys
from pathlib import Path

from sqlalchemy import select

from app.core.database import async_session_factory
from app.models.agent import Agent

REPO_ROOT = Path(__file__).resolve().parents[2]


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


# Workers created in Settings carry their instructions in the DB and no
# md_spec_path; these are their source files in the repo.
SPEC_FILES_BY_SLUG = {
    "apex": "agents_specs/car.md",
    "argus": "agents_specs/hunt.md",
    "atlas": "agents_specs/projects.md",
    "herald": "agents_specs/schedule.md",
    "ledger": "agents_specs/finance.md",
    "summit": "agents_specs/goals.md",
}


async def sync_specs() -> None:
    async with async_session_factory() as session:
        agents = list(
            (
                await session.execute(
                    select(Agent).where(Agent.role == "worker")
                )
            ).scalars().all()
        )
        updated = 0
        for agent in agents:
            rel_path = agent.md_spec_path or SPEC_FILES_BY_SLUG.get(agent.slug)
            if not rel_path:
                print(f"SKIP {agent.slug}: no spec file mapping")
                continue
            path = REPO_ROOT / rel_path
            if not path.is_file():
                print(f"SKIP {agent.slug}: spec file not found ({rel_path})")
                continue
            text = path.read_text(encoding="utf-8")
            if agent.instructions == text and agent.md_spec_path == rel_path:
                print(f"OK   {agent.slug}: already in sync")
                continue
            agent.instructions = text
            agent.md_spec_path = rel_path
            updated += 1
            print(f"SYNC {agent.slug}: instructions updated from {rel_path}")
        if updated:
            await session.commit()
        print(f"Done: {updated} agent(s) updated.")


async def main() -> None:
    if "--sync-specs" in sys.argv:
        await sync_specs()
    else:
        await seed_neuro()


if __name__ == "__main__":
    asyncio.run(main())
