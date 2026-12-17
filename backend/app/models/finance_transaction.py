from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class FinanceTransaction(Base):
    """One money movement (expense, income or ATM withdrawal), always in
    BAM. Foreign-currency SMS amounts keep their original value/currency;
    ``amount_bam`` is the settled BAM amount (from the balance delta when
    possible, else a static-rate estimate flagged by ``fx_estimated``)."""

    __tablename__ = "transactions"
    __table_args__ = (
        CheckConstraint(
            "type IN ('expense', 'income', 'atm_withdrawal')",
            name="ck_transactions_type",
        ),
        CheckConstraint("source IN ('sms', 'manual')", name="ck_transactions_source"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    type: Mapped[str] = mapped_column(String(20), nullable=False)
    amount_bam: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    original_amount: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    original_currency: Mapped[str] = mapped_column(String(3), default="BAM", server_default="BAM", nullable=False)
    fx_estimated: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)
    balance_after_bam: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    merchant: Mapped[str] = mapped_column(String(160), nullable=False)
    category_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("finance_categories.id", ondelete="SET NULL"), nullable=True
    )
    subscription_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("subscriptions.id", ondelete="SET NULL"), nullable=True
    )
    subscription_cycle_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("subscription_cycles.id", ondelete="SET NULL"), nullable=True
    )
    source: Mapped[str] = mapped_column(String(20), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    raw_sms: Mapped[str | None] = mapped_column(Text, nullable=True)
    external_hash: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
