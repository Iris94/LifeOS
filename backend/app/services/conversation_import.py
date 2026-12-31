"""Import a conversation the user had with another AI assistant.

The pasted/uploaded text is extracted once by Neuro into structured
items (durable memory notes, goals, workouts, calendar events). Nothing
is written directly: each item becomes a pending proposal the user
accepts, rejects or modifies on the Overview, exactly like proposals
from domain jobs. Accepting a goal/workout/event applies it through the
owning domain service; accepting the memory proposal saves the notes
to Neuro's memory (see services/proposals.py). Raw imported text is
never persisted — only the extracted items in proposal payloads.
"""

import json
import logging
import re
from datetime import date

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.domains import Domain
from app.models.agent import Agent
from app.models.agent_proposal import AgentProposal
from app.models.memory_note import MEMORY_NOTE_KINDS, MemoryNote
from app.models.schemas import GoalCreate, ScheduleEventCreate, TemplateCreate
from app.services.agent_engine import AgentEngine
from app.services.body.exercises import catalogue_for_agent, catalogue_ids
from app.services.body.workouts import (
    list_logs,
    list_templates,
    normalize_template_payload,
)
from app.services.finances.dates import local_today
from app.services.goals.goals import list_goals
from app.services.schedule.schedule import list_events

logger = logging.getLogger(__name__)

MEMORY_IMPORT_KIND = "memory_import"
MAX_ITEMS = 30
_DOMAIN_VALUES = {domain.value for domain in Domain}
# The catalogue (~55k chars) is only sent when the text plausibly
# contains a workout/program to extract.
_TRAINING_RE = re.compile(
    r"trenin|workout|vježb|exercise|mišić|misic|muscle|bench press|squat|deadlift",
    re.IGNORECASE,
)


class ImportedMemoryNoteOut(BaseModel):
    """One durable note extracted from an imported conversation. The
    ``domain`` tag routes it into that agent's inbox on accept; it is
    not stored on the memory_notes row itself."""

    kind: str
    content: str = Field(min_length=1, max_length=1000)
    domain: str | None = None
    expires_at: date | None = None
    confidence: int | None = Field(default=None, ge=0, le=100)


def _parse_date(value: object) -> date | None:
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value.strip())
        except ValueError:
            return None
    return None


def _memory_note(raw: dict) -> ImportedMemoryNoteOut | None:
    kind = str(raw.get("note_kind") or raw.get("kind") or "fact").strip().lower()
    if kind not in MEMORY_NOTE_KINDS:
        return None
    content = str(raw.get("content") or "").strip()
    if not content:
        return None
    domain = raw.get("domain")
    return ImportedMemoryNoteOut(
        kind=kind,
        content=content[:1000],
        domain=domain if isinstance(domain, str) and domain in _DOMAIN_VALUES else None,
        expires_at=_parse_date(raw.get("expires_at")),
        confidence=raw.get("confidence") if isinstance(raw.get("confidence"), int) else None,
    )


