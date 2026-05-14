import base64
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from pydantic import BaseModel

from services.config import Settings, get_settings
from services.lab_analysis_service import (
    generate_analysis_image_bytes,
    read_analysis_image_to_mp3,
    read_analysis_results_to_mp3,
)
from services.medical_assistant_service import (
    ask_medical_assistant,
    ask_medical_assistant_core,
    transcribe_audio_bytes,
)
from services.medications_service import (
    announce_all_medications_mp3,
    check_current_medications_mp3,
    DEFAULT_MEDICATION_SCHEDULE,
)
from services.prescription_service import generate_prescription_image_bytes, read_prescription_from_image
from services.tts import speak_text_to_mp3, segments_to_mp3_bytes

router = APIRouter(prefix="/medical", tags=["medical"])


class TtsRequest(BaseModel):
    text: str
    lang: str | None = None
    slow: bool = False


class SegmentItem(BaseModel):
    text: str
    lang: str


class TtsSegmentsRequest(BaseModel):
    segments: list[SegmentItem]
    pause_ms: int = 500


class PrescriptionImageRequest(BaseModel):
    content: str
    lang: str = "fr"


class MedicationItem(BaseModel):
    name: str
    dose: str
    times: list[str]
    lang: str
    note: str = ""


class MedicationsRequest(BaseModel):
    schedule: list[MedicationItem] | None = None


class AssistantAskRequest(BaseModel):
    question: str
    force_lang: str | None = None
    slow: bool = False


class AnalysisResultsModel(BaseModel):
    patient: str
    date: str
    lang: str = "fr"
    values: dict[str, float]


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


@router.post("/tts/speak")
def tts_speak(body: TtsRequest) -> dict[str, Any]:
    audio, lang = speak_text_to_mp3(body.text, lang=body.lang, slow=body.slow)
    return {"lang": lang, "audio_mp3_base64": _b64(audio)}


@router.post("/tts/speak/audio")
def tts_speak_audio(body: TtsRequest) -> Response:
    """Retourne le MP3 directement : ouvrir l’URL depuis un client ou « Télécharger » dans /docs."""
    audio, _ = speak_text_to_mp3(body.text, lang=body.lang, slow=body.slow)
    return Response(
        content=audio,
        media_type="audio/mpeg",
        headers={"Content-Disposition": 'inline; filename="speech.mp3"'},
    )


@router.post("/tts/speak-segments")
def tts_speak_segments(body: TtsSegmentsRequest) -> dict[str, Any]:
    segs = [(s.text, s.lang) for s in body.segments]
    audio = segments_to_mp3_bytes(segs, pause_ms=body.pause_ms)
    return {"audio_mp3_base64": _b64(audio)}


@router.post("/tts/speak-segments/audio")
def tts_speak_segments_audio(body: TtsSegmentsRequest) -> Response:
    segs = [(s.text, s.lang) for s in body.segments]
    audio = segments_to_mp3_bytes(segs, pause_ms=body.pause_ms)
    return Response(
        content=audio,
        media_type="audio/mpeg",
        headers={"Content-Disposition": 'inline; filename="segments.mp3"'},
    )


@router.post("/prescription/read")
async def prescription_read(file: UploadFile = File(...)) -> dict[str, Any]:
    raw = await file.read()
    try:
        result = read_prescription_from_image(raw)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    if not result["extracted_text"]:
        raise HTTPException(status_code=422, detail="Aucun texte OCR extrait de l'image.")
    return result


@router.post("/prescription/generate-image")
def prescription_generate_image(body: PrescriptionImageRequest) -> dict[str, Any]:
    png = generate_prescription_image_bytes(body.content, lang=body.lang)
    return {"image_png_base64": _b64(png), "mime_type": "image/png"}


@router.post("/medications/announce-all")
def medications_announce(body: MedicationsRequest) -> dict[str, Any]:
    sched = None
    if body.schedule:
        sched = [m.model_dump() for m in body.schedule]
    audio = announce_all_medications_mp3(sched)
    return {"audio_mp3_base64": _b64(audio)}


@router.post("/medications/check-due")
def medications_check(body: MedicationsRequest) -> dict[str, Any]:
    sched = None
    if body.schedule:
        sched = [m.model_dump() for m in body.schedule]
    due, mp3 = check_current_medications_mp3(sched)
    return {
        "due": due,
        "audio_mp3_base64": _b64(mp3) if mp3 else None,
    }


@router.post("/assistant/ask")
def assistant_ask(
    body: AssistantAskRequest,
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    return ask_medical_assistant(settings, body.question, force_lang=body.force_lang, slow=body.slow)


@router.post("/assistant/ask/audio")
def assistant_ask_audio(
    body: AssistantAskRequest,
    settings: Settings = Depends(get_settings),
) -> Response:
    """Même corps que `/assistant/ask`, mais la réponse est un fichier MP3 (voix de la réponse)."""
    _, _, _, audio = ask_medical_assistant_core(
        settings, body.question, force_lang=body.force_lang, slow=body.slow
    )
    return Response(
        content=audio,
        media_type="audio/mpeg",
        headers={"Content-Disposition": 'inline; filename="reponse_assistant.mp3"'},
    )


@router.post("/assistant/transcribe")
async def assistant_transcribe(file: UploadFile = File(...)) -> dict[str, Any]:
    raw = await file.read()
    name = file.filename or "upload.wav"
    text = transcribe_audio_bytes(raw, filename_hint=name)
    if not text:
        raise HTTPException(status_code=422, detail="Transcription vide ou non reconnue.")
    return {"text": text}


@router.post("/analysis/generate-image")
def analysis_generate_image(body: AnalysisResultsModel) -> dict[str, Any]:
    png = generate_analysis_image_bytes(body.model_dump())
    return {"image_png_base64": _b64(png), "mime_type": "image/png"}


@router.post("/analysis/read")
def analysis_read(body: AnalysisResultsModel) -> dict[str, Any]:
    details, mp3 = read_analysis_results_to_mp3(body.model_dump())
    return {"details": details, "audio_mp3_base64": _b64(mp3)}


@router.post("/analysis/read-image")
async def analysis_read_image(file: UploadFile = File(...)) -> dict[str, Any]:
    raw = await file.read()
    try:
        return read_analysis_image_to_mp3(raw)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e


@router.get("/medications/default-schedule")
def medications_default_schedule() -> dict[str, Any]:
    return {"schedule": DEFAULT_MEDICATION_SCHEDULE}
