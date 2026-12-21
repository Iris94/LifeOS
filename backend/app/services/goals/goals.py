"""Goals domain service: goal cards and their finance estimates.

The same methods back the API (user) and the finance daily job (spending
candidates, monthly estimates) — Python computes every number here; agents
only interpret the result."""

import math
import re
from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.finance_transaction import FinanceTransaction
from app.models.goal import Goal
from app.models.schemas import GoalCreate, GoalUpdate
from app.services.goals.errors import GoalNotFoundError, GoalValidationError

OPEN_STATUSES = ("active", "extended")


async def get_goal(session: AsyncSession, goal_id: UUID) -> Goal:
    goal = await session.get(Goal, goal_id)
    if goal is None:
        raise GoalNotFoundError("Goal not found")
    return goal


async def list_goals(session: AsyncSession) -> list[Goal]:
    result = await session.execute(
        select(Goal).order_by(Goal.target_date, Goal.created_at)
    )
    return list(result.scalars().all())


async def _emit_goal_inbox(session: AsyncSession, goal: Goal) -> None:
    from app.services import inbox

    domains = [goal.domain, *(goal.extra_domains or [])]
    if goal.target_amount_bam is not None:
        domains.append("finances")
    await inbox.emit_many(
        session,
        domains,
        origin_domain="goals",
        source_table="goals",
        source_id=str(goal.id),
        kind="goal",
        payload={
            "title": goal.title,
            "status": goal.status,
            "domain": goal.domain,
            "extra_domains": list(goal.extra_domains or []),
            "target_date": str(goal.target_date) if goal.target_date else None,
            "target_amount_bam": (
                float(goal.target_amount_bam)
                if goal.target_amount_bam is not None
                else None
            ),
        },
    )


async def create_goal(session: AsyncSession, payload: GoalCreate) -> Goal:
    goal = Goal(**payload.model_dump(), status="active", finance_note="")
    session.add(goal)
    await session.commit()
    await session.refresh(goal)
    await _emit_goal_inbox(session, goal)
    return goal


