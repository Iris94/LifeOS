"""Finances rebuilt around one table (docs/FINANCES_SPEC.md, phase 3).

Transactions get kind, status, notes and the monthly link; categories
belong to a main type instead of a chart group; ``subscriptions`` becomes
``finance_monthly_items``. Existing transactions are kept. The migration
stops, changing nothing, if it finds data it has no place for.

``finance_settings`` is no longer used by the code but is left in place.

Revision ID: 0007_finances_monthly
Revises: 0006_finances
Create Date: 2026-12-17

"""

from typing import Sequence, Union
from uuid import uuid4

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0007_finances_monthly"
down_revision: Union[str, None] = "0006_finances"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

UUID = postgresql.UUID(as_uuid=True)

CATEGORIES = (
    ("expense", "Food & Drinks"),
    ("expense", "Groceries"),
    ("expense", "Fuel"),
    ("expense", "Home & Bills"),
    ("expense", "Health"),
    ("expense", "Entertainment"),
    ("expense", "Shopping"),
    ("income", "Salary"),
    ("income", "Side hustle"),
    ("income", "Loan"),
)


def _stop_if_any(query: str, message: str) -> None:
    if op.get_bind().execute(sa.text(query)).scalar():
        raise RuntimeError(message)


def _proposal_kinds(*kinds: str) -> None:
    op.drop_constraint("ck_agent_proposals_kind", "agent_proposals", type_="check")
    allowed = ", ".join(f"'{kind}'" for kind in kinds)
    op.create_check_constraint("ck_agent_proposals_kind", "agent_proposals", f"kind IN ({allowed})")


