"""The agent's work on a project: a look at the repository, then a version.

``check`` is the cheap step: what was done, where the project stands, whether
a new version makes sense. ``quick`` answers one request with one more call.
``deep`` writes at night, chapter by chapter; every finished chapter is saved,
so an interrupted night continues where it stopped.

Every task here except the search sees repository content, so all of them run
only on the agent's own provider (``OWN_PROVIDER_TASKS`` in agent_engine)."""

import asyncio
import json
import logging
from datetime import datetime, timezone
from uuid import UUID

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import Agent
from app.models.agent_proposal import AgentProposal
from app.models.agent_report import AgentReport
from app.models.project import Project, ProjectDocument
from app.services import research
from app.services.agent_engine import AgentEngine, find_domain_agent
from app.services.finances.dates import local_today
from app.services.integrations import github as github_service
from app.services.integrations import store
from app.services.integrations.github import GitHub, GitHubError
from app.services.projects import plans, repository
from app.services.projects.errors import ProjectBusyError, ProjectValidationError
from app.services.projects.plans import PlanItem
from app.services.projects.projects import (
    DOMAIN,
    get_document,
    get_project,
    is_working,
    latest_published,
    list_projects,
    project_documents,
    set_progress,
)
from app.services.reports import create_report

logger = logging.getLogger(__name__)

QUICK_FILES = 3
DEEP_FILES = 15
MAX_CHAPTERS = 12
NIGHT_ATTEMPTS = 3
# A version that keeps failing night after night is given up.
MAX_ATTEMPTS = 9
RETRY_PAUSE_SECONDS = 120.0

ITEM_STATUSES = ("open", "done", "partial", "changed", "skipped")


class ItemStatus(BaseModel):
    id: str
    status: str = "open"
    note: str = ""


class CheckOut(BaseModel):
    progress_md: str = Field(min_length=1, max_length=8000)
    previous_status: str = Field(default="", max_length=8000)
    items: list[ItemStatus] = Field(default_factory=list)
    needs_version: bool = False
    reason: str = Field(default="", max_length=1000)
    files: list[str] = Field(default_factory=list)


class ChapterPlan(BaseModel):
    heading: str = Field(min_length=1, max_length=150)
    brief: str = Field(default="", max_length=2000)
    # Paths this chapter must read; the chapter call gets only these files
    # instead of every file the outline looked at.
    files: list[str] = Field(default_factory=list)


class OutlineOut(BaseModel):
    title: str = Field(min_length=1, max_length=150)
    chapters: list[ChapterPlan] = Field(min_length=1)
    files: list[str] = Field(default_factory=list)
    research: list = Field(default_factory=list)


class Dropped(BaseModel):
    id: str
    reason: str = ""


class FinalOut(BaseModel):
    summary: str = Field(min_length=1, max_length=4000)
    items: list[PlanItem] = Field(default_factory=list)
    dropped: list[Dropped] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)


class QuickChapter(BaseModel):
    heading: str = Field(min_length=1, max_length=150)
    body: str = Field(min_length=1)


class QuickOut(FinalOut):
    # Change the newest version instead of writing the next one.
    revises_current: bool = False
    title: str = Field(min_length=1, max_length=150)
    chapters: list[QuickChapter] = Field(min_length=1)


class ChapterChange(BaseModel):
    index: int | None = None
    heading: str = Field(min_length=1, max_length=150)
    body: str = Field(min_length=1)


class ModifyOut(BaseModel):
    reply: str = Field(min_length=1)
    title: str | None = Field(default=None, max_length=150)
    summary: str | None = Field(default=None, max_length=4000)
    chapters: list[ChapterChange] = Field(default_factory=list)
    removed_chapters: list[int] = Field(default_factory=list)
    items: list[PlanItem] | None = None
    risks: list[str] | None = None


def _one_line(text: str) -> str:
    return " ".join(text.split())


