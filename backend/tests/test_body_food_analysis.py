import asyncio
import json
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import app.services.body.food as food_module
from app.models.agent import Agent
from app.models.agent_report import AgentReport
from app.models.ai_provider import AiProvider
from app.models.food_entry import FoodEntry
from app.services.agent_engine import AgentEngine

ANALYSIS = {
    "summary": "Solid protein, few vegetables.",
    "estimate": {
        "kcal_min": 1800,
        "kcal_max": 2300,
        "protein_g": 120,
        "carbs_g": 190,
        "fat_g": 80,
    },
    "observations": ["No vegetables in two of three meals."],
    "priority": 3,
}

ENTRY_PAYLOAD = {
    "eaten_from": "2026-12-14",
    "eaten_to": "2026-12-16",
    "raw_text": "Eggs, chicken and rice.",
}


class FakeEngine:
    """Stands in for AgentEngine in the food job: records calls and answers
    with canned runs. Subclass hooks break one side at a time."""

    calls: list[dict] = []

    def __init__(self, session):
        self.session = session

    async def run_agent(
        self, slug, input_data, triggered_by, parent_run_id=None, task=None, json_mode=False
    ):
        type(self).calls.append(
            {
                "slug": slug,
                "input": input_data,
                "triggered_by": triggered_by,
                "parent_run_id": parent_run_id,
                "task": task,
                "json_mode": json_mode,
            }
        )
        if slug == "neuro":
            return self.neuro_run()
        return self.body_run()

    def body_run(self):
        return SimpleNamespace(
            id=uuid4(), status="done", output_data={"result": json.dumps(ANALYSIS)}
        )

    def neuro_run(self):
        return SimpleNamespace(
            id=uuid4(),
            status="done",
            output_data={"result": "Solid day. Add vegetables tomorrow."},
        )


def _seed_agent(fake_session, *, with_provider=True) -> Agent:
    provider_id = uuid4()
    if with_provider:
        fake_session.add(
            AiProvider(
                name="P",
                base_url="https://example.invalid/v1",
                api_key_encrypted="x",
                default_model="m",
                is_active=True,
            )
        )
        provider_id = fake_session.store[AiProvider][0].id
    agent = Agent(
        slug="body-coach",
        name="Body Coach",
        role="worker",
        domain="body",
        instructions="Coach.",
        provider_id=provider_id if with_provider else None,
        allowed_tools=[],
        is_active=True,
    )
    fake_session.add(agent)
    fake_session.add(
        Agent(
            slug="neuro",
            name="Neuro",
            role="orchestrator",
            md_spec_path="agents_specs/neuro.md",
            allowed_tools=[],
            is_active=True,
        )
    )
    return agent


def _patch_job(monkeypatch, fake_session, engine_cls=FakeEngine):
    FakeEngine.calls = []

    @asynccontextmanager
    async def fake_factory():
        yield fake_session

    monkeypatch.setattr(food_module, "async_session_factory", fake_factory)
    monkeypatch.setattr(food_module, "AgentEngine", engine_cls)


def _analyze_created(fake_session):
    """Entry creation no longer forces analysis (on-demand only);
    tests trigger the pipeline explicitly, as a chat request would."""
    entry = fake_session.store[FoodEntry][-1]
    asyncio.run(food_module.analyze_entry_now(fake_session, entry))


def test_food_with_agent_is_analyzed_and_commented(client, fake_session, monkeypatch):
    _seed_agent(fake_session)
    _patch_job(monkeypatch, fake_session)

    created = client.post("/api/body/food", json=ENTRY_PAYLOAD)
    assert created.status_code == 201
    assert created.json()["analysis_status"] == "none"  # plain entry: no forced analysis
    _analyze_created(fake_session)

    entry = client.get("/api/body/food").json()["items"][0]
    assert entry["analysis_status"] == "done"
    assert entry["analysis"]["summary"] == "Solid protein, few vegetables."
    assert entry["neuro_comment"] == "Solid day. Add vegetables tomorrow."

    body_call, neuro_call = FakeEngine.calls
    assert body_call["task"] == "analyze_food"
    assert body_call["json_mode"] is True
    assert body_call["input"]["food_text"] == "Eggs, chicken and rice."
    assert neuro_call["slug"] == "neuro"
    assert neuro_call["parent_run_id"] is not None
    assert "food_text" not in neuro_call["input"]
    assert neuro_call["input"]["report"]["summary"] == ANALYSIS["summary"]

    reports = fake_session.store[AgentReport]
    assert len(reports) == 1
    assert reports[0].domain == "body"
    assert reports[0].payload["kind"] == "food_analysis"


def test_food_without_provider_agent_stays_none(client, fake_session, monkeypatch):
    _seed_agent(fake_session, with_provider=False)
    _patch_job(monkeypatch, fake_session)

    created = client.post("/api/body/food", json=ENTRY_PAYLOAD)

    assert created.json()["analysis_status"] == "none"
    assert FakeEngine.calls == []


def test_invalid_analysis_json_fails_without_touching_the_entry(
    client, fake_session, monkeypatch
):
    class BadJsonEngine(FakeEngine):
        def body_run(self):
            return SimpleNamespace(id=uuid4(), status="done", output_data={"result": "nope"})

    _seed_agent(fake_session)
    _patch_job(monkeypatch, fake_session, BadJsonEngine)

    client.post("/api/body/food", json=ENTRY_PAYLOAD)
    _analyze_created(fake_session)
    entry = client.get("/api/body/food").json()["items"][0]

    assert entry["analysis_status"] == "failed"
    assert "Invalid analysis response" in entry["analysis_error"]
    assert entry["raw_text"] == "Eggs, chicken and rice."
    assert len(FakeEngine.calls) == 1  # Neuro was never called


