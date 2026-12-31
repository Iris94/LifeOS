import json
from types import SimpleNamespace
from uuid import uuid4

import app.services.conversation_import as import_module
import app.services.neuro as neuro_module
from app.models.agent import Agent
from app.models.agent_inbox import AgentInbox
from app.models.agent_proposal import AgentProposal
from app.models.memory_note import MemoryNote

captured: dict = {}
_BENCH_ID = "Barbell_Bench_Press_-_Medium_Grip"


class ImportEngine:
    def __init__(self, session):
        captured["session"] = session

    async def get_agent(self, slug):
        return SimpleNamespace(slug=slug, domain=None, id=uuid4())

    async def run_agent(self, slug, input_data, triggered_by, **kwargs):
        captured["slug"] = slug
        captured["input"] = input_data
        captured["kwargs"] = kwargs
        items = [
            {
                "item_kind": "memory",
                "note_kind": "fact",
                "content": "User trains lower body at the gym, squat 50 kg.",
                "domain": "body",
                "expires_at": None,
                "confidence": 90,
            },
            {
                "item_kind": "memory",
                "note_kind": "preference",
                "content": "user likes MORNING training",
                "domain": None,
                "expires_at": None,
                "confidence": None,
            },
            {
                "item_kind": "memory",
                "note_kind": "superpower",
                "content": "Can fly.",
                "domain": None,
                "expires_at": None,
                "confidence": None,
            },
            {
                "item_kind": "goal",
                "goal": {
                    "title": "Gain 5 kg of muscle",
                    "text": "",
                    "domain": "body",
                    "extra_domains": [],
                    "target_date": "2027-03-03",
                    "target_amount_bam": None,
                },
            },
            {
                "item_kind": "goal",
                "goal": {
                    "title": "Gain 5 kg of muscle",
                    "text": "",
                    "domain": "body",
                    "extra_domains": [],
                    "target_date": "2027-03-03",
                    "target_amount_bam": None,
                },
            },
            {
                "item_kind": "workout",
                "template": {
                    "name": "Upper body",
                    "exercises": [
                        {
                            "exercise_id": _BENCH_ID,
                            "name": "Barbell Bench Press - Medium Grip",
                            "sets": [
                                {"reps": 8, "duration_sec": None, "weight_kg": None},
                                {"reps": 8, "duration_sec": None, "weight_kg": None},
                            ],
                        }
                    ],
                },
            },
            {
                "item_kind": "schedule",
                "event": {
                    "title": "Dentist appointment",
                    "event_date": "2027-01-20",
                    "kind": "appointment",
                    "yearly": False,
                    "notes": "",
                    "domain": "schedule",
                    "extra_domains": [],
                    "amount_bam": None,
                },
            },
            {"item_kind": "finance", "content": "spent 40 EUR"},
        ]
        return SimpleNamespace(
            id=uuid4(),
            status="done",
            output_data={"result": json.dumps({"items": items})},
        )


class ModifyImportEngine:
    def __init__(self, session):
        captured["session"] = session

    async def get_agent(self, slug):
        return SimpleNamespace(slug=slug, domain=None, id=uuid4())

    async def run_agent(self, slug, input_data, triggered_by, **kwargs):
        captured["input"] = input_data
        captured["kwargs"] = kwargs
        revised = {
            "reply": "Trimmed to one note.",
            "title": None,
            "rationale": None,
            "payload": {
                "notes": [
                    {
                        "kind": "fact",
                        "content": "User trains lower body at the gym.",
                        "domain": "body",
                        "expires_at": None,
                        "confidence": 80,
                    }
                ]
            },
        }
        return SimpleNamespace(
            id=uuid4(),
            status="done",
            output_data={"result": json.dumps(revised)},
        )


def _seed_neuro(fake_session):
    neuro = Agent(
        id=uuid4(), slug="neuro", name="Neuro", role="orchestrator",
        domain=None, provider_id=uuid4(), is_active=True,
    )
    fake_session.add(neuro)
    fake_session.add(
        MemoryNote(kind="preference", content="User likes morning training")
    )
    return neuro


def _import(client, fake_session, monkeypatch):
    monkeypatch.setattr(import_module, "AgentEngine", ImportEngine)
    return client.post(
        "/api/import/conversation",
        json={
            "text": "Trening plan: bench press 3x8, squat svaki drugi dan...",
            "source": "Gemini chat",
        },
    )


