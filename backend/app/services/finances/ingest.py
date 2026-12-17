"""Bank SMS into the finance table (phase 4 in docs/FINANCES_SPEC.md).

Deterministic: the parser reads the message, this module settles foreign
currency and skips duplicates. Cash withdrawals are neither income nor an
expense, so they are recognised but not written."""

import hashlib
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.finance_transaction import FinanceTransaction
from app.services.finances.sms_parser import ParsedSms, parse_sms
from app.services.finances.transactions import create_transaction

STATIC_RATES = {
    "USD": Decimal("1.80"),
    "EUR": Decimal("1.95583"),
    "RSD": Decimal("0.0167"),
    "GBP": Decimal("2.27"),
    "CHF": Decimal("2.05"),
}


async def ingest_sms(session: AsyncSession, *, sender: str, raw_text: str) -> dict:
    external_hash = hashlib.sha256(f"{sender}\n{raw_text}".encode()).hexdigest()
    duplicate = await session.execute(
        select(FinanceTransaction).where(FinanceTransaction.external_hash == external_hash)
    )
    existing = duplicate.scalars().first()
    if existing is not None:
        return {"outcome": "duplicate", "transaction_id": str(existing.id)}

    parsed = parse_sms(raw_text)
    if parsed.status != "ok":
        return {"outcome": parsed.status}
    if parsed.type == "transfer":
        return {"outcome": "transfer"}

    assert parsed.amount is not None and parsed.occurred_at is not None and parsed.type
    amount, estimated = await _settled_amount(session, parsed)
    row = await create_transaction(
        session,
        type_=parsed.type,
        title=(parsed.merchant or "Unknown")[:160],
        amount=amount,
        at=parsed.occurred_at,
        source="sms",
        original_amount=parsed.amount,
        original_currency=parsed.currency or "BAM",
        fx_estimated=estimated,
        balance_after_bam=parsed.balance_after_bam,
        raw_sms=raw_text,
        external_hash=external_hash,
    )
    return {"outcome": "created", "transaction_id": str(row.id)}


async def _settled_amount(session: AsyncSession, parsed: ParsedSms) -> tuple[Decimal, bool]:
    """BAM amount, and whether it is an estimate. Foreign amounts come from
    the change in balance since the previous message when it is known."""
    assert parsed.amount is not None
    if parsed.currency in (None, "BAM"):
        return parsed.amount, False
    if parsed.balance_after_bam is not None:
        result = await session.execute(
            select(FinanceTransaction)
            .where(
                FinanceTransaction.balance_after_bam.is_not(None),
                FinanceTransaction.occurred_at <= parsed.occurred_at,
            )
            .order_by(FinanceTransaction.occurred_at.desc())
            .limit(1)
        )
        previous = result.scalars().first()
        if previous is not None and previous.balance_after_bam is not None:
            change = parsed.balance_after_bam - previous.balance_after_bam
            if parsed.type == "expense":
                change = -change
            if change > 0:
                return change, False
    return parsed.amount * STATIC_RATES.get(parsed.currency or "", Decimal("1")), True
