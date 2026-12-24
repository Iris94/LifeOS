import asyncio
import json
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import app.services.body.food as food_module
import app.services.body.reviews as reviews_module
import app.services.neuro as neuro_module
from app.models.agent import Agent
from app.models.agent_proposal import AgentProposal
from app.models.agent_report import AgentReport
from app.models.agent_run import AgentRun
from app.models.ai_provider import AiProvider
from app.models.domain_document import DomainDocument
from app.models.food_entry import FoodEntry
from app.models.memory_note import MemoryNote
from app.models.workout_log import WorkoutLog
from app.models.workout_template import WorkoutTemplate
from app.services.finances.dates import local_today
from app.services.jobs import (
    JobNotFoundError,
    find_definition,
    is_due,
    period_for,
    run_job,
)
from app.models.council_session import CouncilSession
from app.services.neuro import ensure_daily_briefing, maybe_compress_neuro_memory

TODAY = date(2026, 12, 16)


class FakeEngine:
    calls: list[dict] = []
    proposal_out: dict | None = None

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
                "task": task,
                "json_mode": json_mode,
            }
        )
        if task == "body_review":
            result = json.dumps(
                {
                    "section_md": "Trained well. Protein was adequate.",
                    "summary": "Solid day.",
                    "current_state": (
                        "Weekly state: consistent."
                        if input_data.get("cadence") in ("weekly", "monthly")
                        else None
                    ),
                    "priority": 3,
                    "title": "Body review",
                }
            )
        elif task == "body_proposal_review":
            result = json.dumps(type(self).proposal_out or {})
        elif task == "neuro_daily_briefing":
            result = "- [body] A proposal is waiting in the Forge."
        elif task == "neuro_memory_compress":
            users = "; ".join(m.get("user", "") for m in input_data.get("messages", []))
            result = json.dumps(
                {
                    "memory_md": f"# Neuro memory\n\nFacts: {users}",
                    "notes": [
                        {
                            "kind": "preference",
                            "content": "Prefers morning workouts",
                            "expires_at": None,
                            "confidence": 90,
                        },
                        {
                            "kind": "date",
                            "content": "Call the dentist",
                            "expires_at": (local_today() + timedelta(days=5)).isoformat(),
                            "confidence": 80,
                        },
                    ],
                }
            )
        elif task == "analyze_food":
            result = json.dumps(
                {
                    "summary": "Solid protein day.",
                    "estimate": {
                        "kcal_min": 1800,
                        "kcal_max": 2000,
                        "protein_g": 120,
                        "carbs_g": 150,
                        "fat_g": 60,
                    },
                    "observations": ["Good protein."],
                    "priority": 3,
                }
            )
        elif task == "neuro_food_comment":
            report = input_data.get("report") or {}
            result = f"{report.get('analyzed_by')} analysed food for {report.get('period_label')}. Solid day."
        else:
            result = "Neuro reply."
        return SimpleNamespace(
            id=uuid4(), status="done", output_data={"result": result}
        )


def _patch_engines(monkeypatch):
    FakeEngine.calls = []
    FakeEngine.proposal_out = None
    monkeypatch.setattr(reviews_module, "AgentEngine", FakeEngine)
    monkeypatch.setattr(neuro_module, "AgentEngine", FakeEngine)


def _seed_agents(fake_session, *, body_provider=True):
    provider = AiProvider(
        name="P",
        base_url="https://example.invalid/v1",
        api_key_encrypted="x",
        default_model="m",
        is_active=True,
    )
    fake_session.add(provider)
    kinetix = Agent(
        slug="kinetix",
        name="Kinetix",
        role="worker",
        domain="body",
        instructions="Coach.",
        provider_id=provider.id if body_provider else None,
        allowed_tools=[],
        is_active=True,
    )
    fake_session.add(kinetix)
    neuro = Agent(
        slug="neuro",
        name="Neuro",
        role="orchestrator",
        md_spec_path="agents_specs/neuro.md",
        provider_id=provider.id,
        allowed_tools=[],
        is_active=True,
    )
    fake_session.add(neuro)
    return kinetix, neuro


def _seed_template(fake_session, **overrides):
    data = {
        "name": "Upper body",
        "environment": "home",
        "color_key": "blue",
        "icon_key": "zap",
        "is_timed": False,
        "duration_sec": None,
        "exercises": [
            {
                "exercise_id": "Pushups",
                "name": "Pushups",
                "mode": "reps",
                "sets": 3,
                "reps": 10,
                "duration_sec": None,
                "weight_kg": None,
            }
        ],
        "created_by": "user",
    }
    data.update(overrides)
    template = WorkoutTemplate(**data)
    fake_session.add(template)
    return template


