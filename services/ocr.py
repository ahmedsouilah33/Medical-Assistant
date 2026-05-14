import io
import logging
import os
import re
from pathlib import Path

import numpy as np
import pytesseract
from PIL import Image, ImageOps, UnidentifiedImageError

logger = logging.getLogger(__name__)

# Chemin complet vers tesseract.exe si absent du PATH Windows (voir .env TESSERACT_CMD)
_tcmd = os.environ.get("TESSERACT_CMD", "").strip()
if _tcmd:
    pytesseract.pytesseract.tesseract_cmd = _tcmd

# Langues Tesseract par défaut : fra+eng évite souvent le bruit du tri-script sur documents latins.
_DEFAULT_LANG = os.environ.get("TESSERACT_OCR_LANG", "fra+eng").strip() or "fra+eng"

# Segmentation : on essaie plusieurs PSM et on garde le résultat le plus plausible.
_PSM_CANDIDATES = ("3", "6", "4", "11")


def _tessdata_dir_hint() -> str:
    cmd = getattr(pytesseract.pytesseract, "tesseract_cmd", None) or "tesseract"
    if isinstance(cmd, str) and "tesseract" in cmd.lower():
        return str(Path(cmd).resolve().parent / "tessdata")
    return r"C:\Program Files\Tesseract-OCR\tessdata"


def _get_available_tesseract_langs() -> set[str] | None:
    try:
        return set(pytesseract.get_languages())
    except Exception as e:
        logger.warning("Impossible de lister les langues Tesseract : %s", e)
        return None


def _normalize_lang_parts(lang: str) -> list[str]:
    return [p.strip() for p in re.split(r"\+|;", lang) if p.strip()]


def _resolve_tesseract_lang(tess_lang: str) -> str:
    """Vérifie les .traineddata installés ; exige fra si demandé (documents médicaux FR)."""
    parts = _normalize_lang_parts(tess_lang)
    if not parts:
        return "eng"
    available = _get_available_tesseract_langs()
    if available is None:
        return tess_lang

    if "fra" in parts and "fra" not in available:
        td = _tessdata_dir_hint()
        raise RuntimeError(
            "Le modèle OCR français est absent (fichier fra.traineddata). "
            "Sans lui, Tesseract ne peut pas lire correctement le français (sortie illisible). "
            f"Copiez le fichier dans le dossier tessdata, par exemple :\n{td}\n"
            "Téléchargement : "
            "https://github.com/tesseract-ocr/tessdata/raw/main/fra.traineddata\n"
            "Ensuite redémarrez l’API. Pour n’utiliser que l’anglais : TESSERACT_OCR_LANG=eng dans .env"
        )

    usable = [p for p in parts if p in available]
    for p in parts:
        if p not in available:
            logger.warning("Langue Tesseract absente, ignorée : %s", p)
    if not usable:
        raise RuntimeError(
            "Aucune des langues OCR demandées n’est installée dans tessdata. "
            f"Demandé : {tess_lang!r}. Dossier typique : {_tessdata_dir_hint()}"
        )
    return "+".join(usable)


def _ocr_quality_score(text: str) -> float:
    """Heuristique simple : favorise les sorties avec beaucoup de lettres et de mots."""
    if not text or not text.strip():
        return 0.0
    letters = sum(1 for c in text if c.isalpha())
    words = len(re.findall(r"\w+", text))
    ratio = letters / max(len(text), 1)
    return ratio * (1.0 + min(words, 50) * 0.05) * (1.0 + min(len(text), 2000) / 2000.0)


def _otsu_binary(gray: Image.Image) -> Image.Image:
    """Binarisation d’Otsu : souvent meilleure que le seul niveau de gris sur photos / scans."""
    a = np.asarray(gray, dtype=np.uint8)
    hist = np.bincount(a.ravel(), minlength=256).astype(np.float64)
    total = float(hist.sum())
    if total <= 0:
        return gray
    sum_total = float(np.dot(np.arange(256), hist))
    best_var = -1.0
    best_t = 127
    w0 = 0.0
    sum_b = 0.0
    for t in range(256):
        w0 += hist[t]
        if w0 <= 0:
            continue
        w1 = total - w0
        if w1 <= 0:
            break
        sum_b += t * hist[t]
        m0 = sum_b / w0
        m1 = (sum_total - sum_b) / w1
        between = w0 * w1 * (m0 - m1) ** 2
        if between >= best_var:
            best_var = between
            best_t = t
    out = np.where(a > best_t, 255, 0).astype(np.uint8)
    return Image.fromarray(out, mode="L")


