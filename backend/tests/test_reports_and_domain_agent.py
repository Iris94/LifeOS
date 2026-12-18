import asyncio
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from app.models.agent import Agent
from app.services.agent_engine import find_domain_agent
from app.services.reports import create_report
from tests.fakes import FakeSession

BASE = datetime(2026, 1, 1, tzinfo=timezone.utc)


def _agent(slug, *, domain="body", days=0, active=True, provider=True, role="worker"):
    return Agent(
        id=uuid4(),
        slug=slug,
        name=slug,
        domain=domain,
        role=role,
        is_active=active,
        provider_id=uuid4() if provider else None,
        instructions="test",
        created_at=BASE + timedelta(days=days),
    )


def test_find_domain_agent_picks_first_usable_worker():
    async def run() -> str | None:
        session = FakeSession()
        for agent in [
            _agent("inactive", days=0, active=False),
            _agent("no-provider", days=1, provider=False),
            _agent("other-domain", domain="finances", days=2),
            _agent("later", days=4),
            _agent("earliest", days=3),
            _agent("orchestrator", days=0, role="orchestrator"),
        ]:
            session.add(agent)
        found = await find_domain_agent(session, "body")
        return found.slug if found else None

    assert asyncio.run(run()) == "earliest"


def test_create_report_clamps_priority_and_truncates_title():
    async def run():
        session = FakeSession()
        report = await create_report(
            session,
            domain="car",
            agent_id=uuid4(),
            run_id=uuid4(),
            title="x" * 400,
            summary="done",
            priority=9,
            payload={"kind": "test"},
        )
        return report, session

    report, session = asyncio.run(run())
    assert report.domain == "car"
    assert report.priority == 3
    assert len(report.title) == 300
    assert session.store[type(report)] == [report]
