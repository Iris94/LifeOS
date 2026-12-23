from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import ARRAY, Boolean, CheckConstraint, Date, DateTime, Integer, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class ScheduleEvent(Base):
    """One dated thing Herald watches: a birthday, deadline, appointment
    or reminder. ``yearly`` events recur every year on the same
    month/day (the stored date is the reference). ``amount_bam`` is set
    when the date also means money (a planned expense, linked to Finances
    in DOMAINS_PLAN Korak 10)."""

    __tablename__ = "schedule_events"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('event', 'birthday', 'deadline', 'appointment', 'reminder')",
            name="ck_schedule_events_kind",
        ),
        CheckConstraint(
            "domain IS NULL OR domain IN ('body', 'goals', 'finances', 'car', 'schedule', 'projects')",
            name="ck_schedule_events_domain",
        ),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    event_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    kind: Mapped[str] = mapped_column(String(20), default="event", server_default="event", nullable=False)
    yearly: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)
    remind_before_days: Mapped[int] = mapped_column(Integer, default=7, server_default="7", nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    domain: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # Additional visibility domains (multi-pick, like finance transactions):
    # the event also reaches these domains' assemblers, inbox and
    # on-demand analysis. ``domain`` stays the primary tag.
    extra_domains: Mapped[list[str]] = mapped_column(
        ARRAY(String(20)), default=list, server_default="{}", nullable=False
    )
    amount_bam: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
