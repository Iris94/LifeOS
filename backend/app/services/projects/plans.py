"""Architecture versions: how one is put together, numbered and published.

The model writes chapters and names work items; the ids, the version number,
the file layout and the path are decided here. A file is written or changed
through GitHub only after the user accepted it.

The text of a version lives in the repository. Our table holds it only while
it is written and waits for a decision; ``_remember`` then leaves the agent a
fact in its inbox and clears the text, in the same transaction."""

import re
import unicodedata
from datetime import datetime, timezone

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent_inbox import AgentInbox
from app.models.agent_proposal import AgentProposal
from app.models.project import Project, ProjectDocument
from app.services.finances.dates import local_today
from app.services.integrations import github as github_service
from app.services.integrations.github import PLAN_FOLDER, GitHub, GitHubError
from app.services.projects.errors import ProjectValidationError
from app.services.projects.projects import (
    DOMAIN,
    get_document,
    get_project,
    project_documents,
)

KIND = "project_document"
ACCEPTED = "version_accepted"
REJECTED = "version_rejected"
CLOSED_ITEMS = ("done", "skipped")
_ITEM_ID = re.compile(r"^A-(\d+)$")
_VERSION_NAME = re.compile(r"^v(\d{3,})-")


class PlanItem(BaseModel):
    # The id of an unfinished item that is carried over; null for a new one.
    id: str | None = None
    text: str = Field(min_length=1, max_length=1000)
    done_when: str = Field(default="", max_length=1000)


def open_items(document: ProjectDocument | None) -> list[dict]:
    if document is None:
        return []
    return [row for row in document.items or [] if row.get("status") not in CLOSED_ITEMS]


def number_items(
    items: list[PlanItem],
    previous: list[dict],
    documents: list[ProjectDocument],
    dropped: set[str] | None = None,
) -> list[dict]:
    """Gives every item its lasting id. An unfinished item the model forgot
    comes back, because work may only disappear on purpose (``dropped``)."""
    used = [
        int(match.group(1))
        for document in documents
        for row in document.items or []
        if (match := _ITEM_ID.match(str(row.get("id"))))
    ]
    counter = max(used, default=0)
    known = {row["id"]: row for row in previous}
    taken: set[str] = set()
    result: list[dict] = []
    for item in items:
        item_id = item.id if item.id in known and item.id not in taken else None
        if item_id is None:
            counter += 1
            item_id = f"A-{counter}"
        taken.add(item_id)
        result.append(
            {
                "id": item_id,
                "text": item.text.strip(),
                "done_when": item.done_when.strip(),
                "status": "open",
                "note": "",
            }
        )
    for item_id, row in known.items():
        if item_id not in taken and item_id not in (dropped or set()):
            result.append({**row, "status": "open"})
    return result


def lower_headings(text: str) -> str:
    """Headings inside a chapter go below the chapter's own, so the file keeps
    exactly one ``## Response``. Lines in code blocks stay as they are."""
    lines = []
    fence = ""
    for line in text.strip().splitlines():
        marker = re.match(r"\s*(`{3,}|~{3,})", line)
        if marker and not fence:
            fence = marker.group(1)
        elif marker and marker.group(1).startswith(fence):
            fence = ""
        elif not fence:
            line = re.sub(r"^#{1,3}(?=\s)", "####", line)
        lines.append(line)
    if fence:
        lines.append(fence)
    return "\n".join(lines)


def _without_own_heading(heading: str, body: str) -> str:
    first, _, rest = body.strip().partition("\n")
    if first.startswith("#") and first.lstrip("# ").strip().lower() == heading.strip().lower():
        return rest
    return body


def _item_line(row: dict) -> str:
    done = f" Done when: {row['done_when']}" if row.get("done_when") else ""
    return f"- [ ] **{row['id']}** {row['text']}{done}"