def upgrade() -> None:
    _stop_if_any("SELECT count(*) FROM subscriptions", "subscriptions is not empty")
    _stop_if_any("SELECT count(*) FROM subscription_cycles", "subscription_cycles is not empty")
    _stop_if_any(
        "SELECT count(*) FROM transactions WHERE type = 'atm_withdrawal' OR amount_bam <= 0",
        "transactions holds withdrawals or amounts that are not positive",
    )

    # Categories: keep the rows whose name survives, so their links do too.
    op.drop_constraint("ck_finance_categories_group", "finance_categories", type_="check")
    op.drop_constraint("uq_finance_categories_name", "finance_categories", type_="unique")
    op.add_column("finance_categories", sa.Column("type", sa.String(length=20), nullable=True))
    for type_, name in CATEGORIES:
        values = {"type": type_, "name": name}
        updated = op.get_bind().execute(
            sa.text("UPDATE finance_categories SET type = :type WHERE name = :name"), values
        )
        if updated.rowcount == 0:
            op.get_bind().execute(
                sa.text(
                    'INSERT INTO finance_categories (id, type, name, "group")'
                    " VALUES (:id, :type, :name, 'other')"
                ),
                {"id": uuid4(), **values},
            )
    op.execute("DELETE FROM finance_categories WHERE type IS NULL")
    op.alter_column("finance_categories", "type", nullable=False)
    op.drop_column("finance_categories", "group")
    op.drop_column("finance_categories", "merchant_keywords")
    op.drop_column("finance_categories", "is_system")
    op.create_check_constraint(
        "ck_finance_categories_type", "finance_categories", "type IN ('income', 'expense')"
    )
    op.create_unique_constraint(
        "uq_finance_categories_type_name", "finance_categories", ["type", "name"]
    )

    op.create_table(
        "finance_monthly_items",
        sa.Column("id", UUID, nullable=False),
        sa.Column("type", sa.String(length=20), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("amount_bam", sa.Numeric(10, 2), nullable=False),
        sa.Column("day", sa.Integer(), nullable=False),
        sa.Column("generated_through", sa.String(length=7), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("type IN ('income', 'expense')", name="ck_finance_monthly_items_type"),
        sa.CheckConstraint("kind IN ('subscription', 'recurring')", name="ck_finance_monthly_items_kind"),
        sa.CheckConstraint("day BETWEEN 1 AND 31", name="ck_finance_monthly_items_day"),
        sa.CheckConstraint("amount_bam > 0", name="ck_finance_monthly_items_amount"),
        sa.PrimaryKeyConstraint("id"),
    )

    op.drop_column("transactions", "subscription_cycle_id")
    op.drop_column("transactions", "subscription_id")
    op.drop_table("subscription_cycles")
    op.drop_table("subscriptions")

    op.alter_column("transactions", "merchant", new_column_name="title")
    op.add_column("transactions", sa.Column("kind", sa.String(length=20), nullable=True))
    op.add_column(
        "transactions",
        sa.Column("status", sa.String(length=20), server_default="completed", nullable=False),
    )
    op.add_column("transactions", sa.Column("notes", sa.Text(), server_default="", nullable=False))
    op.add_column(
        "transactions",
        sa.Column("category_locked", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column("transactions", sa.Column("monthly_id", UUID, nullable=True))
    op.add_column("transactions", sa.Column("period_month", sa.String(length=7), nullable=True))
    op.add_column("transactions", sa.Column("closes_month", sa.String(length=7), nullable=True))
    op.drop_constraint("ck_transactions_type", "transactions", type_="check")
    op.drop_constraint("ck_transactions_source", "transactions", type_="check")
    for name, condition in (
        ("type", "type IN ('income', 'expense', 'savings')"),
        ("kind", "kind IS NULL OR kind IN ('subscription', 'recurring', 'planned')"),
        ("status", "status IN ('expected', 'completed', 'skipped')"),
        ("source", "source IN ('manual', 'sms', 'system')"),
        ("amount", "type = 'savings' OR amount_bam > 0"),
        (
            "monthly",
            "(monthly_id IS NOT NULL) = COALESCE(kind IN ('subscription', 'recurring'), false)"
            " AND (monthly_id IS NULL) = (period_month IS NULL)",
        ),
    ):
        op.create_check_constraint(f"ck_transactions_{name}", "transactions", condition)
    op.create_foreign_key(
        "fk_transactions_monthly_id", "transactions", "finance_monthly_items", ["monthly_id"], ["id"]
    )
    # Also serves lookups by monthly_id alone.
    op.create_unique_constraint(
        "uq_transactions_monthly_period", "transactions", ["monthly_id", "period_month"]
    )
    op.create_unique_constraint("uq_transactions_closes_month", "transactions", ["closes_month"])
    op.create_index("ix_transactions_status", "transactions", ["status"])

    _proposal_kinds("workout_create", "workout_update", "question", "finance_question")


def downgrade() -> None:
    # The old schema cannot hold these, and dropping them would lose money facts.
    _stop_if_any("SELECT count(*) FROM finance_monthly_items", "finance_monthly_items is not empty")
    _stop_if_any(
        "SELECT count(*) FROM transactions WHERE type = 'savings' OR status <> 'completed'"
        " OR notes <> ''",
        "transactions holds rows the old schema cannot represent",
    )
    _stop_if_any(
        "SELECT count(*) FROM agent_proposals WHERE kind = 'finance_question'",
        "agent_proposals holds finance questions",
    )
    _stop_if_any(
        "SELECT count(*) FROM (SELECT name FROM finance_categories GROUP BY name HAVING count(*) > 1) d",
        "finance_categories holds the same name under both types",
    )
    _proposal_kinds("workout_create", "workout_update", "question")

    op.drop_index("ix_transactions_status", table_name="transactions")
    op.drop_constraint("uq_transactions_closes_month", "transactions", type_="unique")
    op.drop_constraint("uq_transactions_monthly_period", "transactions", type_="unique")
    op.drop_constraint("fk_transactions_monthly_id", "transactions", type_="foreignkey")
    for name in ("monthly", "amount", "source", "status", "kind", "type"):
        op.drop_constraint(f"ck_transactions_{name}", "transactions", type_="check")
    for column in (
        "closes_month", "period_month", "monthly_id", "category_locked", "notes", "status", "kind",
    ):
        op.drop_column("transactions", column)
    op.alter_column("transactions", "title", new_column_name="merchant")
    op.create_check_constraint(
        "ck_transactions_type", "transactions", "type IN ('expense', 'income', 'atm_withdrawal')"
    )
    op.create_check_constraint("ck_transactions_source", "transactions", "source IN ('sms', 'manual')")
    op.drop_table("finance_monthly_items")

    op.drop_constraint("uq_finance_categories_type_name", "finance_categories", type_="unique")
    op.drop_constraint("ck_finance_categories_type", "finance_categories", type_="check")
    op.add_column(
        "finance_categories",
        sa.Column("is_system", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column(
        "finance_categories",
        sa.Column(
            "merchant_keywords", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False
        ),
    )
    op.add_column(
        "finance_categories",
        sa.Column("group", sa.String(length=30), server_default="other", nullable=False),
    )
    op.execute("UPDATE finance_categories SET \"group\" = 'income' WHERE type = 'income'")
    op.alter_column("finance_categories", "group", server_default=None)
    op.drop_column("finance_categories", "type")
    op.create_check_constraint(
        "ck_finance_categories_group",
        "finance_categories",
        "\"group\" IN ('essential', 'subscriptions', 'lifestyle', 'cash', 'income', 'other')",
    )
    op.create_unique_constraint("uq_finance_categories_name", "finance_categories", ["name"])

    op.create_table(
        "subscriptions",
        sa.Column("id", UUID, nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("merchant_keywords", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("expected_amount_bam", sa.Numeric(10, 2), nullable=True),
        sa.Column("billing_day", sa.Integer(), nullable=True),
        sa.Column("category_id", UUID, nullable=True),
        sa.Column("last_paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_due_date", sa.Date(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("billing_day IS NULL OR (billing_day BETWEEN 1 AND 31)", name="ck_subscriptions_billing_day"),
        sa.ForeignKeyConstraint(["category_id"], ["finance_categories.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "subscription_cycles",
        sa.Column("id", UUID, nullable=False),
        sa.Column("subscription_id", UUID, nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("period_month", sa.String(length=7), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="expected", nullable=False),
        sa.Column("transaction_id", UUID, nullable=True),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("amount_paid_bam", sa.Numeric(10, 2), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('expected', 'paid', 'missed', 'skipped')", name="ck_subscription_cycles_status"),
        sa.ForeignKeyConstraint(["subscription_id"], ["subscriptions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("subscription_id", "period_month", name="uq_subscription_cycles_period"),
    )
    op.create_index("ix_subscription_cycles_subscription_id", "subscription_cycles", ["subscription_id"])
    op.create_index("ix_subscription_cycles_due_date", "subscription_cycles", ["due_date"])
    for column, table in (("subscription_id", "subscriptions"), ("subscription_cycle_id", "subscription_cycles")):
        op.add_column("transactions", sa.Column(column, UUID, nullable=True))
        op.create_foreign_key(
            f"transactions_{column}_fkey", "transactions", table, [column], ["id"], ondelete="SET NULL"
        )
    op.create_index("ix_transactions_subscription_id", "transactions", ["subscription_id"])
