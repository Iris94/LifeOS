from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import ARRAY, CheckConstraint, Date, DateTime, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Goal(Base):
    """One goal card: a title, why it matters, an optional linked domain,
    a deadline and (optionally) a money target.

    ``monthly_saving_bam`` / ``finance_note`` are written by Python's
    finance estimate refresh — never calculated by an agent.
    ``status``: active/extended are open; completed/failed are terminal
    until reopened."""

    __tablename__ = "goals"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'extended', 'completed', 'failed')",
            name="ck_goals_status",
        ),
        CheckConstraint(
            "domain IS NULL OR domain IN ('body', 'goals', 'finances', 'car', 'schedule', 'projects')",
            name="ck_goals_domain",
        ),
        CheckConstraint(
            "target_amount_bam IS NULL OR target_amount_bam > 0",
            name="ck_goals_target_amount",
        ),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    text: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    domain: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # Additional visibility domains (multi-pick, like finance transactions):
    # the goal also reaches these domains' assemblers, inbox and on-demand
    # analysis. ``domain`` stays the primary tag.
    extra_domains: Mapped[list[str]] = mapped_column(
        ARRAY(String(20)), default=list, server_default="{}", nullable=False
    )
    target_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    target_amount_bam: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    monthly_saving_bam: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    finance_note: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), default="active", server_default="active", index=True, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