def _blocks(text: str) -> list[list[str]]:
    """[heading line, body] for every ``#`` to ``###`` heading. Lines in code
    blocks are never headings; what stands before the first one has none."""
    blocks = [["", ""]]
    fence = ""
    for line in text.splitlines():
        marker = re.match(r"\s*(`{3,}|~{3,})", line)
        if marker and not fence:
            fence = marker.group(1)
        elif marker and marker.group(1).startswith(fence):
            fence = ""
        elif not fence and re.match(r"#{1,3}\s", line):
            blocks.append([line.strip(), ""])
            continue
        blocks[-1][1] += line + "\n"
    return blocks


def revise_text(text: str, outline: dict, items: list[dict]) -> str:
    """A published plan with the named chapters and the work items replaced.
    Everything else stays letter for letter, the response above all. Doing it
    twice changes nothing more."""
    plan, mark, response = text.rpartition("\n## Response")
    if not mark:
        plan, response = text, ""
    ruler = re.search(r"\n-{3,}\s*$", plan)
    end = plan[ruler.start():] if ruler else ""
    blocks = _blocks(plan[: ruler.start()] if ruler else plan)

    def find(heading: str) -> int | None:
        wanted = heading.lower()
        return next((i for i, row in enumerate(blocks) if row[0].lower() == wanted), None)

    for chapter in outline.get("chapters") or []:
        heading = f"### {chapter['heading']}"
        body = _without_own_heading(chapter["heading"], chapter.get("body") or "")
        block = [heading, f"\n{lower_headings(body)}\n\n"]
        at = find(heading)
        if at is not None:
            blocks[at] = [blocks[at][0], block[1]]
            continue
        chapters = [i for i, row in enumerate(blocks) if row[0].startswith("### ")]
        last = chapters[-1] if chapters else find("## Architecture")
        blocks.insert(len(blocks) if last is None else last + 1, block)

    if items:
        lines = {row["id"]: _item_line(row) for row in items}
        dropped = set(outline.get("dropped") or [])
        kept = []
        at = find("## Work items")
        for line in blocks[at][1].strip().splitlines() if at is not None else []:
            match = re.search(r"\*\*(A-\d+)\*\*", line)
            if match and match.group(1) in dropped:
                continue
            kept.append(lines.pop(match.group(1), line) if match else line)
        block = ["## Work items", "\n" + "\n".join([*kept, *lines.values()]) + "\n\n"]
        if at is None:
            blocks.append(block)
        else:
            blocks[at] = block
        if mark:
            missing = "".join(
                f"- {row['id']}:\n"
                for row in items
                if not re.search(rf"\b{row['id']}\b", response)
            )
            head, extra, tail = response.partition("- Extra work:")
            if extra:
                response = f"{head}{missing}{extra}{tail}"
            elif missing:
                response = f"{response.rstrip()}\n{missing}"

    joined = "".join(f"{heading}\n{body}" if heading else body for heading, body in blocks)
    return joined.rstrip() + "\n" + end + mark + response


def render_body(outline: dict, items: list[dict]) -> str:
    """The version as the user reads it, without the title and the response."""
    parts = [f"## Summary\n\n{lower_headings(outline.get('summary') or '')}"]
    if outline.get("previous_status"):
        parts.append(
            f"## Status of the previous version\n\n{lower_headings(outline['previous_status'])}"
        )
    parts.append("## Architecture")
    for chapter in outline.get("chapters") or []:
        body = _without_own_heading(chapter["heading"], chapter.get("body") or "")
        parts.append(f"### {chapter['heading']}\n\n{lower_headings(body)}")
    if items:
        parts.append("## Work items\n\n" + "\n".join(_item_line(row) for row in items))
    if outline.get("risks"):
        parts.append(
            "## Risks and open questions\n\n"
            + "\n".join(f"- {risk}" for risk in outline["risks"])
        )
    if outline.get("sources"):
        parts.append(
            "## Sources\n\n"
            + "\n".join(f"- [{row['title'] or row['url']}]({row['url']})" for row in outline["sources"])
        )
    return "\n\n".join(parts).strip() + "\n"


def _marker(document: ProjectDocument) -> str:
    return f"<!-- lifeos-plan: {document.id} -->"


