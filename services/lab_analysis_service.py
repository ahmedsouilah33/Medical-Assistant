import base64
import io
import textwrap
from typing import Any

from PIL import Image, ImageDraw

from services.tts import segments_to_mp3_bytes

NORMAL_RANGES: dict[str, dict[str, Any]] = {
    "Glycémie": {"min": 0.70, "max": 1.10, "unit": "g/L"},
    "Cholestérol total": {"min": 0.0, "max": 2.00, "unit": "g/L"},
    "Hémoglobine": {"min": 12.0, "max": 17.5, "unit": "g/dL"},
    "Tension systolique": {"min": 90, "max": 130, "unit": "mmHg"},
    "Tension diastolique": {"min": 60, "max": 85, "unit": "mmHg"},
}


def generate_analysis_image_bytes(results: dict) -> bytes:
    img = Image.new("RGB", (700, 450), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)

    draw.rectangle([0, 0, 700, 60], fill=(39, 174, 96))
    draw.text((20, 18), "Resultats d'analyses medicales", fill=(255, 255, 255))

    draw.text((20, 75), f"Patient : {results['patient']}", fill=(0, 0, 0))
    draw.text((20, 100), f"Date    : {results['date']}", fill=(0, 0, 0))
    draw.line([20, 120, 680, 120], fill=(200, 200, 200))

    y = 135
    draw.text((20, y), "Analyse", fill=(80, 80, 80))
    draw.text((300, y), "Valeur", fill=(80, 80, 80))
    draw.text((450, y), "Normale", fill=(80, 80, 80))
    y += 25

    for key, val in results["values"].items():
        norm = NORMAL_RANGES.get(key, {})
        unit = norm.get("unit", "")
        is_ok = norm.get("min", val) <= val <= norm.get("max", val)
        color = (0, 150, 0) if is_ok else (200, 0, 0)
        flag = "OK" if is_ok else "!"

        draw.text((20, y), key, fill=(0, 0, 0))
        draw.text((300, y), f"{val} {unit} {flag}", fill=color)
        if norm:
            draw.text((450, y), f"{norm['min']} - {norm['max']} {unit}", fill=(100, 100, 100))
        y += 30

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def read_analysis_results_to_mp3(results: dict) -> tuple[list[dict], bytes]:
    """Construit les segments vocaux (intro, chaque mesure, conclusion) et retourne le MP3."""
    lang = results.get("lang", "fr")
    patient = results["patient"]
    date = results["date"]

    intros = {
        "fr": f"Résultats d'analyses médicales pour {patient}, du {date}.",
        "en": f"Medical analysis results for {patient}, dated {date}.",
        "ar": f"نتائج التحاليل الطبية للمريض {patient}، بتاريخ {date}.",
    }
    intro = intros.get(lang, intros["en"])
    segments: list[tuple[str, str]] = [(intro, lang)]
    alerts: list[str] = []

    details: list[dict] = []
    for key, val in results["values"].items():
        norm = NORMAL_RANGES.get(key, {})
        unit = norm.get("unit", "")
        is_ok = norm.get("min", val) <= val <= norm.get("max", val)

        if lang == "fr":
            status = "normale" if is_ok else "ANORMALE, consultez votre médecin"
            msg = f"{key} : {val} {unit}. Valeur {status}."
        elif lang == "ar":
            status = "طبيعية" if is_ok else "غير طبيعية، استشر طبيبك"
            msg = f"{key}: {val} {unit}. القيمة {status}."
        else:
            status = "normal" if is_ok else "ABNORMAL, please consult your doctor"
            msg = f"{key}: {val} {unit}. Value is {status}."

        details.append({"key": key, "value": val, "unit": unit, "is_normal": is_ok, "message": msg})
        segments.append((msg, lang))
        if not is_ok:
            alerts.append(key)

    if not alerts:
        conclusions = {
            "fr": "Bonne nouvelle ! Tous vos résultats sont dans les valeurs normales.",
            "en": "Good news! All your results are within normal ranges.",
            "ar": "أخبار جيدة! جميع نتائجك ضمن المعدل الطبيعي.",
        }
    else:
        nb = len(alerts)
        conclusions = {
            "fr": f"Attention. {nb} valeur(s) anormale(s) détectée(s). Consultez votre médecin.",
            "en": f"Warning. {nb} abnormal value(s) detected. Please see your doctor.",
            "ar": f"تحذير. تم اكتشاف {nb} قيمة غير طبيعية. يرجى مراجعة طبيبك.",
        }

    conclusion = conclusions.get(lang, conclusions["en"])
    segments.append((conclusion, lang))

    return details, segments_to_mp3_bytes(segments)


def read_analysis_image_to_mp3(image_bytes: bytes) -> dict:
    from services.language import detect_language
    from services.ocr import image_bytes_to_text
    from services.tts import speak_text_to_mp3

    text = image_bytes_to_text(image_bytes)
    if not text:
        return {"extracted_text": "", "detected_lang": "en", "audio_mp3_base64": None}
    lang = detect_language(text)
    audio, _ = speak_text_to_mp3(text, lang=lang, slow=False)
    return {
        "extracted_text": text,
        "detected_lang": lang,
        "audio_mp3_base64": base64.b64encode(audio).decode("ascii"),
    }
