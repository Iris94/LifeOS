from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import Boolean, CheckConstraint, DateTime, String, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

CATEGORY_GROUPS = ("essential", "subscriptions", "lifestyle", "cash", "income", "other")


class FinanceCategory(Base):
    """A detailed spending category (e.g. Groceries, Coffee & Dining) that
    rolls up into one of the fixed chart groups. Detailed names are data,
    not code: manual entry and (later) approved agent proposals create
    them; groups stay a fixed enum so charts remain stable."""

    __tablename__ = "finance_categories"
    __table_args__ = (
        CheckConstraint(
            '"group" IN (\'essential\', \'subscriptions\', \'lifestyle\', \'cash\', \'income\', \'other\')',
            name="ck_finance_categories_group",
        ),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    group: Mapped[str] = mapped_column("group", String(30), nullable=False)
    merchant_keywords: Mapped[list] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb"), nullable=False
    )
    is_system: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
