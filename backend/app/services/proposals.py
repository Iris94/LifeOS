"""Agent proposals: structured, validated suggestions a domain agent makes
(create/edit a workout, ask a question) that the user accepts or rejects.
Agents never apply their own proposals — accepting calls the existing
body workout services, so every catalogue/validation rule still applies."""

import hashlib
import json
import logging
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent_proposal import AgentProposal
from app.models.memory_note import MEMORY_NOTE_KINDS, MemoryNote
from app.models.schemas import (
    GoalCreate,
    ScheduleEventCreate,
    TemplateCreate,
    TemplateUpdate,
)
from app.models.workout_template import WorkoutTemplate
from app.services.agent_engine import append_playbook_amendment
from app.services.conversation_import import MEMORY_IMPORT_KIND, ImportedMemoryNoteOut
from app.services.body import workouts as workouts_service
from app.services.finances import questions as finance_questions
from app.services.goals.goals import create_goal as create_goal_service
from app.services.goals.goals import get_goal as get_goal_service
from app.services.goals.goals import set_status as set_goal_status_service
from app.services.goals.errors import GoalValidationError
from app.services.hunt import hunts as hunt_service
from app.services.projects import plans as project_plans
from app.services.projects import projects as projects_service
from app.services.schedule.schedule import create_event as create_event_service

logger = logging.getLogger(__name__)

PLAYBOOK_AMENDMENT_KIND = "playbook_amendment"


class ProposalNotFoundError(Exception):
    pass


class ProposalConflictError(Exception):
    pass


class ProposalStateError(Exception):
    pass


def _validated_goal_extend_payload(payload: dict) -> dict:
    """Shape-check a goal_extend payload (producer and chat revisions
    alike): a goal id plus the proposed new deadline after the old one."""
    from datetime import date as _date

    try:
        goal_id = UUID(str(payload.get("goal_id") or ""))
        new_target = _date.fromisoformat(str(payload.get("new_target_date") or ""))
    except (ValueError, TypeError) as exc:
        raise ProposalStateError("Goal extend needs goal_id and new_target_date") from exc
    old_raw = payload.get("old_target_date")
    if old_raw:
        try:
            if new_target <= _date.fromisoformat(str(old_raw)):
                raise ProposalStateError("New target date must be after the current one")
        except ValueError as exc:
            raise ProposalStateError("Invalid old_target_date") from exc
    return {
        "goal_id": str(goal_id),
        "title": str(payload.get("title") or ""),
        "old_target_date": str(old_raw) if old_raw else None,
        "new_target_date": new_target.isoformat(),
    }


def template_snapshot(template: WorkoutTemplate) -> dict:
    """The proposal-relevant fields of a template, as stored/emitted."""
    return {
        "name": template.name,
        "environment": template.environment,
        "color_key": template.color_key,
        "icon_key": template.icon_key,
        "is_timed": template.is_timed,
        "duration_sec": template.duration_sec,
        "exercises": template.exercises,
    }


