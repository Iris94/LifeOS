import asyncio
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import app.api.chat as chat_module
import app.services.neuro as neuro_module
from app.models.agent import Agent
from app.models.agent_run import AgentRun
from app.models.chat_message import ChatMessage
from app.services.chat_history import run_retention
from app.services.chat_routing import route_domain

CALLS: list[dict] = []


class DelegatingEngine:
    def __init__(self, session):
        self.session = session

    async def get_agent(self, slug):
        for agent in self.session.store[Agent]:
            if agent.slug == slug:
                return agent
        from app.services.agent_engine import AgentNotFoundError

        raise AgentNotFoundError(slug)

    async def run_agent(self, slug, input_data, triggered_by, **kwargs):
        CALLS.append({"slug": slug, "input": input_data, "kwargs": kwargs})
        from uuid import uuid4

        if kwargs.get("task") == "chat_subagent":
            words = " ".join(f"w{i}" for i in range(130))
            return SimpleNamespace(id=uuid4(), output_data={"result": words})
        return SimpleNamespace(
            id=uuid4(), output_data={"result": "Here is the plan."}
        )


def _seed_agents(fake_session):
    neuro = Agent(
        id=uuid4(), slug="neuro", name="Neuro", role="orchestrator",
        domain=None, provider_id=uuid4(), md_spec_path="agents_specs/neuro.md",
        is_active=True,
    )
    kinetix = Agent(
        id=uuid4(), slug="kinetix", name="Kinetix", role="worker",
        domain="body", provider_id=uuid4(), instructions="coach",
        is_active=True,
    )
    fake_session.add(neuro)
    fake_session.add(kinetix)
    return neuro, kinetix


def test_route_domain_clear_winner_and_tie():
    assert route_domain("kako mi ide trening ove sedmice?") == "body"
    assert route_domain("koliko sam platio registraciju auta?") == "car"
    assert route_domain("trening i novac") is None
    assert route_domain("zdravo") is None


def test_neuro_delegates_and_caps_summary(client, fake_session, monkeypatch):
    monkeypatch.setattr(chat_module, "AgentEngine", DelegatingEngine)

    async def _noop_background():
        return None

    monkeypatch.setattr(neuro_module, "compress_neuro_memory_background", _noop_background)
    _seed_agents(fake_session)
    CALLS.clear()

    response = client.post(
        "/api/chat", json={"message": "kako mi ide trening ove sedmice?"}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["reply"] == "Here is the plan."
    assert [s["kind"] for s in body["segments"]] == ["question", "summary", "answer"]
    assert body["segments"][1]["agent"] == "kinetix"
    summary_words = body["subagent_summary"].split()
    assert len(summary_words) == 120

    # Sub-agent called first with the subagent task, then Neuro final
    # with a slim persisted input (no memory/documents copies).
    assert CALLS[0]["slug"] == "kinetix"
    assert CALLS[0]["kwargs"]["task"] == "chat_subagent"
    neuro_call = CALLS[-1]
    assert neuro_call["slug"] == "neuro"
    assert neuro_call["input"]["delegated"]["domain"] == "body"
    persist = neuro_call["kwargs"]["persist_input"]
    assert "memory" not in persist
    assert "domain_documents" not in persist
    assert persist["delegated_domain"] == "body"

    stored = fake_session.store[ChatMessage]
    assert [m.role for m in stored] == ["user", "assistant"]
    assert stored[1].agent_slug == "neuro"
    assert stored[1].subagent_summary == body["subagent_summary"]


def test_history_endpoint_returns_only_that_agent(client, fake_session):
    fake_session.add(
        ChatMessage(agent_slug="kinetix", role="user", text="coach?", created_at=datetime.now(timezone.utc))
    )
    fake_session.add(
        ChatMessage(agent_slug="neuro", role="assistant", text="hi", created_at=datetime.now(timezone.utc))
    )

    response = client.get("/api/chat/history?agent=kinetix")

    assert response.status_code == 200
    rows = response.json()
    assert len(rows) == 1
    assert rows[0]["text"] == "coach?"


def test_retention_deletes_old_and_trims_runs(client, fake_session, monkeypatch):
    async def fake_compress(session, *, force=False):
        return {"outcome": "done", "processed": 0}

    monkeypatch.setattr(neuro_module, "maybe_compress_neuro_memory", fake_compress)
    neuro, _kinetix = _seed_agents(fake_session)
    old_at = datetime(2026, 8, 1, tzinfo=timezone.utc)
    recent_at = datetime.now(timezone.utc) - timedelta(days=1)
    for slug, at in [("neuro", old_at), ("neuro", recent_at), ("kinetix", old_at)]:
        fake_session.store[ChatMessage].append(
            ChatMessage(
                id=uuid4(), agent_slug=slug, role="user", text="old or new", created_at=at
            )
        )
    fake_session.add(
        AgentRun(
            agent_id=neuro.id,
            triggered_by="user",
            status="done",
            input_data={"message": "hello", "memory": {"content": "x" * 5000}},
            output_data={"result": "hi", "provider": "p", "model": "m", "failures": []},
            created_at=old_at,
        )
    )

    result = asyncio.run(run_retention(fake_session, today=date(2026, 12, 18)))

    assert result["messages_deleted"] == 2
    remaining = fake_session.store[ChatMessage]
    assert len(remaining) == 1
    assert remaining[0].agent_slug == "neuro"
    run = fake_session.store[AgentRun][0]
    assert run.input_data["trimmed"] is True
    assert "memory" not in run.input_data
    assert run.output_data["provider"] == "p"
    assert "result" not in run.output_data
