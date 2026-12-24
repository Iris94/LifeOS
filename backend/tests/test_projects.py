"""The projects domain: cards, versions, the repository and night work.

GitHub is a small in-memory server behind httpx, so the real client and its
rules run in every test. The model is a scripted engine that counts calls."""

import asyncio
import base64
import json
import re
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from typing import get_args
from uuid import uuid4

import httpx
import pytest

import app.api.chat as chat_module
from app.core.security import encrypt_api_key
from app.models.agent import Agent
from app.models.agent_inbox import AgentInbox
from app.models.agent_proposal import AgentProposal
from app.models.agent_report import AgentReport
from app.models.ai_provider import AiProvider
from app.models.chat_pending_action import ChatPendingAction
from app.models.goal import Goal
from app.models.integration import Integration
from app.models.job_run import JobRun
from app.models.project import Project, ProjectDocument
from app.models.schemas import IdentityColor
from app.services import jobs
from app.services.chat_routing import names_project
from app.services.finances.dates import LOCAL_TZ
from app.services.integrations import github as github_module
from app.services.integrations.github import GitHub, GitHubError, check_plan_path
from app.services.projects import plans, repository, reviews, work
from app.services.projects.plans import PlanItem, lower_headings, number_items
from app.services.projects.projects import COLOR_ORDER

REPO = "mirza/coffee"


class FakeGitHub:
    """One repository with a linear history."""

    def __init__(self):
        self.files = {"README.md": "# Coffee", "src/app.py": "print('hi')"}
        self.commits = [("sha-1", "Start", [])]
        self.requests: list[tuple[str, str]] = []
        self.broken: int | None = None
        self.owner_type = "User"

    @property
    def head(self):
        return self.commits[-1][0] if self.commits else None

    def commit(self, message, **files):
        sha = f"sha-{len(self.commits) + 1}"
        changed = {path.replace("__", "/"): text for path, text in files.items()}
        self.files.update(changed)
        self.commits.append((sha, message, list(changed)))
        return sha

    def _rows(self, commits):
        return [
            {"sha": sha, "commit": {"message": message, "committer": {"date": "2026-12-23"}}}
            for sha, message, _files in commits
        ]

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        self.requests.append((request.method, path))
        if self.broken:
            return httpx.Response(self.broken, json={"message": "broken"})
        repo = f"/repos/{REPO}"
        if path == "/user/repos":
            return httpx.Response(200, json=[self._repo(), self._repo("Organization")])
        if path == repo:
            return httpx.Response(200, json=self._repo(self.owner_type))
        if path == f"{repo}/commits/heads/main":
            if not self.commits:
                return httpx.Response(409, json={"message": "Git Repository is empty."})
            return httpx.Response(200, text=self.head)
        if path == f"{repo}/commits":
            wanted = request.url.params.get("path")
            rows = [c for c in reversed(self.commits) if not wanted or wanted in c[2]]
            return httpx.Response(200, json=self._rows(rows))
        if match := re.fullmatch(rf"{repo}/compare/(.+)\.\.\.(.+)", path):
            shas = [sha for sha, *_ in self.commits]
            if match[1] not in shas:
                return httpx.Response(404, json={"message": "Not Found"})
            new = self.commits[shas.index(match[1]) + 1 :]
            files = [{"filename": f, "status": "modified"} for c in new for f in c[2]]
            return httpx.Response(200, json={"commits": self._rows(new), "files": files})
        if path.startswith(f"{repo}/git/trees/"):
            tree = [{"path": p, "type": "blob", "size": len(t)} for p, t in self.files.items()]
            return httpx.Response(200, json={"tree": tree})
        name = path.removeprefix(f"{repo}/contents/")
        if request.method == "PUT":
            body = json.loads(request.content)
            if name in self.files and body.get("sha") != self._blob(name):
                return httpx.Response(422, json={"message": '"sha" wasn\'t supplied.'})
            text = base64.b64decode(body["content"]).decode()
            sha = self.commit(body["message"], **{name.replace("/", "__"): text})
            return httpx.Response(201, json={"commit": {"sha": sha}})
        if name in self.files:
            if "raw" in request.headers["accept"]:
                return httpx.Response(200, content=self.files[name].encode())
            content = base64.b64encode(self.files[name].encode()).decode()
            return httpx.Response(200, json={"content": content, "sha": self._blob(name)})
        inside = [p for p in self.files if p.startswith(f"{name}/")]
        if inside:
            return httpx.Response(200, json=[{"name": p.rsplit("/", 1)[1]} for p in inside])
        return httpx.Response(404, json={"message": "Not Found"})

    def _blob(self, name):
        return f"blob-{hash(self.files[name])}"

    @staticmethod
    def _repo(owner="User"):
        return {
            "full_name": REPO,
            "default_branch": "main",
            "private": True,
            "owner": {"type": owner},
            "description": None,
            "language": "Python",
            "pushed_at": "2026-12-20T10:00:00Z",
        }


class ScriptedEngine:
    """Answers by task; a list is used up, an exception is raised."""

    calls: list[tuple[str, dict]] = []
    materials: list[tuple[str, str]] = []
    answers: dict = {}

    def __init__(self, session):
        pass

    async def get_agent(self, slug):
        return SimpleNamespace(id=uuid4(), slug=slug, name=slug.title(), domain="projects")

    async def run_agent(
        self, slug, input_data, triggered_by, task=None, material=None, **kwargs
    ):
        type(self).calls.append((task, {**(material or {}), **input_data}))
        type(self).materials.append((task, json.dumps(material)))
        answer = type(self).answers.get(task, "ok")
        if isinstance(answer, list):
            answer = answer.pop(0) if len(answer) > 1 else answer[0]
        if isinstance(answer, Exception):
            raise answer
        text = answer if isinstance(answer, str) else json.dumps(answer)
        return SimpleNamespace(id=uuid4(), output_data={"result": text}, slug=slug)

    @classmethod
    def tasks(cls):
        return [task for task, _ in cls.calls]


