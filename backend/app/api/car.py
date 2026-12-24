from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.errors import raise_service_error
from app.core.database import get_db
from app.models.schemas import (
    CarEntryCreate,
    CarEntryOut,
    MileagePointsOut,
    PaginatedCarEntries,
    VehicleCreate,
    VehicleOut,
    VehicleUpdate,
    VinDecodeOut,
)
from app.services.car import catalog
from app.services.car.errors import CarCatalogError, CarNotFoundError, CarValidationError
from app.services.car.reviews import find_car_agent
from app.services.car.vehicles import get_vehicle
from app.services.finances.dates import local_today
from app.services.clarifications import maybe_clarification
from app.services.car.vehicles import (
    create_entry,
    create_vehicle,
    delete_entry,
    delete_vehicle,
    list_entries,
    list_entries_page,
    list_vehicles,
    mileage_points,
    update_vehicle,
)

router = APIRouter(prefix="/car", tags=["car"])


def _raise_service_error(exc: Exception) -> None:
    raise_service_error(
        exc, not_found_error=CarNotFoundError, validation_error=CarValidationError
    )


@router.get("/catalog/makes", response_model=list[str])
async def list_makes() -> list[str]:
    try:
        return await catalog.list_makes()
    except CarCatalogError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/catalog/models", response_model=list[str])
async def list_models(make: str = Query(min_length=1, max_length=100)) -> list[str]:
    try:
        return await catalog.list_models(make)
    except CarCatalogError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/catalog/vin/{vin}", response_model=VinDecodeOut)
async def decode_vin(vin: str) -> VinDecodeOut:
    cleaned = vin.strip().upper()
    if len(cleaned) != 17:
        raise HTTPException(status_code=422, detail="VIN must be 17 characters")
    try:
        return VinDecodeOut(**await catalog.decode_vin(cleaned))
    except CarCatalogError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/vehicles", response_model=list[VehicleOut])
async def get_vehicles(session: AsyncSession = Depends(get_db)) -> list:
    return await list_vehicles(session)


@router.post("/vehicles", response_model=VehicleOut, status_code=201)
async def post_vehicle(
    payload: VehicleCreate, session: AsyncSession = Depends(get_db)
) -> object:
    try:
        return await create_vehicle(session, payload, today=local_today())
    except (CarNotFoundError, CarValidationError) as exc:
        _raise_service_error(exc)
        raise  # pragma: no cover


@router.patch("/vehicles/{vehicle_id}", response_model=VehicleOut)
async def patch_vehicle(
    vehicle_id: UUID, payload: VehicleUpdate, session: AsyncSession = Depends(get_db)
) -> object:
    try:
        return await update_vehicle(session, vehicle_id, payload)
    except (CarNotFoundError, CarValidationError) as exc:
        _raise_service_error(exc)
        raise  # pragma: no cover


@router.delete("/vehicles/{vehicle_id}", status_code=204)
async def remove_vehicle(
    vehicle_id: UUID, session: AsyncSession = Depends(get_db)
) -> Response:
    try:
        await delete_vehicle(session, vehicle_id)
    except CarNotFoundError as exc:
        _raise_service_error(exc)
    return Response(status_code=204)


@router.get("/vehicles/{vehicle_id}/entries/paged", response_model=PaginatedCarEntries)
async def get_entries_paged(
    vehicle_id: UUID,
    limit: int = Query(10, ge=1, le=100),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_db),
) -> dict:
    try:
        items, total = await list_entries_page(session, vehicle_id, limit, offset)
        return {"items": items, "total": total}
    except CarNotFoundError as exc:
        _raise_service_error(exc)
        raise  # pragma: no cover


@router.get("/vehicles/{vehicle_id}/mileage-points", response_model=MileagePointsOut)
async def get_mileage_points(
    vehicle_id: UUID, session: AsyncSession = Depends(get_db)
) -> dict:
    try:
        return await mileage_points(session, vehicle_id)
    except CarNotFoundError as exc:
        _raise_service_error(exc)
        raise  # pragma: no cover


@router.get("/vehicles/{vehicle_id}/entries", response_model=list[CarEntryOut])
async def get_entries(
    vehicle_id: UUID, session: AsyncSession = Depends(get_db)
) -> list:
    try:
        return await list_entries(session, vehicle_id)
    except CarNotFoundError as exc:
        _raise_service_error(exc)
        raise  # pragma: no cover


@router.post("/vehicles/{vehicle_id}/entries", response_model=CarEntryOut, status_code=201)
async def post_entry(
    vehicle_id: UUID, payload: CarEntryCreate, session: AsyncSession = Depends(get_db)
) -> object:
    try:
        entry = await create_entry(session, vehicle_id, payload)
        if payload.kind == "note":
            vehicle = await get_vehicle(session, vehicle_id)
            entry.clarification = await maybe_clarification(
                session,
                await find_car_agent(session),
                domain="car",
                title="Car note",
                context={
                    "kind": "car_note",
                    "vehicle": f"{vehicle.make} {vehicle.model}",
                    "occurred_on": str(payload.occurred_on),
                },
                user_text=payload.text,
            )
        return entry
    except CarNotFoundError as exc:
        _raise_service_error(exc)
        raise  # pragma: no cover


@router.delete("/entries/{entry_id}", status_code=204)
async def remove_entry(
    entry_id: UUID, session: AsyncSession = Depends(get_db)
) -> Response:
    try:
        await delete_entry(session, entry_id)
    except CarNotFoundError as exc:
        _raise_service_error(exc)
    return Response(status_code=204)
