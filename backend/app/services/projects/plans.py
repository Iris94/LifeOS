"""Architecture versions: how one is put together, numbered and published.

The model writes chapters and names work items; the ids, the version number,
the file layout and the path are decided here. A file is written or changed
through GitHub only after the user accepted it.

The text of a version lives in the repository. Our table holds it only while
it is written and waits for a decision; ``_remember`` then leaves the agent a
fact in its inbox and clears the text, in the same transaction. The exception
is a project without a repository: its accepted versions stay in our table,
with the response next to them, because there is nowhere else to keep them."""

import re
import unicodedata
from datetime import datetime, timezone

from pydantic import BaseModel, Field, field_validator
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
    open_proposals,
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
    why: str = Field(default="", max_length=1000)
    files: list[str] = Field(default_factory=list)
    steps: list[str] = Field(default_factory=list)
    verify: str = Field(default="", max_length=1000)

    # One missing or too long detail must not cost a whole written version.
    @field_validator("text", "done_when", "why", "verify", mode="before")
    @classmethod
    def _short_text(cls, value: object) -> object:
        return "" if value is None else value[:1000] if isinstance(value, str) else value

    @field_validator("files", "steps", mode="before")
    @classmethod
    def _list(cls, value: object) -> object:
        return [] if value is None else [value] if isinstance(value, str) else value


def _one_line(text: str) -> str:
    return " ".join(text.split())


def _lines(rows: list[str], count: int) -> list[str]:
    return [_one_line(row)[:500] for row in rows if row.strip()][:count]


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
                "text": _one_line(item.text),
                "done_when": _one_line(item.done_when),
                "why": _one_line(item.why),
                "files": _lines(item.files, 15),
                "steps": _lines(item.steps, 12),
                "verify": _one_line(item.verify),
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


def _item_block(row: dict) -> str:
    """One work item with everything needed to do it. Its details are
    indented, so ``_item_blocks`` can tell where the next one starts."""
    lines = [f"- [ ] **{row['id']}** {row['text']}"]
    if row.get("why"):
        lines.append(f"  - Why: {row['why']}")
    if row.get("files"):
        lines.append("  - Files: " + ", ".join(f"`{path}`" for path in row["files"]))
    if row.get("steps"):
        lines.append("  - Steps:")
        lines += [f"    {n}. {step}" for n, step in enumerate(row["steps"], 1)]
    if row.get("done_when"):
        lines.append(f"  - Done when: {row['done_when']}")
    if row.get("verify"):
        lines.append(f"  - Verify: {row['verify']}")
    return "\n".join(lines)


def _item_blocks(text: str) -> list[tuple[str | None, str]]:
    """The work items section as (id, text) pairs; other lines have no id."""
    blocks: list[tuple[str | None, str]] = []
    for line in text.strip().splitlines():
        match = re.match(r"[-*] .*?\*\*(A-\d+)\*\*", line)
        if match:
            blocks.append((match.group(1), line))
        elif blocks and blocks[-1][0] and (not line.strip() or line[0].isspace()):
            blocks[-1] = (blocks[-1][0], f"{blocks[-1][1]}\n{line}")
        else:
            blocks.append((None, line))
    return blocks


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
        lines = {row["id"]: _item_block(row) for row in items}
        dropped = set(outline.get("dropped") or [])
        kept = []
        at = find("## Work items")
        for item_id, block in _item_blocks(blocks[at][1] if at is not None else ""):
            if item_id not in dropped:
                kept.append(lines.pop(item_id, block) if item_id else block)
        block = ["## Work items", "\n" + "\n".join([*kept, *lines.values()]) + "\n\n"]
        if at is None:
            blocks.append(block)
        else:
            blocks[at] = block
        if mark:
            new = [
                row for row in items if not re.search(rf"\b{row['id']}\b", response)
            ]
            head, extra, tail = response.partition(ANSWERS_HEADING)
            if extra:
                missing = "".join(f"{_response_block(row)}\n\n" for row in new)
            else:  # A file from before the detailed response.
                head, extra, tail = response.partition("- Extra work:")
                missing = "".join(f"- {row['id']}:\n" for row in new)
            if extra:
                response = f"{head}{missing}{extra}{tail}"
            elif missing:
                response = f"{response.rstrip()}\n{missing}"

    joined = "".join(f"{heading}\n{body}" if heading else body for heading, body in blocks)
    return joined.rstrip() + "\n" + end + mark + response


