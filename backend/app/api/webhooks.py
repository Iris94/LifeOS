import secrets

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.models.schemas import CarLocationPingRequest, SmsWebhookRequest
from app.services.car.errors import CarNotFoundError, CarValidationError
from app.services.car.trips import ingest_ping
from app.services.finances.ingest import ingest_sms

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


def _require_webhook_key(provided: str | None, expected: str, label: str) -> None:
    if not expected:
        raise HTTPException(status_code=503, detail=f"{label} webhook is not configured")
    if provided is None or not secrets.compare_digest(provided, expected):
        raise HTTPException(status_code=401, detail="Invalid API key")


@router.post("/sms")
async def sms_webhook(
    payload: SmsWebhookRequest,
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    session: AsyncSession = Depends(get_db),
) -> dict:
    _require_webhook_key(x_api_key, get_settings().sms_webhook_key, "SMS")
    result = await ingest_sms(
        session,
        sender=payload.sender,
        raw_text=payload.raw_text,
    )
    return {"status": result["outcome"], "transaction_id": result.get("transaction_id")}


@router.post("/car-location")
async def car_location_webhook(
    payload: CarLocationPingRequest,
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    session: AsyncSession = Depends(get_db),
) -> dict:
    """One GPS sample from MacroDroid while a possible trip is running.

    Vehicle-like trips of at least 1 km are auto-written as mileage
    entries (undo = delete the entry, as with manual entries)."""
    _require_webhook_key(x_api_key, get_settings().car_webhook_key, "Car location")
    try:
        ping, recorded_trips = await ingest_ping(session, payload)
    except CarNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except CarValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "status": "ok",
        "ping_id": str(ping.id),
        "trips_recorded": len(recorded_trips),
        "entry_ids": [str(trip.entry_id) for trip in recorded_trips if trip.entry_id],
    }