def _seed_log(fake_session, day, *, template=None, reps=10, duration=900, name="Upper body"):
    log = WorkoutLog(
        template_id=template.id if template else None,
        workout_name=name,
        environment="home",
        color_key=template.color_key if template else None,
        icon_key=template.icon_key if template else None,
        is_timed=False,
        performed_on=day,
        duration_sec=duration,
        exercises=[
            {
                "exercise_id": "Pushups",
                "name": "Pushups",
                "mode": "reps",
                "sets": [{"reps": reps, "duration_sec": None, "weight_kg": None}],
            }
        ],
        notes=None,
        created_by="user",
    )
    fake_session.add(log)
    return log


def test_periods_and_due_logic():
    weekly = find_definition("body", "weekly")
    assert weekly.weekday == 0  # Monday (per-domain weekday rotation)
    assert period_for(weekly, date(2026, 12, 18)) == (date(2026, 12, 12), date(2026, 12, 18))

    monthly = find_definition("body", "monthly")
    assert period_for(monthly, date(2027, 1, 1)) == (date(2026, 12, 1), date(2026, 12, 31))

    daily = find_definition("body", "daily")
    assert period_for(daily, date(2026, 12, 18), last_success_end=date(2026, 12, 15)) == (
        date(2026, 12, 16),
        date(2026, 12, 18),
    )

    review = find_definition("body", "proposal_review")
    assert not is_due(review, date(2026, 12, 20), last_success_end=date(2026, 12, 15), last_success_at=None)
    assert is_due(review, date(2026, 12, 26), last_success_end=date(2026, 12, 15), last_success_at=None)
    assert not is_due(weekly, date(2026, 12, 17), last_success_end=None, last_success_at=None)


def test_unknown_job_is_rejected(fake_session):
    try:
        asyncio.run(run_job(fake_session, domain="body", cadence="yearly"))
    except JobNotFoundError:
        return
    raise AssertionError("expected JobNotFoundError")


def test_daily_review_appends_document_and_dedupes(fake_session, monkeypatch):
    _patch_engines(monkeypatch)
    _seed_agents(fake_session)
    _seed_log(fake_session, TODAY)

    first = asyncio.run(
        run_job(fake_session, domain="body", cadence="daily", as_of=TODAY)
    )
    assert first.status == "succeeded"
    assert len(FakeEngine.calls) == 1
    assert FakeEngine.calls[0]["slug"] == "kinetix"
    assert FakeEngine.calls[0]["task"] == "body_review"

    docs = fake_session.store[DomainDocument]
    assert len(docs) == 1 and docs[0].domain == "body"
    assert "Daily review — 2026-12-16 to 2026-12-16" in docs[0].content_md
    assert "Trained well." in docs[0].content_md
    assert fake_session.store[AgentReport][0].payload["kind"] == "body_review"

    second = asyncio.run(
        run_job(fake_session, domain="body", cadence="daily", as_of=TODAY)
    )
    assert second.id == first.id
    assert len(FakeEngine.calls) == 1  # deduped, agent not called again

    forced = asyncio.run(
        run_job(fake_session, domain="body", cadence="daily", as_of=TODAY, force=True)
    )
    assert forced.id != first.id
    assert docs[0].version == 2
    assert docs[0].content_md.count("Daily review") == 2


def test_review_without_data_skips_agent(fake_session, monkeypatch):
    _patch_engines(monkeypatch)
    _seed_agents(fake_session)

    run = asyncio.run(run_job(fake_session, domain="body", cadence="daily", as_of=TODAY))
    assert run.status == "skipped"
    assert run.output["outcome"] == "no_data"
    assert FakeEngine.calls == []


def test_manual_job_api(client, fake_session, monkeypatch):
    _patch_engines(monkeypatch)
    _seed_agents(fake_session)
    _seed_log(fake_session, TODAY)

    response = client.post(
        "/api/jobs/run",
        json={"domain": "body", "cadence": "daily", "as_of": str(TODAY)},
    )
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "succeeded"

    unknown = client.post(
        "/api/jobs/run", json={"domain": "body", "cadence": "yearly"}
    )
    assert unknown.status_code == 422

    definitions = client.get("/api/jobs/definitions").json()
    assert any(d["key"] == "body_weekly" and d["weekday"] == 0 for d in definitions)


