from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Integer, Numeric, String, func
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class FinanceMonthlyItem(Base):
    """Something that repeats every month or, with ``cadence`` "yearly", once
    a year. It only says what the next expected row looks like; every real
    amount is a transaction.

    ``generated_through`` is the last month (YYYY-MM) that needs no new row,
    so a deleted row never comes back. The next one is due the month after:
    a yearly item paid in March 2027 is settled through February 2028."""

    __tablename__ = "finance_monthly_items"
    __table_args__ = (
        CheckConstraint("type IN ('income', 'expense')", name="ck_finance_monthly_items_type"),
        CheckConstraint("kind IN ('subscription', 'recurring')", name="ck_finance_monthly_items_kind"),
        CheckConstraint("cadence IN ('monthly', 'yearly')", name="ck_finance_monthly_items_cadence"),
        CheckConstraint("day BETWEEN 1 AND 31", name="ck_finance_monthly_items_day"),
        CheckConstraint("amount_bam > 0", name="ck_finance_monthly_items_amount"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    type: Mapped[str] = mapped_column(String(20), nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    cadence: Mapped[str] = mapped_column(
        String(10), default="monthly", server_default="monthly", nullable=False
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    amount_bam: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    day: Mapped[int] = mapped_column(Integer, nullable=False)
    domain: Mapped[str | None] = mapped_column(String(20), nullable=True)
    extra_domains: Mapped[list[str]] = mapped_column(
        ARRAY(String(20)), default=list, server_default="{}", nullable=False
    )
    project_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True
    )
    generated_through: Mapped[str] = mapped_column(String(7), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
