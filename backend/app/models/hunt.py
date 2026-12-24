from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Hunt(Base):
    """One standing search (a job hunt, offers, deals, providers...).

    Searches run only on the hunt's own cadence through the daily hunt
    tick; there is no immediate search. ``next_due_at`` is maintained by
    Python from the schedule fields. Dates on a hunt never become
    schedule events.
    """

    __tablename__ = "hunts"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('job', 'freelance', 'offer', 'deal', 'provider', 'client', 'custom')",
            name="ck_hunts_kind",
        ),
        CheckConstraint(
            "status IN ('active', 'paused', 'done')", name="ck_hunts_status"
        ),
        CheckConstraint(
            "schedule_kind IN ('once', 'daily', 'interval', 'weekly', 'monthly_day')",
            name="ck_hunts_schedule_kind",
        ),
        CheckConstraint("interval_days BETWEEN 1 AND 30", name="ck_hunts_interval_days"),
        CheckConstraint("weekday IS NULL OR weekday BETWEEN 0 AND 6", name="ck_hunts_weekday"),
        CheckConstraint("month_day BETWEEN 1 AND 28", name="ck_hunts_month_day"),
        CheckConstraint("max_age_days BETWEEN 1 AND 365", name="ck_hunts_max_age_days"),
        CheckConstraint(
            "(price_min IS NULL OR price_min >= 0) AND (price_max IS NULL OR price_max >= 0)",
            name="ck_hunts_price",
        ),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    kind: Mapped[str] = mapped_column(String(30), default="custom", server_default="custom", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="active", server_default="active", index=True, nullable=False)
    keywords: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]", nullable=False)
    include_domains: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]", nullable=False)
    exclude_terms: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]", nullable=False)
    geography: Mapped[str] = mapped_column(String(200), default="", server_default="", nullable=False)
    price_min: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    price_max: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    price_currency: Mapped[str] = mapped_column(String(10), default="", server_default="", nullable=False)
    max_age_days: Mapped[int] = mapped_column(Integer, default=30, server_default="30", nullable=False)
    want_contacts: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)
    schedule_kind: Mapped[str] = mapped_column(String(20), default="weekly", server_default="weekly", nullable=False)
    interval_days: Mapped[int] = mapped_column(Integer, default=7, server_default="7", nullable=False)
    weekday: Mapped[int | None] = mapped_column(Integer, nullable=True)
    month_day: Mapped[int] = mapped_column(Integer, default=15, server_default="15", nullable=False)
    next_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_run_note: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    last_run_failed: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)
    progress_md: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    goal_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("goals.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class HuntEntry(Base):
    """One deduplicated search result of a hunt.

    Identity is the canonical URL hash within the hunt: a result that
    reappears only refreshes ``last_seen_at``/``seen_count``. Snippet
    and contacts are cleared when the user dismisses the entry and when
    it goes stale/archived; the hash row (tombstone) stays so the same
    result is never stored twice.
    """

    __tablename__ = "hunt_entries"
    __table_args__ = (
        CheckConstraint(
            "status IN ('new', 'seen', 'starred', 'dismissed', 'archived')",
            name="ck_hunt_entries_status",
        ),
        UniqueConstraint("hunt_id", "url_hash", name="uq_hunt_entries_hunt_url"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    hunt_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("hunts.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    kind: Mapped[str] = mapped_column(String(30), default="result", server_default="result", nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    org: Mapped[str] = mapped_column(String(200), default="", server_default="", nullable=False)
    url: Mapped[str] = mapped_column(String(1000), nullable=False)
    url_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    source_domain: Mapped[str] = mapped_column(String(200), default="", server_default="", nullable=False)
    provider: Mapped[str] = mapped_column(String(20), default="", server_default="", nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    snippet: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    price_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    price_currency: Mapped[str] = mapped_column(String(10), default="", server_default="", nullable=False)
    contact_name: Mapped[str] = mapped_column(String(200), default="", server_default="", nullable=False)
    contact_title: Mapped[str] = mapped_column(String(200), default="", server_default="", nullable=False)
    contact_email: Mapped[str] = mapped_column(String(320), default="", server_default="", nullable=False)
    contact_phone: Mapped[str] = mapped_column(String(80), default="", server_default="", nullable=False)
    contact_url: Mapped[str] = mapped_column(String(1000), default="", server_default="", nullable=False)
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True, nullable=False
    )
    seen_count: Mapped[int] = mapped_column(Integer, default=1, server_default="1", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="new", server_default="new", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
