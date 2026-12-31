from types import SimpleNamespace

import app.api.chat as chat_module
import app.services.neuro as neuro_module
from app.models.domain_document import DomainDocument
from app.models.memory_note import MemoryNote
from app.services.agent_engine import AgentNotFoundError
from app.services.llm_router import LLMRouterError

captured: dict = {}


class FakeEngine:
    def __init__(self, session):
        captured["session"] = session

    async def get_agent(self, slug):
        return SimpleNamespace(slug=slug, domain="body")

    async def run_agent(self, slug, input_data, triggered_by, **kwargs):
        captured["slug"] = slug
        captured["input"] = input_data
        captured["triggered_by"] = triggered_by
        captured["kwargs"] = kwargs
        from uuid import uuid4

        return SimpleNamespace(
            id=uuid4(), status="done", output_data={"result": "Hello from Neuro"}
        )


class ModifyEngine:
    def __init__(self, session):
        captured["session"] = session

    async def get_agent(self, slug):
        return SimpleNamespace(slug=slug, domain="body")

    async def run_agent(self, slug, input_data, triggered_by, **kwargs):
        captured["slug"] = slug
        captured["input"] = input_data
        captured["kwargs"] = kwargs
        revised = {
            "reply": "Done — now 4 sets.",
            "title": "Push day v2",
            "rationale": "User asked for more volume.",
            "payload": {
                "name": "Push day v2",
                "environment": "home",
                "color_key": None,
                "icon_key": None,
                "is_timed": False,
                "duration_sec": None,
                "exercises": [
                    {
                        "exercise_id": "push-up",
                        "mode": "reps",
                        "sets": 4,
                        "reps": 10,
                        "duration_sec": None,
                        "weight_kg": None,
                    }
                ],
            },
        }
        import json
        from uuid import uuid4

        return SimpleNamespace(
            id=uuid4(), status="done", output_data={"result": json.dumps(revised)}
        )


class FailingEngine:
    def __init__(self, session):
        pass

    async def get_agent(self, slug):
        return SimpleNamespace(slug=slug, domain="body")

    async def run_agent(self, slug, input_data, triggered_by, **kwargs):
        raise LLMRouterError("provider down")


class MissingEngine:
    def __init__(self, session):
        pass

    async def run_agent(self, slug, input_data, triggered_by, **kwargs):
        raise AgentNotFoundError("Agent 'neuro' not found")


def test_chat_passes_memory_and_domain_documents_not_the_route(
    client, fake_session, monkeypatch
):
    monkeypatch.setattr(chat_module, "AgentEngine", FakeEngine)

    async def _noop_background():
        return None

    monkeypatch.setattr(
        neuro_module, "compress_neuro_memory_background", _noop_background
    )
    fake_session.add(
        DomainDocument(
            domain="neuro",
            title="Neuro memory",
            content_md="User prefers morning workouts.",
            version=3,
        )
    )
    fake_session.add(
        MemoryNote(kind="date", content="Call on 2026-12-20", expires_at=None)
    )
    fake_session.add(
        DomainDocument(
            domain="body",
            title="Body review",
            content_md="<!-- current-state:start -->\nBody state: consistent.\n<!-- current-state:end -->\n\n## Daily review\n\nTrained well.",
            version=2,
        )
    )

    # current_route is still accepted for compatibility but must not leak
    # into the model input: context is topical, not route-based.
    response = client.post(
        "/api/chat", json={"message": "how are my trainings?", "current_route": "/body"}
    )

    assert response.status_code == 200
    assert response.json()["reply"] == "Hello from Neuro"
    assert response.json()["agent"] == "neuro"
    assert response.json()["user_message_id"]
    assert response.json()["assistant_message_id"]
    assert captured["slug"] == "neuro"
    assert captured["triggered_by"] == "user"
    sent = captured["input"]
    assert sent["message"] == "how are my trainings?"
    assert "current_route" not in sent
    assert sent["memory"] == {
        "version": 3,
        "content": "User prefers morning workouts.",
    }
    assert len(sent["domain_documents"]) == 1
    body_doc = sent["domain_documents"][0]
    assert body_doc["domain"] == "body"
    assert "Body state: consistent." in body_doc["content"]
    assert sent["memory_notes"] == [
        {"kind": "date", "content": "Call on 2026-12-20", "expires_at": None}
    ]


