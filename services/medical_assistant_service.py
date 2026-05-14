import base64
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import imageio_ffmpeg
import speech_recognition as sr

from services.config import Settings
from services.groq_service import groq_chat_completion
from services.language import detect_language
from services.tts import speak_text_to_mp3

SYSTEM_PROMPTS = {
    "fr": (
        "Tu es un assistant médical bienveillant pour les personnes malvoyantes. "
        "Réponds en français, de manière claire, simple et concise. "
        "Évite le jargon médical complexe. Si la question est urgente, dis-le clairement."
    ),
    "ar": (
        "أنت مساعد طبي لطيف للمكفوفين. أجب باللغة العربية بطريقة واضحة وبسيطة ومختصرة. "
        "تجنب المصطلحات الطبية المعقدة."
    ),
    "en": (
        "You are a caring medical assistant for visually impaired people. "
        "Answer in English, clearly and concisely. Avoid complex medical jargon. "
        "If the question is urgent, state it clearly."
    ),
}


def _ffmpeg_to_wav_16k_mono(audio_bytes: bytes, suffix: str) -> tuple[str, str | None]:
    """
    Convertit des bytes audio (mp3, ogg, …) en fichier WAV 16 kHz mono via FFmpeg
    fourni par imageio-ffmpeg (aucun ffmpeg/ffprobe installé sur le système requis).
    Retourne (chemin_wav, dossier_temp_à_supprimer ou None si fichier seul).
    """
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    tmp = tempfile.mkdtemp(prefix="asr_ff_")
    in_path = os.path.join(tmp, f"in.{suffix}")
    wav_path = os.path.join(tmp, "out.wav")
    Path(in_path).write_bytes(audio_bytes)
    subprocess.run(
        [
            ffmpeg,
            "-y",
            "-i",
            in_path,
            "-ac",
            "1",
            "-ar",
            "16000",
            "-c:a",
            "pcm_s16le",
            wav_path,
        ],
        check=True,
        capture_output=True,
    )
    return wav_path, tmp


def transcribe_audio_bytes(audio_bytes: bytes, filename_hint: str = "upload.bin") -> str:
    """Transcription via Google Web Speech API (speech_recognition), comme le notebook."""
    suffix = Path(filename_hint).suffix.lower().lstrip(".") or "wav"
    known = {"mp3", "wav", "ogg", "flac", "m4a", "webm"}
    if suffix not in known:
        suffix = "mp3"

    tmp_dir: str | None = None
    wav_path: str | None = None
    lone_wav_file: str | None = None

    try:
        if suffix == "wav":
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                tmp.write(audio_bytes)
                lone_wav_file = tmp.name
            wav_path = lone_wav_file
        else:
            wav_path, tmp_dir = _ffmpeg_to_wav_16k_mono(audio_bytes, suffix)

        recognizer = sr.Recognizer()
        with sr.AudioFile(wav_path) as source:
            audio = recognizer.record(source)

        for lang_code in ["fr-FR", "ar-SA", "en-US", "es-ES", "de-DE"]:
            try:
                return recognizer.recognize_google(audio, language=lang_code)
            except sr.UnknownValueError:
                continue
            except sr.RequestError:
                raise
        return ""
    finally:
        if lone_wav_file:
            Path(lone_wav_file).unlink(missing_ok=True)
        if tmp_dir:
            shutil.rmtree(tmp_dir, ignore_errors=True)


def ask_medical_assistant_core(
    settings: Settings,
    question: str,
    force_lang: str | None = None,
    slow: bool = False,
) -> tuple[str, str, str, bytes]:
    """Retourne (question, réponse texte, langue TTS, audio MP3 brut)."""
    lang = force_lang if force_lang else detect_language(question)
    system = SYSTEM_PROMPTS.get(lang, SYSTEM_PROMPTS["en"])
    answer = groq_chat_completion(settings, system, question)
    audio, used_lang = speak_text_to_mp3(answer, lang=lang, slow=slow)
    return question, answer, used_lang, audio


def ask_medical_assistant(
    settings: Settings,
    question: str,
    force_lang: str | None = None,
    slow: bool = False,
) -> dict:
    q, answer, used_lang, audio = ask_medical_assistant_core(
        settings, question, force_lang=force_lang, slow=slow
    )
    return {
        "question": q,
        "answer": answer,
        "lang": used_lang,
        "audio_mp3_base64": base64.b64encode(audio).decode("ascii"),
    }
