import re
from typing import Any

from services.language import detect_language_strict
from services.tts import merge_mp3_byte_parts, silence_mp3_bytes, text_to_mp3_bytes


def clean_email(raw_email: str) -> dict[str, str]:
    lines = raw_email.strip().split("\n")
    headers: dict[str, str] = {}
    body_lines: list[str] = []
    in_body = False

    for line in lines:
        if in_body:
            body_lines.append(line)
        elif line.strip() == "":
            in_body = True
        else:
            match = re.match(r"^(From|To|Subject|Date):\s*(.*)", line, re.IGNORECASE)
            if match:
                headers[match.group(1)] = match.group(2).strip()

    body = "\n".join(body_lines)
    body = re.sub(r"\n{3,}", "\n\n", body)
    body = body.strip()

    return {
        "from": headers.get("From", "Inconnu"),
        "to": headers.get("To", "Inconnu"),
        "subject": headers.get("Subject", "Sans objet"),
        "date": headers.get("Date", ""),
        "body": body if body else "Corps du message vide.",
    }


def read_email_aloud_to_mp3(
    email: dict[str, Any],
    force_lang: str | None = None,
    read_headers: bool = True,
    slow: bool = False,
    header_lang: str = "fr",
) -> tuple[str, str, bytes]:
    """
    Retourne (texte lu pour aperçu, langue du corps, mp3 bytes).
    Fusion audio via FFmpeg (imageio-ffmpeg), sans pydub/ffprobe système.
    """
    body = email["body"]
    if force_lang:
        body_lang = force_lang
    else:
        body_lang = detect_language_strict(body)

    display_parts: list[str] = []
    if read_headers:
        display_parts.append(f"Email de : {email['from']}.")
        display_parts.append(f"Objet : {email['subject']}.")
        if email.get("date"):
            display_parts.append(f"Reçu le : {email['date']}.")
        display_parts.append("Contenu du message :")
    display_parts.append(body)
    full_display = " ".join(display_parts)

    parts: list[bytes] = []
    if read_headers:
        header_parts = [
            f"Email de : {email['from']}.",
            f"Objet : {email['subject']}.",
        ]
        if email.get("date"):
            header_parts.append(f"Reçu le : {email['date']}.")
        header_parts.append("Contenu du message :")
        header_text = " ".join(header_parts)
        parts.append(text_to_mp3_bytes(header_text, header_lang, slow=slow))
        parts.append(silence_mp3_bytes(400))

    parts.append(text_to_mp3_bytes(body, body_lang, slow=slow))
    audio = merge_mp3_byte_parts(parts)
    return full_display, body_lang, audio


def custom_text_to_mp3(text: str, slow: bool = False) -> tuple[str, bytes]:
    lang = detect_language_strict(text.strip())
    audio = text_to_mp3_bytes(text.strip(), lang, slow=slow)
    return lang, audio


def email_stats_sample(emails: list[dict], limit: int = 10) -> list[dict]:
    out: list[dict] = []
    for i, email in enumerate(emails[:limit]):
        nb_mots = len(email["body"].split())
        nb_chars = len(email["body"])
        duree_sec = round((nb_mots / 130) * 60)
        lang = detect_language_strict(email["body"])
        subj = email.get("subject", "")[:40]
        out.append(
            {
                "index": i + 1,
                "lang": lang,
                "word_count": nb_mots,
                "char_count": nb_chars,
                "estimated_duration_sec": duree_sec,
                "subject_preview": subj,
            }
        )
    return out