def test_proposal_review_creates_proposal_and_accept_applies_it(fake_session, monkeypatch, client):
    _patch_engines(monkeypatch)
    _seed_agents(fake_session)
    template = _seed_template(fake_session)
    # Plateau: same reps in current and previous windows, repeated sessions.
    for day in (date(2026, 12, 2), date(2026, 12, 5)):
        _seed_log(fake_session, day, template=template, reps=10)
    for day in (date(2026, 12, 12), date(2026, 12, 14), TODAY):
        _seed_log(fake_session, day, template=template, reps=10)

    FakeEngine.proposal_out = {
        "should_propose": True,
        "summary": "Progress stalled; add reps.",
        "priority": 2,
        "notify": True,
        "questions": ["Did the last session feel harder?"],
        "proposals": [
            {
                "kind": "workout_update",
                "title": "Upper body: 10 to 12 reps",
                "rationale": "Same reps across repeated sessions.",
                "template_id": str(template.id),
                "payload": {
                    "name": "Upper body",
                    "environment": "home",
                    "color_key": "blue",
                    "icon_key": "zap",
                    "is_timed": False,
                    "duration_sec": None,
                    "exercises": [
                        {
                            "exercise_id": "Pushups",
                            "mode": "reps",
                            "sets": 3,
                            "reps": 12,
                            "duration_sec": None,
                            "weight_kg": None,
                        }
                    ],
                },
            }
        ],
    }

    run = asyncio.run(
        run_job(fake_session, domain="body", cadence="proposal_review", as_of=TODAY)
    )
    assert run.status == "succeeded", run.output
    assert run.output["invalid_proposals"] == []
    proposals = fake_session.store[AgentProposal]
    assert len(proposals) == 2  # update + question
    update = next(p for p in proposals if p.kind == "workout_update")
    assert update.status == "pending"
    assert update.base_snapshot["exercises"][0]["reps"] == 10

    accepted = client.post(f"/api/proposals/{update.id}/accept")
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["status"] == "applied"
    listing = client.get("/api/body/workouts").json()
    assert listing[0]["exercises"][0]["reps"] == 12

    # Accepting again is idempotent, rejecting afterwards conflicts.
    again = client.post(f"/api/proposals/{update.id}/accept")
    assert again.status_code == 200
    rejected = client.post(f"/api/proposals/{update.id}/reject")
    assert rejected.status_code == 409


def test_stale_base_proposal_conflicts_on_accept(fake_session, monkeypatch, client):
    _patch_engines(monkeypatch)
    template = _seed_template(fake_session)
    stale = AgentProposal(
        domain="body",
        kind="workout_update",
        title="Stale edit",
        rationale="old",
        payload={
            "name": "Upper body B",
            "environment": "home",
            "color_key": "blue",
            "icon_key": "zap",
            "is_timed": False,
            "duration_sec": None,
            "exercises": [
                {
                    "exercise_id": "Pushups",
                    "mode": "reps",
                    "sets": 3,
                    "reps": 99,
                    "duration_sec": None,
                    "weight_kg": None,
                }
            ],
        },
        base_template_id=template.id,
        base_snapshot={
            "name": "Upper body",
            "environment": "home",
            "color_key": "blue",
            "icon_key": "zap",
            "is_timed": False,
            "duration_sec": None,
            "exercises": [
                {
                    "exercise_id": "Pushups",
                    "name": "Pushups",
                    "mode": "reps",
                    "sets": 3,
                    "reps": 10,
                    "duration_sec": None,
                    "weight_kg": None,
                }
            ],
        },
        status="pending",
    )
    fake_session.add(stale)
    template.name = "Changed meanwhile"

    response = client.post(f"/api/proposals/{stale.id}/accept")
    assert response.status_code == 409


def test_daily_briefing_presents_once_per_day(fake_session, monkeypatch, client):
    _patch_engines(monkeypatch)
    kinetix, _neuro = _seed_agents(fake_session)
    report = AgentReport(
        agent_id=kinetix.id,
        domain="body",
        title="Weekly review",
        summary="Consistent week.",
        priority=2,
        payload={"kind": "body_review"},
    )
    fake_session.add(report)
    proposal = AgentProposal(
        domain="body",
        agent_id=kinetix.id,
        kind="question",
        title="Question from your coach",
        rationale="check in",
        payload={"question": "How did it feel?"},
        status="pending",
    )
    fake_session.add(proposal)

    briefing = client.get("/api/dashboard/briefing")
    assert briefing.status_code == 200, briefing.text
    body = briefing.json()
    assert body["agent"] == "neuro"
    assert "proposal is waiting" in body["message"]
    assert body["suggestions"] == ["Question from your coach"]
    assert report.read_by_neuro_at is not None
    assert proposal.presented_at is not None
    assert len([c for c in FakeEngine.calls if c["task"] == "neuro_daily_briefing"]) == 1

    again = client.get("/api/dashboard/briefing")
    assert again.json()["message"] == body["message"]
    assert len([c for c in FakeEngine.calls if c["task"] == "neuro_daily_briefing"]) == 1

    # Overview badge: the unread report and the undecided proposal.
    assert client.get("/api/dashboard/events/count").json() == {"count": 2}
    unread = client.get("/api/agent-reports?unseen=true").json()
    assert [row["id"] for row in unread] == [str(report.id)]
    seen = client.post(
        "/api/dashboard/events/seen",
        json={"report_ids": body["reportIds"], "proposal_ids": body["proposalIds"]},
    )
    # Seeing a proposal does not decide it, so it keeps counting.
    assert seen.json() == {"seen": 2, "count": 1}
    assert client.get("/api/agent-reports?unseen=true").json() == []
    assert client.get("/api/agent-reports").json()[0]["user_seen_at"] is not None
    assert report.user_seen_at is not None and proposal.user_seen_at is not None

    # A new event later the same day regenerates today's briefing.
    late = AgentReport(
        agent_id=kinetix.id,
        domain="body",
        title="Late warning",
        summary="Skipped two sessions.",
        priority=1,
        payload={"kind": "body_review"},
    )
    fake_session.add(late)
    assert client.get("/api/dashboard/events/count").json() == {"count": 2}
    refreshed = client.get("/api/dashboard/briefing").json()
    assert len([c for c in FakeEngine.calls if c["task"] == "neuro_daily_briefing"]) == 2
    assert str(late.id) in refreshed["reportIds"]
    assert refreshed["unseenCount"] == 2