def render_body(outline: dict, items: list[dict]) -> str:
    """The version as the user reads it, without the title and the response."""
    parts = []
    if outline.get("context"):
        parts.append(f"## Context\n\n{lower_headings(outline['context'])}")
    parts.append(f"## Summary\n\n{lower_headings(outline.get('summary') or '')}")
    if outline.get("previous_status"):
        parts.append(
            f"## Status of the previous version\n\n{lower_headings(outline['previous_status'])}"
        )
    parts.append("## Architecture")
    for chapter in outline.get("chapters") or []:
        body = _without_own_heading(chapter["heading"], chapter.get("body") or "")
        parts.append(f"### {chapter['heading']}\n\n{lower_headings(body)}")
    if items:
        parts.append("## Work items\n\n" + "\n".join(_item_block(row) for row in items))
    if outline.get("questions"):
        parts.append(
            "## Questions for you\n\n"
            + "\n".join(
                f"- **Q{n}** {question}" for n, question in enumerate(outline["questions"], 1)
            )
        )
    if outline.get("risks"):
        parts.append("## Risks\n\n" + "\n".join(f"- {risk}" for risk in outline["risks"]))
    if outline.get("sources"):
        parts.append(
            "## Sources\n\n"
            + "\n".join(f"- [{row['title'] or row['url']}]({row['url']})" for row in outline["sources"])
        )
    return "\n\n".join(parts).strip() + "\n"


def _marker(document: ProjectDocument) -> str:
    return f"<!-- lifeos-plan: {document.id} -->"


ANSWERS_HEADING = "### Answers to the questions"


def _how_to(path: str | None) -> str:
    """What a coding agent has to know when this file is all it gets."""
    if path:
        hand_back = (
            f"When you stop, fill in the whole Response section at the end of `{path}`, "
            "commit it with the work and push. Change nothing else in this file and "
            "create no new version: Life OS reads the Response and writes the next one."
        )
    else:
        hand_back = (
            "When you stop, give back the whole Response section from the end of this "
            "text, filled in, as one markdown block. The user pastes it into Life OS, "
            "which reads it and writes the next version."
        )
    return (
        "## How to work with this file\n\n"
        "You are the developer or the coding agent who carries out this plan. "
        "Everything you need is here and in the project itself.\n\n"
        "1. Read the whole file first, then the project's `AGENTS.md` and `README.md` "
        "if they exist. Their rules win over this plan.\n"
        "2. Do the work items in their order. After each one everything must still "
        "work: do what its Verify line says before you go on.\n"
        "3. The plan was written from a part of the code. Where the code shows a "
        "better way, take it, and write down what you did instead and why.\n"
        "4. A question that blocks one item does not stop the others. Skip that item "
        "and put the question into the Response.\n"
        f"5. {hand_back}\n"
        "6. Write as much as you can into the Response: it is all the next plan knows "
        "about your work. Name files, functions, commands and their results, what you "
        "tried and gave up, what surprised you and every question you have. "
        "Never write passwords, keys or personal data into it."
    )


def _response_block(row: dict) -> str:
    return (
        f"#### {row['id']}\n\n"
        "- Status:\n- What was done:\n- Files changed:\n"
        "- Different from the plan, and why:\n- How it was checked, with the result:\n"
        "- Left to do:"
    )


def _response(document: ProjectDocument) -> str:
    questions = (document.outline or {}).get("questions") or []
    answers = "\n".join(f"- Q{n}:" for n in range(1, len(questions) + 1))
    parts = [
        "---\n\n## Response",
        "<!-- Fill in every line; write \"none\" where there is nothing.\n"
        "     Status is one of: done, partial, changed, skipped. -->",
        "### Overview",
        "- Date:\n- Branch and commits:\n- What works now that did not before:\n"
        "- Tests and build, with the result:",
        "### Work items",
        *(_response_block(row) for row in document.items or []),
        ANSWERS_HEADING,
        answers or "- None were asked.",
        "### Everything else",
        "- Extra work outside the plan:\n- Decisions made on the way, and why:\n"
        "- Problems, risks and debt found:\n- What the plan got wrong:\n"
        "- Questions for the next version:\n- What should come next:",
    ]
    return "\n\n".join(parts) + "\n"


def is_filled(response: str) -> bool:
    """Whether somebody wrote into the response, not just kept its form."""
    text = re.sub(r"<!--.*?-->", "", response, flags=re.DOTALL)
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or line == "- None were asked.":
            continue
        if not re.fullmatch(r"[-*]\s+[^:]+:", line):
            return True
    return False


def render_file(
    project: Project, document: ProjectDocument, version: int, based_on: int | None
) -> str:
    basis = [f"v{based_on:03d}"] if based_on else []
    if document.base_sha:
        basis.append(f"commit {document.base_sha[:7]}")
    head = f"# v{version:03d}: {document.title}\n\nProject: {project.title} | Date: {local_today()}"
    if basis:
        head += f" | Based on: {', '.join(basis)}"
    parts = [
        f"{head}\n{_marker(document)}",
        _how_to(document.path),
        document.content_md.strip(),
        _response(document),
    ]
    return "\n\n".join(parts)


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


