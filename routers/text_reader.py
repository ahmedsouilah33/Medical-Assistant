import base64
from typing import Any

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel

from services.email_service import (
    clean_email,
    custom_text_to_mp3,
    email_stats_sample,
    read_email_aloud_to_mp3,
)

router = APIRouter(prefix="/text-reader", tags=["text-reader"])


class RawEmailRequest(BaseModel):
    raw_message: str


class EmailReadRequest(BaseModel):
    email: dict[str, Any]
    force_lang: str | None = None
    read_headers: bool = True
    slow: bool = False
    header_lang: str = "fr"


class CustomTextRequest(BaseModel):
    text: str
    slow: bool = False


class DatasetEmailsRequest(BaseModel):
    """Corps des messages bruts (colonne 'message' du CSV Enron), pour nettoyage en lot."""

    raw_messages: list[str]
    limit: int = 100


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


@router.post("/email/clean")
def email_clean(body: RawEmailRequest) -> dict[str, Any]:
    return clean_email(body.raw_message)


@router.post("/email/read-aloud")
def email_read_aloud(body: EmailReadRequest) -> dict[str, Any]:
    required = {"from", "to", "subject", "body"}
    if not required.issubset(set(body.email)):
        raise HTTPException(status_code=422, detail=f"Champs requis: {sorted(required)}")
    preview, body_lang, mp3 = read_email_aloud_to_mp3(
        body.email,
        force_lang=body.force_lang,
        read_headers=body.read_headers,
        slow=body.slow,
        header_lang=body.header_lang,
    )
    return {
        "preview_text": preview[:2000],
        "body_lang": body_lang,
        "audio_mp3_base64": _b64(mp3),
    }


@router.post("/email/read-aloud/audio")
def email_read_aloud_audio(body: EmailReadRequest) -> Response:
    required = {"from", "to", "subject", "body"}
    if not required.issubset(set(body.email)):
        raise HTTPException(status_code=422, detail=f"Champs requis: {sorted(required)}")
    _, _, mp3 = read_email_aloud_to_mp3(
        body.email,
        force_lang=body.force_lang,
        read_headers=body.read_headers,
        slow=body.slow,
        header_lang=body.header_lang,
    )
    return Response(
        content=mp3,
        media_type="audio/mpeg",
        headers={"Content-Disposition": 'inline; filename="email.mp3"'},
    )


@router.post("/text/read-aloud")
def text_read_aloud(body: CustomTextRequest) -> dict[str, Any]:
    if not body.text.strip():
        raise HTTPException(status_code=422, detail="Texte vide.")
    lang, audio = custom_text_to_mp3(body.text, slow=body.slow)
    return {"lang": lang, "audio_mp3_base64": _b64(audio)}


@router.post("/text/read-aloud/audio")
def text_read_aloud_audio(body: CustomTextRequest) -> Response:
    if not body.text.strip():
        raise HTTPException(status_code=422, detail="Texte vide.")
    _, audio = custom_text_to_mp3(body.text, slow=body.slow)
    return Response(
        content=audio,
        media_type="audio/mpeg",
        headers={"Content-Disposition": 'inline; filename="texte.mp3"'},
    )


@router.post("/dataset/clean-sample")
def dataset_clean_sample(body: DatasetEmailsRequest) -> dict[str, Any]:
    """Nettoie jusqu'à `limit` messages bruts (équivalent notebook sans fichier CSV)."""
    lim = min(max(body.limit, 1), 10_000)
    cleaned = [clean_email(body.raw_messages[i]) for i in range(min(lim, len(body.raw_messages)))]
    return {"count": len(cleaned), "emails": cleaned}


@router.post("/dataset/stats")
def dataset_stats(body: DatasetEmailsRequest) -> dict[str, Any]:
    lim = min(max(body.limit, 1), 500)
    sample = [clean_email(body.raw_messages[i]) for i in range(min(lim, len(body.raw_messages)))]
    return {"stats": email_stats_sample(sample, limit=min(10, len(sample)))}