class Work:
    """One run over one project."""

    def __init__(self, session: AsyncSession, project: Project, agent: Agent) -> None:
        self.session = session
        self.project = project
        self.agent = agent
        self.run_id: UUID | None = None
        self.decisions: list[dict] = []

    async def touch(self) -> None:
        self.project.work_started_at = datetime.now(timezone.utc)
        await self.session.commit()

    async def ask(self, task: str, data: dict) -> str:
        await self.touch()
        run = await AgentEngine(self.session).run_agent(
            self.agent.slug,
            data,
            triggered_by="cron",
            task=task,
            json_mode=task != "project_chapter",
            # The run log keeps what was asked, never the code that was read.
            persist_input={
                "task": task,
                "project": self.project.title,
                "files": [file["path"] for file in data.get("files") or []],
            },
        )
        self.run_id = run.id
        text = ((run.output_data or {}).get("result") or "").strip()
        if not text:
            raise ValueError("The model returned an empty answer")
        # The answer goes into the version, and from there into the
        # repository; the run log keeps only who answered.
        run.output_data = {**run.output_data, "result": "", "kept_in": "repository"}
        await self.session.commit()
        return text

    async def ask_json[T: BaseModel](self, task: str, data: dict, shape: type[T]) -> T:
        text = await self.ask(task, data)
        try:
            return shape.model_validate(json.loads(text))
        except (ValueError, ValidationError) as exc:
            raise ValueError(f"The model returned an unusable answer for {task}") from exc

    def about(self) -> dict:
        project = self.project
        return {
            "title": project.title,
            "description": project.description,
            "status": project.status,
            "progress_md": project.progress_md,
            "target_date": str(project.target_date) if project.target_date else None,
            "budget_bam": float(project.budget_bam) if project.budget_bam is not None else None,
            "today": local_today().isoformat(),
            "user_decisions": self.decisions,
        }

    async def open_reader(self, github: GitHub | None, head: str | None) -> repository.Reader | None:
        if github is None or head is None or not self.project.repo_full_name:
            return None
        reader = repository.Reader(github, self.project.repo_full_name, head)
        await reader.load_tree()
        return reader

    async def check(
        self, reader: repository.Reader, documents: list[ProjectDocument], request: str
    ) -> tuple[CheckOut, dict]:
        """Reads the response and the new commits, updates "where it stands"
        and the work items. Returns the answer and what was read."""
        plan = await repository.previous_plan(reader, documents)
        changes = await repository.new_commits(
            reader.github, self.project, documents, reader.ref
        )
        guides = [
            file
            for name in ("README.md", "AGENTS.md")
            if (file := await reader.read(name, 12_000)) is not None
        ]
        latest = latest_published(documents)
        read = {
            "previous_plan": plan,
            "commits": changes["commits"],
            "changed_files": changes["files"],
            "guides": guides,
            "paths": reader.listing(),
        }
        out = await self.ask_json(
            "project_check",
            {
                "project": self.about(),
                "request": request,
                "work_items": list(latest.items or []) if latest else [],
                **read,
            },
            CheckOut,
        )
        if latest is not None:
            said = {row.id: row for row in out.items if row.status in ITEM_STATUSES}
            latest.items = [
                {**row, "status": said[row["id"]].status, "note": said[row["id"]].note[:500]}
                if row["id"] in said
                else row
                for row in latest.items or []
            ]
        set_progress(self.project, repository.redact(out.progress_md))
        self.seen(reader.ref)
        await self.session.commit()
        return out, read

    def seen(self, head: str | None) -> None:
        if head:
            self.project.last_seen_sha = head
        self.project.last_checked_at = datetime.now(timezone.utc)

    async def finish(
        self,
        document: ProjectDocument,
        documents: list[ProjectDocument],
        out: FinalOut,
    ) -> None:
        """Numbers the items, renders the text and puts it on the Overview."""
        others = [doc for doc in documents if doc.id != document.id]
        previous = plans.open_items(latest_published(others))
        document.items = plans.number_items(
            out.items, previous, others, {row.id for row in out.dropped}
        )
        outline = dict(document.outline or {})
        outline["summary"] = out.summary.strip()
        outline["risks"] = [_one_line(risk) for risk in out.risks if risk.strip()][:20]
        if out.dropped:
            outline["dropped"] = [row.id for row in out.dropped]
            known = {row["id"] for row in previous}
            lines = [
                f"- {row.id} was dropped: {_one_line(row.reason) or 'no longer needed'}"
                for row in out.dropped
                if row.id in known
            ]
            outline["previous_status"] = "\n".join(
                part for part in (outline.get("previous_status") or "", *lines) if part
            )
        document.outline = outline
        document.content_md = plans.render_body(outline, document.items)
        await plans.propose(self.session, self.project, document, self.agent.id, self.run_id)

    async def quick(self, request: str, github: GitHub | None) -> str:
        documents = await project_documents(self.session, self.project.id)
        if any(doc.status == "pending" for doc in documents):
            raise ProjectValidationError("Decide on the last proposal on the Overview first")
        self.decisions = await plans.decisions(self.session, self.project)
        head = await self._head(github)
        reader = await self.open_reader(github, head)
        checked: CheckOut | None = None
        read: dict = {}
        files: list[dict] = []
        if reader is not None:
            checked, read = await self.check(reader, documents, request)
            if not request and not checked.needs_version:
                return _one_line(checked.reason) or "Checked. No new version is needed"
            files = await reader.read_many(checked.files, QUICK_FILES)
        out = await self.ask_json(
            "project_quick",
            {
                "project": self.about(),
                "request": request,
                "open_items": plans.open_items(latest_published(documents)),
                "files": files,
                **read,
            },
            QuickOut,
        )
        latest = latest_published(documents)
        revises = latest.version if out.revises_current and reader and latest else None
        title = _one_line(out.title)
        document = ProjectDocument(
            project_id=self.project.id,
            title=f"Change v{revises:03d}: {title}" if revises else title,
            mode="quick",
            status="draft",
            request=request,
            outline={
                "chapters": [
                    {"heading": _one_line(row.heading), "body": row.body}
                    for row in out.chapters[:MAX_CHAPTERS]
                ],
                "previous_status": checked.previous_status if checked else "",
                "revises": revises,
            },
            content_md="",
            items=[],
            base_sha=head,
            attempts=1,
        )
        self.session.add(document)
        await self.session.flush()
        await self.finish(document, documents, out)
        return "A new version waits for you on the Overview"

    async def deep(self, github: GitHub | None, head: str | None) -> str:
        documents = await project_documents(self.session, self.project.id)
        document = next((doc for doc in documents if doc.status == "draft"), None)
        if document is None:
            document = await self._start_deep(github, head, documents)
            if document is None:
                return "Checked. No new version is needed"
        elif document.attempts >= MAX_ATTEMPTS:
            document.status = "rejected"
            await self.session.commit()
            raise ProjectValidationError(
                f"'{document.title}' was given up after {MAX_ATTEMPTS} attempts"
            )
        document.attempts += 1
        await self.session.commit()

        # The files are read again at the same commit: code is not kept in
        # our database, and a continued night must see what the plan saw.
        # Each chapter is then written from its own files only, not from
        # everything the outline looked at; with none assigned it falls
        # back to the first few files read.
        by_path: dict[str, dict] = {}
        reader = await self.open_reader(github, document.base_sha)
        if reader is not None:
            wanted = list(document.outline.get("files") or [])
            wanted += [
                path
                for chapter in document.outline["chapters"]
                for path in (chapter.get("files") or [])
            ]
            read = await reader.read_many(wanted, DEEP_FILES * 2)
            by_path = {row["path"]: row for row in read}
        for index, chapter in enumerate(document.outline["chapters"]):
            if chapter.get("body"):
                continue
            chosen = [
                by_path[path] for path in (chapter.get("files") or [])[:6] if path in by_path
            ]
            if not chosen:
                chosen = list(by_path.values())[:4]
            body = await self.ask(
                "project_chapter",
                {
                    "project": self.about(),
                    "request": document.request,
                    "document_title": document.title,
                    "chapter": {"heading": chapter["heading"], "brief": chapter.get("brief")},
                    "all_chapters": [
                        {"heading": row["heading"], "brief": row.get("brief")}
                        for row in document.outline["chapters"]
                    ],
                    "previous_chapter": (
                        document.outline["chapters"][index - 1].get("body", "")[-6000:]
                        if index
                        else ""
                    ),
                    "open_items": plans.open_items(latest_published(documents)),
                    "files": chosen,
                    "web_results": document.outline.get("web_results") or [],
                },
            )
            outline = json.loads(json.dumps(document.outline))
            outline["chapters"][index]["body"] = body
            document.outline = outline
            await self.session.commit()

        out = await self.ask_json(
            "project_final",
            {
                "project": self.about(),
                "request": document.request,
                "document_title": document.title,
                "chapters": [
                    {"heading": row["heading"], "body": row["body"]}
                    for row in document.outline["chapters"]
                ],
                "open_items": plans.open_items(latest_published(documents)),
            },
            FinalOut,
        )
        text = "\n".join(row["body"] for row in document.outline["chapters"])
        outline = {key: value for key, value in document.outline.items() if key != "web_results"}
        # Only pages that a chapter really cites are listed as sources.
        outline["sources"] = [
            {"title": row["title"], "url": row["url"]}
            for row in document.outline.get("web_results") or []
            if row["url"] in text
        ]
        document.outline = outline
        await self.finish(document, documents, out)
        return "A new version waits for you on the Overview"

    async def _start_deep(
        self, github: GitHub | None, head: str | None, documents: list[ProjectDocument]
    ) -> ProjectDocument | None:
        """The check and the outline. None when no new version is needed."""
        self.decisions = await plans.decisions(self.session, self.project)
        request = ""
        reader = await self.open_reader(github, head)
        checked: CheckOut | None = None
        read: dict = {}
        files: list[dict] = []
        if reader is not None:
            checked, read = await self.check(reader, documents, request)
            if not request and documents and not checked.needs_version:
                return None
            files = await reader.read_many(checked.files, DEEP_FILES)
        out = await self.ask_json(
            "project_outline",
            {
                "project": self.about(),
                "request": request,
                "open_items": plans.open_items(latest_published(documents)),
                "files": files,
                "web_search": await research.is_connected(self.session),
                **read,
            },
            OutlineOut,
        )
        names = [self.project.title, *(self.project.repo_full_name or "").split("/")]
        queries = research.parse_queries(out.research, names)
        # The outline may ask for more files; the first ones stay in front.
        # Each chapter keeps its own file list so its call reads only those.
        allowed = set(reader.paths) if reader is not None else set()
        wanted = (
            [file["path"] for file in files]
            + [
                path.strip()
                for row in out.chapters
                for path in row.files
                if path.strip() in allowed
            ]
            + out.files
        )
        document = ProjectDocument(
            project_id=self.project.id,
            title=_one_line(out.title),
            mode="deep",
            status="draft",
            request=request,
            outline={
                "chapters": [
                    {
                        "heading": _one_line(row.heading),
                        "brief": row.brief,
                        "files": list(
                            dict.fromkeys(
                                path.strip() for path in row.files if path.strip() in allowed
                            )
                        )[:6],
                    }
                    for row in out.chapters[:MAX_CHAPTERS]
                ],
                "files": list(dict.fromkeys(wanted))[: DEEP_FILES * 2],
                "previous_status": checked.previous_status if checked else "",
                "web_results": await research.search(self.session, queries),
            },
            content_md="",
            items=[],
            base_sha=head,
            attempts=0,
        )
        self.session.add(document)
        await self.session.commit()
        return document

    async def _head(self, github: GitHub | None) -> str | None:
        if github is None or not self.project.repo_full_name:
            return None
        return await github.head_sha(self.project.repo_full_name, self.project.repo_branch)


