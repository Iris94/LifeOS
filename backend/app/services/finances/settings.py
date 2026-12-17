"""Finance behaviour settings (singleton row).

Learning period: while suggestions are disabled (the default), finance
jobs only analyse and report opinions to Neuro. The switch is data, not
code deploy: flip ``suggestions_enabled`` on (and let ``learning_until``
pass) when there is enough real transaction history to suggest from.
"""

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.finance_settings import FinanceSettings

LEARNING_DAYS = 90


async def get_settings(session: AsyncSession) -> FinanceSettings:
    result = await session.execute(select(FinanceSettings))
    row = result.scalars().first()
    if row is None:
        row = FinanceSettings(suggestions_enabled=False)
        session.add(row)
        await session.commit()
        await session.refresh(row)
    return row


async def touch_learning_start(session: AsyncSession, on: date) -> FinanceSettings:
    row = await get_settings(session)
    if row.learning_started_at is None:
        row.learning_started_at = on
        row.learning_until = on + timedelta(days=LEARNING_DAYS)
        await session.commit()
        await session.refresh(row)
    return row


def suggestions_effective(row: FinanceSettings, today: date) -> bool:
    if not row.suggestions_enabled:
        return False
    if row.learning_until is not None and today <= row.learning_until:
        return False
    return True
