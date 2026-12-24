"""Speech to text: one recorded utterance in, English text out.

The browser only records (``frontend/src/hooks/useVoiceInput.ts``), so voice
input does not depend on any browser's own speech recognition. Groq runs
Whisper; its key is an integration (Settings, Integrations). The recording is
passed on and never stored here."""

import logging

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.integrations import store
from app.services.integrations.store import IntegrationError

logger = logging.getLogger(__name__)

KIND = "groq"
API_URL = "https://api.groq.com/openai/v1"
MODEL = "whisper-large-v3"
LANGUAGE = "en"
# Spelling hints for words Whisper cannot know (at most 224 tokens).
PROMPT = "Neuro, LifeOS, GitHub, Supabase, FastAPI, push day, bench press, KM."
# Two minutes of 16 kHz mono WAV are 3.8 MB.
MAX_AUDIO_BYTES = 5 * 1024 * 1024
# Whisper invents words for noise; these are its own limits for "no speech".
NO_SPEECH_PROB = 0.6
MIN_LOGPROB = -1.0


class NotConnected(IntegrationError):
    """No Groq key is saved."""


class LimitReached(IntegrationError):
    """Today's recordings, or Groq's own limit, are used up."""


async def transcribe(session: AsyncSession, audio: bytes) -> str:
    """The words in a WAV recording; empty when nobody spoke."""
    secret = await store.get_secret(session, KIND)
    if secret is None:
        raise NotConnected("Voice input needs a Groq key. Add it in Settings, Integrations")
    if not await store.count_use(session, KIND):
        raise LimitReached("Today's voice recordings are used up. Type instead")
    try:
        response = await _request(
            "POST",
            "/audio/transcriptions",
            secret,
            files={"file": ("speech.wav", audio, "audio/wav")},
            data={
                "model": MODEL,
                "language": LANGUAGE,
                "prompt": PROMPT,
                "response_format": "verbose_json",
                "temperature": "0",
            },
        )
        text = _spoken_text(response)
    except IntegrationError as exc:
        # A full limit passes by itself, so the connection itself is fine.
        if not isinstance(exc, LimitReached):
            await store.mark(session, KIND, str(exc))
        raise
    await store.mark(session, KIND)
    return text


async def check_key(secret: str) -> None:
    """Raises IntegrationError unless the key works. Uses no recording."""
    await _request("GET", f"/models/{MODEL}", secret)


def _spoken_text(response: httpx.Response) -> str:
    try:
        body = response.json()
        segments = body.get("segments")
        if segments is None:
            return str(body.get("text") or "").strip()
        return "".join(
            str(segment.get("text") or "")
            for segment in segments
            if not (
                (segment.get("no_speech_prob") or 0) > NO_SPEECH_PROB
                and (segment.get("avg_logprob") or 0) < MIN_LOGPROB
            )
        ).strip()
    except (ValueError, AttributeError, TypeError) as exc:
        raise IntegrationError("Groq sent an unexpected answer") from exc


async def _request(method: str, path: str, secret: str, **kwargs) -> httpx.Response:
    try:
        async with _client() as client:
            response = await client.request(
                method, f"{API_URL}{path}", headers={"Authorization": f"Bearer {secret}"}, **kwargs
            )
    except httpx.HTTPError as exc:
        raise IntegrationError("Could not reach Groq") from exc
    if response.status_code in (401, 403):
        raise IntegrationError("Groq rejected the API key")
    if response.status_code == 429:
        raise LimitReached("The Groq limit is used up for now. Try again later")
    if response.is_error:
        logger.warning("Groq answered with HTTP %s", response.status_code)
        raise IntegrationError(f"Groq answered with HTTP {response.status_code}")
    return response


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=30.0)
