"""Car entries: allow 'service' kind (logged small/big services).

Revision ID: 0020_car_entry_service_kind
Revises: 0019_vehicle_next_service
Create Date: 2026-12-20

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0020_car_entry_service_kind"
down_revision: Union[str, None] = "0019_vehicle_next_service"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint("ck_car_entries_kind", "car_entries", type_="check")
    op.drop_constraint("ck_car_entries_mileage", "car_entries", type_="check")
    op.create_check_constraint(
        "ck_car_entries_kind",
        "car_entries",
        "kind IN ('mileage', 'note', 'service')",
    )
    op.create_check_constraint(
        "ck_car_entries_mileage",
        "car_entries",
        "(kind = 'mileage' AND mileage_km IS NOT NULL) "
        "OR (kind = 'note' AND mileage_km IS NULL) "
        "OR (kind = 'service')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_car_entries_mileage", "car_entries", type_="check")
    op.drop_constraint("ck_car_entries_kind", "car_entries", type_="check")
    op.create_check_constraint(
        "ck_car_entries_kind",
        "car_entries",
        "kind IN ('mileage', 'note')",
    )
    op.create_check_constraint(
        "ck_car_entries_mileage",
        "car_entries",
        "(kind = 'mileage' AND mileage_km IS NOT NULL) "
        "OR (kind = 'note' AND mileage_km IS NULL)",
    )