CHECK = {
    "progress_md": "The first screen works.",
    "previous_status": "A-1 is done.",
    "items": [{"id": "A-1", "status": "done", "note": "Works"}],
    "needs_version": True,
    "reason": "The next step is not planned.",
    "files": ["src/app.py", ".env"],
}
OUTLINE = {
    "title": "First architecture",
    "chapters": [
        {"heading": "Data", "brief": "Tables", "files": ["src/app.py"]},
        {"heading": "API", "brief": "Routes"},
    ],
    "files": ["README.md"],
    "research": [],
}
FINAL = {
    "summary": "Start with the data.",
    "items": [{"id": None, "text": "Create tables", "done_when": "Migration runs"}],
    "risks": ["Scope"],
}
QUICK = {
    **FINAL,
    "title": "Login",
    "chapters": [{"heading": "Login", "body": "## Login\nUse a session."}],
}


@pytest.fixture
def github(monkeypatch):
    server = FakeGitHub()
    transport = httpx.MockTransport(server)
    monkeypatch.setattr(
        github_module, "GitHub", lambda token: GitHub(token, transport=transport)
    )
    return server


@pytest.fixture
def engine(monkeypatch):
    ScriptedEngine.calls = []
    ScriptedEngine.materials = []
    ScriptedEngine.answers = {
        "project_check": CHECK,
        "project_outline": OUTLINE,
        "project_chapter": "Chapter text.",
        "project_final": FINAL,
        "project_quick": QUICK,
    }
    for module in (work, reviews, chat_module):
        monkeypatch.setattr(module, "AgentEngine", ScriptedEngine)
    monkeypatch.setattr(work, "RETRY_PAUSE_SECONDS", 0)
    return ScriptedEngine


@pytest.fixture
def ready(fake_session, github, engine):
    """An agent with a provider and a GitHub token."""
    provider = AiProvider(
        name="P", base_url="https://x.invalid", api_key_encrypted="x", default_model="m",
        is_active=True,
    )
    fake_session.add(provider)
    fake_session.add(
        Agent(slug="atlas", name="Atlas", role="worker", domain="projects",
              instructions="Plan.", provider_id=provider.id, is_active=True)
    )
    fake_session.add(
        Integration(kind="github", secret_encrypted=encrypt_api_key("token-123"), config={},
                    status="ok", last_error="")
    )
    return fake_session


def add_project(session, **values) -> Project:
    project = Project(
        **{
            "title": "Coffee tracker", "description": "Counts coffee.", "progress_md": "",
            "progress_previous_md": "", "status": "active", "extra_domains": [],
            "repo_full_name": REPO, "repo_branch": "main", "nightly_enabled": True,
            "work_note": "", "work_failed": False, **values,
        }
    )
    session.add(project)
    return project


def add_version(session, project, **values) -> ProjectDocument:
    document = ProjectDocument(
        **{
            "project_id": project.id, "version": 1, "title": "Start", "mode": "deep",
            "status": "published", "request": "", "outline": {}, "content_md": "## Summary\n\nX",
            "items": [{"id": "A-1", "text": "One", "done_when": "", "status": "open", "note": ""}],
            "path": "docs/lifeos/v001-start.md", "commit_sha": "sha-plan", "attempts": 0,
            "response_md": "",
            **values,
        }
    )
    session.add(document)
    return document


def night(session):
    return asyncio.run(work.run_nightly(session))


def proposals(session, kind="project_document"):
    return [p for p in session.store[AgentProposal] if p.kind == kind]


# --- the page ---------------------------------------------------------------


def test_crud_and_facts_for_other_domains(client, ready, monkeypatch):
    seen = []

    async def intake(project_id):
        seen.append(project_id)

    monkeypatch.setattr(reviews, "intake_background", intake)
    created = client.post(
        "/api/projects",
        json={"title": " Coffee ", "description": "Idea", "budget_bam": "50",
              "target_date": "2027-03-01"},
    )
    assert created.status_code == 201
    project = created.json()
    assert (project["title"], project["status"], project["spent_bam"]) == ("Coffee", "idea", "0")
    assert len(seen) == 1
    assert {row.domain for row in ready.store[AgentInbox]} == {"projects", "finances", "schedule"}

    first = client.patch(f"/api/projects/{project['id']}", json={"progress_md": "Half done"})
    assert first.json()["progress_md"] == "Half done"
    second = client.patch(f"/api/projects/{project['id']}", json={"progress_md": "Done"}).json()
    assert second["progress_previous_md"] == "Half done"

    assert client.patch(f"/api/projects/{project['id']}", json={"title": "  "}).status_code == 422
    assert client.delete(f"/api/projects/{project['id']}").status_code == 204
    assert client.get("/api/projects").json() == []


def test_every_project_gets_its_own_color(client, ready):
    colors = [
        client.post("/api/projects", json={"title": f"P{n}"}).json()["color_key"]
        for n in range(len(COLOR_ORDER))
    ]
    assert sorted(colors) == sorted(COLOR_ORDER)
    assert len(set(COLOR_ORDER)) == len(get_args(IdentityColor))
    chosen = client.post("/api/projects", json={"title": "Mine", "color_key": "pine"}).json()
    assert chosen["color_key"] == "pine"
    assert client.post("/api/projects", json={"title": "X", "color_key": "pink"}).status_code == 422


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("Provjeri stanje Tetris rework i odradi update", "title"),
        ("provjeri stanje na Tetrisu", "word"),
        ("I need a rework of my diet", None),
        ("koliko imam novca", None),
    ],
)
def test_project_is_known_by_its_title(message, expected):
    assert names_project(message, ["Coffee", "Tetris rework"]) == expected


