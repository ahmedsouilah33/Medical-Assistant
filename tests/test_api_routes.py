"""Tests d'intégration HTTP sans Swagger ni uvicorn (Starlette TestClient)."""

from __future__ import annotations

import base64
from unittest.mock import MagicMock, patch

import pytest
from starlette.testclient import TestClient


@pytest.fixture
def client() -> TestClient:
    from main import app
    from services.config import get_settings

    get_settings.cache_clear()
    with TestClient(app, raise_server_exceptions=True) as c:
        yield c
    get_settings.cache_clear()


def test_health(client: TestClient) -> None:
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_medical_tts_speak(client: TestClient) -> None:
    r = client.post(
        "/api/medical/tts/speak",
        json={"text": "Bonjour", "lang": "fr", "slow": False},
    )
    assert r.status_code == 200
    data = r.json()
    assert "audio_mp3_base64" in data
    assert len(data["audio_mp3_base64"]) > 100


def test_medical_tts_speak_audio_bytes(client: TestClient) -> None:
    r = client.post(
        "/api/medical/tts/speak/audio",
        json={"text": "Test", "lang": "fr"},
    )
    assert r.status_code == 200
    assert r.headers.get("content-type", "").startswith("audio/mpeg")
    assert len(r.content) > 50


def test_medical_tts_speak_segments(client: TestClient) -> None:
    r = client.post(
        "/api/medical/tts/speak-segments",
        json={
            "segments": [
                {"text": "Un", "lang": "fr"},
                {"text": "Two", "lang": "en"},
            ],
            "pause_ms": 200,
        },
    )
    assert r.status_code == 200
    assert "audio_mp3_base64" in r.json()


def test_medical_tts_speak_segments_audio(client: TestClient) -> None:
    r = client.post(
        "/api/medical/tts/speak-segments/audio",
        json={
            "segments": [{"text": "A", "lang": "fr"}],
            "pause_ms": 100,
        },
    )
    assert r.status_code == 200
    assert r.headers.get("content-type", "").startswith("audio/mpeg")
    assert len(r.content) > 50


def test_medical_prescription_generate_image(client: TestClient) -> None:
    r = client.post(
        "/api/medical/prescription/generate-image",
        json={
            "content": "Paracétamol 500 mg, trois fois par jour.",
            "lang": "fr",
        },
    )
    assert r.status_code == 200
    data = r.json()
    assert data.get("mime_type") == "image/png"
    raw = base64.b64decode(data["image_png_base64"])
    assert raw[:8] == b"\x89PNG\r\n\x1a\n"


def test_medical_prescription_read_roundtrip(client: TestClient) -> None:
    gen = client.post(
        "/api/medical/prescription/generate-image",
        json={"content": "ASPIRINE 100 mg dose fixe", "lang": "fr"},
    )
    assert gen.status_code == 200
    png = base64.b64decode(gen.json()["image_png_base64"])
    r = client.post(
        "/api/medical/prescription/read",
        files={"file": ("rx.png", png, "image/png")},
    )
    if r.status_code == 503:
        pytest.skip("Tesseract / langues OCR non disponibles sur cette machine")
    assert r.status_code == 200, r.text
    body = r.json()
    assert "extracted_text" in body
    assert body["extracted_text"].strip()


def test_medical_medications_default_schedule(client: TestClient) -> None:
    r = client.get("/api/medical/medications/default-schedule")
    assert r.status_code == 200
    assert "schedule" in r.json()


def test_medical_medications_announce(client: TestClient) -> None:
    r = client.post("/api/medical/medications/announce-all", json={"schedule": None})
    assert r.status_code == 200
    assert "audio_mp3_base64" in r.json()


def test_medical_medications_check_due(client: TestClient) -> None:
    r = client.post("/api/medical/medications/check-due", json={"schedule": None})
    assert r.status_code == 200
    assert "due" in r.json()


def test_medical_analysis_generate_and_read(client: TestClient) -> None:
    payload = {
        "patient": "Test",
        "date": "2026-05-14",
        "lang": "fr",
        "values": {"glucose": 5.4, "hba1c": 5.2},
    }
    g = client.post("/api/medical/analysis/generate-image", json=payload)
    assert g.status_code == 200
    r = client.post("/api/medical/analysis/read", json=payload)
    assert r.status_code == 200
    assert "details" in r.json()
    assert "audio_mp3_base64" in r.json()


