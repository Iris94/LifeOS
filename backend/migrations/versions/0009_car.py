"""Car domain: vehicles and their dated entries.

One vehicle row (summary fields from the NHTSA catalog / a one-off VIN
decode, plus the user's own purchase/registration data) and an entries
table (odometer readings and notes) that the mileage chart and the
weekly job read.

Revision ID: 0009_car
Revises: 0008_agent_color
Create Date: 2026-12-18

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0009_car"
down_revision: Union[str, None] = "0008_agent_color"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "car_vehicles",
        sa.Column("id", sa.dialects.postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("make", sa.String(length=100), nullable=False),
        sa.Column("model", sa.String(length=100), nullable=False),
        sa.Column("year", sa.Integer(), nullable=True),
        sa.Column("body_type", sa.String(length=50), nullable=True),
        sa.Column("engine", sa.String(length=100), nullable=True),
        sa.Column("fuel_type", sa.String(length=50), nullable=True),
        sa.Column("transmission", sa.String(length=50), nullable=True),
        sa.Column("drivetrain", sa.String(length=50), nullable=True),
        sa.Column("vin", sa.String(length=17), nullable=True, unique=True),
        sa.Column("plates", sa.String(length=20), nullable=True),
        sa.Column("purchase_date", sa.Date(), nullable=True),
        sa.Column("registration_expires", sa.Date(), nullable=True),
        sa.Column("initial_mileage_km", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_table(
        "car_entries",
        sa.Column("id", sa.dialects.postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "vehicle_id",
            sa.dialects.postgresql.UUID(as_uuid=True),
            sa.ForeignKey("car_vehicles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("mileage_km", sa.Integer(), nullable=True),
        sa.Column("text", sa.Text(), server_default="", nullable=False),
        sa.Column("occurred_on", sa.Date(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("kind IN ('mileage', 'note')", name="ck_car_entries_kind"),
        sa.CheckConstraint(
            "(kind = 'mileage' AND mileage_km IS NOT NULL) "
            "OR (kind = 'note' AND mileage_km IS NULL)",
            name="ck_car_entries_mileage",
        ),
    )
    op.create_index("ix_car_entries_vehicle_id", "car_entries", ["vehicle_id"])
    op.create_index("ix_car_entries_occurred_on", "car_entries", ["occurred_on"])


def downgrade() -> None:
    op.drop_table("car_entries")
    op.drop_table("car_vehicles")