async def _agent(session: AsyncSession) -> Agent:
    agent = await find_domain_agent(session, DOMAIN)
    if agent is None:
        raise ProjectValidationError(
            "There is no active Projects agent with a provider. Add one in Settings"
        )
    return agent


async def _github(session: AsyncSession, project: Project) -> GitHub | None:
    return await github_service.connect(session) if project.repo_full_name else None


async def _close(github: GitHub | None) -> None:
    if github is not None:
        await github.__aexit__()


async def _end(session: AsyncSession, project: Project, note: str, failed: bool) -> None:
    project.work_started_at = None
    project.work_note = note[:1000]
    project.work_failed = failed
    await session.commit()


async def claim(session: AsyncSession, project_id: UUID) -> Project:
    """Marks the project as being worked on, or says why it cannot be."""
    project = await get_project(session, project_id)
    await session.refresh(project)
    if is_working(project):
        raise ProjectBusyError("The agent is already working on this project")
    await _agent(session)
    project.work_started_at = datetime.now(timezone.utc)
    await session.commit()
    return project


async def run_quick(session: AsyncSession, project: Project, request: str) -> None:
    """The work itself, after ``claim``. Never raises: how it ended is on the
    project, where the page shows it."""
    github = None
    try:
        github = await _github(session, project)
        note = await Work(session, project, await _agent(session)).quick(request, github)
        await _end(session, project, note, failed=False)
        if github is not None:
            await store.mark(session, "github")
    except Exception as exc:
        logger.exception("Quick work on project %s failed", project.id)
        await _remember_token_problem(session, exc)
        await _end(session, project, str(exc), failed=True)
    finally:
        await _close(github)


