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
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class FinanceTransaction(Base):
    """One row of the finance table, the single source of every number.

    - ``kind``: how the row came to be (subscription, recurring, planned);
      empty for an ordinary one.
    - ``status``: an ``expected`` row reserves money, a ``completed`` one
      moved it, a ``skipped`` one counts nowhere.
    - ``monthly_id`` + ``period_month``: the repeating item and the month
      this row belongs to, even when it is paid in a later one.
    - ``closes_month``: set on the savings row that carries what was left
      of that month. Its amount follows the table while ``source`` is
      ``system``; the user's correction makes it ``manual``.
    - ``category_locked``: the user chose the category, agents keep off.

    Amounts are in BAM. A savings amount may be negative: the month cost
    more than it brought in."""

    __tablename__ = "transactions"
    __table_args__ = (
        CheckConstraint("type IN ('income', 'expense', 'savings')", name="ck_transactions_type"),
        CheckConstraint(
            "kind IS NULL OR kind IN ('subscription', 'recurring', 'planned')",
            name="ck_transactions_kind",
        ),
        CheckConstraint(
            "status IN ('expected', 'completed', 'skipped')", name="ck_transactions_status"
        ),
        CheckConstraint("source IN ('manual', 'sms', 'system')", name="ck_transactions_source"),
        CheckConstraint(
            "domain IS NULL OR domain IN ('body', 'goals', 'car', 'schedule', 'projects')",
            name="ck_transactions_domain",
        ),
        CheckConstraint("type = 'savings' OR amount_bam > 0", name="ck_transactions_amount"),
        CheckConstraint(
            "(monthly_id IS NOT NULL) = COALESCE(kind IN ('subscription', 'recurring'), false)"
            " AND (monthly_id IS NULL) = (period_month IS NULL)",
            name="ck_transactions_monthly",
        ),
        UniqueConstraint("monthly_id", "period_month", name="uq_transactions_monthly_period"),
        UniqueConstraint("closes_month", name="uq_transactions_closes_month"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    type: Mapped[str] = mapped_column(String(20), nullable=False)
    kind: Mapped[str | None] = mapped_column(String(20), nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), default="completed", server_default="completed", index=True, nullable=False
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    amount_bam: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    category_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("finance_categories.id", ondelete="SET NULL"), index=True, nullable=True
    )
    category_locked: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)
    monthly_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("finance_monthly_items.id"), nullable=True
    )
    period_month: Mapped[str | None] = mapped_column(String(7), nullable=True)
    # Originating domain when this row came from a domain finance form;
    # null for rows typed straight into Finances.
    domain: Mapped[str | None] = mapped_column(String(20), index=True, nullable=True)
    # Additional visibility domains (multi-pick): the row also appears in
    # these domains' Connected services cards, job facts and agent inbox.
    # ``domain`` stays the primary/origin for counting and grouping, so
    # the amount is still counted exactly once.
    extra_domains: Mapped[list[str]] = mapped_column(
        ARRAY(String(20)), default=list, server_default="{}", nullable=False
    )
    # Which project the money was for; the domain tag alone does not say.
    project_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("projects.id", ondelete="SET NULL"), index=True, nullable=True
    )
    closes_month: Mapped[str | None] = mapped_column(String(7), nullable=True)
    source: Mapped[str] = mapped_column(String(20), nullable=False)
    # Bank SMS details, filled only by the webhook.
    original_amount: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    original_currency: Mapped[str] = mapped_column(String(3), default="BAM", server_default="BAM", nullable=False)
    fx_estimated: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)
    balance_after_bam: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    raw_sms: Mapped[str | None] = mapped_column(Text, nullable=True)
    external_hash: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
