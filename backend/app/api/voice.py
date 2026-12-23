import logging

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from app.models.schemas import VoiceSpeakRequest
from app.services import voice_tts

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/voice", tags=["voice"])


@router.post("/speak")
async def speak(payload: VoiceSpeakRequest) -> Response:
    """One spoken reply/briefing as mp3. The frontend falls back to the
    browser's own voices whenever this fails, so errors are plain 502s
    with a safe message (never a silent hang)."""
    try:
        audio = await voice_tts.synthesize(payload.text)
    except Exception:
        logger.exception("Voice synthesis failed")
        raise HTTPException(status_code=502, detail="Voice is unavailable right now") from None
    if not audio:
        raise HTTPException(status_code=502, detail="Voice is unavailable right now")
    return Response(content=audio, media_type="audio/mpeg")