_running: set[asyncio.Task] = set()


async def _quick_background(project_id: UUID, request: str) -> None:
    from app.core.database import async_session_factory

    async with async_session_factory() as session:
        await run_quick(session, await get_project(session, project_id), request)


async def start_quick(session: AsyncSession, project_id: UUID, request: str) -> Project:
    """Claims the project and works on it in the background."""
    documents = await project_documents(session, project_id)
    if any(doc.status == "pending" for doc in documents):
        raise ProjectValidationError("Decide on the last proposal on the Overview first")
    project = await claim(session, project_id)
    task = asyncio.create_task(_quick_background(project_id, request))
    # The event loop keeps only weak references to tasks.
    _running.add(task)
    task.add_done_callback(_running.discard)
    return project


async def is_anyone_working(session: AsyncSession) -> bool:
    return any(is_working(project) for project in await list_projects(session))


async def run_nightly(session: AsyncSession) -> dict:
    """Every project once, one after another. A failure stays with its project
    and is tried again; the finished chapters are kept in between."""
    results: list[dict] = []
    worked = False
    for project in await list_projects(session):
        if is_working(project):
            continue
        result = await _night_project(session, project)
        if result is not None:
            results.append({"project": project.title, **result})
            worked = worked or result["worked"]
    if not worked:
        return {"outcome": "no_data", "projects": results}
    return {"outcome": "done", "projects": results}