async def import_conversation(
    session: AsyncSession, text: str, source: str = ""
) -> dict:
    """Extract proposals from one imported conversation. Returns the
    counts the Settings UI reports back to the user."""
    neuro = (
        await session.execute(select(Agent).where(Agent.slug == "neuro"))
    ).scalars().first()
    if neuro is None:
        raise ValueError("Neuro agent is not seeded")

    label = " ".join((source or "").split())[:100] or "Pasted conversation"
    today = local_today()

    goals = await list_goals(session)
    templates = await list_templates(session)
    events = await list_events(session)
    existing_notes = list(
        (await session.execute(select(MemoryNote))).scalars().all()
    )
    recent_log_rows, _total = await list_logs(session, limit=1)
    default_environment = recent_log_rows[0].environment if recent_log_rows else "gym"

    upcoming_events = [
        {"title": e.title, "event_date": str(e.event_date)}
        for e in events
        if e.event_date >= today
    ][:50]
    input_data: dict = {
        "source": label,
        "current_date": today.isoformat(),
        "domains": sorted(_DOMAIN_VALUES),
        "text": text,
        "existing": {
            "goals": [
                {"title": g.title, "status": g.status} for g in goals
            ],
            "templates": [
                {"id": str(t.id), "name": t.name} for t in templates
            ],
            "upcoming_events": upcoming_events,
            "memory_notes": [
                {"kind": n.kind, "content": n.content}
                for n in existing_notes[-50:]
            ],
        },
    }
    if _TRAINING_RE.search(text):
        input_data["exercise_catalogue"] = catalogue_for_agent()
    slim = {
        "task": "conversation_import",
        "source": label,
        "chars": len(text),
        "exercise_catalogue": len(input_data.get("exercise_catalogue") or []),
    }

    run = await AgentEngine(session).run_agent(
        "neuro",
        input_data,
        triggered_by="user",
        task="conversation_import",
        json_mode=True,
        persist_input=slim,
    )
    try:
        raw = json.loads((run.output_data or {}).get("result") or "")
    except ValueError as exc:
        raise ValueError(f"Agent returned an invalid reply: {exc}") from exc
    raw_items = raw.get("items") if isinstance(raw, dict) else None
    if not isinstance(raw_items, list):
        raise ValueError("Agent returned an invalid reply: no items list")

    goal_titles = {g.title.strip().lower() for g in goals}
    template_names = {t.name.strip().lower() for t in templates}
    event_keys = {
        (e.title.strip().lower(), str(e.event_date)) for e in events
    }
    note_keys = {(n.kind, n.content.strip().lower()) for n in existing_notes}
    valid_exercise_ids = catalogue_ids()

    memory_notes: list[ImportedMemoryNoteOut] = []
    created = 0
    dropped = 0

    def _add_proposal(*, domain: str, kind: str, title: str, rationale: str, payload: dict) -> None:
        nonlocal created
        session.add(
            AgentProposal(
                domain=domain,
                agent_id=neuro.id,
                run_id=run.id,
                kind=kind,
                title=title[:300],
                rationale=rationale[:2000],
                payload=payload,
                status="pending",
            )
        )
        created += 1

    for raw_item in raw_items[:MAX_ITEMS]:
        if not isinstance(raw_item, dict):
            dropped += 1
            continue
        item_kind = str(raw_item.get("item_kind") or "").strip().lower()
        try:
            if item_kind == "memory":
                note = _memory_note(raw_item)
                if note is None:
                    dropped += 1
                    continue
                key = (note.kind, note.content.strip().lower())
                if key in note_keys:
                    dropped += 1
                    continue
                note_keys.add(key)
                memory_notes.append(note)
            elif item_kind == "goal":
                goal = GoalCreate.model_validate(raw_item.get("goal") or {})
                if goal.title.strip().lower() in goal_titles:
                    dropped += 1
                    continue
                goal_titles.add(goal.title.strip().lower())
                _add_proposal(
                    domain="goals",
                    kind="goal_create",
                    title=goal.title,
                    rationale=f"Extracted from the imported conversation '{label}'.",
                    payload=goal.model_dump(mode="json"),
                )
            elif item_kind == "workout":
                template = TemplateCreate.model_validate(
                    normalize_template_payload(
                        raw_item.get("template") or {},
                        default_environment=default_environment,
                    )
                )
                if template.name.strip().lower() in template_names or not all(
                    ex.exercise_id in valid_exercise_ids for ex in template.exercises
                ):
                    dropped += 1
                    continue
                template_names.add(template.name.strip().lower())
                _add_proposal(
                    domain="body",
                    kind="workout_create",
                    title=template.name,
                    rationale=f"A workout settled on in the imported conversation '{label}'.",
                    payload=template.model_dump(mode="json"),
                )
            elif item_kind == "schedule":
                event = ScheduleEventCreate.model_validate(raw_item.get("event") or {})
                key = (event.title.strip().lower(), str(event.event_date))
                if key in event_keys:
                    dropped += 1
                    continue
                event_keys.add(key)
                _add_proposal(
                    domain="schedule",
                    kind="schedule_event_create",
                    title=event.title,
                    rationale=f"Extracted from the imported conversation '{label}'.",
                    payload=event.model_dump(mode="json"),
                )
            else:
                dropped += 1
        except (ValidationError, ValueError) as exc:
            logger.warning("Imported %s item dropped: %s", item_kind or "?", exc)
            dropped += 1

    dropped += max(0, len(raw_items) - MAX_ITEMS)

    if memory_notes:
        _add_proposal(
            domain="neuro",
            kind=MEMORY_IMPORT_KIND,
            title=f"Imported memory: {label}",
            rationale=(
                f"{len(memory_notes)} durable notes extracted from the imported "
                f"conversation '{label}'. Accepting saves them to Neuro's "
                "memory and routes domain-tagged notes to that agent's inbox."
            ),
            payload={
                "notes": [n.model_dump(mode="json") for n in memory_notes]
            },
        )

    if created:
        await session.commit()
    logger.info(
        "Conversation import '%s': %d items, %d proposals, %d dropped",
        label,
        len(raw_items),
        created,
        dropped,
    )
    return {
        "items": len(raw_items),
        "proposals_created": created,
        "memory_notes": len(memory_notes),
        "dropped": dropped,
    }
