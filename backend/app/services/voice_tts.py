"""Neuro's voice: one British neural voice, generated on the server.

Edge-TTS talks to Microsoft's free speech endpoint (no key, no quota
to manage here); the frontend falls back to the browser's own voices
whenever this is unreachable, so speech never depends on it. Results
are cached in memory by text hash — briefings are replayed, chat
replies are not.
"""

import edge_tts

# The one voice. British male, calm and dry — it matches Neuro's text.
VOICE = "en-GB-RyanNeural"

_cache: dict[str, bytes] = {}
_CACHE_MAX = 64


async def synthesize(text: str) -> bytes:
    """Spoken audio (mp3) for ``text`` in the one voice. Raises on failure."""
    key = text.strip()
    if key in _cache:
        return _cache[key]
    chunks: list[bytes] = []
    async for chunk in edge_tts.Communicate(key, VOICE).stream():
        if chunk["type"] == "audio":
            chunks.append(chunk["data"])
    audio = b"".join(chunks)
    if audio:
        if len(_cache) >= _CACHE_MAX:
            _cache.pop(next(iter(_cache)))
        _cache[key] = audio
    return audio