async def _night_project(session: AsyncSession, project: Project) -> dict | None:
    if not project.nightly_enabled:
        return None
    error: Exception | None = None
    for attempt in range(NIGHT_ATTEMPTS):
        if attempt:
            await asyncio.sleep(RETRY_PAUSE_SECONDS)
        github = None
        try:
            documents = await project_documents(session, project.id)
            github = await _github(session, project)
            decision = await repository.night_decision(project, documents, github)
            if github is not None:
                await store.mark(session, "github")
            if not decision.work:
                if decision.only_own_commits:
                    project.last_seen_sha = decision.head_sha
                project.last_checked_at = datetime.now(timezone.utc)
                await _end(session, project, decision.reason, failed=False)
                return {"worked": False, "note": decision.reason}
            work = Work(session, project, await _agent(session))
            note = await work.deep(github, decision.head_sha)
            await _end(session, project, note, failed=False)
            return {"worked": True, "note": note, "agent_run_id": str(work.run_id or "")}
        except Exception as exc:
            logger.exception("Night work on project %s failed", project.id)
            error = exc
            await _remember_token_problem(session, exc)
            await _end(session, project, str(exc), failed=True)
            if isinstance(exc, ProjectValidationError) or (
                isinstance(exc, GitHubError) and exc.status in (None, 401, 403, 404)
                and str(exc) != "Could not reach GitHub"
            ):
                break  # Another try in two minutes would end the same.
        finally:
            await _close(github)
    await _report_failure(session, project, str(error))
    return {"worked": True, "failed": True, "note": str(error)}


