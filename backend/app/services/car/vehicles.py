"""Car domain services: the vehicle row and its dated entries.

The same methods back the API (user forms) and will back proposal applies
later — agents never write entries directly."""

from datetime import date
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.car_entry import CarEntry
from app.models.car_vehicle import CarVehicle
from app.models.schemas import CarEntryCreate, VehicleCreate, VehicleUpdate
from app.services.car.errors import CarNotFoundError, CarValidationError


async def get_vehicle(session: AsyncSession, vehicle_id: UUID) -> CarVehicle:
    vehicle = await session.get(CarVehicle, vehicle_id)
    if vehicle is None:
        raise CarNotFoundError("Vehicle not found")
    return vehicle


async def list_vehicles(session: AsyncSession) -> list[CarVehicle]:
    result = await session.execute(select(CarVehicle).order_by(CarVehicle.created_at))
    return list(result.scalars().all())


async def create_vehicle(
    session: AsyncSession, payload: VehicleCreate, *, today: date
) -> CarVehicle:
    vehicle = CarVehicle(**payload.model_dump())
    session.add(vehicle)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise CarValidationError("A vehicle with this VIN already exists") from exc
    await session.refresh(vehicle)
    if vehicle.initial_mileage_km is not None:
        # The starting odometer reading is the chart's first point.
        session.add(
            CarEntry(
                vehicle_id=vehicle.id,
                kind="mileage",
                mileage_km=vehicle.initial_mileage_km,
                text="Initial mileage",
                occurred_on=vehicle.purchase_date or today,
            )
        )
        await session.commit()
        await session.refresh(vehicle)
    return vehicle


async def update_vehicle(
    session: AsyncSession, vehicle_id: UUID, payload: VehicleUpdate
) -> CarVehicle:
    vehicle = await get_vehicle(session, vehicle_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(vehicle, field, value)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise CarValidationError("A vehicle with this VIN already exists") from exc
    await session.refresh(vehicle)
    return vehicle


async def delete_vehicle(session: AsyncSession, vehicle_id: UUID) -> None:
    vehicle = await get_vehicle(session, vehicle_id)
    await session.delete(vehicle)
    await session.commit()


async def list_entries(session: AsyncSession, vehicle_id: UUID) -> list[CarEntry]:
    await get_vehicle(session, vehicle_id)
    result = await session.execute(
        select(CarEntry)
        .where(CarEntry.vehicle_id == vehicle_id)
        .order_by(CarEntry.occurred_on, CarEntry.created_at)
    )
    return list(result.scalars().all())


async def create_entry(
    session: AsyncSession, vehicle_id: UUID, payload: CarEntryCreate
) -> CarEntry:
    await get_vehicle(session, vehicle_id)
    entry = CarEntry(vehicle_id=vehicle_id, **payload.model_dump())
    session.add(entry)
    await session.commit()
    await session.refresh(entry)
    from app.services import inbox

    await inbox.emit(
        session,
        domain="car",
        origin_domain="car",
        source_table="car_entries",
        source_id=str(entry.id),
        kind="car_entry",
        payload={
            "kind": entry.kind,
            "mileage_km": entry.mileage_km,
            "occurred_on": str(entry.occurred_on),
            "text": (entry.text or "")[:300],
        },
    )
    return entry


async def delete_entry(session: AsyncSession, entry_id: UUID) -> None:
    entry = await session.get(CarEntry, entry_id)
    if entry is None:
        raise CarNotFoundError("Entry not found")
    await session.delete(entry)
    await session.commit()
