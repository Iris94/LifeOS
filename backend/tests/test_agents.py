from types import SimpleNamespace

from app.models.agent import Agent
from app.models.agent_report import AgentReport
from app.models.agent_run import AgentRun
from app.services.agent_engine import AgentEngine


def _seed_neuro(fake_session) -> Agent:
    neuro = Agent(
        slug="neuro",
        name="Neuro",
        role="orchestrator",
        md_spec_path="agents_specs/neuro.md",
        allowed_tools=[],
        is_active=True,
    )
    fake_session.add(neuro)
    return neuro


CREATE_PAYLOAD = {
    "name": "Body Coach",
    "domain": "body",
    "instructions": "You coach training and food.",
}


def test_domains_endpoint_lists_the_domain_keys(client):
    response = client.get("/api/domains")

    assert response.status_code == 200
    assert response.json() == [
        {"key": "body", "label": "Body"},
        {"key": "goals", "label": "Goals"},
        {"key": "finances", "label": "Finances"},
        {"key": "car", "label": "Car"},
        {"key": "schedule", "label": "Schedule"},
        {"key": "projects", "label": "Projects"},
        {"key": "hunt", "label": "Hunt"},
    ]


def test_domain_outside_the_list_is_422(client):
    response = client.post(
        "/api/agents", json={**CREATE_PAYLOAD, "domain": "nowhere"}
    )

    assert response.status_code == 422


def test_create_agent_from_instructions_makes_slug_and_worker_role(client, fake_session):
    response = client.post(
        "/api/agents",
        json={**CREATE_PAYLOAD, "role": "orchestrator", "slug": "ignored"},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["slug"] == "body-coach"
    assert body["role"] == "worker"
    assert body["domain"] == "body"
    assert body["instructions"] == "You coach training and food."
    assert body["md_spec_path"] is None

    stored: Agent = fake_session.store[Agent][0]
    assert stored.domain == "body"
    assert stored.instructions == "You coach training and food."
    assert stored.md_spec_path is None


def test_create_agent_stores_colour_and_rejects_unknown_colour(client, fake_session):
    created = client.post("/api/agents", json={**CREATE_PAYLOAD, "color_key": "teal"})
    assert created.status_code == 201
    assert created.json()["color_key"] == "teal"
    assert fake_session.store[Agent][0].color_key == "teal"

    invalid = client.post("/api/agents", json={**CREATE_PAYLOAD, "color_key": "gold"})
    assert invalid.status_code == 422


def test_patch_worker_colour_and_clear_it(client):
    created = client.post("/api/agents", json=CREATE_PAYLOAD).json()
    assert created["color_key"] is None

    coloured = client.patch(
        f"/api/agents/{created['slug']}", json={"color_key": "violet"}
    )
    assert coloured.status_code == 200
    assert coloured.json()["color_key"] == "violet"

    cleared = client.patch(
        f"/api/agents/{created['slug']}", json={"color_key": None}
    )
    assert cleared.status_code == 200
    assert cleared.json()["color_key"] is None


def test_slug_strips_diacritics_and_duplicates_get_a_suffix(client):
    first = client.post(
        "/api/agents", json={**CREATE_PAYLOAD, "name": "ČćŽš Đak"}
    ).json()
    second = client.post(
        "/api/agents",
        json={**CREATE_PAYLOAD, "name": "ČćŽš Đak", "domain": "finances"},
    ).json()

    assert first["slug"] == "cczs-dak"
    assert second["slug"] == "cczs-dak-2"


def test_agent_from_instructions_runs_without_a_file():
    engine = AgentEngine(session=None)
    agent = SimpleNamespace(
        slug="body-coach",
        instructions="You coach training and food.",
        md_spec_path=None,
    )

    assert engine._load_spec(agent) == "You coach training and food."


def test_instructions_take_precedence_over_the_file():
    engine = AgentEngine(session=None)
    agent = SimpleNamespace(
        slug="neuro",
        instructions="Inline instructions.",
        md_spec_path="agents_specs/neuro.md",
    )

    assert engine._load_spec(agent) == "Inline instructions."


def test_neuro_cannot_get_a_domain_be_deactivated_or_deleted(client, fake_session):
    _seed_neuro(fake_session)

    with_domain = client.patch("/api/agents/neuro", json={"domain": "body"})
    assert with_domain.status_code == 409

    deactivated = client.patch("/api/agents/neuro", json={"is_active": False})
    assert deactivated.status_code == 409

    deleted = client.delete("/api/agents/neuro")
    assert deleted.status_code == 409

    coloured = client.patch("/api/agents/neuro", json={"color_key": "blue"})
    assert coloured.status_code == 409

    # Assigning a provider (the Settings panel does this) still works.
    assigned = client.patch("/api/agents/neuro", json={"model_override": "some-model"})
    assert assigned.status_code == 200
    assert assigned.json()["model_override"] == "some-model"


def test_patch_worker_domain_and_instructions(client):
    created = client.post("/api/agents", json=CREATE_PAYLOAD).json()

    patched = client.patch(
        f"/api/agents/{created['slug']}",
        json={"domain": "finances", "instructions": "New instructions."},
    )

    assert patched.status_code == 200
    assert patched.json()["domain"] == "finances"
    assert patched.json()["instructions"] == "New instructions."

    invalid = client.patch(
        f"/api/agents/{created['slug']}", json={"domain": "nowhere"}
    )
    assert invalid.status_code == 422


def test_second_worker_for_same_domain_is_409(client):
    first = client.post("/api/agents", json=CREATE_PAYLOAD)
    assert first.status_code == 201

    duplicate = client.post(
        "/api/agents",
        json={**CREATE_PAYLOAD, "name": "Another Coach"},
    )
    assert duplicate.status_code == 409

    other = client.post(
        "/api/agents",
        json={**CREATE_PAYLOAD, "name": "Money Coach", "domain": "finances"},
    ).json()
    assert other["domain"] == "finances"

    moved = client.patch(f"/api/agents/{other['slug']}", json={"domain": "body"})
    assert moved.status_code == 409


def test_delete_removes_the_agent_with_its_reports_and_runs(client, fake_session):
    created = client.post("/api/agents", json=CREATE_PAYLOAD).json()
    stored: Agent = fake_session.store[Agent][0]
    fake_session.store[AgentRun].append(
        AgentRun(agent_id=stored.id, triggered_by="user", status="done")
    )
    fake_session.store[AgentReport].append(
        AgentReport(
            agent_id=stored.id,
            domain="body",
            title="Note",
            summary="Summary",
            priority=2,
        )
    )

    deleted = client.delete(f"/api/agents/{created['slug']}")

    assert deleted.status_code == 204
    assert fake_session.store[Agent] == []
    assert fake_session.store[AgentRun] == []
    assert fake_session.store[AgentReport] == []
    assert client.get(f"/api/agents/{created['slug']}").status_code == 404
