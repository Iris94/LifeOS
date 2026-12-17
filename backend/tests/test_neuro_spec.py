from types import SimpleNamespace

from app.services.agent_engine import AgentEngine


def test_neuro_spec_loads_from_agents_specs():
    engine = AgentEngine(session=None)
    agent = SimpleNamespace(slug="neuro", md_spec_path="agents_specs/neuro.md")

    spec = engine._load_spec(agent)

    assert "Core Orchestrator" in spec
    # Context is topical (memory + domain documents), never route-based.
    assert "domain_documents" in spec
    assert "current_route" not in spec
    assert "Bosnian" in spec
