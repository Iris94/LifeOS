"""The hunt domain: standing searches on their own cadence, results
stored once, recommendations as proposals. Search and the LLM are
scripted; the tick's Python gates and dedupe run for real."""

import asyncio
import json
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest

import app.api.chat as chat_module
from app.models.agent import Agent
from app.models.agent_inbox import AgentInbox
from app.models.agent_proposal import AgentProposal
from app.models.ai_provider import AiProvider
from app.models.hunt import Hunt, HuntEntry
from app.models.schemas import HuntCreate, HuntUpdate
from app.services import council, research
from app.services.finances.dates import local_today
from app.services.hunt import queries, schedule, work
from app.services.hunt.hunts import create_hunt, set_entry_status, update_hunt


@pytest.fixture
def ready(fake_session):
    provider = AiProvider(
        name="P", base_url="https://x.invalid", api_key_encrypted="x",
        default_model="m", is_active=True,
    )
    fake_session.add(provider)
    fake_session.add(
        Agent(slug="argus", name="Argus", role="worker", domain="hunt",
              instructions="Watch.", provider_id=provider.id, is_active=True)
    )
    return fake_session


def add_hunt(session, **values):
    hunt = Hunt(
        **{
            "title": "Umbraco jobs", "description": "", "kind": "job",
            "status": "active", "keywords": ["Umbraco"], "include_domains": [],
            "exclude_terms": [], "geography": "Remote", "price_min": None,
            "price_max": None, "price_currency": "", "max_age_days": 30,
            "want_contacts": True, "schedule_kind": "interval",
            "interval_days": 2, "weekday": None, "month_day": 15,
            "next_due_at": schedule.as_datetime(local_today()),
            "last_run_note": "", "last_run_failed": False, "progress_md": "",
            "goal_id": None, **values,
        }
    )
    session.add(hunt)
    return hunt


# --- cadence maths ----------------------------------------------------------


def test_schedule_math():
    monday = date(2026, 12, 21)  # a Monday
    assert schedule.first_due_on_or_after("daily", 1, None, 15, monday) == monday
    assert schedule.first_due_on_or_after("interval", 3, None, 15, monday) == monday
    assert schedule.first_due_on_or_after("weekly", 7, 2, 15, monday) == date(2026, 12, 23)
    assert schedule.first_due_on_or_after("weekly", 7, 0, 15, monday) == monday
    assert schedule.first_due_on_or_after("monthly_day", 30, None, 15, monday) == date(2027, 1, 15)
    assert schedule.first_due_on_or_after("monthly_day", 30, None, 25, monday) == date(2026, 12, 25)

    assert schedule.next_due_after("daily", 1, None, 15, monday) == date(2026, 12, 22)
    assert schedule.next_due_after("interval", 2, None, 15, monday) == date(2026, 12, 23)
    assert schedule.next_due_after("weekly", 7, 0, 15, monday) == date(2026, 12, 28)
    assert schedule.next_due_after("monthly_day", 30, None, 15, date(2026, 12, 15)) == date(2027, 1, 15)
    assert schedule.next_due_after("monthly_day", 30, None, 15, date(2026, 12, 14)) == date(2026, 12, 15)

    assert schedule.retention_days("daily", 1) == 90
    assert schedule.retention_days("interval", 30) == 180
    assert schedule.run_cap("daily") == 2
    assert schedule.run_cap("monthly_day") == 6


def test_canonical_url_dedupes_tracking_and_www():
    a = queries.canonical_url("https://www.Example.com/jobs/1/?utm_source=x&ref=y")
    b = queries.canonical_url("https://example.com/jobs/1")
    assert a == b == "https://example.com/jobs/1"
    assert queries.url_hash(a) == queries.url_hash(b)


# --- the page ---------------------------------------------------------------


def test_create_cleans_and_schedules(client, ready, monkeypatch):
    seen = []

    async def intake(hunt_id):
        seen.append(hunt_id)

    monkeypatch.setattr("app.services.hunt.reviews.intake_background", intake)
    created = client.post(
        "/api/hunt",
        json={
            "title": " Umbraco poslovi ", "kind": "job",
            "keywords": ["Umbraco", " Umbraco ", "developer"],
            "include_domains": ["LINKEDIN.com"], "schedule_kind": "interval",
            "interval_days": 3,
        },
    )
    assert created.status_code == 201
    hunt = created.json()
    assert hunt["title"] == "Umbraco poslovi"
    assert hunt["keywords"] == ["Umbraco", "developer"]
    assert hunt["include_domains"] == ["linkedin.com"]
    from app.services.finances.dates import LOCAL_TZ

    due = datetime.fromisoformat(hunt["next_due_at"].replace("Z", "+00:00"))
    assert due.astimezone(LOCAL_TZ).date() == local_today()
    assert len(seen) == 1
    assert {row.domain for row in ready.store[AgentInbox]} == {"hunt"}

    bad = client.patch(f"/api/hunt/{hunt['id']}", json={"schedule_kind": "weekly", "weekday": None})
    assert bad.status_code == 200
    assert bad.json()["weekday"] == 0
    assert client.delete(f"/api/hunt/{hunt['id']}").status_code == 204
    assert client.get("/api/hunt").json() == []


