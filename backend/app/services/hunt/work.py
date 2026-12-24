"""The hunt tick: scheduled searches, stored once, enriched by the agent.

One daily job (``hunt_scan``) walks the active hunts in order. Python
decides whether a hunt is due, builds the base queries from its
parameters, enforces the search quota through research.py, dedupes and
stores results. The agent may refine queries (at most two), then reads
only the new results to fill in organisation/contact/price fields,
update the hunt's progress note and propose outreach drafts. There is
no immediate search anywhere: if it is not due, it does not run.
"""

import json
import logging
import re
from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent_proposal import AgentProposal
from app.models.hunt import Hunt, HuntEntry
from app.services.agent_engine import AgentEngine, find_domain_agent
from app.services.hunt import queries, schedule
from app.services.hunt.hunts import (
    DOMAIN,
    OUTREACH_KIND,
    archive_stale,
    clear_text,
    hunt_facts,
    list_entries,
    list_hunts,
)
from app.services import research
from app.services.reports import create_report
from app.services.finances.dates import local_today

logger = logging.getLogger(__name__)

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class HuntPlanOut(BaseModel):
    queries: list = Field(default_factory=list)


class EnrichEntry(BaseModel):
    entry_id: str
    # False for a page that is not what the hunt looks for.
    match: bool = True
    kind: str = ""
    org: str = ""
    price_amount: Decimal | None = None
    price_currency: str = ""
    contact_name: str = ""
    contact_title: str = ""
    contact_email: str = ""
    contact_phone: str = ""
    contact_url: str = ""


class EnrichProposal(BaseModel):
    title: str = ""
    rationale: str = ""
    entry_id: str = ""
    recipient_name: str = ""
    recipient_email: str = ""
    subject: str = ""
    draft: str = ""


class HuntEnrichOut(BaseModel):
    entries: list[EnrichEntry] = Field(default_factory=list)
    progress_md: str = ""
    proposals: list[EnrichProposal] = Field(default_factory=list)


