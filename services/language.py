from langdetect import detect

# Langues gTTS (union des deux notebooks)
SUPPORTED_LANGS = ["fr", "ar", "en", "de", "es", "it", "pt", "nl", "ru", "zh-cn", "ja", "ko"]


def detect_language(text: str) -> str:
    """Détecte la langue du texte ; retourne un code compatible gTTS."""
    if not (text or "").strip():
        return "en"
    try:
        lang = detect(text)
        if lang == "zh":
            lang = "zh-cn"
        if lang in SUPPORTED_LANGS:
            return lang
        return "en"
    except Exception:
        return "en"


def detect_language_strict(text: str, supported_subset: list[str] | None = None) -> str:
    """Détection avec liste restreinte (comportement proche du notebook TextReader)."""
    supported = supported_subset or ["fr", "ar", "en", "de", "es", "it"]
    if not (text or "").strip():
        return "en"
    try:
        lang = detect(text)
        if lang == "zh":
            lang = "zh-cn"
        if lang in supported:
            return lang
        return "en"
    except Exception:
        return "en"