def render_file(
    project: Project, document: ProjectDocument, version: int, based_on: int | None
) -> str:
    basis = [f"v{based_on:03d}"] if based_on else []
    if document.base_sha:
        basis.append(f"commit {document.base_sha[:7]}")
    head = f"# v{version:03d}: {document.title}\n\nProject: {project.title} | Date: {local_today()}"
    if basis:
        head += f" | Based on: {', '.join(basis)}"
    rows = "\n".join(f"- {row['id']}:" for row in document.items or [])
    response = (
        "---\n\n## Response\n\n"
        "<!-- Filled in by the developer or their coding agent. For every work item:\n"
        "     done, partial, changed or skipped, with a short note. -->\n\n"
        f"{rows}\n- Extra work:\n- Questions for the next version:\n"
    )
    return f"{head}\n{_marker(document)}\n\n{document.content_md.strip()}\n\n{response}"


def slugify(title: str) -> str:
    mapped = title.replace("đ", "d").replace("Đ", "D")
    ascii_only = unicodedata.normalize("NFKD", mapped).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_only.lower())[:50].strip("-")
    return slug or "architecture"


async def propose(
    session: AsyncSession, project: Project, document: ProjectDocument, agent_id, run_id
) -> AgentProposal:
    """Puts a finished version on the Overview. The proposal carries ids and
    the summary only; the text itself stays in the document."""
    # A just-created document has no id until it is flushed; the payload
    # must carry the real one, never "None" (the quick path).
    session.add(document)
    await session.flush()
    document.status = "pending"
    document.updated_at = datetime.now(timezone.utc)
    proposal = AgentProposal(
        domain=DOMAIN,
        agent_id=agent_id,
        run_id=run_id,
        kind=KIND,
        title=f"{project.title}: {document.title}"[:300],
        rationale=str((document.outline or {}).get("summary") or "")[:2000],
        payload={"project_id": str(project.id), "document_id": str(document.id)},
        status="pending",
    )
    session.add(proposal)
    await session.commit()
    return proposal


async def discard(session: AsyncSession, document_id) -> None:
    """The user dismissed a version; it never gets a number."""
    document = await get_document(session, document_id)
    if document.status == "published":
        raise ProjectValidationError("This version is already in the repository")
    project = await get_project(session, document.project_id)
    document.status = "rejected"
    _remember(session, project, document, REJECTED)


def _remember(
    session: AsyncSession, project: Project, document: ProjectDocument, kind: str
) -> None:
    """After a decision: tells the agent what was decided, then drops the
    text. The caller commits everything at once together with the decision,
    so the text can never be gone while the fact is missing."""
    now = datetime.now(timezone.utc)
    session.add(
        AgentInbox(
            domain=DOMAIN,
            origin_domain=DOMAIN,
            source_table="project_documents",
            source_id=str(document.id),
            kind=kind,
            payload={
                "project_id": str(project.id),
                "project": project.title,
                "title": document.title,
                "version": document.version or (document.outline or {}).get("revises"),
                "path": document.path,
                "summary": str((document.outline or {}).get("summary") or "")[:800],
                "work_items": [
                    f"{row['id']}: {row['text'][:160]}" for row in (document.items or [])[:20]
                ],
            },
        )
    )
    document.outline = {}
    document.content_md = ""
    document.request = ""
    if kind == REJECTED:
        document.items = []
    document.updated_at = now
    project.updated_at = now


async def publish(session: AsyncSession, document_id) -> ProjectDocument:
    """Writes the version into the repository. Safe to repeat: the planned
    path is saved first and the file carries the document's id, so a second
    call after a lost answer finds the file instead of adding another. Only
    when GitHub has confirmed is the text dropped here."""
    document = await get_document(session, document_id)
    if document.status == "published":
        return document
    project = await get_project(session, document.project_id)
    if not project.repo_full_name:
        raise GitHubError("Connect a repository to this project first, then accept again")
    async with await github_service.connect(session) as github:
        if (document.outline or {}).get("revises"):
            sha = await _change(session, github, project, document)
        else:
            sha = await _find_or_create(session, github, project, document)
    document.commit_sha = sha
    document.status = "published"
    _remember(session, project, document, ACCEPTED)
    return document