def test_worker_chat_sends_only_its_domain_document(client, fake_session, monkeypatch):
    monkeypatch.setattr(chat_module, "AgentEngine", FakeEngine)
    fake_session.add(
        DomainDocument(
            domain="body",
            title="Body review",
            content_md="Body state: consistent.",
            version=2,
        )
    )

    response = client.post("/api/chat", json={"message": "how is my training?", "agent": "kinetix"})

    assert response.status_code == 200
    assert response.json()["agent"] == "kinetix"
    assert captured["slug"] == "kinetix"
    sent = captured["input"]
    assert sent["domain_document"]["domain"] == "body"
    assert "memory" not in sent
    assert "domain_documents" not in sent


def _seed_proposal(fake_session, *, status="pending"):
    from uuid import uuid4

    from app.models.agent import Agent
    from app.models.agent_proposal import AgentProposal

    agent = Agent(
        id=uuid4(), slug="kinetix", name="Kinetix", role="worker",
        domain="body", instructions="coach", is_active=True,
    )
    fake_session.add(agent)
    proposal = AgentProposal(
        id=uuid4(),
        domain="body",
        agent_id=agent.id,
        kind="workout_create",
        title="Push day",
        rationale="Start simple.",
        payload={
            "name": "Push day",
            "environment": "home",
            "color_key": None,
            "icon_key": None,
            "is_timed": False,
            "duration_sec": None,
            "exercises": [
                {
                    "exercise_id": "push-up",
                    "mode": "reps",
                    "sets": 3,
                    "reps": 10,
                    "duration_sec": None,
                    "weight_kg": None,
                }
            ],
        },
        status=status,
    )
    fake_session.add(proposal)
    return proposal


def test_modify_proposal_revises_payload_in_place(client, fake_session, monkeypatch):
    monkeypatch.setattr(chat_module, "AgentEngine", ModifyEngine)
    proposal = _seed_proposal(fake_session)

    response = client.post(
        "/api/chat",
        json={"message": "make it 4 sets", "proposal_id": str(proposal.id)},
    )

    assert response.status_code == 200
    assert response.json()["reply"] == "Done — now 4 sets."
    assert response.json()["agent"] == "kinetix"
    # An event chat never enters the history.
    assert response.json()["assistant_message_id"] is None
    assert captured["kwargs"].get("task") == "proposal_modify"
    assert proposal.status == "pending"
    assert proposal.title == "Push day v2"
    assert proposal.payload["name"] == "Push day v2"
    assert proposal.payload["exercises"][0]["sets"] == 4


def test_modify_decided_proposal_is_409(client, fake_session, monkeypatch):
    monkeypatch.setattr(chat_module, "AgentEngine", ModifyEngine)
    proposal = _seed_proposal(fake_session, status="rejected")

    response = client.post(
        "/api/chat",
        json={"message": "change it", "proposal_id": str(proposal.id)},
    )

    assert response.status_code == 409


def test_chat_provider_failure_is_502(client, monkeypatch):
    monkeypatch.setattr(chat_module, "AgentEngine", FailingEngine)

    response = client.post("/api/chat", json={"message": "hi"})

    assert response.status_code == 502
    assert "provider down" in response.json()["detail"]


def test_chat_without_seeded_neuro_is_503(client, monkeypatch):
    monkeypatch.setattr(chat_module, "AgentEngine", MissingEngine)

    response = client.post("/api/chat", json={"message": "hi"})

    assert response.status_code == 503


# Bench press exists only in the exercise catalogue, never in a seeded
# template: a designed template using it must pass extract validation.
_BENCH_ID = "Barbell_Bench_Press_-_Medium_Grip"


class BodyCreateEngine:
    def __init__(self, session):
        captured["session"] = session
        captured["calls"] = []

    async def get_agent(self, slug):
        from uuid import uuid4

        return SimpleNamespace(
            slug=slug,
            domain="body" if slug == "kinetix" else "neuro",
            id=uuid4(),
        )

    async def run_agent(self, slug, input_data, triggered_by, **kwargs):
        import json
        from uuid import uuid4

        captured["calls"].append({"slug": slug, "input": input_data, "kwargs": kwargs})
        if slug == "kinetix":
            result = json.dumps(
                {
                    "reply": "I proposed a new upper-body workout; it is "
                    "waiting for your decision on the Overview.",
                    "requires_confirmation": True,
                    "actions": [
                        {
                            "action": "create_template",
                            "template": {
                                "name": "Upper body A",
                                "environment": "gym",
                                "color_key": None,
                                "icon_key": None,
                                "is_timed": False,
                                "duration_sec": None,
                                "exercises": [
                                    {
                                        "exercise_id": _BENCH_ID,
                                        "mode": "reps",
                                        "sets": 4,
                                        "reps": 8,
                                        "duration_sec": None,
                                        "weight_kg": 60,
                                    }
                                ],
                            },
                        }
                    ],
                }
            )
        else:
            result = "Here is the summary."
        return SimpleNamespace(
            id=uuid4(), status="done", output_data={"result": result}
        )


