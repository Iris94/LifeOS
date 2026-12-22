"""Finance questions for the Overview: where a title belongs, what happened to
an unpaid monthly item, and whether the money left at month end is right.

A question is an ``agent_proposals`` row of kind ``finance_question``. Its
``payload.key`` makes sure the same thing is never asked twice."""

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent_proposal import AgentProposal
from app.models.finance_transaction import FinanceTransaction
from app.models.goal import Goal
from app.services.finances.categories import get_or_create_category, title_key
from app.services.finances.dates import day_start, first_day, month_label, month_of
from app.services.finances.errors import FinanceValidationError
from app.services.finances.months import closing_rows, sync_closings

KIND = "finance_question"


class CategoryAnswer(BaseModel):
    category: str = Field(min_length=1, max_length=64)


class OverdueAnswer(BaseModel):
    choice: Literal["paid", "owed", "skipped"]


class SavingsAnswer(BaseModel):
    amount: Decimal = Field(max_digits=10, decimal_places=2)


class GoalSpendAnswer(BaseModel):
    choice: Literal["completed", "not_yet"]


async def is_asked(session: AsyncSession, key: str) -> bool:
    result = await session.execute(
        select(AgentProposal).where(
            AgentProposal.kind == KIND, AgentProposal.payload.contains({"key": key})
        )
    )
    return result.scalars().first() is not None


async def _ask(
    session: AsyncSession,
    *,
    key: str,
    title: str,
    payload: dict,
    rationale: str = "",
    agent_id: UUID | None = None,
    run_id: UUID | None = None,
) -> bool:
    if await is_asked(session, key):
        return False
    session.add(
        AgentProposal(
            domain="finances",
            agent_id=agent_id,
            run_id=run_id,
            kind=KIND,
            title=title[:300],
            rationale=rationale,
            payload={"key": key, **payload},
            status="pending",
        )
    )
    await session.flush()
    return True


def category_key(type_: str, title: str, suggestion: str | None = None) -> str:
    """A better category found later is a new question about the same title."""
    key = f"category:{type_}:{title_key(title)}"
    return f"{key}:{title_key(suggestion)}" if suggestion else key


async def ask_category(
    session: AsyncSession,
    *,
    type_: str,
    title: str,
    count: int,
    suggestion: str,
    is_better: bool = False,
    agent_id: UUID | None = None,
    run_id: UUID | None = None,
) -> bool:
    times = f"{count} times" if count > 1 else "once"
    return await _ask(
        session,
        key=category_key(type_, title, suggestion if is_better else None),
        title=f"Where does {title} belong?",
        rationale=f"It appears {times}. Your answer becomes the rule for this title.",
        payload={"topic": "category", "type": type_, "title": title, "suggestion": suggestion},
        agent_id=agent_id,
        run_id=run_id,
    )


async def ask_month_questions(
    session: AsyncSession, today: date, agent_id: UUID | None = None
) -> int:
    """Unpaid rows of earlier months (asked again every month while still
    owed) and the savings row of each closed month. Commits."""
    asked = 0
    month = month_of(today)
    result = await session.execute(
        select(FinanceTransaction)
        .where(
            FinanceTransaction.status == "expected",
            FinanceTransaction.type != "savings",
            FinanceTransaction.occurred_at < day_start(first_day(month)),
        )
        .order_by(FinanceTransaction.occurred_at)
    )
    for row in result.scalars().all():
        verb = "arrive" if row.type == "income" else "get paid"
        asked += await _ask(
            session,
            key=f"overdue:{row.id}:{month}",
            title=f"Did {row.title} {verb} in {month_label(month_of(row.occurred_at))}?",
            payload={
                "topic": "overdue",
                "type": row.type,
                "transaction_id": str(row.id),
                "amount": float(row.amount_bam),
            },
            agent_id=agent_id,
        )
    for closed, row in (await closing_rows(session)).items():
        if row.source != "system" or row.amount_bam == 0:
            continue
        asked += await _ask(
            session,
            key=f"savings:{closed}",
            title=f"Is this what was left of {month_label(closed)}?",
            rationale="If you really have less, some expense was never written down. "
            "The amount you enter here is the one that counts.",
            payload={
                "topic": "savings",
                "transaction_id": str(row.id),
                "amount": float(row.amount_bam),
            },
            agent_id=agent_id,
        )
    await session.commit()
    return asked


