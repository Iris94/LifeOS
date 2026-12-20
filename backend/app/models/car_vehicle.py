from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import Date, DateTime, Integer, String, func
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class CarVehicle(Base):
    """The user's car (one for now; the table allows more later).

    Summary fields (make/model/year/engine/fuel/...) come from the NHTSA
    catalog search or a one-off VIN decode at entry time; only those fields
    are kept. ``body_type`` is a coarse class used for the silhouette:
    sedan, hatchback, suv, coupe, pickup, van, wagon, convertible."""

    __tablename__ = "car_vehicles"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    make: Mapped[str] = mapped_column(String(100), nullable=False)
    model: Mapped[str] = mapped_column(String(100), nullable=False)
    year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    body_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    engine: Mapped[str | None] = mapped_column(String(100), nullable=True)
    fuel_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    transmission: Mapped[str | None] = mapped_column(String(50), nullable=True)
    drivetrain: Mapped[str | None] = mapped_column(String(50), nullable=True)
    vin: Mapped[str | None] = mapped_column(String(17), unique=True, nullable=True)
    plates: Mapped[str | None] = mapped_column(String(20), nullable=True)
    purchase_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    registration_expires: Mapped[date | None] = mapped_column(Date, nullable=True)
    initial_mileage_km: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Odometer kilometre of the next small service (user-set; the big
    # service interval is a fixed 60,000 km computed in Python, not stored).
    next_service_km: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
