from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class FinanceCategory(Base):
    """A category of one main type (Groceries is an expense, Salary an
    income). Categories are rows: the first ten are seeded by migration
    0007, the finance agent or the user's answer on the Overview adds more."""

    __tablename__ = "finance_categories"
    __table_args__ = (
        CheckConstraint("type IN ('income', 'expense')", name="ck_finance_categories_type"),
        UniqueConstraint("type", "name", name="uq_finance_categories_type_name"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    type: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