def test_money_is_tied_to_one_project(client, ready):
    project = add_project(ready, budget_bam=100)
    paid = client.post(
        "/api/finances/transactions",
        json={"type": "expense", "title": "Domain", "amount": "30", "at": "2026-12-01T12:00",
              "project_id": str(project.id)},
    )
    assert paid.status_code == 201, paid.text
    assert paid.json()["domain"] == "projects"
    assert client.get("/api/projects").json()[0]["spent_bam"] == "30.00"

    unknown = client.post(
        "/api/finances/transactions",
        json={"type": "expense", "title": "X", "amount": "3", "at": "2026-12-01T12:00",
              "project_id": str(uuid4())},
    )
    assert unknown.status_code == 422


def test_repository_must_be_personal_and_visible(client, ready, github):
    project = add_project(ready, repo_full_name=None, last_seen_sha="old")
    linked = client.patch(f"/api/projects/{project.id}", json={"repo_full_name": REPO})
    assert linked.json()["repo_full_name"] == REPO
    assert project.last_seen_sha is None

    github.owner_type = "Organization"
    refused = client.patch(f"/api/projects/{project.id}", json={"repo_full_name": REPO})
    assert refused.status_code == 409
    assert "personal" in refused.json()["detail"]


def test_finished_project_asks_about_its_goal(client, ready):
    goal = Goal(title="Ship it", text="", status="active", finance_note="", extra_domains=[])
    ready.add(goal)
    project = add_project(ready, goal_id=goal.id)
    client.patch(f"/api/projects/{project.id}", json={"status": "done"})
    (proposal,) = proposals(ready, "goal_complete")
    assert goal.status == "active"
    assert client.post(f"/api/proposals/{proposal.id}/accept").json()["status"] == "applied"
    assert goal.status == "completed"


def test_intake_question_is_answered_into_the_description(client, ready, engine):
    engine.answers["project_intake"] = {"question": "Who is it for?"}
    project = add_project(ready)
    assert asyncio.run(reviews.run_intake(ready, project)) is True
    assert asyncio.run(reviews.run_intake(ready, project)) is False  # one at a time
    (proposal,) = proposals(ready, "project_question")

    empty = client.post(f"/api/proposals/{proposal.id}/accept", json={"answer": {"text": " "}})
    assert (empty.status_code, proposal.status) == (422, "pending")
    done = client.post(
        f"/api/proposals/{proposal.id}/accept", json={"answer": {"text": "Only me"}}
    )
    assert done.json()["status"] == "applied"
    assert project.description == "Counts coffee.\n\nWho is it for?\nOnly me"


# --- a project without a repository -----------------------------------------


def test_idea_gets_a_plan_an_answer_and_the_next_plan(client, ready, engine, github):
    goal = Goal(title="Drink less coffee", text="", status="active", extra_domains=[])
    ready.add(goal)
    project = add_project(ready, repo_full_name=None, status="idea", goal_id=goal.id)
    engine.answers["project_final"] = {**FINAL, "questions": ["Phone or web?"]}
    assert night(ready)["outcome"] == "done"
    assert "project_check" not in engine.tasks()  # there is nothing to look at yet
    outline = next(data for task, data in engine.calls if task == "project_outline")
    assert (outline["stage"], outline["project"]["goal"]["title"]) == ("idea", "Drink less coffee")

    assert client.post(f"/api/proposals/{proposals(ready)[0].id}/accept").status_code == 200
    (first,) = ready.store[ProjectDocument]
    assert (first.version, first.status, first.path) == (1, "published", None)
    shown = client.get(f"/api/projects/documents/{first.id}").json()["content_md"]
    assert "pastes it into Life OS" in shown and "- **Q1** Phone or web?" in shown
    assert "- Q1:" in shown
    assert github.requests == []

    # Accepting is not news, an answer is.
    engine.calls.clear()
    assert night(ready)["outcome"] == "no_data"
    assert engine.calls == []
    saved = client.patch(
        f"/api/projects/documents/{first.id}/response", json={"response_md": "- Q1: phone"}
    )
    assert saved.json()["response_md"] == "- Q1: phone"
    engine.answers["project_check"] = {**CHECK, "needs_version": False}
    assert night(ready)["outcome"] == "done"
    check = engine.calls[0][1]
    assert (check["response_is_new"], check["previous_plan"]["response"]) == (True, "- Q1: phone")
    assert len(proposals(ready)) == 2


def test_change_of_an_idea_is_made_in_its_text(client, ready, engine):
    project = add_project(ready, repo_full_name=None)
    night(ready)
    client.post(f"/api/proposals/{proposals(ready)[0].id}/accept")
    engine.answers["project_quick"] = {
        **QUICK, "revises_current": True, "chapters": [{"heading": "API", "body": "Two routes."}],
    }
    asyncio.run(work.run_quick(ready, project, "Change the API"))
    assert client.post(f"/api/proposals/{proposals(ready)[-1].id}/accept").status_code == 200
    first = next(d for d in ready.store[ProjectDocument] if d.version == 1)
    assert "### API\n\nTwo routes." in first.content_md
    assert [row["id"] for row in first.items] == ["A-1", "A-2"]


def test_answer_counts_after_a_repository_was_linked(client, ready, engine, github):
    """The plan was accepted without a repository; an empty one came later."""
    github.commits, github.files = [], {}
    project = add_project(ready)
    document = add_version(
        ready, project, path=None, commit_sha=None, content_md="# v001\n\n## Response\n")
    assert night(ready)["outcome"] == "no_data"
    client.patch(f"/api/projects/documents/{document.id}/response", json={"response_md": "Done"})
    assert night(ready)["outcome"] == "done"
    assert engine.calls[0][1]["response_is_new"] is True
    (proposal,) = proposals(ready)
    assert client.post(f"/api/proposals/{proposal.id}/accept").status_code == 200
    assert "docs/lifeos/v002-first-architecture.md" in github.files
    assert night(ready)["outcome"] == "no_data"


