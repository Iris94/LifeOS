from sqlalchemy import Boolean, CheckConstraint, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class FinanceDomainLink(Base):
    """Whether a domain is connected to Finances (one row per domain).

    Connected domains show the finance-entry form and their expenses get
    their own group in the month charts. Disconnecting only hides that;
    existing rows keep their domain tag and stay in the totals."""

    __tablename__ = "finance_domain_links"
    __table_args__ = (
        CheckConstraint(
            "domain IN ('body', 'goals', 'car', 'schedule')",
            name="ck_finance_domain_links_domain",
        ),
    )

    domain: Mapped[str] = mapped_column(String(20), primary_key=True)
    connected: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)
