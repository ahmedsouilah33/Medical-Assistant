from datetime import datetime
from typing import Any

from services.tts import speak_text_to_mp3, segments_to_mp3_bytes

DEFAULT_MEDICATION_SCHEDULE: list[dict[str, Any]] = [
    {
        "name": "Doliprane",
        "dose": "1000mg",
        "times": ["08:00", "14:00", "20:00"],
        "lang": "fr",
        "note": "Avec un grand verre d'eau",
    },
    {
        "name": "Amoxicillin",
        "dose": "500mg",
        "times": ["09:00", "21:00"],
        "lang": "en",
        "note": "Take with food",
    },
    {
        "name": "إيبوبروفين",
        "dose": "400 ملغ",
        "times": ["08:00", "20:00"],
        "lang": "ar",
        "note": "تناوله مع الطعام",
    },
]


def build_reminder_text(med: dict, lang: str) -> str:
    if lang == "fr":
        return f"Rappel médicament. Prenez {med['name']}, {med['dose']}. {med.get('note', '')}"
    if lang == "ar":
        return f"تذكير بالدواء. تناول {med['name']}، {med['dose']}. {med.get('note', '')}"
    return f"Medication reminder. Take {med['name']}, {med['dose']}. {med.get('note', '')}"


def announce_all_medications_mp3(schedule: list[dict] | None = None) -> bytes:
    sched = schedule or DEFAULT_MEDICATION_SCHEDULE
    segments: list[tuple[str, str]] = []
    for med in sched:
        lang = med["lang"]
        segments.append((build_reminder_text(med, lang), lang))
    return segments_to_mp3_bytes(segments)


def check_current_medications_mp3(schedule: list[dict] | None = None) -> tuple[list[dict], bytes | None]:
    """Retourne la liste des médicaments dus et un MP3 fusionné si au moins un dû."""
    sched = schedule or DEFAULT_MEDICATION_SCHEDULE
    now = datetime.now()
    due: list[dict] = []

    for med in sched:
        for t in med["times"]:
            med_time = datetime.strptime(t, "%H:%M").replace(
                year=now.year, month=now.month, day=now.day
            )
            diff_min = abs((now - med_time).total_seconds() / 60)
            if diff_min <= 15:
                due.append({"medication": med, "time": t, "diff_minutes": round(diff_min, 1)})

    if not due:
        return due, None

    segments: list[tuple[str, str]] = []
    for item in due:
        med = item["medication"]
        lang = med["lang"]
        text = build_reminder_text(med, lang)
        segments.append((text, lang))
    return due, segments_to_mp3_bytes(segments)
