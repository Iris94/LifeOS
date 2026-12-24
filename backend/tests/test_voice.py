"""Voice in (Groq Whisper) and out (one British voice, cached by text)."""

from types import SimpleNamespace

import httpx
import pytest

from app.services import voice_stt, voice_tts
from app.services.integrations import store


class FakeCommunicate:
    calls: list = []
    fail = False

    def __init__(self, text, voice):
        type(self).calls.append((text, voice))
        self.text = text

    async def stream(self):
        if type(self).fail:
            raise RuntimeError("endpoint down")
        yield {"type": "metadata", "data": b"ignored"}
        yield {"type": "audio", "data": b"ID3-fake-"}
        yield {"type": "audio", "data": b"mp3-bytes"}


@pytest.fixture
def fake_tts(monkeypatch):
    FakeCommunicate.calls = []
    FakeCommunicate.fail = False
    voice_tts._cache.clear()
    monkeypatch.setattr(voice_tts.edge_tts, "Communicate", FakeCommunicate)
    return FakeCommunicate


def test_speak_returns_ryan_audio(client, fake_tts):
    response = client.post("/api/voice/speak", json={"text": "Good morning."})
    assert response.status_code == 200
    assert response.headers["content-type"] == "audio/mpeg"
    assert response.content == b"ID3-fake-mp3-bytes"
    assert fake_tts.calls == [("Good morning.", "en-GB-RyanNeural")]


def test_speak_caches_by_text(client, fake_tts):
    client.post("/api/voice/speak", json={"text": "Same words."})
    again = client.post("/api/voice/speak", json={"text": "Same words."})
    assert again.status_code == 200
    assert len(fake_tts.calls) == 1


def test_speak_failure_is_a_plain_502(client, fake_tts):
    fake_tts.fail = True
    response = client.post("/api/voice/speak", json={"text": "Hello."})
    assert response.status_code == 502
    assert response.json()["detail"] == "Voice is unavailable right now"


def test_speak_rejects_empty_and_overlong_text(client, fake_tts):
    assert client.post("/api/voice/speak", json={"text": ""}).status_code == 422
    assert client.post("/api/voice/speak", json={"text": "x" * 2001}).status_code == 422
    assert fake_tts.calls == []

GROQ_ANSWER = {
    "text": " Add fuel. Thank you.",
    "segments": [
        {"text": " Add fuel.", "no_speech_prob": 0.01, "avg_logprob": -0.1},
        {"text": " Thank you.", "no_speech_prob": 0.9, "avg_logprob": -1.4},
    ],
}


@pytest.fixture
def groq(monkeypatch):
    """Groq's side: change ``status`` or ``answer``; ``asked`` keeps the requests."""
    state = SimpleNamespace(status=200, answer=GROQ_ANSWER, asked=[])

    def handle(request: httpx.Request) -> httpx.Response:
        state.asked.append((request.url.path, request.headers["authorization"], request.content))
        return httpx.Response(state.status, json=state.answer)

    transport = httpx.MockTransport(handle)
    monkeypatch.setattr(voice_stt, "_client", lambda: httpx.AsyncClient(transport=transport))
    return state


def record(client, content=b"RIFF-fake", kind="audio/wav"):
    return client.post("/api/voice/transcribe", content=content, headers={"Content-Type": kind})


def connect_groq(client):
    client.put("/api/integrations/groq", json={"secret": "gsk-test-secret"})


def test_transcribe_returns_only_what_was_spoken(client, groq):
    connect_groq(client)
    response = record(client)
    assert (response.status_code, response.json()) == (200, {"text": "Add fuel."})
    path, key, body = groq.asked[0]
    assert path.endswith("/audio/transcriptions") and key == "Bearer gsk-test-secret"
    assert b"RIFF-fake" in body and b"whisper-large-v3" in body


def test_transcribe_without_a_key_says_where_to_add_it(client, groq):
    response = record(client)
    assert response.status_code == 409 and "Settings" in response.json()["detail"]
    assert groq.asked == []


def test_transcribe_stops_at_the_daily_limit(client, groq, monkeypatch):
    connect_groq(client)
    monkeypatch.setitem(store.DAILY_LIMITS, "groq", 1)
    assert record(client).status_code == 200
    assert record(client).status_code == 429
    assert len(groq.asked) == 1


@pytest.mark.parametrize(("status", "expected"), [(401, 502), (429, 429), (500, 502)])
def test_transcribe_passes_groq_errors_on_safely(client, groq, status, expected):
    connect_groq(client)
    groq.status = status
    response = record(client)
    assert response.status_code == expected
    assert "gsk-test-secret" not in response.text


def test_transcribe_rejects_other_uploads(client, groq):
    connect_groq(client)
    assert record(client, kind="text/plain").status_code == 415
    assert record(client, content=b"").status_code == 422
    too_long = b"x" * (voice_stt.MAX_AUDIO_BYTES + 1)
    assert record(client, content=too_long).status_code == 413
    assert groq.asked == []


def test_testing_the_groq_key_uses_no_recording(client, groq):
    connect_groq(client)
    assert client.post("/api/integrations/groq/test").json()["ok"] is True
    row = next(r for r in client.get("/api/integrations").json() if r["kind"] == "groq")
    assert (row["used_today"], row["daily_limit"], row["limit_unit"]) == (0, 100, "recordings")
    groq.status = 401
    assert client.post("/api/integrations/groq/test").json()["ok"] is False