def test_missing_details_do_not_cost_a_version(ready, engine, github):
    add_project(ready)
    engine.answers["project_final"] = {
        "summary": "S", "context": None, "risks": None, "questions": None, "dropped": None,
        "items": [{"id": None, "text": "One", "why": "w" * 3000, "files": "a.py", "steps": None,
                   "done_when": None, "verify": None}],
    }
    night(ready)
    (document,) = ready.store[ProjectDocument]
    assert document.status == "pending"
    assert (document.items[0]["files"], document.items[0]["steps"]) == (["a.py"], [])


def test_version_accepted_while_the_next_is_written_keeps_its_items(ready, engine, github):
    project = add_project(ready, last_seen_sha="sha-1")
    waiting = add_version(ready, project, status="pending", version=None, path=None)
    github.commit("Work", src__app="x")

    class Accepting(ScriptedEngine):
        async def run_agent(self, slug, input_data, triggered_by, task=None, **kwargs):
            if task == "project_final":
                waiting.status, waiting.version, waiting.path = "published", 1, "docs/lifeos/v001-a.md"
            return await super().run_agent(slug, input_data, triggered_by, task=task, **kwargs)

    with pytest.MonkeyPatch.context() as patched:
        patched.setattr(work, "AgentEngine", Accepting)
        night(ready)
    assert waiting in ready.store[ProjectDocument]
    new = next(d for d in ready.store[ProjectDocument] if d.status == "pending")
    assert [(row["id"], row["text"]) for row in new.items] == [("A-2", "Create tables"), ("A-1", "One")]


def test_response_to_a_file_is_not_kept_twice(client, ready):
    document = add_version(ready, add_project(ready))
    refused = client.patch(
        f"/api/projects/documents/{document.id}/response", json={"response_md": "x"}
    )
    assert refused.status_code == 422


# --- when the night costs nothing -------------------------------------------


@pytest.mark.parametrize(
    ("values", "reason"),
    [
        ({"last_seen_sha": "sha-1"}, "No new commits"),
        ({"status": "paused"}, "The project is paused"),
    ],
)
def test_nights_without_a_reason_call_no_model(ready, engine, values, reason):
    project = add_project(ready, **values)
    add_version(ready, project)
    assert night(ready)["outcome"] == "no_data"
    assert engine.calls == []
    assert project.work_note == reason


def test_night_work_is_off_by_default(ready, engine, github):
    add_project(ready, nightly_enabled=False)
    assert night(ready)["outcome"] == "no_data"
    assert (engine.calls, github.requests) == ([], [])


def test_own_commit_is_not_new_work(ready, engine, github):
    project = add_project(ready, last_seen_sha="sha-1")
    sha = github.commit("Add architecture plan v001")
    add_version(ready, project, commit_sha=sha)
    assert night(ready)["outcome"] == "no_data"
    assert engine.calls == []
    assert project.last_seen_sha == sha


def test_waiting_proposal_stops_new_versions(ready, engine, github):
    project = add_project(ready, last_seen_sha="sha-1")
    waiting = add_version(ready, project, status="pending", version=None)
    assert night(ready)["outcome"] == "no_data"
    assert (engine.calls, project.work_note) == (
        [], "The last proposal still waits for your decision")
    # New work, but the waiting one corrects a file the user asked about.
    github.commit("Work", src__app="x")
    waiting.outline = {"revises": 1}
    assert night(ready)["outcome"] == "no_data"
    assert engine.calls == []


# --- the night itself -------------------------------------------------------


def test_first_night_writes_a_version(ready, engine, github):
    project = add_project(ready)
    assert night(ready)["outcome"] == "done"
    assert engine.tasks() == [
        "project_check", "project_outline", "project_chapter", "project_chapter", "project_final",
    ]
    (document,) = ready.store[ProjectDocument]
    assert (document.status, document.version) == ("pending", None)
    assert "### Data" in document.content_md
    assert "**A-1** Create tables\n  - Done when: Migration runs" in document.content_md
    assert project.progress_md == "The first screen works."
    assert project.last_seen_sha == "sha-1"
    assert project.work_started_at is None
    (proposal,) = proposals(ready)
    assert proposal.payload == {
        "project_id": str(project.id), "document_id": str(document.id),
    }
    # Every chapter sees every file and the chapters before it.
    chapter_calls = [data for task, data in engine.calls if task == "project_chapter"]
    for call in chapter_calls:
        assert [row["path"] for row in call["files"]] == ["src/app.py"]
        assert [row["path"] for row in call["guides"]] == ["README.md"]
    assert [len(call["written"]) for call in chapter_calls] == [0, 1]
    assert chapter_calls[0]["chapter"]["files"] == ["src/app.py"]


def test_calls_of_one_night_start_with_the_same_text(ready, engine, github):
    """What a provider can cache: each call begins as the one before ended."""
    add_project(ready)
    night(ready)
    prompts = [text.rstrip("]}") for _, text in engine.materials]
    assert len(prompts) == 5
    for shorter, longer in zip(prompts, prompts[1:], strict=False):
        assert longer.startswith(shorter)


def test_small_change_updates_progress_without_a_version(ready, engine, github):
    project = add_project(ready, last_seen_sha="sha-1")
    version = add_version(ready, project)
    github.commit("Fix a typo", src__app="x")
    engine.answers["project_check"] = {**CHECK, "needs_version": False}
    night(ready)
    assert engine.tasks() == ["project_check"]
    assert proposals(ready) == []
    assert (version.items[0]["status"], version.items[0]["note"]) == ("done", "Works")


def test_answer_always_gets_the_next_version(ready, engine, github):
    project = add_project(ready, last_seen_sha="sha-1")
    version = add_version(ready, project)
    form = "# v001\n\n## Response\n\n#### A-1\n\n- Status:"
    github.commit("Form", **{version.path.replace("/", "__"): form})
    engine.answers["project_check"] = {**CHECK, "needs_version": False}
    night(ready)
    assert engine.calls[0][1]["response_is_new"] is False
    assert proposals(ready) == []

    github.commit("Answer", **{version.path.replace("/", "__"): f"{form} done"})
    night(ready)
    assert len(proposals(ready)) == 1


