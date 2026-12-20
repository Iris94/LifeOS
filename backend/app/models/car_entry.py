from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class CarEntry(Base):
    """One dated row in the car's table: an odometer reading, a note, or
    a performed service.

    ``mileage`` rows carry the odometer value (the chart and the weekly
    job read only those); ``note`` rows are the user's opinion/text about
    the car; ``service`` rows log a done small/big service (mileage at
    the service is optional). GPS trips (later) will write mileage rows
    the same way."""

    __tablename__ = "car_entries"
    __table_args__ = (
        CheckConstraint("kind IN ('mileage', 'note', 'service')", name="ck_car_entries_kind"),
        CheckConstraint(
            "(kind = 'mileage' AND mileage_km IS NOT NULL) "
            "OR (kind = 'note' AND mileage_km IS NULL) "
            "OR (kind = 'service')",
            name="ck_car_entries_mileage",
        ),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    vehicle_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("car_vehicles.id", ondelete="CASCADE"), index=True, nullable=False
    )
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    mileage_km: Mapped[int | None] = mapped_column(Integer, nullable=True)
    text: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    occurred_on: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