# --- the tick ----------------------------------------------------------------


class TickEngine:
    """hunt_plan: no extra queries. hunt_enrich: fills the first entry."""

    calls: list = []

    def __init__(self, session):
        pass

    async def run_agent(self, slug, input_data, triggered_by=None, task=None, **kwargs):
        type(self).calls.append((task, input_data))
        if task == "hunt_plan":
            answer = {"queries": []}
        elif task == "hunt_enrich":
            first = input_data["entries"][0]
            answer = {
                "entries": [{
                    "entry_id": first["id"], "org": "Acme", "kind": "job",
                    "price_amount": 5000, "price_currency": "EUR",
                    "contact_name": "Ana Horvat", "contact_title": "Head of Engineering",
                    "contact_email": "ana@acme.test", "contact_phone": "",
                    "contact_url": "https://linkedin.example/ana",
                }],
                "progress_md": "Two matches this run.",
                "proposals": [{
                    "title": "Email to Ana Horvat", "rationale": "Acme is hiring.",
                    "entry_id": first["id"], "recipient_name": "Ana Horvat",
                    "recipient_email": "ana@acme.test", "subject": "Umbraco contractor",
                    "draft": "Hi Ana, I found your Umbraco role...",
                }],
            }
        else:  # pragma: no cover
            answer = {}
        return SimpleNamespace(id=uuid4(), output_data={"result": json.dumps(answer)})


ROWS = [
    {"title": "Umbraco Developer", "url": "https://www.acme.test/jobs/1?utm_source=x",
     "published": "2026-12-20T00:00:00Z", "text": "Acme seeks an Umbraco developer.", "provider": "exa"},
    {"title": "Umbraco Developer", "url": "https://acme.test/jobs/1/",
     "published": "2026-12-20T00:00:00Z", "text": "Same job, syndicated.", "provider": "exa"},
    {"title": "Senior Umbraco Engineer", "url": "https://jobs.example.test/42",
     "published": "2026-12-21T00:00:00Z", "text": "Remote Umbraco role.", "provider": "tavily"},
]


@pytest.fixture
def ticking(monkeypatch):
    TickEngine.calls = []
    searches: list[list] = []

    async def fake_search(session, queries_):
        searches.append(queries_)
        return ROWS

    async def connected(session):
        return True

    monkeypatch.setattr(work, "AgentEngine", TickEngine)
    monkeypatch.setattr(research, "is_connected", connected)
    monkeypatch.setattr(research, "search", fake_search)
    return searches


def test_tick_stores_dedupes_enriches_and_proposes(ready, ticking):
    hunt = add_hunt(ready)
    today = local_today()
    result = asyncio.run(work.run_due_hunts(ready, today=today))
    assert result["outcome"] == "done"
    entries = ready.store[HuntEntry]
    assert len(entries) == 2
    first = next(row for row in entries if row.org == "Acme")
    assert first.seen_count == 2
    assert first.contact_email == "ana@acme.test"
    assert hunt.progress_md == "Two matches this run."
    assert "2 new" in hunt.last_run_note
    assert hunt.next_due_at == schedule.as_datetime(today + timedelta(days=2))
    (proposal,) = [p for p in ready.store[AgentProposal] if p.kind == "hunt_outreach"]
    assert proposal.payload["entry_id"] == str(first.id)
    assert len(ticking) == 1

    # Re-run forced the same day: seen again, nothing new, no second proposal.
    again = asyncio.run(work.run_due_hunts(ready, today=today, force=True))
    assert again["outcome"] == "done"
    assert len(ready.store[HuntEntry]) == 2
    assert first.seen_count == 4
    assert len([p for p in ready.store[AgentProposal] if p.kind == "hunt_outreach"]) == 1


def test_tick_skips_not_due_and_paused(ready, ticking):
    hunt = add_hunt(ready)
    hunt.next_due_at = schedule.as_datetime(local_today() + timedelta(days=1))
    assert asyncio.run(work.run_due_hunts(ready))["outcome"] == "no_data"
    assert ticking == []

    hunt.status = "paused"
    hunt.next_due_at = schedule.as_datetime(local_today())
    assert asyncio.run(work.run_due_hunts(ready, force=True))["outcome"] == "no_data"
    assert ticking == []


def test_dismiss_and_archive_clear_text(ready):
    hunt = add_hunt(ready)
    entry = HuntEntry(
        hunt_id=hunt.id, kind="job", title="Old posting", org="OldCo",
        url="https://old.example.test/1", url_hash="x" * 64, source_domain="old.example.test",
        provider="exa", published_at=None, snippet="secret-ish text", price_amount=None,
        price_currency="", contact_name="Ana", contact_title="", contact_email="a@b.test",
        contact_phone="", contact_url="", first_seen_at=datetime.now(timezone.utc),
        last_seen_at=datetime.now(timezone.utc) - timedelta(days=200),
        seen_count=1, status="new",
    )
    ready.add(entry)
    from app.services.hunt.hunts import archive_stale

    archived = asyncio.run(archive_stale(ready, hunt, local_today()))
    assert archived == 1
    assert (entry.status, entry.snippet, entry.contact_email) == ("archived", "", "")

    entry.status = "new"
    entry.snippet = "text again"
    asyncio.run(set_entry_status(ready, hunt.id, entry.id, "dismissed"))
    assert (entry.status, entry.snippet) == ("dismissed", "")