async def ask_goal_spend(
    session: AsyncSession,
    *,
    goal_id: str,
    goal_title: str,
    transaction_id: str,
    title: str,
    amount: float,
    agent_id: UUID | None = None,
) -> bool:
    """A completed expense that might fulfil a money goal. The user
    decides; Python never completes a goal on a token match alone."""
    return await _ask(
        session,
        key=f"goal_spend:{goal_id}:{transaction_id}",
        title=f"Did {title} finish your goal “{goal_title}”?",
        payload={
            "topic": "goal_spend",
            "goal_id": goal_id,
            "goal_title": goal_title,
            "title": title,
            "transaction_id": transaction_id,
            "amount": amount,
        },
        agent_id=agent_id,
    )


async def _open_rows(session: AsyncSession, payload: dict) -> list[FinanceTransaction]:
    """The rows a pending question is still about."""
    if payload.get("topic") == "category":
        result = await session.execute(
            select(FinanceTransaction).where(
                FinanceTransaction.type == payload["type"],
                func.lower(FinanceTransaction.title) == title_key(payload["title"]),
            )
        )
        rows = list(result.scalars().all())
        # One row the user placed already answers for the whole title.
        return [] if any(row.category_locked for row in rows) else rows
    row = await session.get(FinanceTransaction, UUID(payload["transaction_id"]))
    if row is None:
        return []
    if payload.get("topic") == "overdue":
        return [row] if row.status == "expected" else []
    return [row] if row.source == "system" else []


async def answer(session: AsyncSession, proposal: AgentProposal, given: dict | None) -> None:
    """Applies the user's answer. Does not commit and does not touch the
    proposal; a question settled elsewhere in the meantime is a no-op."""
    payload = proposal.payload
    topic = payload.get("topic")
    try:
        if topic == "category":
            category = CategoryAnswer.model_validate(given or {}).category
        elif topic == "overdue":
            choice = OverdueAnswer.model_validate(given or {}).choice
        elif topic == "goal_spend":
            choice = GoalSpendAnswer.model_validate(given or {}).choice
        else:
            amount = SavingsAnswer.model_validate(given or {}).amount
    except ValidationError as exc:
        raise FinanceValidationError("This question needs an answer") from exc

    if topic == "goal_spend":
        if choice == "completed":
            goal = await session.get(Goal, UUID(payload["goal_id"]))
            if goal is not None and goal.status in ("active", "extended"):
                goal.status = "completed"
                goal.updated_at = datetime.now(timezone.utc)
        return

    rows = await _open_rows(session, payload)
    if not rows:
        return
    now = datetime.now(timezone.utc)
    if topic == "category":
        chosen = await get_or_create_category(session, payload["type"], category)
        for row in rows:
            row.category_id = chosen.id
            row.category_locked = True
            row.updated_at = now
        return
    (row,) = rows
    if topic == "overdue":
        if choice == "owed":
            return
        # Paid means in its own month, so that closed month is recounted.
        row.status = "completed" if choice == "paid" else "skipped"
        row.updated_at = now
        await session.flush()
        await sync_closings(session, [month_of(row.occurred_at)])
        return
    row.amount_bam = amount
    row.source = "manual"
    row.updated_at = now


async def close_settled(session: AsyncSession) -> None:
    """Withdraws questions the user answered by editing the table instead.
    Does not commit."""
    result = await session.execute(
        select(AgentProposal).where(
            AgentProposal.kind == KIND, AgentProposal.status == "pending"
        )
    )
    for proposal in result.scalars().all():
        if not await _open_rows(session, proposal.payload):
            proposal.status = "accepted"
            proposal.decided_at = datetime.now(timezone.utc)