async def _change(
    session: AsyncSession, github: GitHub, project: Project, document: ProjectDocument
) -> str:
    """Changes the file of an earlier version, as it is in the repository now."""
    version = document.outline["revises"]
    others = await project_documents(session, project.id)
    target = next((d for d in others if d.version == version and d.status == "published"), None)
    found = (
        await github.read_plan(project.repo_full_name, target.path, project.repo_branch)
        if target is not None and target.path
        else None
    )
    if found is None:
        raise GitHubError(f"The file of v{version:03d} is no longer in the repository")
    text, file_sha = found
    changed = revise_text(text, document.outline, document.items or [])
    if changed == text:  # Already there: the answer to an earlier try was lost.
        commits = await github.commits(
            project.repo_full_name, project.repo_branch, path=target.path, limit=1
        )
        sha = commits[0]["sha"]
    else:
        sha = await github.update_plan(
            project.repo_full_name, target.path, changed, document.title,
            project.repo_branch, file_sha,
        )
    ids = {row["id"] for row in document.items or []} | set(document.outline.get("dropped") or [])
    target.items = [row for row in target.items or [] if row["id"] not in ids] + list(
        document.items or []
    )
    document.path = target.path
    return sha


async def read_published(session: AsyncSession, document: ProjectDocument) -> str:
    """The text of a published version, from the repository."""
    project = await get_project(session, document.project_id)
    if not project.repo_full_name or not document.path:
        raise GitHubError("This version is in a repository that is no longer connected")
    async with await github_service.connect(session) as github:
        text = await github.read_file(
            project.repo_full_name, document.path, project.repo_branch
        )
    if text is None:
        raise GitHubError("This file is no longer in the repository")
    return text


async def decisions(session: AsyncSession, project: Project) -> list[dict]:
    """What the user accepted or rejected lately, newest first. Also facts a
    review has already read, or the agent would propose the same again."""
    result = await session.execute(
        select(AgentInbox)
        .where(AgentInbox.domain == DOMAIN, AgentInbox.source_table == "project_documents")
        .order_by(AgentInbox.created_at.desc())
        .limit(50)
    )
    return [
        {
            "decision": "accepted" if row.kind == ACCEPTED else "rejected",
            "title": row.payload.get("title"),
            "summary": row.payload.get("summary"),
        }
        for row in result.scalars().all()
        if row.payload.get("project_id") == str(project.id)
    ][:5]


async def _find_or_create(
    session: AsyncSession, github: GitHub, project: Project, document: ProjectDocument
) -> str:
    repo = project.repo_full_name
    head = await github.head_sha(repo, project.repo_branch)
    # An empty repository has no branch yet; the first commit creates it.
    branch = project.repo_branch if head else None
    if document.path and head:
        existing = await github.read_file(repo, document.path, project.repo_branch)
        if existing and _marker(document) in existing:
            commits = await github.commits(repo, project.repo_branch, path=document.path, limit=100)
            # The oldest commit of the path is the one that added it.
            return commits[-1]["sha"] if commits else head

    others = [d for d in await project_documents(session, project.id) if d.id != document.id]
    published = [d.version for d in others if d.version and d.status == "published"]
    in_repo = [
        int(match.group(1))
        for name in (await github.plan_files(repo, branch) if head else [])
        if (match := _VERSION_NAME.match(name))
    ]
    version = max([*published, *in_repo], default=0) + 1
    document.version = version
    document.path = f"{PLAN_FOLDER}/v{version:03d}-{slugify(document.title)}.md"
    await session.commit()
    return await github.create_plan(
        repo,
        document.path,
        render_file(project, document, version, max(published, default=None)),
        f"Add architecture plan v{version:03d}: {document.title}",
        branch,
    )