def _snapshot_hash(snapshot: dict) -> str:
    encoded = json.dumps(snapshot, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(encoded.encode()).hexdigest()


async def get_proposal(session: AsyncSession, proposal_id: UUID) -> AgentProposal:
    result = await session.execute(
        select(AgentProposal).where(AgentProposal.id == proposal_id)
    )
    proposal = result.scalars().first()
    if proposal is None:
        raise ProposalNotFoundError("Proposal not found")
    return proposal


async def list_proposals(
    session: AsyncSession,
    *,
    status: str | None = None,
    domain: str | None = None,
) -> list[AgentProposal]:
    result = await session.execute(select(AgentProposal))
    rows = list(result.scalars().all())
    if status is not None:
        rows = [row for row in rows if row.status == status]
    if domain is not None:
        rows = [row for row in rows if row.domain == domain]
    rows.sort(key=lambda row: row.created_at or datetime.min.replace(tzinfo=timezone.utc))
    return rows


async def revise_proposal(
    session: AsyncSession,
    proposal_id: UUID,
    *,
    title: str | None,
    rationale: str | None,
    payload: dict,
) -> AgentProposal:
    """Apply a chat-driven revision to a pending proposal in place.

    The payload is re-validated through the same schemas acceptance uses,
    so a revision can never smuggle an invalid template into a later
    accept. Finance questions keep their context payload untouched (the
    user answers them in the form; only wording may change). The base
    snapshot of a workout update is preserved, so the stale check at
    accept time still protects against concurrent edits.
    """
    proposal = await get_proposal(session, proposal_id)
    if proposal.status != "pending":
        raise ProposalStateError(f"Proposal is {proposal.status}, cannot be revised")

    if proposal.kind == "workout_create":
        payload = workouts_service.normalize_template_payload(payload)
        revised = TemplateCreate.model_validate(payload).model_dump(mode="json")
    elif proposal.kind == "workout_update":
        payload = workouts_service.normalize_template_payload(payload)
        revised = TemplateUpdate.model_validate(payload).model_dump(mode="json")
    elif proposal.kind in ("question", projects_service.QUESTION_KIND, hunt_service.QUESTION_KIND):
        question = str(payload.get("question") or "").strip()
        if not question:
            raise ProposalStateError("Revised question is empty")
        revised = {**(proposal.payload or {}), "question": question[:1000]}
    elif proposal.kind == finance_questions.KIND:
        # Wording and a suggested answer may be revised in chat; the
        # question context (topic/amount/title/ids) may not change.
        merged = dict(proposal.payload or {})
        for key in ("question", "suggested_answer"):
            if key in payload:
                merged[key] = str(payload[key])[:2000]
        for key, value in payload.items():
            if key not in ("question", "suggested_answer") and merged.get(key) != value:
                raise ProposalStateError("Finance question context cannot be revised")
        revised = merged
    elif proposal.kind == MEMORY_IMPORT_KIND:
        raw_notes = payload.get("notes")
        if not isinstance(raw_notes, list) or not raw_notes:
            raise ProposalStateError("Revised memory import has no notes")
        notes = [ImportedMemoryNoteOut.model_validate(n) for n in raw_notes[:50]]
        if any(n.kind not in MEMORY_NOTE_KINDS or not n.content.strip() for n in notes):
            raise ProposalStateError("Revised memory import has an invalid note")
        revised = {"notes": [n.model_dump(mode="json") for n in notes]}
    elif proposal.kind == PLAYBOOK_AMENDMENT_KIND:
        amendment = str(payload.get("amendment") or "").strip()
        if not amendment:
            raise ProposalStateError("Revised playbook amendment is empty")
        revised = {"amendment": amendment[:2000]}
    elif proposal.kind == "goal_create":
        revised = GoalCreate.model_validate(payload).model_dump(mode="json")
    elif proposal.kind == "goal_extend":
        revised = _validated_goal_extend_payload(payload)
    elif proposal.kind == "schedule_event_create":
        revised = ScheduleEventCreate.model_validate(payload).model_dump(mode="json")
    elif proposal.kind in (projects_service.GOAL_KIND, project_plans.KIND, hunt_service.OUTREACH_KIND):
        raise ProposalStateError("This proposal cannot be revised here")
    else:  # pragma: no cover - guarded by the CHECK constraint
        raise ProposalStateError(f"Unknown proposal kind '{proposal.kind}'")

    if title:
        proposal.title = title[:300]
    if rationale is not None:
        proposal.rationale = rationale
    proposal.payload = revised
    proposal.updated_at = datetime.now(timezone.utc)
    await session.commit()
    await session.refresh(proposal)
    return proposal


async def accept_proposal(
    session: AsyncSession, proposal_id: UUID, answer: dict | None = None
) -> AgentProposal:
    """Apply a pending proposal through the domain services; ``answer`` is
    what a finance question asks for. Idempotent: accepting an
    already-applied proposal returns it unchanged."""
    proposal = await get_proposal(session, proposal_id)
    if proposal.status == "applied":
        return proposal
    if proposal.status == "rejected":
        raise ProposalStateError("This proposal was rejected")
    if proposal.status != "pending":
        raise ProposalStateError(f"Proposal is {proposal.status}")

    now = datetime.now(timezone.utc)
    if proposal.kind == "question":
        proposal.status = "accepted"
        proposal.decided_at = now
    elif proposal.kind == PLAYBOOK_AMENDMENT_KIND:
        amendment = str((proposal.payload or {}).get("amendment") or "").strip()
        if not amendment:
            raise ProposalStateError("Playbook amendment is empty")
        try:
            amendment_id = await append_playbook_amendment(
                session, proposal.domain, amendment, proposal_id=proposal.id
            )
        except ValueError as exc:
            raise ProposalStateError(str(exc)) from exc
        proposal.status = "applied"
        proposal.applied_resource_id = amendment_id
        proposal.decided_at = now
    elif proposal.kind == hunt_service.QUESTION_KIND:
        try:
            await hunt_service.answer_question(
                session, proposal, str((answer or {}).get("text") or "")
            )
        except ValueError as exc:
            raise ProposalStateError(str(exc)) from exc
        proposal.status = "applied"
        proposal.decided_at = now
    elif proposal.kind == hunt_service.OUTREACH_KIND:
        # Accepting means the user takes the draft from here; nothing is
        # sent by Life OS. The entry it came from stays on the hunt.
        proposal.status = "applied"
        proposal.applied_resource_id = str(
            (proposal.payload or {}).get("entry_id") or (proposal.payload or {}).get("hunt_id") or ""
        )
        proposal.decided_at = now
    elif proposal.kind == "goal_create":
        goal = await create_goal_service(session, GoalCreate.model_validate(proposal.payload))
        proposal.status = "applied"
        proposal.applied_resource_id = str(goal.id)
        proposal.decided_at = now
    elif proposal.kind == "goal_extend":
        payload = _validated_goal_extend_payload(proposal.payload or {})
        goal = await get_goal_service(session, UUID(payload["goal_id"]))
        if goal.status not in ("active", "extended"):
            raise ProposalConflictError("Goal is no longer open; regenerate the proposal")
        from datetime import date as _date

        try:
            goal = await set_goal_status_service(
                session,
                goal.id,
                status="extended",
                target_date=_date.fromisoformat(payload["new_target_date"]),
            )
        except GoalValidationError as exc:
            raise ProposalConflictError(str(exc)) from exc
        proposal.status = "applied"
        proposal.applied_resource_id = str(goal.id)
        proposal.decided_at = now
    elif proposal.kind == "schedule_event_create":
        event = await create_event_service(
            session, ScheduleEventCreate.model_validate(proposal.payload)
        )
        proposal.status = "applied"
        proposal.applied_resource_id = str(event.id)
        proposal.decided_at = now
    elif proposal.kind == finance_questions.KIND:
        await finance_questions.answer(session, proposal, answer)
        proposal.status = "applied"
        proposal.decided_at = now
        await session.flush()
        await finance_questions.close_settled(session)
    elif proposal.kind == project_plans.KIND:
        # The file is written first; if GitHub refuses, this raises and the
        # proposal keeps waiting.
        document = await project_plans.publish(
            session, UUID(str((proposal.payload or {}).get("document_id")))
        )
        proposal.status = "applied"
        proposal.applied_resource_id = str(document.id)
        proposal.decided_at = now
    elif proposal.kind == projects_service.QUESTION_KIND:
        project = await projects_service.answer_question(
            session, proposal, str((answer or {}).get("text") or "")
        )
        proposal.status = "applied"
        proposal.applied_resource_id = str(project.id)
        proposal.decided_at = now
    elif proposal.kind == projects_service.GOAL_KIND:
        goal = await get_goal_service(
            session, UUID(str((proposal.payload or {}).get("goal_id")))
        )
        if goal.status in ("active", "extended"):
            await set_goal_status_service(session, goal.id, status="completed")
        proposal.status = "applied"
        proposal.applied_resource_id = str(goal.id)
        proposal.decided_at = now
    elif proposal.kind == "workout_create":
        payload = TemplateCreate.model_validate(proposal.payload)
        template = await workouts_service.create_template(session, payload)
        proposal.status = "applied"
        proposal.applied_resource_id = str(template.id)
        proposal.decided_at = now
    elif proposal.kind == "workout_update":
        if proposal.base_template_id is None:
            raise ProposalConflictError("Proposal has no base template")
        template = await workouts_service.get_template(session, proposal.base_template_id)
        if proposal.base_snapshot is not None and _snapshot_hash(
            template_snapshot(template)
        ) != _snapshot_hash(proposal.base_snapshot):
            raise ProposalConflictError(
                "The workout changed since this proposal was made; regenerate it"
            )
        payload = TemplateUpdate.model_validate(proposal.payload)
        updated = await workouts_service.update_template(
            session, template.id, payload
        )
        proposal.status = "applied"
        proposal.applied_resource_id = str(updated.id)
        proposal.decided_at = now
    elif proposal.kind == MEMORY_IMPORT_KIND:
        notes_in = [
            ImportedMemoryNoteOut.model_validate(n)
            for n in ((proposal.payload or {}).get("notes") or [])
            if isinstance(n, dict)
        ]
        existing = {
            (row.kind, row.content.strip().lower())
            for row in (await session.execute(select(MemoryNote))).scalars().all()
        }
        added: list[ImportedMemoryNoteOut] = []
        tagged: list[tuple[str, ImportedMemoryNoteOut, int]] = []
        for index, note in enumerate(notes_in):
            if note.kind not in MEMORY_NOTE_KINDS or not note.content.strip():
                continue
            key = (note.kind, note.content.strip().lower())
            if key in existing:
                continue
            existing.add(key)
            session.add(
                MemoryNote(
                    kind=note.kind,
                    content=note.content.strip(),
                    source_run_id=proposal.run_id,
                    confidence=note.confidence,
                    expires_at=note.expires_at,
                )
            )
            added.append(note)
            # Low-confidence tags stay memory-only: a mis-tagged note
            # must not leak into the wrong agent's inbox and synthesis.
            if note.domain and (note.confidence is None or note.confidence >= 60):
                tagged.append((note.domain, note, index))
        await session.commit()
        if tagged:
            from app.services import inbox as inbox_service

            for domain, note, index in tagged:
                await inbox_service.emit(
                    session,
                    domain=domain,
                    origin_domain=domain,
                    source_table="memory_imports",
                    source_id=f"{proposal.id}:{index}",
                    kind="memory_note",
                    payload={
                        "kind": note.kind,
                        "content": note.content,
                        "expires_at": str(note.expires_at) if note.expires_at else None,
                    },
                )
        if added:
            # Fold the accepted notes into Neuro's memory document now;
            # a compression failure never undeletes the saved notes.
            try:
                from app.services import neuro as neuro_service

                await neuro_service.maybe_compress_neuro_memory(
                    session,
                    force=True,
                    extra_material="\n".join(
                        f"- ({n.kind}) {n.content}" for n in added
                    ),
                )
            except Exception:
                logger.exception(
                    "Memory compression after import accept failed; notes remain saved"
                )
        proposal.status = "applied"
        proposal.applied_resource_id = str(len(added))
        proposal.decided_at = now
    else:  # pragma: no cover - guarded by the CHECK constraint
        raise ProposalStateError(f"Unknown proposal kind '{proposal.kind}'")

    proposal.updated_at = now
    await session.commit()
    await session.refresh(proposal)
    return proposal


async def reject_proposal(session: AsyncSession, proposal_id: UUID) -> AgentProposal:
    proposal = await get_proposal(session, proposal_id)
    if proposal.status == "applied":
        raise ProposalStateError("This proposal was already applied")
    if proposal.status == "rejected":
        return proposal
    if proposal.kind == project_plans.KIND:
        await project_plans.discard(
            session, UUID(str((proposal.payload or {}).get("document_id")))
        )
    proposal.status = "rejected"
    proposal.decided_at = datetime.now(timezone.utc)
    proposal.updated_at = proposal.decided_at
    await session.commit()
    await session.refresh(proposal)
    return proposal