async def update_goal(
    session: AsyncSession, goal_id: UUID, payload: GoalUpdate
) -> Goal:
    goal = await get_goal(session, goal_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(goal, field, value)
    goal.updated_at = datetime.now(timezone.utc)
    await session.commit()
    await session.refresh(goal)
    await _emit_goal_inbox(session, goal)
    return goal


async def delete_goal(session: AsyncSession, goal_id: UUID) -> None:
    goal = await get_goal(session, goal_id)
    domains = [goal.domain, *(goal.extra_domains or [])] + (
        ["finances"] if goal.target_amount_bam is not None else []
    )
    source_id = str(goal.id)
    snapshot = {
        "title": goal.title,
        "status": goal.status,
        "domain": goal.domain,
        "extra_domains": list(goal.extra_domains or []),
    }
    await session.delete(goal)
    await session.commit()
    from app.services import inbox

    await inbox.tombstone(
        session,
        domains,
        origin_domain="goals",
        source_table="goals",
        source_id=source_id,
        payload=snapshot,
    )


async def set_status(
    session: AsyncSession,
    goal_id: UUID,
    *,
    status: str,
    target_date: date | None = None,
) -> Goal:
    goal = await get_goal(session, goal_id)
    if status == "extended":
        if target_date is None:
            raise GoalValidationError("Extending a goal needs a new target date")
        if goal.target_date is not None and target_date <= goal.target_date:
            raise GoalValidationError("New target date must be after the current one")
        goal.target_date = target_date
    goal.status = status
    goal.updated_at = datetime.now(timezone.utc)
    await session.commit()
    await session.refresh(goal)
    # Uniform CRUD chain: a status change is a fact for the tagged
    # domains exactly like create/update — completing or failing a goal
    # must reach finances/schedule/body inboxes too, not only goals.
    await _emit_goal_inbox(session, goal)
    return goal


def months_remaining(goal: Goal, today: date) -> int:
    if goal.target_date <= today:
        return 1
    return (goal.target_date.year - today.year) * 12 + (goal.target_date.month - today.month) + 1


def monthly_needed(goal: Goal, today: date) -> Decimal | None:
    """Deterministic saving estimate: target spread over the months left."""
    if goal.target_amount_bam is None or goal.target_date is None or goal.status not in OPEN_STATUSES:
        return None
    amount = Decimal(str(goal.target_amount_bam))
    months = months_remaining(goal, today)
    return (amount / months).quantize(Decimal("0.01"))


async def refresh_goal_estimates(session: AsyncSession, today: date) -> int:
    """Recompute every open money goal's monthly estimate and note. Commits."""
    goals = list(
        (
            await session.execute(
                select(Goal).where(Goal.status.in_(OPEN_STATUSES))
            )
        ).scalars().all()
    )
    changed = 0
    for goal in goals:
        needed = monthly_needed(goal, today)
        if needed is None:
            continue
        months = months_remaining(goal, today)
        if goal.target_date < today:
            note = (
                f"Deadline {goal.target_date.isoformat()} passed — "
                "extend it or mark it completed/failed."
            )
        else:
            note = (
                f"About {needed} KM/month until {goal.target_date.isoformat()} "
                f"({months} month{'s' if months != 1 else ''} left)."
            )
        if goal.monthly_saving_bam != needed or goal.finance_note != note:
            goal.monthly_saving_bam = needed
            goal.finance_note = note
            goal.updated_at = datetime.now(timezone.utc)
            changed += 1
    if changed:
        await session.commit()
    return changed


async def attach_saved_this_month(
    session: AsyncSession, goals: list[Goal], today: date | None = None
) -> None:
    """Set ``saved_this_month_bam`` on each goal: the planned savings rows
    the finance daily job created for it in the current month (matched by
    the ``[goal:<id>:<period>]`` marker in notes, skipped rows excluded).
    Goals without such a row get 0."""
    from datetime import time as _time

    from app.services.finances.dates import LOCAL_TZ, first_day, local_today, month_of, shift_month

    today = today or local_today()
    period = month_of(today)
    start = datetime.combine(first_day(period), _time.min, tzinfo=LOCAL_TZ)
    end = datetime.combine(first_day(shift_month(period, 1)), _time.min, tzinfo=LOCAL_TZ)
    rows = list(
        (
            await session.execute(
                select(FinanceTransaction).where(
                    or_(
                        FinanceTransaction.domain == "goals",
                        FinanceTransaction.extra_domains.any("goals"),
                    ),
                    FinanceTransaction.type == "savings",
                    FinanceTransaction.status != "skipped",
                    FinanceTransaction.occurred_at >= start,
                    FinanceTransaction.occurred_at < end,
                )
            )
        ).scalars().all()
    )
    for goal in goals:
        marker = f"[goal:{goal.id}:{period}]"
        total = sum(
            (Decimal(str(row.amount_bam)) for row in rows if marker in (row.notes or "")),
            Decimal("0"),
        )
        goal.saved_this_month_bam = total.quantize(Decimal("0.01"))  # type: ignore[attr-defined]


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"[^\W_]{4,}", (text or "").lower()))


async def find_spending_candidates(session: AsyncSession) -> list[dict]:
    """Completed expenses that might fulfil a money goal: recent enough,
    large enough (>= half the target) and sharing a word with the goal
    title. The finance daily job turns these into questions; Python never
    completes a goal on a guess."""
    goals = list(
        (
            await session.execute(
                select(Goal).where(
                    Goal.status.in_(OPEN_STATUSES),
                    Goal.target_amount_bam.is_not(None),
                )
            )
        ).scalars().all()
    )
    if not goals:
        return []
    rows = list(
        (
            await session.execute(
                select(FinanceTransaction).where(
                    FinanceTransaction.type == "expense",
                    FinanceTransaction.status == "completed",
                )
            )
        ).scalars().all()
    )
    from app.services.finances.dates import as_local

    candidates: list[dict] = []
    for goal in goals:
        goal_tokens = _tokens(goal.title)
        if not goal_tokens:
            continue
        created_on = goal.created_at.date() if goal.created_at else None
        for row in rows:
            if Decimal(str(row.amount_bam)) < Decimal(str(goal.target_amount_bam)) / 2:
                continue
            occurred_on = as_local(row.occurred_at).date()
            if created_on is not None and occurred_on < created_on:
                continue
            haystack = _tokens(f"{row.title} {row.notes or ''}")
            if goal_tokens & haystack:
                candidates.append(
                    {
                        "goal_id": str(goal.id),
                        "goal_title": goal.title,
                        "transaction_id": str(row.id),
                        "title": row.title,
                        "amount_bam": float(row.amount_bam),
                    }
                )
    return candidates
