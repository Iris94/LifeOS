"""Hunt domain service: the standing searches and their results.

The page, the chat and the cron tick all go through these functions.
Dates on a hunt never become schedule events and hunting never creates
money facts; the only fan-out is the hunt domain's own inbox.
"""

from datetime import date, datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent_proposal import AgentProposal
from app.models.goal import Goal
from app.models.hunt import Hunt, HuntEntry
from app.models.schemas import HuntCreate, HuntUpdate
from app.services import inbox
from app.services.finances.dates import local_today
from app.services.hunt import schedule
from app.services.hunt.errors import HuntNotFoundError, HuntValidationError

DOMAIN = "hunt"
QUESTION_KIND = "hunt_question"
OUTREACH_KIND = "hunt_outreach"
ENTRY_STATUSES = ("new", "seen", "starred", "dismissed", "archived")

_NEVER_EMPTY = (
    "title", "kind", "status", "schedule_kind", "interval_days",
    "month_day", "max_age_days", "want_contacts",
)
_CLEARABLE_EMPTY: dict[str, object] = {
    "description": "",
    "geography": "",
    "price_currency": "",
    "keywords": [],
    "include_domains": [],
    "exclude_terms": [],
}


def _clean_list(values: list | None, cap: int) -> list[str]:
    out: list[str] = []
    for value in values or []:
        text = str(value).strip()
        if text and text not in out:
            out.append(text[:200])
        if len(out) >= cap:
            break
    return out


def _validate(hunt_like: Hunt | dict) -> None:
    get = (lambda k: getattr(hunt_like, k)) if isinstance(hunt_like, Hunt) else (lambda k: hunt_like.get(k))
    if get("schedule_kind") == "weekly" and get("weekday") is None:
        raise HuntValidationError("Pick a weekday for a weekly hunt")
    low, high = get("price_min"), get("price_max")
    if low is not None and high is not None and low > high:
        raise HuntValidationError("The minimum price is above the maximum")


async def _check_goal(session: AsyncSession, goal_id: UUID | None) -> None:
    if goal_id is not None and await session.get(Goal, goal_id) is None:
        raise HuntValidationError("This goal does not exist")


async def get_hunt(session: AsyncSession, hunt_id: UUID) -> Hunt:
    hunt = await session.get(Hunt, hunt_id)
    if hunt is None:
        raise HuntNotFoundError("Hunt not found")
    return hunt


async def list_hunts(session: AsyncSession) -> list[Hunt]:
    result = await session.execute(select(Hunt).order_by(Hunt.created_at))
    return list(result.scalars().all())


async def _open_proposals(
    session: AsyncSession, hunt_id: UUID, kind: str | None = None
) -> list[AgentProposal]:
    result = await session.execute(
        select(AgentProposal).where(
            AgentProposal.domain == DOMAIN, AgentProposal.status == "pending"
        )
    )
    return [
        row
        for row in result.scalars().all()
        if (row.payload or {}).get("hunt_id") == str(hunt_id)
        and (kind is None or row.kind == kind)
    ]


async def attach_details(session: AsyncSession, hunts: list[Hunt]) -> None:
    """Sets the computed fields of ``HuntOut``."""
    for hunt in hunts:
        entries = await list_entries(session, hunt.id, limit=500)
        hunt.new_count = sum(1 for row in entries if row.status == "new")  # type: ignore[attr-defined]
        waiting = await _open_proposals(session, hunt.id, QUESTION_KIND)
        hunt.waiting_question_id = waiting[0].id if waiting else None  # type: ignore[attr-defined]


async def _emit(session: AsyncSession, hunt: Hunt) -> None:
    await inbox.emit_many(
        session,
        [DOMAIN],
        origin_domain=DOMAIN,
        source_table="hunts",
        source_id=str(hunt.id),
        kind="hunt",
        payload={
            "title": hunt.title,
            "hunt_kind": hunt.kind,
            "status": hunt.status,
            "next_due_at": hunt.next_due_at.isoformat() if hunt.next_due_at else None,
        },
    )


def _next_due(hunt: Hunt, base: date) -> datetime:
    day = schedule.first_due_on_or_after(
        hunt.schedule_kind, hunt.interval_days, hunt.weekday, hunt.month_day, base
    )
    return schedule.as_datetime(day)


