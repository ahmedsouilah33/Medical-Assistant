"""
Transcription réelle : MP3 (gTTS) → FFmpeg bundle → Google Speech (internet).

Prérequis : réseau sortant vers Google. Plus besoin d'ffmpeg installé sur Windows :
la conversion utilise celui de ``imageio-ffmpeg`` (comme le TTS).

  $env:RUN_TRANSCRIBE_LIVE="1"
  pytest tests/test_transcribe_live_optional.py -v
"""

from __future__ import annotations

import os

import pytest
from starlette.testclient import TestClient

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_TRANSCRIBE_LIVE", "").strip().lower() not in ("1", "true", "yes"),
    reason="Définir RUN_TRANSCRIBE_LIVE=1 pour un test Google Speech réel (réseau).",
)


@pytest.fixture
def client() -> TestClient:
    from main import app
    from services.config import get_settings

    get_settings.cache_clear()
    with TestClient(app, raise_server_exceptions=True) as c:
        yield c
    get_settings.cache_clear()


def test_assistant_transcribe_real_google(client: TestClient) -> None:
    from services.tts import speak_text_to_mp3

    mp3, _ = speak_text_to_mp3("Hello world this is a voice test", lang="en", slow=False)

    r = client.post(
        "/api/medical/assistant/transcribe",
        files={"file": ("speech.mp3", mp3, "audio/mpeg")},
    )

    if r.status_code == 422:
        pytest.skip("Google n'a pas reconnu la parole (audio ou quota). Réponse : " + r.text)
    assert r.status_code == 200, r.text
    text = (r.json() or {}).get("text", "").strip()
    assert len(text) >= 3, f"Transcription trop courte : {text!r}"