def test_failed_outline_does_not_lose_the_commits(ready, engine, github):
    project = add_project(ready, last_seen_sha="sha-1")
    add_version(ready, project)
    github.commit("Work", src__app="x")
    engine.answers["project_outline"] = RuntimeError("model is down")
    night(ready)
    assert project.last_seen_sha == "sha-1"
    engine.answers["project_outline"] = OUTLINE
    night(ready)
    assert (len(proposals(ready)), project.last_seen_sha) == (1, "sha-2")


def test_new_work_replaces_the_waiting_version(client, ready, engine, github):
    add_project(ready)
    night(ready)
    (old_document,), (old,) = ready.store[ProjectDocument], proposals(ready)
    old_document.request = "Offline first"
    engine.calls.clear()
    github.commit("Work", src__app="x")
    night(ready)
    outline = next(data for task, data in engine.calls if task == "project_outline")
    assert outline["request"] == "Offline first"
    assert "### Data" in outline["waiting_proposal"]["content"]
    assert [p.status for p in proposals(ready)] == ["rejected", "pending"]
    (document,) = ready.store[ProjectDocument]
    assert (document.status, document.request) == ("pending", "Offline first")
    # Nobody rejected it, so the agent must not learn that.
    assert decided(ready, "version_rejected") == []
    assert client.post(f"/api/proposals/{old.id}/accept").status_code == 409


def test_night_continues_from_the_first_missing_chapter(ready, engine, github):
    add_project(ready)
    engine.answers["project_chapter"] = ["First.", RuntimeError("model is down")]
    night(ready)
    assert engine.tasks().count("project_chapter") == 1 + work.NIGHT_ATTEMPTS
    assert engine.tasks().count("project_outline") == 1
    (document,) = ready.store[ProjectDocument]
    assert document.status == "draft"
    assert document.outline["chapters"][0]["body"] == "First."
    assert len(ready.store[AgentReport]) == 1

    engine.calls.clear()
    night(ready)  # still down: no second report
    assert len(ready.store[AgentReport]) == 1

    engine.calls.clear()
    engine.answers["project_chapter"] = "Second."
    night(ready)
    assert engine.tasks() == ["project_chapter", "project_final"]
    assert document.status == "pending"
    assert "First." in document.content_md and "Second." in document.content_md


def test_one_failing_project_does_not_stop_the_others(ready, engine, github):
    add_project(ready, title="Gone", repo_full_name="mirza/gone")
    good = add_project(ready)
    good.created_at = good.created_at + timedelta(seconds=5)
    night(ready)
    assert [p.payload["project_id"] for p in proposals(ready)] == [str(good.id)]
    assert "did not find" in ready.store[AgentReport][0].summary


def test_expired_token_marks_the_connection(ready, engine, github):
    add_project(ready)
    github.broken = 401
    night(ready)
    assert engine.calls == []
    assert ready.store[Integration][0].status == "error"
    assert "Settings" in ready.store[AgentReport][0].summary


def test_night_starts_once_and_only_in_its_hours(ready, engine, github):
    add_project(ready)

    def at(hour):
        now = datetime(2026, 12, 23, hour, 5, tzinfo=LOCAL_TZ)
        return asyncio.run(jobs.run_nightly_if_due(ready, now=now))

    assert at(5) is None
    assert at(13) is None
    assert at(6).status == "succeeded"
    assert at(7) is None
    assert [run.job_key for run in ready.store[JobRun]] == ["projects_nightly"]
    definition = jobs.find_definition("projects", "nightly")
    today = datetime(2026, 12, 23).date()
    assert not jobs.is_due(definition, today, last_success_end=None, last_success_at=None)


def test_scheduler_process_runs_both_loops(monkeypatch):
    """Regression: the standalone scheduler once ran only the due-jobs
    loop, so project night work never fired in production (the API
    container has its own scheduler forced off)."""
    import app.scheduler as scheduler

    calls = []

    async def fake_scheduler(interval):
        calls.append(("scheduler", interval))

    async def fake_nightly(interval):
        calls.append(("nightly", interval))

    monkeypatch.setattr(scheduler, "_scheduler_loop", fake_scheduler)
    monkeypatch.setattr(scheduler, "_nightly_loop", fake_nightly)
    asyncio.run(scheduler._run(60))
    assert sorted(calls) == [("nightly", 60), ("scheduler", 60)]


# --- publishing -------------------------------------------------------------


def make_proposal(session, github, **values):
    project = add_project(session)
    document = add_version(
        session, project, status="pending", version=None, path=None, commit_sha=None,
        title="Prijava i čuvanje", base_sha="sha-1", **values,
    )
    proposal = asyncio.run(plans.propose(session, project, document, None, None))
    return project, document, proposal


def test_accept_writes_one_file(client, ready, github):
    _project, document, proposal = make_proposal(ready, github)
    for _ in range(2):
        response = client.post(f"/api/proposals/{proposal.id}/accept")
        assert response.json()["status"] == "applied"
    path = "docs/lifeos/v001-prijava-i-cuvanje.md"
    assert (document.path, document.version, document.commit_sha) == (path, 1, "sha-2")
    assert sum(method == "PUT" for method, _ in github.requests) == 1
    text = github.files[path]
    assert text.startswith("# v001: Prijava i čuvanje")
    assert text.count("\n## Response") == 1
    assert "#### A-1\n\n- Status:" in text
    assert "## How to work with this file" in text and f"`{path}`" in text
    assert not plans.is_filled(text.rpartition("\n## Response")[2])


def decided(session, kind):
    return [row for row in session.store[AgentInbox] if row.kind == kind]


