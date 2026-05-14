"""
Test optionnel : appel réel à l'API Groq (consomme le quota / le réseau).

Désactivé par défaut. Pour l'exécuter :

  set RUN_GROQ_LIVE=1
  pytest tests/test_groq_live_optional.py -v

PowerShell :

  $env:RUN_GROQ_LIVE="1"; pytest tests/test_groq_live_optional.py -v

Nécessite un .env valide avec GROQ_API_KEY (ou la variable d'environnement).
"""

from __future__ import annotations

import os

import pytest
from starlette.testclient import TestClient


pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_GROQ_LIVE", "").strip() not in ("1", "true", "yes"),
    reason="Définir RUN_GROQ_LIVE=1 pour lancer un appel Groq réel.",
)


@pytest.fixture
def client() -> TestClient:
    from main import app
    from services.config import get_settings

    get_settings.cache_clear()
    with TestClient(app, raise_server_exceptions=True) as c:
        yield c
    get_settings.cache_clear()


def test_assistant_ask_real_groq(client: TestClient) -> None:
    r = client.post(
        "/api/medical/assistant/ask",
        json={
            "question": "En une phrase : qu'est-ce qu'une ordonnance médicale ?",
            "slow": False,
        },
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data.get("answer"), "Réponse Groq vide"
    assert len(data["answer"]) > 10
    assert "audio_mp3_base64" in data
    assert len(data["audio_mp3_base64"]) > 50