def test_medical_analysis_read_image(client: TestClient) -> None:
    payload = {
        "patient": "ImgTest",
        "date": "2026-05-14",
        "lang": "fr",
        "values": {"crp": 3.0},
    }
    g = client.post("/api/medical/analysis/generate-image", json=payload)
    png = base64.b64decode(g.json()["image_png_base64"])
    r = client.post(
        "/api/medical/analysis/read-image",
        files={"file": ("lab.png", png, "image/png")},
    )
    if r.status_code == 503:
        pytest.skip("Tesseract / langues OCR non disponibles")
    assert r.status_code == 200, r.text
    assert "audio_mp3_base64" in r.json()


@patch("services.medical_assistant_service.groq_chat_completion")
def test_medical_assistant_ask_mocked(mock_groq: MagicMock, client: TestClient) -> None:
    mock_groq.return_value = "Réponse courte de test."

    r = client.post(
        "/api/medical/assistant/ask",
        json={"question": "Qu'est-ce qu'un rhume ?", "slow": False},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["answer"] == "Réponse courte de test."
    assert "audio_mp3_base64" in body


@patch("services.medical_assistant_service.groq_chat_completion")
def test_medical_assistant_ask_audio(mock_groq: MagicMock, client: TestClient) -> None:
    mock_groq.return_value = "Réponse audio test."

    r = client.post(
        "/api/medical/assistant/ask/audio",
        json={"question": "Question courte ?", "slow": False},
    )
    assert r.status_code == 200
    assert r.headers.get("content-type", "").startswith("audio/mpeg")
    assert len(r.content) > 50


@patch("routers.medical.transcribe_audio_bytes")
def test_medical_assistant_transcribe_mocked(mock_tr: MagicMock, client: TestClient) -> None:
    mock_tr.return_value = "Texte transcrit fictif"

    r = client.post(
        "/api/medical/assistant/transcribe",
        files={"file": ("note.wav", b"dummy", "audio/wav")},
    )
    assert r.status_code == 200
    assert r.json() == {"text": "Texte transcrit fictif"}


def test_text_reader_clean_and_read_aloud(client: TestClient) -> None:
    raw = "From: a@b.com\nTo: c@d.com\nSubject: Hello\n\nBody line."
    cr = client.post("/api/text-reader/email/clean", json={"raw_message": raw})
    assert cr.status_code == 200

    r = client.post(
        "/api/text-reader/email/read-aloud",
        json={
            "email": {
                "from": "a@b.com",
                "to": "c@d.com",
                "subject": "Sujet",
                "body": "Contenu court.",
            },
            "read_headers": True,
            "slow": False,
        },
    )
    assert r.status_code == 200
    assert "audio_mp3_base64" in r.json()


def test_text_reader_email_read_aloud_audio(client: TestClient) -> None:
    r = client.post(
        "/api/text-reader/email/read-aloud/audio",
        json={
            "email": {
                "from": "x@y.com",
                "to": "z@y.com",
                "subject": "S",
                "body": "Corps.",
            },
            "read_headers": False,
            "slow": False,
        },
    )
    assert r.status_code == 200
    assert r.headers.get("content-type", "").startswith("audio/mpeg")
    assert len(r.content) > 50


def test_text_reader_text_read_aloud(client: TestClient) -> None:
    r = client.post(
        "/api/text-reader/text/read-aloud",
        json={"text": "Bonjour le monde.", "slow": False},
    )
    assert r.status_code == 200
    assert "audio_mp3_base64" in r.json()


def test_text_reader_text_read_aloud_audio(client: TestClient) -> None:
    r = client.post(
        "/api/text-reader/text/read-aloud/audio",
        json={"text": "Lecture audio brute.", "slow": False},
    )
    assert r.status_code == 200
    assert r.headers.get("content-type", "").startswith("audio/mpeg")
    assert len(r.content) > 50


def test_text_reader_dataset_clean_sample(client: TestClient) -> None:
    r = client.post(
        "/api/text-reader/dataset/clean-sample",
        json={"raw_messages": ["From: a@b.com\n\nHello"], "limit": 3},
    )
    assert r.status_code == 200
    data = r.json()
    assert data["count"] == 1
    assert "emails" in data


def test_text_reader_dataset_stats(client: TestClient) -> None:
    r = client.post(
        "/api/text-reader/dataset/stats",
        json={"raw_messages": ["From: x\n\nHi"], "limit": 5},
    )
    assert r.status_code == 200
    assert "stats" in r.json()