def _norm_title(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()


def _published(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


async def _finish(
    session: AsyncSession,
    hunt: Hunt,
    note: str,
    *,
    failed: bool,
    advance: bool,
    today: date,
) -> None:
    hunt.last_run_at = datetime.now(timezone.utc)
    hunt.last_run_note = note[:1000]
    hunt.last_run_failed = failed
    if advance and hunt.schedule_kind == "once":
        hunt.next_due_at = None
        hunt.status = "done"
    elif advance:
        day = schedule.next_due_after(
            hunt.schedule_kind, hunt.interval_days, hunt.weekday, hunt.month_day, today
        )
        hunt.next_due_at = schedule.as_datetime(day)
    hunt.updated_at = datetime.now(timezone.utc)
    await session.commit()


async def _store_results(
    session: AsyncSession, hunt: Hunt, results: list[dict]
) -> tuple[list[HuntEntry], int, int]:
    """Insert new results, refresh seen ones. Returns (new, seen_again, filtered)."""
    now = datetime.now(timezone.utc)
    existing = await list_entries(session, hunt.id, limit=100000)
    by_hash = {row.url_hash: row for row in existing}
    by_title = {_norm_title(row.title): row for row in existing if _norm_title(row.title)}
    new_entries: list[HuntEntry] = []
    seen_again = 0
    filtered = 0
    for row in results:
        title = str(row.get("title") or "").strip()[:300]
        url = str(row.get("url") or "").strip()
        if not title or not url.startswith("http"):
            continue
        if queries.is_excluded(hunt, title, str(row.get("text") or "")):
            filtered += 1
            continue
        canonical = queries.canonical_url(url)
        digest = queries.url_hash(url)
        norm = _norm_title(title)
        hit = by_hash.get(digest) or (by_title.get(norm) if norm else None)
        published = _published(row.get("published"))
        if hit is not None:
            hit.last_seen_at = now
            hit.seen_count += 1
            if published and (hit.published_at is None or published > hit.published_at):
                hit.published_at = published
            hit.updated_at = now
            seen_again += 1
            continue
        entry = HuntEntry(
            hunt_id=hunt.id,
            kind=hunt.kind,
            title=title,
            org="",
            url=canonical[:1000],
            url_hash=digest,
            source_domain=queries.source_domain(url)[:200],
            provider=str(row.get("provider") or "")[:20],
            published_at=published,
            snippet=queries.clean_snippet(str(row.get("text") or "")),
            first_seen_at=now,
            last_seen_at=now,
            seen_count=1,
            status="new",
        )
        session.add(entry)
        by_hash[digest] = entry
        if norm:
            by_title[norm] = entry
        new_entries.append(entry)
    await session.flush()
    await session.commit()
    return new_entries, seen_again, filtered


def _price_in_bounds(hunt: Hunt, amount: Decimal | None) -> bool:
    if amount is None:
        return True
    if hunt.price_min is not None and amount < hunt.price_min:
        return False
    if hunt.price_max is not None and amount > hunt.price_max:
        return False
    return True


async def _enrich(
    session: AsyncSession, agent, hunt: Hunt, entries: list[HuntEntry], today: date
) -> tuple[int, int, int]:
    """One agent call over the new entries: fill fields, progress note,
    and outreach proposals. Returns (proposals_created, out_of_price, unfit)."""
    run = await AgentEngine(session).run_agent(
        agent.slug,
        {
            "hunt": await hunt_facts(session, hunt, today),
            "entries": [
                {
                    "id": str(row.id),
                    "title": row.title,
                    "url": row.url,
                    "source_domain": row.source_domain,
                    "published_at": row.published_at.isoformat() if row.published_at else None,
                    "snippet": row.snippet[:1500],
                }
                for row in entries
            ],
        },
        triggered_by="cron",
        task="hunt_enrich",
        json_mode=True,
        persist_input={"task": "hunt_enrich", "hunt_id": str(hunt.id), "entries": len(entries)},
    )
    out = HuntEnrichOut.model_validate(
        json.loads((run.output_data or {}).get("result") or "")
    )
    by_id = {str(row.id): row for row in entries}
    filtered = unfit = 0
    for item in out.entries:
        entry = by_id.get(item.entry_id)
        if entry is None:
            continue
        if not item.match and hunt.kind == "client":
            entry.status = "archived"
            clear_text(entry)
            entry.updated_at = datetime.now(timezone.utc)
            unfit += 1
            continue
        if item.kind.strip():
            entry.kind = item.kind.strip()[:30]
        if item.org.strip():
            entry.org = item.org.strip()[:200]
        amount = item.price_amount
        if amount is not None and amount >= 0 and _price_in_bounds(hunt, amount):
            entry.price_amount = amount
            entry.price_currency = item.price_currency.strip().upper()[:10] or hunt.price_currency
        elif amount is not None and amount >= 0:
            entry.status = "archived"
            entry.snippet = ""
            filtered += 1
            continue
        if hunt.want_contacts:
            email = item.contact_email.strip()
            entry.contact_name = item.contact_name.strip()[:200]
            entry.contact_title = item.contact_title.strip()[:200]
            entry.contact_email = email[:320] if _EMAIL_RE.match(email) else ""
            entry.contact_phone = item.contact_phone.strip()[:80]
            url = item.contact_url.strip()
            entry.contact_url = url[:1000] if url.startswith("http") else ""
        entry.updated_at = datetime.now(timezone.utc)
    if out.progress_md.strip():
        hunt.progress_md = out.progress_md.strip()[:4000]
    created = 0
    if not any(
        row.status == "pending" and row.kind == OUTREACH_KIND
        for row in await _open_outreach(session, hunt.id)
    ):
        for item in out.proposals[:3]:
            target = by_id.get(item.entry_id)
            draft = item.draft.strip()
            if target is None or not draft:
                continue
            email = item.recipient_email.strip()
            session.add(
                AgentProposal(
                    domain=DOMAIN,
                    agent_id=agent.id,
                    run_id=run.id,
                    kind=OUTREACH_KIND,
                    title=(item.title.strip() or f"Email to {item.recipient_name.strip() or target.org or 'contact'}")[:300],
                    rationale=item.rationale.strip()[:2000],
                    payload={
                        "hunt_id": str(hunt.id),
                        "entry_id": str(target.id),
                        "recipient_name": item.recipient_name.strip()[:200],
                        "recipient_email": email[:320] if _EMAIL_RE.match(email) else "",
                        "subject": item.subject.strip()[:200],
                        "draft": draft[:4000],
                    },
                    status="pending",
                )
            )
            created += 1
    await session.commit()
    return created, filtered, unfit


async def _open_outreach(session: AsyncSession, hunt_id: UUID) -> list[AgentProposal]:
    from sqlalchemy import select

    result = await session.execute(
        select(AgentProposal).where(
            AgentProposal.domain == DOMAIN,
            AgentProposal.status == "pending",
            AgentProposal.kind == OUTREACH_KIND,
        )
    )
    return [
        row
        for row in result.scalars().all()
        if (row.payload or {}).get("hunt_id") == str(hunt_id)
    ]


async def _planned_queries(
    session: AsyncSession, agent, hunt: Hunt, today: date
) -> list:
    try:
        run = await AgentEngine(session).run_agent(
            agent.slug,
            {
                "hunt": await hunt_facts(session, hunt, today),
                "date": today.isoformat(),
            },
            triggered_by="cron",
            task="hunt_plan",
            json_mode=True,
            persist_input={"task": "hunt_plan", "hunt_id": str(hunt.id)},
        )
        raw = json.loads((run.output_data or {}).get("result") or "")
        return research.parse_queries(raw.get("queries") if isinstance(raw, dict) else None)
    except Exception:
        logger.warning("Hunt query planning failed for %s; templates only", hunt.id, exc_info=True)
        return []


async def _run_hunt(session: AsyncSession, hunt: Hunt, today: date) -> dict:
    try:
        agent = await find_domain_agent(session, DOMAIN)
        if agent is None:
            note = "No active Hunt agent with a provider. Add one in Settings"
            await _finish(session, hunt, note, failed=True, advance=False, today=today)
            return {"worked": False, "failed": True, "note": note}
        if not await research.is_connected(session):
            note = "Web search is not connected. Add a key in Settings, Integrations"
            await _finish(session, hunt, note, failed=True, advance=False, today=today)
            return {"worked": False, "failed": True, "note": note}
        cap = schedule.run_cap(hunt.schedule_kind)
        clients = hunt.kind == "client"
        # Client templates would fill the whole cap; two stay for the agent.
        planned = queries.template_queries(hunt, max(1, cap - 2) if clients else cap)
        seen_texts = {q.query.lower() for q in planned}
        extras = [
            q for q in await _planned_queries(session, agent, hunt, today)
            if q.query.lower() not in seen_texts
        ][:2]
        if clients:
            extras = [q.model_copy(update={"days": None}) for q in extras]
        all_queries = (planned + extras)[:cap]
        results = await research.search(session, all_queries)
        if not results and hunt.schedule_kind == "once" and hunt.last_run_at is None:
            # The daily limit may be used up or a service down: one more night.
            note = "The search returned nothing. It tries once more the next night"
            await _finish(session, hunt, note, failed=True, advance=False, today=today)
            return {"worked": True, "failed": True, "note": note}
        new_entries, seen_again, filtered_terms = await _store_results(session, hunt, results)
        archived = await archive_stale(session, hunt, today)
        proposals_created = 0
        filtered_price = unfit = 0
        enrich_failed = False
        if new_entries:
            try:
                proposals_created, filtered_price, unfit = await _enrich(
                    session, agent, hunt, new_entries, today
                )
            except Exception:
                logger.exception("Hunt enrichment failed for %s", hunt.id)
                enrich_failed = True
        parts = [f"{len(new_entries)} new"]
        if seen_again:
            parts.append(f"{seen_again} seen again")
        if filtered_terms:
            parts.append(f"{filtered_terms} excluded")
        if filtered_price:
            parts.append(f"{filtered_price} out of price range")
        if unfit:
            parts.append(f"{unfit} did not fit")
        if archived:
            parts.append(f"{archived} archived as stale")
        if proposals_created:
            parts.append(f"{proposals_created} proposal(s) waiting")
        if enrich_failed:
            parts.append("enrichment failed (entries kept as found)")
        note = "; ".join(parts) if results else "No results this run"
        worked = bool(all_queries)
        await _finish(session, hunt, note, failed=False, advance=True, today=today)
        if hunt.schedule_kind == "once":
            # The user asked for one answer, so it comes back to them.
            await create_report(
                session,
                domain=DOMAIN,
                agent_id=agent.id,
                run_id=None,
                title=f"Hunt finished: {hunt.title}",
                summary=(
                    hunt.progress_md if new_entries and not enrich_failed else ""
                ) or f"{note}. The results are on the hunt page.",
                priority=2,
                payload={"hunt_id": str(hunt.id)},
            )
        return {"worked": worked, "note": note}
    except Exception as exc:
        logger.exception("Hunt run failed for %s", hunt.id)
        note = str(exc)[:1000]
        try:
            await _finish(session, hunt, note, failed=True, advance=False, today=today)
        except Exception:
            await session.rollback()
        return {"worked": True, "failed": True, "note": note}


async def run_due_hunts(
    session: AsyncSession, *, today: date | None = None, force: bool = False
) -> dict:
    """Every due hunt once, one after another (like the projects night).

    A hunt with results waiting still runs: storing new matches is not
    blocked by proposals, only proposal creation pauses while one is open.
    """
    today = today or local_today()
    results: list[dict] = []
    worked = False
    for hunt in await list_hunts(session):
        if hunt.status != "active":
            continue
        if not force and not schedule.is_due(hunt.next_due_at, today):
            continue
        result = await _run_hunt(session, hunt, today)
        results.append({"hunt": hunt.title, **result})
        worked = worked or result["worked"]
    if not worked:
        return {"outcome": "no_data", "hunts": results}
    return {"outcome": "done", "hunts": results}
