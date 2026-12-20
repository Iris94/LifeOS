"""Car GPS trips: location pings and detected trip summaries.

Revision ID: 0021_car_gps_trips
Revises: 0020_car_entry_service_kind
Create Date: 2026-12-20

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0021_car_gps_trips"
down_revision: Union[str, None] = "0020_car_entry_service_kind"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "car_location_pings",
        sa.Column("id", sa.dialects.postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("vehicle_id", sa.dialects.postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("lat", sa.Float(), nullable=False),
        sa.Column("lon", sa.Float(), nullable=False),
        sa.Column("accuracy_m", sa.Float(), nullable=True),
        sa.Column("speed_mps", sa.Float(), nullable=True),
        sa.Column("activity", sa.String(length=40), nullable=False, server_default=""),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["vehicle_id"], ["car_vehicles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("vehicle_id", "recorded_at", "lat", "lon", name="uq_car_pings_dedupe"),
    )
    op.create_index(
        "ix_car_location_pings_vehicle_id", "car_location_pings", ["vehicle_id"]
    )
    op.create_index(
        "ix_car_location_pings_recorded_at", "car_location_pings", ["recorded_at"]
    )
    op.create_table(
        "car_trips",
        sa.Column("id", sa.dialects.postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("vehicle_id", sa.dialects.postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("distance_m", sa.Float(), nullable=False),
        sa.Column("start_lat", sa.Float(), nullable=False),
        sa.Column("start_lon", sa.Float(), nullable=False),
        sa.Column("end_lat", sa.Float(), nullable=False),
        sa.Column("end_lon", sa.Float(), nullable=False),
        sa.Column("ping_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("entry_id", sa.dialects.postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("note", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["entry_id"], ["car_entries.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["vehicle_id"], ["car_vehicles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("vehicle_id", "started_at", "ended_at", name="uq_car_trips_window"),
    )
    op.create_index("ix_car_trips_vehicle_id", "car_trips", ["vehicle_id"])


def downgrade() -> None:
    op.drop_table("car_trips")
    op.drop_table("car_location_pings")