def test_neuro_failure_keeps_the_analysis_done(client, fake_session, monkeypatch):
    class NeuroDownEngine(FakeEngine):
        def neuro_run(self):
            raise RuntimeError("neuro provider down")

    _seed_agent(fake_session)
    _patch_job(monkeypatch, fake_session, NeuroDownEngine)

    client.post("/api/body/food", json=ENTRY_PAYLOAD)
    _analyze_created(fake_session)
    entry = client.get("/api/body/food").json()["items"][0]

    assert entry["analysis_status"] == "done"
    assert entry["analysis"] is not None
    assert entry["neuro_comment"] is None


def test_stale_pending_reads_as_failed(client, fake_session):
    entry = FoodEntry(
        eaten_from=ENTRY_PAYLOAD["eaten_from"],
        eaten_to=ENTRY_PAYLOAD["eaten_to"],
        raw_text="Eggs.",
        analysis_status="pending",
        analysis_started_at=datetime.now(timezone.utc) - timedelta(minutes=4),
        created_by="user",
    )
    fake_session.add(entry)

    response = client.get(f"/api/body/food/{entry.id}")

    assert response.json()["analysis_status"] == "failed"
    assert "timed out" in response.json()["analysis_error"]


def test_analyze_conflicts_are_409(client, fake_session, monkeypatch):
    _patch_job(monkeypatch, fake_session)
    entry = FoodEntry(
        eaten_from="2026-12-14",
        eaten_to="2026-12-14",
        raw_text="Eggs.",
        analysis_status="none",
        created_by="user",
    )
    fake_session.add(entry)

    no_agent = client.post(f"/api/body/food/{entry.id}/analyze")
    assert no_agent.status_code == 409

    _seed_agent(fake_session)
    entry.analysis_status = "pending"
    entry.analysis_started_at = datetime.now(timezone.utc)
    running = client.post(f"/api/body/food/{entry.id}/analyze")
    assert running.status_code == 409


def test_old_job_cannot_overwrite_a_newer_edit(fake_session, monkeypatch):
    _seed_agent(fake_session)

    entry = FoodEntry(
        eaten_from=date(2026, 12, 14),
        eaten_to=date(2026, 12, 14),
        raw_text="old text",
        analysis_status="pending",
        created_by="user",
    )
    fake_session.add(entry)
    started_at = datetime.now(timezone.utc)
    entry.analysis_started_at = started_at

    class EditingEngine(FakeEngine):
        def body_run(self):
            # Simulates the user editing the text (a new job's token and a
            # cleared analysis) while this job was still asking the agent.
            entry.raw_text = "new text"
            entry.analysis_status = "pending"
            entry.analysis = None
            entry.analysis_started_at = started_at + timedelta(seconds=30)
            return SimpleNamespace(
                id=uuid4(), status="done", output_data={"result": json.dumps(ANALYSIS)}
            )

    _patch_job(monkeypatch, fake_session, EditingEngine)
    asyncio.run(food_module.run_food_analysis(entry.id, started_at))

    assert entry.raw_text == "new text"
    assert entry.analysis is None
    assert entry.analysis_status == "pending"
    assert fake_session.store[AgentReport] == []


def test_editing_the_text_starts_a_fresh_analysis(client, fake_session, monkeypatch):
    _seed_agent(fake_session)
    _patch_job(monkeypatch, fake_session)
    created = client.post("/api/body/food", json=ENTRY_PAYLOAD).json()
    _analyze_created(fake_session)
    assert client.get(f"/api/body/food/{created['id']}").json()["analysis_status"] == "done"

    patched = client.patch(
        f"/api/body/food/{created['id']}", json={"raw_text": "Only salad today."}
    )
    assert patched.status_code == 200

    entry = client.get(f"/api/body/food/{created['id']}").json()
    assert entry["analysis_status"] == "done"
    assert len(FakeEngine.calls) == 4  # body+neuro ran again for the new text
    assert FakeEngine.calls[2]["input"]["food_text"] == "Only salad today."


def test_agent_engine_puts_the_contract_after_instructions(
    fake_session, monkeypatch
):
    import app.services.agent_engine as engine_module

    captured = {}

    class FakeRouter:
        def __init__(self, session):
            pass

        async def chat_completion(self, agent, messages, json_mode=False, **_options):
            captured["messages"] = messages
            captured["json_mode"] = json_mode
            return SimpleNamespace(
                content="{}",
                provider="P",
                model="M",
                failures=[], tokens_cached=None,
                tokens_in=1,
                tokens_out=2,
            )

    monkeypatch.setattr(engine_module, "LLMRouter", FakeRouter)
    agent = Agent(
        slug="body-coach",
        name="Body Coach",
        role="worker",
        domain="body",
        instructions="You coach food.",
        allowed_tools=[],
        is_active=True,
    )
    fake_session.add(agent)

    engine = AgentEngine(fake_session)
    asyncio.run(
        engine.run_agent(
            "body-coach",
            {"food_text": "2 eggs"},
            triggered_by="user",
            task="analyze_food",
            json_mode=True,
        )
    )

    system = captured["messages"][0]["content"]
    assert "You coach food." in system
    assert "TASK CONTRACT" in system
    assert "food_text" in system
    assert "2 eggs" not in system  # user text stays data, in the user message
    assert "2 eggs" in captured["messages"][1]["content"]
    assert captured["json_mode"] is True
