"""Vehicles: next small-service odometer (next_service_km).

Revision ID: 0019_vehicle_next_service
Revises: 0018_agent_domain_unique
Create Date: 2026-12-20

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0019_vehicle_next_service"
down_revision: Union[str, None] = "0018_agent_domain_unique"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "car_vehicles",
        sa.Column("next_service_km", sa.Integer(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("car_vehicles", "next_service_km")
