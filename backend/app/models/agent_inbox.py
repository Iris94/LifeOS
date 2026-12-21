from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, String, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class AgentInbox(Base):
    """Latest facts waiting for a domain agent (live-context inbox).

    Domain services emit one row per (target domain, source entity,
    kind) the moment an entry is created/updated — before any cron job
    synthesises it into the domain document. Chat turns and review
    assemblers read unconsumed rows first; a successful review marks
    its domain's rows consumed. ``origin_domain`` is the domain the
    entity belongs to (its primary domain), so assemblers can label
    foreign facts instead of blending them into the domain's own text.
    """

    __tablename__ = "agent_inbox"
    __table_args__ = (
        UniqueConstraint(
            "domain", "source_table", "source_id", "kind",
            name="uq_agent_inbox_source",
        ),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    domain: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    origin_domain: Mapped[str | None] = mapped_column(String(50), nullable=True)
    source_table: Mapped[str] = mapped_column(String(80), nullable=False)
    source_id: Mapped[str] = mapped_column(String(80), nullable=False)
    kind: Mapped[str] = mapped_column(String(50), nullable=False)
    payload: Mapped[dict] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