def test_update_recomputes_due_and_validates(ready):
    hunt = add_hunt(ready)
    hunt.next_due_at = schedule.as_datetime(local_today() + timedelta(days=5))
    updated = asyncio.run(
        update_hunt(ready, hunt.id, HuntUpdate(schedule_kind="interval", interval_days=3))
    )
    # A future due date is recomputed on schedule change; first due is today.
    assert updated.next_due_at == schedule.as_datetime(local_today())
    made = asyncio.run(create_hunt(ready, HuntCreate(title="Weekly one", schedule_kind="weekly")))
    assert made.weekday == 0


# --- chat --------------------------------------------------------------------


class ChatEngine:
    answers: dict = {}

    def __init__(self, session):
        pass

    async def get_agent(self, slug):
        domain = None if slug == "neuro" else "hunt"
        return SimpleNamespace(id=uuid4(), slug=slug, name=slug.title(), domain=domain)

    async def run_agent(self, slug, input_data, triggered_by=None, task=None, **kwargs):
        answer = type(self).answers.get(task, "Ok.")
        if isinstance(answer, list):
            answer = answer.pop(0) if len(answer) > 1 else answer[0]
        text = answer if isinstance(answer, str) else json.dumps(answer)
        return SimpleNamespace(id=uuid4(), output_data={"result": text}, slug=slug)


def test_chat_creates_pauses_and_deletes_hunt(client, ready, monkeypatch):
    ready.add(Agent(slug="neuro", name="Neuro", role="orchestrator", is_active=True))
    ChatEngine.answers = {
        "hunt_extract": [
            {
                "reply": "Hunt created.",
                "requires_confirmation": False,
                "actions": [{
                    "action": "create_hunt", "hunt_id": None,
                    "fields": {"title": "Umbraco poslovi", "kind": "job",
                               "keywords": ["Umbraco"], "schedule_kind": "weekly", "weekday": 1},
                }],
            },
            {
                "reply": "Paused.",
                "requires_confirmation": False,
                "actions": [],  # filled below with the real id
            },
            {
                "reply": "Deleted.",
                "requires_confirmation": False,
                "actions": [],  # filled below with the real id
            },
        ]
    }
    for module in (chat_module,):
        monkeypatch.setattr(module, "AgentEngine", ChatEngine)

    first = client.post("/api/chat", json={"message": "napravi mi hunt za umbraco poslove", "agent": "neuro"})
    assert first.status_code == 200, first.text
    (hunt,) = ready.store[Hunt]
    assert hunt.title == "Umbraco poslovi"

    ChatEngine.answers["hunt_extract"][0] = {
        "reply": "Paused.",
        "requires_confirmation": False,
        "actions": [{
            "action": "update_hunt", "hunt_id": str(hunt.id),
            "fields": {"status": "paused"},
        }],
    }
    second = client.post("/api/chat", json={"message": "pauziraj taj hunt", "agent": "neuro"})
    assert second.status_code == 200, second.text
    assert hunt.status == "paused"

    ChatEngine.answers["hunt_extract"][0] = {
        "reply": "Deleted.",
        "requires_confirmation": False,
        "actions": [{"action": "delete_hunt", "hunt_id": str(hunt.id), "fields": None}],
    }
    third = client.post("/api/chat", json={"message": "obrisi taj hunt", "agent": "neuro"})
    assert third.status_code == 200, third.text
    assert ready.store[Hunt] == []


# --- council -------------------------------------------------------------------


class CouncilEngine:
    def __init__(self, session):
        pass

    async def run_agent(self, slug, input_data, triggered_by=None, task=None, **kwargs):
        answers = {
            "council_opening": {"opening": "Open.", "questions": []},
            "council_statement": "Statement.",
            "council_closing": {"title": "T", "summary": "S"},
            "council_translate": {"title_bs": "T", "summary_bs": "S", "messages_bs": []},
        }
        answer = answers.get(task, "Ok.")
        text = answer if isinstance(answer, str) else json.dumps(answer)
        return SimpleNamespace(id=uuid4(), output_data={"result": text}, slug=slug)


def test_council_includes_hunt(ready, monkeypatch):
    ready.add(Agent(slug="neuro", name="Neuro", role="orchestrator", is_active=True))
    monkeypatch.setattr(council, "AgentEngine", CouncilEngine)
    session_row = asyncio.run(council.generate_council(ready))
    assert session_row is not None
    slugs = {row.get("agent_slug") for row in session_row.transcript}
    assert "argus" in slugs
    assert "hunt" in council.DOMAIN_ORDER