async def _remember_token_problem(session: AsyncSession, exc: Exception) -> None:
    if isinstance(exc, GitHubError) and exc.is_token_problem:
        await store.mark(session, "github", str(exc))


async def _report_failure(session: AsyncSession, project: Project, error: str) -> None:
    """One report per project until the user has seen it, not one per night."""
    result = await session.execute(select(AgentReport).where(AgentReport.domain == DOMAIN))
    for row in result.scalars().all():
        payload = row.payload or {}
        if (
            row.user_seen_at is None
            and payload.get("kind") == "project_work_failed"
            and payload.get("project_id") == str(project.id)
        ):
            return
    agent = await find_domain_agent(session, DOMAIN)
    await create_report(
        session,
        domain=DOMAIN,
        agent_id=agent.id if agent else None,
        run_id=None,
        title=f"Night work on {project.title} failed",
        summary=error[:1000],
        priority=1,
        payload={"kind": "project_work_failed", "project_id": str(project.id)},
    )


async def modify_document(
    session: AsyncSession, proposal: AgentProposal, agent: Agent, message: str
) -> str:
    """Rewrites only what the user asked to change in a waiting version."""
    payload = proposal.payload or {}
    document = await get_document(session, UUID(str(payload.get("document_id"))))
    project = await get_project(session, document.project_id)
    if document.status != "pending":
        raise ProjectValidationError(f"This version is already {document.status}")
    if is_working(project):
        raise ProjectBusyError("The agent is already working on this project")
    chapters = [dict(row) for row in (document.outline or {}).get("chapters") or []]
    work = Work(session, project, agent)
    try:
        out = await work.ask_json(
            "project_modify",
            {
                "message": message,
                "project": work.about(),
                "document": {
                    "title": document.title,
                    "summary": (document.outline or {}).get("summary"),
                    "chapters": [
                        {"index": index, "heading": row["heading"], "body": row["body"]}
                        for index, row in enumerate(chapters)
                    ],
                    "items": [
                        {key: row.get(key) for key in ("id", "text", "done_when")}
                        for row in document.items or []
                    ],
                    "risks": (document.outline or {}).get("risks") or [],
                },
            },
            ModifyOut,
        )
    finally:
        project.work_started_at = None
        await session.commit()

    added = []
    for change in out.chapters:
        row = {"heading": _one_line(change.heading), "body": change.body}
        if change.index is not None and 0 <= change.index < len(chapters):
            chapters[change.index] = {**chapters[change.index], **row}
        else:
            added.append(row)
    kept = [row for i, row in enumerate(chapters) if i not in set(out.removed_chapters)]
    outline = {**(document.outline or {}), "chapters": (kept + added)[:MAX_CHAPTERS]}
    if out.summary:
        outline["summary"] = out.summary.strip()
    if out.risks is not None:
        outline["risks"] = [_one_line(risk) for risk in out.risks if risk.strip()][:20]
    if out.items is not None:
        documents = await project_documents(session, project.id)
        # Leaving an item out here is the user's wish, so nothing comes back.
        current = list(document.items or [])
        document.items = plans.number_items(
            out.items, current, documents, {row["id"] for row in current}
        )
    if out.title:
        document.title = _one_line(out.title)
    document.outline = outline
    document.content_md = plans.render_body(outline, document.items or [])
    document.updated_at = datetime.now(timezone.utc)
    proposal.title = f"{project.title}: {document.title}"[:300]
    proposal.rationale = str(outline.get("summary") or "")[:2000]
    proposal.updated_at = document.updated_at
    await session.commit()
    return out.reply.strip()
