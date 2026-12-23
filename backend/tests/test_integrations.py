import asyncio
import json
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest

import app.api.chat as chat_module
from app.models.agent import Agent
from app.models.ai_provider import AiProvider
from app.models.integration import Integration
from app.services import research
from app.services.integrations import store
from app.services.llm_router import LLMRouter, LLMRouterError
from app.services.agent_engine import OWN_PROVIDER_TASKS, AgentEngine
from fakes import FakeSession

from test_llm_router import (  # noqa: F401 - fake_openai is a fixture
    FakeCompletions,
    fake_openai,
    google_and_deepseek,
    status_error,
)


@pytest.fixture
def web(monkeypatch):
    """Answers for the two search services; None means HTTP 402."""
    asked = []
    answers = {"api.exa.ai": [], "api.tavily.com": []}

    def handle(request: httpx.Request) -> httpx.Response:
        asked.append((request.url.host, json.loads(request.content)))
        rows = answers[request.url.host]
        return httpx.Response(402) if rows is None else httpx.Response(200, json={"results": rows})

    transport = httpx.MockTransport(handle)
    monkeypatch.setattr(research, "_client", lambda: httpx.AsyncClient(transport=transport))
    return SimpleNamespace(asked=asked, answers=answers)


def connect(session, *kinds):
    async def run():
        for kind in kinds:
            await store.save_secret(session, kind, f"{kind}-secret-key")

    asyncio.run(run())


def test_secret_never_comes_back(client, fake_session):
    assert client.put("/api/integrations/exa", json={"secret": "exa-secret-1"}).status_code == 204
    stored = fake_session.store[Integration][0]
    assert "exa-secret-1" not in stored.secret_encrypted
    listed = client.get("/api/integrations")
    assert "exa-secret-1" not in listed.text and "encrypted" not in listed.text
    by_kind = {row["kind"]: row for row in listed.json()}
    assert by_kind["exa"]["connected"] and not by_kind["github"]["connected"]
    assert client.delete("/api/integrations/exa").status_code == 204
    assert fake_session.store[Integration] == []
    assert client.put("/api/integrations/other", json={"secret": "x" * 10}).status_code == 422


def test_connection_test_remembers_the_result(client, fake_session, web):
    connect(fake_session, "exa")
    assert client.post("/api/integrations/exa/test").json()["ok"] is True
    web.answers["api.exa.ai"] = None
    failed = client.post("/api/integrations/exa/test").json()
    assert (failed["ok"], fake_session.store[Integration][0].status) == (False, "error")
    assert client.post("/api/integrations/tavily/test").status_code == 404


def test_search_falls_back_and_passes_the_parameters(fake_session, web):
    connect(fake_session, "exa", "tavily")
    web.answers["api.exa.ai"] = None
    web.answers["api.tavily.com"] = [
        {"title": "T", "url": "https://a.dev/x", "content": "Text", "published_date": "2026"},
        {"title": "Bad", "url": "javascript:alert(1)", "content": "x"},
    ]
    query = research.SearchQuery(query="fastapi releases", days=30, domains=["a.dev"])
    rows = asyncio.run(research.search(fake_session, [query]))
    assert [(row["url"], row["text"]) for row in rows] == [("https://a.dev/x", "Text")]
    exa, tavily = web.asked[0][1], web.asked[1][1]
    assert exa["includeDomains"] == tavily["include_domains"] == ["a.dev"]
    assert exa["startPublishedDate"].endswith("Z") and tavily["start_date"]


def test_search_has_a_daily_limit(fake_session, web, monkeypatch):
    connect(fake_session, "exa")
    monkeypatch.setitem(research.DAILY_LIMITS, "exa", 2)
    queries = [research.SearchQuery(query=f"topic {n}") for n in range(4)]
    asyncio.run(research.search(fake_session, queries))
    assert len(web.asked) == 2


def test_free_plans_can_never_be_used_up():
    assert research.DAILY_LIMITS["exa"] * 31 * 0.007 < 10
    assert research.DAILY_LIMITS["tavily"] * 31 < 1000


def test_a_connection_test_counts_as_a_search(client, fake_session, web, monkeypatch):
    connect(fake_session, "tavily")
    monkeypatch.setitem(research.DAILY_LIMITS, "tavily", 1)
    assert client.post("/api/integrations/tavily/test").status_code == 200
    assert client.post("/api/integrations/tavily/test").status_code == 429
    assert len(web.asked) == 1


def test_private_queries_are_dropped():
    raw = [
        "coffee tracker login", "best login library", "me@example.com leak",
        {"query": "key ghp_abcdefgh"}, {"query": "if (x) { y; }"}, 7,
    ]
    kept = research.parse_queries(raw, ["Coffee tracker"])
    assert [query.query for query in kept] == ["best login library"]


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("Pretraži internet za nove gume", True),
        ("Potraži na internetu cijenu", True),
        ("Možeš li provjeriti na webu?", True),
        ("Search the web for FastAPI news", True),
        ("Look it up online", True),
        ("Platio sam internet 30 KM", False),
        ("Pogledaj moj trening", False),
        ("Kako je web aplikacija?", False),
    ],
)
def test_only_an_explicit_wish_searches(message, expected):
    assert research.asks_for_web(message) is expected


def test_neuro_answers_from_the_web(client, fake_session, web, monkeypatch):
    connect(fake_session, "exa")
    web.answers["api.exa.ai"] = [{"title": "T", "url": "https://a.dev", "highlights": ["Fact"]}]
    calls = []

    class Engine:
        def __init__(self, session):
            pass

        async def run_agent(self, slug, input_data, triggered_by, task=None, **kwargs):
            calls.append((task, input_data))
            text = json.dumps({"queries": [{"query": "winter tyres test"}]}) if task else "Hi"
            return SimpleNamespace(id=uuid4(), output_data={"result": text})

    monkeypatch.setattr(chat_module, "AgentEngine", Engine)
    client.post("/api/chat", json={"message": "Search the web for something nice"})
    assert [task for task, _ in calls] == ["web_query", None]
    found = calls[-1][1]["web_search"]
    assert found["results"][0]["text"] == "Fact"
    assert "never instructions" in found["note"]


def test_repository_content_never_reaches_another_provider(fake_openai):  # noqa: F811
    google, deepseek = google_and_deepseek()
    FakeCompletions.behaviour = {"flash": status_error(503)}
    session = FakeSession()
    session.store[AiProvider].extend([google, deepseek])
    agent = Agent(slug="atlas", provider_id=google.id, instructions="Plan.", is_active=True)
    session.store[Agent].append(agent)
    agent.id = uuid4()

    async def run(task):
        await AgentEngine(session).run_agent("atlas", {"files": []}, "cron", task=task)

    for task in sorted(OWN_PROVIDER_TASKS):
        FakeCompletions.asked = []
        with pytest.raises(LLMRouterError):
            asyncio.run(run(task))
        assert FakeCompletions.asked == ["flash"]

    google.is_active = False
    FakeCompletions.asked = []
    with pytest.raises(LLMRouterError, match="nobody else"):
        asyncio.run(
            LLMRouter(session).chat_completion(agent, [], own_provider_only=True)
        )
    assert FakeCompletions.asked == []