def _noop_compress(monkeypatch):
    async def _noop_background():
        return None

    monkeypatch.setattr(
        neuro_module, "compress_neuro_memory_background", _noop_background
    )


def test_direct_kinetix_create_becomes_pending_proposal(
    client, fake_session, monkeypatch
):
    from app.models.agent_proposal import AgentProposal
    from app.models.workout_template import WorkoutTemplate

    monkeypatch.setattr(chat_module, "AgentEngine", BodyCreateEngine)
    _noop_compress(monkeypatch)

    response = client.post(
        "/api/chat",
        json={"message": "kreiraj trening za gornji dio tijela", "agent": "kinetix"},
    )

    assert response.status_code == 200, response.text
    assert "waiting for your decision" in response.json()["reply"]
    # The design turn saw the catalogue, and nothing became a live template.
    kinetix_call = next(c for c in captured["calls"] if c["slug"] == "kinetix")
    assert any(_BENCH_ID in line for line in kinetix_call["input"]["exercise_catalogue"])
    proposals = fake_session.store[AgentProposal]
    assert len(proposals) == 1
    proposal = proposals[0]
    assert proposal.kind == "workout_create"
    assert proposal.status == "pending"
    assert proposal.payload["exercises"][0]["exercise_id"] == _BENCH_ID
    assert fake_session.store[WorkoutTemplate] == []


class LogShapeEngine(BodyCreateEngine):
    """The exact shape production models emit: per-set log entries in
    the template, no environment — this used to fail validation and
    silently fall back to a summary claiming a save."""

    async def run_agent(self, slug, input_data, triggered_by, **kwargs):
        import json
        from uuid import uuid4

        result = json.dumps(
            {
                "reply": "Proposed — waiting on your Overview, not saved yet.",
                "requires_confirmation": True,
                "actions": [
                    {
                        "action": "create_template",
                        "template": {
                            "name": "Upper body",
                            "exercises": [
                                {
                                    "exercise_id": _BENCH_ID,
                                    "name": "Barbell Bench Press - Medium Grip",
                                    "sets": [
                                        {"reps": 8, "duration_sec": None, "weight_kg": None},
                                        {"reps": 8, "duration_sec": None, "weight_kg": None},
                                        {"reps": 10, "duration_sec": None, "weight_kg": None},
                                    ],
                                }
                            ],
                        },
                    }
                ],
            }
        )
        return SimpleNamespace(
            id=uuid4(), status="done", output_data={"result": result}
        )


def test_log_shaped_template_is_normalized_into_proposal(
    client, fake_session, monkeypatch
):
    from app.models.agent_proposal import AgentProposal
    from app.models.workout_template import WorkoutTemplate

    monkeypatch.setattr(chat_module, "AgentEngine", LogShapeEngine)
    _noop_compress(monkeypatch)

    response = client.post(
        "/api/chat",
        json={"message": "kreiraj trening za gornji dio tijela", "agent": "kinetix"},
    )

    assert response.status_code == 200, response.text
    proposals = fake_session.store[AgentProposal]
    assert len(proposals) == 1
    exercise = proposals[0].payload["exercises"][0]
    assert exercise["exercise_id"] == _BENCH_ID
    assert exercise["mode"] == "reps"
    assert exercise["sets"] == 3
    assert exercise["reps"] == 8
    assert proposals[0].payload["environment"] == "gym"
    assert fake_session.store[WorkoutTemplate] == []


