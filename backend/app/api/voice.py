import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.schemas import VoiceSpeakRequest, VoiceTranscriptOut
from app.services import voice_stt, voice_tts
from app.services.integrations.store import IntegrationError

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/voice", tags=["voice"])


@router.post("/transcribe", response_model=VoiceTranscriptOut)
async def transcribe(request: Request, session: AsyncSession = Depends(get_db)) -> dict:
    """One spoken utterance as text. The request body is the WAV itself."""
    if request.headers.get("content-type", "").split(";")[0].strip() != "audio/wav":
        raise HTTPException(status_code=415, detail="Send the recording as audio/wav")
    audio = bytearray()
    async for chunk in request.stream():
        audio += chunk
        if len(audio) > voice_stt.MAX_AUDIO_BYTES:
            raise HTTPException(status_code=413, detail="The recording is too long")
    if not audio:
        raise HTTPException(status_code=422, detail="The recording is empty")
    try:
        return {"text": await voice_stt.transcribe(session, bytes(audio))}
    except voice_stt.NotConnected as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except voice_stt.LimitReached as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    except IntegrationError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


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
