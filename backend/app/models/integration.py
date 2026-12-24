from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Integration(Base):
    """A connected outside service, one row per kind. The secret is stored
    Fernet-encrypted, like provider API keys, and never leaves the API."""

    __tablename__ = "integrations"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('github', 'exa', 'tavily', 'groq')", name="ck_integrations_kind"
        ),
        CheckConstraint(
            "status IN ('untested', 'ok', 'error')", name="ck_integrations_status"
        ),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    kind: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    secret_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    config: Mapped[dict] = mapped_column(
        JSONB, default=dict, server_default=text("'{}'::jsonb"), nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(20), default="untested", server_default="untested", nullable=False
    )
    last_error: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    last_tested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