def test_text_leaves_the_database_after_the_decision(client, ready, engine, github):
    project = add_project(ready)
    night(ready)
    (document,), (proposal,) = ready.store[ProjectDocument], proposals(ready)
    text = document.content_md
    assert client.post(f"/api/proposals/{proposal.id}/accept").status_code == 200
    assert (document.content_md, document.outline, document.request) == ("", {}, "")
    assert [row["id"] for row in document.items] == ["A-1"]
    (fact,) = decided(ready, "version_accepted")
    assert (fact.domain, fact.consumed_at) == ("projects", None)
    assert fact.payload["summary"] == "Start with the data."
    assert fact.payload["work_items"] == ["A-1: Create tables"]

    shown = client.get(f"/api/projects/documents/{document.id}").json()
    assert text.strip() in shown["content_md"]
    listed = client.get(f"/api/projects/{project.id}/documents").json()
    assert [(row["version"], row["content_md"]) for row in listed] == [(1, "")]


def test_rejected_version_is_remembered_and_not_proposed_again(client, ready, engine, github):
    project = add_project(ready)
    night(ready)
    (document,), (proposal,) = ready.store[ProjectDocument], proposals(ready)
    client.post(f"/api/proposals/{proposal.id}/reject")
    assert (document.content_md, document.outline, document.items) == ("", {}, [])
    assert len(decided(ready, "version_rejected")) == 1

    engine.calls.clear()
    asyncio.run(work.run_quick(ready, project, "Again"))
    (decision,) = engine.calls[-1][1]["project"]["user_decisions"]
    assert (decision["decision"], decision["title"]) == ("rejected", "First architecture")


def test_accepted_change_edits_the_file_and_keeps_the_response(client, ready, engine, github):
    project = add_project(ready)
    night(ready)
    client.post(f"/api/proposals/{proposals(ready)[0].id}/accept")
    path = "docs/lifeos/v001-first-architecture.md"
    github.commit("Answer", **{path.replace("/", "__"): github.files[path].replace(
        "#### A-1\n\n- Status:", "#### A-1\n\n- Status: done, works")})
    engine.answers["project_quick"] = {
        **QUICK, "revises_current": True,
        "chapters": [{"heading": "API", "body": "Two routes."},
                     {"heading": "Login", "body": "Sessions."}],
    }
    asyncio.run(work.run_quick(ready, project, "Change the API"))
    proposal = proposals(ready)[-1]
    assert "Change v001" in proposal.title
    before = github.files[path]
    github.broken = 500
    assert client.post(f"/api/proposals/{proposal.id}/accept").status_code == 409
    assert ready.store[ProjectDocument][-1].content_md  # nothing is lost
    github.broken = None
    assert client.post(f"/api/proposals/{proposal.id}/accept").status_code == 200

    text = github.files[path]
    assert [p for p in github.files if p.startswith("docs/lifeos/")] == [path]
    assert text != before and "### Data\n\nChapter text." in text
    assert "### API\n\nTwo routes." in text and "### Login\n\nSessions." in text
    assert "- Status: done, works" in text
    assert text.index("#### A-2") < text.index("### Answers to the questions")
    assert text.count("\n## Response") == 1
    listed = client.get(f"/api/projects/{project.id}/documents").json()
    assert [row["version"] for row in listed] == [1]
    assert client.get("/api/projects").json()[0]["latest_version"] == 1


def test_revising_twice_changes_nothing_more():
    text = (
        "# v001\n\n## Architecture\n\n### API\n\n```\n### not a heading\n```\n\n"
        "## Work items\n\n- [x] **A-1** Old\n- [ ] **A-2** Gone\n\n"
        "---\n\n## Response\n\n- A-1: done\n- Extra work: none\n"
    )
    outline = {"chapters": [{"heading": "Jobs", "body": "One."}], "dropped": ["A-2"]}
    once = plans.revise_text(text, outline, [{"id": "A-3", "text": "New"}])
    assert "### not a heading" in once
    assert "- [x] **A-1** Old\n- [ ] **A-3** New" in once and "A-2" not in once
    assert once.endswith("---\n\n## Response\n\n- A-1: done\n- A-3:\n- Extra work: none\n")
    assert plans.revise_text(once, outline, [{"id": "A-3", "text": "New"}]) == once


def test_failed_publish_keeps_the_proposal(client, ready, github):
    _project, document, proposal = make_proposal(ready, github)
    github.broken = 403
    refused = client.post(f"/api/proposals/{proposal.id}/accept")
    assert refused.status_code == 409
    assert "not allowed" in refused.json()["detail"]
    assert (proposal.status, document.status) == ("pending", "pending")
    github.broken = None
    assert client.post(f"/api/proposals/{proposal.id}/accept").status_code == 200


def test_lost_answer_does_not_make_a_second_file(ready, github):
    _project, document, _proposal = make_proposal(ready, github)
    text = document.content_md
    asyncio.run(plans.publish(ready, document.id))
    # Our side never heard back, so its transaction was not saved.
    document.status, document.commit_sha, document.content_md = "pending", None, text
    github.commit("Answer", docs__lifeos__notes="x")
    asyncio.run(plans.publish(ready, document.id))
    assert [p for p in github.files if p.startswith("docs/lifeos/v")] == [document.path]
    assert document.commit_sha == "sha-2"


def test_version_follows_files_already_in_the_repository(ready, github):
    github.files["docs/lifeos/v007-old.md"] = "x"
    _project, document, _proposal = make_proposal(ready, github)
    asyncio.run(plans.publish(ready, document.id))
    assert document.version == 8


def test_empty_repository_gets_its_first_commit(ready, github):
    github.commits, github.files = [], {}
    _project, document, _proposal = make_proposal(ready, github)
    asyncio.run(plans.publish(ready, document.id))
    assert (document.version, document.status) == (1, "published")


def test_dismissed_version_uses_no_number(client, ready, github):
    _project, document, proposal = make_proposal(ready, github)
    client.post(f"/api/proposals/{proposal.id}/reject")
    assert (document.status, document.version) == ("rejected", None)
    assert not any(method == "PUT" for method, _ in github.requests)


