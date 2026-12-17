import secrets

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.models.schemas import SmsWebhookRequest
from app.services.finances.ingest import ingest_sms

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


@router.post("/sms")
async def sms_webhook(
    payload: SmsWebhookRequest,
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    session: AsyncSession = Depends(get_db),
) -> dict:
    expected = get_settings().sms_webhook_key
    if not expected:
        raise HTTPException(status_code=503, detail="SMS webhook is not configured")
    if x_api_key is None or not secrets.compare_digest(x_api_key, expected):
        raise HTTPException(status_code=401, detail="Invalid API key")
    result = await ingest_sms(
        session,
        sender=payload.sender,
        raw_text=payload.raw_text,
        received_at=payload.received_at,
    )
    return {"status": result["outcome"], "transaction_id": result.get("transaction_id")}