async def withdraw(session: AsyncSession, project: Project, document_id) -> None:
    """A waiting version gives way to a newer one. Nobody decided against it,
    so the agent gets no fact about it. Decided in the meantime: it stays.
    The caller commits this together with the new proposal."""
    document = await session.get(ProjectDocument, document_id)
    if document is None:
        return
    await session.refresh(document)
    # A path without a decision: the file is being written to GitHub right now.
    if document.status != "pending" or document.path:
        return
    now = datetime.now(timezone.utc)
    for proposal in await open_proposals(session, project.id, KIND):
        if (proposal.payload or {}).get("document_id") == str(document.id):
            proposal.status = "rejected"
            proposal.decided_at = proposal.updated_at = now
    await session.delete(document)


async def discard(session: AsyncSession, document_id) -> None:
    """The user dismissed a version; it never gets a number."""
    document = await get_document(session, document_id)
    if document.status == "published":
        raise ProjectValidationError("This version is already in the repository")
    project = await get_project(session, document.project_id)
    document.status = "rejected"
    _remember(session, project, document, REJECTED)


def _remember(
    session: AsyncSession,
    project: Project,
    document: ProjectDocument,
    kind: str,
    keep_text: bool = False,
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
    if not keep_text:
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
    revises = (document.outline or {}).get("revises")
    target = await _version(session, project, revises) if revises else None
    if (target is not None and not target.path) or (
        not revises and not project.repo_full_name
    ):
        await _keep_here(session, project, document, target)
        document.status = "published"
        _remember(session, project, document, ACCEPTED, keep_text=target is None)
        return document
    if not project.repo_full_name:
        raise GitHubError("Connect the repository of this version again, then accept")
    async with await github_service.connect(session) as github:
        if revises:
            sha = await _change(session, github, project, document)
        else:
            sha = await _find_or_create(session, github, project, document)
    document.commit_sha = sha
    document.status = "published"
    _remember(session, project, document, ACCEPTED)
    return document


async def _version(
    session: AsyncSession, project: Project, version: int
) -> ProjectDocument | None:
    return next(
        (
            row
            for row in await project_documents(session, project.id)
            if row.version == version and row.status == "published"
        ),
        None,
    )


async def _keep_here(
    session: AsyncSession,
    project: Project,
    document: ProjectDocument,
    target: ProjectDocument | None,
) -> None:
    """Accepts a version, or a change of ``target``, of a project that has no
    repository to write it into."""
    if target is not None:
        target.content_md = revise_text(
            target.content_md, document.outline, document.items or []
        )
        _merge_items(target, document)
        return
    others = await project_documents(session, project.id)
    published = [
        row.version for row in others if row.version and row.status == "published"
    ]
    based_on = max(published, default=None)
    document.version = (based_on or 0) + 1
    document.content_md = render_file(project, document, document.version, based_on)


def _merge_items(target: ProjectDocument, change: ProjectDocument) -> None:
    ids = {row["id"] for row in change.items or []} | set(change.outline.get("dropped") or [])
    target.items = [row for row in target.items or [] if row["id"] not in ids] + list(
        change.items or []
    )


async def _change(
    session: AsyncSession, github: GitHub, project: Project, document: ProjectDocument
) -> str:
    """Changes the file of an earlier version, as it is in the repository now."""
    version = document.outline["revises"]
    target = await _version(session, project, version)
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
    _merge_items(target, document)
    document.path = target.path
    return sha


async def read_published(session: AsyncSession, document: ProjectDocument) -> str:
    """The text of a published version, from where it is kept."""
    if not document.path:
        return document.content_md
    project = await get_project(session, document.project_id)
    if not project.repo_full_name:
        raise GitHubError("This version is in a repository that is no longer connected")
    async with await github_service.connect(session) as github:
        text = await github.read_file(
            project.repo_full_name, document.path, project.repo_branch
        )
    if text is None:
        raise GitHubError("This file is no longer in the repository")
    return text


async def answer(session: AsyncSession, document_id, text: str) -> ProjectDocument:
    """Saves the response to a version that is kept here. In a repository the
    response is written into the file itself."""
    document = await get_document(session, document_id)
    if document.status != "published" or document.path or document.version is None:
        raise ProjectValidationError(
            "The response to this version belongs in its file in the repository"
        )
    document.response_md = text.strip()
    document.updated_at = datetime.now(timezone.utc)
    await session.commit()
    return document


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