@pytest.mark.parametrize(
    "path",
    ["src/app.py", "docs/lifeos/../../x.md", "docs/lifeos/notes.md", "docs/lifeos/v001-a.md/x",
     "docs/lifeos/sub/v001-a.md", "docs/lifeos/v001-a.md\n"],
)
def test_nothing_is_written_outside_the_plan_folder(path):
    with pytest.raises(GitHubError, match="writes only into"):
        check_plan_path(path)


# --- reading ----------------------------------------------------------------


@pytest.mark.parametrize(
    "path",
    [".env", "api/.env.production", "certs/site.pem", "node_modules/a/index.js", "dump.sql",
     "src/appsettings.Production.json", "../x", "config/client_secret.json", "logo.png"],
)
def test_forbidden_files_are_never_read(path):
    assert not repository.is_readable(path)


@pytest.mark.parametrize("path", [".env.example", "src/app.py", "appsettings.json", "README.md"])
def test_ordinary_files_are_readable(path):
    assert repository.is_readable(path)


def test_agent_gets_only_allowed_files(ready, engine, github):
    github.files[".env"] = "KEY=1"
    add_project(ready)
    night(ready)
    assert not any(path.endswith("/.env") for _, path in github.requests)
    chapter = next(data for task, data in engine.calls if task == "project_chapter")
    assert [file["path"] for file in chapter["files"]] == ["src/app.py"]


def long_text(count, size=5_000):
    return "".join(f"## Part {n}\n\n{f'w{n} ' * (size // 4)}\n" for n in range(1, count + 1))


def test_long_text_is_read_whole_when_it_fits(ready, engine, github):
    github.files = {"research.md": long_text(12)}
    add_project(ready)
    engine.answers["project_check"] = {**CHECK, "files": []}
    night(ready)
    check, chapter = engine.calls[0][1], engine.calls[2][1]
    assert check["stage"] == "documents"
    assert check["paths"][2] == "research.md#3 Part 3"
    assert "".join(row["content"] for row in chapter["files"]) == github.files["research.md"]


def test_too_long_text_is_read_by_section_and_changes_come_first(ready, engine, github):
    github.files = {"research.md": long_text(60)}
    project = add_project(ready, last_seen_sha="sha-1")
    add_version(ready, project)
    # The fake keeps one state per file, so the old text is served by hand.
    old, read = github.files["research.md"], GitHub.read_file

    async def read_file(self, repo, path, ref=None):
        return old if ref == "sha-1" else await read(self, repo, path, ref)

    engine.answers["project_check"] = {**CHECK, "files": ["research.md#7 Part 7", "made-up.md"]}
    github.commit("New part", research_md="x")
    github.files["research.md"] = f"{old}## Costs\n\nTwice as much.\n"
    github.commits[-1] = ("sha-2", "New part", ["research.md"])
    with pytest.MonkeyPatch.context() as patched:
        patched.setattr(GitHub, "read_file", read_file)
        night(ready)
    check = engine.calls[0][1]
    assert check["changed_text"] == [
        {"path": "research.md#61 Costs", "text": "## Costs\n\nTwice as much.\n"}]
    outline = engine.calls[1][1]
    assert [row["path"] for row in outline["files"]] == [
        "research.md#61 Costs", "research.md#7 Part 7"]


def test_section_without_headings_is_cut_into_parts():
    text = "x" * (repository.MAX_FILE_CHARS + 5)
    parts = repository.split_text("a.md", text)
    assert list(parts) == ["a.md#1 Beginning", "a.md#2 Beginning"]
    assert "".join(parts.values()) == text


def test_committed_secrets_are_hidden():
    text = 'password = "hunter2hunter2"\nurl=postgres://me:pw123456@db/x\nKEY=ghp_' + "a" * 30
    clean = repository.redact(text)
    assert not any(secret in clean for secret in ("hunter2", "pw123456", "ghp_"))


def test_shared_material_comes_first_and_the_task_last(ready, monkeypatch):
    from app.services import agent_engine
    from app.services.llm_router import LLMReply

    asked = []

    async def answer(self, agent, messages, **kwargs):
        asked.append((messages, kwargs))
        return LLMReply(content="ok", provider="P", model="m", tokens_in=9, tokens_cached=7)

    monkeypatch.setattr(agent_engine.LLMRouter, "chat_completion", answer)
    material = {"files": [{"path": "a.py", "content": "x"}]}
    for task in ("project_chapter", "project_final"):
        run = asyncio.run(
            agent_engine.AgentEngine(ready).run_agent(
                "atlas", {"chapter": task}, "cron", task=task, material=material)
        )
        assert run.output_data["tokens_cached"] == 7
    (first, kwargs), (second, _) = asked
    assert first[0] == second[0]  # the same system text for every task
    beginning = json.dumps(material)
    assert first[1]["content"].startswith(beginning) and second[1]["content"].startswith(beginning)
    assert "You write one chapter" in first[1]["content"]
    assert kwargs["own_provider_only"] is True


# --- items and text ---------------------------------------------------------


def test_items_keep_their_id_and_never_vanish():
    old = [{"id": f"A-{n}", "text": f"T{n}", "status": "open"} for n in (1, 2, 3)]
    documents = [ProjectDocument(items=[*old, {"id": "A-9", "status": "done"}])]
    items = number_items(
        [PlanItem(id="A-1", text="T1 better"), PlanItem(id="A-77", text="Invented"),
         PlanItem(text="New")],
        old, documents, {"A-3"},
    )
    assert [(row["id"], row["text"]) for row in items] == [
        ("A-1", "T1 better"), ("A-10", "Invented"), ("A-11", "New"), ("A-2", "T2"),
    ]


