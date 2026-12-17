from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Subscription(Base):
    """A recurring monthly expectation (Spotify, a loan instalment, …).
    Actual payments are transactions; this row is the standing plan.
    Monthly repetition lives in subscription_cycles: one expected cycle
    per month, so a missed month stays visible as its own arrears row
    instead of overwriting the latest due date."""

    __tablename__ = "subscriptions"
    __table_args__ = (
        CheckConstraint(
            "billing_day IS NULL OR (billing_day BETWEEN 1 AND 31)",
            name="ck_subscriptions_billing_day",
        ),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    merchant_keywords: Mapped[list] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb"), nullable=False
    )
    expected_amount_bam: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    billing_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    category_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("finance_categories.id", ondelete="SET NULL"), nullable=True
    )
    last_paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class SubscriptionCycle(Base):
    """One monthly expected payment of a subscription. A matching
    transaction (any amount, merchant-matched) pays the oldest open
    cycle; unpaid cycles past their grace window read as missed and
    stay open as arrears until paid or skipped."""

    __tablename__ = "subscription_cycles"
    __table_args__ = (
        CheckConstraint(
            "status IN ('expected', 'paid', 'missed', 'skipped')",
            name="ck_subscription_cycles_status",
        ),
        UniqueConstraint("subscription_id", "period_month", name="uq_subscription_cycles_period"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    subscription_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("subscriptions.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    due_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    period_month: Mapped[str] = mapped_column(String(7), nullable=False)  # YYYY-MM
    status: Mapped[str] = mapped_column(String(20), default="expected", server_default="expected", nullable=False)
    transaction_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True
    )
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    amount_paid_bam: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
