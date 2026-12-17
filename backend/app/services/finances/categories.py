"""Finance categories are rows under a main type. Which one a transaction
gets is decided by the user, by an earlier transaction with the same title,
or by the agent (see sorting.py) - in that order."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.finance_category import FinanceCategory
from app.models.finance_transaction import FinanceTransaction
from app.services.finances.errors import FinanceValidationError

UNSORTED = "Other"


def title_key(title: str) -> str:
    return title.strip().lower()


async def list_categories(session: AsyncSession) -> list[FinanceCategory]:
    result = await session.execute(select(FinanceCategory))
    return sorted(result.scalars().all(), key=lambda c: (c.type, c.name.lower()))


async def category_names(session: AsyncSession) -> dict[UUID, str]:
    return {category.id: category.name for category in await list_categories(session)}


async def check_category(session: AsyncSession, category_id: UUID, type_: str) -> None:
    category = await session.get(FinanceCategory, category_id)
    if category is None or category.type != type_:
        raise FinanceValidationError("This category does not exist for this type")


async def get_or_create_category(session: AsyncSession, type_: str, name: str) -> FinanceCategory:
    """Case-insensitive, so "fuel" never becomes a second Fuel. Does not commit."""
    cleaned = " ".join(name.split())
    if not cleaned or len(cleaned) > 64 or cleaned.lower() == UNSORTED.lower():
        raise FinanceValidationError("A category needs a name of at most 64 characters")
    for category in await list_categories(session):
        if category.type == type_ and category.name.lower() == cleaned.lower():
            return category
    category = FinanceCategory(type=type_, name=cleaned)
    session.add(category)
    await session.flush()
    return category


async def remembered_category(session: AsyncSession, type_: str, title: str) -> UUID | None:
    """The category of the last transaction with this title; one the user
    chose wins over one the agent chose."""
    result = await session.execute(
        select(FinanceTransaction)
        .where(
            FinanceTransaction.type == type_,
            func.lower(FinanceTransaction.title) == title_key(title),
            FinanceTransaction.category_id.is_not(None),
        )
        .order_by(
            FinanceTransaction.category_locked.desc(), FinanceTransaction.occurred_at.desc()
        )
        .limit(1)
    )
    row = result.scalars().first()
    return row.category_id if row else None
