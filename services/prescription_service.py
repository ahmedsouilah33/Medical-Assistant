import base64
import io
import textwrap

from PIL import Image, ImageDraw, ImageFont

from services.language import detect_language
from services.ocr import image_bytes_to_text
from services.tts import speak_text_to_mp3


def reshape_arabic_display(content: str) -> str:
    try:
        import arabic_reshaper
        from bidi.algorithm import get_display

        return get_display(arabic_reshaper.reshape(content))
    except ImportError:
        return content


def generate_prescription_image_bytes(content: str, lang: str = "fr") -> bytes:
    if lang == "ar":
        content = reshape_arabic_display(content)

    img = Image.new("RGB", (700, 400), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, 700, 70], fill=(41, 128, 185))
    draw.text((20, 20), "Medical Prescription / Ordonnance", fill=(255, 255, 255))

    lines = textwrap.wrap(content, width=70)
    y = 90
    for line in lines:
        draw.text((30, y), line, fill=(0, 0, 0))
        y += 28

    draw.line([0, 360, 700, 360], fill=(200, 200, 200), width=1)
    draw.text(
        (20, 370),
        "Signature du médecin / Doctor's Signature: ________________",
        fill=(100, 100, 100),
    )

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def read_prescription_from_image(image_bytes: bytes) -> dict:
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