def test_import_creates_proposals_and_dedupes(client, fake_session, monkeypatch):
    _seed_neuro(fake_session)

    response = _import(client, fake_session, monkeypatch)

    assert response.status_code == 200, response.text
    body = response.json()
    # 8 extracted: memory(1 kept, 1 dup, 1 bogus), goal(1 kept, 1 dup),
    # workout, schedule, unknown kind -> 4 dropped, 4 proposals.
    assert body == {
        "items": 8,
        "proposals_created": 4,
        "memory_notes": 1,
        "dropped": 4,
    }
    assert captured["kwargs"].get("task") == "conversation_import"
    assert any(
        _BENCH_ID in line for line in captured["input"]["exercise_catalogue"]
    )
    by_kind = {p.kind: p for p in fake_session.store[AgentProposal]}
    assert set(by_kind) == {
        "memory_import",
        "goal_create",
        "workout_create",
        "schedule_event_create",
    }
    assert all(p.status == "pending" for p in by_kind.values())
    workout = by_kind["workout_create"].payload
    assert workout["environment"] == "gym"
    assert workout["exercises"][0]["sets"] == 2
    assert workout["exercises"][0]["reps"] == 8
    # Nothing is written directly: no memory notes added yet.
    assert len(fake_session.store[MemoryNote]) == 1


def test_accept_memory_import_writes_notes_and_inbox(client, fake_session, monkeypatch):
    _seed_neuro(fake_session)
    _import(client, fake_session, monkeypatch)
    proposal = next(
        p for p in fake_session.store[AgentProposal] if p.kind == "memory_import"
    )

    compressed: dict = {}

    async def fake_compress(session, *, force=False, extra_material=None):
        compressed["force"] = force
        compressed["extra"] = extra_material
        return {"outcome": "done"}

    monkeypatch.setattr(
        neuro_module, "maybe_compress_neuro_memory", fake_compress
    )

    response = client.post(f"/api/proposals/{proposal.id}/accept")
    assert response.status_code == 200, response.text
    assert proposal.status == "applied"
    assert proposal.applied_resource_id == "1"
    contents = [n.content for n in fake_session.store[MemoryNote]]
    assert "User trains lower body at the gym, squat 50 kg." in contents
    assert len(fake_session.store[MemoryNote]) == 2
    inbox = fake_session.store[AgentInbox]
    assert len(inbox) == 1
    assert inbox[0].domain == "body"
    assert inbox[0].kind == "memory_note"
    assert compressed["force"] is True
    assert "squat 50 kg" in compressed["extra"]

    # Idempotent: accepting again writes nothing new.
    again = client.post(f"/api/proposals/{proposal.id}/accept")
    assert again.status_code == 200, again.text
    assert len(fake_session.store[MemoryNote]) == 2
    assert len(fake_session.store[AgentInbox]) == 1


def test_accept_low_confidence_tagged_note_stays_memory_only(
    client, fake_session, monkeypatch
):
    neuro = _seed_neuro(fake_session)
    proposal = AgentProposal(
        id=uuid4(),
        domain="neuro",
        agent_id=neuro.id,
        kind="memory_import",
        title="Imported memory: test",
        rationale="notes",
        payload={
            "notes": [
                {
                    "kind": "fact",
                    "content": "Confident body fact.",
                    "domain": "body",
                    "expires_at": None,
                    "confidence": 90,
                },
                {
                    "kind": "fact",
                    "content": "Vague maybe-body fact.",
                    "domain": "body",
                    "expires_at": None,
                    "confidence": 30,
                },
            ]
        },
        status="pending",
    )
    fake_session.add(proposal)

    async def fake_compress(session, *, force=False, extra_material=None):
        return {"outcome": "done"}

    monkeypatch.setattr(neuro_module, "maybe_compress_neuro_memory", fake_compress)

    response = client.post(f"/api/proposals/{proposal.id}/accept")
    assert response.status_code == 200, response.text
    # Both notes are saved to memory; only the confident one fans out.
    assert len(fake_session.store[MemoryNote]) == 3
    assert len(fake_session.store[AgentInbox]) == 1
    assert fake_session.store[AgentInbox][0].payload["content"] == "Confident body fact."


def test_modify_memory_import_revises_notes(client, fake_session, monkeypatch):
    import app.api.chat as chat_module

    neuro = _seed_neuro(fake_session)
    proposal = AgentProposal(
        id=uuid4(),
        domain="neuro",
        agent_id=neuro.id,
        kind="memory_import",
        title="Imported memory: Gemini chat",
        rationale="notes",
        payload={
            "notes": [
                {
                    "kind": "fact",
                    "content": "Old note one.",
                    "domain": None,
                    "expires_at": None,
                    "confidence": None,
                },
                {
                    "kind": "fact",
                    "content": "Old note two.",
                    "domain": None,
                    "expires_at": None,
                    "confidence": None,
                },
            ]
        },
        status="pending",
    )
    fake_session.add(proposal)
    monkeypatch.setattr(chat_module, "AgentEngine", ModifyImportEngine)

    response = client.post(
        "/api/chat",
        json={"message": "keep only the training note", "proposal_id": str(proposal.id)},
    )

    assert response.status_code == 200, response.text
    assert proposal.payload["notes"] == [
        {
            "kind": "fact",
            "content": "User trains lower body at the gym.",
            "domain": "body",
            "expires_at": None,
            "confidence": 80,
        }
    ]
    assert proposal.status == "pending"