async def create_hunt(session: AsyncSession, payload: HuntCreate) -> Hunt:
    await _check_goal(session, payload.goal_id)
    values = payload.model_dump()
    values["keywords"] = _clean_list(values.get("keywords"), 20)
    values["include_domains"] = [
        item.lower() for item in _clean_list(values.get("include_domains"), 10)
    ]
    values["exclude_terms"] = _clean_list(values.get("exclude_terms"), 20)
    if values["schedule_kind"] == "weekly" and values.get("weekday") is None:
        values["weekday"] = 0
    _validate(values)
    hunt = Hunt(
        **values,
        status="active",
        progress_md="",
        last_run_note="",
        last_run_failed=False,
    )
    hunt.next_due_at = _next_due(hunt, local_today())
    session.add(hunt)
    await session.commit()
    await session.refresh(hunt)
    await _emit(session, hunt)
    return hunt


async def update_hunt(
    session: AsyncSession, hunt_id: UUID, payload: HuntUpdate
) -> Hunt:
    hunt = await get_hunt(session, hunt_id)
    changes = payload.model_dump(exclude_unset=True)
    for field in _NEVER_EMPTY:
        if field in changes and changes[field] is None:
            del changes[field]
    for field, empty in _CLEARABLE_EMPTY.items():
        if field in changes and changes[field] is None:
            changes[field] = list(empty) if isinstance(empty, list) else empty
    if "keywords" in changes:
        changes["keywords"] = _clean_list(changes["keywords"], 20)
    if "include_domains" in changes:
        changes["include_domains"] = [
            item.lower() for item in _clean_list(changes["include_domains"], 10)
        ]
    if "exclude_terms" in changes:
        changes["exclude_terms"] = _clean_list(changes["exclude_terms"], 20)
    if "goal_id" in changes:
        await _check_goal(session, changes["goal_id"])
    schedule_changed = any(
        field in changes
        for field in ("schedule_kind", "interval_days", "weekday", "month_day")
    )
    prospective = {**{f: getattr(hunt, f) for f in Hunt.__table__.columns.keys()}, **changes}
    if prospective.get("schedule_kind") == "weekly" and prospective.get("weekday") is None:
        changes["weekday"] = 0
        prospective["weekday"] = 0
    _validate(prospective)
    for field, value in changes.items():
        setattr(hunt, field, value)
    if schedule_changed:
        today = local_today()
        existing_due = (
            hunt.next_due_at.astimezone(schedule.LOCAL_TZ).date() if hunt.next_due_at else None
        )
        if existing_due is None or existing_due > today:
            hunt.next_due_at = _next_due(hunt, today)
    if changes.get("status") == "active" and hunt.next_due_at is None:
        # A finished one-time hunt that is opened again runs once more.
        hunt.next_due_at = _next_due(hunt, local_today())
    hunt.updated_at = datetime.now(timezone.utc)
    await session.commit()
    await session.refresh(hunt)
    await _emit(session, hunt)
    return hunt


async def delete_hunt(session: AsyncSession, hunt_id: UUID) -> None:
    """Removes the hunt and (by cascade) all its entries. Open proposals
    for it are rejected first, as with projects."""
    hunt = await get_hunt(session, hunt_id)
    title, status = hunt.title, hunt.status
    for proposal in await _open_proposals(session, hunt_id):
        proposal.status = "rejected"
        proposal.decided_at = datetime.now(timezone.utc)
    await session.delete(hunt)
    await session.commit()
    await inbox.tombstone(
        session,
        [DOMAIN],
        origin_domain=DOMAIN,
        source_table="hunts",
        source_id=str(hunt_id),
        payload={"title": title, "status": status},
    )


async def get_entry(session: AsyncSession, entry_id: UUID) -> HuntEntry:
    entry = await session.get(HuntEntry, entry_id)
    if entry is None:
        raise HuntNotFoundError("Hunt entry not found")
    return entry


async def list_entries(
    session: AsyncSession,
    hunt_id: UUID,
    *,
    limit: int = 100,
    offset: int = 0,
    status: str | None = None,
) -> list[HuntEntry]:
    result = await session.execute(
        select(HuntEntry)
        .where(HuntEntry.hunt_id == hunt_id)
        .order_by(HuntEntry.last_seen_at.desc(), HuntEntry.first_seen_at.desc())
    )
    rows = list(result.scalars().all())
    if status:
        rows = [row for row in rows if row.status == status]
    return rows[offset : offset + limit]


def clear_text(entry: HuntEntry) -> None:
    entry.snippet = ""
    entry.contact_name = ""
    entry.contact_title = ""
    entry.contact_email = ""
    entry.contact_phone = ""
    entry.contact_url = ""


