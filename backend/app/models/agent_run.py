from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

RunTrigger = Literal["cron", "user", "neuro", "webhook"]
RunStatus = Literal["queued", "running", "done", "failed"]


class AgentRun(Base):
    """One execution of an agent. Every LLM call is logged here with its
    token usage so spend stays visible (spec 5.4)."""

    __tablename__ = "agent_runs"
    __table_args__ = (
        CheckConstraint(
            "triggered_by IN ('cron', 'user', 'neuro', 'webhook')",
            name="ck_agent_runs_triggered_by",
        ),
        CheckConstraint(
            "status IN ('queued', 'running', 'done', 'failed')",
            name="ck_agent_runs_status",
        ),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    agent_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("agents.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    triggered_by: Mapped[str] = mapped_column(String(20), nullable=False)
    parent_run_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("agent_runs.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    status: Mapped[str] = mapped_column(
        String(20), default="queued", server_default="queued", nullable=False
    )
    input_data: Mapped[dict] = mapped_column(
        "input", JSONB, default=dict, server_default=text("'{}'::jsonb"), nullable=False
    )
    output_data: Mapped[dict | None] = mapped_column("output", JSONB, nullable=True)
    tokens_in: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tokens_out: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cost_estimate: Mapped[Decimal | None] = mapped_column(Numeric(12, 6), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    agent: Mapped["Agent"] = relationship(back_populates="runs")
    parent_run: Mapped["AgentRun | None"] = relationship(
        back_populates="child_runs", remote_side=[id]
    )
    child_runs: Mapped[list["AgentRun"]] = relationship(back_populates="parent_run")
    reports: Mapped[list["AgentReport"]] = relationship(back_populates="run")