def test_item_with_its_details_is_replaced_whole():
    item = {"id": "A-1", "text": "One", "why": "W", "files": ["a.py"], "steps": ["x", "y"],
            "done_when": "D", "verify": "pytest"}
    body = plans.render_body({"summary": "S"}, [item, {"id": "A-2", "text": "Two"}])
    assert "  - Files: `a.py`\n  - Steps:\n    1. x\n    2. y\n  - Done when: D" in body
    changed = plans.revise_text(body, {}, [{"id": "A-1", "text": "Better"}])
    assert changed.endswith("- [ ] **A-1** Better\n- [ ] **A-2** Two\n")


def test_chapter_cannot_fake_a_response_section():
    text = lower_headings("## Response\n```sh\n# comment\n```\n# Big")
    assert text == "#### Response\n```sh\n# comment\n```\n#### Big"


# --- quick work, chat, modify -----------------------------------------------


def test_quick_work_answers_with_two_calls(ready, engine, github):
    project = add_project(ready)
    asyncio.run(work.run_quick(ready, project, "How do we do login?"))
    assert engine.tasks() == ["project_check", "project_quick"]
    assert (project.work_failed, len(proposals(ready))) == (False, 1)
    assert ready.store[ProjectDocument][0].mode == "quick"


def test_quick_work_failure_is_shown_on_the_project(ready, engine, github):
    project = add_project(ready)
    engine.answers["project_check"] = "not json"
    asyncio.run(work.run_quick(ready, project, "Login"))
    assert project.work_failed and "unusable" in project.work_note
    assert project.work_started_at is None


def test_busy_project_refuses_a_second_order(client, ready):
    project = add_project(ready, work_started_at=datetime.now(timezone.utc))
    response = client.post(f"/api/projects/{project.id}/work", json={"when": "now"})
    assert response.status_code == 409
    tonight = client.post(
        f"/api/projects/{project.id}/work", json={"when": "tonight", "request": "Auth"}
    )
    assert tonight.status_code == 422


def test_modify_rewrites_only_the_named_chapter(client, ready, engine, github):
    add_project(ready)
    night(ready)
    (document,), (proposal,) = ready.store[ProjectDocument], proposals(ready)
    engine.answers["project_modify"] = {
        "reply": "Changed the API.",
        "chapters": [{"index": 1, "heading": "API", "body": "Only two routes."}],
    }
    response = client.post(
        "/api/chat", json={"message": "Less API", "proposal_id": str(proposal.id)}
    )
    assert response.json()["reply"] == "Changed the API."
    bodies = [row["body"] for row in document.outline["chapters"]]
    assert bodies == ["Chapter text.", "Only two routes."]
    assert "Only two routes." in document.content_md
    assert document.items[0]["id"] == "A-1"
    assert proposal.status == "pending"


def ask_atlas(client, engine, **answer):
    engine.answers["project_extract"] = {"reply": "Ok.", "actions": [], **answer}
    return client.post(
        "/api/chat",
        json={"message": "Projekat za kafu", "agent": "neuro", "conversation_id": str(uuid4())},
    )


def test_chat_command_creates_and_a_mention_asks(client, ready, engine):
    ready.add(Agent(slug="neuro", name="Neuro", role="orchestrator", is_active=True))
    action = {"action": "create_project", "fields": {"title": "Coffee", "repo_full_name": "a/b"}}

    ask_atlas(client, engine, requires_confirmation=True, actions=[action])
    assert ready.store[Project] == []
    (pending,) = ready.store[ChatPendingAction]
    assert client.post(f"/api/chat/actions/{pending.id}/confirm").status_code == 200
    (project,) = ready.store[Project]
    assert (project.title, project.repo_full_name) == ("Coffee", None)

    ask_atlas(
        client, engine,
        actions=[{
            "action": "update_project",
            "project_id": str(project.id),
            "fields": {"nightly_enabled": True},
        }],
    )
    assert project.nightly_enabled is True


def test_chat_finds_a_project_by_title_and_checks_it(client, ready, engine, monkeypatch):
    ready.add(Agent(slug="neuro", name="Neuro", role="orchestrator", is_active=True))
    project = add_project(ready, title="Tetris rework")
    ordered = []

    async def order(session, project_id, request):
        ordered.append((project_id, request))
        return project

    monkeypatch.setattr(work, "start_quick", order)
    engine.answers["project_extract"] = {
        "reply": "Ok.",
        "actions": [{"action": "work_now", "project_id": str(project.id), "request": None}],
    }
    client.post(
        "/api/chat",
        json={"message": "Provjeri stanje na Tetrisu", "agent": "neuro",
              "conversation_id": str(uuid4())},
    )
    # Empty: read the new commits, update the progress, plan only if needed.
    assert ordered == [(project.id, "")]


def test_chat_says_why_work_did_not_start(client, ready, engine):
    ready.add(Agent(slug="neuro", name="Neuro", role="orchestrator", is_active=True))
    project = add_project(ready, work_started_at=datetime.now(timezone.utc))
    response = ask_atlas(
        client, engine, actions=[{"action": "work_now", "project_id": str(project.id)}]
    )
    assert "already working" in response.json()["subagent_summary"]


def test_reviews_read_cards_not_code(ready, engine):
    project = add_project(ready, progress_md="Works")
    engine.answers["project_review"] = {
        "section_md": "Fine", "summary": "Fine",
        "progress": [{"project_id": str(project.id), "progress_md": "Plan accepted"}],
    }
    ready.add(AgentInbox(domain="projects", origin_domain="projects", source_id="d1",
                         source_table="project_documents", kind="version_accepted",
                         payload={"title": "Login"}))
    today = datetime(2026, 12, 23).date()
    result = asyncio.run(
        reviews.run_project_review(
            ready, cadence="weekly", period_start=today, period_end=today
        )
    )
    assert result["outcome"] == "done"
    facts = engine.calls[0][1]["facts"]["open_projects"][0]
    assert facts["where_it_stands"] == "Works"
    assert engine.calls[0][1]["inbox_facts"][0]["payload"] == {"title": "Login"}
    assert (project.progress_md, project.progress_previous_md) == ("Plan accepted", "Works")
