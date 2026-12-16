from datetime import datetime
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, String, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

AgentRole = Literal["orchestrator", "worker"]


class Agent(Base):
    """An agent as data: character/rules live in agents_specs/*.md, the row binds
    the spec to a provider, a model override and the tools it may use."""

    __tablename__ = "agents"
    __table_args__ = (
        CheckConstraint(
            "role IN ('orchestrator', 'worker')", name="ck_agents_role"
        ),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    slug: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    role: Mapped[str] = mapped_column(String(20), default="worker", server_default="worker", nullable=False)
    md_spec_path: Mapped[str] = mapped_column(String(500), nullable=False)
    provider_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("ai_providers.id", ondelete="RESTRICT"),
        index=True,
        nullable=True,
    )
    model_override: Mapped[str | None] = mapped_column(String(200), nullable=True)
    allowed_tools: Mapped[list] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb"), nullable=False
    )
    cron_schedule: Mapped[str | None] = mapped_column(String(100), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    provider: Mapped["AiProvider | None"] = relationship(back_populates="agents")
    runs: Mapped[list["AgentRun"]] = relationship(
        back_populates="agent", cascade="all, delete-orphan"
    )
    reports: Mapped[list["AgentReport"]] = relationship(
        back_populates="agent", cascade="all, delete-orphan"
    )