def test_briefing_keeps_only_what_can_be_spoken():
    text = (
        "- [finances] Ledger needs a decision from you.\n"
        "- The bill is 200 KM. It is due on 23 December.\n"
        "- Buy a new tracksuit is close. \"Laptop\" waits.\n"
        "- Kupi poklon mami uskoro, možda. **Training** looks steady"
    )
    assert neuro_module.speakable(text, ["Buy a new tracksuit", "Training"]) == (
        "Ledger needs a decision from you. Training looks steady."
    )


def test_unseen_council_does_not_rebuild_the_briefing_every_time(fake_session, monkeypatch):
    _patch_engines(monkeypatch)
    _seed_agents(fake_session)
    now = datetime.now(timezone.utc)
    fake_session.add(
        CouncilSession(
            title="Council", summary="All steady.", transcript=[], created_at=now
        )
    )
    first = asyncio.run(ensure_daily_briefing(fake_session))
    first.updated_at = now + timedelta(minutes=1)
    asyncio.run(ensure_daily_briefing(fake_session))
    assert [c["task"] for c in FakeEngine.calls] == ["neuro_daily_briefing"]


def test_neuro_memory_compresses_after_ten_messages(fake_session, monkeypatch):
    _patch_engines(monkeypatch)
    _kinetix, neuro = _seed_agents(fake_session)
    base = datetime(2026, 12, 16, 10, 0, tzinfo=timezone.utc)
    for index in range(10):
        fake_session.add(
            AgentRun(
                agent_id=neuro.id,
                triggered_by="user",
                status="done",
                input_data={"message": f"msg {index}"},
                output_data={"result": f"reply {index}"},
                created_at=base + timedelta(minutes=index),
            )
        )

    result = asyncio.run(maybe_compress_neuro_memory(fake_session))
    assert result["outcome"] == "done"
    assert result["processed"] == 10
    assert result["notes_added"] == 2
    doc = fake_session.store[DomainDocument][0]
    assert doc.domain == "neuro"
    assert "msg 0" in doc.content_md and "msg 9" in doc.content_md
    notes = fake_session.store[MemoryNote]
    assert {n.kind for n in notes} == {"preference", "date"}
    upcoming = asyncio.run(neuro_module.upcoming_memory_notes(fake_session))
    assert upcoming[0].kind == "date"  # soonest expiry first

    again = asyncio.run(maybe_compress_neuro_memory(fake_session))
    assert again["outcome"] == "not_due"


def test_food_analysis_passes_agent_name_and_period_to_neuro(fake_session, monkeypatch, client):
    _patch_engines(monkeypatch)
    _seed_agents(fake_session)

    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def fake_factory():
        yield fake_session

    monkeypatch.setattr(food_module, "async_session_factory", fake_factory)
    monkeypatch.setattr(food_module, "AgentEngine", FakeEngine)

    today = date.today().isoformat()
    created = client.post(
        "/api/body/food",
        json={"eaten_from": today, "eaten_to": today, "raw_text": "Eggs and toast."},
    )
    assert created.status_code == 201
    # Creation is a plain entry now; analysis runs on demand.
    from app.models.food_entry import FoodEntry as _FoodEntry

    asyncio.run(
        food_module.analyze_entry_now(fake_session, fake_session.store[_FoodEntry][-1])
    )
    neuro_call = [c for c in FakeEngine.calls if c["task"] == "neuro_food_comment"][0]
    report = neuro_call["input"]["report"]
    assert report["analyzed_by"] == "Kinetix"
    assert report["period_label"] == "today"
    entry = client.get("/api/body/food").json()["items"][0]
    assert entry["neuro_comment"].startswith("Kinetix analysed food for today")
