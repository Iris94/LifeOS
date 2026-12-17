"""The daily sorting of new transactions into categories.

Python groups the unsorted rows by title and writes the checked result; the
agent only says which category fits. Unsure answers become questions, and
at most one new category is created per run."""

import json
from collections import defaultdict
from uuid import UUID

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import Agent
from app.models.finance_transaction import FinanceTransaction
from app.services.agent_engine import AgentEngine
from app.services.finances import questions
from app.services.finances.categories import (
    UNSORTED,
    get_or_create_category,
    list_categories,
    remembered_category,
    title_key,
)

MAX_GROUPS = 40


class Assignment(BaseModel):
    group: int
    category: str = Field(min_length=1, max_length=64)
    sure: bool = False


class SortingOut(BaseModel):
    assignments: list[Assignment] = Field(default_factory=list)


async def sort_new_transactions(session: AsyncSession, agent: Agent | None) -> dict:
    result = await session.execute(
        select(FinanceTransaction)
        .where(
            FinanceTransaction.category_id.is_(None),
            FinanceTransaction.category_locked.is_(False),
            FinanceTransaction.type != "savings",
        )
        .order_by(FinanceTransaction.occurred_at)
    )
    groups: dict[tuple[str, str], list[FinanceTransaction]] = defaultdict(list)
    for row in result.scalars().all():
        groups[(row.type, title_key(row.title))].append(row)

    counts = {"remembered": 0, "sorted": 0, "asked": 0}
    waiting: list[list[FinanceTransaction]] = []
    for (type_, _), rows in groups.items():
        known = await remembered_category(session, type_, rows[0].title)
        if known is not None:
            _place(rows, known)
            counts["remembered"] += len(rows)
        elif not await questions.is_asked(
            session, questions.category_key(type_, rows[0].title)
        ):
            waiting.append(rows)
    await session.commit()

    waiting = waiting[:MAX_GROUPS]
    if not waiting:
        return counts
    if agent is None:
        return {**counts, "unsorted": len(waiting), "note": "no_agent"}

    categories = await list_categories(session)
    names: dict[str, dict[str, UUID]] = {"income": {}, "expense": {}}
    for category in categories:
        names[category.type][category.name.lower()] = category.id
    run = await AgentEngine(session).run_agent(
        agent.slug,
        {
            "groups": [
                {
                    "group": number,
                    "type": rows[0].type,
                    "title": rows[0].title,
                    "count": len(rows),
                    "amounts_bam": [float(row.amount_bam) for row in rows[:5]],
                    "notes": [row.notes[:300] for row in rows[:5] if row.notes],
                    "monthly": rows[0].monthly_id is not None,
                }
                for number, rows in enumerate(waiting, start=1)
            ],
            "categories": {
                type_: [c.name for c in categories if c.type == type_] for type_ in names
            },
        },
        triggered_by="cron",
        task="finance_sort",
        json_mode=True,
    )
    try:
        out = SortingOut.model_validate(json.loads((run.output_data or {}).get("result") or ""))
    except (ValueError, ValidationError) as exc:
        raise ValueError(f"Invalid finance sorting response: {exc}") from exc

    created: str | None = None
    done: set[int] = set()
    for item in out.assignments:
        name = " ".join(item.category.split())
        if not 1 <= item.group <= len(waiting) or item.group in done:
            continue
        if not name or name.lower() == UNSORTED.lower():
            continue
        done.add(item.group)
        rows = waiting[item.group - 1]
        type_ = rows[0].type
        category_id = names[type_].get(name.lower())
        if not item.sure:
            counts["asked"] += await questions.ask_category(
                session,
                type_=type_,
                title=rows[0].title,
                count=len(rows),
                suggestion=name,
                agent_id=agent.id,
                run_id=run.id,
            )
            continue
        if category_id is None:
            if created is not None:
                continue  # One new category at a time; the rest waits a day.
            created = name
            category_id = (await get_or_create_category(session, type_, name)).id
            names[type_][name.lower()] = category_id
        _place(rows, category_id)
        counts["sorted"] += len(rows)
    await session.commit()
    return {**counts, "new_category": created, "agent_run_id": str(run.id)}


def _place(rows: list[FinanceTransaction], category_id: UUID) -> None:
    for row in rows:
        row.category_id = category_id