def _base_scale_rgb(img: Image.Image) -> Image.Image:
    img = img.convert("RGB")
    w, h = img.size
    m = max(w, h)
    if m > 0 and m < 1600:
        scale = min(3.0, 1600 / m)
        nw, nh = int(w * scale), int(h * scale)
        img = img.resize((nw, nh), Image.Resampling.LANCZOS)
    return img


def _preprocess_variants(raw: Image.Image) -> list[Image.Image]:
    """Plusieurs représentations ; Tesseract choisit implicitement via score max."""
    rgb = _base_scale_rgb(raw)
    gray = rgb.convert("L")
    variants: list[Image.Image] = [
        ImageOps.autocontrast(gray, cutoff=1),
        _otsu_binary(ImageOps.autocontrast(gray, cutoff=2)),
    ]
    return variants


def image_bytes_to_text(image_bytes: bytes, lang: str | None = None) -> str:
    """
    Extrait le texte d'une image. ``lang`` : codes Tesseract (ex. ``fra+eng``, ``fra+eng+ara``).
    Variable d'environnement optionnelle : ``TESSERACT_OCR_LANG`` (défaut ``fra+eng``).
    """
    tess_lang = (lang or _DEFAULT_LANG).strip() or "fra+eng"
    tess_lang = _resolve_tesseract_lang(tess_lang)

    try:
        raw = Image.open(io.BytesIO(image_bytes))
    except UnidentifiedImageError as e:
        raise ValueError("Fichier image illisible ou format non supporté (PNG, JPEG, etc.).") from e

    variants = _preprocess_variants(raw)

    def run_ocr(image: Image.Image, l: str, psm: str) -> str:
        cfg = f"--oem 3 --psm {psm}"
        return pytesseract.image_to_string(image, lang=l, config=cfg).strip()

    try:
        best_text = ""
        best_score = -1.0
        for img in variants:
            for psm in _PSM_CANDIDATES:
                try:
                    t = run_ocr(img, tess_lang, psm)
                except pytesseract.TesseractError:
                    continue
                sc = _ocr_quality_score(t)
                if sc > best_score:
                    best_score = sc
                    best_text = t
        if best_text:
            return best_text
        for img in variants:
            try:
                t = pytesseract.image_to_string(img, lang=tess_lang).strip()
                if t:
                    return t
            except pytesseract.TesseractError:
                continue
        return ""
    except pytesseract.TesseractNotFoundError as e:
        msg = (
            "Tesseract OCR est introuvable. Soit ajoutez-le au PATH Windows, "
            "soit définissez dans le fichier .env la variable TESSERACT_CMD avec le chemin complet "
            "vers tesseract.exe (ex. C:\\\\Program Files\\\\Tesseract-OCR\\\\tesseract.exe), "
            "puis redémarrez uvicorn. "
            "Installeur Windows : https://github.com/UB-Mannheim/tesseract/wiki"
        )
        raise RuntimeError(msg) from e
    except pytesseract.TesseractError as e:
        logger.warning("Tesseract lang=%s failed: %s; retry with eng only", tess_lang, e)
        try:
            best_eng = ""
            best_score = -1.0
            for img in variants:
                for psm in _PSM_CANDIDATES:
                    try:
                        t = run_ocr(img, "eng", psm)
                    except pytesseract.TesseractError:
                        continue
                    sc = _ocr_quality_score(t)
                    if sc > best_score:
                        best_score = sc
                        best_eng = t
            if best_eng:
                return best_eng
            for img in variants:
                try:
                    return pytesseract.image_to_string(img, lang="eng").strip()
                except pytesseract.TesseractError:
                    continue
            return ""
        except pytesseract.TesseractError as e2:
            raise RuntimeError(
                "Échec OCR Tesseract. Vérifiez que les fichiers de langue sont installés "
                f"(essayé: {tess_lang!r} puis 'eng'). Détail: {e!s} / {e2!s}"
            ) from e2