class CarCreateEngine:
    """Production shape from the first clean-slate day: explicit nulls
    for unused action keys (`fields: null` failed CarExtractOut and the
    vehicle silently never got created, while Neuro claimed success)."""

    def __init__(self, session):
        captured["session"] = session
        captured["calls"] = []

    async def get_agent(self, slug):
        from uuid import uuid4

        return SimpleNamespace(
            slug=slug, domain="car" if slug == "apex" else "neuro", id=uuid4()
        )

    async def run_agent(self, slug, input_data, triggered_by, **kwargs):
        import json
        from uuid import uuid4

        captured["calls"].append({"slug": slug, "input": input_data, "kwargs": kwargs})
        if slug == "apex":
            result = json.dumps(
                {
                    "reply": "Adding your Seat Ibiza 6J as a new vehicle.",
                    "requires_confirmation": False,
                    "actions": [
                        {
                            "action": "create_vehicle",
                            "vehicle_id": None,
                            "entry_id": None,
                            "kind": None,
                            "vehicle": {
                                "make": "Seat",
                                "model": "Ibiza",
                                "year": 2013,
                                "body_type": "Hatchback",
                                "engine": "1.2L 3-cyl TDI",
                                "fuel_type": "Diesel",
                                "transmission": "Manual",
                                "drivetrain": "FWD",
                                "vin": "VSSZZZ6JZDR019510",
                            },
                            "fields": None,
                            "mileage_km": None,
                            "occurred_on": None,
                            "text": "",
                        }
                    ],
                }
            )
        else:
            result = "Vehicle added."
        return SimpleNamespace(
            id=uuid4(), status="done", output_data={"result": result}
        )


def test_delegated_car_create_with_null_fields_creates_vehicle(
    client, fake_session, monkeypatch
):
    from uuid import uuid4

    from app.models.agent import Agent
    from app.models.car_vehicle import CarVehicle

    monkeypatch.setattr(chat_module, "AgentEngine", CarCreateEngine)
    _noop_compress(monkeypatch)
    fake_session.add(
        Agent(
            id=uuid4(), slug="neuro", name="Neuro", role="orchestrator",
            domain=None, provider_id=uuid4(), is_active=True,
        )
    )
    fake_session.add(
        Agent(
            id=uuid4(), slug="apex", name="Apex", role="worker",
            domain="car", provider_id=uuid4(), instructions="mechanic",
            is_active=True,
        )
    )

    response = client.post(
        "/api/chat",
        json={
            "message": "unesi moje vozilo, zaduzzi agenta za to. "
            "Next small service (km): (unesi sam) Registration expires: (unesi sam)"
        },
    )

    assert response.status_code == 200, response.text
    assert any(c["slug"] == "apex" for c in captured["calls"])
    vehicles = fake_session.store[CarVehicle]
    assert len(vehicles) == 1
    assert vehicles[0].make == "Seat"
    assert vehicles[0].vin == "VSSZZZ6JZDR019510"


class FailingCarEngine(CarCreateEngine):
    async def run_agent(self, slug, input_data, triggered_by, **kwargs):
        import json
        from uuid import uuid4

        captured["calls"].append({"slug": slug, "input": input_data, "kwargs": kwargs})
        result = "not json at all" if slug == "apex" else "Here is the summary."
        return SimpleNamespace(
            id=uuid4(), status="done", output_data={"result": result}
        )


def test_failed_delegation_tells_neuro_not_to_claim_a_save(
    client, fake_session, monkeypatch
):
    from uuid import uuid4

    from app.models.agent import Agent
    from app.models.car_vehicle import CarVehicle

    monkeypatch.setattr(chat_module, "AgentEngine", FailingCarEngine)
    _noop_compress(monkeypatch)
    fake_session.add(
        Agent(
            id=uuid4(), slug="neuro", name="Neuro", role="orchestrator",
            domain=None, provider_id=uuid4(), is_active=True,
        )
    )
    fake_session.add(
        Agent(
            id=uuid4(), slug="apex", name="Apex", role="worker",
            domain="car", provider_id=uuid4(), instructions="mechanic",
            is_active=True,
        )
    )

    response = client.post(
        "/api/chat",
        json={
            "message": "unesi moje vozilo, zaduzzi agenta za to. "
            "Next small service (km): (unesi sam) Registration expires: (unesi sam)"
        },
    )

    assert response.status_code == 200, response.text
    neuro_call = [c for c in captured["calls"] if c["slug"] == "neuro"][-1]
    assert "nothing was saved" in neuro_call["input"]["delegation_note"]
    assert fake_session.store[CarVehicle] == []