async def set_entry_status(
    session: AsyncSession, hunt_id: UUID, entry_id: UUID, status: str
) -> HuntEntry:
    if status not in ENTRY_STATUSES:
        raise HuntValidationError(f"Unknown entry status '{status}'")
    entry = await get_entry(session, entry_id)
    if entry.hunt_id != hunt_id:
        raise HuntNotFoundError("Hunt entry not found")
    entry.status = status
    if status in ("dismissed", "archived"):
        clear_text(entry)
    entry.updated_at = datetime.now(timezone.utc)
    await session.commit()
    await session.refresh(entry)
    return entry


async def archive_stale(session: AsyncSession, hunt: Hunt, today: date) -> int:
    """Entries not seen for the retention window lose their text but keep
    their identity (tombstone), so they are never stored twice."""
    days = schedule.retention_days(hunt.schedule_kind, hunt.interval_days)
    cutoff = schedule.as_datetime(date.fromordinal(today.toordinal() - days))
    rows = await list_entries(session, hunt.id, limit=100000)
    archived = 0
    for entry in rows:
        if entry.status in ("dismissed", "archived"):
            continue
        if entry.last_seen_at < cutoff:
            entry.status = "archived"
            clear_text(entry)
            entry.updated_at = datetime.now(timezone.utc)
            archived += 1
    if archived:
        await session.commit()
    return archived


async def ask_question(
    session: AsyncSession, hunt: Hunt, question: str, agent_id=None, run_id=None
) -> bool:
    """One open question per hunt, answered on the Overview/in the hunt."""
    question = question.strip()[:1000]
    if not question or await _open_proposals(session, hunt.id, QUESTION_KIND):
        return False
    session.add(
        AgentProposal(
            domain=DOMAIN,
            agent_id=agent_id,
            run_id=run_id,
            kind=QUESTION_KIND,
            title=f"Question about {hunt.title}"[:300],
            rationale="",
            payload={"hunt_id": str(hunt.id), "question": question},
            status="pending",
        )
    )
    await session.commit()
    return True


async def answer_question(session: AsyncSession, proposal: AgentProposal, text: str) -> Hunt:
    """The answer is the user's own text, so it joins the description."""
    text = text.strip()
    if not text:
        raise HuntValidationError("Write an answer first")
    payload = proposal.payload or {}
    hunt = await get_hunt(session, UUID(str(payload.get("hunt_id"))))
    note = f"{payload.get('question')}\n{text}"
    hunt.description = f"{hunt.description}\n\n{note}".strip()
    hunt.updated_at = datetime.now(timezone.utc)
    return hunt


async def hunt_facts(session: AsyncSession, hunt: Hunt, today: date) -> dict:
    """One hunt in short facts, for chat and reviews."""
    entries = await list_entries(session, hunt.id, limit=500)
    by_status: dict[str, int] = {}
    for entry in entries:
        by_status[entry.status] = by_status.get(entry.status, 0) + 1
    waiting = next((row for row in entries if row.status == "new"), None)
    return {
        "id": str(hunt.id),
        "title": hunt.title,
        "description": (hunt.description or "")[:3000],
        "kind": hunt.kind,
        "status": hunt.status,
        "geography": hunt.geography or None,
        "include_domains": hunt.include_domains or [],
        "exclude_terms": hunt.exclude_terms or [],
        "price_min": float(hunt.price_min) if hunt.price_min is not None else None,
        "price_max": float(hunt.price_max) if hunt.price_max is not None else None,
        "price_currency": hunt.price_currency or None,
        "max_age_days": None if hunt.kind == "client" else hunt.max_age_days,
        "schedule_kind": hunt.schedule_kind,
        "interval_days": hunt.interval_days,
        "weekday": hunt.weekday,
        "month_day": hunt.month_day,
        "next_due_at": hunt.next_due_at.isoformat() if hunt.next_due_at else None,
        "last_run_at": hunt.last_run_at.isoformat() if hunt.last_run_at else None,
        "last_run_note": hunt.last_run_note or None,
        "keywords": hunt.keywords or [],
        "has_repository_hint": "idea.md" in hunt.description.lower() if hunt.description else False,
        "entries_by_status": by_status,
        "newest_new_entry": (
            {"title": waiting.title, "org": waiting.org, "url": waiting.url} if waiting else None
        ),
        "where_it_stands": (hunt.progress_md or "")[:1200],
    }
