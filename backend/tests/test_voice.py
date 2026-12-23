"""Voice out: one British voice, generated on the server, cached by text."""

import pytest

from app.services import voice_tts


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