class FlakyBodyEngine:
    """First kinetix call (body_extract) returns non-JSON; the summary
    fallback must be told nothing was saved."""

    def __init__(self, session):
        captured["calls"] = []

    async def get_agent(self, slug):
        from uuid import uuid4

        return SimpleNamespace(slug=slug, domain="body", id=uuid4())

    async def run_agent(self, slug, input_data, triggered_by, **kwargs):
        from uuid import uuid4

        captured["calls"].append({"slug": slug, "input": input_data, "kwargs": kwargs})
        kinetix_calls = [c for c in captured["calls"] if c["slug"] == "kinetix"]
        result = "not json at all" if len(kinetix_calls) == 1 else "Summary reply."
        return SimpleNamespace(
            id=uuid4(), status="done", output_data={"result": result}
        )


def test_direct_extract_failure_tells_summary_nothing_was_saved(
    client, fake_session, monkeypatch
):
    monkeypatch.setattr(chat_module, "AgentEngine", FlakyBodyEngine)
    _noop_compress(monkeypatch)

    response = client.post(
        "/api/chat",
        json={"message": "kreiraj trening za gornji dio tijela", "agent": "kinetix"},
    )

    assert response.status_code == 200, response.text
    summary_call = captured["calls"][-1]
    assert "nothing was saved" in summary_call["input"]["extraction_note"]


class CarDropEngine(CarCreateEngine):
    async def run_agent(self, slug, input_data, triggered_by, **kwargs):
        import json
        from uuid import uuid4

        captured["calls"].append({"slug": slug, "input": input_data, "kwargs": kwargs})
        result = json.dumps(
            {
                "reply": "Adding your vehicle now.",
                "requires_confirmation": False,
                "actions": [
                    {
                        "action": "create_vehicle",
                        "vehicle_id": None,
                        "entry_id": None,
                        "kind": None,
                        "vehicle": None,
                        "fields": None,
                        "mileage_km": None,
                        "occurred_on": None,
                        "text": "",
                    }
                ],
            }
        )
        return SimpleNamespace(
            id=uuid4(), status="done", output_data={"result": result}
        )


def test_car_action_without_vehicle_payload_says_so(client, fake_session, monkeypatch):
    from app.models.car_vehicle import CarVehicle

    monkeypatch.setattr(chat_module, "AgentEngine", CarDropEngine)
    _noop_compress(monkeypatch)

    response = client.post(
        "/api/chat",
        json={
            "message": "unesi moje vozilo. Registration expires: (unesi sam)",
            "agent": "apex",
        },
    )

    assert response.status_code == 200, response.text
    assert "could not apply that change" in response.json()["reply"]
    assert fake_session.store[CarVehicle] == []


def test_short_followup_inherits_domain_and_proposes_workout(
    client, fake_session, monkeypatch
):
    from datetime import datetime, timedelta, timezone
    from uuid import uuid4

    from app.models.agent import Agent
    from app.models.agent_proposal import AgentProposal
    from app.models.chat_message import ChatMessage
    from app.models.workout_template import WorkoutTemplate

    monkeypatch.setattr(chat_module, "AgentEngine", BodyCreateEngine)
    _noop_compress(monkeypatch)
    fake_session.add(
        Agent(
            id=uuid4(), slug="neuro", name="Neuro", role="orchestrator",
            domain=None, provider_id=uuid4(), is_active=True,
        )
    )
    fake_session.add(
        Agent(
            id=uuid4(), slug="kinetix", name="Kinetix", role="worker",
            domain="body", provider_id=uuid4(), instructions="coach",
            is_active=True,
        )
    )
    conversation_id = uuid4()
    now = datetime.now(timezone.utc)
    fake_session.add(
        ChatMessage(
            id=uuid4(), agent_slug="neuro", role="user",
            text="treba mi plan i program za trening, da dobijem malo na mišićima",
            conversation_id=conversation_id, created_at=now - timedelta(minutes=2),
        )
    )
    fake_session.add(
        ChatMessage(
            id=uuid4(), agent_slug="neuro", role="assistant",
            text="Kinetix can build the training program from your sessions; "
            "protein is the gap.",
            conversation_id=conversation_id, created_at=now - timedelta(minutes=1),
        )
    )

    response = client.post(
        "/api/chat",
        json={
            "message": "its 2027 thats ok",
            "conversation_id": str(conversation_id),
        },
    )

    assert response.status_code == 200, response.text
    assert any(c["slug"] == "kinetix" for c in captured["calls"])
    assert len(fake_session.store[AgentProposal]) == 1
    assert fake_session.store[AgentProposal][0].kind == "workout_create"
    assert fake_session.store[WorkoutTemplate] == []
